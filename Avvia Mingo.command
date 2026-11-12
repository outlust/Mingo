#!/bin/zsh
set -e
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
  echo "Prepara prima l'ambiente seguendo la sezione macOS del README."
  read -r "?Premi Invio per chiudere."
  exit 1
fi
exec .venv/bin/python -m mingo --no-model "$@"
