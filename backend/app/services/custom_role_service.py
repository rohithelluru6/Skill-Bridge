import json
import logging
import re
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.database import db
from app.services.ai_service import call_gemini_api, call_openai_api

logger = logging.getLogger("skillbridge.custom_role")

STOP_WORDS = {
    "a", "an", "the", "and", "or", "of", "for", "in", "to", "with",
    "senior", "junior", "lead", "principal", "associate", "entry",
    "level", "intern", "specialist", "professional", "expert", "role"
}


def validate_role_title(raw_title: str) -> str:
    """Validates and normalizes a user-entered custom career role title."""
    cleaned = re.sub(r"\s+", " ", (raw_title or "").strip())
    if not cleaned:
        raise ValueError("Career role cannot be empty.")
    if len(cleaned) < 2:
        raise ValueError("Career role must be at least 2 characters long.")
    if len(cleaned) > 100:
        raise ValueError("Career role must be 100 characters or fewer.")
    if not re.search(r"[A-Za-z]", cleaned):
        raise ValueError("Please enter a valid career role name containing letters.")
    return cleaned


def _extract_json_dict(raw_text: str) -> Optional[Dict[str, Any]]:
    """Extracts and parses JSON object from LLM response text."""
    if not raw_text:
        return None
    text = raw_text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", text)
        if match:
            try:
                parsed = json.loads(match.group(0))
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
    return None


def _normalize_category(raw_category: Optional[str]) -> str:
    val = (raw_category or "").strip().lower()
    if any(k in val for k in ("soft", "professional", "interpersonal", "communication", "leadership")):
        return "Professional"
    if any(k in val for k in ("tool", "platform", "software")):
        return "Tools"
    return "Technical"


def _normalize_importance(raw_imp: Optional[str]) -> str:
    val = (raw_imp or "").strip().lower()
    if "bonus" in val or "optional" in val or "nice" in val:
        return "Bonus"
    if "prefer" in val or "good" in val:
        return "Preferred"
    return "Required"


def _normalize_difficulty(raw_diff: Optional[str]) -> str:
    val = (raw_diff or "").strip().lower()
    if "adv" in val:
        return "Advanced"
    if "inter" in val:
        return "Intermediate"
    return "Beginner"


def _safe_https_url(raw_url: Optional[str], fallback_query: str) -> str:
    url = (raw_url or "").strip()
    if url.startswith("https://") or url.startswith("http://"):
        return url
    encoded = urllib.parse.quote_plus(fallback_query)
    return f"https://www.google.com/search?q={encoded}"


def _ensure_skill_in_catalog(name: str, category: str, description: str = "") -> int:
    """Finds skill case-insensitively in master catalog, or inserts it."""
    clean_name = re.sub(r"\s+", " ", (name or "").strip())[:100]
    existing = db.query_one("SELECT id FROM skills WHERE LOWER(name) = LOWER(?)", (clean_name,))
    if existing:
        return existing["id"]
    norm_cat = _normalize_category(category)
    return db.execute(
        "INSERT INTO skills (name, category, description) VALUES (?, ?, ?)",
        (clean_name, norm_cat, (description or f"Core competency: {clean_name}")[:500]),
    )


def _tokenize(text: str) -> set:
    tokens = re.findall(r"[a-zA-Z0-9+#]+", (text or "").lower())
    return {t for t in tokens if len(t) >= 2 and t not in STOP_WORDS}


def _synthesize_dynamic_fallback_role(
    user_id: int,
    role_title: str,
    branch: str,
    academic_year: str,
) -> Dict[str, Any]:
    """
    Transparent, database-driven dynamic fallback when no external LLM API key
    is configured or an LLM call fails. Never uses hardcoded per-role dictionaries;
    instead scores existing DB careers/skills/resources against the entered role title.
    """
    role_tokens = _tokenize(role_title)
    encoded_role = urllib.parse.quote_plus(role_title)

    # 1. Score existing DB career_paths dynamically by token overlap
    db_careers = db.query("SELECT * FROM career_paths WHERE is_active = TRUE")
    scored_careers: List[Tuple[float, Dict[str, Any]]] = []
    for c in db_careers:
        corpus = f"{c.get('title', '')} {c.get('category', '')} {c.get('description', '')} {c.get('industry_expectations', '')}"
        c_tokens = _tokenize(corpus)
        overlap = len(role_tokens & c_tokens)
        # Boost direct title/substring overlap
        title_tokens = _tokenize(c.get("title", ""))
        title_overlap = len(role_tokens & title_tokens)
        score = overlap + (title_overlap * 3.0)
        scored_careers.append((score, c))

    scored_careers.sort(key=lambda x: x[0], reverse=True)
    top_matches = [c for s, c in scored_careers if s > 0][:2]
    matched_career_ids = [c["id"] for c in top_matches]

    # 2. Extract skills dynamically from matched DB careers + direct skill name matches
    selected_skills_map: Dict[str, Dict[str, Any]] = {}
    all_db_skills = db.query("SELECT * FROM skills")

    for sk in all_db_skills:
        sk_tokens = _tokenize(f"{sk.get('name', '')} {sk.get('description', '')}")
        if role_tokens and (role_tokens & sk_tokens):
            key = sk["name"].lower()
            selected_skills_map[key] = {
                "skill_id": sk["id"],
                "name": sk["name"],
                "category": _normalize_category(sk.get("category")),
                "description": sk.get("description") or f"Directly relevant competency for {role_title}.",
                "required_level": 4.5,
                "importance": "Required",
            }

    if matched_career_ids:
        placeholders = ",".join("?" for _ in matched_career_ids)
        rel_rows = db.query(
            f"""
            SELECT crs.skill_id, crs.required_level, crs.importance,
                   s.name, s.category, s.description
            FROM career_required_skills crs
            JOIN skills s ON crs.skill_id = s.id
            WHERE crs.career_id IN ({placeholders})
            ORDER BY crs.required_level DESC
            """,
            tuple(matched_career_ids),
        )
        for row in rel_rows:
            key = row["name"].lower()
            if key not in selected_skills_map and len(selected_skills_map) < 10:
                selected_skills_map[key] = {
                    "skill_id": row["skill_id"],
                    "name": row["name"],
                    "category": _normalize_category(row.get("category")),
                    "description": row.get("description") or f"Industry competency aligned with {role_title}.",
                    "required_level": float(row["required_level"]),
                    "importance": _normalize_importance(row.get("importance")),
                }

    # Ensure role always includes domain-specific baseline competency if tokens had zero catalog overlap
    if len([s for s in selected_skills_map.values() if s["category"] != "Professional"]) < 4:
        core_label = f"{role_title} Fundamentals"
        core_id = _ensure_skill_in_catalog(
            core_label,
            "Technical",
            f"Core principles, domain theory, and practical workflows for {role_title}.",
        )
        selected_skills_map[core_label.lower()] = {
            "skill_id": core_id,
            "name": core_label,
            "category": "Technical",
            "description": f"Core principles, domain theory, and practical workflows for {role_title}.",
            "required_level": 4.5,
            "importance": "Required",
        }
        applied_label = f"Applied {role_title} Systems"
        applied_id = _ensure_skill_in_catalog(
            applied_label,
            "Technical",
            f"Hands-on system design, tooling, and real-world execution for {role_title}.",
        )
        selected_skills_map[applied_label.lower()] = {
            "skill_id": applied_id,
            "name": applied_label,
            "category": "Technical",
            "description": f"Hands-on system design, tooling, and real-world execution for {role_title}.",
            "required_level": 4.0,
            "importance": "Required",
        }
        # Fill remaining from catalog technical skills (excluding duplicates)
        for sk in all_db_skills:
            if sk["category"] == "Technical" and sk["name"].lower() not in selected_skills_map:
                if len([s for s in selected_skills_map.values() if s["category"] != "Professional"]) >= 6:
                    break
                selected_skills_map[sk["name"].lower()] = {
                    "skill_id": sk["id"],
                    "name": sk["name"],
                    "category": "Technical",
                    "description": sk.get("description") or f"Supporting engineering skill for {role_title}.",
                    "required_level": 3.5,
                    "importance": "Preferred",
                }

    # Ensure at least 2 Professional / Soft skills from DB catalog
    prof_count = len([s for s in selected_skills_map.values() if s["category"] == "Professional"])
    for sk in all_db_skills:
        if prof_count >= 3:
            break
        if sk.get("category") == "Professional" and sk["name"].lower() not in selected_skills_map:
            selected_skills_map[sk["name"].lower()] = {
                "skill_id": sk["id"],
                "name": sk["name"],
                "category": "Professional",
                "description": sk.get("description") or f"Essential soft skill for {role_title}.",
                "required_level": 4.0,
                "importance": "Required" if prof_count < 2 else "Preferred",
            }
            prof_count += 1

    required_skills = list(selected_skills_map.values())[:10]
    tech_names = [s["name"] for s in required_skills if s["category"] != "Professional"]
    tools_list = tech_names[:6] if tech_names else [role_title]

    # 3. Dynamic tiered projects built from extracted skills & entered role title
    top_stack = tech_names[:3] if tech_names else [role_title, "Git"]
    mid_stack = tech_names[:4] if tech_names else [role_title, "SQL", "Git"]
    adv_stack = tech_names[:5] if tech_names else [role_title, "System Design", "Cloud Computing"]

    projects = [
        {
            "id": 1,
            "title": f"{role_title} Foundations Starter Lab",
            "difficulty": "Beginner",
            "description": f"Build a clean, documented starter project applying core {role_title} principles and foundational workflows tailored for {branch} students.",
            "technologies_required": top_stack,
            "learning_outcomes": [
                f"Core mental models and fundamentals for {role_title}",
                "Clean code organization, documentation, and version control",
                "End-to-end validation with sample inputs and test cases",
            ],
            "github_starter_url": f"https://github.com/search?q={encoded_role}+starter+project&type=repositories",
            "estimated_hours": 18,
        },
        {
            "id": 2,
            "title": f"Interactive {role_title} Workflow Application",
            "difficulty": "Intermediate",
            "description": f"Develop a modular, real-world application integrating core {role_title} components, structured data handling, and automated testing.",
            "technologies_required": mid_stack,
            "learning_outcomes": [
                f"Practical integration of key {role_title} skills into a working system",
                "Error handling, modularity, and performance profiling",
                "Portfolio-ready README with architecture diagrams",
            ],
            "github_starter_url": f"https://github.com/search?q={encoded_role}+project&type=repositories",
            "estimated_hours": 35,
        },
        {
            "id": 3,
            "title": f"Production-Grade {role_title} Capstone System",
            "difficulty": "Advanced",
            "description": f"Architect, benchmark, and deploy an industry-level {role_title} capstone solving a measurable real-world engineering challenge.",
            "technologies_required": adv_stack,
            "learning_outcomes": [
                "Production architecture trade-offs and scalability analysis",
                "Automated verification, monitoring, and deployment pipeline",
                f"Recruiter-ready case study demonstrating {role_title} mastery",
            ],
            "github_starter_url": f"https://github.com/search?q={encoded_role}+capstone&type=repositories",
            "estimated_hours": 55,
        },
    ]

    # 4. Pull verified DB resources matching extracted skills, plus role-specific authoritative search links
    skill_ids = [s["skill_id"] for s in required_skills if s.get("skill_id")]
    resources: List[Dict[str, Any]] = []
    if skill_ids:
        placeholders = ",".join("?" for _ in skill_ids)
        db_res = db.query(
            f"""
            SELECT lr.*, s.name as skill_name, s.category as skill_category
            FROM learning_resources lr
            JOIN skills s ON lr.skill_id = s.id
            WHERE lr.skill_id IN ({placeholders})
            ORDER BY lr.difficulty ASC
            LIMIT 4
            """,
            tuple(skill_ids),
        )
        for r in db_res:
            resources.append({
                "id": r["id"],
                "skill_id": r["skill_id"],
                "skill_name": r["skill_name"],
                "skill_category": r.get("skill_category", "Technical"),
                "title": r["title"],
                "platform": r.get("resource_type") or "Verified Catalog",
                "description": r["description"],
                "resource_type": r["resource_type"],
                "url": r["url"],
                "difficulty": r["difficulty"],
                "estimated_duration": r["estimated_duration"],
                "is_verified": 1,
                "why_recommended": f"Directly builds {r['skill_name']}, a key competency for {role_title}.",
            })

    # Always append targeted learning discovery links for the exact entered custom role
    resources.extend([
        {
            "id": f"custom-course-{encoded_role[:12]}",
            "skill_name": role_title,
            "skill_category": "Technical",
            "title": f"{role_title} Complete Learning Path & Courses",
            "platform": "Coursera",
            "description": f"Explore structured, university-backed courses and specializations tailored specifically for aspiring {role_title} professionals.",
            "resource_type": "Free Online Course",
            "url": f"https://www.coursera.org/search?query={encoded_role}",
            "difficulty": "Beginner",
            "estimated_duration": "Self-paced",
            "is_verified": 1,
            "why_recommended": f"Structured curriculum covering core foundations and credentials for {role_title}.",
        },
        {
            "id": f"custom-video-{encoded_role[:12]}",
            "skill_name": role_title,
            "skill_category": "Technical",
            "title": f"{role_title} Full Roadmap & Hands-On Tutorials",
            "platform": "YouTube",
            "description": f"Curated video tutorials, project walkthroughs, and career guides for transitioning from {branch} into {role_title}.",
            "resource_type": "Practice Platform",
            "url": f"https://www.youtube.com/results?search_query={encoded_role}+full+course+roadmap",
            "difficulty": "Intermediate",
            "estimated_duration": "Self-paced",
            "is_verified": 1,
            "why_recommended": f"Visual hands-on walkthroughs to accelerate practical fluency in {role_title}.",
        },
        {
            "id": f"custom-articles-{encoded_role[:12]}",
            "skill_name": role_title,
            "skill_category": "Technical",
            "title": f"{role_title} Technical Guides & Interview Prep",
            "platform": "GeeksforGeeks",
            "description": f"In-depth engineering articles, system concepts, and interview preparation topics focused on {role_title}.",
            "resource_type": "Official Documentation",
            "url": f"https://www.geeksforgeeks.org/search/?q={encoded_role}",
            "difficulty": "Intermediate",
            "estimated_duration": "Self-paced",
            "is_verified": 1,
            "why_recommended": f"Practical reference material and problem breakdowns aligned with {role_title} interviews.",
        },
    ])

    matched_note = (
        f"Benchmarked dynamically using Skill Bridge's closest catalog track ({top_matches[0]['title']}) plus role-keyword skill matching."
        if top_matches
        else f"Generated dynamically from your entered role title and Skill Bridge's skill catalog."
    )

    return {
        "role_title": role_title,
        "category": "Custom Career Track",
        "description": (
            f"Personalized career blueprint for {role_title}, calibrated for a {academic_year} {branch} student. "
            f"{matched_note} Configure GEMINI_API_KEY or OPENAI_API_KEY in backend/.env for live LLM-generated role intelligence."
        ),
        "industry_expectations": (
            f"Employers hiring for {role_title} evaluate hands-on portfolio projects, core technical depth across "
            f"{', '.join(tech_names[:4]) if tech_names else role_title}, collaborative engineering practices, and clear problem-solving communication."
        ),
        "average_salary_range": "Varies by region & experience",
        "demand_level": "Dynamic / Emerging",
        "required_skills": required_skills,
        "tools_and_technologies": tools_list,
        "projects": projects,
        "resources": resources[:8],
        "ai_provider": "Dynamic Fallback Engine (Set GEMINI_API_KEY or OPENAI_API_KEY for Live LLM)",
        "ai_generated": False,
    }


def _normalize_ai_role_payload(parsed: Dict[str, Any], role_title: str, provider_name: str) -> Dict[str, Any]:
    """Validates and normalizes LLM-generated custom role JSON and registers skills in DB."""
    encoded_role = urllib.parse.quote_plus(role_title)

    raw_skills = parsed.get("required_skills") or []
    required_skills: List[Dict[str, Any]] = []
    seen_names = set()
    for sk in raw_skills:
        if not isinstance(sk, dict) or not sk.get("name"):
            continue
        name = re.sub(r"\s+", " ", str(sk["name"]).strip())[:100]
        if not name or name.lower() in seen_names:
            continue
        seen_names.add(name.lower())
        cat = _normalize_category(sk.get("category"))
        desc = str(sk.get("description") or f"Core skill required for {role_title}.")[:400]
        try:
            lvl = float(sk.get("required_level", 4.0))
        except (TypeError, ValueError):
            lvl = 4.0
        lvl = round(max(1.0, min(5.0, lvl)), 1)
        imp = _normalize_importance(sk.get("importance"))
        skill_id = _ensure_skill_in_catalog(name, cat, desc)
        required_skills.append({
            "skill_id": skill_id,
            "name": name,
            "category": cat,
            "description": desc,
            "required_level": lvl,
            "importance": imp,
        })

    if not required_skills:
        raise ValueError("LLM returned no usable required skills.")

    raw_tools = parsed.get("tools_and_technologies") or []
    tools_list = [str(t).strip() for t in raw_tools if str(t).strip()][:10]

    raw_projects = parsed.get("projects") or []
    projects: List[Dict[str, Any]] = []
    for idx, p in enumerate(raw_projects[:6], start=1):
        if not isinstance(p, dict) or not p.get("title"):
            continue
        techs = p.get("technologies_required") or []
        outcomes = p.get("learning_outcomes") or []
        try:
            hrs = int(p.get("estimated_hours", 25))
        except (TypeError, ValueError):
            hrs = 25
        p_title = str(p["title"]).strip()
        projects.append({
            "id": idx,
            "title": p_title,
            "difficulty": _normalize_difficulty(p.get("difficulty")),
            "description": str(p.get("description") or f"Hands-on {role_title} project."),
            "technologies_required": [str(t).strip() for t in techs if str(t).strip()][:8],
            "learning_outcomes": [str(o).strip() for o in outcomes if str(o).strip()][:6],
            "github_starter_url": _safe_https_url(
                p.get("github_starter_url"), f"{role_title} {p_title} github"
            ),
            "estimated_hours": max(5, min(200, hrs)),
        })

    raw_resources = parsed.get("resources") or []
    resources: List[Dict[str, Any]] = []
    for idx, r in enumerate(raw_resources[:8], start=1):
        if not isinstance(r, dict) or not r.get("title"):
            continue
        r_title = str(r["title"]).strip()
        skill_name = str(r.get("skill_name") or role_title).strip()
        resources.append({
            "id": f"ai-res-{idx}",
            "skill_name": skill_name,
            "skill_category": _normalize_category(r.get("skill_category")),
            "title": r_title,
            "platform": str(r.get("platform") or "Online Learning Platform").strip(),
            "description": str(r.get("description") or f"Recommended resource for {skill_name}."),
            "resource_type": str(r.get("resource_type") or "Free Online Course").strip(),
            "url": _safe_https_url(r.get("url"), f"{skill_name} {r_title}"),
            "difficulty": _normalize_difficulty(r.get("difficulty")),
            "estimated_duration": str(r.get("estimated_duration") or "Self-paced").strip(),
            "is_verified": 1,
            "why_recommended": str(
                r.get("why_recommended") or f"Tailored to strengthen {skill_name} for {role_title}."
            ),
        })

    return {
        "role_title": role_title,
        "category": str(parsed.get("category") or "Custom Career Track").strip()[:100],
        "description": str(
            parsed.get("description") or f"AI-generated career blueprint for {role_title}."
        ),
        "industry_expectations": str(
            parsed.get("industry_expectations")
            or f"Demonstrated hands-on experience, strong technical fundamentals, and real-world projects in {role_title}."
        ),
        "average_salary_range": str(
            parsed.get("average_salary_range") or "Varies by region & experience"
        )[:100],
        "demand_level": str(parsed.get("demand_level") or "High")[:50],
        "required_skills": required_skills[:12],
        "tools_and_technologies": tools_list,
        "projects": projects,
        "resources": resources,
        "ai_provider": provider_name,
        "ai_generated": True,
    }


def format_custom_role_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Formats a DB row from user_custom_roles into a clean API response dict."""
    def _parse_json(val, default):
        if val is None:
            return default
        if isinstance(val, (list, dict)):
            return val
        try:
            return json.loads(val)
        except (TypeError, ValueError):
            return default

    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "role_title": row["role_title"],
        "title": row["role_title"],
        "category": row.get("category") or "Custom Career Track",
        "description": row.get("description") or "",
        "industry_expectations": row.get("industry_expectations") or "",
        "average_salary_range": row.get("average_salary_range") or "Varies by region & experience",
        "demand_level": row.get("demand_level") or "High",
        "icon_name": "Sparkles",
        "is_custom_role": True,
        "required_skills": _parse_json(row.get("required_skills"), []),
        "tools_and_technologies": _parse_json(row.get("tools_and_technologies"), []),
        "projects": _parse_json(row.get("projects"), []),
        "resources": _parse_json(row.get("resources"), []),
        "ai_provider": row.get("ai_provider") or "Dynamic Fallback Engine",
        "ai_generated": bool(row.get("ai_generated")),
        "is_live_ai": bool(row.get("ai_generated")),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def get_active_custom_role(user_id: int, custom_role_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """Fetches a user's active (or specified) custom role record."""
    if custom_role_id:
        row = db.query_one(
            "SELECT * FROM user_custom_roles WHERE id = ? AND user_id = ?",
            (custom_role_id, user_id),
        )
    else:
        row = db.query_one(
            "SELECT * FROM user_custom_roles WHERE user_id = ? AND is_active = TRUE ORDER BY updated_at DESC LIMIT 1",
            (user_id,),
        )
    return format_custom_role_row(row) if row else None


async def generate_and_save_custom_role(
    user_id: int,
    raw_role_title: str,
    force_regenerate: bool = False,
) -> Dict[str, Any]:
    """
    Validates, generates (via live LLM if configured, else dynamic DB-driven fallback),
    persists a per-user custom role profile, and updates student_profiles.
    """
    role_title = validate_role_title(raw_role_title)

    # Check if user already saved this exact role and didn't ask to regenerate
    if not force_regenerate:
        existing = db.query_one(
            "SELECT * FROM user_custom_roles WHERE user_id = ? AND LOWER(role_title) = LOWER(?) ORDER BY updated_at DESC LIMIT 1",
            (user_id, role_title),
        )
        if existing:
            db.execute("UPDATE user_custom_roles SET is_active = FALSE WHERE user_id = ?", (user_id,))
            db.execute(
                "UPDATE user_custom_roles SET is_active = TRUE, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (existing["id"],),
            )
            db.execute(
                """
                UPDATE student_profiles
                SET target_career_id = NULL,
                    custom_role_id = ?,
                    custom_target_role = ?,
                    is_custom_role = TRUE,
                    updated_at = CURRENT_TIMESTAMP
                WHERE user_id = ?
                """,
                (existing["id"], existing["role_title"], user_id),
            )
            db.execute(
                """
                INSERT INTO progress_records (user_id, action_type, description, metrics)
                VALUES (?, 'CUSTOM_ROLE_SELECTED', ?, ?)
                """,
                (
                    user_id,
                    f"Switched to custom target role: {existing['role_title']}",
                    json.dumps({"custom_role_id": existing["id"], "role_title": existing["role_title"]}),
                ),
            )
            return format_custom_role_row(existing)

    # Read student context
    profile = db.query_one(
        "SELECT branch, current_academic_year, degree FROM student_profiles WHERE user_id = ?",
        (user_id,),
    )
    branch = profile.get("branch") if profile else "Engineering"
    academic_year = profile.get("current_academic_year") if profile else "Undergraduate"
    degree = profile.get("degree") if profile else "B.Tech"

    # Attempt live LLM generation
    role_data: Optional[Dict[str, Any]] = None
    has_api_key = bool(settings.GEMINI_API_KEY or settings.OPENAI_API_KEY)

    if has_api_key:
        prompt = f"""
You are a senior engineering career architect. Generate a complete, industry-accurate career profile for the following custom target role entered by a student:

Target Role: "{role_title}"
Student Context: {degree} in {branch} ({academic_year})

Return ONLY a valid JSON object matching this exact schema:
{{
  "category": "Short domain category (e.g., Robotics & Autonomous Systems, AI Architecture, Cloud Infrastructure)",
  "description": "Concise 2-3 sentence overview of what this role does and its impact.",
  "industry_expectations": "2-3 sentences explaining what hiring managers expect from entry-to-mid candidates for this role.",
  "average_salary_range": "Realistic range string (e.g., $90k - $165k / ₹12 - 32 LPA)",
  "demand_level": "Very High" | "High" | "Moderate" | "Emerging",
  "required_skills": [
    {{
      "name": "Skill name (concise)",
      "category": "Technical" | "Professional" | "Tools",
      "description": "1 sentence explaining why it matters for {role_title}",
      "required_level": 4.5,
      "importance": "Required" | "Preferred" | "Bonus"
    }}
  ],
  "tools_and_technologies": ["Tool 1", "Tool 2", "Tool 3", "Tool 4", "Tool 5", "Tool 6"],
  "projects": [
    {{
      "title": "Project title",
      "difficulty": "Beginner" | "Intermediate" | "Advanced",
      "description": "2 sentences describing the project",
      "technologies_required": ["Tech 1", "Tech 2", "Tech 3"],
      "learning_outcomes": ["Outcome 1", "Outcome 2", "Outcome 3"],
      "github_starter_url": "https://github.com/...",
      "estimated_hours": 20
    }}
  ],
  "resources": [
    {{
      "skill_name": "Matching skill name",
      "title": "Resource title",
      "platform": "Official Docs / Coursera / freeCodeCamp / edX / YouTube / GeeksforGeeks / MDN",
      "description": "1-2 sentences",
      "resource_type": "Official Documentation" | "Free Online Course" | "Practice Platform",
      "url": "https://...",
      "difficulty": "Beginner" | "Intermediate" | "Advanced",
      "estimated_duration": "e.g., 20 hours",
      "why_recommended": "1 sentence"
    }}
  ]
}}

Rules:
- Include 9 to 10 required_skills: 6 to 7 Technical/Tools skills AND 2 to 3 Professional (soft) skills.
- Include exactly 3 projects: one Beginner, one Intermediate, one Advanced.
- Include 5 to 6 real, authoritative learning resources (do NOT invent broken URLs; use real domains/docs/course pages).
"""
        raw_text = None
        provider_used = None
        if settings.AI_PROVIDER == "openai" and settings.OPENAI_API_KEY:
            raw_text = await call_openai_api(prompt, timeout=25.0)
            if raw_text:
                provider_used = "OpenAI GPT-4o-mini"
        elif settings.GEMINI_API_KEY:
            raw_text = await call_gemini_api(prompt, timeout=25.0, max_tokens=3072)
            if raw_text:
                provider_used = "Google Gemini 1.5 Flash"
        if not raw_text and settings.OPENAI_API_KEY and provider_used is None:
            raw_text = await call_openai_api(prompt, timeout=25.0)
            if raw_text:
                provider_used = "OpenAI GPT-4o-mini"

        if raw_text and provider_used:
            parsed = _extract_json_dict(raw_text)
            if parsed:
                try:
                    role_data = _normalize_ai_role_payload(parsed, role_title, provider_used)
                except Exception as norm_err:
                    logger.warning(f"Failed to normalize LLM custom role output: {norm_err}")

    # Graceful dynamic fallback when no API key is configured or live LLM call failed
    if not role_data:
        role_data = _synthesize_dynamic_fallback_role(user_id, role_title, branch, academic_year)

    # Persist in user_custom_roles (deactivate prior custom roles for this user)
    db.execute("UPDATE user_custom_roles SET is_active = FALSE WHERE user_id = ?", (user_id,))
    new_id = db.execute(
        """
        INSERT INTO user_custom_roles (
            user_id, role_title, category, description, industry_expectations,
            average_salary_range, demand_level, required_skills, tools_and_technologies,
            projects, resources, ai_provider, ai_generated, is_active
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, TRUE)
        """,
        (
            user_id,
            role_data["role_title"],
            role_data["category"],
            role_data["description"],
            role_data["industry_expectations"],
            role_data["average_salary_range"],
            role_data["demand_level"],
            json.dumps(role_data["required_skills"]),
            json.dumps(role_data["tools_and_technologies"]),
            json.dumps(role_data["projects"]),
            json.dumps(role_data["resources"]),
            role_data["ai_provider"],
            bool(role_data["ai_generated"]),
        ),
    )

    # Update student profile to point to this custom role
    db.execute(
        """
        UPDATE student_profiles
        SET target_career_id = NULL,
            custom_role_id = ?,
            custom_target_role = ?,
            is_custom_role = TRUE,
            updated_at = CURRENT_TIMESTAMP
        WHERE user_id = ?
        """,
        (new_id, role_data["role_title"], user_id),
    )

    # Log progress record
    db.execute(
        """
        INSERT INTO progress_records (user_id, action_type, description, metrics)
        VALUES (?, 'CUSTOM_ROLE_SELECTED', ?, ?)
        """,
        (
            user_id,
            f"Set custom target role: {role_data['role_title']}",
            json.dumps({
                "custom_role_id": new_id,
                "role_title": role_data["role_title"],
                "ai_generated": role_data["ai_generated"],
            }),
        ),
    )

    saved = db.query_one("SELECT * FROM user_custom_roles WHERE id = ?", (new_id,))
    return format_custom_role_row(saved)
