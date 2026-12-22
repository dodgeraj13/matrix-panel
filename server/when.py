"""Time-of-week arithmetic. Pure functions, so every edge can be tested.

A "week minute" counts from Monday 00:00 (0) to Sunday 23:59 (10079).
"""

import time

DAY = 1440
WEEK = 7 * DAY
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def minutes(text):
    """'07:30' -> 450. '24:00' means midnight at the end of the day."""
    hours, mins = text.split(":")
    return int(hours) * 60 + int(mins)


def local_week_minute(epoch, utc_offset_min):
    t = time.gmtime(epoch + utc_offset_min * 60)
    return t.tm_wday * DAY + t.tm_hour * 60 + t.tm_min


def epoch_at(epoch, minutes_ahead):
    """The moment `minutes_ahead` minute boundaries after `epoch`."""
    return int(epoch // 60) * 60 + minutes_ahead * 60


def slot_intervals(start, end, days):
    """[start, end) pieces of the week for a slot. An end at or before the start
    runs into the next day, and Sunday night wraps round to Monday."""
    a, b = minutes(start), minutes(end)
    if a == b:
        return []
    length = b - a if b > a else b - a + DAY
    pieces = []
    for day in days:
        first = day * DAY + a
        last = first + length
        if last <= WEEK:
            pieces.append((first, last))
        else:
            pieces += [(first, WEEK), (0, last - WEEK)]
    return pieces


def in_daily(minute, start, end):
    """Is this minute of the day inside a daily window such as 22:00-07:00?"""
    a, b = minutes(start), minutes(end)
    if a == b:
        return False
    return a <= minute < b if a < b else (minute >= a or minute < b)


def until_daily(minute, end):
    """Minutes from now until the daily window's end time comes round."""
    return (minutes(end) - minute) % DAY or DAY
