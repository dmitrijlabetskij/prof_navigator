"""Ранжирование по доле совпадающих ответов в заполненных группах."""

import uuid
from dataclasses import asdict

from app.database import get_connection
from app.models import CareerHypothesis
from app.services.graph_service import graph_service


def score(data, profession):
    points = weight = 0
    reasons = []
    for label, answers, key, importance in (
        ("Интересы", data.selected_interests, "interest_tags", 40),
        ("Климов", data.klimov_preferences, "klimov_types", 25),
        ("Голланд", data.holland_codes, "holland_codes", 15),
    ):
        if answers:
            selected = set(answers)
            shared = selected.intersection(profession[key])
            weight += importance
            points += importance * len(shared) / len(selected)
            if shared:
                reasons.append(f"{label} — {', '.join(sorted(shared))}")
    if not weight:
        return 0, "Нет результатов диагностики. Это пример из каталога."
    return round(100 * points / weight), ". ".join(
        reasons
    ) or "Совпадений нет. Направление для знакомства."


class HypothesisService:
    @staticmethod
    def generate_hypotheses(student_id, diag_input, diagnostic_id=None):
        ranked = []
        for p in graph_service.professions.values():
            industry = graph_service.industries[p["industry_id"]]
            value, reason = score(diag_input, p)
            ranked.append(
                CareerHypothesis(
                    "hyp_" + uuid.uuid4().hex,
                    student_id,
                    p["id"],
                    p["title"],
                    industry["id"],
                    industry["name"],
                    value,
                    reason,
                )
            )
        ranked.sort(
            key=lambda h: (
                -h.match_score,
                graph_service.industries[h.industry_id]["priority_rank"],
            )
        )
        with get_connection() as conn:
            if diagnostic_id is None:
                row = conn.execute(
                    "SELECT id FROM diagnostics WHERE student_id=? ORDER BY rowid DESC LIMIT 1",
                    (student_id,),
                ).fetchone()
                diagnostic_id = row[0] if row else None
            for h in ranked[:4]:
                conn.execute(
                    """
                    INSERT INTO hypotheses (id,student_id,profession_id,profession_title,industry_id,
                    industry_name,match_score,explanation,status,created_at,diagnostic_id)
                    VALUES (:id,:student_id,:profession_id,:profession_title,:industry_id,
                    :industry_name,:match_score,:explanation,:status,:created_at,:diagnostic_id)
                """,
                    dict(asdict(h), diagnostic_id=diagnostic_id),
                )
            conn.commit()
        return ranked[:4]

    @staticmethod
    def get_hypotheses_for_student(student_id):
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM hypotheses WHERE student_id=? AND diagnostic_id IS (
                    SELECT diagnostic_id FROM hypotheses WHERE student_id=? AND status!='archived'
                    ORDER BY rowid DESC LIMIT 1
                ) AND status!='archived' ORDER BY match_score DESC, rowid
            """,
                (student_id, student_id),
            )
            return [
                CareerHypothesis(
                    **{k: r[k] for k in CareerHypothesis.__dataclass_fields__}
                )
                for r in rows
            ]
