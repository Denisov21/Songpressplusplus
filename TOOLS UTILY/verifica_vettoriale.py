#!/usr/bin/env python3
"""Verifica se un'icona è vettoriale o raster (bitmap).

L'analisi si basa sul contenuto del file, non sull'estensione.
Usa solo la libreria standard di Python (tkinter incluso).

Copyright (C) 2026 Denis Renzi

Questo programma è software libero: puoi ridistribuirlo e/o modificarlo
secondo i termini della GNU General Public License versione 2, pubblicata
dalla Free Software Foundation.

Questo programma è distribuito nella speranza che sia utile, ma SENZA
ALCUNA GARANZIA, neppure la garanzia implicita di COMMERCIABILITÀ o di
IDONEITÀ A UN PARTICOLARE SCOPO. Per i dettagli vedi la GNU General
Public License.

SPDX-License-Identifier: GPL-2.0-only
"""

import base64
import csv
import gzip
import io
import re
import struct
import tkinter as tk
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

NOME = "Verifica icone vettoriali"
VERSIONE = "1.4.0"
AUTORE = "Denis Renzi"
# La copia accanto al programma ha la precedenza su quella di sistema
FILE_LICENZA = (Path(__file__).resolve().with_name("LICENSE"),
                Path("/usr/share/common-licenses/GPL-2"))
AVVISO_LICENZA = """GNU General Public License, versione 2

Il testo completo non è stato trovato: il file LICENSE deve trovarsi
nella stessa cartella del programma.

È disponibile anche all'indirizzo:
https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
"""

VETTORIALE = "Vettoriale"
RASTER = "Raster"
MISTA = "Mista"
INCERTA = "Non determinabile"

ESTENSIONI = {
    ".svg", ".svgz", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico",
    ".cur", ".icns", ".webp", ".tif", ".tiff", ".xpm", ".pdf", ".eps",
    ".ps", ".ai", ".emf", ".wmf",
}
MAX_BYTE = 50 * 1024 * 1024

FORME = {"path", "rect", "circle", "ellipse", "line", "polyline",
         "polygon", "text"}
# Il loro contenuto non viene disegnato direttamente
NON_DISEGNATI = {"defs", "clipPath", "mask", "symbol", "pattern",
                 "marker", "metadata"}
DATA_URI = re.compile(r"data:image/(?!svg)[a-z0-9.+-]+", re.I)


def risultato(esito, formato, dettagli):
    return {"esito": esito, "formato": formato, "dettagli": dettagli}


# ---------------------------------------------------------------- raster

def riconosci_raster(d):
    """Restituisce (formato, dettagli) se i primi byte sono di una bitmap."""
    if d.startswith(b"\x89PNG\r\n\x1a\n"):
        info = ""
        if len(d) >= 24:
            w, h = struct.unpack(">II", d[16:24])
            info = f"Dimensioni: {w}×{h} px"
        return "PNG", info
    if d.startswith(b"\xff\xd8\xff"):
        return "JPEG", ""
    if d[:6] in (b"GIF87a", b"GIF89a") and len(d) >= 10:
        w, h = struct.unpack("<HH", d[6:10])
        return "GIF", f"Dimensioni: {w}×{h} px"
    if d.startswith(b"BM") and len(d) >= 26:
        return "BMP", ""
    if d[:4] in (b"\x00\x00\x01\x00", b"\x00\x00\x02\x00") and len(d) >= 6:
        n = struct.unpack("<H", d[4:6])[0]
        misure = []
        for i in range(n):
            voce = d[6 + i * 16:22 + i * 16]
            if len(voce) < 16:
                break
            misure.append(f"{voce[0] or 256}×{voce[1] or 256}")
        tipo = "ICO" if d[2] == 1 else "CUR"
        return tipo, f"Immagini contenute: {n} ({', '.join(misure)})"
    if d.startswith(b"icns"):
        return "ICNS", "Contenitore di icone macOS a più risoluzioni"
    if d[:4] == b"RIFF" and d[8:12] == b"WEBP":
        return "WebP", ""
    if d[:4] in (b"II*\x00", b"MM\x00*"):
        return "TIFF", ""
    if d.lstrip().startswith(b"/* XPM */"):
        return "XPM", ""
    return None


# ------------------------------------------------------------------- SVG

def nome_locale(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def svg_annidato(uri):
    """Decodifica un data:image/svg+xml e restituisce i byte, o None."""
    try:
        testa, corpo = uri.split(",", 1)
        if ";base64" in testa.lower():
            return base64.b64decode(corpo)
        return urllib.parse.unquote_to_bytes(corpo)
    except ValueError:
        return None


def analizza_svg(dati, formato="SVG", livello=0):
    try:
        radice = ET.fromstring(dati)
    except (ET.ParseError, ValueError, LookupError) as e:
        return risultato(INCERTA, formato, f"XML non valido: {e}")
    if nome_locale(radice.tag) != "svg":
        return risultato(INCERTA, "XML", "È un file XML ma non un SVG")

    forme, raster, dubbi = {}, [], []
    usa_use = False

    def visita(el, nascosto):
        nonlocal usa_use
        nome = nome_locale(el.tag)

        if nome in FORME and not nascosto:
            vuoto = nome == "path" and not el.get("d", "").strip()
            if not vuoto:
                forme[nome] = forme.get(nome, 0) + 1
        elif nome == "use" and not nascosto:
            usa_use = True
        elif nome in ("image", "feImage"):
            href = next((v for k, v in el.attrib.items()
                         if nome_locale(k) == "href"), "").strip()
            basso = href.lower()
            if basso.startswith("data:image/svg+xml") and livello < 3:
                interno = svg_annidato(href)
                esito = (analizza_svg(interno, livello=livello + 1)["esito"]
                         if interno else INCERTA)
                if esito == VETTORIALE:
                    forme["svg incorporato"] = forme.get("svg incorporato", 0) + 1
                elif esito in (RASTER, MISTA):
                    raster.append("SVG incorporato che contiene bitmap")
                else:
                    dubbi.append("SVG incorporato non analizzabile")
            elif basso.startswith("data:image/"):
                raster.append(f"bitmap incorporata ({href[5:].split(';')[0]})")
            elif re.search(r"\.(png|jpe?g|gif|bmp|webp|tiff?)([?#].*)?$", basso):
                raster.append(f"bitmap esterna ({href[:60]})")
            elif href and not href.startswith("#"):
                dubbi.append(f"riferimento esterno ({href[:60]})")
        elif nome == "foreignObject":
            dubbi.append("contiene foreignObject (contenuto non SVG)")

        # Bitmap richiamate tramite CSS
        css = el.get("style", "")
        if nome == "style":
            css += el.text or ""
        if DATA_URI.search(css):
            raster.append("bitmap incorporata nel CSS")

        for figlio in el:
            visita(figlio, nascosto or nome in NON_DISEGNATI)

    try:
        visita(radice, False)
    except RecursionError:
        return risultato(INCERTA, formato, "SVG con troppi livelli annidati")

    # Forme definite in <defs>/<symbol> e richiamate con <use>
    if usa_use and not forme:
        definite = sum(1 for e in radice.iter() if nome_locale(e.tag) in FORME)
        if definite:
            forme["forme richiamate con <use>"] = definite

    righe = []
    if radice.get("viewBox"):
        righe.append(f"viewBox: {radice.get('viewBox')}")
    else:
        righe.append("Attenzione: manca il viewBox, l'icona potrebbe "
                     "non ridimensionarsi correttamente")
    if forme:
        righe.append("Elementi vettoriali: " +
                     ", ".join(f"{k} = {v}" for k, v in sorted(forme.items())))
    if "text" in forme:
        righe.append("Nota: il testo dipende dai font installati")
    righe += [f"Raster: {r}" for r in raster]
    righe += [f"Da controllare: {x}" for x in dubbi]

    if raster:
        esito = MISTA if forme else RASTER
        if esito == RASTER:
            righe.append("È un SVG solo di nome: ingrandendolo si sgrana")
    elif dubbi:
        esito = INCERTA
    elif forme:
        esito = VETTORIALE
    else:
        esito = INCERTA
        righe.append("Non è stato trovato alcun elemento disegnabile")
    return risultato(esito, formato, "\n".join(righe))


# ------------------------------------------------- PDF, AI, PostScript, EMF

def analizza_pdf(d):
    nota = "Analisi euristica del PDF"
    if b"/Encrypt" in d:
        return risultato(INCERTA, "PDF", "PDF cifrato: non analizzabile")
    immagini = bool(re.search(rb"/Subtype\s*/Image\b", d))
    disegno = False
    operatori = re.compile(
        rb"(?:-?[\d.]+\s+){2}(?:m|l)\s|(?:-?[\d.]+\s+){6}c\s|"
        rb"(?:-?[\d.]+\s+){4}re\s+(?:f\*?|S|B\*?)\s|\bT[jJ]\b")
    for m in re.finditer(rb"<<((?:(?!endobj).)*?)>>\s*stream\r?\n(.*?)endstream",
                         d, re.S):
        testa, corpo = m.group(1), m.group(2)
        if re.search(rb"/Subtype\s*/(Image|XML)|/Length1\b", testa):
            continue  # bitmap, metadati o font
        if b"/Filter" in testa:
            if b"FlateDecode" not in testa:
                continue
            try:
                if b"ASCII85Decode" in testa:
                    corpo = base64.a85decode(corpo.strip().removesuffix(b"~>"))
                corpo = zlib.decompressobj().decompress(corpo, MAX_BYTE)
            except (ValueError, zlib.error):
                continue
        if re.search(rb"/Subtype\s*/Image\b", corpo):
            immagini = True
        if operatori.search(corpo):
            disegno = True
    if immagini and disegno:
        return risultato(MISTA, "PDF", f"{nota}: grafica vettoriale/testo e bitmap")
    if immagini:
        return risultato(RASTER, "PDF", f"{nota}: trovate solo bitmap")
    if disegno:
        return risultato(VETTORIALE, "PDF", f"{nota}: tracciati/testo, nessuna bitmap")
    return risultato(INCERTA, "PDF", f"{nota}: contenuto non riconosciuto")


def analizza_postscript(d):
    nota = "Analisi euristica del PostScript"
    immagini = bool(re.search(
        rb"(?m)(?:^|\s)(?:image|colorimage|imagemask)\s*$|%%BeginBinary|%%BeginData", d))
    disegno = bool(re.search(
        rb"(?m)(?:-?[\d.]+\s+){2}(?:moveto|lineto|m|l)\b|"
        rb"(?:-?[\d.]+\s+){6}(?:curveto|c)\b", d))
    if immagini and disegno:
        esito = MISTA
    elif immagini:
        esito = RASTER
    elif disegno:
        esito = VETTORIALE
    else:
        esito = INCERTA
    return risultato(esito, "PostScript/EPS", nota)


def analizza_emf(d):
    bitmap = vettori = 0
    pos = 0
    while pos + 8 <= len(d):
        tipo, lung = struct.unpack_from("<II", d, pos)
        if lung < 8 or pos + lung > len(d):
            break
        if tipo in (2, 3, 4, 5, 6, 7, 8, 42, 43, 44, 45, 46, 47, 54, 55,
                    56, 59, 62, 63, 64, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92):
            vettori += 1
        elif tipo in (80, 81):
            bitmap += 1
        elif tipo in (76, 77, 114, 116) and lung > 108:
            # senza dati bitmap questi record sono semplici riempimenti
            bitmap += 1
        elif tipo in (78, 79):
            bitmap += 1
        elif tipo == 70 and d[pos + 12:pos + 16] == b"EMF+":
            return risultato(INCERTA, "EMF+", "Record EMF+ non analizzati")
        pos += lung
    info = f"Record vettoriali/testo: {vettori}, record bitmap: {bitmap}"
    if bitmap:
        return risultato(MISTA if vettori else RASTER, "EMF", info)
    return risultato(VETTORIALE if vettori else INCERTA, "EMF", info)


# ------------------------------------------------------------- dispatcher

def analizza_dati(d):
    if not d:
        return risultato(INCERTA, "—", "File vuoto")

    raster = riconosci_raster(d)
    if raster:
        formato, info = raster
        testo = "Immagine composta da pixel: ingrandendola si sgrana"
        return risultato(RASTER, formato, f"{info}\n{testo}".strip())

    if d.startswith(b"\x1f\x8b"):
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(d)) as f:
                interno = f.read(MAX_BYTE + 1)
        except (OSError, EOFError, zlib.error) as e:
            return risultato(INCERTA, "gzip", f"Archivio danneggiato: {e}")
        if len(interno) > MAX_BYTE:
            return risultato(INCERTA, "gzip", "Contenuto troppo grande")
        return analizza_svg(interno, "SVGZ")

    if d.startswith(b"%PDF"):
        return analizza_pdf(d)
    if d.startswith((b"%!PS", b"\xc5\xd0\xd3\xc6")):
        return analizza_postscript(d)
    if len(d) >= 88 and d[:4] == b"\x01\x00\x00\x00" and d[40:44] == b" EMF":
        return analizza_emf(d)
    if d.startswith((b"\xd7\xcd\xc6\x9a", b"\x01\x00\x09\x00")):
        return risultato(INCERTA, "WMF",
                         "Formato metafile: può contenere vettori e bitmap, "
                         "il contenuto non viene analizzato")

    testa = d[:200].lstrip(b"\xef\xbb\xbf \t\r\n")
    if testa.startswith((b"<", b"\xff\xfe", b"\xfe\xff")):
        return analizza_svg(d)
    return risultato(INCERTA, "Sconosciuto", "Formato non riconosciuto")


def analizza_file(percorso):
    try:
        p = Path(percorso)
        if not p.is_file():
            return risultato(INCERTA, "—", "Non è un file leggibile")
        if p.stat().st_size > MAX_BYTE:
            return risultato(INCERTA, "—", "File troppo grande (oltre 50 MB)")
        return analizza_dati(p.read_bytes())
    except OSError as e:
        return risultato(INCERTA, "—", f"Errore di lettura: {e}")


# ------------------------------------------------------------------- GUI

SFONDO = "#f3f5f9"
BIANCO = "#ffffff"
TESTO = "#1f2937"
GRIGIO = "#6b7280"
BORDO = "#dde2ea"
BLU = "#2563eb"
BLU_SCURO = "#1d4ed8"
TESTATA = "#1e293b"
TUTTI = "Tutti"


# Logo dell'intestazione (microfono, disco e nota), 64×64 px, sfondo trasparente.
# Originale in icona/logo.png; qui è incorporato come PNG.
LOGO_PNG = (
    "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"
)


class App(tk.Tk):
    # esito: (colore principale, colore tenue)
    COLORI = {VETTORIALE: ("#15803d", "#ecfdf3"),
              RASTER: ("#b91c1c", "#fef2f2"),
              MISTA: ("#b45309", "#fff7e6"),
              INCERTA: ("#4b5563", "#f3f4f6")}
    SIMBOLI = {VETTORIALE: "✔", RASTER: "✘", MISTA: "◐", INCERTA: "?"}

    def __init__(self):
        super().__init__()
        self.title(NOME)
        self.geometry("1000x680")
        self.minsize(940, 640)
        self.configure(bg=SFONDO)
        self.risultati = {}   # id riga -> (percorso, risultato)
        self.righe = []       # tutte le righe, nell'ordine di visualizzazione
        self.coda = []
        self.filtro = TUTTI
        self.inverso = {}

        self.crea_stile()
        self.crea_menu()
        self.crea_testata()
        self.crea_barra()
        self.crea_schede()
        # Stato e dettagli per primi, così restano sempre visibili
        self.crea_stato()
        self.crea_dettagli()
        self.crea_tabella()
        self.aggiorna_vista()
        self.mostra_dettagli()

    # ---------------------------------------------------------- aspetto

    def crea_stile(self):
        base = tkfont.nametofont("TkDefaultFont").actual("family")
        self.f_normale = (base, 10)
        self.f_grassetto = (base, 10, "bold")
        self.f_titolo = (base, 17, "bold")
        self.f_numero = (base, 20, "bold")

        s = ttk.Style(self)
        if "clam" in s.theme_names():
            s.theme_use("clam")
        s.configure(".", font=self.f_normale, background=SFONDO, foreground=TESTO)

        for nome, fondo, scritta, bordo, sopra in (
                ("TButton", BIANCO, TESTO, BORDO, "#e8edf5"),
                ("Primario.TButton", BLU, BIANCO, BLU, BLU_SCURO)):
            s.configure(nome, background=fondo, foreground=scritta,
                        bordercolor=bordo, lightcolor=fondo, darkcolor=fondo,
                        focuscolor=scritta, padding=(14, 7), relief="flat")
            s.map(nome, background=[("pressed", sopra), ("active", sopra)],
                  lightcolor=[("active", sopra)], darkcolor=[("active", sopra)])

        s.configure("TCheckbutton", background=SFONDO)
        s.map("TCheckbutton", background=[("active", SFONDO)],
              indicatorbackground=[("selected", BLU), ("!selected", BIANCO)],
              indicatorforeground=[("selected", BIANCO)])

        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.configure("Treeview", background=BIANCO, fieldbackground=BIANCO,
                    rowheight=32, borderwidth=0)
        s.map("Treeview", background=[("selected", BLU)],
              foreground=[("selected", BIANCO)])
        s.configure("Treeview.Heading", font=self.f_grassetto,
                    background="#eef1f6", foreground=GRIGIO, relief="flat",
                    padding=(8, 8))
        s.map("Treeview.Heading", background=[("active", "#e2e8f0")])

        s.configure("Vertical.TScrollbar", background="#cbd5e1",
                    troughcolor=SFONDO, bordercolor=SFONDO, arrowcolor=GRIGIO,
                    lightcolor="#cbd5e1", darkcolor="#cbd5e1")
        s.configure("Horizontal.TProgressbar", background=BLU,
                    troughcolor=BORDO, bordercolor=BORDO,
                    lightcolor=BLU, darkcolor=BLU, thickness=8)

    def crea_testata(self):
        testata = tk.Frame(self, bg=TESTATA, padx=18, pady=12)
        testata.pack(fill="x")

        # Il riferimento in self evita che l'immagine venga eliminata
        self.logo = tk.PhotoImage(data=LOGO_PNG)
        tk.Label(testata, image=self.logo, bg=TESTATA,
                 borderwidth=0).pack(side="left", padx=(0, 14))

        testi = tk.Frame(testata, bg=TESTATA)
        testi.pack(side="left")
        tk.Label(testi, text=NOME, font=self.f_titolo, bg=TESTATA,
                 fg=BIANCO).pack(anchor="w")
        tk.Label(testi, text="Controlla se le tue icone sono vettoriali, "
                 "raster o miste", font=self.f_normale, bg=TESTATA,
                 fg="#cbd5e1").pack(anchor="w")

    def crea_barra(self):
        barra = ttk.Frame(self, padding=(16, 14, 16, 0))
        barra.pack(fill="x")
        ttk.Button(barra, text="＋  Apri file…", style="Primario.TButton",
                   command=self.apri_file).pack(side="left", padx=(0, 8))
        ttk.Button(barra, text="Apri cartella…",
                   command=self.apri_cartella).pack(side="left", padx=(0, 12))
        self.sottocartelle = tk.BooleanVar(value=True)
        ttk.Checkbutton(barra, text="Includi sottocartelle",
                        variable=self.sottocartelle).pack(side="left")
        ttk.Button(barra, text="Svuota",
                   command=self.svuota).pack(side="right")
        ttk.Button(barra, text="Esporta CSV…",
                   command=self.esporta).pack(side="right", padx=(0, 8))

    def crea_schede(self):
        """Riquadri con i conteggi: un clic filtra la tabella."""
        riga = ttk.Frame(self, padding=(16, 12))
        riga.pack(fill="x")
        self.schede = {}
        voci = [(TUTTI, BLU, "≡")] + [
            (e, c[0], self.SIMBOLI[e]) for e, c in self.COLORI.items()]
        for i, (nome, colore, simbolo) in enumerate(voci):
            riga.columnconfigure(i, weight=1, uniform="schede")
            scheda = tk.Frame(riga, bg=BIANCO, cursor="hand2", takefocus=True,
                              highlightthickness=2, highlightbackground=BORDO,
                              highlightcolor=BLU)
            scheda.grid(row=0, column=i, sticky="nsew",
                        padx=(0 if i == 0 else 8, 0))
            striscia = tk.Frame(scheda, bg=colore, height=4)
            striscia.pack(fill="x")
            numero = tk.Label(scheda, text="0", font=self.f_numero,
                              bg=BIANCO, fg=colore)
            numero.pack(anchor="w", padx=12, pady=(4, 0))
            titolo = tk.Label(scheda, text=f"{simbolo}  {nome}",
                              font=self.f_normale, bg=BIANCO, fg=GRIGIO)
            titolo.pack(anchor="w", padx=12, pady=(0, 7))
            for w in (scheda, striscia, numero, titolo):
                w.bind("<Button-1>", lambda _e, n=nome: self.imposta_filtro(n))
            for tasto in ("<Return>", "<space>"):
                scheda.bind(tasto, lambda _e, n=nome: self.imposta_filtro(n))
            self.schede[nome] = (scheda, numero, titolo, colore)

    def crea_stato(self):
        barra = tk.Frame(self, bg=SFONDO, padx=16, pady=7)
        barra.pack(side="bottom", fill="x")
        self.stato = tk.StringVar(value="Pronto.")
        tk.Label(barra, textvariable=self.stato, bg=SFONDO, fg=GRIGIO,
                 font=self.f_normale).pack(side="left")
        self.avanzamento = ttk.Progressbar(barra, length=180)
        self.totale_lotto = self.fatti = 0

    def crea_dettagli(self):
        riquadro = tk.Frame(self, bg=BIANCO, highlightthickness=1,
                            highlightbackground=BORDO)
        riquadro.pack(side="bottom", fill="x", padx=16, pady=(10, 0))
        self.fascia = tk.Frame(riquadro, width=6, bg=BORDO)
        self.fascia.pack(side="left", fill="y")
        corpo = tk.Frame(riquadro, bg=BIANCO, padx=12, pady=10)
        corpo.pack(side="left", fill="both", expand=True)

        cima = tk.Frame(corpo, bg=BIANCO)
        cima.pack(fill="x")
        self.distintivo = tk.Label(cima, font=self.f_grassetto, padx=10, pady=3)
        self.distintivo.pack(side="right")
        self.titolo_dettagli = tk.Label(cima, font=self.f_grassetto,
                                        bg=BIANCO, fg=TESTO, anchor="w",
                                        width=1)
        self.titolo_dettagli.pack(side="left", fill="x", expand=True)

        testo = tk.Frame(corpo, bg=BIANCO)
        testo.pack(fill="x", pady=(6, 0))
        scorri = ttk.Scrollbar(testo, orient="vertical")
        scorri.pack(side="right", fill="y")
        self.dettagli = tk.Text(testo, height=5, wrap="word", relief="flat",
                                bg=BIANCO, fg="#374151", font=self.f_normale,
                                highlightthickness=0, borderwidth=0,
                                spacing1=2, state="disabled",
                                yscrollcommand=scorri.set)
        self.dettagli.pack(side="left", fill="x", expand=True)
        scorri.configure(command=self.dettagli.yview)

    def crea_tabella(self):
        centro = tk.Frame(self, bg=BIANCO, highlightthickness=1,
                          highlightbackground=BORDO)
        centro.pack(fill="both", expand=True, padx=16)
        colonne = (("file", "Nome", 250, False), ("cartella", "Cartella", 340, True),
                   ("formato", "Formato", 140, False), ("esito", "Esito", 180, False))
        self.tabella = ttk.Treeview(centro, columns=[c[0] for c in colonne],
                                    show="headings", selectmode="browse")
        for col, titolo, larghezza, estendi in colonne:
            self.tabella.heading(col, text=titolo, anchor="w",
                                 command=lambda c=col: self.ordina(c))
            self.tabella.column(col, width=larghezza, minwidth=100,
                                stretch=estendi)
        for esito, (colore, tenue) in self.COLORI.items():
            self.tabella.tag_configure(esito, background=tenue, foreground=colore)
        scorri = ttk.Scrollbar(centro, orient="vertical",
                               command=self.tabella.yview)
        self.tabella.configure(yscrollcommand=scorri.set)
        scorri.pack(side="right", fill="y")
        self.tabella.pack(side="left", fill="both", expand=True)
        self.tabella.bind("<<TreeviewSelect>>", self.mostra_dettagli)
        # Messaggio mostrato quando la tabella è vuota
        self.vuoto = tk.Label(centro, bg=BIANCO, fg=GRIGIO,
                              font=self.f_normale, justify="center")

    def crea_menu(self):
        barra = tk.Menu(self, tearoff=False)

        menu_file = tk.Menu(barra, tearoff=False)
        menu_file.add_command(label="Esci", accelerator="Ctrl+Q",
                              command=self.destroy)
        barra.add_cascade(label="File", underline=0, menu=menu_file)

        menu_aiuto = tk.Menu(barra, tearoff=False)
        menu_aiuto.add_command(label="Licenza GNU GPL 2",
                               command=self.mostra_licenza)
        menu_aiuto.add_command(label="Info", command=self.mostra_info)
        barra.add_cascade(label="?", menu=menu_aiuto)

        for menu in (barra, menu_file, menu_aiuto):
            menu.configure(bg=BIANCO, fg=TESTO, activebackground=BLU,
                           activeforeground=BIANCO, relief="flat",
                           font=self.f_normale)
        self.config(menu=barra)
        for tasto in ("<Control-q>", "<Control-Q>"):
            self.bind_all(tasto, lambda _e: self.destroy())

    def mostra_licenza(self):
        testo = AVVISO_LICENZA
        for percorso in FILE_LICENZA:
            try:
                testo = percorso.read_text(encoding="utf-8")
                break
            except (OSError, UnicodeError):
                continue

        finestra = tk.Toplevel(self)
        finestra.title("Licenza GNU GPL 2")
        finestra.geometry("700x500")
        finestra.transient(self)
        finestra.bind("<Escape>", lambda _e: finestra.destroy())

        ttk.Button(finestra, text="Chiudi",
                   command=finestra.destroy).pack(side="bottom", pady=8)
        scorri = ttk.Scrollbar(finestra, orient="vertical")
        scorri.pack(side="right", fill="y")
        area = tk.Text(finestra, wrap="word", font="TkFixedFont",
                       padx=10, pady=8, yscrollcommand=scorri.set)
        area.pack(side="left", fill="both", expand=True)
        scorri.configure(command=area.yview)
        area.insert("1.0", testo)
        area.configure(state="disabled")
        finestra.focus_set()

    def mostra_info(self):
        messagebox.showinfo(
            "Info",
            f"{NOME}\nVersione {VERSIONE}\n\n"
            "Controlla se un'icona è vettoriale, raster o mista.\n\n"
            f"Copyright © 2026 {AUTORE}\n"
            "Licenza: GNU GPL versione 2",
            parent=self)

    def apri_file(self):
        modello = " ".join(f"*{e} *{e.upper()}" for e in sorted(ESTENSIONI))
        scelti = filedialog.askopenfilenames(
            title="Scegli le icone",
            filetypes=[("Icone e immagini", modello), ("Tutti i file", "*")])
        if scelti:
            self.aggiungi([Path(f) for f in scelti])

    def apri_cartella(self):
        cartella = filedialog.askdirectory(title="Scegli la cartella")
        if not cartella:
            return
        base = Path(cartella)
        voci = base.rglob("*") if self.sottocartelle.get() else base.glob("*")
        trovati = sorted(p for p in voci
                         if p.suffix.lower() in ESTENSIONI and p.is_file())
        if not trovati:
            messagebox.showinfo("Nessuna icona",
                                "Nella cartella non ci sono file supportati.")
            return
        self.aggiungi(trovati)

    def aggiungi(self, percorsi):
        in_corso = bool(self.coda)
        if not in_corso:
            self.totale_lotto = self.fatti = 0
        self.coda.extend(percorsi)
        self.totale_lotto += len(percorsi)
        self.avanzamento.configure(maximum=max(self.totale_lotto, 1))
        self.avanzamento.pack(side="right")
        if not in_corso:
            self.after(1, self.elabora)

    def elabora(self):
        """Un file per volta, per non bloccare l'interfaccia."""
        if not self.coda:
            return
        percorso = self.coda.pop(0)
        try:
            r = analizza_file(percorso)
        except Exception as e:  # un file anomalo non deve fermare gli altri
            r = risultato(INCERTA, "—", f"Errore di analisi: {e}")

        # Un file già in elenco viene aggiornato, non duplicato
        riga = next((i for i, (p, _) in self.risultati.items() if p == percorso), None)
        valori = (percorso.name, str(percorso.parent), r["formato"],
                  f"{self.SIMBOLI[r['esito']]}  {r['esito']}")
        if riga:
            self.tabella.item(riga, values=valori, tags=(r["esito"],))
        else:
            riga = self.tabella.insert("", "end", values=valori, tags=(r["esito"],))
            self.righe.append(riga)
        self.risultati[riga] = (percorso, r)

        self.fatti += 1
        self.avanzamento.configure(value=self.fatti)
        self.aggiorna_vista()
        if self.tabella.selection() == (riga,):
            self.mostra_dettagli()
        if self.coda:
            self.stato.set(f"Analisi in corso: {self.fatti} di {self.totale_lotto}…")
            self.after(1, self.elabora)
        else:
            self.avanzamento.pack_forget()
            self.stato.set(f"Analisi completata: {self.fatti} file.")

    def imposta_filtro(self, nome):
        self.filtro = nome
        self.aggiorna_vista()

    def aggiorna_vista(self):
        """Aggiorna conteggi, righe visibili e scheda selezionata."""
        conta = {e: 0 for e in self.COLORI}
        for _, r in self.risultati.values():
            conta[r["esito"]] += 1
        conta[TUTTI] = len(self.risultati)
        for nome, (scheda, numero, titolo, colore) in self.schede.items():
            attiva = nome == self.filtro
            numero.configure(text=str(conta[nome]))
            titolo.configure(fg=colore if attiva else GRIGIO,
                             font=self.f_grassetto if attiva else self.f_normale)
            scheda.configure(highlightbackground=colore if attiva else BORDO)

        visibili = []
        for riga in self.righe:
            if self.filtro in (TUTTI, self.risultati[riga][1]["esito"]):
                self.tabella.move(riga, "", len(visibili))
                visibili.append(riga)
            else:
                self.tabella.detach(riga)

        scelta = self.tabella.selection()
        if visibili and (not scelta or scelta[0] not in visibili):
            self.tabella.selection_set(visibili[0])
        elif not visibili and scelta:
            self.tabella.selection_remove(*scelta)
            self.mostra_dettagli()

        if visibili:
            self.vuoto.place_forget()
        else:
            self.vuoto.configure(text=(
                "Nessuna icona da mostrare\n\nUsa «Apri file…» oppure "
                "«Apri cartella…» per iniziare" if not self.risultati else
                f"Nessun file nella categoria «{self.filtro}»"))
            self.vuoto.place(relx=0.5, rely=0.55, anchor="center")

    def scrivi_dettagli(self, testo):
        self.dettagli.configure(state="normal")
        self.dettagli.delete("1.0", "end")
        self.dettagli.insert("1.0", testo)
        self.dettagli.configure(state="disabled")

    def mostra_dettagli(self, _evento=None):
        scelta = self.tabella.selection() if hasattr(self, "tabella") else ()
        if not scelta:
            self.titolo_dettagli.configure(text="Dettagli")
            self.distintivo.configure(text="", bg=BIANCO)
            self.fascia.configure(bg=BORDO)
            self.scrivi_dettagli("Seleziona un file per vedere il risultato dell'analisi.")
            return
        percorso, r = self.risultati[scelta[0]]
        colore, tenue = self.COLORI[r["esito"]]
        self.titolo_dettagli.configure(text=percorso.name)
        self.distintivo.configure(
            text=f"{self.SIMBOLI[r['esito']]}  {r['esito']} · {r['formato']}",
            bg=tenue, fg=colore)
        self.fascia.configure(bg=colore)
        self.scrivi_dettagli(f"Percorso: {percorso}\n{r['dettagli']}")

    def ordina(self, colonna):
        self.inverso[colonna] = not self.inverso.get(colonna, True)

        def chiave(riga):
            valore = self.tabella.set(riga, colonna)
            if colonna == "esito":
                valore = self.risultati[riga][1]["esito"]
            return valore.lower()

        self.righe.sort(key=chiave, reverse=self.inverso[colonna])
        self.aggiorna_vista()

    def esporta(self):
        if not self.risultati:
            messagebox.showinfo("Esporta CSV", "Non ci sono risultati da esportare.")
            return
        nome = filedialog.asksaveasfilename(
            defaultextension=".csv", initialfile="verifica_icone.csv",
            filetypes=[("CSV", "*.csv")])
        if not nome:
            return
        try:
            with open(nome, "w", newline="", encoding="utf-8-sig") as f:
                scrivi = csv.writer(f, delimiter=";")
                scrivi.writerow(["File", "Formato", "Esito", "Dettagli"])
                for riga in self.righe:
                    p, r = self.risultati[riga]
                    scrivi.writerow([str(p), r["formato"], r["esito"],
                                     r["dettagli"].replace("\n", " | ")])
        except OSError as e:
            messagebox.showerror("Errore", f"Impossibile salvare il file:\n{e}")
            return
        self.stato.set(f"CSV salvato: {nome}")

    def svuota(self):
        self.coda.clear()
        if self.righe:
            self.tabella.delete(*self.righe)
        self.righe.clear()
        self.risultati.clear()
        self.filtro = TUTTI
        self.avanzamento.pack_forget()
        self.aggiorna_vista()
        self.mostra_dettagli()
        self.stato.set("Pronto.")


if __name__ == "__main__":
    App().mainloop()
