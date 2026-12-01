"""Runs survive a restart (sessions.save_session / get_session with SESSION_DIR)."""

import random

import pytest
from fastapi.testclient import TestClient

from agentic_rogue_like import sessions
from agentic_rogue_like.api import app
from agentic_rogue_like.combat import end_turn, play_card
from agentic_rogue_like.engine import new_run, start_combat_node
from agentic_rogue_like.models import NodeType

client = TestClient(app)


@pytest.fixture
def store(tmp_path, monkeypatch):
    """A session directory and an empty memory - restart() empties it again."""
    monkeypatch.setenv("SESSION_DIR", str(tmp_path))
    monkeypatch.setattr(sessions, "_sessions", sessions.OrderedDict())
    return tmp_path


def _restart(monkeypatch) -> None:
    monkeypatch.setattr(sessions, "_sessions", sessions.OrderedDict())


def _in_combat() -> tuple[str, sessions.RunSession]:
    run = new_run(3)
    run.artifact_offer = run.kit_offer = None
    run.current_node_id = next(i for i, n in run.nodes.items() if n.type is NodeType.COMBAT)
    rng = random.Random(3)
    run_id = sessions.create_session(run, rng)
    session = sessions.get_session(run_id)
    session.combat = start_combat_node(run, rng)
    play_card(session.combat, 0, 0, run.player, rng)
    return run_id, session


def test_a_run_mid_fight_comes_back_and_rolls_the_same(store, monkeypatch) -> None:
    run_id, session = _in_combat()
    sessions.save_session(run_id, session)
    assert (store / f"{run_id}.json").is_file()
    # what the original would do next, on a copy of its rng
    twin = random.Random()
    twin.setstate(session.rng.getstate())
    expected = [twin.random() for _ in range(5)]
    run_before, combat_before = session.run, session.combat

    _restart(monkeypatch)
    loaded = sessions.get_session(run_id)

    assert loaded is not None and loaded is not session
    assert loaded.run == run_before
    assert loaded.combat == combat_before
    assert [loaded.rng.random() for _ in range(5)] == expected


def test_the_loaded_fight_plays_on_exactly_like_the_original(store, monkeypatch) -> None:
    run_id, session = _in_combat()
    sessions.save_session(run_id, session)
    original = session.combat.model_copy(deep=True)
    player = session.run.player.model_copy(deep=True)
    rng = random.Random()
    rng.setstate(session.rng.getstate())
    end_turn(original, player, rng)

    _restart(monkeypatch)
    loaded = sessions.get_session(run_id)
    end_turn(loaded.combat, loaded.run.player, loaded.rng)

    assert loaded.combat == original
    assert loaded.run.player.hp == player.hp


def test_every_answer_of_the_api_stores_the_run(store, monkeypatch) -> None:
    run = client.post("/runs", json={"seed": 5}).json()
    run_id = run["run_id"]
    assert (store / f"{run_id}.json").is_file()

    _restart(monkeypatch)
    again = client.get(f"/runs/{run_id}")

    assert again.status_code == 200
    assert again.json()["nodes"] == run["nodes"]
    assert again.json()["player"] == run["player"]


def test_a_broken_file_is_a_404_not_a_crash(store, monkeypatch) -> None:
    run_id = client.post("/runs", json={"seed": 5}).json()["run_id"]
    (store / f"{run_id}.json").write_text("{ not json", encoding="utf-8")
    _restart(monkeypatch)

    assert client.get(f"/runs/{run_id}").status_code == 404


def test_an_expired_run_is_deleted_on_disk_too(store, monkeypatch) -> None:
    monkeypatch.setattr(sessions, "SESSION_TTL_SECONDS", 60)
    clock = [1000.0]
    wall = [5000.0]
    monkeypatch.setattr(sessions, "_now", lambda: clock[0])
    monkeypatch.setattr(sessions, "_wall", lambda: wall[0])
    run_id, session = _in_combat()
    sessions.save_session(run_id, session)

    # in memory: expiry drops the file with the session
    clock[0] += 61
    assert sessions.get_session(run_id) is None
    assert not (store / f"{run_id}.json").exists()

    # only on disk (an earlier process): too old to load, and deleted
    clock[0] = 1000.0
    run_id, session = _in_combat()
    sessions.save_session(run_id, session)
    _restart(monkeypatch)
    wall[0] += 61
    assert sessions.get_session(run_id) is None
    assert not (store / f"{run_id}.json").exists()


def test_without_a_session_dir_nothing_touches_the_disk(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("SESSION_DIR", raising=False)
    monkeypatch.setattr(sessions, "_sessions", sessions.OrderedDict())
    monkeypatch.chdir(tmp_path)
    run_id, session = _in_combat()
    sessions.save_session(run_id, session)
    _restart(monkeypatch)

    assert sessions.get_session(run_id) is None
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("run_id", ["../evil", "x" * 32, "ABCDEF" + "0" * 26])
def test_only_real_run_ids_become_file_names(store, run_id) -> None:
    assert sessions.get_session(run_id) is None
    assert sessions._session_file(run_id) is None
