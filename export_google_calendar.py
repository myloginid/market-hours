#!/usr/bin/env python3
"""Export exchange holidays from market_hours.py as ICS for Google Calendar import."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import market_hours as mh

EXCHANGE_LABEL: dict[str, str] = {
    "Asia/Tokyo": "JPX/TSE",
    "Asia/Seoul": "KRX",
    "Asia/Kolkata": "NSE",
    "America/New_York": "NYSE/Nasdaq",
}

# Optional human labels (exchange-local dates).
HOLIDAY_NAMES: dict[str, dict[date, str]] = {
    "Asia/Kolkata": {
        date(2026, 1, 15): "Municipal Corporation Election — Maharashtra",
        date(2026, 1, 26): "Republic Day",
        date(2026, 3, 3): "Holi",
        date(2026, 3, 26): "Shri Ram Navami",
        date(2026, 3, 31): "Shri Mahavir Jayanti",
        date(2026, 4, 3): "Good Friday",
        date(2026, 4, 14): "Dr. Baba Saheb Ambedkar Jayanti",
        date(2026, 5, 1): "Maharashtra Day",
        date(2026, 5, 28): "Bakri Id",
        date(2026, 6, 26): "Muharram",
        date(2026, 9, 14): "Ganesh Chaturthi",
        date(2026, 10, 2): "Mahatma Gandhi Jayanti",
        date(2026, 10, 20): "Dussehra",
        date(2026, 11, 10): "Diwali-Balipratipada",
        date(2026, 11, 24): "Prakash Gurpurb Sri Guru Nanak Dev",
        date(2026, 12, 25): "Christmas",
    },
    "America/New_York": {
        date(2026, 1, 1): "New Year's Day",
        date(2026, 1, 19): "Martin Luther King, Jr. Day",
        date(2026, 2, 16): "Washington's Birthday",
        date(2026, 4, 3): "Good Friday",
        date(2026, 5, 25): "Memorial Day",
        date(2026, 6, 19): "Juneteenth",
        date(2026, 7, 3): "Independence Day (observed)",
        date(2026, 9, 7): "Labor Day",
        date(2026, 11, 26): "Thanksgiving Day",
        date(2026, 12, 25): "Christmas Day",
        date(2027, 1, 1): "New Year's Day",
        date(2027, 1, 18): "Martin Luther King, Jr. Day",
        date(2027, 2, 15): "Washington's Birthday",
        date(2027, 3, 26): "Good Friday",
        date(2027, 5, 31): "Memorial Day",
        date(2027, 6, 18): "Juneteenth (observed)",
        date(2027, 7, 5): "Independence Day (observed)",
        date(2027, 9, 6): "Labor Day",
        date(2027, 11, 25): "Thanksgiving Day",
        date(2027, 12, 24): "Christmas Day (observed)",
    },
}

EARLY_CLOSE_NAMES: dict[date, str] = {
    date(2026, 11, 27): "Day after Thanksgiving",
    date(2026, 12, 24): "Christmas Eve",
    date(2027, 11, 26): "Day after Thanksgiving",
}


def ics_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold_lines(content: str) -> str:
    out: list[str] = []
    for raw in content.splitlines():
        line = raw
        first = True
        while line:
            limit = 75 if first else 74
            if len(line) <= limit:
                out.append((" " + line) if not first else line)
                break
            if first:
                out.append(line[:75])
                line = line[75:]
            else:
                out.append(" " + line[:74])
                line = line[74:]
            first = False
    return "\r\n".join(out) + "\r\n"


def dtstamp() -> str:
    return datetime.now(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ")


def date_to_ics(d: date) -> str:
    return d.strftime("%Y%m%d")


def all_day_vevent(
    *,
    uid: str,
    on: date,
    summary: str,
    description: str,
) -> str:
    end = on + timedelta(days=1)
    return "\r\n".join(
        (
            "BEGIN:VEVENT",
            f"UID:{ics_escape(uid)}",
            f"DTSTAMP:{dtstamp()}",
            f"DTSTART;VALUE=DATE:{date_to_ics(on)}",
            f"DTEND;VALUE=DATE:{date_to_ics(end)}",
            f"SUMMARY:{ics_escape(summary)}",
            f"DESCRIPTION:{ics_escape(description)}",
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        )
    )


def build_calendar() -> str:
    events: list[str] = []

    for tz_key in sorted(mh.EXCHANGE_HOLIDAYS, key=lambda k: mh.MARKET_META.get(k, ("", 99))[1]):
        flag, _order = mh.MARKET_META[tz_key]
        venue = EXCHANGE_LABEL[tz_key]
        names = HOLIDAY_NAMES.get(tz_key, {})
        for on in sorted(mh.EXCHANGE_HOLIDAYS[tz_key]):
            label = names.get(on, "Market holiday")
            summary = f"{flag} {venue} closed — {label}"
            description = (
                f"Full-day closure for {venue}.\n"
                f"Exchange timezone: {tz_key}.\n"
                f"Date (exchange local): {on.isoformat()}."
            )
            uid = f"{tz_key}-{on.isoformat()}-closed@market-hours"
            events.append(
                all_day_vevent(uid=uid, on=on, summary=summary, description=description)
            )

    flag = mh.MARKET_META["America/New_York"][0]
    venue = EXCHANGE_LABEL["America/New_York"]
    for on, close_at in sorted(mh.EXCHANGE_EARLY_CLOSE.get("America/New_York", {}).items()):
        label = EARLY_CLOSE_NAMES.get(on, "Early close")
        summary = f"{flag} {venue} early close — {label} (1:00 PM ET)"
        description = (
            f"Regular cash session ends {close_at.strftime('%H:%M')} America/New_York.\n"
            f"After-hours begins at the same time.\n"
            f"Date: {on.isoformat()}."
        )
        uid = f"America/New_York-{on.isoformat()}-early@market-hours"
        events.append(
            all_day_vevent(uid=uid, on=on, summary=summary, description=description)
        )

    header = "\r\n".join(
        (
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Market Hours//Exchange Holidays//EN",
            "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH",
            "X-WR-CALNAME:Market Hours — Exchange Holidays",
            "X-WR-TIMEZONE:UTC",
        )
    )
    footer = "END:VCALENDAR"
    body = "\r\n".join(events)
    return fold_lines(f"{header}\r\n{body}\r\n{footer}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Write ICS file for Google Calendar (Settings → Import)."
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent / "market-holidays.ics",
        help="Output .ics path (default: ./market-holidays.ics)",
    )
    args = parser.parse_args()
    cal = build_calendar()
    args.output.write_text(cal, encoding="utf-8")
    event_count = cal.count("BEGIN:VEVENT")
    print(f"Wrote {args.output} ({event_count} events)")
    print("Google Calendar: Settings → Import → select this .ics file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())