"""Economic calendar for today (08:30)."""

from __future__ import annotations

import re

from ..context import Context
from ..models import Button, Message, RetryLater
from ..services.calendar_feed import Event, FeedUnavailable
from ..textutil import esc, render
from ._extras import extra
from .registry import register, register_fallback


def flag_for(ctx: Context, currency: str) -> str:
    flags = (ctx.cfg.sources.get("calendar") or {}).get("currencies") or {}
    return str(flags.get(currency) or "🌐")


def impact_emoji(ctx: Context, impact: str) -> str:
    impacts = (ctx.cfg.sources.get("calendar") or {}).get("impacts") or {}
    for name, emoji in impacts.items():
        if str(name).lower() == impact.lower():
            return str(emoji)
    return "⚪"


def is_big_mover(ctx: Context, title: str) -> bool:
    words = (ctx.cfg.sources.get("calendar") or {}).get("highlight_keywords") or []
    return any(re.search(rf"(?<!\w){re.escape(str(w))}(?!\w)", title, re.IGNORECASE) for w in words)


def figure(ctx: Context, value: str) -> str:
    empty = str(ctx.cfg.messages["templates"]["calendar"].get("empty_value", "—"))
    return esc(value) if value else esc(empty)


def display_title(ctx: Context, title: str) -> str:
    """Friendlier names, e.g. Non-Farm Employment Change -> NFP (Non-Farm Payrolls). Set in calendar.display_names."""
    names = (ctx.cfg.sources.get("calendar") or {}).get("display_names") or {}
    for old, new in names.items():
        if str(old).strip().lower() == title.strip().lower():
            return str(new)
    return title


def event_values(ctx: Context, event: Event, bold_big_movers: bool = True) -> dict:
    title = esc(display_title(ctx, event.title))
    if bold_big_movers and is_big_mover(ctx, event.title):
        title = f"<b>{title}</b>"
    return {
        "flag": flag_for(ctx, event.currency),
        "impact": impact_emoji(ctx, event.impact),
        "title": title,
        "time": f"{event.start.astimezone(ctx.cfg.tz):%H:%M}",
        "forecast": figure(ctx, event.forecast),
        "previous": figure(ctx, event.previous),
    }


DEFAULT_GROUP_HEADER = "**⏰ {time} UK**"
DEFAULT_EVENT_LINE = "{impact} {flag} **{title}** · F {forecast} · P {previous}"
DEFAULT_EVENT_LINE_NO_FIGURES = "{impact} {flag} **{title}**"   # speeches and other events with no forecast or previous
DEFAULT_WHY_LINE = "💡 {why}"
DEFAULT_MARKETS = {"USD": "USD pairs and Gold", "GBP": "GBP pairs", "EUR": "EUR pairs", "AUD": "AUD pairs"}
# (words in the event title, line to show). First match wins. {markets} = what that currency moves.
DEFAULT_WHY = [
    (["CPI", "PCE", "PPI", "Inflation", "Price Index"], "Inflation data shapes rate expectations and can move {markets}."),
    (["Non-Farm", "Employment", "Unemployment", "Claimant", "Jobless", "Payrolls", "JOLTS", "ADP", "Wage", "Earnings"], "Jobs data shows the strength of the economy and can move {markets}."),
    (["Speaks", "Testifies", "Hearings", "Speech"], "Central bank comments can shift rate expectations quickly in {markets}."),
    (["Rate Decision", "Interest Rate", "Cash Rate", "Bank Rate", "FOMC", "Monetary Policy", "Press Conference", "Statement"], "Central bank decisions move rate expectations. Expect volatility in {markets}."),
    (["GDP"], "Growth data shows how strong the economy is and can move {markets}."),
    (["PMI", "ISM", "Retail Sales", "Confidence", "Sentiment", "Manufacturing", "Services"], "Activity data can shift sentiment and move {markets}."),
]
DEFAULT_WHY_FALLBACK = "Expect faster moves in {markets}. Wait for confirmation."


def why_text(ctx: Context, events: list[Event]) -> str:
    """One short 'why it matters' line for a block of same-time events (most important event decides)."""
    ordered = sorted(events, key=lambda e: e.impact != "High")
    rules = (ctx.cfg.messages.get("extras") or {}).get("calendar", {}).get("why") or []
    rules = [(r.get("match") or [], r.get("text") or "") for r in rules if isinstance(r, dict)] or DEFAULT_WHY
    markets_cfg = {**DEFAULT_MARKETS, **((ctx.cfg.messages.get("extras") or {}).get("calendar", {}).get("markets") or {})}
    fallback = extra(ctx, "calendar", "why_fallback", DEFAULT_WHY_FALLBACK)
    for event in ordered:
        markets = str(markets_cfg.get(event.currency) or f"{event.currency} pairs")
        for words, line in rules:
            if line and any(re.search(rf"(?<!\w){re.escape(str(w))}(?!\w)", event.title, re.IGNORECASE) for w in words):
                return line.replace("{markets}", markets)
    markets = str(markets_cfg.get(ordered[0].currency) or f"{ordered[0].currency} pairs")
    return fallback.replace("{markets}", markets)


@register("calendar")
def build_calendar(ctx: Context) -> Message | None:
    tpl = ctx.cfg.messages["templates"]["calendar"]
    try:
        events = ctx.calendar.events_on(ctx.today)
    except FeedUnavailable as exc:
        raise RetryLater(str(exc)) from None
    if not ctx.calendar.feed_is_current() and ctx.calendar.status != "stale":
        # Only manual events are available. An incomplete list must not pose as "nothing today".
        raise RetryLater("calendar feed unavailable (only manual events found)")

    header = render(str(tpl["header"]))
    if not events:
        body = esc(str(tpl["empty_body"]))
        return Message(text=f"{header}\n\n{body}", kind="calendar")

    # One block per release time (several events at the same minute share one header).
    group_header = str(tpl.get("group_header") or DEFAULT_GROUP_HEADER)
    event_line = str(tpl.get("event_line") or DEFAULT_EVENT_LINE)
    plain_line = str(tpl.get("event_line_no_figures") or DEFAULT_EVENT_LINE_NO_FIGURES)
    why_line = str(tpl.get("why_line") or DEFAULT_WHY_LINE)
    group_join = str(tpl.get("group_join", "\n\n"))
    groups: dict[str, list[Event]] = {}
    for e in sorted(events, key=lambda e: e.start):
        groups.setdefault(f"{e.start.astimezone(ctx.cfg.tz):%H:%M}", []).append(e)
    blocks = []
    for when, items in groups.items():
        lines = [render(group_header, time=when)]
        # Speeches (for example "ECB President Lagarde Speaks") have no forecast or previous: leave the figures out.
        lines += [
            render(event_line if (e.forecast or e.previous) else plain_line, **event_values(ctx, e, bold_big_movers=False)).strip()
            for e in items
        ]
        why = why_text(ctx, items)
        if why and why_line.strip():
            lines.append(render(why_line, why=esc(why)))
        blocks.append("\n".join(lines))
    footer = render(str(tpl["footer"]))
    return Message(text=f"{header.strip()}\n\n{group_join.join(blocks)}\n\n{footer}", kind="calendar")


DEFAULT_FALLBACK = """📅 RDFX | ECONOMIC CALENDAR

Today's calendar could not be loaded right now.

Check the calendar for today's high-impact events before you trade.

Remember: High-impact news can increase spreads, volatility and slippage."""


@register_fallback("calendar")
def build_calendar_fallback(ctx: Context) -> Message | None:
    """Plan B when the feed is down for the whole window: say so, with one button to a live calendar."""
    url = ctx.cfg.link("CALENDAR_URL") or "https://www.forexfactory.com/calendar"
    label = extra(ctx, "calendar", "fallback_button", "OPEN CALENDAR")
    return Message(
        text=render(extra(ctx, "calendar", "fallback", DEFAULT_FALLBACK)),
        buttons=[Button(label, url)],
        kind="calendar",
    )
