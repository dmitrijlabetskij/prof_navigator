"""
База данных SQLite для хранения состояния пользователей, гипотез, маршрутов и рефлексии.
"""

import sqlite3
from contextlib import contextmanager

from app.config import DATABASE_PATH


@contextmanager
def get_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db():
    """Инициализация схемы БД."""
    with get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            city TEXT NOT NULL,
            grade INTEGER NOT NULL,
            counselor_id TEXT DEFAULT 'counselor_default',
            created_at TEXT NOT NULL
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS diagnostics (
            id TEXT PRIMARY KEY,
            student_id TEXT NOT NULL,
            data_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (student_id) REFERENCES students(id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS hypotheses (
            id TEXT PRIMARY KEY,
            student_id TEXT NOT NULL,
            profession_id TEXT NOT NULL,
            profession_title TEXT NOT NULL,
            industry_id TEXT NOT NULL,
            industry_name TEXT NOT NULL,
            match_score INTEGER NOT NULL,
            explanation TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (student_id) REFERENCES students(id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS roadmaps (
            id TEXT PRIMARY KEY,
            student_id TEXT NOT NULL,
            hypothesis_id TEXT NOT NULL,
            profession_id TEXT NOT NULL,
            profession_title TEXT NOT NULL,
            progress_percentage INTEGER DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (student_id) REFERENCES students(id),
            FOREIGN KEY (hypothesis_id) REFERENCES hypotheses(id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS roadmap_steps (
            id TEXT PRIMARY KEY,
            roadmap_id TEXT NOT NULL,
            stage_number INTEGER NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            organization_id TEXT,
            organization_name TEXT,
            organization_city TEXT,
            organization_address TEXT,
            format TEXT NOT NULL,
            trial_id TEXT,
            status TEXT DEFAULT 'pending',
            due_date TEXT,
            is_custom_by_counselor INTEGER DEFAULT 0,
            counselor_note TEXT,
            FOREIGN KEY (roadmap_id) REFERENCES roadmaps(id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS trial_feedbacks (
            id TEXT PRIMARY KEY,
            student_id TEXT NOT NULL,
            step_id TEXT NOT NULL,
            trial_id TEXT NOT NULL,
            rating_interest INTEGER NOT NULL,
            difficulty_level TEXT NOT NULL,
            key_takeaway TEXT NOT NULL,
            future_readiness TEXT NOT NULL,
            submitted_at TEXT NOT NULL,
            FOREIGN KEY (student_id) REFERENCES students(id),
            FOREIGN KEY (step_id) REFERENCES roadmap_steps(id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS partner_trial_overrides (
            trial_id TEXT PRIMARY KEY,
            organization_id TEXT NOT NULL,
            verified_at TEXT NOT NULL,
            is_active INTEGER DEFAULT 1,
            custom_slots_json TEXT
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS offered_trials (
            step_id TEXT REFERENCES roadmap_steps(id) ON DELETE CASCADE,
            trial_id TEXT NOT NULL,
            PRIMARY KEY(step_id,trial_id)
        )
        """)
        # Старые версии удаляли гипотезы, на которые ещё ссылаются маршруты.
        cursor.execute("BEGIN IMMEDIATE")
        if "diagnostic_id" not in {
            r["name"] for r in cursor.execute("PRAGMA table_info(hypotheses)")
        }:
            cursor.execute("""INSERT OR IGNORE INTO offered_trials SELECT id,trial_id FROM roadmap_steps
                WHERE stage_number=2 AND trial_id IS NOT NULL""")
            cursor.execute(
                "ALTER TABLE hypotheses ADD COLUMN diagnostic_id TEXT REFERENCES diagnostics(id)"
            )
            cursor.execute("""
                INSERT OR IGNORE INTO hypotheses
                (id,student_id,profession_id,profession_title,industry_id,industry_name,
                 match_score,explanation,status,created_at)
                SELECT hypothesis_id,student_id,profession_id,profession_title,'','Архив',
                       0,'Исходная оценка не сохранилась','archived',created_at
                FROM roadmaps WHERE hypothesis_id NOT IN (SELECT id FROM hypotheses)
            """)
        conn.commit()
