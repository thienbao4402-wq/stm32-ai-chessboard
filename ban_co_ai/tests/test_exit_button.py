import sys
import pytest

@pytest.mark.parametrize("touch", [False, True])
def test_exit_button(monkeypatch,tmp_path,touch):
    monkeypatch.setenv("SDL_VIDEODRIVER","dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER","dummy")
    import pygame
    import app
    import json
    from pathlib import Path
    cfg=json.loads(Path(app.__file__).with_name("config.json").read_text())
    cfg["state_file"]="game.json"
    path=tmp_path/"config.json"
    path.write_text(json.dumps(cfg))
    monkeypatch.setattr(sys,"argv",["app.py", "--skip-setup","--virtual","--config",str(path),"--frames","3"])
    calls=[]
    def events():
        calls.append(1)
        w,h=pygame.display.get_surface().get_size()
        pos=(w-50,h-44)
        if touch:
            return [pygame.event.Event(pygame.FINGERDOWN,x=pos[0]/w,y=pos[1]/h)]
        return [pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1,pos=pos)]
    monkeypatch.setattr(pygame.event,"get",events)
    app.main()
    assert len(calls)==1
    assert (tmp_path/"game_virtual.json").exists()
    assert not pygame.get_init()
