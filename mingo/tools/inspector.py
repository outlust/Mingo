"""Modulo di Packet Inspection per file e documenti integrato in Mingo.

Funziona su Windows senza dipendenze binarie esterne.
Fornisce:
1. Packet inspection dei formati reali tramite magic bytes e sniffing dei container
2. Ispezione profonda del contenuto di documenti (Fatture, Bollette, Ricevute, Cedolini)
3. Rilevamento spoofing ed estensioni incoerenti (es. file EXE camuffato da PDF)
4. Generazione automatica di nomi ordinati e destinazioni pulite.
"""
from pathlib import Path
import sys

# Importa o riutilizza le definizioni complete del motore di ispezione
from mingo.tools.ispettore_core import (
    FileInfo,
    SmartDocumentResult,
    inspect_packet,
    extract_text_native,
    inspect_deep_document,
    sanitize_filename,
)

__all__ = [
    "FileInfo",
    "SmartDocumentResult",
    "inspect_packet",
    "extract_text_native",
    "inspect_deep_document",
    "sanitize_filename",
]
