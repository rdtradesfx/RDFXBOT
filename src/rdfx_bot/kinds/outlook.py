"""Sunday 'week ahead' post: the red-folder events for the coming Monday to Friday."""

from __future__ import annotations

from datetime import timedelta

from ..context import Context
from ..models import Message, RetryLater
from ..services.calendar_feed import FeedUnavailable
from ..textutil import esc, render
from .econ_calendar import flag_for, impact_emoji
from .registry import register

DEFAULT_HEADER = "**📆 RDFX | WEEK AHEAD**\n**Key events to plan for (UK time)**"
DEFAULT_DAY_HEADER = "**{day}**"
DEFAULT_EVENT_LINE = "{impact} {time} {flag} **{title}**"
DEFAULT_FOOTER = "Plan your week before the markets open. The full calendar posts each morning at 08:30.\n\n**RDFX | PRECISION MEETS PROFIT.**"
DEFAULT_EMPTY = "The week ahead calendar is not published yet. Today's events will post each morning at 08:30."
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@register("weekly_outlook")
def build_weekly_outlook(ctx: Context) -> Message | None:
    tpl = ctx.cfg.messages["templates"].get("weekly_outlook") or {}
    impacts = {str(i).lower() for i in (tpl.get("impacts") or ["High"])}
    max_per_day = int(tpl.get("max_per_day", 6))
    try:
        events = ctx.calendar.events()
    except FeedUnavailable as exc:
        raise RetryLater(str(exc)) from None
    if not ctx.calendar.feed_is_current() and ctx.calendar.status != "stale":
        raise RetryLater("calendar feed unavailable (only manual events found)")

    # The coming Monday to Friday (on a Sunday that is tomorrow onwards; on other days, the rest of the week).
    first = ctx.today + timedelta(days=1) if ctx.today.weekday() == 6 else ctx.today
    last = first + timedelta(days=(4 - first.weekday()) % 7)
    by_day: dict = {}
    for event in events:
        local = event.start.astimezone(ctx.cfg.tz)
        if first <= local.date() <= last and local.weekday() < 5 and event.impact.lower() in impacts:
            by_day.setdefault(local.date(), []).append((local, event))

    header = render(str(tpl.get("header") or DEFAULT_HEADER))
    if not by_day:
        raise RetryLater("week-ahead events not published yet")

    day_header = str(tpl.get("day_header") or DEFAULT_DAY_HEADER)
    line_tpl = str(tpl.get("event_line") or DEFAULT_EVENT_LINE)
    blocks = []
    for day in sorted(by_day):
        rows = sorted(by_day[day], key=lambda pair: (pair[0], pair[1].title))
        lines = [render(day_header, day=f"{DAY_NAMES[day.weekday()]} {day.day} {day:%b}")]
        for local, event in rows[:max_per_day]:
            lines.append(
                render(line_tpl, impact=impact_emoji(ctx, event.impact), time=f"{local:%H:%M}", flag=flag_for(ctx, event.currency), title=esc(event.title))
            )
        if len(rows) > max_per_day:
            lines.append(f"+ {len(rows) - max_per_day} more")
        blocks.append("\n".join(lines))
    footer = render(str(tpl.get("footer") or DEFAULT_FOOTER))
    return Message(text=f"{header.strip()}\n\n" + "\n\n".join(blocks) + f"\n\n{footer}", kind="weekly_outlook")
