# Dove è finito cosa

Aggiornata al 2026-11-19. Su `dev-marco` quasi tutti i file di `mingo/` sono stati spostati in cartelle (`core`, `understanding`, `engines`, `audio`, `desktop`, `packages/*`). Chi lavora ancora con i percorsi di `main` (prima del merge) trova qui il percorso nuovo di ogni modulo.

Cosa **non** si è spostato:

- `mingo/ui/` (HTML, JS, CSS, mascotte, `skins/`, `appearance.css`, `appearance.js`): stessa cartella di prima.
- `mingo/app.py`, `mingo/__main__.py`, `mingo/cloud/`, `mingo/tools/` (tranne i file elencati sotto), `packaging/`, `tests/`.
- Mingo si avvia sempre dalla cartella principale del repo con `python -m mingo` (`python -m mingo --server-only` per il solo server).

| Prima (`main`) | Adesso (`dev-marco`) |
| --- | --- |
| `mingo/assistant.py` | `mingo/core/assistant.py` (il nucleo: `handle`, `act`, impostazioni, isola) + i `do_<intent>` e `act_<azione>` nei pacchetti `mingo/packages/*/__init__.py` |
| `mingo/router.py` | `mingo/understanding/router.py` |
| `mingo/heard.py` | `mingo/understanding/heard.py` |
| `mingo/problemi.py` (solo su `dev-marco`, mai su `main`) | `mingo/understanding/problems.py` |
| `mingo/tools/pcguide.py` | tolto: l'elenco dei problemi viene dai `PROBLEMS` dei pacchetti (`problems.for_ai()` in `mingo/understanding/problems.py`) |
| `mingo/actions.py` | `mingo/core/actions.py` |
| `mingo/config.py` | `mingo/core/config.py` |
| `mingo/memory.py` | `mingo/core/memory.py` |
| `mingo/engine.py` | `mingo/engines/engine.py` |
| `mingo/llm.py` | `mingo/engines/llm.py` |
| `mingo/machine.py` | `mingo/engines/machine.py` |
| `mingo/background.py` | `mingo/engines/background.py` |
| `mingo/voice.py` | `mingo/audio/voice.py` |
| `mingo/speech.py` | `mingo/audio/speech.py` |
| `mingo/dictation.py` | `mingo/audio/dictation.py` |
| `mingo/live.py` | `mingo/audio/live.py` |
| `mingo/server.py` | `mingo/desktop/server.py` |
| `mingo/shell.py` | `mingo/desktop/shell.py` |
| `mingo/island_native.py` | `mingo/desktop/island_native.py` |
| `mingo/appearance.py` | `mingo/desktop/appearance.py` |
| `mingo/tray.py` | `mingo/desktop/tray.py` |
| `mingo/winsys.py` | `mingo/desktop/winsys.py` |
| `mingo/office.py` | `mingo/packages/documents/office.py` |
| `mingo/textdocs.py` | `mingo/packages/documents/textdocs.py` |
| `mingo/tools/review.py` | `mingo/packages/documents/review.py` |
| `mingo/tools/compose.py` | `mingo/packages/everyday/compose.py` |
| `mingo/tools/everyday.py` | `mingo/packages/everyday/everyday.py` |
| `mingo/tools/organize.py` | `mingo/packages/files/organize.py` |
| `mingo/tools/winsearch.py` | `mingo/packages/files/winsearch.py` |
| `mingo/tools/clickfix.py` | `mingo/packages/security/windows.py` (le funzioni degli appunti in `mingo/desktop/winsys.py`) |
| `mingo/tools/study.py` | `mingo/packages/study/__init__.py` |
| `tests/test_notebook.py` | `tests/test_assistant.py` |

Gli import cambiano allo stesso modo: per esempio `from mingo.assistant import Assistant` diventa `from mingo.core.assistant import Assistant`, `from mingo.server import MingoServer` diventa `from mingo.desktop.server import MingoServer`, `from mingo import appearance` diventa `from mingo.desktop import appearance`. Un `do_<intent>` che stava in `Assistant` si trova con `Assistant().handler("<intent>")`.

Per rifare l'elenco dei file spostati: `git diff -M --name-status --diff-filter=R origin/main dev-marco` (i file divisi o riscritti, come `assistant.py`, non compaiono: sono in questa tabella).
