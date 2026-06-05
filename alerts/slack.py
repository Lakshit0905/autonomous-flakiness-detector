"""Slack webhook notifier with retry/backoff and graceful no-op fallback."""
from __future__ import annotations

import time

import requests

from app.config import get_settings
from app.logging_config import get_logger

logger = get_logger(__name__)


class SlackNotifier:
    """Posts Block-Kit messages to a Slack incoming webhook.

    When Slack is disabled (no webhook configured), every method becomes a
    logged no-op so the rest of the platform runs unchanged in local/demo mode.
    """

    def __init__(self, webhook_url: str | None = None) -> None:
        settings = get_settings()
        self.webhook_url = webhook_url or settings.slack_webhook_url
        self.enabled = bool(settings.slack_enabled and self.webhook_url)
        self.max_retries = settings.slack_max_retries
        self.backoff = settings.slack_retry_backoff_seconds

    # --------------------------- transport ----------------------------- #
    def _post(self, text: str, blocks: list[dict]) -> bool:
        if not self.enabled:
            logger.info("Slack disabled; message suppressed", extra={"text": text})
            return False
        payload = {"text": text, "blocks": blocks}
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = requests.post(self.webhook_url, json=payload, timeout=10)
                if resp.status_code == 200:
                    return True
                logger.warning(
                    "Slack non-200",
                    extra={"status": resp.status_code, "attempt": attempt},
                )
            except requests.RequestException as exc:  # network flake -> retry
                logger.warning(
                    "Slack post failed",
                    extra={"error": str(exc), "attempt": attempt},
                )
            if attempt < self.max_retries:
                time.sleep(self.backoff * attempt)  # linear backoff
        logger.error("Slack delivery exhausted retries", extra={"text": text})
        return False

    @staticmethod
    def _section(text: str) -> dict:
        return {"type": "section", "text": {"type": "mrkdwn", "text": text}}

    # --------------------------- messages ------------------------------ #
    def flaky_detected(self, test_name: str, score: float, risk: str) -> bool:
        text = f"🚨 Flaky Test Detected: {test_name}"
        blocks = [
            self._section("*🚨 Flaky Test Detected*"),
            self._section(
                f"*Test:* `{test_name}`\n"
                f"*Flakiness Score:* {score:.2f}\n"
                f"*Risk:* {risk}"
            ),
        ]
        return self._post(text, blocks)

    def quarantine_applied(self, test_name: str, reason: str) -> bool:
        text = f"🔒 Quarantine Applied: {test_name}"
        blocks = [
            self._section("*🔒 Quarantine Applied*"),
            self._section(f"*Test:* `{test_name}`\n*Reason:* {reason}"),
        ]
        return self._post(text, blocks)

    def test_recovered(self, test_name: str, consecutive_passes: int) -> bool:
        text = f"✅ Test Recovered: {test_name}"
        blocks = [
            self._section("*✅ Test Recovered*"),
            self._section(
                f"*Test:* `{test_name}`\n"
                f"Passed {consecutive_passes} consecutive runs — "
                f"removed from quarantine."
            ),
        ]
        return self._post(text, blocks)
