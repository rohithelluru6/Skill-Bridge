import json
from typing import Dict, Any, List, Optional
from app.database import db


def _compute_gap_breakdown(
    user_id: int,
    role_title: str,
    required_skills: List[Dict[str, Any]],
    career_id: Optional[int] = None,
    custom_role_id: Optional[int] = None,
    is_custom_role: bool = False,
) -> Dict[str, Any]:
    """Shared deterministic skill-gap calculation for both predefined and custom target roles."""
    # Fetch student's current skills mapped by both id and lowercase name
    student_skills_rows = db.query("""
        SELECT ss.skill_id, ss.rating, ss.proficiency_level, ss.verified, s.name
        FROM student_skills ss
        JOIN skills s ON ss.skill_id = s.id
        WHERE ss.user_id = ?
    """, (user_id,))

    student_skill_by_id = {row["skill_id"]: row for row in student_skills_rows}
    student_skill_by_name = {row["name"].strip().lower(): row for row in student_skills_rows}

    gaps_breakdown = []
    total_weighted_points = 0.0
    total_max_weighted_points = 0.0

    strengths = []
    weaknesses = []

    for req in required_skills:
        skill_id = req.get("skill_id")
        skill_name = req.get("name") or req.get("skill_name") or "Skill"
        category = req.get("category", "Technical")
        required_level = float(req.get("required_level", 4.0))
        importance = req.get("importance", "Required")

        weight = 1.5 if importance == "Required" else (1.2 if importance == "Preferred" else 1.0)

        student_data = student_skill_by_id.get(skill_id) if skill_id else None
        if not student_data:
            student_data = student_skill_by_name.get(skill_name.strip().lower())

        current_rating = float(student_data["rating"]) if student_data else 0.0
        proficiency = student_data["proficiency_level"] if student_data else "None"
        verified = bool(student_data["verified"]) if student_data else False

        gap = max(0.0, round(required_level - current_rating, 1))

        if gap >= 2.0 or (gap >= 1.0 and importance == "Required"):
            priority = "High Priority"
            recommended_action = f"Immediate focus required. Master fundamentals of {skill_name} and complete guided practice."
        elif gap >= 0.8:
            priority = "Medium Priority"
            recommended_action = f"Progressive improvement needed. Strengthen intermediate knowledge and build a mini-project in {skill_name}."
        elif gap > 0.0:
            priority = "Low Priority"
            recommended_action = f"Fine-tuning needed. Review edge-cases and best practices in {skill_name}."
        else:
            priority = "Target Met"
            recommended_action = f"Exceeds/meets required level ({current_rating}/5.0). Maintain proficiency through active application."

        if current_rating >= required_level or current_rating >= 4.0:
            strengths.append({
                "skill_name": skill_name,
                "current_rating": current_rating,
                "required_level": required_level,
                "note": f"Strong competency in {skill_name} meets industry threshold."
            })
        elif gap >= 1.5:
            weaknesses.append({
                "skill_name": skill_name,
                "current_rating": current_rating,
                "required_level": required_level,
                "gap": gap,
                "priority": priority,
                "note": f"Deficit of {gap} points in essential skill {skill_name}."
            })

        score_contribution = min(current_rating, required_level) * weight
        max_contribution = required_level * weight
        total_weighted_points += score_contribution
        total_max_weighted_points += max_contribution

        gaps_breakdown.append({
            "skill_id": skill_id,
            "skill_name": skill_name,
            "category": category,
            "current_rating": current_rating,
            "required_level": required_level,
            "gap": gap,
            "priority": priority,
            "importance": importance,
            "proficiency": proficiency,
            "verified": verified,
            "recommended_action": recommended_action
        })

    overall_readiness_score = 0.0
    if total_max_weighted_points > 0:
        overall_readiness_score = round((total_weighted_points / total_max_weighted_points) * 100, 1)

    priority_order = {"High Priority": 0, "Medium Priority": 1, "Low Priority": 2, "Target Met": 3}
    gaps_breakdown.sort(key=lambda x: (priority_order.get(x["priority"], 4), -x["gap"]))

    recommended_sequence = [item["skill_name"] for item in gaps_breakdown if item["gap"] > 0]

    disclaimer = "Skill scores are estimates based on student-provided information and assessments, not official industry certifications."

    strength_word = "skill" if len(strengths) == 1 else "skills"
    weakness_word = "skill" if len(weaknesses) == 1 else "skills"
    summary = (
        f"You have achieved an estimated {overall_readiness_score}% readiness for the {role_title} role. "
        f"You meet or exceed expectations in {len(strengths)} {strength_word}, while {len(weaknesses)} high-impact {weakness_word} "
        f"require prioritized study to meet industry entry benchmarks. {disclaimer}"
    )

    result = {
        "career_id": career_id,
        "custom_role_id": custom_role_id,
        "is_custom_role": is_custom_role,
        "career_title": role_title,
        "overall_readiness_score": overall_readiness_score,
        "summary": summary,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "gaps_breakdown": gaps_breakdown,
        "recommended_sequence": recommended_sequence,
        "total_skills_evaluated": len(gaps_breakdown),
        "disclaimer": disclaimer,
    }

    # Persist or update analysis in database
    if is_custom_role and custom_role_id:
        existing_record = db.query_one(
            "SELECT id FROM skill_gap_analyses WHERE user_id = ? AND custom_role_id = ?",
            (user_id, custom_role_id)
        )
    else:
        existing_record = db.query_one(
            "SELECT id FROM skill_gap_analyses WHERE user_id = ? AND career_id = ? AND (custom_role_id IS NULL)",
            (user_id, career_id)
        )

    if existing_record:
        db.execute("""
            UPDATE skill_gap_analyses
            SET overall_readiness_score = ?,
                summary = ?,
                strength_analysis = ?,
                weakness_analysis = ?,
                gaps_breakdown = ?,
                recommended_sequence = ?,
                custom_role_title = ?,
                created_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (
            overall_readiness_score,
            summary,
            json.dumps(strengths),
            json.dumps(weaknesses),
            json.dumps(gaps_breakdown),
            json.dumps(recommended_sequence),
            role_title if is_custom_role else None,
            existing_record["id"]
        ))
    else:
        db.execute("""
            INSERT INTO skill_gap_analyses (
                user_id, career_id, custom_role_id, custom_role_title,
                overall_readiness_score, summary,
                strength_analysis, weakness_analysis, gaps_breakdown, recommended_sequence, ai_generated
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id,
            career_id if not is_custom_role else None,
            custom_role_id if is_custom_role else None,
            role_title if is_custom_role else None,
            overall_readiness_score,
            summary,
            json.dumps(strengths),
            json.dumps(weaknesses),
            json.dumps(gaps_breakdown),
            json.dumps(recommended_sequence),
            bool(is_custom_role),
        ))

    return result


def calculate_skill_gap(user_id: int, career_id: int) -> Dict[str, Any]:
    """Computes deterministic skill gap analysis for a predefined career path."""
    career = db.query_one("SELECT * FROM career_paths WHERE id = ?", (career_id,))
    if not career:
        raise ValueError(f"Career path with ID {career_id} not found.")

    required_skills = db.query("""
        SELECT crs.skill_id, crs.required_level, crs.importance, s.name, s.category, s.description
        FROM career_required_skills crs
        JOIN skills s ON crs.skill_id = s.id
        WHERE crs.career_id = ?
        ORDER BY crs.importance DESC, crs.required_level DESC
    """, (career_id,))

    return _compute_gap_breakdown(
        user_id=user_id,
        role_title=career["title"],
        required_skills=required_skills,
        career_id=career_id,
        custom_role_id=None,
        is_custom_role=False,
    )


def calculate_custom_role_gap(user_id: int, custom_role_id: int) -> Dict[str, Any]:
    """Computes skill gap analysis for a user's saved custom target role."""
    row = db.query_one(
        "SELECT * FROM user_custom_roles WHERE id = ? AND user_id = ?",
        (custom_role_id, user_id),
    )
    if not row:
        raise ValueError(f"Custom target role with ID {custom_role_id} not found.")

    raw_skills = row.get("required_skills")
    if isinstance(raw_skills, str):
        try:
            required_skills = json.loads(raw_skills)
        except ValueError:
            required_skills = []
    else:
        required_skills = raw_skills or []

    result = _compute_gap_breakdown(
        user_id=user_id,
        role_title=row["role_title"],
        required_skills=required_skills,
        career_id=None,
        custom_role_id=custom_role_id,
        is_custom_role=True,
    )
    result["role_description"] = row.get("description")
    result["tools_and_technologies"] = (
        json.loads(row["tools_and_technologies"])
        if isinstance(row.get("tools_and_technologies"), str)
        else (row.get("tools_and_technologies") or [])
    )
    return result
