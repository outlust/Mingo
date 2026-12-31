# Architettura

Mingo è un assistente in italiano per Windows 10/11 che gira tutto in locale: niente abbonamenti, niente account, nessun LLM in cloud. È pensato per chi usa il PC per lavoro ma non è un esperto. Non ha una finestra principale: vive in un'«isola» in alto sullo schermo, oppure nella tray come ripiego.

Principio: **prima le regole, poi il modello**. Le frasi riconosciute dalle regole vanno subito allo strumento giusto; solo quelle non capite vanno all'LLM, che può scegliere solo tra le azioni dei pacchetti accesi (`catalog.available`), con risposta JSON vincolata.

## Cartelle

| Cartella / file | Cosa contiene |
| --- | --- |
| `mingo/app.py` | Avvio, istanza singola, cablaggio dei componenti |
| `mingo/desktop/server.py` | `MingoServer`: API HTTP locale su 127.0.0.1, porta casuale, token |
| `mingo/core/assistant.py` | `Assistant` (~730 righe): la macchina che smista richieste e pulsanti ai pacchetti, voce, isola, Annulla, impostazioni; `EventBus` |
| `mingo/understanding/router.py`, `heard.py` | Regole testo → `Intent`; pulizia del parlato |
| `mingo/understanding/asking.py`, `plain.py` | Il modo di chiedere riscritto come ordine e le frasi con più richieste; le parole di tutti i giorni in quelle di Mingo |
| `mingo/understanding/classifier.py`, `context.py`, `learned.py` | Modello minuscolo; la conversazione per «correggilo»; le scelte insegnate con «Intendi…?» (vedi [flusso-richiesta.md](flusso-richiesta.md)) |
| `mingo/engines/llm.py`, `engine.py` | Client di llama-server; `ManagedServer` che avvia e spegne i motori, `Download` con sha256 |
| `mingo/engines/machine.py`, `config.py` | Profilo hardware (`plan()`), modelli, percorsi, `Settings` |
| `mingo/audio/voice.py`, `speech.py` | Microfono + Silero VAD + Whisper; voce Supertonic 3 (quattro, le più naturali) o Klein-TTS (cinque), a scelta in `VOICES`, o SAPI |
| `mingo/audio/dictation.py`, `live.py` | Dettatura nel programma attivo; trascrizione dal vivo in Markdown |
| `mingo/audio/ambient.py` | «Ascolta sempre»: il microfono sempre aperto, le frasi dette nella stanza a chi le usa (pacchetto `everyday`); lascia il microfono a tutti gli altri |
| `mingo/audio/voices.py` | Chi parla a Mingo è solo? Un'impronta della voce per frase, solo in memoria, e chi altro usa il microfono o le casse adesso (Windows); solo con `chime_in` acceso |
| `mingo/packages/documents/office.py`, `textdocs.py` | Documento attivo (Word via COM) e correzione live |
| `mingo/desktop/shell.py`, `island_native.py`, `tray.py` | Finestre WebView2 (`Bar`, `Menu`, `Island`), isola Win32, tray |
| `mingo/desktop/appearance.py` | Aspetto scelto (colori, tema, dimensione, animazioni) e costume di Mingo durante le attività |
| `mingo/ui/` | Frontend HTML/JS: chat, menu, isola web, mascotte |
| `mingo/core/memory.py`, `actions.py` | Memoria Markdown (Obsidian); registro Annulla in SQLite |
| `mingo/engines/background.py`, `winsys.py` | Novità e lavori periodici; integrazioni Win32 |
| `mingo/tools/` | 13 strumenti, vedi [strumenti-e-cloud.md](strumenti-e-cloud.md) |
| `mingo/cloud/` | Google Drive e ponte verso il telefono |
| `packaging/` | Build, benchmark, corpora, vedi [build-e-test.md](build-e-test.md) |
| `tests/` | pytest |

## Componenti

```mermaid
flowchart TB
    Isola["Isola<br/>island_native.py, Win32"]
    Chat["Chat e menu<br/>WebView2, ui/"]
    Tray["Tray e scorciatoie<br/>Ctrl+Alt+M, D, C"]
    Server["MingoServer<br/>HTTP 127.0.0.1, token"]
    Assistant["Assistant<br/>chat, pulsanti, voce, isola"]
    BG["Background<br/>indice, salute, ponte"]
    Router["router + heard<br/>regole → intent"]
    Llama["llama-server<br/>LLM a richiesta"]
    Whisper["whisper-server<br/>voce → testo"]
    Klein["Supertonic 3 / Klein-TTS + espeak-ng<br/>testo → voce"]
    Tools["tools/<br/>21 strumenti"]
    Dati["Dati<br/>memoria, SQLite, Drive"]

    Tray -- apre --> Chat
    Chat -- "HTTP /api con token" --> Server
    Isola -- chiamata diretta --> Server
    Server --> Assistant
    BG --> Assistant
    Assistant --> Router
    Assistant --> Llama & Whisper & Klein & Tools & Dati
```

- Un solo processo Python con molti thread. llama-server e whisper-server sono processi figli su 127.0.0.1; espeak-ng parte per ogni frase da leggere e finisce subito. All'avvio Mingo chiude i suoi llama-server e whisper-server rimasti accesi da un crash o da una chiusura forzata (solo quelli nella sua cartella `bin`).
- L'LLM si spegne dopo 120 / 300 / 600 s di inattività (profilo leggero / medio / forte, `machine.py`); Whisper dopo al massimo 300 s.
- Le pagine web chiedono `?t=<token>`, le `/api/*` l'header `X-Mingo-Token`; Host ammesso solo 127.0.0.1 o localhost.
- La chat legge `/api/status` e `/api/events` a polling; l'isola nativa chiama `Assistant.island_view()` direttamente circa due volte al secondo.
- `Background` parte 2 minuti dopo l'avvio: indice ogni 6 h, salute ogni 5 min, riordino download ogni giorno, doppioni ogni 7 giorni, ponte Drive ogni 60 s. I lavori pesanti saltano se il PC è occupato o la batteria è sotto il 30%.

## Profilo hardware (`machine.py`)

| Condizione | Risultato |
| --- | --- |
| RAM < 7,5 GB o < 4 core | tier «leggero», Whisper small, LLM spento dopo 120 s |
| RAM ≥ 15 GB e ≥ 6 core | tier «forte», contesto 8192 |
| RAM ≥ 11,5 GB e ≥ 4 core | LLM large (Qwen3-4B), altrimenti small (Qwen3-1.7B) |
| RAM libera < RAM del modello + 1 GB | usa il small anche se è scelto il large (`llm.py`) |
| 3 risposte del large sotto 4 token/s | passa al small per sempre |
| 3 frasi vocali oltre 8 s | passa a Whisper small |

Thread dei motori: core − 1, dimezzati a batteria, massimo 8.

## Sequenza di avvio (`python -m mingo`)

1. Log in `%LOCALAPPDATA%\Mingo\mingo.log`, hook per le eccezioni dei thread.
2. Flag: `--server-only`, `--background` (avvio automatico), `--no-model`.
3. Istanza singola: se `instance.json` punta a un processo vivo, gli chiede di mostrare la chat ed esce.
4. Crea `Assistant` (impostazioni, memoria, registro, LLM e Whisper solo come oggetti, voce, Drive, indice file).
5. `start_background()`: svuota la quarantena vecchia (l'indice lo rifà il lavoro `index_refresh` del pacchetto files dopo 2 minuti, e i lavori pesanti aspettano 10 minuti dall'accensione del PC), sorveglianza download e ClickFix, promemoria.
6. Scarica in background i modelli mancanti (LLM solo se ci sono più di 5 GB liberi).
7. Avvia `MingoServer` e scrive `instance.json`.
8. Controlla WebView2 e lo installa se manca.
9. Crea chat e menu, poi l'isola nativa (ripiego: isola web, poi tray).
10. Avvia `Background`, il tracker della finestra in primo piano, le scorciatoie.
11. `webview.start()` sul thread principale: mostra l'isola, al primo avvio benvenuto e tutorial.
12. All'uscita ferma finestre, llama, whisper, guardie e cancella `instance.json`.
