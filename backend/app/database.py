import os
import sqlite3
import json
import logging
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
from typing import Any, List, Dict, Optional
from app.config import settings

logger = logging.getLogger("skillbridge.database")


def _normalize_postgres_url(raw_url: str) -> str:
    """Normalizes postgres:// -> postgresql:// and enforces sslmode=require for Neon/remote hosts."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    is_remote = host not in ("", "localhost", "127.0.0.1")
    query_params = parse_qs(parsed.query)
    if is_remote and "sslmode" not in query_params:
        query_params["sslmode"] = ["require"]
        new_query = urlencode(query_params, doseq=True)
        url = urlunparse(parsed._replace(query=new_query))
    return url


# Detect available database backend
USE_POSTGRES = False
POSTGRES_URL = ""
pg_pool = None
psycopg2 = None
psycopg2_extras = None

if settings.DATABASE_URL.startswith("postgresql://") or settings.DATABASE_URL.startswith("postgres://"):
    POSTGRES_URL = _normalize_postgres_url(settings.DATABASE_URL)
    try:
        import psycopg2 as _psycopg2
        import psycopg2.pool as _psycopg2_pool
        import psycopg2.extras as _psycopg2_extras

        psycopg2 = _psycopg2
        psycopg2_extras = _psycopg2_extras

        try:
            test_conn = psycopg2.connect(POSTGRES_URL, connect_timeout=10)
            test_conn.close()
            pg_pool = _psycopg2_pool.ThreadedConnectionPool(1, 10, POSTGRES_URL)
            USE_POSTGRES = True
            logger.info("Connected successfully to PostgreSQL database!")
        except Exception as conn_err:
            if settings.REQUIRE_POSTGRES:
                raise RuntimeError(
                    f"FATAL: Production PostgreSQL connection failed ({conn_err}). "
                    "Verify your DATABASE_URL environment variable (e.g. Neon PostgreSQL)."
                ) from conn_err
            logger.warning(f"PostgreSQL connection test failed ({conn_err}). Falling back to local SQLite.")
            USE_POSTGRES = False
    except ImportError as imp_err:
        if settings.REQUIRE_POSTGRES:
            raise RuntimeError("FATAL: psycopg2-binary is required in production.") from imp_err
        logger.info("psycopg2 not installed. Using embedded SQLite database for local development.")
        USE_POSTGRES = False
elif settings.REQUIRE_POSTGRES:
    raise RuntimeError(
        "FATAL: Production requires a PostgreSQL DATABASE_URL (e.g. Neon PostgreSQL). "
        "SQLite is only permitted for local development."
    )


class DatabaseManager:
    def __init__(self):
        self.is_postgres = USE_POSTGRES
        self.sqlite_file = settings.SQLITE_PATH

    def _get_live_pg_conn(self):
        """Gets a live connection from the pool, recovering cleanly from Neon idle disconnects."""
        conn = pg_pool.getconn()
        try:
            if conn.closed:
                pg_pool.putconn(conn, close=True)
                conn = pg_pool.getconn()
            conn.autocommit = True
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
            return conn
        except Exception:
            try:
                pg_pool.putconn(conn, close=True)
            except Exception:
                pass
            conn = pg_pool.getconn()
            conn.autocommit = True
            return conn

    def get_connection(self):
        if self.is_postgres and pg_pool:
            conn = self._get_live_pg_conn()
            return conn, True
        else:
            conn = sqlite3.connect(self.sqlite_file)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            return conn, False

    def release_connection(self, conn, is_pg: bool, broken: bool = False):
        if is_pg and pg_pool:
            try:
                pg_pool.putconn(conn, close=broken or bool(conn.closed))
            except Exception:
                pass
        else:
            conn.close()

    def ping(self) -> bool:
        """Returns True if the database is reachable."""
        conn, is_pg = self.get_connection()
        broken = False
        try:
            with conn.cursor() if is_pg else _SQLiteCursorCtx(conn) as cur:
                cur.execute("SELECT 1;")
                cur.fetchone()
            return True
        except Exception as err:
            broken = True
            logger.error(f"Database ping failed: {err}")
            return False
        finally:
            self.release_connection(conn, is_pg, broken=broken)

    def query(self, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        conn, is_pg = self.get_connection()
        broken = False
        try:
            if is_pg:
                pg_sql = sql.replace("?", "%s")
                with conn.cursor(cursor_factory=psycopg2_extras.RealDictCursor) as cur:
                    cur.execute(pg_sql, params)
                    if cur.description is not None:
                        rows = cur.fetchall()
                        return [dict(row) for row in rows]
                    return []
            else:
                cur = conn.cursor()
                cur.execute(sql, params)
                if cur.description is not None:
                    rows = cur.fetchall()
                    return [dict(row) for row in rows]
                return []
        except Exception:
            if is_pg and conn.closed:
                broken = True
            raise
        finally:
            self.release_connection(conn, is_pg, broken=broken)

    def query_one(self, sql: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params: tuple = ()) -> int:
        """Executes INSERT/UPDATE/DELETE and returns lastrowid or affected rows."""
        conn, is_pg = self.get_connection()
        broken = False
        try:
            if is_pg:
                pg_sql = sql.replace("?", "%s")
                has_insert = pg_sql.strip().upper().startswith("INSERT INTO")
                has_returning = "RETURNING" in pg_sql.upper()
                if has_insert and not has_returning:
                    pg_sql = pg_sql.rstrip().rstrip(";") + " RETURNING id;"

                with conn.cursor() as cur:
                    cur.execute(pg_sql, params)
                    if has_insert and cur.description:
                        row = cur.fetchone()
                        return row[0] if row else cur.rowcount
                    return cur.rowcount
            else:
                cur = conn.cursor()
                cur.execute(sql, params)
                conn.commit()
                return cur.lastrowid or cur.rowcount
        except Exception:
            if is_pg and conn.closed:
                broken = True
            raise
        finally:
            self.release_connection(conn, is_pg, broken=broken)

    def execute_many(self, sql: str, param_list: List[tuple]):
        conn, is_pg = self.get_connection()
        broken = False
        try:
            if is_pg:
                pg_sql = sql.replace("?", "%s")
                with conn.cursor() as cur:
                    cur.executemany(pg_sql, param_list)
            else:
                cur = conn.cursor()
                cur.executemany(sql, param_list)
                conn.commit()
        except Exception:
            if is_pg and conn.closed:
                broken = True
            raise
        finally:
            self.release_connection(conn, is_pg, broken=broken)


class _SQLiteCursorCtx:
    def __init__(self, conn):
        self.conn = conn
        self.cur = None

    def __enter__(self):
        self.cur = self.conn.cursor()
        return self.cur

    def __exit__(self, exc_type, exc, tb):
        if self.cur:
            self.cur.close()


db = DatabaseManager()


def init_db():
    """Initializes tables and constraints."""
    if db.is_postgres:
        schema_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "schema.sql")
        if os.path.exists(schema_path):
            with open(schema_path, "r", encoding="utf-8") as f:
                schema_sql = f.read()
            conn, is_pg = db.get_connection()
            try:
                with conn.cursor() as cur:
                    cur.execute(schema_sql)
                    # Non-destructive column migrations for existing PostgreSQL DBs
                    cur.execute("ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS custom_role_id INTEGER;")
                    cur.execute("ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS custom_target_role VARCHAR(150);")
                    cur.execute("ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS is_custom_role BOOLEAN DEFAULT FALSE;")
                    cur.execute("ALTER TABLE skill_gap_analyses ADD COLUMN IF NOT EXISTS custom_role_id INTEGER;")
                    cur.execute("ALTER TABLE skill_gap_analyses ADD COLUMN IF NOT EXISTS custom_role_title VARCHAR(150);")
                    cur.execute("ALTER TABLE roadmaps ADD COLUMN IF NOT EXISTS custom_role_id INTEGER;")
                    cur.execute("ALTER TABLE roadmaps ADD COLUMN IF NOT EXISTS custom_role_title VARCHAR(150);")
                logger.info("PostgreSQL schema successfully initialized.")
            finally:
                db.release_connection(conn, is_pg)
    else:
        # SQLite schema initialization
        conn, _ = db.get_connection()
        try:
            cur = conn.cursor()
            cur.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                role TEXT DEFAULT 'student',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS student_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE REFERENCES users(id) ON DELETE CASCADE,
                college_name TEXT NOT NULL,
                degree TEXT NOT NULL,
                branch TEXT NOT NULL,
                current_academic_year TEXT NOT NULL,
                graduation_year INTEGER NOT NULL,
                target_career_id INTEGER,
                custom_role_id INTEGER,
                custom_target_role TEXT,
                is_custom_role INTEGER DEFAULT 0,
                bio TEXT,
                github_url TEXT,
                linkedin_url TEXT,
                available_hours_per_week INTEGER DEFAULT 15,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS skills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                category TEXT NOT NULL,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS student_skills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                skill_id INTEGER REFERENCES skills(id) ON DELETE CASCADE,
                rating REAL NOT NULL,
                proficiency_level TEXT,
                verified INTEGER DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, skill_id)
            );

            CREATE TABLE IF NOT EXISTS career_paths (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT UNIQUE NOT NULL,
                slug TEXT UNIQUE NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                industry_expectations TEXT NOT NULL,
                average_salary_range TEXT,
                demand_level TEXT DEFAULT 'High',
                icon_name TEXT DEFAULT 'Briefcase',
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS career_required_skills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                career_id INTEGER REFERENCES career_paths(id) ON DELETE CASCADE,
                skill_id INTEGER REFERENCES skills(id) ON DELETE CASCADE,
                required_level REAL NOT NULL,
                importance TEXT DEFAULT 'Required',
                UNIQUE(career_id, skill_id)
            );

            CREATE TABLE IF NOT EXISTS skill_gap_analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                career_id INTEGER REFERENCES career_paths(id) ON DELETE CASCADE,
                custom_role_id INTEGER,
                custom_role_title TEXT,
                overall_readiness_score REAL NOT NULL,
                summary TEXT,
                strength_analysis TEXT,
                weakness_analysis TEXT,
                gaps_breakdown TEXT,
                recommended_sequence TEXT,
                ai_generated INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS roadmaps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                career_id INTEGER REFERENCES career_paths(id) ON DELETE CASCADE,
                custom_role_id INTEGER,
                custom_role_title TEXT,
                title TEXT NOT NULL,
                overview TEXT,
                estimated_duration_weeks INTEGER DEFAULT 16,
                is_active INTEGER DEFAULT 1,
                ai_generated INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS roadmap_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                roadmap_id INTEGER REFERENCES roadmaps(id) ON DELETE CASCADE,
                phase_number INTEGER NOT NULL,
                phase_title TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                week_number INTEGER DEFAULT 1,
                estimated_hours REAL DEFAULT 5.0,
                is_completed INTEGER DEFAULT 0,
                completed_at TIMESTAMP,
                skill_id INTEGER REFERENCES skills(id) ON DELETE SET NULL,
                order_index INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS learning_resources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                skill_id INTEGER REFERENCES skills(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                description TEXT,
                resource_type TEXT,
                url TEXT NOT NULL,
                difficulty TEXT,
                estimated_duration TEXT,
                is_verified INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS project_recommendations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                career_id INTEGER REFERENCES career_paths(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                difficulty TEXT,
                description TEXT NOT NULL,
                technologies_required TEXT,
                learning_outcomes TEXT,
                github_starter_url TEXT,
                estimated_hours INTEGER DEFAULT 20,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS assessments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                skill_id INTEGER REFERENCES skills(id) ON DELETE CASCADE,
                question TEXT NOT NULL,
                options TEXT NOT NULL,
                correct_option_index INTEGER NOT NULL,
                difficulty TEXT DEFAULT 'Intermediate',
                explanation TEXT
            );

            CREATE TABLE IF NOT EXISTS assessment_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                skill_id INTEGER REFERENCES skills(id) ON DELETE CASCADE,
                score REAL NOT NULL,
                total_questions INTEGER NOT NULL,
                correct_answers INTEGER NOT NULL,
                calculated_rating REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS progress_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                action_type TEXT NOT NULL,
                description TEXT NOT NULL,
                metrics TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS anonymous_resource_searches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                visitor_id TEXT UNIQUE NOT NULL,
                search_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_search_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS user_custom_roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                role_title TEXT NOT NULL,
                category TEXT DEFAULT 'Custom Career Track',
                description TEXT,
                industry_expectations TEXT,
                average_salary_range TEXT,
                demand_level TEXT DEFAULT 'High',
                required_skills TEXT,
                tools_and_technologies TEXT,
                projects TEXT,
                resources TEXT,
                ai_provider TEXT,
                ai_generated INTEGER DEFAULT 0,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """)
            # Non-destructive column migrations for existing SQLite databases
            sqlite_migrations = [
                ("student_profiles", "custom_role_id", "INTEGER"),
                ("student_profiles", "custom_target_role", "TEXT"),
                ("student_profiles", "is_custom_role", "INTEGER DEFAULT 0"),
                ("skill_gap_analyses", "custom_role_id", "INTEGER"),
                ("skill_gap_analyses", "custom_role_title", "TEXT"),
                ("roadmaps", "custom_role_id", "INTEGER"),
                ("roadmaps", "custom_role_title", "TEXT"),
            ]
            for table_name, col_name, col_type in sqlite_migrations:
                cur.execute(f"PRAGMA table_info({table_name});")
                existing_cols = {row[1] for row in cur.fetchall()}
                if col_name not in existing_cols:
                    cur.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type};")
                    logger.info(f"Migrated SQLite table '{table_name}' adding column '{col_name}'.")
            conn.commit()
            logger.info("SQLite database schema initialized successfully.")
        finally:
            conn.close()
