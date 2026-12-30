"""Exercise real UI events, saved choices and asynchronous search ownership."""
from concurrent.futures import Future
import json
from pathlib import Path
import sys

import chess
import pytest

from ai import SearchResult
from game import Game
from game_setup import GameSetup, TIME_CHOICES
from virtual_game import VirtualGame


def configure(monkeypatch, tmp_path, *args):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    import app
    import pygame
    cfg = json.loads(Path(app.__file__).with_name("config.json").read_text(encoding="utf-8"))
    cfg.update(ai_seconds=.05, ai_depth=2, state_file="game.json")
    config = tmp_path / "config.json"
    config.write_text(json.dumps(cfg))
    monkeypatch.setattr(sys, "argv", ["app.py", "--config", str(config), "--frames", "90", *args])
    return app, pygame, tmp_path / "game_virtual.json"


def menu_click(pygame, key, touch=False):
    size = pygame.display.get_surface().get_size()
    _, controls = GameSetup().layout(size)
    x, y = controls[key].center
    if touch:
        return pygame.event.Event(pygame.FINGERDOWN, x=x/size[0], y=y/size[1])
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(x,y))


@pytest.mark.parametrize("human,touch", [(True,False), (False,False), (True,True), (False,True)])
def test_menu_choice_controls_first_move_and_saves_clock(monkeypatch, tmp_path, human, touch):
    app, pygame, saved = configure(monkeypatch, tmp_path)
    frames = 0

    def events():
        nonlocal frames
        frames += 1
        if frames == 1:
            return [menu_click(pygame, "white" if human else "black", touch),
                    menu_click(pygame, 5, touch), menu_click(pygame, "start", touch)]
        if saved.exists():
            data = json.loads(saved.read_text())
            if (human and frames > 4) or (not human and data["moves"]):
                return [pygame.event.Event(pygame.QUIT)]
        return []

    monkeypatch.setattr(pygame.event, "get", events)
    app.main()
    data = json.loads(saved.read_text())
    assert data["human_color"] == ("white" if human else "black")
    assert data["clock"]["initial_seconds"] == 300
    assert 0 < data["clock"]["white_seconds"] < 300
    assert len(data["moves"]) == (0 if human else 1)
    if human: assert data["clock"]["black_seconds"] == 300


def test_startup_menu_does_not_create_or_replace_game(monkeypatch, tmp_path):
    app, pygame, saved = configure(monkeypatch, tmp_path)
    monkeypatch.setattr(pygame.event, "get", lambda: [pygame.event.Event(pygame.QUIT)])
    app.main()
    assert not saved.exists()
    saved.write_text("broken original save")
    app.main()
    assert saved.read_text() == "broken original save"


def test_menu_pause_resume_preserves_time_and_position(monkeypatch, tmp_path):
    app, pygame, saved = configure(monkeypatch, tmp_path, "--skip-setup")
    captured = []

    class ObservedGame(VirtualGame):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            captured.append(self)

    monkeypatch.setattr(app, "VirtualGame", ObservedGame)
    frames = 0
    paused = None

    def events():
        nonlocal frames, paused
        frames += 1
        game = captured[-1]
        if frames == 3: return [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F2)]
        if frames == 4:
            paused = game.clock.remaining.copy()
        if 4 <= frames <= 9:
            assert game.clock.active is None
            assert game.clock.remaining == paused
        if frames == 9: return [menu_click(pygame, "back")]
        if frames == 12:
            assert game.clock.active is chess.WHITE
            assert game.clock.remaining[True] < paused[True]
            return [pygame.event.Event(pygame.QUIT)]
        return []

    monkeypatch.setattr(pygame.event, "get", events)
    app.main()
    assert len(captured) == 2  # Placeholder + started game; resume never replaces it.
    assert not json.loads(saved.read_text())["moves"]


class ControlledExecutor:
    def __init__(self, **kwargs):
        self.jobs = []

    def submit(self, fn, *args):
        future = Future()
        self.jobs.append((future, fn, args))
        return future

    def shutdown(self, **kwargs):
        pass


def test_old_ai_result_cannot_enter_new_game(monkeypatch, tmp_path):
    app, pygame, saved = configure(monkeypatch, tmp_path, "--skip-setup", "--human-color", "black")
    pool = ControlledExecutor()
    monkeypatch.setattr(app, "ThreadPoolExecutor", lambda **kwargs: pool)
    frames = 0

    def events():
        nonlocal frames
        frames += 1
        if frames == 2:
            assert len(pool.jobs) == 1
            return [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F2)]
        if frames == 3:
            assert pool.jobs[0][1].__self__.cancel_event.is_set()
            return [menu_click(pygame, "start")]
        if frames == 4:
            pool.jobs[0][0].set_result(SearchResult("e2e4", 0, 1, 1, .01))
        if frames == 6:
            assert len(pool.jobs) == 2
            assert not json.loads(saved.read_text())["moves"]
            return [pygame.event.Event(pygame.QUIT)]
        return []

    monkeypatch.setattr(pygame.event, "get", events)
    app.main()
    assert not json.loads(saved.read_text())["moves"]


def test_short_clock_caps_ai_budget_and_rejects_result_after_flag(monkeypatch, tmp_path):
    app, pygame, saved = configure(monkeypatch, tmp_path, "--skip-setup", "--human-color", "black", "--minutes", ".003")
    # 0.18 seconds remaining; configured AI normally has 2 seconds.
    config = tmp_path / "config.json"
    cfg = json.loads(config.read_text())
    cfg["ai_seconds"] = 2
    config.write_text(json.dumps(cfg))
    pool = ControlledExecutor()
    monkeypatch.setattr(app, "ThreadPoolExecutor", lambda **kwargs: pool)
    frames = 0

    def events():
        nonlocal frames
        frames += 1
        if frames == 12:
            assert len(pool.jobs) == 1
            assert .02 <= pool.jobs[0][1].__self__.seconds <= .13
            assert pool.jobs[0][1].__self__.cancel_event.is_set()
            pool.jobs[0][0].set_result(SearchResult("e2e4", 0, 1, 1, .01))
        if frames == 14: return [pygame.event.Event(pygame.QUIT)]
        return []

    monkeypatch.setattr(pygame.event, "get", events)
    app.main()
    state = json.loads(saved.read_text())
    assert state["clock"]["flagged"] == "white"
    assert not state["moves"]


@pytest.mark.parametrize("size", [(800,480), (1180,800), (1280,720)])
def test_all_setup_choices_fit_and_can_be_selected(size):
    setup = GameSetup()
    panel, controls = setup.layout(size)
    for key, rect in controls.items():
        assert panel.contains(rect)
        assert all(not rect.colliderect(other) for k, other in controls.items() if k != key)
    for minutes in TIME_CHOICES:
        setup.click(controls[minutes].center, size)
        assert setup.minutes == minutes


def test_small_screen_can_confirm_second_ambiguous_hall_capture(monkeypatch, tmp_path):
    app, pygame, _ = configure(monkeypatch, tmp_path, "--demo", "--skip-setup")
    config = tmp_path / "config.json"
    cfg = json.loads(config.read_text())
    cfg["move_settle_seconds"] = 0
    config.write_text(json.dumps(cfg))
    saved = tmp_path / "game.json"
    board = chess.Board("4k3/8/8/3p1p2/4P3/8/8/4K3 w - - 0 1")
    Game(state_path=saved, board=board, clock_seconds=300).save()
    original_mode = pygame.display.set_mode
    monkeypatch.setattr(pygame.display,"set_mode",lambda size,flags: original_mode((800,480),flags))
    pool = ControlledExecutor()
    monkeypatch.setattr(app,"ThreadPoolExecutor",lambda **kwargs: pool)
    frames = 0

    def events():
        nonlocal frames
        frames += 1
        def touch(x,y):
            return pygame.event.Event(pygame.FINGERDOWN,x=x/800,y=y/480)
        if frames == 2: return [touch(40+4*47+23,48+4*47+23)]  # Lift e4.
        if frames == 4:
            pygame.image.save(pygame.display.get_surface(),str(tmp_path/"ambiguous_small.png"))
            return [touch(762,264), touch(600,330)]  # Next candidate, then confirm.
        if frames == 5: return [pygame.event.Event(pygame.QUIT)]
        return []

    monkeypatch.setattr(pygame.event,"get",events)
    app.main()
    state = json.loads(saved.read_text())
    # python-chess generates e4f5 first and e4d5 second in this position.
    assert state["moves"][0] == "e4d5"
    assert state["clock"]["white_seconds"] < 300
