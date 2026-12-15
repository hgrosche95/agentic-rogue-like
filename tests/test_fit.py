"""fit.card_fit: the hint under a card on offer."""

from agentic_rogue_like.cards import REWARD_POOL, starter_deck
from agentic_rogue_like.fit import card_fit
from agentic_rogue_like.models import PERMANENT_CARD_TYPES, Card


def _card(name: str) -> Card:
    return next(c for c in REWARD_POOL if c.name == name).model_copy()


def test_a_starter_deck_gets_no_hint() -> None:
    assert card_fit(_card("Worm"), starter_deck()) is None


def test_a_card_feeding_the_decks_style_fits() -> None:
    deck = starter_deck() + [_card("Trojan"), _card("Trojan")]
    fit = card_fit(_card("Trojan"), deck)
    assert fit is not None
    assert fit.kind == "fits" and fit.style == "malware"
    assert fit.label == "Fits your Malware" and "2 cards" in fit.detail


def test_a_scaling_card_grows_with_its_style() -> None:
    deck = starter_deck() + [_card("Trojan")]
    fit = card_fit(_card("Worm"), deck)
    assert fit is not None and fit.kind == "grows" and fit.style == "malware"


def test_botnet_counts_the_permanents_in_the_deck() -> None:
    daemon = next(c for c in REWARD_POOL if c.type in PERMANENT_CARD_TYPES)
    deck = starter_deck() + [daemon.model_copy()]
    permanents = sum(1 for c in deck if c.type in PERMANENT_CARD_TYPES)
    botnet = _card("Botnet")
    fit = card_fit(botnet, deck)
    assert fit is not None and fit.kind == "grows"
    best = botnet.value + botnet.scale_value * min(permanents, 5)
    assert f"{permanents} permanents" in fit.detail and f"up to {best}" in fit.detail


def test_a_card_feeding_no_style_of_the_deck_is_new() -> None:
    deck = starter_deck() + [_card("Trojan")]
    fit = card_fit(_card("Botnet"), deck)
    assert fit is not None and fit.kind == "new" and fit.style is None


def test_a_new_direction_names_the_plan_it_starts() -> None:
    deck = starter_deck() + [_card("Trojan")]
    fit = card_fit(_card("Stack Overflow"), deck)
    assert fit is not None and fit.kind == "new"
    assert fit.detail.startswith("Starts a Graveyard plan")
