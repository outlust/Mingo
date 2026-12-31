"""Platform adapter contracts, without opening windows or touching the user's Mac."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


def test_panels_fit_monitors_with_negative_origins_and_reserved_menu_dock():
    from mingo.desktop.macos_shell import panel_rect
    area = (-1920, 40, 1920, 1000)
    assert panel_rect(area, 640, 300, "chat") == (-1280, 64, 640, 300)
    assert panel_rect(area, 140, 30, "island") == (-1030, 1004, 140, 30)
    x, y, w, h = panel_rect(area, 300, 620, "menu", (-10, 1040))
    assert x >= -1920 and y >= 40 and x+w <= 0 and y+h <= 1040
    x, y, w, h = panel_rect((0, 0, 400, 280), 640, 620, "chat")
    assert (w, h) == (384, 264)
    assert x >= 0 and y >= 0 and x+w <= 400 and y+h <= 280


def test_macos_uses_application_support_and_movies(monkeypatch, isolated_home):
    from mingo.core import config
    monkeypatch.delenv("MINGO_DATA_DIR")
    monkeypatch.setattr(config, "IS_MACOS", True)
    assert config.data_dir() == isolated_home / "Library/Application Support/Mingo"
    assert config.user_folders()["Video"] == isolated_home / "Movies"


def test_mac_file_open_and_reveal_use_argument_lists(monkeypatch, tmp_path):
    from mingo.desktop import macos_system
    launch = Mock()
    monkeypatch.setattr(macos_system.subprocess, "run", launch)
    path = tmp_path / 'documento con spazi;$(test).pdf'
    path.touch()
    macos_system.open_path(path)
    assert launch.call_args.args[0] == ["/usr/bin/open", str(path)]
    macos_system.open_path(path, reveal=True)
    assert launch.call_args.args[0] == ["/usr/bin/open", "-R", str(path)]


def test_mac_reading_uses_stdin_not_shell_or_command_options(monkeypatch):
    from mingo.desktop import macos_system
    proc = Mock()
    proc.poll.return_value = None
    launch = Mock(return_value=proc)
    monkeypatch.setattr(macos_system, "italian_man", lambda: [])
    monkeypatch.setattr(macos_system.subprocess, "Popen", launch)
    speaker = macos_system.MacSpeaker()
    assert speaker.say('--voice=bad `bad` $HOME')
    assert launch.call_args.args[0] == ["/usr/bin/say"]
    assert "shell" not in launch.call_args.kwargs
    proc.stdin.write.assert_called_once_with(b'--voice=bad `bad` $HOME')
    speaker.stop()
    proc.terminate.assert_called_once()


def test_macos_entry_point_does_not_enter_windows_desktop(monkeypatch):
    from mingo import app
    from mingo.desktop import macos_shell
    run = Mock()
    monkeypatch.setattr(app.sys, "platform", "darwin")
    monkeypatch.setattr(macos_shell, "run", run)
    a, s = object(), object()
    app._run_desktop(a, s, True)
    run.assert_called_once_with(a, s, True)
