"""Run with python -m tests.browser (Chrome installed locally)."""

import socket
from datetime import datetime
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

import uvicorn
from playwright.sync_api import expect, sync_playwright

from app.main import app
from app.services.partner_service import ZONE


def scenario(page, url):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "dialog",
        lambda dialog: (
            dialog.accept("2030-01-02 12:00")
            if dialog.type == "prompt"
            else dialog.accept()
        ),
    )
    page.set_default_timeout(6000)
    page.goto(url)
    loc = page.locator
    tabs = loc(".role-tab")
    loc("#holland-chips input[value=I]").check()
    loc("button[onclick='fillDemoStudent()']").click()
    loc("#diagnostic-form button[type=submit]").click()
    expect(loc(".hypothesis-card")).to_have_count(4)
    timeline = loc("#roadmap-timeline")
    expect(timeline).to_contain_text("Нет будущих дат")
    loc(".hypothesis-card button").nth(1).click()
    expect(loc(".hypothesis-card").nth(1)).to_have_class(
        "hypothesis-card active-selected"
    )
    second = loc("#roadmap-card-title").inner_text().split(": ", 1)[1]
    tabs.nth(1).click()
    loc("#counselor-students-table button").first.click()
    target = loc("#counselor-student-content > div").filter(has_text=second)
    target.get_by_text("Добавить шаг").click()
    loc("#cs-step-title").fill("Тест наставника")
    loc("#add-step-form button").click()
    target.locator(".timeline-step").filter(has_text="Тест наставника").get_by_text(
        "Изменить"
    ).click()
    loc("#cs-step-title").fill("Новая задача")
    loc("#add-step-form button").click()
    expect(target).to_contain_text("Новая задача")
    tabs.first.click()
    expect(timeline).to_contain_text("Новая задача")
    tabs.nth(1).click()
    target.locator(".timeline-step").filter(has_text="Новая задача").get_by_text(
        "Удалить"
    ).click()
    expect(target).not_to_contain_text("Новая задача")
    tabs.nth(2).click()
    first = loc("#partner-trials-table tr").first
    first.get_by_text("Добавить слот", exact=False).click()
    expect(first).to_contain_text("2030-01-02")
    tabs.first.click()
    loc(".hypothesis-card button").first.click()
    expect(timeline).to_contain_text("2030-01-02")
    page.reload()
    expect(timeline).to_contain_text("2030-01-02")
    timeline.get_by_text("Пройти пробу", exact=False).click()
    loc("#fb-key-takeaway").fill("Мой тестовый отзыв")
    loc("#feedback-form button[type=submit]").click()
    expect(timeline).to_contain_text("Выполнено")
    expect(loc(".hypothesis-card").first).to_contain_text("Подтверждена")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    tabs.nth(1).click()
    loc("#counselor-students-table button").first.click()
    expect(loc("#counselor-student-content")).to_contain_text("Мой тестовый отзыв")
    tabs.first.click()
    loc("button[onclick='resetDiagnostic()']").click()
    loc("#diagnostic-form button[type=submit]").click()
    expect(timeline).not_to_contain_text("Выполнено")
    loc("#history summary").click()
    loc("#older-routes button").last.click()
    expect(timeline).to_contain_text("Выполнено")
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for width, height in [(1280, 800), (375, 812)]:
            with (
                TemporaryDirectory() as tmp,
                patch("app.database.DATABASE_PATH", tmp + "/db.sqlite"),
                patch(
                    "app.services.partner_service.now",
                    return_value=datetime(2030, 1, 1, tzinfo=ZONE),
                ),
                socket.socket() as sock,
            ):
                sock.bind(("127.0.0.1", 0))
                server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
                thread = Thread(
                    target=server.run, kwargs={"sockets": [sock]}, daemon=True
                )
                thread.start()
                page = browser.new_page(
                    viewport={"width": width, "height": height},
                    has_touch=width < 500,
                    is_mobile=width < 500,
                )
                try:
                    import time

                    for _ in range(100):
                        if server.started:
                            break
                        time.sleep(0.05)
                    scenario(page, "http://127.0.0.1:" + str(sock.getsockname()[1]))
                    print(width, height, "OK")
                finally:
                    server.should_exit = True
                    thread.join(5)
                    page.close()
        browser.close()
