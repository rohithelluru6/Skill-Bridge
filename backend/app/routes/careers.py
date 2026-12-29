import json
from fastapi import APIRouter, HTTPException, Depends
from app.database import db
from app.auth.dependencies import get_current_user
from app.models.schemas import CareerSelectRequest, CustomRoleRequest
from app.services.custom_role_service import (
    generate_and_save_custom_role,
    get_active_custom_role,
)
from app.services.ai_service import analyze_skill_gap_ai, generate_career_roadmap_ai

router = APIRouter(prefix="/api/careers", tags=["Careers"])

@router.get("")
def get_career_paths():
    """Returns list of all available career paths."""
    careers = db.query("""
        SELECT cp.*, COUNT(crs.id) as required_skills_count
        FROM career_paths cp
        LEFT JOIN career_required_skills crs ON cp.id = crs.career_id
        WHERE cp.is_active = TRUE
        GROUP BY cp.id
        ORDER BY cp.title ASC
    """)
    return {"careers": careers}

@router.get("/custom-role/current")
def get_current_custom_role(current_user: dict = Depends(get_current_user)):
    """Returns the authenticated student's active custom target role details."""
    custom_role = get_active_custom_role(current_user["id"])
    if not custom_role:
        return {"career": None, "required_skills": [], "projects": [], "resources": [], "tools_and_technologies": []}
    return {
        "career": {
            "id": custom_role["id"],
            "title": custom_role["role_title"],
            "role_title": custom_role["role_title"],
            "category": custom_role["category"],
            "description": custom_role["description"],
            "industry_expectations": custom_role["industry_expectations"],
            "average_salary_range": custom_role["average_salary_range"],
            "demand_level": custom_role["demand_level"],
            "icon_name": "Sparkles",
            "is_custom_role": True,
            "ai_provider": custom_role["ai_provider"],
            "ai_generated": custom_role["ai_generated"],
            "is_live_ai": custom_role["is_live_ai"],
        },
        "required_skills": custom_role["required_skills"],
        "tools_and_technologies": custom_role["tools_and_technologies"],
        "projects": custom_role["projects"],
        "resources": custom_role["resources"],
    }

@router.post("/custom-role")
async def save_custom_role(req: CustomRoleRequest, current_user: dict = Depends(get_current_user)):
    """
    Validates and saves a user-entered custom target role, dynamically generating
    required skills, gap analysis, roadmap, resources, and projects.
    """
    user_id = current_user["id"]
    try:
        custom_role = await generate_and_save_custom_role(
            user_id=user_id,
            raw_role_title=req.role_title,
            force_regenerate=bool(req.force_regenerate),
        )
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as err:
        raise HTTPException(
            status_code=500,
            detail=f"Could not generate custom role profile right now. Please try again. ({err})",
        )

    # Read student's available hours for roadmap generation
    profile = db.query_one(
        "SELECT available_hours_per_week FROM student_profiles WHERE user_id = ?",
        (user_id,),
    )
    hours = (profile.get("available_hours_per_week") if profile else 15) or 15

    # Immediately compute fresh skill gap analysis and personalized 5-phase roadmap
    gap_analysis = await analyze_skill_gap_ai(user_id, custom_role_id=custom_role["id"])
    roadmap = await generate_career_roadmap_ai(
        user_id,
        available_hours=hours,
        custom_role_id=custom_role["id"],
    )

    return {
        "message": f"Target role updated to '{custom_role['role_title']}'!",
        "target_career_id": None,
        "custom_role_id": custom_role["id"],
        "target_career_title": custom_role["role_title"],
        "is_custom_role": True,
        "ai_provider": custom_role["ai_provider"],
        "is_live_ai": custom_role["is_live_ai"],
        "custom_role": custom_role,
        "gap_analysis": gap_analysis,
        "roadmap": roadmap,
    }

@router.get("/{career_id}")
def get_career_details(career_id: int):
    """Returns comprehensive details for a specific career path."""
    career = db.query_one("SELECT * FROM career_paths WHERE id = ?", (career_id,))
    if not career:
        raise HTTPException(status_code=404, detail="Career path not found.")
        
    # Required skills
    required_skills = db.query("""
        SELECT crs.skill_id, crs.required_level, crs.importance,
               s.name, s.category, s.description
        FROM career_required_skills crs
        JOIN skills s ON crs.skill_id = s.id
        WHERE crs.career_id = ?
        ORDER BY s.category ASC, crs.importance DESC, crs.required_level DESC
    """, (career_id,))
    
    # Project recommendations
    projects_rows = db.query("""
        SELECT * FROM project_recommendations WHERE career_id = ? ORDER BY
        CASE difficulty
            WHEN 'Beginner' THEN 1
            WHEN 'Intermediate' THEN 2
            WHEN 'Advanced' THEN 3
            ELSE 4
        END
    """, (career_id,))
    
    projects = []
    for p in projects_rows:
        projects.append({
            "id": p["id"],
            "title": p["title"],
            "difficulty": p["difficulty"],
            "description": p["description"],
            "technologies_required": json.loads(p["technologies_required"]) if isinstance(p["technologies_required"], str) else p["technologies_required"],
            "learning_outcomes": json.loads(p["learning_outcomes"]) if isinstance(p["learning_outcomes"], str) else p["learning_outcomes"],
            "github_starter_url": p["github_starter_url"],
            "estimated_hours": p["estimated_hours"]
        })
        
    # Learning resources mapped to this career's required skills
    skill_ids = [s["skill_id"] for s in required_skills]
    resources = []
    if skill_ids:
        placeholders = ','.join('?' for _ in skill_ids)
        res_rows = db.query(f"""
            SELECT lr.*, s.name as skill_name
            FROM learning_resources lr
            JOIN skills s ON lr.skill_id = s.id
            WHERE lr.skill_id IN ({placeholders})
            ORDER BY s.name ASC, lr.difficulty ASC
        """, tuple(skill_ids))
        resources = res_rows

    return {
        "career": career,
        "required_skills": required_skills,
        "projects": projects,
        "resources": resources
    }

@router.post("/select-goal")
async def select_career_goal(req: CareerSelectRequest, current_user: dict = Depends(get_current_user)):
    """Sets or updates the student's primary predefined career goal."""
    user_id = current_user["id"]
    career = db.query_one("SELECT id, title FROM career_paths WHERE id = ?", (req.career_id,))
    if not career:
        raise HTTPException(status_code=404, detail="Selected career does not exist.")
        
    db.execute("""
        UPDATE student_profiles
        SET target_career_id = ?,
            custom_role_id = NULL,
            custom_target_role = NULL,
            is_custom_role = FALSE,
            updated_at = CURRENT_TIMESTAMP
        WHERE user_id = ?
    """, (req.career_id, user_id))

    # Deactivate prior custom role entries so active state stays unambiguous
    db.execute("UPDATE user_custom_roles SET is_active = FALSE WHERE user_id = ?", (user_id,))
    # Switch active roadmap to match this predefined career if one already exists
    existing_rm = db.query_one(
        "SELECT id FROM roadmaps WHERE user_id = ? AND career_id = ? AND (custom_role_id IS NULL) ORDER BY updated_at DESC LIMIT 1",
        (user_id, req.career_id),
    )
    if existing_rm:
        db.execute("UPDATE roadmaps SET is_active = FALSE WHERE user_id = ?", (user_id,))
        db.execute("UPDATE roadmaps SET is_active = TRUE WHERE id = ?", (existing_rm["id"],))
    else:
        db.execute("UPDATE roadmaps SET is_active = FALSE WHERE user_id = ?", (user_id,))

    # Log progress record
    db.execute("""
        INSERT INTO progress_records (user_id, action_type, description, metrics)
        VALUES (?, 'CAREER_GOAL_SELECTED', ?, ?)
    """, (user_id, f"Selected career target: {career['title']}", json.dumps({"career_id": req.career_id})))

    return {
        "message": f"Successfully set target career to '{career['title']}'!",
        "target_career_id": req.career_id,
        "custom_role_id": None,
        "is_custom_role": False,
        "target_career_title": career["title"]
    }
