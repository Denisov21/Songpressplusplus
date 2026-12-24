#!/usr/bin/env bash
# Copyright (C) 2026 Denis Renzi
# SPDX-License-Identifier: GPL-2.0-only
# 🚀 Avvio di "Dipendenze Python" su Linux
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"

echo "🔍 Controllo di Python..."
if ! command -v python3 >/dev/null 2>&1; then
    echo "❌ Python 3 non trovato. Installa con: sudo apt install python3"
    exit 1
fi
echo "✅ $(python3 --version)"

if ! python3 -c "import tkinter" >/dev/null 2>&1; then
    echo "❌ Manca tkinter. Installa con: sudo apt install python3-tk"
    exit 1
fi

echo "🚀 Avvio del programma..."
python3 "$DIR/dipendenze_py.py" "$@"
