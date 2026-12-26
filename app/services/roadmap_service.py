"""
Сервис построения и ведения персональных маршрутов к профессии (Критерий 2).
"""

import uuid
from datetime import UTC, datetime

from app.database import get_connection
from app.models import Roadmap, RoadmapStep
from app.services.graph_service import graph_service
from app.services.opportunities import choices


def actions(profession_id):
    profession = graph_service.get_profession(profession_id)
    return [
        (
            "Познакомься с профессией",
            profession["short_description"]
            + " Выпиши две задачи, которые хочешь попробовать.",
        ),
        (
            "Обсуди пробу с наставником",
            "Уточни, когда появится расписание. Пока можно перейти к мини-проекту.",
        ),
        (
            "Подготовь мини-проект",
            f"Выбери задачу по направлению «{profession['title']}». Опиши решение и обсуди его с наставником.",
        ),
        (
            "Сравни пути обучения",
            "Подходящих программ в каталоге нет. Обсуди с наставником, где ещё можно учиться.",
        ),
    ]


def refresh(step, options, reason):
    step.options = options
    if step.status == "completed":
        step.options = [o for o in options if o["id"] != step.trial_id]
        return
    if step.is_custom_by_counselor and step.trial_id:
        # Не подменяем площадку, для которой наставник изменил задание.
        selected = next((o for o in options if o["id"] == step.trial_id), None)
    else:
        selected = next(iter(options), None)
    if not selected:
        step.availability = (
            reason
            if not options
            else "Исходная проба недоступна. Обсуди альтернативы с наставником."
        )
        step.trial_id = None
        return
    if step.stage_number == 2:
        step.trial_id = selected["id"]
    if not step.is_custom_by_counselor:
        step.title = (
            "Попробуй на практике — "
            if step.stage_number == 2
            else "Изучи программу — "
        ) + selected["title"]
        step.description = selected.get("description") or selected.get("level", "")
        for key in (
            "organization_id",
            "organization_name",
            "organization_city",
            "organization_address",
            "format",
        ):
            setattr(step, key, selected[key])


def update_progress(conn, roadmap_id):
    conn.execute(
        """
        UPDATE roadmaps SET progress_percentage=(
            SELECT COALESCE(100 * SUM(status='completed') / COUNT(*),0) FROM roadmap_steps WHERE roadmap_id=?
        ) WHERE id=?
    """,
        (roadmap_id, roadmap_id),
    )


def opened_roadmap(roadmap_id):
    roadmap = RoadmapService.get_roadmap_by_id(roadmap_id)
    with get_connection() as conn:
        for step in roadmap.steps:
            if step.stage_number == 2 and step.status != "completed":
                conn.executemany(
                    "INSERT OR IGNORE INTO offered_trials VALUES (?,?)",
                    [(step.id, t["id"]) for t in step.options],
                )
        conn.commit()
    return roadmap


class RoadmapService:
    @staticmethod
    def generate_roadmap_for_hypothesis(student_id: str, hypothesis_id: str) -> Roadmap:
        """
        Генерирует 4-шаговый практико-ориентированный маршрут для гипотезы,
        привязанный к объектам инфраструктуры Свердловской области.
        """
        with get_connection() as conn:
            cursor = conn.cursor()
            # Проверяем, есть ли уже маршрут
            cursor.execute(
                "SELECT id FROM roadmaps WHERE student_id = ? AND hypothesis_id = ?",
                (student_id, hypothesis_id),
            )
            existing = cursor.fetchone()
            if existing:
                return opened_roadmap(existing["id"])

            # Получаем гипотезу
            cursor.execute(
                "SELECT * FROM hypotheses WHERE id = ? AND student_id=?",
                (hypothesis_id, student_id),
            )
            hyp_row = cursor.fetchone()
            if not hyp_row:
                raise ValueError(f"Гипотеза {hypothesis_id} не найдена")

            profession_id = hyp_row["profession_id"]
            profession_title = hyp_row["profession_title"]
            roadmap_id = f"rm_{uuid.uuid4().hex[:8]}"
            now = datetime.now(UTC).isoformat()

            cursor.execute(
                """
                INSERT INTO roadmaps (id, student_id, hypothesis_id, profession_id, profession_title, progress_percentage, created_at)
                VALUES (?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    roadmap_id,
                    student_id,
                    hypothesis_id,
                    profession_id,
                    profession_title,
                    now,
                ),
            )

            for stage, (title, description) in enumerate(actions(profession_id), 1):
                cursor.execute(
                    """
                    INSERT INTO roadmap_steps(id,roadmap_id,stage_number,title,description,format,status)
                    VALUES (?,?,?,?,?,?,?)
                """,
                    (
                        "stp_" + uuid.uuid4().hex,
                        roadmap_id,
                        stage,
                        title,
                        description,
                        "самостоятельно",
                        "in_progress" if stage == 1 else "pending",
                    ),
                )
            conn.commit()
        return opened_roadmap(roadmap_id)

    @staticmethod
    def get_roadmap_by_id(roadmap_id: str) -> Roadmap | None:
        """Получает полный маршрут со всеми шагами."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM roadmaps WHERE id = ?", (roadmap_id,))
            rm_row = cursor.fetchone()
            if not rm_row:
                return None

            cursor.execute(
                """
                SELECT * FROM roadmap_steps WHERE roadmap_id = ?
                ORDER BY stage_number ASC, id ASC
                """,
                (roadmap_id,),
            )
            step_rows = cursor.fetchall()
            steps = [RoadmapStep(**dict(row)) for row in step_rows]
            trials, education, reason = choices(
                conn, rm_row["student_id"], rm_row["profession_id"]
            )
            defaults = actions(rm_row["profession_id"])
            for step in steps:
                if step.status != "completed" and not step.is_custom_by_counselor:
                    # Старый шаблон мог содержать вымышленные площадки.
                    step.title, step.description = defaults[step.stage_number - 1]
                    step.organization_id = step.organization_name = None
                    step.organization_city = step.organization_address = None
                    step.format = "самостоятельно"
                    step.trial_id = None
                if step.stage_number == 2:
                    refresh(step, trials, reason)
                    if step.status != "completed":
                        for row in conn.execute(
                            "SELECT trial_id FROM offered_trials WHERE step_id=?",
                            (step.id,),
                        ):
                            trial = graph_service.vocational_trials.get(row[0])
                            if trial and trial["id"] != step.trial_id:
                                step.previous_trials.append(
                                    {"id": trial["id"], "title": trial["title"]}
                                )
                elif step.stage_number == 4:
                    refresh(step, education, "Нет подходящих программ")

            completed_count = sum(1 for s in steps if s.status == "completed")
            progress = int((completed_count / len(steps)) * 100) if steps else 0

            return Roadmap(
                id=rm_row["id"],
                student_id=rm_row["student_id"],
                hypothesis_id=rm_row["hypothesis_id"],
                profession_id=rm_row["profession_id"],
                profession_title=rm_row["profession_title"],
                steps=steps,
                progress_percentage=progress,
                created_at=rm_row["created_at"],
            )

    @staticmethod
    def get_roadmaps_for_student(student_id: str) -> list[Roadmap]:
        """Возвращает все созданные маршруты для школьника."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id FROM roadmaps WHERE student_id = ? ORDER BY created_at DESC",
                (student_id,),
            )
            rows = cursor.fetchall()
            return [RoadmapService.get_roadmap_by_id(r["id"]) for r in rows if r]

    @staticmethod
    def complete_step(step_id: str) -> RoadmapStep | None:
        """Отмечает шаг маршрута как завершенный и обновляет прогресс."""
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT roadmap_id FROM roadmap_steps WHERE id = ?", (step_id,)
            )
            row = cursor.fetchone()
            if not row:
                return None
            roadmap_id = row["roadmap_id"]

            visible = next(
                s
                for s in RoadmapService.get_roadmap_by_id(roadmap_id).steps
                if s.id == step_id
            )
            if visible.stage_number == 2:
                raise ValueError("Для завершения пробы оставьте отзыв")
            cursor.execute(
                """UPDATE roadmap_steps SET status='completed',title=?,description=?,
                organization_id=?,organization_name=?,organization_city=?,organization_address=?,format=?,trial_id=NULL
                WHERE id=?""",
                (
                    visible.title,
                    visible.description,
                    visible.organization_id,
                    visible.organization_name,
                    visible.organization_city,
                    visible.organization_address,
                    visible.format,
                    step_id,
                ),
            )
            update_progress(conn, roadmap_id)
            conn.commit()

        # Возвращаем обновленный шаг
        rm = RoadmapService.get_roadmap_by_id(roadmap_id)
        if rm:
            for s in rm.steps:
                if s.id == step_id:
                    return s
        return None
