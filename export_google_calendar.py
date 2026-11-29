#!/usr/bin/env python3
"""Export market sessions + holidays as ICS for Google Calendar import."""

from __future__ import annotations

import argparse
import re
from datetime import date, datetime, time as dt_time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import market_hours as mh

# RRULE anchor: first Monday on/after 2026-01-01 (exchange-local times apply per session).
SCHEDULE_START = date(2026, 1, 5)
SCHEDULE_END = date(2027, 12, 31)
RRULE_UNTIL_UTC = "20280102T055959Z"

EXCHANGE_LABEL: dict[str, str] = {
    "Asia/Tokyo": "JPX/TSE",
    "Asia/Seoul": "KRX",
    "Asia/Kolkata": "NSE",
    "Asia/Hong_Kong": "HKEX",
    "America/New_York": "NYSE/Nasdaq",
}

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


def session_uid(session: mh.MarketSession) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", session.summary).strip("-").lower()[:48]
    return f"{session.tz_key}-{slug}@market-hours"


def all_day_vevent(*, uid: str, on: date, summary: str, description: str) -> str:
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


def timed_vevent(
    *,
    uid: str,
    tz_key: str,
    start: datetime,
    end: datetime,
    summary: str,
    description: str,
) -> str:
    return "\r\n".join(
        (
            "BEGIN:VEVENT",
            f"UID:{ics_escape(uid)}",
            f"DTSTAMP:{dtstamp()}",
            f"DTSTART;TZID={tz_key}:{start.strftime('%Y%m%dT%H%M%S')}",
            f"DTEND;TZID={tz_key}:{end.strftime('%Y%m%dT%H%M%S')}",
            f"SUMMARY:{ics_escape(summary)}",
            f"DESCRIPTION:{ics_escape(description)}",
            "TRANSP:OPAQUE",
            "END:VEVENT",
        )
    )


def weekday_holidays(tz_key: str) -> list[date]:
    closed = mh.EXCHANGE_HOLIDAYS.get(tz_key, frozenset())
    out: list[date] = []
    for d in sorted(closed):
        if d < SCHEDULE_START or d > SCHEDULE_END:
            continue
        if d.weekday() in mh.WEEKDAYS:
            out.append(d)
    return out


def early_close_weekdays(tz_key: str) -> list[date]:
    early = mh.EXCHANGE_EARLY_CLOSE.get(tz_key, {})
    return sorted(
        d for d in early if SCHEDULE_START <= d <= SCHEDULE_END and d.weekday() in mh.WEEKDAYS
    )


def instance_start(on: date, session: mh.MarketSession) -> datetime:
    return datetime.combine(on, session.start, tzinfo=session.tz)


def exdate_list(dates: list[date], session: mh.MarketSession) -> str:
    if not dates:
        return ""
    stamps = ",".join(instance_start(d, session).strftime("%Y%m%dT%H%M%S") for d in dates)
    return f"EXDATE;TZID={session.tz_key}:{stamps}"


def recurring_session_vevent(session: mh.MarketSession, *, exdates: list[date]) -> str:
    flag = mh.MARKET_META[session.tz_key][0]
    start = instance_start(SCHEDULE_START, session)
    end = mh.session_bounds(start, session)[1]
    duration_same_day = end.date() == start.date()
    if not duration_same_day:
        # US after-hours ends after midnight — keep weekly rule on start day; end on calendar date.
        end = datetime.combine(start.date(), session.end, tzinfo=session.tz)

    summary = f"{flag} {session.summary}"
    description = (
        f"Repeats Mon–Fri (exchange local).\n"
        f"Timezone: {session.tz_key}.\n"
        f"Hours: {session.start.strftime('%H:%M')}–{session.end.strftime('%H:%M')}.\n"
        f"Holidays excluded via EXDATE."
    )
    lines = [
        "BEGIN:VEVENT",
        f"UID:{ics_escape(session_uid(session))}",
        f"DTSTAMP:{dtstamp()}",
        f"DTSTART;TZID={session.tz_key}:{start.strftime('%Y%m%dT%H%M%S')}",
        f"DTEND;TZID={session.tz_key}:{end.strftime('%Y%m%dT%H%M%S')}",
        f"RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;UNTIL={RRULE_UNTIL_UTC}",
        f"SUMMARY:{ics_escape(summary)}",
        f"DESCRIPTION:{ics_escape(description)}",
    ]
    ex = exdate_list(exdates, session)
    if ex:
        lines.append(ex)
    lines.append("END:VEVENT")
    return "\r\n".join(lines)


def build_holidays_only() -> str:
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

    return wrap_calendar("Market Hours — Exchange Holidays", events)


def build_combined_recurring() -> str:
    """Weekly session RRULEs + EXDATE holidays + one-off NYSE early-close sessions."""
    events: list[str] = []
    all_sessions = mh.load_market_sessions()

    for session in all_sessions:
        holidays = weekday_holidays(session.tz_key)
        early_days = early_close_weekdays(session.tz_key)
        skip_early = "Regular trading" in session.summary or "After-hours" in session.summary
        exdates = list(holidays)
        if skip_early:
            exdates.extend(early_days)
        events.append(recurring_session_vevent(session, exdates=sorted(set(exdates))))

        for d in early_days:
            if not skip_early:
                continue
            day = datetime.combine(d, dt_time(0, 0), tzinfo=session.tz)
            start_dt, end_dt = mh.session_bounds(day, session)
            flag = mh.MARKET_META[session.tz_key][0]
            label = EARLY_CLOSE_NAMES.get(d, "Early close")
            summary = f"{flag} {session.summary} ({label})"
            description = (
                f"NYSE early close — {label}.\n"
                f"{start_dt.strftime('%Y-%m-%d %H:%M')}–{end_dt.strftime('%H:%M')} {session.tz_key}."
            )
            uid = f"{session_uid(session)}-{d.isoformat()}-early@market-hours"
            events.append(
                timed_vevent(
                    uid=uid,
                    tz_key=session.tz_key,
                    start=start_dt,
                    end=end_dt,
                    summary=summary,
                    description=description,
                )
            )

    for tz_key in sorted(mh.EXCHANGE_HOLIDAYS, key=lambda k: mh.MARKET_META.get(k, ("", 99))[1]):
        flag, _order = mh.MARKET_META[tz_key]
        venue = EXCHANGE_LABEL[tz_key]
        names = HOLIDAY_NAMES.get(tz_key, {})
        for on in sorted(mh.EXCHANGE_HOLIDAYS[tz_key]):
            if on < SCHEDULE_START or on > SCHEDULE_END:
                continue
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

    return wrap_calendar("Market Hours — Sessions & Holidays", events)


def wrap_calendar(calname: str, events: list[str]) -> str:
    header = "\r\n".join(
        (
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Market Hours//EN",
            "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH",
            f"X-WR-CALNAME:{ics_escape(calname)}",
        )
    )
    footer = "END:VCALENDAR"
    return fold_lines(f"{header}\r\n{'\r\n'.join(events)}\r\n{footer}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Write ICS for Google Calendar (Settings → Import)."
    )
    parser.add_argument(
        "--mode",
        choices=("combined", "holidays-only"),
        default="combined",
        help="combined: weekly session rules + holidays (default, Google-friendly)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output .ics path",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    if args.output is None:
        args.output = (
            root / "market-holidays.ics"
            if args.mode == "holidays-only"
            else root / "market-calendar.ics"
        )

    cal = build_holidays_only() if args.mode == "holidays-only" else build_combined_recurring()
    args.output.write_text(cal, encoding="utf-8")
    event_count = cal.count("BEGIN:VEVENT")
    print(f"Wrote {args.output} ({event_count} events, mode={args.mode})")
    print("Google Calendar: Settings → Import → Create new calendar → select this file.")
    if args.mode == "combined":
        print("Uses weekly recurrence + holiday EXDATEs (not thousands of one-off events).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())