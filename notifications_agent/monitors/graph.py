"""
Graph API monitor - reliable polling via Microsoft Graph.
Requires TEAMS_TEAM_IDS (comma-separated team UUIDs).
"""

import json
import os
import re
import time
from datetime import datetime, timezone

import requests

from ..common import PROJECT_ROOT, play_alert, setup_logging
from .base import BaseMonitor

log = setup_logging(__name__)

TEAM_IDS_ENV = "TEAMS_TEAM_IDS"
POLL_INTERVAL_ENV = "TEAMS_POLL_INTERVAL"
MONITORED_CHANNELS_ENV = "TEAMS_MONITORED_CHANNELS"
STATE_FILE = ".notifications_state.json"
GRAPH_BASE = "https://graph.microsoft.com/v1.0"


class GraphApiMonitor(BaseMonitor):
    """Monitors Teams channels via Microsoft Graph API."""

    def __init__(self) -> None:
        self._state_path = PROJECT_ROOT / STATE_FILE
        self._state: dict = {}

        raw = os.environ.get(MONITORED_CHANNELS_ENV, "").strip()
        if not raw:
            log.error(
                "Set %s to comma-separated channel name patterns to monitor. "
                "E.g. TEAMS_MONITORED_CHANNELS=security alerts,monitoring",
                MONITORED_CHANNELS_ENV,
            )
            raise SystemExit(1)
        self._monitored_channels = [c.strip().lower() for c in raw.split(",") if c.strip()]

    def _load_state(self) -> dict:
        if self._state_path.exists():
            try:
                return json.loads(self._state_path.read_text())
            except Exception:
                pass
        return {}

    def _save_state(self, state: dict) -> None:
        self._state_path.write_text(json.dumps(state, indent=2))

    @staticmethod
    def _normalize_name(name: str) -> str:
        return re.sub(r"\s+", " ", (name or "").lower().strip())

    def _channel_matches(self, name: str) -> bool:
        norm = self._normalize_name(name)
        return any(m in norm for m in self._monitored_channels)

    def _get_graph_token(self) -> str:
        from azure.identity import ClientSecretCredential, InteractiveBrowserCredential

        tenant_id = os.environ.get("AZURE_TENANT_ID")
        client_id = os.environ.get("AZURE_CLIENT_ID")
        client_secret = os.environ.get("AZURE_CLIENT_SECRET")

        if tenant_id and client_id and client_secret:
            cred = ClientSecretCredential(
                tenant_id=tenant_id,
                client_id=client_id,
                client_secret=client_secret,
            )
        else:
            cred = InteractiveBrowserCredential(
                client_id=client_id or "04b07795-8ddb-461a-bbee-02f9e1bf7b46"
            )

        return cred.get_token("https://graph.microsoft.com/.default").token

    def _graph_get(self, token: str, path: str, params: dict | None = None) -> dict:
        url = f"{GRAPH_BASE}{path}"
        r = requests.get(
            url,
            headers={"Authorization": f"Bearer {token}"},
            params=params,
            timeout=30,
        )
        r.raise_for_status()
        return r.json()

    def _list_channels(self, token: str, team_id: str) -> list[tuple[str, str]]:
        try:
            data = self._graph_get(token, f"/teams/{team_id}/channels")
            return [(c["id"], c.get("displayName", "")) for c in data.get("value", [])]
        except Exception as e:
            log.warning("Could not list channels for team %s: %s", team_id, e)
        return []

    def _get_latest_messages(
        self, token: str, team_id: str, channel_id: str, top: int = 5
    ) -> list[tuple[str, str, str, str]]:
        try:
            data = self._graph_get(
                token,
                f"/teams/{team_id}/channels/{channel_id}/messages",
                params={"$top": top},
            )
            out = []
            for m in data.get("value", []):
                msg_id = m.get("id")
                created = m.get("createdDateTime")
                from_ = m.get("from", {})
                user = from_.get("user", {})
                display = user.get("displayName", "unknown")
                body = m.get("body", {})
                content = re.sub(r"<[^>]+>", "", body.get("content") or "")[:200].strip()
                out.append((msg_id, created, display, content))
            return out
        except Exception as e:
            log.warning("Could not get messages for channel %s: %s", channel_id, e)
        return []

    def run(self) -> None:
        team_ids_raw = os.environ.get(TEAM_IDS_ENV, "").strip()
        if not team_ids_raw:
            log.error(
                "Set TEAMS_TEAM_IDS (comma-separated) to the Teams you want to monitor. "
                "E.g. TEAMS_TEAM_IDS=uuid1,uuid2"
            )
            raise SystemExit(1)

        team_ids = [t.strip() for t in team_ids_raw.split(",") if t.strip()]
        poll_interval = int(os.environ.get(POLL_INTERVAL_ENV, "30"))

        self._state = self._load_state()

        log.info("Authenticating...")
        token = self._get_graph_token()

        targets: list[tuple[str, str, str]] = []
        for team_id in team_ids:
            for ch_id, ch_name in self._list_channels(token, team_id):
                if self._channel_matches(ch_name):
                    targets.append((team_id, ch_id, ch_name))
                    log.info("Monitoring: %s / %s (%s)", team_id[:8], ch_name, ch_id[:20])

        if not targets:
            log.warning(
                "No monitored channels found. Ensure TEAMS_TEAM_IDS includes teams "
                "containing channels that match TEAMS_MONITORED_CHANNELS patterns."
            )

        log.info("Notifications Agent (Teams) started. Polling every %ds.", poll_interval)
        log.info("Press Ctrl+C to stop.")

        token_refresh_interval = 50 * 60
        last_token_refresh = time.time()

        while True:
            try:
                if time.time() - last_token_refresh > token_refresh_interval:
                    token = self._get_graph_token()
                    last_token_refresh = time.time()

                for team_id, channel_id, channel_name in targets:
                    key = f"{team_id}:{channel_id}"
                    for msg_id, created, sender, body in self._get_latest_messages(
                        token, team_id, channel_id
                    ):
                        last = self._state.get(key)
                        if last != msg_id:
                            self._state[key] = msg_id
                            self._save_state(self._state)
                            if last is not None:
                                try:
                                    msg_time = datetime.fromisoformat(
                                        created.replace("Z", "+00:00")
                                    )
                                    if msg_time.tzinfo is None:
                                        msg_time = msg_time.replace(tzinfo=timezone.utc)
                                    age_sec = (
                                        datetime.now(timezone.utc) - msg_time
                                    ).total_seconds()
                                    if age_sec > 600:
                                        continue
                                except Exception:
                                    pass
                                log.info(
                                    "Alert! New message in %s from %s",
                                    channel_name,
                                    sender,
                                )
                                if body:
                                    log.info(
                                        "Message: %s",
                                        body[:300] + "..." if len(body) > 300 else body,
                                    )
                                play_alert()
                            break
            except Exception as e:
                log.exception("Poll error: %s", e)

            time.sleep(poll_interval)
