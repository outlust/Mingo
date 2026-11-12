from pathlib import Path
from unittest.mock import Mock

import pytest
from mingo.assistant import Assistant
from mingo import config


def test_mac_opens_document_in_default_application(monkeypatch, tmp_path):
    import mingo.platforms as platforms
    monkeypatch.setattr(platforms.sys, 'platform', 'darwin')
    run = Mock()
    monkeypatch.setattr(platforms.subprocess, 'run', run)
    document = tmp_path / 'a file.txt'
    document.write_text('hello')
    Assistant().act_open_file(str(document))
    assert run.call_args.args[0] == ['/usr/bin/open', str(document)]


def test_mac_reveals_file_in_finder(monkeypatch, tmp_path):
    import mingo.platforms as platforms
    monkeypatch.setattr(platforms.sys, 'platform', 'darwin')
    run = Mock()
    monkeypatch.setattr(platforms.subprocess, 'run', run)
    document = tmp_path / 'file.txt'
    document.touch()
    Assistant().act_open_location(str(document))
    assert run.call_args.args[0] == ['/usr/bin/open', '-R', str(document)]


@pytest.mark.parametrize('name', ['danger.app', 'danger.command', 'danger.sh'])
def test_mac_executable_is_not_opened(name, tmp_path):
    target = tmp_path / name
    target.touch()
    with pytest.raises(PermissionError):
        Assistant().act_open_file(str(target))


def test_native_mac_window_does_not_resize_or_hide_on_blur():
    from mingo.macos import MacWindow
    window = Mock()
    shell = MacWindow(window)
    shell.resize(150)
    shell.blur_hide()
    window.resize.assert_not_called()
    window.hide.assert_not_called()
    shell.show(command='aiuto')
    window.show.assert_called_once()
    assert 'aiuto' in window.run_js.call_args.args[0]


def test_mac_speech_uses_stdin(monkeypatch):
    from mingo import speech
    monkeypatch.setattr(speech, 'IS_MACOS', True)
    proc = Mock()
    proc.poll.return_value = None
    launch = Mock(return_value=proc)
    monkeypatch.setattr(speech.subprocess, 'Popen', launch)
    speaker = speech.Speaker()
    assert speaker.say('Ciao; $(whoami)')
    assert launch.call_args.args[0] == ['/usr/bin/say']
    proc.stdin.write.assert_called_once_with('Ciao; $(whoami)')
    speaker.stop()
    proc.terminate.assert_called_once()
