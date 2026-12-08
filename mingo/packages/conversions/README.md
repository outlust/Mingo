# Conversioni di file

## Cosa fa

Converte un file in un altro formato quando lo chiedi a parole: «converti il contratto in pdf», «trasforma clienti.csv in xml». Il file originale **non si tocca mai**: il risultato è un file nuovo nella stessa cartella, con lo stesso nome e l'estensione nuova (se esiste già, «nome (1).pdf»).

Chi fa ogni passaggio (`engine.py`), scegliendo il più fedele che c'è sul PC:

| Famiglia | Formati | Con |
| --- | --- | --- |
| Documenti | Word (.docx, .doc), .odt, .rtf, .txt, .html, **PDF** (anche PDF → Word) | Word; senza Word LibreOffice; da PDF e da .docx a testo, e da testo a Word, anche senza programmi |
| Fogli | Excel (.xlsx, .xls), .ods, .csv, PDF | Excel; senza Excel LibreOffice |
| Presentazioni | PowerPoint (.pptx, .ppt), .odp, PDF | PowerPoint; senza PowerPoint LibreOffice |
| Dati | CSV, TSV, JSON, XML fra loro | Python (`data.py`), sempre |
| Immagini | PNG, JPG, BMP, GIF, TIFF, WEBP, ICO fra loro, e immagine → PDF | Pillow, sempre |

Se non c'è un passaggio diretto, i passaggi si concatenano (al massimo 3): Excel → CSV → XML. Office lavora in un'istanza **nuova e nascosta** (`DispatchEx`): le finestre che hai aperto non si toccano; se un Office avviato da Mingo resta aperto dopo un errore, Mingo chiude **solo quello**.

Dati: un CSV diventa una lista di righe (JSON) o `<righe><riga>…` (XML); il separatore si indovina (`;` di Excel italiano, `,`, tab). In JSON una colonna diventa numerica solo se **tutti** i valori sono numeri e leggerli non può cambiarli: «1.200» (milleduecento o uno virgola due?) e i codici con zeri davanti («00123») restano testo. I CSV scritti da Mingo hanno `;` e UTF-8 con BOM: Excel in Italia li apre giusti, accenti compresi.

## Frasi che capisce

- «converti il contratto in pdf», «mi serve il preventivo in pdf per favore»
- «modifica questo word in pdf», «fai diventare questo word un pdf» (senza nome: i file di quel tipo cambiati per ultimi)
- «trasforma clienti.csv in xml», «converti il csv clienti in json»
- «salva il foglio excel budget come csv», «converti questo excel in csv»
- «trasformami le slide della riunione in pdf», «converti la foto della carta d'identità in pdf»
- il formato prima del file: «converti in pdf la tesina», «fammi il pdf della relazione», «da word a pdf il file relazione»

## Frasi che NON deve prendere

- «converti 10 miglia in km» (unità di misura: pacchetto `everyday`)
- «come faccio a convertire un word in pdf» (la guida «come si fa»)
- «stampa in pdf il contratto» (la stampa), «crea un file pdf…» (un file nuovo: `create_file`)
- «cambia la lingua in inglese», «rendi il testo più formale»
- «fammi un pdf» (nessun file nominato)
- «voglio il pdf della bolletta» (un file da trovare: «fammi/crea il pdf di…» solo per il pdf), «fai una foto dello schermo»

## Regole e posizione in RULES

`rule_convert_file`, subito dopo `devices.rule_print` e prima delle regole di `documents`: un verbo (converti, trasforma, cambia, modifica, fai diventare, salva, esporta, mi serve…), poi cosa, poi `in|a|come|un` e **un formato alla fine della frase** (`FORMATS`); oppure il formato prima del file (`CONVERT_TO_FIRST`: «converti in pdf …», «fammi il pdf di …», «da word a pdf …»). Senza un formato non scatta mai: «converti 10 miglia in km» resta all'`everyday`.

## Intent e pulsanti

| Intent / pulsante | Argomenti | Cosa fa |
| --- | --- | --- |
| `convert_file` | `query`, `to`, `kinds` (o `text` dal ripiego IA) | un solo file trovato (o il nome esatto): lo converte subito; più file: «Quale file converto in PDF?» |
| `convert_file` (pulsante) | `path`, `to` | converte quel file |

Dopo la conversione: «Apri il file» (`open_file`) e «Apri la cartella» (`open_folder`) del pacchetto `files`.

## Uso dell'IA

Nessuno per convertire. Il ripiego IA può scegliere `convert_file` dal catalogo (`SKILLS`), con la richiesta intera in `text`.

## Strumenti offerti

Nessuno.

## Strumenti usati

Nessuno. Usa gli attrezzi comuni `mingo.tools.files` (`is_allowed`, `core.index.search`, `core.index.recent`) e `mingo.tools.docfix` (testo dei PDF, Word semplice).

## Impostazioni e lavori automatici

Nessuno.

## Novità ed eventi

Nessuno.

## Cosa si può annullare

Niente da annullare: l'originale non cambia e il risultato è un file nuovo (si può cancellare a mano).

## Telefono

No: dal telefono non si convertono file.

## Test, corpus e check su Windows

`tests/test_conversions.py`: le frasi, i dati (CSV/JSON/XML, numeri italiani), le immagini, la scelta dei passaggi con e senza Office, il flusso nella chat (Office lì è finto). Con Word, Excel e PowerPoint veri, su Windows: `python packaging/conversions_check.py` (converte file veri, controlla che si aprano e che nessun Office nascosto resti acceso).

## Limiti noti

- Non converte audio e video (servirebbe ffmpeg), né da PDF a immagine, né file CAD, ebook o archivi.
- Da PDF a Word: Word ricostruisce l'impaginazione, ma tabelle e colonne non tornano sempre perfette; un PDF scansionato non ha testo.
- Il primo PDF → Word dopo l'accensione è lento (misurato: circa 1 minuto, poi 7 secondi): Word carica il suo convertitore. Ogni passaggio con Office ha un limite di 3 minuti (`TIMEOUT`): poi Mingo chiude l'Office che ha avviato e dice che non ci è riuscito.
- Excel → CSV salva solo il primo foglio, senza formule né colori.
- Senza Office né LibreOffice: Word/Excel/PowerPoint → PDF non si può fare; Mingo dice quale programma serve.
