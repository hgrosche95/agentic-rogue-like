"""The final boss mirrors the player (combat.MIRROR): it replays the action
card played last in the turn before - an attack hits, a block shields it, a
heal heals it, anything else is a plain attack."""

import random
from collections import Counter

from agentic_rogue_like.cards import REWARD_POOL, starter_deck
from agentic_rogue_like.combat import (
    MIRROR_DAMAGE_PERCENT,
    MIRROR_EVERY,
    EnemyIntentType,
    _roll_boss_intent,
    attack_damage,
    end_turn,
    enemy_attack,
    intent_hits,
    move_name,
    play_card,
    start_combat,
)
from agentic_rogue_like.enemies import ENEMY_POOL
from agentic_rogue_like.models import Card, PlayerState
from agentic_rogue_like.omega import adapt_omega


def _card(name: str) -> Card:
    return next(c for c in REWARD_POOL + starter_deck() if c.name == name).model_copy(deep=True)


def _fight(*hand: str, mirror: bool = True, program_mode: bool = False):
    """The final boss in phase 1 (no law, no counter moves), the player
    holding `hand` and nothing else to draw."""
    boss = ENEMY_POOL["final"][0]
    player = PlayerState(hp=100, max_hp=100, attack=2, deck=starter_deck())
    state, _ = start_combat(
        player.deck, boss, random.Random(1), boss=True, boss_phases=3, program_mode=program_mode
    )
    if mirror:
        adapt_omega(state, player.deck, None)
    state.hand = [_card(name) for name in hand]
    state.draw_pile = []
    state.discard_pile = []
    return state, player


def _mirror_next(state, player, rng_seed: int = 0) -> list[str]:
    """Announce the MIRROR of the card just played and let it run."""
    state.mirror_copy = state.last_action
    state.enemy_intent = EnemyIntentType.MIRROR
    state.player_block = 0
    return end_turn(state, player, random.Random(rng_seed))


def test_an_attack_card_comes_back_with_the_damage_it_did() -> None:
    state, player = _fight("Fork Bomb")
    per_hit = attack_damage(state, state.hand[0], player)
    play_card(state, 0, 0, player, random.Random(1))
    copy = state.last_action
    assert (copy.kind, copy.amount, copy.hits) == ("attack", per_hit, 2)

    state.mirror_copy, state.enemy_intent = copy, EnemyIntentType.MIRROR
    hit = round(per_hit * MIRROR_DAMAGE_PERCENT / 100)
    assert intent_hits(state) == [(hit, hit)] * 2
    assert move_name(state) == "Fork Bomb"

    before = player.hp
    log = _mirror_next(state, player)
    assert player.hp == before - 2 * hit
    assert any("mirrors your Fork Bomb" in line for line in log)


def test_a_block_card_shields_the_boss() -> None:
    state, player = _fight("Firewall")
    play_card(state, 0, 0, player, random.Random(1))
    amount = state.last_action.amount
    assert state.last_action.kind == "block" and amount > 0
    hp = player.hp

    _mirror_next(state, player)

    assert state.enemy_block >= amount
    assert player.hp == hp  # a mirrored block doesn't hit


def test_a_heal_card_heals_the_boss() -> None:
    state, player = _fight("Backup")
    state.enemy_hp -= 30
    player.hp = 50
    play_card(state, 0, 0, player, random.Random(1))
    assert state.last_action.kind == "heal"
    hurt = state.enemy_hp

    _mirror_next(state, player)

    assert state.enemy_hp == hurt + _card("Backup").value


def test_anything_else_is_a_plain_attack() -> None:
    state, player = _fight("Phishing", "Exploit")
    play_card(state, 0, 0, player, random.Random(1))
    assert state.last_action.kind == "other"
    state.mirror_copy, state.enemy_intent = state.last_action, EnemyIntentType.MIRROR
    hit = intent_hits(state)
    assert len(hit) == 1 and hit[0][0] == round(enemy_attack(state) * 1.0) + 1


def _rolls(state, previous: EnemyIntentType, seeds: int = 400) -> Counter:
    counts = Counter()
    for seed in range(seeds):
        state.enemy_intent = previous
        state.mirror_copy = None
        state.last_mirror_turn = None
        counts[_roll_boss_intent(state, random.Random(seed))] += 1
    return counts


def test_the_final_boss_mirrors_now_and_then_and_names_the_card() -> None:
    state, player = _fight("Exploit")
    play_card(state, 0, 0, player, random.Random(1))
    rolls = _rolls(state, EnemyIntentType.ATTACK)
    assert 0 < rolls[EnemyIntentType.MIRROR] < 400

    for seed in range(400):
        state.enemy_intent, state.last_mirror_turn = EnemyIntentType.ATTACK, None
        state.enemy_intent = _roll_boss_intent(state, random.Random(seed))
        if state.enemy_intent is EnemyIntentType.MIRROR:
            break
    assert state.enemy_intent is EnemyIntentType.MIRROR
    assert move_name(state) == "Exploit"
    assert state.last_mirror_turn == state.turn + 1


def test_never_twice_running_and_at_most_every_third_turn() -> None:
    state, player = _fight("Exploit")
    play_card(state, 0, 0, player, random.Random(1))

    assert _rolls(state, EnemyIntentType.MIRROR)[EnemyIntentType.MIRROR] == 0

    for gap, allowed in ((1, False), (MIRROR_EVERY - 1, False), (MIRROR_EVERY, True)):
        mirrored = 0
        for seed in range(400):
            state.enemy_intent = EnemyIntentType.ATTACK
            state.last_mirror_turn = state.turn + 1 - gap
            mirrored += _roll_boss_intent(state, random.Random(seed)) is EnemyIntentType.MIRROR
        assert (mirrored > 0) is allowed


def test_no_mirror_without_a_card_in_program_mode_or_for_another_boss() -> None:
    state, _ = _fight("Exploit")  # nothing played this turn
    assert _rolls(state, EnemyIntentType.ATTACK)[EnemyIntentType.MIRROR] == 0

    program, player = _fight("Exploit", program_mode=True)
    play_card(program, 0, 0, player, random.Random(1))
    assert program.last_action is None
    assert _rolls(program, EnemyIntentType.ATTACK)[EnemyIntentType.MIRROR] == 0

    act_one, player = _fight("Exploit", mirror=False)
    play_card(act_one, 0, 0, player, random.Random(1))
    assert act_one.last_action is None
    assert _rolls(act_one, EnemyIntentType.ATTACK)[EnemyIntentType.MIRROR] == 0


def test_the_turns_last_action_is_forgotten_at_its_end() -> None:
    state, player = _fight("Exploit")
    play_card(state, 0, 0, player, random.Random(1))
    state.enemy_intent = EnemyIntentType.ATTACK
    end_turn(state, player, random.Random(2))
    assert state.last_action is None
