# Come Mingo capisce una richiesta

La frase passa prima da regole scritte a mano, poi dal modello minuscolo (`mingo/understanding/classifier.py`, 1,3 MB, agisce solo se è sicuro); l'LLM (Qwen3 su llama.cpp, in locale) entra solo se nessuna regola la riconosce, e può scegliere solo tra 33 azioni.

```mermaid
flowchart TB
    Voce["Voce<br/>VAD, Whisper, pulizia"] --> Q
    Testo["Testo<br/>dalla chat"] --> Q
    Q{"Quiz in corso o «aprilo»?"} -- sì --> Subito["Risposta immediata<br/>voto al quiz, apre il file mostrato"]
    Q -- no --> Pulizia["Pulizia della frase<br/>riempitivi, «uai fai» → wifi, numeri"]
    Pulizia --> R{"Regola o guida?"}
    R -- sì --> Strumento["Strumento senza IA<br/>file, PC, meteo, guide"]
    R -- no --> M{"Modello minuscolo<br/>sicuro ≥ 0,95?"}
    M -- sì, azione non rischiosa --> Strumento
    M -- no --> L{"LLM presente?"}
    L -- no --> Scarica["«Intendi…?» con le 3 ipotesi del modello<br/>e pulsante «scarica l'IA»"]
    L -- sì --> LLM["LLM sceglie 1 di 33 azioni<br/>JSON vincolato, temperatura 0"]
    LLM --> V{"Azione valida?"}
    V -- no --> NonCapito["Non ho capito<br/>esempi di frasi"]
    V -- sì --> Esegue["Esegue l'azione"]
    style Strumento stroke-width:3px
```

Ogni ramo finisce con testo e pulsanti; nell'isola la risposta viene anche letta ad alta voce.

## Passo per passo

1. **Ingresso.** Chat → `POST /api/chat` → `Assistant.handle()`. Voce dalla chat → `/api/voice` → `listen()` → il testo torna alla chat. Voce dall'isola → `voice_turn()` → `handle(voice_mode=True)`.
2. **Audio** (`voice.py`). 16 kHz mono, blocchi da 100 ms. Silero VAD ≥ 0,5 e livello > 1,5 × rumore = sta parlando. Pause lunghe accorciate a 0,8 s, guadagno normalizzato. Chat: si ferma dopo 1,6 s di silenzio.
3. **Whisper** (`Whisper.transcribe`). `language=it`, `temperature=0`, beam 2 (isola) o 5, prompt con le parole di Mingo per guidare la grafia. `clean_transcript` toglie le frasi inventate dal silenzio («sottotitoli a cura di…», «grazie per la visione»).
4. **Quiz / seguito.** Se c'è un'interrogazione in corso la frase è una risposta. Se Mingo ha appena mostrato file e la frase ha al massimo 6 parole: «aprilo», «il secondo», «l'ultima».
5. **Pulizia** (`heard.fix`, `heard.swaps`, `router.clean`). Toglie «ehm», «per favore», parole ripetute; «daunload» → download, «u s b» → usb, «vetnola» → ventola, «cetca» → cerca; numeri scritti in lettere → cifre.
6. **Regole** (`router._route`), in ordine, vince la prima — vedi tabella sotto. Se nessuna risponde: le 65 guide «come si fa» (`HOWTO` dei pacchetti, provate da `howto.py` nell'ordine `howto.ORDER`).
7. **Modello minuscolo** (`Assistant._guess`, `mingo/understanding/classifier.py`). Parole → vettori statici → regressione logistica, in puro Python, circa 7 ms. Agisce solo con sicurezza ≥ 0,95 e mai sulle azioni rischiose (spegni, riavvia, sospendi, blocca, svuota cestino, Wi-Fi e Bluetooth spenti) né su quelle che chiedono un dettaglio (volume a un numero, quale app). Se non è sicuro, la risposta «Non ho capito» mostra le sue 3 ipotesi come pulsanti «Intendi…?» (`act_guess`). Prova e numeri: [piani/modelli-specifici.md](piani/modelli-specifici.md).
8. **LLM** (`Assistant._llm_route`). `llm.chat(LLM_SYSTEM, frase, max_tokens=120, temperature=0, schema=LLM_SCHEMA)` → `{"intent", "arg"}`. `intent_from_llm` valida: senza argomento utile → non capito; `fix_pc` ripassa da `problems.match` (o un id di `problems.for_ai()`); `write` con meno di 4 parole → `chat`.
9. **Esecuzione.** `do_<intent>` dell'Assistant → risposta `{text, blocks, kind}`.
10. **Voce in uscita** (`speech.py`). Toglie markdown e URL, massimo 400 caratteri. Piper «Paola» se presente, altrimenti la voce italiana di Windows.

I comandi dal telefono (ponte Drive, `cloud/bridge.py`) usano solo `router.route()` e solo `REMOTE_INTENTS`: **mai l'LLM**.

## Le regole, in ordine (`router.py`)

| # | Intent | Esempi |
| --- | --- | --- |
| 1 | `undo_last` | «annulla», «torna indietro» |
| 2 | saluti, grazie, come stai | «ciao mingo», «grazie mille» |
| 3 | `create_file` (`compose.py`) | «crea spesa.txt nei documenti e scrivi…» |
| 4 | `howto` lezione | «come faccio uno screenshot» |
| 5 | `pc_do` (`pcdo.py`) | «alza il volume», «spegni il pc tra un'ora», «quanta batteria ho» |
| 6 | `fix_pc` (`problems.py` + i `PROBLEMS` dei pacchetti) | «non mi va internet», «le cuffie non si sentono», «la stampante non stampa» |
| 7 | `type_here`, `spell` | «scrivimi Chanel», «come si scrive Chanel» |
| 8 | documenti | «correggi il documento aperto», «schematizza gli appunti», «correggimi mentre scrivo» |
| 9 | studio | «trascrivi la lezione», «interrogami», «cosa vuol dire entropia» |
| 10 | `help` | «cosa sai fare» |
| 11 | everyday | promemoria, timer, città, meteo, ora, conto alla rovescia, data, calcoli, conversioni |
| 12 | `send_to_phone`, `drive_upload` | «manda al telefono: …», «carica su drive la bolletta» |
| 13 | memoria | «ricorda che le fatture sono in…», «salva il sito…», «cosa sai di…», «dove ho messo…» |
| 14 | URL | «questo sito è sicuro? …», «riassumi www…», «apri www…» |
| 15 | `web_search` | «cerca su internet orari farmacia» |
| 16 | file e PC | doppioni, riordino, sicurezza, download, spazio, chiudi programma, PC lento |
| 17 | `correct_file`, `write` | «correggi il file relazione.docx», «rendilo più formale: …» |
| 18 | `find_file` | «trovami il pdf del contratto», «non trovo più il cedolino» |
| 19 | `howto` generico | qualsiasi domanda che corrisponde a una guida |

Fuori dal router: comandi di dettatura («a capo», «virgola», «fine dettatura») e correzione senza IA (`italian.tidy`: accenti → errori comuni → e/è, a/ha → refusi hunspell → maiuscole), usata di default (`ai_correction=False`).

## Dove si usa ancora l'LLM

| Dove | Scopo |
| --- | --- |
| `Assistant._llm_route` | scegliere l'azione (fallback) |
| `do_chat` del pacchetto `conversation` | risposta libera (160 token a voce, 400 in chat) |
| `everyday._fill_info` | riempire «scrivicelo tu» in un file nuovo |
| `recall_by_meaning` del pacchetto `memory` | ricordi per significato, se la ricerca per parole fallisce |
| `everyday.do_read_page` | riassunto di una pagina web |
| `organize._ask_ai` del pacchetto `files` | classificare i file che le parole chiave non riconoscono |
| `writing.rewrite` | riscrivere testo, Ctrl+Alt+C |
| `review.py` del pacchetto `documents` | correzione e schemi con IA (solo se `ai_correction` è attivo) |
| `packages/study` (era `tools/study.py`) | riassunto lezione, domande, voto, spiegazioni |
