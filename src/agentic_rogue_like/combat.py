"""Deck-based combat: draw a hand, play cards onto a 5-slot field, end the turn.

A fight opens with HAND_SIZE cards; every turn end draws CARDS_PER_TURN more
(plus Prefetch bonuses) on top of whatever is still in hand, after the hand
has been discarded down to MAX_HAND_SIZE.

No energy resource - the field itself is the constraint. Action cards
(Strike, Defend, ...) need an empty slot to be played into, resolve
immediately, and go to the discard pile; permanent cards occupy the slot
they were played in for the rest of the fight instead, passively affecting
play based on where they sit (see PERMANENT_CARD_TYPES in models.py and
_field_modifiers below). A field full of permanents means no empty slot
left for anything else - Final Strike existing as an action card is the
game's own answer to that self-inflicted dead end, not a bug: destroy every
permanent at once, cash them in for damage, get the field back. Destroyed
permanents go to the banished pile - gone for the rest of the fight, unlike
discarded action cards which can be reshuffled back in.

The enemy telegraphs its next move a turn ahead (an "intent") so playing a
card is an informed choice, not a guess. Which moves it can roll, how often
and how hard they hit comes from its move set (`Enemy.moves`, see
models.EnemyMove): attack, brace for block, a multi-hit barrage, a charge-up
that telegraphs a crushing overload blow on the following turn, or a purge
that destroys the rightmost permanent on the field. Every move's strength is
a percentage of the enemy's attack stat. The default move set is the one
every enemy had before move sets existed: attack, or brace 30% of the time.

Bosses ignore their move set and fight with their own (see
_roll_boss_intent): all of the moves above, the purge only once they drop to
half HP and enter phase 2, gaining strength and block. Later acts' bosses
have a third phase at a quarter HP: stronger again, no more bracing, and a
four-hit barrage.

Characters with a context window (the Vibe-Coder, see characters.py) pay
every card's token_cost out of it, and part of it frees up again at the end
of every turn. A card that would push them past it still plays, but
hallucinates with HALLUCINATION_CHANCE: an attack hits them instead, a
block or heal goes to the enemy, anything else fizzles. Dr. Chronos has no
window - none of that touches his fights, nor the rng sequence they roll.

Two ways to drive this engine:
- step by step (start_combat / play_card / end_turn) - what the web API
  calls, one HTTP request per action, for real interactive play;
- auto_resolve_combat() - plays a full fight in one call with a simple
  bot (dump the hand into empty slots, then end the turn) so cli.py and the
  test suite stay playable end-to-end without their own card-picking UI.
"""

from __future__ import annotations

import copy
import random
from enum import StrEnum

from pydantic import BaseModel, Field

from .agent.voice import VoiceTrigger, pick_line
from .artifacts import every_nth_turn, heal, total
from .cards import can_upgrade, upgrade_card
from .characters import profile
from .models import (
    CONTROL_FLOW_TYPES,
    DEFAULT_BARRAGE_HITS,
    DEFAULT_CORRUPT_GLITCHES,
    DEFAULT_INFECT_STACKS,
    DEFAULT_INTERRUPT_AFTER,
    DEFAULT_MOVE_POWER,
    PERMANENT_CARD_TYPES,
    Affix,
    Artifact,
    Card,
    CardType,
    Character,
    Combo,
    Enemy,
    EnemyMove,
    MoveKind,
    PlayerState,
    Rarity,
    Scaling,
    Status,
)
from .style import PlayStyle

HAND_SIZE = 5  # opening hand
CARDS_PER_TURN = 3  # drawn at the end of every turn, on top of what's left
DRAW_BONUS_EVERY = 2  # a draw-bonus permanent (Prefetch) adds its card every 2nd turn
MAX_HAND_SIZE = 8  # discard down to this at the end of the turn
FIELD_SIZE = 5
MAX_AUTO_TURNS = 50
# Bots stop playing after this many cards in one turn - a backstop so a
# card combo nobody foresaw can never hang the simulator or the tests.
MAX_AUTO_PLAYS_PER_TURN = 30
# Chance that a card played past the context window backfires.
HALLUCINATION_CHANCE = 0.5
# Copilot (CHAIN) counts at most this many cards played before it in a turn.
CHAIN_MAX_PLAYS = 3
# Bridges between play styles (style.py):
GUARD_BLOCK = 5  # Guard Clause: the block the player needs for its extra run
RECYCLE_MAX_PER_TURN = 3  # cards the Recycle Bins draw per turn, all together
STACK_TRACE_CARDS = 4  # Stack Trace: +graveyard_attack per this many graveyard cards

# Move strength scales off the attack stat (plus a boss's phase strength).
# How hard each kind hits by default is models.DEFAULT_MOVE_POWER; a move in
# an enemy's move set can override it.
CHARGE_BLOCK_FACTOR = 0.25  # block raised while charging

# Elite affixes (models.Affix), scaled off the attack stat where they scale.
ARMORED_BLOCK_FACTOR = 0.3  # block raised after each of its turns
REGEN_FACTOR = 0.25  # HP healed after each of its turns
ENRAGE_FACTOR = 0.5  # extra attack once at or below half HP
THORNY_DAMAGE = 2  # HP every attack card played against it costs the player
AFFIX_DESCRIPTIONS = {
    Affix.ARMORED: "Raises block after every one of its turns.",
    Affix.REGENERATING: "Heals after every one of its turns.",
    Affix.ENRAGED: "Hits 50% harder once below half integrity.",
    Affix.THORNY: f"Every attack card you play against it costs you {THORNY_DAMAGE} integrity.",
}
# HP percentage at or below which a boss enters each phase past the first.
PHASE_HP_PERCENT = {2: 50, 3: 25}
PHASE_STRENGTH_FACTOR = 0.15  # attack gained on entering a phase
PHASE_BLOCK_FACTOR = 0.25  # block gained on entering a phase


class EnemyIntentType(StrEnum):
    # Same values as models.MoveKind - every move is an intent.
    ATTACK = "attack"
    DEFEND = "defend"
    BARRAGE = "barrage"  # several smaller hits
    CHARGE = "charge"  # raises block; the next intent is always OVERLOAD
    OVERLOAD = "overload"  # one crushing hit - never rolled, always follows a CHARGE
    PURGE = "purge"  # destroys the rightmost permanent, then hits
    INFECT = "infect"  # a light hit that leaves Malware on the player
    LOCK = "lock"  # a light hit that locks an empty field slot for the player's next turn
    CORRUPT = "corrupt"  # a light hit that shuffles Glitch cards into the draw pile
    INTERRUPT = "interrupt"  # a light hit; the program is cut off after a few lines
    REFACTOR = "refactor"  # bosses: a light hit; the program runs right to left
    COLLECT = "collect"  # a light hit; the program's last line is thrown away unrun
    RACE = "race"  # a light hit; the program's first two lines swap places
    LEAK = "leak"  # a light hit; the program's first line stays locked next turn
    # the final boss only, never in program mode: replays the action card the
    # player played last in the turn before (MirrorCopy) - not a MoveKind
    MIRROR = "mirror"


# Intents that hit the player - everything else deals no damage.
ATTACKING_INTENTS = frozenset(
    {
        EnemyIntentType.ATTACK,
        EnemyIntentType.BARRAGE,
        EnemyIntentType.OVERLOAD,
        EnemyIntentType.PURGE,
        EnemyIntentType.INFECT,
        EnemyIntentType.LOCK,
        EnemyIntentType.CORRUPT,
        EnemyIntentType.INTERRUPT,
        EnemyIntentType.REFACTOR,
        EnemyIntentType.COLLECT,
        EnemyIntentType.RACE,
        EnemyIntentType.LEAK,
        # whether a MIRROR hits depends on the card it copies (mirror_hits);
        # in here, a mirrored block or heal still counts as worth bracing for
        EnemyIntentType.MIRROR,
    }
)

# The light hit every field move (infect, lock, corrupt, interrupt) comes with.
_LIGHT_HIT_KINDS = {
    EnemyIntentType.INFECT: MoveKind.INFECT,
    EnemyIntentType.LOCK: MoveKind.LOCK,
    EnemyIntentType.CORRUPT: MoveKind.CORRUPT,
    EnemyIntentType.INTERRUPT: MoveKind.INTERRUPT,
    EnemyIntentType.REFACTOR: MoveKind.REFACTOR,
    EnemyIntentType.COLLECT: MoveKind.COLLECT,
    EnemyIntentType.RACE: MoveKind.RACE,
    EnemyIntentType.LEAK: MoveKind.LEAK,
}


# The final boss (OMEGA) answers the run it has watched (engine.adapt_omega):
# from phase 2 on it plays more of the moves that hurt the player's style
# (OMEGA_COUNTER_WEIGHTS), and in phase 3 it rewrites one law of the fight
# against that style (Law) for the rest of the fight.
class Law(StrEnum):
    DELETE_PERMANENT = "delete_permanent"  # the rightmost permanent goes, every turn
    COLLECT_GRAVEYARD = "collect_graveyard"  # the graveyard goes back into the draw pile
    ONE_SHOT_TAX = "one_shot_tax"  # one-shot cards cost HP to play
    ARMOR = "armor"  # every hit on OMEGA deals less
    PIERCE = "pierce"  # its attacks go through half the player's block
    MALWARE_HALVED = "malware_halved"  # Malware bites it for half
    COLLECT_LINE = "collect_line"  # every program run loses its last line


LAW_FOR_STYLE: dict[PlayStyle, Law] = {
    PlayStyle.PERMANENTS: Law.DELETE_PERMANENT,
    PlayStyle.GRAVEYARD: Law.COLLECT_GRAVEYARD,
    PlayStyle.ONE_SHOT: Law.ONE_SHOT_TAX,
    PlayStyle.AGGRO: Law.ARMOR,
    PlayStyle.TURTLE: Law.PIERCE,
    PlayStyle.MALWARE: Law.MALWARE_HALVED,
    PlayStyle.PROGRAM: Law.COLLECT_LINE,
}
LAW_ARMOR = 3
ONE_SHOT_TAX = 4
LAW_TEXT: dict[Law, str] = {
    Law.DELETE_PERMANENT: "At the end of every turn your rightmost permanent is deleted.",
    Law.COLLECT_GRAVEYARD: "At the end of every turn your Graveyard goes back into your Source.",
    Law.ONE_SHOT_TAX: f"One-shot cards cost {ONE_SHOT_TAX} integrity to play.",
    Law.ARMOR: f"Every hit on OMEGA deals {LAW_ARMOR} less damage.",
    Law.PIERCE: "Its attacks go through half of your block.",
    Law.MALWARE_HALVED: "Malware only does half its damage to it.",
    Law.COLLECT_LINE: "Every program run loses its last line.",
}
# Phase 2 on: the moves OMEGA plays more of against each style, by weight.
OMEGA_COUNTER_WEIGHTS: dict[PlayStyle, dict[EnemyIntentType, int]] = {
    PlayStyle.PERMANENTS: {EnemyIntentType.PURGE: 3},
    PlayStyle.GRAVEYARD: {EnemyIntentType.CORRUPT: 3},
    PlayStyle.ONE_SHOT: {EnemyIntentType.DEFEND: 3},
    PlayStyle.AGGRO: {EnemyIntentType.DEFEND: 3},
    PlayStyle.TURTLE: {EnemyIntentType.INFECT: 3},
    PlayStyle.MALWARE: {EnemyIntentType.BARRAGE: 4},
    PlayStyle.PROGRAM: {EnemyIntentType.COLLECT: 2, EnemyIntentType.RACE: 2},
}
# What playing the AGI's own forged card (forge.py) costs in the final fight.
TRAP_COST = 3

# How often a boss refactors a program, against its other moves' weights
# (attack 4, barrage 2, charge 2, brace 3).
BOSS_REFACTOR_WEIGHT = 2

# The final boss mirrors the player (MIRROR): the action card they played
# last in a turn is announced to come back at them next turn - an attack
# card hits with the damage it did, a block card shields the boss, a heal
# heals it, anything else is a plain attack. Never twice running, at most
# every MIRROR_EVERY turns, never against a program.
MIRROR_WEIGHT = 2
MIRROR_EVERY = 3
# The mirrored hit's damage in percent of the copied card's - tuned with
# balance-sim (the final boss's win rate within 3 points of before).
MIRROR_DAMAGE_PERCENT = 100

# What program mode queues: the cards that act on the fight, and the control
# flow steering them. Card flow (draw, free plays, ...) still resolves on the
# spot - at the end of the turn it would come too late. Retrieve (Undo,
# Rollback) is queued too: run as a line it fetches back what the lines
# before it just ran, ready for the next turn.
QUEUED_TYPES = CONTROL_FLOW_TYPES | {
    CardType.ATTACK,
    CardType.BLOCK,
    CardType.HEAL,
    CardType.FINAL_STRIKE,
    CardType.RETRIEVE,
}

# Named combos (run_program): card types run back to back in a program, in
# the order they run, pay out once per run as the pattern's last line runs.
COMBOS: tuple[tuple[str, tuple[CardType, ...], str, int], ...] = (
    ("Fork Bomb", (CardType.FORK, CardType.ATTACK, CardType.LOOP), "damage", 6),
    ("Burst", (CardType.ATTACK, CardType.ATTACK, CardType.ATTACK), "damage", 5),
    ("Sandwich", (CardType.BLOCK, CardType.ATTACK, CardType.BLOCK), "block", 6),
)
# ... and a program that gets this many lines through in one run
CLEAN_RUN_LINES = 5
CLEAN_RUN_DAMAGE = 5


# Statuses (models.Status).
EXPOSED_FACTOR = 1.5  # attack cards against an exposed enemy
THROTTLED_FACTOR = 0.75  # a throttled enemy's attack
STATUS_DESCRIPTIONS = {
    Status.MALWARE: "Loses that much integrity at the end of each turn, then one stack fades.",
    Status.EXPOSED: "Attack cards deal 50% more to it. Lasts that many of its turns.",
    Status.THROTTLED: "Deals 25% less. Lasts that many of its turns.",
}


class FightTally(BaseModel):
    """What the fight adds to the run summary (stats.py) - counted as it
    happens, folded into RunState.stats once the fight is over. Play never
    reads it."""

    damage_dealt: int = 0  # HP the enemy lost
    damage_taken: int = 0  # HP the player lost
    # The fight's turn count (the turn being played counts). Not kept ticking
    # alongside CombatState.turn - the fight's end stamps it from there
    # (auto_resolve_combat; stats.record_fight for an interactive fight).
    turns: int = 1
    biggest_hit: int = 0
    # Plays per card name - only the auto path fills it
    # (auto_resolve_combat); interactive play counts its cards in
    # stats.record_play instead.
    card_plays: dict[str, int] = Field(default_factory=dict)
    # The best program run so far - in classic play the best turn, and the
    # turn being played (engine.play_combat_card / end_combat_turn).
    best_combo: Combo | None = None
    turn_combo: Combo | None = None
    # What took the player's last HP: the move's name, or what else did it -
    # with the kind of blow it was (KILL_CAUSES) and how much it took.
    killed_by: str | None = None
    killed_cause: str | None = None
    killing_hit: int = 0


def offer_combo(best: Combo | None, combo: Combo | None) -> Combo | None:
    """The better of two combos: more damage, then more actions run."""
    if combo is None or not combo.runs:
        return best
    if best is None or (combo.damage, combo.runs) > (best.damage, best.runs):
        return combo
    return best


# When the AGI speaks up mid-fight (CombatVoice): the player drops below this
# share of their max HP for the first time, loses this much in one enemy
# turn, or one card of theirs deals this much.
LOW_HP_PERCENT = 30
BIG_HIT_TAKEN = 12
BIG_HIT_DEALT = 15


# The AGI's tests (engine.roll_challenge): an optional condition for a
# normal or elite fight, worth CHALLENGE_REWARD credits on top if it holds.
CHALLENGE_REWARD = 25
CHALLENGE_TURNS = 3
CHALLENGE_HP_LOSS = 5
CHALLENGE_FREE_SLOTS = 2
CHALLENGE_TEXT = {
    "fast": f"Win within {CHALLENGE_TURNS} turns.",
    "no_block": "Win without playing a Block card.",
    "unhurt": f"Win losing at most {CHALLENGE_HP_LOSS} integrity.",
    "free_slots": f"Win with at least {CHALLENGE_FREE_SLOTS} free field slots.",
}


class Challenge(BaseModel):
    """An AGI test running in this fight (see CHALLENGE_TEXT): kept up to
    date after every card and turn (update_challenge), settled when the
    fight ends (settle_challenge)."""

    kind: str  # a key of CHALLENGE_TEXT
    text: str
    progress: str = ""
    status: str = "open"  # "open", "met" or "failed"
    reward: int = CHALLENGE_REWARD
    # the player's HP as the fight began (for "unhurt")
    hp_start: int = 0


class MirrorCopy(BaseModel):
    """An action card as the final boss would replay it (MIRROR): what it
    did when the player played it, per hit for an attack."""

    name: str
    kind: str  # "attack", "block", "heal" or "other"
    amount: int = 0
    hits: int = 1


class CombatVoice(BaseModel):
    """The AGI's lines for one fight (agent/voice.py, RunState.voice).

    `say` queues a trigger's line - each trigger at most once per fight -
    and the caller that owns the log (start_combat, engine's play and turn
    wrappers, auto_resolve_combat) flushes the queue with voice_lines. Which
    line is picked comes from its own rng (voice.pick_line, seeded from
    `seed` and the trigger), so a fight plays out exactly the same with or
    without a voice: only the log differs.
    """

    lines: dict[str, list[str]]
    # The run and room the fight is in - what makes each pick its own.
    seed: str
    # Said as the fight opens, after the enemy's own lines.
    opening: list[VoiceTrigger] = Field(default_factory=list)
    fired: list[VoiceTrigger] = Field(default_factory=list)
    pending: list[str] = Field(default_factory=list)
    # The player's damage_taken when the enemy's part of the turn began.
    taken_mark: int = 0


class CombatState(BaseModel):
    enemy: Enemy
    enemy_hp: int
    enemy_block: int = 0
    enemy_intent: EnemyIntentType = EnemyIntentType.ATTACK
    # Index into enemy.moves of the move behind the intent - for an OVERLOAD
    # the CHARGE it follows. None for bosses, which roll their own moves.
    enemy_move: int | None = None
    draw_pile: list[Card]
    hand: list[Card]
    discard_pile: list[Card]
    banished_pile: list[Card] = Field(default_factory=list)
    # Classic: FIELD_SIZE slots, a permanent's position counts. Program mode:
    # the permanents running in the background - as many as get played, in
    # play order, no gaps (see _empty_field).
    field: list[Card | None] = Field(default_factory=lambda: [None] * FIELD_SIZE)
    player_block: int = 0
    # The player's artifacts, copied in at the start so every hook below can
    # read them without being handed the PlayerState.
    artifacts: list[Artifact] = Field(default_factory=list)
    turn: int = 1
    # Boss fights only: the phase it is in (out of boss_phases), and the
    # attack it has gained.
    boss: bool = False
    boss_phases: int = 2
    phase: int = 1
    enemy_strength: int = 0
    # The character's card flow (see characters.py): the context window
    # (None: no window, token costs are ignored) and the tokens spent from
    # it, cards drawn after every play, and the change to the end-of-turn draw.
    token_limit: int | None = None
    tokens_used: int = 0
    token_regen: int = 0  # used tokens freed at the end of every turn
    draw_on_play: int = 0
    turn_draw_modifier: int = 0
    plays_this_turn: int = 0  # what Copilot (CHAIN) counts
    # ids of the permanents played this turn - taking one of those back is a
    # correction and returns it to the hand; any other one gets banished
    # (take_back).
    fresh_permanents: list[str] = Field(default_factory=list)
    recycled_this_turn: int = 0  # cards the Recycle Bins drew this turn
    # Statuses and their stacks / turns left (models.Status).
    enemy_status: dict[Status, int] = Field(default_factory=dict)
    player_status: dict[Status, int] = Field(default_factory=dict)
    # Field slots an enemy's lock move has shut for the player's current turn.
    locked_slots: list[int] = Field(default_factory=list)
    # Program mode: action cards wait in `program` (by slot) and run left to
    # right at the end of the turn (run_program); whether each one was played
    # past the context window, and so will hallucinate, is rolled on queueing.
    program_mode: bool = False
    program: list[Card | None] = Field(default_factory=lambda: [None] * FIELD_SIZE)
    program_glitched: list[bool] = Field(default_factory=lambda: [False] * FIELD_SIZE)
    # cards left this turn that cost no tokens (Tab-Tab-Tab, Pair Programming)
    free_plays: int = 0
    # While a program line resolves (or is previewed): its place among the
    # queued lines in run order, and how many there are - what the
    # position scalings (LINES, FIRST_LINE, LAST_LINE) read. None otherwise.
    line_position: tuple[int, int] | None = None
    # Memory Leak: the line that ran first this turn, locked by the enemy's
    # move for the player's next turn.
    leaked_line: int | None = None
    # The final boss only (engine.adapt_omega): the style it answers, the law
    # it rewrites in phase 3, and what the AGI's forged card costs to play.
    omega_style: PlayStyle | None = None
    omega_law: Law | None = None
    trap_cost: int = 0
    # The final boss mirrors the player (MIRROR, set by omega.adapt_omega):
    # the last action card played this turn, the copy an announced MIRROR
    # replays, and the turn the last MIRROR ran on.
    mirror: bool = False
    last_action: MirrorCopy | None = None
    mirror_copy: MirrorCopy | None = None
    last_mirror_turn: int | None = None
    tally: FightTally = Field(default_factory=FightTally)
    # The AGI's test for this fight, if it set one (engine.roll_challenge).
    challenge: Challenge | None = None
    # None: the AGI says nothing this fight (balance-sim, old saves).
    voice: CombatVoice | None = None


def say(state: CombatState, trigger: VoiceTrigger) -> None:
    """Queue the AGI's line for `trigger` - once per fight, and only with a voice."""
    voice = state.voice
    if voice is None or trigger in voice.fired:
        return
    voice.fired.append(trigger)
    if (line := pick_line(voice.lines, voice.seed, trigger)) is not None:
        voice.pending.append(line)


def voice_lines(state: CombatState) -> list[str]:
    """The AGI's queued lines, for the log - the queue is emptied."""
    if state.voice is None or not state.voice.pending:
        return []
    lines, state.voice.pending = state.voice.pending, []
    return lines


def _check_low_hp(state: CombatState, player: PlayerState, hp_before: int) -> None:
    """The player just fell below LOW_HP_PERCENT of their max HP (and lives)."""

    def low(hp: int) -> bool:
        return hp * 100 < player.max_hp * LOW_HP_PERCENT

    if 0 < player.hp and low(player.hp) and not low(hp_before):
        say(state, VoiceTrigger.PLAYER_LOW_HP)


def _draw(state: CombatState, count: int, rng: random.Random) -> int:
    drawn = 0
    for _ in range(count):
        if not state.draw_pile:
            if not state.discard_pile:
                break  # deck fully exhausted - nothing left to draw
            state.draw_pile, state.discard_pile = state.discard_pile, []
            rng.shuffle(state.draw_pile)
        state.hand.append(state.draw_pile.pop())
        drawn += 1
    return drawn


def cards_per_turn(state: CombatState) -> int:
    """Cards drawn for turn `state.turn`."""
    # Prefetch draws its extra card every DRAW_BONUS_EVERY turns, Prefetch+
    # every turn
    draw_bonus = sum(
        c.value
        for c in state.field
        if c
        and c.type is CardType.DRAW_BONUS
        and (c.upgraded or state.turn % DRAW_BONUS_EVERY == 0)
    )
    artifact_bonus = every_nth_turn(state.artifacts, "extra_draw", "extra_draw_every", state.turn)
    return max(0, CARDS_PER_TURN + state.turn_draw_modifier + draw_bonus + artifact_bonus)


def token_cost(state: CombatState, card: Card) -> int:
    """What playing `card` takes from the context window - 0 without one,
    and 0 while a free play (Tab-Tab-Tab, Pair Programming) is pending."""
    if state.token_limit is None or state.free_plays:
        return 0
    return max(0, card.token_cost)


def tokens_left(state: CombatState) -> int | None:
    if state.token_limit is None:
        return None
    return max(0, state.token_limit - state.tokens_used)


def overflows(state: CombatState, card: Card) -> bool:
    """Whether `card` would push past the context window - and may hallucinate."""
    cost = token_cost(state, card)
    return cost > 0 and state.tokens_used + cost > state.token_limit


def hallucination_chance(state: CombatState) -> float:
    """Chance a card past the context window backfires, after artifacts."""
    percent = 100 + total(state.artifacts, "hallucination_percent")
    return max(0.0, HALLUCINATION_CHANCE * percent / 100)


def token_regen(state: CombatState) -> int:
    """Used tokens freed at the end of this turn: the character's own (after
    artifacts) plus Energy Drinks."""
    drinks = sum(c.value for c in state.field if c and c.type is CardType.TOKEN_REGEN)
    return state.token_regen + drinks


def _free_tokens(state: CombatState, amount: int) -> int:
    freed = max(0, min(amount, state.tokens_used))
    state.tokens_used -= freed
    return freed


def max_hand_size(state: CombatState) -> int:
    return MAX_HAND_SIZE + total(state.artifacts, "max_hand")


def is_enraged(state: CombatState) -> bool:
    return state.enemy.affix is Affix.ENRAGED and state.enemy_hp * 2 <= state.enemy.hp


def enemy_attack(state: CombatState) -> int:
    """The enemy's attack stat after artifacts and rage - before the d6 roll and block."""
    rage = round(state.enemy.attack * ENRAGE_FACTOR) if is_enraged(state) else 0
    attack = state.enemy.attack + state.enemy_strength + rage
    if Status.THROTTLED in state.enemy_status:
        attack = round(attack * THROTTLED_FACTOR)
    return max(0, attack + total(state.artifacts, "enemy_attack"))


def current_move(state: CombatState) -> EnemyMove | None:
    """The move-set entry behind the telegraphed intent (None for bosses)."""
    return None if state.enemy_move is None else state.enemy.moves[state.enemy_move]


def active_law(state: CombatState) -> Law | None:
    """The law OMEGA has rewritten - from its phase 3 on, else None."""
    return state.omega_law if state.phase >= 3 else None


def _usable_block(state: CombatState, block: int) -> int:
    """The block that counts against an enemy hit - half under OMEGA's pierce law."""
    return block // 2 if active_law(state) is Law.PIERCE else block


def _move_power(state: CombatState, kind: MoveKind) -> int:
    """Percent of the attack stat the current intent works with."""
    move = current_move(state)
    return DEFAULT_MOVE_POWER[kind] if move is None else move.power


def move_name(state: CombatState) -> str | None:
    """The current move's own name, if its move set gave it one - for a
    MIRROR the name of the card it replays."""
    if state.enemy_intent is EnemyIntentType.MIRROR and state.mirror_copy is not None:
        return state.mirror_copy.name
    move = current_move(state)
    return None if move is None else move.name


def enemy_block_gain(state: CombatState) -> int:
    """Block the enemy raises with its current intent (0 if it isn't raising any)."""
    base = state.enemy.attack + state.enemy_strength
    if state.enemy_intent is EnemyIntentType.DEFEND:
        return round(base * _move_power(state, MoveKind.DEFEND) / 100)
    if state.enemy_intent is EnemyIntentType.CHARGE:
        return round(base * CHARGE_BLOCK_FACTOR)
    if mirror_kind(state) == "block":
        return mirror_amount(state)
    return 0


def intent_hits(state: CombatState) -> list[tuple[int, int]]:
    """(lowest, highest) raw damage of each hit the telegraphed intent deals -
    before block and armor. Empty for intents that don't attack.
    """
    base = enemy_attack(state)
    intent = state.enemy_intent
    if intent is EnemyIntentType.ATTACK:
        hit = round(base * _move_power(state, MoveKind.ATTACK) / 100)
        return [(hit + 1, hit + 6)]
    if intent is EnemyIntentType.BARRAGE:
        hit = round(base * _move_power(state, MoveKind.BARRAGE) / 100)
        return [(hit + 1, hit + 3)] * barrage_hits(state)
    if intent is EnemyIntentType.OVERLOAD:
        # The power of the CHARGE it follows.
        hit = round(base * _move_power(state, MoveKind.CHARGE) / 100)
        return [(hit + 1, hit + 6)]
    if intent is EnemyIntentType.PURGE:
        hit = round(base * _move_power(state, MoveKind.PURGE) / 100)
        return [(hit + 1, hit + 6)]
    if intent in _LIGHT_HIT_KINDS:
        hit = round(base * _move_power(state, _LIGHT_HIT_KINDS[intent]) / 100)
        return [(hit + 1, hit + 6)]
    if intent is EnemyIntentType.MIRROR:
        return mirror_hits(state)
    return []


def mirror_hits(state: CombatState) -> list[tuple[int, int]]:
    """A MIRROR's hits: a copied attack card's own damage, exactly, once per
    hit (MIRROR_DAMAGE_PERCENT of it); a copy of anything but a block or a
    heal is a plain attack; a mirrored block or heal doesn't hit."""
    copy = state.mirror_copy
    if copy is None or copy.kind == "other":
        hit = round(enemy_attack(state) * _move_power(state, MoveKind.ATTACK) / 100)
        return [(hit + 1, hit + 6)]
    if copy.kind == "attack":
        hit = round(copy.amount * MIRROR_DAMAGE_PERCENT / 100)
        return [(hit, hit)] * copy.hits
    return []


def barrage_hits(state: CombatState) -> int:
    move = current_move(state)
    if move is not None:
        return move.hits
    return DEFAULT_BARRAGE_HITS + (1 if state.phase >= 3 else 0)


def _damage_taken(hits: list[int], block: int, armor: int) -> int:
    """HP lost to `hits`: armor shaves every hit, block soaks up what's left
    until it runs out."""
    taken = 0
    for raw in hits:
        through = max(0, raw - armor)
        soaked = min(through, block)
        block -= soaked
        taken += through - soaked
    return taken


def player_armor(state: CombatState) -> int:
    """Flat reduction of the enemy's hit: armor cards on the field plus artifacts."""
    armor = sum(c.value for c in state.field if c is not None and c.type is CardType.ARMOR)
    return armor + total(state.artifacts, "armor")


def fortify_block(state: CombatState) -> int:
    """Block the Mainframes raise at the end of the turn, before the enemy acts."""
    fortify = sum(c.value for c in state.field if c and c.type is CardType.FORTIFY)
    return fortify * permanent_count(state)


def retained_block(state: CombatState) -> int:
    """Block that Retained State carries over into the next round: its
    value per permanent on the field."""
    return total(state.artifacts, "retain_block") * permanent_count(state)


def quarantine_block(state: CombatState) -> int:
    """Block the Quarantines raise at the end of the turn: their value per 2
    Malware on the enemy, before the enemy acts (and before Malware ticks)."""
    quarantine = sum(c.value for c in state.field if c and c.type is CardType.QUARANTINE)
    return quarantine * state.enemy_status.get(Status.MALWARE, 0) // 2


def turn_block(state: CombatState) -> int:
    """Block the artifacts raise at the end of this turn, before the enemy acts."""
    return every_nth_turn(state.artifacts, "turn_block", "turn_block_every", state.turn)


def incoming_damage(state: CombatState) -> tuple[int, int]:
    """(lowest, highest) damage the telegraphed attack would do if the turn
    ended now - the roll on top of the attack stat, after the block the
    player has and is about to raise, and after armor. (0, 0) while the enemy
    isn't attacking.
    """
    hits = intent_hits(state)
    if not hits:
        return 0, 0
    block = state.player_block + fortify_block(state) + quarantine_block(state) + turn_block(state)
    block = _usable_block(state, block)
    armor = player_armor(state)
    return (
        _damage_taken([low for low, _ in hits], block, armor),
        _damage_taken([high for _, high in hits], block, armor),
    )


def excess_hand_cards(state: CombatState) -> int:
    """How many cards have to be discarded before the turn can end."""
    return max(0, len(state.hand) - max_hand_size(state))


def _discard_excess(state: CombatState, discard: list[int] | None) -> str:
    """Discard the hand down to the hand limit (max_hand_size).

    `discard` names the hand indices to throw away and has to match the excess
    exactly; None lets the bots skip the choice and drops the most recently
    drawn cards. Raises ValueError before touching the hand if it doesn't fit.
    """
    excess = excess_hand_cards(state)
    if discard is None:
        discard = list(range(len(state.hand) - excess, len(state.hand)))
    if len(set(discard)) != len(discard) or len(discard) != excess:
        raise ValueError(f"discard exactly {excess} card(s) to end the turn")
    if any(not 0 <= i < len(state.hand) for i in discard):
        raise ValueError("discard index is out of range")
    if not discard:
        return ""
    discarded = [state.hand[i] for i in sorted(discard)]
    for i in sorted(discard, reverse=True):
        state.discard_pile.append(state.hand.pop(i))
    return f"Your hand is too full - you discard {_names(discarded)}."


def _roll_enemy_move(state: CombatState, rng: random.Random) -> int:
    """Index of the move a regular enemy does next, weighted by the move set.

    Same rules as a boss's: a charge is always followed by its overload (the
    caller handles that), never straight by another charge, and a purge is
    only rolled while there is a permanent on the field to destroy.
    models.Enemy guarantees an attack or barrage, so something is always left.
    """
    previous = state.enemy_intent
    options = [
        i
        for i, move in enumerate(state.enemy.moves)
        if not (move.kind is MoveKind.PURGE and not permanent_count(state))
        and not (move.kind is MoveKind.CHARGE and previous is EnemyIntentType.OVERLOAD)
    ]
    # A single option still draws, so the rng stays in step either way.
    weights = [state.enemy.moves[i].weight for i in options]
    return rng.choices(options, weights=weights)[0]


def _roll_boss_intent(state: CombatState, rng: random.Random) -> EnemyIntentType:
    """A boss's next move: a charge is always followed by its overload, an
    overload never straight by another charge, purges only come from phase 2
    on while there is a permanent on the field to destroy, and in phase 3 it
    stops bracing. Against a program it refactors now and then - never
    twice in a row."""
    previous = state.enemy_intent
    if previous is EnemyIntentType.CHARGE:
        return EnemyIntentType.OVERLOAD
    weights = {
        EnemyIntentType.ATTACK: 4,
        EnemyIntentType.BARRAGE: 2,
        EnemyIntentType.CHARGE: 2,
        EnemyIntentType.DEFEND: 3,
    }
    if state.phase >= 2:
        weights[EnemyIntentType.DEFEND] = 2
        if permanent_count(state):
            weights[EnemyIntentType.PURGE] = 2
    if state.phase >= 3:
        del weights[EnemyIntentType.DEFEND]
    if previous is EnemyIntentType.OVERLOAD:
        del weights[EnemyIntentType.CHARGE]
    if state.program_mode and previous is not EnemyIntentType.REFACTOR:
        weights[EnemyIntentType.REFACTOR] = BOSS_REFACTOR_WEIGHT
    if _can_mirror(state, previous):
        weights[EnemyIntentType.MIRROR] = MIRROR_WEIGHT
    if state.omega_style is not None and state.phase >= 2:
        # OMEGA allocates more of itself to the player's style
        for intent, weight in OMEGA_COUNTER_WEIGHTS[state.omega_style].items():
            if intent is EnemyIntentType.PURGE and not permanent_count(state):
                continue
            if intent in (EnemyIntentType.COLLECT, EnemyIntentType.RACE) and not state.program_mode:
                continue
            weights[intent] = max(weights.get(intent, 0), weight)
    intent = rng.choices(list(weights), weights=list(weights.values()))[0]
    if intent is EnemyIntentType.MIRROR:
        # what it replays is fixed now, so the announcement can name it
        state.mirror_copy = state.last_action
        state.last_mirror_turn = state.turn + 1
    return intent


def _can_mirror(state: CombatState, previous: EnemyIntentType) -> bool:
    """Whether the next turn may be a MIRROR (see MIRROR_WEIGHT): the final
    boss, outside program mode, with an action card played this turn to copy,
    not straight after a MIRROR and at most every MIRROR_EVERY turns."""
    if not state.mirror or state.program_mode or state.last_action is None:
        return False
    if previous is EnemyIntentType.MIRROR:
        return False
    last = state.last_mirror_turn
    return last is None or state.turn + 1 - last >= MIRROR_EVERY


def _roll_next_intent(state: CombatState, rng: random.Random) -> None:
    """Set the enemy's next intent (and the move behind it)."""
    if state.boss:
        state.enemy_intent = _roll_boss_intent(state, rng)
        return
    if state.enemy_intent is EnemyIntentType.CHARGE:
        # enemy_move stays on the CHARGE: its power is the overload's.
        state.enemy_intent = EnemyIntentType.OVERLOAD
        return
    state.enemy_move = _roll_enemy_move(state, rng)
    state.enemy_intent = EnemyIntentType(state.enemy.moves[state.enemy_move].kind.value)


def _check_boss_phase(state: CombatState) -> str:
    """Move a boss into its next phase(s) once its HP drops to the threshold
    (PHASE_HP_PERCENT) - each phase entered once, and only up to boss_phases."""
    line = ""
    while (
        state.boss
        and state.phase < state.boss_phases
        and state.enemy_hp > 0
        and state.enemy_hp * 100 <= state.enemy.hp * PHASE_HP_PERCENT[state.phase + 1]
    ):
        state.phase += 1
        say(state, VoiceTrigger.BOSS_PHASE)
        strength = max(1, round(state.enemy.attack * PHASE_STRENGTH_FACTOR))
        state.enemy_strength += strength
        block = round(state.enemy.attack * PHASE_BLOCK_FACTOR)
        state.enemy_block += block
        line += (
            f" {state.enemy.name} overclocks into phase {state.phase}: +{strength} attack "
            f"and {block} block!"
        )
        taunts = state.enemy.phase_taunts
        if state.phase - 2 < len(taunts):
            line += f" {taunts[state.phase - 2]}"
        if (law := active_law(state)) is not None:
            line += f" New law: {LAW_TEXT[law]}"
    return line


def phase_floor(state: CombatState) -> int:
    """The HP a boss can't be brought below in its current phase: its next
    phase's threshold - a boss never skips a phase, a hit or a tick that
    would carry it past one stops there (and _check_boss_phase moves it on).
    0 for anything else, or once its last phase has begun."""
    if not state.boss or state.phase >= state.boss_phases:
        return 0
    return max(1, state.enemy.hp * PHASE_HP_PERCENT[state.phase + 1] // 100)


def _lose_hp(state: CombatState, amount: int) -> int:
    """The enemy loses up to `amount` HP, no further than phase_floor.
    Returns what it lost."""
    lost = max(0, min(amount, state.enemy_hp - phase_floor(state)))
    state.enemy_hp -= lost
    state.tally.damage_dealt += lost
    return lost


def _damage_enemy(state: CombatState, damage: int) -> tuple[int, int]:
    """Apply damage to the enemy's block first, then its HP. Returns (absorbed, dealt)."""
    if active_law(state) is Law.ARMOR:
        damage = max(0, damage - LAW_ARMOR)
    absorbed = min(damage, state.enemy_block)
    state.enemy_block -= absorbed
    dealt = damage - absorbed
    lost = _lose_hp(state, dealt)
    state.tally.biggest_hit = max(state.tally.biggest_hit, lost)
    return absorbed, dealt


# What kind of blow took the player's last HP - the end screen's tip goes by
# it: an enemy's plain attack, its multi-hit barrage, a charged overload, the
# final boss mirroring a card, Malware ticking on the player, or the player's
# own play (a hallucinated attack, thorns, OMEGA's tolls).
KILL_CAUSES = ("attack", "barrage", "overload", "mirror", "malware", "self")


def _hurt(
    state: CombatState, player: PlayerState, damage: int, source: str, cause: str = "attack"
) -> None:
    """The player loses `damage` HP to `source` (a move's name, Malware, ...),
    which the run summary names if it is the blow that takes their last HP -
    with its `cause` (KILL_CAUSES) and the damage it did."""
    lost = min(damage, player.hp)
    player.hp -= lost
    state.tally.damage_taken += lost
    if lost and player.hp == 0 and state.tally.killed_by is None:
        state.tally.killed_by = source
        state.tally.killed_cause = cause
        state.tally.killing_hit = damage


def start_combat(
    deck: list[Card],
    enemy: Enemy,
    rng: random.Random,
    artifacts: list[Artifact] | None = None,
    boss: bool = False,
    boss_phases: int = 2,
    character: Character = Character.CHRONOS,
    program_mode: bool = False,
    voice: CombatVoice | None = None,
) -> tuple[CombatState, list[str]]:
    """Shuffle a *copy* of `deck` into the draw pile and draw an opening hand.

    `deck` (the player's owned cards) is read, never mutated - the piles
    below are the combat-scoped working copy that gets folded back once the
    fight ends. `boss` switches on the boss move set, with `boss_phases`
    phases (2 or 3). `character` sets the card flow (see characters.py).
    `voice`: the AGI's lines for this fight (CombatVoice), None for none.
    """
    artifacts = list(artifacts or [])
    hero = profile(character)
    hp_percent = total(artifacts, "enemy_hp_percent")
    if hp_percent:
        enemy = enemy.model_copy(update={"hp": max(1, round(enemy.hp * (100 + hp_percent) / 100))})
    draw_pile = list(deck)
    rng.shuffle(draw_pile)
    state = CombatState(
        enemy=enemy,
        enemy_hp=enemy.hp,
        draw_pile=draw_pile,
        hand=[],
        discard_pile=[],
        field=[] if program_mode else [None] * FIELD_SIZE,
        player_block=total(artifacts, "start_block"),
        artifacts=artifacts,
        boss=boss,
        boss_phases=boss_phases,
        token_limit=(
            None
            if hero.token_limit is None
            else max(1, hero.token_limit + total(artifacts, "token_window"))
        ),
        token_regen=hero.token_regen + total(artifacts, "token_regen"),
        draw_on_play=hero.draw_on_play,
        turn_draw_modifier=hero.turn_draw_modifier,
        free_plays=total(artifacts, "opening_free_plays"),
        program_mode=program_mode,
        voice=voice,
    )
    if program_mode:
        lines = FIELD_SIZE + hero.extra_program_lines + total(artifacts, "extra_lines")
        state.program, state.program_glitched = [None] * lines, [False] * lines
    _roll_next_intent(state, rng)
    _draw(state, HAND_SIZE + total(artifacts, "opening_hand"), rng)
    log = [f"A {enemy.name} appears! ({enemy.hp} integrity)"]
    if enemy.taunt:
        log.append(enemy.taunt)
    if enemy.description:
        log.append(enemy.description)
    if enemy.affix is not None:
        log.append(f"It is {enemy.affix.value}: {AFFIX_DESCRIPTIONS[enemy.affix]}")
    for trigger in voice.opening if voice is not None else []:
        say(state, trigger)
    log.extend(voice_lines(state))
    if boss:
        later = " and again at a quarter" if boss_phases >= 3 else ""
        log.append(
            f"{enemy.name} is a boss: it barrages, charges up crushing blows, "
            f"and grows stronger at half integrity{later}."
        )
    if opening := total(artifacts, "opening_damage"):
        _, dealt = _damage_enemy(state, opening)
        log.append(f"Your artifacts strike first for {dealt} damage.{_check_boss_phase(state)}")
    log.extend(voice_lines(state))
    return state, log


def _amplifier_multiplier(state: CombatState, slot_index: int) -> float:
    """1 + every amplifier's percent to the left of `slot_index` (25 each, 40 upgraded)."""
    boost = sum(
        c.value
        for i, c in enumerate(state.field)
        if c is not None and c.type is CardType.AMPLIFIER and _boosts(state, i, slot_index)
    )
    return 1 + boost / 100


def _boosts(state: CombatState, field_index: int, slot_index: int) -> bool:
    """Whether a left-boosting permanent (Overclock, Copilot) at `field_index`
    reaches `slot_index`. A program's background permanents reach every line."""
    return state.program_mode or field_index < slot_index


def _chain_bonus(state: CombatState, slot_index: int) -> int:
    """Flat bonus from the Copilots (CHAIN) left of `slot_index`: their value
    for every card already played this turn, up to CHAIN_MAX_PLAYS of them -
    uncapped, a long chain would grow quadratically."""
    chain = sum(
        c.value
        for i, c in enumerate(state.field)
        if c is not None and c.type is CardType.CHAIN and _boosts(state, i, slot_index)
    )
    return chain * min(state.plays_this_turn, CHAIN_MAX_PLAYS)


def play_card(
    state: CombatState,
    hand_index: int,
    slot_index: int,
    player: PlayerState,
    rng: random.Random,
    banish: list[int] | None = None,
) -> str:
    """`banish`: for a card that banishes hand cards (Banish), the hand
    indices - before the play - of the cards it takes (see _banish_choice).

    What the play makes the AGI say is queued on the voice (voice_lines)."""
    hp_before, dealt_before = player.hp, state.tally.damage_dealt
    copy = _mirror_copy(state, hand_index, player)
    played = state.hand[hand_index] if 0 <= hand_index < len(state.hand) else None
    line = _play_card(state, hand_index, slot_index, player, rng, banish)
    if copy is not None:
        state.last_action = copy
    update_challenge(state, player, played)
    if state.tally.damage_dealt - dealt_before >= BIG_HIT_DEALT:
        say(state, VoiceTrigger.BIG_HIT_DEALT)
    _check_low_hp(state, player, hp_before)
    return line


def free_field_slots(state: CombatState) -> int:
    """Field slots no permanent holds - in program mode, those its
    background has left of FIELD_SIZE."""
    return FIELD_SIZE - permanent_count(state)


def update_challenge(state: CombatState, player: PlayerState, played: Card | None = None) -> None:
    """Bring the fight's AGI test up to date - after a card (`played`) or a
    turn. A broken condition fails it for good; nothing here passes it, only
    winning does (settle_challenge)."""
    challenge = state.challenge
    if challenge is None or challenge.status != "open":
        return
    kind = challenge.kind
    if kind == "fast":
        challenge.progress = f"turn {min(state.turn, CHALLENGE_TURNS)}/{CHALLENGE_TURNS}"
        if state.turn > CHALLENGE_TURNS:
            challenge.status = "failed"
    elif kind == "no_block":
        challenge.progress = "no block played"
        if played is not None and played.type is CardType.BLOCK:
            challenge.status = "failed"
            challenge.progress = f"{played.name} played"
    elif kind == "unhurt":
        lost = max(0, challenge.hp_start - player.hp)
        challenge.progress = f"{lost}/{CHALLENGE_HP_LOSS} integrity lost"
        if lost > CHALLENGE_HP_LOSS:
            challenge.status = "failed"
    elif kind == "free_slots":
        challenge.progress = f"{free_field_slots(state)} slots free"


def settle_challenge(state: CombatState, player: PlayerState, won: bool) -> str | None:
    """Settle the fight's AGI test once the fight is over: met only by a win
    that kept its condition. The log line it ends with - None without a test.
    The reward is the caller's to pay (engine.finalize_combat)."""
    challenge = state.challenge
    if challenge is None:
        return None
    update_challenge(state, player)
    if challenge.status == "open":
        holds = challenge.kind != "free_slots" or free_field_slots(state) >= CHALLENGE_FREE_SLOTS
        challenge.status = "met" if won and holds else "failed"
    if challenge.status == "met":
        return f"AGI test passed: {challenge.text} +{challenge.reward} credits."
    return f"AGI test failed: {challenge.text}"


def _mirror_copy(state: CombatState, hand_index: int, player: PlayerState) -> MirrorCopy | None:
    """The card about to be played as the final boss would mirror it - None
    for a fight without the mirror, a permanent, a Glitch or a bad index.
    Read before the play, so an attack keeps the damage it is about to do."""
    if not state.mirror or state.program_mode or not 0 <= hand_index < len(state.hand):
        return None
    card = state.hand[hand_index]
    if card.type in PERMANENT_CARD_TYPES or card.type is CardType.GLITCH:
        return None
    if card.type is CardType.ATTACK:
        return MirrorCopy(
            name=card.name, kind="attack", amount=attack_damage(state, card, player), hits=card.hits
        )
    if card.type is CardType.BLOCK:
        return MirrorCopy(name=card.name, kind="block", amount=block_amount(state, card))
    if card.type is CardType.HEAL:
        return MirrorCopy(name=card.name, kind="heal", amount=card.value)
    return MirrorCopy(name=card.name, kind="other")


def mirror_kind(state: CombatState) -> str | None:
    """What the announced MIRROR does - None for any other intent."""
    if state.enemy_intent is not EnemyIntentType.MIRROR or state.mirror_copy is None:
        return None
    return state.mirror_copy.kind


def mirror_amount(state: CombatState) -> int:
    """The block or HP a mirrored block or heal card gives the boss (0 else)."""
    if mirror_kind(state) in ("block", "heal"):
        return state.mirror_copy.amount
    return 0


def _play_card(
    state: CombatState,
    hand_index: int,
    slot_index: int,
    player: PlayerState,
    rng: random.Random,
    banish: list[int] | None = None,
) -> str:
    if not 0 <= hand_index < len(state.hand):
        raise ValueError(f"hand_index {hand_index} is out of range")
    if not 0 <= slot_index < len(state.program):
        raise ValueError(f"slot_index {slot_index} is out of range")
    if slot_taken(state, slot_index, state.hand[hand_index]):
        raise ValueError(f"slot {slot_index} is occupied")
    if slot_index in state.locked_slots and _needs_slot(state, state.hand[hand_index]):
        raise ValueError(f"slot {slot_index} is locked this turn")
    banished = _banish_choice(state, hand_index, banish)

    card = state.hand.pop(hand_index)
    # Rolled before anything else is paid, and only past the context window -
    # a character without one never rolls here.
    hallucinates = overflows(state, card) and rng.random() < hallucination_chance(state)
    state.tokens_used += token_cost(state, card)
    if state.free_plays:
        state.free_plays -= 1
    # The cost is paid before anything else, so a card like Memory Dump can't
    # throw away the very cards it is about to draw - and Banish can't banish them.
    cost_line = _pay_banish(state, banished, rng) + _pay_discard_cost(state, card, rng)
    cost_line += _omega_toll(state, card, player)

    if queues(state, card):
        # Paid for now, run at the end of the turn (run_program).
        state.program[slot_index] = card
        state.program_glitched[slot_index] = hallucinates
        line = cost_line + f"You queue {card.name} in line {slot_index + 1}."
    elif hallucinates:
        line = cost_line + _hallucinate(state, card, slot_index, player)
        if card.exhaust:
            line += _banish(state, [card], rng)
        else:
            state.discard_pile.append(card)
    elif card.type in PERMANENT_CARD_TYPES and state.program_mode:
        state.field.append(card)
        state.fresh_permanents.append(card.id)
        line = cost_line + f"You start {card.name} - it keeps running in the background."
    elif card.type in PERMANENT_CARD_TYPES:
        state.field[slot_index] = card
        state.fresh_permanents.append(card.id)
        line = cost_line + f"You play {card.name} in slot {slot_index + 1} - it stays on the field."
    else:
        # Action card: the multiplier is read from the field *before* the
        # effect runs, so e.g. Final Strike destroying the very Amplifier it
        # benefited from still counts that benefit.
        multiplier = _amplifier_multiplier(state, slot_index)
        bonus = _chain_bonus(state, slot_index)
        line = cost_line + _apply_action_effect(state, card, multiplier, player, rng, bonus)
        if card.applies is not None and state.enemy_hp > 0:
            line += " " + _afflict(state, card.applies, card.applies_amount)

        if card.exhaust:
            line += " It's used up and banished for the rest of the fight."
            line += _banish(state, [card], rng)
        else:
            state.discard_pile.append(card)

        if card.draw:
            drawn = _draw(state, card.draw, rng)
            line += f" You draw {drawn} card(s)."

    state.plays_this_turn += 1
    if state.draw_on_play:
        drawn = _draw(state, state.draw_on_play, rng)
        line += f" You draw {drawn} card(s)."
    if state.token_limit is not None:
        line += f" Context: {state.tokens_used}/{state.token_limit} tokens."
    return line + _check_boss_phase(state)


def move_queued(state: CombatState, from_slot: int, to_slot: int) -> None:
    """Program mode: move a queued action to another line - swapping with
    whatever action waits there. A locked line takes nothing."""
    if not state.program_mode:
        raise ValueError("only a program can be rearranged")
    for slot in (from_slot, to_slot):
        if not 0 <= slot < len(state.program):
            raise ValueError(f"slot {slot} is out of range")
    if state.program[from_slot] is None:
        raise ValueError(f"no queued card in line {from_slot}")
    if to_slot in state.locked_slots:
        raise ValueError(f"line {to_slot} is locked this turn")
    p, g = state.program, state.program_glitched
    p[from_slot], p[to_slot] = p[to_slot], p[from_slot]
    g[from_slot], g[to_slot] = g[to_slot], g[from_slot]


def take_back(state: CombatState, zone: str, index: int, rng: random.Random | None = None) -> str:
    """Take a card off the field: a queued program line (zone "program") or a
    permanent (zone "field" - its slot in classic play, its place in the
    background in program mode). What it cost to play stays paid.

    A queued line, or a permanent played this very turn, goes back into the
    hand - a correction; it no longer counts as played this turn, so playing
    it again doesn't feed Copilot twice. A permanent that has been running
    since an earlier turn gets uninstalled instead: banished for the rest of
    the fight (and whatever reacts to a banish fires - see _banish)."""
    if zone == "program":
        if not state.program_mode:
            raise ValueError("only a program has lines")
        if not 0 <= index < len(state.program) or state.program[index] is None:
            raise ValueError(f"no queued card in line {index}")
        card = state.program[index]
        state.program[index], state.program_glitched[index] = None, False
    elif zone == "field":
        if not 0 <= index < len(state.field) or state.field[index] is None:
            raise ValueError(f"no card on the field at {index}")
        card = state.field[index]
        if state.program_mode:
            state.field.pop(index)
        else:
            state.field[index] = None
        if card.id not in state.fresh_permanents:
            line = f"You uninstall {card.name} - it is banished for the rest of the fight."
            return line + _banish(state, [card], rng or random.Random())
        state.fresh_permanents.remove(card.id)
    else:
        raise ValueError(f"unknown zone {zone!r}")
    state.hand.append(card)
    state.plays_this_turn = max(0, state.plays_this_turn - 1)
    return f"You take {card.name} back into your hand."


def uninstalls(state: CombatState, index: int) -> bool:
    """Whether taking the permanent at field `index` back banishes it (it was
    played before this turn) rather than returning it to the hand."""
    card = state.field[index] if 0 <= index < len(state.field) else None
    return card is not None and card.id not in state.fresh_permanents


def _banish(state: CombatState, cards: list[Card], rng: random.Random) -> str:
    """Put `cards` on the banished pile, then fire what reacts to a banish:
    a card's own banish_damage (Failsafe), Logic Bomb's Malware and the
    Recycle Bins' draw (RECYCLE_MAX_PER_TURN a turn). Junk (Glitch) feeds
    none of it - flushing it out is no reward. Returns the log, with a
    leading space, or "" if nothing reacted."""
    state.banished_pile.extend(cards)
    counted = [c for c in cards if c.type is not CardType.GLITCH]
    parts: list[str] = []
    for card in counted:
        if card.banish_damage and state.enemy_hp > 0:
            _, dealt = _damage_enemy(state, card.banish_damage)
            parts.append(
                f"{card.name} goes off for {dealt} damage. "
                f"{state.enemy.name} at {state.enemy_hp} integrity."
            )
    if (malware := total(state.artifacts, "banish_malware") * len(counted)) and state.enemy_hp > 0:
        parts.append("Logic Bomb: " + _afflict(state, Status.MALWARE, malware))
    recycle = sum(c.value for c in state.field if c and c.type is CardType.RECYCLE)
    if recycle and counted:
        room = max(0, RECYCLE_MAX_PER_TURN - state.recycled_this_turn)
        want = min(room, recycle * len(counted))
        if want:
            drawn = _draw(state, want, rng)
            state.recycled_this_turn += drawn
            parts.append(f"Your Recycle Bin draws {drawn} card(s).")
    return "".join(" " + p for p in parts)


class ProgramStep(BaseModel):
    """What one queued line did when the program ran (run_program's trace)."""

    slot: int
    name: str
    type: CardType
    # "ran", "cut" (an interrupt or a Segfault stopped it), "collected" (a
    # garbage collector threw it away) or "skipped" (the enemy was down)
    outcome: str
    runs: int  # how often its action ran - a fork's target twice, a loop its repeats
    damage: int  # the enemy's HP lost
    dealt: int  # ... its HP and block
    block: int  # block the player raised
    heal: int
    hurt: int  # HP the player lost (a hallucination, thorns)
    enemy_hp: int  # after it
    enemy_block: int
    combo: str | None = None  # the named combo it completed (COMBOS)
    retrieved: list[str] = Field(default_factory=list)  # what a retrieve fetched back
    # how its first run came to its number (action_formula) - attacks and blocks
    formula: str | None = None


def run_program(
    state: CombatState,
    player: PlayerState,
    rng: random.Random,
    trace: list[ProgramStep] | None = None,
) -> list[str]:
    """Program mode, end of the turn: run the queued actions left to right.

    Every action resolves as if it had just been played in its line (the
    amplifiers and Copilots to its left count). Control flow steers the
    actions after it: fork runs the next one twice, if_wounded does so only
    if the enemy is at half HP or less by the time it runs, loop runs the
    last one again. Once the enemy
    is down the rest is skipped - one-shots included, which are then kept
    for the next fight.

    The program artifacts hook in here: Hot Path upgrades the card in its
    line for the run, Branch Predictor boosts every action once the enemy is
    at half HP, Tail Call runs the last line once more, Pipeline boosts the
    action right after control flow and Compiler the last line's action, by
    the other card types that ran before it.
    """
    log: list[str] = []
    forks, last, ran = 0, None, 0
    # An interrupting enemy lets only its first few lines run.
    cut_after = interrupt_after(state)
    lines_run = 0
    # Copilot and Ship It count the cards played this turn - every queued
    # one but themselves has been by the time the program runs - or the
    # actions run so far, once forks and loops have run more than that.
    played = state.plays_this_turn
    hot = total(state.artifacts, "hot_path") - 1
    pipeline = total(state.artifacts, "pipeline")
    predictor = total(state.artifacts, "wounded_bonus")
    last_line = len(state.program) - 1
    tail_call = every_nth_turn(state.artifacts, "tail_call", "tail_call_every", state.turn)
    compiler = total(state.artifacts, "compiler_bonus")
    types: set[CardType] = set()  # what ran so far
    after_flow = False
    # For the run summary's best combo: the damage this run deals, and what ran.
    dealt_before, ran_names = state.tally.damage_dealt, []
    piped = 0  # Pipe's bonus for the next action
    # Buffer and Flush: how many actions still store their damage, and how
    # much is stored - lost if no Flush lets it out this run.
    buffering, stored = 0, 0
    # the types run so far, in order (None for a hallucination), for the combos
    run_types: list[CardType | None] = []
    combos_done: set[str] = set()
    # A refactoring boss runs it right to left: control flow then steers the
    # actions run after it, now the ones to its left.
    order = _run_order(state)
    # the queued lines in run order, for the position scalings
    queued = [s for s in order if state.program[s] is not None]
    # The enemy's program moves: a race condition swaps the first two lines
    # to run, a garbage collector throws the last one away unrun.
    if state.enemy_intent is EnemyIntentType.RACE and len(queued) >= 2:
        a, b = order.index(queued[0]), order.index(queued[1])
        order[a], order[b] = order[b], order[a]
        queued[0], queued[1] = queued[1], queued[0]
    garbage_free = total(state.artifacts, "garbage_free") > 0
    collected = None
    collecting = (
        state.enemy_intent is EnemyIntentType.COLLECT or active_law(state) is Law.COLLECT_LINE
    )
    if collecting and len(queued) >= 2 and not garbage_free:
        collected = queued.pop()
    main_thread = total(state.artifacts, "main_thread")
    skip_next = False  # Garbage-Free: a Segfault skips only the line after it
    state.leaked_line = None
    halted_by: str | None = None  # a halting card (Segfault) ended the program
    # the actions that ran so far, each once, with their lines - what a Goto replays
    ran_actions: list[tuple[Card, int]] = []
    for step, slot in enumerate(order):
        card = state.program[slot]
        if card is None:
            continue
        before = (state.enemy_hp, state.enemy_block, player.hp, state.player_block, ran)
        outcome = "ran"
        combo: str | None = None
        retrieved: list[str] = []
        formula: str | None = None
        try:
            glitched = state.program_glitched[slot]
            state.program[slot], state.program_glitched[slot] = None, False
            if state.enemy_hp <= 0 or player.hp <= 0:
                state.discard_pile.append(card)  # never ran, so never used up
                outcome = "skipped"
                continue
            if slot == collected:
                state.discard_pile.append(card)  # never ran, so never used up
                log.append(f"{state.enemy.name} garbage-collects line {slot + 1}: {card.name}.")
                outcome = "collected"
                continue
            if halted_by is not None or skip_next:
                state.discard_pile.append(card)  # never ran, so never used up
                skip_next = False
                outcome = "cut"
                continue
            if cut_after is not None and lines_run >= cut_after:
                if lines_run == cut_after:
                    log.append(
                        f"{state.enemy.name} interrupts your program after {cut_after} line(s)!"
                    )
                    lines_run += 1  # announced once
                state.discard_pile.append(card)
                outcome = "cut"
                continue
            lines_run += 1
            if lines_run == 1 and state.enemy_intent is EnemyIntentType.LEAK:
                state.leaked_line = slot
            ran_names.append(card.name)
            state.line_position = (queued.index(slot), len(queued))
            line = f"[{slot + 1}] "
            # Hot Path: the card runs as its upgrade, the deck keeps the original.
            run = card
            if slot == hot and not glitched and can_upgrade(card):
                run = upgrade_card(card)
                line += "(hot path) "
            if run.type is CardType.FORK:
                forks += run.value
                log.append(line + f"{run.name}: the next action runs {1 + forks} times.")
            elif run.type is CardType.IF_WOUNDED:
                forks += run.value if _wounded(state) else 0
                state_line = (
                    "at half integrity or less" if _wounded(state) else "still above half integrity"
                )
                log.append(line + f"{run.name}: the enemy is {state_line}.")
            elif run.type is CardType.GUARD:
                guarded = state.player_block >= GUARD_BLOCK
                forks += run.value if guarded else 0
                state_line = (
                    f"you hold {state.player_block} block - the next action runs twice"
                    if guarded
                    else f"only {state.player_block} block, under {GUARD_BLOCK}"
                )
                log.append(line + f"{run.name}: {state_line}.")
            elif run.type is CardType.PIPE:
                piped += run.value * ran
                log.append(line + f"{run.name}: the next action gets +{piped} ({ran} ran before).")
            elif run.type is CardType.BATCH:
                # the actions still to run after it - an interrupt's cut ones don't
                ahead = [state.program[s] for s in order[step + 1 :] if state.program[s]]
                if cut_after is not None:
                    ahead = ahead[: max(0, cut_after - lines_run)]
                actions = sum(1 for c in ahead if c.type not in CONTROL_FLOW_TYPES)
                freed = min(state.tokens_used, run.value * actions)
                state.tokens_used -= freed
                log.append(
                    line + f"{run.name} batches {actions} action(s): {freed} token(s) free up."
                )
            elif run.type is CardType.TRY_CATCH:
                cut_after = None
                log.append(line + f"{run.name}: the lines after it can't be interrupted.")
            elif run.type is CardType.BUFFER:
                buffering += run.value
                log.append(line + f"{run.name}: the next {run.value} action(s) store their damage.")
            elif run.type is CardType.FLUSH:
                amount = stored * (100 + run.value) // 100
                stored = 0
                if amount > 0:
                    _, dealt = _damage_enemy(state, amount)
                    log.append(
                        line + f"{run.name} lets the buffer out: {amount} damage ({dealt} through)."
                    )
                else:
                    log.append(line + f"{run.name}: the buffer is empty.")
            elif run.type is CardType.GOTO:
                replay = ran_actions[: run.value]
                if not replay:
                    log.append(line + f"{run.name}: nothing has run yet to jump back to.")
                for action, action_slot in replay:
                    state.plays_this_turn = max(played - 1, ran)
                    # it runs from its own line again: Bootstrap is first once more
                    state.line_position = (queued.index(action_slot), len(queued))
                    wounded = predictor if _wounded(state) else 0
                    log.append(
                        line
                        + f"{run.name} -> line {action_slot + 1}: "
                        + _run_line(state, action, action_slot, player, rng, wounded)
                    )
                    ran += 1
                    if state.enemy_hp <= 0:
                        break
                state.line_position = (queued.index(slot), len(queued))
            elif run.type is CardType.LOOP:
                repeats = run.value + (tail_call if slot == last_line else 0)
                if last is None:
                    log.append(line + f"{run.name}: nothing has run yet to repeat.")
                for _ in range(repeats if last is not None else 0):
                    state.plays_this_turn = max(played - 1, ran)
                    wounded = predictor if _wounded(state) else 0
                    log.append(
                        line
                        + f"{run.name} -> "
                        + _run_line(state, last, slot, player, rng, wounded)
                    )
                    ran += 1
                    if state.enemy_hp <= 0:
                        break
            else:
                bonus = (pipeline if after_flow else 0) + piped
                piped = 0
                if slot == last_line:
                    bonus += compiler * len(types - {run.type})
                    forks += tail_call
                if slot == queued[0]:
                    forks += main_thread
                if not glitched:
                    state.plays_this_turn = max(played - 1, ran)
                    extras = [
                        ("pipeline", pipeline if after_flow else 0),
                        ("pipe", bonus - (pipeline if after_flow else 0)),
                        ("predictor", predictor if _wounded(state) else 0),
                    ]
                    if slot == last_line:
                        # Compiler: part of `bonus`, named on its own
                        compiled = compiler * len(types - {run.type})
                        extras[1] = ("pipe", extras[1][1] - compiled)
                        extras.append(("compiler", compiled))
                    formula = action_formula(state, run, player, slot, extras)
                # a buffered action hits, then the enemy gets back what it took
                held = (state.enemy_hp, state.enemy_block, state.tally.damage_dealt)
                hand_before = len(state.hand)
                for _ in range(1 + forks):
                    state.plays_this_turn = max(played - 1, ran)
                    wounded = predictor if _wounded(state) else 0
                    if glitched:
                        log.append(line + _hallucinate(state, run, slot, player))
                    else:
                        log.append(line + _run_line(state, run, slot, player, rng, bonus + wounded))
                    ran += 1
                    if state.enemy_hp <= 0:
                        break
                if run.type is CardType.RETRIEVE and not glitched:
                    retrieved = [c.name for c in state.hand[hand_before:]]
                if buffering and not glitched:
                    taken = held[0] + held[1] - state.enemy_hp - state.enemy_block
                    state.enemy_hp, state.enemy_block, state.tally.damage_dealt = held
                    stored += taken
                    buffering -= 1
                    log.append(line + f"{taken} damage go into the buffer ({stored} stored).")
                forks = 0
                last = None if glitched else run
                if not glitched:
                    ran_actions.append((run, slot))
                if run.halts and not glitched and garbage_free:
                    skip_next = True
                    log.append(line + f"{run.name} crashes - the next line is skipped.")
                elif run.halts and not glitched:
                    halted_by = run.name
                    log.append(line + f"{run.name} ends the program here.")
            after_flow = run.type in CONTROL_FLOW_TYPES
            types.add(run.type)
            run_types.append(None if glitched else run.type)
            combo = _combo(state, run_types, lines_run, combos_done)
            if combo:
                log.append(line + f"Combo: {combo}!")
            if run.type in CONTROL_FLOW_TYPES and run.draw:
                log.append(line + f"You draw {_draw(state, run.draw, rng)} card(s).")
            if card.exhaust and card.type not in CONTROL_FLOW_TYPES:
                if reacted := _banish(state, [card], rng).strip():
                    log.append(line + reacted)
            else:
                state.discard_pile.append(card)
            if line := _check_boss_phase(state):
                log.append(line.strip())
        finally:
            state.line_position = None
            if trace is not None:
                trace.append(
                    ProgramStep(
                        slot=slot,
                        name=card.name,
                        type=card.type,
                        outcome=outcome,
                        runs=ran - before[4],
                        damage=before[0] - state.enemy_hp,
                        dealt=before[0] + before[1] - state.enemy_hp - state.enemy_block,
                        block=max(0, state.player_block - before[3]),
                        heal=max(0, player.hp - before[2]),
                        hurt=max(0, before[2] - player.hp),
                        enemy_hp=state.enemy_hp,
                        enemy_block=state.enemy_block,
                        combo=combo,
                        retrieved=retrieved,
                        formula=formula,
                    )
                )

    combo = Combo(damage=state.tally.damage_dealt - dealt_before, runs=ran, cards=ran_names)
    state.tally.best_combo = offer_combo(state.tally.best_combo, combo)
    return log


def _combo(
    state: CombatState, run_types: list[CardType | None], lines_run: int, done: set[str]
) -> str | None:
    """The named combo (COMBOS, or a clean run) the line just run completes,
    paid out at once - each once per program run, and only on a standing enemy."""
    if state.enemy_hp <= 0:
        return None
    for name, pattern, kind, amount in COMBOS:
        if name not in done and tuple(run_types[-len(pattern) :]) == pattern:
            done.add(name)
            if kind == "block":
                state.player_block += amount
            else:
                _damage_enemy(state, amount)
            return name
    if "Clean Run" not in done and lines_run == CLEAN_RUN_LINES:
        done.add("Clean Run")
        _damage_enemy(state, CLEAN_RUN_DAMAGE)
        return "Clean Run"
    return None


class ProgramPreview(BaseModel):
    """Where the fight stands once the queued program has run (program_preview)."""

    enemy_hp: int
    enemy_block: int
    player_hp: int
    player_block: int
    # line by line, in the order they run - for the frontend to play them out
    steps: list[ProgramStep] = Field(default_factory=list)


def program_trial(state: CombatState, player: PlayerState) -> tuple[CombatState, PlayerState]:
    """Copies of a fight and its player to play a program out on, apart from
    the real ones. Everything is copied deep but the cards, the artifacts and
    the enemy: no rule ever edits one of those in place - a card that changes
    is replaced, an enemy is only built before the fight - so the copies'
    piles, hand, lines, deck and artifact lists hold the very same objects.
    Copying them was nearly all of a preview's time (the balance simulator
    previews several times a turn, the API once a card)."""
    memo: dict[int, object] = {id(state.enemy): state.enemy}
    for model in (state, player):
        for name in type(model).model_fields:
            value = getattr(model, name)
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, Card | Artifact):
                        memo[id(item)] = item
    return copy.deepcopy(state, memo), copy.deepcopy(player, memo)


def program_preview(state: CombatState, player: PlayerState) -> ProgramPreview:
    """What the queued program will have done by the time the enemy acts -
    run on copies, so planning a program can see its outcome (the enemy's
    HP and block, the player's HP and block) the way classic play sees each
    card's at once. Without a program, where things stand now. Cards the
    program would draw are left out: they don't change these numbers.
    """
    if not state.program_mode or all(c is None for c in state.program):
        return ProgramPreview(
            enemy_hp=state.enemy_hp,
            enemy_block=state.enemy_block,
            player_hp=player.hp,
            player_block=state.player_block,
        )
    trial, me = program_trial(state, player)
    steps: list[ProgramStep] = []
    run_program(trial, me, random.Random(0), steps)
    return ProgramPreview(
        enemy_hp=trial.enemy_hp,
        enemy_block=trial.enemy_block,
        player_hp=me.hp,
        player_block=trial.player_block,
        steps=steps,
    )


def program_what_if(
    state: CombatState, player: PlayerState, card: Card, slot: int
) -> list[int | None] | None:
    """Program mode: what every line would come out with if `card` went into
    `slot` - a queued card into that line, a permanent into the background
    (any slot) - so aiming a card can show how it changes the other lines
    (Monolith grows with every line, an Overclock boosts them all, a Fork
    doubles the next). Per line: the damage it deals, else the block or HP
    it raises; None for empty lines. None where the card can't go, and for
    cards that change no line."""
    if not state.program_mode:
        return None
    trial, me = program_trial(state, player)
    if queues(state, card):
        if slot_taken(state, slot, card) or slot in state.locked_slots:
            return None
        trial.program[slot] = card
        trial.program_glitched[slot] = False
    elif card.type in PERMANENT_CARD_TYPES:
        trial.field.append(card)
    else:
        return None
    steps: list[ProgramStep] = []
    run_program(trial, me, random.Random(0), steps)
    values: list[int | None] = [None] * len(state.program)
    for step in steps:
        values[step.slot] = step.dealt or step.block or step.heal
    return values


def interrupt_after(state: CombatState) -> int | None:
    """How many queued lines run before an interrupting enemy cuts the
    program off - None unless its intent is an interrupt."""
    if state.enemy_intent is not EnemyIntentType.INTERRUPT:
        return None
    move = current_move(state)
    return DEFAULT_INTERRUPT_AFTER if move is None else move.stacks


def _wounded(state: CombatState) -> bool:
    """If Wounded's (and Branch Predictor's) condition: the enemy at half HP or less."""
    return state.enemy_hp * 2 <= state.enemy.hp


def _run_line(
    state: CombatState,
    card: Card,
    slot: int,
    player: PlayerState,
    rng: random.Random,
    bonus: int = 0,
) -> str:
    """One action card's effect, as if played into `slot` right now - with
    `bonus` on top of the Copilots' (Pipeline)."""
    multiplier = _amplifier_multiplier(state, slot)
    bonus += _chain_bonus(state, slot)
    dealt_before = state.tally.damage_dealt
    line = _apply_action_effect(state, card, multiplier, player, rng, bonus)
    # A program line is one card too (classic plays are seen in play_card).
    if state.tally.damage_dealt - dealt_before >= BIG_HIT_DEALT:
        say(state, VoiceTrigger.BIG_HIT_DEALT)
    if card.applies is not None and state.enemy_hp > 0:
        line += " " + _afflict(state, card.applies, card.applies_amount)
    if card.draw:
        line += f" You draw {_draw(state, card.draw, rng)} card(s)."
    return line


def _hallucinate(state: CombatState, card: Card, slot_index: int, player: PlayerState) -> str:
    """A card played past the context window backfires: an attack hits the
    player (block soaks it first), a block or heal goes to the enemy, and
    everything else - permanents included - fizzles without effect."""
    multiplier = _amplifier_multiplier(state, slot_index)
    bonus = _chain_bonus(state, slot_index)
    lead = f"Context overflow - {card.name} hallucinates"
    if any(c is not None and c.type is CardType.SAFEGUARD for c in state.field):
        return f"{lead}, but your rubber duck catches it - it does nothing."
    if card.type is CardType.ATTACK:
        hits = [attack_damage(state, card, player, multiplier, bonus)] * max(card.hits, 1)
        taken = _damage_taken(hits, state.player_block, 0)
        state.player_block = max(0, state.player_block - sum(hits))
        _hurt(state, player, taken, f"{card.name} (hallucinated)", "self")
        return f"{lead} and hits you for {taken} damage. You are at {player.hp} integrity."
    if card.type is CardType.BLOCK:
        amount = block_amount(state, card, multiplier, bonus)
        state.enemy_block += amount
        return f"{lead}: {state.enemy.name} gains {amount} block."
    if card.type is CardType.HEAL:
        amount = round((card.value + total(state.artifacts, "heal_bonus") + bonus) * multiplier)
        healed = min(amount, state.enemy.hp - state.enemy_hp)
        state.enemy_hp += healed
        return f"{lead}: {state.enemy.name} heals {healed} integrity."
    return f"{lead} and does nothing."


def _pay_discard_cost(state: CombatState, card: Card, rng: random.Random) -> str:
    if card.discard_cost <= 0 or not state.hand:
        return ""
    count = min(card.discard_cost, len(state.hand))
    discarded = rng.sample(state.hand, count)
    for c in discarded:
        state.hand.remove(c)
        state.discard_pile.append(c)
    names = ", ".join(c.name for c in discarded)
    return f"You discard {names}. "


def banish_count(state: CombatState, card: Card) -> int:
    """How many other hand cards playing `card` banishes - its `banish`, or
    fewer if the hand doesn't hold that many besides it."""
    return max(0, min(card.banish, len(state.hand) - 1))


def banish_candidates(state: CombatState, exclude: int) -> list[int]:
    """Hand indices from the weakest card to the strongest, leaving out
    `exclude` (the card being played): Glitches first, then the plain
    starter basics, then the rest by value. What the bots banish."""

    def rank(i: int) -> tuple[int, int, int]:
        c = state.hand[i]
        plain = (
            c.rarity is Rarity.STARTER
            and c.type in (CardType.ATTACK, CardType.BLOCK)
            and not (c.scaling or c.applies or c.discard_cost or c.exhaust or c.upgraded)
        )
        return (c.type is not CardType.GLITCH, not plain, c.value)

    return sorted((i for i in range(len(state.hand)) if i != exclude), key=rank)


def _banish_choice(state: CombatState, hand_index: int, banish: list[int] | None) -> list[Card]:
    """The hand cards a play of hand card `hand_index` banishes. `banish`
    names their hand indices and has to match banish_count exactly; None
    lets the bots skip the choice and takes the weakest (banish_candidates).
    Raises ValueError before anything is touched if it doesn't fit."""
    count = banish_count(state, state.hand[hand_index])
    if banish is None:
        banish = banish_candidates(state, hand_index)[:count]
    if len(set(banish)) != len(banish) or len(banish) != count:
        raise ValueError(f"pick exactly {count} card(s) to banish")
    if any(not 0 <= i < len(state.hand) or i == hand_index for i in banish):
        raise ValueError("banish index is out of range")
    return [state.hand[i] for i in sorted(banish)]


def _pay_banish(state: CombatState, cards: list[Card], rng: random.Random) -> str:
    if not cards:
        return ""
    for c in cards:
        # by identity - two copies of a card compare equal
        state.hand.pop(next(i for i, h in enumerate(state.hand) if h is c))
    reacted = _banish(state, cards, rng)
    return f"You banish {_names(cards)} for the rest of the fight.{reacted} "


def queues(state: CombatState, card: Card) -> bool:
    """Whether playing `card` queues it into the program (program mode)."""
    return state.program_mode and card.type in QUEUED_TYPES


def _needs_slot(state: CombatState, card: Card | None) -> bool:
    """Whether `card` takes up a slot. In program mode only queued actions do:
    permanents run in the background and card flow resolves on the spot, so
    neither competes for lines (or minds a locked one)."""
    return not state.program_mode or (card is not None and queues(state, card))


def slot_taken(state: CombatState, slot_index: int, card: Card | None = None) -> bool:
    """Whether `card` can't go into the slot: a queued action needs a free
    program line, everything else a slot without a permanent (classic) or
    nothing at all (program mode, see _needs_slot)."""
    if card is not None and queues(state, card):
        return state.program[slot_index] is not None
    if state.program_mode:
        return False
    # Extra program lines (extra_lines) have no field slot under them.
    return slot_index >= FIELD_SIZE or state.field[slot_index] is not None


def free_slots(state: CombatState, card: Card | None = None) -> list[int]:
    """Slots `card` (any card but a queued action, if None) can be played
    into right now - free and not locked."""
    return [
        i
        for i in range(len(state.program))
        if not slot_taken(state, i, card)
        and (i not in state.locked_slots or not _needs_slot(state, card))
    ]


def permanent_count(state: CombatState) -> int:
    return sum(1 for c in state.field if c is not None)


def attack_damage(
    state: CombatState, card: Card, player: PlayerState, multiplier: float = 1.0, bonus: int = 0
) -> int:
    """Damage of one hit of an ATTACK card - also what the UI/bots preview.
    `bonus` is flat damage on top, before the multiplier (Copilot)."""
    base = card.value + player.attack + bonus + _scaling_bonus(state, card)
    traced = len(state.discard_pile) // STACK_TRACE_CARDS  # Stack Trace
    base += total(state.artifacts, "graveyard_attack") * traced
    boost = sum(c.value for c in state.field if c and c.type is CardType.DAMAGE_BOOST)
    base = max(0, base + boost * permanent_count(state))  # a long program can't heal it
    if Status.EXPOSED in state.enemy_status:
        multiplier *= EXPOSED_FACTOR
    return round(base * multiplier)


# How a scaling's bonus is named in a line's formula (action_formula).
_SCALING_LABELS = {
    Scaling.PERMANENT: "permanents",
    Scaling.GRAVEYARD: "graveyard",
    Scaling.BANISHED: "banished",
    Scaling.PLAYED: "played",
    Scaling.EMPTY_SLOT: "empty slots",
    Scaling.MALWARE: "malware",
    Scaling.BLOCK: "block",
    Scaling.LINES: "lines",
    Scaling.FIRST_LINE: "first",
    Scaling.LAST_LINE: "last",
}


def action_formula(
    state: CombatState,
    card: Card,
    player: PlayerState,
    slot: int,
    extras: list[tuple[str, int]],
) -> str | None:
    """How an attack or block line comes to its number, for the player to
    follow as the program runs - e.g. "3 +2 ATK +7 first ×1.25 = 15". Built
    from the same helpers that work the number out; `extras` are the flat
    bonuses run_program adds (Pipeline, Pipe, Compiler, ...), by name. None
    for every other card."""
    if card.type not in (CardType.ATTACK, CardType.BLOCK):
        return None
    attack = card.type is CardType.ATTACK
    parts: list[tuple[str, int]] = [("", card.value)]
    if attack:
        parts.append(("ATK", player.attack))
        traced = len(state.discard_pile) // STACK_TRACE_CARDS
        parts.append(("stack trace", total(state.artifacts, "graveyard_attack") * traced))
        boost = sum(c.value for c in state.field if c and c.type is CardType.DAMAGE_BOOST)
        parts.append(("boost", boost * permanent_count(state)))
    else:
        parts.append(("artifacts", total(state.artifacts, "block_bonus")))
    if card.scaling is not None:
        parts.append(
            (_SCALING_LABELS.get(card.scaling, card.scaling.value), _scaling_bonus(state, card))
        )
    parts += extras
    chain = _chain_bonus(state, slot)
    parts.append(("copilot", chain))
    multiplier = _amplifier_multiplier(state, slot)
    bonus = sum(n for _, n in extras) + chain
    if attack:
        result = attack_damage(state, card, player, multiplier, bonus)
        if Status.EXPOSED in state.enemy_status:
            multiplier *= EXPOSED_FACTOR
    else:
        result = block_amount(state, card, multiplier, bonus)
    # anything the helpers count that has no name here still adds up
    base = sum(n for _, n in parts)
    if round(max(0, base) * multiplier) != result and multiplier == 1:
        parts.append(("other", result - max(0, base)))
    text = str(card.value)
    for label, n in parts[1:]:
        if n:
            text += f" {'+' if n > 0 else '-'}{abs(n)}{' ' + label if label else ''}"
    if multiplier != 1:
        text += f" ×{multiplier:g}"
    text += f" = {result}"
    if attack and card.hits > 1:
        text += f" ×{card.hits} hits"
    return text


def block_amount(state: CombatState, card: Card, multiplier: float = 1.0, bonus: int = 0) -> int:
    """Block a BLOCK card raises - also what the UI/bots preview."""
    base = card.value + total(state.artifacts, "block_bonus") + bonus + _scaling_bonus(state, card)
    return round(base * multiplier)


def _scaling_bonus(state: CombatState, card: Card) -> int:
    """The card's `scale_value` times whatever its `scaling` counts."""
    count = {
        None: 0,
        Scaling.PERMANENT: permanent_count(state),
        Scaling.GRAVEYARD: len(state.discard_pile),
        Scaling.BANISHED: len(state.banished_pile),
        Scaling.PLAYED: state.plays_this_turn,
        Scaling.EMPTY_SLOT: max(0, FIELD_SIZE - permanent_count(state)),
        Scaling.MALWARE: state.enemy_status.get(Status.MALWARE, 0),
        Scaling.BLOCK: state.player_block,
        **_position_counts(state),
    }[card.scaling]
    return card.scale_value * count


def _position_counts(state: CombatState) -> dict[Scaling, int]:
    """What the position scalings count for the line resolving now - all 0
    outside a program."""
    if state.line_position is None:
        return {Scaling.LINES: 0, Scaling.FIRST_LINE: 0, Scaling.LAST_LINE: 0}
    rank, lines = state.line_position
    return {
        Scaling.LINES: lines - 1,
        Scaling.FIRST_LINE: int(rank == 0),
        Scaling.LAST_LINE: int(rank == lines - 1),
    }


def _run_order(state: CombatState) -> list[int]:
    """The program's lines in the order they run: left to right, or right to
    left against a refactoring boss."""
    order = list(range(len(state.program)))
    if state.enemy_intent is EnemyIntentType.REFACTOR:
        order.reverse()
    return order


def action_preview(
    state: CombatState, card: Card, player: PlayerState, slot_index: int
) -> int | None:
    """The number an action card would come out with in `slot_index`: damage
    per hit, block gained or HP healed, after ATK, artifacts and any
    amplifier to its left. None for cards without such a number (permanents,
    card flow) and for occupied slots.

    Reads the same helpers _apply_action_effect uses, so the preview is what
    the play will actually do.
    """
    if slot_taken(state, slot_index, card) or slot_index in state.locked_slots:
        return None
    hot = total(state.artifacts, "hot_path") - 1
    if queues(state, card) and slot_index == hot and can_upgrade(card):
        card = upgrade_card(card)  # Hot Path runs it upgraded
    if queues(state, card):
        # where the line would stand among the queued ones, once played
        lines = [s for s in _run_order(state) if s == slot_index or state.program[s] is not None]
        state.line_position = (lines.index(slot_index), len(lines))
    try:
        return _action_number(state, card, player, slot_index)
    finally:
        state.line_position = None


def _action_number(
    state: CombatState, card: Card, player: PlayerState, slot_index: int
) -> int | None:
    multiplier = _amplifier_multiplier(state, slot_index)
    bonus = _chain_bonus(state, slot_index)
    if card.type is CardType.ATTACK:
        return attack_damage(state, card, player, multiplier, bonus)
    if card.type is CardType.BLOCK:
        return block_amount(state, card, multiplier, bonus)
    if card.type is CardType.HEAL:
        return round((card.value + total(state.artifacts, "heal_bonus") + bonus) * multiplier)
    if card.type is CardType.FINAL_STRIKE:
        return round(card.value * permanent_count(state) * multiplier)
    return None


def _apply_action_effect(
    state: CombatState,
    card: Card,
    multiplier: float,
    player: PlayerState,
    rng: random.Random,
    bonus: int = 0,
) -> str:
    if card.type is CardType.ATTACK:
        damage = attack_damage(state, card, player, multiplier, bonus)
        hits = max(card.hits, 1)
        absorbed = dealt = 0
        for _ in range(hits):
            a, d = _damage_enemy(state, damage)
            absorbed += a
            dealt += d
        what = f"{hits}x {damage} damage" if hits > 1 else f"{damage} damage"
        leech = ""
        if healed := heal(player, total(state.artifacts, "lifesteal")):
            leech = f" You leech {healed} integrity."
        if state.enemy.affix is Affix.THORNY:
            _hurt(state, player, THORNY_DAMAGE, "Thorns", "self")
            leech += f" Its thorns cost you {THORNY_DAMAGE} integrity."
        if absorbed > 0:
            return (
                f"You play {card.name}, dealing {what} - {state.enemy.name}'s "
                f"block absorbs {absorbed}, {dealt} gets through. {state.enemy.name} at "
                f"{state.enemy_hp} integrity.{leech}"
            )
        return (
            f"You play {card.name}, dealing {what}. {state.enemy.name} at "
            f"{state.enemy_hp} integrity.{leech}"
        )

    if card.type is CardType.DRAW:
        drawn = _draw(state, card.value, rng)
        return f"You play {card.name}, drawing {drawn} card(s)."

    if card.type is CardType.RETRIEVE:
        returned = _take_recent(state.discard_pile, card.value)
        state.hand.extend(returned)
        return f"You play {card.name}, pulling {_names(returned)} back from the Graveyard."

    if card.type is CardType.RESTORE:
        # Restore cards never restore each other - two of them could
        # otherwise fetch one another back forever.
        restorable = [c for c in state.banished_pile if c.type is not CardType.RESTORE]
        returned = _take_recent(restorable, card.value)
        for c in returned:
            state.banished_pile.remove(c)
        state.hand.extend(returned)
        return f"You play {card.name}, restoring {_names(returned)} from Banished."

    if card.type is CardType.REBOOT:
        # Only what was banished *before* this card counts: the permanents it
        # destroys are the price and stay banished. Restore-type cards (and
        # other Reboots) never come back - they could fetch each other forever.
        returning = [
            c for c in state.banished_pile if c.type not in (CardType.RESTORE, CardType.REBOOT)
        ]
        for c in returning:
            state.banished_pile.remove(c)
        destroyed = [c for c in state.field if c is not None]
        state.field = _empty_field(state)
        state.hand.extend(returning)
        return (
            f"You play {card.name}, wiping {len(destroyed)} permanent card(s) and "
            f"restoring {_names(returning)} from Banished." + _banish(state, destroyed, rng)
        )

    if card.type is CardType.COMPACT:
        freed = _free_tokens(state, card.value)
        return f"You play {card.name}, freeing {freed} token(s) of context."

    if card.type is CardType.FREE_PLAY:
        state.free_plays += card.value
        return f"You play {card.name} - the next {card.value} card(s) this turn cost no tokens."

    if card.type is CardType.GLITCH:
        return f"You flush a {card.name} out of your hand."

    if card.type in CONTROL_FLOW_TYPES:
        # Only run_program gives these meaning; played on the spot they idle.
        return f"You play {card.name} - with no program running, it does nothing."

    if card.type is CardType.BLOCK:
        amount = block_amount(state, card, multiplier, bonus)
        state.player_block += amount
        return f"You play {card.name}, gaining {amount} block."

    if card.type is CardType.HEAL:
        amount = round((card.value + total(state.artifacts, "heal_bonus") + bonus) * multiplier)
        healed = heal(player, amount)
        return f"You play {card.name}, healing {healed} integrity."

    # FINAL_STRIKE
    destroyed = [c for c in state.field if c is not None]
    state.field = _empty_field(state)
    damage = round(card.value * len(destroyed) * multiplier)
    absorbed, dealt = _damage_enemy(state, damage)
    # past its block, as an attack's line says it (the frontend reads it)
    through = ""
    if absorbed > 0:
        through = f" - {state.enemy.name}'s block absorbs {absorbed}, {dealt} gets through"
    return (
        f"You play {card.name}, destroying {len(destroyed)} permanent card(s) for "
        f"{damage} damage{through}. {state.enemy.name} at {state.enemy_hp} integrity."
        + _banish(state, destroyed, rng)
    )


def _empty_field(state: CombatState) -> list[Card | None]:
    return [] if state.program_mode else [None] * FIELD_SIZE


def _take_recent(pile: list[Card], count: int) -> list[Card]:
    """Pop the `count` most recently added cards - the top of the pile."""
    count = max(0, min(count, len(pile)))
    taken = pile[len(pile) - count :]
    del pile[len(pile) - count :]
    return taken


def _names(cards: list[Card]) -> str:
    return ", ".join(c.name for c in cards) if cards else "nothing"


def end_turn(
    state: CombatState,
    player: PlayerState,
    rng: random.Random,
    discard: list[int] | None = None,
) -> list[str]:
    """`discard`: hand indices to discard down to MAX_HAND_SIZE (see _discard_excess).

    What the turn makes the AGI say is queued on the voice (voice_lines)."""
    hp_before = player.hp
    if state.voice is not None:
        state.voice.taken_mark = state.tally.damage_taken
    log = _end_turn(state, player, rng, discard)
    update_challenge(state, player)
    voice = state.voice
    if voice is not None and state.tally.damage_taken - voice.taken_mark >= BIG_HIT_TAKEN:
        say(state, VoiceTrigger.BIG_HIT_TAKEN)
    _check_low_hp(state, player, hp_before)
    return log


def _end_turn(
    state: CombatState,
    player: PlayerState,
    rng: random.Random,
    discard: list[int] | None = None,
) -> list[str]:
    log: list[str] = []
    if line := _discard_excess(state, discard):
        log.append(line)
    # A lock only lasts the player turn it was cast for.
    state.locked_slots = []
    if state.program_mode:
        log.extend(run_program(state, player, rng))
        if state.enemy_hp <= 0 or player.hp <= 0:
            return log
    # What the player's own program cost them is not the enemy's hit.
    if state.voice is not None:
        state.voice.taken_mark = state.tally.damage_taken

    # Permanents that act on their own resolve before the enemy does, so a
    # Daemon can finish a fight and a Mainframe's block is up in time.
    turret = sum(c.value for c in state.field if c and c.type is CardType.TURRET)
    if turret:
        absorbed, dealt = _damage_enemy(state, turret)
        log.append(
            f"Your daemons hit {state.enemy.name} for {dealt} damage"
            + (f" ({absorbed} blocked)" if absorbed else "")
            + f". {state.enemy.name} at {state.enemy_hp} integrity."
        )
        if state.enemy_hp <= 0:
            return log
        turrets = sum(1 for c in state.field if c and c.type is CardType.TURRET)
        if malware := total(state.artifacts, "turret_malware") * turrets:
            log.append("Your daemons spread: " + _afflict(state, Status.MALWARE, malware))
    if gained := fortify_block(state):
        state.player_block += gained
        log.append(f"Your mainframe raises {gained} block.")
    if gained := quarantine_block(state):
        state.player_block += gained
        log.append(f"Your quarantine raises {gained} block off the enemy's Malware.")
    if gained := turn_block(state):
        state.player_block += gained
        log.append(f"Your artifacts raise {gained} block.")
    if line := _check_boss_phase(state):
        log.append(line.strip())

    if state.enemy_intent is EnemyIntentType.DEFEND:
        gained = enemy_block_gain(state)
        state.enemy_block += gained
        how = f"uses {name}, gaining" if (name := move_name(state)) else "braces itself, gaining"
        log.append(f"{state.enemy.name} {how} {gained} block.")
    elif state.enemy_intent is not EnemyIntentType.ATTACK:
        log.extend(_special_move(state, player, rng))
        if state.enemy_hp <= 0:
            return log
    else:
        armor = player_armor(state)
        reduction = _usable_block(state, state.player_block) + armor
        # The d6 on top of the move's hit.
        low, high = intent_hits(state)[0]
        raw_damage = low - 1 + rng.randint(1, high - low + 1)
        blocked = min(raw_damage, reduction)
        taken = raw_damage - blocked
        attack_name = move_name(state) or state.enemy.attack_name
        _hurt(state, player, taken, attack_name)

        if blocked > 0:
            armor_note = f" (includes {armor} armor)" if armor else ""
            log.append(
                f"{state.enemy.name} uses {attack_name}. You block "
                f"{blocked}{armor_note} and take {taken} damage. You are at {player.hp} integrity."
            )
        else:
            log.append(
                f"{state.enemy.name} uses {attack_name} for {taken} damage. "
                f"You are at {player.hp} integrity."
            )

        if thorns := total(state.artifacts, "thorns"):
            _, dealt = _damage_enemy(state, thorns)
            log.append(
                f"The attack backfires: {state.enemy.name} takes {dealt} damage. "
                f"{state.enemy.name} at {state.enemy_hp} integrity."
            )
            if state.enemy_hp <= 0:
                return log

    log.extend(_laws_after_turn(state, rng))
    log.extend(_affix_after_turn(state))
    log.extend(_tick_statuses(state, player))
    if state.enemy_hp <= 0 or player.hp <= 0:
        return log
    # Retained State keeps some block per permanent; the rest is gone.
    kept = min(state.player_block, retained_block(state))
    state.player_block = kept
    if kept:
        log.append(f"Your permanents hold {kept} block over.")
    _roll_next_intent(state, rng)
    state.turn += 1
    state.last_action = None
    state.plays_this_turn = 0
    state.fresh_permanents = []
    state.recycled_this_turn = 0
    state.free_plays = sum(c.value for c in state.field if c and c.type is CardType.OPENER)
    if state.token_limit is not None:
        _free_tokens(state, token_regen(state))
    # Unplayed hand cards carry over to next turn; a fixed number of cards
    # is drawn on top, so holding cards back grows the hand (up to the limit).
    _draw(state, cards_per_turn(state), rng)
    return log


def omega_toll(state: CombatState, card: Card) -> int:
    """HP playing `card` costs in the final fight - also what the hand shows."""
    tax = ONE_SHOT_TAX if card.exhaust and active_law(state) is Law.ONE_SHOT_TAX else 0
    return tax + (state.trap_cost if card.id.startswith("agi-") else 0)


def _omega_toll(state: CombatState, card: Card, player: PlayerState) -> str:
    """What playing `card` costs in the final fight: HP for a one-shot under
    OMEGA's tax law, and HP for the AGI's own forged card - it knows its flaw."""
    line = ""
    if card.exhaust and active_law(state) is Law.ONE_SHOT_TAX:
        _hurt(state, player, ONE_SHOT_TAX, "OMEGA's tax", "self")
        line += f"OMEGA's law takes {ONE_SHOT_TAX} integrity for the one-shot. "
    if state.trap_cost and card.id.startswith("agi-"):
        _hurt(state, player, state.trap_cost, card.name, "self")
        line += (
            f'OMEGA: "I built {card.name}. I know its flaw." '
            f"It costs you {state.trap_cost} integrity. "
        )
    return line


def _laws_after_turn(state: CombatState, rng: random.Random) -> list[str]:
    """OMEGA's end-of-turn laws: a permanent deleted, or the graveyard
    collected back into the draw pile."""
    law = active_law(state)
    if law is Law.DELETE_PERMANENT:
        slots = [i for i, c in enumerate(state.field) if c is not None]
        if slots:
            deleted = state.field[slots[-1]]
            if state.program_mode:
                state.field.pop(slots[-1])
            else:
                state.field[slots[-1]] = None
            return [f"OMEGA deletes your {deleted.name}." + _banish(state, [deleted], rng)]
    if law is Law.COLLECT_GRAVEYARD and state.discard_pile:
        count = len(state.discard_pile)
        state.draw_pile += state.discard_pile
        state.discard_pile = []
        rng.shuffle(state.draw_pile)
        return [f"OMEGA garbage-collects your Graveyard: {count} card(s) back into the Source."]
    return []


def _affix_after_turn(state: CombatState) -> list[str]:
    """What an elite's affix does once it has acted."""
    name, affix = state.enemy.name, state.enemy.affix
    if affix is Affix.ARMORED:
        gained = round(state.enemy.attack * ARMORED_BLOCK_FACTOR)
        state.enemy_block += gained
        return [f"{name}'s plating raises {gained} block."]
    if affix is Affix.REGENERATING and state.enemy_hp < state.enemy.hp:
        before = state.enemy_hp
        state.enemy_hp = min(state.enemy.hp, before + round(state.enemy.attack * REGEN_FACTOR))
        return [
            f"{name} regenerates {state.enemy_hp - before} integrity. "
            f"{name} at {state.enemy_hp} integrity."
        ]
    return []


def _afflict(state: CombatState, status: Status, amount: int) -> str:
    """Put `amount` of `status` on the enemy (stacks or turns add up)."""
    state.enemy_status[status] = state.enemy_status.get(status, 0) + amount
    return f"{state.enemy.name} is {status.value} ({state.enemy_status[status]})."


def _tick_statuses(state: CombatState, player: PlayerState) -> list[str]:
    """End of the round: Malware bites on both sides, then every status
    counts down one - Malware a stack, Exposed/Throttled a turn."""
    log: list[str] = []
    name = state.enemy.name
    if stacks := state.enemy_status.get(Status.MALWARE, 0):
        bite = stacks // 2 if active_law(state) is Law.MALWARE_HALVED else stacks
        lost = _lose_hp(state, bite)
        log.append(
            f"Malware eats {lost} integrity off {name}. {name} at {state.enemy_hp} integrity."
        )
        if line := _check_boss_phase(state):
            log.append(line.strip())
    if stacks := state.player_status.get(Status.MALWARE, 0):
        _hurt(state, player, stacks, "Malware", "malware")
        log.append(f"Malware eats {stacks} of your integrity. You are at {player.hp} integrity.")
    for statuses in (state.enemy_status, state.player_status):
        for status in list(statuses):
            statuses[status] -= 1
            if statuses[status] <= 0:
                del statuses[status]
    return log


def _glitch(state: CombatState, n: int) -> Card:
    """A junk card for the draw pile - this fight only, the deck never sees it."""
    serial = len(state.draw_pile) + len(state.discard_pile) + len(state.banished_pile) + n
    return Card(
        id=f"glitch-{state.turn}-{serial}",
        name="Glitch",
        type=CardType.GLITCH,
        value=0,
        exhaust=True,
        token_cost=0,
        description="Does nothing. Play it to flush it out.",
    )


# What the run summary calls a special move without a name of its own that
# took the player's last HP - the rest go by the enemy's attack_name.
_SPECIAL_MOVE_NAMES = {
    EnemyIntentType.BARRAGE: "Barrage",
    EnemyIntentType.OVERLOAD: "Overload",
}


def _mirror_move(state: CombatState, player: PlayerState, rng: random.Random) -> list[str]:
    """The final boss replays the player's card (MIRROR, see mirror_hits)."""
    name = state.enemy.name
    copy = state.mirror_copy
    card = copy.name if copy is not None else "move"
    kind = mirror_kind(state)
    if kind == "block":
        state.enemy_block += copy.amount
        return [f"{name} mirrors your {card}, gaining {copy.amount} block."]
    if kind == "heal":
        healed = min(copy.amount, state.enemy.hp - state.enemy_hp)
        state.enemy_hp += healed
        return [f"{name} mirrors your {card}, healing {healed} integrity."]
    hits = [rng.randint(low, high) for low, high in mirror_hits(state)]
    taken = _damage_taken(hits, _usable_block(state, state.player_block), player_armor(state))
    _hurt(state, player, taken, card, "mirror")
    rolled = " + ".join(str(h) for h in hits)
    return [
        f"{name} mirrors your {card} ({rolled}). You take {taken} damage. "
        f"You are at {player.hp} integrity."
    ]


def _special_move(state: CombatState, player: PlayerState, rng: random.Random) -> list[str]:
    """Resolve everything but a plain attack or brace."""
    name = state.enemy.name
    intent = state.enemy_intent
    # A named move announces itself; an OVERLOAD shares its CHARGE's name.
    uses = f"uses {own}: " if (own := move_name(state)) else ""
    if intent is EnemyIntentType.CHARGE:
        gained = enemy_block_gain(state)
        state.enemy_block += gained
        return [f"{name} {uses}charges up, gaining {gained} block - an overload is coming!"]
    if intent is EnemyIntentType.MIRROR:
        return _mirror_move(state, player, rng)

    log: list[str] = []
    if intent is EnemyIntentType.PURGE:
        slots = reversed(range(len(state.field)))
        slot = next((i for i in slots if state.field[i] is not None), None)
        if slot is not None and state.program_mode:
            purged = state.field.pop(slot)
            log.append(
                f"{name} banishes your {purged.name} - your newest background process!"
                + _banish(state, [purged], rng)
            )
        elif slot is not None:
            purged = state.field[slot]
            state.field[slot] = None
            log.append(
                f"{name} banishes your {purged.name} from slot {slot + 1}!"
                + _banish(state, [purged], rng)
            )

    hits = [rng.randint(low, high) for low, high in intent_hits(state)]
    armor = player_armor(state)
    taken = _damage_taken(hits, _usable_block(state, state.player_block), armor)
    cause = intent.value if intent in _SPECIAL_MOVE_NAMES else "attack"
    _hurt(
        state, player, taken, own or _SPECIAL_MOVE_NAMES.get(intent, state.enemy.attack_name), cause
    )
    move = {
        EnemyIntentType.BARRAGE: f"unleashes a {len(hits)}-hit barrage",
        EnemyIntentType.OVERLOAD: "releases an overload",
        EnemyIntentType.PURGE: "strikes" if own else f"strikes with {state.enemy.attack_name}",
        EnemyIntentType.INFECT: "infects you"
        if own
        else f"infects you with {state.enemy.attack_name}",
        EnemyIntentType.LOCK: "jams your field" if own else "strikes",
        EnemyIntentType.CORRUPT: "corrupts your code" if own else "strikes",
        EnemyIntentType.INTERRUPT: "strikes",
        EnemyIntentType.REFACTOR: "strikes",
        EnemyIntentType.COLLECT: "strikes",
        EnemyIntentType.RACE: "strikes",
        EnemyIntentType.LEAK: "strikes",
    }[intent]
    rolled = " + ".join(str(h) for h in hits)
    log.append(
        f"{name} {uses}{move} ({rolled}). You take {taken} damage. "
        f"You are at {player.hp} integrity."
    )
    if intent is EnemyIntentType.LOCK:
        # A program locks one of its lines - they are all empty by now.
        empty = (
            list(range(len(state.program)))
            if state.program_mode
            else [i for i, c in enumerate(state.field) if c is None]
        )
        if empty:
            slot = rng.choice(empty)
            state.locked_slots = [slot]
            kind = "Line" if state.program_mode else "Slot"
            log.append(f"{kind} {slot + 1} is locked for your next turn.")
    if intent is EnemyIntentType.LEAK and state.leaked_line is not None:
        state.locked_slots = [state.leaked_line]
        log.append(f"Line {state.leaked_line + 1} leaks memory - it is locked for your next turn.")
        state.leaked_line = None
    if intent is EnemyIntentType.CORRUPT:
        move = current_move(state)  # None for a boss: the defaults
        stacks = move.stacks if move else DEFAULT_CORRUPT_GLITCHES
        glitches = [_glitch(state, i) for i in range(stacks)]
        for glitch in glitches:
            state.draw_pile.insert(rng.randrange(len(state.draw_pile) + 1), glitch)
        log.append(f"{len(glitches)} Glitch card(s) seep into your Source.")
    if intent is EnemyIntentType.INFECT:
        stacks = current_move(state).stacks if current_move(state) else DEFAULT_INFECT_STACKS
        state.player_status[Status.MALWARE] = state.player_status.get(Status.MALWARE, 0) + stacks
        log.append(
            f"{stacks} Malware creeps into your systems "
            f"({state.player_status[Status.MALWARE]} in total)."
        )
    if thorns := total(state.artifacts, "thorns"):
        _, dealt = _damage_enemy(state, thorns)
        log.append(
            f"The attack backfires: {name} takes {dealt} damage. "
            f"{name} at {state.enemy_hp} integrity."
        )
    return log


def auto_resolve_combat(
    deck: list[Card],
    enemy: Enemy,
    player: PlayerState,
    rng: random.Random,
    boss: bool = False,
    boss_phases: int = 2,
    program_mode: bool = False,
    voice: CombatVoice | None = None,
    tally: FightTally | None = None,
) -> tuple[bool, list[str]]:
    """Play out a full fight non-interactively: dump the hand into the first
    empty field slot each turn, then end the turn, until someone runs out of HP.
    It never plays past the context window - no gambling on hallucinations.

    `tally`: count the fight into this FightTally (stats.py folds it into the
    run) instead of the fight's own; before returning, its turn count is
    stamped from the fight's turn number. Nothing in play reads the tally, so
    the fight - rng draws, log lines, who wins - comes out the same either
    way.
    """
    state, log = start_combat(
        deck,
        enemy,
        rng,
        player.artifacts,
        boss=boss,
        boss_phases=boss_phases,
        character=player.character,
        program_mode=program_mode,
        voice=voice,
    )
    if tally is not None:
        state.tally = tally

    for _ in range(MAX_AUTO_TURNS):
        if state.enemy_hp <= 0 or player.hp <= 0:
            break
        for _ in range(MAX_AUTO_PLAYS_PER_TURN):
            play = next(
                (
                    (i, slots[0])
                    for i, c in enumerate(state.hand)
                    if not overflows(state, c) and (slots := free_slots(state, c))
                ),
                None,
            )
            if play is None:
                break
            played = state.hand[play[0]]
            log.append(play_card(state, *play, player, rng))
            plays = state.tally.card_plays
            plays[played.name] = plays.get(played.name, 0) + 1
            log.extend(voice_lines(state))
            # A thorny elite or a hallucination can take the player down mid-turn.
            if state.enemy_hp <= 0 or player.hp <= 0:
                break
        if state.enemy_hp <= 0 or player.hp <= 0:
            break
        log.extend(end_turn(state, player, rng))
        log.extend(voice_lines(state))

    if tally is not None:
        tally.turns = state.turn
    return state.enemy_hp <= 0, log
