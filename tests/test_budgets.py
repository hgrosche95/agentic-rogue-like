import pytest

from agentic_rogue_like.agent.budgets import _BUDGETS, budget_for
from agentic_rogue_like.enemies import (
    ENEMY_POOL,
    STORY_DIFFICULTY,
    clamp_difficulty,
    difficulty_percent,
    escalate,
    tier_floor,
)
from agentic_rogue_like.models import PROGRAM_ONLY_MOVES, Enemy, MoveKind, default_moves
from agentic_rogue_like.threat import threat


def test_early_floor_gets_early_budget() -> None:
    budget = budget_for(floor=0, num_floors=8, elite=False, boss=False)
    assert budget == _BUDGETS["early"]


def test_late_floor_gets_mid_budget() -> None:
    budget = budget_for(floor=6, num_floors=8, elite=False, boss=False)
    assert budget == _BUDGETS["mid"]


def test_elite_flag_overrides_floor_tier() -> None:
    budget = budget_for(floor=3, num_floors=8, elite=True, boss=False)
    assert budget == _BUDGETS["elite"]


def test_boss_flag_takes_priority_over_elite() -> None:
    budget = budget_for(floor=7, num_floors=8, elite=True, boss=True)
    assert budget == _BUDGETS["boss"]


@pytest.mark.parametrize("tier", sorted(ENEMY_POOL))
def test_static_pool_stays_inside_its_own_tier_budget(tier: str) -> None:
    """The static pool doubles as the agent's fallback, so drifting out of the
    budgets it is meant to stand in for would make a failed agent call a
    balance cliff rather than an invisible degradation. Same rules as for an
    agent-generated enemy (encounter_schema.validate_proposal)."""
    budget = _BUDGETS["boss" if tier in ("boss2", "final") else tier]

    for enemy in ENEMY_POOL[tier]:
        assert budget.min_attack <= enemy.attack <= budget.max_attack, (
            f"{enemy.id} attack out of {tier} budget"
        )
        if budget.boss:
            assert budget.min_hp <= enemy.hp <= budget.max_hp, f"{enemy.id} hp out of budget"
            continue
        low_hp, high_hp = budget.hp_bounds()
        assert low_hp <= enemy.hp <= high_hp, f"{enemy.id} hp out of {tier} bounds"
        low, high = budget.threat_range()
        assert low <= threat(enemy) <= high, f"{enemy.id} threat out of {tier} range"


def test_every_regular_pool_enemy_has_its_own_named_move_set() -> None:
    regular = [e for tier in ("early", "mid", "elite") for e in ENEMY_POOL[tier]]
    for enemy in regular:
        assert enemy.moves != default_moves(), f"{enemy.id} still has the default move set"
        assert all(m.name for m in enemy.moves), f"{enemy.id} has an unnamed move"
        assert enemy.description, f"{enemy.id} has no description"
    # Between them, the pool shows off every kind of move the pool may have.
    assert {m.kind for e in regular for m in e.moves} == set(MoveKind) - PROGRAM_ONLY_MOVES


# At difficulty 0 enemies fight at BASE_ENEMY_PERCENT (83%) of their stats,
# on top of LATE_SCALING's +10% per half of the map behind them.


def test_escalate_strengthens_only_second_half_enemies() -> None:
    enemy = Enemy(id="foe", name="Foe", hp=50, attack=10, attack_name="Slam")
    early = escalate(enemy, floor=3, num_floors=8)
    assert (early.hp, early.attack) == (42, 8)  # 50 * 83%, 10 * 83%
    late = escalate(enemy, floor=4, num_floors=8)
    assert (late.hp, late.attack) == (46, 9)  # 55 * 83%, 11 * 83%
    assert (enemy.hp, enemy.attack) == (50, 10)  # the original is left alone


def test_escalate_adds_ten_percent_per_half_of_the_timeline() -> None:
    enemy = Enemy(id="foe", name="Foe", hp=100, attack=10, attack_name="Slam")
    assert escalate(enemy, floor=0, num_floors=8, act=2).hp == 100  # 121 * 83%
    late = escalate(enemy, floor=4, num_floors=8, act=2)
    assert (late.hp, late.attack) == (110, 11)  # 133 * 83%, 13 * 83%


def test_act_two_has_no_early_tier() -> None:
    assert tier_floor(0, 8, act=1) == 0
    assert tier_floor(0, 8, act=2) == 4
    assert tier_floor(6, 8, act=2) == 6


def test_escalate_without_a_difficulty_is_difficulty_zero() -> None:
    enemy = Enemy(id="foe", name="Foe", hp=50, attack=10, attack_name="Slam")
    assert escalate(enemy, floor=4, num_floors=8) == escalate(
        enemy, floor=4, num_floors=8, difficulty=0
    )


@pytest.mark.parametrize(("difficulty", "percent"), [(-1, 70), (0, 83), (1, 91), (2, 99), (5, 123)])
def test_difficulty_percent(difficulty: int, percent: int) -> None:
    assert difficulty_percent(difficulty) == percent


def test_escalate_difficulty_two_raises_stats() -> None:
    enemy = Enemy(id="foe", name="Foe", hp=50, attack=10, attack_name="Slam")
    late = escalate(enemy, floor=4, num_floors=8, difficulty=2)
    assert (late.hp, late.attack) == (54, 11)  # 55 * 99%, 11 * 99%
    assert (enemy.hp, enemy.attack) == (50, 10)  # the original is left alone
    big = Enemy(id="foe", name="Foe", hp=100, attack=10, attack_name="Slam")
    late = escalate(big, floor=4, num_floors=8, act=2, difficulty=2)
    assert (late.hp, late.attack) == (132, 13)  # 133 * 99%, 13 * 99%
    assert (big.hp, big.attack) == (100, 10)


def test_story_difficulty_weakens_enemies() -> None:
    enemy = Enemy(id="foe", name="Foe", hp=50, attack=10, attack_name="Slam")
    story = escalate(enemy, floor=0, num_floors=8, difficulty=STORY_DIFFICULTY)
    assert (story.hp, story.attack) == (35, 7)
    weak = Enemy(id="foe", name="Foe", hp=1, attack=1, attack_name="Poke")
    floor = escalate(weak, floor=0, num_floors=8, difficulty=STORY_DIFFICULTY)
    assert (floor.hp, floor.attack) == (1, 1)  # never down to 0


def test_escalate_difficulty_is_clamped() -> None:
    enemy = Enemy(id="foe", name="Foe", hp=50, attack=10, attack_name="Slam")
    high = escalate(enemy, floor=4, num_floors=8, difficulty=9)
    top = escalate(enemy, floor=4, num_floors=8, difficulty=5)
    assert (high.hp, high.attack) == (top.hp, top.attack)
    low = escalate(enemy, floor=4, num_floors=8, difficulty=-3)
    story = escalate(enemy, floor=4, num_floors=8, difficulty=STORY_DIFFICULTY)
    assert (low.hp, low.attack) == (story.hp, story.attack)


@pytest.mark.parametrize(
    ("value", "expected"), [(-4, -1), (-1, -1), (0, 0), (3, 3), (5, 5), (6, 5)]
)
def test_clamp_difficulty(value: int, expected: int) -> None:
    assert clamp_difficulty(value) == expected
