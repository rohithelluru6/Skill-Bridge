import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from app.config import settings
from app.database import init_db, db
from app.seed_data import seed_database, ensure_admin
from app.routes import auth, students, skills, careers, ai, progress, admin

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("skillbridge")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Validate production security settings, initialize schema, and seed master data
    if settings.IS_PRODUCTION and "change_in_production" in settings.JWT_SECRET:
        raise RuntimeError("FATAL: set JWT_SECRET to a long random value in production.")
    logger.info(
        f"Starting Skill Bridge ({settings.ENVIRONMENT}) using "
        f"{'PostgreSQL' if db.is_postgres else 'SQLite'}..."
    )
    init_db()
    logger.info("Checking/seeding initial master data catalog...")
    seed_database()
    ensure_admin()
    logger.info("Skill Bridge backend ready!")
    yield
    logger.info("Shutting down Skill Bridge backend...")

app = FastAPI(
    title="Skill Bridge – AI-Driven Skill Gap Analysis & Career Roadmap API",
    description="RESTful API powering personalized skill gap analysis, career roadmaps, and edtech tools for engineering students.",
    version="1.0.0",
    lifespan=lifespan
)

# CORS configuration (explicit origins + optional Vercel preview deployments)
cors_kwargs = {
    "allow_origins": settings.ALLOWED_ORIGINS,
    "allow_credentials": True,
    "allow_methods": ["*"],
    "allow_headers": ["*"],
}
if settings.ALLOW_VERCEL_PREVIEWS:
    cors_kwargs["allow_origin_regex"] = r"^https://[a-zA-Z0-9-]+\.vercel\.app$"

app.add_middleware(CORSMiddleware, **cors_kwargs)

# Include API Routers
app.include_router(auth.router)
app.include_router(students.router)
app.include_router(skills.router)
app.include_router(careers.router)
app.include_router(ai.router)
app.include_router(progress.router)
app.include_router(admin.router)

@app.get("/api/health")
def health_check():
    db_ok = db.ping()
    payload = {
        "status": "healthy" if db_ok else "degraded",
        "environment": settings.ENVIRONMENT,
        "database_backend": "postgresql" if db.is_postgres else "sqlite",
        "database_connected": db_ok,
        "ai_provider": settings.AI_PROVIDER,
        "has_gemini_key": bool(settings.GEMINI_API_KEY),
        "has_openai_key": bool(settings.OPENAI_API_KEY),
        "demo_accounts": settings.SEED_DEMO_ACCOUNTS,
    }
    if not db_ok:
        return JSONResponse(status_code=503, content=payload)
    return payload

@app.get("/health")
def health_check_root():
    """Alias health check endpoint for hosting platforms."""
    return health_check()

# Check for production client build
client_dist = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "client", "dist")

if os.path.exists(client_dist):
    assets_dir = os.path.join(client_dist, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(request: Request, full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "API endpoint not found"})
        
        # Only serve files that resolve inside the build directory
        root_dir = os.path.realpath(client_dist)
        file_path = os.path.realpath(os.path.join(root_dir, full_path))
        if file_path.startswith(root_dir + os.sep) and os.path.isfile(file_path):
            return FileResponse(file_path)
            
        index_file = os.path.join(client_dist, "index.html")
        return FileResponse(index_file)
else:
    @app.get("/")
    def root():
        return {
            "app": "Skill Bridge API",
            "status": "online",
            "docs_url": "/docs",
            "version": "1.0.0"
        }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=True)
