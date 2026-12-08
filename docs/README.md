# Documentazione di Mingo

Aggiornata al 2026-12-04. I diagrammi sono in Mermaid: si vedono su GitHub e in VS Code (estensione Markdown Preview Mermaid).

| File | Cosa trovi |
| --- | --- |
| [architettura.md](architettura.md) | Cos'è Mingo, cartelle, componenti, sequenza di avvio |
| [flusso-richiesta.md](flusso-richiesta.md) | Come una frase (voce o testo) diventa una risposta: più richieste in una frase, il modo di chiedere, regole come scorciatoia, l'IA che sceglie tra poche letture, modello minuscolo, strumenti |
| [addon.md](addon.md) | Le note per l'IA: script se c'è, risposta con le note giuste se non c'è |
| [alone-schermo.md](alone-schermo.md) | L'alone rosa intorno al monitor: interfaccia e collegamento con Windows |
| [strumenti-e-cloud.md](strumenti-e-cloud.md) | I 21 moduli di `mingo/tools/` e il ponte Google Drive |
| [build-e-test.md](build-e-test.md) | Build dell'installer, CI, benchmark, modelli e numeri misurati |
| [grafica-dev-pietro.md](grafica-dev-pietro.md) | La grafica di Pietro: temi, colori, costumi di Mingo durante le attività, anteprima della UI |
| [percorsi.md](percorsi.md) | Dove è finito cosa: il percorso nuovo di ogni modulo spostato rispetto a `main` |
| [architettura-pacchetti.md](architettura-pacchetti.md) | Come funziona Mingo a pacchetti: tipi di pacchetto, motore dei problemi, modello, albero completo |
| [pacchetti.md](pacchetti.md) | Come si scrive un pacchetto: il contratto e un esempio minimo da copiare |
| [piani/pc-4gb.md](piani/pc-4gb.md) | Piano per far girare Mingo su un PC da 4 GB |
| [piani/pacchetti.md](piani/pacchetti.md) | Mingo come nucleo piccolo più pacchetti: contratto, cartelle, git, piano di migrazione |
| [piani/analisi-problemi.md](piani/analisi-problemi.md) | 20 problemi trovati nel codice, in ordine di gravità, con la correzione |
| [piani/modelli-specifici.md](piani/modelli-specifici.md) | Come Mingo capisce le frasi: regole più un modello minuscolo addestrato, la prova su 500 frasi da anziani e il piano per costruirlo; poi il controllo sull'IA, la forma della richiesta («potresti cercarmi…?» → «cerca…») e l'IA che legge le richieste non sicure (2026-12-08), con le misure su frasi mai viste |
| [piani/inventario-funzioni.md](piani/inventario-funzioni.md) | Tutte le funzioni di Mingo: quali sono già in un pacchetto, quali ancora nel nucleo e dove andranno |

Nuovi piani e analisi vanno in `piani/` e si aggiungono a questa tabella.
