"""The AGI's tests (combat.Challenge, engine.roll_challenge): an optional
condition for a normal or elite fight, worth credits if it holds."""

import random

import pytest

from agentic_rogue_like.cards import starter_deck
from agentic_rogue_like.combat import (
    CHALLENGE_HP_LOSS,
    CHALLENGE_REWARD,
    CHALLENGE_TEXT,
    CHALLENGE_TURNS,
    Challenge,
    settle_challenge,
    start_combat,
    update_challenge,
)
from agentic_rogue_like.engine import (
    CHALLENGE_CHANCE,
    finalize_combat,
    new_run,
    roll_challenge,
    start_combat_node,
)
from agentic_rogue_like.models import Card, CardType, Enemy, NodeType, PlayerState


def _fight(kind: str):
    player = PlayerState(hp=40, max_hp=40, attack=2, deck=starter_deck())
    enemy = Enemy(id="t", name="Target", hp=30, attack=5, attack_name="Hit")
    state, _ = start_combat(player.deck, enemy, random.Random(1))
    state.challenge = Challenge(kind=kind, text=CHALLENGE_TEXT[kind], hp_start=player.hp)
    update_challenge(state, player)
    return state, player


def _card(type_: CardType) -> Card:
    return next(c for c in starter_deck() if c.type is type_)


def _permanent() -> Card:
    return Card(id="p", name="Daemon", type=CardType.TURRET, value=1, description="d")


def test_fast_is_met_by_a_win_in_time_and_fails_after_it() -> None:
    state, player = _fight("fast")
    state.turn = CHALLENGE_TURNS
    assert settle_challenge(state, player, won=True).startswith("AGI test passed")

    state, player = _fight("fast")
    state.turn = CHALLENGE_TURNS + 1
    update_challenge(state, player)
    assert state.challenge.status == "failed"
    assert settle_challenge(state, player, won=True).startswith("AGI test failed")


def test_no_block_fails_with_the_first_block_card() -> None:
    state, player = _fight("no_block")
    update_challenge(state, player, _card(CardType.ATTACK))
    assert state.challenge.status == "open"
    assert settle_challenge(state, player, won=True).startswith("AGI test passed")

    state, player = _fight("no_block")
    update_challenge(state, player, _card(CardType.BLOCK))
    assert state.challenge.status == "failed"
    assert state.challenge.progress.endswith("played")


def test_unhurt_allows_exactly_its_hp_loss() -> None:
    state, player = _fight("unhurt")
    player.hp -= CHALLENGE_HP_LOSS
    assert settle_challenge(state, player, won=True).startswith("AGI test passed")

    state, player = _fight("unhurt")
    player.hp -= CHALLENGE_HP_LOSS + 1
    update_challenge(state, player)
    assert state.challenge.status == "failed"


def test_free_slots_is_judged_on_the_field_at_the_end() -> None:
    state, player = _fight("free_slots")
    state.field = [_permanent(), _permanent(), _permanent(), None, None]
    assert settle_challenge(state, player, won=True).startswith("AGI test passed")

    state, player = _fight("free_slots")
    state.field = [_permanent(), _permanent(), _permanent(), _permanent(), None]
    assert state.challenge.status == "open"  # nothing fails it before the end
    assert settle_challenge(state, player, won=True).startswith("AGI test failed")


@pytest.mark.parametrize("kind", sorted(CHALLENGE_TEXT))
def test_a_lost_fight_never_passes(kind) -> None:
    state, player = _fight(kind)
    assert settle_challenge(state, player, won=False).startswith("AGI test failed")
    assert state.challenge.status == "failed"


def test_only_normal_and_elite_fights_get_a_test_and_about_a_third_of_them() -> None:
    rolled = total = 0
    for seed in range(400):
        run = new_run(seed)
        for node in run.nodes.values():
            challenge = roll_challenge(run, node)
            if node.type in (NodeType.COMBAT, NodeType.ELITE):
                total += 1
                rolled += challenge is not None
            else:
                assert challenge is None
    assert abs(rolled / total - CHALLENGE_CHANCE) < 0.03


def test_the_same_room_always_gets_the_same_test() -> None:
    run, again = new_run(7), new_run(7)
    for node_id, node in run.nodes.items():
        assert roll_challenge(run, node) == roll_challenge(again, again.nodes[node_id])


def _run_with_a_test():
    for seed in range(200):
        run = new_run(seed)
        run.artifact_offer = run.kit_offer = None
        for node_id, node in run.nodes.items():
            if node.type is NodeType.COMBAT and roll_challenge(run, node) is not None:
                run.current_node_id = node_id
                return run
    raise AssertionError("no combat room with a test")


def test_a_passed_test_pays_its_credits_and_says_so() -> None:
    run = _run_with_a_test()
    state = start_combat_node(run, random.Random(1))
    assert state.challenge is not None
    assert any(line.startswith("AGI test:") for line in run.history)
    # passed for sure: a quick, unhurt, block-free win with an empty field
    state.challenge.hp_start = run.player.hp
    state.enemy_hp = 0
    gold = run.player.gold

    finalize_combat(run, state, random.Random(1))

    assert state.challenge.status == "met"
    assert any(line.startswith("AGI test passed") for line in run.history)
    loot = next(int(line.split()[2]) for line in run.history if line.startswith("You loot"))
    assert run.player.gold == gold + loot + CHALLENGE_REWARD
