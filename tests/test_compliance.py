from urllib.parse import parse_qs, urlparse

from conftest import uk

NOW = uk(2026, 11, 23, 7, 0)
from rdfx_bot.checks import check_config
from rdfx_bot.compliance import find_banned, banned_phrases
from rdfx_bot.kinds import KINDS
from rdfx_bot.tracking import click_url


def test_every_vip_and_mentorship_post_carries_the_bold_risk_warning(make_ctx):
    ctx = make_ctx(NOW, seed=3)
    for kind in ("funnel_vip", "funnel_mentorship"):
        for _ in range(12):
            message = KINDS[kind](ctx)
            ctx.state.set_rotation(*message.rotation)
            assert "<b>Trading carries risk and could result in the loss of your capital." in message.text
            assert message.text.rstrip().endswith("</b>")


def test_social_posts_do_not_get_the_funnel_risk_line(make_ctx):
    assert "carries risk" not in KINDS["social"](make_ctx(NOW)).text


def test_risk_warning_can_be_reworded_but_a_banned_phrase_blocks_the_message(make_ctx, cfg):
    cfg.messages["funnels"]["vip"]["risk_warning"] = "**Custom risk line.**"
    assert "<b>Custom risk line.</b>" in KINDS["funnel_vip"](make_ctx(NOW)).text
    cfg.messages["funnels"]["vip"]["messages"] = [{"id": "bad", "text": "Guaranteed profit, easy money!"}, {"id": "ok", "text": "A fine message."}]
    ctx = make_ctx(NOW)
    assert all("easy money" not in KINDS["funnel_vip"](ctx).text for _ in range(5))


def test_check_flags_banned_claims_in_promotions(cfg):
    cfg.messages["funnels"]["vip"]["messages"][0]["text"] = "Make money fast with zero risk"
    problems = "\n".join(check_config(cfg))
    assert "'zero risk'" in problems and "not allowed in promotions" in problems


def test_banned_phrases_match_whole_words_only():
    phrases = banned_phrases({})
    assert find_banned("This is a Guarantee", phrases) == "guarantee"
    assert find_banned("Precision Meets Profit", phrases) is None
    assert find_banned("We build discipline and consistency", phrases) is None


def test_click_counter_links_only_when_a_redirect_is_set():
    settings = {"tracking": {"redirect_base": "https://rdfx-go.example.workers.dev/"}}
    url = click_url("https://t.me/RDFX6?text=Hi", "vip-sidelines", "funnel_vip", "V-ABC", settings)
    parts = urlparse(url)
    assert parts.netloc == "rdfx-go.example.workers.dev" and parts.path == "/go"
    q = parse_qs(parts.query)
    assert q["t"] == ["vip-sidelines"] and q["k"] == ["funnel_vip"] and q["r"] == ["V-ABC"] and q["u"] == ["https://t.me/RDFX6?text=Hi"]
    assert click_url("https://t.me/x", "t", "k", "r", {}) == "https://t.me/x"
    assert click_url("https://t.me/x", "t", "k", "r", {"tracking": {"redirect_base": "http://insecure"}}) == "https://t.me/x"
