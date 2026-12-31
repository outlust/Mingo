# Build, test e misure

## Build

`powershell -ExecutionPolicy Bypass -File packaging\build.ps1`

1. pip install e pytest.
2. Scarica le build CPU di `llama-server.exe`, `whisper-server.exe` ed eSpeak NG 1.52.0 (impronta SHA-256 controllata; programma a parte con le sue licenze accanto, perché è GPL-3).
3. Prepara `google_client.json` e `microsoft_client.json` dai secret (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `MICROSOFT_CLIENT_ID`): senza, Drive e calendari restano spenti.
4. Ricompila il bootloader di PyInstaller (meno falsi positivi antivirus).
5. PyInstaller (`mingo.spec`, cartella, niente UPX, llama e whisper in sottocartelle separate per le DLL) e Inno Setup (`mingo.iss`: per utente, senza admin, in `%LOCALAPPDATA%\Programs\Mingo`, avvio automatico opzionale, installa WebView2 se manca).

## CI (`.github/workflows/`)

- `build.yml`: pytest su Ubuntu con poche dipendenze, build su Windows, smoke test di server (`/api/status`, `/api/home`), desktop (nessun Traceback, barra agganciata) e appunti. Con un tag `v*` pubblica la release.
- I push su `dev/pietro` pubblicano `MingoSetup.exe` come prerelease `dev-pietro-<commit>`, dopo test e smoke test. Il download si trova in **Releases → Mingo — dev/pietro → Assets**. La prerelease non diventa la release stabile e non usa lo spazio degli artifact di Actions. Gli altri branch mantengono gli artifact.
- `build.ps1` interrompe la compilazione se installazione delle dipendenze, test, PyInstaller o Inno Setup falliscono.
- Un workflow per ogni benchmark e check, avviato a mano o quando il file cambia.

## Test e benchmark

| Script | Cosa misura | Uso |
| --- | --- | --- |
| `tests/` | pytest, anche su Windows: lì `tests/conftest.py` fa comportare Mingo come su Linux (`IS_WINDOWS` falso, processi, `os.startfile` e DLL finti), così nessun test preme pulsanti veri | `python -m pytest -q` |
| `packaging/brain_bench.py` | Modelli GGUF: avvio, token/s, RAM del processo, 14 casi di concetti, errori comuni (`BENCH_SPELL=1`) | `python packaging/brain_bench.py <llama-server> <model.gguf>...` |
| `packaging/intent_bench.py` | Router (e LLM); richiamo della memoria per significato (x/12) | `python packaging/intent_bench.py [llama-server model.gguf]` |
| `packaging/*_corpus.py` | Frasi sintetiche: intent 10k, voice 100k, heldout 300k, simple 300k, fixit 50k, skills 50k, create 50k. Stampano «SBAGLIATA» e «non capita» | `python packaging/<x>.py [n] [--show N] [--seed S]` |
| `packaging/italian_corpus.py` | Correzione italiana su Tatoeba; `train` genera `omofoni.json.gz` | `make`, `train`, `rules`, `languagetool`, `ai` |
| `packaging/voice_accuracy.py`, `voice_bench.py`, `vad_check.py`, `voice_scenarios.py` | WER e tempi Whisper, VAD con rumore, voce end-to-end | Windows reale |
| `packaging/make_word_tab.py` | Costruisce `mingo/packages/documents/word/Mingo.dotm`, la scheda «Mingo» di Word, da `ribbon.xml` e `mingo.bas`. Accende per un momento, in un Word nascosto suo, «Considera attendibile l'accesso al modello a oggetti dei progetti VBA» e lo rimette com'era | Windows con Word, dopo aver cambiato la scheda |
| `packaging/island_check.py`, `windows_check.py`, `fixit_check.py`, `live_check.py`, `outline_bench.py` | Isola, integrazioni Windows, riparazioni, servizi online, schemi | Windows reale |

## Modelli

| Modello | Disco | RAM | Risultato | Motore |
| --- | --- | --- | --- | --- |
| Qwen3-4B-Instruct-2507 Q4_K_M (large) | 2,4 GB | 4,6 GB (dichiarata) | 14/14 concetti, 20/21 errori | llama-server |
| Qwen3-1.7B Q4_K_M (small, default) | 1,1 GB | 2,4 GB (dichiarata) | 12/14 concetti | llama-server |
| Whisper medium Q5_0 | 540 MB | non misurata | meno errori, ~3× più lento | whisper-server |
| Whisper small Q5_1 | 190 MB | non misurata | — | whisper-server |
| Klein-TTS X1.5 Pro | 53 MB | 76 MB (190 di picco) | Marco: 3% di parole sbagliate su 80 frasi rilette da Parakeet (Paola: 7% su 40); prima parola dopo 0,4 s. Le miscele (`VOICES` in `speech.py`), su 24 frasi: Leo 1,4%, Fabio 2,9%, Dario 1,9%, Sandro 1,0%, Marco 1,0% | onnxruntime nel processo di Mingo + espeak-ng.exe, un processo per frase |
| Silero VAD | ~2 MB | trascurabile | — | silero-vad-lite |
| WeSpeaker ResNet34-LM | 26 MB | 65 MB | «chi parla è solo» (`voices.py`): lo dice 81 volte su 100 da vicino, 65 a 1 metro, 51 a 3 metri, 48 con rumore; lo dice a torto 1 volta su 100 quando parlano in due (5 se sono tutti e due a 3 metri). Se chi parla è vicino e l'altro è a 3 metri e ha detto una frase sola, sbaglia 37 volte su 100; dopo tre frasi 11. Giornate finte con 406 frasi vere di 18 persone, tagliate dall'orecchio vero | onnxruntime nel processo di Mingo, solo con `chime_in` acceso |

Scartati in `brain_bench`: Gemma 3n E2B (10/14), Llama 3.2 3B (11/14).

Manca una misura dell'app installata su un PC reale (tempi e RAM di picco): è nella lista «Da fare» del README.

## Dipendenze

Tutte bloccate in `requirements.txt`. Niente framework ML pesanti: il peso vero sono i binari inclusi (llama, whisper, espeak-ng) e i modelli scaricati al primo avvio. `requirements-dev.txt` aggiunge pytest e PyInstaller 6.22.3.
