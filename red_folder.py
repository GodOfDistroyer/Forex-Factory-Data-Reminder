#!/usr/bin/env python3

"""
FOREX FACTORY HIGH IMPACT NEWS -> TELEGRAM

Runs from GitHub Actions every 15 minutes.

WHAT IT DOES
------------
1. Fetches Forex Factory's weekly calendar.
2. Converts event times to IST.
3. Finds HIGH impact events occurring within the next 75 minutes.
4. Sends a Telegram alert for new events.
5. Remembers already-alerted events in sent_events.json.
6. Prevents duplicate Telegram alerts.

TIMEZONE
--------
Asia/Kolkata / IST

IMPORTANT
---------
Telegram credentials are read from GitHub Secrets:

TELEGRAM_TOKEN
TELEGRAM_CHAT_ID
"""

import os
import json
import requests

from datetime import datetime, timezone, timedelta
from dateutil import parser as date_parser


# ============================================================
# CONFIG
# ============================================================

CALENDAR_JSON_URL = (
    "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
)

DISPLAY_TZ = timezone(timedelta(hours=5, minutes=30))

# Look ahead 75 minutes.
# 75 is intentional because GitHub Actions scheduled jobs
# can sometimes start a few minutes late.
WINDOW_MINUTES = 75

SENT_EVENTS_FILE = "sent_events.json"

TELEGRAM_TOKEN = os.environ.get("7812172781:AAGPN23oZqCV4br2C_WQYWDQswHSLvqrKhc")
TELEGRAM_CHAT_ID = os.environ.get("7035839910")


# ============================================================
# VALIDATE CONFIG
# ============================================================

def validate_config():

    if not TELEGRAM_TOKEN:
        raise RuntimeError(
            "TELEGRAM_TOKEN GitHub Secret is missing."
        )

    if not TELEGRAM_CHAT_ID:
        raise RuntimeError(
            "TELEGRAM_CHAT_ID GitHub Secret is missing."
        )


# ============================================================
# LOAD SENT EVENTS
# ============================================================

def load_sent_events():

    if not os.path.exists(SENT_EVENTS_FILE):
        return {}

    try:

        with open(
            SENT_EVENTS_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

            if isinstance(data, dict):
                return data

    except Exception as e:

        print(
            f"WARNING: Could not read {SENT_EVENTS_FILE}: {e}"
        )

    return {}


# ============================================================
# SAVE SENT EVENTS
# ============================================================

def save_sent_events(sent_events):

    with open(
        SENT_EVENTS_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            sent_events,
            file,
            indent=2,
            ensure_ascii=False
        )


# ============================================================
# FETCH FOREX FACTORY
# ============================================================

def fetch_schedule():

    print()
    print("Fetching Forex Factory calendar...")

    response = requests.get(
        CALENDAR_JSON_URL,
        timeout=20,
        headers={
            "User-Agent": "Mozilla/5.0"
        }
    )

    response.raise_for_status()

    data = response.json()

    if not isinstance(data, list):

        raise RuntimeError(
            "Forex Factory response is not a list."
        )

    print(
        f"Calendar events received: {len(data)}"
    )

    return data


# ============================================================
# CREATE UNIQUE EVENT ID
# ============================================================

def get_event_id(event):

    event_date = str(event.get("date", ""))

    currency = str(
        event.get("country", "")
    ).strip()

    title = str(
        event.get("title", "")
    ).strip()

    return (
        f"{event_date}|"
        f"{currency}|"
        f"{title}"
    )


# ============================================================
# FIND UPCOMING HIGH IMPACT EVENTS
# ============================================================

def find_upcoming_events(schedule):

    now = datetime.now(DISPLAY_TZ)

    window_end = (
        now +
        timedelta(minutes=WINDOW_MINUTES)
    )

    print()
    print(
        "Current IST :",
        now.strftime("%Y-%m-%d %H:%M:%S")
    )

    print(
        "Checking    :",
        now.strftime("%H:%M"),
        "→",
        window_end.strftime("%H:%M"),
        "IST"
    )

    upcoming = []

    for event in schedule:

        # ----------------------------------------------------
        # HIGH IMPACT ONLY
        # ----------------------------------------------------

        impact = str(
            event.get("impact", "")
        ).lower().strip()

        if impact != "high":
            continue

        # ----------------------------------------------------
        # PARSE EVENT TIME
        # ----------------------------------------------------

        try:

            event_dt = date_parser.parse(
                event["date"]
            )

            event_dt = event_dt.astimezone(
                DISPLAY_TZ
            )

        except (
            ValueError,
            KeyError,
            TypeError
        ):

            continue

        # ----------------------------------------------------
        # EVENT MUST BE IN NEXT 75 MINUTES
        # ----------------------------------------------------

        if now <= event_dt <= window_end:

            event_copy = dict(event)

            event_copy["_event_dt"] = event_dt

            event_copy["_event_id"] = (
                get_event_id(event)
            )

            upcoming.append(event_copy)

    upcoming.sort(
        key=lambda e: e["_event_dt"]
    )

    return upcoming


# ============================================================
# BUILD TELEGRAM MESSAGE
# ============================================================

def build_message(events):

    if not events:
        return None

    now = datetime.now(DISPLAY_TZ)

    lines = []

    lines.append(
        "🔴 *HIGH IMPACT NEWS ALERT*"
    )

    lines.append("")

    lines.append(
        f"📅 {now.strftime('%d %b %Y')}"
    )

    lines.append(
        "🇮🇳 All times are IST"
    )

    lines.append(
        "⏰ News within the next 75 minutes"
    )

    lines.append("")

    for event in events:

        event_dt = event["_event_dt"]

        currency = (
            event.get("country")
            or "—"
        )

        title = (
            event.get("title")
            or "Unknown Event"
        )

        forecast = (
            event.get("forecast")
            or "—"
        )

        previous = (
            event.get("previous")
            or "—"
        )

        # Calculate minutes remaining

        minutes_left = int(
            (
                event_dt - now
            ).total_seconds() / 60
        )

        lines.append(
            "━━━━━━━━━━━━━━━━━━"
        )

        lines.append(
            f"⏰ *{event_dt.strftime('%I:%M %p')} IST*"
        )

        lines.append(
            f"🚨 In approximately *{max(minutes_left, 0)} min*"
        )

        lines.append(
            f"💰 Currency: *{currency}*"
        )

        lines.append(
            f"🔴 Event: *{title}*"
        )

        lines.append(
            f"📊 Forecast: `{forecast}`"
        )

        lines.append(
            f"📉 Previous: `{previous}`"
        )

    lines.append(
        "━━━━━━━━━━━━━━━━━━"
    )

    lines.append("")

    lines.append(
        "⚠️ *High volatility possible*"
    )

    return "\n".join(lines)


# ============================================================
# SEND TELEGRAM
# ============================================================

def send_telegram(message):

    url = (
        f"https://api.telegram.org/"
        f"bot{TELEGRAM_TOKEN}/sendMessage"
    )

    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown"
    }

    response = requests.post(
        url,
        data=payload,
        timeout=20
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):

        raise RuntimeError(
            f"Telegram API error: {result}"
        )

    print(
        "Telegram message sent successfully."
    )


# ============================================================
# CLEAN OLD SENT EVENTS
# ============================================================

def cleanup_old_events(sent_events):

    now = datetime.now(DISPLAY_TZ)

    cutoff = (
        now -
        timedelta(days=7)
    )

    cleaned = {}

    for event_id, timestamp in sent_events.items():

        try:

            sent_time = date_parser.parse(
                timestamp
            )

            if sent_time >= cutoff:

                cleaned[event_id] = timestamp

        except Exception:

            # Keep malformed entries rather than
            # accidentally creating duplicates.
            cleaned[event_id] = timestamp

    return cleaned


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 70)
    print("FOREX FACTORY HIGH IMPACT NEWS ALERT")
    print("=" * 70)

    validate_config()

    sent_events = load_sent_events()

    sent_events = cleanup_old_events(
        sent_events
    )

    schedule = fetch_schedule()

    upcoming = find_upcoming_events(
        schedule
    )

    print()
    print(
        f"High-impact events in window: "
        f"{len(upcoming)}"
    )

    new_events = []

    for event in upcoming:

        event_id = event["_event_id"]

        if event_id in sent_events:

            event_dt = event["_event_dt"]

            print(
                "Already alerted:",
                event_dt.strftime(
                    "%Y-%m-%d %H:%M"
                ),
                event.get("country"),
                event.get("title")
            )

            continue

        new_events.append(event)

    # --------------------------------------------------------
    # NOTHING NEW
    # --------------------------------------------------------

    if not new_events:

        print()
        print(
            "No NEW high-impact events."
        )

        print(
            "No Telegram message sent."
        )

        # Still save cleanup changes
        save_sent_events(sent_events)

        return

    # --------------------------------------------------------
    # BUILD MESSAGE
    # --------------------------------------------------------

    message = build_message(
        new_events
    )

    # --------------------------------------------------------
    # SEND TELEGRAM
    # --------------------------------------------------------

    send_telegram(message)

    # --------------------------------------------------------
    # MARK EVENTS AS SENT
    # --------------------------------------------------------

    now_iso = (
        datetime.now(DISPLAY_TZ)
        .isoformat()
    )

    for event in new_events:

        event_id = event["_event_id"]

        sent_events[event_id] = now_iso

        print(
            "Marked as sent:",
            event["_event_id"]
        )

    save_sent_events(
        sent_events
    )

    print()
    print(
        f"Sent {len(new_events)} new alert(s)."
    )

    print(
        "Done."
    )


if __name__ == "__main__":
    main()
