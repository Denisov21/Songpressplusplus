###############################################################
# Name:             Renderer.py
# Purpose:     Render a song on a dc
# Author:         Luca Allulli (webmaster@roma21.it)
# Modified by:  Denisov21
# Created:     2009-02-21
# Copyright: Luca Allulli (https://www.skeed.it/songpress)
#               Modifications copyright Denisov21
# License:     GNU GPL v2
##############################################################

import wx

from .SongDecorator import *
from .SongTokenizer import *
from .GuitarDiagramRenderer import draw_guitar_diagram_section
from .KlavierRenderer import NEW_ROW_TOKEN, is_entry_drawable
from .SongFormat import *
from .SongBoxes import *
from .ChordArrow import split_arrow, arrow_glyph
from .Accidentals import chord_text
from .Transpose import translateChord, autodetectNotation
from .EditDistance import minEditDist
from . import Voicing as _Voicing
from . import KeySignature as _KeySignature

_ = wx.GetTranslation


class BreakException(Exception):
    pass


class Renderer(object):
    def __init__(self, sf, sd=None, notations=None):
        object.__init__(self)
        if sd is None:
            sd = SongDecorator()
        if notations is None:
            notations = []
        self.text = ""
        self.sd = sd
        self.dc = None
        # SongFormat
        self.starting_sf = sf
        self.sf = sf
        self.format = None
        self.currentBlock = None
        self.currentLine = None
        self.song = None
        self.notation = None
        self.notations = notations
        self.chordPatterns = []
        self.chordsBelow = False
        # 0 = non mostrare, 1 = "♩ = valore", 2 = "BPM: valore"
        self.tempoDisplay = 0
        # True = mostra nell'anteprima, False = solo metadato (non visualizzato)
        self.timeDisplay = True
        self.keyDisplay = True
        # Layout a colonne: numero di colonne (1 = nessuna divisione)
        # e altezza massima per colonna in pixel schermo (0 = auto/illimitata)
        self.columns = 1
        self.columnHeight = 0
        # Modalità di visualizzazione {start_of_grid}: 'pipe' | 'plain' | 'table'
        self.gridDisplayMode = 'pipe'
        # Contatori iniziali per la numerazione delle strofe:
        # permettono di continuare la numerazione tra segmenti {new_page}.
        self.initialVerseCount = 0
        self.initialLabelCount = 0
        self.initialChorusCount = 0

    def BeginBlock(self, type, label=None):
        self.EndBlock()
        if type != SongBlock.title:
            self._ForgetStaffTime()
        if type == SongBlock.verse:
            self.song.verseCount += 1
            if label is None:
                self.song.labelCount += 1
            self.sf.AddVerse()
            self.format = self.sf.verse[-1]
        elif type == SongBlock.chorus:
            self.format = self.sf.chorus
            self.song.chorusCount += 1
        else:
            self.format = self.sf.title
        self.currentBlock = SongBlock(type, self.format)
        self.currentBlock.label = label
        self.currentBlock.verseNumber = self.song.verseCount
        self.currentBlock.verseLabelNumber = self.song.labelCount
        if getattr(self, '_next_page_break', False):
            self.currentBlock.pageBreakBefore = True
            self._next_page_break = False
        if getattr(self, '_next_column_break', False):
            self.currentBlock.columnBreakBefore = True
            self._next_column_break = False

    def EndBlock(self):
        if self.currentBlock is not None:
            self.EndLine()
            # Blocco con {time:} locale: scarta le righe vuote iniziali (senza
            # box) che spingerebbero il testo sotto l'etichetta del blocco.
            if getattr(self.currentBlock, 'time_sig', None) is not None:
                _bx = self.currentBlock.boxes
                while _bx and not any((t.text or '').strip() for t in _bx[0].boxes):
                    _bx.pop(0)
            # Rete di sicurezza: scarta i blocchi verse auto-numerati (label
            # is None) privi di contenuto visibile (vuoti, soli spazi, soli
            # commenti {c:} o righe '#...'). Senza questo un blocco strofa senza
            # testo verrebbe comunque numerato dal decorator, disegnando un
            # riquadro "1" dove non c'e' testo. I blocchi con label esplicita
            # (es. {row}/RowSpacer con label "") NON vengono toccati.
            blk = self.currentBlock
            if blk.type == SongBlock.verse and blk.label is None:
                def _visible(t):
                    s = (t.text or '').strip()
                    return (t.type != SongText.comment
                            and s != '' and not s.startswith('#'))
                if not any(_visible(t) for line in blk.boxes for t in line.boxes):
                    # Annulla l'incremento dei contatori cosi' la numerazione
                    # delle strofe reali resta corretta (1, 2, 3, ...).
                    self.song.labelCount -= 1
                    self.song.verseCount -= 1
                    self.currentBlock = None
                    return
            if self.sf.showChords == 1:
                current = self.currentBlock.chords
                found = False
                for p in self.chordPatterns:
                    led = len(p)
                    med = minEditDist(p, current)
                    if med < led and med < 4:
                        found = True
                        break
                if not found:
                    self.chordPatterns.append(current)
                else:
                    self.currentBlock.RemoveChordBoxes()
            self.song.AddBox(self.currentBlock)
            self.currentBlock = None

    def BeginVerse(self, label=None):
        if self.currentBlock is None:
            self.BeginBlock(SongBlock.verse, label)
            self.label = label

    def BeginChorus(self, label=None):
        self.BeginBlock(SongBlock.chorus, label)

    def ChorusVSkip(self):
        self.EndLine()
        self.BeginLine()
        self.EndLine()

    def BeginTab(self, label=None):
        """Apre un blocco {start_of_tab}: verse con font monospace e accordi soppressi."""
        lbl = label if (label and label.strip()) else _("Tab")
        self.BeginBlock(SongBlock.verse, lbl)
        self.currentBlock.is_tab = True
        # Salva il formato corrente e sostituisce il font con Courier New (monospace)
        self._tab_saved_face = self.sf.face
        self.sf.face = 'Courier New'
        self.format = ParagraphFormat(self.format)
        self.format.face = 'Courier New'

    def EndTab(self):
        """Chiude un blocco {end_of_tab} e ripristina il font."""
        state = self.GetState()
        if state == SongBlock.verse and getattr(self.currentBlock, 'is_tab', False):
            self.EndBlock()
        saved = getattr(self, '_tab_saved_face', None)
        if saved is not None:
            self.sf.face = saved
            self.format = ParagraphFormat(self.sf)
            self.format.face = saved
            self._tab_saved_face = None

    @staticmethod
    def _ParseBeatsTime(a):
        """Parsa il valore di {beats_time: DO=4 SOL=2 ...} → [(accordo_upper, battiti), ...].

        Unico punto di parsing: usato sia dal ramo normale (tokenizer) sia dal
        ramo grid, che non passa dal tokenizer.
        """
        dur = []
        if not a:
            return dur
        for token in a.strip().split():
            if '=' in token:
                chord, _sep, beats = token.partition('=')
                # La freccia di direzione ({beats_time: MI-v=4}) non fa parte del
                # nome: va tolta perche' il nome combaci con quello dell'accordo
                # nel testo ([MI-v] -> 'MI-'), che AddText confronta senza freccia.
                chord = split_arrow(chord.strip())[0] or chord
                try:
                    dur.append((chord.strip().upper(), int(beats.strip())))
                except ValueError:
                    pass
        return dur

    @staticmethod
    def _MatchBeatsToNames(cells, pending):
        """Mappa le celle di una riga grid → battiti per OGNI accordo della cella.

        Una cella può contenere più accordi (es. '|[DO] [SOL] |' → cella 'DO SOL'),
        quindi il risultato per ogni cella è una LISTA di battiti (o None), una voce
        per accordo, allineata a cell.split().

        Stessa semantica di AddText: match per nome (case-insensitive) con consumo
        della voce usata, fallback posizionale sulla prima voce residua.
        `pending` viene consumata (copia difensiva a carico del chiamante).
        """
        out = []
        for cell in cells:
            if not cell or not cell.strip():
                out.append([])
                continue
            cell_beats = []
            for name in cell.split():
                key = name.strip().upper()
                matched = None
                for idx, (chord_name, beats) in enumerate(pending):
                    if chord_name.upper() == key:
                        matched = beats
                        pending.pop(idx)
                        break
                if matched is None and pending:
                    matched = pending.pop(0)[1]   # fallback posizionale
                cell_beats.append(matched)
            out.append(cell_beats)
        return out

    def BeginGrid(self, label=None):
        """Apre un blocco {start_of_grid}: raccoglie le righe in self._grid_rows."""
        import re as _re
        # Chiude un eventuale blocco aperto
        self.EndBlock()
        self._ForgetStaffTime()
        # Etichetta predefinita: dalla preferenza, oppure "Grid" come fallback
        default_label = getattr(self, 'gridDefaultLabel', None) or _("Grid")
        # Estrai size=N, chordtopspacing=N, linespacing=N dalla stringa attributi
        raw = label or ''
        size_match = _re.search(r'\bsize\s*=\s*(\d+(?:[.,]\d{1,2})?)', raw)
        self._grid_size = float(size_match.group(1).replace(',', '.')) if size_match else 1.0
        cts_match = _re.search(r'\bchordtopspacing\s*=\s*(\d+)', raw, _re.IGNORECASE)
        self._grid_chordTopSpacing = int(cts_match.group(1)) if cts_match else None
        ls_match = _re.search(r'\blinespacing\s*=\s*(\d+)', raw, _re.IGNORECASE)
        self._grid_lineSpacing = int(ls_match.group(1)) if ls_match else None
        sd_match = _re.search(r'\bsizedir\s*=\s*(horizontal|vertical|both)\b', raw, _re.IGNORECASE)
        if sd_match:
            self._grid_sizeDir = sd_match.group(1).lower()
        else:
            # Fallback alla preferenza globale
            self._grid_sizeDir = getattr(self, 'gridSizeDir', 'both')
        # 'nolabel' (parola a se') = griglia senza etichetta: nessun riquadro
        # grigio sopra la griglia (cosi' non si scrive «Grid»/«Griglia»).
        nolabel = bool(_re.search(r'(?<![\w=])nolabel(?![\w=])', raw, _re.IGNORECASE))
        # Rimuovi tutti i parametri key=value riconosciuti, il resto è l'etichetta
        clean_label = _re.sub(
            r'\b(?:size|chordtopspacing|linespacing)\s*=\s*\d+(?:[.,]\d{1,2})?'
            r'|\bsizedir\s*=\s*\w+'
            r'|(?<![\w=])nolabel(?![\w=])',
            '', raw, flags=_re.IGNORECASE).strip()
        if nolabel:
            self._grid_label = ''
        else:
            self._grid_label = clean_label if clean_label else default_label
        self._grid_rows = []   # list[list[str]] — celle per ogni riga
        # {beats_time: ...} dentro la griglia: struttura parallela a _grid_rows
        self._grid_beats_rows = []       # list[list[int|None]]
        self._grid_pending_duration = [] # battiti in attesa della prossima riga di celle
        # {time: N/M} dentro la griglia: il primo valore e' l'indicazione laterale
        # del blocco (come per strofe/ritornelli); i successivi sono cambi di tempo
        # a meta' griglia, memorizzati come (indice_riga, valore).
        self._grid_time_sig = None       # str | None
        # Righe sorgente (0-based) per il clic dell'anteprima
        self._grid_src_line = self.lineCount
        self._grid_src_text = getattr(self, '_src_text', '').strip()
        self._grid_time_src = None       # (riga, testo) del {time:} laterale
        self._grid_row_src = []          # parallela a _grid_rows: (riga, testo)
        self._grid_time_changes = []     # list[(int, str)]

    def EndGrid(self):
        """Chiude il blocco grid e aggiunge un SongGridBox alla canzone."""
        rows = getattr(self, '_grid_rows', None)
        if rows is None:
            return
        mode = getattr(self, 'gridDisplayMode', 'pipe')
        # Il font della griglia NON deve ereditare lo stile del blocco precedente:
        # EndBlock() non ripristina self.format, quindi dopo un {end_chorus} (o
        # qualsiasi blocco) self.format e' ancora quello del ritornello (grassetto)
        # e la griglia CODA finirebbe in grassetto. Usiamo un formato base neutro
        # derivato da self.sf, come fa gia' EndTab() nel ripristino.
        grid_fmt = ParagraphFormat(self.sf)
        font = grid_fmt.wxFont
        chord_font  = grid_fmt.chord.wxFont
        chord_color = grid_fmt.chord.color
        label = getattr(self, '_grid_label', _("Grid"))
        beats_rows = getattr(self, '_grid_beats_rows', None) or None
        rows = [[self._ChordText(c) for c in r] for r in rows]
        box = SongGridBox(rows, display_mode=mode, font=font, label=label,
                          beats_rows=beats_rows,
                          size=getattr(self, '_grid_size', 1),
                          chordTopSpacing=getattr(self, '_grid_chordTopSpacing', None),
                          lineSpacing=getattr(self, '_grid_lineSpacing', None),
                          sizeDir=getattr(self, '_grid_sizeDir', 'both'),
                          chord_font=chord_font,
                          chord_color=chord_color)
        # Indicazione di tempo locale della griglia (disegnata di lato, nella
        # colonna dell'etichetta, come per i blocchi strofa/ritornello).
        box.time_sig = getattr(self, '_grid_time_sig', None)
        box.time_changes = list(getattr(self, '_grid_time_changes', None) or [])
        # Riga sorgente per il clic/doppio-clic dell'anteprima: se la griglia ha
        # un {time:} laterale vale quella riga (e' li' che si clicca su 4/4),
        # altrimenti la prima riga di celle, altrimenti {start_of_grid}.
        _tsrc = getattr(self, '_grid_time_src', None)
        _rsrc = getattr(self, '_grid_row_src', None) or []
        box.row_src = list(_rsrc)
        box.time_src = _tsrc
        if _tsrc:
            box.src_line, box.src_text = _tsrc
        elif _rsrc:
            box.src_line, box.src_text = _rsrc[0]
        else:
            box.src_line = getattr(self, '_grid_src_line', self.lineCount)
            box.src_text = getattr(self, '_grid_src_text', '')
        box.pageBreakBefore = getattr(self, '_next_page_break', False)
        if box.pageBreakBefore:
            self._next_page_break = False
        box.columnBreakBefore = getattr(self, '_next_column_break', False)
        if box.columnBreakBefore:
            self._next_column_break = False
        self.song.AddBox(box)
        self._grid_rows = None
        self._grid_label = None
        self._grid_beats_rows = None
        self._grid_pending_duration = []
        self._grid_time_sig = None
        self._grid_time_changes = []
        self._grid_time_src = None
        self._grid_row_src = []

    def _ParseGridLine(self, l):
        """Estrae le celle da una riga del blocco grid.

        Regole di parsing:
            Formato pipe — | separa le battute:
                | Am | F | G |      → ['Am', 'F', 'G']
                | Am |   | G |      → ['Am', '', 'G']  (cella vuota = spazio)
                (spazio vuoto tra || = cella vuota che sposta gli accordi a destra)

            Solo spazi (nessun pipe):
                [C] [G] [Am] [F]  → ogni accordo = cella separata
        """
        import re as _re

        stripped = l.strip()
        if not stripped:
            return []

        _LITERAL = _re.compile(r'\[(\[[^\[\]]*\])\]')   # [[x]] -> [x]

        def _clean_cell(s):
            """Normalizza spazi interni."""
            return ' '.join(s.split())

        # ── Formato pipe: | separa le battute ─────────────────────────
        if '|' in stripped:
            def replace_chord(m):
                return m.group(1)
            plain = _re.sub(r'(?<!\[)\[(?!\[)([^\]]+)\]', replace_chord, stripped)
            plain = _LITERAL.sub(r'\1', plain)
            parts = plain.split('|')
            # Rimuovi bordi vuoti (prima del primo | e dopo l'ultimo |)
            inner = parts[1:-1] if len(parts) >= 2 else parts
            if not inner:
                return []
            # Ogni coppia di | delimita ESATTAMENTE una battuta = una cella.
            # La larghezza in caratteri scritta nell'editor è irrilevante: una
            # battuta più larga (| DO FA SOL |) non genera celle vuote extra.
            # Una battuta senza accordi (| Am |   | G |) resta una cella vuota.
            # Gli spazi interni vengono normalizzati (_clean_cell), così più
            # accordi nella stessa battuta risultano separati da un solo spazio.
            return [_clean_cell(p) for p in inner]

        # ── Solo chord token separati da spazio: ogni accordo = cella ──
        # accordi e [[testo]], nell'ordine in cui compaiono
        chords = [m.group(1) or m.group(2) for m in _re.finditer(
            r'\[(\[[^\[\]]*\])\]|(?<!\[)\[(?!\[)([^\]]+)\]', l)]
        if chords:
            return chords

        # ── Testo puro: ogni parola = cella ───────────────────────────
        words = [_clean_cell(w) for w in stripped.split()]
        return [w for w in words if w]

    def _AddKlavierEntry(self, entry):
        """Aggiunge una voce ({taste:} / {fingering:}) alla lista delle tastiere.

        Se nell'editor, tra la direttiva tastiera precedente e questa, è stata
        lasciata almeno una riga vuota, alla voce viene accodato NEW_ROW_TOKEN:
        il KlavierRenderer la disegnerà su una nuova riga. Senza riga vuota la
        voce resta identica a prima (le tastiere si dispongono di seguito, con
        il solo a capo automatico a fine riga).

        Se l'accordo non e' supportato la voce non viene aggiunta: niente
        tastiera e, se non ce ne sono altre, nemmeno il titolo della sezione.
        Un'eventuale riga vuota che la precede vale per la tastiera successiva.
        """
        entry = entry.strip()
        if not is_entry_drawable(entry, self.notations):
            self._klavier_line = True
            return
        if self._klavier_blank and self.song.klavier_list:
            entry += ' ' + NEW_ROW_TOKEN
        self._klavier_blank = False   # la riga vuota è "consumata"
        self._klavier_line = True     # questa riga contiene una direttiva tastiera
        self.song.klavier_list.append(entry)

    def RowSpacer(self):
        """Inserisce mezza riga vuota come blocco autonomo (comando {row} / {r})."""
        self.EndBlock()
        self.BeginBlock(SongBlock.verse, "")  # label "" = non numerato, nessuna etichetta
        self.BeginLine()
        # Crea un testo vuoto con font dimezzato per ottenere metà dell'altezza normale
        half_format = ParagraphFormat(self.sf)
        half_format.size = max(1, self.sf.size // 2)
        t = SongText(" ", half_format.wxFont, SongText.text, half_format.color)
        self.currentLine.AddBox(t)
        self.EndLine()
        self.EndBlock()

    def AddText(self, text, type=SongText.text):
        arrow = ''
        if type == SongText.chord:
            text, arrow = split_arrow(text)
        # Dentro un blocco {start_of_tab} gli accordi non vengono visualizzati:
        # il tab ASCII è già notazione completa, i chord marker sono ridondanti.
        if type == SongText.chord and self.currentBlock is not None and getattr(self.currentBlock, 'is_tab', False):
            return
        if(
            text.strip() != ''
            and type != SongText.title
            and type != SongText.subtitle
            and type != SongText.comment
            and self.currentBlock is not None
            and self.currentBlock.type == SongBlock.title
        ):
            self.EndBlock()
        if type == SongText.comment and self.currentBlock is None:
            self.BeginBlock(SongBlock.title)
            self.format = self.sf.title
        else:
            # Non aprire una nuova strofa (numerata) per testo di soli spazi
            # quando non c'e' un blocco aperto: i tab/spazi tra direttive inline
            # come '{tempo:}\t\t{time:...}\t{key:...}' vengono tokenizzati come
            # testo e creerebbero una strofa fantasma numerata "1" davanti al
            # sottotitolo. Dentro un blocco gia' aperto gli spazi restano validi.
            if (self.currentBlock is None
                    and type != SongText.chord
                    and (text is None or text.strip() == '')):
                return
            self.BeginVerse()
        self.BeginLine()
        if type == SongText.comment:
            text = "(" + text + ")"
            format = self.format.comment
            font = format.wxFont
        elif type == SongText.chord:
            format = self.format.chord
            if self.sf.showChords == 1:
                self.currentBlock.chords.append(translateChord(text, self.notation, self.notation))
            font = self._styled_font(format.wxFont, self._chord_bold,
                                     self._chord_italic, self._chord_underline)
        else:
            format = self.format
            if type == SongText.text:
                font = self._styled_font(format.wxFont, self._text_bold,
                                         self._text_italic, self._text_underline)
            else:
                font = format.wxFont
        # Bemolli e diesis con 'b' e '#' o coi simboli: cambia solo la scritta nel box, `text`
        # resta il nome vero dell'accordo (serve qui sotto per {beats_time:})
        t = SongText(self._ChordText(text) if type == SongText.chord else text,
                     font, type, format.color)
        t.arrow = arrow
        if type == SongText.chord and getattr(self, '_pending_voicing', None):
            # Note da scrivere sopra l'accordo ({voicing:}): voce posizionale
            _vo = self._pending_voicing.pop(0)
            if _vo:
                t.voicing = _vo
        if type == SongText.chord and self._pending_duration:
            # Associa la durata in battiti all'accordo corrispondente.
            # Prima cerca per nome accordo (case-insensitive), poi usa
            # la posizione sequenziale come fallback per accordi non trovati.
            matched_beats = None
            matched_idx   = None
            chord_upper = text.strip().upper()
            for idx, (chord_name, beats) in enumerate(self._pending_duration):
                if chord_name.upper() == chord_upper:
                    matched_beats = beats
                    matched_idx   = idx
                    break
            if matched_beats is None and self._duration_chord_idx < len(self._pending_duration):
                # Fallback posizionale
                matched_beats = self._pending_duration[self._duration_chord_idx][1]
                matched_idx   = self._duration_chord_idx
            if matched_beats is not None:
                t.duration_beats = matched_beats
                # Rimuove la voce usata per non riassegnarla
                self._pending_duration.pop(matched_idx)
                self._duration_chord_idx = 0
                # Se la lista è esaurita, rilascia anche lo snapshot del formato
                if not self._pending_duration:
                    self._beats_time_format_snapshot = None
        if not type == SongText.chord or self.sf.showChords > 0:
            self.currentLine.AddBox(t)

    def _ChordText(self, text):
        """Accordo come va scritto in uscita. I formati di solo testo (TAB)
        tengono 'b' e '#', perche' vengono riletti come accordi."""
        if getattr(self.sd, 'plainAccidentals', False):
            return text
        return chord_text(text)

    def AddTitle(self, title):
        if self.currentBlock is None or self.currentBlock.type != SongBlock.title:
            self.BeginBlock(SongBlock.title)
        self.format = self.sf.title
        self.AddText(title, SongText.title)

    def AddSubTitle(self, title):
        if self.currentBlock is None or self.currentBlock.type != SongBlock.title:
            self.BeginBlock(SongBlock.title)
        self.format = self.sf.subtitle
        self.AddText(title, SongText.subtitle)

    # ── Riga dei metadati ({meta_show: Campo: valore}) ────────────────────────
    # Stile: etichetta («Tempo liturgico:») piccola e grigia, valore
    # («Avvento») in evidenza. Per cambiare l'aspetto basta modificare questi
    # valori: nessun altro punto del codice li usa.
    META_LABEL_COLOUR = (110, 110, 110)  # grigio (None = colore del sottotitolo)
    META_LABEL_SCALE  = 0.85             # corpo dell'etichetta rispetto al sottotitolo
    META_VALUE_BOLD   = True
    META_VALUE_ITALIC = True
    META_VALUE_FACE   = None             # nome del carattere (es. u"Georgia"); None = quello del sottotitolo
    META_VALUE_COLOUR = None             # (r, g, b) oppure None = colore del sottotitolo

    @classmethod
    def SetMetaStyle(cls, label_colour_hex=None, label_size_pct=None,
                     value_bold=None, value_italic=None, value_face=None,
                     value_colour_hex=None, colour_mode=None,
                     season_colours=None):
        """Imposta lo stile della riga dei metadati (le opzioni di Songpress++).
        Vale per tutti i Renderer (anteprima, stampa, esportazioni). Un
        argomento None lascia invariato il valore corrente; una stringa vuota
        per colore o carattere significa «come il sottotitolo»."""
        def _rgb(h):
            h = (h or u'').strip().lstrip(u'#')
            if len(h) == 6:
                try:
                    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
                except ValueError:
                    pass
            return None
        if label_colour_hex is not None:
            cls.META_LABEL_COLOUR = _rgb(label_colour_hex)
        if label_size_pct is not None:
            cls.META_LABEL_SCALE = max(0.3, min(2.0, float(label_size_pct) / 100.0))
        if value_bold is not None:
            cls.META_VALUE_BOLD = bool(value_bold)
        if value_italic is not None:
            cls.META_VALUE_ITALIC = bool(value_italic)
        if value_face is not None:
            cls.META_VALUE_FACE = value_face.strip() or None
        if value_colour_hex is not None:
            cls.META_VALUE_COLOUR = _rgb(value_colour_hex)
        if season_colours:
            cols = dict(cls.META_SEASON_COLOURS)
            for grp, h in season_colours.items():
                rgb = _rgb(h)
                if grp in cols and rgb:
                    cols[grp] = rgb
            cls.META_SEASON_COLOURS = cols
        if colour_mode is not None:
            cls.META_COLOUR_MODE = u'season' if colour_mode == u'season' else u'fixed'

    # Colore del valore in base al tempo liturgico (modalita' 'season'):
    # vale solo per il campo «Tempo liturgico»; gli altri usano il colore fisso.
    META_COLOUR_MODE = u'fixed'
    # Quattro colori (gruppi); ogni tempo appartiene a un gruppo.
    META_SEASON_COLOURS = {
        u"violet": (123, 45, 142), u"green": (46, 125, 50),
        u"gold": (184, 134, 11), u"blue": (42, 139, 214),
    }
    META_SEASON_GROUP = {
        u"Advent": u"violet", u"Lent": u"violet",
        u"Ordinary Time": u"green",
        u"Christmas": u"gold", u"Easter": u"gold", u"Easter Triduum": u"gold",
        u"Marian": u"blue",
    }

    @classmethod
    def _meta_season_colour(cls, label, value):
        """(r,g,b) del tempo liturgico indicato da «label: value», o None se
        il campo non e' il tempo liturgico o il valore non e' riconosciuto."""
        try:
            try:
                from .MetaFields import _meta_fields
            except ImportError:
                from MetaFields import _meta_fields
            for key, ident, lab, vals in _meta_fields():
                if key != u"liturgical_season":
                    continue
                if label.strip().lower() not in (lab.lower(), u"liturgical season"):
                    return None
                for part in value.split(u","):
                    p = part.strip().lower()
                    for canon, tr in vals:
                        if p in (canon.lower(), tr.lower()):
                            return cls.META_SEASON_COLOURS.get(
                                cls.META_SEASON_GROUP.get(canon))
        except Exception:
            pass
        return None

    def AddMetaLine(self, text):
        """Riga sotto il titolo per un metadato «Campo: valore»: due testi
        sulla stessa riga, l'etichetta discreta e il valore in evidenza.
        Se il testo non ha la forma «Campo: valore» si comporta come un
        normale sottotitolo."""
        label, sep, value = text.partition(u': ')
        if not sep or not value.strip():
            self.AddSubTitle(text)
            return
        if self.currentBlock is None or self.currentBlock.type != SongBlock.title:
            self.BeginBlock(SongBlock.title)
        self.format = self.sf.subtitle
        self.BeginLine()
        fmt = self.format

        lab_font = wx.Font(fmt.wxFont)
        lab_font.SetPointSize(max(1, int(round(
            lab_font.GetPointSize() * self.META_LABEL_SCALE))))
        lab_col = wx.Colour(*self.META_LABEL_COLOUR) \
            if self.META_LABEL_COLOUR else fmt.color
        self.currentLine.AddBox(
            SongText(label + u': ', lab_font, SongText.subtitle, lab_col))

        val_font = self._styled_font(fmt.wxFont, self.META_VALUE_BOLD,
                                     self.META_VALUE_ITALIC, False)
        if self.META_VALUE_FACE:
            if val_font is fmt.wxFont:
                val_font = wx.Font(val_font)
            val_font.SetFaceName(self.META_VALUE_FACE)
        season = self._meta_season_colour(label, value) \
            if self.META_COLOUR_MODE == u'season' else None
        if season:
            val_col = wx.Colour(*season)
        else:
            val_col = wx.Colour(*self.META_VALUE_COLOUR) \
                if self.META_VALUE_COLOUR else fmt.color
        self.currentLine.AddBox(
            SongText(value.strip(), val_font, SongText.subtitle, val_col))

    # ── {time:} scritto sul rigo di {keysig:} ─────────────────────────────────
    # Fuori dai blocchi, {time:} e {keysig:} vicini (in qualunque ordine, senza
    # strofe, ritornelli o griglie in mezzo) danno un solo rigo: chiave,
    # armatura, tempo.
    def _ForgetStaffTime(self):
        """Da qui in poi {time:} e {keysig:} gia' letti non si uniscono piu'."""
        self._staff_time = None      # ultimo {time:} mostrato come testo
        self._staff_keysig = None    # (box, info) di un {keysig:} senza tempo

    def _TakeStaffTime(self):
        """Toglie dalla pagina l'ultimo {time:} scritto come testo e ne ritorna
        il valore, da disegnare sul rigo; None se non c'e'."""
        if self._staff_time is None:
            return None
        value, block, line, text = self._staff_time
        self._staff_time = None
        line.boxes.remove(text)
        if line is not self.currentLine and not line.boxes:
            block.boxes.remove(line)
        if not block.boxes and (block is not self.currentBlock
                                or not self.currentLine
                                or not self.currentLine.boxes):
            # Blocco rimasto vuoto: l'interruzione di pagina o di colonna che
            # portava passa al rigo
            self._next_page_break |= block.pageBreakBefore
            self._next_column_break |= getattr(block, 'columnBreakBefore', False)
            if block is self.currentBlock:
                self.currentBlock = self.currentLine = None
            else:
                self.song.boxes.remove(block)
        return value

    def BeginLine(self):
        if self.currentLine is None:
            if self.song.drawWholeSong or self.fromLine <= self.lineCount <= self.toLine:
                self.currentBlock.drawBlock = True
            self.currentLine = SongLine()
            # Riga sorgente di questa SongLine: usata dal doppio-click
            # dell'anteprima per selezionare la riga giusta nell'editor.
            try:
                self.currentLine.src_line = self.lineCount
                self.currentLine.src_text = getattr(self, '_src_text', '').strip()
            except Exception:
                pass

    def EndLine(self):
        if self.currentLine is not None:
            if len(self.currentLine.boxes) > 0 or self.currentBlock.type != SongBlock.title:
                self.currentBlock.AddBox(self.currentLine)
            self.currentLine = None

    def GetAttribute(self):
        try:
            tok = self.tkz.next()
            if tok.token != SongTokenizer.colonToken:
                self.tkz.Repeat()
                return None
            tok = self.tkz.next()
            if tok.token != SongTokenizer.attrToken:
                self.tkz.Repeat()
                return ''
            return tok.content
        except StopIteration:
            pass
        return None

    def GetState(self):
        return None if self.currentBlock is None else self.currentBlock.type

    @staticmethod
    def _style_flag(a):
        """Interpreta il valore di una direttiva di stile booleana.

        {chordbold}  -> a is None      -> False (reset al default)
        {chordbold:1}-> a == '1'       -> True
        {chordbold:0}-> a == '0'       -> False
        """
        if a is None:
            return False
        return a.strip().lower() not in ('', '0', 'false', 'no', 'off')

    def _styled_font(self, font, bold, italic, underline):
        """Restituisce una copia di `font` con lo stile richiesto.

        Se nessun flag è attivo restituisce il font originale (nessuna copia),
        così da non toccare l'oggetto potenzialmente condiviso dal formato.
        """
        if not (bold or italic or underline):
            return font
        f = wx.Font(font)   # copia
        if bold:
            f.SetWeight(wx.FONTWEIGHT_BOLD)
        if italic:
            f.SetStyle(wx.FONTSTYLE_ITALIC)
        if underline:
            f.SetUnderlined(True)
        return f

    def Render(self, text, dc, fromLine = -1, toLine = -1):
        self.text = text
        self.dc = dc
        self.verseNumber = 0
        self.format = self.starting_sf
        self.currentLine = None
        self.currentBlock = None
        self.lineCount = -1
        self.fromLine = fromLine
        self.toLine = toLine
        self.sf = SongFormat(self.starting_sf)
        self.song = SongSong(self.sf)
        self.song.verseCount = self.initialVerseCount
        self.song.labelCount = self.initialLabelCount
        self.song.chorusCount = self.initialChorusCount
        self.song.drawWholeSong = fromLine == -1
        self.song.chordsBelow = self.chordsBelow
        self.song.klavier_list = []  # accordi da mostrare come tastiere
        self.song.define_list  = []  # diagrammi chitarra da mostrare
        # Stato per il "vai a capo" tra tastiere: una riga vuota nell'editor tra
        # due direttive {taste:}/{fingering:} consecutive sposta la seconda su
        # una nuova riga di tastiere (vedi _AddKlavierEntry).
        self._klavier_last = False   # l'ultima riga significativa era una direttiva tastiera
        self._klavier_blank = False  # ...ed è seguita da almeno una riga vuota
        self._klavier_line = False   # la riga corrente contiene una direttiva tastiera
        # Dizionario durate accordi dalla direttiva {beats_time: ACCORDO=battiti ...}
        # Attivo per la riga immediatamente successiva alla direttiva.
        self._pending_duration = []   # lista di (accordo, battiti) in ordine
        self._duration_chord_idx = 0  # indice accordo corrente nella riga
        # Snapshot del ParagraphFormat al momento di {beats_time}: evita che un
        # {linespacing} successivo (sulla stessa riga o prima degli accordi) alteri
        # retroattivamente il formato già in uso per la riga con duration_beats.
        self._beats_time_format_snapshot = None
        # Direttiva {voicing: DO-MI-SOL ...}: una voce (lista di note o None) per
        # ogni accordo della riga successiva, consumate in ordine da AddText().
        self._pending_voicing = []
        # Stato stile inline (grassetto/corsivo/sottolineato) per accordi e testo.
        # Attivato da {chordbold:1}/{textbold:1}... e ripristinato dalla forma
        # vuota {chordbold}/{textbold}. Applicato al wx.Font in AddText().
        self._chord_bold = self._chord_italic = self._chord_underline = False
        self._text_bold  = self._text_italic  = self._text_underline  = False
        # Quante direttive {key:} sono state incontrate nel brano corrente:
        # la prima e' la tonalita' iniziale, le successive sono cambi di tonalita'.
        self._key_count = 0

        self.song.columns = self.columns
        self.song.columnHeight = self.columnHeight
        self.song.timeDisplay = self.timeDisplay
        self.song.keyDisplay = self.keyDisplay
        self._next_page_break = False
        self._next_column_break = False
        self._ForgetStaffTime()
        if self.sf.showChords == 1:
            self.notation = autodetectNotation(text, self.notations)
            self.chordPatterns = []

        import re as _re_grid
        _EOG_RE = _re_grid.compile(r'\{(?:end_of_grid|eog)\s*\}', _re_grid.IGNORECASE)
        # Riga composta SOLO da {beats_time: ...} (usata dentro i blocchi grid)
        _BT_RE = _re_grid.compile(r'^\{\s*beats_time\s*:?([^}]*)\}$', _re_grid.IGNORECASE)
        # Riga composta SOLO da {time: N/M} (usata dentro i blocchi grid)
        _TIME_RE = _re_grid.compile(r'^\{\s*time\s*(?::([^}]*))?\}$', _re_grid.IGNORECASE)
        # Riga composta SOLO da {voicing: ...}: nelle griglie non e' disegnata,
        # ma va consumata (altrimenti finirebbe in una cella come testo)
        _VO_RE = _re_grid.compile(r'^\{\s*voicing\s*:?([^}]*)\}$', _re_grid.IGNORECASE)

        for l in self.text.splitlines():
            self.lineCount += 1
            self._src_text = l
            state = self.GetState()

            # ── Blocco grid: raccoglie le righe in _grid_rows ─────────
            if getattr(self, '_grid_rows', None) is not None:
                # Il contenuto di una grid interrompe la sequenza di tastiere
                self._klavier_last = False
                self._klavier_blank = False
                # Commento a fianco di un comando ({time:4/4} #...): dentro la
                # grid non si passa dal tokenizer, quindi va tolto qui
                l = SongTokenizer.StripInlineComment(l)
                stripped_l = l.strip()
                # {beats_time: ...} da solo sulla riga → battiti per la riga di celle
                # successiva. Dentro la grid non si passa dal tokenizer, quindi la
                # direttiva va intercettata qui, altrimenti finirebbe in una cella.
                _bt = _BT_RE.match(stripped_l)
                if _bt:
                    self._grid_pending_duration = self._ParseBeatsTime(_bt.group(1))
                    continue
                if _VO_RE.match(stripped_l):
                    continue
                # {time: N/M} da solo sulla riga → indicazione di tempo della griglia.
                # Come {beats_time}, dentro la grid non passa dal tokenizer: va
                # intercettata qui, altrimenti finirebbe in una cella. Viene sempre
                # consumata; e' mostrata solo se timeDisplay e' attivo.
                _tm = _TIME_RE.match(stripped_l)
                if _tm:
                    _tval = (_tm.group(1) or '').strip()
                    if _tval and self.timeDisplay:
                        if self._grid_time_sig is None or not self._grid_rows:
                            # Primo {time:} (o nuovo {time:} prima di qualsiasi riga):
                            # indicazione laterale della griglia
                            self._grid_time_sig = _tval
                            self._grid_time_src = (self.lineCount, self._src_text.strip())
                        else:
                            # Cambio di tempo a meta' griglia: prima della riga N
                            self._grid_time_changes.append(
                                (len(self._grid_rows), _tval))
                    continue
                # {row} / {r} da solo sulla riga → riga vuota separatrice
                if stripped_l in ('{row}', '{r}'):
                    self._grid_rows.append([])   # lista vuota = riga vuota
                    self._grid_row_src.append((self.lineCount, self._src_text.strip()))
                    self._grid_beats_rows.append([])
                    continue
                # Se la riga contiene {end_of_grid} o {eog} la passiamo alla
                # tokenizzazione normale (che chiuderà il blocco via EndGrid).
                # Nota: non basta controllare startswith/endswith perché una riga
                # come "{end_of_grid}{row}" inizia con '{' e finisce con '}' ma
                # contiene il tag di chiusura e deve uscire dal ramo grid.
                if _EOG_RE.search(stripped_l):
                    pass   # esce dall'if, va alla tokenizzazione normale sotto
                else:
                    cells = self._ParseGridLine(l)
                    if cells:
                        self._grid_rows.append(cells)
                        self._grid_row_src.append((self.lineCount, l.strip()))
                        pending = list(self._grid_pending_duration)
                        if pending:
                            self._grid_beats_rows.append(
                                self._MatchBeatsToNames(cells, pending))
                            # I battiti valgono solo per la riga immediatamente
                            # successiva alla direttiva (come nel corpo del brano).
                            self._grid_pending_duration = []
                        else:
                            self._grid_beats_rows.append([[] for _c in cells])
                    continue
            # ─────────────────────────────────────────────────────────

            self.tkz = SongTokenizer(l)
            self._klavier_line = False
            empty = True
            # Riga di commento ChordPro '#...': va ignorata come una riga vuota
            # (chiude il blocco corrente) a prescindere da come SongTokenizer
            # classifichi '#' non seguito da spazio. Le direttive '# {..}' sono
            # gia' rimosse a monte da _strip_hash_commands, quindi qui '#...' e'
            # sempre un commento libero: non deve generare testo ne' una strofa
            # numerata (era la causa del riquadro "1" vuoto subito dopo il titolo).
            if l.lstrip().startswith('#'):
                self.EndLine()
                if state in (SongBlock.verse, SongBlock.title):
                    self.EndBlock()
                elif state == SongBlock.chorus:
                    self.ChorusVSkip()
                continue
            for tok in self.tkz:
                state = self.GetState()
                t = tok.token
                if t == SongTokenizer.commentToken:
                    # Riga di commento (#...): ignorata interamente come se fosse vuota.
                    # Non si imposta empty=False, così il blocco corrente viene chiuso
                    # esattamente come farebbe una riga vuota.
                    # Commento a fianco di un comando ({time:4/4} #...): empty e' gia'
                    # False, quindi la riga vale come se ci fosse solo il comando.
                    break
                empty = False
                if t == SongTokenizer.normalToken:
                    self.AddText(tok.content)
                elif t == SongTokenizer.literalToken:
                    # [[testo]] -> testo normale "[testo]"
                    self.AddText(tok.content[1:-1])
                elif t == SongTokenizer.chordToken:
                    self.AddText(tok.content[1:], SongText.chord)
                elif t == SongTokenizer.commandToken:
                    cmd = tok.content.lower()
                    if cmd == 'soc' or cmd == 'start_of_chorus':
                        a = self.GetAttribute()
                        self.BeginChorus(a if (a and a.strip()) else None)
                    elif (cmd == 'eoc' or cmd == 'end_of_chorus') and state == SongBlock.chorus:
                        self.EndBlock()
                    # --- Nuovi comandi strutturati ---
                    elif cmd == 'start_verse':
                        # Strofa non numerata: passa label="" (non-None) così
                        # BeginBlock non incrementa labelCount e il decorator
                        # non visualizza nessuna etichetta numerica.
                        a = self.GetAttribute()
                        label = a if (a and a.strip()) else ""
                        self.BeginBlock(SongBlock.verse, label)
                    elif cmd == 'end_verse':
                        if state == SongBlock.verse:
                            self.EndBlock()
                    elif cmd == 'start_verse_num':
                        # Strofa numerata: passa label=None per l'auto-numerazione
                        a = self.GetAttribute()
                        self.BeginBlock(SongBlock.verse, a if (a and a.strip()) else None)
                    elif cmd == 'end_verse_num':
                        if state == SongBlock.verse:
                            self.EndBlock()
                    elif cmd == 'sov' or cmd == 'start_of_verse':
                        # Forma breve ChordPro della strofa numerata: equivale a
                        # {start_verse_num} (etichetta opzionale, altrimenti auto-numerata)
                        a = self.GetAttribute()
                        self.BeginBlock(SongBlock.verse, a if (a and a.strip()) else None)
                    elif cmd == 'eov' or cmd == 'end_of_verse':
                        if state == SongBlock.verse:
                            self.EndBlock()
                    elif cmd == 'start_chorus':
                        a = self.GetAttribute()
                        self.BeginChorus(a if (a and a.strip()) else None)
                    elif cmd == 'end_chorus':
                        if state == SongBlock.chorus:
                            self.EndBlock()
                    elif cmd == 'start_chord':
                        # Introduzione accordi: etichetta fissa, non numerata
                        a = self.GetAttribute()
                        label = a if (a and a.strip()) else _("Intro")
                        self.BeginBlock(SongBlock.verse, label)
                    elif cmd == 'end_chord':
                        if state == SongBlock.verse:
                            self.EndBlock()
                    elif cmd == 'start_bridge':
                        # Inciso: non numerato. Senza etichetta esplicita passa
                        # label="" (non-None) cosi' BeginBlock non incrementa
                        # labelCount e il decorator non disegna alcun numero.
                        a = self.GetAttribute()
                        label = a.strip() if (a and a.strip()) else ""
                        self.BeginBlock(SongBlock.verse, label)
                    elif cmd == 'end_bridge':
                        if state == SongBlock.verse:
                            self.EndBlock()
                    elif cmd == 'start_of_tab' or cmd == 'sot':
                        a = self.GetAttribute()
                        self.BeginTab(a)
                    elif cmd == 'end_of_tab' or cmd == 'eot':
                        self.EndTab()
                    elif cmd == 'start_of_grid' or cmd == 'sog' or cmd == 'grid':
                        a = self.GetAttribute()
                        self.BeginGrid(a)
                    elif cmd == 'end_of_grid' or cmd == 'eog':
                        self.EndGrid()
                    elif cmd == 'new_page' or cmd == 'np':
                        # Interruzione di pagina esplicita: chiudi il blocco corrente
                        # e segna il prossimo blocco con pageBreakBefore=True
                        self.EndBlock()
                        self._next_page_break = True
                        self._ForgetStaffTime()
                    elif cmd == 'column_break' or cmd == 'colb':
                        # Interruzione di colonna esplicita: chiudi il blocco corrente
                        # e segna il prossimo blocco con columnBreakBefore=True
                        self.EndBlock()
                        self._next_column_break = True
                    elif cmd == 'row' or cmd == 'r':
                        # Riga vuota autonoma (spacer verticale senza testo né linee)
                        self.RowSpacer()
                    elif cmd == 'bar':
                        # {bar} dentro un blocco grid è già gestito come separatore
                        # di battuta nel parser di riga; fuori da una grid è ignorato.
                        pass
                    elif cmd == 'start_of_part' or cmd == 'sop':
                        # Sezione generica (ChordPro 6): trattata come strofa
                        # con etichetta opzionale; non numerata di default.
                        a = self.GetAttribute()
                        label = a.strip() if (a and a.strip()) else _("Part")
                        self.BeginBlock(SongBlock.verse, label)
                    elif cmd == 'end_of_part' or cmd == 'eop':
                        if state == SongBlock.verse:
                            self.EndBlock()
                    elif cmd == 'meta_show':
                        # Metadato {meta: campo valore} da mostrare in pagina
                        # (es. tempo liturgico). Direttiva interna: la scrive
                        # SongpressFrame._render_meta_directives con il testo gia'
                        # tradotto ("Tempo liturgico: Avvento") quando 'Metadata'
                        # e' disattivato. E' una riga sotto il titolo, come
                        # {album:} o {capo:}, non un commento tra parentesi.
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddMetaLine(a.strip())
                    # Metadati estesi (ChordPro 6) — trattati come puri metadati:
                    # non visualizzati nell'anteprima, ignorati silenziosamente.
                    elif cmd in ('sorttitle', 'keywords', 'topic', 'collection',
                                 'language', 'pagetype', 'columns', 'meta',
                                 'transpose', 'duration', 'watermark'):
                        self.GetAttribute()   # consuma il token `:valore` senza usarlo
                    elif cmd == 'new_song':
                        # Inizio nuovo brano nello stesso documento:
                        # chiudi il blocco corrente e azzera i contatori
                        # di strofe e ritornelli così la numerazione riparte da 1.
                        # Azzera anche chordPatterns per evitare che il filtro
                        # "una strofa per schema" (showChords==1) confronti le
                        # strofe del nuovo brano con gli schemi di quello precedente.
                        self.EndBlock()
                        self.song.verseCount = 0
                        self.song.labelCount = 0
                        self.song.chorusCount = 0
                        self._key_count = 0   # il nuovo brano riparte dalla sua tonalita' iniziale
                        self.sf.verse = []
                        self.chordPatterns = []
                    # --- Fine nuovi comandi ---
                    elif cmd == 'c' or cmd == 'comment':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddText(a, SongText.comment)
                    elif cmd == 'comment_italic' or cmd == 'ci':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddText(a, SongText.comment)
                            if self.currentLine is not None and self.currentLine.boxes:
                                self.currentLine.boxes[-1].is_italic = True
                    elif cmd == 'comment_box' or cmd == 'cb':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddText(a, SongText.comment)
                            if self.currentLine is not None and self.currentLine.boxes:
                                self.currentLine.boxes[-1].is_box = True
                    elif cmd == 't' or cmd == 'title':
                        a = self.GetAttribute()
                        if a is not None:
                            self.AddTitle(a)
                    elif cmd == 'st' or cmd == 'subtitle':
                        a = self.GetAttribute()
                        if a is not None:
                            self.AddSubTitle(a)
                    elif cmd == 'tempo':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            # Supporta il formato {tempo: N,M} dove M è la
                            # modalità di visualizzazione locale (sovrascrive
                            # self.tempoDisplay per questo comando soltanto).
                            raw = a.strip()
                            if ',' in raw:
                                bpm_part, _sep, mode_part = raw.partition(',')
                                bpm_str = bpm_part.strip()
                                try:
                                    local_display = int(mode_part.strip())
                                except ValueError:
                                    local_display = self.tempoDisplay
                            else:
                                bpm_str = raw
                                local_display = self.tempoDisplay
                            if local_display == 0:
                                self.AddSubTitle('Tempo: %s' % bpm_str)
                            elif local_display == 1:
                                self.AddSubTitle(u' = %s' % bpm_str)
                                # Marca l'ultimo SongText aggiunto per disegnare la bitmap della nota
                                if self.currentLine is not None and self.currentLine.boxes:
                                    self.currentLine.boxes[-1].is_tempo_note = True
                            elif local_display == 2:
                                self.AddSubTitle('BPM: %s' % bpm_str)
                            elif local_display == 3:
                                self.AddSubTitle(u' = %s' % bpm_str)
                                if self.currentLine is not None and self.currentLine.boxes:
                                    self.currentLine.boxes[-1].is_tempo_metro = True
                            # local_display == -1 → metadato, non visualizzato
                    elif cmd == 'tempo_m':
                        # Minima (nota da mezzo) — img/minima_32x32.png — icona FISSA
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '' and self.tempoDisplay != -1:
                            if self.tempoDisplay == 2:
                                self.AddSubTitle('BPM: %s' % a.strip())
                            else:
                                self.AddSubTitle(u' = %s' % a.strip())
                            if self.currentLine is not None and self.currentLine.boxes:
                                self.currentLine.boxes[-1].is_tempo_half_note = True
                    elif cmd == 'tempo_mp':
                        # Minima puntata — img/minima_punto.png — icona FISSA
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '' and self.tempoDisplay != -1:
                            if self.tempoDisplay == 2:
                                self.AddSubTitle('BPM: %s' % a.strip())
                            else:
                                self.AddSubTitle(u' = %s' % a.strip())
                            if self.currentLine is not None and self.currentLine.boxes:
                                self.currentLine.boxes[-1].is_tempo_dotted_half = True
                    elif cmd == 'tempo_s':
                        # Semiminima (nota da un quarto) — img/semiminima_32x32.png — icona FISSA
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '' and self.tempoDisplay != -1:
                            if self.tempoDisplay == 2:
                                self.AddSubTitle('BPM: %s' % a.strip())
                            else:
                                self.AddSubTitle(u' = %s' % a.strip())
                            if self.currentLine is not None and self.currentLine.boxes:
                                self.currentLine.boxes[-1].is_tempo_quarter_note = True
                    elif cmd == 'tempo_c':
                        # Croma (nota da un ottavo) — img/croma_32x32.png — icona FISSA
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '' and self.tempoDisplay != -1:
                            if self.tempoDisplay == 2:
                                self.AddSubTitle('BPM: %s' % a.strip())
                            else:
                                self.AddSubTitle(u' = %s' % a.strip())
                            if self.currentLine is not None and self.currentLine.boxes:
                                self.currentLine.boxes[-1].is_tempo_eighth_note = True
                    elif cmd == 'tempo_sp':
                        # Semiminima puntata — img/semiminima_punto_32x32.png — icona FISSA
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '' and self.tempoDisplay != -1:
                            if self.tempoDisplay == 2:
                                self.AddSubTitle('BPM: %s' % a.strip())
                            else:
                                self.AddSubTitle(u' = %s' % a.strip())
                            if self.currentLine is not None and self.currentLine.boxes:
                                self.currentLine.boxes[-1].is_tempo_dotted_quarter = True
                    elif cmd == 'tempo_cp':
                        # Croma puntata — img/croma_punto_32x32.png — icona FISSA
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '' and self.tempoDisplay != -1:
                            if self.tempoDisplay == 2:
                                self.AddSubTitle('BPM: %s' % a.strip())
                            else:
                                self.AddSubTitle(u' = %s' % a.strip())
                            if self.currentLine is not None and self.currentLine.boxes:
                                self.currentLine.boxes[-1].is_tempo_dotted_eighth = True
                    elif cmd == 'tempo_label':
                        # Indicazione agogica testuale (es. Andante, Allegretto, Lento...)
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddSubTitle(a.strip())
                    elif cmd == 'time':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '' and self.timeDisplay:
                            _cur_state = self.GetState()
                            if _cur_state == SongBlock.verse or _cur_state == SongBlock.chorus:
                                # Tempo con ambito di blocco: dentro una strofa o un
                                # ritornello {time:X} vale solo per quel blocco. Non
                                # si chiama AddSubTitle (chiuderebbe il blocco e ne
                                # aprirebbe uno titolo): l'indicazione viene mostrata
                                # di lato al blocco. Il tempo globale
                                # (quello dichiarato fuori dai blocchi) non viene
                                # toccato e resta valido alla chiusura del blocco.
                                if getattr(self.currentBlock, 'time_sig', None) is None:
                                    # Primo {time:} del blocco: indicazione laterale
                                    # (disegnata dal decorator nella colonna
                                    # dell'etichetta), nessun testo in linea.
                                    self.currentBlock.time_sig = a.strip()
                                else:
                                    # Cambio di tempo a meta' blocco: in linea.
                                    self.AddText(_KeySignature.time_inline(a), SongText.comment)
                            elif (self._staff_keysig is not None
                                    and _KeySignature.parse_time(a)):
                                # {keysig:} appena sopra: il tempo va sul rigo
                                box, info = self._staff_keysig
                                self._staff_keysig = None
                                box.path = _KeySignature.data_uri(
                                    info['count'], info['kind'], info['size'],
                                    info['clef'], a)
                            else:
                                self.AddSubTitle(a.strip())
                                if self.currentLine is not None and self.currentLine.boxes:
                                    self.currentLine.boxes[-1].is_time_sig = True
                                    if _KeySignature.parse_time(a):
                                        self._staff_time = (
                                            a.strip(), self.currentBlock,
                                            self.currentLine,
                                            self.currentLine.boxes[-1])
                    elif cmd == 'key':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            # Il primo {key:} del brano e' la tonalita' di
                            # partenza (intestazione). Gli eventuali {key:}
                            # successivi segnalano un cambio di tonalita' e
                            # vengono mostrati nel punto in cui compaiono.
                            self._key_count += 1
                            if self.keyDisplay:
                                _key_label = _(u'Key: %s') % self._ChordText(a.strip())
                                _in_block = (
                                    state in (SongBlock.verse, SongBlock.chorus)
                                    and not getattr(self.currentBlock, 'is_tab', False))
                                if self._key_count > 1 and _in_block:
                                    # Cambio di tonalita' a meta' strofa o
                                    # ritornello: in linea, senza spezzare il
                                    # blocco (come per il cambio di {time:}).
                                    self.AddText(_key_label, SongText.comment)
                                else:
                                    # Fuori dai blocchi (tipicamente subito
                                    # prima della strofa dove si cambia
                                    # tonalita'): riga sopra la strofa.
                                    self.AddSubTitle(_key_label)
                                # Il cambio di tonalita' e' disegnato in un
                                # riquadro (come {comment_box:}) per distinguerlo
                                # dalla tonalita' iniziale in intestazione.
                                if (self._key_count > 1 and self.currentLine is not None
                                        and self.currentLine.boxes):
                                    self.currentLine.boxes[-1].is_box = True
                    elif cmd == 'capo':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddSubTitle(_(u'Capo: %s') % a.strip())
                    elif cmd == 'artist':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddSubTitle(a.strip())
                    elif cmd == 'composer':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddSubTitle(a.strip())
                    elif cmd == 'lyricist':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddSubTitle(_(u'Lyrics: %s') % a.strip())
                    elif cmd == 'arranger':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddSubTitle(_(u'Arrangement: %s') % a.strip())
                    elif cmd == 'album':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddSubTitle(_(u'Album: %s') % a.strip())
                    elif cmd == 'year':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddSubTitle(a.strip())
                    elif cmd == 'copyright':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.AddSubTitle(_(u'© %s') % a.strip())
                    elif cmd == 'verse':
                        self.BeginVerse(self.GetAttribute())
                    elif cmd == 'textsize':
                        try:
                            a = self.GetAttribute()
                            if a is None:
                                size = self.starting_sf.size
                            else:
                                a = a.strip()
                                try:
                                    if a.endswith("%"):
                                        perc = int(a[:-1])
                                        size = self.format.size * perc / 100
                                    else:
                                        size = int(a)
                                except TypeError:
                                    raise BreakException()
                                except ValueError:
                                    raise BreakException()
                            self.format = ParagraphFormat(self.format)
                            self.format.size = size
                            self.sf.size = size
                            self.sf.chorus.size = size
                            self.sf.title.size = size
                            self.sf.subtitle.size = size
                        except BreakException:
                            pass
                    elif cmd == 'textfont':
                        try:
                            face = self.GetAttribute()
                            if face is None:
                                face = self.starting_sf.face
                            else:
                                face = face.strip()
                            self.format = ParagraphFormat(self.format)
                            self.format.face = face
                            self.sf.face = face
                            self.sf.chorus.face = face
                            self.sf.title.face = face
                            self.sf.subtitle.face = face
                        except BreakException:
                            pass
                    elif cmd == 'textcolour':
                        try:
                            color = self.GetAttribute()
                            if color is None:
                                color = self.starting_sf.color
                            else:
                                color = color.strip()
                            self.format = ParagraphFormat(self.format)
                            self.format.color = color
                            self.sf.color = color
                            self.sf.chorus.color = color
                            self.sf.title.color = color
                            self.sf.subtitle.color = color
                        except BreakException:
                            pass
                    elif cmd == 'chordsize':
                        try:
                            a = self.GetAttribute()
                            if a is None:
                                size = self.starting_sf.chord.size
                            else:
                                a = a.strip()
                                try:
                                    if a.endswith("%"):
                                        perc = int(a[:-1])
                                        size = self.format.chord.size * perc / 100
                                    else:
                                        size = int(a)
                                except TypeError:
                                    raise BreakException()
                                except ValueError:
                                    raise BreakException()
                            self.format = ParagraphFormat(self.format)
                            self.format.chord.size = size
                            self.sf.chord.size = size
                            self.sf.chorus.chord.size = size
                        except BreakException:
                            pass
                    elif cmd == 'chordfont':
                        try:
                            face = self.GetAttribute()
                            if face is None:
                                face = self.starting_sf.chord.face
                            else:
                                face = face.strip()
                            self.format = ParagraphFormat(self.format)
                            self.format.chord.face = face
                            self.sf.chord.face = face
                            self.sf.chorus.chord.face = face
                        except BreakException:
                            pass
                    elif cmd == 'chordcolour':
                        try:
                            color = self.GetAttribute()
                            if color is None:
                                color = self.starting_sf.chord.color
                            else:
                                color = color.strip()
                            self.format = ParagraphFormat(self.format)
                            self.format.chord.color = color
                            self.sf.chord.color = color
                            self.sf.chorus.chord.color = color
                        except BreakException:
                            pass
                    elif cmd == 'chordbold':
                        self._chord_bold = self._style_flag(self.GetAttribute())
                    elif cmd == 'chorditalic':
                        self._chord_italic = self._style_flag(self.GetAttribute())
                    elif cmd == 'chordunderline':
                        self._chord_underline = self._style_flag(self.GetAttribute())
                    elif cmd == 'textbold':
                        self._text_bold = self._style_flag(self.GetAttribute())
                    elif cmd == 'textitalic':
                        self._text_italic = self._style_flag(self.GetAttribute())
                    elif cmd == 'textunderline':
                        self._text_underline = self._style_flag(self.GetAttribute())
                    elif cmd == 'chordtopspacing':
                        try:
                            a = self.GetAttribute()
                            if a is None:
                                spacing = self.starting_sf.chordTopSpacing
                            else:
                                a = a.strip()
                                try:
                                    spacing = int(a)
                                except (TypeError, ValueError):
                                    raise BreakException()
                            self.format = ParagraphFormat(self.format)
                            self.format.chordTopSpacing = spacing
                            self.sf.chordTopSpacing = spacing
                            self.sf.chorus.chordTopSpacing = spacing
                            for v in self.sf.verse:
                                v.chordTopSpacing = spacing
                        except BreakException:
                            pass
                    elif cmd == 'linespacing':
                        try:
                            a = self.GetAttribute()
                            rel = False
                            if a is None:
                                spacing = self.starting_sf.lineSpacing
                                rel = getattr(self.starting_sf,
                                              'lineSpacingRel', False)
                            else:
                                a = a.strip()
                                # Formato: "{linespacing: N}" oppure "{linespacing: N rel}".
                                # Con 'rel' i beats_time non aggiungono altezza al passo
                                # di riga: vengono disegnati dentro lo spazio del
                                # linespacing (misurato da accordo a testo, esclusi i beats).
                                toks = a.split()
                                rel = any(t.lower() == 'rel' for t in toks[1:])
                                try:
                                    spacing = int(toks[0]) if toks else int(a)
                                except (TypeError, ValueError):
                                    raise BreakException()
                            # Aggiorna i template sf (verranno ereditati dai blocchi successivi).
                            self.sf.lineSpacing = spacing
                            self.sf.lineSpacingRel = rel
                            self.sf.chorus.lineSpacing = spacing
                            self.sf.chorus.lineSpacingRel = rel
                            for v in self.sf.verse:
                                v.lineSpacing = spacing
                                v.lineSpacingRel = rel
                            # Aggiorna self.format IN-PLACE (non sostituendo l'oggetto):
                            # SongBlock.format punta direttamente a self.format, quindi
                            # sostituire self.format con un nuovo ParagraphFormat lascerebbe
                            # il SongBlock con il riferimento al vecchio oggetto (senza spacing).
                            # Modificando l'oggetto esistente, SongBlock.format si aggiorna
                            # automaticamente poiché punta allo stesso oggetto.
                            self.format.lineSpacing = spacing
                            self.format.lineSpacingRel = rel
                            if self._beats_time_format_snapshot is not None:
                                self._beats_time_format_snapshot.lineSpacing = spacing
                                self._beats_time_format_snapshot.lineSpacingRel = rel
                        except BreakException:
                            pass
                    elif cmd == 'taste':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self._AddKlavierEntry(a)
                    elif cmd == 'define':
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self.song.define_list.append(a.strip())
                    elif cmd == 'fingering':
                        # Diteggiatura del primo accordo con numeri dita.
                        # Formato: {fingering: Am 1=Do 2=Mi 3=La}
                        # La stringa intera (accordo + mappa dita) va in klavier_list:
                        # il KlavierRenderer aggiornato la parsa e disegna i numeri.
                        a = self.GetAttribute()
                        if a is not None and a.strip() != '':
                            self._AddKlavierEntry(a)
                    elif cmd == 'image':
                        a = self.GetAttribute()
                        if a is not None and a.strip():
                            box = self._ParseImageDirective(a.strip())
                            if box is not None:
                                self.EndBlock()
                                # Riga sorgente (0-based) della direttiva: serve al
                                # doppio-click dell'anteprima per selezionarla.
                                box.src_line = self.lineCount
                                box.src_text = l.strip()
                                self.song.AddBox(box)
                    elif cmd in _KeySignature.DIRECTIVES:
                        # Armatura di chiave: {keysig: 3#} / {keysig: 2b}.
                        # E' un'immagine SVG incorporata, come {image: data:...}.
                        a = self.GetAttribute()
                        info, _errors = _KeySignature.parse(a)
                        if info is not None:
                            staff_time = self._TakeStaffTime()
                            box = SongImageBox(
                                _KeySignature.data_uri(
                                    info['count'], info['kind'], info['size'],
                                    info['clef'], staff_time),
                                align=info['align'])
                            box.keysig = True   # disegnabile in vettoriale
                            self.EndBlock()
                            box.src_line = self.lineCount
                            box.src_text = l.strip()
                            box.pageBreakBefore = self._next_page_break
                            box.columnBreakBefore = self._next_column_break
                            self._next_page_break = False
                            self._next_column_break = False
                            self.song.AddBox(box)
                            self._staff_keysig = (
                                None if staff_time else (box, info))
                    elif cmd == 'voicing':
                        # Direttiva custom: {voicing: DO-MI-SOL MI-SOL-DO - ...}
                        # Note (rivolto) da scrivere sopra ciascun accordo della
                        # riga successiva; '-' da solo = nessuna scritta.
                        a = self.GetAttribute()
                        self._pending_voicing = (
                            _Voicing.parse_voicing(a) if a and a.strip() else [])
                    elif cmd == 'beats_time':
                        # Direttiva custom: {beats_time: DO=4 SOL=2 LA-=2 ...}
                        # Associa il numero di battiti a ciascun accordo della riga successiva.
                        a = self.GetAttribute()
                        if a is not None and a.strip():
                            dur = self._ParseBeatsTime(a)
                            self._pending_duration = dur
                            self._duration_chord_idx = 0
                            # Congela il formato corrente: se un {linespacing} compare
                            # nella stessa riga o prima che gli accordi siano consumati,
                            # non altererà il formato già usato per i SongText con duration_beats.
                            self._beats_time_format_snapshot = ParagraphFormat(self.format)

            self.EndLine()
            # Aggiorna lo stato "riga vuota tra due tastiere": una riga vuota
            # conta solo se l'ultima riga significativa era una direttiva
            # tastiera; qualunque altra riga con contenuto interrompe la
            # sequenza (le tastiere separate da testo non vanno a capo).
            if self._klavier_line:
                self._klavier_last = True
            elif l.strip() == '':
                if self._klavier_last:
                    self._klavier_blank = True
            else:
                self._klavier_last = False
                self._klavier_blank = False
            if empty:
                if state in {SongBlock.verse, SongBlock.title}:
                    self.EndBlock()
                elif state == SongBlock.chorus:
                    self.ChorusVSkip()
        self.EndBlock()
        self._next_page_break = False  # ignora {new_page} finale senza blocco successivo
        self._next_column_break = False  # ignora {column_break} finale senza blocco successivo
        # Propaga la notazione rilevata al decorator per KlavierRenderer
        if hasattr(self.sd, 'notation'):
            self.sd.notation = self.notations
        # Propaga la dimensione icone tempo al decorator
        self.sd.tempoIconSize = getattr(self, 'tempoIconSize', None)
        # Propaga il colore icone tempo al decorator (None = colore originale del PNG)
        self.sd.tempoIconColour = getattr(self, 'tempoIconColour', None)
        w, h = self.sd.Draw(self.song, dc)
        self.dc = None
        # Raccoglie le posizioni Y (in pixel schermo) dei page break espliciti
        # (usato solo per debug/anteprima; la stampa usa _split_on_new_page)
        self.page_break_ys = []
        for block in self.song.boxes:
            if getattr(block, 'pageBreakBefore', False):
                by = self.song.marginTop + block.y
                self.page_break_ys.append(by)
        return w, h

    def SetDecorator(self, sd):
        self.sd = sd

    def SetChordsBelow(self, below):
        self.chordsBelow = below

    def _ParseImageDirective(self, arg):
        """Parsa l'argomento di {image: ...} e restituisce una SongImageBox o None.

        Formato atteso (spec ChordPro):
            filename.png [width=N] [height=N] [scale=N] [align=left|center|right] [border[=N]]

        Il filename e' il primo token prima delle opzioni key=value.
        """
        import shlex
        import os

        # Su Windows shlex.split in modalità posix interpreta i backslash
        # come escape, spezzando i percorsi. Usiamo posix=False e poi
        # rimuoviamo manualmente le virgolette esterne se presenti.
        try:
            lex = shlex.shlex(arg, posix=False)
            lex.whitespace_split = True
            lex.whitespace = ' \t'
            raw_parts = list(lex)
        except ValueError:
            raw_parts = arg.split()

        # Rimuovi virgolette esterne da ogni token (shlex posix=False le lascia)
        def _strip_quotes(s):
            if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
                return s[1:-1]
            return s

        parts = [_strip_quotes(p) for p in raw_parts]

        if not parts:
            return None

        path = parts[0]

        # Immagine embedded (data: URI base64): non serve risolvere il percorso.
        # Il campo path viene passato direttamente a SongImageBox, che lo decodifica
        # in un file temporaneo tramite resolve_path() al momento del rendering.
        if not path.startswith('data:'):
            # Risolvi il percorso rispetto alla directory del documento aperto, se disponibile
            if not os.path.isabs(path) and hasattr(self, '_document_dir') and self._document_dir:
                candidate = os.path.join(self._document_dir, path)
                if os.path.isfile(candidate):
                    path = candidate

        width = 0
        height = 0
        scale = 1.0
        align = 'center'
        border = 0

        for p in parts[1:]:
            if '=' in p:
                key, _sep, val = p.partition('=')
                key = key.strip().lower()
                has_percent = '%' in val
                val = val.strip().rstrip('%')
                try:
                    if key == 'width':
                        width = float(val)
                    elif key == 'height':
                        height = float(val)
                    elif key == 'scale':
                        v = float(val)
                        if has_percent:
                            v /= 100.0
                        scale = v
                    elif key == 'align':
                        if val.strip() in ('left', 'center', 'right'):
                            align = val.strip()
                    elif key == 'border':
                        border = float(val) if val else 1.0
                except (ValueError, TypeError):
                    pass
            else:
                p_low = p.lower()
                if p_low == 'center':
                    align = 'center'
                elif p_low == 'left':
                    align = 'left'
                elif p_low == 'right':
                    align = 'right'
                elif p_low == 'border':
                    border = 1.0

        return SongImageBox(path, width, height, scale, align, border)
