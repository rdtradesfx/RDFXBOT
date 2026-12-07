"""Shared helper for rotating pools of messages with buttons (funnels and socials)."""

from __future__ import annotations

import logging

from ..context import Context
from ..compliance import banned_phrases, find_banned, risk_warning
from ..models import Button, Message
from ..rotation import pick
from ..textutil import render
from ..tracking import click_url, ref_code, track_url

log = logging.getLogger(__name__)


def resolve_buttons(button_cfgs, ctx: Context) -> list[Button] | None:
    """Turn button config into Buttons. None = this message cannot be sent (a needed link is empty)."""
    buttons: list[Button] = []
    for cfg in button_cfgs or []:
        url = ctx.cfg.link(str(cfg.get("link") or ""))
        if not url:
            if cfg.get("optional"):
                continue
            return None
        buttons.append(Button(label=str(cfg.get("label") or "OPEN"), url=url))
    return buttons or None


def eligible_messages(pool: dict, ctx: Context) -> list[tuple[dict, list[Button]]]:
    """Messages in the pool whose buttons all resolve, paired with those buttons."""
    default_buttons = pool.get("buttons")
    out = []
    for entry in pool.get("messages") or []:
        if not isinstance(entry, dict) or not entry.get("id") or not entry.get("text"):
            continue
        hit = find_banned(str(entry["text"]), banned_phrases(ctx.cfg.messages))
        if hit:
            log.warning("Message '%s' skipped: it contains '%s', which is not allowed in promotions.", entry["id"], hit)
            continue
        buttons = resolve_buttons(entry.get("buttons", default_buttons), ctx)
        if buttons is not None:
            out.append((entry, buttons))
    return out


def _tagged(buttons: list[Button], tag: str, kind: str, ctx: Context) -> list[Button]:
    """Every button link carries the id of the message that posted it (see tracking.py)."""
    medium = "funnel" if kind.startswith("funnel") else kind
    prefix = {"funnel_vip": "V", "funnel_mentorship": "M", "social": "S"}.get(kind, "X")
    ref = ref_code(prefix, tag)
    return [Button(b.label, click_url(track_url(b.url, tag, medium, ctx.cfg.settings, ref), tag, kind, ref, ctx.cfg.settings)) for b in buttons]


def pick_from_pool(pool: dict, rotation_key: str, kind: str, ctx: Context) -> Message | None:
    options = eligible_messages(pool, ctx)
    if not options:
        log.warning("No sendable messages in pool '%s' (check links in config/links.yaml)", rotation_key)
        return None
    by_id = {entry["id"]: (entry, buttons) for entry, buttons in options}
    chosen_id = pick(list(by_id), ctx.state.last_rotation(rotation_key), ctx.rng)
    entry, buttons = by_id[chosen_id]
    text = str(entry["text"]).rstrip()
    risk = risk_warning(ctx.cfg.messages, kind, pool) if kind.startswith("funnel") else ""
    if risk:
        text = f"{text}\n\n{risk}"  # every VIP and mentorship post carries the risk warning
    return Message(text=render(text), buttons=_tagged(buttons, chosen_id, kind, ctx), kind=kind, rotation=(rotation_key, chosen_id))
