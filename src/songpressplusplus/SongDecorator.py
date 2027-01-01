###############################################################
# Name:             SongDecorator.py
# Purpose:     Base (and default) handlers for verse and chorus
# Author:         Luca Allulli (webmaster@roma21.it)
# Created:     2009-02-21
# Modified by:  Denisov21
# Copyright: Luca Allulli (https://www.skeed.it/songpress)
#               Modifications copyright Denisov21
# License:     GNU GPL v2
##############################################################

import math
import wx
from . import KeySignature
from .SongFormat import *
from .SongBoxes import *
from .ChordArrow import arrow_points, render_icon, ARROW_ASPECT
from .ChordSuffix import split_suffix
from . import Accidentals as _Acc
from .KlavierRenderer import draw_klavier_section, start_note_to_semitone
from .GuitarDiagramRenderer import draw_guitar_diagram_section
from .Globals import glb as _glb
from .MusicalSymbolDialog import get_smp_faces as _get_smp_faces
from . import Voicing as _Voicing


def _has_smp(s: str) -> bool:
    """True se la stringa contiene almeno un carattere SMP (codepoint > U+FFFF).
    I simboli musicali Unicode (U+1D100-U+1D1FF) cadono in questo range e
    non vengono resi da GDI classico: servono GDI+ / GraphicsContext.
    """
    return any(ord(c) > 0xFFFF for c in s)


def _is_smp_only(s: str) -> bool:
    """True se la stringa contiene solo simboli SMP (ed eventuali spazi)."""
    t = ''.join(s.split())
    return t != '' and all(ord(c) > 0xFFFF for c in t)


def _smp_runs(s: str):
    """Genera coppie (substring, is_smp) per run consecutivi di caratteri con
    o senza codepoint SMP (> U+FFFF), così da poter disegnare/misurare ogni
    tratto col font corretto: il font del brano per il testo normale, il font
    con copertura SMP (FreeSerif) solo per il simbolo musicale.
    Es.: "\U0001D13D  Per nutrirci di " ->
         [("\U0001D13D", True), ("  Per nutrirci di ", False)]
    """
    if not s:
        return
    cur = [s[0]]
    cur_smp = ord(s[0]) > 0xFFFF
    for ch in s[1:]:
        smp = ord(ch) > 0xFFFF
        if smp == cur_smp:
            cur.append(ch)
        else:
            yield ''.join(cur), cur_smp
            cur = [ch]
            cur_smp = smp
    yield ''.join(cur), cur_smp



# ---------------------------------------------------------------------------
# Supporto immagini vettoriali SVG per {image: ...}
# ---------------------------------------------------------------------------
def _read_svg_text(path):
    """Testo dell'SVG se *path* e' un file SVG (per estensione o contenuto),
    altrimenti None. Riconosce anche i file temporanei creati da una
    {image: data:...} incorporata, che possono non avere estensione .svg."""
    try:
        import os
        if not path or not os.path.isfile(path):
            return None
        with open(path, 'rb') as f:
            raw = f.read()
        if raw[:2] == b'\x1f\x8b':            # .svgz
            import gzip
            raw = gzip.decompress(raw)
        head = raw[:4096].lower()
        if not (path.lower().endswith(('.svg', '.svgz')) or b'<svg' in head):
            return None
        if b'<svg' not in raw[:65536].lower() and b'<svg' not in raw.lower():
            return None
        return raw.decode('utf-8', 'replace')
    except Exception:
        return None


def _svg_natural_size(svg):
    """(larghezza, altezza) in pixel dell'SVG: attributi width/height del tag
    <svg> se assoluti, altrimenti viewBox, altrimenti 300x150."""
    import re
    m = re.search(r'<svg\b[^>]*>', svg, re.IGNORECASE | re.DOTALL)
    tag = m.group(0) if m else ''

    def _len(name):
        mm = re.search(r'\b%s\s*=\s*["\']\s*([-\d.eE]+)\s*([a-z%%]*)\s*["\']'
                       % name, tag, re.IGNORECASE)
        if not mm or mm.group(2) == '%':
            return None
        try:
            v = float(mm.group(1))
        except ValueError:
            return None
        k = {'': 1.0, 'px': 1.0, 'pt': 96.0 / 72, 'pc': 16.0, 'mm': 96.0 / 25.4,
             'cm': 96.0 / 2.54, 'in': 96.0}.get(mm.group(2).lower(), 1.0)
        return v * k if v > 0 else None

    w, h = _len('width'), _len('height')
    vb = re.search(r'viewBox\s*=\s*["\']\s*[-\d.eE]+[\s,]+[-\d.eE]+[\s,]+'
                   r'([-\d.eE]+)[\s,]+([-\d.eE]+)\s*["\']', tag, re.IGNORECASE)
    vw = vh = None
    if vb:
        try:
            vw, vh = float(vb.group(1)), float(vb.group(2))
        except ValueError:
            vw = vh = None
    if vw and vh and vw > 0 and vh > 0:
        if w and not h:
            h = w * vh / vw
        elif h and not w:
            w = h * vw / vh
        elif not w and not h:
            w, h = vw, vh
    return (w or 300.0), (h or 150.0)


_SVG_LAST_ERROR = ['']


def _svg_to_wximage(svg, w, h):
    """Rasterizza il testo SVG alla dimensione w x h e restituisce un wx.Image
    (con alpha) oppure None. In caso di errore, il motivo e' in
    _SVG_LAST_ERROR[0]."""
    w, h = max(1, int(w)), max(1, int(h))
    errs = []
    data = svg.encode('utf-8')
    # 1) wx.BitmapBundle.FromSVG (bytes, poi str)
    for payload in (data, svg):
        try:
            bb = wx.BitmapBundle.FromSVG(payload, wx.Size(w, h))
            if bb.IsOk():
                bmp = bb.GetBitmap(wx.Size(w, h))
                if bmp.IsOk():
                    return bmp.ConvertToImage()
                errs.append('GetBitmap non valido')
            else:
                errs.append('FromSVG: SVG not recognized')
        except Exception as e:
            errs.append('FromSVG: %s' % e)
    # 2) fallback: wx.svg (nanosvg)
    try:
        import wx.svg as _wxsvg   # 'as': non rende 'wx' una variabile locale
        s = _wxsvg.SVGimage.CreateFromBuffer(svg)
        if s.width > 0:
            bmp = s.ConvertToBitmap(scale=w / s.width)
            if bmp.IsOk():
                img = bmp.ConvertToImage()
                if img.GetWidth() != w or img.GetHeight() != h:
                    img = img.Scale(w, h, wx.IMAGE_QUALITY_HIGH)
                return img
            errs.append('wx.svg: bitmap non valida')
        else:
            errs.append('wx.svg: dimensioni SVG nulle')
    except Exception as e:
        errs.append('wx.svg: %s' % e)
    _SVG_LAST_ERROR[0] = '; '.join(errs)
    return None


def _looks_like_svg_ref(path):
    """True se il riferimento {image: ...} punta (per nome) a un SVG."""
    p = (path or '').lower()
    return p.startswith('data:image/svg') or p.endswith(('.svg', '.svgz'))


class SongDecorator(object):
    _IMG_SVG_CACHE = {}   # (hash svg, w, h, sfondo) -> wx.Bitmap
    def __init__(self):
        object.__init__(self)
        self.dc = None
        # Current y
        self.y = 0
        self.firstBlockOffsetY = 0
        self.lastBlockOffsetY = 0
        # SongBox
        self.s = None
        # Scale factor to compensate SetUserScale on DC (pen widths are scaled too)
        self.pen_scale = 1.0
        # Configurable line widths (logical pixels, compensated for DC scale)
        self.titleLineWidth = 2
        self.verseBoxWidth = 1
        # Whether to draw label rectangles (False when labelVerses is off)
        self.drawLabels = False
        # Whether to draw piano keyboard diagrams at end of song
        self.showKlavier = False
        # Whether to draw guitar chord diagrams at end of song
        self.showGuitarDiagrams = False
        # Notation object for chord parsing in KlavierRenderer
        self.notation = None
        # When True, suppress preview-only decorations (page/column break markers)
        self.exportMode = False
        # Granular control: show/hide page break and column break lines independently
        self.showPageBreakLines = True
        self.showColumnBreakLines = True
        # Colour for highlighted keys in klavier diagrams (wx.Colour or None = default red)
        self.klavierHighlightColor = None
        # Colour for finger number labels on klavier keys (wx.Colour or None = auto contrast)
        self.fingerNumColor = None
        # Nota del primo tasto (a sinistra) dei diagrammi klavier.
        # Accetta un intero semitono (0=DO) oppure un nome di nota ("SI", "B"...).
        # Solo i tasti bianchi (DO RE MI FA SOL LA SI) sono validi; qualsiasi
        # altro valore ripiega su DO. Nota: solo DO e FA mostrano tutti e 5 i
        # tasti neri; le altre note ne mostrano 4 (la finestra di 7 bianchi
        # taglia un tasto nero).
        self.klavierStartNote = 0
        # Whether to show beat count above chords ({beats_time} directive)
        self.showDurationBeats = True
        # Frecce di direzione ^ (su) / v (giù): visibilità, riletta a ogni render
        self.chord_arrow_show = {'up': True, 'down': True}
        # Suffisso degli accordi (7, maj7, sus4...): 'full' = grandezza intera,
        # 'super' = piccolo in apice. Riletto a ogni render
        self.chord_suffix_style = 'full'
        # Corpo dell'apice in % dell'accordo (Opzioni). Riletto a ogni render
        self.chord_sup_pct = 80
        # Suffisso in apice in grassetto, leggibile anche a corpo piccolo.
        # PdfExporter lo toglie se il font non ha il file del grassetto.
        self.chord_sup_bold = True
        # {time: N/M}: True = numeri sovrapposti senza lineetta (come sul rigo),
        # False = frazione con la lineetta. Riletta a ogni render
        self.time_hide_line = True
        # Modalità visualizzazione battiti: 'number' | 'dots' | 'both'
        self.durationBeatsMode = 'number'
        # Note/rivolto sopra gli accordi ({voicing: DO-MI-SOL ...}): visibilita',
        # colore (hex), dimensione (% del font accordo) e grassetto
        self.showVoicing = True
        self.voicingColourHex = '#C85A00'
        self.voicingSizePct = 70
        self.voicingBold = False
        # Parola da evidenziare nel preview (stringa cerca/trova, '' = nessuna)
        self.find_word   = ''
        self.find_flags  = 0   # stessi flag usati da wx.stc FindText
        self.find_colour = wx.Colour(255, 220, 0)  # colore evidenziazione (modificabile)
        
    # Distanza (px logici) del bordo dei riquadri dal testo
    _BOX_PAD = 2

    def SetMarginText(self, text):
        # Modify text margins
        pass
        
    def SetMarginChord(self, chord):
        # Modify chord margins
        pass
        
    def SetMarginLine(self, line):
        # Modify line margins
        pass

    def SetMarginBlock(self, block):
        # Modify line margins
        pass

    def SetMarginSong(self, song):
        # Modify line margins
        pass
        
    # ── Battiti sopra l'accordo ({beats_time: ...}) ────────────────────────────
    # Routine unica condivisa da:
    #   - LayoutComposeLine / PostDrawLine  (righe normali, blocchi verse:
    #     include {start_chord} e {start_bridge}, che sono blocchi verse)
    #   - LayoutComposeGrid / _DrawGridBox  (celle dei blocchi {start_of_grid})

    def _BeatsApexFont(self, base_font):
        """Font dell'apice (numero battiti) derivato dal font dell'accordo."""
        size_pct  = getattr(self, 'durationBeatsSizePct', 60)
        is_bold   = getattr(self, 'durationBeatsBold', False)
        apex_size = max(5, int(base_font.GetPointSize() * size_pct / 100))
        return wx.Font(
            apex_size,
            base_font.GetFamily(),
            base_font.GetStyle(),
            wx.FONTWEIGHT_BOLD if is_bold else wx.FONTWEIGHT_NORMAL,
            False,
            base_font.GetFaceName(),
        )

    def _BeatsApexHeight(self, base_font):
        """Altezza (px) da riservare sopra l'accordo per numero/puntini.

        Ritorna 0 se la visualizzazione dei battiti è disattivata.
        NOTA: altera il font del DC — il chiamante deve ripristinarlo.
        """
        if not getattr(self, 'showDurationBeats', True):
            return 0
        mode      = getattr(self, 'durationBeatsMode', 'number')
        apex_font = self._BeatsApexFont(base_font)
        apex_size = apex_font.GetPointSize()
        self.dc.SetFont(apex_font)
        if mode in ('number', 'both'):
            _lw, lh = self.dc.GetTextExtent('0')
            dot_extra = 0
            if mode == 'both':
                dot_r     = max(1, int(apex_size * 0.30))
                dot_extra = dot_r * 2 + 2
            return lh + dot_extra + 1
        elif mode == 'dots':
            dot_r = max(1, int(apex_size * 0.30))
            return dot_r * 2 + 2
        return 0

    # ── Suffisso degli accordi in apice (DO7 -> DO + 7 piccolo in alto) ─────────
    # Solo resa grafica: il testo dell'accordo non cambia. Misura e disegno
    # passano da _ChordRuns, cosi' la larghezza riservata e' quella disegnata.
    CHORD_SUP_RAISE = 0.30   # sollevamento, in frazione dell'altezza sopra la linea di base

    def _ChordRuns(self, text, font):
        """[(pezzo, font, larghezza, dy), ...] da disegnare di seguito per
        `text`; dy = distanza dall'alto del box. None se l'accordo va scritto
        come testo normale. Lascia sul DC il font `font`."""
        if _has_smp(text):
            return None
        if getattr(self, 'chord_suffix_style', 'full') == 'super':
            runs = split_suffix(text)
        else:
            runs = [(text, False)]
        symbols = _Acc.has_symbols(text)   # bemolli e diesis hanno un font loro
        if not symbols and not any(sup for _s, sup in runs):
            return None
        small = wx.Font(font)
        if self.chord_sup_bold and small.GetNumericWeight() < 600:
            small.SetWeight(wx.FONTWEIGHT_BOLD)
        small.SetPointSize(max(5, int(round(font.GetPointSize() * self.chord_sup_pct / 100.0))))
        small.SetUnderlined(False)
        self.dc.SetFont(small)
        _w, h, desc, _l = self.dc.GetFullTextExtent('Mg')
        small_asc = h - desc
        self.dc.SetFont(font)
        _w, h, desc, _l = self.dc.GetFullTextExtent('Mg')
        asc = h - desc
        # Mai sopra il bordo del box: li' ci sono battiti e note ({voicing:})
        dy = max(0, int(round(asc * (1 - self.CHORD_SUP_RAISE) - small_asc)))
        out = []
        for s, sup in runs:
            f = small if sup else font
            sf = _Acc.symbol_font(f) if _Acc.has_symbols(s) else None
            for part, is_sym in (_Acc.split_symbols(s) if sf else [(s, False)]):
                pf, pdy = f, (dy if sup else 0)
                if is_sym:   # stessa linea di base delle lettere vicine
                    pf = sf
                    pdy += _Acc.symbol_dy(self.dc, part, f, sf)
                self.dc.SetFont(pf)
                out.append((part, pf, self.dc.GetTextExtent(part)[0], pdy))
        self.dc.SetFont(font)
        return out

    def _ChordTextWidth(self, text, font, n=None):
        """Larghezza dei primi `n` caratteri di `text` (tutti se None) come
        disegnati da _DrawChordText. Lascia sul DC il font `font`."""
        self.dc.SetFont(font)
        runs = self._ChordRuns(text, font)
        if n is None:
            n = len(text)
        if runs is None:
            return self.dc.GetTextExtent(text[:n])[0] if n else 0
        width = 0
        for s, f, w, _dy in runs:
            if n >= len(s):
                width += w
            elif n > 0:
                self.dc.SetFont(f)
                width += self.dc.GetTextExtent(s[:n])[0]
            n -= len(s)
        self.dc.SetFont(font)
        return width

    def _DrawChordText(self, text, x, y, font):
        """Disegna un accordo (o una cella con piu' accordi) con angolo in alto
        a sinistra in (x, y). Lascia sul DC il font `font`."""
        self.dc.SetFont(font)
        runs = self._ChordRuns(text, font)
        if runs is None:
            self.dc.DrawText(text, x, y)
            return
        for s, f, w, dy in runs:
            self.dc.SetFont(f)
            self.dc.DrawText(s, x, y + dy)
            x += w
        self.dc.SetFont(font)

    # ── Note sopra l'accordo ({voicing: ...}) ──────────────────────────────────
    # La fascia delle note sta SUBITO sopra il nome dell'accordo; il numero dei
    # battiti, se c'e', sale sopra le note. Larghezza e altezza sono riservate
    # da LayoutComposeLine, il disegno e' in PostDrawLine.

    def _VoicingFont(self, base_font, notes=None):
        """Font delle note derivato dal font dell'accordo (non corsivo)."""
        # dimensione: quella scritta nella direttiva ({voicing: size=...}) oppure
        # la predefinita
        size_pct = _Voicing.size_pct(notes, getattr(self, 'voicingSizePct', 70))
        size = max(5, int(base_font.GetPointSize() * size_pct / 100))
        bold = getattr(self, 'voicingBold', False)
        return wx.Font(
            size,
            base_font.GetFamily(),
            wx.FONTSTYLE_NORMAL,
            wx.FONTWEIGHT_BOLD if bold else wx.FONTWEIGHT_NORMAL,
            False,
            base_font.GetFaceName(),
        )

    def _VoicingHeight(self, base_font, notes=None):
        """Altezza (px) da riservare sopra l'accordo per le note.
        NOTA: altera il font del DC — il chiamante deve ripristinarlo."""
        if not getattr(self, 'showVoicing', True):
            return 0
        self.dc.SetFont(self._VoicingFont(base_font, notes))
        return self.dc.GetTextExtent('Ag')[1] + 1

    def _VoicingWidth(self, notes, base_font):
        """Larghezza (px) della scritta delle note. Altera il font del DC."""
        self.dc.SetFont(self._VoicingFont(base_font, notes))
        return _Acc.text_extent(self.dc, _Voicing.voicing_text(notes))[0]

    def _DrawVoicing(self, notes, chord_left, chord_w, chord_top, base_font):
        """Disegna le note sopra un accordo; ritorna l'altezza occupata.
        NOTA: altera font, colore e modo sfondo del DC — il chiamante ripristina."""
        # Colore: quello scritto nella direttiva ({voicing: colour=...}) oppure
        # il predefinito
        colour = None
        for _c in (getattr(notes, 'colour', None),
                   getattr(self, 'voicingColourHex', '#C85A00')):
            try:
                colour = wx.Colour(_c)
                if colour.IsOk():
                    break
            except Exception:
                pass
            colour = None
        if colour is None:
            colour = wx.Colour(200, 90, 0)
        self.dc.SetFont(self._VoicingFont(base_font, notes))
        self.dc.SetTextForeground(colour)
        self.dc.SetBackgroundMode(wx.TRANSPARENT)
        text = _Voicing.voicing_text(notes)
        w = _Acc.text_extent(self.dc, text)[0]
        lh = self.dc.GetTextExtent('Ag')[1]
        align = getattr(self, 'voicingAlign', 'left')
        x = int(chord_left)
        if align == 'center':
            x += (int(chord_w) - w) // 2
        elif align == 'right':
            x += int(chord_w) - w
        _Acc.draw_text(self.dc, text, x, int(chord_top) - lh - 1)
        return lh + 1

    def _ArrowShown(self, arrow):
        """True se la freccia 'up'/'down' va mostrata (menu Visualizza).
        '' (nessuna freccia) ritorna sempre False."""
        if not arrow:
            return False
        return bool((getattr(self, 'chord_arrow_show', None) or {}).get(arrow, True))

    def _ArrowOnBeats(self, t):
        """True se la freccia di direzione di questo accordo va disegnata accanto
        al NUMERO dei battiti invece che accanto al nome dell'accordo.

        Vale solo con l'opzione 'Freccia: accanto al numero dei battiti' e se il
        numero e' davvero visibile (battiti presenti, visualizzazione attiva,
        modalita' numero/entrambi). In tutti gli altri casi (accordo senza
        battiti, modalita' solo puntini, battiti nascosti) la freccia resta
        accanto all'accordo, cosi' l'informazione di direzione non va persa.
        Usata sia dal layout sia dal disegno: deve dare lo stesso risultato.
        """
        return bool(
            getattr(self, 'chord_arrow_pos', 'chord') == 'beats'
            and self._ArrowShown(getattr(t, 'arrow', ''))
            and getattr(t, 'duration_beats', 0) >= 1
            and getattr(self, 'showDurationBeats', True)
            and getattr(self, 'durationBeatsMode', 'number') in ('number', 'both')
        )

    def _DrawArrowGlyph(self, arrow, col, x0, top, aw, ah):
        """Disegna la freccia (bitmap anti-aliased, oppure sagoma vettoriale per
        stampa/PDF o se la bitmap non e' disponibile). Unico punto di disegno,
        condiviso da freccia-accanto-all'accordo e freccia-accanto-ai-battiti."""
        # Stampa / PDF / anteprima di stampa (flag smp_via_bitmap): il PrinterDC non
        # gestisce la trasparenza delle bitmap (usciva un quadrato pieno), quindi
        # si disegna la sagoma vettoriale direttamente, senza bitmap.
        if getattr(self, 'smp_via_bitmap', False) or not self._draw_chord_arrow_bitmap(arrow, col, x0, top, aw, ah):
            pts = arrow_points(arrow, x0, top, aw, ah)
            self.dc.SetPen(wx.Pen(col, 1))
            self.dc.SetBrush(wx.Brush(col, wx.BRUSHSTYLE_SOLID))
            self.dc.DrawPolygon([wx.Point(int(round(x)), int(round(y))) for x, y in pts])
            self.dc.SetBrush(wx.TRANSPARENT_BRUSH)
            self.dc.SetPen(wx.TRANSPARENT_PEN)

    def _DrawBeatsApex(self, beats, chord_left, chord_w, chord_top, base_font, arrow=''):
        """Disegna numero e/o puntini dei battiti sopra un accordo.

        chord_left/chord_w/chord_top sono in coordinate assolute del DC.
        arrow: 'up'/'down' (come restituito da split_arrow) per disegnare la
        freccia di direzione accanto al numero; '' = nessuna freccia.
        NOTA: altera font, colore, pen e brush del DC — il chiamante ripristina.
        """
        if beats is None or beats < 1:
            return
        if not getattr(self, 'showDurationBeats', True):
            return

        mode       = getattr(self, 'durationBeatsMode', 'number')
        colour_hex = getattr(self, 'durationBeatsColourHex', '#6464C8')
        try:
            colour = wx.Colour(colour_hex)
        except Exception:
            colour = wx.Colour(100, 100, 200)

        apex_font = self._BeatsApexFont(base_font)
        apex_size = apex_font.GetPointSize()
        chord_right = int(chord_left + chord_w)
        self.dc.SetFont(apex_font)
        self.dc.SetTextForeground(colour)
        self.dc.SetBackgroundMode(wx.TRANSPARENT)

        # ── Modalità NUMERO ──────────────────────────────────────
        if mode in ('number', 'both'):
            label = str(beats)
            lw, lh = self.dc.GetTextExtent(label)
            align = getattr(self, 'durationBeatsAlign', 'right')
            # Freccia accanto al numero: numero + freccia formano un unico gruppo
            # (numero a sinistra, freccia a destra) che si allinea come prima il
            # solo numero. Altezza della freccia ricavata da quella del numero.
            arrow_w = arrow_h = gap = 0
            if arrow:
                arrow_pct = getattr(self, 'chord_arrow_pct', 90)
                ref_h  = max(6, min(lh, int(lh * arrow_pct / 100)))
                arrow_w = max(6, int(ref_h * 0.8))
                arrow_h = max(4, int(arrow_w / ARROW_ASPECT))
                gap = max(2, int(apex_size * 0.2))
            gw = lw + (gap + arrow_w if arrow else 0)
            if align == 'left':
                ax = int(chord_left)
            elif align == 'center':
                ax = int(chord_left) + (int(chord_w) - gw) // 2
            else:
                ax = chord_right - gw
            ay = int(chord_top) - lh - 1
            self.dc.DrawText(label, ax, ay)
            if arrow:
                col = (getattr(self, 'chord_arrow_colours', None) or {}).get(arrow) or colour
                self._DrawArrowGlyph(arrow, col, ax + lw + gap,
                                     ay + (lh - arrow_h) // 2, arrow_w, arrow_h)
                # La freccia ha cambiato pen/brush: il testo dei puntini
                # (modalita' 'both') ripristina da se' il proprio stato.
                self.dc.SetFont(apex_font)
                self.dc.SetTextForeground(colour)

        # ── Modalità PUNTINI ─────────────────────────────────────
        if mode in ('dots', 'both'):
            dot_r = max(1, int(apex_size * 0.30))
            self.dc.SetFont(apex_font)
            _mw, mh = self.dc.GetTextExtent('0')
            if mode == 'both':
                # Sopra il numero: numero a (chord_top - mh - 1), puntini più in alto
                dot_y = int(chord_top) - mh - 1 - dot_r - 2
            else:
                dot_y = int(chord_top) - dot_r - 2
            beats_n = int(beats)
            box_w = max(int(chord_w), dot_r * 3 * beats_n)
            # Penna e pennello dello stesso colore (niente penna trasparente:
            # su alcuni DC il riempimento con penna nulla non viene disegnato)
            # e DrawEllipse con rettangolo esplicito.
            self.dc.SetPen(wx.Pen(colour, 1, wx.PENSTYLE_SOLID))
            self.dc.SetBrush(wx.Brush(colour, wx.BRUSHSTYLE_SOLID))
            for i in range(beats_n):
                frac  = (i + 0.5) / beats_n
                dot_x = int(chord_left) + int(box_w * frac)
                self.dc.DrawEllipse(dot_x - dot_r, dot_y - dot_r,
                                    dot_r * 2 + 1, dot_r * 2 + 1)
            self.dc.SetBrush(wx.TRANSPARENT_BRUSH)
            self.dc.SetPen(wx.TRANSPARENT_PEN)

    def _DrawCellBeats(self, cell, beats, cell_text_left, cell_text_top, chord_font):
        """Disegna i battiti sopra OGNI accordo contenuto in una cella di griglia.

        cell            -- testo della cella (può contenere più accordi: 'DO SOL')
        beats           -- lista di battiti allineata a cell.split() (int o None)
        cell_text_left  -- x del primo carattere del testo della cella (assoluto)
        cell_text_top   -- y del bordo superiore del testo della cella (assoluto)
        """
        if not cell or not beats:
            return
        tokens = cell.split()
        for k, tok in enumerate(tokens):
            b = beats[k] if k < len(beats) else None
            if not b:
                continue
            # Offset x del token: larghezza del prefisso (token precedenti + spazi)
            prefix = u' '.join(tokens[:k])
            if prefix:
                prefix += u' '
            pw = self._ChordTextWidth(prefix, chord_font)
            tw = self._ChordTextWidth(tok, chord_font)
            self._DrawBeatsApex(b, cell_text_left + pw, tw, cell_text_top, chord_font)

    def LayoutComposeLine(self, line):
        # Pass 1: determine size of text
        chordMaxH = 0
        chordMaxTH = 0
        textMaxH = 0
        textMaxTH = 0
        chordsOnly = True
        hasChords = False
        iconBoxes = []   # (box, altezza del disegno dell'icona, linea di base)
        smpBoxes = []    # (box, salita sopra e discesa sotto la linea del testo)
        for t in line.boxes:
            self.dc.SetFont(t.font)
            text = t.text
            # Box che contiene caratteri SMP: misura ogni run col suo font
            # (testo normale col font del brano, simbolo con FreeSerif) e somma
            # le larghezze. Così la larghezza riservata combacia con ciò che
            # _DrawMixed disegnerà e il token successivo non si sovrappone.
            if _has_smp(text):
                t.w, t.h = self._MeasureMixed(text)
                if t.type != SongText.chord:
                    # Simbolo appoggiato sulla linea del testo
                    smpBoxes.append((t,) + self._SmpRiseDrop(text))
            else:
                t.w, t.h = _Acc.text_extent(self.dc, text)
                if t.type == SongText.chord:
                    t.w = self._ChordTextWidth(text, t.font)
            if getattr(t, 'is_time_sig', False):
                # Frazione musicale: dimensioni calcolate da _TimeSigMetrics
                # (cifre dritte e in grassetto, barra piu' larga delle cifre).
                m = self._TimeSigMetrics(text, t.font)
                t._ts_m = m
                if m:
                    t.w, t.h = m['w'], m['h']
            # Direttive di tempo con icona ({tempo_sp:}, {tempo_c:}, ...): DrawText
            # disegna l'icona e poi il testo, quindi la larghezza riservata deve
            # comprendere anche l'icona (+2px di distanza) e un piccolo respiro a
            # destra; altrimenti l'elemento successivo la sovrascrive.
            iw, ih = self._TempoIconSize(t)
            if iw:
                # DrawText appoggia la base dell'icona sulla linea di base del
                # testo: si annota la distanza di questa dall'alto del box
                descent = self.dc.GetFullTextExtent(t.text)[2]
                iconBoxes.append((t, ih, t.h - descent))
                t.w += iw + 2 + self.dc.GetTextExtent(" ")[0]
            if t.type == SongText.chord:
                hasChords = True
                self.SetMarginChord(t)
                chordMaxH = max(chordMaxH, t.h)
                chordMaxTH = max(chordMaxTH, t.GetTotalHeight())
                if self._ArrowShown(getattr(t, 'arrow', '')) and not self._ArrowOnBeats(t):
                    ah = max(8, int(t.h * getattr(self, 'chord_arrow_pct', 90) / 100))
                    t.arrow_w = max(6, int(ah * 0.8))
                    t.arrow_h = max(4, int(t.arrow_w / ARROW_ASPECT))
                    t.arrow_off = t.w + 3
                    t.w += 3 + t.arrow_w
                # Note ({voicing:}) piu' larghe del nome: l'accordo si allarga per
                # non far toccare le note dell'accordo successivo
                if getattr(self, 'showVoicing', True) and getattr(t, 'voicing', None):
                    _vw = self._VoicingWidth(t.voicing, t.font)
                    self.dc.SetFont(t.font)
                    # mezzo spazio di respiro dopo le note (si somma a quello sotto)
                    _vw += self.dc.GetTextExtent(" ")[0] / 2
                    if _vw > t.w:
                        t.w = _vw
                t.w += self.dc.GetTextExtent(" ")[0] / 2
            else:
                if text.strip() != '':
                    chordsOnly = False
                self.SetMarginText(t)
                if not _is_smp_only(text):
                    textMaxH = max(textMaxH, t.h)
                    textMaxTH = max(textMaxTH, t.GetTotalHeight())

        # ── Simboli musicali ({textsize:15}𝄽{textsize}) ───────────────────────
        # Il simbolo poggia sulla linea del testo e sale verso l'alto. Il suo box
        # prende altezza e linea di base del testo della riga, percio' la
        # distanza dagli accordi non cambia; la riga si alza soltanto se il
        # disegno del simbolo e' davvero piu' alto del testo.
        smpDrop = 0
        if smpBoxes:
            smpOnly = [t for t, _r, _d in smpBoxes if _is_smp_only(t.text)]
            ref = [b.font for b in line.boxes if b.type != SongText.chord
                   and b not in smpOnly and b.text.strip() != '']
            lineH = lineDesc = 0
            for f in (ref or [line.parent.format.wxFont]):
                self.dc.SetFont(f)
                _w, _h, _d, _l = self.dc.GetFullTextExtent('Mg')
                if _h > lineH:
                    lineH, lineDesc = _h, _d
            free = 0
            if hasChords and not self.s.chordsBelow:
                # Spazio libero tra la linea di base degli accordi e la cima del
                # testo (negativo se chordSpacing li sovrappone), meno 1 px
                chordDesc = 0
                for t in line.boxes:
                    if t.type == SongText.chord:
                        self.dc.SetFont(t.font)
                        chordDesc = max(chordDesc, self.dc.GetFullTextExtent('Mg')[2])
                free = int(math.floor(chordDesc + chordMaxH
                           * (line.parent.format.chordSpacing - 1))) - 1
            textMaxH = max(textMaxH, lineH)
            textOnlyH = textMaxH
            for t, rise, drop in smpBoxes:
                if t in smpOnly:
                    t.h = lineH
                    t.smp_base = lineH - lineDesc
                    desc = lineDesc
                else:
                    self.dc.SetFont(t.font)
                    desc = self.dc.GetFullTextExtent('Mg')[2]
                    t.smp_base = t.h - desc
                # Se il disegno ci sta, la riga e' identica a una senza simbolo
                used = max(textOnlyH, int(math.ceil(rise)) + desc - free)
                textMaxTH = max(textMaxTH, t.marginTop + t.marginBottom
                                + max(t.h, used))
                # Sotto la linea: spazio in piu' solo oltre la discendente
                smpDrop = max(smpDrop, int(math.ceil(drop - desc)))

        # ── Frazione di tempo: barra all'altezza del centro del testo vicino ──
        # La frazione e' allineata in basso come ogni testo, quindi la barra
        # risulterebbe troppo in alto. La abbassiamo (ts_drop) in modo che la
        # barra cada a meta' altezza del testo; la riga viene allungata di
        # altrettanto sotto, cosi' non tocca la riga seguente.
        refH = max([b.h for b in line.boxes
                    if b.type != SongText.chord
                    and not getattr(b, 'is_time_sig', False)
                    and b.text.strip() != ''] or [0])
        tsDrop = 0
        for t in line.boxes:
            t.ts_drop = 0
            m = getattr(t, '_ts_m', None)
            if getattr(t, 'is_time_sig', False) and m and refH:
                bar_c = m['nh'] + m['gap'] + m['bar_th'] / 2.0
                t.ts_drop = max(0, int(round((m['h'] - bar_c) - refH / 2.0)))
                tsDrop = max(tsDrop, t.ts_drop)
        # ── Spazio extra per i numeri/puntini beats sopra gli accordi ──────────
        # PostDrawLine disegna i battiti a (chord_top - apex_h - 1), cioè sopra
        # l'area già allocata per gli accordi. Se showDurationBeats è attivo e la
        # riga contiene almeno un accordo con duration_beats > 0, aggiungiamo
        # quell'altezza al chord_top effettivo così il layout riserva lo spazio
        # corretto e la linea di interruzione di pagina viene posizionata bene.
        # Le note ({voicing:}) stanno tra l'accordo e i battiti: l'altezza di un
        # accordo e' la somma delle due fasce, la riga prende il massimo.
        beatsExtraH = 0
        if hasChords and (getattr(self, 'showDurationBeats', True)
                          or getattr(self, 'showVoicing', True)):
            for t in line.boxes:
                if t.type != SongText.chord:
                    continue
                _eh = 0
                if (getattr(self, 'showDurationBeats', True)
                        and getattr(t, 'duration_beats', 0) >= 1):
                    _eh += self._BeatsApexHeight(t.font)
                if getattr(self, 'showVoicing', True) and getattr(t, 'voicing', None):
                    _eh += self._VoicingHeight(t.font, t.voicing)
                beatsExtraH = max(beatsExtraH, _eh)
            # Ripristina font per il Pass 2
            if line.boxes:
                self.dc.SetFont(line.boxes[0].font)

        # ── Modalità linespacing "rel" ({linespacing: N rel}) ─────────────────
        # Quando attiva, i beats_time NON contribuiscono all'altezza né al passo
        # di riga: PostDrawLine li disegna comunque appena sopra l'accordo, ma
        # finiscono dentro lo spazio del linespacing invece di aggiungersi. In
        # pratica gli N px sono misurati dalla riga accordi alla riga di testo,
        # escludendo la banda dei beats.
        if beatsExtraH and getattr(line.parent.format, 'lineSpacingRel', False):
            beatsExtraH = 0
        # ────────────────────────────────────────────────────────────────────────

        chordsBelow = self.s.chordsBelow

        if chordsOnly and hasChords:
            textMaxH = 0
            textMaxTH = 0
            line.textBaseline = chordMaxTH + beatsExtraH
            line.chordBaseline = chordMaxTH + beatsExtraH
        elif chordsOnly:  # Block without text or chords
            w, h = self.dc.GetTextExtent(' ')
            textMaxH = h
            textMaxTH = h
            line.textBaseline = h
            line.chordBaseline = chordMaxTH
        else:
            chord_top = line.parent.format.chordTopSpacing + beatsExtraH
            if chordsBelow:
                # Testo sopra, accordi sotto
                line.textBaseline = textMaxTH
                line.chordBaseline = (
                    textMaxTH
                    + textMaxH * (line.parent.format.textSpacing - 1)
                    + chord_top
                    + chordMaxTH
                )
            else:
                # Accordi sopra (comportamento originale)
                line.textBaseline = chord_top + chordMaxTH + chordMaxH * (line.parent.format.chordSpacing - 1) + textMaxTH
                line.chordBaseline = chordMaxTH + chord_top

        if chordsBelow and not (chordsOnly and hasChords) and not chordsOnly:
            line.h = (
                line.textBaseline
                + textMaxH * (line.parent.format.textSpacing - 1)
                + chord_top
                + chordMaxH * (line.parent.format.chordSpacing - 1)
                + chordMaxH
                + line.parent.format.lineSpacing
            )
        else:
            line.h = line.textBaseline + textMaxH * (line.parent.format.textSpacing - 1) + line.parent.format.lineSpacing

        # Spazio sotto la riga per la frazione di tempo abbassata.
        line.h += max(tsDrop, smpDrop)

        # Le icone di tempo poggiano sulla linea di base e salgono verso l'alto:
        # se sporgono sopra la riga, la si abbassa di quanto serve, altrimenti
        # coprirebbero la riga precedente.
        iconRise = 0
        for t, ih, base in iconBoxes:
            icon_top = (line.textBaseline - t.GetTotalHeight() + t.marginTop
                        + base - ih)
            iconRise = max(iconRise, int(math.ceil(-icon_top)))
        if iconRise:
            line.textBaseline += iconRise
            line.chordBaseline += iconRise
            line.h += iconRise

        # ── Riquadri ({comment_box:}, cambio di tonalita') ────────────────────
        # Il bordo e' disegnato _BOX_PAD px fuori dal testo (PostDrawText): si
        # riserva quello spazio sopra e sotto la riga, cosi' due riquadri su
        # righe consecutive non si toccano/sovrappongono.
        boxPad = self._BOX_PAD if any(getattr(t, 'is_box', False)
                                      for t in line.boxes) else 0
        line.h += 2 * boxPad

        # Pass 2: set layout
        x = 0
        chordX = 0
        for t in line.boxes:
            self.dc.SetFont(t.font)
            if t.type == SongText.chord:
                t.x = max(x, chordX)
                x = t.x
                chordX = x + t.GetTotalWidth()
                t.y = line.chordBaseline - t.GetTotalHeight() + boxPad
            else:
                t.x = x
                x_chord = max(x, chordX)
                x = t.x + t.GetTotalWidth()
                t.y = line.textBaseline - t.GetTotalHeight() + boxPad
                if t.text.strip() == '':
                    chordX = x_chord + t.GetTotalWidth()
            line.RelocateBox(t)
        self.SetMarginLine(line)
        
    def LayoutComposeBlock(self, block):
        # ── Tempo laterale in un blocco SENZA etichetta ({time:} in un bridge,
        # una strofa non numerata, ...): non c'e' la colonna dell'etichetta in
        # cui disegnare la frazione, che finirebbe sopra il testo. Si riserva
        # una colonna a sinistra spostando le righe, e il blocco viene alzato
        # quanto la frazione (piu' alta di una riga). Con un'etichetta visibile
        # (testo o numero) non cambia nulla: la frazione sta sotto l'etichetta.
        ts_shift = 0
        ts_min_h = 0
        ts = getattr(block, 'time_sig', None)
        if ts and self.dc is not None:
            no_label = (block.label == '' or
                        (block.label is None and not self.drawLabels))
            if no_label:
                ts_shift, ts_min_h = self._TimeSigSize(ts, block.format.wxFont)
                ts_min_h -= 3   # _DrawBlockTimeSig parte 3px sopra il blocco
        y = 0
        for l in block.boxes:
            l.y = y
            if ts_shift:
                l.x = ts_shift
            y += l.GetTotalHeight()
            block.RelocateBox(l)
        self.SetMarginBlock(block)
        if ts_min_h > block.h:
            block.h = ts_min_h
        # ── Blocco grid in modalità table: ridimensiona all'altezza reale ──
        if getattr(block, 'is_grid', False):
            grid_rows = getattr(block, 'grid_rows', [])
            if grid_rows and self.dc is not None:
                self.dc.SetFont(block.format.wxFont)
                _, char_h = self.dc.GetTextExtent('Mg')
                pad_y = 4
                cell_h = char_h + pad_y * 2
                n_rows = len(grid_rows)
                table_h = n_rows * (cell_h + 1)
                if table_h > block.h:
                    block.h = table_h

    def LayoutComposeSong(self, song):
        columns = getattr(song, 'columns', 1)
        col_h_limit = getattr(song, 'columnHeight', 0)  # 0 = illimitata

        if columns <= 1:
            # Layout classico a colonna singola
            y = 0
            self.dc.SetFont(song.format.wxFont)
            for b in song.boxes:
                b.y = y
                b.x = 0
                y += b.GetTotalHeight() + b.GetLastLineTextHeight() * song.format.blockSpacing
                song.RelocateBox(b)
            self.SetMarginSong(song)
            return

        # --- Layout multi-colonna ---
        # Calcola larghezza massima dei blocchi per determinare la larghezza di colonna
        self.dc.SetFont(song.format.wxFont)
        max_block_w = max((b.GetTotalWidth() for b in song.boxes), default=0)
        gap = max(20, max_block_w // 10)  # spaziatura tra colonne

        col_idx = 0
        col_y = 0
        col_x = 0
        # Ricava la larghezza colonna dal DC se disponibile (per il clip corretto)
        # In stampa viene sovrascritta; nell'anteprima usa la larghezza naturale dei blocchi
        col_w = max_block_w

        for b in song.boxes:
            # {column_break} forza salto alla colonna successiva
            if getattr(b, 'columnBreakBefore', False) and col_idx < columns - 1:
                col_idx += 1
                col_x = col_idx * (col_w + gap)
                col_y = 0

            # Se abbiamo un'altezza limite e il blocco non ci sta, vai alla colonna successiva
            if col_h_limit > 0 and col_y > 0 and col_idx < columns - 1:
                if col_y + b.GetTotalHeight() > col_h_limit:
                    col_idx += 1
                    col_x = col_idx * (col_w + gap)
                    col_y = 0

            b.x = col_x
            b.y = col_y
            last_line_h = b.GetLastLineTextHeight() if hasattr(b, 'GetLastLineTextHeight') else 0
            col_y += b.GetTotalHeight() + last_line_h * song.format.blockSpacing
            song.RelocateBox(b)

        # Memorizza info colonne nel song per DrawBoxes
        song._col_w = col_w
        song._col_gap = gap
        song._num_cols_used = col_idx + 1
        self.SetMarginSong(song)

    def LayoutComposeImage(self, imgbox):
        """Calcola w e h finali di una SongImageBox in base alle sue opzioni."""
        if not imgbox.path:
            imgbox.w = 0
            imgbox.h = 0
            return
        imgbox._error = None

        def _fail(msg):
            # Segnaposto discreto (riquadro rosso tratteggiato con il motivo)
            # al posto di un messaggio d'errore a comparsa: l'anteprima si
            # ridisegna di continuo e i popup si accumulerebbero.
            imgbox._error = msg
            imgbox.w = imgbox._final_w = 420
            imgbox.h = imgbox._final_h = 44

        try:
            import os
            _p = imgbox.resolve_path()
            if not _p or not os.path.isfile(_p):
                _fail(wx.GetTranslation(u"Image not found: %s") % os.path.basename(imgbox.path)[:60])
                return
            _svg = _read_svg_text(_p)
            if _svg is not None:
                orig_w, orig_h = _svg_natural_size(_svg)
            else:
                _nolog = wx.LogNull()      # niente popup di wx se non leggibile
                img = wx.Image(_p)
                del _nolog
                if not img.IsOk():
                    _fail(wx.GetTranslation(u"Image not readable: %s") % os.path.basename(_p)[:60])
                    return
                orig_w = img.GetWidth()
                orig_h = img.GetHeight()
        except Exception as e:
            _fail(wx.GetTranslation(u"SVG error: %s") % e)
            return

        # Calcola dimensioni finali rispettando width/height/scale
        req_w = imgbox.img_width   # 0 = auto
        req_h = imgbox.img_height  # 0 = auto
        scale = imgbox.scale if imgbox.scale > 0 else 1.0

        if req_w > 0 and req_h > 0:
            final_w, final_h = int(req_w), int(req_h)
        elif req_w > 0:
            final_w = int(req_w)
            final_h = int(orig_h * final_w / orig_w) if orig_w else 0
        elif req_h > 0:
            final_h = int(req_h)
            final_w = int(orig_w * final_h / orig_h) if orig_h else 0
        else:
            final_w = int(orig_w * scale)
            final_h = int(orig_h * scale)

        imgbox.w = max(1, final_w)
        imgbox.h = max(1, final_h)
        # Salva le dimensioni calcolate per DrawBoxes
        imgbox._final_w = imgbox.w
        imgbox._final_h = imgbox.h

    def LayoutComposeGrid(self, gridbox):
        """Calcola w, h, cell_w, cell_h di un SongGridBox."""
        if not gridbox.rows or gridbox.font is None:
            gridbox.w = 0
            gridbox.h = 0
            return
        # Misura il testo delle celle usando il DC corrente
        old_font = self.dc.GetFont()
        self.dc.SetFont(gridbox.font)
        # Larghezza cella = max del testo più lungo + padding
        _size    = max(1, getattr(gridbox, 'size', 1))
        _sizeDir = getattr(gridbox, 'sizeDir', 'both')
        _sx = _size if _sizeDir in ('both', 'horizontal') else 1.0
        _sy = _size if _sizeDir in ('both', 'vertical')   else 1.0
        pad_x = 8 * _sx   # px padding orizzontale per lato
        pad_y = 4 * _sy   # px padding verticale per lato
        max_text_w = 0
        max_text_h = 0
        for row in gridbox.rows:
            for cell in row:
                tw, th = self.dc.GetTextExtent(cell if cell else ' ')
                max_text_w = max(max_text_w, tw)
                max_text_h = max(max_text_h, th)
        # Misura offset orizzontale e altezza etichetta — stessi parametri di StandardVerseNumbers
        baseW, baseH = self.dc.GetTextExtent("0")
        leftMargin    = 0.5
        leftPadding   = 0.25
        rightPadding  = 0.25
        rightMargin   = 0.5
        topPadding    = 0.1
        bottomPadding = 0.1
        # Offset x delle celle della griglia = stesso x del bordo sinistro del
        # riquadro dell'etichetta (marginLeft + leftMargin*baseW, vedi
        # _DrawGridBox): etichetta e prima battuta/accordo risultano allineati.
        text_x_offset = baseW * leftMargin
        gridbox._text_x_offset = text_x_offset
        label_h = 0
        if gridbox.label:
            _, lh = self.dc.GetTextExtent(gridbox.label)
            label_h = int(lh + baseH * (topPadding + bottomPadding)) + 4  # gap sotto
        gridbox._label_h = label_h
        self.dc.SetFont(old_font)
        cell_w   = int(max_text_w + pad_x * 2)
        cell_h   = int(max_text_h + pad_y * 2)
        spacer_h = cell_h // 2
        col_count = max((len(row) for row in gridbox.rows), default=1)
        row_top    = int(gridbox.chordTopSpacing) if gridbox.chordTopSpacing is not None else 0
        row_bottom = int(gridbox.lineSpacing)     if gridbox.lineSpacing     is not None else 0
        # ── Spazio extra sopra le celle per i battiti ({beats_time: ...}) ──
        # Stessa routine usata dalle righe normali (_BeatsApexHeight), così i
        # numerini/puntini nella griglia hanno identico aspetto e ingombro.
        beats_h = 0
        if gridbox.HasBeats():
            _beats_base_font = getattr(gridbox, 'chord_font', None) or gridbox.font
            beats_h = self._BeatsApexHeight(_beats_base_font)
            self.dc.SetFont(gridbox.font)   # _BeatsApexHeight altera il font del DC
        gridbox.beats_h = beats_h
        row_h      = cell_h + row_top + row_bottom + beats_h
        gridbox.cell_w   = cell_w
        gridbox.cell_h   = cell_h
        gridbox.row_h    = row_h
        gridbox.row_top  = row_top
        gridbox.spacer_h = spacer_h
        gridbox.col_count = col_count
        gridbox._pad_x   = int(pad_x)
        gridbox._pad_y   = int(pad_y)
        gridbox._label_h = label_h
        # ── Indicazione di tempo laterale ({time: N/M} dentro la griglia) ──
        # Come per strofe e ritornelli, la frazione sta nella colonna a sinistra
        # (stessa x dell'etichetta). Il primo {time:} sta in cima alla griglia;
        # gli eventuali cambi di tempo stanno all'altezza della riga da cui
        # valgono. Se la frazione e' piu' larga della colonna a sinistra delle
        # celle, le celle vengono spostate a destra del necessario.
        gridbox._time_marks = []      # list[(offset y dalla prima riga, testo)]
        _ts_vals = []
        _ts_main = getattr(gridbox, 'time_sig', None)
        if _ts_main:
            _ts_vals.append((0, _ts_main))
        for _ri, _tv in (getattr(gridbox, 'time_changes', None) or []):
            if 0 < _ri < len(gridbox.rows):
                _ts_vals.append((_ri, _tv))
        extra_w = 0
        ts_bottom = 0
        if _ts_vals:
            ts_w = 0
            for _ri, _tv in _ts_vals:
                _tw, _th = self._TimeSigSize(_tv, gridbox.font)
                ts_w = max(ts_w, _tw)
                _y_off = 0
                for _row in gridbox.rows[:_ri]:
                    _y_off += spacer_h if not _row else row_h
                gridbox._time_marks.append((_y_off, _tv))
                ts_bottom = max(ts_bottom, _y_off + _th)
            _need = int(baseW * leftMargin) + ts_w + 2
            if _need > text_x_offset:
                extra_w = int(round(_need - text_x_offset))
                gridbox._text_x_offset = _need
            self.dc.SetFont(old_font)
        gridbox.w = cell_w * col_count + extra_w
        # Altezza totale: etichetta + righe normali + spacer per righe vuote
        total_h = label_h
        for row in gridbox.rows:
            total_h += spacer_h if not row else row_h
        # La frazione (piu' alta di una riga) non deve invadere il blocco seguente
        gridbox.h = max(total_h, label_h + ts_bottom)
    def LayoutCompose(self):
        # Postorder layout composing
        for block in self.s.boxes:
            if isinstance(block, SongImageBox):
                self.LayoutComposeImage(block)
                continue
            if isinstance(block, SongGridBox):
                self.LayoutComposeGrid(block)
                continue
            for line in block.boxes:
                self.LayoutComposeLine(line)
        for block in self.s.boxes:
            if isinstance(block, (SongImageBox, SongGridBox)):
                continue
            self.LayoutComposeBlock(block)
        self.LayoutComposeSong(self.s)
        
    def LayoutMoveBlock(self, block):
        # Move block within song
        pass
        
    def LayoutMoveLine(self, line):
        # Move line within block
        # If we need to, we can even move text and chords inside this line
        pass

    def LayoutMove(self):
        # Now that sizes are set, we can move elements inside each box if we need to
        for block in self.s.boxes:
            if isinstance(block, (SongImageBox, SongGridBox)):
                continue
            # Move block within song
            self.LayoutMoveBlock(block)
            for line in block.boxes:
                # Move line within block
                # If we need to, we can even move text and chords inside this line
                self.LayoutMoveLine(line)
                
    def PreDrawSong(self, song):
        pass
        
    def _BlockBeatsTop(self, block, by):
        """Y (coordinate DC) del bordo superiore della banda dei battiti
        ({beats_time}) della prima riga del blocco che ne contiene, oppure
        None se il blocco non ha battiti visibili.

        I numeri/puntini sono disegnati da PostDrawLine sopra l'accordo
        (chord_top - altezza apice), quindi con {linespacing: N rel}, o con
        chordtopspacing piccolo, sporgono sopra il bordo superiore del blocco.
        NOTA: altera il font del DC (via _BeatsApexHeight).
        """
        if not (getattr(self, 'showDurationBeats', True)
                or getattr(self, 'showVoicing', True)):
            return None
        top = None
        for line in block.boxes:
            for t in line.boxes:
                if t.type != SongText.chord:
                    continue
                # fasce sopra l'accordo: battiti + note ({voicing:})
                apex_h = 0
                if (getattr(self, 'showDurationBeats', True)
                        and getattr(t, 'duration_beats', 0) >= 1):
                    apex_h += self._BeatsApexHeight(t.font)
                if getattr(self, 'showVoicing', True) and getattr(t, 'voicing', None):
                    apex_h += self._VoicingHeight(t.font, t.voicing)
                if not apex_h:
                    continue
                # Stesse coordinate usate da DrawBoxes/PostDrawLine
                chord_top = (by + block.marginTop + line.y + line.marginTop
                             + t.y + t.marginTop)
                v = chord_top - apex_h
                top = v if top is None else min(top, v)
            if top is not None:
                break   # le righe successive stanno più in basso
        return top

    def _DrawPageBreakMarker(self, block, by):
        """Disegna il separatore di interruzione di pagina sopra il blocco.

        Metodo unico, condiviso da SongDecorator.PreDrawBlock e dai decorator
        che ridefiniscono PreDrawBlock (es. StandardVerseNumbers). `by` e' la
        coordinata Y del blocco nel DC (firstBlockOffsetY gia' sottratto da
        DrawBoxes). Non controlla exportMode/showPageBreakLines: DrawBoxes
        azzera pageBreakBefore quando la visualizzazione e' disattivata.

        Etichetta centrata con due linee continue ai lati, fino ai margini, in
        una fascia posta sopra i numeri dei battiti ({beats_time}) del primo
        accordo del blocco, cosi' non li taglia.
        """
        song_w = self.s.GetTotalWidth()
        x1 = int(self.s.marginLeft)
        x2 = int(self.s.marginLeft + max(song_w - self.s.marginLeft, 40))
        y  = int(by - 6)
        # Se i numeri dei battiti sporgono oltre by-6, sale sopra di essi.
        beats_top = self._BlockBeatsTop(block, by)
        if beats_top is not None:
            y = min(y, int(beats_top) - 3)
        y = max(0, y)
        colour = wx.Colour(100, 100, 220)
        self.dc.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_ITALIC,
                                wx.FONTWEIGHT_NORMAL, False, "Arial"))
        self.dc.SetTextForeground(colour)
        self.dc.SetBackgroundMode(wx.TRANSPARENT)
        label_txt = "interruzione di pagina"
        lw, lh = self.dc.GetTextExtent(label_txt)
        ty = max(0, int(y - lh))
        tx = int(x1 + (x2 - x1 - lw) / 2)
        self.dc.DrawText(label_txt, tx, ty)
        # Linee continue a meta' altezza dell'etichetta, dai margini al testo
        gap = 6
        ly_mid = ty + lh // 2
        self.dc.SetPen(wx.Pen(colour, 1, wx.PENSTYLE_SOLID))
        if tx - gap > x1:
            self.dc.DrawLine(x1, ly_mid, tx - gap, ly_mid)
        if tx + lw + gap < x2:
            self.dc.DrawLine(tx + lw + gap, ly_mid, x2, ly_mid)
        self.dc.SetTextForeground(wx.BLACK)

    def PreDrawBlock(self, block, bx, by):
        # bx, by: coordinates of top-left corner of drawable area
        # Disegna il separatore se c'e' un'interruzione di pagina prima di questo blocco
        if getattr(block, 'pageBreakBefore', False) and not self.exportMode and self.showPageBreakLines:
            self._DrawPageBreakMarker(block, by)
        # Disegna rettangolo con linea sottile attorno all'etichetta della strofa
        if self.drawLabels and block.label is not None:
            self.dc.SetFont(block.format.wxFont)
            lw, lh = self.dc.GetTextExtent(block.label)
            padding = 3
            x = int(bx + block.marginLeft) - padding
            y = int(by + block.marginTop) - padding
            w = lw + padding * 2
            h = lh + padding * 2
            self.dc.SetPen(wx.Pen(block.format.color, max(1, int(self.verseBoxWidth / self.pen_scale)))) #stabilisce spessore bordo versetti
            self.dc.SetBrush(wx.TRANSPARENT_BRUSH)
            self.dc.DrawRectangle(x, y, w, h)

    def _DrawBlockTimeSig(self, block, bx, by):
        """Tempo con ambito di blocco ({time:X} dentro strofa/ritornello):
        frazione impilata nella colonna laterale, sotto l'etichetta. Chiamato
        da DrawBoxes dopo PreDrawBlock, cosi' funziona anche se una sottoclasse
        ridefinisce PreDrawBlock."""
        ts = getattr(block, 'time_sig', None)
        if not ts:
            return
        self.dc.SetFont(block.format.wxFont)
        rect = getattr(block, '_label_rect', None)
        if rect:
            # Sotto il riquadro dell'etichetta (registrato dal decoratore)
            x = rect[0]
            y = rect[1] + rect[3] + 4
        else:
            x = int(bx + block.marginLeft) - 3
            y = int(by + block.marginTop) - 3
        self.dc.SetTextForeground(block.format.color)
        self._DrawStackedTimeSig(ts, x, y, block.format.color)
        self.dc.SetTextForeground(wx.BLACK)

    def _TimeSigFont(self, font):
        """Font per le cifre della frazione: dritto (mai corsivo, anche se il
        testo vicino lo e'), grassetto e leggermente piu' piccolo."""
        pt = max(1, int(round(font.GetPointSize() * 0.9)))
        return wx.Font(pt, font.GetFamily(), wx.FONTSTYLE_NORMAL,
                       wx.FONTWEIGHT_BOLD, False, font.GetFaceName())

    def _TimeSigMetrics(self, txt, font):
        """Misure della frazione 'N/M' (None se il testo non e' nel formato
        N/M). La barra sporge ai lati delle cifre, che sono centrate; a destra
        resta un margine in modo che il testo seguente non si appiccichi."""
        txt, symbol = KeySignature.time_symbol(txt)
        parts = txt.split('/')
        if len(parts) != 2:
            return None
        num, den = parts[0].strip(), parts[1].strip()
        old = self.dc.GetFont()
        nfont = self._TimeSigFont(font)
        self.dc.SetFont(nfont)
        nw, nh = self.dc.GetTextExtent(num)
        dw, dh = self.dc.GetTextExtent(den)
        self.dc.SetFont(old)
        if symbol:
            # C / C tagliato: la C e' alta circa quanto una cifra, il riquadro
            # comprende l'asta. 'nh' e' la meta' dell'altezza, perche' chi
            # allinea la frazione al testo vicino ne usa il centro
            half = max(2, int(round(nh * 0.7)))
            sym_w = max(2, int(round(2 * half * KeySignature.symbol_aspect(symbol))))
            return {'symbol': symbol, 'nh': half, 'gap': 0, 'bar_th': 0,
                    'sym_w': sym_w, 'w': sym_w + max(4, nh // 3), 'h': 2 * half}
        pad = max(2, nh // 5)               # sporgenza della barra
        gap = max(2, nh // 6)               # cifra <-> barra
        bar_th = max(1, nh // 14)           # spessore barra (px logici)
        if getattr(self, 'time_hide_line', True):
            # Senza lineetta: le due cifre stanno una sopra l'altra (lo spazio
            # bianco del font basta a separarle) e non serve la sporgenza
            pad = gap = bar_th = 0
        bar_w = max(nw, dw) + 2 * pad
        right = max(4, nh // 3)             # respiro a destra
        return {'num': num, 'den': den, 'font': nfont,
                'nw': nw, 'nh': nh, 'dw': dw, 'dh': dh,
                'gap': gap, 'bar_th': bar_th, 'bar_w': bar_w,
                'w': bar_w + right, 'h': nh + gap + bar_th + gap + dh}

    def _TimeSigSize(self, txt, font):
        """(larghezza, altezza) dell'indicazione di tempo `txt` disegnata da
        _DrawStackedTimeSig con `font` come font base: frazione impilata se il
        testo e' 'N/M', testo semplice altrimenti."""
        m = self._TimeSigMetrics(txt, font)
        if m:
            return m['w'], m['h']
        old = self.dc.GetFont()
        self.dc.SetFont(font)
        w, h = self.dc.GetTextExtent(txt)
        self.dc.SetFont(old)
        return w, h

    def _DrawStackedTimeSig(self, txt, bx, by, color):
        """Disegna 'N/M' come frazione (numeratore, barra, denominatore) con
        angolo in alto a sinistra in (bx, by). Se non e' nel formato N/M
        disegna il testo semplice. Ritorna True se ha disegnato la frazione."""
        old = self.dc.GetFont()
        m = self._TimeSigMetrics(txt, old)
        if not m:
            self.dc.DrawText(txt, bx, by)
            return False
        if m.get('symbol'):
            self._DrawTimeSymbol(m['symbol'], bx, by, m['sym_w'], m['h'], color)
            return True
        bar_w, gap, th = m['bar_w'], m['gap'], m['bar_th']
        line_y = by + m['nh'] + gap
        self.dc.SetFont(m['font'])
        self.dc.DrawText(m['num'], bx + (bar_w - m['nw']) // 2, by)
        self.dc.DrawText(m['den'], bx + (bar_w - m['dw']) // 2, line_y + th + gap)
        self.dc.SetFont(old)
        if th:      # 0 = opzione "senza lineetta"
            self.dc.SetPen(wx.Pen(color, max(1, int(th / self.pen_scale))))
            self.dc.DrawLine(bx, line_y, bx + bar_w, line_y)
        return True

    def _DrawTimeSymbol(self, symbol, x, y, w, h, color):
        """Disegna C ('common') o C tagliato ('cut') nel riquadro dato: a
        schermo come bitmap sfumata alla risoluzione del dispositivo, in stampa
        e nelle esportazioni come poligoni."""
        color = wx.Colour(color) if color is not None else wx.BLACK
        svg = KeySignature.symbol_svg(
            symbol, h, '#%02x%02x%02x' % (color.Red(), color.Green(), color.Blue()))
        if not (self._VectorTarget() or getattr(self, 'smp_via_bitmap', False)):
            sx, sy = self.dc.GetUserScale()
            sx = sx if sx > 0 else 1.0
            sy = sy if sy > 0 else 1.0
            dw, dh = max(1, int(round(w * sx))), max(1, int(round(h * sy)))
            key = ('time', svg, dw, dh)
            bmp = self._TEMPO_SVG_CACHE.get(key)
            if bmp is None:
                img = _svg_to_wximage(svg, dw, dh)
                if img is not None and img.IsOk():
                    bmp = wx.Bitmap(img)
                    if len(self._TEMPO_SVG_CACHE) > 64:
                        self._TEMPO_SVG_CACHE.clear()
                    self._TEMPO_SVG_CACHE[key] = bmp
            if bmp is not None:
                self.dc.SetUserScale(1.0, 1.0)
                try:
                    self.dc.DrawBitmap(bmp, int(round(x * sx)), int(round(y * sy)), True)
                finally:
                    self.dc.SetUserScale(sx, sy)
                return
        self._DrawKeySigVector(svg, x, y, w, h, color)


    def PreDrawLine(self, line, lx, ly):
        # lx, ly: coordinates of top-left corner of drawable area
        pass
        
    def PreDrawText(self, text, tx, ty):
        # tx, ty: coordinates of top-left corner of drawable area
        fw = self.find_word
        if not fw or not text.text:
            return
        import wx.stc as _stc
        match_case = bool(self.find_flags & _stc.STC_FIND_MATCHCASE)
        haystack = text.text if match_case else text.text.lower()
        if text.type == SongText.chord:
            # In pagina ci possono essere i simboli, nell'editor 'b' e '#'
            haystack = haystack.replace(u'\u266d', u'b').replace(u'\u266f', u'#')
        needle   = fw        if match_case else fw.lower()
        if needle not in haystack:
            return
        self.dc.SetFont(text.font)
        self.dc.SetPen(wx.TRANSPARENT_PEN)
        self.dc.SetBrush(wx.Brush(self.find_colour, wx.SOLID))
        bx = int(tx + text.marginLeft)
        by = int(ty + text.marginTop)
        bh = int(text.h)
        nd_len = len(needle)
        start  = 0
        while True:
            idx = haystack.find(needle, start)
            if idx == -1:
                break
            if text.type == SongText.chord:
                prefix_w = self._ChordTextWidth(text.text, text.font, idx)
                match_w = self._ChordTextWidth(text.text, text.font, idx + nd_len) - prefix_w
            else:
                prefix_w, _ = self.dc.GetTextExtent(text.text[:idx])
                match_w,  _ = self.dc.GetTextExtent(text.text[idx:idx + nd_len])
            self.dc.DrawRectangle(bx + prefix_w - 1, by, match_w + 2, bh)
            start = idx + nd_len

    _TEMPO_SVG_CACHE = {}

    @staticmethod
    def _ink_rows(img, bgr):
        """(prima riga, ultima riga + 1) di img che contengono pixel diversi
        dallo sfondo bgr; l'intera altezza se l'immagine e' vuota."""
        w, h = img.GetWidth(), img.GetHeight()
        data = bytes(img.GetData())
        # tolleranza: ignora le sfumature quasi invisibili dell'antialiasing
        rows = [y for y in range(h)
                if any(abs(v - bgr[i % 3]) > 24
                       for i, v in enumerate(data[y * w * 3:(y + 1) * w * 3]))]
        return (rows[0], rows[-1] + 1) if rows else (0, h)

    def _tempo_svg_bitmap(self, svg_name, new_h, tint, bgr):
        """Rasterizza img/vector/<svg_name>.svg alla risoluzione del dispositivo.

        new_h: altezza logica dell'icona. La bitmap ha dimensioni logiche x
        scala utente del DC, cosi' resta nitida con zoom, stampa e PDF.
        tint: (r, g, b) o None (colore originale); bgr: sfondo su cui
        precomporre l'alpha (il PrinterDC di Windows non gestisce la
        trasparenza). Restituisce (wx.Bitmap, larghezza_logica) oppure None
        se l'SVG manca o non e' caricabile (si usera' il PNG)."""
        try:
            import os, re
            path = _glb.AddPath('img/vector/%s.svg' % svg_name)
            if not os.path.isfile(path):
                return None
            sx, sy = self.dc.GetUserScale()
            sx = sx if sx > 0 else 1.0
            sy = sy if sy > 0 else 1.0
            with open(path, 'r', encoding='utf-8') as f:
                svg = f.read()
            m = re.search(r'viewBox\s*=\s*"\s*[-\d.eE]+[\s,]+[-\d.eE]+[\s,]+'
                          r'([-\d.eE]+)[\s,]+([-\d.eE]+)\s*"', svg)
            aspect = 1.0
            if m and float(m.group(2)) > 0:
                aspect = float(m.group(1)) / float(m.group(2))
            new_w = max(1, int(new_h * aspect))
            dw = max(1, int(round(new_w * sx)))
            dh = max(1, int(round(new_h * sy)))
            key = (path, dw, dh, tint, bgr)
            bmp = self._TEMPO_SVG_CACHE.get(key)
            if bmp is None:
                if tint:
                    svg = re.sub(r'fill\s*=\s*"(?!none)[^"]*"',
                                 'fill="#%02x%02x%02x"' % tuple(tint), svg,
                                 flags=re.IGNORECASE)
                try:
                    bb = wx.BitmapBundle.FromSVG(svg.encode('utf-8'), wx.Size(dw, dh))
                except Exception:
                    bb = wx.BitmapBundle.FromSVG(svg, wx.Size(dw, dh))
                if not bb.IsOk():
                    return None
                src = bb.GetBitmap(wx.Size(dw, dh))
                if not src.IsOk():
                    return None
                bmp = wx.Bitmap(dw, dh, 24)
                mdc = wx.MemoryDC(bmp)
                mdc.SetBackground(wx.Brush(wx.Colour(*bgr)))
                mdc.Clear()
                mdc.DrawBitmap(src, 0, 0, True)
                mdc.SelectObject(wx.NullBitmap)
                # Via le righe vuote sopra e sotto il disegno: cosi' il bordo
                # inferiore della bitmap e' la base della nota
                top, bottom = self._ink_rows(bmp.ConvertToImage(), bgr)
                bmp = bmp.GetSubBitmap(wx.Rect(0, top, dw, bottom - top))
                if len(self._TEMPO_SVG_CACHE) > 64:
                    self._TEMPO_SVG_CACHE.clear()
                self._TEMPO_SVG_CACHE[key] = bmp
            return bmp, new_w
        except Exception:
            return None

    _TEMPO_ICONS = (
        ('is_tempo_note', 'tempo_note', 'img/tempo_note.png'),
        ('is_tempo_half_note', 'minima', 'img/minima_32x32.png'),
        ('is_tempo_dotted_half', 'minima_punto', 'img/minima_punto.png'),
        ('is_tempo_quarter_note', 'semiminima', 'img/semiminima_32x32.png'),
        ('is_tempo_eighth_note', 'croma', 'img/croma_32x32.png'),
        ('is_tempo_dotted_quarter', 'semiminima_punto', 'img/semiminima_punto_32x32.png'),
        ('is_tempo_dotted_eighth', 'croma_punto', 'img/croma_punto_32x32.png'),
        ('is_tempo_metro', 'metronomeWindows', 'img/metronomeWindows.png'),
    )

    def _TempoIconSize(self, text):
        """(larghezza, altezza del disegno) in unita' logiche dell'icona di
        tempo del box; (0, 0) se non ne ha una.
        Usa le stesse regole di altezza e lo stesso ripiego PNG di DrawText."""
        for flag, svg_name, png_name in self._TEMPO_ICONS:
            if not getattr(text, flag, False):
                continue
            try:
                _icon_size = getattr(self, 'tempoIconSize', None)
                new_h = int(_icon_size) if _icon_size else int(text.h)
                _bg = getattr(self, 'bgColour', None)
                _bgr = (_bg.Red(), _bg.Green(), _bg.Blue()) if _bg else (255, 255, 255)
                _tc = getattr(self, 'tempoIconColour', None)
                _tint = (_tc.Red(), _tc.Green(), _tc.Blue()) if _tc else None
                vec = self._tempo_svg_bitmap(svg_name, new_h, _tint, _bgr)
                if vec is not None:
                    sy = self.dc.GetUserScale()[1]
                    sy = sy if sy > 0 else 1.0
                    return vec[1], vec[0].GetHeight() / sy
                import os
                _png = _glb.AddPath(png_name.replace('img/', 'img/32/', 1))
                if not os.path.isfile(_png):
                    _png = _glb.AddPath(png_name)
                img = wx.Image(_png)
                new_w = int(img.GetWidth() * new_h / img.GetHeight())
                img = img.Scale(new_w, new_h, wx.IMAGE_QUALITY_HIGH)
                top, bottom = self._png_ink_rows(img, _bgr)
                return new_w, bottom - top
            except Exception:
                return 0, 0
        return 0, 0

    def _png_ink_rows(self, img, bgr):
        """Come _ink_rows, ma per i PNG con canale alpha."""
        if not img.HasAlpha():
            return self._ink_rows(img, bgr)
        w, h = img.GetWidth(), img.GetHeight()
        a = bytes(img.GetAlpha())
        rows = [y for y in range(h) if max(a[y * w:(y + 1) * w]) > 24]
        return (rows[0], rows[-1] + 1) if rows else (0, h)

    def DrawText(self, text, tx, ty):
        # tx, ty: coordinates of top-left corner of drawable area
        self.dc.SetFont(text.font)
        self.dc.SetTextForeground(text.color)
        # --- Helper interno: icone del tempo. Prima scelta img/vector/<nome>.svg
        # rasterizzato alla risoluzione REALE del dispositivo (zoom anteprima,
        # stampa, PDF: nitido a ogni scala); ripiego sul PNG attuale. ---
        def _draw_tempo_icon(svg_name, png_name):
            try:
                _icon_size = getattr(self, 'tempoIconSize', None)
                new_h = int(_icon_size) if _icon_size else int(text.h)
                by = int(ty + text.marginTop)
                bx = int(tx + text.marginLeft)
                # linea di base di "= 135": qui poggia la base della nota
                baseline = by + text.h - self.dc.GetFullTextExtent(text.text)[2]
                _bg = getattr(self, 'bgColour', None)
                _bgr = (_bg.Red(), _bg.Green(), _bg.Blue()) if _bg else (255, 255, 255)
                _tc = getattr(self, 'tempoIconColour', None)
                _tint = (_tc.Red(), _tc.Green(), _tc.Blue()) if _tc else None
                # 1) vettoriale
                vec = self._tempo_svg_bitmap(svg_name, new_h, _tint, _bgr)
                if vec is not None:
                    vbmp, vw = vec
                    sx, sy = self.dc.GetUserScale()
                    self.dc.SetUserScale(1.0, 1.0)
                    try:
                        self.dc.DrawBitmap(vbmp, int(round(bx * sx)),
                                           int(round(baseline * sy)) - vbmp.GetHeight(),
                                           True)
                    finally:
                        self.dc.SetUserScale(sx, sy)
                    self.dc.DrawText(text.text, bx + vw + 2, by)
                    return True
                # 2) ripiego: PNG in img/32/ (se manca, in img/ come prima)
                import os
                _png = _glb.AddPath(png_name.replace('img/', 'img/32/', 1))
                if not os.path.isfile(_png):
                    _png = _glb.AddPath(png_name)
                img = wx.Image(_png)
                orig_h = img.GetHeight()
                orig_w = img.GetWidth()
                new_w = int(orig_w * new_h / orig_h)
                img = img.Scale(new_w, new_h, wx.IMAGE_QUALITY_HIGH)
                top, bottom = self._png_ink_rows(img, _bgr)
                img = img.GetSubImage(wx.Rect(0, top, new_w, bottom - top))
                new_h = bottom - top
                # Precomponi l'alpha su sfondo bianco: il PrinterDC su Windows
                # non gestisce la trasparenza nativa della PNG (appare come nero).
                if img.HasAlpha():
                    import array
                    a = array.array('B', img.GetAlphaBuffer())
                    rs = array.array('B', img.GetDataBuffer())
                    rb = bytearray(new_w * new_h * 3)
                    for i in range(new_w * new_h):
                        av = a[i] / 255.0
                        for c in range(3):
                            _src = _tint[c] if _tint else rs[i * 3 + c]
                            rb[i * 3 + c] = int(_src * av + _bgr[c] * (1 - av))
                    bg_img = wx.Image(new_w, new_h)
                    bg_img.SetData(bytes(rb))
                    bmp = wx.Bitmap(bg_img)
                else:
                    bmp = wx.Bitmap(img)
                self.dc.DrawBitmap(bmp, bx, int(round(baseline - new_h)), True)
                self.dc.DrawText(text.text, bx + new_w + 2, by)
                return True
            except Exception:
                return False
        if getattr(text, 'is_tempo_note', False):
            if _draw_tempo_icon('tempo_note', 'img/tempo_note.png'):
                return
        if getattr(text, 'is_tempo_half_note', False):
            # {tempo_m:} - minima
            if _draw_tempo_icon('minima', 'img/minima_32x32.png'):
                return
        if getattr(text, 'is_tempo_dotted_half', False):
            # {tempo_mp:} - minima puntata
            if _draw_tempo_icon('minima_punto', 'img/minima_punto.png'):
                return
        if getattr(text, 'is_tempo_quarter_note', False):
            # {tempo_s:} - semiminima
            if _draw_tempo_icon('semiminima', 'img/semiminima_32x32.png'):
                return
        if getattr(text, 'is_tempo_eighth_note', False):
            # {tempo_c:} - croma
            if _draw_tempo_icon('croma', 'img/croma_32x32.png'):
                return
        if getattr(text, 'is_tempo_dotted_quarter', False):
            # {tempo_sp:} - semiminima puntata
            if _draw_tempo_icon('semiminima_punto', 'img/semiminima_punto_32x32.png'):
                return
        if getattr(text, 'is_tempo_dotted_eighth', False):
            # {tempo_cp:} - croma puntata
            if _draw_tempo_icon('croma_punto', 'img/croma_punto_32x32.png'):
                return
        if getattr(text, 'is_tempo_metro', False):
            # metronomo
            if _draw_tempo_icon('metronomeWindows', 'img/metronomeWindows.png'):
                return
        if getattr(text, 'is_time_sig', False):
            try:
                if self._DrawStackedTimeSig(text.text, int(tx + text.marginLeft),
                                            int(ty + text.marginTop) + getattr(text, 'ts_drop', 0),
                                            text.color):
                    return
            except Exception:
                pass
        if getattr(text, 'is_italic', False):
            f = text.font
            italic_font = wx.Font(f.GetPointSize(), f.GetFamily(), wx.FONTSTYLE_ITALIC,
                                  f.GetWeight(), f.GetUnderlined(), f.GetFaceName())
            self.dc.SetFont(italic_font)
        # Caratteri SMP (U+10000+, es. blocco Musical Symbols U+1D100-U+1D1FF):
        # GDI/Cairo non fanno font-fallback → per i soli run SMP passiamo a GDI+
        # via GraphicsContext con FreeSerif, mentre il testo normale resta col
        # font del brano. Così cambia carattere solo il simbolo, non tutta la riga.
        if _has_smp(text.text):
            self._DrawMixed(text.text, int(tx + text.marginLeft), int(ty + text.marginTop),
                            getattr(text, 'smp_base', None))
        elif text.type == SongText.chord:
            self._DrawChordText(text.text, int(tx + text.marginLeft),
                                int(ty + text.marginTop), text.font)
        else:
            _Acc.draw_text(self.dc, text.text, int(tx + text.marginLeft), int(ty + text.marginTop))
        
    # ------------------------------------------------------------------ #
    # Supporto simboli Unicode SMP (U+10000+, es. Musical Symbols)       #
    # GDI non ha font-fallback: per questi caratteri usiamo GDI+ con     #
    # un font che ha copertura SMP (FreeSerif > Segoe UI Symbol).        #
    # ------------------------------------------------------------------ #

    def _smp_gc_font_at(self, gc, pt: int, color):
        """Crea un wx.GraphicsFont con copertura SMP alla dimensione *pt* (in
        pixel device). Itera sui font caricati da fonts/ (get_smp_faces()) più il
        face del brano come ultimo fallback. Usato sia dal DC su schermo sia dal
        MemoryDC offscreen del percorso bitmap (stampa)."""
        faces = list(_get_smp_faces()) + [self.dc.GetFont().GetFaceName()]
        for face in faces:
            if not face:
                continue
            candidate = wx.Font(
                pt, wx.FONTFAMILY_DEFAULT,
                wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL,
                faceName=face,
            )
            if candidate.IsOk():
                return gc.CreateFont(candidate, color)
        return gc.CreateFont(self.dc.GetFont(), color)

    def _smp_gc_font(self, gc, base_font, color):
        """Compat: dimensione = pt del font base * pen_scale (zoom/stampa)."""
        scale = getattr(self, 'pen_scale', 1.0)
        pt = max(1, int(round(base_font.GetPointSize() * scale)))
        return self._smp_gc_font_at(gc, pt, color)

    def _smp_measure_device(self, s: str, pt: int, color):
        """Misura *s* con un GraphicsContext su un MemoryDC (sempre disponibile,
        anche quando GraphicsContext.Create(self.dc) fallisce su un DC di
        stampa). Ritorna la misura in PIXEL DEVICE alla dimensione *pt*."""
        bmp = wx.Bitmap(1, 1, 32)
        mdc = wx.MemoryDC(bmp)
        try:
            gc = wx.GraphicsContext.Create(mdc)
            if gc is None:
                cw, ch = mdc.GetTextExtent('M')
                return float(cw * max(1, len(s))), float(ch)
            gc.SetFont(self._smp_gc_font_at(gc, pt, color))
            return gc.GetTextExtent(s)
        finally:
            mdc.SelectObject(wx.NullBitmap)

    def _smp_measure_device_pair(self, s: str, pt: int, color):
        """Misura, nello STESSO GraphicsContext offscreen e alla stessa
        dimensione *pt*, sia la stringa SMP sia un riferimento ('Mg') col font
        del brano. Ritorna ((smp_w, smp_h), ref_h_gc).

        FIX Linux — dimensione SMP non fisica in stampa
        ────────────────────────────────────────────────
        La dimensione ASSOLUTA misurata dal GC dipende dal DPI con cui il GC
        converte i point in pixel: GDI+ (Windows) usa ~96 dpi, Cairo (Linux)
        ~72 dpi. Il vecchio codice faceva `th / scale` assumendo che il DPI del
        GC coincidesse con quello del DC: vero su Windows, falso su Linux, dove
        il glifo SMP usciva ~25% più piccolo e non seguiva {textsize:N} sul
        foglio.

        La misura del RIFERIMENTO ('Mg') col font del brano, fatta nello stesso
        GC e allo stesso pt, permette al chiamante di convertire la misura SMP
        da device-GC a logico-DC tramite un RAPPORTO (glifo/testo), che è
        indipendente dal DPI. Il fattore DPI si semplifica: su Windows il
        risultato resta identico a prima, su Linux viene corretto."""
        bmp = wx.Bitmap(1, 1, 32)
        mdc = wx.MemoryDC(bmp)
        try:
            gc = wx.GraphicsContext.Create(mdc)
            if gc is None:
                cw, ch = mdc.GetTextExtent('M')
                ch = float(ch) if ch else 1.0
                return (float(cw * max(1, len(s))), ch), ch
            # Run SMP con font a copertura SMP (FreeSerif) a dimensione pt.
            gc.SetFont(self._smp_gc_font_at(gc, pt, color))
            smp_w, smp_h = gc.GetTextExtent(s)
            # Riferimento: font del brano alla STESSA dimensione pt (stesso
            # percorso point-size di _smp_gc_font_at), stesso GC.
            try:
                ref_font = wx.Font(self.dc.GetFont())
                ref_font.SetPointSize(pt)
                gc.SetFont(gc.CreateFont(ref_font, color))
                _rw, ref_h = gc.GetTextExtent('Mg')
            except Exception:
                ref_h = 0
            if not ref_h or ref_h < 1:
                ref_h = smp_h if smp_h and smp_h >= 1 else 1.0
            return (smp_w, smp_h), float(ref_h)
        finally:
            mdc.SelectObject(wx.NullBitmap)

    def _MeasureMixed(self, s: str):
        """Larghezza/altezza di *s* misurando ogni run col font giusto:
        il font del brano per il testo normale, FreeSerif (via GDI+) per i run
        SMP. La larghezza totale è la somma dei run, l'altezza è quella del testo.
        Deve restare coerente con _DrawMixed, altrimenti il token successivo
        si sovrappone (era la causa dell'overlap, amplificata dallo zoom).
        """
        total_w = 0
        for run, is_smp in _smp_runs(s):
            if is_smp:
                w = self._GetTextExtentSMP(run)[0]
            else:
                w = self.dc.GetTextExtent(run)[0]
            total_w += w
        # Il simbolo poggia sulla linea del testo: l'altezza e' quella del testo
        # (se il disegno e' piu' alto, ci pensa LayoutComposeLine).
        return total_w, self.dc.GetTextExtent('Mg')[1]

    def _SmpRiseDrop(self, s: str):
        """Quanto i simboli di *s* salgono sopra e scendono sotto la linea del
        testo, col font impostato sul DC, abbassamento compreso."""
        rise = drop = 0.0
        for run, is_smp in _smp_runs(s):
            if is_smp:
                h = self._GetTextExtentSMP(run)[1]
                top, bottom = self._SmpInk(run)
                low = h * self.smp_lower
                rise = max(rise, h * (bottom - top) - low)
                drop = max(drop, low)
        return rise, drop

    # Abbassamento del simbolo sotto la linea del testo, in percentuale della sua
    # altezza (spin 0-25% in Opzioni). 0 = appoggiato sulla linea del testo.
    _SMP_VALIGN_CFG_PATH = '/Rendering'
    _SMP_VALIGN_CFG_KEY  = 'smp_valign_offset_pct'
    _SMP_VALIGN_DEFAULT  = 5     # come Preferences._SMP_VALIGN_DEFAULT
    smp_lower = 0.0              # frazione 0..1, riletta a ogni render

    def _read_smp_lower(self):
        """Abbassamento scelto dall'utente come frazione 0..1 (0 se Config non è
        disponibile). Ripristina sempre il path di Config."""
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath(self._SMP_VALIGN_CFG_PATH)
                off = cfg.ReadInt(self._SMP_VALIGN_CFG_KEY, self._SMP_VALIGN_DEFAULT)
            finally:
                cfg.SetPath(old)
            return max(0.0, min(1.0, off / 100.0))
        except Exception:
            return 0.0

    def _DrawMixed(self, s: str, x: int, y: int, base=None):
        """Disegna *s* avanzando in orizzontale, un run alla volta: il testo
        normale col font già impostato sul DC, i run SMP con FreeSerif.
        Le larghezze usate per avanzare sono le stesse di _MeasureMixed.
        I simboli poggiano sulla linea del testo e salgono verso l'alto; *base*
        è la distanza della linea da *y* (None = quella del font corrente)."""
        if base is None:
            _w, _h, _d, _l = self.dc.GetFullTextExtent('Mg')
            base = _h - _d
        cx = x
        for run, is_smp in _smp_runs(s):
            if is_smp:
                w, h = self._GetTextExtentSMP(run)
                bottom = self._SmpInk(run)[1]
                self._DrawTextSMP(run, int(cx), y + base + h * (self.smp_lower - bottom))
            else:
                self.dc.DrawText(run, int(cx), y)
                w, _h = self.dc.GetTextExtent(run)
            cx += w

    def _GetTextExtentSMP(self, s: str):
        """Misura *s* (che contiene caratteri SMP) in coordinate logiche del DC.

        Misuriamo con un MemoryDC offscreen (dove GraphicsContext è sempre
        disponibile, a differenza dei DC di stampa) alla dimensione device
        pt = pointSize*scale.

        FIX Linux — dimensione SMP non fisica in stampa
        ────────────────────────────────────────────────
        Il vecchio `th / scale` assumeva che il DPI del GraphicsContext (usato
        per misurare il glifo) coincidesse con quello del DC. Su Windows (GDI+
        ~96dpi) è vero; su Linux (Cairo ~72dpi) no, quindi il glifo SMP usciva
        ~25% più piccolo e NON seguiva {textsize:N} sul foglio.

        Ora ancoriamo l'altezza logica del glifo all'altezza LOGICA che il DC dà
        al font del brano (quella che occupa il testo normale sulla stessa
        riga): il glifo SMP risulta così alto quanto il testo su OGNI
        piattaforma, e scala fisicamente con {textsize:N}. La conversione
        device-GC → logico-DC passa dal rapporto misurato tra riferimento nel DC
        e riferimento nel GC (stesso font, stesso pt) → il DPI si semplifica e su
        Windows il risultato è identico a prima (conv = 1/scale).
        """
        scale = getattr(self, 'pen_scale', 1.0)
        base_font = self.dc.GetFont()
        color = self.dc.GetTextForeground()
        pt = max(1, int(round(base_font.GetPointSize() * scale)))

        (tw, th), ref_h_gc = self._smp_measure_device_pair(s, pt, color)
        if tw < 1 or th < 1:
            cw, ch = self.dc.GetTextExtent('M')
            return cw * max(1, len(s)), ch

        # Altezza logica del font del brano nel DC (ciò che occupa il testo
        # normale). 'Mg' come nel riferimento del GC → il fattore di line-height
        # si semplifica nel rapporto.
        _rw, dc_ref_h = self.dc.GetTextExtent('Mg')
        if ref_h_gc >= 1 and dc_ref_h >= 1:
            conv = dc_ref_h / ref_h_gc      # device-GC → logico-DC (DPI-safe)
        else:
            conv = 1.0 / scale if scale else 1.0   # fallback = vecchio comportamento

        return max(1, int(round(tw * conv))), max(1, int(round(th * conv)))

    def _DrawTextSMP(self, s: str, x: int, y: int):
        """Disegna *s* con un font a copertura SMP (FreeSerif).
        Chiamato solo per i run che contengono caratteri U+10000+.

        Due percorsi, scelti dal flag `smp_via_bitmap`:

        • Anteprima live a schermo (flag False): GraphicsContext direttamente sul
          DC. Azzeriamo UserScale prima di creare il GC così wxMSW (che non
          eredita la scala) e wxGTK/Cairo (che la eredita) si comportano allo
          stesso modo; poi applichiamo noi `scale`. Resta nitido a ogni zoom.

        • Stampa / esporta PDF (flag True, impostato dal printout): sul PrinterDC
          di Windows il GraphicsContext rende i glifi SMP come garbage (giganti o
          spezzati) e dc.DrawText mostra il .notdef. L'unico metodo affidabile su
          quel DC è quello già usato per le icone di tempo: rasterizzare il glifo
          su una bitmap (dove il GC funziona sempre) e blittarla con DrawBitmap,
          supportato da qualunque DC. Lo stesso percorso vale per l'anteprima di
          stampa, così anteprima e carta coincidono.
        """
        if getattr(self, 'smp_via_bitmap', False):
            # vector_music e' attivo solo nella stampa vera (non in anteprima)
            if (wx.Platform == '__WXMSW__' and getattr(self, 'vector_music', False)
                    and self._DrawTextSMP_rects(s, x, y)):
                return
            self._DrawTextSMP_bitmap(s, x, y)
            return

        # Anteprima live.
        # Su wxGTK creare un GraphicsContext IN-PLACE sul DC a schermo e togglare
        # UserScale corrompe la matrice cairo condivisa: a zoom != 100% il testo
        # disegnato DOPO il glifo SMP risulta deformato. Evitiamo del tutto il GC
        # in-place passando dal percorso a bitmap (GC costruito su un MemoryDC
        # separato, poi StretchBlit): non tocca il contesto cairo del DC.
        #
        # ATTENZIONE (bug zoom Linux): a zoom != 100% lo StretchBlit "logico"
        # (dest in coordinate logiche, lasciando che sia il DC a scalarle con
        # UserScale) su wxGTK/Cairo NON è affidabile — a seconda della versione
        # la scala sul rettangolo di destinazione viene ignorata o applicata due
        # volte, e il glifo SMP finisce fuori posto / di dimensione sbagliata
        # (il "pasticcio" segnalato quando si cambia lo zoom). Per l'anteprima
        # live passiamo quindi device_res=True: il blit avviene in coordinate
        # DEVICE con UserScale azzerato solo attorno alla StretchBlit (nessun
        # GraphicsContext coinvolto → la matrice cairo non viene toccata), così
        # il risultato è corretto a QUALSIASI zoom, indipendentemente da come
        # wxGTK interpreti la scala nel blit.
        # Su wxMSW/macOS il GC in-place funziona ed è nitido a ogni zoom: lo
        # teniamo per non cambiare un comportamento già corretto lì.
        if wx.Platform == '__WXGTK__':
            self._DrawTextSMP_bitmap(s, x, y, device_res=True)
            return

        scale = getattr(self, 'pen_scale', 1.0)
        old_sx, old_sy = self.dc.GetUserScale()
        try:
            self.dc.SetUserScale(1.0, 1.0)
            gc = wx.GraphicsContext.Create(self.dc)
            if gc is None:
                raise RuntimeError("GraphicsContext non disponibile sul DC")
            gc.SetFont(self._smp_gc_font(gc, self.dc.GetFont(), self.dc.GetTextForeground()))
            gc.DrawText(s, x * scale, y * scale)
            return
        except Exception:
            pass
        finally:
            self.dc.SetUserScale(old_sx, old_sy)
        # Rete di sicurezza: se il GC diretto non è disponibile, usa la bitmap.
        self._DrawTextSMP_bitmap(s, x, y)

    # Cache condivise per la rasterizzazione FreeType/Pillow dei glifi SMP.
    #   _smp_pil_font_cache: {px: ImageFont}          (font per dimensione)
    #   _smp_pil_cache:      {(s, px, (r,g,b)): Image} (glifo RGBA renderizzato)
    #   _smp_ink_cache:      {s: (alto, basso) del disegno nel riquadro}
    _smp_pil_font_cache = {}
    _smp_pil_cache = {}
    _smp_ink_cache = {}

    def _smp_pil_font(self, px: int):
        """ImageFont FreeType per FreeSerif.ttf alla dimensione *px* (pixel).

        FreeType legge il file font direttamente, senza passare dal font-matching
        di GDI/GDI+ (che su Windows ignora i font privati). Ritorna None se Pillow
        o il file font non sono disponibili → il chiamante ripiega su GDI+.
        Il risultato è in cache per dimensione.
        """
        cache = SongDecorator._smp_pil_font_cache
        if px in cache:
            return cache[px]
        font = None
        try:
            from PIL import ImageFont
            # Path confermato: template/fonts/FreeSerif.ttf. Provo qualche
            # candidato e uso il primo che carica, così un layout diverso nei
            # pacchetti (AppImage/.deb) non rompe il caricamento.
            for rel in ('templates/fonts/FreeSerif.ttf',
                        'template/fonts/FreeSerif.ttf',
                        'fonts/FreeSerif.ttf'):
                try:
                    font = ImageFont.truetype(_glb.AddPath(rel), px)
                    break
                except Exception:
                    continue
        except Exception:
            font = None
        cache[px] = font
        return font

    def _SmpInk(self, s: str):
        """(alto, basso) del disegno dei simboli di *s*, come frazioni (0..1)
        dell'altezza del loro riquadro. Se Pillow o il font non ci sono ripiega
        su riquadro pieno sopra la linea di base di FreeSerif."""
        cache = SongDecorator._smp_ink_cache
        if s not in cache:
            ink = (0.0, 0.75)
            font = self._smp_pil_font(200)
            if font is not None:
                try:
                    # Si misurano i pixel disegnati: font.getbbox comprende
                    # sempre anche la linea di base, quindi pure del vuoto
                    from PIL import Image, ImageDraw
                    tot = float(sum(font.getmetrics()))
                    img = Image.new('L', (int(font.getlength(s)) + 200, int(tot)), 0)
                    ImageDraw.Draw(img).text((100, 0), s, font=font, fill=255)
                    box = img.getbbox()
                    if box:
                        ink = (max(0.0, box[1] / tot), min(1.0, box[3] / tot))
                except Exception:
                    pass
            cache[s] = ink
        return cache[s]

    def _render_smp_bitmap(self, s: str, px: int, color, bg, transparent=False):
        """Rasterizza *s* (glifo/i SMP) da FreeSerif.ttf con FreeType/Pillow e
        ritorna (wx.Bitmap 24bit, w, h) già composto sullo sfondo *bg*.

        Perché non lasciarlo a GDI+: la FreeSerif del progetto è un font privato
        e su Windows GDI+ non lo risolve in fase di stampa → .notdef → glifo
        assente sul foglio. Qui rasterizziamo noi dal .ttf: identico su Windows e
        Linux, e la stampante riceve solo pixel (come le icone di tempo PNG).

        Il glifo RGBA (colore + alpha) è in cache per (s, px, colore); la
        composizione su *bg* — che varia poco ed è economica — è rifatta a ogni
        chiamata così un cambio di colore pagina non invalida la cache del glifo.

        Ritorna None se Pillow/il font non sono disponibili.
        """
        font = self._smp_pil_font(px)
        if font is None:
            return None
        try:
            from PIL import Image, ImageDraw
            r, g, b = color.Red(), color.Green(), color.Blue()
            key = (s, px, (r, g, b))
            glyph = SongDecorator._smp_pil_cache.get(key)
            if glyph is None:
                ascent, descent = font.getmetrics()
                try:
                    adv = int(round(font.getlength(s)))
                except Exception:
                    adv = 0
                bbox = font.getbbox(s)            # (l, t, r, b)
                gw = max(1, adv, int(bbox[2]))
                gh = max(1, ascent + descent)
                glyph = Image.new('RGBA', (gw, gh), (r, g, b, 0))
                draw = ImageDraw.Draw(glyph)
                # Anchor top-left (default di Pillow): il top del glifo cade a
                # y=0, coerente con DC.DrawText che posiziona dal suo angolo
                # alto-sinistro → il glifo si allinea al resto del testo.
                draw.text((0, 0), s, font=font, fill=(r, g, b, 255))
                SongDecorator._smp_pil_cache[key] = glyph
            w, h = glyph.size
            # Composita su sfondo opaco: la stampa Windows non gestisce l'alpha,
            # quindi consegniamo un bitmap 24 bit già appiattito su *bg*.
            if transparent:
                # Sfondo TRASPARENTE (stampa / anteprima di stampa): niente
                # rettangolo bianco attorno al glifo. Il PrinterDC non gestisce
                # l'alpha, ma gestisce la MASCHERA: i pixel del glifo hanno
                # sempre il colore pieno del testo, quelli con alpha bassa
                # diventano il colore-chiave della maschera (non disegnati).
                key = (255, 0, 255)
                if (r, g, b) == key:
                    key = (0, 255, 0)
                alpha = glyph.getchannel('A').tobytes()
                rgb = bytearray(w * h * 3)
                for i, av in enumerate(alpha):
                    j = i * 3
                    if av >= 96:
                        rgb[j] = r; rgb[j + 1] = g; rgb[j + 2] = b
                    else:
                        rgb[j] = key[0]; rgb[j + 1] = key[1]; rgb[j + 2] = key[2]
                wx_img = wx.Image(w, h)
                wx_img.SetData(bytes(rgb))
                wx_img.SetMaskColour(key[0], key[1], key[2])
                return wx.Bitmap(wx_img), w, h
            flat = Image.new('RGB', (w, h), (bg.Red(), bg.Green(), bg.Blue()))
            flat.paste(glyph, (0, 0), glyph)      # usa l'alpha del glifo da maschera
            wx_img = wx.Image(w, h)
            wx_img.SetData(flat.tobytes())
            return wx.Bitmap(wx_img), w, h
        except Exception:
            return None

    def _screen_content_scale(self):
        """Fattore di scala HiDPI del DC di destinazione (1.0 se non HiDPI o non
        interrogabile). Su wxGTK/Wayland un monitor a 150/200% restituisce >1:
        serve a rasterizzare la sorgente SMP abbastanza grande da non risultare
        sgranata dopo l'upscale del backend. Interrogato in modo difensivo perché
        GetContentScaleFactor non è esposto da tutte le versioni/tipi di DC; in
        caso di dubbio torna 1.0 e il pavimento ss=2 dell'anteprima copre comunque
        lo scarto di risoluzione."""
        dc = getattr(self, 'dc', None)
        if dc is None:
            return 1.0
        getf = getattr(dc, 'GetContentScaleFactor', None)
        if callable(getf):
            try:
                v = float(getf())
                if v and v > 0:
                    return v
            except Exception:
                pass
        return 1.0

    # Sovracampionamento del glifo SMP in anteprima (SOLO wxGTK/Linux). Valore
    # utente 1..4 salvato in wx.Config da MyPreferencesDialog; è il fattore
    # MINIMO di sovracampionamento della sorgente (1 = nessuno → possibile
    # sgranatura, 3 = consigliato/default, 4 = massimo). Stesso path/chiave usati
    # da Preferences._Save/_LoadSmpOversample.
    _SMP_OVERSAMPLE_CFG_PATH = '/Rendering'
    _SMP_OVERSAMPLE_CFG_KEY  = 'smp_oversample'
    _SMP_OVERSAMPLE_DEFAULT  = 3
    _SMP_OVERSAMPLE_MIN      = 1
    _SMP_OVERSAMPLE_MAX      = 4

    def _read_chord_arrow_prefs(self):
        """(percentuale dimensione, {'up': colore|None, 'down': colore|None})."""
        pct, cols = 90, {'up': None, 'down': None}
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath('/Rendering')
                pct = max(30, min(150, cfg.ReadInt('chord_arrow_size_pct', 90)))
                legacy = cfg.Read('chord_arrow_colour', '').strip()
                for k, key in (('up', 'chord_arrow_up_colour'), ('down', 'chord_arrow_down_colour')):
                    h = cfg.Read(key, '').strip() if cfg.HasEntry(key) else legacy
                    if h:
                        c = wx.Colour(h)
                        cols[k] = c if c.IsOk() else None
            finally:
                cfg.SetPath(old)
        except Exception:
            pass
        return pct, cols

    def _read_chord_arrow_show(self):
        """{'up': bool, 'down': bool}: visibilita' delle frecce ^ e v (unica voce), scelta
        dal menu Visualizza (wx.Config /Rendering). Default: entrambe visibili."""
        show = {'up': True, 'down': True}
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath('/Rendering')
                v = cfg.ReadBool('show_arrows', True)
                show['up'] = show['down'] = v
            finally:
                cfg.SetPath(old)
        except Exception:
            pass
        return show

    def _read_time_hide_line(self):
        """True se {time: N/M} va disegnato senza la lineetta tra i due numeri
        (finestra Inserisci -> Tempo; wx.Config /Rendering). Default: True."""
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath('/Rendering')
                return cfg.ReadBool('time_hide_line', True)
            finally:
                cfg.SetPath(old)
        except Exception:
            return True

    def _read_chord_arrow_pos(self):
        """Posizione della freccia di direzione: 'chord' (accanto al nome
        dell'accordo, come sempre) oppure 'beats' (accanto al numero dei
        battiti di {beats_time}). Riletta a ogni render come le altre
        impostazioni della freccia, cosi' il cambio in Opzioni e' immediato."""
        pos = 'chord'
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath('/Rendering')
                v = (cfg.Read('chord_arrow_pos', 'chord') or '').strip()
                if v in ('chord', 'beats'):
                    pos = v
            finally:
                cfg.SetPath(old)
        except Exception:
            pass
        return pos

    def _read_chord_suffix_style(self):
        """'full' (DO7 a grandezza intera, default) oppure 'super' (suffisso
        piccolo in apice): Opzioni -> Formattazione (wx.Config /Rendering)."""
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath('/Rendering')
                v = (cfg.Read('chord_suffix_style', 'full') or '').strip()
                return v if v in ('full', 'super') else 'full'
            finally:
                cfg.SetPath(old)
        except Exception:
            return 'full'

    def _read_chord_sup_pct(self):
        """Grandezza dell'apice, 50-90 % dell'accordo (default 80): Opzioni ->
        Formattazione (wx.Config /Rendering)."""
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath('/Rendering')
                return max(50, min(int(cfg.ReadInt('chord_sup_size_pct', 80)), 90))
            finally:
                cfg.SetPath(old)
        except Exception:
            return 80

    def _read_smp_oversample(self):
        """Pavimento di sovracampionamento SMP scelto dall'utente (1..4).
        Riletto a ogni render (come l'abbassamento) così un cambio in Preferenze
        si riflette subito in anteprima. Ripiega sul default se Config manca."""
        val = self._SMP_OVERSAMPLE_DEFAULT
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath(self._SMP_OVERSAMPLE_CFG_PATH)
                val = cfg.ReadInt(self._SMP_OVERSAMPLE_CFG_KEY,
                                  self._SMP_OVERSAMPLE_DEFAULT)
            finally:
                cfg.SetPath(old)
        except Exception:
            pass
        return max(self._SMP_OVERSAMPLE_MIN, min(int(val), self._SMP_OVERSAMPLE_MAX))

    @staticmethod
    def _mask_rects(data, w, h):
        """Copre i pixel accesi (byte != 0) di una maschera w x h con rettangoli
        (x0, y0, x1, y1), estremi x1/y1 esclusi. I tratti orizzontali uguali su
        righe consecutive diventano un solo rettangolo."""
        rects = []
        live = {}                    # {(x0, x1): riga di partenza}
        for y in range(h + 1):
            runs = set()
            if y < h:
                row = data[y * w:(y + 1) * w]
                x = row.find(1)
                while x >= 0:
                    end = row.find(0, x)
                    if end < 0:
                        end = w
                    runs.add((x, end))
                    x = row.find(1, end)
            for k in [k for k in live if k not in runs]:
                rects.append((k[0], live.pop(k), k[1], y))
            for k in runs:
                live.setdefault(k, y)
        return rects

    def _DrawTextSMP_rects(self, s: str, x, y):
        """Stampa su carta da Windows: disegna i simboli come rettangolini
        pieni alla risoluzione della stampante, senza alcuna bitmap.

        Con StretchBlit + maschera wxMSW rilegge lo sfondo dal DC di
        destinazione, ma una stampante non si puo' rileggere: attorno al
        simbolo usciva un riquadro opaco che copriva la filigrana. Qui si
        toccano solo i punti del simbolo, quindi lo sfondo resta intatto.
        Ritorna False (senza aver disegnato) se Pillow o il font mancano."""
        lw, lh = self._GetTextExtentSMP(s)
        sx, sy = self.dc.GetUserScale()
        sx = sx if sx > 0 else 1.0
        sy = sy if sy > 0 else 1.0
        dw = max(1, int(round(max(1, int(lw)) * sx)))
        dh = max(1, int(round(max(1, int(lh)) * sy)))
        try:
            from PIL import Image, ImageDraw
            ref = self._smp_pil_font(200)
            if ref is None:
                return False
            # corpo che riempie proprio l'altezza dh in pixel della stampante
            font = self._smp_pil_font(
                max(1, int(round(200.0 * dh / sum(ref.getmetrics())))))
            if font is None:
                return False
            w = max(1, int(round(font.getlength(s))), int(font.getbbox(s)[2]))
            h = max(1, sum(font.getmetrics()))
            img = Image.new('L', (w, h), 0)
            ImageDraw.Draw(img).text((0, 0), s, font=font, fill=255)
            data = img.point([0] * 128 + [1] * 128).tobytes()
            rects = self._mask_rects(data, w, h)
        except Exception:
            return False
        ox, oy = int(round(x * sx)), int(round(y * sy))
        fx, fy = dw / float(w), dh / float(h)
        old_pen, old_brush = self.dc.GetPen(), self.dc.GetBrush()
        self.dc.SetUserScale(1.0, 1.0)
        try:
            self.dc.SetPen(wx.TRANSPARENT_PEN)
            self.dc.SetBrush(wx.Brush(self.dc.GetTextForeground()))
            for x0, y0, x1, y1 in rects:
                l, t = int(round(x0 * fx)), int(round(y0 * fy))
                r, b = int(round(x1 * fx)), int(round(y1 * fy))
                self.dc.DrawRectangle(ox + l, oy + t,
                                      max(1, r - l), max(1, b - t))
        finally:
            self.dc.SetUserScale(sx, sy)
            if old_pen.IsOk():
                self.dc.SetPen(old_pen)
            if old_brush.IsOk():
                self.dc.SetBrush(old_brush)
        return True

    def _DrawTextSMP_bitmap(self, s: str, x: int, y: int, device_res=None):
        """Rasterizza il glifo SMP su una bitmap e la blitta sul DC corrente.
        Usato per la stampa, l'anteprima di stampa e, su wxGTK, anche per
        l'anteprima live (vedi _DrawTextSMP).

        La bitmap è a 24 bit (niente alpha): un tentativo con bitmap a 32 bit
        risultava trasparente sul PrinterDC di Windows (il glifo «non appariva»).
        Lo sfondo è riempito col colore di pagina, come la pre-composizione delle
        icone di tempo.

        Blit UNICO per tutti i casi: la sorgente è renderizzata a risoluzione
        DEVICE (pt*scale, nitida) e posata con StretchBlit in un rettangolo di
        destinazione in coordinate LOGICHE (la dimensione del glifo dal layout).
        È il DC a scalare dest→device: così il glifo segue la dimensione del
        testo (quindi {textsize:N}) su carta come in anteprima, resta nitido, e
        non serve toccare UserScale (azzerarlo nascondeva il glifo in anteprima).

        `device_res` sceglie il ramo di blit finale:
        • None/False (stampa, anteprima di stampa, rete di sicurezza): dest in
          coordinate LOGICHE → il DC scala con UserScale, così il glifo segue
          {textsize:N} sul foglio.
        • True (anteprima live wxGTK): dest in coordinate DEVICE con UserScale
          azzerato solo attorno alla StretchBlit → il glifo è corretto a ogni
          zoom anche dove wxGTK non onora la scala nel blit (vedi _DrawTextSMP).
        """
        scale = getattr(self, 'pen_scale', 1.0)
        base_font = self.dc.GetFont()
        color = self.dc.GetTextForeground()

        # In ENTRAMBI i casi la sorgente è renderizzata a risoluzione DEVICE
        # (pt*scale): così resta nitida sia su carta sia in anteprima.
        #
        # FIX Linux — glifo SMP sgranato in anteprima
        # ───────────────────────────────────────────
        # Su wxMSW/macOS l'anteprima disegna il glifo SMP come VETTORE
        # (GraphicsContext in-place, vedi _DrawTextSMP): sempre nitido. Su wxGTK
        # invece passiamo per questa bitmap (device_res=True) e la StretchBlit la
        # deposita in un rettangolo di destinazione la cui impronta FISICA è più
        # grande dei pixel della sorgente, per due motivi che si sommano:
        #   1) Pillow/FreeType rasterizza a `pt` PIXEL (~72 dpi), mentre il DC
        #      dimensiona il testo in unità logiche ~96 dpi → la destinazione è
        #      ~1.3× la sorgente anche a zoom 100% su monitor normale;
        #   2) su HiDPI (KDE/Wayland a 150/200%) il backing store ha
        #      content-scale× pixel fisici in più, che il blit deve ancora
        #      risalire.
        # In entrambi i casi la sorgente viene INGRANDITA dal blit → sgranatura.
        # Rimedio: sovracampioniamo SOLO la sorgente dell'anteprima (il rettangolo
        # di destinazione — quindi dimensione e posizione — resta identico): la
        # rasterizziamo a `pt*ss` e lasciamo che StretchBlit la RIDUCA sull'impronta
        # fisica reale → nitida. `ss` è un PAVIMENTO scelto dall'utente in
        # Preferenze (simbolo SMP, solo Linux; default 3): copre lo scarto 72/96
        # dpi ed è alzato dall'HiDPI quando serve. Il cap evita bitmap enormi.
        # Stampa e anteprima di stampa (device_res falso) NON sono toccate.
        ss = 1.0
        if device_res:
            floor = float(getattr(self, 'smp_oversample', self._SMP_OVERSAMPLE_DEFAULT))
            ss = max(floor, self._screen_content_scale())
            ss = min(ss, float(self._SMP_OVERSAMPLE_MAX))
        pt = max(1, int(round(base_font.GetPointSize() * scale * ss)))

        bg = getattr(self, 'bgColour', None) or wx.WHITE

        # ── Sorgente PRIMARIA: rasterizzazione da FreeSerif.ttf con FreeType ──
        # Il glifo SMP viene dalla FreeSerif bundled del progetto. Su Windows
        # GDI+ NON vede i font privati (aggiunti a runtime con AddFontResourceEx):
        # in stampa il match FreeSerif fallisce, disegna .notdef e sul foglio il
        # glifo sparisce. FreeType (via Pillow) legge il .ttf direttamente dal
        # file, in-process, indipendente da GDI/GDI+/driver — come le icone di
        # tempo (PNG): la stampante riceve solo pixel controllati da noi.
        _pil = self._render_smp_bitmap(s, pt, color, bg, transparent=not device_res)
        if _pil is not None:
            bmp, w, h = _pil
        else:
            # ── Fallback: percorso storico GDI+ (se Pillow/il font mancano) ──
            tw, th = self._smp_measure_device(s, pt, color)
            w = max(1, int(tw + 0.999))
            h = max(1, int(th + 0.999))
            bmp = wx.Bitmap(w, h, 24)   # 24 bit: niente alpha → sempre visibile
            mdc = wx.MemoryDC(bmp)
            mdc.SetBackground(wx.Brush(bg))
            mdc.Clear()
            gc = wx.GraphicsContext.Create(mdc)
            if gc is None:
                mdc.SelectObject(wx.NullBitmap)
                self.dc.DrawText(s, int(x), int(round(y)))
                return
            gc.SetFont(self._smp_gc_font_at(gc, pt, color))
            gc.DrawText(s, 0, 0)
            # GDI+ trasferisce sul DIB solo al flush/distruzione del GC: va
            # eliminato PRIMA di deselezionare il bitmap e di blittarlo, altrimenti
            # il glifo resta nel Graphics non-flushato e il bitmap è vuoto.
            gc.Flush()
            del gc
            mdc.SelectObject(wx.NullBitmap)
            del mdc

        # Blit UNIFICATO (stampa reale, PDF e anteprima di stampa):
        # StretchBlit della sorgente ad alta risoluzione (device-res) in un
        # rettangolo di destinazione in coordinate LOGICHE della dimensione del
        # glifo (lw, lh dallo stesso _GetTextExtentSMP usato dal layout). È il DC
        # a scalare dest→device con la propria trasformazione.
        #   • Resta NITIDO: la sorgente è a risoluzione device, StretchBlit la
        #     ricampiona ~1:1 sul footprint device del glifo.
        #   • Traccia la DIMENSIONE: dest in unità logiche ∝ textsize → il DC lo
        #     scala come il resto del testo. Il vecchio DrawBitmap a coordinate
        #     device (blit 1:1 in pixel nativi) NON seguiva textsize su carta:
        #     il glifo restava della stessa dimensione a ogni {textsize:N}.
        #   • Non tocca UserScale, così vale identico anche in anteprima (dove
        #     azzerarlo nascondeva il glifo).
        lw, lh = self._GetTextExtentSMP(s)
        lw = max(1, int(lw))
        lh = max(1, int(lh))
        src = wx.MemoryDC(bmp)
        try:
            if device_res:
                # ── Anteprima live wxGTK: blit in coordinate DEVICE ──
                # Convertiamo noi la destinazione logica (x, y, lw, lh) in pixel
                # device usando l'UserScale corrente, poi azzeriamo UserScale
                # SOLO attorno alla StretchBlit. Con scala 1.0 il DC non ri-scala
                # il rettangolo di destinazione (la DeviceOrigin — scroll+margine
                # — resta invariata e viene comunque applicata), quindi:
                #   • se wxGTK IGNORA la scala nel blit → corretto (già in device);
                #   • se la applica DUE volte → non accade più (scala = 1.0);
                #   • se la applica una volta sola → corretto.
                # In tutti i casi il glifo, renderizzato a risoluzione device
                # (w×h), viene posato ~1:1 sul suo footprint device (dw×dh) alla
                # posizione giusta, nitido e nel punto esatto a ogni zoom.
                # Nessun GraphicsContext sul DC a schermo → la matrice cairo
                # condivisa non viene toccata: il testo disegnato DOPO il glifo
                # non risulta più deformato.
                old_sx, old_sy = self.dc.GetUserScale()
                dx = int(round(x * old_sx))
                dy = int(round(y * old_sy))
                dw = max(1, int(round(lw * old_sx)))
                dh = max(1, int(round(lh * old_sy)))
                # La bitmap e' opaca: si salta la fascia vuota sopra il disegno,
                # che puo' sovrapporsi agli accordi (vedi LayoutComposeLine).
                blank = self._SmpInk(s)[0]
                skip = min(int(dh * blank), dh - 1)
                sskip = min(int(round(h * skip / float(dh))), h - 1)
                self.dc.SetUserScale(1.0, 1.0)
                try:
                    self.dc.StretchBlit(dx, dy + skip, dw, dh - skip,
                                        src, 0, sskip, w, h - sskip)
                finally:
                    self.dc.SetUserScale(old_sx, old_sy)
            else:
                # Percorso stampa / anteprima di stampa: dest in coordinate
                # LOGICHE, lasciando che sia il PrinterDC (UserScale tipicamente
                # 1.0) a scalare → il glifo segue {textsize:N} sul foglio.
                self.dc.StretchBlit(int(x), int(round(y)), lw, lh, src, 0, 0, w, h,
                                    wx.COPY, True)   # useMask: sfondo trasparente
        finally:
            src.SelectObject(wx.NullBitmap)

    def PostDrawText(self, text, tx, ty):
        # tx, ty: coordinates of top-left corner of drawable area
        if text.type == SongText.title:
            self.dc.SetPen(wx.Pen(text.color, max(1, round(self.titleLineWidth / self.pen_scale)))) #stabilisce spessore linea titolo
            x1 = int(tx + text.marginLeft)
            x2 = int(tx + text.marginLeft + text.w)
            y = int(ty + text.marginTop + text.h)
            self.dc.DrawLine(x1, y, x2, y)
        if getattr(text, 'is_box', False):
            padding = self._BOX_PAD
            x = int(tx + text.marginLeft) - padding
            y = int(ty + text.marginTop) - padding
            w = int(text.w) + padding * 2
            h = int(text.h) + padding * 2
            self.dc.SetPen(wx.Pen(text.color, max(1, int(1 / self.pen_scale))))
            self.dc.SetBrush(wx.TRANSPARENT_BRUSH)
            self.dc.DrawRectangle(x, y, w, h)
        arrow = getattr(text, 'arrow', '')
        if self._ArrowShown(arrow) and hasattr(text, 'arrow_w'):
            col = (getattr(self, 'chord_arrow_colours', None) or {}).get(arrow) or text.color
            aw, ah = text.arrow_w, text.arrow_h
            x0 = int(tx + text.marginLeft + text.arrow_off)
            top = int(ty + text.marginTop + (text.h - ah) // 2)
            self._DrawArrowGlyph(arrow, col, x0, top, aw, ah)

    def _draw_chord_arrow_bitmap(self, arrow, col, x0, top, aw, ah):
        """Disegna la freccia come bitmap anti-aliased a risoluzione device.
        True se ha disegnato, False per usare il ripiego a tratti."""
        try:
            sx, sy = self.dc.GetUserScale()
            dw = max(4, int(round(aw * sx)))
            dh = max(4, int(round(ah * sy)))
            rgb = (col.Red(), col.Green(), col.Blue())
            icon = render_icon(arrow, dw, dh, rgb)
            if icon is None:
                return False
            w, h, rgbb, alpha = icon
            img = wx.Image(w, h)
            img.SetData(rgbb)
            img.SetAlpha(alpha)
            bmp = wx.Bitmap(img)
            dx = int(round(x0 * sx))
            dy = int(round(top * sy))
            self.dc.SetUserScale(1.0, 1.0)
            try:
                self.dc.DrawBitmap(bmp, dx, dy, True)
            finally:
                self.dc.SetUserScale(sx, sy)
            return True
        except Exception:
            try:
                self.dc.SetUserScale(sx, sy)
            except Exception:
                pass
            return False

    def PostDrawLine(self, line, lx, ly):
        # lx, ly: coordinates of top-left corner of drawable area
        # ── Note ({voicing: ...}) e numero/puntini battiti ({beats_time: ...})
        # sopra ogni accordo: le note subito sopra il nome, i battiti sopra le note
        _show_beats = getattr(self, 'showDurationBeats', True)
        _show_voic = getattr(self, 'showVoicing', True)
        if not (_show_beats or _show_voic):
            return

        # Costruisce la sequenza completa dei box della riga in ordine di x
        all_boxes = sorted(line.boxes, key=lambda t: t.x)

        for text in all_boxes:
            if text.type != SongText.chord:
                continue
            beats = getattr(text, 'duration_beats', 0) if _show_beats else 0
            voic = getattr(text, 'voicing', None) if _show_voic else None
            if beats < 1 and not voic:
                continue

            chord_left = int(lx + line.marginLeft + text.x + text.marginLeft)
            chord_top  = int(ly + line.marginTop + text.y + text.marginTop)

            beats_top = chord_top
            if voic:
                beats_top = chord_top - self._DrawVoicing(
                    voic, chord_left, int(text.w), chord_top, text.font)

            if beats >= 1:
                self._DrawBeatsApex(beats, chord_left, int(text.w), beats_top, text.font,
                                    arrow=(getattr(text, 'arrow', '')
                                           if self._ArrowOnBeats(text) else ''))

            # Ripristina font e colore
            self.dc.SetFont(text.font)
            self.dc.SetTextForeground(text.color)


    def PostDrawBlock(self, block, bx, by):
        # bx, by: coordinates of top-left corner of drawable area
        # ── Tabella griglia accordi (modalità 'table') ────────────────
        # La griglia è già stata disegnata interamente da _DrawGridBox
        # (chiamato da DrawBoxes per i SongGridBox). PostDrawBlock gestisce
        # solo i SongBlock ordinari: se is_grid è True usciamo subito per
        # evitare un secondo rendering sovrapposto.
        if getattr(block, 'is_grid', False):
            return
        
    def PostDrawSong(self, song):
        current_extra_h = 0
        self._klavier_extra_w = 0  # larghezza aggiuntiva oltre il testo (usata da Draw())
        # Larghezza utile disponibile per il klavier (da marginLeft alla fine del testo)
        content_w = song.GetTotalWidth() - int(song.marginLeft)

        if self.showKlavier:
            klavier_list = getattr(song, 'klavier_list', [])
            if klavier_list:
                start_x = int(song.marginLeft)
                start_y = int(song.marginTop + song.h) + 10
                base_font = song.format.wxFont
                h, used_w = draw_klavier_section(
                    self.dc, klavier_list, start_x, start_y,
                    base_font, self.pen_scale, self.notation,
                    self.klavierHighlightColor,
                    finger_num_color=self.fingerNumColor,
                    content_w=content_w,
                    start_note=start_note_to_semitone(self.klavierStartNote),
                    # Frecce di direzione (^ / v) accanto al nome accordo:
                    # stessi colori, dimensione e modalità di disegno
                    # delle frecce degli accordi nel testo.
                    arrow_colours=getattr(self, 'chord_arrow_colours', None),
                    arrow_pct=getattr(self, 'chord_arrow_pct', 90),
                    arrow_bitmap=not getattr(self, 'smp_via_bitmap', False),
                )
                current_extra_h += h + 20
                # Se il klavier è più largo del testo, memorizza la larghezza extra
                klavier_total_w = start_x + used_w
                if klavier_total_w > song.GetTotalWidth():
                    self._klavier_extra_w = klavier_total_w - song.GetTotalWidth()

        if self.showGuitarDiagrams:
            define_list = getattr(song, 'define_list', [])
            if define_list:
                start_x = int(song.marginLeft)
                start_y = int(song.marginTop + song.h + current_extra_h) + 10
                base_font = song.format.wxFont
                h = draw_guitar_diagram_section(
                    self.dc, define_list, start_x, start_y,
                    base_font, self.pen_scale,
                    self.klavierHighlightColor
                )
                current_extra_h += h + 20

        if current_extra_h:
            song.h += current_extra_h
        
    def DrawBoxes(self):
        if self.s.drawWholeSong:
            self.PreDrawSong(self.s)
            firstBlock = False
        else:
            firstBlock = True

        # Disegna linee di separazione tra colonne (solo in modalità anteprima intera, non in export)
        if self.s.drawWholeSong and getattr(self.s, 'columns', 1) > 1 and not self.exportMode and self.showColumnBreakLines:
            col_w   = getattr(self.s, '_col_w', 0)
            col_gap = getattr(self.s, '_col_gap', 20)
            n_cols  = getattr(self.s, '_num_cols_used', 1)
            song_h  = self.s.GetTotalHeight()
            # L'etichetta sta sopra la prima riga delle colonne, come quella di
            # «interruzione di pagina»: se il primo accordo di una colonna ha i
            # numeri dei battiti ({beats_time}) che sporgono sopra il blocco,
            # sale sopra di essi, cosi' non li copre e non viene tagliata.
            lbl_y = int(self.s.marginTop) - 6
            for _b in self.s.boxes:
                if (isinstance(_b, SongBlock) and getattr(_b, 'drawBlock', False)
                        and _b.y == 0):
                    _by = self.s.marginTop + _b.y - self.firstBlockOffsetY
                    _bt = self._BlockBeatsTop(_b, _by)
                    if _bt is not None:
                        lbl_y = min(lbl_y, int(_bt) - 3)
            lbl_y = max(0, lbl_y)
            self.dc.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_ITALIC,
                                    wx.FONTWEIGHT_NORMAL, False, "Arial"))
            lbl = "———  interruzione di colonna  ———"
            lw, lh = self.dc.GetTextExtent(lbl)
            # Se non c'e' spazio sopra la banda dei battiti (l'etichetta toccherebbe
            # il bordo alto e starebbe sulla stessa riga dei numeri), la si sposta
            # tutta a SINISTRA della linea di separazione: cosi' non attraversa i
            # numeri dei battiti del primo accordo della colonna di destra.
            lbl_no_room = (lbl_y - lh) < 0
            lbl_ty = max(0, lbl_y - lh)
            for ci in range(1, n_cols):
                sep_x = int(self.s.marginLeft + ci * (col_w + col_gap) - col_gap // 2)
                sep_y1 = lbl_ty + lh
                sep_y2 = int(self.s.marginTop + song_h)
                pen = wx.Pen(wx.Colour(100, 100, 220), 1, wx.PENSTYLE_SHORT_DASH)
                self.dc.SetPen(pen)
                self.dc.DrawLine(sep_x, sep_y1, sep_x, sep_y2)
                # Etichetta
                self.dc.SetFont(wx.Font(7, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_ITALIC,
                                        wx.FONTWEIGHT_NORMAL, False, "Arial"))
                self.dc.SetTextForeground(wx.Colour(100, 100, 220))
                self.dc.SetBackgroundMode(wx.TRANSPARENT)
                lbl_x = (sep_x - lw - 4) if lbl_no_room else (sep_x - lw // 2)
                self.dc.DrawText(lbl, lbl_x, lbl_ty)
                self.dc.SetTextForeground(wx.BLACK)

        for block in self.s.boxes:
            # --- Gestione SongImageBox ---
            if isinstance(block, SongImageBox):
                if not self.s.drawWholeSong:
                    continue  # le immagini si disegnano solo in modalita' intera
                self._DrawImageBox(block)
                continue

            # --- Gestione SongGridBox ---
            if isinstance(block, SongGridBox):
                if not self.s.drawWholeSong:
                    continue
                self._DrawGridBox(block)
                continue

            block: SongBlock
            if block.drawBlock:
                if firstBlock:
                    firstBlock = False
                    self.firstBlockOffsetY = self.s.marginTop + block.y
                bx = self.s.marginLeft + block.x
                by = self.s.marginTop + block.y - self.firstBlockOffsetY
                # Maschera temporaneamente i flag di interruzione se la visualizzazione è disabilitata
                saved_page  = block.__dict__.get('pageBreakBefore', False)
                saved_col   = block.__dict__.get('columnBreakBefore', False)
                if not (self.exportMode is False and self.showPageBreakLines):
                    block.pageBreakBefore = False
                if not (self.exportMode is False and self.showColumnBreakLines):
                    block.columnBreakBefore = False
                self.PreDrawBlock(block, bx, by)
                self._DrawBlockTimeSig(block, bx, by)
                block.pageBreakBefore   = saved_page
                block.columnBreakBefore = saved_col
                for line in block.boxes:
                    lx = bx + block.marginLeft + line.x
                    ly = by + block.marginTop + line.y
                    self.PreDrawLine(line, lx, ly)
                    for text in line.boxes:
                        tx = lx + line.marginLeft + text.x
                        ty = ly + line.marginTop + text.y
                        self.PreDrawText(text, tx, ty)
                        self.DrawText(text, tx, ty)
                        self.PostDrawText(text, tx, ty)
                    self.PostDrawLine(line, lx, ly)
                self.lastBlockOffsetY = by + block.GetTotalHeight()
                self.PostDrawBlock(block, bx, by)
        if self.s.drawWholeSong:
            self.PostDrawSong(self.s)
        
    def _DrawImageError(self, imgbox, msg):
        """Riquadro tratteggiato con il motivo, al posto di un'immagine
        che non si e' potuta caricare/disegnare."""
        try:
            fw, fh = imgbox._final_w, imgbox._final_h
            avail = self.s.GetTotalWidth() - self.s.marginLeft - self.s.marginRight
            if imgbox.align == 'left':
                bx = int(self.s.marginLeft)
            elif imgbox.align == 'right':
                bx = int(self.s.marginLeft + max(0, avail - fw))
            else:
                bx = int(self.s.marginLeft + max(0, (avail - fw) // 2))
            by = int(self.s.marginTop + imgbox.y)
            imgbox._draw_rect = (bx, by, fw, fh)
            self.dc.SetPen(wx.Pen(wx.Colour(200, 0, 0), 1, wx.PENSTYLE_SHORT_DASH))
            self.dc.SetBrush(wx.TRANSPARENT_BRUSH)
            self.dc.DrawRectangle(bx, by, fw, fh)
            self.dc.SetFont(wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL,
                                    wx.FONTWEIGHT_NORMAL))
            self.dc.SetTextForeground(wx.Colour(200, 0, 0))
            self.dc.DrawText(msg[:70], bx + 4, by + 4)
            if len(msg) > 70:
                self.dc.DrawText(msg[70:140], bx + 4, by + 20)
            self.dc.SetTextForeground(wx.BLACK)
        except Exception:
            pass

    def _VectorTarget(self):
        """True se il DC corrente e' una stampa o un'esportazione vettoriale
        (a schermo il disegno sfumato della bitmap rende meglio)."""
        if getattr(self, 'vector_music', False):      # stampa su carta
            return True
        dc = self.dc
        return (getattr(dc, 'is_vector', False)       # PDF
                or isinstance(dc, (wx.SVGFileDC, getattr(wx, 'PostScriptDC', wx.SVGFileDC)))
                or type(dc).__name__ == 'MetafileDC')

    def _ImageLeft(self, imgbox, final_w):
        """Ascissa dell'immagine secondo allineamento e larghezza disponibile."""
        available_w = self.s.GetTotalWidth() - self.s.marginLeft - self.s.marginRight
        if imgbox.align == 'left':
            return int(self.s.marginLeft)
        if imgbox.align == 'right':
            return int(self.s.marginLeft + max(0, available_w - final_w))
        return int(self.s.marginLeft + max(0, (available_w - final_w) // 2))

    def _DrawKeySigVector(self, svg, x, y, w, h, color=None):
        """Armatura di chiave (o simbolo del tempo) disegnata a poligoni (nessuna bitmap)."""
        vw, vh, shapes = KeySignature.outlines(svg)
        fine = 20    # il DC accetta coordinate intere: si disegna ingrandito
        sx, sy = self.dc.GetUserScale()
        self.dc.SetUserScale(sx / fine, sy / fine)
        try:
            self.dc.SetPen(wx.TRANSPARENT_PEN)
            self.dc.SetBrush(wx.Brush(color) if color else wx.BLACK_BRUSH)
            fx, fy = w * fine / vw, h * fine / vh
            for contours in shapes:
                # Un solo poligono per forma: ogni contorno torna al punto di
                # partenza del primo, cosi' i buchi restano vuoti
                points = []
                for c in contours:
                    points.extend(c + [c[0]])
                    if points[-1] != contours[0][0]:
                        points.append(contours[0][0])
                self.dc.DrawPolygon(
                    [wx.Point(int(round(x * fine + px * fx)),
                              int(round(y * fine + py * fy)))
                     for px, py in points])
        finally:
            self.dc.SetUserScale(sx, sy)

    def _DrawImageBox(self, imgbox):
        """Disegna una SongImageBox sul DC corrente."""
        if not imgbox.path or not getattr(imgbox, '_final_w', 0) or not getattr(imgbox, '_final_h', 0):
            return
        try:
            final_w = imgbox._final_w
            final_h = imgbox._final_h
            if getattr(imgbox, '_error', None):
                self._DrawImageError(imgbox, imgbox._error)
                return
            _p = imgbox.resolve_path()
            _svg = _read_svg_text(_p)
            _sx = _sy = 1.0
            # A schermo l'immagine resta con il canale alpha (sfondo trasparente:
            # si vede la filigrana sotto). Solo stampa/PDF/anteprima di stampa
            # precompongono l'alpha sul colore di pagina, perche' il PrinterDC
            # non gestisce la trasparenza.
            _keep_alpha = not (self._VectorTarget()
                               or getattr(self, 'smp_via_bitmap', False))
            if (_svg is not None and getattr(imgbox, 'keysig', False)
                    and self._VectorTarget()):
                bx = self._ImageLeft(imgbox, final_w)
                by = int(self.s.marginTop + imgbox.y)
                imgbox._draw_rect = (bx, by, final_w, final_h)
                self._DrawKeySigVector(_svg, bx, by, final_w, final_h)
                return
            if _svg is not None:
                # SVG: rasterizzato alla risoluzione REALE del dispositivo
                # (dimensione logica x scala utente del DC, come le icone del
                # tempo): nitido a ogni zoom, in stampa e in PDF.
                _sx, _sy = self.dc.GetUserScale()
                _sx = _sx if _sx > 0 else 1.0
                _sy = _sy if _sy > 0 else 1.0
                dw = max(1, int(round(final_w * _sx)))
                dh = max(1, int(round(final_h * _sy)))
                _bg0 = getattr(self, 'bgColour', None)
                _ckey = (hash(_svg), dw, dh,
                         (_bg0.Red(), _bg0.Green(), _bg0.Blue()) if _bg0 else None,
                         _keep_alpha)
                _cached = SongDecorator._IMG_SVG_CACHE.get(_ckey)
                if _cached is None:
                    img = _svg_to_wximage(_svg, dw, dh)
                    if img is None or not img.IsOk():
                        self._DrawImageError(
                            imgbox, wx.GetTranslation(u"SVG cannot be drawn: %s") % _SVG_LAST_ERROR[0])
                        return
            else:
                _nolog = wx.LogNull()
                img = wx.Image(_p)
                del _nolog
                if not img.IsOk():
                    return
                img = img.Scale(final_w, final_h, wx.IMAGE_QUALITY_HIGH)
                dw, dh = final_w, final_h

            # Precomponi alpha su sfondo bianco (compatibilita' PrinterDC su Windows)
            if _svg is not None and _cached is not None:
                bmp = _cached          # SVG gia' rasterizzato a questa scala
            elif img.HasAlpha() and not _keep_alpha:
                import array
                _bg = getattr(self, 'bgColour', None)
                _bgr = (_bg.Red(), _bg.Green(), _bg.Blue()) if _bg else (255, 255, 255)
                a = array.array('B', img.GetAlphaBuffer())
                rs = array.array('B', img.GetDataBuffer())
                rb = bytearray(dw * dh * 3)
                for i in range(dw * dh):
                    av = a[i] / 255.0
                    for c in range(3):
                        rb[i * 3 + c] = int(rs[i * 3 + c] * av + _bgr[c] * (1 - av))
                bg_img = wx.Image(dw, dh)
                bg_img.SetData(bytes(rb))
                bmp = wx.Bitmap(bg_img)
            else:
                bmp = wx.Bitmap(img)
            if _svg is not None and _cached is None:
                if len(SongDecorator._IMG_SVG_CACHE) > 8:
                    SongDecorator._IMG_SVG_CACHE.clear()
                SongDecorator._IMG_SVG_CACHE[_ckey] = bmp

            # Calcola x in base ad align e larghezza disponibile
            bx = self._ImageLeft(imgbox, final_w)

            by = int(self.s.marginTop + imgbox.y)
            # Rettangolo realmente disegnato (coordinate renderer): usato
            # dall'hit-test del doppio-click nell'anteprima.
            imgbox._draw_rect = (bx, by, final_w, final_h)
            if _svg is not None:
                # bitmap gia' a risoluzione dispositivo: si disegna con scala
                # utente 1 alla posizione scalata, poi si ripristina la scala.
                self.dc.SetUserScale(1.0, 1.0)
                try:
                    self.dc.DrawBitmap(bmp, int(round(bx * _sx)),
                                       int(round(by * _sy)), _keep_alpha)
                finally:
                    self.dc.SetUserScale(_sx, _sy)
            else:
                self.dc.DrawBitmap(bmp, bx, by, _keep_alpha)

            # Bordo opzionale
            if imgbox.border > 0:
                pen = wx.Pen(wx.BLACK, max(1, int(imgbox.border / self.pen_scale)))
                self.dc.SetPen(pen)
                self.dc.SetBrush(wx.TRANSPARENT_BRUSH)
                self.dc.DrawRectangle(bx, by, final_w, final_h)
        except Exception as _e:
            if getattr(imgbox, '_svg_dbg', True) and _looks_like_svg_ref(imgbox.path):
                self._DrawImageError(imgbox, wx.GetTranslation(u"SVG drawing error: %s") % _e)

    def _DrawGridBox(self, gridbox):
        """Disegna un SongGridBox sul DC corrente.

        Modalità:
            'table' -- cella con bordi wx reali (DrawRectangle)
            'pipe'  -- testo con separatori | allineati
            'plain' -- testo spaziato senza separatori
        """
        if not gridbox.rows or gridbox.w == 0:
            return

        # bx del gridbox allineato al testo dei blocchi normali:
        # i blocchi normali hanno marginLeft = (leftMargin+leftPadding+rightMargin+rightPadding)*baseW
        # Il testo inizia a marginLeft + block.marginLeft.
        # Per il gridbox usiamo lo stesso punto di partenza del testo (senza calcolare baseW qui
        # perché non abbiamo ancora impostato il font) — usiamo gridbox._text_offset se disponibile,
        # altrimenti marginLeft puro (verrà corretto da LayoutComposeGrid se necessario).
        bx = int(self.s.marginLeft + getattr(gridbox, '_text_x_offset', 0) + gridbox.x)
        label_h = getattr(gridbox, '_label_h', 0)
        by = int(self.s.marginTop + gridbox.y) + label_h

        mode = gridbox.display_mode
        font = gridbox.font
        if font is None:
            return

        # Geometria disegnata (coordinate renderer), usata dall'hit-test del
        # doppio-click dell'anteprima (PreviewCanvas._HitTestGrid): rettangolo
        # complessivo (colonna laterale inclusa), x di inizio celle e fascia
        # verticale di ogni riga. Le righe vuote ({row}) hanno altezza spacer.
        _gx0 = int(self.s.marginLeft + gridbox.x)
        _gy0 = int(self.s.marginTop + gridbox.y)
        _g_row_h = getattr(gridbox, 'row_h', getattr(gridbox, 'cell_h', 0))
        _g_spacer_h = getattr(gridbox, 'spacer_h',
                              max(4, getattr(gridbox, 'cell_h', 0) // 2))
        _g_rows = []
        _gy = by
        for _row in gridbox.rows:
            _hh = _g_spacer_h if not _row else _g_row_h
            _g_rows.append((_gy, _gy + _hh))
            _gy += _hh
        gridbox._draw_rect = (_gx0, _gy0, (bx - _gx0) + gridbox.w, gridbox.h)
        gridbox._draw_cells_x = bx
        gridbox._draw_rows = _g_rows
        gridbox._draw_time_rect = None

        old_font = self.dc.GetFont()

        # ── Etichetta stile identico a StandardVerseNumbers (verse) ──
        # Posizione, colori e dimensioni identici a PreDrawBlock per i verse.
        # L'etichetta del grid è sempre visibile, indipendentemente da drawLabels
        # (che controlla solo i numeri di strofa, non le etichette dei blocchi grid).
        if gridbox.label:
            self.dc.SetFont(font)
            baseW, baseH = self.dc.GetTextExtent("0")
            lw, lh = self.dc.GetTextExtent(gridbox.label)
            # Stessi parametri di StandardVerseNumbers.Format
            leftMargin    = 0.5
            leftPadding   = 0.25
            rightPadding  = 0.25
            topPadding    = 0.1
            bottomPadding = 0.1
            # rx allineato come i blocchi normali:
            # nei blocchi normali bx = marginLeft + block.x + block.marginLeft
            # block.marginLeft include già leftMargin+leftPadding*baseW (da SetMarginBlock)
            # Per il gridbox usiamo direttamente marginLeft come punto di riferimento
            rx = int(self.s.marginLeft + leftMargin * baseW)
            tx = rx + baseW * leftPadding
            ty = int(self.s.marginTop + gridbox.y)
            ry = int(ty - topPadding * baseH)
            rw = int(lw + baseW * (leftPadding + rightPadding))
            rh = int(lh + baseH * (topPadding + bottomPadding))
            wxGrey  = wx.Colour(200, 200, 200)
            wxBlack = wx.Colour(0, 0, 0)
            # Step 1: fill sfondo grigio
            self.dc.SetBrush(wx.Brush(wxGrey, wx.SOLID))
            self.dc.SetPen(wx.TRANSPARENT_PEN)
            self.dc.DrawRectangle(rx, ry, rw, rh)
            # Step 2: bordo nero
            pen_w = max(1, round(getattr(self, 'verseBoxWidth', 1) / self.pen_scale))
            self.dc.SetPen(wx.Pen(wxBlack, pen_w))
            self.dc.SetBrush(wx.TRANSPARENT_BRUSH)
            self.dc.DrawRectangle(rx, ry, rw, rh)
            # Step 3: testo nero
            self.dc.SetTextForeground(wxBlack)
            self.dc.SetBackgroundMode(wx.TRANSPARENT)
            self.dc.DrawText(gridbox.label, int(tx), int(ty))
            self.dc.SetTextForeground(wx.BLACK)

        # ── Indicazione di tempo laterale ({time:} dentro la griglia) ──
        # Frazione impilata nella colonna a sinistra, stessa x dell'etichetta,
        # a partire dalla prima riga (o dalla riga del cambio di tempo).
        _marks = getattr(gridbox, '_time_marks', None)
        if _marks:
            self.dc.SetFont(font)
            _tbw, _tbh = self.dc.GetTextExtent("0")
            _tsx = int(self.s.marginLeft + 0.5 * _tbw)
            self.dc.SetTextForeground(wx.BLACK)
            self.dc.SetBackgroundMode(wx.TRANSPARENT)
            for _off, _txt in _marks:
                self.dc.SetFont(font)   # _DrawStackedTimeSig usa il font corrente come base
                self._DrawStackedTimeSig(_txt, _tsx, by + _off, wx.BLACK)
                if _off == 0 and gridbox._draw_time_rect is None:
                    # Area cliccabile della frazione principale ({time:} laterale)
                    _tw2, _th2 = self._TimeSigSize(_txt, font)
                    # (tutta la colonna laterale, per l'altezza della frazione)
                    _lx = int(self.s.marginLeft + gridbox.x)
                    gridbox._draw_time_rect = (_lx, by + _off - 2,
                                               max(bx - _lx, _tw2 + 4), _th2 + 4)

        self.dc.SetFont(font)

        cell_w  = gridbox.cell_w
        cell_h  = gridbox.cell_h
        row_h   = getattr(gridbox, 'row_h',  cell_h)   # cell_h + top + bottom spacing
        row_top = getattr(gridbox, 'row_top', 0)        # offset y per chordTopSpacing
        pad_x   = getattr(gridbox, '_pad_x', 6)
        pad_y   = getattr(gridbox, '_pad_y', 3)

        # Font e colore per il testo delle celle (accordi)
        _chord_font  = getattr(gridbox, 'chord_font',  None) or font
        _chord_color = getattr(gridbox, 'chord_color', None) or wx.Colour(255, 0, 0)

        # Offset verticale effettivo del contenuto della cella: allo spazio
        # chordTopSpacing si somma quello riservato ai battiti (0 se assenti).
        beats_h  = getattr(gridbox, 'beats_h', 0)
        row_top += beats_h

        if mode == 'table':
            pen = wx.Pen(wx.Colour(80, 80, 80), max(1, int(1 / self.pen_scale)))
            self.dc.SetPen(pen)
            self.dc.SetBrush(wx.TRANSPARENT_BRUSH)
            spacer_h = getattr(gridbox, 'spacer_h', max(4, cell_h // 2))
            cy = by
            for ri, row in enumerate(gridbox.rows):
                if not row:
                    cy += spacer_h
                    continue
                for ci, cell in enumerate(row):
                    cx = bx + ci * cell_w
                    self.dc.SetFont(font)
                    self.dc.SetTextForeground(wx.BLACK)
                    self.dc.SetPen(pen)
                    self.dc.SetBrush(wx.TRANSPARENT_BRUSH)
                    self.dc.DrawRectangle(cx, cy + row_top, cell_w, cell_h)
                    if cell:
                        self.dc.SetFont(_chord_font)
                        self.dc.SetTextForeground(_chord_color)
                        th = self.dc.GetTextExtent(cell)[1]
                        tw = self._ChordTextWidth(cell, _chord_font)
                        tx = cx + (cell_w - tw) // 2
                        ty = cy + row_top + (cell_h - th) // 2
                        self._DrawChordText(cell, tx, ty, _chord_font)
                        # Battiti sopra ciascun accordo della cella
                        beats = gridbox.GetBeats(ri, ci)
                        if beats:
                            self._DrawCellBeats(cell, beats, tx,
                                                cy + row_top, _chord_font)
                cy += row_h

        else:
            spacer_h = getattr(gridbox, 'spacer_h', max(4, cell_h // 2))
            cy = by
            for ri, row in enumerate(gridbox.rows):
                if not row:
                    cy += spacer_h
                    continue
                for ci, cell in enumerate(row):
                    cx = bx + ci * cell_w
                    if mode == 'pipe':
                        # Separatore | con font/colore normale
                        self.dc.SetFont(font)
                        self.dc.SetTextForeground(wx.BLACK)
                        self.dc.DrawText('|', cx, cy + row_top + pad_y)
                    if cell:
                        self.dc.SetFont(_chord_font)
                        self.dc.SetTextForeground(_chord_color)
                        self._DrawChordText(cell, cx + pad_x, cy + row_top + pad_y, _chord_font)
                        beats = gridbox.GetBeats(ri, ci)
                        if beats:
                            self._DrawCellBeats(cell, beats, cx + pad_x,
                                                cy + row_top + pad_y, _chord_font)
                # Chiudi l'ultima | in modalità pipe
                if mode == 'pipe' and row:
                    self.dc.SetFont(font)
                    self.dc.SetTextForeground(wx.BLACK)
                    self.dc.DrawText('|', bx + len(row) * cell_w, cy + row_top + pad_y)
                cy += row_h

        self.dc.SetFont(old_font)

    def InitDraw(self):
        pass
        
    def Draw(self, s: SongSong, dc):
        self.s = s
        self.dc = dc
        # Auto-detect DC user scale to compensate pen widths
        sx, sy = dc.GetUserScale()
        self.pen_scale = sx if sx > 0 else 1.0
        # Abbassamento verticale del simbolo SMP: valore utente salvato in
        # wx.Config (scritto dalla finestra Simboli musicali). Ricaricato a ogni
        # render così un cambio dell'impostazione si riflette subito in anteprima.
        self.smp_lower = self._read_smp_lower()
        self.smp_oversample = self._read_smp_oversample()
        self.chord_arrow_pct, self.chord_arrow_colours = self._read_chord_arrow_prefs()
        self.chord_arrow_pos = self._read_chord_arrow_pos()
        self.chord_arrow_show = self._read_chord_arrow_show()
        self.chord_suffix_style = self._read_chord_suffix_style()
        self.chord_sup_pct = self._read_chord_sup_pct()
        self.time_hide_line = self._read_time_hide_line()
        self.InitDraw()
        self.LayoutCompose()
        self.LayoutMove()
        self.DrawBoxes()
        self.dc = None
        if self.s.drawWholeSong:
            h = self.s.GetTotalHeight()
        else:
            h = self.lastBlockOffsetY
        # In modalità multi-colonna la larghezza totale comprende tutte le colonne
        if getattr(self.s, 'columns', 1) > 1 and hasattr(self.s, '_col_w'):
            n_cols = getattr(self.s, '_num_cols_used', 1)
            total_w = self.s.marginLeft + n_cols * self.s._col_w + (n_cols - 1) * self.s._col_gap + self.s.marginLeft
        else:
            total_w = self.s.GetTotalWidth()
        # Se il klavier è più largo del testo, aumenta total_w di conseguenza
        # così PreviewCanvas imposterà una virtual size sufficiente a mostrarlo tutto.
        total_w += getattr(self, '_klavier_extra_w', 0)
        return total_w, h
