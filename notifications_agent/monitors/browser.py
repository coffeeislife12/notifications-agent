"""
Browser monitor - DOM polling via Playwright (no app registration).
Uses browser session; sign in with your account.
"""

import os
import time

from ..common import DEBUG, PROJECT_ROOT, play_alert, setup_logging
from .base import BaseMonitor

log = setup_logging(__name__)


class BrowserMonitor(BaseMonitor):
    """Monitors Teams via Playwright + DOM polling."""

    def __init__(
        self,
        warmup_sec: int = 10,
        debounce_sec: int = 4,
        poll_interval_sec: float = 3.0,
    ) -> None:
        self._warmup = warmup_sec
        self._debounce = debounce_sec
        self._poll_interval = poll_interval_sec
        self._data_dir = PROJECT_ROOT / ".teams_browser_data"

    @staticmethod
    def _get_page_text(page) -> str:
        try:
            return page.evaluate(
                """
                () => {
                    let text = document.body?.innerText?.slice(-1500) || '';
                    for (const f of document.querySelectorAll('iframe')) {
                        try {
                            if (f.contentDocument?.body?.innerText)
                                text += f.contentDocument.body.innerText.slice(-500);
                        } catch (_) {}
                    }
                    return text.slice(-1500);
                }
            """
            ) or ""
        except Exception:
            return ""

    def run(self) -> None:
        from playwright.sync_api import sync_playwright

        urls_raw = os.environ.get("TEAMS_CHANNEL_URL") or "https://teams.microsoft.com"
        channel_urls = [u.strip() for u in urls_raw.split(",") if u.strip()]
        last_text = ""
        last_play = 0.0

        log.info("Launching browser...")
        with sync_playwright() as pw:
            self._data_dir.mkdir(exist_ok=True)
            browser = pw.chromium.launch_persistent_context(
                str(self._data_dir),
                headless=False,
                args=["--disable-blink-features=AutomationControlled"],
            )
            page = browser.pages[0] if browser.pages else browser.new_page()
            for i, url in enumerate(channel_urls):
                if i == 0:
                    page.goto(url, wait_until="domcontentloaded", timeout=60000)
                else:
                    p = browser.new_page()
                    p.goto(url, wait_until="domcontentloaded", timeout=60000)

            log.info(
                "Teams opened. Monitoring %d channel(s). Polling DOM every 3s...",
                len(channel_urls),
            )
            log.info("For reliable detection, set TEAMS_TEAM_IDS and use Graph API mode.")
            if DEBUG:
                log.info(
                    "DEBUG mode: set NOTIFICATIONS_DEBUG=0 to disable verbose logging"
                )

            start = time.time()
            poll_count = 0
            try:
                while True:
                    time.sleep(self._poll_interval)
                    poll_count += 1
                    try:
                        teams_pages = [
                            p
                            for p in browser.pages
                            if "teams" in p.url.lower() or "microsoft" in p.url.lower()
                        ]
                        txt = (
                            "".join(self._get_page_text(p) for p in teams_pages)
                            if teams_pages
                            else self._get_page_text(page)
                        )
                        now = time.time()
                        past_warmup = (now - start) > self._warmup
                        past_debounce = (now - last_play) > self._debounce
                        changed = last_text and txt != last_text

                        if DEBUG and poll_count % 5 == 1:
                            log.info(
                                "poll #%d | pages=%d | len=%d | changed=%s | warmup=%s | debounce=%s",
                                poll_count,
                                len(teams_pages),
                                len(txt),
                                changed,
                                past_warmup,
                                past_debounce,
                            )
                        if DEBUG and changed and not (past_warmup and past_debounce):
                            log.info(
                                "  -> would fire but blocked: warmup=%s debounce=%s",
                                past_warmup,
                                past_debounce,
                            )

                        if not txt:
                            continue
                        if (
                            last_text
                            and txt != last_text
                            and past_warmup
                            and past_debounce
                        ):
                            new_content = (
                                txt[len(last_text) :]
                                if len(txt) > len(last_text)
                                else txt[-300:]
                            )
                            msg_preview = (
                                new_content.strip()[:500]
                                if new_content
                                else txt[-300:].strip()
                            )
                            log.info("Alert! New message detected.")
                            log.info(
                                "Message preview: %s",
                                msg_preview[:200] + "..."
                                if len(msg_preview) > 200
                                else msg_preview,
                            )
                            play_alert()
                            last_play = now
                        last_text = txt
                    except Exception as e:
                        if DEBUG:
                            log.warning("Poll error: %s", e)
            except KeyboardInterrupt:
                pass
            finally:
                browser.close()
