"""Фильтрация и сортировка вариантов для конкретного ученика."""

import json

from app.services.graph_service import graph_service
from app.services.partner_service import PartnerService


def rank(items, profile, completed, trial):
    ranked = []
    for item in items:
        if not item.get("is_active", True) or any(
            item.get(k) is not None and item[k] <= 0
            for k in ("available_places", "capacity_per_group")
        ):
            continue
        if trial and not item["available_slots"]:
            continue
        org = graph_service.get_organization(item["organization_id"])
        local = org["city"] == profile["city"]
        mode = item.get("mode") or (
            "онлайн" if "онлайн" in item.get("format", "").lower() else "очно"
        )
        remote = mode == "онлайн"
        if not local and not remote and profile.get("can_travel") is False:
            continue
        warnings = []
        if not local and not remote and profile.get("can_travel") is None:
            warnings.append("возможность поездки")
        if item.get("available_places") is None:
            warnings.append("места")
        eligible = True
        for key, label in (("age", "возраст"), ("grade", "класс")):
            value = profile.get(key)
            low, high = item.get("min_" + key), item.get("max_" + key)
            if value is None or (low is None and high is None):
                warnings.append(label)
            elif (low is not None and value < low) or (
                high is not None and value > high
            ):
                eligible = False
        if not eligible:
            continue
        level = item.get("level", "")
        degree = "СПО" if "СПО" in level else "вуз"
        order = (
            item["id"] in completed,
            bool(
                level
                and profile.get("education_level")
                and degree != profile["education_level"]
            ),
            bool(
                profile.get("preferred_format") and mode != profile["preferred_format"]
            ),
            not (local or remote),
            len(warnings),
            item.get("available_slots", []),
            item["id"],
        )
        ranked.append(
            (
                order,
                dict(
                    item,
                    organization_name=org["name"],
                    organization_city=org["city"],
                    organization_address=org.get("address"),
                    check=warnings,
                    format=item.get("format", "Формат уточняется"),
                ),
            )
        )
    return [item for _, item in sorted(ranked, key=lambda pair: pair[0])]


def choices(conn, student_id, profession_id):
    row = conn.execute(
        "SELECT data_json FROM diagnostics WHERE student_id=? ORDER BY rowid DESC LIMIT 1",
        (student_id,),
    ).fetchone()
    profile = (
        json.loads(row[0])
        if row
        else dict(
            conn.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
        )
    )
    done = {
        r[0]
        for r in conn.execute(
            "SELECT trial_id FROM trial_feedbacks WHERE student_id=?", (student_id,)
        )
    }
    trials = [
        t
        for t in PartnerService.get_partner_trials()
        if t["profession_id"] == profession_id and t["is_active"]
    ]
    education = graph_service.get_edu_programs_for_profession(profession_id)
    reason = (
        "Нет подходящих проб"
        if any(t["available_slots"] for t in trials)
        else "Нет будущих дат"
    )
    return (
        rank(trials, profile, done, True),
        rank(education, profile, done, False),
        reason,
    )
