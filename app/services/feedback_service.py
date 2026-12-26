"""
Сервис рефлексии и обратной связи после профессиональной пробы (Критерий 3).
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from app.database import get_connection
from app.models import TrialFeedback
from app.services.graph_service import graph_service
from app.services.roadmap_service import RoadmapService, update_progress


class FeedbackService:
    @staticmethod
    def submit_feedback(
        student_id: str,
        step_id: str,
        trial_id: str,
        rating_interest: int,
        difficulty_level: str,
        key_takeaway: str,
        future_readiness: str,
    ) -> dict[str, Any]:
        """
        Сохраняет обратную связь после профессиональной пробы (Критерий 3)
        и пересчитывает статус соответствующей профессиональной гипотезы.
        """
        fb_id = f"fb_{uuid.uuid4().hex[:8]}"
        now = datetime.now(UTC).isoformat()

        if (
            type(rating_interest) is not int
            or not 1 <= rating_interest <= 5
            or future_readiness not in ("yes", "no", "doubt")
            or difficulty_level not in ("легко", "нормально", "сложно")
            or not isinstance(key_takeaway, str)
        ):
            raise ValueError("Проверьте поля отзыва")
        with get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.cursor()
            row = cursor.execute(
                """SELECT r.id FROM roadmaps r JOIN roadmap_steps s ON r.id=s.roadmap_id
                WHERE s.id=? AND r.student_id=? AND s.stage_number=2 AND s.status!='completed'""",
                (step_id, student_id),
            ).fetchone()
            if not row or not trial_id:
                raise ValueError("Проба не найдена или уже завершена")
            roadmap = RoadmapService.get_roadmap_by_id(row["id"])
            step = next(s for s in roadmap.steps if s.id == step_id)
            if step.trial_id != trial_id:
                if not any(t["id"] == trial_id for t in step.previous_trials):
                    raise ValueError("Проба не предлагалась в этом маршруте")
                trial = graph_service.vocational_trials[trial_id]
                org = graph_service.get_organization(trial["organization_id"])
                if not step.is_custom_by_counselor:
                    step.title = trial["title"]
                    step.description = trial["description"]
                step.organization_id = org["id"]
                step.organization_name = org["name"]
                step.organization_city = org["city"]
                step.organization_address = org.get("address")
                step.format = trial["format"]
            cursor.execute(
                """UPDATE roadmap_steps SET status='completed',trial_id=?,title=?,description=?,
                organization_id=?,organization_name=?,organization_city=?,organization_address=?,format=?
                WHERE id=?""",
                (
                    trial_id,
                    step.title,
                    step.description,
                    step.organization_id,
                    step.organization_name,
                    step.organization_city,
                    step.organization_address,
                    step.format,
                    step_id,
                ),
            )
            update_progress(conn, roadmap.id)
            cursor.execute(
                """
                INSERT INTO trial_feedbacks (id, student_id, step_id, trial_id, rating_interest, difficulty_level, key_takeaway, future_readiness, submitted_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fb_id,
                    student_id,
                    step_id,
                    trial_id,
                    rating_interest,
                    difficulty_level,
                    key_takeaway,
                    future_readiness,
                    now,
                ),
            )

            # Находим связанную гипотезу через roadmap
            cursor.execute(
                """
                SELECT r.hypothesis_id FROM roadmap_steps rs
                JOIN roadmaps r ON rs.roadmap_id = r.id
                WHERE rs.id = ?
                """,
                (step_id,),
            )
            rm_row = cursor.fetchone()
            new_hypothesis_status = "active"
            hypothesis_id = None

            if rm_row:
                hypothesis_id = rm_row["hypothesis_id"]
                # Определение нового статуса гипотезы на основе отзыва
                if future_readiness == "yes" and rating_interest >= 4:
                    new_hypothesis_status = "confirmed"  # Подтверждена на практике!
                elif future_readiness == "no" or rating_interest <= 2:
                    new_hypothesis_status = "rejected"  # Опровергнута школьником
                else:
                    new_hypothesis_status = (
                        "doubted"  # Требуется дополнительное исследование
                    )

                cursor.execute(
                    "UPDATE hypotheses SET status = ? WHERE id = ?",
                    (new_hypothesis_status, hypothesis_id),
                )

            conn.commit()

        feedback = TrialFeedback(
            id=fb_id,
            student_id=student_id,
            step_id=step_id,
            trial_id=trial_id,
            rating_interest=rating_interest,
            difficulty_level=difficulty_level,
            key_takeaway=key_takeaway,
            future_readiness=future_readiness,
            submitted_at=now,
        )

        return {
            "feedback": feedback,
            "hypothesis_id": hypothesis_id,
            "new_hypothesis_status": new_hypothesis_status,
            "message": f"Обратная связь успешно принята. Статус гипотезы обновлен на: '{new_hypothesis_status}'.",
        }

    @staticmethod
    def get_feedbacks_for_student(student_id: str):
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM trial_feedbacks WHERE student_id = ? ORDER BY submitted_at DESC",
                (student_id,),
            )
            return [dict(r) for r in cursor.fetchall()]
