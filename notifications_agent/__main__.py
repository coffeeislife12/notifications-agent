"""
Entry point: python -m notifications_agent
"""

import os

from .monitors import BrowserMonitor, GraphApiMonitor


def main() -> None:
    if os.environ.get("TEAMS_TEAM_IDS", "").strip():
        monitor = GraphApiMonitor()
    else:
        monitor = BrowserMonitor()
    monitor.run()


if __name__ == "__main__":
    main()
