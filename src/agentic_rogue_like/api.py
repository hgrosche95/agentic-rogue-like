"""HTTP entry point for the React frontend.

Mirrors what `cli.py` does (drive `engine.py`'s functions to play a run) but
over stateless HTTP requests instead of a blocking input()/print() loop, so
state has to live in `sessions.py` between requests instead of on the stack.

Route handlers are plain `def`, not `async def`, on purpose: `resolve_node`
can call the encounter agent, which makes a *synchronous* Groq call that can
take several seconds (see agent/encounter_agent.py). FastAPI runs sync route
functions in a worker thread, so a slow generation only blocks the request
that triggered it, not the whole server's event loop. To keep that wait off
the player's click in the first place, create_run/choose_next_node start the
reachable rooms' generation in the background (see prefetch.py).

For local dev, run `uv run agentic-rogue-like-api` (see `dev()` below)
instead of pointing uvicorn at this module directly - that's what loads
`.env`. Loading it here at module scope would also fire on every bare
`import agentic_rogue_like.api`, including pytest's, which would silently
turn `uv run pytest` into a suite of real Groq calls the moment a local
`.env` sets ENCOUNTER_AGENT_ENABLED=1 - exactly the network-free guarantee
the test suite depends on (see README).
"""

from __future__ import annotations

import logging
import os
import random
import time
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import (
    BaseModel,
    Field,
    ValidationError,
    ValidatorFunctionWrapHandler,
    field_validator,
)

from .agent import usage, verdict
from .cards import can_upgrade, upgrade_card
from .characters import CHARACTERS
from .combat import (
    AFFIX_DESCRIPTIONS,
    LAW_TEXT,
    ProgramPreview,
    action_preview,
    active_law,
    enemy_block_gain,
    incoming_damage,
    intent_hits,
    interrupt_after,
    is_enraged,
    max_hand_size,
    mirror_amount,
    mirror_kind,
    move_name,
    move_queued,
    omega_toll,
    overflows,
    player_armor,
    program_preview,
    program_what_if,
    take_back,
    token_regen,
    uninstalls,
)
from .consumables import use_consumable
from .enemies import FINAL_BOSS_ID, clamp_difficulty
from .engine import (
    NUM_ACTS,
    apply_event_choice,
    available_choices,
    choose_artifact,
    choose_card_reward,
    choose_deal,
    choose_kit,
    end_combat_turn,
    finalize_combat,
    move_to,
    new_run,
    open_rest,
    open_shop,
    play_combat_card,
    resolve_node,
    rest_heal,
    rest_remove,
    rest_upgrade,
    start_combat_node,
    start_event,
    start_pending,
    switch_choices,
    switch_to,
)
from .events import describe_option
from .fit import CardFit, card_fit
from .models import (
    MAX_CUSTOM_SETTING_LENGTH,
    PERMANENT_CARD_TYPES,
    SETTING_PRESETS,
    AgiDeal,
    Artifact,
    Card,
    Character,
    Combo,
    ConsumableKind,
    KillingBlow,
    MapNode,
    NemesisSpec,
    NodeType,
    PlayerState,
    RestSite,
    RunState,
    RunStats,
    RunStatus,
    Shop,
    StarterKit,
)
from .nemesis import valid_nemesis
from .sessions import RunSession, create_session, get_session, save_session
from .shop import MIN_DECK_SIZE, buy_artifact, buy_card, buy_script, leave_shop, remove_card
from .stats import note_changes
from .style import LABELS, play_style, style_counts

app = FastAPI(title="agentic-rogue-like")

# Comma-separated list, so the same image works locally (Vite's default dev
# port) and in production (set to the deployed frontend's origin) without a
# rebuild - only the container's env vars change.
_default_origins = "http://localhost:5173"
allow_origins = [
    origin.strip()
    for origin in os.environ.get("FRONTEND_ORIGINS", _default_origins).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Every move answers with the whole RunView (10-30 KB of JSON, more with a
# big deck mid-fight); compressed it is about a quarter of that.
app.add_middleware(GZipMiddleware, minimum_size=1000)


class EventOptionView(BaseModel):
    index: int
    label: str
    # What it does in game terms ("+60 gold, -8 HP", "70%: ... - otherwise: ..."),
    # so the trade-off is visible before picking.
    effects: str


class PendingEventView(BaseModel):
    description: str
    options: list[EventOptionView]


class CardView(BaseModel):
    id: str
    name: str
    type: str
    value: int
    description: str
    rarity: str
    exhaust: bool
    # Hand cards it banishes when played - the player picks them
    # (PlayCardRequest.banish_indices).
    banish: int
    hits: int
    # Scaling attacks: the bonus per permanent / graveyard / banished card.
    scale_value: int
    # A status it puts on the enemy, and how much (stacks or turns).
    applies: str | None
    applies_amount: int
    upgraded: bool
    token_cost: int
    # Program mode: the program ends after its line (Segfault).
    halts: bool = False
    # On offer (card reward, black market): how it fits the deck (fit.py).
    fit: CardFit | None = None

    @classmethod
    def of(cls, card: Card, deck: list[Card] | None = None) -> CardView:
        """The card as the client sees it - with `deck`, also how it fits it."""
        return cls(
            id=card.id,
            name=card.name,
            type=card.type.value,
            value=card.value,
            description=card.description,
            rarity=card.rarity.value,
            exhaust=card.exhaust,
            banish=card.banish,
            hits=max(card.hits, 1),
            scale_value=card.scale_value,
            applies=None if card.applies is None else card.applies.value,
            applies_amount=card.applies_amount,
            upgraded=card.upgraded,
            token_cost=card.token_cost,
            halts=card.halts,
            fit=None if deck is None else card_fit(card, deck),
        )


class HandCardView(CardView):
    hand_index: int
    # What the card comes out with in each field slot (see
    # combat.action_preview) - null for occupied slots and for cards
    # without such a number.
    preview: list[int | None]
    # Playing it now would push past the context window - it may
    # hallucinate. Always false for characters without one.
    overflows: bool
    # HP playing it costs in the final fight (combat.omega_toll): OMEGA's
    # one-shot tax, its toll on the AGI's own card.
    toll: int = 0
    # Program mode: per line it could go into, what every line would then
    # come out with (combat.program_what_if) - null where it can't go, and
    # for cards that change no line.
    what_if: list[list[int | None] | None] = []


class ChallengeView(BaseModel):
    """The fight's AGI test (combat.Challenge) as the UI shows it."""

    text: str
    progress: str
    status: str  # "open", "met" or "failed"
    reward: int


class PendingCombatView(BaseModel):
    enemy_name: str
    # One line of flavor - the encounter agent's, or the static pool's.
    enemy_description: str
    # The line it opens the fight with (an empty string if none) and, for a
    # boss, the line it says entering each phase from the second on - the
    # UI's boss intro and phase banners show them.
    enemy_taunt: str = ""
    # what the enemy looks like (models.BodyShape / Feature), None if unknown
    enemy_body_shape: str | None = None
    enemy_feature: str | None = None
    # Last run's killer, back for revenge (nemesis.py) - the UI badges it.
    enemy_nemesis: bool = False
    enemy_phase_taunts: list[str] = []
    enemy_attack_name: str
    # The enemy's base attack stat - what its look is built from.
    enemy_attack: int
    enemy_hp: int
    enemy_max_hp: int
    enemy_block: int
    enemy_intent: str
    # The move's own name if its move set gave it one (e.g. "Tusk Charge"),
    # else null - the UI then calls it by its kind.
    enemy_intent_name: str | None
    enemy_intent_value: int
    # The final boss's MIRROR: what the card it replays (named in
    # enemy_intent_name) does - "attack", "block", "heal" or "other" (a
    # plain attack) - else None.
    enemy_mirror_kind: str | None = None
    # Program mode: an interrupt lets this many queued lines run, else null.
    enemy_interrupt_after: int | None
    # The range of one hit of the telegraphed attack (the roll on top of
    # the attack stat), how many hits it has, and what of all of them would
    # get through block and armor if the turn ended now. For intents that
    # raise block instead, min = max = the block raised and hits = 0.
    enemy_intent_min: int
    enemy_intent_max: int
    enemy_intent_hits: int
    incoming_min: int
    incoming_max: int
    # Boss fights: the phase the boss is in (of enemy_phases), and the
    # attack it has gained.
    boss: bool
    enemy_phase: int
    # The final boss: the law it has rewritten (from phase 3 on), else null,
    # and the style it answers (from the start, for its phase 2 moves).
    omega_law: str | None = None
    omega_style: str | None = None
    enemy_phases: int
    enemy_strength: int
    # The run's final boss, the AGI itself (enemies.FINAL_BOSS_ID) - the
    # arena draws it with its own sprite instead of a generated one.
    final_boss: bool = False
    # Elites: their affix (models.Affix) and what it does, else null. Whether
    # an enraged elite is raging right now.
    enemy_affix: str | None
    enemy_affix_description: str | None
    enemy_enraged: bool
    # Statuses on either side and their stacks / turns left (models.Status).
    enemy_status: dict[str, int]
    player_status: dict[str, int]
    # Field slots an enemy's lock move has shut for this turn.
    locked_slots: list[int]
    hand: list[HandCardView]
    field: list[CardView | None]
    # per field slot: whether taking that permanent back uninstalls it
    # (banished - it has run since an earlier turn) instead of returning it
    # to the hand (combat.take_back)
    field_uninstalls: list[bool] = Field(default_factory=list)
    # The piles' cards by name, for a peek at them: the Graveyard and the Banished
    # pile in the order they went there (the latest last), the Source pile
    # sorted - its order is the draw's secret.
    draw_names: list[str] = Field(default_factory=list)
    discard_names: list[str] = Field(default_factory=list)
    banished_names: list[str] = Field(default_factory=list)
    # ... and the cards themselves, for a look into a pile: the same order
    # (the Source pile sorted by name)
    draw_cards: list[CardView] = Field(default_factory=list)
    discard_cards: list[CardView] = Field(default_factory=list)
    banished_cards: list[CardView] = Field(default_factory=list)
    # Program mode (RunState.program_mode): the actions queued per line, run
    # left to right at the end of the turn, and which of them will
    # hallucinate. All null / false in a classic run.
    program_mode: bool
    program: list[CardView | None]
    program_glitched: list[bool]
    # Where the fight will stand once the program has run - null in a classic run.
    program_preview: ProgramPreview | None
    # The AGI's test for this fight, if it set one - null otherwise.
    challenge: ChallengeView | None = None
    player_block: int
    armor: int
    max_hand_size: int
    draw_count: int
    discard_count: int
    banished_count: int
    # The character's context window (see characters.py) - token_limit is
    # null for characters without one, and the rest is 0 then.
    token_limit: int | None
    tokens_used: int
    token_regen: int
    # The player's turn in this fight, from 1 - the UI's turn banner.
    turn: int = 1


class CharacterView(BaseModel):
    id: Character
    name: str
    title: str
    description: str
    hp: int
    token_limit: int | None


class ShopCardView(BaseModel):
    card: CardView
    price: int
    sold: bool


class ShopArtifactView(BaseModel):
    artifact: Artifact
    price: int
    sold: bool


# A script on offer (shop.ShopScript): its effect comes from the fixed pool in
# consumables.py, so the view flattens the Consumable instead of nesting it.
class ShopScriptView(BaseModel):
    name: str
    kind: ConsumableKind
    description: str
    price: int
    sold: bool


class ShopView(BaseModel):
    cards: list[ShopCardView]
    artifacts: list[ShopArtifactView]
    scripts: list[ShopScriptView]
    # Removing a card from the deck: its price, whether this shop's one
    # removal is used up, and the deck size it can't go below.
    removal_price: int
    removal_used: bool
    min_deck_size: int

    @classmethod
    def of(cls, shop: Shop, deck: list[Card] | None = None) -> ShopView:
        return cls(
            cards=[
                ShopCardView(card=CardView.of(item.card, deck), price=item.price, sold=item.sold)
                for item in shop.cards
            ],
            artifacts=[
                ShopArtifactView(artifact=item.artifact, price=item.price, sold=item.sold)
                for item in shop.artifacts
            ],
            scripts=[
                ShopScriptView(
                    name=item.consumable.name,
                    kind=item.consumable.kind,
                    description=item.consumable.description,
                    price=item.price,
                    sold=item.sold,
                )
                for item in shop.scripts
            ],
            removal_price=shop.removal_price,
            removal_used=shop.removal_used,
            min_deck_size=MIN_DECK_SIZE,
        )


class RestUpgradeView(BaseModel):
    deck_index: int
    # The card as it is and as it would be - so the choice shows the change.
    card: CardView
    upgraded: CardView


class RestView(BaseModel):
    heal_amount: int
    upgrades: list[RestUpgradeView]
    # Removing a card is free here, down to min_deck_size.
    can_remove: bool
    min_deck_size: int

    @classmethod
    def of(cls, rest: RestSite, deck: list[Card]) -> RestView:
        return cls(
            heal_amount=rest.heal_amount,
            upgrades=[
                RestUpgradeView(
                    deck_index=i, card=CardView.of(card), upgraded=CardView.of(upgrade_card(card))
                )
                for i, card in enumerate(deck)
                if can_upgrade(card)
            ],
            can_remove=len(deck) > MIN_DECK_SIZE,
            min_deck_size=MIN_DECK_SIZE,
        )


class RunSummaryView(BaseModel):
    """The run in numbers, once it is over (stats.py)."""

    # Seconds from the start to the fight that ended it - None for a run
    # started before the stats were kept.
    duration_seconds: int | None
    fights_won: int
    elites_defeated: int
    bosses_defeated: int
    turns: int
    damage_dealt: int
    damage_taken: int
    biggest_hit: int
    best_combo: Combo | None
    cards_played: int
    # The card played most, and how often.
    mvp_card: CardView | None
    mvp_plays: int
    cards_added: int
    cards_removed: int
    cards_upgraded: int
    credits_earned: int
    credits_spent: int
    artifacts_collected: int
    killed_by: KillingBlow | None

    @classmethod
    def of(cls, run: RunState) -> RunSummaryView:
        stats = run.stats
        mvp = stats.mvp_card
        duration = None
        if stats.started_at is not None and stats.ended_at is not None:
            duration = round(stats.ended_at - stats.started_at)
        return cls(
            duration_seconds=duration,
            fights_won=stats.fights_won,
            elites_defeated=stats.elites_defeated,
            bosses_defeated=stats.bosses_defeated,
            turns=stats.turns,
            damage_dealt=stats.damage_dealt,
            damage_taken=stats.damage_taken,
            biggest_hit=stats.biggest_hit,
            best_combo=stats.best_combo,
            cards_played=stats.cards_played,
            mvp_card=None if mvp is None else CardView.of(mvp),
            mvp_plays=0 if mvp is None else stats.play_counts.get(mvp.name, 0),
            cards_added=stats.cards_added,
            cards_removed=stats.cards_removed,
            cards_upgraded=stats.cards_upgraded,
            credits_earned=stats.credits_earned,
            credits_spent=stats.credits_spent,
            artifacts_collected=len(run.player.artifacts),
            killed_by=stats.killed_by,
        )


class RunView(BaseModel):
    run_id: str
    # The run's seed (models.RunState.seed) - the end screen offers to copy it
    # so the exact same run can be replayed.
    seed: int
    status: RunStatus
    act: int
    num_acts: int
    floor: int
    setting: str
    player: PlayerState
    history: list[str]
    current_node: MapNode
    node_resolved: bool
    available_choices: list[MapNode]
    # Until the room the last jump went to is entered, the other rooms that
    # jump could have gone to - choose-node switches to one of them.
    switch_choices: list[MapNode]
    # Program mode for the whole run (combat.run_program) - card texts and
    # previews read differently there, also outside a fight.
    program_mode: bool
    # How hard the run is: enemies.MIN_DIFFICULTY <= difficulty <= enemies.MAX_DIFFICULTY.
    difficulty: int = 0
    pending_event: PendingEventView | None
    pending_combat: PendingCombatView | None
    card_reward: list[CardView] | None
    # Artifacts to pick one from before the current room can be entered.
    artifact_offer: list[Artifact] | None
    # The start of the run: a starter kit to pick,
    # then the AGI's deals to take one of or turn down (starts.py).
    kit_offer: list[StarterKitView] | None
    agi_deals: list[AgiDealView] | None
    # The shop being browsed, until the player leaves it.
    shop: ShopView | None
    # The rest site's choice, until the player makes it.
    rest: RestView | None
    # What the AGI has read from the cards the player chose (style.py): the
    # style it answers once one dominates (else null), and the counts behind it.
    play_style: str | None
    style_counts: dict[str, int]
    # Every node in the run, not just the current/reachable ones - the
    # frontend draws the whole dungeon graph, not just the next step.
    nodes: dict[str, MapNode]
    # The run in numbers as it stands right now (models.RunStats, kept by
    # stats.py) - live in every response, so fights_won / turns / damage /
    # defeated / killed_by can be shown mid-run, not only on the end screen.
    # `seen_deck` and `seen_gold` are the ledger note_changes compares against
    # and mean nothing to the client.
    stats: RunStats
    # Once the run is over (victory or defeat): its summary.
    summary: RunSummaryView | None = None


class NewRunRequest(BaseModel):
    seed: int | None = None
    setting: str = SETTING_PRESETS[0]
    character: Character = Character.CHRONOS
    # Run the field as a program (combat.run_program) instead of classic play.
    program_mode: bool = False
    # How hard the run should be: enemies.MIN_DIFFICULTY <= difficulty <=
    # enemies.MAX_DIFFICULTY (-1 is the story level).
    difficulty: int = 0
    # The enemy that killed the player last run, kept by the client: it
    # returns as the first elite of act 1 (nemesis.py). Anything that isn't a
    # valid, fightable enemy is dropped without an error - a stale or tampered
    # value in the browser must never keep a run from starting.
    nemesis: NemesisSpec | None = None
    # The player's first run, as the client knows it: a suggested starter kit
    # and no opening deal from the AGI (engine.new_run).
    first_run: bool = False

    @field_validator("nemesis", mode="wrap")
    @classmethod
    def _nemesis_or_nothing(cls, value: Any, handler: ValidatorFunctionWrapHandler) -> Any:
        try:
            return valid_nemesis(handler(value))
        except ValidationError:
            return None

    @field_validator("setting")
    @classmethod
    def _setting_is_a_preset_or_short_custom_text(cls, value: str) -> str:
        # This string is folded straight into the encounter agent's (and
        # narrator's) prompts - presets pass through untouched, but a
        # player-typed custom setting still gets bounded so a stray essay
        # can't blow up the prompt.
        if value in SETTING_PRESETS:
            return value
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("setting must not be empty")
        if len(cleaned) > MAX_CUSTOM_SETTING_LENGTH:
            raise ValueError(
                f"custom setting must be at most {MAX_CUSTOM_SETTING_LENGTH} characters"
            )
        return cleaned

    @field_validator("difficulty")
    @classmethod
    def _difficulty_is_in_range(cls, value: int) -> int:
        """Clamped to enemies.MIN_DIFFICULTY..MAX_DIFFICULTY instead of rejected, unlike
        `setting` above: a stray 9 or -4 should harden or soften the run, not
        fail the request (see enemies.clamp_difficulty's docstring). A
        non-number is still a 422 - clamping is about range, not type."""
        return clamp_difficulty(value)


class EventChoiceRequest(BaseModel):
    option_index: int


class PlayCardRequest(BaseModel):
    hand_index: int
    slot_index: int
    # Hand indices (before the play) of the cards a banishing card (Banish)
    # takes - exactly CardView.banish of them, or fewer if the hand is short.
    # Left out, the weakest go (combat.banish_candidates).
    banish_indices: list[int] | None = None


# A script from the player's bag (PlayerState.consumables, consumables.py).
class UseItemRequest(BaseModel):
    # Its place in the bag.
    index: int


class MoveQueuedRequest(BaseModel):
    from_slot: int
    to_slot: int


class TakeBackRequest(BaseModel):
    # "program": a queued line; "field": a permanent (its slot, or its place
    # in the background in program mode)
    zone: Literal["program", "field"]
    index: int


class EndTurnRequest(BaseModel):
    # Hand indices to discard when the hand is over the limit - exactly the
    # excess, see combat.MAX_HAND_SIZE.
    discard_indices: list[int] = Field(default_factory=list)


class ArtifactChoiceRequest(BaseModel):
    artifact_index: int


class KitChoiceRequest(BaseModel):
    kit_index: int


class DealChoiceRequest(BaseModel):
    # None turns every deal down.
    deal_index: int | None


class StarterKitView(BaseModel):
    id: str
    name: str
    blurb: str
    cards: list[CardView]
    recommended: bool = False

    @classmethod
    def of(cls, kit: StarterKit) -> StarterKitView:
        cards = [CardView.of(c) for c in kit.cards]
        return cls(
            id=kit.id,
            name=kit.name,
            blurb=kit.blurb,
            cards=cards,
            recommended=kit.recommended,
        )


class AgiDealView(BaseModel):
    kind: str
    name: str
    description: str
    # the cards taking it puts in the deck, to show as card faces
    cards: list[CardView]
    # every card its description names - removed, added, or (for an upgrade)
    # as it will be afterwards - so the frontend can show each on hover
    mentions: list[CardView]
    # a forged deal's own opening lines (forge.py), empty otherwise
    greeting: str = ""
    pitch: str = ""

    @classmethod
    def of(cls, deal: AgiDeal, deck: list[Card]) -> AgiDealView:
        removed = [c for c in deck if c.id in deal.remove]
        upgraded = [upgrade_card(c) for c in deck if c.id in deal.upgrade]
        return cls(
            kind=deal.kind.value,
            name=deal.name,
            description=deal.description,
            cards=[CardView.of(c) for c in deal.add],
            mentions=[CardView.of(c) for c in removed + deal.add + upgraded],
            greeting=deal.greeting,
            pitch=deal.pitch,
        )


class CardRewardRequest(BaseModel):
    # None skips the reward.
    card_index: int | None


class ShopBuyRequest(BaseModel):
    index: int


class ChooseNodeRequest(BaseModel):
    node_id: str


def _what_if(combat, player, card) -> list[list[int | None] | None]:
    """HandCardView.what_if: a permanent lands in the background wherever it
    is aimed, so its one answer goes to every line."""
    if not combat.program_mode:
        return []
    lines = range(len(combat.program))
    if card.type in PERMANENT_CARD_TYPES:
        once = program_what_if(combat, player, card, 0)
        return [once for _ in lines]
    return [program_what_if(combat, player, card, line) for line in lines]


def _run_view(run_id: str, session: RunSession) -> RunView:
    run = session.run
    # Every request answers with this view, so it is where the run summary
    # catches up on what the request changed in the deck and the credits -
    # and where the run is stored, to survive a restart (sessions.save_session).
    note_changes(run)
    save_session(run_id, session)
    node = run.nodes[run.current_node_id]
    node_resolved = (
        node.visited
        and session.pending_event is None
        and session.combat is None
        and run.card_reward is None
        and run.shop is None
        and run.rest is None
    )

    pending_event = None
    if session.pending_event is not None:
        pending_event = PendingEventView(
            description=session.pending_event.description,
            options=[
                EventOptionView(index=i, label=option.label, effects=describe_option(option))
                for i, option in enumerate(session.pending_event.options)
            ],
        )

    pending_combat = None
    if session.combat is not None:
        combat = session.combat
        hits = intent_hits(combat)
        mirrored = mirror_kind(combat)
        if hits:
            hit_min, hit_max = hits[0]
            # The hit before its roll - a mirrored attack card has none.
            intent_value = hit_min if mirrored == "attack" else hit_min - 1
        else:
            hit_min = hit_max = intent_value = enemy_block_gain(combat) or mirror_amount(combat)
        # Program mode: the incoming hit lands after the program has run -
        # through the block it raises, or not at all if it kills.
        preview = program_preview(combat, run.player) if combat.program_mode else None
        if preview is not None and preview.enemy_hp <= 0:
            incoming_min = incoming_max = 0
        elif preview is not None:
            after = combat.model_copy(update={"player_block": preview.player_block})
            incoming_min, incoming_max = incoming_damage(after)
        else:
            incoming_min, incoming_max = incoming_damage(combat)
        pending_combat = PendingCombatView(
            enemy_name=combat.enemy.name,
            enemy_description=combat.enemy.description,
            enemy_taunt=combat.enemy.taunt,
            enemy_body_shape=combat.enemy.body_shape,
            enemy_feature=combat.enemy.feature,
            enemy_nemesis=combat.enemy.nemesis,
            enemy_phase_taunts=combat.enemy.phase_taunts,
            enemy_attack_name=combat.enemy.attack_name,
            enemy_attack=combat.enemy.attack,
            enemy_hp=combat.enemy_hp,
            enemy_max_hp=combat.enemy.hp,
            enemy_block=combat.enemy_block,
            enemy_intent=combat.enemy_intent.value,
            enemy_intent_name=move_name(combat),
            enemy_interrupt_after=interrupt_after(combat),
            enemy_intent_value=intent_value,
            enemy_mirror_kind=mirrored,
            enemy_intent_min=hit_min,
            enemy_intent_max=hit_max,
            enemy_intent_hits=len(hits),
            incoming_min=incoming_min,
            incoming_max=incoming_max,
            boss=combat.boss,
            enemy_phase=combat.phase,
            omega_law=None if (law := active_law(combat)) is None else LAW_TEXT[law],
            omega_style=None if combat.omega_style is None else LABELS[combat.omega_style],
            enemy_phases=combat.boss_phases,
            enemy_strength=combat.enemy_strength,
            final_boss=combat.enemy.id == FINAL_BOSS_ID,
            enemy_affix=None if combat.enemy.affix is None else combat.enemy.affix.value,
            enemy_affix_description=(
                None if combat.enemy.affix is None else AFFIX_DESCRIPTIONS[combat.enemy.affix]
            ),
            enemy_enraged=is_enraged(combat),
            enemy_status={s.value: n for s, n in combat.enemy_status.items()},
            player_status={s.value: n for s, n in combat.player_status.items()},
            locked_slots=combat.locked_slots,
            hand=[
                HandCardView(
                    hand_index=i,
                    preview=[
                        action_preview(combat, card, run.player, slot)
                        for slot in range(len(combat.program))
                    ],
                    overflows=overflows(combat, card),
                    toll=omega_toll(combat, card),
                    what_if=_what_if(combat, run.player, card),
                    **CardView.of(card).model_dump(),
                )
                for i, card in enumerate(combat.hand)
            ],
            field=[None if card is None else CardView.of(card) for card in combat.field],
            field_uninstalls=[uninstalls(combat, i) for i in range(len(combat.field))],
            program_mode=combat.program_mode,
            program=[None if card is None else CardView.of(card) for card in combat.program],
            program_glitched=combat.program_glitched,
            program_preview=preview,
            challenge=None
            if combat.challenge is None
            else ChallengeView(
                text=combat.challenge.text,
                progress=combat.challenge.progress,
                status=combat.challenge.status,
                reward=combat.challenge.reward,
            ),
            player_block=combat.player_block,
            armor=player_armor(combat),
            max_hand_size=max_hand_size(combat),
            draw_count=len(combat.draw_pile),
            discard_count=len(combat.discard_pile),
            banished_count=len(combat.banished_pile),
            draw_names=sorted(card.name for card in combat.draw_pile),
            discard_names=[card.name for card in combat.discard_pile],
            banished_names=[card.name for card in combat.banished_pile],
            draw_cards=[CardView.of(c) for c in sorted(combat.draw_pile, key=lambda c: c.name)],
            discard_cards=[CardView.of(c) for c in combat.discard_pile],
            banished_cards=[CardView.of(c) for c in combat.banished_pile],
            token_limit=combat.token_limit,
            tokens_used=combat.tokens_used,
            token_regen=token_regen(combat) if combat.token_limit is not None else 0,
            turn=combat.turn,
        )

    choices = []
    switches = []
    if node_resolved and run.status is RunStatus.ONGOING:
        choices = [run.nodes[node_id] for node_id in available_choices(run)]
    elif run.status is RunStatus.ONGOING and not start_pending(run):
        switches = [run.nodes[node_id] for node_id in switch_choices(run)]

    return RunView(
        run_id=run_id,
        seed=run.seed,
        status=run.status,
        act=run.act,
        num_acts=NUM_ACTS,
        floor=run.floor,
        setting=run.setting,
        player=run.player,
        history=run.history,
        current_node=node,
        node_resolved=node_resolved,
        available_choices=choices,
        switch_choices=switches,
        program_mode=run.program_mode,
        difficulty=run.difficulty,
        pending_event=pending_event,
        pending_combat=pending_combat,
        card_reward=(
            None
            if run.card_reward is None
            else [CardView.of(c, run.player.deck) for c in run.card_reward]
        ),
        artifact_offer=run.artifact_offer,
        kit_offer=None if run.kit_offer is None else [StarterKitView.of(k) for k in run.kit_offer],
        agi_deals=(
            None
            if run.agi_deals is None
            else [AgiDealView.of(d, run.player.deck) for d in run.agi_deals]
        ),
        shop=None if run.shop is None else ShopView.of(run.shop, run.player.deck),
        rest=None if run.rest is None else RestView.of(run.rest, run.player.deck),
        play_style=(style.value if (style := play_style(run.player.deck)) else None),
        style_counts={s.value: n for s, n in style_counts(run.player.deck).items()},
        nodes=run.nodes,
        # Filled after note_changes, so this response's stats already count
        # what the request itself changed in the deck and the credits.
        stats=run.stats,
        summary=None if run.status is RunStatus.ONGOING else RunSummaryView.of(run),
    )


def _get_session_or_404(run_id: str) -> RunSession:
    session = get_session(run_id)
    if session is None:
        raise HTTPException(status_code=404, detail="run not found")
    return session


def _finish_fight(session: RunSession) -> None:
    act = session.run.act
    finalize_combat(session.run, session.combat, session.rng)
    session.combat = None
    if session.run.act != act:
        # A beaten boss opened the next act's map - its first rooms are
        # reachable now, not only after the next jump.
        session.prefetch.warm(session.run)


@app.get("/health")
def health() -> dict[str, str]:
    """For the frontend's keep-alive while a run is open: runs only live in
    this process (sessions.py), and the container scales to zero after a few
    minutes without requests."""
    return {"status": "ok"}


@app.get("/usage")
def usage_totals() -> dict[str, dict[str, int]]:
    """What the LLM agents have cost this process so far, summed per purpose
    (agent/usage.py): calls, input and output tokens. Empty while the agents
    is switched off (ENCOUNTER_AGENT_ENABLED, which gates all three agents -
    see agent/*.py) - nothing runs, so nothing is counted - and read-only
    here: the ledger is never cleared by looking at it."""
    return usage.totals()


# Errors the browser reports (see frontend/src/errors.ts): a crash there is
# otherwise invisible - the game just freezes on the player's screen.
client_log = logging.getLogger("agentic_rogue_like.client")
CLIENT_ERRORS_PER_MINUTE = 30
_client_error_times: list[float] = []


class ClientErrorReport(BaseModel):
    message: str
    stack: str | None = None
    run_id: str | None = None
    where: str | None = None


@app.post("/client-errors", status_code=204)
def report_client_error(report: ClientErrorReport) -> None:
    """Log a frontend crash. Capped per minute and per field, so a page stuck
    in an error loop (or anyone posting here) can't flood the logs."""
    now = time.monotonic()
    _client_error_times[:] = [t for t in _client_error_times if now - t < 60]
    if len(_client_error_times) >= CLIENT_ERRORS_PER_MINUTE:
        return
    _client_error_times.append(now)
    client_log.warning(
        "client error in %s (run %s): %s | %s",
        (report.where or "?")[:80],
        (report.run_id or "-")[:40],
        report.message[:500],
        (report.stack or "")[:4000],
    )


@app.get("/settings")
def list_settings() -> list[str]:
    return list(SETTING_PRESETS)


@app.get("/characters")
def list_characters() -> list[CharacterView]:
    return [
        CharacterView(
            id=hero.id,
            name=hero.name,
            title=hero.title,
            description=hero.description,
            hp=hero.hp,
            token_limit=hero.token_limit,
        )
        for hero in CHARACTERS.values()
    ]


@app.post("/runs")
def create_run(request: NewRunRequest) -> RunView:
    seed = request.seed if request.seed is not None else random.randint(0, 1_000_000)
    run = new_run(
        seed,
        setting=request.setting,
        character=request.character,
        program_mode=request.program_mode,
        difficulty=request.difficulty,
        nemesis=request.nemesis,
        first_run=request.first_run,
    )
    run_id = create_session(run, random.Random(seed))
    session = get_session(run_id)
    session.prefetch.warm(run)
    return _run_view(run_id, session)


@app.get("/runs/{run_id}")
def get_run(run_id: str) -> RunView:
    return _run_view(run_id, _get_session_or_404(run_id))


@app.get("/runs/{run_id}/verdict")
def get_verdict(run_id: str) -> dict[str, str]:
    """The AGI's verdict on a finished run (agent/verdict.py), for the end
    screen. A run still underway has no verdict yet (409). The text is made
    on the first call here and then kept in RunState.verdict on the session,
    so every later call - a reload, a second player looking at the same run -
    reads the stored text and never waits for the model again. Runs live in
    this process only (sessions.py), so storing it on the run's RunState is
    the store; like RunState.voice it disappears with the run."""
    session = _get_session_or_404(run_id)
    run = session.run
    if run.status is RunStatus.ONGOING:
        raise HTTPException(status_code=409, detail="run is still ongoing")
    if run.verdict is None:
        run.verdict = verdict.generate_verdict(run)
        save_session(run_id, session)
    return {"verdict": run.verdict}


@app.post("/runs/{run_id}/resolve")
def resolve_current_node(run_id: str) -> RunView:
    session = _get_session_or_404(run_id)
    run = session.run
    node = run.nodes[run.current_node_id]

    # visited flips true the instant resolution starts (see start_event /
    # start_combat_node / resolve_node), not once it finishes - so this is
    # the right guard even while an event/combat is still in progress. A
    # laxer check here would let a second /resolve call quietly restart a
    # combat mid-fight and hand the player a brand new hand.
    if node.visited:
        raise HTTPException(status_code=409, detail="node already resolved")
    if run.artifact_offer is not None:
        raise HTTPException(status_code=409, detail="choose an artifact first")
    if run.card_reward is not None:
        raise HTTPException(status_code=409, detail="choose a card first")
    if start_pending(run):
        raise HTTPException(
            status_code=409,
            detail="answer the pending choice (start of the run or the AGI's offer) first",
        )

    prefetch = session.prefetch
    if node.type is NodeType.EVENT:
        session.pending_event = start_event(
            run,
            session.rng,
            narrator=prefetch.narrator,
            prefetched_event=prefetch.take_event(node.id),
        )
    elif node.type in (NodeType.COMBAT, NodeType.ELITE, NodeType.BOSS):
        session.combat = start_combat_node(
            run,
            session.rng,
            prefetched_enemy=prefetch.take_enemy(node.id),
            act_pack=prefetch.act_pack(run.act),
        )
    elif node.type is NodeType.SHOP:
        open_shop(run, narrator=prefetch.narrator)
    elif node.type is NodeType.REST:
        open_rest(run, narrator=prefetch.narrator)
    else:
        resolve_node(run, session.rng, narrator=prefetch.narrator)

    return _run_view(run_id, session)


@app.post("/runs/{run_id}/combat/play-card")
def play_card_endpoint(run_id: str, request: PlayCardRequest) -> RunView:
    session = _get_session_or_404(run_id)
    if session.combat is None:
        raise HTTPException(status_code=409, detail="no combat in progress")

    try:
        play_combat_card(
            session.run,
            session.combat,
            request.hand_index,
            request.slot_index,
            session.rng,
            request.banish_indices,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # A hallucinated attack can knock the player out on their own turn.
    if session.run.player.hp <= 0 or session.combat.enemy_hp <= 0:
        _finish_fight(session)

    return _run_view(run_id, session)


@app.post("/runs/{run_id}/combat/use-item")
def use_item_endpoint(run_id: str, request: UseItemRequest) -> RunView:
    """Run a carried Script (consumables.py) during the player's own turn.

    Costs no field slot and no tokens - the Script itself is the price, and it
    is gone afterwards. Only a live fight accepts one (409 outside combat)."""
    session = _get_session_or_404(run_id)
    if session.combat is None:
        raise HTTPException(status_code=409, detail="no combat in progress")

    try:
        line = use_consumable(session.combat, session.run.player, request.index, session.rng)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    session.run.history.append(line)

    # kill.sh can knock the enemy out on the player's own turn.
    if session.combat.enemy_hp <= 0:
        _finish_fight(session)

    return _run_view(run_id, session)


@app.post("/runs/{run_id}/combat/move-queued")
def move_queued_endpoint(run_id: str, request: MoveQueuedRequest) -> RunView:
    """Program mode: move a queued action to another line (combat.move_queued)."""
    session = _get_session_or_404(run_id)
    if session.combat is None:
        raise HTTPException(status_code=409, detail="no combat in progress")
    try:
        move_queued(session.combat, request.from_slot, request.to_slot)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _run_view(run_id, session)


@app.post("/runs/{run_id}/combat/take-back")
def take_back_endpoint(run_id: str, request: TakeBackRequest) -> RunView:
    """Take a queued line or a permanent back into the hand (combat.take_back)."""
    session = _get_session_or_404(run_id)
    if session.combat is None:
        raise HTTPException(status_code=409, detail="no combat in progress")
    try:
        session.run.history.append(
            take_back(session.combat, request.zone, request.index, session.rng)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # An uninstalled Failsafe can finish the enemy off.
    if session.run.player.hp <= 0 or session.combat.enemy_hp <= 0:
        _finish_fight(session)
    return _run_view(run_id, session)


@app.post("/runs/{run_id}/combat/end-turn")
def end_turn_endpoint(run_id: str, request: EndTurnRequest | None = None) -> RunView:
    session = _get_session_or_404(run_id)
    if session.combat is None:
        raise HTTPException(status_code=409, detail="no combat in progress")

    discard = request.discard_indices if request else []
    try:
        end_combat_turn(session.run, session.combat, session.rng, discard)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # A Daemon permanent can finish the enemy off during the end of the turn.
    if session.run.player.hp <= 0 or session.combat.enemy_hp <= 0:
        _finish_fight(session)

    return _run_view(run_id, session)


@app.post("/runs/{run_id}/event-choice")
def choose_event_option(run_id: str, request: EventChoiceRequest) -> RunView:
    session = _get_session_or_404(run_id)
    if session.pending_event is None:
        raise HTTPException(status_code=409, detail="no event awaiting a choice")

    options = session.pending_event.options
    if not 0 <= request.option_index < len(options):
        raise HTTPException(status_code=400, detail="invalid option_index")

    apply_event_choice(session.run, options[request.option_index], session.rng)
    session.pending_event = None
    return _run_view(run_id, session)


@app.post("/runs/{run_id}/card-reward")
def choose_card_reward_endpoint(run_id: str, request: CardRewardRequest) -> RunView:
    session = _get_session_or_404(run_id)
    if session.run.card_reward is None:
        raise HTTPException(status_code=409, detail="no card reward pending")
    try:
        choose_card_reward(session.run, request.card_index)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _run_view(run_id, session)


@app.post("/runs/{run_id}/artifact")
def choose_artifact_endpoint(run_id: str, request: ArtifactChoiceRequest) -> RunView:
    session = _get_session_or_404(run_id)
    if session.run.artifact_offer is None:
        raise HTTPException(status_code=409, detail="no artifact offer pending")
    try:
        choose_artifact(session.run, request.artifact_index)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _run_view(run_id, session)


@app.post("/runs/{run_id}/kit")
def choose_kit_endpoint(run_id: str, request: KitChoiceRequest) -> RunView:
    session = _get_session_or_404(run_id)
    if session.run.kit_offer is None:
        raise HTTPException(status_code=409, detail="no starter kit offered")
    try:
        choose_kit(session.run, request.kit_index)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _run_view(run_id, session)


@app.post("/runs/{run_id}/agi-deal")
def choose_deal_endpoint(run_id: str, request: DealChoiceRequest) -> RunView:
    session = _get_session_or_404(run_id)
    if session.run.agi_deals is None:
        raise HTTPException(status_code=409, detail="no deal pending")
    try:
        choose_deal(session.run, request.deal_index)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _run_view(run_id, session)


def _shop_action(run_id: str, action) -> RunView:
    session = _get_session_or_404(run_id)
    if session.run.shop is None:
        raise HTTPException(status_code=409, detail="no shop open")
    try:
        action(session.run)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _run_view(run_id, session)


@app.post("/runs/{run_id}/shop/buy-card")
def buy_card_endpoint(run_id: str, request: ShopBuyRequest) -> RunView:
    return _shop_action(run_id, lambda run: buy_card(run, request.index))


@app.post("/runs/{run_id}/shop/buy-artifact")
def buy_artifact_endpoint(run_id: str, request: ShopBuyRequest) -> RunView:
    return _shop_action(run_id, lambda run: buy_artifact(run, request.index))


@app.post("/runs/{run_id}/shop/buy-script")
def buy_script_endpoint(run_id: str, request: ShopBuyRequest) -> RunView:
    """`index` is the script's place in the shop's offer (RunView.shop.scripts)."""
    return _shop_action(run_id, lambda run: buy_script(run, run.shop, request.index))


@app.post("/runs/{run_id}/shop/remove-card")
def remove_card_endpoint(run_id: str, request: ShopBuyRequest) -> RunView:
    """`index` is the card's position in the deck (RunView.player.deck)."""
    return _shop_action(run_id, lambda run: remove_card(run, request.index))


@app.post("/runs/{run_id}/shop/leave")
def leave_shop_endpoint(run_id: str) -> RunView:
    return _shop_action(run_id, leave_shop)


def _rest_action(run_id: str, action) -> RunView:
    session = _get_session_or_404(run_id)
    if session.run.rest is None:
        raise HTTPException(status_code=409, detail="no rest site open")
    try:
        action(session.run)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _run_view(run_id, session)


@app.post("/runs/{run_id}/rest/heal")
def rest_heal_endpoint(run_id: str) -> RunView:
    return _rest_action(run_id, rest_heal)


@app.post("/runs/{run_id}/rest/upgrade")
def rest_upgrade_endpoint(run_id: str, request: ShopBuyRequest) -> RunView:
    """`index` is the card's position in the deck (RunView.player.deck)."""
    return _rest_action(run_id, lambda run: rest_upgrade(run, request.index))


@app.post("/runs/{run_id}/rest/remove")
def rest_remove_endpoint(run_id: str, request: ShopBuyRequest) -> RunView:
    """`index` is the card's position in the deck (RunView.player.deck)."""
    return _rest_action(run_id, lambda run: rest_remove(run, request.index))


@app.post("/runs/{run_id}/choose-node")
def choose_next_node(run_id: str, request: ChooseNodeRequest) -> RunView:
    session = _get_session_or_404(run_id)
    run = session.run
    node = run.nodes[run.current_node_id]

    # A jump only commits once its room is entered: until then the player
    # may switch to any other room the jump could have gone to.
    if not start_pending(run) and request.node_id in switch_choices(run):
        switch_to(run, request.node_id)
        session.prefetch.warm(run)
        return _run_view(run_id, session)

    if (
        not node.visited
        or session.pending_event is not None
        or session.combat is not None
        or run.card_reward is not None
        or run.shop is not None
        or run.rest is not None
        or start_pending(run)
    ):
        raise HTTPException(status_code=409, detail="current node is not resolved yet")
    if request.node_id not in available_choices(run):
        raise HTTPException(status_code=400, detail="node_id is not reachable from here")

    move_to(run, request.node_id)
    session.prefetch.warm(run)
    return _run_view(run_id, session)


def dev() -> None:
    """Local dev entry point - `uv run agentic-rogue-like-api`.

    Loads .env (for GROQ_API_KEY / ENCOUNTER_AGENT_ENABLED) before uvicorn
    ever imports this module, then hands off to it with --reload. Deployed
    environments (Azure) set these as real env vars instead and run uvicorn
    directly, so they never go through this function.
    """
    from dotenv import load_dotenv

    load_dotenv()

    import uvicorn

    uvicorn.run("agentic_rogue_like.api:app", host="127.0.0.1", port=8000, reload=True)
