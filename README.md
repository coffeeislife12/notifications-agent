# Notifications Agent (MS Teams)

Monitors MS Teams channels and plays an alert whenever there's a new message in your monitored channels.

## Setup (No App Registration)

Uses your browser session—sign in with your account, no Azure AD app needed.

### 1. Install & Run

```bash
cd notifications-agent
./run.sh
```

Uses [uv](https://docs.astral.sh/uv/) for fast dependency management when installed; otherwise falls back to pip.

### 2. First Run

1. A Chromium window opens with Teams
2. Sign in with your Microsoft 365 account if prompted
3. Navigate to the channel you want to monitor
4. Leave the tab on that channel—the script polls for new messages and plays an alert when it detects them

### 3. Optional

- `TEAMS_CHANNEL_URL` – Channel URL(s) to open directly. Use comma-separated URLs for multiple channels.
- **`TEAMS_TEAM_IDS`** – For **reliable** detection, set to comma-separated team UUIDs. Uses Graph API instead of DOM polling. Get team IDs from Teams → team → … → Get link to team.
- **`TEAMS_MONITORED_CHANNELS`** – Comma-separated channel name patterns to monitor (case-insensitive partial match). Required when using Graph API mode. E.g. `security alerts,monitoring`.
- **`NOTIFICATIONS_DEBUG=1`** – Verbose logging for DOM polling (page URL, text length, change detection).

## How It Works

- Uses Playwright to open Teams in a browser
- Polls the page for message content changes
- When new content appears → **Alert sound** via `afplay` (macOS)
- Login persists in `.teams_browser_data/` so you don't re-auth every run
