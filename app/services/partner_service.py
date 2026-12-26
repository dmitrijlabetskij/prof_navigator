"""Общий каталог для кабинета и маршрутов."""

import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from app.database import get_connection
from app.services.graph_service import graph_service

ZONE = ZoneInfo("Asia/Yekaterinburg")


def now():
    return datetime.now(ZONE)


def parse_slot(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?", value
    ):
        raise ValueError("Укажите местное время в формате ГГГГ-ММ-ДД ЧЧ:ММ")
    return datetime.fromisoformat(value).replace(tzinfo=ZONE)


def future_slots(values, instant):
    result = set()
    for value in values:
        try:
            slot = parse_slot(value)
        except ValueError:
            continue
        if slot > instant:
            result.add(
                slot.strftime("%Y-%m-%d %H:%M:%S" if slot.second else "%Y-%m-%d %H:%M")
            )
    return sorted(result)


def extra_slots(row):
    if row and row["custom_slots_json"]:
        try:
            values = json.loads(row["custom_slots_json"])
            if isinstance(values, list):
                return values
        except ValueError:
            pass
    return []


def lookup(trial_id):
    trial = graph_service.vocational_trials.get(trial_id)
    if not trial:
        raise ValueError("Неизвестная проба")
    return trial


class PartnerService:
    @staticmethod
    def get_partner_trials(org_id=None):
        with get_connection() as conn:
            overrides = {
                r["trial_id"]: r
                for r in conn.execute("SELECT * FROM partner_trial_overrides")
            }
        instant = now()
        result = []
        for t in graph_service.get_all_trials():
            if org_id and org_id != t["organization_id"]:
                continue
            row = overrides.get(t["id"])
            active = bool(t.get("is_active", True) and (not row or row["is_active"]))
            org = graph_service.get_organization(t["organization_id"])
            slots = future_slots(
                t.get("available_slots", []) + extra_slots(row), instant
            )
            result.append(
                dict(
                    t,
                    organization_name=org["name"],
                    organization_city=org["city"],
                    profession_title=graph_service.get_profession(t["profession_id"])[
                        "title"
                    ],
                    is_active=active,
                    available_slots=slots if active else [],
                    partner_verified=bool(
                        row["verified_at"] if row else t.get("partner_verified")
                    ),
                    verification_date=row["verified_at"]
                    if row
                    else t.get("verification_date"),
                )
            )
        return result

    @staticmethod
    def verify_trial(trial_id, org_id):
        if lookup(trial_id)["organization_id"] != org_id:
            raise ValueError("Проба не принадлежит организации")
        stamp = now().isoformat(timespec="seconds")
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO partner_trial_overrides(trial_id,organization_id,verified_at)
                VALUES (?,?,?) ON CONFLICT(trial_id) DO UPDATE SET verified_at=excluded.verified_at,
                organization_id=excluded.organization_id
            """,
                (trial_id, org_id, stamp),
            )
            conn.commit()
        return {"trial_id": trial_id, "status": "verified", "verified_at": stamp}

    @staticmethod
    def add_trial_slot(trial_id, new_slot_datetime):
        trial = lookup(trial_id)
        with get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM partner_trial_overrides WHERE trial_id=?", (trial_id,)
            ).fetchone()
            if not trial.get("is_active", True) or (row and not row["is_active"]):
                raise ValueError("Проба неактивна")
            instant = now()
            parse_slot(new_slot_datetime)
            new = future_slots([new_slot_datetime], instant)
            if not new:
                raise ValueError("Нужна будущая дата по Екатеринбургу")
            extras = extra_slots(row)
            current = future_slots(trial.get("available_slots", []) + extras, instant)
            if new[0] in current:
                raise ValueError("Дата уже есть в расписании")
            conn.execute(
                """
                INSERT INTO partner_trial_overrides(trial_id,organization_id,verified_at,custom_slots_json)
                VALUES (?,?,'',?) ON CONFLICT(trial_id) DO UPDATE SET
                custom_slots_json=excluded.custom_slots_json,verified_at=''
            """,
                (trial_id, trial["organization_id"], json.dumps(extras + new)),
            )
            conn.commit()
        return {
            "trial_id": trial_id, "slots": sorted(current + new), "message": "Дата добавлена"
        }
