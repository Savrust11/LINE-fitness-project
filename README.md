# Withings → LINE Weight Update System — Phase 1

Automatically posts weight measurements from a **Withings Body Smart** scale to a **LINE group** every time a new measurement is detected.

```
[Withings Scale] → [Withings Cloud] → [Python Poller] → [LINE Group]
```

---

## Project Structure

```
Withing_scale/
├── main.py           # Entry point & job orchestration
├── config.py         # Centralised configuration (reads .env)
├── withings_api.py   # Withings OAuth2 + weight fetching
├── line_bot.py       # LINE Messaging API push client
├── state.py          # Duplicate-prevention (last-sent tracker)
├── mock_data.py      # Mock weight data for offline testing
├── scheduler.py      # APScheduler configuration
├── requirements.txt
├── env.example       # Copy → .env and fill in credentials
└── .gitignore
```

---

## Quick Start (5 minutes)

### 1 — Install dependencies

```bash
cd /path/to/Withing_scale
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2 — Configure environment

```bash
cp env.example .env
# Open .env and fill in your credentials (see Setup sections below)
```

### 3 — Test with mock data first (no credentials needed)

```bash
# Set MOCK_MODE=true in .env  OR  use the --mock flag:
python main.py --mock --once
```

Expected output:
```
2026-05-06 08:30:00  [INFO    ]  __main__ — MOCK MODE — no real API calls will be made.
2026-05-06 08:30:00  [INFO    ]  __main__ — [MOCK] Using mock weight data.
2026-05-06 08:30:00  [INFO    ]  __main__ — New measurement: 72.4 kg — posting to LINE…
2026-05-06 08:30:00  [INFO    ]  line_bot — LINE push message delivered successfully.
```

### 4 — Authorize with Withings (one time only)

```bash
python main.py --setup
```

A browser window opens → sign in to Withings → approve access → tokens are saved to `tokens.json`.

### 5 — Run the scheduler

```bash
python main.py
```

The scheduler polls every 5 minutes (configurable via `POLL_INTERVAL_MINUTES`).

---

## Withings Developer Setup

1. Go to **https://developer.withings.com/dashboard** and sign in.
2. Click **Create an application**.
   - Application name: anything (e.g. "Scale LINE Bot")
   - Application type: **Public API integration**
3. Under **Callback URLs**, add exactly:
   ```
   http://localhost:8080/callback
   ```
4. Copy the **Client ID** and **Client Secret** into your `.env`:
   ```
   WITHINGS_CLIENT_ID=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   WITHINGS_CLIENT_SECRET=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   WITHINGS_REDIRECT_URI=http://localhost:8080/callback
   ```

---

## LINE Bot Setup

### Step 1 — Create a Messaging API channel

1. Go to **https://developers.line.biz/console/** and sign in.
2. Create a **Provider** (if you don't have one).
3. Inside the Provider, click **Create a new channel** → **Messaging API**.
4. Fill in the channel name, description, and category.

### Step 2 — Get the Channel Access Token

1. Open the channel → **Messaging API** tab.
2. Scroll to **Channel access token (long-lived)** → click **Issue**.
3. Copy the token into your `.env`:
   ```
   LINE_CHANNEL_ACCESS_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   ```

### Step 3 — Get the LINE Group ID

The bot must be **added to the group first**, then you can retrieve the Group ID.

**Method A — Webhook (recommended)**

1. Under **Messaging API** → set a Webhook URL (e.g. using [ngrok](https://ngrok.com/) for local testing).
2. Enable **Use webhook**.
3. Add the bot to your LINE group.
4. Send any message in the group; the webhook payload contains `source.groupId`.

**Method B — Quick script**

After adding the bot to the group, run this one-liner to print any incoming event:

```python
# save as get_group_id.py and run with Flask + ngrok
from flask import Flask, request
app = Flask(__name__)

@app.route("/webhook", methods=["POST"])
def webhook():
    print(request.json)
    return "OK"

app.run(port=5000)
```

The `groupId` will appear in the printed JSON as `event["source"]["groupId"]`.

4. Copy the Group ID into your `.env`:
   ```
   LINE_GROUP_ID=Cxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   ```

---

## All CLI Commands

| Command | Description |
|---------|-------------|
| `python main.py --setup` | One-time Withings OAuth2 authorization |
| `python main.py` | Start continuous scheduler (5-min polling) |
| `python main.py --once` | Single check then exit |
| `python main.py --mock` | Scheduler with mock data |
| `python main.py --mock --once` | Single mock check (no credentials needed) |
| `python main.py --reset-state` | Clear last-sent state (re-post next measurement) |

---

## Cron Configuration (alternative to APScheduler)

If you prefer system cron over the built-in scheduler, use `--once` and schedule it yourself:

```bash
# Edit crontab
crontab -e

# Run every 5 minutes
*/5 * * * * /path/to/.venv/bin/python /path/to/Withing_scale/main.py --once >> /tmp/withing_scale.log 2>&1
```

> When using cron, set `MOCK_MODE=false` in `.env` and make sure `tokens.json` / `state.json` paths are absolute (or update `TOKEN_FILE` / `STATE_FILE` in `.env`).

---

## Environment Variables Reference

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `WITHINGS_CLIENT_ID` | Yes* | — | Withings app Client ID |
| `WITHINGS_CLIENT_SECRET` | Yes* | — | Withings app Client Secret |
| `WITHINGS_REDIRECT_URI` | No | `http://localhost:8080/callback` | OAuth2 redirect URI |
| `LINE_CHANNEL_ACCESS_TOKEN` | Yes | — | LINE channel long-lived token |
| `LINE_GROUP_ID` | Yes | — | Target LINE group ID |
| `MOCK_MODE` | No | `false` | Use mock data when `true` |
| `POLL_INTERVAL_MINUTES` | No | `5` | Polling interval in minutes |
| `TOKEN_FILE` | No | `tokens.json` | Path to store OAuth2 tokens |
| `STATE_FILE` | No | `state.json` | Path to store last-sent state |

\* Not required when `MOCK_MODE=true`

---

## LINE Message Format

```
⚖️ Weight Update
━━━━━━━━━━━━━━━━
Weight : 72.4 kg
Time   : 08:30 AM
Date   : May 06, 2026
━━━━━━━━━━━━━━━━
Keep it up! 💪
```

---

## How Duplicate Prevention Works

`state.json` stores the Unix timestamp of the **last successfully posted** measurement:

```json
{
  "last_sent_timestamp": 1746518400
}
```

On each poll, if the latest measurement timestamp ≤ the stored value, the message is skipped. This survives process restarts.

To force a re-post (e.g. after testing):

```bash
python main.py --reset-state
```

---

## Security Notes

- `tokens.json` and `state.json` contain sensitive OAuth2 tokens — both are listed in `.gitignore`.
- Never commit your `.env` file.
- The local OAuth2 callback server only listens on `localhost` and exits after one request.
