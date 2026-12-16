"""The terminal-playable core loop.

Ties map generation, combat and events together into a single playable run.
Node content (which enemy, which event, which card, which flavor text) comes
from the agent modules, each degrading to the static pools when the agent
can't deliver - the loop's structure is the same either way.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import TYPE_CHECKING

from .agent.card_agent import card_for_style
from .agent.encounter_agent import enemy_for_node
from .agent.event_agent import event_for_room
from .agent.narrator import narrate
from .agent.voice import VoiceTrigger, fallback_voice, pick_line
from .artifacts import gain_artifact, heal, roll_artifact_offer, total
from .cards import can_upgrade, reward_card, roll_card_reward, upgrade_card
from .characters import CHARACTERS, artifact_pool, reward_pool
from .combat import (
    CHALLENGE_TEXT,
    Challenge,
    CombatState,
    CombatVoice,
    FightTally,
    auto_resolve_combat,
    settle_challenge,
    update_challenge,
    voice_lines,
)
from .combat import end_turn as _end_combat_turn
from .combat import play_card as _play_combat_card
from .combat import start_combat as _start_combat
from .consumables import add_consumable, roll_drop
from .enemies import clamp_difficulty, escalate, with_affix, with_program_move
from .events import EventOption, GameEvent, apply_option
from .forge import forged_deal
from .map_gen import NUM_FLOORS, generate_map
from .models import (
    DEFAULT_SETTING,
    Artifact,
    Card,
    Character,
    Enemy,
    MapNode,
    NemesisSpec,
    NodeType,
    PlayerState,
    RestSite,
    RunState,
    RunStatus,
)
from .nemesis import nemesis_enemy, valid_nemesis
from .omega import adapt_omega, omega_taunts
from .shop import MIN_DECK_SIZE, leave_shop, roll_shop
from .starts import apply_deal, apply_kit, roll_deals, roll_kits
from .stats import begin, close_turn, fold_tally, record_fight, record_play, stamp_end
from .style import PlayStyle, answers, key_cards, play_style, style_counts, taunt

if TYPE_CHECKING:
    from .agent.act_pack import ActPack

ChooseEventOption = Callable[[GameEvent], EventOption]
# Index into the offered cards, or None to skip the reward.
ChooseCardReward = Callable[[list[Card]], int | None]
# Index into the offered artifacts - picking one is not optional.
ChooseArtifact = Callable[[list[Artifact]], int]
# Called while a shop is open, to buy from it (shop.buy_card/buy_artifact);
# the shop closes when it returns.
BrowseShop = Callable[[RunState], None]
# What to do at a rest site: ("heal", None), or ("upgrade" | "remove", deck index).
RestAction = tuple[str, int | None]
ChooseRest = Callable[[RunState], RestAction]
# (setting, situation) -> flavor text or None. Defaults to a live narrate()
# call; the web API passes one that reads background-prefetched text instead.
Narrator = Callable[[str, str], str | None]

# Tuned with `balance-sim` together with enemies.escalate() for a run win
# rate below 50% - see the README's Balancing section.
# Dr. Chronos's - every character's own stats live in characters.py.
PLAYER_HP = CHARACTERS[Character.CHRONOS].hp
PLAYER_ATTACK = CHARACTERS[Character.CHRONOS].attack
REST_HEAL = 15

# Beating an act's boss opens the next act's map (advance_act); beating the
# last act's boss wins the run. Between acts the player recovers this share
# of their max HP, on top of the boss's gold and card reward.
NUM_ACTS = 2
ACT_HEAL_PERCENT = 40
# From HARD_HEAL_MIN_DIFFICULTY (enemies.MAX_DIFFICULTY is the ceiling) the
# between-acts heal is the smaller HARD_ACT_HEAL_PERCENT instead: a harder run
# may not be played by resting between acts. See act_heal_percent().
HARD_ACT_HEAL_PERCENT = 25
HARD_HEAL_MIN_DIFFICULTY = 3


def act_heal_percent(difficulty: int) -> int:
    """Share of max HP recovered when an act is beaten (advance_act).

    `difficulty` below HARD_HEAL_MIN_DIFFICULTY (i.e. difficulty <= 2) heals
    ACT_HEAL_PERCENT, difficulty >= HARD_HEAL_MIN_DIFFICULTY only
    HARD_ACT_HEAL_PERCENT. Out-of-range values are clamped first
    (enemies.clamp_difficulty), so 9 behaves like 5.
    """
    return (
        HARD_ACT_HEAL_PERCENT
        if clamp_difficulty(difficulty) >= HARD_HEAL_MIN_DIFFICULTY
        else ACT_HEAL_PERCENT
    )


def is_final_boss(run: RunState, node: MapNode) -> bool:
    """Whether `node` holds the run's final boss: the last act's boss, always
    the AGI itself (enemies.ENEMY_POOL["final"])."""
    return node.type is NodeType.BOSS and run.act >= NUM_ACTS


def boss_phases(act: int) -> int:
    """Act 1's boss has two phases, every later act's boss a third one."""
    return 2 if act <= 1 else 3


REST_SITUATION = "a weary adventurer resting and tending their wounds"
SHOP_SITUATION = "a traveling merchant offering strange wares for sale"


def new_run(
    seed: int,
    setting: str = DEFAULT_SETTING,
    character: Character = Character.CHRONOS,
    program_mode: bool = False,
    difficulty: int = 0,
    nemesis: NemesisSpec | None = None,
    first_run: bool = False,
) -> RunState:
    """`program_mode`: the field runs as a program (combat.run_program) for
    the whole run, and rewards offer control flow cards.

    `nemesis`: the enemy that killed the player last run - it returns as the
    first elite of act 1 (nemesis.py). Dropped if it makes no fightable elite.

    `difficulty`: stored clamped to enemies.MIN_DIFFICULTY <= difficulty <=
    enemies.MAX_DIFFICULTY (enemies.clamp_difficulty) - out-of-range values
    are clamped, not rejected. It sets the enemies' strength in
    enemies.escalate and shrinks the between-acts heal (act_heal_percent);
    the run's own budgets and rng are untouched.

    `first_run`: the player's first run - the kit offer suggests
    starts.BEGINNER_KIT, and the AGI makes no opening deal (choose_kit)."""
    hero = CHARACTERS[character]
    player = PlayerState(
        character=character,
        hp=hero.hp,
        max_hp=hero.hp,
        attack=hero.attack,
        gold=0,
        deck=hero.deck(program_mode),
    )
    nodes = generate_map(seed)
    run = RunState(
        seed=seed,
        player=player,
        nodes=nodes,
        current_node_id="0-0",
        setting=setting,
        program_mode=program_mode,
        difficulty=clamp_difficulty(difficulty),
        voice=fallback_voice(),
        nemesis=valid_nemesis(nemesis),
        first_run=first_run,
    )
    # No artifact at the start - the first one comes from an elite. The
    # starter kits (starts.py) get their own rng, so offering them doesn't
    # shift the run rng's sequence (enemies, events, rewards); the AGI's deal
    # follows once a kit is in the deck (choose_kit).
    run.kit_offer = roll_kits(random.Random(f"{seed}-kits"), reward_pool(run), first_run)
    begin(run)
    return run


def choose_kit(run: RunState, index: int) -> None:
    """Swap kit `index` into the starter deck, then roll the AGI's deals -
    except on a first run, which has enough to learn without them.

    Raises ValueError if no kit is offered, the artifact comes first, or the
    index is out of range.
    """
    offer = run.kit_offer
    if offer is None:
        raise ValueError("no starter kit offered")
    if run.artifact_offer is not None:
        raise ValueError("choose an artifact first")
    if not 0 <= index < len(offer):
        raise ValueError(f"kit index {index} is out of range")
    kit = offer[index]
    removed = apply_kit(run.player, kit, run.program_mode)
    run.history.append(
        f"You pack the {kit.name} kit: {' and '.join(c.name for c in kit.cards)} "
        f"replace {', '.join(c.name for c in removed)}."
    )
    run.kit_offer = None
    if not run.first_run:
        run.agi_deals = roll_deals(random.Random(f"{run.seed}-deals"), run.player, reward_pool(run))


def choose_deal(run: RunState, index: int | None) -> None:
    """Take the AGI's deal `index`, or turn them all down (None).

    Raises ValueError if no deal is pending or the index is out of range.
    """
    deals = run.agi_deals
    if deals is None:
        raise ValueError("no deal pending")
    if index is None:
        run.history.append("You turn the AGI's offer down.")
    else:
        if not 0 <= index < len(deals):
            raise ValueError(f"deal index {index} is out of range")
        apply_deal(run.player, deals[index])
        deal = deals[index]
        run.history.append(f"You take the AGI's deal - {deal.name}: {deal.description}")
    run.agi_deals = None


def start_pending(run: RunState) -> bool:
    """Whether the start of the run (artifact, kit, deal) - or a forged deal
    mid-run - still waits on the player."""
    return run.artifact_offer is not None or run.kit_offer is not None or run.agi_deals is not None


def available_choices(run: RunState) -> list[str]:
    return run.nodes[run.current_node_id].connections


def move_to(run: RunState, node_id: str) -> None:
    """Step onto `node_id`."""
    run.previous_node_id = run.current_node_id
    run.current_node_id = node_id
    run.steps += 1


def switch_choices(run: RunState) -> list[str]:
    """The other rooms the last jump could have gone to, while the room it
    went to is not entered yet - the jump only commits on entering."""
    node = run.nodes[run.current_node_id]
    if node.visited:
        return []
    if run.previous_node_id is None:
        # the run's first room: any room on the first layer
        if node.floor != 0:
            return []
        return [n.id for n in run.nodes.values() if n.floor == 0 and n.id != node.id]
    return [n for n in run.nodes[run.previous_node_id].connections if n != node.id]


def switch_to(run: RunState, node_id: str) -> None:
    """Take the last jump to `node_id` instead. Not another step: the step
    count (and with it the artifact offer) stays as the jump left it."""
    if node_id not in switch_choices(run):
        raise ValueError("node_id is not a room the last jump could have gone to")
    run.current_node_id = node_id


def choose_artifact(run: RunState, index: int) -> None:
    """Take artifact `index` of the pending offer.

    Raises ValueError if no offer is pending or the index is out of range.
    """
    offer = run.artifact_offer
    if offer is None:
        raise ValueError("no artifact offer pending")
    if not 0 <= index < len(offer):
        raise ValueError(f"artifact index {index} is out of range")
    gain_artifact(run.player, offer[index])
    run.history.append(f"You install {offer[index].name}: {offer[index].description}")
    run.artifact_offer = None


def start_event(
    run: RunState,
    rng: random.Random,
    narrator: Narrator | None = None,
    prefetched_event: Callable[[], GameEvent] | None = None,
) -> GameEvent:
    """First half of resolving an EVENT node: draw the event, record its text.

    Split out from `resolve_node` so a caller that can't supply an option
    synchronously (the web API, which has to wait for a second request with
    the player's choice) can pause here instead of blocking on a callback.
    """
    node = run.nodes[run.current_node_id]
    node.visited = True
    run.floor = node.floor

    event, written_by_agent = event_for_room(rng, run.setting, prefetched_event)
    # The agent already writes for the setting; the static pool gets themed.
    flavor = None if written_by_agent else (narrator or narrate)(run.setting, event.description)
    if flavor:
        # EVENT_POOL entries are shared singletons re-picked by every run -
        # model_copy() makes a themed copy instead of mutating the pool itself.
        event = event.model_copy(update={"description": flavor})
    run.history.append(event.description)
    return event


def open_shop(run: RunState, narrator: Narrator | None = None) -> None:
    """Enter a SHOP room: roll its stock and leave it open (run.shop).

    Like start_event, split out from resolve_node so the web API can keep the
    shop open across requests while the player browses.
    """
    node = run.nodes[run.current_node_id]
    node.visited = True
    run.floor = node.floor
    flavor = (narrator or narrate)(run.setting, SHOP_SITUATION)
    if flavor:
        run.history.append(flavor)
    run.shop = roll_shop(run)
    run.history.append(
        f"A merchant lays out {len(run.shop.cards)} cards and "
        f"{len(run.shop.artifacts)} artifacts. You have {run.player.gold} credits."
    )


def open_rest(run: RunState, narrator: Narrator | None = None) -> None:
    """Enter a REST room and leave its choice open (run.rest): heal, upgrade
    a card, or remove a card - one of the three.

    Like open_shop, split out from resolve_node so the web API can wait for
    the player's pick in a second request.
    """
    node = run.nodes[run.current_node_id]
    node.visited = True
    run.floor = node.floor
    flavor = (narrator or narrate)(run.setting, REST_SITUATION)
    if flavor:
        run.history.append(flavor)
    run.rest = RestSite(heal_amount=REST_HEAL + total(run.player.artifacts, "rest_heal"))


def _open_rest(run: RunState) -> RestSite:
    if run.rest is None:
        raise ValueError("no rest site open")
    return run.rest


def rest_heal(run: RunState) -> None:
    healed = heal(run.player, _open_rest(run).heal_amount)
    run.history.append(f"You rest and recover {healed} integrity.")
    run.rest = None


def rest_upgrade(run: RunState, deck_index: int) -> None:
    """Upgrade card `deck_index` for good. Raises ValueError for a bad index
    or a card that can't be upgraded (see cards.can_upgrade)."""
    _open_rest(run)
    deck = run.player.deck
    if not 0 <= deck_index < len(deck):
        raise ValueError(f"deck index {deck_index} is out of range")
    before = deck[deck_index]
    deck[deck_index] = upgrade_card(before)
    run.history.append(f"You rework {before.name} into {deck[deck_index].name}.")
    run.rest = None


def rest_remove(run: RunState, deck_index: int) -> None:
    """Remove card `deck_index` for free - unlike the black market's removal,
    it costs the rest instead of gold, and doesn't raise the market's price."""
    _open_rest(run)
    deck = run.player.deck
    if not 0 <= deck_index < len(deck):
        raise ValueError(f"deck index {deck_index} is out of range")
    if len(deck) <= MIN_DECK_SIZE:
        raise ValueError(f"your deck can't get smaller than {MIN_DECK_SIZE} cards")
    card = deck.pop(deck_index)
    run.history.append(f"You delete {card.name} from your deck.")
    run.rest = None


def apply_rest_action(run: RunState, action: RestAction) -> None:
    kind, index = action
    if kind == "heal":
        rest_heal(run)
    elif kind == "upgrade" and index is not None:
        rest_upgrade(run, index)
    elif kind == "remove" and index is not None:
        rest_remove(run, index)
    else:
        raise ValueError(f"unknown rest action {action!r}")


def upgradable_indices(run: RunState) -> list[int]:
    return [i for i, card in enumerate(run.player.deck) if can_upgrade(card)]


def apply_event_choice(run: RunState, option: EventOption, rng: random.Random) -> None:
    """Second half of resolving an EVENT node: apply the chosen option's effect."""
    outcome = apply_option(option, run.player, reward_pool(run), rng)
    run.history.append(f"> {option.label}: {outcome}")


def advance_act(run: RunState) -> None:
    """Move the run onto the next act's map, at its (already resolved) start camp.

    Called once the current act's boss is beaten. The player keeps
    everything - deck, artifacts, gold - and recovers the share
    act_heal_percent(run.difficulty) gives them of their max HP; enemies from
    here on are stronger (enemies.escalate).
    """
    run.act += 1
    run.nodes = generate_map(run.seed, run.act)
    run.current_node_id = "0-0"
    run.previous_node_id = None
    run.nodes["0-0"].visited = True
    run.floor = 0
    healed = heal(run.player, run.player.max_hp * act_heal_percent(run.difficulty) // 100)
    run.history.append(
        f"The way to act {run.act} opens. You catch your breath and recover {healed} integrity - "
        f"the enemies ahead are stronger."
    )


def _finish_combat(
    run: RunState, node: MapNode, enemy_name: str, victory: bool, rng: random.Random
) -> None:
    if not victory:
        run.history.append("You have fallen.")
        run.status = RunStatus.DEFEAT
        _say_once(run, node, VoiceTrigger.DEFEAT)
        return
    run.history.append("Victory!")
    if node.type is NodeType.BOSS and run.act >= NUM_ACTS:
        run.status = RunStatus.VICTORY
        _say_once(run, node, VoiceTrigger.VICTORY)
        return
    reward = rng.randint(15, 35)
    if node.type is NodeType.BOSS:
        reward *= 2
    run.player.gold += reward
    run.history.append(f"You loot {reward} credits from the {enemy_name}.")
    if healed := heal(run.player, total(run.player.artifacts, "heal_after_combat")):
        run.history.append(f"Your artifacts patch you up for {healed} integrity.")
    run.card_reward = roll_card_reward(
        rng,
        elite=node.type is not NodeType.COMBAT,
        pool=reward_pool(run),
    )
    # The harder fights pay an artifact on top: an elite, an act's boss. Its
    # own rng, so the offer doesn't shift the run rng's sequence.
    if node.type in (NodeType.ELITE, NodeType.BOSS):
        offer_rng = random.Random(f"{run.seed}-artifacts-{run.act}-{node.id}")
        run.artifact_offer = (
            roll_artifact_offer(offer_rng, run.player.artifacts, pool=artifact_pool(run)) or None
        )
        if run.artifact_offer:
            run.history.append("It leaves an artifact behind - pick one to install.")
    # Any won fight can leave a script behind: its own rng too (consumables.py),
    # rolled before the act boss moves the run on, so the offer is named by the
    # act and room the fight actually happened in.
    if (script := roll_drop(run, node.id)) is not None:
        if add_consumable(run.player, script):
            run.history.append(f"Found script {script.name}.")
        else:
            run.history.append(f"Script {script.name} lost: no free slot.")
    if node.type is NodeType.BOSS:
        advance_act(run)


def _voice_seed(run: RunState, node: MapNode) -> str:
    """What the AGI's line picks in this room are seeded from (voice.pick_line)."""
    return f"{run.seed}-voice-{run.act}-{node.id}"


def _say_once(run: RunState, node: MapNode, trigger: VoiceTrigger) -> None:
    """The AGI's line for a trigger that ends the run - it can only happen once."""
    if (line := pick_line(run.voice, _voice_seed(run, node), trigger)) is not None:
        run.history.append(line)


def _combat_voice(run: RunState, node: MapNode, enemy: Enemy) -> CombatVoice | None:
    """The AGI's lines for the fight in `node` - None for a run without any.

    An elite fight opens with elite_start. style_detected was already said as
    the enemy's taunt (_room_enemy), so it counts as said."""
    if not run.voice:
        return None
    style = None if node.type is NodeType.BOSS else play_style(run.player.deck)
    return CombatVoice(
        lines=run.voice,
        seed=_voice_seed(run, node),
        opening=[VoiceTrigger.ELITE_START] if node.type is NodeType.ELITE else [],
        fired=[VoiceTrigger.STYLE_DETECTED] if answers(enemy, style) else [],
    )


def choose_card_reward(run: RunState, index: int | None) -> None:
    """Take card `index` of the pending reward into the deck, or skip it (None).

    Raises ValueError if no reward is pending or the index is out of range.
    """
    offer = run.card_reward
    if offer is None:
        raise ValueError("no card reward pending")
    if index is None:
        run.history.append("You leave the cards behind.")
    else:
        if not 0 <= index < len(offer):
            raise ValueError(f"card index {index} is out of range")
        card = reward_card(offer[index], run.player.deck)
        run.player.deck.append(card)
        run.history.append(f"You add {card.name} to your deck.")
    run.card_reward = None
    offer_forged_card(run)


def offer_forged_card(run: RunState) -> None:
    """Once per run, as the first boss's reward (right after its card
    reward): the AGI has watched a whole act by then, and offers a card
    compiled for the style it read, for a price (forge.py). It waits like the
    opening deal: taken or refused before the next room."""
    if run.status is not RunStatus.ONGOING or run.agi_deals is not None:
        return
    # the act advances with the first boss beaten (advance_act)
    if run.forge_offered or run.act < 2:
        return
    style = forge_style(run.player.deck)
    card, by_agent = card_for_style(
        style, key_cards(run.player.deck, style), run.program_mode, run.setting
    )
    rng = random.Random(f"{run.seed}-forge")
    run.agi_deals = [forged_deal(card, style, rng)]
    run.forge_offered = True
    run.history.append(
        f"The AGI has analysed your deck and compiled {card.name}"
        + (" just for you." if by_agent else ".")
    )


def forge_style(deck: list[Card]) -> PlayStyle:
    """The style the AGI forges for: the deck's clear style, else the one the
    player chose the most cards for (raw attacks if nothing yet)."""
    if (style := play_style(deck)) is not None:
        return style
    counts = style_counts(deck)
    top = max(counts, key=lambda s: counts[s])
    return top if counts[top] else PlayStyle.AGGRO


def _room_enemy(
    run: RunState,
    node: MapNode,
    rng: random.Random,
    prefetched: Callable[[], Enemy] | None = None,
    act_pack: Callable[[], ActPack | None] | None = None,
) -> Enemy:
    """The enemy of a combat room, ready to fight: picked (agent, act pack or pool),
    affixed if elite, escalated for its depth on the map and the run's difficulty.

    Once the player's deck shows a clear style (style.play_style), the AGI
    prefers enemies and affixes that answer it - and an enemy that does opens
    its fight with a taunt: the run voice's style_detected line (style.taunt
    for a run without one). An elite's affix comes from its own rng, seeded
    per room, so it never shifts the run rng's other draws - and so does the
    draw out of an `act_pack` (agent/encounter_agent.enemy_for_node).
    """
    boss = node.type is NodeType.BOSS
    style = None if boss else play_style(run.player.deck)
    if (returned := _returning_nemesis(run, node, rng)) is not None:
        if run.program_mode:
            returned = with_program_move(returned, style, run.player.deck)
        return escalate(returned, node.floor, NUM_FLOORS, run.act, run.difficulty, run.program_mode)
    enemy = enemy_for_node(
        enemy_id=f"agent-{rng.getrandbits(32):08x}",
        floor=node.floor,
        num_floors=NUM_FLOORS,
        elite=node.type is NodeType.ELITE,
        boss=boss,
        rng=rng,
        setting=run.setting,
        prefetched=prefetched,
        act=run.act,
        style=style,
        final=is_final_boss(run, node),
        deck=run.player.deck,
        act_pack=act_pack,
        pack_rng=random.Random(f"{run.seed}-pack-{run.act}-{node.id}"),
    )
    if node.type is NodeType.ELITE:
        affix_rng = random.Random(f"{run.seed}-affix-{run.act}-{node.id}")
        enemy = with_affix(enemy, affix_rng, style)
    if run.program_mode and not boss:
        enemy = with_program_move(enemy, style, run.player.deck)
    if style is not None and answers(enemy, style):
        line = pick_line(run.voice, _voice_seed(run, node), VoiceTrigger.STYLE_DETECTED)
        enemy = enemy.model_copy(update={"taunt": line or taunt(style, enemy)})
    if is_final_boss(run, node):
        enemy = omega_taunts(enemy, run.player.deck, run.stats)
    return escalate(enemy, node.floor, NUM_FLOORS, run.act, run.difficulty, run.program_mode)


def _returning_nemesis(run: RunState, node: MapNode, rng: random.Random) -> Enemy | None:
    """The nemesis, if this is the first elite room of act 1 the player
    enters and it has not returned yet (nemesis.py) - without an affix, and
    with the AGI's line as its taunt. Escalated like any elite afterwards."""
    if node.type is not NodeType.ELITE or run.act != 1 or run.nemesis is None:
        return None
    if run.nemesis_met:
        return None
    enemy = nemesis_enemy(run.nemesis, f"nemesis-{rng.getrandbits(32):08x}")
    if enemy is not None:
        run.nemesis_met = True
    return enemy


def start_combat_node(
    run: RunState,
    rng: random.Random,
    prefetched_enemy: Callable[[], Enemy] | None = None,
    act_pack: Callable[[], ActPack | None] | None = None,
) -> CombatState:
    """First step of resolving a COMBAT/ELITE/BOSS node the interactive way.

    Mirrors start_event: picks the enemy and shuffles/draws an opening hand,
    then hands the CombatState back to the caller (the web API) to hold
    between requests - play_combat_card/end_combat_turn advance it one
    action at a time instead of auto_resolve_combat playing it out in one go.
    """
    node = run.nodes[run.current_node_id]
    node.visited = True
    run.floor = node.floor

    enemy = _room_enemy(run, node, rng, prefetched_enemy, act_pack)
    state, log = _start_combat(
        run.player.deck,
        enemy,
        rng,
        run.player.artifacts,
        boss=node.type is NodeType.BOSS,
        boss_phases=boss_phases(run.act),
        character=run.player.character,
        program_mode=run.program_mode,
        voice=_combat_voice(run, node, enemy),
    )
    if is_final_boss(run, node):
        adapt_omega(state, run.player.deck)
    run.history.extend(log)
    if (challenge := roll_challenge(run, node)) is not None:
        state.challenge = challenge
        update_challenge(state, run.player)
        run.history.append(
            f"AGI test: {challenge.text} Pass it for {challenge.reward} credits on top."
        )
    return state


def play_combat_card(
    run: RunState,
    state: CombatState,
    hand_index: int,
    slot_index: int,
    rng: random.Random,
    banish: list[int] | None = None,
) -> None:
    """Raises ValueError (via combat.play_card) on an invalid index, an
    occupied slot or a `banish` choice that doesn't fit the card."""
    card = state.hand[hand_index] if 0 <= hand_index < len(state.hand) else None
    dealt = state.tally.damage_dealt
    run.history.append(_play_combat_card(state, hand_index, slot_index, run.player, rng, banish))
    run.history.extend(voice_lines(state))
    record_play(run, state, card, state.tally.damage_dealt - dealt)


def end_combat_turn(
    run: RunState, state: CombatState, rng: random.Random, discard: list[int] | None = None
) -> None:
    """Raises ValueError (via combat.end_turn) if `discard` doesn't bring the
    hand down to exactly the hand limit."""
    run.history.extend(_end_combat_turn(state, run.player, rng, discard))
    run.history.extend(voice_lines(state))
    if not state.program_mode:
        close_turn(state.tally)


def finalize_combat(run: RunState, state: CombatState, rng: random.Random) -> None:
    """Call once state.enemy_hp <= 0 or run.player.hp <= 0 to close out an interactive fight."""
    node = run.nodes[run.current_node_id]
    victory = run.player.hp > 0
    # Recorded before _finish_combat moves the run on to the next act at an
    # act boss (as auto_resolve_combat does), so its entry names the act the
    # fight was in; the end stamp follows the status change.
    record_fight(run, state, node, victory)
    _finish_combat(run, node, state.enemy.name, victory=victory, rng=rng)
    if (line := settle_challenge(state, run.player, victory)) is not None:
        if state.challenge.status == "met":
            run.player.gold += state.challenge.reward
        run.history.append(line)
    stamp_end(run)


# How often the AGI sets a test before a normal or elite fight.
CHALLENGE_CHANCE = 0.35


def roll_challenge(run: RunState, node: MapNode) -> Challenge | None:
    """The AGI's test for the fight in `node` (combat.CHALLENGE_TEXT), or
    None: only normal and elite fights, CHALLENGE_CHANCE of them, picked by
    an rng of its own seeded from the run and the room, so it never shifts
    the run rng's draws."""
    if node.type not in (NodeType.COMBAT, NodeType.ELITE):
        return None
    rng = random.Random(f"{run.seed}-challenge-{run.act}-{node.id}")
    if rng.random() >= CHALLENGE_CHANCE:
        return None
    kind = rng.choice(sorted(CHALLENGE_TEXT))
    return Challenge(kind=kind, text=CHALLENGE_TEXT[kind], hp_start=run.player.hp)


def resolve_node(
    run: RunState,
    rng: random.Random,
    choose_event_option: ChooseEventOption | None = None,
    narrator: Narrator | None = None,
    choose_card: ChooseCardReward | None = None,
    choose_artifact_option: ChooseArtifact | None = None,
    browse_shop: BrowseShop | None = None,
    choose_rest: ChooseRest | None = None,
) -> None:
    if run.artifact_offer is not None:
        offer = run.artifact_offer
        choose_artifact(
            run,
            choose_artifact_option(offer) if choose_artifact_option else rng.randrange(len(offer)),
        )

    if run.kit_offer is not None:  # the start of the run, picked at random
        choose_kit(run, rng.randrange(len(run.kit_offer)))
    if run.agi_deals is not None:
        choose_deal(run, rng.randrange(len(run.agi_deals)))

    node = run.nodes[run.current_node_id]

    if node.type is NodeType.EVENT:
        event = start_event(run, rng, narrator)
        option = choose_event_option(event) if choose_event_option else rng.choice(event.options)
        apply_event_choice(run, option, rng)
        return

    node.visited = True
    run.floor = node.floor

    if node.type in (NodeType.COMBAT, NodeType.ELITE, NodeType.BOSS):
        enemy = _room_enemy(run, node, rng)
        tally = FightTally()
        victory, log = auto_resolve_combat(
            run.player.deck,
            enemy,
            run.player,
            rng,
            boss=node.type is NodeType.BOSS,
            boss_phases=boss_phases(run.act),
            program_mode=run.program_mode,
            voice=_combat_voice(run, node, enemy),
            tally=tally,
        )
        run.history.extend(log)
        # Folded before _finish_combat, which moves the run to the next act at
        # an act boss: the entry names the act and tier the fight was in.
        fold_tally(run, tally, node, enemy, victory)
        _finish_combat(run, node, enemy.name, victory, rng)
        # The end stamp has to follow the status transition _finish_combat makes.
        stamp_end(run)
        if run.card_reward is not None:
            offer = run.card_reward
            choose_card_reward(
                run, choose_card(offer) if choose_card else rng.randrange(len(offer))
            )

    elif node.type is NodeType.REST:
        # without a choose_rest callback (bots, tests) the player heals
        open_rest(run, narrator)
        apply_rest_action(run, choose_rest(run) if choose_rest else ("heal", None))

    elif node.type is NodeType.SHOP:
        # without a browse_shop callback (bots, tests) nothing is bought
        open_shop(run, narrator)
        if browse_shop is not None:
            browse_shop(run)
        leave_shop(run)
