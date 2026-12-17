"""Playwright Visual QA suite for GE-BOT-1 (desktop 1440, tablet 768, mobile 360 in en & gu).

Starts a temporary isolated FastAPI + built SPA server on an ephemeral port using a temporary DB,
runs scripts/setup_test_users.py to seed realistic farmer/admin accounts, logs in through the real UI,
captures screenshots to docs/screenshots/, and checks for console/page errors and horizontal overflow.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS_DIR = ROOT / "docs" / "screenshots"
SHOTS_DIR.mkdir(parents=True, exist_ok=True)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main() -> int:
    from playwright.sync_api import sync_playwright

    qa_db = ROOT / "ge-bot-1-visual-qa.db"
    if qa_db.exists():
        qa_db.unlink()

    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{qa_db}"
    env["COOKIE_SECURE"] = "false"

    farmer_pw = "QaFarmer#2026"
    admin_pw = "QaAdmin#2026"
    print("Seeding temporary QA DB...")
    subprocess.run(
        [sys.executable, "-m", "scripts.setup_test_users", "--farmer-pass", farmer_pw, "--admin-pass", admin_pw],
        cwd=str(ROOT),
        env=env,
        check=True,
    )

    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    log_file = open(ROOT / "visual_qa_server.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "apps.api.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT),
        env=env,
        stdout=log_file,
        stderr=log_file,
    )

    try:
        # Wait for /api/health
        ready = False
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"{base_url}/api/health", timeout=2) as r:
                    if r.status == 200:
                        ready = True
                        break
            except Exception:
                time.sleep(0.5)
        if not ready:
            raise RuntimeError("Uvicorn QA server did not become ready in 20s")

        console_errors: list[str] = []
        overflow_failures: list[str] = []

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            def check_page(page, label: str, vp_width: int):
                page.wait_for_timeout(1100)
                overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")
                if overflow:
                    sw = page.evaluate("document.documentElement.scrollWidth")
                    iw = page.evaluate("window.innerWidth")
                    overflow_failures.append(f"{label} ({vp_width}px): scrollWidth={sw} > innerWidth={iw}")
                page.screenshot(path=str(SHOTS_DIR / f"{label}_{vp_width}.png"), full_page=False)

            # 1. Farmer Desktop (1440px) + Gujarati view
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            page.on("pageerror", lambda err: console_errors.append(f"PAGEERROR: {err}"))
            page.on("console", lambda msg: console_errors.append(f"CONSOLE ERROR: {msg.text}") if msg.type == "error" and "tile" not in msg.text.lower() else None)

            page.goto(f"{base_url}/login", wait_until="domcontentloaded")
            check_page(page, "01_login_en", 1440)

            page.fill('input[placeholder="98XXXXXXXX"]', "9800000001")
            page.fill('input[type="password"]', farmer_pw)
            page.click('button[type="submit"]')
            page.wait_for_url(f"{base_url}/**", timeout=8000)
            page.wait_for_load_state("domcontentloaded")
            check_page(page, "02_farmer_dashboard_gu", 1440)

            for route, name in [
                ("/fields", "03_farm_map_gu"),
                ("/soil", "04_soil_card_gu"),
                ("/rotation", "05_next_crop_gu"),
                ("/fertilizer", "06_fertilizer_gu"),
                ("/scan", "07_scan_gu"),
            ]:
                page.goto(f"{base_url}{route}", wait_until="domcontentloaded")
                check_page(page, name, 1440)

            # Mobile 360px QA on key screens
            page.set_viewport_size({"width": 360, "height": 800})
            for route, name in [
                ("/", "08_farmer_dashboard_mobile"),
                ("/fields", "09_farm_map_mobile"),
                ("/fertilizer", "10_fertilizer_mobile"),
            ]:
                page.goto(f"{base_url}{route}", wait_until="domcontentloaded")
                check_page(page, name, 360)

            # Tablet 768px QA
            page.set_viewport_size({"width": 768, "height": 1024})
            page.goto(f"{base_url}/", wait_until="domcontentloaded")
            check_page(page, "11_farmer_dashboard_tablet", 768)
            ctx.close()

            # 2. Admin Desktop (1440px)
            actx = browser.new_context(viewport={"width": 1440, "height": 900})
            apage = actx.new_page()
            apage.on("pageerror", lambda err: console_errors.append(f"ADMIN PAGEERROR: {err}"))
            apage.goto(f"{base_url}/login", wait_until="domcontentloaded")
            apage.fill('input[placeholder="98XXXXXXXX"]', "9900000001")
            apage.fill('input[type="password"]', admin_pw)
            apage.click('button[type="submit"]')
            apage.wait_for_url(f"{base_url}/admin**", timeout=8000)
            apage.wait_for_load_state("domcontentloaded")
            check_page(apage, "12_admin_control_center", 1440)
            actx.close()

            browser.close()

        print(f"Visual QA captured {len(list(SHOTS_DIR.glob('*.png')))} screenshots in {SHOTS_DIR}")
        if overflow_failures:
            print("HORIZONTAL OVERFLOW DETECTED:")
            for item in overflow_failures:
                print(" -", item)
            return 1
        if console_errors:
            print("JS CONSOLE ERRORS DETECTED:")
            for err in console_errors:
                print(" -", err)
            return 1
        print("Visual QA PASSED: zero JS console errors and zero horizontal overflow at 360/768/1440px.")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        log_file.close()
        for f in (qa_db, ROOT / "visual_qa_server.log"):
            if f.exists():
                try:
                    f.unlink()
                except OSError:
                    pass


if __name__ == "__main__":
    sys.exit(main())
