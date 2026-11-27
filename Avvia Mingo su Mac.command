#!/bin/bash
# Development launcher: uses this checkout and its existing Python environment.
set -u
MINGO_PROJECT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
cd "$MINGO_PROJECT_DIR" || exit 1
if [ "$(uname -s)" != Darwin ]; then
    echo "Questo avvio è per macOS."
    exit 1
fi
if [ ! -x .venv/bin/python ]; then
    echo "Manca l'ambiente Python .venv del progetto. Questo è l'avvio da sorgente, non il pacchetto installabile."
    read -r -p "Premi Invio per chiudere. "
    exit 1
fi
mkdir -p ui-preview
echo "Avvio Mingo sul Mac. Per uscire: menu Mingo → Esci da Mingo."
echo "I modelli IA/voce non vengono scaricati automaticamente durante questa prova."
echo "Log di avvio: $MINGO_PROJECT_DIR/ui-preview/mac-start.log"
set -o pipefail
.venv/bin/python -m mingo --no-model 2>&1 | tee ui-preview/mac-start.log
MINGO_EXIT_CODE=$?
if [ "$MINGO_EXIT_CODE" -ne 0 ]; then
    echo "Mingo si è fermato (codice $MINGO_EXIT_CODE). Il log è stato salvato."
    read -r -p "Premi Invio per chiudere. "
fi
exit "$MINGO_EXIT_CODE"
