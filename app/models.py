"""
Доменные модели данных сервиса «Профессиональный навигатор».
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


def current_utc_iso():
    return datetime.now(UTC).isoformat()

@dataclass
class DiagnosticInput:
    """Входные данные профориентационной диагностики школьника."""
    student_name: str
    city: str
    grade: int  # 8, 9, 10, 11
    selected_interests: list[str]  # ['математика', 'программирование', 'робототехника', ...]
    klimov_preferences: list[str]  # ['знаковая система', 'техника', 'природа', ...]
    holland_codes: list[str]  # ['I', 'R', 'C', ...]
    notes: str | None = ""
    age: int | None = None
    can_travel: bool | None = None
    preferred_format: str = ""
    education_level: str = ""

@dataclass
class CareerHypothesis:
    """Профессиональная гипотеза для школьника."""
    id: str
    student_id: str
    profession_id: str
    profession_title: str
    industry_id: str
    industry_name: str
    match_score: int  # 0 - 100%
    explanation: str  # Обоснование ИИ-сервиса
    status: str = "active"  # 'active', 'confirmed', 'doubted', 'rejected'
    created_at: str = field(default_factory=current_utc_iso)

@dataclass
class RoadmapStep:
    """Шаг персонального маршрута школьника."""
    id: str
    roadmap_id: str
    stage_number: int  # 1: Знакомство, 2: Профпроба, 3: Допобразование, 4: СПО/ВУЗ + Партнер
    title: str
    description: str
    organization_id: str | None
    organization_name: str | None
    organization_city: str | None
    organization_address: str | None
    format: str  # 'онлайн', 'очно', 'лаборатория', 'экскурсия'
    trial_id: str | None = None
    status: str = "pending"  # 'pending', 'in_progress', 'completed'
    due_date: str | None = None
    is_custom_by_counselor: bool = False
    counselor_note: str | None = None
    options: list[dict[str, Any]] = field(default_factory=list)
    availability: str = ""
    previous_trials: list[dict[str,str]] = field(default_factory=list)

@dataclass
class Roadmap:
    """Персональный маршрут школьника по конкретной гипотезе."""
    id: str
    student_id: str
    hypothesis_id: str
    profession_id: str
    profession_title: str
    steps: list[RoadmapStep] = field(default_factory=list)
    progress_percentage: int = 0
    created_at: str = field(default_factory=current_utc_iso)

@dataclass
class TrialFeedback:
    """Обратная связь (рефлексия) школьника после профессиональной пробы."""
    id: str
    student_id: str
    step_id: str
    trial_id: str
    rating_interest: int  # 1-5
    difficulty_level: str  # 'легко', 'нормально', 'сложно'
    key_takeaway: str  # Что больше всего запомнилось / понравилось
    future_readiness: str  # 'yes', 'doubt', 'no' (Готов ли продолжать развитие)
    submitted_at: str = field(default_factory=current_utc_iso)

@dataclass
class StudentProfile:
    """Профиль школьника в системе."""
    id: str
    name: str
    city: str
    grade: int
    counselor_id: str | None = "counselor_default"
    hypotheses: list[CareerHypothesis] = field(default_factory=list)
    created_at: str = field(default_factory=current_utc_iso)
