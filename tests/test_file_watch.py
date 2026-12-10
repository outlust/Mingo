"""The index's watcher: Windows tells Mingo at once when a file is added, deleted, moved or changed."""
import time
from pathlib import Path

import pytest

from mingo.tools import files

pytest.importorskip("watchdog")


@pytest.fixture(autouse=True)
def polling_notifications(monkeypatch):
    # These contracts exercise the allowed polling fallback, independently of
    # native FSEvents/inotify availability and the Windows DLL test doubles.
    import watchdog.observers
    from watchdog.observers.polling import PollingObserver

    monkeypatch.setattr(watchdog.observers, "Observer", lambda: PollingObserver(timeout=0.1))


def _wait(check, seconds: float = 5.0) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.05)
    return False


def _paths(index) -> set[str]:
    with index._lock:
        return {r[0] for r in index.db.execute("SELECT path FROM files")}


@pytest.fixture
def watched(tmp_path):
    root = tmp_path / "Desktop"
    (root / "vecchia").mkdir(parents=True)
    (root / "vecchia" / "relazione.docx").write_text("x")
    index = files.FileIndex(lambda: [root], tmp_path / "index.db")
    index.build()
    assert index.watch(allow_polling=True)
    yield root, index
    index.stop_watching()


def test_added_changed_moved_and_deleted_files_are_in_at_once(watched):
    root, index = watched
    new = root / "appunti.txt"
    new.write_text("ciao")
    assert _wait(lambda: str(new) in _paths(index))
    assert index.search("appunti")[0]["name"] == "appunti.txt"

    new.write_text("ciao, molto più lungo di prima")
    assert _wait(lambda: index.db.execute("SELECT size FROM files WHERE path = ?", (str(new),)).fetchone()[0] > 4)

    moved = root / "vecchia" / "appunti scuola.txt"
    new.rename(moved)
    assert _wait(lambda: str(moved) in _paths(index) and str(new) not in _paths(index))

    moved.unlink()
    assert _wait(lambda: str(moved) not in _paths(index))


def test_a_folder_moved_renamed_or_deleted_takes_its_files_along(watched, tmp_path):
    root, index = watched
    old = root / "vecchia" / "relazione.docx"
    (root / "vecchia").rename(root / "lavoro")
    renamed = root / "lavoro" / "relazione.docx"
    assert _wait(lambda: str(renamed) in _paths(index) and str(old) not in _paths(index))

    outside = tmp_path / "fuori"  # a folder with files, moved in from elsewhere
    (outside / "sotto").mkdir(parents=True)
    (outside / "sotto" / "bolletta.pdf").write_text("x")
    outside.rename(root / "fuori")
    assert _wait(lambda: str(root / "fuori" / "sotto" / "bolletta.pdf") in _paths(index))

    import shutil
    shutil.rmtree(root / "lavoro")
    assert _wait(lambda: str(renamed) not in _paths(index))


def test_hidden_and_program_folders_stay_out(watched):
    root, index = watched
    (root / "node_modules").mkdir()
    (root / "node_modules" / "pacchetto.js").write_text("x")
    (root / "~$bozza.docx").write_text("x")
    (root / "visibile.txt").write_text("x")
    assert _wait(lambda: str(root / "visibile.txt") in _paths(index))
    assert not any("node_modules" in p or "~$" in p for p in _paths(index))


def test_watched_index_needs_a_full_scan_only_once_a_day(watched):
    _, index = watched
    index.last_build = time.time() - 7 * 3600
    assert not index.is_stale()  # 7 hours: unwatched it would scan again, watched it does not
    index.stop_watching()
    assert index.is_stale()


def test_never_polls_every_folder_without_windows_notifications(tmp_path):
    index = files.FileIndex(lambda: [tmp_path], tmp_path / "index.db")
    assert not index.watch() and not index.watching  # in the tests the notifications are faked away
