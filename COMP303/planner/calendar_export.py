"""Turn a trip plan into an iCalendar (.ics) file.

The file works with Google Calendar, Outlook and Apple Calendar. Times are
written as local "floating" times (no time zone), so 09:00 means 09:00 in
whatever city the traveller is in.
"""

import datetime as dt
import re
import uuid

DEFAULT_BLOCK_HOURS = 3
LEAD_DAYS = 30  # default start when a city has no travel window


def parse_start(raw):
    """A YYYY-MM-DD string from the form, or None."""
    try:
        return dt.date.fromisoformat((raw or "").strip())
    except ValueError:
        return None


def default_start(window_range, today=None):
    """Next date matching the start of a range like 'Apr 12 – Apr 19'.

    Falls back to 30 days from today when there is no usable range.
    """
    today = today or dt.date.today()
    first = re.split(r"\s*[–-]\s*", window_range or "")[0].strip()
    try:
        month_day = dt.datetime.strptime(first, "%b %d")
    except ValueError:
        return today + dt.timedelta(days=LEAD_DAYS)
    for year in (today.year, today.year + 1):
        try:
            candidate = dt.date(year, month_day.month, month_day.day)
        except ValueError:  # Feb 29 in a non-leap year
            continue
        if candidate >= today:
            return candidate
    return today + dt.timedelta(days=LEAD_DAYS)


def parse_time(text):
    """'09:30 AM' -> time(9, 30); None if it cannot be read."""
    for pattern in ("%I:%M %p", "%H:%M"):
        try:
            return dt.datetime.strptime((text or "").strip(), pattern).time()
        except ValueError:
            continue
    return None


def _escape(text):
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _fold(line):
    """Lines longer than 75 bytes are split, as the iCalendar format requires."""
    data = line.encode("utf-8")
    if len(data) <= 75:
        return line
    parts, current = [], b""
    for char in line:
        encoded = char.encode("utf-8")
        if len(current) + len(encoded) > (75 if not parts else 74):
            parts.append(current.decode("utf-8"))
            current = b""
        current += encoded
    parts.append(current.decode("utf-8"))
    return "\r\n ".join(parts)


def _event(summary, start, end, description="", location="", all_day=False, stamp=""):
    lines = ["BEGIN:VEVENT", f"UID:{uuid.uuid4()}@travel-advisor", f"DTSTAMP:{stamp}"]
    if all_day:
        lines += [f"DTSTART;VALUE=DATE:{start:%Y%m%d}", f"DTEND;VALUE=DATE:{end:%Y%m%d}"]
    else:
        lines += [f"DTSTART:{start:%Y%m%dT%H%M%S}", f"DTEND:{end:%Y%m%dT%H%M%S}"]
    lines.append(f"SUMMARY:{_escape(summary)}")
    if description:
        lines.append(f"DESCRIPTION:{_escape(description)}")
    if location:
        lines.append(f"LOCATION:{_escape(location)}")
    lines.append("END:VEVENT")
    return lines


def build_ics(destination, hotel, routes, start, days, now=None):
    """The whole calendar file as text."""
    now = now or dt.datetime.now(dt.timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    city = destination.get("city", "")
    country = destination.get("country", "")
    name = destination.get("name") or city

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Travel Advisor//Trip plan//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape('Trip to ' + name)}",
    ]

    nights = max(days - 1, 1)
    if hotel:
        lines += _event(
            f"Stay: {hotel['name']}",
            start,
            start + dt.timedelta(days=nights),
            description=f"{nights} night{'s' if nights != 1 else ''} in {name}. About ${hotel['price']} per night.",
            location=", ".join(p for p in (hotel["name"], hotel.get("neighborhood"), city, country) if p),
            all_day=True,
            stamp=stamp,
        )

    for offset, day in enumerate(routes):
        date = start + dt.timedelta(days=offset)
        blocks = day.get("blocks", [])
        times = [parse_time(block.get("time")) for block in blocks]
        for index, block in enumerate(blocks):
            begin_time = times[index] or dt.time(9 + 4 * index, 0)
            begin = dt.datetime.combine(date, begin_time)
            next_time = times[index + 1] if index + 1 < len(times) else None
            end = dt.datetime.combine(date, next_time) if next_time and next_time > begin_time else begin + dt.timedelta(hours=DEFAULT_BLOCK_HOURS)
            description = block.get("detail", "")
            if day.get("route_url"):
                description += f"\nDay {day['day']} route: {day['route_url']}"
            lines += _event(
                block.get("activity", "Planned activity"),
                begin,
                end,
                description=description.strip(),
                location=f"{block.get('activity', '')}, {city}, {country}",
                stamp=stamp,
            )

    for offset in range(len(routes), days):
        date = start + dt.timedelta(days=offset)
        lines += _event(
            f"Free day in {city}",
            date,
            date + dt.timedelta(days=1),
            description="No plan yet: time for your own exploring.",
            location=f"{city}, {country}",
            all_day=True,
            stamp=stamp,
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
