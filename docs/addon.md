# Script se c'è, risposta con le note se non c'è

Aggiornato al 2026-11-25. L'idea delle note (add-on) viene da [rottingAi-studio](https://github.com/dexRand/rottingAi-studio): un solo modello sempre uguale, che diventa "specialista" per una richiesta grazie a poche righe di istruzioni scelte senza IA.

```
frase ──► regole / guide / modello minuscolo / IA scelgono dal CATALOGO
              │
              ├─ c'è uno script ──► lo esegue in un colpo
              │
              └─ nessuno script (`chat`) ──► note scelte a parole chiave ──► IA + 1-2 note ──► risposta
```

## 1. Il catalogo (`mingo/understanding/catalog.py`)

L'elenco di quello che Mingo **sa fare**, scritto una volta: per ogni azione l'id e una frase su cosa fa. L'IA non legge mai il codice: legge questo elenco e sceglie un id (JSON vincolato). Il prompt e lo schema si costruiscono dal catalogo **con i soli pacchetti accesi** (`catalog.available`): un pacchetto spento toglie le sue azioni, l'IA non può sceglierle.

Un pacchetto aggiunge le sue azioni senza toccare il nucleo, con `SKILLS` nel suo `__init__.py`:

```python
SKILLS = [{"id": "send_invoice", "does": "mandare una fattura per mail", "arg": "client"}]

def do_send_invoice(core, client: str) -> dict: ...
```

`does` è quello che legge l'IA (parole di tutti i giorni); `arg` è il parametro di `do_<id>` che riceve la parte importante della richiesta. Con tutti i pacchetti accesi il prompt è identico a quello di prima (`router.LLM_SYSTEM`, controllato dallo snapshot).

## 2. Le note (`mingo/addons/`, `mingo/understanding/addons.py`)

Quando nessuna azione fa quello che si chiede (`chat`), l'IA risponde a parole. Prima di rispondere riceve le note che servono, scelte con le parole chiave di `mingo/addons/registry.toml`:

| Nota | Per | Esempi |
| --- | --- | --- |
| `excel` | Excel in italiano: nomi delle funzioni (CERCA.VERT, SOMMA.SE…), il `;`, i menu veri | «come faccio un cerca.vert tra due fogli?» |
| `email` | Outlook classico e nuovo, Gmail: risposte automatiche, firma, richiamare, CC/CCN | «come metto la risposta automatica su outlook» |
| `scrittura` | mail e lettere di lavoro: struttura, saluti, tono, mai dati inventati | «scrivimi una mail per sollecitare un pagamento» |
| `personale` | ufficio del personale (HR): ferie, colloqui, assunzioni, privacy, CCNL | «mail di benvenuto per un nuovo assunto» |

Regole (come in rottingAi):

- **Soglia**: 1 parola chiave = nota data; nessuna = nessuna nota, l'IA risponde normalmente.
- **Sicuro** (2+ parole chiave) e nessuna regola ha capito: si salta la scelta dell'azione e si va dritti alla risposta. **Una chiamata all'IA invece di due.**
- **Storico**: si leggono le ultime 3 richieste; quelle vecchie contano meno, così un argomento nuovo vince. Un seguito corto senza parole chiave («e se non trova niente?») eredita l'argomento.
- **Budget**: al massimo 1300 token di note per risposta (i PC da 8 GB hanno 4096 token di contesto): due note ci stanno sempre.
- **Cache**: il prompt di sistema della chat non cambia mai; note, data, ora e città vanno nel messaggio dell'utente. llama-server tiene il prompt di sistema già calcolato fra una richiesta e l'altra.

Le note sono in inglese apposta (meno token, il modello piccolo segue meglio le istruzioni); Mingo risponde in italiano.

**Aggiungere una nota**: un file `.md` in `mingo/addons/` (finisce con come rispondere: «How to answer…») e una voce in `registry.toml`, poi `python -m pytest tests/test_addons.py`. Mettere solo fatti verificati: la nota serve proprio a non far inventare il modello.

## 3. Cosa manca: `senza_script.jsonl`

Ogni richiesta che arriva a `chat` viene annotata, **solo sul PC**, in `senza_script.jsonl` nella cartella dati di Mingo (ora, testo fino a 300 caratteri, note usate; oltre 200 KB si tiene la metà più recente). Dice al team quali script conviene scrivere dopo.

## 4. Scrivere un testo nuovo non è riscriverlo

«Scrivimi una mail formale per…», «preparami una lettera di disdetta…» vanno a `chat` con la nota `scrittura` (regola `COMPOSE` del pacchetto `documents`), non all'editor «incolla qui il testo», che resta per «rendi più formale: …».
