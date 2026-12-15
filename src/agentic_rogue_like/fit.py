"""How a card on offer fits the deck it would join - the hint under each
card reward and black-market card.

It reads the same styles the AGI reads (style.py): the styles a card feeds,
against the cards the player chose so far. A card that feeds a style the
deck already has "fits"; one that also scales with it "grows" (and for the
permanents, says how far); one that feeds none of them is a "new" direction.
A deck that has chosen nothing yet gets no hint at all.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from .combat import FIELD_SIZE
from .models import PERMANENT_CARD_TYPES, Card, CardType, Scaling
from .style import PlayStyle, card_styles, style_counts

# What the hint calls each style: "Fits your <name>".
STYLE_NAMES = {
    PlayStyle.PERMANENTS: "permanents",
    PlayStyle.GRAVEYARD: "Graveyard",
    PlayStyle.ONE_SHOT: "one-shots",
    PlayStyle.AGGRO: "attacks",
    PlayStyle.TURTLE: "defense",
    PlayStyle.MALWARE: "Malware",
    PlayStyle.PROGRAM: "control flow",
}

# A plan a "new" card would start: "Starts a <plan> plan".
PLAN_NAMES = {
    PlayStyle.PERMANENTS: "permanent",
    PlayStyle.GRAVEYARD: "Graveyard",
    PlayStyle.ONE_SHOT: "one-shot",
    PlayStyle.AGGRO: "attack",
    PlayStyle.TURTLE: "defense",
    PlayStyle.MALWARE: "Malware",
    PlayStyle.PROGRAM: "control-flow",
}

# The scalings that grow with what a style builds up.
_GROWS_WITH = {
    Scaling.PERMANENT: PlayStyle.PERMANENTS,
    Scaling.GRAVEYARD: PlayStyle.GRAVEYARD,
    Scaling.BANISHED: PlayStyle.ONE_SHOT,
    Scaling.MALWARE: PlayStyle.MALWARE,
    Scaling.BLOCK: PlayStyle.TURTLE,
}


class CardFit(BaseModel):
    kind: Literal["fits", "grows", "new"]
    # the style it fits or grows with (PlayStyle value), None for "new"
    style: str | None
    label: str
    detail: str


def _cards(n: int) -> str:
    return f"{n} card" if n == 1 else f"{n} cards"


def card_fit(card: Card, deck: list[Card]) -> CardFit | None:
    """How `card` fits `deck`, or None while the player has chosen no cards."""
    counts = style_counts(deck)
    if not any(counts.values()):
        return None
    styles = card_styles(card)
    shared = [s for s in styles if counts[s] > 0]
    if not shared:
        # the plan it would start, in PlayStyle's order
        own = [PLAN_NAMES[s] for s in PlayStyle if s in styles]
        article = "an" if own and own[0][0] in "aeiou" else "a"
        detail = (
            f"Starts {article} {own[0]} plan: nothing in your deck feeds it yet."
            if own
            else "Feeds none of the plans in your deck so far."
        )
        return CardFit(kind="new", style=None, label="New direction", detail=detail)
    # the style the deck leans on most; ties go to PlayStyle's order
    style = max(shared, key=lambda s: (counts[s], -list(PlayStyle).index(s)))
    name = STYLE_NAMES[style]
    added = counts[style]
    grows = _GROWS_WITH.get(card.scaling) if card.scaling else None
    if grows is not None and counts[grows] > 0:
        return CardFit(
            kind="grows",
            style=grows.value,
            label=f"Grows with your {STYLE_NAMES[grows]}",
            detail=_grow_detail(card, deck, grows, counts[grows]),
        )
    return CardFit(
        kind="fits",
        style=style.value,
        label=f"Fits your {name}",
        detail=f"You added {_cards(added)} that play this way.",
    )


def _grow_detail(card: Card, deck: list[Card], style: PlayStyle, added: int) -> str:
    if card.scaling is Scaling.PERMANENT:
        # every permanent in the deck counts, starters too - but no more than
        # fit on the field at once
        permanents = sum(1 for c in deck if c.type in PERMANENT_CARD_TYPES)
        best = card.value + card.scale_value * min(permanents, FIELD_SIZE)
        # an attack adds the player's ATK on top, as its own text says
        unit = "block" if card.type is CardType.BLOCK else "(+ATK) damage"
        return f"{permanents} permanents in your deck: up to {best} {unit}."
    return f"You added {_cards(added)} that build it up."
