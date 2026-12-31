# Strumenti e cloud

Quasi tutti gli strumenti sono codice deterministico; quelli segnati **IA** usano l'LLM.

## `mingo/tools/`

| Modulo | Cosa fa | Esempio |
| --- | --- | --- |
| `fixit.py` | Le pagine delle impostazioni di Windows e gli attrezzi di Windows che i controlli dei pacchetti usano (radio Wi-Fi e Bluetooth, comandi senza diritti di amministratore); i problemi sono nei `PROBLEMS` dei pacchetti e li riconosce `understanding/problems.py` | «non mi va internet» |
| `howto.py` | Il motore delle 65 risposte «come faccio…» scritte a mano: le risposte sono nei `HOWTO` dei pacchetti, l'ordine in cui si provano è `howto.ORDER` | «come faccio uno screenshot?» |
| `pcdo.py` | Il motore delle azioni sul PC (`match`, l'ordine `ORDER`) e gli attrezzi di Windows per farle (screenshot, tema, blocco, spegnimento, cestino, app, batteria, IP); le azioni e le loro risposte sono negli `ACTIONS` e negli `act_` dei pacchetti, che chiedono conferma per ciò che non si annulla | «alza il volume» |
| `everyday.py` | Ora, date, feste, conti alla rovescia, calcoli, conversioni, meteo (Open-Meteo), timer | «quanti giorni mancano a Natale?» |
| `files.py` | Indice SQLite, cartelle consentite, doppioni, quarantena 30 giorni, piani con Annulla, report spazio | «trova i file doppi» |
| `finder.py` | Ricerca a parole libere: plurali, refusi, sinonimi (luce → enel), mesi e anni | «la bolletta della luce di marzo» |
| `packages/files/winsearch.py` (era in `tools/`) | Indice di Windows Search per contenuto | «il documento che parla del preventivo» |
| `packages/files/organize.py` (era in `tools/`) | Riordino per argomento: nome, contenuto, poi **IA** per gli incerti | «metti in ordine i download» |
| `system.py` | Processi pesanti, chiusura programmi, avvio, temporanei, prestazioni | «il pc è lento» |
| `security.py` | Siti sosia (Levenshtein), file scaricati (Zone.Identifier, Defender), `DownloadGuard` | «è sicuro poste-ita1iane.com?» |
| `packages/security/windows.py` (era `clickfix.py`) | `ClipboardGuard` sostituisce i comandi pericolosi negli appunti; `CommandSentinel` li blocca da Esegui/Terminale | automatico |
| `italian.py` | Correzione senza IA: errori comuni, accenti, omofoni, hunspell | prima passata di «correggi» |
| `docfix.py` | Correzioni dentro .docx/.odt/.pptx/.md/.txt mantenendo la formattazione | «correggi il file relazione» |
| `compose.py` | Crea un file con nome, cartella e testo dettato | «crea spesa.txt nei documenti» |
| `packages/documents/review.py` (era in `tools/`) | Correzione, modalità live, «schematizza» con **IA**; i concetti sbagliati vengono segnalati, mai cambiati | «correggi il file aperto» |
| `writing.py` | Riscrittura con **IA** e diff HTML | «rendi più formale questo testo» |
| `packages/study` (era `study.py`) | Riassunti, domande, voti, spiegazioni con **IA**, a blocchi di ~3000 parole | «interrogami» |
| `browser.py` | Apre siti, motore del browser predefinito, scarica il testo di una pagina (max 3 MB) | «riassumi https://…» |
| `ocr.py` | OCR di Windows (winrt), offline | scontrini durante il riordino |
| `textract.py` | Prime righe dei documenti, anche con OCR | usato da riordino e ricerca |

## `mingo/cloud/` (Google Drive e calendari; le richieste e i pulsanti sono nei pacchetti `phone` ed `everyday`)

- **Accesso:** OAuth per app desktop con PKCE, redirect su `127.0.0.1`. Permessi solo `drive.file` e `drive.appdata`. Client generato in build dai secret `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`.
- **Token:** `google_token.bin`, cifrato con DPAPI per l'utente Windows. La disconnessione lo revoca presso Google.
- **Drive:** cartella «Mingo», upload riprendibile a pezzi da 8 MB.
- **Ponte** (`bridge.py`): messaggi JSON mai modificati `msg_<ts>_<device>_<uuid>.json` nella cartella nascosta `appDataFolder`; tipi `task`, `note`, `memory`, `reply`; polling ogni 60 s (il lavoro `drive_bridge` del pacchetto `phone`, solo a pacchetto acceso); una volta al giorno cancella i propri messaggi più vecchi di 7 giorni (l'ora dell'ultima pulizia è in `bridge.json`).
- **Comandi remoti:** solo `REMOTE_INTENTS` (ricerca, memoria, controlli, `drive_upload`), solo regole, mai LLM.
- **Calendario Google** (`GoogleCalendar` in `google.py`): stesso client OAuth di Drive ma accesso e token suoi (`google_calendar_token.bin`), permesso solo `calendar.events.owned`, solo il calendario principale. Orari RFC 3339 con il fuso del PC, avviso come promemoria `popup`.
- **Outlook** (`microsoft.py`): `MicrosoftAccount` riusa il flusso di `GoogleAccount` (PKCE, pagina di ritorno su `http://localhost`) verso `login.microsoftonline.com/common`, app pubblica senza secret (`MICROSOFT_CLIENT_ID`), permessi `Calendars.ReadWrite` e `offline_access`, token `microsoft_token.bin` (Microsoft non ha un indirizzo per revocarlo: scollegando si cancella). `OutlookCalendar` usa Microsoft Graph con il fuso di Windows (`Prefer: outlook.timezone`).

### Cosa esce dal PC

- Su Drive: file caricati, note, risposte ai comandi remoti (anche elenchi di file con percorso).
- Con un calendario collegato: titolo, giorno, ora e avviso degli appuntamenti detti, verso Google Calendar o Microsoft Graph; Mingo legge gli appuntamenti dei prossimi giorni per gli avvisi.
- Con «Ascolta sempre» acceso **niente di quello che si dice nella stanza**: audio e parole restano nella memoria del PC (le parole due minuti) e non vanno né su internet né su disco né nel log. Un appuntamento sentito diventa come uno chiesto a parole, e può andare nel calendario collegato, solo dopo il «Sì». Prima di chiedere Mingo guarda se c'è già, e dal calendario collegato legge sempre gli stessi tre mesi: la richiesta non dice il giorno di cui si è parlato.
- Con acceso anche «Risponde alle domande che fai ad alta voce» (`chime_in`, spento di solito) esce **una cosa sola di quelle dette nella stanza**: la domanda generale detta da chi è solo («quanto è alto il Monte Bianco?»), verso DuckDuckGo, senza quello che ci stava intorno. Prima passa le regole e l'IA del PC (`aloud.py`), e mentre la cerca si legge nell'isola. Le domande su cose o persone della casa non escono. Per sapere se chi parla è solo Mingo tiene un'impronta delle voci sentite (`audio/voices.py`): solo in memoria, finché ascolta, mai su disco né fuori dal PC.
- Le domande che Mingo cerca su internet (quelle sul mondo dette alla chat, e «cerca su internet…»): solo la domanda verso DuckDuckGo, senza i nomi della persona e dei suoi cari, codici, password, indirizzi email, il suo telefono, la targa e il giorno di nascita (`web.outgoing`; restano se è lei a dire «cerca su internet…»); si spegne con «Cerca su internet le risposte alle domande» (Conversazione).
- Fuori da Drive: nome della città verso Open-Meteo, URL chieste dall'utente, un ping a `msftconnecttest.com` (`fixit.py`), download dei modelli da Hugging Face.

### Punti aperti

- Un messaggio `memory` da remoto scrive direttamente nella memoria locale, senza conferma.
- `drive_upload` da remoto carica il primo file indicizzato che corrisponde alla ricerca, qualunque esso sia.
