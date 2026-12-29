import json
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends, Request, Query
from app.database import db
from app.auth.dependencies import get_current_user, get_optional_current_user
from app.models.schemas import (
    GapAnalysisRequest,
    RoadmapGenerateRequest,
    ResourceRecommendRequest,
    ResourceSearchRequest
)
from app.services.ai_service import analyze_skill_gap_ai, generate_career_roadmap_ai
from app.services.resource_search_service import search_learning_resources_ai

router = APIRouter(prefix="/api/ai", tags=["AI & Recommendations"])

def _resolve_active_role(user_id: int, career_id: Optional[int] = None, custom_role_id: Optional[int] = None):
    """Returns (career_id, custom_role_id, hours_per_week) for the user's requested or saved target role."""
    profile = db.query_one(
        "SELECT target_career_id, custom_role_id, is_custom_role, available_hours_per_week FROM student_profiles WHERE user_id = ?",
        (user_id,),
    )
    hours = (profile.get("available_hours_per_week") if profile else 15) or 15

    if custom_role_id:
        return None, custom_role_id, hours
    if career_id:
        return career_id, None, hours

    if profile and profile.get("is_custom_role") and profile.get("custom_role_id"):
        return None, profile["custom_role_id"], hours
    if profile and profile.get("target_career_id"):
        return profile["target_career_id"], None, hours

    first_career = db.query_one("SELECT id FROM career_paths ORDER BY id ASC LIMIT 1")
    if first_career:
        return first_career["id"], None, hours
    return None, None, hours


@router.post("/skill-gap-analysis")
async def get_skill_gap_analysis(req: GapAnalysisRequest, current_user: dict = Depends(get_current_user)):
    """Computes AI-assisted skill gap analysis for the user's predefined or custom target role."""
    user_id = current_user["id"]
    career_id, custom_role_id, _ = _resolve_active_role(user_id, req.career_id, req.custom_role_id)

    if not career_id and not custom_role_id:
        raise HTTPException(status_code=400, detail="No target career role available.")

    result = await analyze_skill_gap_ai(user_id, career_id=career_id, custom_role_id=custom_role_id)
    return result

@router.post("/generate-roadmap")
async def generate_career_roadmap(req: RoadmapGenerateRequest, current_user: dict = Depends(get_current_user)):
    """Generates an actionable 5-phase personalized learning roadmap for predefined or custom roles."""
    user_id = current_user["id"]
    career_id, custom_role_id, profile_hours = _resolve_active_role(user_id, req.career_id, req.custom_role_id)
    hours = req.available_hours_per_week or profile_hours or 15

    if not career_id and not custom_role_id:
        raise HTTPException(status_code=400, detail="No target career role available.")

    # Check if active roadmap already exists for THIS role and user did not request force_regenerate
    if not req.force_regenerate:
        if custom_role_id:
            existing = db.query_one(
                "SELECT * FROM roadmaps WHERE user_id = ? AND custom_role_id = ? AND is_active = TRUE",
                (user_id, custom_role_id),
            )
        else:
            existing = db.query_one(
                "SELECT * FROM roadmaps WHERE user_id = ? AND career_id = ? AND (custom_role_id IS NULL) AND is_active = TRUE",
                (user_id, career_id),
            )
        if existing:
            tasks = db.query("SELECT * FROM roadmap_tasks WHERE roadmap_id = ? ORDER BY phase_number ASC, order_index ASC", (existing["id"],))
            phases_map = {}
            for t in tasks:
                p_num = t["phase_number"]
                if p_num not in phases_map:
                    phases_map[p_num] = {
                        "phase_number": p_num,
                        "phase_title": t["phase_title"],
                        "tasks": []
                    }
                phases_map[p_num]["tasks"].append(t)

            completed = sum(1 for t in tasks if t["is_completed"])
            total = len(tasks)
            pct = round((completed / total * 100), 1) if total > 0 else 0.0

            if custom_role_id:
                c_row = db.query_one("SELECT role_title, ai_provider, ai_generated FROM user_custom_roles WHERE id = ?", (custom_role_id,))
                role_title = c_row["role_title"] if c_row else (existing.get("custom_role_title") or "Custom Role")
                ai_provider = c_row.get("ai_provider") if c_row else None
                is_live_ai = bool(c_row and c_row.get("ai_generated"))
            else:
                career = db.query_one("SELECT title FROM career_paths WHERE id = ?", (career_id,))
                role_title = career["title"] if career else "Career Path"
                ai_provider = "Built-in Rule-Based Engine (Demo Mode)" if not existing.get("ai_generated") else "Live AI LLM Engine"
                is_live_ai = bool(existing.get("ai_generated"))

            return {
                "roadmap_id": existing["id"],
                "career_id": career_id,
                "custom_role_id": custom_role_id,
                "is_custom_role": bool(custom_role_id),
                "career_title": role_title,
                "title": existing["title"],
                "overview": existing["overview"],
                "estimated_duration_weeks": existing["estimated_duration_weeks"],
                "phases": list(phases_map.values()),
                "total_tasks": total,
                "completed_tasks": completed,
                "progress_percentage": pct,
                "ai_provider": ai_provider,
                "is_live_ai": is_live_ai,
                "is_cached": True
            }

    roadmap = await generate_career_roadmap_ai(
        user_id,
        career_id=career_id,
        available_hours=hours,
        custom_role_id=custom_role_id,
    )
    return roadmap

@router.post("/recommend-resources")
def recommend_resources(req: ResourceRecommendRequest, current_user: dict = Depends(get_current_user)):
    """Recommends vetted learning materials for curriculum skills and custom target roles."""
    user_id = current_user["id"]
    skill_ids = req.skill_ids
    career_id, custom_role_id, _ = _resolve_active_role(user_id, req.career_id, req.custom_role_id)

    # Identify target career gap skill IDs
    gap_skill_ids = []
    custom_resources = []

    if custom_role_id:
        custom_row = db.query_one(
            "SELECT * FROM user_custom_roles WHERE id = ? AND user_id = ?",
            (custom_role_id, user_id),
        )
        if custom_row:
            req_skills = (
                json.loads(custom_row["required_skills"])
                if isinstance(custom_row.get("required_skills"), str)
                else (custom_row.get("required_skills") or [])
            )
            custom_res_raw = (
                json.loads(custom_row["resources"])
                if isinstance(custom_row.get("resources"), str)
                else (custom_row.get("resources") or [])
            )
            student_rows = db.query(
                "SELECT skill_id, rating FROM student_skills WHERE user_id = ?",
                (user_id,),
            )
            rating_map = {r["skill_id"]: float(r["rating"]) for r in student_rows}
            for s in req_skills:
                sid = s.get("skill_id")
                req_lvl = float(s.get("required_level", 4.0))
                if sid and rating_map.get(sid, 0.0) < req_lvl:
                    gap_skill_ids.append(sid)
            for idx, r in enumerate(custom_res_raw, start=1):
                custom_resources.append({
                    "id": r.get("id") or f"custom-{custom_role_id}-{idx}",
                    "skill_id": r.get("skill_id"),
                    "skill_name": r.get("skill_name") or custom_row["role_title"],
                    "skill_category": r.get("skill_category") or "Technical",
                    "title": r.get("title"),
                    "description": r.get("description"),
                    "resource_type": r.get("resource_type") or "Free Online Course",
                    "url": r.get("url"),
                    "difficulty": r.get("difficulty") or "Intermediate",
                    "estimated_duration": r.get("estimated_duration") or "Self-paced",
                    "platform": r.get("platform"),
                    "why_recommended": r.get("why_recommended"),
                    "is_verified": 1,
                    "is_gap_skill": True,
                    "is_custom_role_resource": True,
                })
    elif career_id:
        gap_skills = db.query("""
            SELECT crs.skill_id
            FROM career_required_skills crs
            LEFT JOIN student_skills ss ON crs.skill_id = ss.skill_id AND ss.user_id = ?
            WHERE crs.career_id = ? AND (ss.rating IS NULL OR ss.rating < crs.required_level)
            ORDER BY crs.required_level DESC
        """, (user_id, career_id))
        gap_skill_ids = [row["skill_id"] for row in gap_skills]

    # Fetch catalog resources
    if skill_ids:
        placeholders = ','.join('?' for _ in skill_ids)
        catalog_resources = db.query(f"""
            SELECT lr.*, s.name as skill_name, s.category as skill_category
            FROM learning_resources lr
            JOIN skills s ON lr.skill_id = s.id
            WHERE lr.skill_id IN ({placeholders})
            ORDER BY lr.difficulty ASC, s.name ASC
        """, tuple(skill_ids))
    else:
        catalog_resources = db.query("""
            SELECT lr.*, s.name as skill_name, s.category as skill_category
            FROM learning_resources lr
            JOIN skills s ON lr.skill_id = s.id
            ORDER BY s.name ASC, lr.difficulty ASC
        """)

    for r in catalog_resources:
        r["is_gap_skill"] = r["skill_id"] in gap_skill_ids

    catalog_resources.sort(key=lambda x: (not x.get("is_gap_skill", False), x.get("skill_name", ""), x.get("difficulty", "")))

    # Deduplicate by URL when merging custom role resources first
    seen_urls = set()
    merged = []
    for r in custom_resources + catalog_resources:
        u = (r.get("url") or "").strip().lower()
        if u and u in seen_urls:
            continue
        if u:
            seen_urls.add(u)
        merged.append(r)

    return {
        "resources": merged,
        "evaluated_skills_count": len(merged),
        "gap_skills_count": len(gap_skill_ids),
        "is_custom_role": bool(custom_role_id),
    }


@router.get("/search-resources/status")
async def get_resource_search_status(
    visitor_id: Optional[str] = Query(None),
    current_user: Optional[dict] = Depends(get_optional_current_user)
):
    """
    Checks if the visitor has free AI searches remaining.
    Authenticated users enjoy unlimited searches.
    Anonymous users have 1 free search, tracked in the database.
    """
    if current_user:
        return {
            "authenticated": True,
            "search_count": 0,
            "remaining_searches": 999,
            "limit_reached": False,
            "message": "Authenticated student - unlimited AI resource searches."
        }

    clean_visitor_id = (visitor_id or "").strip()
    if not clean_visitor_id:
        return {
            "authenticated": False,
            "search_count": 0,
            "remaining_searches": 1,
            "limit_reached": False,
            "message": "1 free AI resource search available."
        }

    record = db.query_one(
        "SELECT search_count FROM anonymous_resource_searches WHERE visitor_id = ?",
        (clean_visitor_id,)
    )
    count = record["search_count"] if record else 0
    limit_reached = count >= 1

    return {
        "authenticated": False,
        "search_count": count,
        "remaining_searches": max(0, 1 - count),
        "limit_reached": limit_reached,
        "message": (
            "Your free AI resource search has been used! Register or log in to Skill Bridge to unlock unlimited access to personalized learning resources."
            if limit_reached
            else "1 free AI resource search available."
        )
    }


@router.post("/search-resources")
async def search_resources(
    req: ResourceSearchRequest,
    request: Request,
    current_user: Optional[dict] = Depends(get_optional_current_user)
):
    """
    AI-powered learning resource search.
    - Authenticated users: unlimited searches.
    - Unregistered / anonymous visitors: exactly ONE free search tracked in database.
    - If anonymous visitor exceeds 1 search: rejected with 403 Forbidden.
    """
    if not req.skill or not req.skill.strip():
        raise HTTPException(status_code=400, detail="Skill is required to search learning resources.")

    visitor_id = (req.visitor_id or "").strip()
    if not visitor_id:
        # Fallback to header or client IP
        visitor_id = request.headers.get("x-visitor-id") or (request.client.host if request.client else "unknown_visitor")

    # If unauthenticated, enforce strict 1-time search limit via database
    if not current_user:
        record = db.query_one(
            "SELECT search_count FROM anonymous_resource_searches WHERE visitor_id = ?",
            (visitor_id,)
        )
        if record and record["search_count"] >= 1:
            raise HTTPException(
                status_code=403,
                detail="Your free AI resource search has been used! Register or log in to Skill Bridge to unlock unlimited access to personalized learning resources."
            )

        # Record / increment usage in database
        if record:
            db.execute(
                "UPDATE anonymous_resource_searches SET search_count = search_count + 1, last_search_at = CURRENT_TIMESTAMP WHERE visitor_id = ?",
                (visitor_id,)
            )
        else:
            db.execute(
                "INSERT INTO anonymous_resource_searches (visitor_id, search_count, last_search_at) VALUES (?, 1, CURRENT_TIMESTAMP)",
                (visitor_id,)
            )

    # Perform AI search
    resources = await search_learning_resources_ai(req.skill, req.topic)

    return {
        "resources": resources,
        "skill": req.skill.strip(),
        "topic": (req.topic or "").strip(),
        "is_authenticated": bool(current_user),
        "remaining_searches": 999 if current_user else 0,
        "total_results": len(resources)
    }
