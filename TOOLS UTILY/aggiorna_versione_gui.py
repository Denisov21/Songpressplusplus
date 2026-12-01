#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Aggiorna il numero di versione di Songpress++ nei file del progetto.

Aggiorna in modo *sicuro* e simultaneo i file principali (sempre richiesti,
nella radice del progetto):
    - pyproject.toml     -> la riga  version = "X.Y.Z"  del progetto
    - README.md          -> gli esempi di versione (nome .deb, blocco codice)
    - README_italian.md  -> gli esempi di versione (nome .deb, blocco codice)

Se presenti, aggiorna anche i file aggiuntivi (opzionali), cercati pure nelle
sottocartelle come build/ o build_deb/ — vedi EXTRA_FILE_NAMES:
    - README_PORTABLE_BUILD_en.md -> esempi di versione (nome ZIP portabile, ...)
    - README_PORTABLE_BUILD_it.md -> esempi di versione (nome ZIP portabile, ...)
    - DEB_INSTALLATION.md         -> esempi di versione (nome .deb, blocco codice)
    - INSTALLAZIONE_DEB.md        -> esempi di versione (nome .deb, blocco codice)

Il programma NON fa una sostituzione cieca: analizza i file, riconosce ogni
occorrenza di versione e la classifica.  Sono escluse automaticamente:

    * le versioni delle DIPENDENZE in pyproject.toml (wxPython, requests, ...)
      -> viene toccata solo la riga  ^version = "..."  del progetto;
    * i riferimenti STORICI nei README/guide ("Fino alla 7.0.1" / "Up to 7.0.1"),
      che documentano un rilascio passato.

Ogni modifica è mostrata in anteprima con una checkbox: si conferma o si
esclude una per una prima di scrivere su disco.  Facoltativamente crea un
backup .bak di ogni file modificato.

Dipendenze: solo libreria standard (tkinter).  Nessun pacchetto esterno.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import quote

# ─────────────────────────────────────────────────────────────────────────────
#  LOGICA PURA (indipendente dalla GUI, così è testabile senza display)
# ─────────────────────────────────────────────────────────────────────────────

# Nomi dei file gestiti, nell'ordine in cui vanno mostrati.
FILE_NAMES = ("pyproject.toml", "README.md", "README_italian.md")

# File aggiuntivi (opzionali), cercati anche in una sottocartella (es. build/,
# build_deb/). Oltre ai README della build portabile, include le due guide
# all'installazione del pacchetto .deb, che vivono di norma in build_deb/ e
# contengono anch'esse la versione del programma (nome .deb, blocchi codice).
EXTRA_FILE_NAMES = ("README_PORTABLE_BUILD_en.md", "README_PORTABLE_BUILD_it.md",
                    "INSTALLAZIONE_DEB.md", "DEB_INSTALLATION.md")

# Cartelle da ignorare nella ricerca ricorsiva dei file aggiuntivi (generate,
# nascoste o pesanti). Le cartelle di output cx_Freeze iniziano con "exe.".
_IGNORED_DIRS = {".git", ".venv", ".venv-build", "__pycache__", "dist",
                 "node_modules"}

# Un numero di versione semantico completo: 8.0.0 (tre componenti).
# I tre componenti evitano di intercettare le versioni di Python (3.12, 3.4...).
_SEMVER_RE = re.compile(r"(?<!\d)(\d+)\.(\d+)\.(\d+)(?!\d)")

# La riga di versione del PROGETTO in pyproject.toml (ancorata a inizio riga:
# le dipendenze non iniziano mai con  version = ).
_PYPROJECT_VERSION_RE = re.compile(r'^(version\s*=\s*")([^"]+)(")', re.MULTILINE)

# Il nome del pacchetto Debian, che contiene la versione del PROGRAMMA:
#   songpressplusplus_8.0.0_all.deb
_DEB_RE = re.compile(r"songpressplusplus_(\d+\.\d+\.\d+)_all\.deb")

# Il nome dello ZIP portabile, che contiene la versione del PROGRAMMA:
#   Songpress++-3.0.1-portable.zip
_ZIP_RE = re.compile(r"Songpress\+\+-(\d+\.\d+\.\d+)-portable\.zip",
                     re.IGNORECASE)

# Riga di assegnazione  version = "X.Y.Z"  (nei blocchi di codice dei README).
_VERSION_ASSIGN_RE = re.compile(r'version\s*=\s*"(\d+\.\d+\.\d+)"')

# Parole che segnalano un riferimento STORICO a un rilascio passato.
_HISTORICAL_HINTS = ("up to", "fino alla", "fino a ", "earlier version",
                     "versioni precedenti", "prima della")

# Nomi di librerie/dipendenze: se compaiono sulla stessa riga, la versione
# quasi certamente NON è quella del programma (es. "wxPython 4.2.3").
_DEP_HINTS = ("wxpython", "requests", "python-pptx", "pptx", "pyshortcuts",
              "reportlab", "pypdf", "markdown", "mistune", "hatchling",
              "cx_freeze", "cxfreeze", "python 3", "python3",
              "pyenchant", "pillow")

# Operatore di vincolo di versione subito prima del numero (>=, <=, ==, ~=,
# !=, <, >, ^, ~): indica la versione di una DIPENDENZA, non del programma.
_SPECIFIER_BEFORE_RE = re.compile(r"(?:>=|<=|==|~=|!=|===|[<>^~])\s*$")

# Etichette leggibili per ogni tipologia di occorrenza.
KIND_LABEL = {
    "project": "versione progetto",
    "deb": "nome pacchetto .deb",
    "zip": "nome ZIP portabile",
    "version_assign": 'riga version = "…"',
    "tag": "tag versione (vX.Y.Z)",
    "dependency": "versione dipendenza",
    "historical": "rif. storico",
    "other": "altro",
}
# Tipologie pre-selezionate (sono la versione del programma).
_SELECTED_KINDS = {"project", "deb", "zip", "version_assign", "tag"}


def parse_semver(text: str) -> tuple[int, int, int] | None:
    """Restituisce (major, minor, patch) se `text` è un semver X.Y.Z, else None."""
    m = re.fullmatch(r"\s*(\d+)\.(\d+)\.(\d+)\s*", text or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def is_valid_version(text: str) -> bool:
    """True se `text` è una versione semantica valida (X.Y.Z)."""
    return parse_semver(text) is not None


def bump(version: str, part: str) -> str:
    """Incrementa una parte della versione ('major' | 'minor' | 'patch')."""
    parsed = parse_semver(version)
    if parsed is None:
        return version
    major, minor, patch = parsed
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    if part == "patch":
        return f"{major}.{minor}.{patch + 1}"
    return version


@dataclass
class Candidate:
    """Una singola occorrenza di versione trovata in un file."""

    file_name: str
    line_index: int          # 0-based
    col_start: int           # offset all'interno della riga
    col_end: int
    old_value: str
    line_text: str           # riga completa (senza newline finale)
    kind: str                # "project" | "deb" | "version_assign" | ...
    selected: bool           # stato iniziale della checkbox

    @property
    def line_no(self) -> int:
        """Numero di riga 1-based, per visualizzazione."""
        return self.line_index + 1

    @property
    def historical(self) -> bool:
        """Comodità: True se è un riferimento storico."""
        return self.kind == "historical"

    @property
    def kind_label(self) -> str:
        """Etichetta leggibile della tipologia."""
        return KIND_LABEL.get(self.kind, self.kind)


def read_pyproject_version(text: str) -> str | None:
    """Estrae la versione del progetto da pyproject.toml (None se assente)."""
    m = _PYPROJECT_VERSION_RE.search(text)
    return m.group(2) if m else None


def scan_pyproject(text: str) -> list[Candidate]:
    """Trova SOLO la riga  version = "..."  del progetto (non le dipendenze)."""
    lines = text.splitlines()
    out: list[Candidate] = []
    for i, line in enumerate(lines):
        m = _PYPROJECT_VERSION_RE.match(line)
        if m:
            out.append(Candidate(
                file_name="pyproject.toml",
                line_index=i,
                col_start=m.start(2),
                col_end=m.end(2),
                old_value=m.group(2),
                line_text=line,
                kind="project",
                selected=True,
            ))
            break  # esiste una sola riga di versione del progetto
    return out


def _classify(line: str, start: int, end: int) -> str:
    """Determina la tipologia di un'occorrenza X.Y.Z in una riga di README."""
    low = line.lower()
    # 1) fa parte del nome del pacchetto .deb?  -> versione del programma
    for dm in _DEB_RE.finditer(line):
        if dm.start(1) == start and dm.end(1) == end:
            return "deb"
    # 2) fa parte del nome dello ZIP portabile?  -> versione del programma
    for zm in _ZIP_RE.finditer(line):
        if zm.start(1) == start and zm.end(1) == end:
            return "zip"
    # 3) è il valore di una riga  version = "..."  ?  -> versione del programma
    for vm in _VERSION_ASSIGN_RE.finditer(line):
        if vm.start(1) == start and vm.end(1) == end:
            return "version_assign"
    # 4) riferimento storico a un rilascio passato
    if any(h in low for h in _HISTORICAL_HINTS):
        return "historical"
    # 5) versione di una dipendenza citata nel testo (es. wxPython 4.2.3)
    if any(h in low for h in _DEP_HINTS):
        return "dependency"
    #    ...oppure è un vincolo di versione (>=3.2.0, <4.0.0, ==1.0.0, ~=2.1.0,
    #    ^1.2.3): è sempre una dipendenza, qualunque sia il nome del pacchetto.
    if _SPECIFIER_BEFORE_RE.search(line[:start]):
        return "dependency"
    # 6) tag di versione  vX.Y.Z  (una 'v' subito prima, a inizio parola)
    #    -> versione del programma (es. "git tag v3.0.1")
    if start > 0 and line[start - 1] in "vV" and (
            start == 1 or not line[start - 2].isalnum()):
        return "tag"
    return "other"


def scan_readme(file_name: str, text: str) -> list[Candidate]:
    """Trova tutte le occorrenze X.Y.Z in un README, classificandole.

    Vengono pre-selezionate solo le occorrenze che rappresentano la versione
    del PROGRAMMA (nome .deb e righe version = "…").  Dipendenze, riferimenti
    storici e altro restano visibili ma deselezionati.
    """
    lines = text.splitlines()
    out: list[Candidate] = []
    for i, line in enumerate(lines):
        for m in _SEMVER_RE.finditer(line):
            kind = _classify(line, m.start(), m.end())
            out.append(Candidate(
                file_name=file_name,
                line_index=i,
                col_start=m.start(),
                col_end=m.end(),
                old_value=m.group(0),
                line_text=line,
                kind=kind,
                selected=kind in _SELECTED_KINDS,
            ))
    return out


def scan_file(file_name: str, text: str) -> list[Candidate]:
    """Instrada la scansione al gestore corretto in base al nome file."""
    if file_name == "pyproject.toml":
        return scan_pyproject(text)
    return scan_readme(file_name, text)


def apply_to_text(text: str, candidates: list[Candidate],
                  new_version: str) -> tuple[str, int]:
    """Applica le sostituzioni SELEZIONATE al testo. Ritorna (nuovo_testo, n)."""
    lines = text.splitlines(keepends=True)
    # Raggruppo i candidati selezionati per riga.
    by_line: dict[int, list[Candidate]] = {}
    for c in candidates:
        if c.selected and c.old_value != new_version:
            by_line.setdefault(c.line_index, []).append(c)

    changed = 0
    for idx, cands in by_line.items():
        raw = lines[idx]
        # Preservo l'eventuale terminatore di riga.
        newline = ""
        body = raw
        for term in ("\r\n", "\n", "\r"):
            if raw.endswith(term):
                newline = term
                body = raw[: -len(term)]
                break
        # Applico da destra a sinistra per non alterare gli offset.
        for c in sorted(cands, key=lambda x: x.col_start, reverse=True):
            body = body[: c.col_start] + new_version + body[c.col_end:]
            changed += 1
        lines[idx] = body + newline

    return "".join(lines), changed


# ─────────────────────────────────────────────────────────────────────────────
#  Rimozione dei backup .bak (spostamento nel cestino, dove possibile)
# ─────────────────────────────────────────────────────────────────────────────

def trash_available() -> bool:
    """True se sappiamo spostare i file nel cestino di sistema.

    È implementato lo standard freedesktop.org (cestino XDG), quindi solo su
    Linux.  Altrove i .bak vengono eliminati definitivamente, previo avviso.
    """
    return sys.platform.startswith("linux")


def send_to_trash(path: Path) -> None:
    """Sposta `path` nel cestino XDG (~/.local/share/Trash).

    Segue la specifica freedesktop.org: crea il file in ``files/`` e il relativo
    ``.trashinfo`` in ``info/``.  Solleva un'eccezione (OSError o shutil.Error)
    se l'operazione non riesce, così il chiamante può segnalarlo.
    """
    data_home = (os.environ.get("XDG_DATA_HOME")
                 or os.path.expanduser("~/.local/share"))
    trash = Path(data_home) / "Trash"
    files_dir = trash / "files"
    info_dir = trash / "info"
    files_dir.mkdir(parents=True, exist_ok=True)
    info_dir.mkdir(parents=True, exist_ok=True)

    # Nome di destinazione univoco (gestisco eventuali collisioni).
    dest = files_dir / path.name
    info = info_dir / (path.name + ".trashinfo")
    n = 1
    while dest.exists() or info.exists():
        dest = files_dir / f"{path.stem}.{n}{path.suffix}"
        info = info_dir / f"{path.stem}.{n}{path.suffix}.trashinfo"
        n += 1

    deletion_date = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    info.write_text(
        "[Trash Info]\n"
        f"Path={quote(str(path.resolve()))}\n"
        f"DeletionDate={deletion_date}\n",
        encoding="utf-8")
    try:
        shutil.move(str(path), str(dest))
    except (OSError, shutil.Error):
        # Ripristino: rimuovo il .trashinfo orfano e rilancio l'errore.
        try:
            info.unlink()
        except OSError:
            pass
        raise


# ─────────────────────────────────────────────────────────────────────────────
#  GUI (Tkinter)
# ─────────────────────────────────────────────────────────────────────────────

# ─── Metadati applicazione (crediti / licenza) ───────────────────────────────
# Modifica liberamente autore, anno e URL secondo le tue esigenze.
APP_VERSION = "1.2"
APP_AUTHOR = "Denisov21"
APP_URL = "https://github.com/Denisov21/Songpressplusplus"
APP_COPYRIGHT = "Copyright (C) 2026  Denisov21"

# Icona del programma (songpress_2.ico): le sue immagini PNG in base64, così
# non serve alcun file accanto allo script.
ICON_PNG = {
    16: (
        "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAC1UlEQVR4nH2T3W/TVRjH"
        "P8/5/fqy9HW2rKuMdd2yjOlGELAjWSJTiAYILzdEY7w08R/w1jsv5BoT7gghGq+MkADe"
        "TEzMVqawSWFKYe0GgzLawUq7lrZ7OYeLTTdm4vfu5Dznc548Tz6itTZsitaglCDCf6K1"
        "RrZc2JsPxoBlCegGuXyZ0nIFt3Lic3kI+D04nQ6M1mymyz8dGANKaW6mFhh9UGIueo1q"
        "0ywnQx+xy7WLcrmCz++lJRRAr0MEUBuPDclrT/nurIcH9+rEVr0Mde6guyXAtlCAzvY8"
        "8vAXik9eoJRCrXehjDYoJUxPPyZ/uU7EvsjethGeXrrP9a9v0WbFgBVkJon3hwxz3/9B"
        "4+VLatWlNYAoQWtNcmyKWuwu6eJVCvk6qXSKyz+OkhzLUC3Mc+v3Ns6/keC0aWfflwtc"
        "uJRDRLBFhIVimee1KoXFDLbLyUw2y/j4BB0dcRardb49P0z240+4eL9BcWSOldw8ke3R"
        "jS3U6ku8GfQxfTvH0NABJifvslguc/TIYQ4fGuRGeZWJc8O8N1nieCTM9U6b7dGODYDb"
        "5ST5d5bUZJo7qXE83iA9Pf34I3GuDo9hV0scUQ3eObSHaKCVF48e0eaz1ocINPs9hGNh"
        "eg4OYiub9L0sH7y/m/19Pp4vNxOvPCayPIclBWZLf7LT1GkJNq0BtNZYDpsPE28RDDjZ"
        "PzDI7ne7OXailf64m2NvZ+gvTeB0hxnojhN51kt6VrCabPTaBgVjDPt6utmBn99GRtiT"
        "6KK9Ili3fyZ45QKN0SXCVoDCNzf56dwNvF2rgKBXNbYxBqUU8/lnVMpFPF4/na29TGfm"
        "yZ35i6WFEDOfHWDKVePX2hR7P09w6os+jDEoS60N0RiD4ECvuBlIDKF0LzOeCPlPt2E5"
        "HXhaQsQaDmJfHaVvZxRLbBCQzS5stez/YjBgttiotd7QVQQl/FtkBIxet09e/+wV/2Iq"
        "/7iAiCQAAAAASUVORK5CYII="
    ),
    32: (
        "iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAAIjklEQVR4nMWXSWwb5xXH"
        "f98MOSRnuIsUtYuyLW+ybMl1HBeNkTRNka1NAgRB00NzSW5t0WNR9Brk0A1tU6RxgAYt"
        "eugpaZq6dZykaRvHsuM1keVFErWZWkxSpEhK3Gfm60GSI8FO3ABd3oGHD4N5v/m///f4"
        "nrBtW/J/DMfneVjKDaxCIMT6+foPiPXD/yTAamKBoigbDgELJBJFFbAhsW3b/zbIHQGk"
        "lDcTrxRL3EjlSRcLZKs5FE1FNQUeXPi9XkIBL60tEVyaE5DY9iau24a4kweEEOQLGUYn"
        "s4zmlpi0Jsl756jqebxug0FjN7vdvYTtKMtLZbK5AqGAj907unE4HHdU47YKSLlWS2lx"
        "ZTzBm28JJioGwT0ZbJ+FakDAcGM4HIQ9OlFvgDZ3FCWmYFkWo4lxTp8ZYW/fdvwB/TMh"
        "bgGQrMpm2XXOXhjj6OtNnBpppSkOW/sNwi1ObL9GRcziVEz8LtAVDWyJjUQRVXb3mhT1"
        "DIkLK/T07yEUCX4qxK0KSECRDJ2+wvnXo6iFVp76CuStSxjz0zjKyxCoc/BwP0vOBAFT"
        "ojs0FKEgkWBex8qfwV+vsMtsZez0NZz39WMY+s1btBFE2ZRbShRFcCUxxex7Jq5LGofi"
        "dZJzLzA+8jy6fZ3cxCxHX/wzR77zGsEbLXS7OtHwIBFIVpCNqyiVFNaEiThfwX++wOzY"
        "AlIIEAqKomwyprI5uUJhpcT4hXnCZpUDhyzmlo8zMjnEE088w4OPPE4oGkEPGJwcOsfP"
        "vv9HnLUmkBpSSqRdAbuMuCrgHxrZsQYLV9PkPkjSqBRRrCrp2SymaX96CUbHkySvZwhp"
        "DuK7Klz861ukZrNUayWOHDlCaaVELBpD064xdOIsw8NTHLyrhYZl41QVOKsy84bKVKrB"
        "uG2Raw5RnKnyh5+OMl9qITU6yWu/6CPWGcG27E8AFEWhXm8wNbPAkl3BFQ3xcWmUobMn"
        "OXDgAEIIpiYnSaXSzMxcp1qrs2d3P++8dw7N28pAb4Dp48O8NR/F/ch25o0Acw0fU3md"
        "iTmVhRmT5QnJfr9OKOhcTSrWFJBSIoRgqbDMXCpHzaoS6YqQuHwGy7KIx+MkxsdXr6ei"
        "YNuSlZUVJBYHvjDAG2+f4KM3KyRTGoMvfIvLQuWdSZichsWaSdm2QbcQ0Trbmi00r44l"
        "QRFi1QPrnahQLFGvNVCEQrVW4+T77+H3++nt3cb8/ALlcpnl4jLlchmv4SUWa2Ng7x6e"
        "eeohPpjLku3yc6Kh8qNxycWpCpnkIvZEAu+VD+m4eBRXbZ6eTg8IB3Kt/znWlACgVKrR"
        "EQni97VTKuUwzTrfePppJIKFhQUKxQK53BK2LdENg0cffZhwyE9mZo6D+/u4UFMZO5PE"
        "ePU4wXyOUKVGhy3ZHjAIRhVeCuxgS7NnNaO0AbHZhKZp4lQd+LxeTvzzGG63m/b2Nnbu"
        "3IHf5+PYseOMj00gFEF3Vxf3f/kwQkh8hk5rNIxbeigPj7I3kaJ32z56umPEm1rY2Rbl"
        "hiuLcXmReFC9tRGtl8Aw3FxMJCmPTjGfvM7IpUu8/HIRn9fA7w9Sq5n4fEE0zcnA4ADZ"
        "kkWunCEcCpCcnsO9oxejtMSXnryXzp4+ghUnel2lZCncKJVpalTpbg6vNaMNAOslCAa8"
        "VBpVEguLtETb8WjDZDJZlnJLOJwpalUTEOwfGCTWsYO//O00Hl0jmZwnYCp0yDzV9Cw9"
        "YScrcx+z6NYJGn6cmgfSVQ46oa1Z3wSwqRMGfTpbe9oJdDThjPfQ278Xs1GnWFwhu5jF"
        "ti22btlKX38fHm0ZhyxTXlrCCsdxBVvozQ0TKGdxeDTiik3INqmWiowvTuOu1rnHreAJ"
        "edYAxAYFhFg1lu6hp72Z640SjoBNvPkwtUIRS0jmZmepVev09e8i4J3nm48NYrQ+jCTI"
        "axczMHKKnnyCv8swk6qkz+ugWdMo1yzyagMlpeJVFRweF7Ytb1VArv4H07elk5jHSTBi"
        "4WzUOXDgbl769a9Aquzat53YljQHB1V0I0JhKsnSlY/Z6bCIKzdQp5N4mruQQY3GQomg"
        "w0+zo53K5TDnLyoUwgJQb17BTQCKIrBtm554G72RKGJZY+jtITKLN/jlz19kNjnPQ4/t"
        "497DvTQF9zJ/apR65hyqeIfIxPfoSh+lOKsSHdxJ/40iD3RuY9eT2+kOdqCluxkeXUFr"
        "W70BGyegTR4AEIrgvrsH0dMKig3tnZ387re/p3/fLro7/NgVP4Wzlwl3jBA9+CiBHh8t"
        "7gxNp1JkUzHCnVG6rqSpvztF4gdTnH71KheuXmWpMkFrp4+Npr/pgZvJhcA0TYJBP50R"
        "F03BAIuLWXTd4PC9dyEsBVnR8c1M4KlnsBLfhZkS9ZNNpN8PkfliCxVb8mEyS8d4ibQn"
        "xZjp4Ew+x54HwuwYbFtt+4q4PcC6AgAXL3zEs889yyuv/IZwU4B77tpOk9OFlJLJETfh"
        "1w1sIakWYhRyTi6pJdL74sRwc+buZq4VpnELL2lV4atfb+W5H96H5tZumYw2AUgpURWV"
        "sWsJpqcnqNfrnDv3IQODh5hZcOFzu4jH/Jzc38ufRkfpKXoxLZWFHsHS/Xs4+ORhrifT"
        "2G5J454ofTvjPLi9jYFD23AbLizLRlE2j2WbpmKJxKrbDL17ied//BNS2Umy2Tke/9q3"
        "cTpaqckCTWEHsWYnV8fGKc4W0A0Df3cb3lCEhakMuXSVsNFEe2uM5ohOV1uYWEuA1o4w"
        "kc4ALt3Jpv3mdmO5tCGTWuH8hWHy+SxdHVtobY5QyJeZT+UoLC+jKBJbAcuykaYFliDg"
        "99PaEiEQ8OB2O9A9Gm5DQ/M4cThVVMctnv+UvUCA4POtWHcOuenL1+P2m5EEW9qssq0O"
        "K0KItRdseJH45HlY7+9r6Df5xWduR3fcjP7bcWtR/sfxLwet0loXi9VVAAAAAElFTkSu"
        "QmCC"
    ),
    48: (
        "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"
    ),
    256: (
        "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"
        "DmU8QmDQkbGRP9So0H6sI0sCKuIfoTVKaSKlKAlo7i+w96GDTBXLeJ7HqnOXUd9Sw1Df"
        "OLnJAlLKX1pC8CWdAaj43L6tz+/j1jse5dLLLqxu8t268yiDuwZZn2ojUMnpuQ6OkXZY"
        "Jz48Qhhp13Qpu7Rzuh4EozTGlagIjFZURg1N60PmbczymT/7HL0nDtLQmGXf/j0sXLCY"
        "JUuW0djYRG1tDYsXLeTX3v1u5i+YRz6Xp1yp0NjUyNWvuQbf85BSMjk5iRTQ3NzE6jVr"
        "qK2r45FHHmHpsmVcdOGFhEFILpfjrjvvZGoqx9KlSwmCkPHxMVavWc2b3/oWfvjDOygV"
        "i9x9150MDw2xYNFCSqUynuty6NBhrr32Ot7y1rdy5x138fz25xHSThhqrRgfH2dsbIwD"
        "+w7wpre8ie9+7ztc/453csF5F/Dqq1/N8fJjaD9AkCHJBeKF4jEwJFH/5xn8gWlPTgb0"
        "48+ZpARIMgNmRH5mTPZhW4EK6/BlA2Vho30ZS/gVDRSNFfREEhNIdCgs8Zu85nECobHT"
        "kdrYQ1UVSQYgiIQg0pYjiOkhpNLIbQNsXnaUK65YSXtnCz3LOjl5cIjeg/2s2bCEnw8c"
        "f3H2khYCJae6vvsDf8b+I6f428/9NpdsXM1kvsQNX3uYnimXNOlktge0RJpYvK8cpHGs"
        "AEi4GC0RyrHpo3YwxsEox0pBQ4kOXfKFCtd8sY0ReYSz127k7LPPIJ3OoLTBdT3q6+vt"
        "ElAEDU0NrFixjPnz5zExMUljYwPtba2kMxmamppoaKinoaHxJ/xNNl2cmBjn2NFjuK7L"
        "jp07+NCHPkQ+X8BPpVBhxF989rMsWLCIXD7H008+yfe//33SKZ/Wtjaam5s5euQob337"
        "23nd697AP/7Dl8nnpkilfMIoQilFFFpOAEAKK2H94Iffy5Ytm7j5+zdxsm+QbJ2kP3qG"
        "tNNIirpYDOTFQh8vJv1m1v8/q9lFn4ZKLP4pWdGPLoEuTouCdAmiolX/BQGEGqL4FgBF"
        "A3ljAaDkQtmBkkAXgaJjFYChgw5djJLoSKAiUEoQqTjV1wKlZUz02SWvWkgiIeNmpCRS"
        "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"
        "KCvItSDPDGmmSXJNpgyJ0sTKFfcSY0mNJcOQWk2qFTmWWOUoq7FCoHVKnm6itGB6rkra"
        "N/Rby2gbc/i2OYIoKGZJ/vM05H/R8pKMAAbi+x55nvPa197Fb/zaP+Pks8/xr/71f2Jt"
        "o0OtWubYsadZXV6hWq3R7fYolUp4nk9jZIRyqcThw4eoViusrq6xsbHJ5UuX2LNnL/1+"
        "D2uty/WytNgC7D6qNE0YeFdjDJ4fMjY+yeTUJJevXObNb34z73//+/m/fuVXeOqZR7l8"
        "9QwjjWZBE+48nDU47j1TFPsG8N9iAk3g2n7WGoQMmZi/nTOf/hyd569Sn7Hc9M4Ae/gn"
        "4InfQXYE6DLYBqJ6A6QxZBtY08XaFGzfvV/huXPSxWbPYrqfwLT+ALYeQGydhfYq9PpO"
        "8bsW+qJQcoHtS2xfYHtAF2dXehLb97GxD7EHsY+JfUxPuhRAeRjloVSAziVBvUJ/I6WX"
        "KvAktf1z9PsJxkIUuF0JFlDaOMOQKtr9lFQplADr+QRdjTq7hMkUWkOuDFpDtrpF1uqi"
        "U0XeS8l7KVkvIesmzuO3E5cSdFKyTkLWiV0E0E1I2jFpu0/S6ZP0E9I0JUlT4jQlzlLi"
        "NCPJchKVk+Qu53dtP4UyjpTVaEOSrmN0ghCwZ3+Tq+fW0ekaCM1r3ub2PVwnLGAvkpds"
        "BDCQQVHwx370r3D52iq/8M9/i8984WH+0uvv5P2/+35q1SpJ4rb7VKtu/VejXmdsbJRb"
        "bnEswUuLSywuLdJud7jhhhtZWlpCG+0q/3FcTAq6TkCaunNZa9FGUy+VmZ6exmiF1opP"
        "fepTVCoVvvTlz/ORj72P2bkRosCFuNaCVqZA+LFN52W/KS4s6g5GZTTGDiMJOPPRj4ON"
        "mD+yQuOt7yK/+hzi0gkoj2PjHFmdAu1je1sIGwDPQUVg/Ukc3nUZm56F7AKoRTAZQuFW"
        "XutBQ1xD7kJ9Uus8f2xcqN8X0BeFIZDOrhRRgEkENrHYxGKUxaQe2vhurl57aGMJG2V6"
        "KzF9rRAln+rcFJ12jJSSIHDRkTGgtXV99ixnY7OLlhId+MTWIuIctdamvxkjKzXHBSEc"
        "8Wq2soHXBBnW0FKgpcGgAY2xAoOHtoLcWpS2ZNrBG7SV5FYUWY4h0YZ0x5FY5/1To8mF"
        "RUlBag2pVkWbFjLdJc9bCBEwNlllYnaSFx5+HJu3mFpocm9BIS6968/fvuQNABT77Izh"
        "f/3Hf5uNjU2mZmb5xOe/wec/91n27tnLxsYGtWqN0eYoWivK5RIL+xeY3zNPkiQsLy1z"
        "9sxpqtUK4AZ/dK7I89yxABs3VJIkiTMGUgwr95VKjf379/PAg1/he97+diqVCn/3Z/4O"
        "J04+y6HD81RKVUI/RAoPU4StgynUwaabnamAKNZyiILhaHz+RtbOnmHrseOEAczfU4Hp"
        "ffDAR7CpI/nA90BUsXEfPI3N+tB7BMIvQlTD5fmxo/n2So48RFvQyqFW9JB/OwAAOipJ"
        "REFUtHGKrw3kuHGAxGATDYnFDkL+nsB2PWwssX0DfTCpcAYgBpNZTGZRmY+yPsZCph3b"
        "cFCt07u2Tmo0wUiVaGKEla0ufhDgF1uAKQqr2rjNvZtrbUzoE5RKbPY1W12DLgl6iaEU"
        "aSwCIwRGSHSmSdY3kVWDKFUxXugWgKIwVmJwpKa5FcN/VVmBQpIaHJpPW3Lr0pBUa2cE"
        "rCW1ltw6wI+rgbrWo0CgTZ882yAIJbnxueGOWbobiva1i2R5ylvefS9jEyOOcn7XAPzP"
        "ESHEcMvtr/7Sz3P+yjq/9Iu/RFys5+r1l9m3by9BGBAQ0GjUeeUrX4nv+1y4cJG1tXVO"
        "njrFoYOH6XQ6ru2mNGniQkKEo4WKk9i9HmCMplSqMDY2TqNR58SJF/jVX/0Vjh9/lq99"
        "5SvcdOtRGiMNwijCDwJX7BssHxmexSLsNkvvgMlH4BX05CVqI3s48fmPo9ZiGtM5U6+9"
        "GbuxDFdXIC67zV+hdC26JMcKheheRkgNYQ/idcdz5YU4IsW8wL4WlEmmmHXPHE7eGQDn"
        "zUmFU/4EFwF0JbZvC+X3sAkOUZdIdCzQsUVnkCcSY1yunWkQUYBfqrHauoLWmtJkE9mo"
        "0l5cIoxCx3dg3NivGbL/QLvVd5yIow1avU0ubCTsr4/REmAyTeR7qGKSQSMdr1+7jY0z"
        "iCoIr4QVHgavqE0IckAZgSoMQIarC2TWkBtLYiyxNsTakFnjxpER6MIIqIKjWCBRNibJ"
        "1hEyx4/qlKslDh3dw8OfPkUWr1NtlnnP33hjcY3+BSnDf6N8RxgA2DYCxhgO7Bnn1PNP"
        "MDU5TVyE/81mE9/3OHHiJKPNUUyxrXd1dY2lpSU67Q7j4xNcuHDBhepG049jjLF4niiK"
        "gqkr/hV8dZVKg4WFA1y8dIF6vc5b3/oWfu3XfoVao8bYeINarUy5FBH4BfTXMBxPdQxf"
        "Az7/bRThwBQYrYmiESQR7edPQ+Yxul9RPXo36sTjsOFGg22qIAKbFAtT+h1EpqDkuwV6"
        "cnAYp/xWudd05PruyCxk0in/wAgkEpsYSLYNgO0L6Bls7EFSDNWk1mECYoFNIUssKnP/"
        "b6olmbaUx8oYP+Bap4u1hvLeKVQYEPdTKo0RRKG8O7av43mSjc2Y0kyd2t4pti5ucrLT"
        "4khvhnZJ0MlTpinhA5kQzgDIwhhkGTrTWJmBF2CFjxWeayEiUbaIBKwgR5BZS2YsqTUk"
        "lsI4OGYgg7OR7tYUDMUCbWPibBVrMkp1t+jkplvm2VzULJ8/QZxucd+77+bgrfNF0fj6"
        "8/7wHWQAwOXlnufx7LPP8tQTT3D33fewuLjCxMQEMzPTHNi/wBNPPM6Jkyd44omnOXv2"
        "HKdOnuaJJ56g2Rwtev8Kaw1Ka5I4wfM8pBCkWYrFDtONIAyp1RocOHSAP/3Tj/LeH/oh"
        "AB595BvMzE1Sb1SpFAw3YRgihI+7jESh+Ma1EnHIvyEOQGz/L0GphiKhffoixsLIkRpE"
        "I5hLV6FTQngFP2BuXXiuNWKj7wZgtAXfFJbG4LanFleytWCEgwAoC5nADiKATEDuWHFI"
        "BDaWRbvPhf0mlm5qOJWYFFRiMbFEJQKtIE3dRKZB0NOSXCsaYw1yK9ns9PGxVBbmiDON"
        "0pYw9Ivw36J0saBbgO9L8lzT72dUbpglePAUZ9I2eSejNtfg7LlFej7ssWUQgkxsRxAu"
        "InBtX6M12kqM8FBWoIXL+VXxu8LVBTQuOtAItN1WfNcw3YZjSyFITJ9uuo7WCWGliudV"
        "mJisMDO3l6e++gw2XiYo+/zY33tb8WX+BVz8/53yHWUAjDF4nscnP/lJhPSoVOvEySX2"
        "7p1nZnqa2++4jTe84Q08/vgT/Pa/+7dUa3W6nQ4XLpznPT/wHlSeE4YhcRyTZ7nb6ee5"
        "ISTn/SVSCBSWRn2EyckJRkZqLF67wk//9E9z9uxp+v0WCwf2UC47avFSqYTvR8CA3a9Q"
        "dSG3f94m/Cruc6lCWK6R9Tp0r65hpaA8FUK3h13aRLQrEBQ78lKw6xkiUK51V/JcEc8T"
        "WGlgsEZtwLRrcQZC4VIHJSC32HzQ3xdDD0/mOWNQeHiTWkwqsKlEp6Byi04lJpekWpAp"
        "d7X3jSCxDvVYnh6j1U7Y6vXxSiGlA3tobfRBeESR77aPWbeVafD+pCfxQ5/N1S28PaN4"
        "IxGr/YxTq+scuHUvz6+tOtCOL9knIig8ux7aNsugDGiEU+bcCufZrSQXbsmILr4Vba0L"
        "ioQ7DG5PoLOXtujMGFLdpZdvYUxKUCoRlkeISh63vPIol86tsHXxefpJxl/+6Tdw+2uO"
        "oJW+Lot/A/mOMgCDHusf//GfcPDgIdbX1pFCMNocZXS0iQBe/epXE/ohcb/P+sYGlXKZ"
        "H3zPD1IuVzhx4gSVahXf94nj2HECSo8siwtGoGJrrpSUyxUW9i9w5swpDuzfz8233Mxv"
        "//ZvUq2VqderVKtlKpUypUoJzw/cRc2OtdyDm6ILWCy53YEHlHhBiawfE3cThOdRbvjo"
        "K+fRKwoZB8jMFm19AUtuZBdPYlPrZuGLRZpIRy/miFMH4T9O8ZUoDMEgEhCQFl4/dUU+"
        "Bjx5qURnFpMJTOa5QcEYZwCQJJlb2KIttJRGIRGRT2NmkmMXLpDkCaXZcbzZGVZXWkRR"
        "SBi4CEubIvbGGXJrIQgDNpb7hJUS5ZtmiB++ytf9NX5qc4F9B/fxwjMXUdYQix6zokpk"
        "fbR1/8ogfB8ArrS1RTdg4OFdtKCLQGjo9XH3DWoLCLdOLbMJraxFX/VdBFiKiCpNkPCK"
        "V91I3PG58PhDpJvr7Ds6w9/75fcA/OcZia4D+Y4xAAPv/+STT/Lcc8d5w+vfyNmzF4op"
        "vzpjo6OkacprXv1qbr3lVlpbm4yOjjExOcVIs8nTx55m5WOrXL16jX6vT5ZnhIHjp+/1"
        "usUyDLe6LIpKRFGZhYW9fPBD/5G/+hM/CcBTTz3K5NQY1WqJWrXipg7DEI8Bv98gArDI"
        "gsJcAJ4FOVT77QlBnWdok6GFRAqPwBjsyjK0PETuqMGt8Iqr3CJGPayVrivgedtceKKo"
        "Wwxe3QgX+msJSiCUKEJ/gciFI8bMLDZ3BsFmA+8POgOjnNKrWGKUO3eqJFmusdqypQxd"
        "LCGGxswoshRy+uJFfGkoHVkgCyN67VXGpibdIhgh3AhwMQFpjN5uvRpL3k6pvmKB/Jll"
        "LuRdHlm+yl31w1ye6xEvdemhOGNbjIkKdSIEhaIjnPcHjBVDRR/cKmyR6wu0dVMTGopw"
        "3y2XTW1GR8e08y65ybEYomoFP6yjjOHue48SeU2e/MKnSdYuYsqW/+39P0J9tILK1XDN"
        "3PUq33EG4A8/8hHK5bLr2ScJExOjTE5OUq06MobGSJPXv/GNSAndbo8rV66xsbVBpVJl"
        "Yf9+KtUqp0+dZv3KqlsVJj2SJHHKj3VV7HKFiYlx0jTm2pWr/NiP/zjPPvsUedZjbm4P"
        "I41ifXe5ROhHbtCneJ8u3DfF72aA/nfKLwZgYOG45XpdgrpGVMpkqku24cGsQPcqeEpi"
        "pec2IFvhQvRMIqtuM5D1HI04OwxNYScKNyedq7PSMeDmzggYJbA5GOU6CyYvKv2pQGeg"
        "UlCxwKQSWxCXKgSxBpB0rWFDa2TkgEczN+/n6soq6xst/GpEdMeNbGy0EFJSqZSQRR3E"
        "FAApV5w1rh4gBEEQsLK4QbVWQtwxTfmhFb7cv8TMYpPX7j3E1+LT0M7JhWWVlBWdUrER"
        "Da+GX3RVhl59qPwWJS253VELFUX+jyW1mp5N6eg+sclQVqOtcwDl6ghChgjPcOd9N1Ir"
        "T/Lo579IvHaGfpbwC7/713jFfUdeEsoP3yEGwFo75PD/5Cc/xYH9B1lbW0dKQaMxwvT0"
        "FMZommMT3HzLTQhh0dpw9eo1er0ueZpjgTB0G3DK5TLj4xOoPGd1bYVur4Pn+8WIsKQU"
        "lZifn+fJJ5/k9ttvZ2FhH//hfR9namqU8bEm9Xq1iAAc8nCnFEkEwvH74BWxv1PSQSHQ"
        "zcP3Wpt4o13kaJ1MrbFx1rLnkEXFVfzMQwQuArCDSsKyxNZ8RFkUGM8ipB7gFuwgzpVg"
        "PGzRDbDKeX+rBUY7QI7NBSYXLtxPHF2gigU6ERhdRBJSYKwgLf6zTMK6VRAIoiiiPFZl"
        "ZO84j37lYawycGAWszDLxtI6E7PzRNE2AtDNANhhJ0drN3/hhz5CSlZXOoS3zKIXe1TP"
        "9/n42gl+eP6N3H7jYY49dwbRU0RBQN8ollXMhtKUZUgkIqQMC7yVM71KSHIMubAuZRAQ"
        "W0tsFX2j6ZuM1GQo65p+FosfhARBHWOgORNw1xtuR/U8Hv3sp+ksX6Qb9/k7v/xXePff"
        "fDNa6ZeE8sN3iAEYhOf3338/F86f5/X3vYHnXzhBrVZjcnKC0bFRlNYsLCwQRU7JByu8"
        "rbUkaUqWZkMDEMexKwAGAb4fEEURWZbSSfoEntsCPDExwZ9+/I/45V/6RcBy6eILTE+N"
        "U6+VqdUqVCplAs8btvUGFX4x7ARopPP1A8JvhCgIwIVEA92tTbxem2h2lK48z8o5gU0E"
        "NiyhWgaZGwgEbq+1K1CyIbC+dAsvfEAOlqYWa76NACOxukg2rKt6WeV68coItHLgHpMK"
        "VCowmVtwQe6Mg5tWFK6wJqQrmglYNTmp1dSrNTzPY98dh7hydYlLV5eRvoe85w7aaYbV"
        "hkajSuC72X9HguKWfxrrDIHRbh+AX+xp3NrYpNdP8O+eIuhepb/c44+ee5i33vtabn/1"
        "rTz/7Bl6az2iICJHEGc5qRmor2MdQkgsHhrpAh4MSrguaIrr8RvrohAQSOm79y0jtBLI"
        "0HDDqxY4ettRlk4t8uQXP0d/fZN+qvmZX30PP/lz34e+jpZ+/NfId4QBGDAF/cGH/4CJ"
        "8UnSzI3yjo2NMjs7QykqIaRg38K+4XM2N7dQuXITX0lCv+8w83EckyQJvh+QJAm9XrfY"
        "FlR2Vt1Yrl27zPnz5zBG8d73/jAnnn8KKTJGm7NUKyUq5WKZ56ALh8MpiMGWXVxBUApT"
        "MP4PCoA75wAgjWP67Ralg9OEJZ/VRUln1cMbrZGe6+JFHn5UjBJbty5bChCJxbbdYlBH"
        "I+iYa62VCOuwB9Y6hbe2UH7lwn2de87zp8IhhI3EDB5vBzwGgxwbrATjCa7ZhDWVUC9H"
        "eH7I6PwYfq3EQw89jDY5Yt8k4sgBOmtbjE9OUymF+J4cFgCtBqsN2hpMQbRpjCUsRYTV"
        "EuV6ldbVFniW+O5R9j3cor3R5bMPPsR999zNna99Bc+fO8fi2VWs8pASd47CBGhrijVj"
        "1gGCpHWtQ7FdK0C6Woss6iXWOqSmX/OY21/n0G0LlPwax77wMOePPUrcaRPVKvxvv/3X"
        "ePuP3zesWwzzvZeAvOQNwCD839ra4lOf+gyH9h9iZWWVMAyZmJhkfm4eYwx75ucZHR0F"
        "IE1TWq02SmvSLCOOY7f6O1dsbWyickUQBvT6PbesQ2y3gg4cuoH5+Vk+//lP8853voPm"
        "6Ahf/Pxj1CoVKuUy1XJEIKXD1g8afLJQbivcRKAwSLxi2r9Q/kEKIAagJnfbXrqGvzCB"
        "HI+IVxUXj8Xc/MpJ4sd7qL5PlmlKUdGwFgMkIc6zK+FwP8alALZobltwXtyIIg1whUFj"
        "ZHG4KMFN0ElXLWdAY2aGwBiLQ9Nd0QlrJiH0fcqlKmG1wvwt+3n4medY3WwRBhL9+jvo"
        "JjGB8BgbGyGKfHzP1RBsMXKtjdnRy3cSBD7VWo1erUe92WRjaZHMhzM3eyw8r9GtmM88"
        "+CA3HDnC4dsOMbl/msvnV1m72qKz1idLcsBgfB9beGaXCQ2WqroIRFuLNq5SIj0HnKyO"
        "h8wcnmT+0CxWWy4+d4GLzx5na/UqaZxy6BUL/MJv/01uvucQKldIT1538/7/JXnJG4BB"
        "+P+lL32J5aUlbjh8I1tbW0xMjDM1NUmzOYIQcODggeGX0+10SZKEPM9ReU6v1yeJY/q9"
        "HltbWyAo5gB6wxDeWk0URVQrFe655x6+/tD9/OiP/TgAly+cplat4RUeHjPI6S2gXSxe"
        "hPcD0m8p5A7ld4+XYhApSEDh+SGt1RW8mQXMkQns1cucO9bnxttCmK2jTnfoUyIvGWql"
        "Qbg7MCuyaPUxNAI7D6d5cnhrinFZ5+09x/CDKAyA84jGGDQeRlikFfSk4YqN6eiM0PMY"
        "jWp4ns/8Lfu4vLbK8+cuEVhIblwgm58gWW8xt28P9VqFMHBFQuNibvc5Dxb4CVsMRAmk"
        "EJQrZWqNBlmWo/KMjWtX6NuU4wcNC1d8xtZDjh07xZkLixy97QgHbj7AobtDNlZ7LF3Y"
        "YO3KFu3NPlnqugvaCnKv6BBY1zr1Kz61Ron6eIPRqQYjEw1qIyVUorjw2AUunHiBrdUl"
        "ekmXer3KD/39v8RP/Z/fT6VWeskU/L6VvOQNwED+4MMfZmpyim7Rshsfn2BqcpIw8ClX"
        "K8zNzbkHWsvm5iZKKfIsI01Tut0OuVKsrq7T6/cJfJ9+HBfEH06pjTE0Gk3279/PlSuX"
        "iMKQ73n72zlx/EmSfoeJsT1DIE+xsRQrCgSuKHYXFht/JCBtUacrjMbOpaBisApM+mil"
        "yLY2EPccxHvkGptLmvNPdth30zxLF06jOrCZhuSZpl7WSFlc1Fa69l7uFGxYuDNO0Ydw"
        "YCTWDFarOc84MAbOIDhD4DD67nlaWFaE4prtkxrFSBAxFlVBwPTN++jpjK89fgy0IZ8c"
        "oX/PjaRrLUbqIzRHR6hUSvhycE7XEpVFa1QP5gF29E2CIKBar5FmGblSpElM//IlelnC"
        "85MBE5WUvb067aU+jzz4LMefucjskTnmDuzh4E0L3HD7YdI4I45T+qkmtxbrOcUXoYcX"
        "BgQlDxkEKBXQa8esX1vm1DcusrK4SKu1SZ5lVEdKvP09r+cn/vE7OHyHo5FTL6GC37eS"
        "l7QBsNbx/C8vL/PlL32FG44cZWV1nWqlwvjEOJNTE1hgdnaWSsVN+vXjmFarhcozsiyj"
        "1+sViz81i4vXMEZj8UmSGDsI/7H4fkCzOca+/Qt89atf5Lvf9jYC3+OJxx7AlxLf8x3j"
        "r6Go6hfhvHTKLoxlQPYtpC0UXg7bfrLweK5vZZHIYlQ2Il5bxcxNkN0+Q/WBazz7+Bqz"
        "+2eo3X2AzhfOI32PThyQ5j7VyFIOPKTxXS6vjFtoOVR8ABfaYyluXcjvgDIUt7LIg4u0"
        "wjhb0haKFZuxZXM8AZPlOiN+GSEtM3ceICtbvnL/I/TjGFEN6bz5dvrWEBnJ+OQ4jUaN"
        "UhQ6jIIxGFGAZXYu7yzQgLbY9CqAqBRRrVVRuSKfnKbbjelfu4wnE0o3TtLzPPwlQ3Yu"
        "I+jnnHjkNM89coqoXqI+UqUxUmdkfIRyo0ZYirDG1QiyzLDV7dPeatFtd+l2UrqdLt12"
        "m34WoxFM7Rvjvnfcxrt/6o0cfaWrIymlkFJelxN+/y3ykjYAgyGLT37yU8T9PqVSmW6n"
        "w569e5mYGKPZbOL5Hvv2bRf/NtY36McxWa5QSrG11UIpTafTYXNjE8/z0VqRJPFQibXW"
        "jDRGaDbHGBlpcPr0KX727/494n6P5UtnqNVqiAKsI0xxFXuF0hcNeGEKg2DNEPEnxfYG"
        "IFFk7wKKrcUegRcQ+CEmb5NvbJK9doHoXIvOSsIjX7nIm7/3FcR35qw/do2wVCE3Putd"
        "Q+jBSCAIC0ixK/a5cVgYTCR6BexWOuUbhv9FXowoagqC2BpaNmPDpPSERguo+QHNqEJo"
        "PbzIZ+7ug8SB4Ytfe5Bet4tXCVh/3Y30qhGiGzN18ABjYyM0RqoEYdFNQGKGG5EYLvAQ"
        "heIXA57Dx5RrVTINW92cqakJZkd80rjniEF9wensIqc6xyn1fN52+3cRbIUsn1/l8uYS"
        "IPDx8AgQUmCNdmhAQGPQ6GEKFUYBY3M17nrlUe595yu47523M1Gs9VLKsStfb8w+/73y"
        "kjYAg3bL73/wg+zfv592p4MQgsmJCaanJh3td63K5NQkAFop1jc2HNAk12RpzlarhRCC"
        "9bV10iQhjEJ6vV4R/sPALbnwf4GtzQ2EENxzz2v44Ic+y7WNkFvGypTDYpLf4JJ5W1zR"
        "yIL1xw7nXEVBAGKxyIKpp0iC3d+FwJOSUhAReiGhX6Kz0UHVR1l7ywKjnzjD6ZPLBJUz"
        "3PeW2yH3WX/umkMolkskiWaxpQgl+NIjROCLQatx0GvY3kRki5qBywokCkEfS2w0Ha3o"
        "mpzEKBBQDXyqpRIhHjY3RLN15u44xGK8xYP3P07Sccp/7dVH6DVriM0u03vmmJxoMj7R"
        "oFaLQDpuBKUMRgq0EHgSjHF5uYuETLETwSCEhxUeSZwg84y7jkywd2qB1dV1jh8/zbmz"
        "F3n62GNcOHsCTMYP/MD38Td/9r14xmfl3AZXnlti6fwmq4stelsZeZwPF4d6gU+5VmZs"
        "qsH0/gn23jzLwdvnOXTbPKNTjeG1ppUGwUve43+zvGQNwAD59+yzz/HoI4/xmntezdmz"
        "56hWy4yPjzExPo61lvHxcaLIbYncarXodLoYbTBGs9Vq0ev1iaKIq1evFph8Qa+gBBus"
        "7I6iiFqtzs233MwnPvHH3Pfa13Lo8AJPPPUC1elbOb+ZYUTK3ilL4FnUoLpuKYpsg3VQ"
        "dgfeH15cMd5uEbqwVxKGEVFYIgrL+F5KZ3WTeL5G+qoJpu9f4dmnzqG9kDe+5jbCqMby"
        "8QtYpYkqJTKpiHs5OjNDvgEPZxDcYGCxRt1YRwuAHk7D5bh5oNyaYU+8FoRUfJ+S54M2"
        "ePWAyVsPUJ5p8vQLJzh28hSeUphGiSuv3E93vE7YTZiamWZmZpKJySajzSpB4Jh5tHVA"
        "Ii0kUlqkcRGRFHa76yIEiIBuNyaPO+wZCzl82wFq1QhTcJhcuvp1Hn70UdZWLnHk4AF+"
        "8F3v4c5X3MbaYod6s8q+V8xzx1tuohSFgEQrgzBim4ko8AijkFI1whPbXt1iC+JZkFJc"
        "1wM9/yPykjcAH/nIR4ZrxPv9Pnv2zDM62qRWr6GNYXp6aviclZVVsiwnz3NypVhfX8dq"
        "zdbmJsvLywRB4GjAkng4lmu0ptxoMjk5Rblc4pljT/Mv/n+/zMryBkh45e37MNax3Z5Y"
        "WWOi0mW6aQj9AbbduDy7KAYOiEGB7cm8bdVn0JYCQRgOJgojKpUK7U6MXm/Ru32apUQz"
        "82SL40+eotdOeeNr7uTA2BTXjp8hWe/hewFRvUTSz8hTVZD9eEWMLQFTcIJYrHVT7krg"
        "ugjSKWPFk0S+j28FwrjHBNWA0UMzjB5eYK3d4sGvPsDiygqhFHSmaly7bZ5+FBDGKZOz"
        "s8zMTjE9M87ERJNyOQJhsboYtBlU+uW2MRyMAmfasNWKUWnCzGjIkZvmGR9v4HmSbjfm"
        "oUeP8bGPfYZnnnqcEM173v5uvvdt30cpimhtdPB9Qa+lWL3aJYiWKFdCKtUS5UrkVpAH"
        "PkEY4AcBQkrkmsDzPILAJ4wCoiggKLgKX2qtvf8WeYkZAKdURjtGliRJ+djH/oi52TnW"
        "19cRUlCv1xkdHcX33Jc3PuYWMnS7XdZW19FaobQmjmO2tlpIKVleXibLMkpRRKfbQSuF"
        "9IovXQhq1ToHDx7izJmT5Nqy0inzL37p3yJ9wxvf9Dqmp2rMzY3Rjae5srjFCytLTEZt"
        "5sc0JV8MK9tikG87yB+DHQCDFtiLfrfgCY9yuUy5XKZSzqnXq3QXV0nilOT2cVJr2fds"
        "j6snL/LHK+u8+u5Xsv/VdxFvbLB1fpn+eoegFCG8AJW6ffbGWqwuMApFwVFYB1IqFUtT"
        "pCw2EujirZYllYkmIwfmKM+MspmlPPDUk5w+fQqpDKUoYOVgk5UbZohzRUkZ5vftYWpq"
        "kompUcYnRqjVy8776yL3lgJPGJRbfYSUAj/wyXXOxlaHpN9ndrzCkQP7mBhv4ElBHKcc"
        "e/4Cn/zUV/naV77M1uoVbj1yC3/5u97Nwb0LdHsd+r0Oge+jB/hK67ocOlfEvR6enzgA"
        "kucigFI5olQKCUtO6cNShM4tOrf4gcb3PXxfus+koIIfgH2+EwzDS8IA2MJbaG0x2pKl"
        "GfV6hS99+WucOXOGO19xF1euXCEIAkZGRmg0GiRpwlSjQa3mePMWF5eIkwRT0M5sbbXI"
        "sowgCFhdXS229kCSJO7LxUUZpahMsznG/J55PvCB3+V7vucdHD24l3/+vv+XlZUlTp66"
        "yHe//S3cdefNTI7XmBgr0+pOcvnyOs8sLjJejplvWmqVba9vMA4GtGMq2GEHBuCU4g9C"
        "EEYRlWrFrahKKyQjDXpXV+h1YjoHanTKgoPPC4KlHg/82QOc2r+Hm+64hbm7b4dM01vZ"
        "ore0SbYZo+Icoy25Umilsca4SRjrLm7pSUcyEngE1RKlRpVqs0Z5fBRViVjubvHI049z"
        "8eJFsn5CEPhk4xFXDk/SnhtFp4qRUoU9e/YwPjHKyGiD8fERmqN1yqWwACBJtNBQdENC"
        "6bodW+2EpeUNsixhZqrOjXceYWKsjpCSbj/h5KlrfP6L3+BLX/oK186fYLTe4B1v/kHu"
        "uvUeAl9weXEF35d4wkNpi68tnrL4vsXzLJ6S+IHrNghfIk3R5fBBC0uuNUIJpPXJjEud"
        "/EDi+T6e7yGLlWXSc5V/IYTr8MgC4SkHIK7BVfvSMA7XrwGwTvEHVWBjLEa5wlHazyj5"
        "FX7/9z9IvVpzhB15TrPZZGxsHM/36XS63HjjjfhBQK/X59q1pSHGPM9zlhaXkFLQbrdp"
        "t9qEYUiaZaRpUtB+uUijVmswMzOLUhnHj7/Ab/3mb/Ga17yer33m3Tzx9IM8fP9XefaZ"
        "Z3jtG97A29/xZm67+TBT41Wmxqu0urMsrrQ4ubxCeWOT6UbORMMnCjzX7TNghFMA4WaE"
        "gIGHcRdUEARUq1XyNCfPFHmak6YZ8dUVOot98madF147ztT5PtMXu6xeXWTp2gq18SYL"
        "h/Yzu7CXsb1TRNY4I5ppVJyhEoXNNUIV24k9380QBAEyDBChR6oVG+02zyye5eLSZTY2"
        "1pBK4Ycheq7Bxr5RNsdLJNZQSnKmJmaYmp2iXq8yMlpjdHyEsYkRqlU39ae1Y9MLfA/P"
        "9+hZWFtvs7zSwmjF/HSdAwsLjI/WCcOAfpzw1DOn+LMvPcrXv/4NLp16llpY5s6bX8/h"
        "A3dQKdW4dHUF33fRg+cJAukR+D5B6BH4HmHgEwQ+vu8T+BLfd3WawBcEocUoiY4EYURR"
        "r8lRmcX3iyWlgSoMAEhf4nueM5RSIAuDIKVDe0qBY3mSbr3ZtlG4fo3BdWUAnIewQ7pl"
        "NyRSDIoojVaGPMmxGZw8fobPfe7THDh4EGvtcIJvfn4P4+PjVKsVjhw5AsC5c+fpxzGy"
        "8LAXL1yk3W4TRRErKyvkO5iAlFZDhhopJJVKlQMHD/DMs8+wd89e7nvda/naF5+mWd3L"
        "u77nr3P2wnM8+eyDfPEzn+KJJ57g3vtez5ve/Bpuu/kQ46M1xpslevvGWV3tsLS4zMXL"
        "m4yGKfOjkmbVXZTKbBs5t3BEDDEBnpBUKyW0qmG0RuWKLMtIlYbVLVqbbfqVCteO1lnf"
        "V2b8UszktYzeVpfjX3+ak488R7lZpT4+wtjMJI3JUSqNOsFE2YX7wgOlyXoxvW5Mr92m"
        "dWWL1fY6G50W/V4fnabOs9VK9Pc1ae9pEk81yDDobkIjqDE9O8fYxCi1epl6o0ZzrE5z"
        "rO5Cf98pSRhI0lyzttnl8uIaaxstKuWIw/vHmJ0ZpV6r4ElJp5tw4thpvvDlh/jqVx7g"
        "yrmThFhuPnAnRw69ikq1gVIJvbiD53kYZclUOuyeeFI6BfYLY+B7+J5PELiwP/A9Ql8S"
        "RQFp5hiGS5FPGnv4foZfPMYPisP3imjA244GfBcxuYOhwnty5/2iiKoKoFcRLVxPcp0Y"
        "AFvgwXcqfnFfsXjBaoPODUk/J+srlq+tEsd9Tp8+Ra4cX//q+jKXr17gwIGD3HvvvSzs"
        "30e5XKbd7pImGf1ej6vXrrK0uITneaRZyurqKlI61t9ut+NeHIk1mnK5Rr0+wtT0FH/w"
        "4f/ED73nB/F8n+PPXiHXCVkOh/bfzsLemzh/9STHnn+YT//pH3P//V/hjle8gje++T7u"
        "ues2ZiebHFwYZ+9ck/WtmGtL6xxbW0Vc6zJZUcyP+ozXPAJfDAtzxoqCM1DgBwHVWhWj"
        "tetgWIOyzttErR6rGy22Wm2CWpXWwTIX9obUtxSTS4rRDYPpxvQ2eyyeuob1PIwnsL7D"
        "vAvpodFkWYbOlasRAtYXiNBDlAPy2TqdmRrxZJmkGqKNRaQpFT9ibHYPY2Pj1Bs1qvUK"
        "lVqZeqPK2HiTsYkmpSgiU5qV9RZXFtdZ2+wgpWBsrMY9dx5iYtx5+zRTXFta59nj53jg"
        "60/w2COPcu3SGQIEh/fextHDr2KkMYYxKcrEeIHnCnQMKMVd2iRFQZNWDPO4oUKLMQpj"
        "PTdrYBzuX+MoyLNMkSSSwPfxA6+4lQS+RxC4GkAQ+ASBhxd4+IHvUoECCOT5hdcvphs9"
        "TyJ9d3iFMfA8D+GB9AYgsevDEAhjjP12vgFbeHysLby9LZTfYJSbCzfGoDJD3E3ptvq0"
        "N7voXPAbv/N/8bFPfJBqxTH+KKUol8sO7ru1gZSCvQsL7N27j7n5BaYmHB4gz3OsMWxs"
        "bvDMsWeQnkccx1y+fJGiXI/RmumpeW666RZuuPko//ev/wpff/Ah9u47wr/+9U9hDXie"
        "I8AEnyCIUDrn3OUXeOrZB7i6eIGgUuGGW+7g1a+5m3vuvp2jB/fQqJcQAvpJztpGl6vX"
        "NthY3aCkY2ZqlrmxgLF6SDnyENIbovO0scT9mG63S6vVYX2jxfpmm3YnZnOrz8raJpvt"
        "DqmyyFKEVw3xAx8/tVS6gkbPo5xAKRcEqcLLMzzjlpQ4bn3QPuSBR171yUYCstESeaNC"
        "Xgrc5F+SI3JDpVSl2WwyOjZCrVajUqvQaNSo1yvU61UqtQoiiOh0YxZXN1lv9bAYmiNV"
        "ZqdHmZxwcGBjLGsbLU6dvcJTT53k8cee4vTpk7Q3V6iEVfbtuZmFvbdSr41jbIY1GZ63"
        "Xaj0xHZhDrZnB4Rwf3MK6iE9z/1e5O+BJ/B8UaQEHqHvEXhFsc+TRYoiCQbGwBf4nldE"
        "Bc5IeIGH73n4oY/0HHGM57u0YGAUZHE+91oewveQ/s704NtvBL6tBmCg/MYwXLFktFN6"
        "rQw616hck2eKXjel1+rTafVob3botGL6Scy/+9Cv8/RzDzM/u5fxiSkq5RrN0SbVSoUk"
        "6bO4eJWrVy+z1d5iZGSEW266jZtuvpWx8XGefeYZLl64SKlUYmV1hZXVRXzPw2LxPJ99"
        "ew7x5re8mWePP821q1d56qmn+MLnn+YLnzlGo1F1LS0rMNoWhsrieSHaaK4tXeCFU49z"
        "8eoZEp0zNTvLnXfdzWvufRW33HiAmakRKuUQayz9RLG+FbOy2qLX60EW0/AyRiuWiXpE"
        "s+5TiSTCWvpxQqvVYWPLHe1OQqvVZ32jw/pmi/XNDlvtHlmaIjwPrxRBFCJ833lLI/E0"
        "+MbiWYGQPjKQeKGHCD1s6INXXKAGhBZ4xiMKIqqVKiONEUZHHaKvPlKlVqtSqpQRnkea"
        "azpxRquX0s9ySqWAyckmU5NNJkbrVColrLV0egmXr67yxFMneOSxZzh98hTrS5cxeUyj"
        "Ps387E3Mzx6hXK5ijVu97ZRMIKVXkLM60hQhKIyAUyyvIG6VQji8g+c5oyFwOb3nFYZA"
        "EAQuz/c9WcC5RQHv9fA8MewA+IE3fJyrJwzSAh8/9PACH0/IokhYRAF+YQQCifTda/pB"
        "kUJ4oqAn+PYbgW9bCjBUfl30hbVBK43KB7eaPNUuPOsndNsx3Vaf1laP1maHVqtDp5vw"
        "lle9F515vHDuETq9Nvv2HARhSZKEkcYIR4/czNEjN9Hrd7h85SKPPf4IX3/oAQ4ePMTE"
        "xBSNRp1+v0+73Rp+GcYYarUy9Uad/Qf28/sf+o/81E/9NMbA44+d3lZ23yvCT12g/C1Z"
        "7nYJTE/tY3pqgXZ7k/OXnuPshWf5wqc/zoNf+yoLB49wy603cfvtN3L00ALTk032ztRZ"
        "mG+QKUunl7K51Wd1s8W5pT76UkLFyxmvCBplSckrUWtYgsijUc8YqUfUyoJ6GUYqAa1G"
        "ma1OQrsX0+9nqFbMAOlnhcAKg8EipIcfuL0FfuK5Qpn08T2PqBRRqVSpN0ZoNEao1WuU"
        "ymWCMCSI3NHXgtZWQr6RoI0hKAWMNKvsOzjD2Gideq1MGDpC1E63z6nj5zj+wjmOP3eK"
        "kyfPcOXSBfJ+h1IYMj26l+nJIzSbs0RhCCiytOO8t/TcoNWQU2F7klcOFV4O82+vABSJ"
        "4j6vQPB5nkRK8KRwHYPCkLijKOHvUEiBLe4fXLQMB5hMgVS0xTQj0o1bWyEwwiKMK64O"
        "+MWtKFiPjcAOuj1DgNi3T66LGoDjqtvO97UyaOX495TS5JkmTxVZqkgzRW6s46FTOd0k"
        "59Yb3oofNDh76VHOnjvJ+PgU4+OTJHGfUlRy7LyliKOHb+TAwiEWl69x8uQLnDp1grm5"
        "eSYnp1FKIYQsyEUslXKNffsW2NzaoLW1xXt+4D2cPrXIqZOXaVRr9PsONuwHPkJ6CAzC"
        "Wnzf9bqVzlDGUKnWuePWN3LzDfewsn6F0+ef5eKJFzj5zBN89lMN9i4c4siNN3LzTUc4"
        "engPe+cnadYrTDTLqD2j9JOMTjel20tod2IWOylpP8FmwvXprY/NBTkWSpJqs4RfSqg3"
        "c+Ikp9dP6Pczstx9ltoaN9NvLAiJ70d4vkcQhESlEpVKlbBUplSpEEYVPD/C+gEd49OJ"
        "LSJXRFpSFgG1esRIs85os8ZIo0ytWqZccpt+slzR6vS5cu0yz71wliefOs7pU2dYX1ki"
        "67XxkNSrE+zffwtjo3uIwmqh3BqlE3zfx5PBUOm3FZ3t8H+g9FIWHth5bk8OjITz6i4v"
        "d5GDL0WRBjiP7XvesMfvnusii+FzvO3XGAz/DKKEYQtwB4aLoR0ZzFR884W+4+frQL5t"
        "BmBg+aRHAX6TSAsedrgr01rPFbwih84KwoAoCslyQ1lbKsrQV4Z+njM7cytGVFleOcny"
        "yjlWVhcZG51gZGSUSrlMpVKhVIrwPZ+x0Unuu2+aVmuLk6de4Nixp5DSIyqVii/fp1ar"
        "c+ToYe7/2pe59Zbb2Lf3AP/2//1T1tc2CH0fi/MCkQ3xgsAVpKwtRkoKrj8j0FqTZn0E"
        "ktmpg8xMHaTbbXFt6TwXLj/P2eee47mnHufz9SbTs/Ps3b/A0SMHufHoAfbtm2N8rM7Y"
        "aJWZyTpCuO25SZoT9zN6vYROp8/mVod4o0PbdujpmFQ5gqvcZqSkGD+HPEcahdUGrHHv"
        "DzezYD0PwghbLpNHZWS5hC5HmFJIuVqmMVKhMVKh2awyNlqj0ahQrZSIohApBMa6hZ69"
        "OOXytUUuXlri/IUrnDx5htOnz7B87Qp5HBP5AZVKk6mpW2jWZ6hWRwnDqHCGbu+C7wf4"
        "vlNWr2inDRRtWHgr8nun0B7CKwxAocSDlMCTDlXoeS6E9ySFgnv4RYjvHi+Grzdo88ki"
        "SnDhvxh2FjxfutC/COtlsddQSnctD843wAmIIlx5MUMzL5r9+HbKtzUCGIZ0whZW1WK0"
        "h+drlK8RfgHa8IsvxXP5lh8GeKEPgY/2Q/BdjquMRsoK1eocm61zbGxcY3NznWrVVfPr"
        "tTqVcmUIAQ3DErffdiebG+tcvHSe1bVlBIIjR44yPT1NvV7l0Ucf5ud+7p9x6sQV/uxz"
        "DxAEFbrdLka7qTBZfMleELgJMQFC6AHa3yUG0vHd5XmMMhbfj1jYcwtzMzfQam2wun6Z"
        "lbXLbFy5xtVzZ3j4a1+h1mgwPTvPwv797D+wwJ49M8zPjjMxPkKjVqLZqDAxVsNoQ54r"
        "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"
        "/h+X7ygD8OfJtmF48ddpX/TTN1mP4eN3KFnxt6Giv4jRY/tUA0UensruUOQCAmp3Klwx"
        "qw9iOBhlX3Te7SjHDOCnLzI0O16H7Vu70yBgh6vAKDz/wPfv9G4v+nx20puLHbzFYsc5"
        "digcWFf4EsVm4h2f4TAXHtJ/vXhWXkj3uexk2pFFyCGKxw7DhJ2fpfjmb3X4ktv/04u8"
        "NcPX3pWXiQH4ThE7sFPfFLUUfy1uC0XdQajyzX93v1m+lX/78xRD4KKXoVK9+HQ7zjS4"
        "YxC5/A9q2vD//S/ctyv/XbJrAF4m8l/yeC+OOHbl5SLXFRBoV/7nid1V7l35FvKdSXa+"
        "K7uyK/9VsmsAdmVXXsayawB2ZVdexrJrAHZlV17GsmsAdmVXXsayawB2ZVdexrJrAHZl"
        "V17GsmsAdmVXXsayawB2ZVdexrJrAHZlV17GsmsAdmVXXsayawB2ZVdexrJrAHZlV17G"
        "smsAdmVXXsayawB2ZVdexrJrAHZlV17GsmsAdmVXXsayawB2ZVdexrJrAHZlV17GsmsA"
        "dmVXXsayawB2ZVdexrJrAHZlV17GsmsAdmVXXsayawB2ZVdexrJrAHZlV17GsmsAdmVX"
        "XsayawB2ZVdexrJrAHZlV17GsmsAdmVXXsayawB2ZVdepiIQuwZgV3bl5SkCgP8/rluP"
        "8bS/0sIAAAAASUVORK5CYII="
    ),
}

# Lingue disponibili nell'interfaccia (codice -> nome mostrato nel selettore).
LANGUAGES = {"it": "Italiano", "en": "English"}
DEFAULT_LANG = "it"

# Icone (glifi Unicode) mostrate a fianco del testo dei pulsanti. Per restare a
# libreria standard NON si usano file immagine: alcuni glifi sono emoji
# (sfoglia/cerca/salva/cestina), altri semplici dingbat quasi sempre presenti
# nei font di sistema (spunte, frecce). All'avvio un test verifica quali glifi
# il font sa disegnare: quelli non disponibili vengono semplicemente omessi, in
# modo da non mostrare quadratini "tofu". Vedi App._probe_icons() / App._ic().
ICONS = {
    "browse": "📂",
    "scan": "🔍",
    "select_all": "☑",
    "deselect_all": "☐",
    "save_sel": "💾",
    "restore_sel": "↩",
    "remove_bak": "🗑",
    "apply": "✔",
    "save": "💾",
    "cancel": "✖",
    "restore_defaults": "⟲",
    "close": "✖",
}

# Valore predefinito della preferenza "mostra icone sui pulsanti".
DEFAULT_SHOW_ICONS = True

# Valore predefinito della preferenza "cursore sui pulsanti disabilitati"
# (una checkbox salvata nel JSON). Usato anche dal pulsante di ripristino.
DEFAULT_CURSOR_ON_DISABLED = True

# Limiti (in punti) per la dimensione del testo scelta dall'utente.
MIN_FONT_SIZE = 9
MAX_FONT_SIZE = 18

# Dimensione iniziale (in pixel) della finestra principale.
DEFAULT_WIN_W = 1060
DEFAULT_WIN_H = 760

# Avviso di licenza GPL v2 (testo standard raccomandato dalla FSF). Il testo
# COMPLETO e legalmente autoritativo è quello originale in inglese.
GPL2_NOTICE_IT = """\
Questo programma è software libero: puoi ridistribuirlo e/o modificarlo
secondo i termini della GNU General Public License come pubblicata dalla
Free Software Foundation, versione 2 della Licenza, oppure (a tua scelta)
una qualsiasi versione successiva.

Questo programma è distribuito nella speranza che sia utile, ma SENZA ALCUNA
GARANZIA; senza neppure la garanzia implicita di COMMERCIABILITÀ o IDONEITÀ
PER UN PARTICOLARE SCOPO. Consulta la GNU General Public License per maggiori
dettagli.

Dovresti aver ricevuto una copia della GNU General Public License insieme a
questo programma; in caso contrario, scrivi alla Free Software Foundation,
Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.

Il testo completo e ufficiale (in inglese) della licenza è disponibile nel
file COPYING / LICENSE del progetto oppure su:

    https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
"""

GPL2_NOTICE_EN = """\
This program is free software; you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation; either version 2 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License along
with this program; if not, write to the Free Software Foundation, Inc.,
51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.

The full official text of the license is available in the project's
COPYING / LICENSE file or at:

    https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
"""

# ─── Traduzioni dell'interfaccia (it/en) ─────────────────────────────────────
# Ogni chiave è un identificatore semantico. I testi con {segnaposto} vengono
# riempiti con str.format(...).
TRANSLATIONS: dict[str, dict[str, str]] = {
    "it": {
        "app_title": "Songpress++ — Aggiorna versione",
        "subtitle": "Aggiorna il numero di versione nei file del progetto, "
                    "con anteprima",
        # menu
        "menu_file": "File",
        "menu_options": "Opzioni…",
        "menu_exit": "Esci",
        "menu_help": "?",
        "menu_about": "Informazioni / Crediti…",
        "menu_license": "Licenza (GPL v2)…",
        "menu_colors": "Descrizione dei colori…",
        # header / top / azioni
        "lbl_language": "Lingua:",
        "lbl_project_dir": "Cartella progetto:",
        "dir_none": "(nessuna)",
        "btn_browse": "Sfoglia…",
        "lbl_current": "Versione attuale:",
        "current_placeholder": "—",
        "lbl_new": "Nuova versione:",
        "valid_ok": "✓ formato valido",
        "valid_bad": "✗ usa il formato X.Y.Z",
        "btn_scan": "Analizza / Anteprima",
        "btn_select_all": "Seleziona tutto",
        "btn_deselect_all": "Deseleziona tutto",
        "btn_save_sel": "Salva selezione",
        "btn_restore_sel": "Ripristina selezione",
        "sel_saved": "Stato delle caselle salvato in {path}.",
        "sel_restored": "Stato delle caselle ripristinato ({n} caselle).",
        "sel_none_saved": "Nessuno stato delle caselle salvato nel file JSON.",
        "sel_no_rows": "Esegui prima «Analizza / Anteprima».",
        "sel_nothing_to_save": "Niente da salvare: esegui prima "
                               "«Analizza / Anteprima».",
        "chk_backup": "Crea backup .bak",
        "btn_remove_bak": "Rimuovi i backup .bak",
        "btn_apply": "Applica modifiche",
        "frame_occurrences": "Occorrenze trovate",
        "frame_log": "Log",
        "btn_close": "Chiudi",
        # opzioni / preferenze
        "options_title": "Opzioni",
        "opt_font_family": "Tipo di carattere:",
        "opt_font_size": "Dimensione:",
        "opt_cursor": "Cambia il cursore sui pulsanti disabilitati",
        "opt_show_icons": "Mostra le icone sui pulsanti",
        "opt_preview": "Anteprima:",
        "opt_preview_text": "Ma la volpe, col suo balzo, raggiunse il quieto "
                           "Fido — Aa Bb 0123",
        "btn_save": "Salva",
        "btn_cancel": "Annulla",
        "btn_restore_defaults": "Ripristina predefiniti",
        "prefs_restored": "Valori predefiniti ripristinati (premi «Salva» "
                          "per scriverli nel file JSON).",
        "prefs_saved": "Preferenze salvate in {path}.",
        "prefs_error": "Impossibile salvare le preferenze: {exc}",
        # tipologie (kind)
        "kind_project": "versione progetto",
        "kind_deb": "nome pacchetto .deb",
        "kind_zip": "nome ZIP portabile",
        "kind_version_assign": 'riga version = "…"',
        "kind_tag": "tag versione (vX.Y.Z)",
        "kind_dependency": "versione dipendenza",
        "kind_historical": "rif. storico",
        "kind_other": "altro",
        # righe
        "row_meta": "riga {line}: {old} → {new}",
        "not_found": "(non trovata)",
        # informazioni / crediti
        "about_title": "Informazioni",
        "about_body": (
            "{title}\n"
            "Versione {version}\n\n"
            "Aggiorna in modo sicuro il numero di versione nei file del\n"
            "progetto (pyproject.toml, README.md, README_italian.md e, se\n"
            "presenti, i README della build portabile e le guide di\n"
            "installazione .deb in build_deb/), con anteprima e conferma\n"
            "di ogni singola occorrenza.\n\n"
            "Autore: {author}\n{url}\n{copyright}\n\n"
            "Licenza: GNU General Public License v2\n"
            "Dipendenze: solo libreria standard (tkinter)."
        ),
        # licenza
        "license_title": "Licenza — GNU General Public License v2",
        # legenda colori
        "colors_title": "Descrizione dei colori",
        "colors_intro": "Colori usati nell'elenco delle occorrenze:",
        "colors_program": "versione del programma — pre-selezionata "
                          "(progetto, nome .deb, ZIP portabile, riga "
                          "version = \"…\", tag vX.Y.Z)",
        "colors_dependency": "versione di una dipendenza — esclusa "
                            "(es. wxPython 4.2.3)",
        "colors_historical": "riferimento storico a un rilascio passato — "
                            "escluso (es. «Fino alla 7.0.1»)",
        "colors_other": "altra occorrenza — non selezionata",
        "colors_log_intro": "Colori del riquadro Log:",
        "colors_log_info": "informazione",
        "colors_log_ok": "operazione riuscita",
        "colors_log_warn": "avviso",
        "colors_log_err": "errore",
        # messaggi / log
        "lang_changed": "Lingua impostata: {lang}",
        "filedialog_title": "Seleziona la cartella del progetto",
        "no_project": "Nessun progetto caricato.",
        "invalid_version_title": "Versione non valida",
        "invalid_version_msg": "Inserisci una nuova versione nel formato "
                              "X.Y.Z (es. 8.1.0).",
        "no_occurrences": "Nessuna occorrenza di versione trovata.",
        "found_summary": "Trovate {total} occorrenze — {selected} "
                        "pre-selezionate (versione del programma). "
                        "Controlla e conferma.",
        "excluded_hist": "{n} riferimenti storici esclusi "
                        "(es. «Fino alla 7.0.1»).",
        "excluded_dep": "{n} versioni di dipendenze escluse "
                       "(es. «wxPython 4.2.3»).",
        "required_format": "Formato richiesto: X.Y.Z",
        "nothing_title": "Niente da fare",
        "nothing_msg": "Nessuna occorrenza selezionata.",
        "confirm_title": "Conferma",
        "confirm_msg": "Applicare la versione {new} a {n} occorrenze "
                      "in {files} file?",
        "confirm_backup": "\n\nVerrà creato un backup .bak di ogni file.",
        # rimozione backup .bak
        "rmbak_none_title": "Nessun backup",
        "rmbak_none_msg": "Non ci sono file .bak da rimuovere.",
        "rmbak_no_project": "Carica prima un progetto: nessun file da "
                            "controllare.",
        "rmbak_confirm_title": "Conferma rimozione backup",
        "rmbak_confirm_trash": "Stai per spostare nel cestino {n} file .bak:"
                               "\n\n{names}\n\nVuoi procedere?",
        "rmbak_confirm_delete": "ATTENZIONE: il cestino non è disponibile su "
                                "questo sistema.\nStai per ELIMINARE "
                                "DEFINITIVAMENTE {n} file .bak:\n\n{names}\n\n"
                                "L'operazione non è reversibile. Procedere?",
        "rmbak_done_title": "Backup rimossi",
        "rmbak_done_trash": "{n} file .bak spostati nel cestino.",
        "rmbak_done_delete": "{n} file .bak eliminati definitivamente.",
        "rmbak_done_errors": "{n} file non rimossi (vedi il log).",
        "log_bak_trashed": "Cestinato: {name}",
        "log_bak_deleted": "Eliminato: {name}",
        "log_bak_error": "Impossibile rimuovere {name}: {exc}",
        "log_backup": "Backup: {name}",
        "log_write_error": "ERRORE scrivendo {name}: {exc}",
        "write_error_title": "Errore di scrittura",
        "log_file_updated": "{name}: {n} occorrenze aggiornate a {new}.",
        "log_completed": "Completato: {occ} occorrenze in {files} file. "
                        "Versione ora {new}.",
        "done_title": "Fatto",
        "done_msg": "Aggiornate {occ} occorrenze in {files} file.\n"
                   "Versione del progetto: {new}",
        "missing_files": "File mancanti in questa cartella: {names}",
        "missing_hint": "Seleziona la cartella che contiene pyproject.toml, "
                       "README.md e README_italian.md.",
        "project_loaded": "Progetto caricato: {folder}",
        "current_in_pyproject": "Versione attuale in pyproject.toml: {v}",
        "extra_found": "File aggiuntivi trovati: {names}",
    },
    "en": {
        "app_title": "Songpress++ — Update version",
        "subtitle": "Update the version number in the project files, "
                    "with preview",
        # menu
        "menu_file": "File",
        "menu_options": "Options…",
        "menu_exit": "Exit",
        "menu_help": "?",
        "menu_about": "About / Credits…",
        "menu_license": "License (GPL v2)…",
        "menu_colors": "Colour legend…",
        # header / top / actions
        "lbl_language": "Language:",
        "lbl_project_dir": "Project folder:",
        "dir_none": "(none)",
        "btn_browse": "Browse…",
        "lbl_current": "Current version:",
        "current_placeholder": "—",
        "lbl_new": "New version:",
        "valid_ok": "✓ valid format",
        "valid_bad": "✗ use the format X.Y.Z",
        "btn_scan": "Analyse / Preview",
        "btn_select_all": "Select all",
        "btn_deselect_all": "Deselect all",
        "btn_save_sel": "Save selection",
        "btn_restore_sel": "Restore selection",
        "sel_saved": "Checkbox state saved to {path}.",
        "sel_restored": "Checkbox state restored ({n} checkboxes).",
        "sel_none_saved": "No checkbox state saved in the JSON file.",
        "sel_no_rows": "Run \"Analyse / Preview\" first.",
        "sel_nothing_to_save": "Nothing to save: run \"Analyse / Preview\" "
                               "first.",
        "chk_backup": "Create .bak backup",
        "btn_remove_bak": "Remove .bak backups",
        "btn_apply": "Apply changes",
        "frame_occurrences": "Occurrences found",
        "frame_log": "Log",
        "btn_close": "Close",
        # options / preferences
        "options_title": "Options",
        "opt_font_family": "Font family:",
        "opt_font_size": "Size:",
        "opt_cursor": "Change the cursor on disabled buttons",
        "opt_show_icons": "Show icons on buttons",
        "opt_preview": "Preview:",
        "opt_preview_text": "The quick brown fox jumps over the lazy dog "
                           "— Aa Bb 0123",
        "btn_save": "Save",
        "btn_cancel": "Cancel",
        "btn_restore_defaults": "Restore defaults",
        "prefs_restored": "Default values restored (press \"Save\" to write "
                          "them to the JSON file).",
        "prefs_saved": "Preferences saved to {path}.",
        "prefs_error": "Could not save preferences: {exc}",
        # kinds
        "kind_project": "project version",
        "kind_deb": ".deb package name",
        "kind_zip": "portable ZIP name",
        "kind_version_assign": 'version = "…" line',
        "kind_tag": "version tag (vX.Y.Z)",
        "kind_dependency": "dependency version",
        "kind_historical": "historical ref.",
        "kind_other": "other",
        # rows
        "row_meta": "line {line}: {old} → {new}",
        "not_found": "(not found)",
        # about / credits
        "about_title": "About",
        "about_body": (
            "{title}\n"
            "Version {version}\n\n"
            "Safely updates the version number across the project files\n"
            "(pyproject.toml, README.md, README_italian.md and, if present,\n"
            "the portable-build READMEs and the .deb installation guides in\n"
            "build_deb/), with a preview and per-occurrence confirmation.\n\n"
            "Author: {author}\n{url}\n{copyright}\n\n"
            "License: GNU General Public License v2\n"
            "Dependencies: standard library only (tkinter)."
        ),
        # license
        "license_title": "License — GNU General Public License v2",
        # colour legend
        "colors_title": "Colour legend",
        "colors_intro": "Colours used in the occurrences list:",
        "colors_program": "program version — pre-selected "
                          "(project, .deb name, portable ZIP, version = \"…\" "
                          "line, vX.Y.Z tag)",
        "colors_dependency": "a dependency version — excluded "
                            "(e.g. wxPython 4.2.3)",
        "colors_historical": "historical reference to a past release — "
                            "excluded (e.g. \"Up to 7.0.1\")",
        "colors_other": "other occurrence — not selected",
        "colors_log_intro": "Colours in the Log panel:",
        "colors_log_info": "information",
        "colors_log_ok": "operation succeeded",
        "colors_log_warn": "warning",
        "colors_log_err": "error",
        # messages / log
        "lang_changed": "Language set to: {lang}",
        "filedialog_title": "Select the project folder",
        "no_project": "No project loaded.",
        "invalid_version_title": "Invalid version",
        "invalid_version_msg": "Enter a new version in the format "
                              "X.Y.Z (e.g. 8.1.0).",
        "no_occurrences": "No version occurrence found.",
        "found_summary": "Found {total} occurrences — {selected} "
                        "pre-selected (program version). Review and confirm.",
        "excluded_hist": "{n} historical references excluded "
                        "(e.g. \"Up to 7.0.1\").",
        "excluded_dep": "{n} dependency versions excluded "
                       "(e.g. \"wxPython 4.2.3\").",
        "required_format": "Required format: X.Y.Z",
        "nothing_title": "Nothing to do",
        "nothing_msg": "No occurrence selected.",
        "confirm_title": "Confirm",
        "confirm_msg": "Apply version {new} to {n} occurrences "
                      "in {files} files?",
        "confirm_backup": "\n\nA .bak backup of every file will be created.",
        # .bak backup removal
        "rmbak_none_title": "No backups",
        "rmbak_none_msg": "There are no .bak files to remove.",
        "rmbak_no_project": "Load a project first: there are no files to "
                            "check.",
        "rmbak_confirm_title": "Confirm backup removal",
        "rmbak_confirm_trash": "You are about to move {n} .bak files to the "
                               "trash:\n\n{names}\n\nDo you want to proceed?",
        "rmbak_confirm_delete": "WARNING: the trash is not available on this "
                                "system.\nYou are about to PERMANENTLY DELETE "
                                "{n} .bak files:\n\n{names}\n\nThis cannot be "
                                "undone. Proceed?",
        "rmbak_done_title": "Backups removed",
        "rmbak_done_trash": "{n} .bak files moved to the trash.",
        "rmbak_done_delete": "{n} .bak files permanently deleted.",
        "rmbak_done_errors": "{n} files not removed (see the log).",
        "log_bak_trashed": "Moved to trash: {name}",
        "log_bak_deleted": "Deleted: {name}",
        "log_bak_error": "Could not remove {name}: {exc}",
        "log_backup": "Backup: {name}",
        "log_write_error": "ERROR writing {name}: {exc}",
        "write_error_title": "Write error",
        "log_file_updated": "{name}: {n} occurrences updated to {new}.",
        "log_completed": "Done: {occ} occurrences in {files} files. "
                        "Version now {new}.",
        "done_title": "Done",
        "done_msg": "Updated {occ} occurrences in {files} files.\n"
                   "Project version: {new}",
        "missing_files": "Files missing in this folder: {names}",
        "missing_hint": "Select the folder containing pyproject.toml, "
                       "README.md and README_italian.md.",
        "project_loaded": "Project loaded: {folder}",
        "current_in_pyproject": "Current version in pyproject.toml: {v}",
        "extra_found": "Extra files found: {names}",
    },
}

# Testo dell'avviso di licenza per lingua.
_LICENSE_NOTICE = {"it": GPL2_NOTICE_IT, "en": GPL2_NOTICE_EN}


# ─── Preferenze (salvate in un file JSON a fianco a questo script) ────────────
def prefs_path() -> Path:
    """Percorso del file di preferenze, accanto a questo file .py."""
    try:
        base = Path(__file__).resolve()
    except NameError:  # __file__ non disponibile in contesti particolari
        base = (Path.cwd() / "aggiorna_versione_gui.py").resolve()
    return base.with_suffix(".prefs.json")


def load_prefs() -> dict[str, Any]:
    """Carica le preferenze (dict vuoto se il file manca o è illeggibile)."""
    try:
        data = json.loads(prefs_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_prefs(prefs: dict[str, Any]) -> Path:
    """Salva le preferenze nel file JSON e ne restituisce il percorso."""
    path = prefs_path()
    path.write_text(json.dumps(prefs, indent=2, ensure_ascii=False),
                    encoding="utf-8")
    return path


def _launch_gui() -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter import font as tkfont

    # ---- palette log (coerente con lo stile degli altri strumenti) ---------
    C_INFO = "#1565c0"
    C_OK = "#2e7d32"
    C_WARN = "#e65100"
    C_ERR = "#c62828"
    C_OTHER = "#777777"

    # ---- colori dell'interfaccia ------------------------------------------
    BG = "#f3f5f9"          # sfondo della finestra
    CARD = "#ffffff"        # riquadri
    FG = "#1f2937"
    MUTED = "#6b7280"
    BORDER = "#dde2ea"
    ACCENT = "#2563eb"
    ACCENT_DARK = "#1d4ed8"
    HEADER = "#1e293b"
    HEADER_MUTED = "#cbd5e1"
    BAND = "#eef1f6"        # intestazione di ogni file nell'elenco
    # Sfondo tenue delle etichette di tipologia, per colore del testo
    TINT = {C_OK: "#ecfdf3", C_WARN: "#fff3e0", C_ERR: "#fef2f2",
            C_OTHER: "#f3f4f6"}

    @dataclass
    class FileState:
        path: Path
        text: str
        candidates: list[Candidate] = field(default_factory=list)

    class App(tk.Tk):
        def __init__(self) -> None:
            super().__init__()
            self._set_icon()
            self.lang = DEFAULT_LANG
            self.geometry(f"{DEFAULT_WIN_W}x{DEFAULT_WIN_H}")
            self.minsize(820, 560)

            self.project_dir: Path | None = None
            self.files: dict[str, FileState] = {}
            # Ordine dei file da mostrare/elaborare (core + eventuali extra).
            self.file_order: list[str] = list(FILE_NAMES)
            self.current_version: str | None = None
            self.row_vars: list[tuple[Candidate, tk.BooleanVar]] = []
            # Master-checkbox per file (abilita/disabilita le figlie) e
            # riferimenti alle checkbox figlie, raggruppate per nome file.
            self.file_enabled: dict[str, tk.BooleanVar] = {}
            self.file_children: dict[
                str, list[tuple[tk.BooleanVar, ttk.Checkbutton]]] = {}

            # --- font riconfigurabili + preferenze -------------------------
            # Font "base" (proporzionale) e derivati (grassetto, entry) più i
            # font monospazio per log e anteprima. Vengono riconfigurati da
            # _apply_fonts() secondo le preferenze dell'utente.
            self.font_title = tkfont.Font()
            self.font_default = tkfont.Font()
            self.font_bold = tkfont.Font()
            self.font_entry = tkfont.Font()
            self.font_mono = tkfont.Font(font="TkFixedFont")
            self.font_mono_small = tkfont.Font(font="TkFixedFont")

            default_family = tkfont.nametofont("TkDefaultFont").actual("family")
            default_size = tkfont.nametofont("TkDefaultFont").actual("size")
            if not isinstance(default_size, int) or default_size <= 0:
                default_size = 10
            # Valori predefiniti dell'applicazione (usati dal pulsante
            # "Ripristina predefiniti" nella finestra Opzioni).
            self.default_family = str(default_family)
            self.default_size = max(MIN_FONT_SIZE,
                                    min(int(default_size), MAX_FONT_SIZE))
            self.default_cursor_disabled = DEFAULT_CURSOR_ON_DISABLED
            prefs = load_prefs()
            # Lingua salvata (se valida), altrimenti quella predefinita.
            lang_pref = prefs.get("language")
            if lang_pref in LANGUAGES:
                self.lang = lang_pref
            self.pref_family = str(prefs.get("font_family") or default_family)
            try:
                self.pref_size = int(prefs.get("font_size") or default_size)
            except (TypeError, ValueError):
                self.pref_size = default_size
            self.pref_size = max(MIN_FONT_SIZE,
                                 min(self.pref_size, MAX_FONT_SIZE))
            # Preferenza: cambiare il cursore sui pulsanti disabilitati?
            self.pref_cursor_disabled = bool(
                prefs.get("cursor_on_disabled", DEFAULT_CURSOR_ON_DISABLED))
            # Preferenza: mostrare le icone sui pulsanti?
            self.pref_show_icons = bool(
                prefs.get("show_icons", DEFAULT_SHOW_ICONS))
            self._apply_style()
            self._apply_fonts()

            # Quali glifi-icona il font corrente sa disegnare (per non mostrare
            # quadratini su sistemi senza emoji). Dipende dai font: va calcolato
            # dopo _apply_fonts().
            self._icon_glyphs = self._probe_icons()

            # Cursore da mostrare sui controlli disabilitati (non cliccabili).
            self._disabled_cursor = self._resolve_disabled_cursor()
            self._cursor_widgets: list[ttk.Widget] = []

            self._build_ui()
            # Casella "Crea backup" salvata nel JSON (se presente).
            saved_sel = prefs.get("checkbox_state")
            if isinstance(saved_sel, dict) and isinstance(
                    saved_sel.get("backup"), bool):
                self.backup_var.set(saved_sel["backup"])
            # Prova a caricare la cartella corrente all'avvio.
            self._try_load(Path.cwd())
            # Se il font salvato è grande, allarga la finestra di conseguenza.
            self._fit_to_content()

        def _set_icon(self) -> None:
            """Icona della finestra principale e di quelle aperte in seguito."""
            try:
                # Il riferimento in self evita che le immagini vengano eliminate
                self._icon_images = [
                    tk.PhotoImage(master=self, data=ICON_PNG[size])
                    for size in sorted(ICON_PNG, reverse=True)]
                self.iconphoto(True, *self._icon_images)
            except tk.TclError:
                pass  # Tk senza supporto PNG: resta l'icona predefinita

        # ---------- stile --------------------------------------------------
        def _apply_style(self) -> None:
            """Tema e colori dei controlli (i caratteri sono a parte)."""
            self.configure(bg=BG)
            style = ttk.Style(self)
            if "clam" in style.theme_names():
                style.theme_use("clam")
            style.configure(".", background=BG, foreground=FG)

            for name, base, text, edge, over in (
                    ("TButton", CARD, FG, BORDER, "#e8edf5"),
                    ("Primary.TButton", ACCENT, CARD, ACCENT, ACCENT_DARK)):
                style.configure(name, background=base, foreground=text,
                                bordercolor=edge, lightcolor=base,
                                darkcolor=base, focuscolor=text,
                                padding=(10, 5), relief="flat")
                style.map(name,
                          background=[("disabled", BAND), ("pressed", over),
                                      ("active", over)],
                          foreground=[("disabled", "#9ca3af")],
                          bordercolor=[("disabled", BORDER)],
                          lightcolor=[("disabled", BAND), ("active", over)],
                          darkcolor=[("disabled", BAND), ("active", over)])

            style.configure("Card.TFrame", background=CARD)
            style.configure("Card.TLabel", background=CARD)
            style.configure("Muted.Card.TLabel", foreground=MUTED)
            style.configure("Band.TFrame", background=BAND)
            style.configure("Band.TLabel", background=BAND)
            for name, base in (("TCheckbutton", BG),
                               ("Card.TCheckbutton", CARD),
                               ("Band.TCheckbutton", BAND)):
                style.configure(name, background=base)
                style.map(name, background=[("active", base)],
                          indicatorbackground=[
                              ("disabled", BAND), ("selected", ACCENT),
                              ("!selected", CARD)],
                          indicatorforeground=[("selected", CARD)])

            style.configure("TLabelframe", background=BG, bordercolor=BORDER,
                            lightcolor=BORDER, darkcolor=BORDER)
            style.configure("TLabelframe.Label", background=BG,
                            foreground=MUTED)
            for name in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
                style.configure(name, background="#cbd5e1", troughcolor=BG,
                                bordercolor=BG, arrowcolor=MUTED,
                                lightcolor="#cbd5e1", darkcolor="#cbd5e1")
            for name in ("TEntry", "TCombobox", "TSpinbox"):
                style.configure(name, fieldbackground=CARD,
                                bordercolor=BORDER, lightcolor=BORDER,
                                darkcolor=BORDER)
                style.map(name, bordercolor=[("focus", ACCENT)],
                          fieldbackground=[("readonly", CARD)])

        # ---------- traduzioni ---------------------------------------------
        def t(self, key: str, **kw: object) -> str:
            """Restituisce la stringa tradotta per la lingua corrente."""
            template = TRANSLATIONS.get(self.lang, {}).get(key)
            if template is None:
                template = TRANSLATIONS[DEFAULT_LANG].get(key, key)
            return template.format(**kw) if kw else template

        def _kind_label(self, kind: str) -> str:
            """Etichetta tradotta della tipologia di occorrenza."""
            return self.t(f"kind_{kind}")

        # ---------- icone dei pulsanti -------------------------------------
        def _probe_icons(self) -> dict[str, str]:
            """Rileva quali glifi di ICONS il font corrente sa disegnare.

            Euristica: un glifo assente viene reso con la stessa larghezza del
            carattere-sentinella U+FFFF (il quadratino "tofu"). Se la larghezza
            del glifo differisce, il font ha una forma propria e lo teniamo;
            altrimenti lo omettiamo, così sui sistemi senza emoji i pulsanti
            restano solo testuali invece di mostrare quadratini.
            """
            probe = tkfont.Font(font=self.font_default)
            try:
                miss = probe.measure("\uFFFF")
            except tk.TclError:
                miss = 0
            usable: dict[str, str] = {}
            for name, glyph in ICONS.items():
                keep = False
                try:
                    w = probe.measure(glyph)
                    # Scarto sia il "tofu" singolo (w == miss) sia il doppio
                    # riquadro (w == 2*miss) con cui certi Tk rendono le emoji
                    # non supportate.
                    if w > 0 and (miss <= 0 or (w != miss and w != 2 * miss)):
                        keep = True
                except tk.TclError:
                    keep = False
                usable[name] = glyph if keep else ""
            return usable

        def _ic(self, name: str) -> str:
            """Prefisso-icona per il testo di un pulsante.

            Restituisce "glifo  " (spaziatura inclusa) oppure "" se le icone
            sono disattivate o il glifo non è disegnabile dal font corrente.
            """
            if not self.pref_show_icons:
                return ""
            glyph = self._icon_glyphs.get(name, "")
            return f"{glyph}  " if glyph else ""

        # ---------- cambio lingua ------------------------------------------
        def _on_language_change(self, *_evt: object) -> None:
            disp = self.lang_var.get()
            code = next((k for k, v in LANGUAGES.items() if v == disp),
                        self.lang)
            if code != self.lang:
                # Differisco la ricostruzione per non distruggere il
                # combobox durante la gestione del suo stesso evento.
                self.after(1, lambda: self._set_language(code))

        def _set_language(self, code: str) -> None:
            if code == self.lang:
                return
            self.lang = code
            self._rebuild_ui()
            self._log(self.t("lang_changed", lang=LANGUAGES[self.lang]), "info")
            # Memorizzo la lingua scelta nelle preferenze (senza log extra).
            self._save_current_prefs(announce=False)

        def _rebuild_ui(self) -> None:
            """Ricostruisce l'interfaccia preservando lo stato corrente.

            Usato al cambio lingua e quando si attivano/disattivano le icone:
            in entrambi i casi va ridisegnato il testo di tutti i pulsanti.
            """
            keep_new = self.new_var.get()
            keep_backup = self.backup_var.get()
            had_preview = bool(self.row_vars)

            for w in self.winfo_children():
                w.destroy()
            self.row_vars.clear()
            self.file_enabled.clear()
            self.file_children.clear()
            self._build_ui()

            # Ripristino i valori.
            self.backup_var.set(keep_backup)
            if self.project_dir is not None:
                self.dir_var.set(str(self.project_dir))
            if self.current_version:
                self.cur_var.set(self.current_version)
            if keep_new:
                self.new_var.set(keep_new)
            if had_preview and self.files:
                self._scan()

        # ---------- barra dei menu / crediti / licenza ---------------------
        def _build_menu(self) -> None:
            menubar = tk.Menu(self)

            # --- menu File ---
            file_menu = tk.Menu(menubar, tearoff=False)
            file_menu.add_command(label=self.t("menu_options"),
                                  command=self._show_options)
            file_menu.add_separator()
            file_menu.add_command(label=self.t("menu_exit"),
                                  accelerator="Ctrl+Q", command=self._on_quit)
            menubar.add_cascade(label=self.t("menu_file"), menu=file_menu)

            # --- menu ? (aiuto / guida) ---
            help_menu = tk.Menu(menubar, tearoff=False)
            help_menu.add_command(label=self.t("menu_about"),
                                  command=self._show_about)
            help_menu.add_command(label=self.t("menu_colors"),
                                  command=self._show_colors)
            help_menu.add_command(label=self.t("menu_license"),
                                  command=self._show_license)
            menubar.add_cascade(label=self.t("menu_help"), menu=help_menu)

            self.configure(menu=menubar)
            self.bind_all("<Control-q>", lambda _e: self._on_quit())

        def _on_quit(self) -> None:
            self.destroy()

        def _show_about(self) -> None:
            messagebox.showinfo(
                self.t("about_title"),
                self.t("about_body", title=self.t("app_title"),
                       version=APP_VERSION,
                       author=APP_AUTHOR, url=APP_URL, copyright=APP_COPYRIGHT),
                parent=self)

        def _show_license(self) -> None:
            win = tk.Toplevel(self)
            win.configure(bg=BG)
            win.title(self.t("license_title"))
            win.geometry("660x460")
            win.minsize(520, 360)
            win.transient(self)

            ttk.Label(
                win, text=f"{self.t('app_title')} {APP_VERSION}\n{APP_COPYRIGHT}",
                font=self.font_bold, justify="left"
            ).pack(fill="x", padx=12, pady=(12, 6))

            frame = ttk.Frame(win)
            frame.pack(fill="both", expand=True, padx=12, pady=(0, 6))
            txt = tk.Text(frame, wrap="word", font=self.font_default,
                          height=10)
            vsb = ttk.Scrollbar(frame, orient="vertical", command=txt.yview)
            txt.configure(yscrollcommand=vsb.set)
            txt.pack(side="left", fill="both", expand=True)
            vsb.pack(side="right", fill="y")
            txt.insert("1.0", _LICENSE_NOTICE.get(self.lang, GPL2_NOTICE_EN))
            txt.configure(state="disabled")

            ttk.Button(win, text=self._ic("close") + self.t("btn_close"),
                       command=win.destroy).pack(pady=(0, 12))
            win.bind("<Escape>", lambda _e: win.destroy())

        def _show_colors(self) -> None:
            """Finestra con la legenda dei colori usati nell'interfaccia."""
            win = tk.Toplevel(self)
            win.configure(bg=BG)
            win.title(self.t("colors_title"))
            win.transient(self)
            win.resizable(False, False)

            def _add_swatch(row: int, color: str, desc: str) -> None:
                tk.Label(win, text="   ", background=color, width=3,
                         relief="groove", borderwidth=1).grid(
                    row=row, column=0, sticky="w", padx=(12, 8), pady=3)
                ttk.Label(win, text=desc, wraplength=440,
                          justify="left").grid(
                    row=row, column=1, sticky="w", padx=(0, 12), pady=3)

            ttk.Label(win, text=self.t("colors_intro"),
                      font=self.font_bold).grid(
                row=0, column=0, columnspan=2, sticky="w",
                padx=12, pady=(12, 6))
            _add_swatch(1, C_OK, self.t("colors_program"))
            _add_swatch(2, C_WARN, self.t("colors_dependency"))
            _add_swatch(3, C_ERR, self.t("colors_historical"))
            _add_swatch(4, C_OTHER, self.t("colors_other"))

            ttk.Separator(win, orient="horizontal").grid(
                row=5, column=0, columnspan=2, sticky="ew", padx=12, pady=8)

            ttk.Label(win, text=self.t("colors_log_intro"),
                      font=self.font_bold).grid(
                row=6, column=0, columnspan=2, sticky="w",
                padx=12, pady=(0, 6))
            _add_swatch(7, C_INFO, self.t("colors_log_info"))
            _add_swatch(8, C_OK, self.t("colors_log_ok"))
            _add_swatch(9, C_WARN, self.t("colors_log_warn"))
            _add_swatch(10, C_ERR, self.t("colors_log_err"))

            ttk.Button(win, text=self._ic("close") + self.t("btn_close"),
                       command=win.destroy).grid(
                row=11, column=0, columnspan=2, pady=(10, 12))
            win.bind("<Escape>", lambda _e: win.destroy())

        # ---------- font / preferenze --------------------------------------
        def _apply_fonts(self) -> None:
            """Applica famiglia e dimensione scelte a tutta l'interfaccia."""
            fam = self.pref_family
            size = max(MIN_FONT_SIZE, min(self.pref_size, MAX_FONT_SIZE))
            # Font base per i widget ttk (via stile) e per i widget tk.
            self.font_default.configure(family=fam, size=size)
            self.font_title.configure(family=fam, size=size + 6,
                                      weight="bold")
            self.font_bold.configure(family=fam, size=size, weight="bold")
            self.font_entry.configure(family=fam,
                                      size=min(size + 1, MAX_FONT_SIZE))
            # Font monospazio (log/anteprima): mantengo la famiglia a spaziatura
            # fissa, adatto solo la dimensione così cresce insieme al resto.
            self.font_mono.configure(size=max(size - 1, MIN_FONT_SIZE))
            self.font_mono_small.configure(size=max(size - 2, MIN_FONT_SIZE))
            # Font con nome standard (menu, testo, didascalie, ...).
            for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont",
                         "TkHeadingFont", "TkCaptionFont", "TkSmallCaptionFont",
                         "TkTooltipFont", "TkIconFont"):
                try:
                    tkfont.nametofont(name).configure(family=fam, size=size)
                except tk.TclError:
                    pass
            # Propago il font base allo stile ttk (temi che non usano
            # TkDefaultFont).
            style = ttk.Style(self)
            style.configure(".", font=self.font_default)
            # L'altezza segue il carattere scelto dall'utente
            style.configure("Primary.TButton", font=self.font_bold)

        def _fit_to_content(self) -> None:
            """Ingrandisce la finestra (solo se serve) per non tagliare i
            bottoni quando il testo diventa più grande. Non rimpicciolisce mai
            ciò che l'utente ha eventualmente già allargato."""
            self.update_idletasks()
            req_w = self.winfo_reqwidth()
            req_h = self.winfo_reqheight()
            # La finestra non deve poter scendere sotto lo spazio necessario.
            self.minsize(req_w, req_h)
            cur_w = self.winfo_width()
            cur_h = self.winfo_height()
            if cur_w <= 1 or cur_h <= 1:  # finestra non ancora mappata
                cur_w, cur_h = DEFAULT_WIN_W, DEFAULT_WIN_H
            new_w = max(cur_w, req_w)
            new_h = max(cur_h, req_h)
            if (new_w, new_h) != (cur_w, cur_h):
                self.geometry(f"{new_w}x{new_h}")

        def _update_prefs_file(self, updates: dict[str, Any]) -> Path:
            """Aggiorna SOLO le chiavi indicate nel file JSON, preservando le
            altre (es. lo stato delle caselle salvato separatamente)."""
            data = load_prefs()
            data.update(updates)
            return save_prefs(data)

        def _save_current_prefs(self, announce: bool = True) -> None:
            """Scrive le preferenze correnti nel file JSON accanto allo script."""
            try:
                path = self._update_prefs_file(
                    {"language": self.lang,
                     "font_family": self.pref_family,
                     "font_size": self.pref_size,
                     "cursor_on_disabled": self.pref_cursor_disabled,
                     "show_icons": self.pref_show_icons})
                if announce:
                    self._log(self.t("prefs_saved", path=path.name), "ok")
            except OSError as exc:
                self._log(self.t("prefs_error", exc=exc), "err")

        def _show_options(self) -> None:
            """Finestra Opzioni: scelta di famiglia e dimensione del carattere."""
            win = tk.Toplevel(self)
            win.configure(bg=BG)
            win.title(self.t("options_title"))
            win.transient(self)
            win.resizable(False, False)
            win.columnconfigure(1, weight=1)

            families = sorted({f for f in tkfont.families()
                               if not f.startswith("@")})
            fam_var = tk.StringVar(value=self.pref_family)
            size_var = tk.StringVar(value=str(self.pref_size))
            cursor_var = tk.BooleanVar(value=self.pref_cursor_disabled)
            icons_var = tk.BooleanVar(value=self.pref_show_icons)

            ttk.Label(win, text=self.t("opt_font_family")).grid(
                row=0, column=0, sticky="w", padx=12, pady=(12, 4))
            ttk.Combobox(win, textvariable=fam_var, values=families,
                         state="readonly", width=34).grid(
                row=0, column=1, sticky="ew", padx=12, pady=(12, 4))

            ttk.Label(win, text=self.t("opt_font_size")).grid(
                row=1, column=0, sticky="w", padx=12, pady=4)
            ttk.Spinbox(win, from_=MIN_FONT_SIZE, to=MAX_FONT_SIZE,
                        textvariable=size_var, width=6).grid(
                row=1, column=1, sticky="w", padx=12, pady=4)

            ttk.Checkbutton(win, text=self.t("opt_cursor"),
                            variable=cursor_var).grid(
                row=2, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 4))

            ttk.Checkbutton(win, text=self.t("opt_show_icons"),
                            variable=icons_var).grid(
                row=3, column=0, columnspan=2, sticky="w", padx=12, pady=(0, 4))

            ttk.Label(win, text=self.t("opt_preview")).grid(
                row=4, column=0, sticky="nw", padx=12, pady=(8, 4))
            preview_font = tkfont.Font(family=self.pref_family,
                                       size=self.pref_size)
            tk.Label(win, text=self.t("opt_preview_text"), font=preview_font,
                     anchor="w", justify="left", relief="groove",
                     padx=8, pady=8).grid(row=4, column=1, sticky="ew",
                                          padx=12, pady=(8, 4))

            def _update_preview(*_a: object) -> None:
                try:
                    preview_font.configure(family=fam_var.get(),
                                           size=int(size_var.get()))
                except (tk.TclError, ValueError):
                    pass

            fam_var.trace_add("write", _update_preview)
            size_var.trace_add("write", _update_preview)

            def _save() -> None:
                try:
                    size = int(size_var.get())
                except ValueError:
                    return
                icons_changed = icons_var.get() != self.pref_show_icons
                self.pref_family = fam_var.get()
                self.pref_size = min(max(size, MIN_FONT_SIZE), MAX_FONT_SIZE)
                self.pref_cursor_disabled = cursor_var.get()
                self.pref_show_icons = icons_var.get()
                self._apply_fonts()
                self._refresh_disabled_cursors()
                self._fit_to_content()
                self._save_current_prefs()
                win.destroy()
                # Le icone sono impresse nel testo dei pulsanti: se la
                # preferenza è cambiata, ricostruisco l'interfaccia.
                if icons_changed:
                    self._rebuild_ui()

            def _restore_defaults() -> None:
                # Riporta i controlli del dialog ai valori predefiniti
                # (font, dimensione e la checkbox del cursore). Le modifiche
                # non vengono scritte sul JSON finché non si preme "Salva",
                # così "Annulla" continua a poterle scartare.
                fam_var.set(self.default_family)
                size_var.set(str(self.default_size))
                cursor_var.set(self.default_cursor_disabled)
                icons_var.set(DEFAULT_SHOW_ICONS)
                _update_preview()
                self._log(self.t("prefs_restored"), "info")

            btns = ttk.Frame(win)
            btns.grid(row=5, column=0, columnspan=2, sticky="ew",
                      padx=12, pady=(10, 12))
            # A sinistra: ripristino dei predefiniti. A destra: Salva/Annulla.
            ttk.Button(btns,
                       text=self._ic("restore_defaults")
                       + self.t("btn_restore_defaults"),
                       command=_restore_defaults).pack(side="left")
            ttk.Button(btns, text=self._ic("cancel") + self.t("btn_cancel"),
                       command=win.destroy).pack(side="right", padx=(6, 0))
            ttk.Button(btns, text=self._ic("save") + self.t("btn_save"),
                       command=_save).pack(side="right")
            win.bind("<Escape>", lambda _e: win.destroy())

        # ---------- cursore per i controlli non cliccabili -----------------
        def _resolve_disabled_cursor(self) -> str:
            """Sceglie un cursore 'non consentito' valido sulla piattaforma."""
            probe = tk.Frame(self)
            chosen = ""
            for name in ("no", "X_cursor", "pirate", "circle"):
                try:
                    probe.configure(cursor=name)
                except tk.TclError:
                    continue
                chosen = name
                break
            probe.destroy()
            return chosen

        def _bind_disabled_cursor(self, widget: ttk.Widget) -> None:
            """Cursore 'non cliccabile' quando il widget è in stato disabled."""
            def _update(_e: object = None) -> None:
                # Se la preferenza è disattivata, lascio sempre il cursore
                # di default.
                if not self.pref_cursor_disabled:
                    try:
                        widget["cursor"] = ""
                    except tk.TclError:
                        pass
                    return
                try:
                    disabled = bool(widget.instate(["disabled"]))
                except tk.TclError:
                    return
                try:
                    widget["cursor"] = (self._disabled_cursor
                                        if disabled else "")
                except tk.TclError:
                    pass
            widget.bind("<Enter>", _update, add="+")
            widget.bind("<Motion>", _update, add="+")
            self._cursor_widgets.append(widget)

        def _refresh_disabled_cursors(self) -> None:
            """Riapplica subito il cursore a tutti i widget registrati."""
            for w in self._cursor_widgets:
                try:
                    if not self.pref_cursor_disabled:
                        w["cursor"] = ""
                    else:
                        w["cursor"] = (self._disabled_cursor
                                       if w.instate(["disabled"]) else "")
                except tk.TclError:
                    continue

        def _apply_disabled_cursor_to_buttons(self, parent: tk.Misc) -> None:
            """Applica il cursore a tutti i pulsanti sotto `parent`."""
            for child in parent.winfo_children():
                if isinstance(child, ttk.Button):
                    self._bind_disabled_cursor(child)
                self._apply_disabled_cursor_to_buttons(child)

        # ---------- costruzione interfaccia --------------------------------
        def _build_ui(self) -> None:
            self._cursor_widgets = []
            self.title(self.t("app_title"))
            self._build_menu()
            pad: dict[str, Any] = {"padx": 8, "pady": 6}

            # ---- intestazione con icona, titolo e selettore lingua --------
            head = tk.Frame(self, bg=HEADER, padx=16, pady=10)
            head.pack(fill="x")
            images = getattr(self, "_icon_images", [])
            if len(images) > 1:  # la seconda immagine è quella da 48 px
                tk.Label(head, image=images[1], bg=HEADER,
                         borderwidth=0).pack(side="left", padx=(0, 14))
            # Il selettore si impacchetta prima dei titoli, così resta
            # visibile anche con caratteri grandi
            self.lang_var = tk.StringVar(value=LANGUAGES[self.lang])
            lang_combo = ttk.Combobox(
                head, textvariable=self.lang_var, state="readonly", width=10,
                values=list(LANGUAGES.values()))
            lang_combo.pack(side="right")
            tk.Label(head, text=self.t("lbl_language"), font=self.font_default,
                     bg=HEADER, fg=HEADER_MUTED).pack(side="right",
                                                      padx=(0, 6))
            lang_combo.bind("<<ComboboxSelected>>", self._on_language_change)
            titles = tk.Frame(head, bg=HEADER)
            titles.pack(side="left")
            tk.Label(titles, text=self.t("app_title"), font=self.font_title,
                     bg=HEADER, fg=CARD).pack(anchor="w")
            tk.Label(titles, text=self.t("subtitle"), font=self.font_default,
                     bg=HEADER, fg=HEADER_MUTED).pack(anchor="w")

            # ---- riquadro: cartella e versioni ----------------------------
            card = tk.Frame(self, bg=CARD, highlightthickness=1,
                            highlightbackground=BORDER, padx=12, pady=10)
            card.pack(fill="x", padx=10, pady=(10, 4))
            card.columnconfigure(1, weight=1)

            ttk.Label(card, text=self.t("lbl_project_dir"),
                      style="Muted.Card.TLabel").grid(
                row=0, column=0, sticky="w")
            self.dir_var = tk.StringVar(value=self.t("dir_none"))
            ttk.Label(card, textvariable=self.dir_var, style="Card.TLabel",
                      width=40, anchor="w").grid(row=0, column=1, sticky="ew",
                                                 padx=8)
            ttk.Button(card, text=self._ic("browse") + self.t("btn_browse"),
                       command=self._choose_dir).grid(row=0, column=2,
                                                      sticky="e")

            ttk.Label(card, text=self.t("lbl_current"),
                      style="Muted.Card.TLabel").grid(
                row=1, column=0, sticky="w", pady=(8, 0))
            self.cur_var = tk.StringVar(value=self.t("current_placeholder"))
            tk.Label(card, textvariable=self.cur_var, font=self.font_bold,
                     bg="#e8effd", fg=ACCENT_DARK, padx=10, pady=2).grid(
                row=1, column=1, sticky="w", padx=8, pady=(8, 0))

            ttk.Label(card, text=self.t("lbl_new"),
                      style="Muted.Card.TLabel").grid(
                row=2, column=0, sticky="w", pady=(10, 0))
            newf = ttk.Frame(card, style="Card.TFrame")
            newf.grid(row=2, column=1, columnspan=2, sticky="w", padx=8,
                      pady=(10, 0))
            self.new_var = tk.StringVar()
            self.new_entry = ttk.Entry(newf, textvariable=self.new_var,
                                       width=14, font=self.font_entry)
            self.new_entry.pack(side="left", padx=(0, 10))
            ttk.Button(newf, text="+ major",
                       command=lambda: self._bump("major")).pack(side="left")
            ttk.Button(newf, text="+ minor",
                       command=lambda: self._bump("minor")).pack(side="left",
                                                                 padx=4)
            ttk.Button(newf, text="+ patch",
                       command=lambda: self._bump("patch")).pack(side="left")
            self.valid_lbl = ttk.Label(newf, text="", style="Card.TLabel")
            self.valid_lbl.pack(side="left", padx=12)
            # Dopo la creazione dell'etichetta che la verifica aggiorna
            self.new_var.trace_add("write", lambda *_: self._validate_new())

            # ---- barra azioni ---------------------------------------------
            act = ttk.Frame(self)
            act.pack(fill="x", **pad)
            self.scan_btn = ttk.Button(
                act, text=self._ic("scan") + self.t("btn_scan"),
                command=self._scan)
            self.scan_btn.pack(side="left")
            ttk.Button(act,
                       text=self._ic("select_all") + self.t("btn_select_all"),
                       command=lambda: self._set_all(True)).pack(
                side="left", padx=(12, 4))
            ttk.Button(act,
                       text=self._ic("deselect_all")
                       + self.t("btn_deselect_all"),
                       command=lambda: self._set_all(False)).pack(side="left")
            self.save_sel_btn = ttk.Button(
                act, text=self._ic("save_sel") + self.t("btn_save_sel"),
                command=self._save_selection, state="disabled")
            self.save_sel_btn.pack(side="left", padx=(12, 4))
            self.restore_sel_btn = ttk.Button(
                act, text=self._ic("restore_sel") + self.t("btn_restore_sel"),
                command=self._restore_selection, state="disabled")
            self.restore_sel_btn.pack(side="left")
            self.backup_var = tk.BooleanVar(value=True)
            ttk.Checkbutton(act, text=self.t("chk_backup"),
                            variable=self.backup_var).pack(side="left", padx=16)
            self.apply_btn = ttk.Button(
                act, text=self._ic("apply") + self.t("btn_apply"),
                command=self._apply, state="disabled",
                style="Primary.TButton")
            self.apply_btn.pack(side="right")
            # Pulsante per rimuovere i backup .bak (a sinistra di «Applica»).
            self.rmbak_btn = ttk.Button(
                act, text=self._ic("remove_bak") + self.t("btn_remove_bak"),
                command=self._remove_backups)
            self.rmbak_btn.pack(side="right", padx=(0, 12))

            # ---- area anteprima (lista scrollabile di checkbox) -----------
            mid = ttk.LabelFrame(self, text=self.t("frame_occurrences"))
            mid.pack(fill="both", expand=True, **pad)

            canvas = tk.Canvas(mid, highlightthickness=0, bg=CARD,
                               height=220)
            vsb = ttk.Scrollbar(mid, orient="vertical", command=canvas.yview)
            hsb = ttk.Scrollbar(mid, orient="horizontal", command=canvas.xview)
            self.rows_frame = ttk.Frame(canvas, style="Card.TFrame")
            self._win = canvas.create_window((0, 0), window=self.rows_frame,
                                             anchor="nw")
            canvas.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

            # Layout a griglia: canvas + barra verticale + barra orizzontale.
            canvas.grid(row=0, column=0, sticky="nsew")
            vsb.grid(row=0, column=1, sticky="ns")
            hsb.grid(row=1, column=0, sticky="ew")
            mid.rowconfigure(0, weight=1)
            mid.columnconfigure(0, weight=1)

            def _sync_scroll(_event=None) -> None:
                # Aggiorna l'area scrollabile e adatta la larghezza del frame
                # interno: pari al canvas se il contenuto è più stretto,
                # altrimenti alla larghezza naturale del contenuto (così la
                # barra orizzontale ha effettivamente qualcosa da scorrere).
                bbox = canvas.bbox("all")
                if bbox:
                    canvas.configure(scrollregion=bbox)
                req = self.rows_frame.winfo_reqwidth()
                canvas.itemconfigure(
                    self._win, width=max(canvas.winfo_width(), req))

            self.rows_frame.bind("<Configure>", _sync_scroll)
            canvas.bind("<Configure>", _sync_scroll)

            # Scroll con la rotellina: verticale, orizzontale tenendo Shift.
            canvas.bind_all(
                "<MouseWheel>",
                lambda e: canvas.yview_scroll(int(-e.delta / 120), "units"))
            canvas.bind_all(
                "<Shift-MouseWheel>",
                lambda e: canvas.xview_scroll(int(-e.delta / 120), "units"))
            canvas.bind_all(
                "<Button-4>", lambda e: canvas.yview_scroll(-1, "units"))
            canvas.bind_all(
                "<Button-5>", lambda e: canvas.yview_scroll(1, "units"))
            canvas.bind_all(
                "<Shift-Button-4>", lambda e: canvas.xview_scroll(-1, "units"))
            canvas.bind_all(
                "<Shift-Button-5>", lambda e: canvas.xview_scroll(1, "units"))

            # ---- log ------------------------------------------------------
            logf = ttk.LabelFrame(self, text=self.t("frame_log"))
            logf.pack(fill="both", expand=False, **pad)
            self.log = tk.Text(logf, height=6, wrap="word", state="disabled",
                               font=self.font_mono, bg=CARD, fg=FG,
                               relief="flat", highlightthickness=1,
                               highlightbackground=BORDER, padx=6, pady=4)
            self.log.pack(fill="both", expand=True, padx=4, pady=4)
            for tag, col in (("info", C_INFO), ("ok", C_OK),
                             ("warn", C_WARN), ("err", C_ERR)):
                self.log.tag_configure(tag, foreground=col)

            # Cursore "non cliccabile" sui pulsanti disabilitati.
            self._apply_disabled_cursor_to_buttons(self)

        # ---------- utilità ------------------------------------------------
        def _log(self, msg: str, tag: str = "info") -> None:
            ts = datetime.now().strftime("%H:%M:%S")
            self.log.configure(state="normal")
            self.log.insert("end", f"[{ts}] {msg}\n", tag)
            self.log.see("end")
            self.log.configure(state="disabled")

        def _choose_dir(self) -> None:
            d = filedialog.askdirectory(title=self.t("filedialog_title"))
            if d:
                self._try_load(Path(d))

        def _find_extra_files(self, folder: Path) -> dict[str, Path]:
            """Cerca i file aggiuntivi (README portabile) nel progetto, anche
            in una sottocartella (es. build/). Ignora cartelle generate/nascoste
            e l'output cx_Freeze (`exe.*`). Restituisce {nome_relativo: path}."""
            matches: dict[str, list[Path]] = {n: [] for n in EXTRA_FILE_NAMES}
            for root, dirs, filenames in os.walk(folder):
                dirs[:] = [d for d in dirs
                           if d not in _IGNORED_DIRS
                           and not d.startswith("exe.")]
                for n in EXTRA_FILE_NAMES:
                    if n in filenames:
                        matches[n].append(Path(root) / n)
            found: dict[str, Path] = {}
            for paths in matches.values():
                if paths:
                    # preferisco il percorso più vicino alla radice
                    best = min(paths,
                               key=lambda q: len(q.relative_to(folder).parts))
                    found[best.relative_to(folder).as_posix()] = best
            return found

        def _try_load(self, folder: Path) -> None:
            missing = [n for n in FILE_NAMES if not (folder / n).is_file()]
            if missing:
                self.dir_var.set(str(folder))
                self._log(self.t("missing_files", names=", ".join(missing)),
                          "warn")
                self._log(self.t("missing_hint"), "warn")
                return

            self.project_dir = folder
            self.dir_var.set(str(folder))
            self.files.clear()
            self.file_order = list(FILE_NAMES)
            for name in FILE_NAMES:
                p = folder / name
                self.files[name] = FileState(path=p,
                                             text=p.read_text(encoding="utf-8"))
            # File aggiuntivi opzionali (README portabile), anche in sottocartelle.
            extras = self._find_extra_files(folder)
            for rel, p in extras.items():
                self.files[rel] = FileState(
                    path=p, text=p.read_text(encoding="utf-8"))
                self.file_order.append(rel)
            self.current_version = read_pyproject_version(
                self.files["pyproject.toml"].text)
            self.cur_var.set(self.current_version or self.t("not_found"))
            if self.current_version:
                self.new_var.set(self.current_version)
            self._log(self.t("project_loaded", folder=folder), "ok")
            self._log(self.t("current_in_pyproject",
                             v=self.current_version), "info")
            if extras:
                self._log(self.t("extra_found",
                                 names=", ".join(extras.keys())), "info")
            self._clear_rows()
            self.apply_btn.configure(state="disabled")

        def _validate_new(self) -> bool:
            v = self.new_var.get().strip()
            if is_valid_version(v):
                self.valid_lbl.configure(text=self.t("valid_ok"),
                                         foreground=C_OK)
                return True
            self.valid_lbl.configure(text=self.t("valid_bad"),
                                     foreground=C_ERR)
            return False

        def _bump(self, part: str) -> None:
            base = self.new_var.get().strip() or (self.current_version or "")
            if is_valid_version(base):
                self.new_var.set(bump(base, part))

        # ---------- scansione / anteprima ----------------------------------
        def _clear_rows(self) -> None:
            for w in self.rows_frame.winfo_children():
                w.destroy()
            self.row_vars.clear()
            self.file_enabled.clear()
            self.file_children.clear()
            if hasattr(self, "save_sel_btn"):
                self.save_sel_btn.configure(state="disabled")
            self._update_restore_state()

        def _scan(self) -> None:
            if not self.files:
                self._log(self.t("no_project"), "err")
                return
            new_v = self.new_var.get().strip()
            if not is_valid_version(new_v):
                messagebox.showerror(self.t("invalid_version_title"),
                                     self.t("invalid_version_msg"))
                return

            self._clear_rows()
            total = 0
            selected = 0
            for name in self.file_order:
                fs = self.files[name]
                fs.candidates = scan_file(name, fs.text)
                if not fs.candidates:
                    continue
                # intestazione di sezione per file, con checkbox "master"
                # che abilita/disabilita tutte le checkbox figlie del file.
                self.file_children[name] = []
                enabled_var = tk.BooleanVar(value=True)
                self.file_enabled[name] = enabled_var
                hdr = ttk.Frame(self.rows_frame, style="Band.TFrame",
                                padding=(6, 3))
                hdr.pack(fill="x", pady=(6, 2))
                ttk.Checkbutton(
                    hdr, variable=enabled_var, style="Band.TCheckbutton",
                    command=partial(self._toggle_file, name)
                ).pack(side="left")
                ttk.Label(hdr, text=name, style="Band.TLabel",
                          font=self.font_bold).pack(
                    side="left", padx=(2, 0))
                for c in fs.candidates:
                    total += 1
                    if c.selected:
                        selected += 1
                    self._add_row(c, new_v)
            if total == 0:
                self._log(self.t("no_occurrences"), "warn")
                self.apply_btn.configure(state="disabled")
                return
            self._log(self.t("found_summary", total=total, selected=selected),
                      "info")
            n_dep = sum(1 for c, _ in self.row_vars if c.kind == "dependency")
            n_hist = sum(1 for c, _ in self.row_vars if c.kind == "historical")
            if n_hist:
                self._log(self.t("excluded_hist", n=n_hist), "warn")
            if n_dep:
                self._log(self.t("excluded_dep", n=n_dep), "warn")
            self.apply_btn.configure(state="normal")
            self.save_sel_btn.configure(state="normal")
            self._update_restore_state()
            # Carica automaticamente lo stato delle caselle salvato nel JSON.
            self._restore_selection(auto=True)

        def _add_row(self, c: Candidate, new_v: str) -> None:
            var = tk.BooleanVar(value=c.selected)
            self.row_vars.append((c, var))
            row = ttk.Frame(self.rows_frame, style="Card.TFrame")
            row.pack(fill="x", padx=6, pady=1)

            cb = ttk.Checkbutton(row, variable=var, style="Card.TCheckbutton")
            cb.pack(side="left")
            self._bind_disabled_cursor(cb)
            self.file_children.setdefault(c.file_name, []).append((var, cb))
            meta = ttk.Label(row, width=24, anchor="w", style="Card.TLabel",
                             text=self.t("row_meta", line=c.line_no,
                                         old=c.old_value, new=new_v))
            meta.pack(side="left", padx=(2, 6))

            # colore/etichetta secondo la tipologia
            kcol = {"deb": C_OK, "zip": C_OK, "version_assign": C_OK,
                    "project": C_OK, "tag": C_OK,
                    "historical": C_ERR, "dependency": C_WARN,
                    "other": C_OTHER}.get(c.kind, C_OTHER)
            tk.Label(row, width=22, anchor="w", fg=kcol, bg=TINT[kcol],
                     font=self.font_default, padx=6,
                     text=self._kind_label(c.kind)).pack(
                side="left", padx=(0, 8))

            # Riga completa: non viene troncata, la barra orizzontale
            # permette di leggerla per intero.
            ttk.Label(row, text=c.line_text.strip(), foreground="#333",
                      style="Card.TLabel",
                      font=self.font_mono_small).pack(side="left")

        def _set_all(self, value: bool) -> None:
            for _, var in self.row_vars:
                var.set(value)

        def _toggle_file(self, name: str) -> None:
            """Abilita/disabilita tutte le checkbox figlie del file `name`."""
            enabled = self.file_enabled[name].get()
            state = "normal" if enabled else "disabled"
            for _var, cb in self.file_children.get(name, []):
                cb.configure(state=state)

        # ---------- salva / ripristina lo stato delle caselle --------------
        def _collect_checkbox_state(self) -> dict[str, Any]:
            """Raccoglie lo stato attuale di tutte le caselle in un dict.

            Le righe sono salvate per posizione (indice progressivo dentro
            ogni file): così lo stato resta valido anche dopo un cambio di
            versione, quando cambia il testo ma non l'ordine delle occorrenze.
            """
            per_file_rows: dict[str, list[bool]] = {}
            for c, var in self.row_vars:
                per_file_rows.setdefault(c.file_name, []).append(
                    bool(var.get()))
            files_state: dict[str, Any] = {}
            for name, rows in per_file_rows.items():
                enabled_var = self.file_enabled.get(name)
                files_state[name] = {
                    "enabled": bool(enabled_var.get()) if enabled_var
                    else True,
                    "rows": rows,
                }
            return {"backup": bool(self.backup_var.get()),
                    "files": files_state}

        def _save_selection(self) -> None:
            """Salva nel JSON lo stato corrente di tutte le caselle."""
            if not self.row_vars:
                self._log(self.t("sel_nothing_to_save"), "warn")
                return
            try:
                path = self._update_prefs_file(
                    {"checkbox_state": self._collect_checkbox_state()})
            except OSError as exc:
                self._log(self.t("prefs_error", exc=exc), "err")
                return
            self._log(self.t("sel_saved", path=path.name), "ok")
            self._update_restore_state()

        def _restore_selection(self, auto: bool = False) -> None:
            """Riapplica alle righe correnti lo stato salvato nel JSON.

            Con auto=True (chiamata automatica dopo l'analisi) non mostra
            avvisi se non c'è nulla da ripristinare."""
            if not self.row_vars:
                if not auto:
                    self._log(self.t("sel_no_rows"), "warn")
                return
            state = load_prefs().get("checkbox_state")
            if not isinstance(state, dict):
                if not auto:
                    self._log(self.t("sel_none_saved"), "warn")
                return
            files_state = state.get("files")
            if not isinstance(files_state, dict):
                files_state = {}

            # Casella di backup globale.
            if isinstance(state.get("backup"), bool):
                self.backup_var.set(state["backup"])

            # Caselle di riga, riapplicate per posizione dentro ogni file.
            idx: dict[str, int] = {}
            applied = 0
            for c, var in self.row_vars:
                i = idx.get(c.file_name, 0)
                idx[c.file_name] = i + 1
                fs = files_state.get(c.file_name)
                if isinstance(fs, dict):
                    rows = fs.get("rows")
                    if (isinstance(rows, list) and i < len(rows)
                            and isinstance(rows[i], bool)):
                        var.set(rows[i])
                        applied += 1

            # Master-checkbox per file (+ propagazione ai figli).
            for name, enabled_var in self.file_enabled.items():
                fs = files_state.get(name)
                if isinstance(fs, dict) and isinstance(fs.get("enabled"), bool):
                    enabled_var.set(fs["enabled"])
                    self._toggle_file(name)

            self._log(self.t("sel_restored", n=applied), "ok")

        def _update_restore_state(self) -> None:
            """Abilita «Ripristina selezione» solo se c'è uno stato salvato
            e sono presenti delle righe da aggiornare."""
            if not hasattr(self, "restore_sel_btn"):
                return
            has_saved = isinstance(load_prefs().get("checkbox_state"), dict)
            enabled = has_saved and bool(self.row_vars)
            self.restore_sel_btn.configure(
                state="normal" if enabled else "disabled")

        # ---------- applica ------------------------------------------------
        def _apply(self) -> None:
            new_v = self.new_var.get().strip()
            if not is_valid_version(new_v):
                messagebox.showerror(self.t("invalid_version_title"),
                                     self.t("required_format"))
                return
            # riporto lo stato delle checkbox sui candidati: una riga conta
            # solo se la sua checkbox è spuntata E il file è abilitato.
            for c, var in self.row_vars:
                file_on = self.file_enabled.get(c.file_name)
                c.selected = var.get() and (file_on is None or file_on.get())

            n_sel = sum(1 for c, _ in self.row_vars if c.selected)
            if n_sel == 0:
                messagebox.showinfo(self.t("nothing_title"),
                                    self.t("nothing_msg"))
                return
            msg = self.t("confirm_msg", new=new_v, n=n_sel, files=len(self.files))
            if self.backup_var.get():
                msg += self.t("confirm_backup")
            if not messagebox.askyesno(self.t("confirm_title"), msg):
                return

            changed_files = 0
            changed_occ = 0
            for name in self.file_order:
                fs = self.files[name]
                new_text, n = apply_to_text(fs.text, fs.candidates, new_v)
                if n == 0:
                    continue
                try:
                    if self.backup_var.get():
                        bak = fs.path.with_suffix(fs.path.suffix + ".bak")
                        shutil.copy2(fs.path, bak)
                        self._log(self.t("log_backup", name=bak.name), "info")
                    fs.path.write_text(new_text, encoding="utf-8")
                except OSError as exc:
                    self._log(self.t("log_write_error", name=name, exc=exc),
                              "err")
                    messagebox.showerror(self.t("write_error_title"),
                                         f"{name}: {exc}")
                    return
                fs.text = new_text
                changed_files += 1
                changed_occ += n
                self._log(self.t("log_file_updated", name=name, n=n, new=new_v),
                          "ok")

            # ricarico la versione corrente e rinfresco l'anteprima
            self.current_version = read_pyproject_version(
                self.files["pyproject.toml"].text)
            self.cur_var.set(self.current_version or self.t("not_found"))
            self._log(self.t("log_completed", occ=changed_occ,
                             files=changed_files, new=new_v), "ok")
            messagebox.showinfo(
                self.t("done_title"),
                self.t("done_msg", occ=changed_occ, files=changed_files,
                       new=new_v))
            self._scan()  # rigenera l'anteprima sullo stato aggiornato

        # ---------- rimozione dei backup .bak ------------------------------
        def _display_path(self, p: Path) -> str:
            """Percorso da mostrare: relativo alla cartella progetto se
            possibile, altrimenti solo il nome del file."""
            if self.project_dir is not None:
                try:
                    return p.relative_to(self.project_dir).as_posix()
                except ValueError:
                    pass
            return p.name

        def _remove_backups(self) -> None:
            """Rimuove i file .bak creati dallo strumento, previo avviso.

            Su Linux i file vengono spostati nel cestino (specifica
            freedesktop.org); altrove, non essendo disponibile il cestino,
            vengono eliminati definitivamente ma solo dopo un avviso esplicito.
            """
            if not self.files:
                self._log(self.t("rmbak_no_project"), "warn")
                messagebox.showinfo(self.t("rmbak_none_title"),
                                    self.t("rmbak_no_project"), parent=self)
                return

            # Raccolgo i .bak corrispondenti ai file gestiti (senza duplicati).
            baks: list[Path] = []
            seen: set[Path] = set()
            for fs in self.files.values():
                bak = fs.path.with_suffix(fs.path.suffix + ".bak")
                rb = bak.resolve()
                if bak.is_file() and rb not in seen:
                    seen.add(rb)
                    baks.append(bak)

            if not baks:
                self._log(self.t("rmbak_none_msg"), "info")
                messagebox.showinfo(self.t("rmbak_none_title"),
                                    self.t("rmbak_none_msg"), parent=self)
                return

            # Avviso con l'elenco esatto dei file, prima di toccare qualcosa.
            names = "\n".join(self._display_path(b) for b in baks)
            to_trash = trash_available()
            key = "rmbak_confirm_trash" if to_trash else "rmbak_confirm_delete"
            if not messagebox.askyesno(
                    self.t("rmbak_confirm_title"),
                    self.t(key, n=len(baks), names=names),
                    icon="warning", default="no", parent=self):
                return

            trashed = deleted = errors = 0
            for b in baks:
                try:
                    if to_trash:
                        send_to_trash(b)
                        trashed += 1
                        self._log(self.t("log_bak_trashed",
                                         name=self._display_path(b)), "ok")
                    else:
                        b.unlink()
                        deleted += 1
                        self._log(self.t("log_bak_deleted",
                                         name=self._display_path(b)), "ok")
                except (OSError, shutil.Error) as exc:
                    errors += 1
                    self._log(self.t("log_bak_error",
                                     name=self._display_path(b), exc=exc),
                              "err")

            done_key = "rmbak_done_trash" if to_trash else "rmbak_done_delete"
            msg = self.t(done_key, n=trashed if to_trash else deleted)
            if errors:
                msg += "\n" + self.t("rmbak_done_errors", n=errors)
            messagebox.showinfo(self.t("rmbak_done_title"), msg, parent=self)

    if sys.platform == "win32":
        # Senza un identificativo proprio, la barra delle applicazioni può
        # mostrare l'icona di Python al posto di quella della finestra
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Denisov21.SongpressAggiornaVersione")

    App().mainloop()


if __name__ == "__main__":
    _launch_gui()
