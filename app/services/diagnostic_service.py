"""
Сервис обработки профориентационной диагностики школьника.
"""

from dataclasses import asdict
from app.services.graph_service import graph_service
import uuid
import json
from datetime import datetime, timezone
from typing import Dict, Any, List
from app.models import DiagnosticInput, StudentProfile
from app.database import get_connection


class DiagnosticService:
    @staticmethod
    def get_diagnostic_schema() -> Dict[str, Any]:
        """Возвращает структуру формы диагностики для мобильного интерфейса."""
        return {
            "cities": [
                "Екатеринбург",
                "Верхняя Пышма",
                "Первоуральск",
                "Нижний Тагил",
                "Каменск-Уральский",
                "Новоуральск",
                "Верхняя Салда",
            ],
            "grades": [8, 9, 10, 11],
            "interests": [
                {"id": "программирование", "label": "Программирование и ИТ"},
                {"id": "математика", "label": "Математика и аналитика данных"},
                {"id": "робототехника", "label": "Робототехника и мехатроника"},
                {"id": "электроника", "label": "Электроника и микросхемы"},
                {"id": "физика", "label": "Прикладная физика и инженерия"},
                {"id": "химия", "label": "Химия и материаловедение"},
                {"id": "биология", "label": "Биология и биотехнологии"},
                {"id": "медицина", "label": "Медицина и фарминдустрия"},
                {"id": "геология", "label": "Геология и полезные ископаемые"},
                {
                    "id": "3d-моделирование",
                    "label": "3D-моделирование и конструирование",
                },
            ],
            "klimov_types": [
                {
                    "id": "знаковая система",
                    "label": "Человек — Знаковая система (числа, код, схемы)",
                },
                {
                    "id": "техника",
                    "label": "Человек — Техника (машины, механизмы, роботы)",
                },
                {
                    "id": "природа",
                    "label": "Человек — Природа (биология, химия, геология)",
                },
                {
                    "id": "исследование",
                    "label": "Человек — Исследование (эксперименты, наука)",
                },
            ],
            "holland_types": [
                {"id": "A", "label": "Артистический (A)"},
                {"id": "S", "label": "Социальный (S)"},
                {"id": "I", "label": "Исследовательский тип (Investigative)"},
                {"id": "R", "label": "Реалистический / практический тип (Realistic)"},
                {"id": "C", "label": "Конвенциональный / системный тип (Conventional)"},
                {
                    "id": "E",
                    "label": "Предприимчивый / организаторский тип (Enterprising)",
                },
            ],
        }

    @staticmethod
    def register_or_get_student(
        name: str, city: str, grade: int, student_id: str = None
    ) -> StudentProfile:
        """Создает профиль школьника или получает существующий."""
        if not student_id:
            student_id = f"st_{uuid.uuid4().hex[:8]}"

        now = datetime.now(timezone.utc).isoformat()
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, name, city, grade, counselor_id, created_at FROM students WHERE id = ?",
                (student_id,),
            )
            row = cursor.fetchone()
            if row:
                cursor.execute(
                    "UPDATE students SET name=?, city=?, grade=? WHERE id=?",
                    (name, city, grade, student_id),
                )
                conn.commit()
                return StudentProfile(
                    id=row["id"],
                    name=name,
                    city=city,
                    grade=grade,
                    counselor_id=row["counselor_id"],
                    created_at=row["created_at"],
                )
            cursor.execute(
                "INSERT INTO students (id, name, city, grade, counselor_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (student_id, name, city, grade, "counselor_default", now),
            )
            conn.commit()

        return StudentProfile(
            id=student_id,
            name=name,
            city=city,
            grade=grade,
            counselor_id="counselor_default",
            created_at=now,
        )

    @staticmethod
    def save_diagnostic(student_id: str, diag_input: DiagnosticInput) -> str:
        """Сохранение диагностической анкеты."""
        diag_id = f"diag_{uuid.uuid4().hex[:8]}"
        now = datetime.now(timezone.utc).isoformat()
        data_json = json.dumps(asdict(diag_input), ensure_ascii=False)

        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO diagnostics (id, student_id, data_json, created_at) VALUES (?, ?, ?, ?)",
                (diag_id, student_id, data_json, now),
            )
            conn.commit()
        return diag_id

    @staticmethod
    def parse(body):
        if not isinstance(body, dict):
            raise ValueError("Ожидается объект JSON")
        data = DiagnosticInput(
            **{
                "selected_interests": [],
                "klimov_preferences": [],
                "holland_codes": [],
                **{k: v for k, v in body.items() if k != "student_id"},
            }
        )
        schema = DiagnosticService.get_diagnostic_schema()
        if (
            not isinstance(data.student_name, str)
            or not data.student_name.strip()
            or data.city not in schema["cities"]
        ):
            raise ValueError("Укажите имя и город из списка")
        if type(data.grade) is not int or data.grade not in schema["grades"]:
            raise ValueError("Допустимы классы 8–11")
        if data.age is not None and (
            type(data.age) is not int or not 1 <= data.age <= 99
        ):
            raise ValueError("Некорректный возраст")
        if data.can_travel is not None and type(data.can_travel) is not bool:
            raise ValueError("can_travel должен быть логическим значением")
        if data.preferred_format not in (
            "",
            "очно",
            "онлайн",
        ) or data.education_level not in ("", "СПО", "вуз"):
            raise ValueError("Неизвестный формат или уровень образования")
        if not isinstance(data.notes, str):
            raise ValueError("Ожидается текст заметки")
        tags = {
            tag
            for p in graph_service.professions.values()
            for tag in p["interest_tags"]
        }
        for values, allowed in [
            (data.selected_interests, tags),
            (data.klimov_preferences, {x["id"] for x in schema["klimov_types"]}),
            (data.holland_codes, set("RIASEC")),
        ]:
            if not isinstance(values, list) or any(
                not isinstance(v, str) or v not in allowed for v in values
            ):
                raise ValueError("Проверьте списки интересов и коды диагностики")
        if body.get("student_id") is not None:
            with get_connection() as conn:
                if (
                    not isinstance(body["student_id"], str)
                    or not conn.execute(
                        "SELECT 1 FROM students WHERE id=?", (body["student_id"],)
                    ).fetchone()
                ):
                    raise ValueError("Ученик не найден")
        return data
