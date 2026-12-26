import shutil
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from starlette.testclient import TestClient

from app.database import get_connection, init_db
from app.main import app
from app.services.graph_service import graph_service
from app.services.partner_service import ZONE

SLOTS = "/partner/trials/trial_it_backend/slots"
STEPS = "/counselor/roadmaps/steps"
BASE = {"student_name": "Тест", "city": "Екатеринбург", "grade": 8}


class Navigation(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.db = Path(tmp) / "test.sqlite"
        self.enterContext(patch("app.database.DATABASE_PATH", self.db))
        self.clock = self.enterContext(
            patch(
                "app.services.partner_service.now",
                return_value=datetime(2030, 1, 1, 12, tzinfo=ZONE),
            )
        )
        self.client = self.enterContext(TestClient(app))

    def api(self, path, body=None, method="POST", code=200):
        res = self.client.request(method, "/api/v1" + path, json=body)
        self.assertEqual(res.status_code, code, res.text)
        return res.json().get("data")

    def diagnose(self, **params):
        return self.api(
            "/diagnostic/submit",
            {
                **BASE,
                "selected_interests": ["программирование", "математика"],
                **params,
            },
        )

    def route(self, data, n=0):
        return self.api(
            "/roadmaps/generate",
            {
                "student_id": data["student"]["id"],
                "hypothesis_id": data["hypotheses"][n]["id"],
            },
        )

    def test_scoring(self):
        for params in [{"holland_codes": ["A"]}, {"selected_interests": []}]:
            data = self.diagnose(
                selected_interests=[], holland_codes=params.get("holland_codes", [])
            )
            self.assertEqual([x["match_score"] for x in data["hypotheses"]], [0] * 4)
        social = self.diagnose(selected_interests=[], holland_codes=["S"])[
            "hypotheses"
        ][0]
        self.assertEqual(social["match_score"], 100)
        self.assertNotEqual(
            social["profession_id"], self.diagnose()["hypotheses"][0]["profession_id"]
        )
        self.assertEqual(
            social["profession_id"],
            self.diagnose(selected_interests=["биология"])["hypotheses"][0][
                "profession_id"
            ],
        )

    def test_validation(self):
        for invalid in [
            {"holland_codes": ["X"]},
            {"grade": True},
            {"can_travel": 1},
            {"klimov_preferences": "техника"},
            {"age": -1},
        ]:
            self.api("/diagnostic/submit", {**BASE, **invalid}, code=400)
        for slot in ["2030-01-01 12:00", "2029-12-31 13:15", "2030-02-31 12:00", "bad"]:
            self.api(SLOTS, {"slot": slot}, code=400)
        self.api(SLOTS, {"slot": "2030-01-01T12:01:00"})
        self.api(SLOTS, {"slot": "2030-01-01 12:01"}, code=400)
        data = self.diagnose()
        self.api(
            "/roadmaps/generate",
            {
                "student_id": self.diagnose()["student"]["id"],
                "hypothesis_id": data["hypotheses"][0]["id"],
            },
            code=400,
        )

    def test_alternatives(self):
        sample = graph_service.vocational_trials["trial_it_backend"]

        def trial(key, **values):
            return dict(sample, id=key, available_slots=["2030-02-10 15:00"], **values)

        variants = [
            trial("city", max_grade=9),
            trial(
                "away",
                organization_id="org_kvantorium_vpyshma",
                min_grade=10,
                min_age=16,
            ),
            trial("remote", mode="онлайн", format="онлайн"),
            trial("full", available_places=0),
            trial("off", is_active=False),
        ]
        with patch.dict(
            graph_service.vocational_trials, {t["id"]: t for t in variants}
        ):

            def choice(**prefs):
                return self.route(self.diagnose(**prefs))["steps"][1]

            self.assertEqual(choice()["trial_id"], "city")
            self.assertEqual(choice(preferred_format="онлайн")["trial_id"], "remote")
            senior = {
                "grade": 11,
                "city": "Верхняя Пышма",
                "age": 17,
                "preferred_format": "очно",
            }
            self.assertEqual(choice(**senior)["trial_id"], "away")
            self.assertEqual(len(choice(**senior)["options"]), 2)
            self.assertEqual(choice(**{**senior, "age": 15})["trial_id"], "remote")
            self.assertEqual(
                choice(grade=11, city="Нижний Тагил", can_travel=False)["trial_id"],
                "remote",
            )
            self.assertIn(
                "СПО",
                self.route(self.diagnose(education_level="СПО"))["steps"][3][
                    "description"
                ],
            )

    def test_refresh_and_history(self):
        data = self.diagnose()
        sid = data["student"]["id"]
        first = self.route(data)
        step = first["steps"][1]
        self.assertIsNone(step["trial_id"])
        self.api(
            STEPS + "/" + step["id"],
            {"title": "Правка", "counselor_note": "Совет"},
            "PUT",
        )
        self.api("/roadmaps/steps/" + first["steps"][0]["id"] + "/complete")
        self.api(SLOTS, {"slot": "2030-01-02 15:00"})
        updated = self.route(data)
        self.assertEqual(updated["progress_percentage"], 25)
        self.assertEqual(updated["steps"][1]["title"], "Правка")
        self.assertEqual(
            updated["steps"][1]["options"],
            self.route(self.diagnose())["steps"][1]["options"],
        )
        self.clock.return_value = datetime(2030, 1, 3, tzinfo=ZONE)
        self.assertFalse(self.route(data)["steps"][1]["options"])
        review = {
            "student_id": sid,
            "step_id": step["id"],
            "trial_id": "trial_it_backend",
            "rating_interest": 5,
        }
        self.api("/feedback/submit", {**review, "trial_id": "invalid"}, code=400)
        self.assertEqual(
            self.api("/feedback/submit", review)["new_hypothesis_status"], "confirmed"
        )
        self.api(STEPS + "/" + step["id"], method="DELETE", code=400)
        repeat = self.diagnose(student_id=sid, grade=11)
        self.assertEqual(repeat["student"]["id"], sid)
        self.assertEqual(self.route(data)["progress_percentage"], 50)
        self.assertEqual(
            len(self.api("/hypotheses?student_id=" + sid, method="GET")), 4
        )
        self.assertEqual(
            len(
                self.api("/counselor/students/" + sid + "/roadmaps", method="GET")[
                    "feedbacks"
                ]
            ),
            1,
        )
        with get_connection() as conn:
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM hypotheses WHERE student_id=?", (sid,)
                ).fetchone()[0],
                8,
            )
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_second_route(self):
        data = self.diagnose()
        first = self.route(data)
        second = self.route(data, 1)
        self.api("/roadmaps/steps/" + second["steps"][0]["id"] + "/complete")
        extra = self.api(STEPS, {"roadmap_id": second["id"], "title": "Задача"})
        self.api(STEPS + "/" + extra["id"], {"title": "Новая"}, "PUT")
        changed = self.route(data, 1)
        self.assertEqual(changed["steps"][-1]["title"], "Новая")
        self.assertEqual(changed["progress_percentage"], 20)
        self.api(STEPS + "/" + extra["id"], method="DELETE")
        self.assertEqual(self.route(data, 1)["progress_percentage"], 25)
        self.assertEqual(first, self.route(data))

    def test_migration_copy(self):
        data = self.diagnose()
        rm = self.route(data)
        with get_connection() as conn:
            conn.execute("PRAGMA foreign_keys=OFF")
            conn.execute("DROP TABLE offered_trials")
            conn.execute("ALTER TABLE hypotheses DROP COLUMN diagnostic_id")
            conn.execute("DELETE FROM hypotheses WHERE id=?", (rm["hypothesis_id"],))
            conn.commit()
        copy = shutil.copy(self.db, self.db.with_suffix(".copy"))
        with patch("app.database.DATABASE_PATH", copy):
            init_db()
            init_db()
            self.assertEqual(self.route(data)["id"], rm["id"])
            with get_connection() as conn:
                self.assertEqual(
                    conn.execute("PRAGMA foreign_key_check").fetchall(), []
                )
