"""
Основной модуль приложения Starlette.
"""

from contextlib import asynccontextmanager

from starlette.applications import Starlette
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from app.api.routes import (
    add_counselor_step,
    add_partner_slot,
    complete_step,
    delete_counselor_step,
    generate_or_get_roadmap,
    get_counselor_student_roadmaps,
    get_counselor_students,
    get_diagnostic_schema,
    get_hypotheses,
    get_partner_trials,
    get_student_roadmaps,
    graph_stats,
    health_check,
    json_err,
    serve_index,
    submit_diagnostic,
    submit_feedback,
    update_counselor_step,
    verify_partner_trial,
)
from app.config import BASE_DIR, DEBUG
from app.database import init_db

routes = [
    # Главная страница (Mobile-first Web App)
    Route("/", endpoint=serve_index, methods=["GET"]),
    # API endpoints
    Route("/api/v1/health", endpoint=health_check, methods=["GET"]),
    Route("/api/v1/graph/stats", endpoint=graph_stats, methods=["GET"]),
    Route("/api/v1/diagnostic/schema", endpoint=get_diagnostic_schema, methods=["GET"]),
    Route("/api/v1/diagnostic/submit", endpoint=submit_diagnostic, methods=["POST"]),
    Route("/api/v1/hypotheses", endpoint=get_hypotheses, methods=["GET"]),
    Route(
        "/api/v1/roadmaps/generate", endpoint=generate_or_get_roadmap, methods=["POST"]
    ),
    Route("/api/v1/roadmaps", endpoint=get_student_roadmaps, methods=["GET"]),
    Route(
        "/api/v1/roadmaps/steps/{step_id}/complete",
        endpoint=complete_step,
        methods=["POST"],
    ),
    Route("/api/v1/feedback/submit", endpoint=submit_feedback, methods=["POST"]),
    # Кабинет профориентолога
    Route(
        "/api/v1/counselor/students", endpoint=get_counselor_students, methods=["GET"]
    ),
    Route(
        "/api/v1/counselor/students/{student_id}/roadmaps",
        endpoint=get_counselor_student_roadmaps,
        methods=["GET"],
    ),
    Route(
        "/api/v1/counselor/roadmaps/steps",
        endpoint=add_counselor_step,
        methods=["POST"],
    ),
    Route(
        "/api/v1/counselor/roadmaps/steps/{step_id}",
        endpoint=update_counselor_step,
        methods=["PUT"],
    ),
    Route(
        "/api/v1/counselor/roadmaps/steps/{step_id}",
        endpoint=delete_counselor_step,
        methods=["DELETE"],
    ),
    # Кабинет партнера
    Route("/api/v1/partner/trials", endpoint=get_partner_trials, methods=["GET"]),
    Route(
        "/api/v1/partner/trials/{trial_id}/verify",
        endpoint=verify_partner_trial,
        methods=["POST"],
    ),
    Route(
        "/api/v1/partner/trials/{trial_id}/slots",
        endpoint=add_partner_slot,
        methods=["POST"],
    ),
    # Статика
    Mount(
        "/static",
        app=StaticFiles(directory=str(BASE_DIR / "app" / "static")),
        name="static",
    ),
]


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


async def invalid_input(request, exc):
    return json_err(str(exc))


app = Starlette(
    debug=DEBUG,
    routes=routes,
    lifespan=lifespan,
    exception_handlers={ValueError: invalid_input},
)
