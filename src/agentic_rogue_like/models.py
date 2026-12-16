"""Core state models for a run.

These are the contracts everything else builds on: the deterministic game
loop (Phase 1) reads and writes them directly, and later the encounter agent
(Phase 2) fills them in via constrained tool calls instead of free text -
so the shape defined here is also the schema the LLM is allowed to produce.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator, model_validator


class NodeType(StrEnum):
    COMBAT = "combat"
    ELITE = "elite"
    EVENT = "event"
    SHOP = "shop"
    REST = "rest"
    BOSS = "boss"


class RunStatus(StrEnum):
    ONGOING = "ongoing"
    VICTORY = "victory"
    DEFEAT = "defeat"


class Artifact(BaseModel):
    """A passive bonus for the rest of the run - see artifacts.py.

    Every field is a bonus that defaults to "off", so an artifact only lists
    what it changes. attack and max_hp are applied to the player once, when
    the artifact is picked up; everything else is read by the engine and
    combat.py at their hook points.
    """

    id: str
    name: str
    description: str
    attack: int = 0
    max_hp: int = 0
    extra_draw: int = 0  # cards drawn at the end of the turn ...
    extra_draw_every: int = 1  # ... on every Nth turn only
    opening_hand: int = 0
    max_hand: int = 0
    start_block: int = 0
    opening_damage: int = 0  # dealt to the enemy when the fight starts
    enemy_hp_percent: int = 0  # enemies start the fight with this % more HP
    enemy_attack: int = 0  # added to every enemy attack
    armor: int = 0  # subtracted from every enemy attack
    thorns: int = 0  # damage back to the enemy whenever it attacks
    turn_block: int = 0  # block gained at the end of the turn ...
    turn_block_every: int = 1  # ... on every Nth turn only
    block_bonus: int = 0  # added to block cards
    heal_bonus: int = 0  # added to heal cards
    lifesteal: int = 0  # healed per attack card played
    heal_after_combat: int = 0
    rest_heal: int = 0
    # Only for a character with a context window (the Vibe-Coder):
    token_window: int = 0  # tokens the window holds
    token_regen: int = 0  # used tokens freed at the end of every turn
    opening_free_plays: int = 0  # the first N cards of every fight cost no tokens
    hallucination_percent: int = 0  # cards past the window hallucinate this % more often
    # Only in program mode (combat.run_program):
    hot_path: int = 0  # the card in this line (1-based) runs as its upgraded version
    extra_lines: int = 0  # program lines beyond the field's slots
    wounded_bonus: int = 0  # flat bonus for actions run once the enemy is at half HP
    tail_call: int = 0  # extra runs of the program's last line ...
    tail_call_every: int = 1  # ... on every Nth turn only
    pipeline: int = 0  # flat bonus for the action right after control flow
    compiler_bonus: int = 0  # the last line's action +this per card type that ran before it
    main_thread: int = 0  # extra runs of the action in the first line to run
    # a halting card (Segfault) only skips the line after it, and the enemy's
    # garbage collector finds nothing to collect
    garbage_free: int = 0
    # Bridges between two play styles (see style.py):
    graveyard_attack: int = 0  # attacks +this per STACK_TRACE_CARDS cards in the graveyard
    banish_malware: int = 0  # Malware on the enemy for every card that gets banished
    turret_malware: int = 0  # Malware on the enemy per turret, every time it fires
    retain_block: int = 0  # block kept at the end of a round, per permanent on the field


class CardType(StrEnum):
    # Action cards: resolve once, then go to the discard pile - see combat.py.
    ATTACK = "attack"
    BLOCK = "block"
    HEAL = "heal"
    FINAL_STRIKE = "final_strike"
    DRAW = "draw"  # draw `value` cards
    RETRIEVE = "retrieve"  # graveyard -> hand, the `value` most recent cards
    RESTORE = "restore"  # banished pile -> hand, the `value` most recent cards
    # destroy every permanent on the field, then the cards that were already
    # banished go back to the hand
    REBOOT = "reboot"
    # Permanent cards: occupy a field slot for the rest of the fight instead
    # of being discarded, passively affecting play based on their position.
    AMPLIFIER = "amplifier"
    ARMOR = "armor"
    DRAW_BONUS = "draw_bonus"
    DAMAGE_BOOST = "damage_boost"  # attacks +value per permanent on the field
    TURRET = "turret"  # deals `value` damage at the end of every turn
    FORTIFY = "fortify"  # +value block per permanent at the end of every turn
    # The Vibe-Coder's cards (see characters.py) - COMPACT and TOKEN_REGEN
    # only do something for a character with a context window.
    COMPACT = "compact"  # action: frees `value` used tokens
    FREE_PLAY = "free_play"  # action: the next `value` cards this turn cost no tokens
    CHAIN = "chain"  # actions to its right +value per card already played this turn
    TOKEN_REGEN = "token_regen"  # frees `value` used tokens at the end of every turn
    SAFEGUARD = "safeguard"  # hallucinating cards fizzle instead of backfiring
    OPENER = "opener"  # the first `value` cards of every turn cost no tokens
    # Bridges between play styles (style.py):
    QUARANTINE = "quarantine"  # end of turn: +value block per 2 Malware on the enemy
    RECYCLE = "recycle"  # draw `value` card(s) whenever a card is banished (capped per turn)
    # Junk an enemy's corrupt move shuffles in: does nothing, gone once played.
    GLITCH = "glitch"
    # Control flow - program mode only (combat.run_program): they steer the
    # action cards around them instead of doing anything themselves.
    FORK = "fork"  # the next action to its right runs twice
    LOOP = "loop"  # runs the last action to its left once more
    IF_WOUNDED = "if_wounded"  # the next action runs twice if the enemy is at half HP by then
    # the Vibe-Coder's control flow
    PIPE = "pipe"  # the next action +value per action already run
    BATCH = "batch"  # frees `value` used tokens per action still to run after it
    # registers and exceptions (combat.run_program)
    TRY_CATCH = "try_catch"  # the lines after it can't be interrupted
    BUFFER = "buffer"  # the next `value` actions store their damage instead of dealing it
    FLUSH = "flush"  # deals the stored damage, +value percent
    # the next action runs `value` more time(s) if the player has GUARD_BLOCK block
    GUARD = "guard"
    # jumps back to the first line once: the first `value` actions that ran
    # before it run again, each from its own line
    GOTO = "goto"


# Control flow (program mode, combat.run_program): steers the actions around
# it instead of doing anything itself.
CONTROL_FLOW_TYPES = frozenset(
    {
        CardType.FORK,
        CardType.LOOP,
        CardType.IF_WOUNDED,
        CardType.PIPE,
        CardType.BATCH,
        CardType.TRY_CATCH,
        CardType.BUFFER,
        CardType.FLUSH,
        CardType.GUARD,
        CardType.GOTO,
    }
)

PERMANENT_CARD_TYPES = frozenset(
    {
        CardType.AMPLIFIER,
        CardType.ARMOR,
        CardType.DRAW_BONUS,
        CardType.DAMAGE_BOOST,
        CardType.TURRET,
        CardType.FORTIFY,
        CardType.CHAIN,
        CardType.TOKEN_REGEN,
        CardType.SAFEGUARD,
        CardType.OPENER,
        CardType.QUARANTINE,
        CardType.RECYCLE,
    }
)


class Status(StrEnum):
    """A lasting effect on one side of a fight, counted down by combat.py.

    The enemy can carry all three (from the player's cards); the player only
    Malware so far (from an enemy's infect move).
    """

    MALWARE = "malware"  # loses `stacks` HP at the end of each turn, then one stack fades
    EXPOSED = "exposed"  # attack cards deal 50% more to it, for that many enemy turns
    THROTTLED = "throttled"  # deals 25% less, for that many of its turns


class Scaling(StrEnum):
    """What an attack or block card's `scale_value` bonus is counted per."""

    PERMANENT = "permanent"  # permanent cards on the field
    GRAVEYARD = "graveyard"  # cards in the discard pile
    BANISHED = "banished"  # cards in the banished pile
    PLAYED = "played"  # cards already played this turn
    EMPTY_SLOT = "empty_slot"  # empty field slots
    MALWARE = "malware"  # Malware stacks on the enemy
    BLOCK = "block"  # the block the player has right now
    # Program mode only, by where its line stands in the program as it runs
    # (combat.run_program) - 0 outside a program:
    LINES = "lines"  # the other queued lines (negative scale_value: fewer is better)
    FIRST_LINE = "first_line"  # 1 if its line is the first to run
    LAST_LINE = "last_line"  # 1 if its line is the last to run


class Rarity(StrEnum):
    STARTER = "starter"
    COMMON = "common"
    UNCOMMON = "uncommon"
    RARE = "rare"


class Card(BaseModel):
    id: str
    name: str
    type: CardType
    value: int
    description: str
    rarity: Rarity = Rarity.STARTER
    # Optional mechanics on top of the type's base effect - all default to
    # "off", so a plain Card(...) still behaves exactly like before.
    exhaust: bool = False  # one-shot: banished after use instead of discarded
    discard_cost: int = 0  # discard this many random other hand cards first
    banish: int = 0  # banish this many other hand cards first - the player picks which
    hits: int = 1  # attacks only: the damage is dealt this many times
    draw: int = 0  # draw this many cards after the effect
    scaling: Scaling | None = None  # attacks and blocks only: +scale_value per ...
    scale_value: int = 0
    # Action cards: a status put on the enemy when played (combat._afflict).
    applies: Status | None = None
    applies_amount: int = 0
    # Improved once at a rest site (cards.upgrade_card) - never twice.
    upgraded: bool = False
    # Tokens it takes from the context window - only characters with one
    # (the Vibe-Coder, see characters.py) pay it, everyone else ignores it.
    token_cost: int = 1
    # Program mode: the program ends right after this card's line has run -
    # the lines after it don't run this turn (combat.run_program).
    halts: bool = False
    # Damage dealt to the enemy when this card gets banished - destroyed,
    # banished, taken back from the field, or used up (combat._banish).
    banish_damage: int = 0


class Character(StrEnum):
    """Who the run is played as - see characters.py for what each one changes."""

    CHRONOS = "chronos"
    VIBE_CODER = "vibe_coder"


class ConsumableKind(StrEnum):
    """What a script does when it is run - see consumables.py.

    Every one is a fixed effect with a fixed number (consumables.py's pool),
    never generated and never upgraded."""

    HEAL = "heal"
    BLOCK = "block"
    DRAW = "draw"
    DAMAGE = "damage"
    PURGE = "purge"


class Consumable(BaseModel):
    """A script in the player's bag: one use, then it is gone (consumables.py)."""

    kind: ConsumableKind
    name: str
    description: str


# How many scripts the bag holds at once. A fourth offer is not taken, it is
# lost - add_consumable (consumables.py) is the one place that decides it.
MAX_CONSUMABLES = 3


class PlayerState(BaseModel):
    character: Character = Character.CHRONOS
    hp: int
    max_hp: int
    attack: int = 5
    gold: int = 0
    artifacts: list[Artifact] = Field(default_factory=list)
    deck: list[Card] = Field(default_factory=list)
    # The scripts carried into a fight (consumables.py), at most MAX_CONSUMABLES.
    consumables: list[Consumable] = Field(default_factory=list)

    @property
    def is_alive(self) -> bool:
        return self.hp > 0


class ShopCard(BaseModel):
    card: Card
    price: int
    sold: bool = False


class ShopArtifact(BaseModel):
    artifact: Artifact
    price: int
    sold: bool = False


class ShopScript(BaseModel):
    """A script on the black market's shelf: one copy, sold once (shop.py)."""

    consumable: Consumable
    price: int
    sold: bool = False


class Shop(BaseModel):
    """What a SHOP room has for sale - see shop.py."""

    cards: list[ShopCard] = Field(default_factory=list)
    artifacts: list[ShopArtifact] = Field(default_factory=list)
    # Scripts (consumables.py) - the black market stocks SHOP_SCRIPTS of them.
    scripts: list[ShopScript] = Field(default_factory=list)
    # Removing one card from the deck, once per shop.
    removal_price: int = 0
    removal_used: bool = False


class MoveKind(StrEnum):
    """What an enemy can do on its turn - the building blocks of a move set.

    Values match combat.EnemyIntentType, which telegraphs the rolled move
    (plus OVERLOAD, which is never rolled but always follows a CHARGE).
    """

    ATTACK = "attack"  # one hit
    DEFEND = "defend"  # raises block
    BARRAGE = "barrage"  # several smaller hits, armor counts against each
    CHARGE = "charge"  # raises a little block; the next turn is a crushing overload
    PURGE = "purge"  # destroys the rightmost permanent card, then hits
    INFECT = "infect"  # a light hit that leaves Malware on the player
    LOCK = "lock"  # a light hit that locks one of the player's empty field slots for a turn
    CORRUPT = "corrupt"  # a light hit that shuffles Glitch cards into the player's draw pile
    # Program mode only: a light hit, and the player's program is cut off
    # after `stacks` lines when it runs this turn (combat.run_program).
    INTERRUPT = "interrupt"
    # Program mode, bosses only (combat._roll_boss_intent): a light hit, and
    # the player's program runs right to left this turn.
    REFACTOR = "refactor"
    # Program mode only, each with a light hit (combat.run_program):
    COLLECT = "collect"  # garbage collector: the last line to run is thrown away unrun
    RACE = "race"  # race condition: the first two lines to run swap places
    LEAK = "leak"  # memory leak: the first line to run stays locked next turn


# Moves only the game hands out - enemies get them in program runs
# (enemies.with_interrupt, the boss move set); move sets from the pool or
# the agent never have them.
PROGRAM_ONLY_MOVES = frozenset(
    {MoveKind.INTERRUPT, MoveKind.REFACTOR, MoveKind.COLLECT, MoveKind.RACE, MoveKind.LEAK}
)


# Default power (percent of the enemy's attack stat) per move kind - the
# numbers the boss move set has always used. For CHARGE it is the power of
# the overload that follows.
DEFAULT_MOVE_POWER: dict[MoveKind, int] = {
    MoveKind.ATTACK: 100,
    MoveKind.DEFEND: 100,
    MoveKind.BARRAGE: 25,
    MoveKind.CHARGE: 140,
    MoveKind.PURGE: 50,
    MoveKind.INFECT: 50,
    MoveKind.LOCK: 50,
    MoveKind.CORRUPT: 50,
    MoveKind.INTERRUPT: 50,
    MoveKind.REFACTOR: 100,
    MoveKind.COLLECT: 50,
    MoveKind.RACE: 50,
    MoveKind.LEAK: 50,
}
DEFAULT_BARRAGE_HITS = 3
DEFAULT_INFECT_STACKS = 3
DEFAULT_CORRUPT_GLITCHES = 2
DEFAULT_INTERRUPT_AFTER = 2


class EnemyMove(BaseModel):
    """One entry in an enemy's move set.

    Strength is relative on purpose: `power` is a percentage of the enemy's
    attack stat, so enemies.escalate() and a boss's phase strength - which
    both only touch the attack stat - scale every move along with it.
    """

    kind: MoveKind
    # Relative chance to be rolled among the moves available that turn.
    weight: int = Field(default=1, ge=1, le=10)
    # Shown in the combat log and the intent marker; None falls back to the
    # enemy's attack_name for hitting moves.
    name: str | None = Field(default=None, max_length=40)
    power: int | None = Field(default=None, ge=10, le=300)
    # BARRAGE only.
    hits: int | None = Field(default=None, ge=2, le=4)
    # INFECT: Malware stacks it leaves on the player. CORRUPT: Glitch cards
    # it shuffles in. INTERRUPT: program lines that still run before it cuts in.
    stacks: int | None = Field(default=None, ge=1, le=6)

    @model_validator(mode="after")
    def _fill_defaults(self) -> EnemyMove:
        if self.hits is not None and self.kind is not MoveKind.BARRAGE:
            raise ValueError("only a barrage has hits")
        if self.stacks is not None and self.kind not in (
            MoveKind.INFECT,
            MoveKind.CORRUPT,
            MoveKind.INTERRUPT,
        ):
            raise ValueError("only infect, corrupt and interrupt moves have stacks")
        if self.kind is MoveKind.INFECT and self.stacks is None:
            self.stacks = DEFAULT_INFECT_STACKS
        if self.kind is MoveKind.CORRUPT and self.stacks is None:
            self.stacks = DEFAULT_CORRUPT_GLITCHES
        if self.kind is MoveKind.INTERRUPT and self.stacks is None:
            self.stacks = DEFAULT_INTERRUPT_AFTER
        if self.power is None:
            self.power = DEFAULT_MOVE_POWER[self.kind]
        if self.kind is MoveKind.BARRAGE and self.hits is None:
            self.hits = DEFAULT_BARRAGE_HITS
        return self


def default_moves() -> list[EnemyMove]:
    """The move set every enemy had before move sets existed: brace 30% of
    the time, attack otherwise. DEFEND comes first so the weighted roll
    draws the same random number the old `random() < 0.3` check did, which
    keeps seeded runs reproducible across the change."""
    return [EnemyMove(kind=MoveKind.DEFEND, weight=3), EnemyMove(kind=MoveKind.ATTACK, weight=7)]


# Moves that can be rolled on any turn - a move set needs one of them, since
# PURGE needs a permanent to destroy and a CHARGE is never rolled right
# after its own overload.
_ALWAYS_AVAILABLE = frozenset({MoveKind.ATTACK, MoveKind.BARRAGE})


class Affix(StrEnum):
    """An elite's extra trait (combat.py applies it, threat.py prices it)."""

    ARMORED = "armored"  # raises block after every one of its turns
    REGENERATING = "regenerating"  # heals after every one of its turns
    ENRAGED = "enraged"  # hits harder once below half HP
    THORNY = "thorny"  # every attack card played against it hurts the player


class BodyShape(StrEnum):
    """How an enemy is built - what the arena draws it as (with its Feature)."""

    BLOB = "blob"
    SWARM = "swarm"
    BRUTE = "brute"
    MACHINE = "machine"
    GHOST = "ghost"
    SERPENT = "serpent"


class Feature(StrEnum):
    """The one thing that stands out on an enemy's body."""

    HORNS = "horns"
    CIRCUITS = "circuits"
    TENTACLES = "tentacles"
    FINS = "fins"
    STRIPES = "stripes"


class Enemy(BaseModel):
    id: str
    name: str
    hp: int
    attack: int
    attack_name: str
    description: str = ""
    # Bosses ignore this and fight with their own phased move set (see
    # combat._roll_boss_intent).
    moves: list[EnemyMove] = Field(default_factory=default_moves, min_length=1, max_length=4)
    # Elites only, rolled per room - see enemies.with_affix.
    affix: Affix | None = None
    # Set when the AGI picked it to answer the player's style (style.py) -
    # opens the fight's log.
    taunt: str = ""
    # Bosses only: a line for each phase from the second on, said as it
    # enters it (combat._check_boss_phase).
    phase_taunts: list[str] = Field(default_factory=list)
    # What it looks like: the static pool sets both, the encounter agent
    # picks them with its move set. None where nobody said (the plain
    # schema bosses and the fine-tuned Ollama model generate).
    body_shape: BodyShape | None = None
    feature: Feature | None = None
    # Last run's killer, back as act 1's first elite (nemesis.py).
    nemesis: bool = False

    @field_validator("moves")
    @classmethod
    def _always_has_a_move(cls, moves: list[EnemyMove]) -> list[EnemyMove]:
        if not any(m.kind in _ALWAYS_AVAILABLE for m in moves):
            raise ValueError("a move set needs an attack or a barrage")
        return moves


# How long the parts of a nemesis may be - like a custom setting, they come
# from the player's browser and end up in the log and on screen.
MAX_NEMESIS_NAME_LENGTH = 40
MAX_NEMESIS_DESCRIPTION_LENGTH = 200


class NemesisSpec(BaseModel):
    """The enemy that killed the player last run, sent back by the client to
    return as the first elite of act 1 (nemesis.py). Only what the enemy *is*
    - its strength is set fresh from the elite budget."""

    name: str = Field(min_length=1, max_length=MAX_NEMESIS_NAME_LENGTH)
    description: str = Field(default="", max_length=MAX_NEMESIS_DESCRIPTION_LENGTH)
    attack_name: str = Field(min_length=1, max_length=MAX_NEMESIS_NAME_LENGTH)
    moves: list[EnemyMove] = Field(min_length=1, max_length=4)
    body_shape: BodyShape | None = None
    feature: Feature | None = None

    @field_validator("name", "description", "attack_name", mode="before")
    @classmethod
    def _trimmed(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("moves")
    @classmethod
    def _a_playable_move_set(cls, moves: list[EnemyMove]) -> list[EnemyMove]:
        if kinds := {m.kind for m in moves} & PROGRAM_ONLY_MOVES:
            raise ValueError(
                f"{', '.join(sorted(k.value for k in kinds))} is added by the game, "
                "not part of a move set"
            )
        if not any(m.kind in _ALWAYS_AVAILABLE for m in moves):
            raise ValueError("a move set needs an attack or a barrage")
        return moves


class MapNode(BaseModel):
    id: str
    floor: int
    type: NodeType
    connections: list[str] = Field(default_factory=list)
    visited: bool = False


# Offered to the player at run start and folded into the encounter agent's
# prompt (see agent/encounter_agent.py) so generated enemies match a theme
# instead of always reading as generic dungeon fantasy.
SETTING_PRESETS: tuple[str, ...] = (
    "dungeon",
    "cyberpunk",
    "alien planet",
    "pirate seas",
    "haunted carnival",
)
DEFAULT_SETTING = SETTING_PRESETS[0]
# Players can also type their own setting instead of picking a preset - capped
# so a stray essay doesn't blow up the encounter agent's prompt.
MAX_CUSTOM_SETTING_LENGTH = 40


class RestSite(BaseModel):
    """An open rest site: heal, upgrade a card, or remove a card - one of them."""

    heal_amount: int


class StarterKit(BaseModel):
    """One of the kits offered at the start of a run (starts.py): two cards
    of one strategy that replace basic cards."""

    id: str
    name: str
    blurb: str
    cards: list[Card]
    # The kit a first run suggests (starts.BEGINNER_KIT).
    recommended: bool = False


class DealKind(StrEnum):
    STRIP = "strip"  # remove basic cards
    MUTATE = "mutate"  # basic cards turn into common ones
    FORBIDDEN = "forbidden"  # a rare card for max HP
    TROJAN = "trojan"  # an artifact, and a Glitch in the deck
    HOTFIX = "hotfix"  # upgrade basic cards
    BRIBE = "bribe"  # credits, and a Glitch in the deck
    FORGED = "forged"  # mid-run: a card compiled for the player's style, for a price (forge.py)


class AgiDeal(BaseModel):
    """The AGI's opening offer (starts.py), worked out down to the card when
    it is rolled, so the description says exactly what taking it does."""

    kind: DealKind
    name: str
    description: str
    add: list[Card] = Field(default_factory=list)
    remove: list[str] = Field(default_factory=list)  # deck card ids
    upgrade: list[str] = Field(default_factory=list)  # deck card ids
    artifact: Artifact | None = None
    max_hp: int = 0
    gold: int = 0
    # A forged deal's own opening lines - empty for the opening offer, whose
    # window has its own.
    greeting: str = ""
    pitch: str = ""


class Combo(BaseModel):
    """The best stretch of a run's damage (stats.offer_combo): one program run
    in program mode, one turn's cards otherwise."""

    damage: int
    runs: int  # actions run (program) or cards played (classic)
    cards: list[str]


class KillingBlow(BaseModel):
    enemy: str
    move: str
    # what the end screen needs to draw the enemy as it looked in the fight
    enemy_max_hp: int = 0
    enemy_attack: int = 0
    final_boss: bool = False
    # The kind of blow it was (combat.KILL_CAUSES) and the damage it did -
    # the end screen picks its tip by them.
    cause: str = "attack"
    hit: int = 0
    # The killer as the client sends it back with its next run, to return as
    # its nemesis (nemesis.py) - None for the final boss and for an enemy that
    # makes no fightable elite.
    nemesis: NemesisSpec | None = None


class DefeatedEnemy(BaseModel):
    """An enemy the run beat - which tier it was fought at (see stats.tier_for)
    and in which act."""

    name: str
    # One of stats.TIERS: "early", "mid", "elite" or "boss".
    tier: str
    act: int
    # The run's last boss (enemies.FINAL_BOSS_ID), which draws hand-made -
    # an act's boss before it is a "boss" tier like it, but drawn as usual.
    final_boss: bool = False


class RunStats(BaseModel):
    """What the run summary shows once the run is over - kept as the run goes
    (see stats.py). Every field defaults, so a run started before stats
    existed still loads; it just reads zero for what it missed."""

    # Unix timestamps: the run's start, and the fight that ended it.
    started_at: float | None = None
    ended_at: float | None = None
    fights_won: int = 0
    elites_defeated: int = 0
    bosses_defeated: int = 0
    # One entry per won fight - only wins land here, a lost fight names its
    # enemy in killed_by instead.
    defeated: list[DefeatedEnemy] = Field(default_factory=list)
    turns: int = 0
    damage_dealt: int = 0
    damage_taken: int = 0
    biggest_hit: int = 0
    best_combo: Combo | None = None
    cards_played: int = 0
    # Plays per card name, and the card played most (the MVP) - Glitches
    # count as plays but are never the MVP.
    play_counts: dict[str, int] = Field(default_factory=dict)
    mvp_card: Card | None = None
    cards_added: int = 0
    cards_removed: int = 0
    cards_upgraded: int = 0
    credits_earned: int = 0
    credits_spent: int = 0
    killed_by: KillingBlow | None = None
    # The ledger stats.note_changes compares the run against: the deck's
    # card ids (and whether each is upgraded) and the credits, as last seen.
    seen_deck: dict[str, bool] = Field(default_factory=dict)
    seen_gold: int = 0


class RunState(BaseModel):
    seed: int
    # What the run was asked to be worth: enemies.MIN_DIFFICULTY (the story
    # level, -1) <= difficulty <= enemies.MAX_DIFFICULTY, clamped on the way
    # in (enemies.clamp_difficulty). It sets the enemies' share of their HP
    # and attack (enemies.difficulty_percent, applied in enemies.escalate)
    # and, from step 3 on, the between-act recovery drops to 25%
    # (engine.act_heal_percent).
    difficulty: int = 0
    # Which map of the run the player is on - beating an act's boss opens
    # the next one (see engine.advance_act), beating the last one wins.
    # Program mode (combat.run_program): action cards are queued on the field
    # and run left to right when the turn ends, instead of on the spot.
    program_mode: bool = False
    act: int = 1
    floor: int = 0
    status: RunStatus = RunStatus.ONGOING
    player: PlayerState
    nodes: dict[str, MapNode] = Field(default_factory=dict)
    current_node_id: str | None = None
    # The room the last jump left from - until the room jumped into is
    # entered, the player may still switch to any other room reachable from
    # there (engine.switch_choices).
    previous_node_id: str | None = None
    history: list[str] = Field(default_factory=list)
    setting: str = DEFAULT_SETTING
    # Cards offered after a won fight, waiting for the player to pick one
    # (or skip) - the run can't move on to the next room until then.
    card_reward: list[Card] | None = None
    # Map steps taken so far.
    steps: int = 0
    # Artifacts on offer - at the start, and after a won elite or act boss
    # fight (engine._finish_combat): one has to be picked before the run
    # moves on.
    artifact_offer: list[Artifact] | None = None
    # The shop the player is browsing - open from entering a SHOP room until
    # they leave it; the run can't move on while it is open.
    shop: Shop | None = None
    # Cards removed at black markets so far - each removal costs more.
    cards_removed: int = 0
    # The rest site the player is at, until they pick what to do there (see
    # engine.open_rest); the run can't move on while it is open.
    rest: RestSite | None = None
    # The start of the run: a starter kit to pick,
    # then the AGI's opening deal to take or turn down (starts.py).
    kit_offer: list[StarterKit] | None = None
    agi_deals: list[AgiDeal] | None = None
    # The player's first run (the client says so): the kit offer suggests
    # starts.BEGINNER_KIT and the AGI makes no opening deal (engine.choose_kit).
    first_run: bool = False
    # Whether the AGI has offered its forged card yet (forge.py) - once per
    # run, as the first boss's reward.
    forge_offered: bool = False
    # What the AGI says on fixed triggers (agent/voice.py): trigger -> lines.
    # new_run fills in the fallback lines, prefetch.py swaps in the generated
    # ones once they are back. Empty only for runs saved before it existed.
    voice: dict[str, list[str]] = Field(default_factory=dict)
    # The AGI's verdict on the player once the run is over (agent/verdict.py)
    # - None until it is generated, and for runs saved before it existed.
    verdict: str | None = None
    # For the summary at the end of the run (stats.py) - never read by play.
    stats: RunStats = Field(default_factory=RunStats)
    # The enemy that killed the player last run (nemesis.py): it returns as
    # the first elite of act 1, once - `nemesis_met` is set when it does.
    nemesis: NemesisSpec | None = None
    nemesis_met: bool = False
