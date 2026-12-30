"""Exercise actual Pygame click handling and the asynchronous AI response."""
import json
from pathlib import Path
import sys


def test_virtual_ui_clicks_and_ai_reply(monkeypatch, tmp_path):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    import pygame
    import app

    cfg = json.loads(Path(app.__file__).with_name("config.json").read_text())
    cfg.update(ai_seconds=.05, ai_depth=2, state_file="game.json")
    config = tmp_path / "config.json"
    config.write_text(json.dumps(cfg))
    saved = tmp_path / "game_virtual.json"
    screenshot = tmp_path / "board.png"
    monkeypatch.setattr(sys, "argv", ["app.py", "--skip-setup", "--config", str(config),
                                    "--frames", "150", "--screenshot", str(screenshot)])

    def no_uart(*args, **kwargs):
        raise AssertionError("Virtual mode must not open UART")

    monkeypatch.setattr(app, "SerialLink", no_uart)
    original_get = pygame.event.get
    clicked = False

    def events():
        nonlocal clicked
        pending = original_get()
        if not clicked:
            clicked = True
            width, height = pygame.display.get_surface().get_size()
            cell = max(30, min((height-100)//8, (width-340)//8))
            for row in (6, 4):  # e2 -> e4
                pending.append(pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                    button=1, pos=(40+4*cell+cell//2, 48+row*cell+cell//2)))
        elif saved.exists() and len(json.loads(saved.read_text())["moves"]) >= 2:
            pending.append(pygame.event.Event(pygame.QUIT))
        return pending

    monkeypatch.setattr(pygame.event, "get", events)
    app.main()
    state = json.loads(saved.read_text())
    assert len(state["moves"]) == 2
    assert state["moves"][0] == "e2e4"
    assert state["pending_ai"] is None
    assert screenshot.exists()
