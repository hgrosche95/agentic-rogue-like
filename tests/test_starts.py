import random

from agentic_rogue_like import starts
from agentic_rogue_like.characters import character_reward_pool, profile
from agentic_rogue_like.engine import choose_deal, choose_kit, new_run
from agentic_rogue_like.models import Character, DealKind, Rarity
from agentic_rogue_like.starts import BEGINNER_KIT, roll_kits


def _at_kit(seed: int = 3, **kwargs):
    return new_run(seed, **kwargs)


def test_a_run_opens_with_three_kits_instead_of_a_card_pick() -> None:
    run = new_run(3)

    assert run.card_reward is None
    assert run.kit_offer is not None and len(run.kit_offer) == 3
    assert new_run(3).kit_offer == run.kit_offer  # seeded


def test_a_run_starts_without_an_artifact() -> None:
    run = new_run(3)
    assert run.artifact_offer is None and not run.player.artifacts


def test_a_kit_swaps_a_basic_attack_and_two_basic_blocks_for_its_cards() -> None:
    run = _at_kit()
    kit = run.kit_offer[0]
    before = [c.name for c in run.player.deck]

    choose_kit(run, 0)

    after = [c.name for c in run.player.deck]
    assert len(after) == len(before) - 1
    assert after.count("Exploit") == before.count("Exploit") - 1
    assert after.count("Firewall") == before.count("Firewall") - 2
    assert all(c.name in after for c in kit.cards)
    assert run.kit_offer is None and run.agi_deals is not None


def test_in_a_program_dr_chronos_keeps_two_firewalls() -> None:
    run = _at_kit(program_mode=True)
    before = [c.name for c in run.player.deck]

    choose_kit(run, 0)

    after = [c.name for c in run.player.deck]
    assert after.count("Exploit") == before.count("Exploit") - 2
    assert after.count("Firewall") == before.count("Firewall") - 1 == 2


def test_a_kit_keeps_the_starter_decks_strategy_cards() -> None:
    # It swaps plain basics only, so every strategy the starter deck shows
    # (Ping, Undo, Garbage Collect, ...) survives it - and there are basics enough.
    for character in Character:
        for program_mode in (False, True):
            run = _at_kit(character=character, program_mode=program_mode)
            before = list(run.player.deck)
            kit = run.kit_offer[0]

            choose_kit(run, 0)

            gone = [c for c in before if c not in run.player.deck]
            assert len(gone) == len(before) + len(kit.cards) - len(run.player.deck)
            assert {c.name for c in gone} <= {"Exploit", "Firewall", "Prompt", "Make It Safe"}
            assert len(gone) == (3 if character is Character.CHRONOS else 2)


def test_kits_only_come_from_the_runs_own_pool() -> None:
    names = {k.id for seed in range(40) for k in new_run(seed).kit_offer}
    assert {"move_fast", "rubber_duck", "control_flow", "pipeline"}.isdisjoint(names)

    vibe = {
        k.id
        for seed in range(40)
        for k in new_run(seed, character=Character.VIBE_CODER, program_mode=True).kit_offer
    }
    assert {"move_fast", "pipeline"} & vibe


def test_turning_the_deal_down_changes_nothing() -> None:
    run = _at_kit()
    choose_kit(run, 0)
    deck = list(run.player.deck)

    choose_deal(run, None)

    assert run.player.deck == deck and run.agi_deals is None


def _take(kind: DealKind):
    """A run right after taking the first deal of `kind` found across seeds."""
    for seed in range(60):
        run = _at_kit(seed)
        choose_kit(run, 0)
        kinds = [d.kind for d in run.agi_deals]
        if kind in kinds:
            before = run.player.model_copy(deep=True)
            deal = run.agi_deals[kinds.index(kind)]
            choose_deal(run, kinds.index(kind))
            return before, run.player, deal
    raise AssertionError(f"no {kind} deal in 60 seeds")


def test_strip_removes_a_basic_attack_and_block() -> None:
    before, after, deal = _take(DealKind.STRIP)
    assert len(after.deck) == len(before.deck) - 2
    assert not {c.id for c in after.deck} & set(deal.remove)


def test_mutate_turns_two_basics_into_commons() -> None:
    before, after, deal = _take(DealKind.MUTATE)
    assert len(after.deck) == len(before.deck)
    assert sum(c.rarity is Rarity.COMMON for c in after.deck) >= 2


def test_forbidden_patch_costs_max_hp() -> None:
    before, after, deal = _take(DealKind.FORBIDDEN)
    assert after.max_hp == before.max_hp - 5 and after.hp <= after.max_hp
    assert after.deck[-1].rarity is Rarity.RARE


def test_no_opening_deal_hands_out_an_artifact() -> None:
    for seed in range(60):
        run = _at_kit(seed)
        choose_kit(run, 0)
        assert all(d.artifact is None for d in run.agi_deals)


def test_hotfix_upgrades_two_basics() -> None:
    before, after, deal = _take(DealKind.HOTFIX)
    assert sum(c.upgraded for c in after.deck) == sum(c.upgraded for c in before.deck) + 2


def test_bribe_pays_credits() -> None:
    before, after, deal = _take(DealKind.BRIBE)
    assert after.gold == before.gold + 90


def test_api_walks_through_the_start_of_a_run() -> None:
    from fastapi.testclient import TestClient

    from agentic_rogue_like.api import app

    client = TestClient(app)
    run = client.post("/runs", json={"seed": 4}).json()
    run_id = run["run_id"]
    assert len(run["kit_offer"]) == 3 and run["agi_deals"] is None
    assert run["artifact_offer"] is None
    assert client.post(f"/runs/{run_id}/kit", json={"kit_index": 5}).status_code == 400
    assert client.post(f"/runs/{run_id}/resolve").status_code == 409
    run = client.post(f"/runs/{run_id}/kit", json={"kit_index": 1}).json()
    assert run["kit_offer"] is None and len(run["agi_deals"]) == 3
    assert client.post(f"/runs/{run_id}/agi-deal", json={"deal_index": 7}).status_code == 400

    run = client.post(f"/runs/{run_id}/agi-deal", json={"deal_index": 0}).json()
    assert run["agi_deals"] is None
    assert client.post(f"/runs/{run_id}/resolve").status_code == 200


def test_a_vibe_coder_kit_swaps_one_basic_attack_and_one_basic_block() -> None:
    run = _at_kit(character=Character.VIBE_CODER)
    size = len(run.player.deck)
    choose_kit(run, 0)
    assert len(run.player.deck) == size


def test_api_deals_name_their_cards_for_hover_previews() -> None:
    from fastapi.testclient import TestClient

    from agentic_rogue_like.api import app

    client = TestClient(app)
    for seed in range(30):
        run = client.post("/runs", json={"seed": seed}).json()
        run_id = run["run_id"]
        client.post(f"/runs/{run_id}/artifact", json={"artifact_index": 0})
        run = client.post(f"/runs/{run_id}/kit", json={"kit_index": 0}).json()
        for deal in run["agi_deals"]:
            for card in deal["mentions"]:
                assert card["name"].rstrip("+") in deal["description"]
            if deal["kind"] == "hotfix":
                assert all(c["upgraded"] for c in deal["mentions"])


def _seed_without_the_beginner_kit() -> int:
    return next(s for s in range(100) if all(k.id != BEGINNER_KIT for k in new_run(s).kit_offer))


def test_a_first_run_is_offered_the_beginner_kit_as_the_suggestion() -> None:
    seed = _seed_without_the_beginner_kit()
    usual = new_run(seed).kit_offer
    first = new_run(seed, first_run=True).kit_offer

    assert [k.id for k in first] == [k.id for k in usual[:-1]] + [BEGINNER_KIT]
    assert [k.recommended for k in first] == [False, False, True]
    assert not any(k.recommended for k in usual)


def test_a_first_run_offered_the_beginner_kit_anyway_keeps_its_offer() -> None:
    seed = next(s for s in range(100) if any(k.id == BEGINNER_KIT for k in new_run(s).kit_offer))
    usual = new_run(seed).kit_offer
    first = new_run(seed, first_run=True).kit_offer

    assert [k.id for k in first] == [k.id for k in usual]
    assert [k.recommended for k in first] == [k.id == BEGINNER_KIT for k in usual]


def test_a_first_run_skips_the_agis_opening_deal() -> None:
    run = new_run(3, first_run=True)
    choose_kit(run, 0)
    assert run.kit_offer is None and run.agi_deals is None
    assert run.status.value == "ongoing"


def _kit(kit_id: str, character: Character = Character.CHRONOS):
    pool = character_reward_pool(character, False)
    return next(k for k in roll_kits(random.Random(0), pool, first_run=False) if k.id == kit_id)


def test_the_daemon_farm_hands_its_cards_over_reworked(monkeypatch) -> None:
    monkeypatch.setattr(starts, "KITS", tuple(k for k in starts.KITS if k.id == "daemons"))
    kit = _kit("daemons")
    assert [c.name for c in kit.cards] == ["Daemon+", "Botnet+"]
    assert all(c.upgraded for c in kit.cards)


def test_the_vibe_coders_graveyard_kit_brings_copy_paste(monkeypatch) -> None:
    monkeypatch.setattr(starts, "KITS", tuple(k for k in starts.KITS if k.id == "graveyard"))
    assert [c.name for c in _kit("graveyard", Character.VIBE_CODER).cards] == [
        "Brute Force",
        "Copy-Paste",
    ]
    assert [c.name for c in _kit("graveyard").cards] == ["Brute Force", "Rollback"]


def _deck_after_kit(kit_id: str, character: Character, program_mode: bool = False) -> list[str]:
    from agentic_rogue_like.models import PlayerState

    deck = profile(character).deck()
    player = PlayerState(hp=45, max_hp=45, deck=deck, character=character)
    pool = character_reward_pool(character, program_mode)
    kit = next(k for k in _all_kits(pool) if k.id == kit_id)
    starts.apply_kit(player, kit, program_mode)
    return [c.name for c in player.deck]


def _all_kits(pool):
    old = starts.KIT_CHOICES
    starts.KIT_CHOICES = len(starts.KITS)
    try:
        return roll_kits(random.Random(0), pool)
    finally:
        starts.KIT_CHOICES = old


def test_dr_chronos_gives_up_every_firewall_for_the_one_shot_kit() -> None:
    # his Kernel Panic feeds both its cards (see starts.KITS)
    after = _deck_after_kit("one_shot", Character.CHRONOS)
    assert after.count("Firewall") == 0
    assert after.count("Exploit") == 1
    assert {"Payload", "Undelete"} <= set(after)


def test_the_one_shot_kit_swaps_the_usual_basics_otherwise() -> None:
    assert _deck_after_kit("malware", Character.CHRONOS).count("Firewall") == 1
    assert _deck_after_kit("one_shot", Character.CHRONOS, program_mode=True).count("Firewall") == 2
    vibe = _deck_after_kit("one_shot", Character.VIBE_CODER)
    assert vibe.count("Make It Safe") == 2
