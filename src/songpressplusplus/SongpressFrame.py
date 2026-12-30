###############################################################
# Name:             SongpressFrame.py
# Purpose:     Main frame for Songpress++
# Author:         Luca Allulli (webmaster@roma21.it)
# Modified by:  Denisov21
# Created:     2009-01-16
# Copyright: Luca Allulli (https://www.skeed.it/songpress)
# Copyright: Modifications © 2026 Denisov21
# License:     GNU GPL v2
##############################################################

##############################################################
#Note: wx.FontDialog è un wrapper del dialog nativo di Windows, e SetTitle()
#potrebbe non funzionare su tutte le versioni di wxPython/Windows
#perché il titolo viene gestito dal sistema. 
#Però funziona bene Windows 11 e wxFormBuilder 4.2.1!
###############################################################


import re
import subprocess
import sys
import os
import os.path
import platform

# import wx.aui as aui
import wx.adv
from wx import xrc

from .Editor import *
from .PreviewCanvas import *
from .Renderer import *
from .FontComboBox import FontComboBox
from .ChordArrow import split_arrow, SUFFIX
from .FontFaceDialog import FontFaceDialog
from .MyPreferencesDialog import MyPreferencesDialog
from .HTML import HtmlExporter, TabExporter
from . import PdfExporter
from . import SongbookExporter
from . import CanzonatorDialog
from . import CreaIndice
from .MyTransposeDialog import *
from .MyNotationDialog import *
from .MyNormalizeDialog import *
from .MyListDialog import MyListDialog
from .Globals import glb
from .Preferences import Preferences
from . import i18n
from .utils import temp_dir, undo_action, set_pin_state, setup_maximize_button
from . import chordpro_import
from . import UpdateChecker
from .chordpro_import import get_roots, convert as chordpro_convert
from .WordJoin import join_split_words, remove_from_text
from . import KeySignature
from .Transpose import enNotation, translateChord
from .SongDecorator import _svg_natural_size, _svg_to_wximage
from .SyntaxChecker import check as syntax_check
from .SyntaxCheckerDialog import SyntaxCheckerDialog, EVT_SYNTAX_GOTO, RESULT_FIXED
from .MusicalSymbolDialog import MusicalSymbolDialog
from . import KlavierRenderer
from .PrintDialog import SongpressPrintout, PrintManager
from .CopyAIBeatsPrompt import CopyAIBeatsPromptMixin
from .VoicingDialog import VoicingDialogMixin
from .SongpressToolbars import SongpressToolbarsMixin
from .ScreenRuler import ScreenRulerMixin
from . import ChordProDirectives
from .SpellChecker import SpellManager

_ = wx.GetTranslation

# ---------------------------------------------------------------------------
# Patch Debian/GTK - visibilita' dei pulsanti "+" / "-" degli spin control
# ---------------------------------------------------------------------------
# Su wxGTK (Debian/KDE) i due pulsanti freccia di wx.SpinCtrl e
# wx.SpinCtrlDouble sono sensibilmente piu' larghi che su Windows. Imponendo
# una larghezza fissa calibrata su MSW (es. size=(70, -1)) le frecce vengono
# tagliate e all'utente resta visibile solo un trattino.
# _spin_size() aggiunge un margine di larghezza sulle piattaforme non-MSW e
# impone anche un'altezza minima coerente con quella di un wx.TextCtrl.
_SPIN_EXTRA_WIDTH = 0 if wx.Platform == '__WXMSW__' else 46


def _spin_size(width, height=-1):
    """Dimensione per wx.SpinCtrl / wx.SpinCtrlDouble adattata alla piattaforma.

    Su Windows restituisce la larghezza richiesta; su GTK/macOS la maggiora
    quanto basta perche' i pulsanti "+" e "-" siano interamente visibili.
    """
    return (width + _SPIN_EXTRA_WIDTH, height)


# Una 'B' e' un bemolle quando segue un altro carattere dell'accordo (SIB, BB,
# DO7B9, DO7(B5)) oppure quando, dopo '/', precede un numero (DO7/B9). All'inizio
# o subito dopo '/' e' invece la nota inglese B (B7, G/B) e resta maiuscola.
_FLAT_RE = re.compile(r'(?<=[^/\s])B|(?<=/)B(?=\d)')


def _chord_upper(chord):
    """Accordo in maiuscolo, con la 'b' di bemolle sempre minuscola.

    sib -> SIb, mib7/sib -> MIb7/SIb, bb -> Bb, b7 -> B7
    L'eventuale freccia di direzione in coda (^ / v) resta com'e': la 'v'
    maiuscola non sarebbe piu' riconosciuta (dov -> DOv, sibv -> SIbv).
    """
    name, arrow = split_arrow(chord)
    return _FLAT_RE.sub('b', name.upper()) + SUFFIX[arrow]


def _is_chord_upper(chord):
    """True se l'accordo e' gia' in maiuscolo. Vale anche per la vecchia forma
    con il bemolle maiuscolo (SIB), che alla conferma diventa SIb."""
    return chord in (_chord_upper(chord), chord.upper())


_NOTE_LETTERS = u'CDEFGAB'
_NATURAL_SEMITONES = (0, 2, 4, 5, 7, 9, 11)


def _chord_notes(chord, notation=None):
    """Note di un accordo, basso compreso: [(nome americano, semitono 0-11)].

    chord: accordo nella notazione `notation` (None = americana), con o senza
    freccia di direzione. RE -> [('D', 2), ('F#', 6), ('A', 9)].
    Ogni nota prende il nome dal suo grado nell'accordo (la terza di DO- e'
    MIb, non RE#). Lista vuota anche se il testo non e' un accordo riconosciuto.
    """
    notation = notation or enNotation
    name = split_arrow(chord.strip())[0]
    name = name.replace(u'\u266f', '#').replace(u'\u266d', 'b')
    parts = translateChord(name, notation, enNotation).split('/')
    m = re.match(r'([A-G])([#b]?)(.*)$', parts[0].strip())
    if not m:
        return []
    letter, acc, ext = m.groups()
    if not acc and ext.startswith('B'):     # vecchia forma SIB = SIb
        acc, ext = 'b', ext[1:]

    # Dopo '/' c'e' il basso (DO/MI) oppure un'altra estensione (SOL7/4)
    bass = None
    for part in parts[1:]:
        bm = re.match(r'([A-G])([#b]?)$', part.strip())
        if bm:
            bass = bm.groups()
        else:
            ext += ' ' + part

    # Suffisso in forma uniforme: maj, m, dim, aug, #n, bn
    ext = re.sub(r'M(?=\d|$)|\u0394|\u25b3', 'maj', ext).lower()
    ext = re.sub(r'\u00f8', 'm7b5', ext)
    ext = re.sub(r'\u00b0|\u00ba|^o', 'dim', ext)
    ext = re.sub(r'(?<!\d)7\+', 'maj7', ext)
    ext = re.sub(r'(?<=\d)-(?=5|9|11|13)', 'b', ext)
    ext = re.sub(r'(?<![\db#])(5|9|11|13)([+-])',
                 lambda x: ('#' if x.group(2) == '+' else 'b') + x.group(1), ext)
    if re.search(r'[^\W\d_]', re.sub(
            r'maj|min|dim|aug|sus|add|omit|no|m|b', '', ext)):
        return []                           # testo, non un accordo

    major = 'maj' in ext
    dim   = 'dim' in ext
    minor = '-' in ext or bool(re.search(r'm(?!aj|it)', ext.replace('dim', '')))
    degrees = re.findall(
        r'(add|sus|omit|no)?\s*([#b]?)(13|11|9|7|6|5|4|3|2)', ext)

    third   = [(3, 3 if (minor or dim) else 4)]
    fifth   = [(5, 6 if dim else 8 if ('aug' in ext or '+' in ext) else 7)]
    seventh = (7, 11 if major else 9 if dim else 10)
    others  = []
    if ext.strip() == '5':                  # bicordo: niente terza
        third = []
    if re.search(r'sus(?!\s*[24])', ext):   # "sus" da solo = sus4
        third = [(4, 5)]
    has6 = any(n == '6' for _p, _a, n in degrees)
    for prefix, alt, num in degrees:
        shift = {'#': 1, 'b': -1, '': 0}[alt]
        if prefix in ('no', 'omit'):
            if num == '3':
                third = []
            elif num == '5':
                fifth = []
        elif num == '5':
            if alt:
                fifth = [(5, 7 + shift)]
        elif num in ('2', '4'):
            tone = (int(num), (2 if num == '2' else 5) + shift)
            if prefix == 'add' or alt:
                others.append(tone)
            else:
                third = [tone]              # DO4 / DOsus4, DO2 / DOsus2
        elif num == '6':
            others.append((6, 9 + shift))
        elif num == '7':
            others.append(seventh)
        elif num in ('9', '11', '13'):
            if not prefix and not alt and not has6:
                others.append(seventh)      # DO9 e simili contengono la 7a
                if num != '9' and not re.search(r'[#b]9', ext):
                    others.append((2, 2))
            others.append({'9': (2, 2 + shift), '11': (4, 5 + shift),
                           '13': (6, 9 + shift)}[num])

    root_idx = _NOTE_LETTERS.index(letter)
    root = _NATURAL_SEMITONES[root_idx] + {'#': 1, 'b': -1, '': 0}[acc]
    notes, sounds = [], set()       # nomi con il semitono; semitoni gia' presenti
    for degree, semitones in [(1, 0)] + third + fifth + others:
        idx = (root_idx + degree - 1) % 7
        diff = (root + semitones - _NATURAL_SEMITONES[idx] + 6) % 12 - 6
        note = _NOTE_LETTERS[idx] + ('#' * diff if diff > 0 else 'b' * -diff)
        semi = (root + semitones) % 12
        sounds.add(semi)
        if (note, semi) not in notes:
            notes.append((note, semi))
    if bass:
        semi = (_NATURAL_SEMITONES[_NOTE_LETTERS.index(bass[0])]
                + {'#': 1, 'b': -1, '': 0}[bass[1]]) % 12
        if semi not in sounds:
            notes.append((bass[0] + bass[1], semi))
    return notes


def _chord_altered_notes(chord, notation=None):
    """Note con # o b di un accordo, nella notazione `notation`:
    RE -> [FA#], DO- -> [MIb], DO7 -> [SIb], LA-/FA# -> [FA#], DO -> []."""
    return [translateChord(name, enNotation, notation or enNotation)
            for name, _semi in _chord_notes(chord, notation) if len(name) > 1]


def _key_scale(value, notations):
    """Semitoni (0-11) delle sette note dell'armatura di {key: value}.

    Accetta RE, SI-, Sim, Bm, "Mi minore"... nella prima delle `notations` che
    riconosce il valore, poi in quella americana. None se non e' riconosciuto."""
    value = value.strip().replace(u'\u266f', '#').replace(u'\u266d', 'b')
    for nt in list(notations or []) + [enNotation]:
        try:
            en = translateChord(value, nt, enNotation)
        except Exception:
            continue
        m = re.match(r'([A-G])([#bB]?)\s*(?:(m|min|minor|minore|-)'
                     r'|M|maj|major|maggiore)?$', en.strip())
        if not m:
            continue
        # Quinte da DO: >0 diesis in chiave, <0 bemolli
        fifths = ('FCGDAEB'.index(m.group(1)) - 1
                  + {'#': 7, 'b': -7, 'B': -7, '': 0}[m.group(2)]
                  - (3 if m.group(3) else 0))
        return set((7 * (fifths + i)) % 12 for i in range(-1, 6))
    return None


def _chords_outside_key(text, is_chord, notations):
    """Accordi con note estranee all'armatura della tonalita' {key:}.

    Ogni accordo si confronta con l'ultima {key:} che lo precede (quelli prima
    della prima {key:} con la prima). Una nota naturale che in chiave e'
    alterata conta: DO in RE maggiore -> DO con il bequadro. Il confronto e'
    sul suono: LA# in FA maggiore equivale al SIb in chiave.
    Restituisce [(accordo, note, quantita')] dal piu' usato (vuota = nessuna),
    False se {key:} manca o non e' riconosciuta, None con i gradi Nashville e
    romani."""
    notation = notations[0] if notations else None
    if getattr(notation, 'id', '') in ('nashvilleNotation', 'romanNotation'):
        return None
    scale, pending, chords = None, [], []
    for m in re.finditer(r'\{\s*key\s*:\s*([^}]+)\}|(?<!\[)\[(?!\[)([^\]]+)\]',
                         text, re.IGNORECASE):
        if m.group(1) is not None:
            if not m.group(1).strip():
                continue
            scale = _key_scale(m.group(1), notations)
            if scale is None:
                return False
            chords += [(c, scale) for c in pending]
            pending = []
        elif is_chord(m.group(2)):
            if scale is None:
                pending.append(m.group(2))
            else:
                chords.append((m.group(2), scale))
    if scale is None:
        return False
    found = {}
    for chord, scale in chords:
        name = split_arrow(chord.strip())[0]
        notes = tuple(
            translateChord(n, enNotation, notation or enNotation)
            + (u'' if len(n) > 1 else u'\u266e')
            for n, semi in _chord_notes(name, notation) if semi not in scale)
        if notes:
            key = (translateChord(name, notation or enNotation, enNotation), notes)
            found.setdefault(key, [name, notes, 0])[2] += 1
    return sorted((tuple(v) for v in found.values()), key=lambda v: -v[2])


def _count_altered_chords(chords, notation=None):
    """Accordi con note alterate, dal piu' usato: [(accordo, note, quantita')].

    La freccia di direzione non conta; accordi con basso diverso (RE, RE/FA#)
    restano separati. None con i gradi Nashville e romani, che senza una
    tonalita' non corrispondono a note precise.
    """
    if getattr(notation, 'id', '') in ('nashvilleNotation', 'romanNotation'):
        return None
    found = {}
    for chord in chords:
        name = split_arrow(chord.strip())[0]
        key = translateChord(name, notation or enNotation, enNotation)
        if key not in found:
            found[key] = [name, _chord_altered_notes(name, notation), 0]
        found[key][2] += 1
    return sorted((tuple(v) for v in found.values() if v[1]),
                  key=lambda v: -v[2])


def _altered_chords_rows(chords_total, altered, outside=None):
    """Righe (etichetta, valore, esito) della finestra Statistiche: accordi con
    note alterate e, se `outside` non e' None, alterazioni non comprese in
    chiave. esito: True = verde, False = rosso, None = colore normale."""
    if not chords_total:
        return []

    def _detail(items):
        return [(u'      %s  (%s)' % (name, u', '.join(notes)), count, None)
                for name, notes, count in items]

    rows = []
    if altered is not None:
        n = sum(count for _name, _notes, count in altered)
        rows.append((_('With altered notes'),
                     '%d  (%.0f%%)' % (n, n * 100.0 / chords_total), None))
        rows += _detail(altered)
    if outside is not None:
        label = _('Accidentals beyond the key signature')
        if outside is False:
            rows.append((label, _('key missing or not recognised'), None))
        elif not outside:
            rows.append((label, _('No accidentals'), True))
        else:
            n = sum(count for _name, _notes, count in outside)
            rows.append((label, _('Yes, in %d chords') % n if n > 1
                         else _('Yes, in 1 chord'), False))
            rows += _detail(outside)
    return rows


def _outcome_colour(good):
    """Verde se good e' True, rosso se False, colore del testo se None.
    Con lo sfondo scuro usa tinte piu' chiare, per restare leggibile."""
    if good is None:
        return wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)
    bg = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW)
    dark = bg.Red() + bg.Green() + bg.Blue() < 384
    if good:
        return wx.Colour(110, 210, 120) if dark else wx.Colour(30, 130, 50)
    return wx.Colour(255, 120, 120) if dark else wx.Colour(200, 30, 30)



if platform.system() == 'Windows':
    import wx.msw


from .MetaFields import (_meta_fields, _META_LEGACY, _META_DIRECT,
                         _meta_key_names, _meta_canonical_key, _meta_label,
                         _meta_value_tr)

class DirectivePreviewField(wx.ScrolledWindow):
    """Campo di anteprima direttiva: una riga, sola lettura.

    La barra di scorrimento orizzontale compare SOLO quando il testo e' piu'
    largo del campo. Espone GetValue/SetValue come un wx.TextCtrl e mostra
    il testo intero nel tooltip."""

    def __init__(self, parent, value=u""):
        wx.ScrolledWindow.__init__(
            self, parent, -1, style=wx.HSCROLL | wx.BORDER_SUNKEN)
        self.SetBackgroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_BTNFACE))
        self._value = u""
        self._lbl = wx.StaticText(self, -1, u"", pos=(4, 3))
        self._lbl.SetBackgroundColour(self.GetBackgroundColour())
        self.EnableScrolling(True, False)
        self.SetScrollRate(8, 0)
        self._text_h = self._lbl.GetCharHeight() + 6
        sb = wx.SystemSettings.GetMetric(wx.SYS_HSCROLL_Y) or 17
        # altezza fissa: una riga + spazio per la barra quando compare
        self.SetMinSize((-1, self._text_h + sb + 2))
        self.Bind(wx.EVT_SIZE, self._OnSize)
        self.SetValue(value)

    def GetValue(self):
        return self._value

    def SetValue(self, value):
        self._value = value
        self._lbl.SetLabel(value)
        self.SetToolTip(value)
        self._UpdateScroll()

    def _UpdateScroll(self):
        w = self._lbl.GetBestSize().width + 8
        self.SetVirtualSize((w, self._text_h))
        self.Refresh()

    def _OnSize(self, evt):
        evt.Skip()
        wx.CallAfter(self._UpdateScroll)


class SongpressFindReplaceDialog(object):
    """Dialogo Trova/Sostituisci unificato con due tab (Trova e Sostituisci)."""

    def __init__(self, owner, replace=False):
        object.__init__(self)
        self.owner = owner
        self.replace = replace

        self.dialog = wx.Dialog(
            owner.frame, title=_(u"Find / Replace"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.STAY_ON_TOP
        )

        init_find = self.owner.text.GetSelectedText() or ''

        outer = wx.BoxSizer(wx.VERTICAL)

        # ── Notebook ──────────────────────────────────────────────────
        self.notebook = wx.Notebook(self.dialog)

        # ── Tab 1: Trova ──────────────────────────────────────────────
        pg_find = wx.Panel(self.notebook)
        sz_find = wx.BoxSizer(wx.VERTICAL)

        row_f = wx.BoxSizer(wx.HORIZONTAL)
        row_f.Add(wx.StaticText(pg_find, label=_(u"Find:")),
                  0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.txtFind = wx.ComboBox(pg_find, value=init_find,
                                   size=(240, -1), style=wx.CB_DROPDOWN | wx.TE_PROCESS_ENTER)
        self._ApplySymbolFont(self.txtFind)
        row_f.Add(self.txtFind, 1, wx.EXPAND)
        sz_find.Add(row_f, 0, wx.EXPAND | wx.ALL, 8)

        mid_f = wx.BoxSizer(wx.HORIZONTAL)
        opts_f = wx.BoxSizer(wx.VERTICAL)
        self.cbWholeWord  = wx.CheckBox(pg_find, label=_(u"Whole words only"))
        self.cbMatchCase  = wx.CheckBox(pg_find, label=_(u"Match case"))
        self.cbRegex      = wx.CheckBox(pg_find, label=_(u"Regular expressions"))
        self.cbWrapAroundF = wx.CheckBox(pg_find, label=_(u"Silent wrap-around"))
        opts_f.Add(self.cbWholeWord,   0, wx.BOTTOM, 4)
        opts_f.Add(self.cbMatchCase,   0, wx.BOTTOM, 4)
        opts_f.Add(self.cbRegex,       0, wx.BOTTOM, 4)
        opts_f.Add(self.cbWrapAroundF, 0)
        mid_f.Add(opts_f, 0, wx.RIGHT, 20)
        dir_box = wx.StaticBoxSizer(
            wx.StaticBox(pg_find, label=_(u"Direction")), wx.HORIZONTAL)
        self.rbUp   = wx.RadioButton(pg_find, label=_(u"Up"), style=wx.RB_GROUP)
        self.rbDown = wx.RadioButton(pg_find, label=_(u"Down"))
        self.rbDown.SetValue(True)
        dir_box.Add(self.rbUp,   0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 4)
        dir_box.Add(self.rbDown, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 4)
        mid_f.Add(dir_box, 0)
        sz_find.Add(mid_f, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        pg_find.SetSizer(sz_find)
        self.notebook.AddPage(pg_find, _(u"Find"))

        # ── Tab 2: Sostituisci ────────────────────────────────────────
        pg_repl = wx.Panel(self.notebook)
        sz_repl = wx.BoxSizer(wx.VERTICAL)
        lbl_w = 110

        row_rf = wx.BoxSizer(wx.HORIZONTAL)
        row_rf.Add(wx.StaticText(pg_repl, label=_(u"Find:"),
                   size=(lbl_w, -1)), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.txtFindR = wx.ComboBox(pg_repl, value=init_find,
                                    size=(240, -1), style=wx.CB_DROPDOWN | wx.TE_PROCESS_ENTER)
        self._ApplySymbolFont(self.txtFindR)
        row_rf.Add(self.txtFindR, 1, wx.EXPAND)
        sz_repl.Add(row_rf, 0, wx.EXPAND | wx.ALL, 8)

        row_rr = wx.BoxSizer(wx.HORIZONTAL)
        row_rr.Add(wx.StaticText(pg_repl, label=_(u"Replace with:"),
                   size=(lbl_w, -1)), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.txtReplace = wx.ComboBox(pg_repl, size=(240, -1),
                                      style=wx.CB_DROPDOWN | wx.TE_PROCESS_ENTER)
        row_rr.Add(self.txtReplace, 1, wx.EXPAND)
        sz_repl.Add(row_rr, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        mid_r = wx.BoxSizer(wx.HORIZONTAL)
        opts_r = wx.BoxSizer(wx.VERTICAL)
        self.cbWholeWordR  = wx.CheckBox(pg_repl, label=_(u"Whole words only"))
        self.cbMatchCaseR  = wx.CheckBox(pg_repl, label=_(u"Match case"))
        self.cbRegexR      = wx.CheckBox(pg_repl, label=_(u"Regular expressions"))
        self.cbWrapAround  = wx.CheckBox(pg_repl, label=_(u"Silent wrap-around"))
        opts_r.Add(self.cbWholeWordR,  0, wx.BOTTOM, 4)
        opts_r.Add(self.cbMatchCaseR,  0, wx.BOTTOM, 4)
        opts_r.Add(self.cbRegexR,      0, wx.BOTTOM, 4)
        opts_r.Add(self.cbWrapAround,  0)
        mid_r.Add(opts_r, 0, wx.RIGHT, 20)
        dir_box_r = wx.StaticBoxSizer(
            wx.StaticBox(pg_repl, label=_(u"Direction")), wx.HORIZONTAL)
        self.rbUpR   = wx.RadioButton(pg_repl, label=_(u"Up"),   style=wx.RB_GROUP)
        self.rbDownR = wx.RadioButton(pg_repl, label=_(u"Down"))
        self.rbDownR.SetValue(True)
        dir_box_r.Add(self.rbUpR,   0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 4)
        dir_box_r.Add(self.rbDownR, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 4)
        mid_r.Add(dir_box_r, 0, wx.ALIGN_TOP)
        sz_repl.Add(mid_r, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        pg_repl.SetSizer(sz_repl)
        self.notebook.AddPage(pg_repl, _(u"Replace"))

        # ── Bottoni colonna verticale a destra ───────────────────────
        self.btnFindNext   = wx.Button(self.dialog, label=_(u"Find next"))
        self.btnReplace    = wx.Button(self.dialog, label=_(u"Replace"))
        self.btnReplaceAll = wx.Button(self.dialog, label=_(u"Replace all"))
        self.btnCount      = wx.Button(self.dialog, label=_(u"Count matches"))
        self.btnCancel     = wx.Button(self.dialog, wx.ID_ANY, _(u"Close"))
        self.btnFindNext.SetDefault()

        btn_col = wx.BoxSizer(wx.VERTICAL)
        btn_col.Add(self.btnFindNext,   0, wx.EXPAND | wx.BOTTOM, 4)
        btn_col.Add(self.btnReplace,    0, wx.EXPAND | wx.BOTTOM, 4)
        btn_col.Add(self.btnReplaceAll, 0, wx.EXPAND | wx.BOTTOM, 4)
        btn_col.Add(self.btnCount,      0, wx.EXPAND | wx.BOTTOM, 4)
        btn_col.AddStretchSpacer()
        btn_col.Add(self.btnCancel,     0, wx.EXPAND)

        # ── Notebook + bottoni affiancati ────────────────────────────
        nb_and_btns = wx.BoxSizer(wx.HORIZONTAL)

        # Notebook con etichetta count sotto
        left_col = wx.BoxSizer(wx.VERTICAL)
        left_col.Add(self.notebook, 1, wx.EXPAND)
        self.lblCount = wx.StaticText(self.dialog, label=u"")
        self.lblCount.SetForegroundColour(wx.Colour(0, 100, 180))
        left_col.Add(self.lblCount, 0, wx.LEFT | wx.TOP, 4)

        nb_and_btns.Add(left_col,  1, wx.EXPAND | wx.ALL, 6)
        nb_and_btns.Add(btn_col,   0, wx.EXPAND | wx.TOP | wx.RIGHT | wx.BOTTOM, 8)

        outer.Add(nb_and_btns, 1, wx.EXPAND)

        # ── Riga inferiore: scope evidenziazione + colore ─────────────
        bottom_row = wx.BoxSizer(wx.HORIZONTAL)

        # Radio: solo editor / editor + preview
        hl_scope_box = wx.StaticBoxSizer(
            wx.StaticBox(self.dialog, label=_(u"Highlight")), wx.HORIZONTAL)
        self.rbHlEditor  = wx.RadioButton(self.dialog,
                                          label=_(u"'Editor' only"),
                                          style=wx.RB_GROUP)
        self.rbHlBoth    = wx.RadioButton(self.dialog,
                                          label=_(u"'Editor' + 'Songpress++ Page'"))
        self.rbHlBoth.SetValue(True)
        hl_scope_box.Add(self.rbHlEditor, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 4)
        hl_scope_box.Add(self.rbHlBoth,   0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 4)
        bottom_row.Add(hl_scope_box, 0, wx.RIGHT | wx.ALIGN_CENTER_VERTICAL, 8)

        # Colore evidenziazione: pulsante Pick + Default + swatch
        hl_col_box = wx.StaticBoxSizer(
            wx.StaticBox(self.dialog, label=_(u"Highlight colour")), wx.HORIZONTAL)
        self.btnHlColour   = wx.Button(self.dialog, label=_(u"Pick\u2026"))
        self.btnHlDefault  = wx.Button(self.dialog, label=_(u"Default"))
        self._hl_colour  = self._load_find_colour()
        self.swatchHl    = wx.Panel(self.dialog, size=(24, 24),
                                    style=wx.BORDER_SIMPLE)
        self.swatchHl.SetBackgroundColour(self._hl_colour)
        hl_col_box.Add(self.btnHlColour,  0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 4)
        hl_col_box.Add(self.btnHlDefault, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 4)
        hl_col_box.Add(self.swatchHl,     0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 4)
        bottom_row.Add(hl_col_box, 0, wx.ALIGN_CENTER_VERTICAL)

        outer.Add(bottom_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        self.dialog.SetSizerAndFit(outer)
        self.dialog.CentreOnParent()

        # Seleziona la tab giusta
        self.notebook.SetSelection(1 if replace else 0)
        self._UpdateButtons()

        # ── Bind ─────────────────────────────────────────────────────
        self.btnFindNext.Bind(wx.EVT_BUTTON,    self._OnFindNext)
        self.btnReplace.Bind(wx.EVT_BUTTON,     self._OnReplace)
        self.btnReplaceAll.Bind(wx.EVT_BUTTON,  self._OnReplaceAll)
        self.btnCount.Bind(wx.EVT_BUTTON,       self._OnCount)
        self.btnCancel.Bind(wx.EVT_BUTTON,      self._OnCancel)
        self.txtFind.Bind(wx.EVT_TEXT_ENTER,    self._OnFindNext)
        self.txtFind.Bind(wx.EVT_TEXT,          self._OnFindTextChanged)
        self.txtFind.Bind(wx.EVT_TEXT,          self._SyncFindText)
        self.txtFindR.Bind(wx.EVT_TEXT_ENTER,   self._OnFindNext)
        self.txtFindR.Bind(wx.EVT_TEXT,         self._OnFindTextChanged)
        self.txtFindR.Bind(wx.EVT_TEXT,         self._SyncFindTextR)
        self.txtReplace.Bind(wx.EVT_TEXT_ENTER, self._OnReplace)
        self.cbWholeWord.Bind(wx.EVT_CHECKBOX,  self._SyncCheckboxes)
        self.cbMatchCase.Bind(wx.EVT_CHECKBOX,  self._SyncCheckboxes)
        self.cbRegex.Bind(wx.EVT_CHECKBOX,      self._SyncCheckboxes)
        self.cbWholeWordR.Bind(wx.EVT_CHECKBOX, self._SyncCheckboxes)
        self.cbMatchCaseR.Bind(wx.EVT_CHECKBOX, self._SyncCheckboxes)
        self.cbRegexR.Bind(wx.EVT_CHECKBOX,     self._SyncCheckboxes)
        self.cbWrapAroundF.Bind(wx.EVT_CHECKBOX, self._SyncCheckboxes)
        self.cbWrapAround.Bind(wx.EVT_CHECKBOX,  self._SyncCheckboxes)
        self.notebook.Bind(wx.EVT_NOTEBOOK_PAGE_CHANGED, self._OnTabChanged)
        self.dialog.Bind(wx.EVT_CLOSE,      self._OnClose)
        self.dialog.Bind(wx.EVT_CHAR_HOOK,  self._OnCharHook)
        self.btnHlColour.Bind(wx.EVT_BUTTON,  self._OnPickHlColour)
        self.btnHlDefault.Bind(wx.EVT_BUTTON, self._OnDefaultHlColour)

        # Applica il colore caricato subito all'apertura
        self._apply_hl_colour(self._hl_colour)

        # Carica la history persistente nei ComboBox
        self._load_history(self.txtFind,    self._CFG_FIND_PATH)
        self._load_history(self.txtFindR,   self._CFG_FIND_PATH)
        self._load_history(self.txtReplace, self._CFG_REPLACE_PATH)
        # Ripristina il testo iniziale (selezione corrente o vuoto) sopra la history
        if init_find:
            self.txtFind.SetValue(init_find)
            self.txtFindR.SetValue(init_find)

        self.dialog.Show()
        self._FocusFindField()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _ApplySymbolFont(ctrl):
        """Su Windows il campo non ha un font di riserva per i simboli SMP
        (compare un quadratino): usa Segoe UI Symbol, che li contiene."""
        if wx.Platform != '__WXMSW__':
            return
        try:
            base = ctrl.GetFont()
            f = wx.Font(base.GetPointSize(), wx.FONTFAMILY_DEFAULT,
                        wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL,
                        False, 'Segoe UI Symbol')
            if f.IsOk():
                ctrl.SetFont(f)
        except Exception:
            pass

    def _IsReplaceTab(self):
        return self.notebook.GetSelection() == 1

    def _ActiveFindCtrl(self):
        return self.txtFindR if self._IsReplaceTab() else self.txtFind

    def _FocusFindField(self):
        ctrl = self._ActiveFindCtrl()
        ctrl.SetFocus()
        ctrl.SetInsertionPointEnd()

    def _UpdateButtons(self):
        on_replace = self._IsReplaceTab()
        self.btnReplace.Show(on_replace)
        self.btnReplaceAll.Show(on_replace)
        self.dialog.Layout()
        self.dialog.Fit()

    def _SyncCheckboxes(self, evt):
        if getattr(self, '_syncing', False):
            evt.Skip()
            return
        self._syncing = True
        try:
            src = evt.GetEventObject()
            v = src.GetValue()
            if src in (self.cbWholeWord, self.cbWholeWordR):
                self.cbWholeWord.SetValue(v)
                self.cbWholeWordR.SetValue(v)
            elif src in (self.cbMatchCase, self.cbMatchCaseR):
                self.cbMatchCase.SetValue(v)
                self.cbMatchCaseR.SetValue(v)
            elif src in (self.cbRegex, self.cbRegexR):
                self.cbRegex.SetValue(v)
                self.cbRegexR.SetValue(v)
            elif src in (self.cbWrapAroundF, self.cbWrapAround):
                self.cbWrapAroundF.SetValue(v)
                self.cbWrapAround.SetValue(v)
        finally:
            self._syncing = False
        evt.Skip()

    def _SyncFindText(self, evt):
        v = self.txtFind.GetValue()
        if self.txtFindR.GetValue() != v:
            self.txtFindR.ChangeValue(v)
        evt.Skip()

    def _SyncFindTextR(self, evt):
        v = self.txtFindR.GetValue()
        if self.txtFind.GetValue() != v:
            self.txtFind.ChangeValue(v)
        evt.Skip()

    def _OnTabChanged(self, evt):
        self._UpdateButtons()
        wx.CallAfter(self._FocusFindField)
        evt.Skip()

    def _OnFindTextChanged(self, evt):
        self.lblCount.SetLabel(u"")
        evt.Skip()

    def _OnCharHook(self, evt):
        if evt.GetKeyCode() == wx.WXK_ESCAPE:
            self._OnCancel(evt)
        else:
            evt.Skip()

    def _get_flags(self):
        flags = 0
        if self.cbWholeWord.GetValue():
            flags |= wx.stc.STC_FIND_WHOLEWORD
        if self.cbMatchCase.GetValue():
            flags |= wx.stc.STC_FIND_MATCHCASE
        if self.cbRegex.GetValue():
            flags |= wx.stc.STC_FIND_REGEXP
        return flags

    def _get_down(self):
        if self._IsReplaceTab():
            return self.rbDownR.GetValue()
        return self.rbDown.GetValue()

    def _get_wrap_around(self):
        """Restituisce True se 'Silent wrap-around' è attivo nella tab corrente."""
        if self._IsReplaceTab():
            return self.cbWrapAround.GetValue()
        return self.cbWrapAroundF.GetValue()

    _MAX_HISTORY = 10

    def _AddToHistory(self, combo, value):
        """Aggiunge value allo storico del ComboBox (max 10, senza duplicati)."""
        if not value:
            return
        items = list(combo.GetItems())
        if value in items:
            items.remove(value)
        items.insert(0, value)
        items = items[:self._MAX_HISTORY]
        combo.SetItems(items)
        combo.SetValue(value)

    # ------------------------------------------------------------------
    # Azioni
    # ------------------------------------------------------------------

    def _OnFindNext(self, evt, silent_wrap=False):
        st = self._ActiveFindCtrl().GetValue()
        if not st:
            return
        flags = self._get_flags()
        down  = self._get_down()
        self.owner._lastFindSt    = st
        self.owner._lastFindFlags = flags
        self.owner._lastFindDown  = down
        self._AddToHistory(self.txtFind,  st)
        self._AddToHistory(self.txtFindR, st)
        text = self.owner.text
        if down:
            s, e = text.GetSelection()
            text.SetSelection(e, e)
            from_start = e == 0   # la ricerca parte davvero dall'inizio (non da un'occorrenza trovata a pos. 0)
        else:
            s, e = text.GetSelection()
            text.SetSelection(s, s)
            from_start = s == text.GetLength()
        p, pe = text.SearchFrom(st, flags, down)   # funziona anche con i simboli SMP
        if p != -1:
            text.SetSelection(p, pe)   # byte, non caratteri
            text.EnsureCaretVisible()
            self.lblCount.SetLabel(u"")
            self.lblCount.SetForegroundColour(wx.Colour(0, 100, 180))
            # Evidenzia nell'editor sempre; nel preview solo se rbHlBoth è attivo
            self.owner.text.SetFindHighlight(st, flags)
            if self.rbHlBoth.GetValue():
                self.owner.previewCanvas.SetFindWord(st, flags)
            else:
                self.owner.previewCanvas.ClearFindWord()
        else:
            if not from_start:
                if down:
                    wherefrom, where, newStart = _(u"Reached the end"), _(u"beginning"), 0
                else:
                    wherefrom, where, newStart = _(u"Reached the beginning"), _(u"end"), text.GetLength()
                wrap_msg = _(u"%s of the song, restarting search from the %s?") % (wherefrom, where)
                do_wrap = silent_wrap or self._get_wrap_around()
                if do_wrap:
                    text.SetSelection(newStart, newStart)
                    self._OnFindNext(evt, silent_wrap=True)
                else:
                    d = wx.MessageDialog(
                        self.dialog,
                        wrap_msg,
                        self.owner.appName, wx.YES_NO | wx.ICON_INFORMATION
                    )
                    if d.ShowModal() == wx.ID_YES:
                        text.SetSelection(newStart, newStart)
                        self._OnFindNext(evt, silent_wrap=True)
            else:
                # Messaggio inline invece di MessageDialog modale
                _msg = _(u"The specified text was not found")
                if any(ord(c) > 127 for c in st):   # DEBUG: togliere
                    _msg += u"  [" + u" ".join(u"U+%04X" % ord(c) for c in st[:6]) + u"]"
                self.lblCount.SetLabel(_msg)
                self.lblCount.SetForegroundColour(wx.Colour(180, 0, 0))
                self.dialog.Layout()
                self.dialog.Fit()


    def _OnCount(self, evt):
        st = self._ActiveFindCtrl().GetValue()
        if not st:
            self.lblCount.SetLabel(u"")
            return
        flags = self._get_flags()
        text  = self.owner.text
        total = text.GetLength()
        count = 0
        p = 0
        while True:
            pos, pend = text.FindRange(st, flags, p, total)
            if pos == -1:
                break
            count += 1
            p = pos + max(1, pend - pos)
        msg = _(u"%d match found") % count if count == 1 else _(u"%d matches found") % count
        self.lblCount.SetLabel(msg)
        self.dialog.Layout()
        self.dialog.Fit()

    def _OnReplace(self, evt):
        st = self.txtFindR.GetValue()
        r  = self.txtReplace.GetValue()
        if not st:
            return
        self._AddToHistory(self.txtFindR,  st)
        self._AddToHistory(self.txtFind,   st)
        self._AddToHistory(self.txtReplace, r)
        flags = self._get_flags()
        text  = self.owner.text
        sel_text = text.GetSelectedText()
        use_regex = bool(flags & wx.stc.STC_FIND_REGEXP)
        if use_regex:
            # In modalità regex confrontiamo solo la lunghezza del match
            # (il testo selezionato è il risultato del match, non il pattern).
            # Usiamo SetTarget + ReplaceTarget per essere coerenti con ReplaceAll.
            s, e = text.GetSelection()
            if s != e:
                text.SetTargetStart(s)
                text.SetTargetEnd(e)
                text.ReplaceTarget(r)
        else:
            if sel_text == st or (
                    not (flags & wx.stc.STC_FIND_MATCHCASE) and
                    sel_text.lower() == st.lower()):
                text.ReplaceSelection(r)
        self._OnFindNext(evt, silent_wrap=True)

    def _OnReplaceAll(self, evt):
        st = self.txtFindR.GetValue()
        r  = self.txtReplace.GetValue()
        if not st:
            return
        self._AddToHistory(self.txtFindR,   st)
        self._AddToHistory(self.txtFind,    st)
        self._AddToHistory(self.txtReplace, r)
        flags = self._get_flags()
        text  = self.owner.text
        with undo_action(text):
            text.SetSelection(0, 0)
            c = 0
            p = 0
            while True:
                pos, match_end = text.FindRange(st, flags, p, text.GetLength())
                if pos == -1:
                    break
                # match_end e' la fine del match (fondamentale per regex,
                # dove la lunghezza del match può differire da len(st)).
                text.SetTargetStart(pos)
                text.SetTargetEnd(match_end)
                p = pos + text.ReplaceTarget(r)
                c += 1
        wx.MessageDialog(
            self.dialog,
            _(u"%d text occurrences have been replaced") % (c,),
            self.owner.appName, wx.OK | wx.ICON_INFORMATION
        ).ShowModal()

    def _OnCancel(self, evt):
        self._save_history(self.txtFind,    self._CFG_FIND_PATH)
        self._save_history(self.txtReplace, self._CFG_REPLACE_PATH)
        if self.dialog is not None:
            self.dialog.Destroy()
            self.dialog = None
        self.owner.findReplaceDialog = None

    def _OnClose(self, evt):
        # Salva la history prima di distruggere il dialogo
        try:
            self._save_history(self.txtFind,    self._CFG_FIND_PATH)
            self._save_history(self.txtReplace, self._CFG_REPLACE_PATH)
        except Exception:
            pass
        # Rimuove le evidenziazioni da editor e preview alla chiusura del dialogo
        try:
            self.owner.text.ClearFindHighlight()
            self.owner.previewCanvas.ClearFindWord()
        except Exception:
            pass
        self.dialog = None
        self.owner.findReplaceDialog = None
        evt.Skip()

    # --- History persistente (ricerca e sostituzione) ----------------------

    _CFG_FIND_PATH    = '/FindHistory/Find'
    _CFG_REPLACE_PATH = '/FindHistory/Replace'

    def _load_history(self, combo, cfg_path):
        """Carica la history da wx.Config e la popola nel ComboBox."""
        try:
            cfg = wx.Config.Get()
            cfg.SetPath(cfg_path)
            items = []
            i = 0
            while True:
                # wx.Config.Read restituisce il default se la chiave non esiste
                val = cfg.Read(f'item{i}', '\x00')
                if val == '\x00':
                    break
                items.append(val)
                i += 1
                if i >= self._MAX_HISTORY:
                    break
            cfg.SetPath('/')
            if items:
                combo.SetItems(items)
        except Exception:
            pass

    def _save_history(self, combo, cfg_path):
        """Salva la history del ComboBox in wx.Config."""
        try:
            cfg = wx.Config.Get()
            # Risale al gruppo padre e cancella il sottogruppo per nome relativo
            parent, _, group_name = cfg_path.rstrip('/').rpartition('/')
            cfg.SetPath(parent if parent else '/')
            cfg.DeleteGroup(group_name)
            cfg.SetPath(cfg_path)
            items = list(combo.GetItems())[:self._MAX_HISTORY]
            for i, val in enumerate(items):
                cfg.Write(f'item{i}', val)
            cfg.SetPath('/')
            cfg.Flush()
        except Exception:
            pass

    # --- Colore evidenziazione: load / save / pick -------------------------

    _DEFAULT_HL_HEX = '#FFDC00'   # giallo default

    def _load_find_colour(self):
        """Legge il colore salvato in wx.Config; restituisce wx.Colour."""
        try:
            cfg = wx.Config.Get()
            cfg.SetPath('/FindHighlight')
            h = cfg.Read('colourHex')
            cfg.SetPath('/')
            if h:
                h = h.strip().lstrip('#')
                if len(h) == 6:
                    return wx.Colour(int(h[0:2], 16),
                                     int(h[2:4], 16),
                                     int(h[4:6], 16))
        except Exception:
            pass
        h = self._DEFAULT_HL_HEX.lstrip('#')
        return wx.Colour(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

    def _save_find_colour(self, colour):
        """Salva il colore in wx.Config."""
        try:
            cfg = wx.Config.Get()
            cfg.SetPath('/FindHighlight')
            cfg.Write('colourHex', '#%02X%02X%02X' % (
                colour.Red(), colour.Green(), colour.Blue()))
            cfg.SetPath('/')
            cfg.Flush()
        except Exception:
            pass

    def _apply_hl_colour(self, colour):
        """Propaga il colore all'editor e al preview decorator."""
        try:
            self.owner.text.SetFindHighlightColour(colour)
        except Exception:
            pass
        try:
            self.owner.previewCanvas.SetFindHighlightColour(colour)
        except Exception:
            pass

    def _OnPickHlColour(self, evt):
        """Apre wx.ColourDialog per scegliere il colore di evidenziazione."""
        data = wx.ColourData()
        data.SetColour(self._hl_colour)
        data.SetChooseFull(True)
        dlg = wx.ColourDialog(self.dialog, data)
        if dlg.ShowModal() == wx.ID_OK:
            chosen = dlg.GetColourData().GetColour()
            self._hl_colour = chosen
            self.swatchHl.SetBackgroundColour(chosen)
            self.swatchHl.Refresh()
            self._apply_hl_colour(chosen)
            self._save_find_colour(chosen)
            # Riapplica l'highlight con il nuovo colore se c'è una parola cercata
            st    = self._ActiveFindCtrl().GetValue()
            flags = self._get_flags()
            if st:
                self.owner.text.SetFindHighlight(st, flags)
                if self.rbHlBoth.GetValue():
                    self.owner.previewCanvas.SetFindWord(st, flags, colour=chosen)
        dlg.Destroy()

    def _OnDefaultHlColour(self, evt):
        """Ripristina il colore di evidenziazione al default (#FFDC00)."""
        h = self._DEFAULT_HL_HEX.lstrip('#')
        default = wx.Colour(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        self._hl_colour = default
        self.swatchHl.SetBackgroundColour(default)
        self.swatchHl.Refresh()
        self._apply_hl_colour(default)
        self._save_find_colour(default)
        st    = self._ActiveFindCtrl().GetValue()
        flags = self._get_flags()
        if st:
            self.owner.text.SetFindHighlight(st, flags)
            if self.rbHlBoth.GetValue():
                self.owner.previewCanvas.SetFindWord(st, flags, colour=default)

    # -----------------------------------------------------------------------

    def OnClose(self, evt):
        if self.dialog:
            self.dialog.Destroy()
            self.dialog = None



if platform.system() == 'Linux':
    # Apparently there is a problem with linux FileOpen dialog box in wxPython:
    # it does not support multiple extensions in a filter.
    _import_formats = [
        (_("All supported files"), ["crd", "cho", "chordpro", "chopro", "tab", "cpm", "sng"]),
        #(_("Chordpro files (*.crd)"), ["crd"]),
        #(_("Tab files (*.tab)"), ["tab"]),
        #(_("Chordpro files (*.cho)"), ["cho"]),
        #(_("Chordpro files (*.chordpro)"), ["chordpro"]),
        #(_("Chordpro files (*.chopro)"), ["chopro"]),
        #(_("Chordpro files (*.pro)"), ["pro"]),
    ]
else:
    _import_formats = [
        (_("All supported files"), ["crd", "cho", "chordpro", "chopro", "pro", "tab", "sng"]),
        (_("Chordpro files (*.crd, *.cho, *.chordpro, *.chopro, *.pro)"), ["crd", "cho", "chordpro", "chopro", "pro"]),
        (_("Tab files (*.tab)"), ["tab"]),
        (_("Songpress files (*.sng)"), ["sng"]),
    ]


class SongpressFrame(SDIMainFrame, PrintManager, CopyAIBeatsPromptMixin, VoicingDialogMixin,
                     SongpressToolbarsMixin,
                     ScreenRulerMixin):
    def __init__(self, res):
        # --- Istanza singola (SOLO Linux): elezione atomica del primario il
        #     PRIMA POSSIBILE, prima di costruire la finestra. Su Linux un
        #     doppio/triplo click su un file lancia più processi quasi
        #     simultanei: acquisendo subito la porta come arbitro, i processi
        #     "perdenti" inoltrano il file all'istanza esistente ed escono
        #     senza aprire una seconda finestra. Vedi _AcquireSingleInstanceEarly
        #     in SDIMainFrame. Su altre piattaforme la chiamata è un no-op e il
        #     comportamento resta identico a prima.
        try:
            _singleInstancePref = getattr(Preferences(), 'singleInstance', True)
        except Exception:
            _singleInstancePref = True
        self._AcquireSingleInstanceEarly(_singleInstancePref)
        PrintManager.__init__(self)
        SDIMainFrame.__init__(
            self,
            res,
            'MainFrame',
            'Songpress++',
            'Skeed',
            _('song'),
            'crd',
            _('Songpress++ - The Song Editor'),
            glb.AddPath('img/songpress++.ico'),
            glb.VERSION,
            _("Original version website: http://www.skeed.it/songpress"),
            (_(u"Copyright (c) 2009-{year} Luca Allulli - Skeed\nLocalization:\n{translations}\n\nSongpress++ is a fork of Songpress by Luca Allulli - Skeed\n(http://www.skeed.it/songpress), maintained and extended by Denisov21.\n(https://github.com/Denisov21/Songpressplusplus)")).format(
                year=glb.YEAR,
                translations="\n".join([u"- {}: {}".format(glb.languages[x], glb.translators[x]) for x in glb.languages])
            ),
            _("Licensed under the terms and conditions of the GNU General Public License, version 2"),
            _(
                "Special thanks to:\n  * The Python programming language (http://www.python.org)\n  * wxWidgets (http://www.wxwidgets.org)\n  * wxPython (http://www.wxpython.org)\n  * python-pptx (for PowerPoint export)"),
            _import_formats,
        )
        self._LoadPageMargins()
        self.pref = Preferences()
        if not hasattr(self.pref, 'tempoDisplay'):
            self.pref.tempoDisplay = 0
        if not hasattr(self.pref, 'timeDisplay'):
            self.pref.timeDisplay = True
        if not hasattr(self.pref, 'keyDisplay'):
            self.pref.keyDisplay = True
        if not hasattr(self.pref, 'metaDisplay'):
            self.pref.metaDisplay = False
        # Ripristina le modalità di visualizzazione di tempo, misura, tonalità
        # e {meta:} salvate nel config (sopravvivono al riavvio)
        self._LoadTempoDisplay()
        if not hasattr(self.pref, 'tempoIconSize'):
            self.pref.tempoIconSize = 24
        if not hasattr(self.pref, 'tempoIconColourHex'):
            self.pref.tempoIconColourHex = '#000000'
        if not hasattr(self.pref, 'klavierHighlightHex'):
            self.pref.klavierHighlightHex = '#D23C3C'
        if not hasattr(self.pref, 'klavierOctaveColourEnabled'):
            self.pref.klavierOctaveColourEnabled = False
        if not hasattr(self.pref, 'klavierOctaveHex'):
            self.pref.klavierOctaveHex = '#3C78D2'
        # Colore del puntino sul DO centrale (grigio scuro di default)
        if not hasattr(self.pref, 'klavierMiddleCHex'):
            self.pref.klavierMiddleCHex = '#464646'
        # Ripristina il colore salvato nel config (sopravvive al riavvio)
        self._LoadKlavierMiddleCColour()
        # Filigrana (watermark): stampata ed esportata (vedi Watermark.py).
        # I campi di STILE (opacita', angolo, dimensione, colore, mosaico) sono
        # preferenze globali persistite in Preferences.py come pref.watermarkStyle;
        # enabled/text/showInPreview restano invece per-documento (nel .crd).
        _wstyle = getattr(self.pref, 'watermarkStyle', None)
        if not isinstance(_wstyle, dict):
            _wstyle = {}
        if not hasattr(self.pref, 'watermarkEnabled'):
            self.pref.watermarkEnabled = False
        if not hasattr(self.pref, 'watermarkText'):
            self.pref.watermarkText = 'DRAFT'
        if not hasattr(self.pref, 'watermarkOpacity'):
            self.pref.watermarkOpacity = _wstyle.get('opacity', 12)
        if not hasattr(self.pref, 'watermarkAngle'):
            self.pref.watermarkAngle = _wstyle.get('angle', 45)
        if not hasattr(self.pref, 'watermarkSizePct'):
            self.pref.watermarkSizePct = _wstyle.get('sizePct', 100)
        if not hasattr(self.pref, 'watermarkTile'):
            self.pref.watermarkTile = _wstyle.get('tile', False)
        if not hasattr(self.pref, 'watermarkColourHex'):
            self.pref.watermarkColourHex = _wstyle.get('colourHex', '#000000')
        if not hasattr(self.pref, 'watermarkShowInPreview'):
            self.pref.watermarkShowInPreview = True
        self.SetDefaultExtension(self.pref.defaultExtension)
        self.statusBar = self.frame.GetStatusBar()
        if self.statusBar:
            self.statusBar.SetFieldsCount(4)
            self._ResizeStatusFields(u"")
        self._statusTimer = wx.Timer(self.frame)
        self.frame.Bind(wx.EVT_TIMER, self._OnStatusTimerExpired, self._statusTimer)
        # Timer per aggiornare NUM / CAPS / SCR nella status bar (campo 2)
        self._lockKeysTimer = wx.Timer(self.frame)
        self.frame.Bind(wx.EVT_TIMER, self._OnLockKeysTimer, self._lockKeysTimer)
        self._lockKeysTimer.Start(300)
        # Workaround: wx.lib.agw.aui framemanager crashes with a wxAssertionError
        # in BufferedDC when the frame is resized to zero (e.g. minimised).
        # Skip the event before AUI can attempt to repaint with invalid dimensions.
        def _OnFrameSize(evt):
            w, h = evt.GetSize()
            if w > 0 and h > 0:
                evt.Skip()
                # Dopo un resize il dock row può avere spazio in eccesso
                # che AUI redistribuisce allargando i pane toolbar oltre il
                # BestSize. Un Update differito ricalcola il layout e
                # compatta i pane.
                # _tb_finalizing è True mentre _FinalizeToolbarLayout gira
                # (incluso il suo SendSizeEvent): lo usiamo per NON
                # rischedulare una seconda chiamata dal size event che
                # _FinalizeToolbarLayout stessa genera.
                if getattr(self, '_tb_finalizing', False):
                    return
                if not getattr(self, '_tb_layout_pending', False):
                    self._tb_layout_pending = True
                    def _deferred_tb_update():
                        self._tb_layout_pending = False
                        # Durante la chiusura/riavvio l'AUI manager puo' essere
                        # gia' stato smontato (UnInit): _mgr non esiste piu'.
                        # self.frame resta "truthy" ma il layout non va toccato.
                        if (self.frame
                                and getattr(self, '_mgr', None) is not None
                                and not getattr(self, '_closing', False)):
                            self._FinalizeToolbarLayout()
                    wx.CallAfter(_deferred_tb_update)
        self.frame.Bind(wx.EVT_SIZE, _OnFrameSize)
        self.text = Editor(self)
        dt = SDIDropTarget(self)
        self.text.SetDropTarget(dt)
        self.frame.Bind(wx.stc.EVT_STC_UPDATEUI, self.OnUpdateUI, self.text)
        self.text.Bind(wx.EVT_KEY_DOWN, self.OnTextKeyDown, self.text)
        self.text.Bind(wx.stc.EVT_STC_AUTOCOMP_SELECTION, self._OnIntellisenseSelection, self.text)
        self._RegisterIntellisenseImages()
        # Guida a comparsa quando il mouse si ferma su una direttiva/opzione.
        self._SetupHoverHelp()
        # Controllo ortografico (motore + ondina live + preferenze).
        # Legge la lingua di default e l'eventuale ondina all'avvio da wx.Config.
        self.speller = SpellManager(self, lang="it_IT")
        # Other objects
        self.previewCanvas = PreviewCanvas(self.frame, self.pref.format, self.pref.notations, self.pref.decorator)
        # Registra la callback doppio-click: naviga alla riga sorgente nell'editor
        self.previewCanvas.SetClickCallback(self._OnPreviewClick)
        self.previewCanvas.SetKeyboardClickCallback(self._OnPreviewKeyboardClick)
        # Callback diretta per il pulsante "copia" della toolbar anteprima:
        # chiama CopyAsImage senza passare per gli eventi wx (più affidabile).
        self.previewCanvas.SetCopyCallback(self.CopyAsImage)
        # Callback per il pulsante "aggiorna anteprima": rilegge il testo
        # corrente dell'editor e forza il ridisegno immediato.
        self.previewCanvas.SetRefreshCallback(self._OnPreviewRefreshButton)
        # Filigrana iniziale in anteprima (se abilitata nelle preferenze)
        self.previewCanvas.SetWatermark(self._GetWatermarkConfig())
        # Pannello contenitore: Editor + barra zoom sotto l'editor (solo per l'editor).
        self._editorPanel = wx.Panel(self.frame)
        self.text.Reparent(self._editorPanel)
        self._editorZoomToolbar = self._BuildEditorZoomToolbar(self._editorPanel)
        _ed_sizer = wx.BoxSizer(wx.VERTICAL)
        # Barra zoom subito sotto la caption "Editor", sulla stessa riga
        # della barra dell'anteprima (stessa altezza).
        _ed_sizer.Add(self._editorZoomToolbar, 0, wx.EXPAND)
        _ed_sizer.Add(self.text, 1, wx.EXPAND)
        self._editorPanel.SetSizer(_ed_sizer)
        self._UpdateEditorZoomToolbar()
        self._AlignEditorZoomToolbarHeight()
        self._mgr.AddPane(
            self._editorPanel,
            aui.AuiPaneInfo()
                .Center()
                .Name('_main')
                .Caption(self._PaneTitle(_('Editor'), 'SOURCE'))
                .CaptionVisible(True)
                .CloseButton(False)
                .MaximizeButton(False)
                .Floatable(False)
                .Movable(False)
                .PaneBorder(False)
        )
        _preview_min = wx.Size(370, 530) if getattr(self.pref, 'previewMinSize', True) else wx.Size(-1, -1)
        self.AddPane(self.previewCanvas.main_panel,
                     aui.AuiPaneInfo().Right().BestSize(370, 530).MinSize(_preview_min),
                     _('Songpress++ Page'), 'preview')
        # "Pagina X di Y" tra parentesi nel titolo del pannello anteprima
        self.previewCanvas.SetPageInfoCallback(self._OnPreviewPageInfo)
        self.previewCanvas.main_panel.Bind(wx.adv.EVT_HYPERLINK, self.OnCopyAsImage, self.previewCanvas.link)

        # ── Caption bar personalizzata per Editor e Anteprima ──────────
        class _SongpressDockArt(aui.AuiDefaultDockArt):
            """Colora la caption bar in base al nome del pannello:
               - '_main'   (Editor)    → colore pref.captionEditorActiveHex
               - 'preview' (Anteprima) → colore pref.captionPreviewActiveHex
            I colori attivo/inattivo sono calcolati automaticamente dal colore base.
            """

            def __init__(self, pref):
                super().__init__()
                self._pref = pref
                self._ApplyMenuFont()

            def Init(self, *a, **k):
                r = super().Init(*a, **k)
                self._ApplyMenuFont()
                return r

            def _ApplyMenuFont(self):
                """Scritte delle caption (Editor / Pagina Songpress++) con lo
                stesso font, e quindi la stessa altezza, delle voci di menu."""
                try:
                    font = wx.Font(wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT))
                    font.SetWeight(wx.FONTWEIGHT_NORMAL)
                    self._caption_font = font
                    self.SetFont(aui.AUI_DOCKART_CAPTION_FONT, font)
                    dc = wx.ScreenDC()
                    dc.SetFont(font)
                    h = dc.GetTextExtent(u"Ag")[1]
                    self.SetMetric(aui.AUI_DOCKART_CAPTION_SIZE, h + 8)
                except Exception:
                    pass

            @staticmethod
            def _hex_to_colour(h, fallback):
                try:
                    h = h.strip().lstrip('#')
                    if len(h) == 6:
                        return wx.Colour(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
                except Exception:
                    pass
                return fallback

            @staticmethod
            def _darken(c, f=0.75):
                return wx.Colour(int(c.Red()*f), int(c.Green()*f), int(c.Blue()*f))

            @staticmethod
            def _lighten(c, f=1.5):
                return wx.Colour(min(255, int(c.Red()*f)), min(255, int(c.Green()*f)), min(255, int(c.Blue()*f)))

            def DrawCaption(self, dc, window, text, rect, pane):
                name = pane.name if pane else ''
                active = bool(pane and pane.HasFlag(pane.optionActive))
                if name == '_main':
                    base = self._hex_to_colour(
                        getattr(self._pref, 'captionEditorActiveHex', '#4682C8'),
                        wx.Colour(70, 130, 200)
                    )
                elif name == 'preview':
                    base = self._hex_to_colour(
                        getattr(self._pref, 'captionPreviewActiveHex', '#329B82'),
                        wx.Colour(50, 155, 130)
                    )
                else:
                    super().DrawCaption(dc, window, text, rect, pane)
                    return
                if active:
                    c1, c2 = base, self._darken(base)
                else:
                    c1, c2 = self._lighten(base), base
                dc.GradientFillLinear(rect, c1, c2, wx.SOUTH)
                dc.SetTextForeground(wx.WHITE if active else wx.Colour(40, 40, 40))
                dc.SetFont(self._caption_font)
                w, h = dc.GetTextExtent(text)
                dc.DrawText(text, rect.x + 4, rect.y + (rect.height - h) // 2)

        self._dockArt = _SongpressDockArt(self.pref)
        self._mgr.SetArtProvider(self._dockArt)
        # ───────────────────────────────────────────────────────────────

        # Cambio tema del desktop a caldo (soprattutto Linux/GTK): senza questo
        # gestore, la cornice AUI e la toolbar dell'anteprima restano sui colori
        # del vecchio tema finché non si riavvia il programma. Windows aggiorna
        # i controlli standard da solo, ma la dock-art AUI va comunque re-inizializzata.
        self.frame.Bind(wx.EVT_SYS_COLOUR_CHANGED, self._OnSysColourChanged)
        # Su wxGTK EVT_SYS_COLOUR_CHANGED non scatta e la palette wx è congelata
        # all'avvio: ci agganciamo quindi direttamente al segnale di GTK per
        # sapere quando l'utente cambia tema, e forziamo il ridisegno.
        self._StartThemeWatch()

        # ── Toolbars (Standard, Format, Insert) ──────────────────────
        self._BuildToolbars()
        self._ApplyMainToolBarVisibility()
        self._ApplyFormatToolBarVisibility()
        self._ApplyInsertToolBarVisibility()
        self._ApplyViewToolBarVisibility()
        self._FinalizeToolbarLayout()
        # ─────────────────────────────────────────────────────────────

        self.BindMyMenu()
        self._InstallCreateTemplateMenu()
        self._BuildNewFromTemplateMenu()
        # Righello a schermo (Strumenti -> Righello a schermo)
        self._InstallScreenRuler()
        # Rigenera il sottomenu "Nuovo da template" a ogni apertura del menu
        # File, così template aggiunti/rinominati/eliminati compaiono subito,
        # senza dover riavviare l'applicazione.
        self.frame.Bind(wx.EVT_MENU_OPEN, self._OnMenuOpen)
        # Rilettura degli appunti per «Incolla accordi» solo quando serve
        self._pasteChordsDirty = True
        self.frame.Bind(wx.EVT_ACTIVATE, self._MarkPasteChordsDirty)
        self.frame.Bind(wx.EVT_MENU, self._MarkPasteChordsDirty)
        self.frame.Bind(EVT_TEXT_CHANGED, self.OnTextChanged)
        self.frame.Bind(wx.EVT_CHAR_HOOK, self._OnGlobalCharHook)
        self.exportMenuId = xrc.XRCID('export')
        self.saveMenuId = xrc.XRCID('save')
        self.readOnlyMenuId = xrc.XRCID('readOnly')
        self.exportToClipboardAsAVectorImage = xrc.XRCID('exportToClipboardAsAVectorImage')
        self.exportAsEmfMenuId = xrc.XRCID('exportAsEmf')
        self.cutMenuId = xrc.XRCID('cut')
        self.copyMenuId = xrc.XRCID('copy')
        self.copyAsImageMenuId = xrc.XRCID('copyAsImage')
        self.pasteMenuId = xrc.XRCID('paste')
        self.pasteChordsMenuId = xrc.XRCID('pasteChords')
        self.integrateChordsMenuId = xrc.XRCID('integrateChords')
        self.convertTabMenuId = xrc.XRCID('convertTabToChordpro')
        self.chordProImportMenuId = xrc.XRCID('chordProImport')
        self.undoMenuId = xrc.XRCID('undo')
        self.redoMenuId = xrc.XRCID('redo')
        self.propagateVerseChordsMenuId = xrc.XRCID('propagateVerseChords')
        self.propagateChorusChordsMenuId = xrc.XRCID('propagateChorusChords')
        self.removeChordsMenuId = xrc.XRCID('removeChords')
        self.labelVersesMenuId = xrc.XRCID('labelVerses')
        self.noChordsMenuId = xrc.XRCID('noChords')
        self.oneVerseForEachChordPatternMenuId = xrc.XRCID('oneVerseForEachChordPattern')
        self.wholeSongMenuId = xrc.XRCID('wholeSong')
        self.chordsAboveMenuId = xrc.XRCID('chordsAbove')
        self.chordsBelowMenuId = xrc.XRCID('chordsBelow')
        self.spellLiveMenuId = xrc.XRCID('spellLive')
        if platform.system() != 'Windows':
            self.menuBar.GetMenu(0).FindItemById(self.exportMenuId).GetSubMenu().Delete(self.exportAsEmfMenuId)
        self._LocalizeClipboardMenuLabel()
        self._chord_dialog_pinned = False   # True = keep insert-chord dialog open after OK
        self._showPageBreakLines = True
        self._showColumnBreakLines = True
        self._showDurationBeats = True
        self._showComments = self._ReadArrowVisible('show_comments')
        self._showVoicing = self._ReadArrowVisible('show_voicing')
        self._showKeyboards = self._ReadArrowVisible('show_keyboards')
        self._watermarkMenuId = xrc.XRCID('watermark')
        self._showPageBreakLinesMenuId = xrc.XRCID('showPageBreakLines')
        self._showColumnBreakLinesMenuId = xrc.XRCID('showColumnBreakLines')
        self._showDurationBeatsMenuId = xrc.XRCID('showDurationBeats')
        self._showVoicingMenuId = xrc.XRCID('showVoicing')
        self._showArrowsMenuId = xrc.XRCID('showArrows')
        self._showCommentsMenuId = xrc.XRCID('showComments')
        self._showKeyboardsMenuId = xrc.XRCID('showKeyboards')
        self._SyncArrowMenuChecks()
        self._BindMetadataOnPageMenu()
        self._showHoverHelpMenuId = xrc.XRCID('showHoverHelp')
        self._SyncHoverHelpUI()
        self._ApplyHoverHelpMenuIcon()
        self._restartMenuId = xrc.XRCID('restart')
        self._ApplyRestartMenuVisibility()
        self.findReplaceDialog = None
        self._lastFindSt    = ''
        self._lastFindFlags = 0
        self._lastFindDown  = True
        self.CheckLabelVerses()
        self.CheckChordsPosition()
        # allinea la spunta "ondina live" all'eventuale attivazione all'avvio
        self.menuBar.Check(self.spellLiveMenuId, self.speller.is_live())
        self.SetFont()
        self.text.SetFont(self.pref.editorFace, self.pref.editorSize)
        self.text.SetBgColour(getattr(self.pref, 'editorBgHex', '#FFFFFF'))
        self.text.SetSelColour(getattr(self.pref, 'selColourHex', '#3399FF'))
        self.text.SetCaretColour(getattr(self.pref, 'caretColourHex', '#000000'))
        _sc = getattr(self.pref, 'syntaxColours', {})
        for _k, _sid in [('normal', 11), ('chorus', 15), ('chord', 12), ('command', 13), ('attr', 14), ('comment', 16), ('tabgrid', 17)]:
            if _k in _sc:
                self.text.SetSyntaxColour(_sid, _sc[_k])
        self.text.ApplyMultiCursor(getattr(self.pref, 'multiCursor', False))
        self._applyKlavierHighlightColor()
        self._applyFingerNumColor()
        self._UpdateStatusIndicators()
        self._UpdateReadOnlyStatus()
        self._UpdateReadOnlyMenuIcon()
        # Se la perspective è stata salvata prima dell'introduzione della barra
        # "Editor" sul pannello centrale, va resettata una volta sola.
        self.config.SetPath('/SDIMainFrame')
        if not self.config.ReadBool('EditorCaptionPane', False):
            self.config.DeleteEntry('Perspective', False)
            self.config.WriteBool('EditorCaptionPane', True)
        # show=False: la finestra viene mostrata solo dopo RestoreWindowGeometry
        # (vedi Thaw + Show piu' sotto), cosi' non compare in posizione di
        # default per poi saltare (lampeggio all'avvio).
        self.FinalizePaneInitialization(show=False)
        # Reassign caption value to override caption saved in preferences (it could be another language)
        self._mgr.GetPane('_main').caption = self._PaneTitle(_('Editor'), 'SOURCE')
        self._OnPreviewPageInfo(self.previewCanvas._page_info)
        self._mgr.GetPane('standard').caption = _('Standard')
        self._mgr.GetPane('format').caption = _('Format')
        self._mgr.GetPane('insert').caption = _('Insert')
        # LoadPerspective sovrascrive MinSize: lo reimponiamo sempre dopo
        self._ApplyPreviewMinSize()
        # LoadPerspective sovrascrive anche i BestSize dei pane toolbar
        # con i valori salvati (potenzialmente obsoleti): richiamo
        # _FinalizeToolbarLayout per ricalcolare i BestSize reali dal
        # contenuto delle toolbar ed evitare spazio bianco a destra.
        self._FinalizeToolbarLayout()
        self._ApplyZoomIconSize()
        self._UpdateBreakLinesMenuState()
        wx.CallAfter(self._SyncPreviewToggleButton)
        self.RestoreWindowGeometry()
        # Thaw corrisponde al Freeze chiamato in FinalizePaneInitialization()
        # prima di frame.Show(). A questo punto posizione e dimensione sono
        # già corrette: il primo repaint mostra la finestra già definitiva.
        try:
            self.frame.Thaw()
        except Exception:
            pass
        # Geometria definitiva, ma dopo l'avvio restano assestamenti differiti
        # (riassetto icone/anteprima in _realign, allargamento dock in
        # _EnsurePreviewWidth dopo 300 ms): se la finestra fosse gia' visibile
        # si vedrebbero come lampeggio. La mostriamo quando sono finiti.
        # Col dialogo di primo avvio (ShowModal subito sotto) serve invece
        # mostrarla subito.
        if 'firstTimeEasyKey' in self.pref.notices:
            self.frame.Show()
        else:
            self._revealTimer = wx.CallLater(450, self._RevealFrame)
        if 'firstTimeEasyKey' in self.pref.notices:
            msg = _(
                "You are not a skilled guitarist? Songpress++ can help you: when you open a song, it can detect if chords are difficult. If this is the case, Songpress++ will alert you, and offer to transpose your song to the easiest key, automatically.\n\nDo you want to turn this option on?")
            d = wx.MessageDialog(self.frame, msg, _("Songpress++"), wx.YES_NO | wx.ICON_QUESTION)
            if d.ShowModal() == wx.ID_YES:
                self.pref.autoAdjustEasyKey = True
                msg = _(
                    "Please take a minute to set up your skill as a guitarist. For each group of chords, tell Songpress++ how much you like them.")
                d = wx.MessageDialog(self.frame, msg, _("Songpress++"), wx.OK)
                d.ShowModal()
                f = MyPreferencesDialog(self.frame, self.pref, easyChords,
                                            previewCanvas=self.previewCanvas)
                f.notebook.SetSelection(1)
                if f.ShowModal() == wx.ID_OK:
                    self.text.SetFont(self.pref.editorFace, int(self.pref.editorSize))
                    self.SetDefaultExtension(self.pref.defaultExtension)

    def _RevealFrame(self):
        """Mostra la finestra a fine assestamento iniziale (vedi __init__)."""
        try:
            if getattr(self, '_closing', False):
                return
            if self.frame and not self.frame.IsShown():
                self.frame.Show()
        except Exception:
            # Meglio mostrare comunque la finestra che lasciarla nascosta.
            try:
                self.frame.Show()
            except Exception:
                pass

    # ── Barra zoom dell'editor (sotto l'editor, agisce solo su di esso) ──
    _EDITOR_ZOOM_ICON_SIZE = 16   # px: stessa dimensione delle icone +/- della pagina Songpress++

    def _EditorZoomIcon(self, name, size=None):
        """Carica l'icona: 1) SVG da img/vector, 2) PNG omonimo da img/,
        3) icona di sistema, 4) bitmap vuota."""
        if size is None:
            size = self._EDITOR_ZOOM_ICON_SIZE
        path = glb.AddPath('img/vector/' + name)
        try:
            bb = wx.BitmapBundle.FromSVGFile(path, wx.Size(size, size))
            if bb.IsOk():
                return bb
        except Exception:
            pass
        # 2) ripiego PNG: img/<stesso nome>.png (es. zoom_out.png)
        try:
            _png = glb.AddPath('img/' + os.path.splitext(name)[0] + '.png')
            if os.path.isfile(_png):
                _img = wx.Image(_png, wx.BITMAP_TYPE_PNG)
                if _img.IsOk():
                    if _img.GetWidth() != size or _img.GetHeight() != size:
                        _img = _img.Scale(size, size, wx.IMAGE_QUALITY_HIGH)
                    return wx.BitmapBundle(wx.Bitmap(_img))
        except Exception:
            pass
        # 3) ultimo ripiego: icona di sistema
        try:
            return wx.BitmapBundle(wx.ArtProvider.GetBitmap(
                wx.ART_UNDO if 'rip' in name else (wx.ART_PLUS if name == 'zoom_in.svg' else wx.ART_MINUS), wx.ART_TOOLBAR, wx.Size(size, size)))
        except Exception:
            return wx.BitmapBundle(wx.Bitmap(size, size))

    def _ApplyZoomIconSize(self):
        """Applica la dimensione icone delle preferenze (toolbarIconSize) alle
        barre zoom di editor e anteprima, riallineandone l'altezza."""
        try:
            px = int(self.pref.toolbarIconPx)
        except Exception:
            px = 16
        self._EDITOR_ZOOM_ICON_SIZE = px
        try:
            self._edZoomOutBtn.SetBitmap(self._EditorZoomIcon('zoom_out.svg', px))
            self._edZoomInBtn.SetBitmap(self._EditorZoomIcon('zoom_in.svg', px))
            self._edZoomResetBtn.SetBitmap(self._EditorZoomIcon('zoom_rip.svg', px))
            for b in (self._edZoomOutBtn, self._edZoomInBtn, self._edZoomResetBtn):
                b.SetMinSize(wx.Size(px + 6, px + 6))
                b.SetMaxSize(wx.Size(px + 6, px + 6))
                b.SetSize(wx.Size(px + 6, px + 6))
        except Exception:
            pass
        try:
            self.previewCanvas.SetZoomIconSize(px)
        except Exception:
            pass
        # L'altezza della barra anteprima cambia dopo il layout: riallinea dopo
        def _realign():
            try:
                self._AlignEditorZoomToolbarHeight()
            except Exception:
                pass
            try:
                if not getattr(self, '_closing', False):
                    # La larghezza minima del pannello dipende dalle icone.
                    # Freeze/Thaw: il riassetto AUI avviene dopo che la finestra
                    # e' gia' visibile, e senza congelamento si vede "lampeggiare".
                    self.frame.Freeze()
                    try:
                        self._ApplyPreviewMinSize()
                        self._mgr.Update()
                    finally:
                        self.frame.Thaw()
                    wx.CallAfter(self._AfterIconSizeLayout, px)
                    # Ripasso a layout/geometria finestra ormai definitivi
                    # (avvio e riavvio: la perspective salvata puo' essere stretta)
                    wx.CallLater(300, self._EnsurePreviewWidth)
            except Exception:
                pass
        wx.CallAfter(_realign)

    def _BuildEditorZoomToolbar(self, parent):
        """Barra zoom: pannello con sizer orizzontale, controlli centrati in verticale."""
        bar = wx.Panel(parent)
        row = wx.BoxSizer(wx.HORIZONTAL)

        def _icon_btn(name, tip):
            b = wx.BitmapButton(bar, wx.ID_ANY, self._EditorZoomIcon(name),
                                style=wx.BU_EXACTFIT | wx.BORDER_NONE)
            b.SetToolTip(tip)
            return b

        self._edZoomOutBtn = _icon_btn('zoom_out.svg', _('Zoom out editor text'))
        self._edZoomInBtn = _icon_btn('zoom_in.svg', _('Zoom in editor text'))
        # Cursore dello zoom (punti Scintilla: da -10 a +20), come nell'anteprima
        self._edZoomSlider = wx.Slider(bar, wx.ID_ANY, 0, -10, 20, size=wx.Size(120, -1),
                                       style=wx.SL_HORIZONTAL)
        self._edZoomSlider.SetToolTip(_('Editor zoom'))
        self._edZoomLabel = wx.StaticText(bar, wx.ID_ANY, '100%', size=wx.Size(48, -1),
                                          style=wx.ALIGN_CENTRE_HORIZONTAL)
        self._edZoomResetBtn = _icon_btn('zoom_rip.svg', _('Reset editor zoom to 100%'))
        self._edZoomResetBtn.SetToolTip(_('Reset editor zoom to 100%'))

        row.AddSpacer(6)
        row.Add(self._edZoomOutBtn, 0, wx.ALIGN_CENTER_VERTICAL)
        row.Add(self._edZoomSlider, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 4)
        row.Add(self._edZoomInBtn, 0, wx.ALIGN_CENTER_VERTICAL)
        row.Add(self._edZoomLabel, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 6)
        row.Add(self._edZoomResetBtn, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 4)
        bar.SetSizer(row)

        self._edZoomOutBtn.Bind(wx.EVT_BUTTON, self._OnEditorZoomOut)
        self._edZoomInBtn.Bind(wx.EVT_BUTTON, self._OnEditorZoomIn)
        self._edZoomResetBtn.Bind(wx.EVT_BUTTON, self._OnEditorZoomReset)
        self._edZoomSlider.Bind(wx.EVT_SLIDER, self._OnEditorZoomSlider)
        # Sincronizza anche con lo zoom fatto con Ctrl+rotellina
        self.text.Bind(wx.stc.EVT_STC_ZOOM, lambda e: (self._UpdateEditorZoomToolbar(), e.Skip()))
        return bar

    def _OnEditorZoomReset(self, evt):
        self.text.SetZoom(0)
        self._UpdateEditorZoomToolbar()

    def _OnEditorZoomSlider(self, evt):
        self.text.SetZoom(self._edZoomSlider.GetValue())
        self._UpdateEditorZoomToolbar()

    def _AlignEditorZoomToolbarHeight(self):
        """Porta la barra zoom dell'editor alla stessa altezza di quella dell'anteprima."""
        tb = getattr(self, '_editorZoomToolbar', None)
        if tb is None:
            return
        # Altezza = quella (calcolata dal contenuto) della barra dell'anteprima,
        # che ha 2 px di margine sopra e sotto: le due barre restano uguali
        # al variare della dimensione delle icone.
        h = -1
        try:
            pt = self.previewCanvas._tb_panel
            pt.InvalidateBestSize()
            pt.Layout()
            h = pt.GetSizer().CalcMin().GetHeight()
        except Exception:
            h = -1
        if h <= 0:
            tb.SetMinSize(wx.Size(-1, -1))
            tb.SetMaxSize(wx.Size(-1, -1))
            tb.InvalidateBestSize()
            h = tb.GetBestSize().GetHeight() + 4
        tb.SetMinSize(wx.Size(-1, -1))
        tb.SetMaxSize(wx.Size(-1, -1))
        tb.SetMinSize(wx.Size(-1, h))
        tb.SetMaxSize(wx.Size(-1, h))
        tb.SetSize(wx.Size(-1, h))
        try:
            self._editorPanel.Layout()
        except Exception:
            pass

    def _UpdateEditorZoomToolbar(self):
        tb = getattr(self, '_editorZoomToolbar', None)
        if tb is None:
            return
        z = self.text.GetZoom()
        self._edZoomOutBtn.Enable(z > -10)
        self._edZoomInBtn.Enable(z < 20)
        if self._edZoomSlider.GetValue() != z:
            self._edZoomSlider.SetValue(max(-10, min(20, z)))
        try:
            base = max(1, int(self.pref.editorSize))
        except Exception:
            base = 10
        self._edZoomLabel.SetLabel('%d%%' % round(max(1, base + z) * 100.0 / base))

    def _OnEditorZoomIn(self, evt):
        self.text.ZoomIn()
        self._UpdateEditorZoomToolbar()

    def _OnEditorZoomOut(self, evt):
        self.text.ZoomOut()
        self._UpdateEditorZoomToolbar()

    def OnClose(self, evt):
        self._closing = True
        if hasattr(self, '_lockKeysTimer') and self._lockKeysTimer.IsRunning():
            self._lockKeysTimer.Stop()
        self._StopThemeWatch()
        # Ferma timer/finestra fullscreen dell'anteprima prima della chiusura
        pc = getattr(self, 'previewCanvas', None)
        if pc is not None:
            try:
                pc.Shutdown()
            except Exception:
                pass
        self.SaveWindowGeometry()
        self._SavePageMargins()
        self._SaveTempoDisplay()
        self._SaveGuidePrefs()
        self._SaveKlavierColour()
        self._SaveKlavierMiddleCColour()
        self._SaveCustomColours()
        self.pref.Save()
        self.config.Flush()
        super().OnClose(evt)

    def _RefreshThemeColours(self):
        """Riapplica il tema corrente a dock-art AUI e anteprima, senza riavvio.

        Su Linux i pannelli tornano a seguire il tema GTK (via wx.NullColour) e
        vengono ridisegnati. Su Windows resta un semplice refresh, innocuo.
        """
        try:
            # Prova a rileggere le metriche/colori (utile su Windows).
            if getattr(self, '_dockArt', None) is not None and hasattr(self._dockArt, 'Init'):
                self._dockArt.Init()
        except Exception:
            pass
        try:
            if getattr(self, 'previewCanvas', None) is not None and \
               hasattr(self.previewCanvas, 'RefreshSystemColours'):
                self.previewCanvas.RefreshSystemColours()
        except Exception:
            pass
        try:
            self._mgr.Update()
        except Exception:
            pass
        try:
            self.frame.Refresh()
        except Exception:
            pass

    def _OnSysColourChanged(self, evt):
        """Gestore EVT_SYS_COLOUR_CHANGED (affidabile solo su Windows)."""
        self._RefreshThemeColours()
        evt.Skip()

    def _StartThemeWatch(self):
        """Aggancia il segnale GTK di cambio tema (Linux). No-op altrove.

        wx non ci avvisa dei cambi tema su GTK, ma GTK sì: ci colleghiamo a
        GtkSettings ('gtk-theme-name' e 'gtk-application-prefer-dark-theme').
        Se PyGObject non è disponibile, semplicemente non facciamo nulla.
        """
        self._gtk_settings = None
        self._gtk_handlers = []
        try:
            import gi
            gi.require_version('Gtk', '3.0')
            from gi.repository import Gtk
            settings = Gtk.Settings.get_default()
            if settings is not None:
                self._gtk_settings = settings
                self._gtk_handlers.append(
                    settings.connect('notify::gtk-theme-name', self._OnGtkThemeChanged))
                self._gtk_handlers.append(
                    settings.connect('notify::gtk-application-prefer-dark-theme',
                                     self._OnGtkThemeChanged))
        except Exception:
            self._gtk_settings = None
            self._gtk_handlers = []

    def _OnGtkThemeChanged(self, *args):
        """Callback dal loop GTK: rimanda il refresh al loop wx con CallAfter."""
        try:
            wx.CallAfter(self._RefreshThemeColours)
        except Exception:
            pass

    def _StopThemeWatch(self):
        """Scollega i segnali GTK alla chiusura."""
        try:
            s = getattr(self, '_gtk_settings', None)
            if s is not None:
                for h in getattr(self, '_gtk_handlers', []):
                    try:
                        s.disconnect(h)
                    except Exception:
                        pass
            self._gtk_settings = None
            self._gtk_handlers = []
        except Exception:
            pass

    def _RestartMenuBitmap(self):
        """Icona 16x16 della voce 'Riavvia Songpress++': prima scelta
        img/vector/restart.svg, ripiego img/restart.png. None se mancano
        entrambe."""
        try:
            bmp = self._vectorToolbarBitmap('img/restart.png', 16)
            if bmp is not None:
                return bmp
            path = glb.AddPath('img/restart.png')
            if os.path.isfile(path):
                img = wx.Image(path, wx.BITMAP_TYPE_PNG)
                if img.IsOk():
                    if img.GetWidth() != 16 or img.GetHeight() != 16:
                        img = img.Scale(16, 16, wx.IMAGE_QUALITY_HIGH)
                    return wx.Bitmap(img)
        except Exception:
            pass
        return None

    def _ApplyRestartMenuVisibility(self):
        """Mostra o nasconde la voce 'Riavvia Songpress++' nel menu File
        in base alla preferenza showRestartMenuItem.

        wxWidgets non supporta Show/Hide diretto sulle voci di menu:
        si rimuove la voce (e il separatore sopra) e la si reinserisce
        nella posizione originale quando torna visibile.
        """
        show = getattr(self.pref, 'showRestartMenuItem', True)
        file_menu = self.menuBar.GetMenu(0)

        # Cerca la posizione attuale dell'item restart (se presente)
        restart_pos = None
        for i in range(file_menu.GetMenuItemCount()):
            if file_menu.FindItemByPosition(i).GetId() == self._restartMenuId:
                restart_pos = i
                break

        if show and restart_pos is None:
            # Era nascosta: la reinseriamo appena prima della voce 'exit'
            exit_id = xrc.XRCID('exit')
            exit_pos = None
            for i in range(file_menu.GetMenuItemCount()):
                if file_menu.FindItemByPosition(i).GetId() == exit_id:
                    exit_pos = i
                    break
            if exit_pos is not None:
                # Reinserisce il separatore e la voce
                file_menu.InsertSeparator(exit_pos)
                item = wx.MenuItem(file_menu, self._restartMenuId,
                                   _("Restart Songpress++"), _("Close and restart Songpress++"))
                bmp = self._RestartMenuBitmap()
                if bmp is not None:
                    item.SetBitmap(bmp)
                file_menu.Insert(exit_pos + 1, item)
                self.frame.Bind(wx.EVT_MENU, self.OnRestart, id=self._restartMenuId)

        elif show:
            # Voce creata dall'XRC (con il PNG): applica l'icona vettoriale
            item = file_menu.FindItemByPosition(restart_pos)
            bmp = self._RestartMenuBitmap()
            if bmp is not None:
                item.SetBitmap(bmp)

        elif not show and restart_pos is not None:
            # Rimuove la voce e il separatore immediatamente sopra
            file_menu.Remove(self._restartMenuId)
            # Controlla se la posizione precedente era un separatore
            if restart_pos > 0:
                prev = file_menu.FindItemByPosition(restart_pos - 1)
                if prev is not None and prev.IsSeparator():
                    file_menu.Remove(prev)

    def OnRestart(self, evt):
        """Salva le preferenze, chiude la finestra e riavvia Songpress++.

        Strategia di rilevamento del comando di avvio:

        1. Modalita' installata (uv tool install):
           La struttura su disco e':
             <INSTDIR>\\bin\\SongPressPlusPlus.exe   <- exe wrapper
             <INSTDIR>\\Scripts\\python.exe           <- sys.executable
           Si risale da Scripts\\ al padre (<INSTDIR>) e si cerca
           bin\\SongPressPlusPlus.exe.
           Se trovato, si usa quello come comando (nessun argomento extra).

        2. Modalita' sviluppo Thonny / script diretto:
           sys.argv[0] e' il percorso assoluto del .py
           -> [sys.executable, sys.argv[0]] + sys.argv[1:]

        3. Modalita' uv run / python -m:
           sys.argv[0] e' lo script o '-m ...'
           -> [sys.executable] + sys.argv
        """
        # --- 1. Cerca l'exe wrapper installato ---
        # Struttura uv tool install:
        #   <INSTDIR>\bin\SongPressPlusPlus.exe
        #   <INSTDIR>\tools\songpressplusplus\Scripts\python.exe  <- sys.executable
        # Risale: Scripts -> tools\songpressplusplus -> tools -> <INSTDIR> (3 livelli)
        exe_name = 'SongPressPlusPlus.exe'
        scripts_dir = os.path.dirname(os.path.abspath(sys.executable))
        install_root = os.path.dirname(os.path.dirname(os.path.dirname(scripts_dir)))
        installed_exe = os.path.join(install_root, 'bin', exe_name)
        if os.path.isfile(installed_exe):
            cmd = [installed_exe]
        else:
            # --- 2/3. Modalita' sviluppo (Thonny, uv run, python -m) ---
            argv = list(sys.argv)
            # Rendi assoluto argv[0] se e' un file relativo: il comando di
            # riavvio non deve dipendere dal cwd. Serve in particolare quando la
            # nuova istanza parte dal ramo systemd-run (avvio detachato senza
            # tty, es. `songpress++ >log 2>&1 </dev/null &`), dove il cwd non e'
            # garantito. Se argv[0] non e' un file su disco (es. nome di modulo)
            # viene lasciato invariato.
            if argv and os.path.isfile(argv[0]):
                argv[0] = os.path.abspath(argv[0])
            cmd = [sys.executable] + argv

        # --- Prima chiude QUESTA finestra, poi avvia la nuova istanza ----------
        # Se il documento ha modifiche non salvate, la chiusura mostra la
        # richiesta "Salvare?". In passato la nuova istanza veniva avviata
        # PRIMA della chiusura: mentre la richiesta era aperta (o se l'utente
        # annullava) la nuova istanza apriva il file dal disco e le finestre
        # restavano due, con la vecchia ancora in attesa. Ora il riavvio
        # procede solo se la chiusura va a buon fine; se l'utente annulla,
        # non parte nessuna seconda finestra. Il comportamento e' identico su
        # Windows e Linux (il ramo specifico per piattaforma e' solo
        # _SpawnDetached).
        try:
            closed = self.frame.Close()
        except Exception:
            closed = False
        if not closed:
            self._closing = False
            return

        # --- Rilascia il server single-instance PRIMA di avviare la nuova
        #     istanza (porta 127.0.0.1:47833, vedi SDIMainFrame). La chiamata
        #     e' idempotente: OnClose l'ha gia' richiamata come no-op.
        self._StopSingleInstanceServer()

        # --- Avvia la nuova istanza (detachata dallo scope corrente) ---
        self._SpawnDetached(cmd)

    def _SpawnDetached(self, cmd):
        """Avvia *cmd* come processo indipendente che sopravvive alla chiusura
        di Songpress++.

        Su Windows: Popen normale.

        Su Linux/macOS ci sono due scenari con esigenze OPPOSTE:

        * Avvio dal MENU del desktop (KDE/GNOME): l'app non ha terminale di
          controllo e gira come processo principale di uno *scope* systemd
          transitorio (app-*.scope). setsid crea una nuova sessione ma NON
          cambia il cgroup: la nuova istanza resta nello stesso scope della
          vecchia e, quando questa esce e lo scope viene distrutto, systemd
          uccide tutto cio' che resta nel cgroup — compresa la nuova istanza.
          Qui serve avviarla in uno scope NUOVO e indipendente con
          `systemd-run --user --scope`, che evade dal cgroup morente ed eredita
          l'ambiente del chiamante (DISPLAY, WAYLAND_DISPLAY, DBUS…), quindi la
          GUI parte regolarmente.

        * Avvio da TERMINALE: l'app HA un terminale di controllo. Il semplice
          setsid basta gia' (nessuno scope da distruggere) e passare da
          systemd-run e' non solo inutile ma dannoso: dal terminale l'app puo'
          avere argv[0]/cwd relativi e la nuova istanza non partirebbe. Quindi
          in presenza di un tty usiamo il detach classico.

        Discriminante affidabile fra i due casi: la presenza di un terminale di
        controllo. Le GUI lanciate dal menu non ne hanno uno; quelle da shell
        si'. Fallback al detach classico se systemd-run manca o fallisce.
        """
        import shutil

        if wx.Platform == '__WXMSW__':
            subprocess.Popen(cmd)
            return

        # --- Linux / macOS ---
        # systemd-run SOLO per l'avvio da menu (nessun tty): e' il caso che
        # provoca il bug. Con un tty (avvio da terminale) usa il detach classico.
        if not self._HasControllingTty():
            xdg = os.environ.get('XDG_RUNTIME_DIR', '')
            have_user_systemd = bool(xdg) and os.path.isdir(os.path.join(xdg, 'systemd'))
            systemd_run = shutil.which('systemd-run') if have_user_systemd else None
            if systemd_run:
                scope_cmd = [
                    systemd_run, '--user', '--scope', '--quiet', '--collect', '--',
                ] + cmd
                try:
                    # start_new_session: stacca systemd-run anche da noi; quando
                    # usciamo viene reparentato all'init/user-manager e tiene in
                    # vita il nuovo scope, indipendente da quello morente.
                    subprocess.Popen(scope_cmd, start_new_session=True)
                    return
                except Exception:
                    pass  # fallback qui sotto

        # Detach classico: caso terminale, e fallback ovunque manchi systemd-run
        # o non ci sia uno scope systemd da cui evadere.
        subprocess.Popen(cmd, start_new_session=True)

    @staticmethod
    def _HasControllingTty():
        """True se il processo e' collegato a un terminale (avvio da shell).

        Le applicazioni lanciate dal menu del desktop hanno stdin/stdout/stderr
        collegati al journal o a /dev/null, non a un tty: quindi qui torna False
        e riconosciamo l'avvio da menu. Da terminale almeno uno dei tre fd e' un
        tty e torna True.
        """
        for fd in (0, 1, 2):
            try:
                if os.isatty(fd):
                    return True
            except OSError:
                pass
        return False

    def _BindMetadataOnPageMenu(self):
        """Collega le voci di Visualizza > Metadati in pagina (definite nei
        file XRC). Spunta presente = il valore compare in anteprima e in
        stampa; senza spunta la direttiva resta nel testo come solo
        metadato."""
        self._metadataOnlyIds = {}  # id voce di menu -> chiave
        for key, name in (('meta', 'metaOnPageMeta'),
                          ('tempo', 'metaOnPageTempo'),
                          ('time', 'metaOnPageTime'),
                          ('key', 'metaOnPageKey')):
            item_id = xrc.XRCID(name)
            self._metadataOnlyIds[item_id] = key
            self.frame.Bind(wx.EVT_MENU, self._OnToggleMetadataOnly, id=item_id)
            # la spunta si allinea da sola anche dopo le finestre di dialogo
            self.frame.Bind(wx.EVT_UPDATE_UI, self._OnUpdateMetadataOnly, id=item_id)

    def _IsMetadataOnly(self, key):
        if key == 'tempo':
            return getattr(self.pref, 'tempoDisplay', 0) == -1
        default = (key != 'meta')
        return not getattr(self.pref, key + 'Display', default)

    def _OnUpdateMetadataOnly(self, evt):
        key = self._metadataOnlyIds.get(evt.GetId())
        if key is not None:
            # nel menu la spunta indica «visibile»
            evt.Check(not self._IsMetadataOnly(key))

    def _OnToggleMetadataOnly(self, evt):
        key = self._metadataOnlyIds.get(evt.GetId())
        if key is not None:
            self.ToggleMetadataOnly(key)

    def ToggleMetadataOnly(self, key):
        """Attiva o disattiva «solo metadati» per 'meta', 'tempo', 'time' o
        'key'. Usata dal menu Visualizza > Metadati in pagina."""
        only = not self._IsMetadataOnly(key)
        if key == 'tempo':
            if only:
                # ricorda lo stile del tempo per ripristinarlo in seguito
                self.pref.tempoDisplayShown = getattr(self.pref, 'tempoDisplay', 0)
                self.pref.tempoDisplay = -1
            else:
                self.pref.tempoDisplay = getattr(self.pref, 'tempoDisplayShown', 0)
            self.previewCanvas.SetTempoDisplay(self.pref.tempoDisplay)
        else:
            setattr(self.pref, key + 'Display', not only)
            if key == 'time':
                self.previewCanvas.SetTimeDisplay(self.pref.timeDisplay)
            elif key == 'key':
                self.previewCanvas.SetKeyDisplay(self.pref.keyDisplay)
        self._SaveTempoDisplay()
        self.previewCanvas.Refresh(self._get_display_text(ignore_selection=True))

    def _SaveTempoDisplay(self):
        """Salva nel config le modalità di visualizzazione di tempo, misura,
        tonalità e {meta:} e le scrive subito su disco. Il percorso corrente
        del config viene ripristinato."""
        try:
            old = self.config.GetPath()
            self.config.SetPath('/TempoDisplay')
            td = getattr(self.pref, 'tempoDisplay', 0)
            self.config.Write('tempoDisplay', str(td))
            if td != -1:
                self.pref.tempoDisplayShown = td
            self.config.Write('tempoDisplayShown',
                              str(getattr(self.pref, 'tempoDisplayShown', 0)))
            self.config.SetPath('/TimeDisplay')
            self.config.Write('timeDisplay', '1' if getattr(self.pref, 'timeDisplay', True) else '0')
            self.config.SetPath('/KeyDisplay')
            self.config.Write('keyDisplay', '1' if getattr(self.pref, 'keyDisplay', True) else '0')
            self.config.SetPath('/MetaDisplay')
            self.config.Write('metaDisplay', '1' if getattr(self.pref, 'metaDisplay', False) else '0')
            self.config.SetPath(old)
            self.config.Flush()
        except Exception:
            pass

    def _LoadTempoDisplay(self):
        """Ripristina dal config le modalità di visualizzazione di tempo,
        misura, tonalità e {meta:}. Le voci assenti o non valide lasciano il
        valore predefinito."""
        try:
            old = self.config.GetPath()
            self.config.SetPath('/TempoDisplay')
            val = self.config.Read('tempoDisplay')
            if val in ('-1', '0', '1', '2', '3'):
                self.pref.tempoDisplay = int(val)
            val = self.config.Read('tempoDisplayShown')
            if val in ('0', '1', '2', '3'):
                self.pref.tempoDisplayShown = int(val)
            for group, name in (('/TimeDisplay', 'timeDisplay'),
                                ('/KeyDisplay', 'keyDisplay'),
                                ('/MetaDisplay', 'metaDisplay')):
                self.config.SetPath(group)
                val = self.config.Read(name)
                if val in ('0', '1'):
                    setattr(self.pref, name, val == '1')
            self.config.SetPath(old)
        except Exception:
            pass

    def _SaveGuidePrefs(self):
        """Salva le preferenze della guida rapida (zoom e tema) nel config."""
        try:
            self.config.SetPath('/GuidePrefs')
            self.config.Write('zoom', str(getattr(self.pref, 'guideZoom', 100)))
            self.config.Write('darkMode', '1' if getattr(self.pref, 'guideDarkMode', False) else '0')
        except Exception:
            pass

    def _LoadGuidePrefs(self):
        """Ripristina le preferenze della guida rapida (zoom e tema) dal config."""
        try:
            self.config.SetPath('/GuidePrefs')
            val = self.config.Read('zoom')
            if val:
                self.pref.guideZoom = max(50, min(200, int(val)))
            else:
                self.pref.guideZoom = 100
            val = self.config.Read('darkMode')
            self.pref.guideDarkMode = (val == '1')
        except Exception:
            self.pref.guideZoom = 100
            self.pref.guideDarkMode = False

    def _SaveKlavierColour(self):
        """Salva il colore dei tasti klavier nel config."""
        try:
            self.config.SetPath('/KlavierColour')
            self.config.Write('highlightHex', getattr(self.pref, 'klavierHighlightHex', '#D23C3C'))
        except Exception:
            pass

    def _SaveKlavierMiddleCColour(self):
        """Salva il colore del puntino sul DO centrale nel config."""
        try:
            old = self.config.GetPath()
            self.config.SetPath('/KlavierMiddleC')
            self.config.Write('hex', getattr(self.pref, 'klavierMiddleCHex', '#464646'))
            self.config.SetPath(old)
        except Exception:
            pass

    def _LoadKlavierMiddleCColour(self):
        """Ripristina il colore del puntino sul DO centrale dal config."""
        try:
            old = self.config.GetPath()
            self.config.SetPath('/KlavierMiddleC')
            val = self.config.Read('hex')
            self.config.SetPath(old)
            if val and wx.Colour(val).IsOk():
                self.pref.klavierMiddleCHex = val
        except Exception:
            pass

    def _LoadKlavierColour(self):
        """Ripristina il colore dei tasti klavier dal config."""
        try:
            self.config.SetPath('/KlavierColour')
            val = self.config.Read('highlightHex')
            if val:
                self.pref.klavierHighlightHex = val
        except Exception:
            pass

    def _SaveCustomColours(self):
        """Salva i colori personalizzati dei due ColourDialog nel config."""
        try:
            self.config.SetPath('/CustomColoursKlavier')
            for i, hex_str in enumerate(getattr(self.pref, 'customColoursKlavier', [])[:16]):
                self.config.Write('colour%d' % i, hex_str)
            self.config.SetPath('/CustomColoursEditorBg')
            for i, hex_str in enumerate(getattr(self.pref, 'customColoursEditorBg', [])[:16]):
                self.config.Write('colour%d' % i, hex_str)
            self.config.SetPath('/CustomColoursSelColour')
            for i, hex_str in enumerate(getattr(self.pref, 'customColoursSelColour', [])[:16]):
                self.config.Write('colour%d' % i, hex_str)
            self.config.SetPath('/CustomColoursCapEditor')
            for i, hex_str in enumerate(getattr(self.pref, 'customColoursCapEditor', [])[:16]):
                self.config.Write('colour%d' % i, hex_str)
            self.config.SetPath('/CustomColoursCapPreview')
            for i, hex_str in enumerate(getattr(self.pref, 'customColoursCapPreview', [])[:16]):
                self.config.Write('colour%d' % i, hex_str)
        except Exception:
            pass

    def _LoadCustomColours(self):
        """Ripristina i colori personalizzati dei due ColourDialog dal config."""
        try:
            self.config.SetPath('/CustomColoursKlavier')
            self.pref.customColoursKlavier = [
                self.config.Read('colour%d' % i) or '#FFFFFF' for i in range(16)
            ]
        except Exception:
            self.pref.customColoursKlavier = ['#FFFFFF'] * 16
        try:
            self.config.SetPath('/CustomColoursEditorBg')
            self.pref.customColoursEditorBg = [
                self.config.Read('colour%d' % i) or '#FFFFFF' for i in range(16)
            ]
        except Exception:
            self.pref.customColoursEditorBg = ['#FFFFFF'] * 16
        try:
            self.config.SetPath('/CustomColoursSelColour')
            self.pref.customColoursSelColour = [
                self.config.Read('colour%d' % i) or '#FFFFFF' for i in range(16)
            ]
        except Exception:
            self.pref.customColoursSelColour = ['#FFFFFF'] * 16
        try:
            self.config.SetPath('/CustomColoursCapEditor')
            self.pref.customColoursCapEditor = [
                self.config.Read('colour%d' % i) or '#FFFFFF' for i in range(16)
            ]
        except Exception:
            self.pref.customColoursCapEditor = ['#FFFFFF'] * 16
        try:
            self.config.SetPath('/CustomColoursCapPreview')
            self.pref.customColoursCapPreview = [
                self.config.Read('colour%d' % i) or '#FFFFFF' for i in range(16)
            ]
        except Exception:
            self.pref.customColoursCapPreview = ['#FFFFFF'] * 16

    def SaveWindowGeometry(self):
        """Save window size, position and maximized state to config."""
        if not getattr(self.pref, 'saveWindowGeometry', True):
            return
        try:
            maximized = self.frame.IsMaximized()
            self.config.SetPath('/Window')
            self.config.Write('maximized', '1' if maximized else '0')
            if not maximized:
                x, y = self.frame.GetPosition()
                w, h = self.frame.GetSize()
                self.config.Write('x', str(x))
                self.config.Write('y', str(y))
                self.config.Write('w', str(w))
                self.config.Write('h', str(h))
        except Exception:
            pass

    def RestoreWindowGeometry(self):
        """Restore window size and position from config, with multimonitor safety."""
        if not getattr(self.pref, 'saveWindowGeometry', True):
            return
        try:
            self.config.SetPath('/Window')
            maximized = self.config.Read('maximized')
            x = self.config.Read('x')
            y = self.config.Read('y')
            w = self.config.Read('w')
            h = self.config.Read('h')
            if w and h:
                w, h = int(w), int(h)
                # Enforce minimum size
                w = max(w, 400)
                h = max(h, 300)
                if x and y:
                    x, y = int(x), int(y)
                    # Verify that the saved position is visible on at least one connected display
                    visible = False
                    for i in range(wx.Display.GetCount()):
                        display = wx.Display(i)
                        client_rect = display.GetClientArea()
                        # The window is considered visible if at least its top-left
                        # 100x50 px area falls inside the display's client area
                        if (client_rect.Contains(wx.Point(x + 100, y + 50)) or
                                client_rect.Contains(wx.Point(x, y))):
                            visible = True
                            break
                    if visible:
                        self.frame.SetPosition(wx.Point(x, y))
                    else:
                        # Off-screen: centre on primary display
                        self.frame.Centre()
                self.frame.SetSize(wx.Size(w, h))
            if maximized == '1':
                self.frame.Maximize(True)
        except Exception:
            pass

    def BindMyMenu(self):
        """Bind a menu item, by xrc name, to a handler"""

        def Bind(handler, xrcname):
            self.Bind(wx.EVT_MENU, handler, xrcname)

        Bind(self.OnToggleReadOnly, 'readOnly')
        Bind(self.OnCopyAsImage, 'exportToClipboardAsAVectorImage')
        Bind(self.OnExportAsSvg, 'exportAsSvg')
        Bind(self.OnExportAsEmf, 'exportAsEmf')
        Bind(self.OnExportAsPng, 'exportAsPng')
        Bind(self.OnExportAsHtml, 'exportAsHtml')
        Bind(self.OnExportAsTab, 'exportAsTab')
        Bind(self.OnExportAsPptx, 'exportAsPptx')
        Bind(self.OnExportAsPdf, 'exportAsPdf')
        Bind(self.OnSongbook, 'songbook')
        Bind(self.OnCreateIndex, 'createIndex')
        Bind(self.OnCanzonatore, 'canzonatore')
        Bind(self.OnPrint, 'print')
        Bind(self.OnPrintPreview, 'printPreview')
        Bind(self.OnPageSetup, 'pageSetup')
        Bind(self.OnWatermark, 'watermark')
        Bind(self.OnUndo, 'undo')
        Bind(self.OnRedo, 'redo')
        Bind(self.OnCut, 'cut')
        Bind(self.OnCopy, 'copy')
        Bind(self.OnCopyAsImage, 'copyAsImage')
        Bind(self.OnCopyOnlyText, 'copyOnlyText')
        Bind(self.OnPaste, 'paste')
        Bind(self.OnPasteChords, 'pasteChords')
        Bind(self.OnPropagateVerseChords, 'propagateVerseChords')
        Bind(self.OnPropagateChorusChords, 'propagateChorusChords')
        Bind(self.OnFind, 'find')
        Bind(self.OnFindNext, 'findNext')
        Bind(self.OnFindPrevious, 'findPrevious')
        Bind(self.OnReplace, 'replace')
        Bind(self.OnSelectAll, 'selectAll')
        Bind(self.OnSelectNextChord, 'selectNextChord')
        Bind(self.OnSelectPreviousChord, 'selectPreviousChord')
        Bind(self.OnMoveChordRight, 'moveChordRight')
        Bind(self.OnMoveChordLeft, 'moveChordLeft')
        Bind(self.OnRemoveChords, 'removeChords')
        Bind(self.OnIntegrateChords, 'integrateChords')
        Bind(self.OnTitle, 'title')
        Bind(self.OnSubtitle, 'subtitle')
        Bind(self.OnChord, 'chord')
        Bind(self.OnChorus, 'chorus')
        Bind(self.OnVerse, 'verseWithCustomLabelOrWithoutLabel')
        Bind(self.OnComment, 'comment')
        Bind(self.OnFormatFont, 'songFont')
        Bind(self.OnTextFont, 'textFont')
        Bind(self.OnChordFont, 'chordFont')
        Bind(self.OnLabelVerses, 'labelVerses')
        Bind(self.OnChorusLabel, 'chorusLabel')
        Bind(self.OnNoChords, 'noChords')
        Bind(self.OnOneVerseForEachChordPattern, 'oneVerseForEachChordPattern')
        Bind(self.OnWholeSong, 'wholeSong')
        Bind(self.OnChordsAbove, 'chordsAbove')
        Bind(self.OnChordsBelow, 'chordsBelow')
        Bind(self.OnTogglePageBreakLines, 'showPageBreakLines')
        Bind(self.OnToggleColumnBreakLines, 'showColumnBreakLines')
        Bind(self.OnToggleDurationBeats, 'showDurationBeats')
        Bind(self.OnToggleVoicing, 'showVoicing')
        Bind(self.OnToggleArrows, 'showArrows')
        Bind(self.OnToggleComments, 'showComments')
        Bind(self.OnToggleKeyboards, 'showKeyboards')
        Bind(self.OnToggleHoverHelp, 'showHoverHelp')
        Bind(self.OnTranspose, 'transpose')
        Bind(self.OnSimplifyChords, 'simplifyChords')
        Bind(self.OnChangeChordNotation, 'changeChordNotation')
        Bind(self.OnNormalizeChords, 'cleanupChords')
        Bind(self.OnChordProImport, 'chordProImport')
        Bind(self.OnConvertTabToChordpro, 'convertTabToChordpro')
        Bind(self.OnRemoveSpuriousBlankLines, 'removeSpuriousBlankLines')
        Bind(self.OnOptions, 'options')
        Bind(self.OnGuide, 'guide')
        Bind(self.OnGuideMarkdown, 'guideMarkdown')
        Bind(self.OnGuideCommandsMarkdown, 'guideCommandsMarkdown')
        Bind(self.OnCheckDependencies, 'checkDependencies')
        Bind(self.OnCheckUpdates, 'checkUpdates')
        # --- NUOVO: Normalizza spazi multipli ---
        Bind(self.OnNormalizeSpaces, 'normalizeSpaces')
        # --- NUOVO: Formato => Altro ---
        Bind(self.OnInsertLinespacing, 'insertLinespacing')
        Bind(self.OnInsertChordtopspacing, 'insertChordtopspacing')
        Bind(self.OnInsertPageBreak, 'insertPageBreak')
        Bind(self.OnInsertColumnBreak, 'insertColumnBreak')
        # --- NEW: Insert => Other (structured blocks) ---
        Bind(self.OnInsertVerse, 'insertVerse')
        Bind(self.OnInsertVerseNum, 'insertVerseNum')
        Bind(self.OnInsertChorusBlock, 'insertChorusBlock')
        Bind(self.OnInsertChordBlock, 'insertChordBlock')
        Bind(self.OnInsertBridge, 'insertBridge')
        Bind(self.OnInsertGrid, 'insertGrid')
        Bind(self.OnInsertTempo, 'insertTempo')
        Bind(self.OnInsertTempoLabel, 'insertTempoLabel')
        Bind(self.OnInsertTime, 'insertTime')
        Bind(self.OnInsertKey, 'insertKey')
        Bind(self.OnInsertMeta, 'insertMeta')
        Bind(self.OnInsertKeySig, 'insertKeySig')
        self._KeySigMenuIcon()
        Bind(self.OnInsertBeatsTime, 'insertDuration')
        Bind(self.OnInsertVoicing, 'insertVoicing')
        Bind(self.OnCopyAIBeatsPrompt, 'copyAIBeatsPrompt')
        Bind(self.OnInsertCapo, 'insertCapo')
        Bind(self.OnInsertArtist, 'insertArtist')
        Bind(self.OnInsertComposer, 'insertComposer')
        Bind(self.OnInsertAlbum, 'insertAlbum')
        Bind(self.OnInsertYear, 'insertYear')
        Bind(self.OnInsertCopyright, 'insertCopyright')
        # --- Insert => Chord keyboard (klavier) ---
        Bind(self.OnInsertKlavierChord, 'insertTaste')
        Bind(self.OnInsertDefine, 'insertDefine')
        Bind(self.OnInsertFingering, 'insertFingering')
        Bind(self.OnInsertImage, 'insertImage')
        Bind(self.OnInsertTransposerImage, 'insertTransposerImage')
        Bind(self.OnInsertMusicalSymbol, 'insertMusicalSymbol')
        # --- File => Importa da PDF ---
        Bind(self.OnImportFromPdf, 'importFromPdf')
        # --- Verifica sintattica ---
        Bind(self.OnSyntaxCheck, 'syntaxCheck')
        Bind(self.OnSongStatistics, 'songStatistics')
        # --- Controllo ortografico ---
        Bind(self.OnSpellCheck, 'spellCheck')
        Bind(self.OnSpellLive, 'spellLive')
        Bind(self.OnSpellOptions, 'spellOptions')
        self.frame.Bind(EVT_SYNTAX_GOTO, self.OnSyntaxGoto)
        # --- Riavvia applicazione ---
        Bind(self.OnRestart, 'restart')

    # ------------------------------------------------------------------
    # Template "Nuovo da template"
    # ------------------------------------------------------------------

    def _OnMenuOpen(self, evt):
        """Aggiorna le voci dinamiche quando si apre il menu File: toglie dai
        file recenti quelli spostati o eliminati e rigenera il sottomenu
        'Nuovo da template'.

        Il menu viene ricostruito leggendo di nuovo la cartella templates/songs,
        così i template aggiunti, rinominati o eliminati compaiono subito
        nell'elenco senza dover riavviare l'applicazione. Il rebuild è limitato
        all'apertura del menu File per non pesare sulle altre aperture di menu.
        """
        self._MarkPasteChordsDirty()
        try:
            menu = evt.GetMenu()
            if menu is not None and menu is self.menuBar.GetMenu(0):
                try:
                    self._PruneRecentFiles()
                except Exception:
                    pass  # i template vanno comunque aggiornati
                self._BuildNewFromTemplateMenu()
        except Exception:
            pass  # una scansione fallita non deve impedire l'apertura del menu
        evt.Skip()

    @staticmethod
    def _IsRecentFileGone(path):
        """True se il file recente non è più nella sua cartella (spostato,
        rinominato o eliminato).

        Se manca l'intera unità (chiavetta scollegata, disco non montato)
        restituisce False: il file tornerà disponibile e la voce va tenuta.
        I percorsi di rete (\\\\server\\...) non vengono controllati, perché con
        il server spento l'apertura del menu resterebbe bloccata.
        """
        if path.startswith(('\\\\', '//')):
            return False
        if os.path.isfile(path):
            return False
        drive = os.path.splitdrive(path)[0]
        if drive:
            return os.path.isdir(drive + os.sep)
        # Linux: punto di montaggio delle unità rimovibili
        m = re.match(r'(/run/media/[^/]+/[^/]+|/media/[^/]+/[^/]+|/mnt/[^/]+)/',
                     path)
        return m is None or os.path.ismount(m.group(1))

    def _PruneRecentFiles(self):
        """Toglie dai file recenti (menu e configurazione) quelli che non si
        trovano più nella cartella originale."""
        if not self._showRecentFiles:
            return
        kept = [f for f in self.recentFiles if not self._IsRecentFileGone(f)]
        if len(kept) == len(self.recentFiles):
            return
        old_path = self.config.GetPath()
        try:
            self.EmptyRecentFileMenu()
            self.recentFiles = kept
            self.UpdateRecentFileMenu()  # riscrive nel config le voci 1..n
            # Le posizioni rimaste libere vanno cancellate, altrimenti i vecchi
            # percorsi ricomparirebbero al prossimo avvio.
            self.config.SetPath('/SDIMainFrame/RecentFiles')
            for i in range(len(kept) + 1, 5):
                self.config.DeleteEntry(str(i), False)
            self.config.Flush()
        finally:
            self.config.SetPath(old_path)

    def _BuildNewFromTemplateMenu(self):
        """Popola dinamicamente il sottomenu 'Nuovo da template'
        con i file .crd trovati in templates/songs.

        Scansiona in modo difensivo due cartelle distinte:
          - glb.path/templates/songs/      (package, globale)
          - glb.data_path/templates/songs/ (dati utente, locale)
        Se una delle due non esiste viene ignorata silenziosamente.
        I file utente sovrascrivono omonimi globali (stessa logica
        di ListLocalGlobalDir, ma senza crash su cartella mancante).
        Viene chiamato all'avvio e a ogni apertura del menu File
        (vedi _OnMenuOpen), così l'elenco resta sempre aggiornato.
        """
        template_rel = os.path.join('templates', 'songs')
        search_roots = [glb.path]
        if getattr(glb, 'data_path', None):
            search_roots.append(glb.data_path)

        found = {}  # nome_base_lower -> percorso assoluto
        for root in search_roots:
            folder = os.path.join(root, template_rel)
            if not os.path.isdir(folder):
                continue
            try:
                for fname in sorted(os.listdir(folder)):
                    if fname.lower().endswith('.crd'):
                        key = os.path.splitext(fname)[0].lower()
                        found[key] = os.path.join(folder, fname)
            except OSError:
                pass

        # Ordina alfabeticamente per nome visualizzato
        template_paths = [found[k] for k in sorted(found)]

        # Recupera il sottomenu dall'XRC tramite XRCID — robusto rispetto alla lingua,
        # usa lo stesso meccanismo degli altri ID di menu nel codice.
        file_menu = self.menuBar.GetMenu(0)
        submenu = None
        nft_id = xrc.XRCID('newFromTemplate')
        menu_item = file_menu.FindItemById(nft_id)
        if menu_item is not None:
            submenu = menu_item.GetSubMenu()

        if submenu is None:
            # Sottomenu non trovato nell'XRC: niente da fare
            return

        # Svuota eventuali voci residue. Prima rimuove gli handler EVT_MENU
        # legati alle voci precedenti: la ricostruzione avviene a ogni apertura
        # del menu File, quindi senza questo unbind i binding si accumulerebbero.
        for old_id in getattr(self, '_template_paths', {}):
            self.frame.Unbind(wx.EVT_MENU, id=old_id)
        for old_item in submenu.GetMenuItems():
            submenu.Delete(old_item)

        self._template_paths = {}  # id voce di menu -> percorso assoluto

        if not template_paths:
            placeholder = submenu.Append(wx.ID_ANY, _("(no template available)"))
            submenu.Enable(placeholder.GetId(), False)
            return

        for path in template_paths:
            name = os.path.splitext(os.path.basename(path))[0]
            item = submenu.Append(wx.ID_ANY, name)
            self._template_paths[item.GetId()] = path
            self.frame.Bind(wx.EVT_MENU, self._OnNewFromTemplate, id=item.GetId())

    def _OnNewFromTemplate(self, evt):
        """Carica il template come nuovo documento non salvato.

        Il file template non viene mai modificato: il suo contenuto
        viene copiato in un nuovo documento 'senza nome' che l'utente
        dovrà salvare con 'Salva con nome'.
        """
        path = getattr(self, '_template_paths', {}).get(evt.GetId())
        if path is None or not os.path.isfile(path):
            wx.MessageBox(
                _("Template not found:\n%s") % (path or ''),
                _("Songpress++"),
                wx.OK | wx.ICON_ERROR,
                self.frame,
            )
            return

        # Se il documento corrente ha modifiche non salvate, chiede conferma
        # (usa AskSaveModified() di SDIMainFrame, identico a OnNew)
        if not self.AskSaveModified():
            return

        # Legge il contenuto del template
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception as exc:
            wx.MessageBox(
                str(exc),
                _("Error opening template"),
                wx.OK | wx.ICON_ERROR,
                self.frame,
            )
            return

        # Replica esattamente OnNew di SDIMainFrame, poi inserisce il template.
        # document='', modified=True → 'Salva' aprirà 'Salva con nome',
        # il file template originale non viene mai toccato.
        self.document = ''
        self.text.AutoChangeMode(True)
        self.text.New()
        self.text.SetText(content)
        self.text.AutoChangeMode(False)
        self.modified = True
        self.UpdateTitle()
        self.UpdateEverything()
        self.previewCanvas.Refresh(self._get_display_text())

    # ------------------------------------------------------------------
    # "Crea modello" (come "Salva come modello" di Word)
    # ------------------------------------------------------------------

    def _InstallCreateTemplateMenu(self):
        """Inserisce nel menu File la voce 'Crea modello...' subito dopo
        'Nuovo da template'. La voce non è nell'XRC: viene creata da codice,
        una sola volta all'avvio."""
        try:
            file_menu = self.menuBar.GetMenu(0)
            # Se la voce 'createTemplate' è già nell'XRC basta collegarla;
            # altrimenti (XRC vecchio) viene creata da codice.
            xrc_id = xrc.XRCID('createTemplate')
            if file_menu.FindItemById(xrc_id) is not None:
                self._createTemplateMenuId = xrc_id
                self.frame.Bind(wx.EVT_MENU, self.OnCreateTemplate, id=xrc_id)
                return
            self._createTemplateMenuId = wx.NewIdRef().GetId()
            nft_item = file_menu.FindItemById(xrc.XRCID('newFromTemplate'))
            pos = None
            if nft_item is not None:
                for i in range(file_menu.GetMenuItemCount()):
                    if file_menu.FindItemByPosition(i).GetId() == nft_item.GetId():
                        pos = i + 1
                        break
            item = wx.MenuItem(
                file_menu, self._createTemplateMenuId,
                _("Create template..."),
                _("Save the current song as a template, available in "
                  "'New from template'"))
            if pos is None:
                file_menu.Append(item)
            else:
                file_menu.Insert(pos, item)
            self.frame.Bind(wx.EVT_MENU, self.OnCreateTemplate,
                            id=self._createTemplateMenuId)
        except Exception:
            pass  # la voce di menu è accessoria: non deve bloccare l'avvio

    def _UserTemplatesDir(self):
        """Cartella dove vengono salvati i modelli dell'utente:
        glb.data_path/templates/songs (in modalità portable coincide con
        quella del pacchetto). Viene creata se manca."""
        root = getattr(glb, 'data_path', None) or glb.path
        folder = os.path.join(root, 'templates', 'songs')
        os.makedirs(folder, exist_ok=True)
        return folder

    def OnCreateTemplate(self, evt):
        """Salva il brano corrente come modello (.crd) nella cartella dei
        template: comparirà subito in File -> Nuovo da template.

        Il brano aperto resta invariato (non viene rinominato né marcato
        come salvato): si crea solo una copia del testo."""
        import re
        text = self.text.GetText()
        if not text.strip():
            wx.MessageBox(
                _("The song is empty: there is nothing to save as a template."),
                _("Songpress++"), wx.OK | wx.ICON_INFORMATION, self.frame)
            return

        # Nome proposto: quello del file aperto, altrimenti "Template"
        default = ''
        if self.document:
            default = os.path.splitext(os.path.basename(self.document))[0]
        if not default:
            default = _("Template")

        dlg = wx.TextEntryDialog(
            self.frame,
            _("Template name:"),
            _("Create template"),
            default)
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return
            name = dlg.GetValue().strip()
        finally:
            dlg.Destroy()

        # Toglie i caratteri non ammessi nei nomi di file e il punto finale
        name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '', name).strip().strip('.')
        if not name:
            wx.MessageBox(
                _("The template name contains no characters valid for a file name."),
                _("Songpress++"), wx.OK | wx.ICON_WARNING, self.frame)
            return

        try:
            folder = self._UserTemplatesDir()
            path = os.path.join(folder, name + '.crd')
            # Il menu 'Nuovo da template' confronta i nomi ignorando le
            # maiuscole: su Linux 'Canto.crd' e 'canto.crd' sono file diversi
            # ma comparirebbero come un solo template. Si cerca quindi un
            # omonimo senza distinguere le maiuscole e, se c'è, lo si
            # sostituisce (mantenendo il suo nome file) invece di crearne un
            # secondo.
            wanted = (name + '.crd').lower()
            for fname in os.listdir(folder):
                if fname.lower() == wanted:
                    path = os.path.join(folder, fname)
                    name = os.path.splitext(fname)[0]
                    break
            if os.path.exists(path):
                if wx.MessageBox(
                        _("A template named \"%s\" already exists.\nDo you want to replace it?") % name,
                        _("Create template"),
                        wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
                        self.frame) != wx.YES:
                    return
            with open(path, 'w', encoding='utf-8', newline='') as f:
                f.write(text)
        except Exception as exc:
            wx.MessageBox(
                str(exc), _("Error saving template"),
                wx.OK | wx.ICON_ERROR, self.frame)
            return

        self._BuildNewFromTemplateMenu()
        wx.MessageBox(
            _("Template \"%s\" saved.\nYou can find it in File > New from template.") % name,
            _("Create template"), wx.OK | wx.ICON_INFORMATION, self.frame)

    def OnNormalizeSpaces(self, evt):
        """
        Mostra un dialogo con opzioni di normalizzazione, poi applica
        le operazioni selezionate al testo corrente o alla selezione.
        """
        import re

        # ── Dialogo opzioni ──────────────────────────────────────────────
        dlg = wx.Dialog(
            self.frame,
            title=_(u"Normalize multiple spaces"),
            style=wx.DEFAULT_DIALOG_STYLE,
        )

        outer = wx.BoxSizer(wx.VERTICAL)

        # Checkbox opzioni
        opts_box = wx.StaticBoxSizer(
            wx.StaticBox(dlg, label=_(u"Operations to perform")), wx.VERTICAL
        )
        cb_spaces = wx.CheckBox(dlg, label=_(u"Normalize multiple spaces (replace 2+ spaces with one)"))
        cb_spaces.SetValue(True)
        cb_spaces.SetToolTip(_(u"Replaces every run of two or more consecutive spaces with a single space."))

        cb_underscore = wx.CheckBox(dlg, label=_(u"Remove '_' characters from text"))
        cb_underscore.SetValue(False)
        cb_underscore.SetToolTip(_(u"Deletes every '_' character from the text (the underscore used to join the parts of a word). Directives such as {beats_time:} are not changed."))

        cb_dash = wx.CheckBox(dlg, label=_(u"Remove '-' characters from text"))
        cb_dash.SetValue(False)
        cb_dash.SetToolTip(_(u"Deletes every '-' character from the text, such as syllable hyphens. Directives and tab blocks are not changed. Warning: it also removes the '-' in minor chords (e.g. MI-)."))

        cb_leading = wx.CheckBox(dlg, label=_(u"Remove leading whitespace from each line"))
        cb_leading.SetValue(False)
        cb_leading.SetToolTip(_(u"Removes the spaces and tabs at the beginning of every line."))

        cb_join = wx.CheckBox(
            dlg, label=_(u"Join split words with '_' (only where needed)"))
        cb_join.SetValue(False)
        cb_join.SetToolTip(_(
            u"Where a wide chord pushes apart the syllables of a word "
            u"(e.g. d[LA-]i), insert before the next chord as many '_' "
            u"as needed so the parts stay visually joined."))

        # "Remove '_'" and "Join with '_'" are mutually exclusive:
        # checking one unchecks and disables the other.
        def _sync_exclusive(evt=None):
            if cb_underscore.GetValue():
                cb_join.SetValue(False)
                cb_join.Enable(False)
            else:
                cb_join.Enable(True)
            if cb_join.GetValue():
                cb_underscore.SetValue(False)
                cb_underscore.Enable(False)
            else:
                cb_underscore.Enable(True)
        cb_underscore.Bind(wx.EVT_CHECKBOX, _sync_exclusive)
        cb_join.Bind(wx.EVT_CHECKBOX, _sync_exclusive)

        opts_box.Add(cb_spaces,     0, wx.ALL, 6)
        opts_box.Add(cb_underscore, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        opts_box.Add(cb_dash,       0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        opts_box.Add(cb_leading,    0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        opts_box.Add(cb_join,       0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        outer.Add(opts_box, 0, wx.EXPAND | wx.ALL, 10)

        # Bottoni OK / Annulla
        btn_sizer = dlg.CreateButtonSizer(wx.OK | wx.CANCEL)
        outer.Add(btn_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        dlg.SetSizerAndFit(outer)
        dlg.CentreOnParent()

        if dlg.ShowModal() != wx.ID_OK:
            dlg.Destroy()
            return

        do_spaces     = cb_spaces.GetValue()
        do_underscore = cb_underscore.GetValue()
        do_dash       = cb_dash.GetValue()
        do_leading    = cb_leading.GetValue()
        do_join       = cb_join.GetValue()
        dlg.Destroy()

        if not (do_spaces or do_underscore or do_dash or do_leading or do_join):
            return  # nulla da fare

        # ── Applica le operazioni ────────────────────────────────────────
        s, e = self.text.GetSelection()
        use_selection = (s != e)
        if use_selection and do_join:
            # Per misurare le parole servono righe intere
            first_line = self.text.LineFromPosition(s)
            last_line = self.text.LineFromPosition(e - 1)
            s = self.text.PositionFromLine(first_line)
            e = self.text.GetLineEndPosition(last_line)
            self.text.SetSelection(s, e)
        text = self.text.GetTextRange(s, e) if use_selection else self.text.GetText()

        new_text = text
        if do_spaces:
            new_text = re.sub(r' {2,}', ' ', new_text)
        if do_underscore:
            new_text = remove_from_text(new_text, u'_')
        if do_dash:
            new_text = remove_from_text(new_text, u'-')
        if do_leading:
            new_text = '\n'.join(line.lstrip() for line in new_text.split('\n'))
        if do_join:
            # Si impagina il brano intero (le direttive di stile precedenti
            # contano) e si modificano solo le righe interessate.
            before = self.text.GetTextRange(0, s) if use_selection else u''
            after = (self.text.GetTextRange(e, self.text.GetLength())
                     if use_selection else u'')
            first = before.count(u'\n')
            last = first + new_text.count(u'\n')
            joined = join_split_words(
                before + new_text + after, self.pref.format,
                self.pref.notations, self.pref.decorator, first, last,
                show_voicing=getattr(self, '_showVoicing', True))
            result = u'\n'.join(joined.split(u'\n')[first:last + 1])
            # Selezione che finisce prima di un CR+LF: il '\r' non ne fa parte
            if result.endswith(u'\r') and not new_text.endswith(u'\r'):
                result = result[:-1]
            new_text = result

        if new_text == text:
            return  # nessuna modifica, evita undo inutile

        if use_selection:
            self.text.ReplaceSelection(new_text)
        else:
            self.text.SetText(new_text)

    def OnSyntaxCheck(self, evt):
        """Esegue la verifica sintattica ChordPro e mostra il dialogo con i risultati."""
        # Editor vuoto (o solo spazi): "nessun errore trovato" sarebbe fuorviante.
        if not self.text.GetText().strip():
            wx.MessageBox(_("There is no text to check."), _("Syntax check"),
                          wx.OK | wx.ICON_INFORMATION, self.frame)
            self.text.SetFocus()
            return
        position = None      # dove riaprire il dialogo dopo una correzione
        select_index = None  # riga della lista da riselezionare
        while True:
            result = syntax_check(self.text.GetText())
            self._ClearSyntaxHighlight()
            dlg = SyntaxCheckerDialog(self.frame, result, self.config,
                                      on_fix=self._ApplySyntaxFix,
                                      select_index=select_index,
                                      position=position)
            code = dlg.ShowModal()
            position = dlg.GetPosition()
            select_index = dlg.fixed_index
            dlg.Destroy()
            if code != RESULT_FIXED:
                break
            # Errore corretto: si riesegue il controllo sul testo aggiornato e
            # si riapre il dialogo nello stesso punto, con selezionato l'errore
            # che ha preso il posto di quello corretto.
        self.text.SetFocus()

    def _ApplySyntaxFix(self, error):
        """Applica nell'editor la correzione automatica di UN errore.

        Riscrive la sola riga indicata da error.fix, in un'unica azione di
        annullamento (Ctrl+Z la ripristina). Restituisce False, senza toccare
        nulla, se la riga nell'editor non è più quella controllata.
        """
        fix = getattr(error, 'fix', None)
        if fix is None:
            return False
        stc = self.text
        line = fix.line - 1
        if line < 0 or line >= stc.GetLineCount():
            return False
        start = stc.PositionFromLine(line)
        end = stc.GetLineEndPosition(line)
        if stc.GetTextRange(start, end) != fix.old_text:
            return False
        stc.BeginUndoAction()
        try:
            stc.SetTargetStart(start)
            stc.SetTargetEnd(end)
            stc.ReplaceTarget(fix.new_text)
        finally:
            stc.EndUndoAction()
        return True

    # ------------------------------------------------------------------
    # Controllo ortografico
    # ------------------------------------------------------------------

    def OnSpellCheck(self, evt):
        """Apre il dialogo di controllo ortografico (batch, stile Word).

        Gli accordi [..] e le direttive {..} vengono ignorati: viene
        controllato solo il testo cantato.
        """
        self.speller.open_dialog()

    def OnSpellLive(self, evt):
        """Attiva/disattiva l'ondina rossa live sotto le parole errate."""
        on = self.speller.toggle_live()
        self.menuBar.Check(self.spellLiveMenuId, on)

    def OnSpellOptions(self, evt):
        """Apre le preferenze ortografia (lingua, ondina all'avvio, dizionario)."""
        self.speller.open_preferences()
        # riallinea la spunta del menu "ondina live" allo stato effettivo
        self.menuBar.Check(self.spellLiveMenuId, self.speller.is_live())

    # ------------------------------------------------------------------
    # Song statistics
    # ------------------------------------------------------------------

    def OnSongStatistics(self, evt):
        """Analizza il brano (o i brani separati da {title:}) e mostra un dialogo con
        statistiche e valutazione. Se il file contiene più direttive {title:}, le
        statistiche vengono calcolate per ogni sezione e mostrate in tab separate;
        la prima tab riporta i totali aggregati dell'intero file."""
        import re, math

        full_text = self.text.GetText()

        # Editor vuoto (o solo spazi): una finestra di statistiche tutte a zero
        # non direbbe nulla.
        if not full_text.strip():
            wx.MessageBox(_("There is no text to check."), _('Song Statistics'),
                          wx.OK | wx.ICON_INFORMATION, self.frame)
            self.text.SetFocus()
            return

        # ── Notazione accordi ─────────────────────────────────────────
        _notation = self.pref.notations[0] if self.pref.notations else None

        def _is_valid_chord(raw):
            if not raw.strip():
                return False
            if _notation is None:
                return True
            root, _ = splitChord(split_arrow(raw.strip())[0], _notation)
            return bool(root)

        def _chord_root(raw):
            c = split_arrow(raw.strip())[0].split('/')[0].strip()
            if _notation is None:
                return c
            root, suffix = splitChord(c, _notation)
            return (root + suffix) if root else c

        hard_pat = re.compile(
            r'(?:7|9|11|13|dim|aug|sus|add|maj|°|\+)', re.IGNORECASE)

        # ── Funzione che calcola le statistiche di un blocco di testo ─
        def _compute_stats(text):
            """Restituisce un dizionario con tutte le statistiche del blocco."""

            def _meta(key):
                m = re.search(r'\{\s*' + key + r'\s*:\s*([^}]+)\}', text, re.IGNORECASE)
                return m.group(1).strip() if m else ''

            title   = _meta('title') or _meta('t')
            # Tutte le tonalita' del brano, nell'ordine in cui compaiono: con
            # un cambio di tonalita' ({key:} ripetuto) la scheda mostra "DO → RE".
            key     = u' → '.join(
                v.strip() for v in re.findall(
                    r'\{\s*key\s*:\s*([^}]+)\}', text, re.IGNORECASE)
                if v.strip())
            tempo   = (_meta('tempo') or _meta('tempo_s') or _meta('tempo_m')
                       or _meta('tempo_mp'))
            time_   = KeySignature.time_symbol(_meta('time'))[0]
            capo    = _meta('capo')
            artist  = _meta('artist')

            # Uso liturgico: {meta: liturgical_season Advent} e
            # {meta: mass_moment Entrance, Communion} (anche in forma diretta
            # {liturgical_season: ...}); accetta nomi inglesi, nella lingua
            # corrente e i vecchi nomi italiani. Piu' righe vengono unite
            # con ", "; i valori inglesi noti sono mostrati tradotti.
            def _meta_litu(*names):
                alt = u'|'.join(re.escape(n) for n in names)
                vals = re.findall(
                    r'\{\s*(?:meta\s*:\s*(?:' + alt + r')\s+|(?:' + alt + r')\s*:\s*)([^}]+)\}',
                    text, re.IGNORECASE)
                out = []
                for v in vals:
                    for part in v.split(','):
                        part = part.strip()
                        if part and part not in out:
                            out.append(part)
                return _meta_value_tr(u', '.join(out))
            tempo_liturgico = _meta_litu(*_meta_key_names(u'liturgical_season'))
            momento         = _meta_litu(*_meta_key_names(u'mass_moment'))

            lines_all    = text.splitlines()
            lines_active = [l for l in lines_all
                            if l.strip() and not l.strip().startswith('#')
                            and not re.match(r'\s*\{[^}]+\}\s*(?:#.*)?$', l)]

            all_chords_raw = re.findall(r'(?<!\[)\[(?!\[)([^\]]+)\]', text)
            all_chords     = [c.strip() for c in all_chords_raw
                              if c.strip() and _is_valid_chord(c)]
            unique_chords  = set(_chord_root(c) for c in all_chords)
            n_chords_total  = len(all_chords)
            n_chords_unique = len(unique_chords)
            altered_chords  = _count_altered_chords(all_chords, _notation)
            outside_key     = _chords_outside_key(
                text, _is_valid_chord, self.pref.notations)

            n_verses = len(re.findall(
                r'\{\s*(?:start_of_verse|start_verse(?:_num)?|sov|verse)\b[^}]*\}',
                text, re.IGNORECASE))
            n_chorus = len(re.findall(
                r'\{\s*(?:start_of_chorus|start_chorus|soc|chorus)\b[^}]*\}',
                text, re.IGNORECASE))
            n_bridge = len(re.findall(
                r'\{\s*(?:start_of_bridge|start_bridge|sob|bridge)\b[^}]*\}',
                text, re.IGNORECASE))

            # Fallback: se non ci sono direttive {verse} esplicite, conta le strofe
            # implicite come blocchi di righe liriche separati da righe vuote,
            # escludendo le righe dentro blocchi chorus/bridge già riconosciuti.
            if n_verses == 0:
                _lyric_line = re.compile(r'(?:\[[^\]]*\]|[\w\u00C0-\u024F])')
                _sec_open  = re.compile(
                    r'\{\s*(?:start_of_chorus|start_chorus|soc|chorus'
                    r'|start_of_bridge|start_bridge|sob|bridge)\b[^}]*\}',
                    re.IGNORECASE)
                _sec_close = re.compile(
                    r'\{\s*(?:end_of_chorus|end_chorus|eoc'
                    r'|end_of_bridge|end_bridge|eob)\b[^}]*\}',
                    re.IGNORECASE)
                _implicit_blocks = 0
                _in_block   = False
                _in_section = False
                for _ln in lines_all:
                    _ls = _ln.strip()
                    if _sec_open.search(_ls):
                        _in_section = True
                        _in_block   = False
                        continue
                    if _sec_close.search(_ls):
                        _in_section = False
                        _in_block   = False
                        continue
                    if _in_section:
                        continue
                    if not _ls or _ls.startswith('#') or re.match(r'^\{[^}]+\}\s*(?:#.*)?$', _ls):
                        _in_block = False
                    elif _lyric_line.search(_ls):
                        if not _in_block:
                            _implicit_blocks += 1
                            _in_block = True
                n_verses = _implicit_blocks
            n_pages  = len(re.findall(
                r'\{\s*(?:new_page|np)\s*\}', text, re.IGNORECASE)) + 1

            text_no_chords = re.sub(r'(?<!\[)\[(?!\[)[^\]]*\]', '', text)
            text_no_dir    = re.sub(r'\{[^}]*\}', '', text_no_chords)
            text_no_comm   = re.sub(r'^[ \t]*#.*$', '', text_no_dir, flags=re.MULTILINE)
            words  = re.findall(r"[\w'\u00C0-\u024F]+", text_no_comm)
            n_words = len(words)
            n_lines = len(lines_active)

            n_hard   = sum(1 for c in unique_chords if hard_pat.search(c))
            pct_hard = (n_hard / n_chords_unique * 100) if n_chords_unique else 0

            # Durata: esplicita {duration:} oppure stima automatica
            duration_str        = ''
            duration_is_explicit = False
            _dur_explicit = None
            for _line in lines_all:
                _ls = _line.strip()
                if _ls.startswith('#'):
                    continue
                _m = re.search(r'\{\s*duration\s*:\s*(\d{1,2}:\d{2})\s*\}',
                               _ls, re.IGNORECASE)
                if _m:
                    _dur_explicit = _m.group(1)
                    break
            if _dur_explicit:
                duration_str        = _dur_explicit
                duration_is_explicit = True
            else:
                try:
                    bpm   = int(re.search(r'\d+', tempo).group()) if tempo else 0
                    num_m = int(re.search(r'(\d+)/', time_).group(1)) if time_ else 0
                    if bpm > 0 and num_m > 0 and n_chords_total > 0:
                        secs = n_chords_total * num_m / bpm * 60
                        duration_str = '%d:%02d' % (int(secs) // 60, int(secs) % 60)
                except Exception:
                    pass

            # Valutazione
            score = 100
            if n_chords_unique > 12:
                score -= min(30, (n_chords_unique - 12) * 3)
            score -= int(pct_hard * 0.4)
            if n_verses + n_chorus > 8:
                score -= 10
            if n_chords_total == 0:
                score = 0
            score = max(0, min(100, score))

            if score >= 85:
                stars, verdict = '★★★★★', _('Excellent for beginners')
            elif score >= 70:
                stars, verdict = '★★★★☆', _('Accessible')
            elif score >= 50:
                stars, verdict = '★★★☆☆', _('Intermediate')
            elif score >= 30:
                stars, verdict = '★★☆☆☆', _('Advanced')
            else:
                stars, verdict = '★☆☆☆☆', _('Very difficult')

            return dict(
                title=title, key=key, tempo=tempo, time_=time_, capo=capo,
                tempo_liturgico=tempo_liturgico, momento=momento,
                artist=artist, n_verses=n_verses, n_chorus=n_chorus,
                n_bridge=n_bridge, n_pages=n_pages, n_lines=n_lines,
                n_words=n_words, n_chords_total=n_chords_total,
                n_chords_unique=n_chords_unique, n_hard=n_hard, pct_hard=pct_hard,
                all_chords=all_chords, altered_chords=altered_chords,
                outside_key=outside_key,
                duration_str=duration_str, duration_is_explicit=duration_is_explicit,
                score=score, stars=stars, verdict=verdict,
            )

        # ── Suddividi il file in blocchi per {title:} ─────────────────
        # Trova le posizioni di ogni direttiva {title:} o {t:} nel testo
        title_positions = [m.start() for m in re.finditer(
            r'\{\s*(?:title|t)\s*:[^}]*\}', full_text, re.IGNORECASE)]

        if len(title_positions) <= 1:
            # Nessuna suddivisione: comportamento originale (un solo blocco)
            sections = [_compute_stats(full_text)]
            multi = False
        else:
            # Più titoli: ogni sezione va dalla sua {title:} alla prossima
            blocks = []
            for i, pos in enumerate(title_positions):
                end = title_positions[i + 1] if i + 1 < len(title_positions) else len(full_text)
                blocks.append(full_text[pos:end])
            sections = [_compute_stats(b) for b in blocks]
            multi = True

        # ── Costanti colori ───────────────────────────────────────────
        BG      = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW)
        HDR     = wx.Colour(52, 101, 164)
        STAR_ON = wx.Colour(255, 180, 0)

        # ── Costruzione dialogo ───────────────────────────────────────
        dlg = wx.Dialog(
            self.frame,
            title=_('Song Statistics'),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        dlg.SetMinSize(wx.Size(420, 320))

        outer_panel = wx.Panel(dlg)
        outer_panel.SetBackgroundColour(BG)
        outer_sz = wx.BoxSizer(wx.VERTICAL)

        # ── Intestazione ──────────────────────────────────────────────
        hdr_panel = wx.Panel(outer_panel)
        hdr_panel.SetBackgroundColour(HDR)
        hdr_sz = wx.BoxSizer(wx.VERTICAL)

        if multi:
            # Mostra il numero di brani nel file
            header_title = _('%d songs in this file') % len(sections)
        else:
            s0 = sections[0]
            header_title = s0['title'] if s0['title'] else _('(untitled)')

        lbl_name = wx.StaticText(hdr_panel, label=header_title)
        f = lbl_name.GetFont()
        f.SetWeight(wx.FONTWEIGHT_BOLD)
        f.SetPointSize(f.GetPointSize() + 3)
        lbl_name.SetFont(f)
        lbl_name.SetForegroundColour(wx.WHITE)
        hdr_sz.Add(lbl_name, 0, wx.ALL, 10)

        if not multi and sections[0]['artist']:
            lbl_artist = wx.StaticText(hdr_panel, label=sections[0]['artist'])
            lbl_artist.SetForegroundColour(wx.Colour(200, 220, 255))
            hdr_sz.Add(lbl_artist, 0, wx.LEFT | wx.BOTTOM, 10)

        hdr_panel.SetSizer(hdr_sz)
        outer_sz.Add(hdr_panel, 0, wx.EXPAND)

        # ── Corpo: Notebook se multi, singolo scroll altrimenti ───────
        if multi:
            # Calcola i totali aggregati per la prima tab "Totale"
            def _aggregate(sections):
                agg = dict(
                    title=_('Total (%d songs)') % len(sections),
                    key='', tempo='', time_='', capo='', artist='',
                    tempo_liturgico='', momento='',
                    n_verses  = sum(s['n_verses']        for s in sections),
                    n_chorus  = sum(s['n_chorus']        for s in sections),
                    n_bridge  = sum(s['n_bridge']        for s in sections),
                    n_pages   = sum(s['n_pages']         for s in sections),
                    n_lines   = sum(s['n_lines']         for s in sections),
                    n_words   = sum(s['n_words']         for s in sections),
                    n_chords_total  = sum(s['n_chords_total']  for s in sections),
                    n_chords_unique = 0,   # non aggregabile con semplice somma
                    n_hard   = 0,
                    pct_hard = 0.0,
                    altered_chords = _count_altered_chords(
                        [c for s in sections for c in s['all_chords']], _notation),
                    outside_key = None,    # ogni brano ha la sua tonalita'
                    duration_str='', duration_is_explicit=False,
                    score=0, stars='', verdict='',
                )
                # Accordi unici del file intero (unione)
                return agg

            agg = _aggregate(sections)
            all_tabs = [agg] + sections  # tab 0 = totale, tab 1..N = brani

            notebook = wx.Notebook(outer_panel, style=wx.NB_MULTILINE)
            notebook.SetBackgroundColour(BG)

            for tab_idx, st in enumerate(all_tabs):
                page = wx.ScrolledWindow(notebook, style=wx.VSCROLL | wx.HSCROLL | wx.BORDER_NONE)
                page.SetScrollRate(12, 12)
                page.SetBackgroundColour(BG)
                body = wx.BoxSizer(wx.VERTICAL)

                def _section(label, _body=body, _page=page):
                    lbl = wx.StaticText(_page, label=label)
                    f2 = lbl.GetFont()
                    f2.SetWeight(wx.FONTWEIGHT_BOLD)
                    f2.SetPointSize(f2.GetPointSize() + 1)
                    lbl.SetFont(f2)
                    lbl.SetForegroundColour(HDR)
                    _body.Add(lbl, 0, wx.LEFT | wx.TOP, 12)
                    _body.Add(wx.StaticLine(_page), 0,
                              wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)

                def _row(key, value, good=None, _body=body, _page=page):
                    hz = wx.BoxSizer(wx.HORIZONTAL)
                    k_lbl = wx.StaticText(_page, label=key)
                    k_lbl.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT))
                    v_lbl = wx.StaticText(_page, label=str(value))
                    v_lbl.SetForegroundColour(_outcome_colour(good))
                    fv = v_lbl.GetFont()
                    fv.SetWeight(wx.FONTWEIGHT_BOLD)
                    v_lbl.SetFont(fv)
                    hz.Add(k_lbl, 1, wx.ALIGN_CENTER_VERTICAL)
                    hz.Add(v_lbl, 0, wx.ALIGN_CENTER_VERTICAL)
                    _body.Add(hz, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 16)
                    _body.AddSpacer(3)

                is_total_tab = (tab_idx == 0)

                # Valutazione stelle (solo per i brani singoli, non il totale)
                if not is_total_tab and st['stars']:
                    _eval_sz = wx.BoxSizer(wx.HORIZONTAL)
                    _lbl_stars = wx.StaticText(page, label=st['stars'])
                    _fs = _lbl_stars.GetFont()
                    _fs.SetPointSize(_fs.GetPointSize() + 6)
                    _lbl_stars.SetFont(_fs)
                    _lbl_stars.SetForegroundColour(STAR_ON)
                    _lbl_verdict = wx.StaticText(page, label='  ' + st['verdict'])
                    _fv = _lbl_verdict.GetFont()
                    _fv.SetWeight(wx.FONTWEIGHT_BOLD)
                    _lbl_verdict.SetFont(_fv)
                    _lbl_verdict.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT))
                    _eval_sz.Add(_lbl_stars,   0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 12)
                    _eval_sz.Add(_lbl_verdict, 0, wx.ALIGN_CENTER_VERTICAL)
                    body.Add(_eval_sz, 0, wx.LEFT | wx.TOP | wx.BOTTOM, 6)
                    body.AddSpacer(10)

                # Titolo del singolo brano (dentro la tab)
                if not is_total_tab and st['title']:
                    lbl_t = wx.StaticText(page, label=st['title'])
                    f_t = lbl_t.GetFont()
                    f_t.SetWeight(wx.FONTWEIGHT_BOLD)
                    lbl_t.SetFont(f_t)
                    body.Add(lbl_t, 0, wx.LEFT | wx.TOP, 12)
                    if st['artist']:
                        lbl_ar = wx.StaticText(page, label=st['artist'])
                        lbl_ar.SetForegroundColour(wx.Colour(100, 100, 160))
                        body.Add(lbl_ar, 0, wx.LEFT | wx.BOTTOM, 4)
                    body.AddSpacer(4)

                _section(_('Structure'))
                _row(_('Verses'),          st['n_verses'] if st['n_verses'] else '—')
                _row(_('Choruses'),        st['n_chorus'] if st['n_chorus'] else '—')
                _row(_('Bridges'),         st['n_bridge'] if st['n_bridge'] else '—')
                if not is_total_tab:
                    _row(_('Estimated pages'), st['n_pages'])

                _section(_('Lyrics'))
                _row(_('Lyrics lines'), st['n_lines'])
                _row(_('Words'),        st['n_words'])

                _section(_('Chords'))
                _row(_('Total chords'), st['n_chords_total'])
                if not is_total_tab:
                    _row(_('Unique chords'), st['n_chords_unique'])
                    _row(_('Of which complex'),
                         '%d  (%.0f%%)' % (st['n_hard'], st['pct_hard'])
                         if st['n_chords_unique'] else '—')
                for _k, _v, _good in _altered_chords_rows(
                        st['n_chords_total'], st['altered_chords'],
                        st['outside_key']):
                    _row(_k, _v, _good)

                if not is_total_tab:
                    _section(_('Metadata'))
                    if st['key']:    _row(_('Key'),           st['key'])
                    if st['tempo']:  _row(_('Tempo'),         st['tempo'] + ' BPM')
                    if st['time_']:  _row(_('Time signature'), st['time_'])
                    if st['capo']:   _row(_('Capo'),          st['capo'])
                    if st['tempo_liturgico']: _row(_('Liturgical season'), st['tempo_liturgico'])
                    if st['momento']:         _row(_('Mass moment'),       st['momento'])
                    if st['duration_str']:
                        label = _('Duration') if st['duration_is_explicit'] \
                                else _('Estimated duration')
                        _row(label, st['duration_str'])
                    if not any([st['key'], st['tempo'], st['time_'], st['capo'],
                        st['tempo_liturgico'], st['momento']]):
                        body.Add(wx.StaticText(page,
                            label=_('  (no musical metadata found)')),
                            0, wx.LEFT | wx.BOTTOM, 16)

                body.AddSpacer(10)
                page.SetSizer(body)
                body.FitInside(page)

                # Etichetta della tab: "Totale" oppure numero + titolo troncato
                if is_total_tab:
                    tab_label = _('Total')
                else:
                    short = st['title'] if st['title'] else _('(untitled)')
                    if len(short) > 18:
                        short = short[:16] + '…'
                    tab_label = '%d. %s' % (tab_idx, short)

                notebook.AddPage(page, tab_label)

            outer_sz.Add(notebook, 1, wx.EXPAND | wx.ALL, 4)

        else:
            # ── Singolo brano: layout originale con ScrolledWindow ────
            st = sections[0]
            scroll = wx.ScrolledWindow(outer_panel, style=wx.VSCROLL | wx.BORDER_NONE)
            scroll.SetScrollRate(0, 12)
            scroll.SetBackgroundColour(BG)
            body = wx.BoxSizer(wx.VERTICAL)

            def _section(label):
                lbl = wx.StaticText(scroll, label=label)
                f2 = lbl.GetFont()
                f2.SetWeight(wx.FONTWEIGHT_BOLD)
                f2.SetPointSize(f2.GetPointSize() + 1)
                lbl.SetFont(f2)
                lbl.SetForegroundColour(HDR)
                body.Add(lbl, 0, wx.LEFT | wx.TOP, 12)
                body.Add(wx.StaticLine(scroll), 0,
                         wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)

            def _row(key, value, good=None):
                hz = wx.BoxSizer(wx.HORIZONTAL)
                k_lbl = wx.StaticText(scroll, label=key)
                k_lbl.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT))
                v_lbl = wx.StaticText(scroll, label=str(value))
                v_lbl.SetForegroundColour(_outcome_colour(good))
                fv = v_lbl.GetFont()
                fv.SetWeight(wx.FONTWEIGHT_BOLD)
                v_lbl.SetFont(fv)
                hz.Add(k_lbl, 1, wx.ALIGN_CENTER_VERTICAL)
                hz.Add(v_lbl, 0, wx.ALIGN_CENTER_VERTICAL)
                body.Add(hz, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 16)
                body.AddSpacer(3)

            # Valutazione
            _eval_sz = wx.BoxSizer(wx.HORIZONTAL)
            _lbl_stars = wx.StaticText(scroll, label=st['stars'])
            _fs = _lbl_stars.GetFont()
            _fs.SetPointSize(_fs.GetPointSize() + 6)
            _lbl_stars.SetFont(_fs)
            _lbl_stars.SetForegroundColour(STAR_ON)
            _lbl_verdict = wx.StaticText(scroll, label='  ' + st['verdict'])
            _fv = _lbl_verdict.GetFont()
            _fv.SetWeight(wx.FONTWEIGHT_BOLD)
            _lbl_verdict.SetFont(_fv)
            _lbl_verdict.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT))
            _eval_sz.Add(_lbl_stars,   0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 12)
            _eval_sz.Add(_lbl_verdict, 0, wx.ALIGN_CENTER_VERTICAL)
            body.Add(_eval_sz, 0, wx.LEFT | wx.TOP | wx.BOTTOM, 6)

            body.AddSpacer(10)

            _section(_('Structure'))
            _row(_('Verses'),          st['n_verses'] if st['n_verses'] else '—')
            _row(_('Choruses'),        st['n_chorus'] if st['n_chorus'] else '—')
            _row(_('Bridges'),         st['n_bridge'] if st['n_bridge'] else '—')
            _row(_('Estimated pages'), st['n_pages'])

            _section(_('Lyrics'))
            _row(_('Lyrics lines'), st['n_lines'])
            _row(_('Words'),        st['n_words'])

            _section(_('Chords'))
            _row(_('Total chords'),   st['n_chords_total'])
            _row(_('Unique chords'),  st['n_chords_unique'])
            _row(_('Of which complex'),
                 '%d  (%.0f%%)' % (st['n_hard'], st['pct_hard'])
                 if st['n_chords_unique'] else '—')
            for _k, _v, _good in _altered_chords_rows(
                    st['n_chords_total'], st['altered_chords'],
                    st['outside_key']):
                _row(_k, _v, _good)

            _section(_('Metadata'))
            if st['key']:    _row(_('Key'),            st['key'])
            if st['tempo']:  _row(_('Tempo'),          st['tempo'] + ' BPM')
            if st['time_']:  _row(_('Time signature'), st['time_'])
            if st['capo']:   _row(_('Capo'),           st['capo'])
            if st['tempo_liturgico']: _row(_('Liturgical season'), st['tempo_liturgico'])
            if st['momento']:         _row(_('Mass moment'),       st['momento'])
            if st['duration_str']:
                label = _('Duration') if st['duration_is_explicit'] \
                        else _('Estimated duration')
                _row(label, st['duration_str'])
            if not any([st['key'], st['tempo'], st['time_'], st['capo'],
                        st['tempo_liturgico'], st['momento']]):
                body.Add(wx.StaticText(scroll,
                    label=_('  (no musical metadata found)')),
                    0, wx.LEFT | wx.BOTTOM, 16)

            body.AddSpacer(10)
            scroll.SetSizer(body)
            body.FitInside(scroll)
            outer_sz.Add(scroll, 1, wx.EXPAND)

        # ── Fondo: pulsante Espandi + OK (solo per singolo brano) ─────
        btn_expand = wx.Button(outer_panel, label=_('Show all ▼')) if not multi else None
        btn = wx.Button(outer_panel, wx.ID_OK, 'OK')
        btn.SetDefault()

        bottom_sz = wx.BoxSizer(wx.HORIZONTAL)
        if btn_expand:
            bottom_sz.Add(btn_expand, 0,
                          wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.TOP | wx.BOTTOM, 12)
        bottom_sz.AddStretchSpacer(1)
        bottom_sz.Add(btn, 0,
                      wx.ALIGN_CENTER_VERTICAL | wx.RIGHT | wx.TOP | wx.BOTTOM, 12)
        outer_sz.Add(bottom_sz, 0, wx.EXPAND)

        outer_panel.SetSizer(outer_sz)
        dlg_sz = wx.BoxSizer(wx.VERTICAL)
        dlg_sz.Add(outer_panel, 1, wx.EXPAND)
        dlg.SetSizer(dlg_sz)

        # ── Altezza ideale ────────────────────────────────────────────
        dlg.Fit()
        dlg.Layout()
        screen_h = wx.Display().GetClientArea().GetHeight()
        max_h    = int(screen_h * 0.90)

        if not multi:
            body_min_h = body.GetMinSize().GetHeight()
            fixed_h    = (dlg.GetSize().GetHeight()
                          - scroll.GetSize().GetHeight()
                          + body_min_h)
            ideal_h  = fixed_h
            final_h  = min(ideal_h, max_h)
            dlg.SetSize(wx.Size(dlg.GetSize().GetWidth(), final_h))
            dlg.SetMinSize(wx.Size(400, 300))

            _needs_expand = (ideal_h > max_h)
            if not _needs_expand:
                btn_expand.Hide()

            _expanded = [False]

            def _on_expand(evt):
                if not _expanded[0]:
                    max_full = int(screen_h * 0.95)
                    full_h   = min(ideal_h, max_full)
                    dlg.SetSize(wx.Size(dlg.GetSize().GetWidth(), full_h))
                    scroll.SetScrollRate(0, 0)
                    scroll.FitInside()
                    btn_expand.SetLabel(_('Collapse ▲'))
                    _expanded[0] = True
                else:
                    dlg.SetSize(wx.Size(dlg.GetSize().GetWidth(), final_h))
                    scroll.SetScrollRate(0, 12)
                    body.FitInside(scroll)
                    btn_expand.SetLabel(_('Show all ▼'))
                    _expanded[0] = False
                dlg.Layout()

            btn_expand.Bind(wx.EVT_BUTTON, _on_expand)
        else:
            # Per il notebook multi-brano usa un'altezza fissa ragionevole
            ideal_h = min(int(screen_h * 0.80), 600)
            dlg.SetSize(wx.Size(460, ideal_h))
            dlg.SetMinSize(wx.Size(420, 320))

        dlg.ShowModal()
        dlg.Destroy()

    _SYNTAX_MARKER = 10
    _SYNTAX_INDIC = 20      # indicatore utente (0-7 sono dei lexer)

    def _ClearSyntaxHighlight(self):
        try:
            stc = self.text
            stc.MarkerDeleteAll(self._SYNTAX_MARKER)
            stc.SetIndicatorCurrent(self._SYNTAX_INDIC)
            stc.IndicatorClearRange(0, stc.GetLength())
        except Exception:
            pass

    def OnSyntaxGoto(self, evt):
        """Evidenzia la riga dell'errore selezionato con un contorno (solo il
        bordo esterno, il testo resta leggibile); su una riga vuota, dove il
        contorno non si vedrebbe, usa il marker di sfondo."""
        stc = self.text
        line = max(0, min(evt.line - 1, stc.GetLineCount() - 1))
        # Le posizioni di Scintilla sono in byte: si usano le API per riga
        start = stc.PositionFromLine(line)
        end = stc.GetLineEndPosition(line)

        col = wx.Colour(self.config.Read('syntaxErrorHighlightColour', '#FF7878'))
        if not col.IsOk():
            col = wx.Colour(255, 120, 120)
        stc.MarkerDeleteAll(self._SYNTAX_MARKER)
        stc.MarkerDeleteAll(8)
        stc.MarkerDeleteAll(9)
        self._ClearSyntaxHighlight()
        try:
            if end <= start:
                raise ValueError('empty line')
            ind = self._SYNTAX_INDIC
            stc.IndicatorSetStyle(ind, wx.stc.STC_INDIC_STRAIGHTBOX)
            stc.IndicatorSetForeground(ind, col)
            stc.IndicatorSetAlpha(ind, 0)            # nessun riempimento
            stc.IndicatorSetOutlineAlpha(ind, 255)   # solo il bordo
            stc.IndicatorSetUnder(ind, True)
            stc.SetIndicatorCurrent(ind)
            stc.IndicatorFillRange(start, end - start)
        except Exception:
            # riga vuota (o API non disponibile): marker di sfondo
            stc.MarkerDefine(self._SYNTAX_MARKER, wx.stc.STC_MARK_BACKGROUND,
                             background=col)
            stc.MarkerAdd(line, self._SYNTAX_MARKER)

        stc.EnsureVisible(line)
        # Nessuna selezione, così il colore dell'editor non si mescola con
        # quello scelto dall'utente
        stc.GotoLine(line)
        stc.SetSelection(start, start)
        # Porta la riga al centro della vista
        first = stc.GetFirstVisibleLine()
        visible = stc.LinesOnScreen()
        if line < first or line >= first + visible:
            stc.ScrollToLine(max(0, line - visible // 2))
        stc.Refresh()

    def OnInsertLinespacing(self, evt):
        """Inserisce la direttiva {linespacing: <valore>}."""
        msg = _("Enter the line spacing value (e.g. 0 to remove extra space):")
        # Cursore dentro un {linespacing:...} esistente: parte dal valore attuale
        # e alla conferma cambia solo quello (niente direttiva annidata).
        initial = 13
        rel = False
        ex = self._FindDirectiveAtCaret('linespacing')
        if ex is not None:
            # Il valore puo' essere "13" oppure "13 rel".
            toks = ex[2].split()
            if toks:
                try:
                    initial = max(0, min(100, int(toks[0])))
                except ValueError:
                    pass
                # "rel" si legge solo dalla direttiva sotto il cursore; non
                # viene memorizzato altrove (fuori dalla direttiva parte spenta).
                rel = any(t.lower() == 'rel' for t in toks[1:])

        d = wx.Dialog(self.frame, wx.ID_ANY, _("Line spacing"))
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(wx.StaticText(d, wx.ID_ANY, msg), 0, wx.ALL, 10)
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.Add(wx.StaticText(d, wx.ID_ANY, _("Value:")), 0,
                wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        spin = wx.SpinCtrl(d, wx.ID_ANY, str(initial), size=_spin_size(80),
                           min=0, max=100, initial=initial)
        row.Add(spin, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer.Add(row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        chk = wx.CheckBox(d, wx.ID_ANY, "rel")
        chk.SetValue(rel)
        chk.SetToolTip(_("rel: relative mode. With {beats_time}, the beat numbers "
                         "do not add height to the line spacing: they are drawn "
                         "inside it."))
        sizer.Add(chk, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        btns = d.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
        if btns is not None:
            sizer.Add(btns, 0, wx.EXPAND | wx.ALL, 10)
        d.SetSizerAndFit(sizer)
        d.CentreOnParent()
        spin.SetFocus()
        if d.ShowModal() == wx.ID_OK:
            val = str(spin.GetValue())
            if chk.GetValue():
                val += u" rel"
            self._InsertDirectiveValue('linespacing', val)
        d.Destroy()

    def OnInsertChordtopspacing(self, evt):
        """Inserisce la direttiva {chordtopspacing: <valore>}."""
        msg = _("Enter the space above chords value (e.g. 0 to remove extra space):")
        # Cursore dentro un {chordtopspacing:...} esistente: come per linespacing
        initial = 0
        ex = self._FindDirectiveAtCaret('chordtopspacing')
        if ex is not None:
            try:
                initial = max(0, min(100, int(ex[2].strip())))
            except ValueError:
                pass
        d = wx.NumberEntryDialog(self.frame, msg, _("Value:"), _("Space above chords"), initial, 0, 100)
        if d.ShowModal() == wx.ID_OK:
            val = d.GetValue()
            self._InsertDirectiveValue('chordtopspacing', str(val))
        d.Destroy()

    def OnInsertVerse(self, evt):
        """Inserisce una strofa non numerata: {start_verse} ... {end_verse}"""
        self.InsertWithCaret("{start_verse}\n|\n{end_verse}\n")

    def OnInsertVerseNum(self, evt):
        """Inserisce una strofa numerata, scegliendo la forma con un radio button:
        {start_verse_num} ... {end_verse_num}  oppure  {sov} ... {eov}"""
        dlg = wx.Dialog(self.frame, title=_("Numbered verse"))
        sizer = wx.BoxSizer(wx.VERTICAL)
        # I radio button sono figli dello StaticBox (non del dialogo): su
        # Linux/GTK e' necessario perche' ricevano correttamente click e
        # tooltip; su Windows il comportamento e' identico.
        sbox = wx.StaticBox(dlg, label=_("Form"))
        box = wx.StaticBoxSizer(sbox, wx.VERTICAL)
        rb_long = wx.RadioButton(sbox, label="{start_verse_num} ... {end_verse_num}",
                                 style=wx.RB_GROUP)
        rb_short = wx.RadioButton(sbox, label="{sov} ... {eov}")
        rb_long.SetToolTip(_("Long form: {start_verse_num} ... {end_verse_num}"))
        rb_short.SetToolTip(_("Short form: {sov} ... {eov} (start_of_verse / end_of_verse)"))
        if getattr(self, '_lastVerseNumShort', False):
            rb_short.SetValue(True)
        else:
            rb_long.SetValue(True)
        box.Add(rb_long, 0, wx.ALL, 5)
        box.Add(rb_short, 0, wx.ALL, 5)
        sizer.Add(box, 0, wx.EXPAND | wx.ALL, 10)
        btns = dlg.CreateButtonSizer(wx.OK | wx.CANCEL)
        if btns:
            sizer.Add(btns, 0, wx.EXPAND | wx.ALL, 10)
        dlg.SetSizerAndFit(sizer)
        dlg.CentreOnParent()
        if dlg.ShowModal() != wx.ID_OK:
            dlg.Destroy()
            return
        short = rb_short.GetValue()
        dlg.Destroy()
        self._lastVerseNumShort = short
        start, end = ("sov", "eov") if short else ("start_verse_num", "end_verse_num")
        self.InsertWithCaret("{%s}\n|\n{%s}\n" % (start, end))

    def OnInsertChorusBlock(self, evt):
        """Insert a chorus block, choosing the form with a radio button:
        {start_chorus} ... {end_chorus}  or  {soc} ... {eoc}"""
        default = self.pref.decoratorFormat.GetChorusLabel()
        dlg = wx.Dialog(self.frame, title=_("Chorus"))
        sizer = wx.BoxSizer(wx.VERTICAL)
        lbl = wx.StaticText(dlg, label=_("Label (leave empty for the default label):"))
        sizer.Add(lbl, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
        txt = wx.TextCtrl(dlg, value=default, size=(300, -1))
        _tt_label = _("Text shown as the chorus label. If left empty or unchanged, the default label is used.")
        lbl.SetToolTip(_tt_label)
        txt.SetToolTip(_tt_label)
        sizer.Add(txt, 0, wx.EXPAND | wx.ALL, 10)
        # I radio button sono figli dello StaticBox (non del dialogo): su
        # Linux/GTK e' necessario perche' ricevano correttamente click e
        # tooltip; su Windows il comportamento e' identico.
        sbox = wx.StaticBox(dlg, label=_("Form"))
        box = wx.StaticBoxSizer(sbox, wx.VERTICAL)
        rb_long = wx.RadioButton(sbox, label="{start_chorus} ... {end_chorus}", style=wx.RB_GROUP)
        rb_short = wx.RadioButton(sbox, label="{soc} ... {eoc}")
        rb_long.SetToolTip(_("Long form: {start_chorus} ... {end_chorus}"))
        rb_short.SetToolTip(_("Short form: {soc} ... {eoc} (start_of_chorus / end_of_chorus)"))
        if getattr(self, '_lastChorusShort', False):
            rb_short.SetValue(True)
        else:
            rb_long.SetValue(True)
        box.Add(rb_long, 0, wx.ALL, 5)
        box.Add(rb_short, 0, wx.ALL, 5)
        sizer.Add(box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        btns = dlg.CreateButtonSizer(wx.OK | wx.CANCEL)
        if btns:
            sizer.Add(btns, 0, wx.EXPAND | wx.ALL, 10)
        dlg.SetSizerAndFit(sizer)
        dlg.CentreOnParent()
        txt.SetFocus()
        txt.SelectAll()
        if dlg.ShowModal() != wx.ID_OK:
            dlg.Destroy()
            return
        label = txt.GetValue()
        short = rb_short.GetValue()
        dlg.Destroy()
        self._lastChorusShort = short
        start, end = ("soc", "eoc") if short else ("start_chorus", "end_chorus")
        if label == default or not label.strip():
            self.InsertWithCaret("{%s}\n|\n{%s}\n" % (start, end))
        else:
            self.InsertWithCaret("{%s:%s}\n|\n{%s}\n" % (start, label, end))

    def _FirstLineChords(self, skip=None):
        """Accordi [..] della prima riga del documento che ne contiene almeno
        uno. `skip` (range di righe) esclude le righe indicate."""
        import re
        for i in range(self.text.GetLineCount()):
            if skip is not None and i in skip:
                continue
            raw = re.findall(r'(?<!\[)\[(?!\[)([^\]]+)\]', self.text.GetLine(i))
            chords = [c.strip() for c in raw if c.strip()]
            if chords:
                return chords
        return []

    def _AskIntroChords(self, label, first_chords):
        """Finestra "Etichetta accordi introduzione", usata sia per inserire il
        blocco sia per modificarlo. Restituisce (etichetta, accordi), dove
        `accordi` e' la stringa "[..] [..]" se la checkbox e' attiva, altrimenti
        ""; None se si preme Annulla."""
        default = _("Intro")
        chord_line = ' '.join('[%s]' % c for c in first_chords)

        # ── Dialogo: etichetta + checkbox ─────────────────────────────────
        dlg = wx.Dialog(self.frame, title=_("Intro chords label"))
        vbox = wx.BoxSizer(wx.VERTICAL)

        vbox.Add(
            wx.StaticText(dlg, -1,
                _("Enter a label for the intro chords, or press Cancel to use '%s'.") % default),
            0, wx.ALL, 10)

        txt = wx.TextCtrl(dlg, -1, label)
        vbox.Add(txt, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)

        cb_first = wx.CheckBox(dlg, -1, _("Use the chords from the first line"))
        vbox.Add(cb_first, 0, wx.LEFT | wx.TOP, 10)

        # Anteprima degli accordi rilevati (o avviso se la prima riga non ne ha).
        # NB: niente Enable(False) per "sbiadire" il testo: su tema scuro il
        # controllo disabilitato diventa illeggibile. Uso il corsivo per
        # distinguere l'anteprima e i colori di sistema del tema (WINDOWTEXT per
        # gli accordi, GRAYTEXT per l'avviso), che restano leggibili ovunque.
        hint = wx.StaticText(dlg, -1,
            chord_line if first_chords else _("(no chords found in the first line)"))
        _hint_font = hint.GetFont()
        _hint_font.SetStyle(wx.FONTSTYLE_ITALIC)
        hint.SetFont(_hint_font)
        if first_chords:
            hint.SetForegroundColour(
                wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT))
        else:
            cb_first.Enable(False)
            hint.SetForegroundColour(
                wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        vbox.Add(hint, 0, wx.LEFT | wx.BOTTOM, 10)

        btn_sizer = dlg.CreateButtonSizer(wx.OK | wx.CANCEL)
        vbox.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_RIGHT, 10)

        dlg.SetSizer(vbox)
        vbox.Fit(dlg)
        dlg.SetMinSize((360, -1))
        txt.SetFocus()
        txt.SelectAll()

        if dlg.ShowModal() != wx.ID_OK:
            dlg.Destroy()
            return None

        label = txt.GetValue()
        use_first = cb_first.IsChecked() and bool(first_chords)
        dlg.Destroy()
        return label, (chord_line if use_first else "")

    def OnInsertChordBlock(self, evt):
        """Insert an intro chord block: {start_chord} ... {end_chord}

        Se la checkbox "Usa gli accordi della prima riga" è attiva, il blocco
        viene precompilato con gli accordi tra parentesi quadre [..] trovati
        nella prima riga del documento che ne contiene; altrimenti resta vuoto
        (cursore nel blocco) come in origine.
        """
        res = self._AskIntroChords(_("Intro"), self._FirstLineChords())
        if res is None:
            return
        label, chord_line = res

        # Con la checkbox attiva il corpo del blocco contiene gli accordi della
        # prima riga; altrimenti "|" (segnaposto del cursore nel blocco vuoto).
        body = chord_line or "|"

        if label.strip():
            self.InsertWithCaret("{start_chord:%s}\n%s\n{end_chord}\n" % (label, body))
        else:
            self.InsertWithCaret("{start_chord}\n%s\n{end_chord}\n" % body)

    def OnInsertBridge(self, evt):
        """Insert a bridge block: {start_bridge} ... {end_bridge}"""
        default = _("Bridge")
        label = wx.GetTextFromUser(
            _("Enter a label for the bridge, or press Cancel to use '%s'.") % default,
            _("Bridge label"),
            default,
            self.frame,
        )
        if label.strip():
            self.InsertWithCaret("{start_bridge:%s}\n|\n{end_bridge}\n" % label)
        else:
            self.InsertWithCaret("{start_bridge}\n|\n{end_bridge}\n")

    def OnInsertGrid(self, evt):
        """Insert a grid block: {start_of_grid} ... {end_of_grid}"""
        default = getattr(self.pref, 'gridDefaultLabel', _("Grid"))
        label = wx.GetTextFromUser(
            _("Enter a label for the grid, or press Cancel to omit the label."),
            _("Grid label"),
            default,
            self.frame,
        )
        if label == default or not label.strip():
            block = "{start_of_grid}\n| | | |\n{end_of_grid}\n"
        else:
            block = "{start_of_grid:%s}\n| | | |\n{end_of_grid}\n" % label
        # Inserisce il blocco e posiziona il cursore dentro la prima cella (dopo "| ")
        self.StripSelection()
        s, _e = self.text.GetSelection()
        self.text.ReplaceSelection(block)
        # La prima riga è "{start_of_grid...}\n", la seconda inizia con "| "
        # Il cursore deve stare dopo "| " (2 caratteri) dentro la prima cella
        header = block[:block.index('\n') + 1]   # es. "{start_of_grid}\n"
        caret = s + len(header) + 2              # dopo "| " della riga griglia
        self.text.SetSelection(caret, caret)

    def OnInsertTime(self, evt):
        """Inserisce la direttiva {time: <numeratore>/<denominatore>}, con
        'symbol' in coda se per 4/4 o 2/2 si sceglie il simbolo C."""
        d = wx.Dialog(self.frame, title=_("Time signature"))
        vbox = wx.BoxSizer(wx.VERTICAL)

        vbox.Add(wx.StaticText(d, -1, _("Enter the time signature (e.g. 4/4, 3/4, 6/8):")), 0, wx.ALL, 8)
        txt = wx.TextCtrl(d, -1, "4/4")
        vbox.Add(txt, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self._PrefillFromDirective(txt, 'time')
        # {time: 4/4 symbol}: nel campo restano i numeri, la parola 'symbol'
        # diventa la scelta qui sotto
        numbers, symbol = KeySignature.time_symbol(txt.GetValue())
        txt.ChangeValue(numbers)

        # Numeri o simbolo: solo 4/4 (C) e 2/2 (C tagliato) hanno un simbolo
        rb_num = wx.RadioButton(d, -1, _("Numbers"), style=wx.RB_GROUP)
        rb_sym = wx.RadioButton(d, -1, _("C symbol"))
        rb_sym.SetToolTip(_(
            "Available for 4/4 (C) and 2/2 (cut C). Applies to this time "
            "signature only."))
        (rb_sym if symbol else rb_num).SetValue(True)
        sym_h = d.FromDIP(28)
        sym_bmp = wx.StaticBitmap(d, -1, size=(sym_h, sym_h))
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.Add(rb_num, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 16)
        row.Add(rb_sym, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        row.Add(sym_bmp, 0, wx.ALIGN_CENTER_VERTICAL)
        row.Add((1, sym_h))     # riga sempre alta uguale, anche senza simbolo
        vbox.Add(row, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)

        cb_show = wx.CheckBox(d, -1, _("Show in 'Songpress++ Page'"))
        cb_show.SetToolTip(_(
            "Checked: the value is shown in 'Songpress++ Page' and in print. "
            "Unchecked: the directive stays in the song text as metadata only."))
        vbox.Add(cb_show, 0, wx.LEFT | wx.TOP | wx.BOTTOM, 8)

        # Lineetta tra i due numeri: letta da SongDecorator a ogni render
        # (/Rendering, time_hide_line); predefinito: senza lineetta
        cb_line = wx.CheckBox(d, -1, _("Remove the line between the two numbers"))
        cb_line.SetToolTip(_(
            "Checked: the two numbers are stacked without a line, as on a staff. "
            "Unchecked: they are shown as a fraction. Applies to all songs."))
        cb_line.SetValue(self._ReadArrowVisible('time_hide_line'))
        vbox.Add(cb_line, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        is_shown = getattr(self.pref, 'timeDisplay', True)
        cb_show.SetValue(is_shown)

        def chosen_symbol():
            """'common' o 'cut' se va scritto il simbolo, altrimenti None."""
            return (KeySignature.symbol_for(txt.GetValue())
                    if rb_sym.GetValue() else None)

        def update(e=None):
            shown = cb_show.GetValue()
            avail = KeySignature.symbol_for(txt.GetValue())
            txt.Enable(shown)
            rb_num.Enable(shown and avail is not None)
            rb_sym.Enable(shown and avail is not None)
            # Con il simbolo non ci sono due numeri da separare
            cb_line.Enable(shown and chosen_symbol() is None)
            img = None
            if avail:
                c = wx.SystemSettings.GetColour(
                    wx.SYS_COLOUR_WINDOWTEXT if rb_sym.IsEnabled()
                    else wx.SYS_COLOUR_GRAYTEXT)
                img = _svg_to_wximage(
                    KeySignature.symbol_svg(
                        avail, sym_h, '#%02x%02x%02x' % (c.Red(), c.Green(), c.Blue())),
                    int(sym_h * KeySignature.symbol_aspect(avail)), sym_h)
            sym_bmp.SetBitmap(wx.Bitmap(img) if img is not None else wx.NullBitmap)
            sym_bmp.Show(img is not None)
            row.Layout()
        cb_show.Bind(wx.EVT_CHECKBOX, update)
        txt.Bind(wx.EVT_TEXT, update)
        rb_num.Bind(wx.EVT_RADIOBUTTON, update)
        rb_sym.Bind(wx.EVT_RADIOBUTTON, update)
        update()

        btn_sizer = d.CreateButtonSizer(wx.OK | wx.CANCEL)
        vbox.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        d.SetSizer(vbox)
        vbox.Fit(d)

        if d.ShowModal() == wx.ID_OK:
            self._WriteArrowVisible('time_hide_line', cb_line.GetValue())
            self.pref.timeDisplay = cb_show.GetValue()
            self.previewCanvas.SetTimeDisplay(self.pref.timeDisplay)
            self._SaveTempoDisplay()
            val = txt.GetValue().strip()
            if chosen_symbol():
                val += u' ' + KeySignature.TIME_SYMBOL_WORD
            self._InsertDirectiveValue('time', val)
            self.previewCanvas.Refresh(self._get_display_text())
        d.Destroy()

    def OnInsertTempo(self, evt):
        """Inserisce la direttiva {tempo: <valore>} oppure, scegliendo una
        delle note, la variante a icona fissa ({tempo_m:}, {tempo_mp:}...).
        Col cursore dentro una di queste direttive la finestra la modifica."""
        # (nome, descrizione): due per riga, a destra la nota puntata
        fixed_notes = (
            ('tempo_m',  'minima',           _("Half note")),
            ('tempo_mp', 'minima_punto',     _("Dotted half note")),
            ('tempo_s',  'semiminima',       _("Quarter note")),
            ('tempo_sp', 'semiminima_punto', _("Dotted quarter note")),
            ('tempo_c',  'croma',            _("Eighth note")),
            ('tempo_cp', 'croma_punto',      _("Dotted eighth note")),
        )
        cur = self._FindDirectiveSpan(
            ('tempo',) + tuple(n for n, _i, _d in fixed_notes))
        cur_name = cur['name'] if cur else None
        d = wx.Dialog(self.frame, title=_("Tempo"))
        vbox = wx.BoxSizer(wx.VERTICAL)

        vbox.Add(wx.StaticText(d, -1, _("Enter the song tempo (e.g. 120):")), 0, wx.ALL, 8)
        txt = wx.TextCtrl(d, -1, "")
        vbox.Add(txt, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        if cur and cur['value'].strip():
            txt.SetValue(cur['value'].strip())

        # «Circa»: '~' davanti al valore ({tempo:~125}). La casella e il testo
        # restano allineati: la '~' si puo' anche scrivere a mano nel campo.
        cb_approx = wx.CheckBox(d, -1, _("Approximate value (~)"))
        cb_approx.SetToolTip(_(
            "Writes '~' before the value, meaning \"about\" (e.g. ~125)."))
        cb_approx.SetValue(txt.GetValue().lstrip().startswith('~'))
        vbox.Add(cb_approx, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)

        def on_approx(e):
            v = txt.GetValue().strip().lstrip('~').lstrip()
            txt.ChangeValue(('~' + v) if cb_approx.GetValue() else v)
            txt.SetFocus()
            txt.SetInsertionPointEnd()
        cb_approx.Bind(wx.EVT_CHECKBOX, on_approx)

        def on_tempo_text(e):
            cb_approx.SetValue(txt.GetValue().lstrip().startswith('~'))
            e.Skip()
        txt.Bind(wx.EVT_TEXT, on_tempo_text)

        vbox.Add(wx.StaticText(d, -1, _("Display as:")), 0, wx.LEFT | wx.TOP, 8)

        # Icone: prima scelta img/vector/<nome>.svg, ripiego img/<nome>.png
        _icon_sz = getattr(self.pref, 'tempoIconSize', 24)
        _icon_col = self._getTempoIconColour()
        note_bmp = self._tempoIconBitmap('tempo_note', _icon_sz, _icon_col)
        metro_bmp = self._tempoIconBitmap('metronomeWindows', _icon_sz, _icon_col)

        # ── Griglia a 2 colonne dentro un StaticBox ────────────────────
        rb_box = wx.StaticBoxSizer(wx.StaticBox(d), wx.VERTICAL)
        grid = wx.FlexGridSizer(rows=5, cols=2, vgap=6, hgap=20)
        grid.AddGrowableCol(0, 1)
        grid.AddGrowableCol(1, 1)

        # Cella (0,0): Testo "Tempo: "
        rb_none = wx.RadioButton(d, -1, _("Tempo:"), style=wx.RB_GROUP)
        cell_none = wx.BoxSizer(wx.HORIZONTAL)
        cell_none.Add(rb_none, 0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(cell_none, 0, wx.ALIGN_CENTER_VERTICAL)

        # Cella (0,1): BPM
        rb_bpm = wx.RadioButton(d, -1, "BPM")
        cell_bpm = wx.BoxSizer(wx.HORIZONTAL)
        cell_bpm.Add(rb_bpm, 0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(cell_bpm, 0, wx.ALIGN_CENTER_VERTICAL)

        # Cella (1,0): Nota musicale (♩)
        rb_note = wx.RadioButton(d, -1, "")
        note_icon = wx.StaticBitmap(d, -1, note_bmp)
        note_icon.Bind(wx.EVT_LEFT_DOWN, lambda e: rb_note.SetValue(True))
        cell_note = wx.BoxSizer(wx.HORIZONTAL)
        cell_note.Add(rb_note,   0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        cell_note.Add(note_icon, 0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(cell_note, 0, wx.ALIGN_CENTER_VERTICAL)

        # Cella (1,1): Metronomo
        rb_metro = wx.RadioButton(d, -1, "")
        metro_icon = wx.StaticBitmap(d, -1, metro_bmp)
        metro_icon.Bind(wx.EVT_LEFT_DOWN, lambda e: rb_metro.SetValue(True))
        cell_metro = wx.BoxSizer(wx.HORIZONTAL)
        cell_metro.Add(rb_metro,   0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        cell_metro.Add(metro_icon, 0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(cell_metro, 0, wx.ALIGN_CENTER_VERTICAL)

        # Righe 2-4: note a icona fissa
        fixed_radios = {}
        fixed_icons = []
        for name, icon_name, label in fixed_notes:
            rb = wx.RadioButton(d, -1, "")
            icon = wx.StaticBitmap(
                d, -1, self._tempoIconBitmap(icon_name, _icon_sz, _icon_col))
            icon.Bind(wx.EVT_LEFT_DOWN, lambda e, r=rb: r.SetValue(True))
            tip = u"%s  {%s:}" % (label, name)
            rb.SetToolTip(tip)
            icon.SetToolTip(tip)
            cell = wx.BoxSizer(wx.HORIZONTAL)
            cell.Add(rb,   0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
            cell.Add(icon, 0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(cell, 0, wx.ALIGN_CENTER_VERTICAL)
            fixed_radios[name] = rb
            fixed_icons.append(icon)

        rb_box.Add(grid, 0, wx.ALL, 8)
        vbox.Add(rb_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)

        cb_show = wx.CheckBox(d, -1, _("Show in 'Songpress++ Page'"))
        cb_show.SetToolTip(_(
            "Checked: the value is shown in 'Songpress++ Page' and in print. "
            "Unchecked: the directive stays in the song text as metadata only."))
        vbox.Add(cb_show, 0, wx.LEFT | wx.TOP | wx.BOTTOM, 8)

        td = getattr(self.pref, 'tempoDisplay', 0)
        is_meta = (td == -1)
        cb_show.SetValue(not is_meta)
        rb_none.SetValue(td == 0)
        rb_note.SetValue(td == 1)
        rb_bpm.SetValue(td == 2)
        rb_metro.SetValue(td == 3)
        if cur_name in fixed_radios:
            fixed_radios[cur_name].SetValue(True)
        # Senza «Mostra in 'Pagina Songpress++'» si disattivano solo i modi di visualizzazione di {tempo:}.
        # Le note restano attive: dicono a quale figura si riferisce il
        # valore (e quindi quale comando si scrive); «Tempo:» resta attivo
        # per scrivere {tempo:} senza figura.
        display_ctrls = (rb_note, rb_bpm, note_icon, rb_metro, metro_icon)
        previous = []       # modo selezionato prima di togliere la spunta

        def apply_meta(is_on):
            if is_on:
                for r in (rb_note, rb_bpm, rb_metro):
                    if r.GetValue():
                        previous[:] = [r]
                if previous or not any(
                        r.GetValue() for r in fixed_radios.values()):
                    rb_none.SetValue(True)
            elif previous:
                if rb_none.GetValue():
                    previous[0].SetValue(True)
                previous[:] = []
            for ctrl in display_ctrls:
                ctrl.Enable(not is_on)

        apply_meta(is_meta)

        def on_meta(e):
            apply_meta(not cb_show.GetValue())
        cb_show.Bind(wx.EVT_CHECKBOX, on_meta)

        btn_sizer = d.CreateButtonSizer(wx.OK | wx.CANCEL)
        vbox.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        d.SetSizer(vbox)
        vbox.Fit(d)

        if d.ShowModal() == wx.ID_OK:
            val = txt.GetValue().strip()
            if val == '~':      # casella «circa» senza numero: campo vuoto
                val = ''
            new_name = next((n for n, r in fixed_radios.items()
                             if r.GetValue()), 'tempo')
            if not cb_show.GetValue():
                if self.pref.tempoDisplay != -1:
                    self.pref.tempoDisplayShown = self.pref.tempoDisplay
                self.pref.tempoDisplay = -1
            elif new_name != 'tempo':
                # La nota fissa non cambia la modalita' di {tempo:}; esce solo
                # da «solo metadati», tornando alla modalita' mostrata prima.
                if self.pref.tempoDisplay == -1:
                    self.pref.tempoDisplay = getattr(self.pref, 'tempoDisplayShown', 0)
            elif rb_note.GetValue():
                self.pref.tempoDisplay = 1
            elif rb_bpm.GetValue():
                self.pref.tempoDisplay = 2
            elif rb_metro.GetValue():
                self.pref.tempoDisplay = 3
            else:
                self.pref.tempoDisplay = 0
            self.previewCanvas.SetTempoDisplay(self.pref.tempoDisplay)
            self.previewCanvas.SetTempoIconSize(getattr(self.pref, 'tempoIconSize', 24))
            self.previewCanvas.SetTempoIconColour(self._getTempoIconColour())
            self._SaveTempoDisplay()
            # Le varianti a icona fissa non accettano il suffisso ",M"
            if new_name != 'tempo':
                val = val.partition(',')[0].strip()
            if cur is None or (cur_name == new_name and val):
                self._InsertDirectiveValue(new_name, val)
            else:
                # Cambio di comando: si riscrive l'intera direttiva
                new_val = val or cur['value'].strip()
                if new_name != 'tempo':
                    new_val = new_val.partition(',')[0].strip()
                if cur_name != new_name:
                    self._ReplaceRange(cur['ds'], cur['de'],
                                       u"{%s:%s}" % (new_name, new_val))
            self.previewCanvas.Refresh(self._get_display_text())
        d.Destroy()

    def OnInsertTempoLabel(self, evt):
        """Inserisce la direttiva {tempo_label: <indicazione agogica>}."""

        # Indicazioni agogiche standard, dalla più lenta alla più veloce
        _AGOGIC_LABELS = [
            "Grave",
            "Largo",
            "Larghetto",
            "Lento",
            "Adagio",
            "Adagietto",
            "Andante",
            "Andantino",
            "Moderato",
            "Allegretto",
            "Allegro",
            "Vivace",
            "Presto",
            "Prestissimo",
        ]

        d = wx.Dialog(self.frame, title=_("Tempo marking"))
        vbox = wx.BoxSizer(wx.VERTICAL)

        vbox.Add(
            wx.StaticText(d, -1, _("Select or type a tempo marking:")),
            0, wx.ALL, 8
        )

        combo = wx.ComboBox(
            d, -1,
            value="",
            choices=_AGOGIC_LABELS,
            style=wx.CB_DROPDOWN
        )
        vbox.Add(combo, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self._PrefillFromDirective(combo, 'tempo_label')

        vbox.Add(
            wx.StaticText(
                d, -1,
                _("You can also type a custom expression (e.g. \"Allegretto moderato\").")
            ),
            0, wx.LEFT | wx.RIGHT | wx.TOP, 8
        )

        btn_sizer = d.CreateButtonSizer(wx.OK | wx.CANCEL)
        vbox.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        d.SetSizer(vbox)
        vbox.Fit(d)
        combo.SetFocus()

        if d.ShowModal() == wx.ID_OK:
            val = combo.GetValue().strip()
            self._InsertDirectiveValue('tempo_label', val)
            self.previewCanvas.Refresh(self._get_display_text())
        d.Destroy()

    def OnInsertMeta(self, evt):
        """Inserisce la direttiva {meta: <campo> <valore>} (es. uso liturgico).
        Nel file vanno nome del campo e valore nella lingua dell'interfaccia."""
        _FIELDS = _meta_fields()
        _LABELS = [f[2] for f in _FIELDS]

        def values_for(label):
            for key, ident, lab, vals in _FIELDS:
                if lab == label:
                    return [t for c, t in vals]
            return []

        # Cursore dentro un {meta: campo valore} esistente ("Modifica direttiva"):
        # la finestra parte dai valori attuali e alla conferma li sostituisce.
        sp = self._FindDirectiveSpan('meta')
        init_label, init_val = _LABELS[0], u""
        if sp is not None:
            parts = sp['value'].strip().split(None, 1)
            if parts:
                known = [f for f in _FIELDS
                         if f[0] == _meta_canonical_key(parts[0])]
                init_label = known[0][2] if known else parts[0]
                init_val = _meta_value_tr(parts[1]) if len(parts) > 1 else u""

        d = wx.Dialog(self.frame, title=_("Metadata"))
        vbox = wx.BoxSizer(wx.VERTICAL)

        vbox.Add(wx.StaticText(d, -1, _("Field:")), 0, wx.ALL, 8)
        field = wx.ComboBox(d, -1, value=init_label, choices=_LABELS,
                            style=wx.CB_DROPDOWN)
        vbox.Add(field, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        vbox.Add(wx.StaticText(d, -1, _("Value:")), 0, wx.ALL, 8)
        value = wx.ComboBox(d, -1, value=init_val, choices=values_for(init_label),
                            style=wx.CB_DROPDOWN)
        vbox.Add(value, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        vbox.Add(self._MakeInfoNote(
            d,
            _("Type a custom field or value if needed. Several values can be separated by commas."),
            wrap=420),
            0, wx.EXPAND | wx.ALL, 8)

        cb_show = wx.CheckBox(d, -1, _("Show in 'Songpress++ Page'"))
        cb_show.SetToolTip(_(
            "Checked: the value is shown in 'Songpress++ Page' and in print. "
            "Unchecked: the directive stays in the song text as metadata only."))
        cb_show.SetValue(getattr(self.pref, 'metaDisplay', False))
        vbox.Add(cb_show, 0, wx.LEFT | wx.BOTTOM, 8)

        def on_field(e):
            label = field.GetValue().strip()
            value.Clear()
            for v in values_for(label):
                value.Append(v)
            value.SetValue(u"")
        field.Bind(wx.EVT_COMBOBOX, on_field)

        btn_sizer = d.CreateButtonSizer(wx.OK | wx.CANCEL)
        vbox.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        d.SetSizer(vbox)
        vbox.Fit(d)
        value.SetFocus()

        if d.ShowModal() == wx.ID_OK:
            label = field.GetValue().strip()
            name = None
            for key, ident, lab, vals in _FIELDS:
                if lab == label:
                    name = ident      # nome del campo nella lingua corrente
                    break
            if name is None:      # campo personalizzato digitato a mano
                name = u"_".join(label.split())
            val = u", ".join(
                v.strip() for v in value.GetValue().split(u",") if v.strip())
            self.pref.metaDisplay = cb_show.GetValue()
            self._SaveTempoDisplay()
            if name and sp is not None:
                self._ReplaceRange(
                    sp['ds'], sp['de'],
                    u"{meta: %s %s}" % (name, val) if val else u"{meta: %s}" % name)
                self.previewCanvas.Refresh(self._get_display_text())
            elif name:
                self._StepOutOfBraces()
                if val:
                    self.InsertWithCaret(u"{meta: %s %s}" % (name, val))
                else:
                    self.InsertWithCaret(u"{meta: %s |}" % name)
                self.previewCanvas.Refresh(self._get_display_text())
        d.Destroy()

    def _SongBounds(self):
        """(testo, inizio, fine) del brano in cui si trova il cursore: il testo
        fra il {new_song} precedente e il successivo (o gli estremi)."""
        import re
        full = self.text.GetText()
        cur = len(self.text.GetTextRange(0, self.text.GetCurrentPos()))
        starts = [m.end() for m in
                  re.finditer(r'\{new_song\}', full[:cur], re.IGNORECASE)]
        lo = starts[-1] if starts else 0
        m = re.search(r'\{new_song\}', full[cur:], re.IGNORECASE)
        hi = cur + m.start() if m else len(full)
        return full, lo, hi

    def _SongKeySpan(self):
        """Direttiva {key: ...} del brano corrente: dict con 'vs'/'ve'
        (inizio e fine del valore, in byte) e 'value'; None se manca."""
        import re
        try:
            full, lo, hi = self._SongBounds()
            m = re.search(r'\{\s*key\s*:([^}]*)\}', full[lo:hi], re.IGNORECASE)
            if m is None:
                return None
            a, b = lo + m.start(1), lo + m.end(1)
            return {'vs': len(full[:a].encode('utf-8')),
                    've': len(full[:b].encode('utf-8')),
                    'value': m.group(1)}
        except Exception:
            return None

    def _DetectSongKey(self):
        """(tonalita', notazione) rilevata dagli accordi del brano corrente,
        oppure None."""
        try:
            full, lo, hi = self._SongBounds()
            t = full[lo:hi]
            notation = autodetectNotation(t, self.pref.notations)
            count, key, dc, easiest, de = findEasiestKey(
                t, self.pref.GetEasyChords(), notation)
            if count > 0 and key:
                return key, notation
        except Exception:
            pass
        return None

    def OnInsertKeySig(self, evt):
        """Finestra dell'armatura di chiave: inserisce {keysig: ...}, o modifica
        quella su cui si trova il cursore."""
        # Tonalita' maggiore e relativa minore per 0..7 alterazioni
        keys = {
            '#': ('C Am', 'G Em', 'D Bm', 'A F#m', 'E C#m', 'B G#m', 'F# D#m', 'C# A#m'),
            'b': ('C Am', 'F Dm', 'Bb Gm', 'Eb Cm', 'Ab Fm', 'Db Bbm', 'Gb Ebm', 'Cb Abm'),
        }
        clefs = ('G', 'F', 'both')
        aligns = ('left', 'center', 'right')

        sp = self._FindDirectiveSpan('keysig')
        init = {'count': 1, 'kind': '#', 'align': 'left', 'size': 100, 'clef': 'G'}
        if sp is not None:
            info = KeySignature.parse(sp['value'])[0]
            if info is not None:
                init = info

        # {time:} che la pagina scrivera' sul rigo, per l'anteprima
        staff_time = None
        if getattr(self.pref, 'timeDisplay', True):
            full, lo, hi = self._SongBounds()
            if sp is not None:
                raw = full.encode('utf-8')
                a = len(raw[:sp['ds']].decode('utf-8'))
                b = len(raw[:sp['de']].decode('utf-8'))
            else:
                a = b = len(self.text.GetTextRange(0, self.text.GetCurrentPos()))
            staff_time = KeySignature.find_time(full[lo:a], full[b:hi])

        d = wx.Dialog(self.frame, title=_(u"Key signature"))
        vbox = wx.BoxSizer(wx.VERTICAL)

        kind = wx.RadioBox(d, -1, _(u"Accidentals"),
                           choices=[_(u"Sharps \u266f"), _(u"Flats \u266d")])
        kind.SetSelection(1 if init['kind'] == 'b' else 0)
        vbox.Add(kind, 0, wx.EXPAND | wx.ALL, 8)

        grid = wx.FlexGridSizer(cols=2, vgap=8, hgap=8)
        grid.Add(wx.StaticText(d, -1, _(u"Number (0-7):")), 0, wx.ALIGN_CENTER_VERTICAL)
        count = wx.SpinCtrl(d, -1, min=0, max=7, initial=init['count'])
        grid.Add(count)
        grid.Add(wx.StaticText(d, -1, _(u"Size (%):")), 0, wx.ALIGN_CENTER_VERTICAL)
        size = wx.SpinCtrl(d, -1, min=KeySignature.SIZE_MIN,
                           max=KeySignature.SIZE_MAX, initial=init['size'])
        size.SetIncrement(10)
        grid.Add(size)
        vbox.Add(grid, 0, wx.LEFT | wx.RIGHT, 8)

        key_label = wx.StaticText(d, -1, u"")
        vbox.Add(key_label, 0, wx.ALL, 8)

        clef = wx.RadioBox(d, -1, _(u"Clef"), choices=[
            _(u"Treble (G)"), _(u"Bass (F)"), _(u"Piano (both)")])
        clef.SetSelection(clefs.index(init['clef']))
        vbox.Add(clef, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        align = wx.RadioBox(d, -1, _(u"Alignment"), choices=[
            _(u"Left"), _(u"Center"), _(u"Right")])
        align.SetSelection(aligns.index(init['align']))
        vbox.Add(align, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # Anteprima su fondo bianco, con l'allineamento scelto
        pw, ph = 340, 200
        preview = wx.Panel(d, -1, size=(pw, ph), style=wx.BORDER_SIMPLE)
        preview.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        vbox.Add(preview, 0, wx.ALIGN_CENTER | wx.LEFT | wx.RIGHT, 8)
        if staff_time:
            # Il tempo non si sceglie qui: si dice da dove arriva
            vbox.Add(wx.StaticText(
                d, -1, _(u"Time signature %s taken from {time:}")
                % KeySignature.time_symbol(staff_time)[0]),
                0, wx.LEFT | wx.RIGHT | wx.TOP, 8)

        code = wx.StaticText(d, -1, u"")
        vbox.Add(code, 0, wx.ALL, 8)

        def values():
            return (count.GetValue(), 'b' if kind.GetSelection() else '#',
                    size.GetValue(), clefs[clef.GetSelection()],
                    aligns[align.GetSelection()])

        def directive():
            n, k, sz, cl, al = values()
            parts = [u"%d%s" % (n, k) if n else u"0"]
            if cl != 'G':
                parts.append(u"clef=" + cl)
            if al != 'left':
                parts.append(al)
            if sz != 100:
                parts.append(u"size=%d" % sz)
            return u"{keysig: %s}" % u" ".join(parts)

        # --- Circolo delle quinte --------------------------------------
        # Anello esterno: tonalita' maggiori; anello interno: relative
        # minori. Un clic sceglie l'armatura (numero e tipo di alterazioni).
        # Ci sono 15 spicchi uguali (da 7 bemolli a 7 diesis, con DO in
        # alto): le tonalita' enarmoniche stanno in spicchi separati.
        import math
        circ_notation = (self.pref.notations[0] if self.pref.notations
                         else enNotation)

        # (numero, tipo, angolo iniziale, angolo finale), in gradi in senso
        # orario a partire dall'alto
        step = 360.0 / 15
        segs = []
        for sgn in range(-7, 8):
            c = sgn * step
            segs.append((abs(sgn), '#' if sgn >= 0 else 'b',
                         c - step / 2, c + step / 2))

        def pretty(name):
            name = name.replace(u'#', u'\u266f')
            if len(name) > 1 and name.endswith('b'):
                name = name[:-1] + u'\u266d'
            return name

        # nome maggiore (MAIUSCOLO) e relativa minore (minuscolo), nella
        # notazione scelta nelle preferenze
        circ_labels = {}
        for n, k, a0, a1 in segs:
            maj, mnr = keys[k][n].split()
            circ_labels[(n, k)] = (
                pretty(translateChord(maj, enNotation, circ_notation)),
                pretty(translateChord(mnr[:-1], enNotation,
                                      circ_notation)).lower())

        def acc_text(n, k):
            if not n:
                return u"0"
            return u"%d%s" % (n, u"\u266d" if k == 'b' else u"\u266f")

        def key_name(n, k, minor):
            """Tonalita' scelta, nella notazione delle preferenze."""
            maj, mnr = keys[k][n].split()
            return translateChord(mnr if minor else maj, enNotation,
                                  circ_notation)

        def altered_notes(n, k):
            order = u"FCGDAEB" if k == '#' else u"BEADGCF"
            sym = u"\u266f" if k == '#' else u"\u266d"
            return [translateChord(c, enNotation, circ_notation) + sym
                    for c in order[:n]]

        def key_lookup(value, notations=None):
            """(numero, tipo, minore) di una tonalita' come "Sol" o "Fa#m";
            None se non e' riconosciuta o non ha un'armatura da 0 a 7."""
            import re
            cands = list(notations or self.pref.notations or [])
            if enNotation not in cands:
                cands.append(enNotation)
            for nt in cands:
                try:
                    en = translateChord(value.strip(), nt, enNotation)
                except Exception:
                    continue
                m = re.fullmatch(r'([A-G][#b]?)(m|min|-)?', (en or u"").strip())
                if not m:
                    continue
                minor = bool(m.group(2))
                name = m.group(1) + (u"m" if minor else u"")
                for n, k, a0, a1 in segs:
                    maj, mnr = keys[k][n].split()
                    if name == (mnr if minor else maj):
                        return n, k, minor
            return None

        circ_box = wx.StaticBoxSizer(wx.VERTICAL, d, _(u"Circle of fifths"))
        circ = wx.Panel(circ_box.GetStaticBox(), -1,
                        size=d.FromDIP(wx.Size(340, 340)),
                        style=wx.WANTS_CHARS | wx.BORDER_NONE)
        circ.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        circ_box.Add(circ, 0, wx.ALL, 4)
        circ_hover = [None]
        circ_minor = [False]    # True: tonalita' minore (anello interno)

        # Note alterate dell'armatura scelta
        alt_lbl = wx.StaticText(circ_box.GetStaticBox(), -1, u"")
        alt_lbl.SetMinSize(wx.Size(-1, 2 * alt_lbl.GetCharHeight() + 4))
        circ_box.Add(alt_lbl, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        # Scrive anche {key: ...} con la tonalita' scelta sul circolo
        cb_key = wx.CheckBox(circ_box.GetStaticBox(), -1, u"")
        cb_key.SetToolTip(_(
            u"Writes (or updates) the {key:} directive with the key chosen on "
            u"the circle: outer ring = major, inner ring = minor."))
        circ_box.Add(cb_key, 0, wx.ALL, 8)

        def current_key():
            n, k = values()[:2]
            return (0, '#') if n == 0 else (n, k)

        def circ_geom():
            cw, ch = circ.GetClientSize()
            r_out = min(cw, ch) / 2.0 - 4
            return cw / 2.0, ch / 2.0, r_out, r_out * 0.66, r_out * 0.36

        def circ_hit(x, y):
            cx, cy, r_out, r_mid, r_in = circ_geom()
            dx, dy = x - cx, y - cy
            if not r_in <= math.hypot(dx, dy) <= r_out:
                return None
            ang = (math.degrees(math.atan2(dy, dx)) + 90) % 360
            for s in segs:
                if (ang - s[2]) % 360 < (s[3] - s[2]):
                    return s
            return None

        def blend(c1, c2, t):
            return wx.Colour(*(int(a + (b - a) * t) for a, b in
                               zip(c1.Get()[:3], c2.Get()[:3])))

        def on_circ_paint(e):
            dc = wx.AutoBufferedPaintDC(circ)
            bg = d.GetBackgroundColour()
            dc.SetBackground(wx.Brush(bg))
            dc.Clear()
            gc = wx.GraphicsContext.Create(dc)
            if gc is None:
                return
            sysc = wx.SystemSettings.GetColour
            col_win = sysc(wx.SYS_COLOUR_WINDOW)
            col_txt = sysc(wx.SYS_COLOUR_WINDOWTEXT)
            col_line = sysc(wx.SYS_COLOUR_BTNSHADOW)
            col_sel = sysc(wx.SYS_COLOUR_HIGHLIGHT)
            col_seltxt = sysc(wx.SYS_COLOUR_HIGHLIGHTTEXT)
            fill_out = col_win
            fill_in = blend(col_win, bg, 0.6)
            cx, cy, r_out, r_mid, r_in = circ_geom()
            cur = current_key()

            base = d.GetFont()
            f_major = wx.Font(base)
            f_major.SetWeight(wx.FONTWEIGHT_BOLD)
            f_minor = wx.Font(base)
            f_minor.SetPointSize(max(6, base.GetPointSize() - 1))
            f_big = wx.Font(base)
            f_big.SetWeight(wx.FONTWEIGHT_BOLD)
            f_big.SetPointSize(base.GetPointSize() * 2)

            def pt(r, a):
                t = math.radians(a - 90)
                return cx + r * math.cos(t), cy + r * math.sin(t)

            def wedge(r0, r1, a0, a1):
                steps = max(2, int(math.ceil((a1 - a0) / 2.0)))
                angs = [a0 + (a1 - a0) * i / float(steps)
                        for i in range(steps + 1)]
                path = gc.CreatePath()
                x, y = pt(r1, angs[0])
                path.MoveToPoint(x, y)
                for a in angs[1:]:
                    path.AddLineToPoint(*pt(r1, a))
                for a in reversed(angs):
                    path.AddLineToPoint(*pt(r0, a))
                path.CloseSubpath()
                return path

            def text_at(s, font, color, r, a, avail=None):
                # Se il nome e' piu' largo dello spicchio, rimpicciolisce il
                # carattere finche' ci sta
                if avail:
                    font = wx.Font(font)
                    gc.SetFont(font, color)
                    while (font.GetPointSize() > 5
                           and gc.GetTextExtent(s)[0] > avail):
                        font.SetPointSize(font.GetPointSize() - 1)
                        gc.SetFont(font, color)
                gc.SetFont(font, color)
                tw, th = gc.GetTextExtent(s)[:2]
                x, y = pt(r, a)
                gc.DrawText(s, x - tw / 2.0, y - th / 2.0)

            # Diesis in tinta calda, bemolli in tinta fredda, DO neutro
            warm = wx.Colour(255, 150, 50)
            cool = wx.Colour(60, 140, 255)
            gc.SetPen(wx.Pen(col_line, 1))
            for n, k, a0, a1 in segs:
                key = (n, k)
                sel = key == cur
                hov = (not sel and circ_hover[0] is not None
                       and circ_hover[0][:2] == key)
                tint = None if not n else (warm if k == '#' else cool)
                for ring, (r0, r1, base_fill) in enumerate(
                        ((r_mid, r_out, fill_out), (r_in, r_mid, fill_in))):
                    if tint is not None:
                        base_fill = blend(base_fill, tint, 0.16)
                    # anello 0 = maggiore, anello 1 = minore
                    if sel and (ring == 1) == circ_minor[0]:
                        fill = col_sel
                    elif sel:
                        fill = blend(base_fill, col_sel, 0.4)
                    elif hov:
                        fill = blend(base_fill, col_sel, 0.25)
                    else:
                        fill = base_fill
                    gc.SetBrush(wx.Brush(fill))
                    gc.DrawPath(wedge(r0, r1, a0, a1))
                am = (a0 + a1) / 2.0
                tc_maj = col_seltxt if sel and not circ_minor[0] else col_txt
                tc_min = col_seltxt if sel and circ_minor[0] else col_txt
                major, minor = circ_labels[key]
                span = math.radians(a1 - a0)
                r_maj = (r_mid + r_out) / 2.0
                r_min = (r_in + r_mid) / 2.0
                text_at(major, f_major, tc_maj, r_maj, am, r_maj * span * 0.9)
                text_at(minor, f_minor, tc_min, r_min, am, r_min * span * 0.9)

            # Centro: numero di alterazioni e tonalita' scelta
            gc.SetBrush(wx.Brush(bg))
            gc.DrawEllipse(cx - r_in, cy - r_in, 2 * r_in, 2 * r_in)
            major, minor = circ_labels[cur]
            text_at(acc_text(*cur), f_big, col_txt, r_in * 0.22, 0)
            gc.SetFont(f_minor, col_txt)
            label = u"%s / %s" % (major, minor)
            tw, th = gc.GetTextExtent(label)[:2]
            gc.DrawText(label, cx - tw / 2.0, cy + r_in * 0.42 - th / 2.0)

            if circ.HasFocus():
                gc.SetPen(wx.Pen(col_sel, 2))
                gc.SetBrush(wx.TRANSPARENT_BRUSH)
                gc.DrawEllipse(cx - r_out - 2, cy - r_out - 2,
                               2 * r_out + 4, 2 * r_out + 4)

        def pick(n, k):
            if n:
                kind.SetSelection(1 if k == 'b' else 0)
            count.SetValue(n)
            update()

        def on_circ_click(e):
            circ.SetFocus()
            s = circ_hit(e.GetX(), e.GetY())
            if s is not None:
                cx, cy, r_out, r_mid, r_in = circ_geom()
                circ_minor[0] = (math.hypot(e.GetX() - cx, e.GetY() - cy)
                                 < r_mid)
                pick(s[0], s[1])

        def on_circ_move(e):
            s = circ_hit(e.GetX(), e.GetY())
            if s is not circ_hover[0]:
                circ_hover[0] = s
                circ.SetCursor(wx.Cursor(
                    wx.CURSOR_HAND if s else wx.CURSOR_ARROW))
                if s:
                    n, k = s[:2]
                    major, minor = circ_labels[(n, k)]
                    circ.SetToolTip(u"%s / %s  (%s)"
                                    % (major, minor, acc_text(n, k)))
                else:
                    circ.UnsetToolTip()
                circ.Refresh()
            e.Skip()

        def on_circ_leave(e):
            if circ_hover[0] is not None:
                circ_hover[0] = None
                circ.Refresh()

        def on_circ_key(e):
            code_ = e.GetKeyCode()
            n, k = current_key()
            cur_s = n if k == '#' else -n
            if code_ in (wx.WXK_RIGHT, wx.WXK_UP):
                cur_s += 1
            elif code_ in (wx.WXK_LEFT, wx.WXK_DOWN):
                cur_s -= 1
            elif code_ == wx.WXK_HOME:
                cur_s = 0
            else:
                e.Skip()
                return
            cur_s = max(-7, min(7, cur_s))
            pick(abs(cur_s), '#' if cur_s >= 0 else 'b')

        circ.Bind(wx.EVT_PAINT, on_circ_paint)
        circ.Bind(wx.EVT_LEFT_DOWN, on_circ_click)
        circ.Bind(wx.EVT_MOTION, on_circ_move)
        circ.Bind(wx.EVT_LEAVE_WINDOW, on_circ_leave)
        circ.Bind(wx.EVT_KEY_DOWN, on_circ_key)
        circ.Bind(wx.EVT_SET_FOCUS, lambda e: (circ.Refresh(), e.Skip()))
        circ.Bind(wx.EVT_KILL_FOCUS, lambda e: (circ.Refresh(), e.Skip()))

        def on_paint(e):
            dc = wx.AutoBufferedPaintDC(preview)
            dc.SetBackground(wx.WHITE_BRUSH)
            dc.Clear()
            n, k, sz, cl, al = values()
            svg = KeySignature.build_svg(n, k, sz, cl, staff_time)
            w, h = _svg_natural_size(svg)
            cw, ch = preview.GetClientSize()
            f = min(1.0, (cw - 16) / float(w), (ch - 12) / float(h))
            w, h = int(w * f), int(h * f)
            img = _svg_to_wximage(svg, w, h)
            if img is not None:
                x = {'left': 8, 'center': (cw - w) // 2, 'right': cw - w - 8}[al]
                dc.DrawBitmap(wx.Bitmap(img), x, (ch - h) // 2, True)

        def update(e=None):
            n, k = values()[:2]
            notation = (self.pref.notations[0] if self.pref.notations
                        else enNotation)
            major, minor = (translateChord(c, enNotation, notation)
                            for c in keys[k][n].split())
            key_label.SetLabel(_(u"Key: %s or %s") % (major, minor))
            kind.Enable(n > 0)
            code.SetLabel(directive())
            names = altered_notes(n, k)
            alt_lbl.SetLabel(_(u"Altered notes: %s")
                             % (u" ".join(names) if names else u"\u2014"))
            alt_lbl.Wrap(d.FromDIP(330))
            cb_key.SetLabel(_(u"Also set {key: %s}")
                            % key_name(n, k, circ_minor[0]))
            preview.Refresh()
            circ.Refresh()

        preview.Bind(wx.EVT_PAINT, on_paint)
        for ctrl in (kind, clef, align):
            ctrl.Bind(wx.EVT_RADIOBOX, update)
        for ctrl in (count, size):
            ctrl.Bind(wx.EVT_SPINCTRL, update)
            ctrl.Bind(wx.EVT_TEXT, update)

        # Tonalita' iniziale: senza {keysig:} nel brano parte dalla {key:} del
        # brano o, in mancanza, da quella rilevata dagli accordi. Con un
        # {keysig:} da modificare resta com'e' (si prende solo maggiore/minore).
        found = None
        song_key = self._SongKeySpan()
        if song_key is not None:
            found = key_lookup(song_key['value'])
        elif sp is None:
            det = self._DetectSongKey()
            if det is not None:
                found = key_lookup(det[0], [det[1]])
        if found is not None:
            n0, k0, minor0 = found
            if sp is None:
                if n0:
                    kind.SetSelection(1 if k0 == 'b' else 0)
                count.SetValue(n0)
                circ_minor[0] = minor0
            elif ((n0, k0 if n0 else '#') ==
                  (init['count'], init['kind'] if init['count'] else '#')):
                circ_minor[0] = minor0
        update()

        # Controlli a sinistra, circolo delle quinte a destra
        body = wx.BoxSizer(wx.HORIZONTAL)
        body.Add(vbox, 0, wx.EXPAND)
        body.Add(circ_box, 0, wx.ALL, 8)
        root = wx.BoxSizer(wx.VERTICAL)
        root.Add(body, 1, wx.EXPAND)
        root.Add(d.CreateButtonSizer(wx.OK | wx.CANCEL), 0,
                 wx.ALL | wx.ALIGN_RIGHT, 8)
        d.SetSizerAndFit(root)
        d.CentreOnParent()

        if d.ShowModal() == wx.ID_OK:
            text = directive()
            key_text = None
            key_exists = False
            if cb_key.GetValue():
                n0, k0 = current_key()
                key_text = key_name(n0, k0, circ_minor[0])
                key_exists = self._SongKeySpan() is not None
                if not key_exists:
                    # nessuna {key:} nel brano: va sulla riga sotto l'armatura
                    text += u"\n{key: %s}" % key_text
            if sp is not None:
                self._ReplaceRange(sp['ds'], sp['de'], text)
            else:
                # La direttiva sta su una riga propria
                self._StepOutOfBraces()
                start, end = self.text.GetSelection()
                line = self.text.LineFromPosition(start)
                if self.text.GetTextRange(
                        self.text.PositionFromLine(line), start).strip():
                    text = u"\n" + text
                line = self.text.LineFromPosition(end)
                if self.text.GetTextRange(
                        end, self.text.GetLineEndPosition(line)).strip():
                    text += u"\n"
                self.InsertWithCaret(text)
            if key_exists:
                # {key:} gia' presente: cambia solo il valore
                ex = self._SongKeySpan()
                if ex is not None:
                    old = ex['value']
                    lead = old[:len(old) - len(old.lstrip())]
                    trail = old[len(old.rstrip()):] if old.strip() else u""
                    self.text.SetTargetStart(
                        ex['vs'] + len(lead.encode('utf-8')))
                    self.text.SetTargetEnd(
                        ex['ve'] - len(trail.encode('utf-8')))
                    self.text.ReplaceTarget(key_text)
            self.previewCanvas.Refresh(self._get_display_text())
        d.Destroy()

    def _KeySigMenuIcon(self):
        """Voce Inserisci -> Armatura di chiave: SVG se disponibile, altrimenti
        resta il PNG indicato nell'XRC."""
        try:
            item = self.menuBar.FindItemById(xrc.XRCID('insertKeySig'))
            bb = wx.BitmapBundle.FromSVGFile(
                glb.AddPath('img/vector/KeySignature.svg'), wx.Size(16, 16))
            if item is not None and bb.IsOk():
                item.SetBitmap(bb)
        except Exception:
            pass

    def OnInsertKey(self, evt):
        """Inserisce la direttiva {key: <tonalità>}."""
        d = wx.Dialog(self.frame, title=_(u"Key"))
        vbox = wx.BoxSizer(wx.VERTICAL)

        vbox.Add(wx.StaticText(d, -1, _(u"Enter the song key (e.g. Am, C, G, F#m):")), 0, wx.ALL, 8)
        txt = wx.TextCtrl(d, -1, u"")
        vbox.Add(txt, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        # --- Rileva automaticamente ---
        cb_detect = wx.CheckBox(d, -1, _(u"Detect automatically from chords"))
        cb_detect.SetToolTip(_(
            u"Analyses the chords in the song (text between [ ]) "
            u"and fills in the most likely key automatically."))
        vbox.Add(cb_detect, 0, wx.LEFT | wx.TOP, 8)
        lbl_detect = wx.StaticText(d, -1, u"")
        lbl_detect.SetForegroundColour(wx.Colour(0, 100, 0))
        vbox.Add(lbl_detect, 0, wx.LEFT | wx.BOTTOM, 8)

        cb_show = wx.CheckBox(d, -1, _("Show in 'Songpress++ Page'"))
        cb_show.SetToolTip(_(
            "Checked: the value is shown in 'Songpress++ Page' and in print. "
            "Unchecked: the directive stays in the song text as metadata only."))
        vbox.Add(cb_show, 0, wx.LEFT | wx.TOP | wx.BOTTOM, 8)

        is_shown = getattr(self.pref, 'keyDisplay', True)
        cb_show.SetValue(is_shown)
        txt.Enable(is_shown)

        # Cursore dentro una direttiva {key:...} esistente: la finestra parte
        # con il valore attuale e, alla conferma, viene cambiato solo quello
        # (la direttiva non viene riscritta una seconda volta).
        self._PrefillFromDirective(txt, 'key')

        def _do_detect():
            """Rileva la tonalità dagli accordi del brano corrente.

            Usa solo il testo dal cursore fino al prossimo {new_song} (o fine
            documento), in modo da non inglobare accordi di brani precedenti o
            successivi quando il file contiene più canzoni concatenate.
            """
            try:
                full = self.text.GetText()
                cur  = self.text.GetCurrentPos()
                # Testo dal cursore in poi
                t_from_cursor = full[cur:]
                # Tronca al prossimo {new_song} se presente
                import re as _re
                m = _re.search(r'\{new_song\}', t_from_cursor, _re.IGNORECASE)
                t = t_from_cursor[:m.start()] if m else t_from_cursor
                notation = autodetectNotation(t, self.pref.notations)
                count, detected_key, dc, easiest_key, de = findEasiestKey(
                    t, self.pref.GetEasyChords(), notation)
                if count > 0 and detected_key:
                    # Converti nella notazione preferita dall'utente
                    key_str = translateChord(detected_key, notation, notation)
                    txt.SetValue(key_str)
                    lbl_detect.SetLabel(
                        _(u"✔ Detected: %s (from %d chords)") % (key_str, count))
                    lbl_detect.SetForegroundColour(wx.Colour(0, 120, 0))
                else:
                    txt.SetValue(u"")
                    lbl_detect.SetLabel(_(u"⚠ No chords found in the document"))
                    lbl_detect.SetForegroundColour(wx.Colour(180, 80, 0))
            except Exception:
                lbl_detect.SetLabel(_(u"⚠ Detection failed"))
                lbl_detect.SetForegroundColour(wx.Colour(180, 0, 0))
            d.Layout()
            d.Fit()

        def on_detect(e):
            if cb_detect.GetValue():
                txt.Enable(False)
                _do_detect()
            else:
                lbl_detect.SetLabel(u"")
                txt.SetValue(u"")
                txt.Enable(cb_show.GetValue())
                d.Layout()
                d.Fit()

        def on_meta(e):
            if not cb_detect.GetValue():
                txt.Enable(cb_show.GetValue())

        cb_detect.Bind(wx.EVT_CHECKBOX, on_detect)
        cb_show.Bind(wx.EVT_CHECKBOX, on_meta)

        btn_sizer = d.CreateButtonSizer(wx.OK | wx.CANCEL)
        vbox.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        d.SetSizer(vbox)
        vbox.Fit(d)

        # Stato di "Rileva automaticamente" ricordato fra una apertura e l'altra
        # della finestra (e fra un avvio e l'altro del programma).
        if self._LoadKeyAutoDetect():
            cb_detect.SetValue(True)
            txt.Enable(False)
            _do_detect()

        res = d.ShowModal()
        # Salvato alla chiusura, sia con OK sia con Annulla
        self._SaveKeyAutoDetect(cb_detect.GetValue())
        if res == wx.ID_OK:
            self.pref.keyDisplay = cb_show.GetValue()
            self.previewCanvas.SetKeyDisplay(self.pref.keyDisplay)
            self._SaveTempoDisplay()
            val = txt.GetValue().strip()
            self._InsertDirectiveValue('key', val)
            self.previewCanvas.Refresh(self._get_display_text())
        d.Destroy()

    def _LoadKeyAutoDetect(self):
        """True se alla chiusura precedente "Rileva automaticamente dagli
        accordi" (finestra Tonalita') era selezionato."""
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            cfg.SetPath('/KeyDialog')
            v = cfg.Read('autoDetect')
            cfg.SetPath(old)
            return v == '1'
        except Exception:
            return False

    def _SaveKeyAutoDetect(self, on):
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            cfg.SetPath('/KeyDialog')
            cfg.Write('autoDetect', '1' if on else '0')
            cfg.SetPath(old)
        except Exception:
            pass

    def _FindDirectiveSpan(self, names):
        """Se il cursore e' dentro una direttiva {nome:...} della riga corrente
        (nome = stringa o tuple di alias), restituisce un dict con 'name',
        'ds'/'de' (inizio/fine dell'intera direttiva, '}' compresa) e
        'vs'/'ve'/'value' (testo dopo i ':'); posizioni nel formato
        dell'editor (byte). Altrimenti None."""
        import re
        if isinstance(names, str):
            names = (names,)
        try:
            pos = self.text.GetCurrentPos()
            line = self.text.GetCurrentLine()
            ls = self.text.PositionFromLine(line)
            txt = self.text.GetLine(line).rstrip('\r\n')
            col = len(self.text.GetTextRange(ls, pos))   # colonna in caratteri
            alt = '|'.join(re.escape(n) for n in sorted(names, key=len, reverse=True))
            rx = r'\{\s*(' + alt + r')\s*:'

            def b(i):
                return ls + len(txt[:i].encode('utf-8'))
            for m in re.finditer(rx, txt, re.IGNORECASE):
                close = txt.find('}', m.end())
                end = close if close != -1 else len(txt)
                if m.start() < col <= end:
                    return {'name': m.group(1).lower(),
                            'ds': b(m.start()),
                            'de': b(end + 1 if close != -1 else end),
                            'vs': b(m.end()), 've': b(end),
                            'value': txt[m.end():end]}
        except Exception:
            pass
        return None

    # Direttive che hanno una finestra propria e che la finestra sa MODIFICARE
    # sul posto (cursore dentro {nome:...} -> precompila e sostituisce il valore).
    # Usato dal comando "Modifica direttiva..." del menu contestuale.
    _EDITABLE_DIRECTIVES = {
        'taste':       'OnInsertKlavierChord',
        'fingering':   'OnInsertFingering',
        'define':      'OnInsertDefine',
        'time':        'OnInsertTime',
        'tempo':       'OnInsertTempo',
        'tempo_m':     'OnInsertTempo',
        'tempo_mp':    'OnInsertTempo',
        'tempo_s':     'OnInsertTempo',
        'tempo_sp':    'OnInsertTempo',
        'tempo_c':     'OnInsertTempo',
        'tempo_cp':    'OnInsertTempo',
        'tempo_label': 'OnInsertTempoLabel',
        'key':         'OnInsertKey',
        'meta':        'OnInsertMeta',
        'keysig':      'OnInsertKeySig',
        'beats_time':  'OnInsertBeatsTime',
        'voicing':     'OnInsertVoicing',
        'image':       'OnInsertImage',
        'linespacing': 'OnInsertLinespacing',
        'chordtopspacing': 'OnInsertChordtopspacing',
        'comment':     'OnComment',
        'comment_box': 'OnComment',
        'c':           'OnComment',
        'cb':          'OnComment',
    }

    def FindEditableDirective(self, pos=None):
        """Se la posizione `pos` (byte; None = cursore) e' dentro una direttiva
        {nome:...} con finestra propria, restituisce (nome, posizione_cursore)
        da usare per aprirla; altrimenti None. Non cambia selezione ne' cursore."""
        import re
        stc = self.text
        try:
            if pos is None or pos < 0:
                pos = stc.GetCurrentPos()
            line = stc.LineFromPosition(pos)
            ls = stc.PositionFromLine(line)
            txt = stc.GetLine(line).rstrip('\r\n')
            col = len(stc.GetTextRange(ls, pos))
            alt = '|'.join(sorted(self._EDITABLE_DIRECTIVES, key=len, reverse=True))
            for m in re.finditer(r'\{\s*(' + alt + r')\s*:', txt, re.IGNORECASE):
                close = txt.find('}', m.end())
                end = close if close != -1 else len(txt)
                if m.start() <= col <= end:
                    after_brace = ls + len(txt[:m.start() + 1].encode('utf-8'))
                    return m.group(1).lower(), max(pos, after_brace)
        except Exception:
            pass
        # Riga di commento '# ...': la finestra Commento si apre con testo e
        # tipo attuali (il cursore deve stare dopo il '#').
        try:
            if pos is None or pos < 0:
                pos = stc.GetCurrentPos()
            line = stc.LineFromPosition(pos)
            ls = stc.PositionFromLine(line)
            txt = stc.GetLine(line).rstrip('\r\n')
            h = len(txt) - len(txt.lstrip())
            if txt[h:h + 1] == '#':
                after_hash = ls + len(txt[:h + 1].encode('utf-8'))
                return 'hash_comment', max(pos, after_hash)
        except Exception:
            pass
        # Indicatore Transposer: {start_of_tab: TP} ... {end_of_tab}; solo dalla
        # riga di apertura.
        try:
            if pos is None or pos < 0:
                pos = stc.GetCurrentPos()
            ln = stc.LineFromPosition(pos)
            if self._FindTransposerBlock(ln) is not None:
                return 'transposer', stc.PositionFromLine(ln)
        except Exception:
            pass
        # Simbolo musicale con dimensione: {textsize:12}𝅗{textsize}
        try:
            sym = self._FindMusicalSymbolAt(pos)
            if sym is not None:
                return 'musical_symbol', max(sym['ds'], min(pos, sym['de']))
        except Exception:
            pass
        # Direttive a piu' righe con opzioni: la finestra si apre solo dalla
        # riga di apertura ({start_of_grid ...}), mai da {end_of_grid} o dalle
        # righe interne.
        try:
            if pos is None or pos < 0:
                pos = stc.GetCurrentPos()
            line = stc.LineFromPosition(pos)
            info = self._FindBlockOpener(line)
            if info is not None:
                return info['kind'], stc.PositionFromLine(line)
        except Exception:
            pass
        return None

    # Blocchi a piu' righe la cui riga di apertura si puo' modificare dal menu
    # contestuale (grid e bridge non sono inclusi): tipo -> alias della direttiva di apertura.
    _BLOCK_OPENERS = {
        'chorus':        ('start_of_chorus', 'start_chorus', 'soc'),
        'chord':         ('start_chord',),
    }
    _BLOCK_OPENER_RE = None

    def _FindBlockOpener(self, line, kinds=None):
        """Se la riga e' l'apertura di un blocco {start_of_grid[:etichetta]
        [opzioni]}, {start_bridge:..}, {start_chorus:..}, {start_chord:..} (o
        un alias), restituisce un dict con 'kind', 'kw' (alias scritto),
        'ds'/'de' (inizio/fine in byte, graffe comprese) e 'rest' (testo dopo
        il nome); altrimenti None. `kinds` limita i tipi cercati."""
        import re
        cls = SongpressFrame
        if cls._BLOCK_OPENER_RE is None:
            alt = '|'.join(sorted((a for v in cls._BLOCK_OPENERS.values() for a in v),
                                  key=len, reverse=True))
            cls._BLOCK_OPENER_RE = re.compile(
                r'^(\s*)(\{\s*)(' + alt + r')\b\s*:?([^}]*)\}', re.IGNORECASE)
        stc = self.text
        txt = stc.GetLine(line).rstrip('\r\n')
        m = cls._BLOCK_OPENER_RE.match(txt)
        if not m:
            return None
        kw = m.group(3)
        kind = next(k for k, v in cls._BLOCK_OPENERS.items() if kw.lower() in v)
        if kinds is not None and kind not in kinds:
            return None
        ls = stc.PositionFromLine(line)
        return {'kind': kind, 'kw': kw,
                'ds': ls + len(txt[:m.end(1)].encode('utf-8')),
                'de': ls + len(txt[:m.end()].encode('utf-8')),
                'rest': m.group(4).strip()}

    _TRANSPOSER_OPEN_RE = None

    def _FindTransposerBlock(self, line):
        """Se `line` e' la riga {start_of_tab: TP} di un indicatore Transposer
        (seguita da riga dei pallini, riga delle note e {end_of_tab}), restituisce
        un dict con 'ds'/'de' (inizio/fine del blocco, in byte), 'pressed' (il
        simbolo del tasto premuto), 'free' (quello dei tasti liberi) e 'note'
        (indice 0-5 del tasto premuto, o None); altrimenti None."""
        import re
        from collections import Counter
        cls = SongpressFrame
        if cls._TRANSPOSER_OPEN_RE is None:
            cls._TRANSPOSER_OPEN_RE = re.compile(
                r'^\s*\{\s*(?:start_of_tab|sot)\s*:\s*TP\s*\}\s*(?:#.*)?$', re.IGNORECASE)
        stc = self.text
        if line < 0 or line + 3 >= stc.GetLineCount():
            return None
        if not cls._TRANSPOSER_OPEN_RE.match(stc.GetLine(line).rstrip('\r\n')):
            return None
        end_txt = stc.GetLine(line + 3).rstrip('\r\n')
        if not re.match(r'^\s*\{\s*(?:end_of_tab|eot)\s*\}\s*(?:#.*)?$', end_txt, re.IGNORECASE):
            return None
        dots = stc.GetLine(line + 1).rstrip('\r\n')
        syms = [dots[3 * i + 1] for i in range(6) if 3 * i + 1 < len(dots)]
        pressed = free = note = None
        if len(syms) >= 2:
            cnt = Counter(syms)
            if len(cnt) == 2:
                (free, _n1), (pressed, _n2) = cnt.most_common()
                if _n2 == 1:
                    note = syms.index(pressed)
        ds = stc.PositionFromLine(line)
        ls_end = stc.PositionFromLine(line + 3)
        de = ls_end + len(end_txt.rstrip().encode('utf-8'))
        return {'ds': ds, 'de': de, 'pressed': pressed, 'free': free, 'note': note}

    _MUSICAL_SYMBOL_RE = None

    def _FindMusicalSymbolAt(self, pos):
        """Se `pos` (byte) e' dentro un simbolo musicale inserito con la
        dimensione, cioe' {textsize:N}SIMBOLO{textsize}, restituisce un dict con
        'ds'/'de' (inizio/fine in byte) e 'size' (N); altrimenti None."""
        import re
        cls = SongpressFrame
        if cls._MUSICAL_SYMBOL_RE is None:
            cls._MUSICAL_SYMBOL_RE = re.compile(
                r'\{\s*textsize\s*:\s*(\d+)\s*\}([^{}\s]+)\{\s*textsize\s*\}',
                re.IGNORECASE)
        stc = self.text
        if pos is None or pos < 0:
            pos = stc.GetCurrentPos()
        line = stc.LineFromPosition(pos)
        ls = stc.PositionFromLine(line)
        txt = stc.GetLine(line).rstrip('\r\n')
        col = len(stc.GetTextRange(ls, pos))
        for m in cls._MUSICAL_SYMBOL_RE.finditer(txt):
            if m.start() <= col <= m.end():
                return {'ds': ls + len(txt[:m.start()].encode('utf-8')),
                        'de': ls + len(txt[:m.end()].encode('utf-8')),
                        'size': int(m.group(1))}
        return None

    def _EditMusicalSymbol(self, info):
        """Riapre la mappa dei simboli musicali con la dimensione attuale e, alla
        conferma, sostituisce l'intero {textsize:N}simbolo{textsize}."""
        dlg = MusicalSymbolDialog(self.frame, scale_enabled=True,
                                  font_size=max(6, min(info['size'], 144)),
                                  insert_verse=False)
        if dlg.ShowModal() == wx.ID_OK:
            sym = dlg.GetSymbol()
            if sym:
                self._ReplaceRange(info['ds'], info['de'], sym)
        dlg.Destroy()

    def _EditBlockLabel(self, info):
        """Modifica l'etichetta della riga di apertura di un blocco ritornello
        o intro. Per il ritornello contenuto e chiusura restano intatti; per
        l'intro cambiano solo se si attiva "Usa gli accordi della prima riga"."""
        if info['kind'] == 'chord':
            self._EditIntroChords(info)
            return
        default = self.pref.decoratorFormat.GetChorusLabel()
        d = wx.TextEntryDialog(self.frame,
                               _("Label (leave empty for the default label):"),
                               _("Chorus"), info['rest'] or default)
        if d.ShowModal() != wx.ID_OK:
            d.Destroy()
            return
        new = d.GetValue().strip()
        d.Destroy()
        if new == default:
            new = u""
        text = (u"{%s:%s}" % (info['kw'], new)) if new else u"{%s}" % info['kw']
        self._ReplaceRange(info['ds'], info['de'], text)

    def _FindIntroEndLine(self, line):
        """Riga {end_chord} che chiude il blocco aperto alla riga `line`;
        None se manca (o se prima si apre un altro blocco intro)."""
        import re
        for i in range(line + 1, self.text.GetLineCount()):
            txt = self.text.GetLine(i)
            if re.match(r'^\s*\{\s*end_chord\s*\}', txt, re.IGNORECASE):
                return i
            if self._FindBlockOpener(i, ('chord',)) is not None:
                return None
        return None

    def _EditIntroChords(self, info):
        """Riapre la finestra degli accordi di introduzione sul blocco
        esistente. Con la checkbox attiva il corpo del blocco viene sostituito
        con gli accordi della prima riga."""
        stc = self.text
        line = stc.LineFromPosition(info['ds'])
        end = self._FindIntroEndLine(line)
        # Gli accordi gia' dentro il blocco in modifica non contano come
        # "prima riga". Senza {end_chord} il corpo non e' delimitabile, quindi
        # la checkbox resta disattivata.
        chords = (self._FirstLineChords(skip=range(line, end + 1))
                  if end is not None else [])
        res = self._AskIntroChords(info['rest'] or _("Intro"), chords)
        if res is None:
            return
        label, chord_line = res
        label = label.strip()
        opener = (u"{%s:%s}" % (info['kw'], label)) if label else u"{%s}" % info['kw']
        stc.BeginUndoAction()
        try:
            # Prima il corpo (piu' in basso), cosi' le posizioni dell'apertura
            # restano valide.
            if chord_line:
                if end > line + 1:
                    self._ReplaceRange(stc.PositionFromLine(line + 1),
                                       stc.GetLineEndPosition(end - 1),
                                       chord_line)
                else:
                    raw = stc.GetLine(line)
                    eol = raw[len(raw.rstrip('\r\n')):] or u"\n"
                    pos = stc.PositionFromLine(end)
                    self._ReplaceRange(pos, pos, chord_line + eol)
            self._ReplaceRange(info['ds'], info['de'], opener)
        finally:
            stc.EndUndoAction()

    def EditDirectiveAt(self, name, caret):
        """Porta il cursore dentro la direttiva e apre la finestra che la crea."""
        if name == 'transposer':
            info = self._FindTransposerBlock(self.text.LineFromPosition(caret))
            if info is not None:
                self._transposerEditInfo = info
                try:
                    self.OnInsertTransposerImage(None)
                finally:
                    self._transposerEditInfo = None
            return
        if name == 'hash_comment':
            self.text.SetSelection(caret, caret)
            self.OnComment(None)
            return
        if name == 'musical_symbol':
            info = self._FindMusicalSymbolAt(caret)
            if info is not None:
                self._EditMusicalSymbol(info)
            return
        if name in self._BLOCK_OPENERS:
            info = self._FindBlockOpener(self.text.LineFromPosition(caret))
            if info is not None:
                self._EditBlockLabel(info)
            return
        handler = getattr(self, self._EDITABLE_DIRECTIVES.get(name, ''), None)
        if handler is None:
            return
        self.text.SetSelection(caret, caret)
        handler(None)

    def _FindDirectiveAtCaret(self, name):
        """Come _FindDirectiveSpan ma restituisce (inizio, fine, valore) del
        testo dopo i ':' oppure None."""
        sp = self._FindDirectiveSpan(name)
        return None if sp is None else (sp['vs'], sp['ve'], sp['value'])

    def _FindHashCommentAtCaret(self):
        """Se il cursore e' su una riga di commento '# ...', restituisce un dict
        come _FindDirectiveSpan (value = testo dopo '# '); altrimenti None."""
        try:
            pos = self.text.GetCurrentPos()
            line = self.text.GetCurrentLine()
            ls = self.text.PositionFromLine(line)
            txt = self.text.GetLine(line).rstrip('\r\n')
            col = len(self.text.GetTextRange(ls, pos))
            h = len(txt) - len(txt.lstrip())
            if txt[h:h + 1] != '#' or col <= h:
                return None
            v = h + 1
            while v < len(txt) and txt[v] == ' ':
                v += 1

            def b(i):
                return ls + len(txt[:i].encode('utf-8'))
            return {'name': '#', 'ds': b(h), 'de': b(len(txt)),
                    'vs': b(v), 've': b(len(txt)), 'value': txt[v:]}
        except Exception:
            return None

    def _ReplaceRange(self, start, end, text, caret=None):
        """Sostituisce [start, end) con text; il cursore va dopo il testo
        (o in start + caret byte se indicato)."""
        self.text.SetSelection(start, end)
        self.text.ReplaceSelection(text)
        p = start + (len(text.encode('utf-8')) if caret is None else caret)
        self.text.SetSelection(p, p)

    def _InsertOrSelectDirective(self, names, st):
        """Per le direttive senza finestra (titolo, sottotitolo): se il cursore
        e' gia' dentro {nome:...} non ne apre una seconda, ma seleziona il valore
        esistente perche' lo si possa riscrivere; altrimenti inserisce st."""
        try:
            plain = (self.text.GetSelections() <= 1
                     and self.text.GetSelection()[0] == self.text.GetSelection()[1])
        except Exception:
            plain = False
        sp = self._FindDirectiveSpan(names) if plain else None
        if sp is None:
            self.InsertWithCaret(st)
            return
        old = sp['value']
        lead = old[:len(old) - len(old.lstrip())]
        trail = old[len(old.rstrip()):] if old.strip() else u""
        a = sp['vs'] + len(lead.encode('utf-8'))
        e = sp['ve'] - len(trail.encode('utf-8'))
        self.text.SetSelection(a, max(a, e))

    def _InsertBuiltDirective(self, name, directive, empty_directive=None):
        """Inserisce una direttiva gia' costruita da una finestra (es.
        u"{fingering: C 1 3 5}"). Se il cursore e' dentro una {name:...}
        esistente sostituisce solo il valore dopo i ':', altrimenti inserisce
        la direttiva intera. Con valore vuoto inserisce empty_directive (se
        indicata e se non si e' dentro una direttiva esistente)."""
        import re
        m = re.match(r'^\{\s*[^:}]*:(.*)\}$', directive, re.S)
        inner = m.group(1) if m else u""
        val = inner.strip()
        sp = self._FindDirectiveSpan(name)
        if sp is None:
            if val:
                self.InsertWithCaret(directive)
            elif empty_directive:
                self.InsertWithCaret(empty_directive)
            return
        if not val:
            return
        old = sp['value']
        if old.strip():
            lead = old[:len(old) - len(old.lstrip())]
            trail = old[len(old.rstrip()):]
        else:
            lead = u" " if inner.startswith(u" ") else u""
            trail = u""
        self._ReplaceRange(sp['vs'], sp['ve'], lead + val + trail)

    def _InsertDirectiveLineOnce(self, names, st, already_msg):
        """Per le direttive senza valore (interruzione di pagina/colonna): se la
        riga del cursore e' gia' quella direttiva (cursore sopra o dentro le
        graffe) non ne inserisce una seconda e lo dice nella barra di stato.
        Se il cursore e' dentro le graffe di un'ALTRA direttiva (es.
        {linespacing: 13|}) inserisce dopo la sua '}' invece di annidare."""
        import re
        try:
            plain = (self.text.GetSelections() <= 1
                     and self.text.GetSelection()[0] == self.text.GetSelection()[1])
            if plain:
                pos = self.text.GetCurrentPos()
                line = self.text.GetCurrentLine()
                ls = self.text.PositionFromLine(line)
                txt = self.text.GetLine(line).rstrip('\r\n')
                col = len(self.text.GetTextRange(ls, pos))   # colonna in caratteri
                alt = '|'.join(re.escape(n) for n in names)
                if re.match(r'^\s*\{\s*(?:' + alt + r')\s*\}\s*$', txt, re.IGNORECASE):
                    self._setStatus(already_msg, 5000)
                    return
                for m in re.finditer(r'\{[^{}]*\}', txt):
                    if m.start() < col < m.end():
                        if re.match(r'^\{\s*(?:' + alt + r')\s*\}$', m.group(0), re.IGNORECASE):
                            self._setStatus(already_msg, 5000)
                            return
                        # Dentro un'altra direttiva: esce dalle graffe.
                        p = ls + len(txt[:m.end()].encode('utf-8'))
                        self.text.SetSelection(p, p)
                        break
        except Exception:
            pass
        self.InsertWithCaret(st)

    def _FindChordAtCaret(self):
        """Se il cursore e' dentro un accordo [..] della riga corrente (senza
        selezione), restituisce (inizio, fine, testo) del contenuto fra le
        parentesi quadre, in byte; altrimenti None."""
        import re
        try:
            if self.text.GetSelections() > 1:
                return None
            a, b = self.text.GetSelection()
            if a != b:
                return None
            line = self.text.GetCurrentLine()
            ls = self.text.PositionFromLine(line)
            txt = self.text.GetLine(line).rstrip('\r\n')
            col = len(self.text.GetTextRange(ls, b))
            for m in re.finditer(r'(?<!\[)\[(?!\[)([^\[\]]*)\]', txt):
                if m.start() < col <= m.end() - 1:
                    vs = ls + len(txt[:m.start() + 1].encode('utf-8'))
                    ve = ls + len(txt[:m.end() - 1].encode('utf-8'))
                    return vs, ve, m.group(1)
        except Exception:
            pass
        return None

    def _PrefillFromDirective(self, ctrl, name):
        """Se il cursore e' dentro {name:valore}, precompila il campo della
        finestra con il valore attuale."""
        ex = self._FindDirectiveAtCaret(name)
        if ex is not None and ex[2].strip():
            ctrl.SetValue(ex[2].strip())

    @staticmethod
    def _MakePreviewField(parent, value):
        """Campo "Anteprima direttiva" (scroll orizzontale solo se serve)."""
        return DirectivePreviewField(parent, value)

    def _ReadKeyboardDirectiveAtCaret(self, name):
        """Se il cursore e' dentro una direttiva {taste:...} o {fingering:...},
        ne legge il contenuto per precompilare i controlli della finestra.

        Restituisce un dict con:
          'chord'    : nome accordo (prima parola, con eventuale ^ / v)
          'fingers'  : {semitono: numero_dito}
          'hand'     : 'R', 'L' o None
          'start'    : semitono della nota di partenza (None = DO / non indicata)
          'oct_both' : True/False (None = non indicato -> entrambe le ottave)
          'midc'     : True/False (None = non indicato -> nascosto)
        oppure None se il cursore e' fuori da una direttiva o questa e' vuota.
        """
        ex = self._FindDirectiveAtCaret(name)
        if ex is None:
            return None
        value = ex[2].strip()
        if not value:
            return None
        chord, fingers, hand = KlavierRenderer.parse_fingering(value)
        if not chord:
            return None
        return {
            'chord': chord,
            'fingers': fingers,
            'hand': hand,
            'start': KlavierRenderer.parse_start_note(value),
            'oct_both': KlavierRenderer.parse_octave_both(value),
            'midc': KlavierRenderer.parse_middle_c(value),
            # come mostrarlo: 'dot' | 'label' | 'both' ('' / None = non indicato)
            'midc_mode': KlavierRenderer.parse_middle_c_mode(value),
        }

    def _InsertDirectiveValue(self, name, val):
        """Inserisce {name:val}. Se il cursore e' gia' dentro una direttiva
        {name:...} non la riscrive: cambia solo il valore dopo i ':' (con valore
        vuoto lascia il testo com'e')."""
        ex = self._FindDirectiveAtCaret(name)
        if ex is None:
            self.InsertWithCaret(u"{%s:%s}" % (name, val) if val else u"{%s:|}" % name)
            return
        if not val:
            return
        vs, ve, old = ex
        lead = old[:len(old) - len(old.lstrip())]
        trail = old[len(old.rstrip()):] if old.strip() else u""
        self.text.SetSelection(vs, ve)
        self.text.ReplaceSelection(lead + val + trail)
        p = vs + len((lead + val).encode('utf-8'))
        self.text.SetSelection(p, p)

    def _StepOutOfBraces(self):
        """Se il cursore (senza selezione) e' dentro le graffe {...} di una
        direttiva, lo sposta subito dopo la '}' cosi' un nuovo inserimento non
        finisce annidato. Fuori dalle graffe non fa nulla."""
        import re
        try:
            if (self.text.GetSelections() > 1
                    or self.text.GetSelection()[0] != self.text.GetSelection()[1]):
                return
            pos = self.text.GetCurrentPos()
            line = self.text.GetCurrentLine()
            ls = self.text.PositionFromLine(line)
            txt = self.text.GetLine(line).rstrip('\r\n')
            col = len(self.text.GetTextRange(ls, pos))
            for m in re.finditer(r'\{[^{}]*\}', txt):
                if m.start() < col < m.end():
                    p = ls + len(txt[:m.end()].encode('utf-8'))
                    self.text.SetSelection(p, p)
                    return
        except Exception:
            pass

    def _InsertSimpleDirective(self, directive, label, example):
        """Helper generico: chiede un testo e inserisce {directive:testo}.
        Cursore dentro un {directive:...} esistente: la finestra parte dal
        valore attuale e alla conferma cambia solo quello. Dentro un'altra
        direttiva: inserisce dopo la sua '}' (niente graffe annidate)."""
        ex = self._FindDirectiveAtCaret(directive)
        initial = ex[2].strip() if ex is not None else example
        d = wx.TextEntryDialog(self.frame, label, directive, initial)
        if d.ShowModal() == wx.ID_OK:
            val = d.GetValue().strip()
            if ex is not None:
                self._InsertDirectiveValue(directive, val)
            else:
                self._StepOutOfBraces()
                if val:
                    self.InsertWithCaret(u"{%s:%s}" % (directive, val))
                else:
                    self.InsertWithCaret(u"{%s:|}" % directive)
        d.Destroy()

    def OnInsertCapo(self, evt):
        """Inserisce la direttiva {capo: <n>}."""
        self._InsertSimpleDirective('capo', _(u"Enter the capo fret number (e.g. 2, 3):"), u"2")

    def OnInsertArtist(self, evt):
        """Inserisce {artist:|} (come titolo e sottotitolo, senza finestra);
        se il cursore e' gia' dentro {artist:...} ne seleziona il valore."""
        self._InsertOrSelectDirective(('artist',), "{artist:|}")

    def OnInsertComposer(self, evt):
        """Inserisce la direttiva {composer: <nome>}."""
        self._InsertOrSelectDirective(('composer',), "{composer:|}")

    def OnInsertAlbum(self, evt):
        """Inserisce la direttiva {album: <titolo>}."""
        self._InsertOrSelectDirective(('album',), "{album:|}")

    def OnInsertYear(self, evt):
        """Inserisce la direttiva {year: <anno>}."""
        self._InsertSimpleDirective('year', _(u"Enter the year (e.g. 1975):"), u"")

    def OnInsertBeatsTime(self, evt):
        """Inserisce la direttiva {beats_time: }.

        Supporta cursore singolo, multicursore (Alt+Clic, Ctrl+D) e
        selezione di testo su una o più righe.

        Modalità selezione (start != end su almeno una selezione):
          - Raccoglie tutti gli accordi unici dalle righe coperte dalla selezione
            (ordine di prima apparizione nel testo).
          - Al click OK inserisce {beats_time} prima di OGNI riga con accordi
            nell'intervallo selezionato (come _do_insert_song ma limitato alla
            selezione), usando i valori degli SpinCtrl.

        Modalità cursore (selezioni puntiformi):
          - Comportamento originale: cerca la riga accordi vicina a ogni cursore.
        """
        import re

        # Se c'è un conto alla rovescia di riapertura in corso (pulsante "OK +"),
        # annullalo: stiamo già riaprendo il dialogo adesso.
        self._CancelBeatsReopenCountdown()

        stc         = self.text
        total_lines = stc.GetLineCount()
        n_sel       = stc.GetSelections()   # numero di cursori/selezioni attivi

        class _Root(str):
            """Nome accordo (str, SENZA freccia) che ricorda la direzione scritta
            nel testo ('', 'up', 'down'). Si confronta e si usa come chiave
            esattamente come una str normale; la freccia viaggia 'di nascosto'
            fino alla costruzione della direttiva (vedi _fmt_root)."""
            arrow = ''

        def _mk_root(raw):
            name, arrow = split_arrow(raw.strip())
            r = _Root(name)
            r.arrow = arrow
            return r

        def _extract_roots(line_text):
            raw = re.findall(r'(?<!\[)\[(?!\[)([^\]]+)\]', line_text)
            return [_mk_root(c) for c in raw if c.strip()]

        def _sig(roots):
            """Firma di una riga di accordi: nomi + frecce. Due righe con gli
            stessi nomi ma frecce diverse non condividono la stessa griglia."""
            return [(u"%s" % r, getattr(r, 'arrow', '')) for r in roots]

        # ── Rilevamento accordi dentro i blocchi ──────────────────────────
        # Nei blocchi {start_of_grid} gli accordi si scrivono normalmente SENZA
        # parentesi quadre (| Am | F | G |): la sola regex [ ... ] non li vede.
        # {start_chord} e {start_bridge} sono blocchi verse normali e usano [ ].
        GRID_OPEN_RE      = re.compile(r'^\s*\{\s*(?:start_of_grid|sog|grid)\b', re.IGNORECASE)
        GRID_CLOSE_RE     = re.compile(r'\{\s*(?:end_of_grid|eog)\s*\}', re.IGNORECASE)
        DIRECTIVE_ONLY_RE = re.compile(r'^\s*\{[^}]*\}\s*(?:#.*)?$')

        def _line_in_grid(idx):
            """True se la riga idx si trova dentro un blocco {start_of_grid}."""
            for i in range(idx - 1, -1, -1):
                lt = stc.GetLine(i)
                if GRID_CLOSE_RE.search(lt):
                    return False
                if GRID_OPEN_RE.match(lt):
                    return True
            return False

        def _extract_grid_roots(line_text):
            """Accordi di una riga di griglia: | Am | F | G |  oppure  Am F G.

            Una cella può contenere più accordi (| DO SOL | RE- LA- |): vengono
            restituiti come accordi distinti, uno per token.
            """
            s = re.sub(r'(?<!\[)\[(?!\[)([^\]]+)\]', r'\1', line_text).strip()
            if not s or DIRECTIVE_ONLY_RE.match(s):
                return []
            if '|' in s:
                parts = s.split('|')
                inner = parts[1:-1] if len(parts) >= 2 else parts
                roots = []
                for p in inner:
                    roots.extend(p.split())
                return roots
            return [w for w in s.split() if w]

        def _roots_at(idx):
            """Accordi della riga idx, con supporto alle griglie senza [ ]."""
            if not (0 <= idx < total_lines):
                return []
            line_text = stc.GetLine(idx)
            roots = _extract_roots(line_text)
            if roots:
                return roots
            if _line_in_grid(idx):
                return _extract_grid_roots(line_text)
            return []

        # ── Rileva se almeno una selezione è estesa (non puntiforme) ──────
        _sel_ranges = [(stc.GetSelectionNStart(i), stc.GetSelectionNEnd(i))
                       for i in range(n_sel)]
        _has_range_sel = any(s != e for s, e in _sel_ranges)

        # ════════════════════════════════════════════════════════════════
        # MODALITÀ SELEZIONE: raccoglie tutti gli accordi nelle righe
        # coperte dalle selezioni estese
        # ════════════════════════════════════════════════════════════════
        if _has_range_sel:
            # Raccoglie gli indici di riga coperti da ogni selezione estesa
            _selected_line_indices = []
            for s, e in _sel_ranges:
                if s == e:
                    continue
                l_start = stc.LineFromPosition(s)
                l_end   = stc.LineFromPosition(e)
                # Se la fine della selezione è esattamente all'inizio di una riga,
                # non include quella riga (il cursore è fermo all'inizio)
                if stc.PositionFromLine(l_end) == e and l_end > l_start:
                    l_end -= 1
                for ln in range(l_start, l_end + 1):
                    if ln not in _selected_line_indices:
                        _selected_line_indices.append(ln)
            _selected_line_indices.sort()

            # Raccoglie gli accordi di OGNI riga selezionata come gruppo a sé
            # (duplicati inclusi, in ordine left→right). Ogni riga diventa una
            # scheda del Notebook, come nel multicursore: separazione visiva
            # netta tra le righe. La direttiva {beats_time} è POSIZIONALE, quindi
            # NON si deduplica per nome.
            _sel_line_roots  = {}   # line_idx -> lista roots della riga (con duplicati)
            _sel_chord_lines = []   # indici riga (top→bottom), uno per gruppo/scheda
            _per_line_roots  = []   # roots di ciascuna riga, stesso ordine di _sel_chord_lines
            for ln in _selected_line_indices:
                roots = _roots_at(ln)
                if roots:
                    _sel_line_roots[ln] = roots
                    _sel_chord_lines.append(ln)
                    _per_line_roots.append(roots)

            per_cursor_roots       = _per_line_roots if _per_line_roots else [[]]
            all_roots              = per_cursor_roots[0]
            _all_same              = all(_sig(r) == _sig(per_cursor_roots[0]) for r in per_cursor_roots)
            cursor_positions       = []                    # non usato in modalità selezione
            per_cursor_chord_lines = list(_sel_chord_lines) # per l'evidenziazione nell'editor

        # ════════════════════════════════════════════════════════════════
        # MODALITÀ CURSORE: comportamento originale
        # ════════════════════════════════════════════════════════════════
        else:
            _sel_line_roots  = None   # non in modalità selezione
            _sel_chord_lines = None   # non in modalità selezione

            # Helper: data una riga del cursore, trova il TESTO della riga con accordi
            # Priorità: riga corrente → successiva → precedente
            # Helper: ritorna l'INDICE della riga accordi vicina a cur_line, o -1
            def _find_chord_line_idx(cur_line):
                for candidate in [cur_line, cur_line + 1, cur_line - 1]:
                    if 0 <= candidate < total_lines and _roots_at(candidate):
                        return candidate
                return -1

            # Helper: accordi della riga vicina a cur_line (lista vuota se nessuna)
            def _find_chord_line(cur_line):
                return _roots_at(_find_chord_line_idx(cur_line))

            # 1. Raccogli le posizioni di tutti i cursori (ordine inverso)
            if n_sel > 1:
                cursor_positions = sorted(
                    {stc.GetSelectionNStart(i) for i in range(n_sel)},
                    reverse=True
                )
                # Dedup: più cursori sulla STESSA riga di accordi devono
                # produrre un solo {beats_time} (altrimenti il secondo
                # inserimento sovrascriveva il primo).
                _uniq, _seen_lines = [], set()
                for _pos in cursor_positions:            # bottom→top
                    _ci  = _find_chord_line_idx(stc.LineFromPosition(_pos))
                    _key = _ci if _ci >= 0 else ('pos', _pos)
                    if _key in _seen_lines:
                        continue
                    _seen_lines.add(_key)
                    _uniq.append(_pos)
                cursor_positions = _uniq
                n_sel = len(cursor_positions)   # badge/tab coerenti col dedup
            else:
                cursor_positions = [stc.GetCurrentPos()]

            # 2. Determina all_roots dalla riga del cursore principale
            main_line  = stc.LineFromPosition(cursor_positions[-1])  # cursore più in alto
            all_roots  = _find_chord_line(main_line)

            # 2b. Raccoglie roots e indici riga per ogni cursore (top→bottom)
            if n_sel > 1:
                per_cursor_roots = []
                per_cursor_chord_lines = []
                for pos in reversed(cursor_positions):   # ordine top→bottom
                    cl = stc.LineFromPosition(pos)
                    per_cursor_roots.append(_find_chord_line(cl))
                    per_cursor_chord_lines.append(_find_chord_line_idx(cl))
                _all_same = all(_sig(r) == _sig(per_cursor_roots[0]) for r in per_cursor_roots)
            else:
                per_cursor_roots = [all_roots]
                per_cursor_chord_lines = [_find_chord_line_idx(main_line)]
                _all_same = True

        # ── 3a. Nessun accordo: avvisa e non inserisce nulla ────────────
        if not all_roots:
            wx.MessageBox(
                _(u"No chord line found near the cursor.\n"
                  u"Place the cursor on or next to a line containing chords."),
                _(u"Beats_time — beats per chord"),
                wx.OK | wx.ICON_INFORMATION,
                self.frame
            )
            return

        # ── 3b. Accordi trovati: dialogo per i battiti ───────────────────
        dlg = wx.Dialog(
            self.frame,
            title=_(u"Beats_time — beats per chord"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )

        outer = wx.BoxSizer(wx.VERTICAL)

        # Intestazione
        intro_text = _(u"Assign the number of beats to each chord.\n"
                       u"Put 0 to omit a chord from the directive.")
        lbl_intro = wx.StaticText(dlg, label=intro_text)
        outer.Add(lbl_intro, 0, wx.ALL, 10)

        # Hint: icona informazione + suggerimento posizionamento cursore
        hint_row = wx.BoxSizer(wx.HORIZONTAL)
        # Stessa icona 'i' (SVG/PNG) usata dagli altri dialoghi (es. Simboli musicali)
        lbl_hint_icon = wx.StaticBitmap(dlg, -1, self._InfoIconBitmap(dlg))
        lbl_hint_text = wx.StaticText(
            dlg,
            label=_(u"Place the cursor on the line with chords to insert the directive.")
        )
        _hint_font = lbl_hint_text.GetFont()
        _hint_font.SetPointSize(max(_hint_font.GetPointSize() - 1, 7))
        _hint_font.SetStyle(wx.FONTSTYLE_ITALIC)
        lbl_hint_text.SetFont(_hint_font)
        lbl_hint_text.SetForegroundColour(wx.Colour(90, 90, 90))
        hint_row.Add(lbl_hint_icon,  0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 10)
        hint_row.Add(lbl_hint_text,  0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 5)
        outer.Add(hint_row, 0, wx.BOTTOM, 8)

        # Badge modalità: selezione estesa o multicursore
        if _has_range_sel:
            _n_chord_lines = len(_sel_line_roots) if _sel_line_roots else 0
            badge_panel = wx.Panel(dlg, style=wx.BORDER_NONE)
            badge_panel.SetBackgroundColour(wx.Colour(0, 100, 180))
            badge_sizer = wx.BoxSizer(wx.HORIZONTAL)
            badge_lbl = wx.StaticText(
                badge_panel,
                label=u"  \u25cf  " + _(u"Selection mode: %d chord lines selected") % _n_chord_lines + u"  "
            )
            badge_lbl.SetForegroundColour(wx.Colour(255, 255, 255))
            f = badge_lbl.GetFont()
            f.SetWeight(wx.FONTWEIGHT_BOLD)
            badge_lbl.SetFont(f)
            badge_sizer.Add(badge_lbl, 0, wx.TOP | wx.BOTTOM, 4)
            badge_panel.SetSizer(badge_sizer)
            badge_panel.Fit()
            outer.Add(badge_panel, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        elif n_sel > 1:
            badge_panel = wx.Panel(dlg, style=wx.BORDER_NONE)
            badge_panel.SetBackgroundColour(wx.Colour(0, 130, 60))
            badge_sizer = wx.BoxSizer(wx.HORIZONTAL)
            badge_lbl = wx.StaticText(
                badge_panel,
                label=u"  \u25cf  " + _(u"Multi-cursor active: %d positions") % n_sel + u"  "
            )
            badge_lbl.SetForegroundColour(wx.Colour(255, 255, 255))
            f = badge_lbl.GetFont()
            f.SetWeight(wx.FONTWEIGHT_BOLD)
            badge_lbl.SetFont(f)
            badge_sizer.Add(badge_lbl, 0, wx.TOP | wx.BOTTOM, 4)
            badge_panel.SetSizer(badge_sizer)
            badge_panel.Fit()
            outer.Add(badge_panel, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # ── {beats_time} gia' presente sopra la riga accordi: valori attuali ──
        _BT_LINE_RE = re.compile(r'^\s*\{\s*beats_time\s*:([^}]*)\}', re.IGNORECASE)

        def _existing_beats(chord_idx):
            """Voci [(nome, battiti, freccia)] della {beats_time} sulla riga
            precedente alla riga accordi `chord_idx`, oppure None."""
            if chord_idx is None or chord_idx < 1:
                return None
            m = _BT_LINE_RE.match(stc.GetLine(chord_idx - 1))
            if not m:
                return None
            out = []
            for tok in m.group(1).split():
                name, _sep, num = tok.rpartition('=')
                if not _sep or not num.strip().isdigit():
                    continue
                n, a = split_arrow(name.strip())
                out.append((n.upper(), int(num), a))
            return out

        def _prefill_values(roots, chord_idx):
            """Battiti iniziali per ogni accordo, letti dalla direttiva esistente
            (la direttiva e' posizionale: le voci seguono l'ordine degli accordi;
            un accordo assente dalla direttiva vale 0)."""
            ex = _existing_beats(chord_idx)
            if ex is None:
                return None
            vals, k = [], 0
            for r in roots:
                if k < len(ex) and ex[k][0] == (u"%s" % r).upper():
                    vals.append(ex[k][1])
                    k += 1
                else:
                    vals.append(0)
            return vals

        # ── Helper: costruisce una griglia SpinCtrl per una lista di roots ──
        def _make_grid(parent, roots, chord_idx=None):
            """Ritorna (sizer_or_scroll, spin_list) per i roots dati."""
            _spin_list = []
            _init_vals = _prefill_values(roots, chord_idx)
            use_scroll = len(roots) > 8
            if use_scroll:
                sw = wx.ScrolledWindow(parent, style=wx.VSCROLL)
                sw.SetScrollRate(0, 12)
                gp = sw
            else:
                sw = None
                gp = parent
            g = wx.FlexGridSizer(cols=2, hgap=8, vgap=6)
            # Colonna degli spin NON espandibile: le caselle restano compatte
            # (larghezza fissa) invece di allargarsi per tutta la larghezza del
            # dialogo, come nelle tab del multicursore.
            for _i, root in enumerate(roots):
                g.Add(wx.StaticText(gp, label=root), 0, wx.ALIGN_CENTER_VERTICAL)
                sp = wx.SpinCtrl(gp, min=0, max=32, size=_spin_size(70))
                sp.SetValue(max(0, min(32, _init_vals[_i])) if _init_vals else 1)
                sp.SetToolTip(_(u"0 = omit this chord"))
                g.Add(sp, 0, wx.ALIGN_CENTER_VERTICAL)
                _spin_list.append((root, sp))
            if use_scroll:
                sw.SetSizer(g)
                g.Fit(sw)
                sw.SetMinSize((-1, min(g.GetMinSize().height, 8 * 30)))
                return sw, _spin_list
            return g, _spin_list

        # ── Griglia: singola se sequenze identiche, Notebook se eterogenee ──
        # spin_lists è una lista di liste: una per ogni "tab" (o una sola se uniforme)
        # spin_list (compatibilità con il resto del codice) = prima tab
        # In modalità selezione ogni riga di accordi è un gruppo → una scheda.
        MAX_CURSOR_TABS = 8 if _has_range_sel else 5

        # Usa il Notebook quando ci sono più gruppi eterogenei (più cursori nel
        # multicursore, o più righe di accordi nella selezione).
        _use_notebook = (len(per_cursor_roots) > 1) and (not _all_same)
        # Etichetta delle schede a seconda della modalità
        _tab_word = _(u"Row") if _has_range_sel else _(u"Cursor")

        if not _use_notebook:
            # Caso semplice: un'unica griglia
            grid_widget, spin_list = _make_grid(
                dlg, all_roots,
                per_cursor_chord_lines[0] if per_cursor_chord_lines else None)
            if isinstance(grid_widget, wx.ScrolledWindow):
                outer.Add(grid_widget, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
            else:
                outer.Add(grid_widget, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
            spin_lists = [spin_list]
            _notebook_grids = None
            cb_highlight = None   # non in modalità notebook
        else:
            # Multicursore eterogeneo: Notebook con una tab per cursore (max 5)
            tabs_roots = per_cursor_roots[:MAX_CURSOR_TABS]
            nb = wx.Notebook(dlg)
            spin_lists = []
            for idx, roots in enumerate(tabs_roots):
                page = wx.Panel(nb)
                page_sizer = wx.BoxSizer(wx.VERTICAL)
                if roots:
                    gw, sl = _make_grid(
                        page, roots,
                        per_cursor_chord_lines[idx] if idx < len(per_cursor_chord_lines) else None)
                    if isinstance(gw, wx.ScrolledWindow):
                        page_sizer.Add(gw, 1, wx.EXPAND | wx.ALL, 6)
                    else:
                        page_sizer.Add(gw, 0, wx.ALL, 6)
                else:
                    page_sizer.Add(
                        wx.StaticText(page, label=_(u"(no chords found)")),
                        0, wx.ALL, 10
                    )
                    sl = []
                page.SetSizer(page_sizer)
                nb.AddPage(page, u"%s %d" % (_tab_word, idx + 1))
                spin_lists.append(sl)
            if len(per_cursor_roots) > MAX_CURSOR_TABS:
                if _has_range_sel:
                    _trunc_txt = _(u"Showing first %d rows of %d") % (
                        MAX_CURSOR_TABS, len(per_cursor_roots))
                else:
                    _trunc_txt = _(u"Showing first %d cursors of %d") % (
                        MAX_CURSOR_TABS, n_sel)
                lbl_trunc = wx.StaticText(dlg, label=u"⚠ " + _trunc_txt)
                lbl_trunc.SetForegroundColour(wx.Colour(160, 100, 0))
                outer.Add(lbl_trunc, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 4)
            outer.Add(nb, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
            _notebook_grids = nb
            spin_list = spin_lists[0]  # compatibilità

            # ── Checkbox + ColourPicker "Evidenzia riga nell'editor" ────
            # Usa i marker STC per evidenziare nel testo le righe degli accordi
            # a cui si riferisce ciascun cursore, sincronizzato con la tab attiva.
            # Il colore attivo è scelto dall'utente; le righe secondarie usano
            # la stessa tinta schiarita automaticamente verso il bianco (blend 30%).
            _hl_key     = 'beatsTimeHighlightRow'
            _hl_col_key = 'beatsTimeHighlightColour'
            _hl_init    = self.config.ReadBool(_hl_key, True)
            _hl_col_str = self.config.Read(_hl_col_key, u'#00C850')
            _MARKER_NUM = 8   # marker STC: riga cursore attivo
            _MARKER_ALL = 9   # marker STC: righe altri cursori

            def _parse_colour(hex_str):
                """Converte '#RRGGBB' in wx.Colour; fallback verde se invalido."""
                try:
                    c = wx.Colour(hex_str)
                    return c if c.IsOk() else wx.Colour(0, 200, 80)
                except Exception:
                    return wx.Colour(0, 200, 80)

            def _dim_colour(c, factor=0.30):
                """Schiarisce wx.Colour verso il bianco con il fattore dato (0–1)."""
                r = int(c.Red()   + (255 - c.Red())   * (1 - factor))
                g = int(c.Green() + (255 - c.Green()) * (1 - factor))
                b = int(c.Blue()  + (255 - c.Blue())  * (1 - factor))
                return wx.Colour(r, g, b)

            def _redefine_markers(active_colour):
                """(Re)definisce entrambi i marker STC con il colore corrente."""
                dim = _dim_colour(active_colour)
                stc.MarkerDefine(_MARKER_NUM, wx.stc.STC_MARK_BACKGROUND,
                                 background=active_colour)
                stc.MarkerDefine(_MARKER_ALL, wx.stc.STC_MARK_BACKGROUND,
                                 background=dim)

            _current_colour = _parse_colour(_hl_col_str)
            _redefine_markers(_current_colour)

            # Riga: [✓ Highlight chord rows in editor]  [■ colore]
            hl_row = wx.BoxSizer(wx.HORIZONTAL)
            cb_highlight = wx.CheckBox(
                dlg, label=_(u"Highlight chord rows in editor"))
            cb_highlight.SetValue(_hl_init)
            cb_highlight.SetToolTip(
                _(u"Highlight in the editor the chord line each cursor refers to.\n"
                  u"Active cursor: chosen colour  |  Other cursors: lighter tint"))
            colour_picker = wx.ColourPickerCtrl(dlg, colour=_current_colour)
            colour_picker.SetToolTip(_(u"Choose the highlight colour for the active cursor"))
            colour_picker.Enable(_hl_init)
            hl_row.Add(cb_highlight,   0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
            hl_row.Add(colour_picker,  0, wx.ALIGN_CENTER_VERTICAL)
            outer.Add(hl_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

            def _apply_editor_highlight():
                """Aggiorna i marker STC sull'editor in base allo stato checkbox."""
                stc.MarkerDeleteAll(_MARKER_NUM)
                stc.MarkerDeleteAll(_MARKER_ALL)
                if not cb_highlight.GetValue():
                    return
                active_tab = nb.GetSelection()
                for idx, line_idx in enumerate(per_cursor_chord_lines):
                    if line_idx < 0:
                        continue
                    marker = _MARKER_NUM if idx == active_tab else _MARKER_ALL
                    stc.MarkerAdd(line_idx, marker)

            def _on_nb_page_changed(_evt):
                _apply_editor_highlight()
                _evt.Skip()

            def _on_highlight_toggle(_evt):
                self.config.WriteBool(_hl_key, cb_highlight.GetValue())
                colour_picker.Enable(cb_highlight.GetValue())
                _apply_editor_highlight()

            def _on_colour_changed(_evt):
                nonlocal _current_colour
                _current_colour = colour_picker.GetColour()
                self.config.Write(_hl_col_key,
                                  _current_colour.GetAsString(wx.C2S_HTML_SYNTAX))
                _redefine_markers(_current_colour)
                _apply_editor_highlight()

            nb.Bind(wx.EVT_NOTEBOOK_PAGE_CHANGED, _on_nb_page_changed)
            cb_highlight.Bind(wx.EVT_CHECKBOX,            _on_highlight_toggle)
            colour_picker.Bind(wx.EVT_COLOURPICKER_CHANGED, _on_colour_changed)
            _apply_editor_highlight()   # stato iniziale

            # Rimuove i marker quando il dialogo viene chiuso
            def _cleanup_markers(_evt):
                stc.MarkerDeleteAll(_MARKER_NUM)
                stc.MarkerDeleteAll(_MARKER_ALL)
                _evt.Skip()
            dlg.Bind(wx.EVT_CLOSE,          _cleanup_markers)
            dlg.Bind(wx.EVT_WINDOW_DESTROY, _cleanup_markers)

        # ── Riga "Tutti" — allineata a destra ──────────────────────────
        all_row = wx.BoxSizer(wx.HORIZONTAL)
        lbl_all = wx.StaticText(dlg, label=_(u"All:"))
        spin_all = wx.SpinCtrl(dlg, min=0, max=32, size=_spin_size(70))
        spin_all.SetValue(1)
        spin_all.SetToolTip(_(u"Set this value on all chords"))
        btn_apply_all = wx.Button(dlg, label=_(u"Apply to all"), size=(-1, -1))
        all_row.AddStretchSpacer()
        all_row.Add(lbl_all,       0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        all_row.Add(spin_all,      0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        all_row.Add(btn_apply_all, 0, wx.ALIGN_CENTER_VERTICAL)
        outer.Add(all_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # ── Casella: freccia di direzione dentro la direttiva ─────────────
        # Con la casella attiva i nomi portano il suffisso dell'accordo nel testo:
        #   {beats_time: MI-v=4 LA-=1 ...}   invece di   {beats_time: MI-=4 LA-=1 ...}
        # E' attiva solo se nel brano c'e' almeno un accordo con freccia. Lo stato
        # e' salvato (chiave beatsTimeIncludeArrow); predefinito: senza freccia.
        _any_arrow = any(split_arrow(_c.strip())[1]
                         for _c in re.findall(r'(?<!\[)\[(?!\[)([^\]]+)\]', stc.GetText())
                         if _c.strip())
        cb_arrow = wx.CheckBox(
            dlg, label=_(u"Include direction arrow (^ / v) in the directive"))
        cb_arrow.SetValue(self.config.ReadBool('beatsTimeIncludeArrow', False))
        # Se si modifica una {beats_time} che contiene gia' frecce, la casella
        # parte attiva cosi' premendo OK le frecce non vengono perse.
        if _any_arrow and any(
                a for _ci in per_cursor_chord_lines
                for (_n, _v, a) in (_existing_beats(_ci) or [])):
            cb_arrow.SetValue(True)
        cb_arrow.SetToolTip(
            _(u"Checked: {beats_time: MI-v=4 ...}  |  Unchecked: {beats_time: MI-=4 ...}\n"
              u"Available only if the song has chords with a direction arrow."))
        cb_arrow.Enable(_any_arrow)
        outer.Add(cb_arrow, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # ── Anteprima: una per tab (Notebook eterogeneo) o unica ────────────
        if _notebook_grids is not None:
            # Inserisce un'etichetta anteprima in ogni tab del notebook
            _preview_labels = []
            for idx, page in enumerate([nb.GetPage(i) for i in range(nb.GetPageCount())]):
                sep = wx.StaticLine(page)
                page.GetSizer().Add(sep, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
                lp_title = wx.StaticText(page, label=_(u"Preview:"))
                page.GetSizer().Add(lp_title, 0, wx.LEFT | wx.RIGHT, 6)
                lp = wx.StaticText(page, label=u"",
                                   style=wx.ST_NO_AUTORESIZE | wx.ST_ELLIPSIZE_END)
                lp.SetForegroundColour(wx.Colour(0, 110, 0))
                fp = lp.GetFont()
                fp.SetFamily(wx.FONTFAMILY_TELETYPE)
                lp.SetFont(fp)
                lp.SetMinSize((lp.GetCharWidth() * 50, -1))
                page.GetSizer().Add(lp, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
                page.Layout()
                _preview_labels.append(lp)
            # Separatore e anteprima globale (prima scheda) sotto il notebook
            outer.Add(wx.StaticLine(dlg), 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
            lbl_preview_title = wx.StaticText(
                dlg, label=_(u"Preview (%s 1):") % _tab_word.lower())
            outer.Add(lbl_preview_title, 0, wx.LEFT | wx.RIGHT, 10)
            lbl_preview = wx.StaticText(dlg, label=u"",
                                        style=wx.ST_NO_AUTORESIZE | wx.ST_ELLIPSIZE_END)
            lbl_preview.SetForegroundColour(wx.Colour(0, 110, 0))
            font_preview = lbl_preview.GetFont()
            font_preview.SetFamily(wx.FONTFAMILY_TELETYPE)
            lbl_preview.SetFont(font_preview)
            lbl_preview.SetMinSize((lbl_preview.GetCharWidth() * 60, -1))
            outer.Add(lbl_preview, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        else:
            _preview_labels = None
            # Separatore visivo
            outer.Add(wx.StaticLine(dlg), 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
            lbl_preview_title = wx.StaticText(dlg, label=_(u"Preview:"))
            outer.Add(lbl_preview_title, 0, wx.LEFT | wx.RIGHT, 10)
            lbl_preview = wx.StaticText(dlg, label=u"",
                                        style=wx.ST_NO_AUTORESIZE | wx.ST_ELLIPSIZE_END)
            lbl_preview.SetForegroundColour(wx.Colour(0, 110, 0))
            font_preview = lbl_preview.GetFont()
            font_preview.SetFamily(wx.FONTFAMILY_TELETYPE)
            lbl_preview.SetFont(font_preview)
            char_w = lbl_preview.GetCharWidth()
            lbl_preview.SetMinSize((char_w * 60, -1))
            outer.Add(lbl_preview, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # ── Sezione "Apply to whole song" — separata visivamente dai bottoni modali ──
        outer.Add(wx.StaticLine(dlg), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        song_row = wx.BoxSizer(wx.HORIZONTAL)
        lbl_song_hint = wx.StaticText(
            dlg,
            label=_(u"Batch mode: inserts the directive before every chord line in the file.")
        )
        _hint_font = lbl_song_hint.GetFont()
        _hint_font.SetPointSize(max(_hint_font.GetPointSize() - 1, 7))
        _hint_font.SetStyle(wx.FONTSTYLE_ITALIC)
        lbl_song_hint.SetFont(_hint_font)
        lbl_song_hint.SetForegroundColour(wx.Colour(100, 100, 100))
        btn_song = wx.Button(dlg, wx.ID_ANY, _(u"Apply to whole song\u2026"))
        btn_song.SetToolTip(_(u"Insert {beats_time} before every chord line in the whole song"))
        song_row.Add(lbl_song_hint, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 8)
        song_row.Add(btn_song,      0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 8)
        outer.Add(song_row, 0, wx.EXPAND | wx.TOP | wx.BOTTOM, 6)

        # ── Bottoni modali: [OK] [OK + Ns ↕] [Cancel] ───────────────────
        _delay_key   = 'beatsTimeReopenDelay'
        _delay_saved = self.config.Read(_delay_key, u'5')
        try:
            _delay_init = max(1, min(60, int(_delay_saved)))
        except ValueError:
            _delay_init = 5

        ID_OK_REOPEN = wx.NewIdRef()
        btn_row      = wx.BoxSizer(wx.HORIZONTAL)
        btn_ok       = wx.Button(dlg, wx.ID_OK,     _(u"OK"))

        # Contenitore [OK +] [↕ spin] [s] affiancati
        reopen_box = wx.BoxSizer(wx.HORIZONTAL)
        btn_reopen = wx.Button(dlg, ID_OK_REOPEN, _(u"OK +"))
        _sw_path = glb.AddPath('img/stopwatch.png')
        if os.path.isfile(_sw_path):
            _sw_img = wx.Image(_sw_path, wx.BITMAP_TYPE_PNG)
            _sw_img = _sw_img.Scale(16, 16, wx.IMAGE_QUALITY_HIGH)
            btn_reopen.SetBitmap(wx.Bitmap(_sw_img))
            btn_reopen.SetBitmapMargins(2, 0)
        spin_delay = wx.SpinCtrl(dlg, min=1, max=60,
                                 size=_spin_size(52), style=wx.SP_ARROW_KEYS)
        spin_delay.SetValue(_delay_init)
        lbl_sec = wx.StaticText(dlg, label=_(u"s"))
        spin_delay.SetToolTip(_(u"Delay in seconds before the dialog reopens (1-60)"))
        reopen_box.Add(btn_reopen, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        reopen_box.Add(spin_delay, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 1)
        reopen_box.Add(lbl_sec,    0, wx.ALIGN_CENTER_VERTICAL)

        btn_cancel = wx.Button(dlg, wx.ID_CANCEL, _(u"Cancel"))
        btn_ok.SetDefault()
        btn_reopen.SetToolTip(_(u"Insert directive and reopen dialog after the chosen delay"))
        btn_row.AddStretchSpacer()
        btn_row.Add(btn_ok,      0, wx.RIGHT, 4)
        btn_row.Add(reopen_box,  0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        btn_row.Add(btn_cancel,  0)
        outer.Add(btn_row, 0, wx.EXPAND | wx.ALL, 8)

        def _on_delay_changed(_evt=None):
            self.config.Write(_delay_key, str(spin_delay.GetValue()))
        spin_delay.Bind(wx.EVT_SPINCTRL,   _on_delay_changed)
        spin_delay.Bind(wx.EVT_TEXT_ENTER, _on_delay_changed)

        def _on_ok_reopen(_evt):
            _on_delay_changed()   # salva il valore corrente prima di chiudere
            dlg.EndModal(ID_OK_REOPEN)

        dlg.SetSizerAndFit(outer)
        dlg.CentreOnParent()

        def _fmt_root(root):
            """Nome accordo come va scritto nella direttiva: col suffisso di
            direzione (^ / v) solo se la casella e' attiva e l'accordo ce l'ha."""
            name = u"%s" % root
            if cb_arrow.GetValue():
                a = getattr(root, 'arrow', '')
                if a:
                    try:
                        name += SUFFIX[a]
                    except Exception:
                        pass
            return name

        def _build_parts(sl=None):
            """Costruisce la lista 'ROOT=N' dalla spin_list indicata (default: prima tab)."""
            if sl is None:
                sl = spin_lists[0]
            parts = []
            for root, sp in sl:
                v = sp.GetValue()
                if v > 0:
                    parts.append(u"%s=%d" % (_fmt_root(root), v))
            return parts

        def _update_preview(_evt=None):
            # Aggiorna l'anteprima nella/e tab
            if _preview_labels is not None:
                for idx, (lp, sl) in enumerate(zip(_preview_labels, spin_lists)):
                    parts = _build_parts(sl)
                    directive = u"{beats_time: %s}" % u" ".join(parts) if parts else u"{beats_time: }"
                    lp.SetLabel(directive)
                    lp.GetParent().Layout()
            # Anteprima principale (prima scheda / griglia unica)
            parts = _build_parts(spin_lists[0])
            directive = u"{beats_time: %s}" % u" ".join(parts) if parts else u"{beats_time: }"
            lbl_preview.SetLabel(directive)
            dlg.Layout()

        def _apply_all(_evt=None):
            v = spin_all.GetValue()
            # Applica a tutte le tab
            for sl in spin_lists:
                for _r, sp in sl:
                    sp.SetValue(v)
            _update_preview()

        def _do_insert():
            """Inserisce {beats_time} PRIMA della riga degli accordi relativa a ogni cursore.

            In modalità selezione: agisce su tutte le righe con accordi coperte dalla
            selezione (bottom→top). Se la riga precedente ha già {beats_time}, la sostituisce.
            In modalità cursore: comportamento originale per cursore singolo/multicursore.
            Tutto in un unico blocco undo.
            """
            bt_pat = re.compile(r'^\s*\{beats_time[^}]*\}', re.IGNORECASE)

            # ── MODALITÀ SELEZIONE ──────────────────────────────────────
            if _has_range_sel and _sel_line_roots:
                # Ogni riga di accordi ha la propria scheda (o, se le righe sono
                # identiche / è una sola, un'unica griglia). Costruiamo la mappa
                # riga → spin_list corrispondente:
                #   • Notebook: la scheda i-esima corrisponde alla i-esima riga
                #     (stesso ordine top→bottom di _sel_chord_lines);
                #   • griglia unica: la stessa spin_list vale per tutte le righe.
                _line_pairs = {}
                if _use_notebook:
                    for i, ln in enumerate(_sel_chord_lines):
                        _line_pairs[ln] = spin_lists[i] if i < len(spin_lists) else None
                else:
                    for ln in _sel_chord_lines:
                        _line_pairs[ln] = spin_lists[0]

                def _directive_from_pairs(pairs, roots):
                    """Direttiva posizionale dalla spin_list della riga.
                    Se la riga è oltre il limite delle schede (pairs None),
                    assegna 1 battito a ciascun accordo come default."""
                    parts = []
                    if pairs is not None:
                        for root, sp in pairs:
                            v = sp.GetValue()
                            if v > 0:
                                parts.append(u"%s=%d" % (_fmt_root(root), v))
                    else:
                        parts = [u"%s=1" % _fmt_root(r) for r in roots]
                    return (u"{beats_time: %s}" % u" ".join(parts)
                            if parts else u"{beats_time: }")

                # Agisce bottom→top per non invalidare gli offset delle righe superiori
                sorted_lines = sorted(_sel_line_roots.keys(), reverse=True)
                with undo_action(stc):
                    for chord_idx in sorted_lines:
                        directive = _directive_from_pairs(
                            _line_pairs.get(chord_idx),
                            _sel_line_roots.get(chord_idx, []))
                        prev_idx = chord_idx - 1
                        if prev_idx >= 0 and bt_pat.match(stc.GetLine(prev_idx).rstrip(u"\r\n")):
                            # Sostituisce la direttiva esistente
                            line_start = stc.PositionFromLine(prev_idx)
                            line_end   = stc.GetLineEndPosition(prev_idx)
                            stc.SetSelection(line_start, line_end)
                            stc.ReplaceSelection(directive)
                        else:
                            # Inserisce la direttiva direttamente SOPRA la riga
                            # degli accordi, senza scavalcare eventuali righe
                            # vuote: così la direttiva resta incollata agli
                            # accordi e l'eventuale riga vuota di separazione
                            # paragrafo rimane sopra la direttiva.
                            insert_pos = stc.PositionFromLine(chord_idx)
                            stc.SetSelection(insert_pos, insert_pos)
                            stc.ReplaceSelection(directive + u"\n")

                # Gli eventi EVT_STC_CHANGE dell'editor sono differiti e vengono
                # processati DOPO _do_insert: a quel punto undo_action ha già
                # ripristinato la selezione originale, così TextUpdated rieffettua
                # il refresh usando la selezione corrente e (col debounce)
                # l'anteprima resta bloccata sul solo testo selezionato.
                # Per questo azzeriamo la selezione e forziamo il refresh sul
                # brano INTERO in un wx.CallAfter, cioè dopo che tutti gli eventi
                # differiti (ripristino selezione + EVT_STC_CHANGE) sono passati:
                # così quest'ultimo refresh vince la corsa del debounce.
                def _finalize_preview():
                    try:
                        stc.SetEmptySelection(stc.GetCurrentPos())
                        self.previewCanvas.Refresh(
                            self._get_display_text(ignore_selection=True))
                    except Exception:
                        pass
                wx.CallAfter(_finalize_preview)
                return

            # ── MODALITÀ CURSORE (comportamento originale) ──────────────
            def _find_chord_line_idx(cur_line):
                """Ritorna l'indice della riga degli accordi vicina a cur_line, o -1.
                Priorità: riga corrente → precedente → successiva.
                Riconosce anche le righe di griglia scritte senza [ ]."""
                for candidate in [cur_line, cur_line - 1, cur_line + 1]:
                    if 0 <= candidate < stc.GetLineCount() and _roots_at(candidate):
                        return candidate
                return -1

            # Riusa le posizioni già raccolte e deduplicate (bottom→top):
            # rileggere le selezioni qui è fragile (il dialogo è modale e i
            # marker di highlight possono averle alterate) e reintrodurrebbe
            # i cursori duplicati sulla stessa riga.
            cur_positions = list(cursor_positions)
            cur_n_sel     = len(cur_positions)

            with undo_action(stc):
                for idx, pos in enumerate(cur_positions):
                    real_idx = (len(cur_positions) - 1 - idx) if cur_n_sel > 1 else 0
                    sl = spin_lists[real_idx] if real_idx < len(spin_lists) else spin_lists[0]
                    parts = _build_parts(sl)
                    directive = u"{beats_time: %s}" % u" ".join(parts) if parts else u"{beats_time: }"

                    chord_idx = _find_chord_line_idx(stc.LineFromPosition(pos))

                    if chord_idx < 0:
                        # Nessuna riga di accordi trovata: fallback al cursore
                        stc.SetSelection(pos, pos)
                        stc.ReplaceSelection(directive)
                        continue

                    prev_idx = chord_idx - 1
                    if prev_idx >= 0 and bt_pat.match(stc.GetLine(prev_idx).rstrip(u"\r\n")):
                        # La riga precedente è già un {beats_time}: sostituiscila in-place
                        line_start = stc.PositionFromLine(prev_idx)
                        line_end   = stc.GetLineEndPosition(prev_idx)
                        stc.SetSelection(line_start, line_end)
                        stc.ReplaceSelection(directive)
                    else:
                        # Inserisce la direttiva direttamente SOPRA la riga degli
                        # accordi, senza scavalcare eventuali righe vuote: così la
                        # direttiva resta incollata agli accordi e l'eventuale riga
                        # vuota di separazione paragrafo rimane sopra la direttiva.
                        insert_pos = stc.PositionFromLine(chord_idx)
                        stc.SetSelection(insert_pos, insert_pos)
                        stc.ReplaceSelection(directive + u"\n")

        def _do_insert_song(_evt=None):
            """Inserisce {beats_time: ...} prima di ogni riga con accordi nel brano intero.

            Regole:
            - Agisce solo sulle righe che contengono almeno un accordo [...]
            - Salta le righe già precedute da una direttiva {beats_time ...}
            - Usa un unico blocco undo per tutta l'operazione
            - Usa il valore degli SpinCtrl per ogni accordo come nella direttiva locale,
              ma mappa accordo→battiti per nome (non posizionale): ogni accordo della riga
              ottiene il numero di battiti corrispondente nella spin_map locale, oppure 1
              se non presente nel dialogo corrente.
            """
            parts_default = _build_parts(spin_lists[0])
            directive_default = (u"{beats_time: %s}" % u" ".join(parts_default)
                                 if parts_default else u"{beats_time: }")

            # Mappa nome accordo → valore spin (per righe con accordi diversi)
            spin_val = {root: sp.GetValue() for root, sp in spin_lists[0]}
            # Default per accordi non presenti nel dialogo:
            # se tutti i valori sono 0 (utente ha azzerato tutto) usa 0,
            # altrimenti usa 1 (comportamento normale)
            _all_zero = all(v == 0 for v in spin_val.values()) if spin_val else False
            _default_val = 0 if _all_zero else 1

            chord_pat    = re.compile(r'(?<!\[)\[(?!\[)([^\]]+)\]')
            bt_pat       = re.compile(r'\{\s*beats_time[^}]*\}', re.IGNORECASE)
            directive_pat= re.compile(r'\{[^}]+\}')   # qualsiasi direttiva

            full_text = stc.GetText()
            lines     = full_text.splitlines(keepends=True)
            n_lines   = len(lines)

            # Costruisce il nuovo testo scorrendo le righe dal basso verso l'alto
            # per non invalidare gli offset — oppure ricostruisce l'intero testo.
            new_lines = []
            inserted  = 0
            in_grid   = False
            for i, line in enumerate(lines):
                # Traccia l'ingresso/uscita dai blocchi {start_of_grid}: al loro
                # interno gli accordi sono celle senza parentesi quadre.
                if GRID_CLOSE_RE.search(line):
                    in_grid = False
                    new_lines.append(line)
                    continue
                if GRID_OPEN_RE.match(line):
                    in_grid = True
                    new_lines.append(line)
                    continue

                # La riga ha accordi?
                if in_grid:
                    row_roots = _extract_grid_roots(line)
                else:
                    row_roots = [_mk_root(c) for c in chord_pat.findall(line) if c.strip()]
                if not row_roots:
                    new_lines.append(line)
                    continue

                # La riga precedente (già processata) è già un {beats_time}?
                prev = new_lines[-1] if new_lines else u""
                if bt_pat.search(prev):
                    new_lines.append(line)
                    continue

                # Costruisce la direttiva per questa riga specifica
                # usando i valori dello spin per ogni accordo trovato
                row_parts = []
                for r in row_roots:
                    v = spin_val.get(r, _default_val)   # default 0 se tutto azzerato, altrimenti 1
                    if v > 0:
                        row_parts.append(u"%s=%d" % (_fmt_root(r), v))
                directive = (u"{beats_time: %s}" % u" ".join(row_parts)
                             if row_parts else u"{beats_time: }")

                # Inserisce la direttiva nella riga precedente a quella degli accordi,
                # preservando l'indentazione della riga degli accordi
                indent = u""
                new_lines.append(indent + directive + u"\n")
                new_lines.append(line)
                inserted += 1

            if inserted == 0:
                wx.MessageBox(
                    _(u"No chord lines found without {beats_time} already set."),
                    _(u"Beats_time — beats per chord"),
                    wx.OK | wx.ICON_INFORMATION,
                    dlg
                )
                return

            new_text = u"".join(new_lines)
            with undo_action(stc):
                stc.SetText(new_text)

            wx.MessageBox(
                _(u"%d {beats_time} directives inserted.") % inserted,
                _(u"Beats_time — beats per chord"),
                wx.OK | wx.ICON_INFORMATION,
                dlg
            )

        btn_song.Bind(wx.EVT_BUTTON,      _do_insert_song)
        btn_apply_all.Bind(wx.EVT_BUTTON, _apply_all)
        spin_all.Bind(wx.EVT_SPINCTRL,    _apply_all)   # frecce aggiornano subito
        spin_all.Bind(wx.EVT_TEXT_ENTER,  _apply_all)   # Invio da tastiera
        btn_reopen.Bind(wx.EVT_BUTTON,    _on_ok_reopen)

        def _on_arrow_toggle(_evt):
            self.config.WriteBool('beatsTimeIncludeArrow', cb_arrow.GetValue())
            _update_preview()
        cb_arrow.Bind(wx.EVT_CHECKBOX, _on_arrow_toggle)

        for sl in spin_lists:
            for _root, sp in sl:
                sp.Bind(wx.EVT_SPINCTRL, _update_preview)
                sp.Bind(wx.EVT_TEXT,     _update_preview)

        _update_preview()
        result = dlg.ShowModal()
        # Rimuove sempre i marker di evidenziazione dall'editor (OK, Cancel, X)
        stc.MarkerDeleteAll(8)
        stc.MarkerDeleteAll(9)
        # ── Salvataggio garantito alla chiusura del dialogo ──────────────
        # config.Write scrive solo in memoria; config.Flush() porta su disco.
        # Lo facciamo qui indipendentemente dal risultato (OK / Cancel / X)
        # perché i singoli handler (toggle, colour_changed, delay_changed)
        # potrebbero non essere stati chiamati se l'utente ha chiuso il picker
        # senza confermare o ha premuto Annulla senza toccare nulla.
        if _notebook_grids is not None and cb_highlight is not None:
            self.config.WriteBool('beatsTimeHighlightRow', cb_highlight.GetValue())
            self.config.Write('beatsTimeHighlightColour',
                              colour_picker.GetColour().GetAsString(wx.C2S_HTML_SYNTAX))
        self.config.Write('beatsTimeReopenDelay', str(spin_delay.GetValue()))
        self.config.WriteBool('beatsTimeIncludeArrow', cb_arrow.GetValue())
        self.config.Flush()
        if result in (wx.ID_OK, ID_OK_REOPEN):
            _do_insert()
        dlg.Destroy()
        if result == ID_OK_REOPEN:
            _reopen_s = int(self.config.Read('beatsTimeReopenDelay', u'5'))
            _reopen_s = max(1, min(60, _reopen_s))
            self._StartBeatsReopenCountdown(_reopen_s)

    # ------------------------------------------------------------------
    # Conto alla rovescia per la riapertura del dialogo Beats_time ("OK +")
    # ------------------------------------------------------------------
    def _StartBeatsReopenCountdown(self, seconds):
        """Mostra nella status bar un conto alla rovescia di `seconds` secondi,
        poi riapre il dialogo Beats_time (pulsante "OK +").

        Usa wx.CallLater a passi di 1 s per aggiornare il campo 0 della status
        bar; alla fine chiama OnInsertBeatsTime, che a sua volta annulla ogni
        countdown residuo prima di riaprirsi.
        """
        # Un eventuale countdown precedente viene annullato: ne resta uno solo.
        self._CancelBeatsReopenCountdown()

        # Ferma il timer che pulisce la status bar, così non cancella il
        # conto alla rovescia a metà.
        _st = getattr(self, '_statusTimer', None)
        if _st is not None and _st.IsRunning():
            _st.Stop()

        self._beatsReopenRemaining = max(1, int(seconds))
        self._BeatsReopenTick()

    def _BeatsReopenTick(self):
        """Un passo del conto alla rovescia: aggiorna la status bar oppure,
        a zero, riapre il dialogo."""
        remaining = getattr(self, '_beatsReopenRemaining', 0)

        if remaining <= 0:
            self._beatsReopenCaller = None
            if getattr(self, 'statusBar', None):
                self.statusBar.SetStatusText(u"", 0)
            self.OnInsertBeatsTime(None)
            return

        if getattr(self, 'statusBar', None):
            self.statusBar.SetStatusText(
                _(u"Beats_time: reopening in %d s…") % remaining, 0)

        self._beatsReopenRemaining = remaining - 1
        self._beatsReopenCaller = wx.CallLater(1000, self._BeatsReopenTick)

    def _CancelBeatsReopenCountdown(self):
        """Annulla un conto alla rovescia di riapertura eventualmente in corso
        e ripulisce il messaggio nella status bar."""
        caller = getattr(self, '_beatsReopenCaller', None)
        if caller is not None:
            try:
                if caller.IsRunning():
                    caller.Stop()
            except Exception:
                pass
            self._beatsReopenCaller = None
        self._beatsReopenRemaining = 0

    def OnInsertMusicalSymbol(self, evt):
        """Apre la Symbol Map musicale e inserisce il carattere scelto nel cursore."""
        scale_enabled  = getattr(self.pref, 'symbolScaleEnabled', False)
        font_size      = getattr(self.pref, 'symbolFontSize', 24)
        insert_verse   = getattr(self.pref, 'symbolInsertVerse', False)

        dlg = MusicalSymbolDialog(self.frame,
                                  scale_enabled=scale_enabled,
                                  font_size=font_size,
                                  insert_verse=insert_verse)
        if dlg.ShowModal() == wx.ID_OK:
            sym = dlg.GetSymbol()
            if sym:
                self.InsertWithCaret(sym)

        # Aggiorna pref in memoria (senza salvare su disco: ci pensa pref.Save() in OnOK)
        self.pref.symbolScaleEnabled = dlg.GetScaleEnabled()
        self.pref.symbolFontSize     = dlg.GetFontSize()
        self.pref.symbolInsertVerse  = dlg.GetInsertVerse()
        dlg.Destroy()

    def OnAbout(self, evt):
        """Mostra la finestra About con link cliccabili."""
        translations = "\n".join([
            u"- {}: {}".format(glb.languages[x], glb.translators[x])
            for x in glb.languages
        ])
        dlg = wx.Dialog(self.frame, title=_("About Songpress++ - The Song Editor"))
        dlg.SetBackgroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW))
        panel = wx.Panel(dlg)
        panel.SetBackgroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW))
        vbox = wx.BoxSizer(wx.VERTICAL)

        # Icona + titolo
        try:
            icon_path = glb.AddPath('img/songpress++.ico')
            icon_bmp = wx.StaticBitmap(panel, bitmap=wx.Bitmap(icon_path, wx.BITMAP_TYPE_ICO))
            hbox_title = wx.BoxSizer(wx.HORIZONTAL)
            hbox_title.Add(icon_bmp, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)
            title_lbl = wx.StaticText(panel, label=u"Songpress++ - The Song Editor {}".format(UpdateChecker.version_with_architecture(glb.VERSION)))
            font_title = title_lbl.GetFont()
            font_title.SetWeight(wx.FONTWEIGHT_BOLD)
            font_title.SetPointSize(font_title.GetPointSize() + 2)
            title_lbl.SetFont(font_title)
            title_lbl.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT))
            hbox_title.Add(title_lbl, 0, wx.ALIGN_CENTER_VERTICAL)
            vbox.Add(hbox_title, 0, wx.ALIGN_CENTER | wx.ALL, 10)
        except Exception:
            title_lbl = wx.StaticText(panel, label=u"Songpress++ - The Song Editor {}".format(UpdateChecker.version_with_architecture(glb.VERSION)))
            title_lbl.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT))
            vbox.Add(title_lbl, 0, wx.ALIGN_CENTER | wx.ALL, 10)

        def add_text(text):
            lbl = wx.StaticText(panel, label=text)
            lbl.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT))
            vbox.Add(lbl, 0, wx.ALIGN_CENTER | wx.LEFT | wx.RIGHT, 15)

        def add_link(label, url):
            lnk = wx.adv.HyperlinkCtrl(panel, label=label, url=url)
            vbox.Add(lnk, 0, wx.ALIGN_CENTER | wx.LEFT | wx.RIGHT, 15)

        add_text(u"Copyright \u00a9 2009-{} Luca Allulli - Skeed".format(glb.YEAR))
        add_text(u"Copyright \u00a9 2026-{} Denisov21".format(glb.YEAR))
        add_text(u"Localization:\n{}".format(translations))
        vbox.AddSpacer(8)
        add_text(_(u"Songpress++ is a fork of Songpress by Luca Allulli - Skeed,"))
        add_text(_(u"maintained and extended by Denisov21."))
        vbox.AddSpacer(4)
        add_link(_(u"Original version website: http://www.skeed.it/songpress"), "http://www.skeed.it/songpress")
        add_link(_(u"Fork repository: https://github.com/Denisov21/Songpressplusplus"), "https://github.com/Denisov21/Songpressplusplus")
        vbox.AddSpacer(8)
        add_text(_(u"Licensed under the terms and conditions of the GNU General Public License, version 2"))
        vbox.AddSpacer(8)
        add_text(_(
            u"Special thanks to:\n"
            u"  * The Python programming language (http://www.python.org)\n"
            u"  * wxWidgets (http://www.wxwidgets.org)\n"
            u"  * wxPython (http://www.wxpython.org)\n"
            u"  * python-pptx (for PowerPoint export)"
        ))
        vbox.AddSpacer(10)

        btn_ok = wx.Button(panel, wx.ID_OK, "OK")
        vbox.Add(btn_ok, 0, wx.ALIGN_CENTER | wx.BOTTOM, 10)

        panel.SetSizer(vbox)
        vbox.Fit(panel)
        dlg_sizer = wx.BoxSizer(wx.VERTICAL)
        dlg_sizer.Add(panel, 1, wx.EXPAND)
        dlg.SetSizer(dlg_sizer)
        dlg_sizer.Fit(dlg)
        dlg.ShowModal()
        dlg.Destroy()

    def OnInsertCopyright(self, evt):
        """Inserisce {copyright:|} (come artista/compositore/album, senza finestra);
        se il cursore e' gia' dentro {copyright:...} ne seleziona il valore."""
        self._InsertOrSelectDirective(('copyright',), "{copyright:|}")

    def OnInsertKlavierChord(self, evt):
        """Inserts the {taste:<chord>} directive for a chord keyboard display (klavier)."""
        # ── Nomi delle note di partenza nella notazione corrente ──────
        _cur_notation = self.pref.notations[0] if self.pref.notations else None
        _it_notation = None
        for _n in self.pref.notations:
            if hasattr(_n, 'id') and ('it' in _n.id.lower() or 'italian' in _n.id.lower()):
                _it_notation = _n
                break
        _IT_12 = ['Do', 'Do#', 'Re', 'Re#', 'Mi', 'Fa',
                  'Fa#', 'Sol', 'Sol#', 'La', 'La#', 'Si']

        def _semi_to_note(semi):
            it_name = _IT_12[semi % 12]
            _n = self._NoteNameInCurrentNotation(semi)
            if _n:
                return _n
            if _cur_notation is None or _it_notation is None:
                return it_name
            try:
                return translateChord(it_name, _it_notation, _cur_notation)
            except Exception:
                return it_name

        # Tasti bianchi (semitoni): DO RE MI FA SOL LA SI
        _WHITE_SEMIS = [0, 2, 4, 5, 7, 9, 11]

        dlg = wx.Dialog(self.frame, title=_(u"Chord keys"),
                        style=wx.DEFAULT_DIALOG_STYLE)
        vbox = wx.BoxSizer(wx.VERTICAL)

        # Esempi di accordi nella notazione scelta nelle opzioni (C, G, Am, D7 / Do, Sol, Lam, Re7)
        def _example_chord(it_chord):
            if _cur_notation is None or _it_notation is None:
                return it_chord
            try:
                return translateChord(it_chord, _it_notation, _cur_notation)
            except Exception:
                return it_chord
        _examples = u", ".join(_example_chord(c) for c in (u"Do", u"Sol", u"Lam", u"Re7"))
        vbox.Add(wx.StaticText(
            dlg, -1, _(u"Enter the chord name (e.g. %s):") % _examples),
            0, wx.ALL, 10)
        txt_chord = wx.TextCtrl(dlg, -1, u"", size=(180, -1))
        vbox.Add(txt_chord, 0, wx.LEFT | wx.RIGHT | wx.EXPAND, 10)

        # Nota di partenza della tastiera (DO = comportamento standard).
        # Solo DO e FA mostrano tutti e 5 i tasti neri; le altre note
        # aggiungono un ottavo tasto (l'ottava) in fondo.
        hbox_start = wx.BoxSizer(wx.HORIZONTAL)
        hbox_start.Add(wx.StaticText(dlg, -1, _(u"Start note:")),
                       0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        ch_start = wx.Choice(dlg, -1,
                             choices=[_semi_to_note(s) for s in _WHITE_SEMIS])
        ch_start.SetSelection(0)   # DO
        hbox_start.Add(ch_start, 0)
        vbox.Add(hbox_start, 0, wx.ALL, 10)

        # Casella: nelle tastiere a 8 tasti la nota iniziale compare a entrambe
        # le estremità. Attiva = evidenzia su entrambe le ottave (default);
        # disattiva = solo quella di sinistra. Ha effetto solo con 8 tasti.
        cb_octave = wx.CheckBox(
            dlg, -1, _(u"Highlight note on both octaves"))
        cb_octave.SetValue(True)
        vbox.Add(cb_octave, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Casella: mostra un puntino sul DO centrale della tastiera disegnata.
        # Disattivata di default; abilitata solo se la partenza è diversa da DO
        # (partendo da DO il primo tasto è già il DO).
        # Il nome del DO segue la notazione scelta nelle opzioni (Do, C, ...)
        _c_name = _semi_to_note(0)
        cb_midc = wx.CheckBox(dlg, -1, _(u"Show middle %s") % _c_name)
        cb_midc.SetValue(False)
        cb_midc.SetToolTip(_(u"Marks the middle %s key. "
                             u"Available when the start note is not %s.")
                           % (_c_name, _c_name))
        # Selettore del colore del puntino (preferenza globale)
        pk_midc = self._MakeColourSwatch(
            dlg, self._getKlavierMiddleCColour(), self._SetKlavierMiddleCColour,
            _(u"Colour of the middle %s mark.") % _c_name)
        hbox_midc = wx.BoxSizer(wx.HORIZONTAL)
        hbox_midc.Add(cb_midc, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        hbox_midc.Add(pk_midc, 0, wx.ALIGN_CENTER_VERTICAL)
        vbox.Add(hbox_midc, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Come segnare il DO centrale: puntino, scritta o entrambi. Attiva solo
        # se la casella sopra e' spuntata (e la partenza non e' DO).
        lbl_midc_mode = wx.StaticText(dlg, -1, _(u"Mark style:"))
        ch_midc_mode = self._MakeMiddleCModeChoice(dlg)
        hbox_midc_mode = wx.BoxSizer(wx.HORIZONTAL)
        hbox_midc_mode.Add(lbl_midc_mode, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        hbox_midc_mode.Add(ch_midc_mode, 0, wx.ALIGN_CENTER_VERTICAL)
        vbox.Add(hbox_midc_mode, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        def _sync_octave_cb(e=None):
            _start = _WHITE_SEMIS[ch_start.GetSelection()]
            has8 = KlavierRenderer.keyboard_has_octave_key(_start)
            cb_octave.Enable(has8)
            _midc_ok = KlavierRenderer.keyboard_has_middle_c_option(_start)
            cb_midc.Enable(_midc_ok)
            pk_midc.SetSwatchEnabled(_midc_ok)
            _mode_ok = _midc_ok and cb_midc.GetValue()
            lbl_midc_mode.Enable(_mode_ok)
            ch_midc_mode.Enable(_mode_ok)
        _sync_octave_cb()
        ch_start.Bind(wx.EVT_CHOICE, _sync_octave_cb)

        # Casella: nome accordo sempre in maiuscolo (attiva di default).
        cb_upper = wx.CheckBox(dlg, -1, _(u"Uppercase chord"))
        cb_upper.SetValue(True)
        vbox.Add(cb_upper, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Cursore dentro un {taste:...} esistente: i controlli riflettono il
        # testo attuale (accordo, nota di partenza, ottave, DO centrale).
        _ex = self._ReadKeyboardDirectiveAtCaret('taste')
        if _ex is not None:
            txt_chord.SetValue(_ex['chord'])
            ch_start.SetSelection(
                _WHITE_SEMIS.index(_ex['start']) if _ex['start'] in _WHITE_SEMIS else 0)
            # Senza 'octave=' il default è "entrambe le ottave"; senza
            # 'middlec=' il DO centrale è nascosto.
            cb_octave.SetValue(_ex['oct_both'] is not False)
            cb_midc.SetValue(bool(_ex['midc']))
            ch_midc_mode.SetSelection(self._MidcModeToIndex(_ex.get('midc_mode')))
            # Maiuscolo spuntato solo se l'accordo è già tutto maiuscolo,
            # così premendo OK non si altera ciò che è scritto (tranne il
            # bemolle maiuscolo: SIB diventa SIb).
            cb_upper.SetValue(_is_chord_upper(_ex['chord']))
            _sync_octave_cb()

        # Anteprima direttiva (aggiornata a ogni modifica)
        vbox.Add(wx.StaticLine(dlg), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        vbox.Add(wx.StaticText(dlg, -1, _(u"Directive preview:")),
                 0, wx.LEFT | wx.TOP, 10)
        txt_preview = self._MakePreviewField(dlg, u"{taste:}")
        vbox.Add(txt_preview, 0, wx.EXPAND | wx.ALL, 10)

        def _build_taste():
            chord = txt_chord.GetValue().strip()
            if not chord:
                return u"{taste:}"
            if cb_upper.GetValue():
                chord = _chord_upper(chord)
            start_sel = ch_start.GetSelection()
            start_semi = _WHITE_SEMIS[start_sel]
            if start_sel > 0:   # diverso da DO: aggiunge il token start=
                chord = u"%s start=%s" % (chord, _semi_to_note(start_semi))
            # octave=one solo se la casella è disattivata e il layout è a 8 tasti
            if (KlavierRenderer.keyboard_has_octave_key(start_semi)
                    and not cb_octave.GetValue()):
                chord = u"%s octave=one" % chord
            # middlec=<show|label|both> solo se la casella è attiva e la
            # partenza non è DO (show = puntino, label = scritta, both = entrambi)
            if (KlavierRenderer.keyboard_has_middle_c_option(start_semi)
                    and cb_midc.GetValue()):
                chord = u"%s middlec=%s" % (
                    chord, self._MidcIndexToToken(ch_midc_mode.GetSelection()))
            return u"{taste:%s}" % chord

        def _update_taste_preview(e=None):
            txt_preview.SetValue(_build_taste())
            if e is not None:
                e.Skip()
        for _c in (cb_octave, cb_upper):
            _c.Bind(wx.EVT_CHECKBOX, _update_taste_preview)
        # La casella DO centrale abilita/disabilita anche la scelta del segno
        cb_midc.Bind(wx.EVT_CHECKBOX,
                     lambda e: (_sync_octave_cb(), _update_taste_preview()))
        ch_midc_mode.Bind(wx.EVT_CHOICE, _update_taste_preview)
        ch_start.Bind(wx.EVT_CHOICE,
                      lambda e: (_sync_octave_cb(), _update_taste_preview()))
        txt_chord.Bind(wx.EVT_TEXT, _update_taste_preview)
        _update_taste_preview()

        # Nota informativa: dove viene disegnata la tastiera.
        vbox.Add(self._MakeInfoNote(
            dlg, _(u"Note: the chord keyboard is always drawn at the bottom of the page, even if you can insert the command anywhere in the editor.")),
            0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 10)

        btn_sizer = dlg.CreateButtonSizer(wx.OK | wx.CANCEL)
        vbox.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        dlg.SetSizer(vbox)
        vbox.Fit(dlg)
        dlg.CentreOnParent()

        if dlg.ShowModal() == wx.ID_OK:
            self._InsertBuiltDirective('taste', _build_taste(), u"{taste:|}")
        dlg.Destroy()

    def _IconBitmap(self, parent, svg_rel, png_rel, size=16):
        """Icona size x size: prima scelta SVG (nitida a ogni DPI), ripiego PNG.
        Restituisce wx.NullBitmap se nessuno dei due e' disponibile."""
        bmp = wx.NullBitmap
        try:
            bb = wx.BitmapBundle.FromSVGFile(glb.AddPath(svg_rel), wx.Size(size, size))
            if bb.IsOk():
                bmp = bb.GetBitmapFor(parent)
        except Exception:
            pass
        if not bmp.IsOk():
            try:
                img = wx.Image(glb.AddPath(png_rel))
                if img.IsOk():
                    if img.GetWidth() != size or img.GetHeight() != size:
                        img = img.Scale(size, size, wx.IMAGE_QUALITY_HIGH)
                    bmp = wx.Bitmap(img)
            except Exception:
                pass
        return bmp

    def _InfoIconBitmap(self, parent):
        """Icona 'i' 16x16: img/vector/info.svg, ripiego img/info.png, ultima
        risorsa l'icona di sistema. Stessa logica di _MakeInfoNote."""
        bmp = wx.NullBitmap
        try:
            bb = wx.BitmapBundle.FromSVGFile(
                glb.AddPath('img/vector/info.svg'), wx.Size(16, 16))
            if bb.IsOk():
                bmp = bb.GetBitmapFor(parent)
        except Exception:
            pass
        if not bmp.IsOk():
            try:
                img = wx.Image(glb.AddPath('img/info.png'))
                if img.IsOk():
                    if img.GetWidth() != 16 or img.GetHeight() != 16:
                        img = img.Scale(16, 16, wx.IMAGE_QUALITY_HIGH)
                    bmp = wx.Bitmap(img)
            except Exception:
                pass
        if not bmp.IsOk():
            bmp = wx.ArtProvider.GetBitmap(wx.ART_INFORMATION, wx.ART_MESSAGE_BOX, (16, 16))
        return bmp

    def _MakeInfoNote(self, parent, text, wrap=260):
        """Riga informativa: icona 'i' + testo a capo.

        Icona: prima scelta img/vector/info.svg (vettoriale, nitida a ogni DPI);
        ripiego img/info.png; ultima risorsa l'icona di sistema. Sempre 16x16.

        Restituisce un wx.BoxSizer da aggiungere al dialogo. Cosi' funziona
        uguale su Windows e Linux.
        """
        row = wx.BoxSizer(wx.HORIZONTAL)
        bmp = wx.NullBitmap
        # 1) vettoriale
        try:
            bb = wx.BitmapBundle.FromSVGFile(
                glb.AddPath('img/vector/info.svg'), wx.Size(16, 16))
            if bb.IsOk():
                bmp = bb.GetBitmapFor(parent)
        except Exception:
            pass
        # 2) ripiego PNG
        if not bmp.IsOk():
            try:
                img = wx.Image(glb.AddPath('img/info.png'))
                if img.IsOk():
                    # Icona sempre a 16x16 pixel, qualunque sia la dimensione del file.
                    if img.GetWidth() != 16 or img.GetHeight() != 16:
                        img = img.Scale(16, 16, wx.IMAGE_QUALITY_HIGH)
                    bmp = wx.Bitmap(img)
            except Exception:
                pass
        if not bmp.IsOk():
            bmp = wx.ArtProvider.GetBitmap(wx.ART_INFORMATION, wx.ART_MESSAGE_BOX, (16, 16))
        if bmp.IsOk():
            row.Add(wx.StaticBitmap(parent, -1, bmp), 0,
                    wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        lbl = wx.StaticText(parent, -1, text)
        lbl.Wrap(wrap)
        row.Add(lbl, 1, wx.ALIGN_CENTER_VERTICAL)
        return row

    def OnInsertDefine(self, evt):
        """Inserts the {define:} directive for a guitar chord diagram."""
        # Cursore dentro un {define:...} esistente: parte dal valore attuale e
        # alla conferma cambia solo quello.
        _ex = self._FindDirectiveAtCaret('define')
        d = wx.TextEntryDialog(
            self.frame,
            _("Enter chord definition (e.g. C base-fret 1 frets X 3 2 0 1 0):"),
            _("Guitar chord diagram"),
            _ex[2].strip() if _ex is not None else "",
        )
        if d.ShowModal() == wx.ID_OK:
            value = d.GetValue().strip()
            self._InsertBuiltDirective(
                'define', "{define: %s}" % value, "{define: |}")
        d.Destroy()

    def OnInsertFingering(self, evt):
        """Dialog per {fingering:} — accordo + numero dito per ogni nota."""

        # ── Notazione corrente dalle preferenze ───────────────────────
        _cur_notation = self.pref.notations[0] if self.pref.notations else None

        # Notazione italiana di riferimento (usata da KlavierRenderer)
        _it_notation = None
        for _n in self.pref.notations:
            if hasattr(_n, 'id') and ('it' in _n.id.lower() or 'italian' in _n.id.lower()):
                _it_notation = _n
                break

        # Mappa semitono → nome nota nella notazione italiana (base per KlavierRenderer)
        _IT_12 = ['Do', 'Do#', 'Re', 'Re#', 'Mi', 'Fa',
                  'Fa#', 'Sol', 'Sol#', 'La', 'La#', 'Si']

        def _semi_to_note(semi):
            """Restituisce il nome della nota (semitono 0-11) nella notazione corrente."""
            it_name = _IT_12[semi % 12]
            _n = self._NoteNameInCurrentNotation(semi)
            if _n:
                return _n
            if _cur_notation is None or _it_notation is None:
                return it_name
            try:
                return translateChord(it_name, _it_notation, _cur_notation)
            except Exception:
                return it_name

        def _chord_to_it(chord_str):
            """Converte un accordo dalla notazione corrente all'italiana per il parser."""
            if _cur_notation is None or _it_notation is None:
                return chord_str
            try:
                return translateChord(chord_str, _cur_notation, _it_notation)
            except Exception:
                return chord_str

        # Note italiane -> semitono (per il parser interno)
        _IT_SEMITONE = {
            'do': 0,  'do#': 1, 'dob': 11,
            're': 2,  're#': 3, 'reb': 1,
            'mi': 4,  'mi#': 5, 'mib': 3,
            'fa': 5,  'fa#': 6, 'fab': 4,
            'sol': 7, 'sol#': 8,'solb': 6,
            'la': 9,  'la#': 10,'lab': 8,
            'si': 11, 'si#': 0, 'sib': 10,
        }
        _CHORD_INTERVALS = [
            ('maj7', [0,4,7,11]), ('maj', [0,4,7]),
            ('m7b5', [0,3,6,10]), ('m7',  [0,3,7,10]),
            ('min',  [0,3,7]),    ('m',   [0,3,7]),
            ('dim7', [0,3,6,9]), ('dim',  [0,3,6]),
            ('aug',  [0,4,8]),   ('sus4', [0,5,7]),
            ('sus2', [0,2,7]),   ('7',    [0,4,7,10]),
            ('5',    [0,7]),     ('-',    [0,3,7]),
            ('',     [0,4,7]),
        ]

        def chord_semitones(chord_str):
            """
            Parsa chord_str nella notazione corrente, restituisce i nomi delle
            note dell'accordo nella notazione corrente (per la griglia dita).
            """
            # Normalizza verso italiano per il parser
            it_chord = _chord_to_it(chord_str.strip())
            sl = it_chord.lower()
            root = None; rest = ''
            for name, semi in sorted(_IT_SEMITONE.items(), key=lambda x: -len(x[0])):
                if sl.startswith(name):
                    root = semi; rest = it_chord[len(name):]; break
            if root is None:
                return []
            rest = rest.split('/')[0].strip()
            ivs = [0, 4, 7]
            for suffix, intervals in _CHORD_INTERVALS:
                if rest.lower().startswith(suffix.lower()):
                    ivs = intervals; break
            # Restituisce coppie (nome_nota, semitono 0-11) nell'ordine
            # dell'accordo (fondamentale, terza, quinta...). Il semitono serve
            # per l'eventuale ordinamento "come sulla tastiera".
            return [(_semi_to_note((root + i) % 12), (root + i) % 12)
                    for i in ivs]

        # ── Costruisce il dialog ──────────────────────────────────────
        dlg = wx.Dialog(self.frame, title=_(u"First chord fingering"),
                        style=wx.DEFAULT_DIALOG_STYLE)
        vbox = wx.BoxSizer(wx.VERTICAL)

        # Campo accordo
        hbox_chord = wx.BoxSizer(wx.HORIZONTAL)
        hbox_chord.Add(wx.StaticText(dlg, -1, _(u"Chord:")),
                       0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        txt_chord = wx.TextCtrl(dlg, -1, u"", size=(120, -1))
        hbox_chord.Add(txt_chord, 0)
        vbox.Add(hbox_chord, 0, wx.ALL, 10)

        # Casella: inserisce il nome dell'accordo sempre in maiuscolo (attiva
        # di default). Riguarda solo il nome dell'accordo; i token hand=,
        # start=, N=nota restano invariati.
        cb_upper = wx.CheckBox(dlg, -1, _(u"Uppercase chord"))
        cb_upper.SetValue(True)
        vbox.Add(cb_upper, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Modalita' "solo note": nessun accordo da digitare; si scelgono
        # direttamente le note (e, se si vuole, il dito) fra le 12 dell'ottava.
        # Serve per ricordarsi come impostare la mano senza passare da un accordo.
        cb_notes = wx.CheckBox(dlg, -1, _(u"Notes only (no chord)"))
        cb_notes.SetToolTip(_(u"Pick the notes directly instead of typing a chord. "
                              u"\u25cf = dot only, key not coloured."))
        vbox.Add(cb_notes, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Mano destra / sinistra
        hbox_hand = wx.BoxSizer(wx.HORIZONTAL)
        hbox_hand.Add(wx.StaticText(dlg, -1, _(u"Hand:")),
                      0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        rb_right = wx.RadioButton(dlg, -1, _(u"Right"), style=wx.RB_GROUP)
        rb_left  = wx.RadioButton(dlg, -1, _(u"Left"))
        rb_right.SetValue(True)
        hbox_hand.Add(rb_right, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)
        hbox_hand.Add(rb_left,  0, wx.ALIGN_CENTER_VERTICAL)
        vbox.Add(hbox_hand, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # ── Nota di partenza della tastiera ───────────────────────────
        # DO = comportamento standard (mostra tutti e 5 i tasti neri, come
        # anche FA). Le altre note mostrano 4 neri: la finestra di 7 tasti
        # bianchi taglia un tasto nero, e un'eventuale nota dell'accordo su
        # quel tasto non potrà essere evidenziata.
        _WHITE_SEMIS = [0, 2, 4, 5, 7, 9, 11]   # DO RE MI FA SOL LA SI
        hbox_start = wx.BoxSizer(wx.HORIZONTAL)
        hbox_start.Add(wx.StaticText(dlg, -1, _(u"Start note:")),
                       0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        ch_start = wx.Choice(dlg, -1,
                             choices=[_semi_to_note(s) for s in _WHITE_SEMIS])
        ch_start.SetSelection(0)   # DO
        hbox_start.Add(ch_start, 0, wx.ALIGN_CENTER_VERTICAL)
        vbox.Add(hbox_start, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Casella: nelle tastiere a 8 tasti la nota iniziale è a entrambe le
        # estremità. Attiva (default) = evidenzia su entrambe le ottave;
        # disattiva = solo quella di sinistra. Ha effetto solo con 8 tasti.
        cb_octave = wx.CheckBox(
            dlg, -1, _(u"Highlight note on both octaves"))
        cb_octave.SetValue(True)
        vbox.Add(cb_octave, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Casella: mostra un puntino sul DO centrale. Disattivata di default;
        # abilitata solo se la partenza è diversa da DO.
        # Il nome del DO segue la notazione scelta nelle opzioni (Do, C, ...)
        _c_name = _semi_to_note(0)
        cb_midc = wx.CheckBox(dlg, -1, _(u"Show middle %s") % _c_name)
        cb_midc.SetValue(False)
        cb_midc.SetToolTip(_(u"Marks the middle %s key. "
                             u"Available when the start note is not %s.")
                           % (_c_name, _c_name))
        # Selettore del colore del puntino (preferenza globale); l'anteprima
        # tastiera del dialogo si aggiorna subito (_refresh_kbd è definita più sotto).
        def _on_midc_colour(colour):
            self._SetKlavierMiddleCColour(colour)
            _refresh_kbd()
        pk_midc = self._MakeColourSwatch(
            dlg, self._getKlavierMiddleCColour(), _on_midc_colour,
            _(u"Colour of the middle %s mark.") % _c_name)
        hbox_midc = wx.BoxSizer(wx.HORIZONTAL)
        hbox_midc.Add(cb_midc, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        hbox_midc.Add(pk_midc, 0, wx.ALIGN_CENTER_VERTICAL)
        vbox.Add(hbox_midc, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Come segnare il DO centrale: puntino, scritta o entrambi (attiva solo
        # se la casella sopra e' spuntata e la partenza non e' DO).
        lbl_midc_mode = wx.StaticText(dlg, -1, _(u"Mark style:"))
        ch_midc_mode = self._MakeMiddleCModeChoice(dlg)
        hbox_midc_mode = wx.BoxSizer(wx.HORIZONTAL)
        hbox_midc_mode.Add(lbl_midc_mode, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        hbox_midc_mode.Add(ch_midc_mode, 0, wx.ALIGN_CENTER_VERTICAL)
        vbox.Add(hbox_midc_mode, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Istruzione
        lbl_info = wx.StaticText(
            dlg, -1,
            _(u"Assign a finger number to each note of the chord.\n"
              u"(1=thumb  2=index  3=middle  4=ring  5=little)\n"
              u"Leave '\u2014' for fingers not used."))
        vbox.Add(lbl_info, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Casella: ordina le note come appaiono sulla tastiera (da sinistra a
        # destra, cioè per semitono crescente Do, Do#, Re ... Si). Attiva di
        # default. Quando è disattivata, le note seguono l'ordine dell'accordo
        # (fondamentale, terza, quinta...).
        cb_order = wx.CheckBox(
            dlg, -1, _(u"Order notes as on the keyboard (left to right)"))
        cb_order.SetValue(True)
        vbox.Add(cb_order, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Pannello contenitore per la griglia — viene ricostruita dinamicamente
        grid_panel = wx.Panel(dlg, -1)
        grid_panel.SetSizer(wx.BoxSizer(wx.VERTICAL))   # sizer vuoto iniziale
        vbox.Add(grid_panel, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Anteprima direttiva
        vbox.Add(wx.StaticLine(dlg), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        vbox.Add(wx.StaticText(dlg, -1, _(u"Directive preview:")),
                 0, wx.LEFT | wx.TOP, 10)
        txt_preview = self._MakePreviewField(dlg, u"{fingering: }")
        vbox.Add(txt_preview, 0, wx.EXPAND | wx.ALL, 10)

        # ── Checkbox anteprima tastiera ───────────────────────────────
        cb_kbd = wx.CheckBox(dlg, -1, _(u"Show keyboard preview"))
        vbox.Add(cb_kbd, 0, wx.LEFT | wx.BOTTOM, 10)

        # Pannello di anteprima tastiera (visibile solo se checkbox attiva)
        _KBD_WHITE_W = 18
        _KBD_W       = _KBD_WHITE_W * 7   # 126 px
        _KBD_H       = 50
        _LABEL_H     = 34   # spazio per due righe: mano (riga 1) + nome accordo (riga 2)
        _PANEL_W     = _KBD_W + 40
        _PANEL_H     = _LABEL_H + _KBD_H + 10

        kbd_panel = wx.Panel(dlg, -1, size=(_PANEL_W, _PANEL_H))
        kbd_panel.SetBackgroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW))
        kbd_panel.Show(False)
        vbox.Add(kbd_panel, 0, wx.LEFT | wx.BOTTOM, 10)

        def _draw_kbd_preview(event=None):
            """Ridisegna il mini-pannello tastiera con la diteggiatura attuale."""
            dc = wx.PaintDC(kbd_panel) if event is not None else wx.ClientDC(kbd_panel)
            dc.Clear()

            chord = txt_chord.GetValue().strip()
            if not chord and not _notes_mode():
                return

            # Ricava semitoni accordo e finger_map dalla direttiva corrente
            directive_text = txt_preview.GetValue()
            # Estrae la parte interna di {fingering: ...}
            import re as _re
            m = _re.match(r'\{fingering:\s*(.*)\}', directive_text)
            inner = m.group(1).strip() if m else chord
            chord_name, finger_map, _hand = KlavierRenderer.parse_fingering(inner)
            if chord_name is None:
                chord_name = chord
                finger_map = {}

            # Nota di partenza dalla direttiva (None -> DO)
            start_semi = KlavierRenderer.parse_start_note(inner)
            if start_semi is None:
                start_semi = 0

            # Evidenziazione ottava doppia dalla direttiva (None -> entrambe)
            oct_both = KlavierRenderer.parse_octave_both(inner)
            if oct_both is None:
                oct_both = True

            # DO centrale dalla direttiva: 'dot' | 'label' | 'both'
            # (token assente o 'hide' -> False, nascosto)
            show_midc = KlavierRenderer.parse_middle_c_mode(inner) or False

            if chord_name == KlavierRenderer.NOTES_ONLY_TOKEN:
                chord_name = u""
                # i tasti con il puntino (0) non si colorano
                keys = [k for k, f in finger_map.items() if f != 0]
            else:
                keys = KlavierRenderer.get_chord_keys(chord_name)
            if keys is None:
                return

            ox = 14   # offset x

            # Larghezza reale della tastiera disegnata da draw_keyboard: con
            # partenza != DO/FA i tasti bianchi diventano 8 e la larghezza si
            # arrotonda a un valore < _KBD_W. Le etichette vanno centrate su
            # QUESTA larghezza, non su _KBD_W, altrimenti con 8 tasti risultano
            # spostate rispetto alla tastiera.
            _n_white = 8 if KlavierRenderer.keyboard_has_octave_key(start_semi) else 7
            _kbd_w_real = (_KBD_W // _n_white) * _n_white

            # ── Etichetta mano (riga 1, in alto) ─────────────────────
            hand_font = wx.Font(
                8, wx.FONTFAMILY_DEFAULT,
                wx.FONTSTYLE_ITALIC, wx.FONTWEIGHT_NORMAL)
            dc.SetFont(hand_font)
            dc.SetTextForeground(wx.Colour(80, 80, 80))
            hand_str = _(u"Right hand") if rb_right.GetValue() else _(u"Left hand")
            hw, hh = dc.GetTextExtent(hand_str)
            dc.DrawText(hand_str, ox + (_kbd_w_real - hw) // 2, 2)

            # ── Etichetta accordo in grassetto (riga 2) ───────────────
            label_font = wx.Font(
                8, wx.FONTFAMILY_DEFAULT,
                wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
            dc.SetFont(label_font)
            cw, ch = dc.GetTextExtent(chord_name or u"A")
            if not chord_name:
                cw = 0
            dc.SetTextForeground(wx.BLACK)
            dc.DrawText(chord_name, ox + (_kbd_w_real - cw) // 2, 2 + hh + 2)

            # ── Tastiera sotto le due etichette ───────────────────────
            # Le etichette (mano + accordo) sono già disegnate qui sopra: si
            # passa chord_name="" a draw_keyboard perché altrimenti ridisegna
            # il nome dell'accordo per conto suo, centrato sulla larghezza
            # interna della tastiera. Con start != DO le due larghezze non
            # coincidono e le due scritte si sovrappongono sfalsate.
            oy = 2 + hh + 2 + ch + 4   # mano + accordo + gap
            highlight_color  = self._getKlavierHighlightColour()
            finger_num_color = self._getFingerNumColour()
            KlavierRenderer.draw_keyboard(
                dc, ox, oy, _KBD_W, _KBD_H,
                u"", keys, label_font,
                highlight_color, finger_map=finger_map,
                finger_num_color=finger_num_color,
                hand=None,
                start_note=start_semi,
                highlight_octave_both=oct_both,
                show_middle_c=show_midc,
            )

        kbd_panel.Bind(wx.EVT_PAINT, _draw_kbd_preview)

        def _refresh_kbd(e=None):
            if kbd_panel.IsShown():
                kbd_panel.Refresh()

        def _on_cb_kbd(e=None):
            kbd_panel.Show(cb_kbd.GetValue())
            vbox.Layout()
            vbox.Fit(dlg)
            if cb_kbd.GetValue():
                kbd_panel.Refresh()

        cb_kbd.Bind(wx.EVT_CHECKBOX, _on_cb_kbd)

        # Nota informativa: dove viene disegnata la tastiera.
        vbox.Add(self._MakeInfoNote(
            dlg, _(u"Note: the chord keyboard is always drawn at the bottom of the page, even if you can insert the command anywhere in the editor."),
            wrap=300),
            0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 10)

        btn_sizer = dlg.CreateButtonSizer(wx.OK | wx.CANCEL)
        vbox.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        dlg.SetSizer(vbox)

        # ── Stato dinamico ────────────────────────────────────────────
        finger_choices = [u"\u2014", u"1", u"2", u"3", u"4", u"5"]
        # In modalita' "solo note" c'e' in piu' \u25cf = solo puntino, tasto non colorato
        notes_choices  = [u"\u2014", u"\u25cf", u"1", u"2", u"3", u"4", u"5"]
        current_notes  = []   # note attuali
        note_rows      = []   # (StaticText, Choice) correnti

        def _notes_mode():
            return cb_notes.GetValue()

        def _sel_to_finger(sel):
            """Indice del Choice -> numero dito (0 = senza dito, None = non usata)."""
            if _notes_mode():
                if sel <= 0:
                    return None
                return 0 if sel == 1 else sel - 1
            return sel if sel > 0 else None

        def _finger_to_sel(n):
            """Numero dito -> indice del Choice."""
            if _notes_mode():
                return 1 if n == 0 else n + 1
            return n

        def _build():
            if _notes_mode():
                chord = KlavierRenderer.NOTES_ONLY_TOKEN
                if not any(c.GetSelection() > 0 for _l, c in note_rows):
                    return u"{fingering: }"
            else:
                chord = txt_chord.GetValue().strip()
                if not chord:
                    return u"{fingering: }"
                if cb_upper.GetValue():
                    chord = _chord_upper(chord)
            hand = u"R" if rb_right.GetValue() else u"L"
            parts = [chord, u"hand=%s" % hand]
            # Nota di partenza: aggiunta solo se diversa da DO
            start_sel = ch_start.GetSelection()
            start_semi = _WHITE_SEMIS[start_sel]
            if start_sel > 0:
                parts.append(u"start=%s" % _semi_to_note(start_semi))
            # octave=one solo se casella disattivata e layout a 8 tasti
            if (KlavierRenderer.keyboard_has_octave_key(start_semi)
                    and not cb_octave.GetValue()):
                parts.append(u"octave=one")
            # middlec=<show|label|both> solo se casella attiva e partenza
            # diversa da DO (show = puntino, label = scritta, both = entrambi)
            if (KlavierRenderer.keyboard_has_middle_c_option(start_semi)
                    and cb_midc.GetValue()):
                parts.append(u"middlec=%s" % self._MidcIndexToToken(
                    ch_midc_mode.GetSelection()))
            for i, (lbl, ch) in enumerate(note_rows):
                f = _sel_to_finger(ch.GetSelection())
                if f is not None:
                    parts.append(u"%d=%s" % (f, current_notes[i]))
            inner = u" ".join(parts)
            # Se la casella "Ordina come sulla tastiera" è attiva, ordina i
            # token dito=nota per posizione sulla tastiera (da sinistra a
            # destra, partendo da start) anche nel testo della direttiva, non
            # solo nella griglia. Con la casella disattivata resta l'ordine
            # dell'accordo (fondamentale, terza, quinta...).
            if cb_order.GetValue():
                inner = KlavierRenderer.order_fingering_directive(inner)
            return u"{fingering: %s}" % inner

        def _update_preview(e=None):
            txt_preview.SetValue(_build())
            _refresh_kbd()

        def _rebuild_grid(notes):
            """Distrugge e ricrea la griglia nel grid_panel con le note date.

            Conserva la diteggiatura già scelta per le note che restano: così
            il semplice cambio d'ordine (o una piccola modifica dell'accordo)
            non azzera i numeri delle dita già impostati.
            """
            # Salva le selezioni correnti per nome-nota, prima di distruggere.
            prev_sel = {lbl.GetLabel(): ch.GetSelection()
                        for lbl, ch in note_rows}
            note_rows.clear()
            # Rimuovi tutti i figli esistenti
            for child in grid_panel.GetChildren():
                child.Destroy()

            if not notes:
                grid_panel.GetSizer().Layout()
                return

            # FlexGridSizer: 2 colonne, righe variabili
            # In modalita' "solo note" le 12 note stanno su due coppie di colonne
            _pairs = 2 if _notes_mode() else 1
            fgs = wx.FlexGridSizer(cols=2 * _pairs, vgap=6, hgap=12)
            for _k in range(_pairs):
                fgs.Add(wx.StaticText(grid_panel, -1, _(u"Note")),
                        0, wx.ALIGN_CENTER)
                fgs.Add(wx.StaticText(grid_panel, -1, _(u"Finger")),
                        0, wx.ALIGN_CENTER)
            _choices = notes_choices if _notes_mode() else finger_choices
            for note in notes:
                lbl = wx.StaticText(grid_panel, -1, note)
                ch  = wx.Choice(grid_panel, -1, choices=_choices)
                ch.SetSelection(prev_sel.get(note, 0))
                ch.Bind(wx.EVT_CHOICE, _update_preview)
                note_rows.append((lbl, ch))

            # Il FlexGridSizer riempie per righe. Con due coppie di colonne le
            # note vanno disposte per COLONNE (DO..FA a sinistra, FA#..SI a
            # destra), altrimenti si leggono a zig-zag (DO, DO#, RE, RE#...).
            # note_rows resta nell'ordine delle note: cambia solo il posto
            # in cui i controlli vengono aggiunti al sizer.
            if _pairs == 2:
                _half = (len(note_rows) + 1) // 2
                _order = []
                for _r in range(_half):
                    _order.append(note_rows[_r])
                    _order.append(note_rows[_r + _half]
                                  if _r + _half < len(note_rows) else None)
            else:
                _order = list(note_rows)
            for _item in _order:
                if _item is None:
                    fgs.AddSpacer(0)
                    fgs.AddSpacer(0)
                    continue
                fgs.Add(_item[0], 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 4)
                fgs.Add(_item[1], 0, wx.ALIGN_CENTER_VERTICAL)

            # Sostituisce il sizer del panel
            grid_panel.SetSizer(fgs)
            fgs.Layout()

        def _on_chord_change(e=None):
            chord = txt_chord.GetValue().strip()
            if _notes_mode():
                pairs = [(_semi_to_note(s), s) for s in range(12)]
            else:
                pairs = chord_semitones(chord) if chord else []  # [(nome, semitono)]
            # Se la casella è attiva, ordina come sulla tastiera da sinistra a
            # destra. L'ordine visivo dipende dalla nota di partenza: la prima
            # a sinistra è quella iniziale, quindi si ordina per distanza da
            # essa, cioè (semitono - partenza) mod 12.
            if cb_order.GetValue() or _notes_mode():
                start_semi = _WHITE_SEMIS[ch_start.GetSelection()]
                pairs = sorted(pairs, key=lambda p: (p[1] - start_semi) % 12)
            notes = [name for name, _semi in pairs]
            current_notes.clear()
            current_notes.extend(notes)
            _rebuild_grid(notes)
            # Ricalcola il layout dell'intero dialog
            vbox.Layout()
            vbox.Fit(dlg)
            _update_preview()

        txt_chord.Bind(wx.EVT_TEXT, _on_chord_change)
        rb_right.Bind(wx.EVT_RADIOBUTTON, lambda e: (_update_preview(), _refresh_kbd()))
        rb_left.Bind(wx.EVT_RADIOBUTTON,  lambda e: (_update_preview(), _refresh_kbd()))

        def _on_start_change(e=None):
            # La casella "entrambe le ottave" ha effetto solo con 8 tasti
            has8 = KlavierRenderer.keyboard_has_octave_key(
                _WHITE_SEMIS[ch_start.GetSelection()])
            cb_octave.Enable(has8)
            # La casella "DO centrale" ha senso solo se la partenza non è DO
            _midc_ok = KlavierRenderer.keyboard_has_middle_c_option(
                _WHITE_SEMIS[ch_start.GetSelection()])
            cb_midc.Enable(_midc_ok)
            pk_midc.SetSwatchEnabled(_midc_ok)
            _mode_ok = _midc_ok and cb_midc.GetValue()
            lbl_midc_mode.Enable(_mode_ok)
            ch_midc_mode.Enable(_mode_ok)
            # Cambiando la partenza cambia anche l'ordine "come sulla tastiera":
            # ricostruisce la griglia (conserva le dita già scelte) e l'anteprima.
            _on_chord_change()

        _on_start_change()   # stato iniziale della casella
        ch_start.Bind(wx.EVT_CHOICE, _on_start_change)
        cb_octave.Bind(wx.EVT_CHECKBOX, lambda e: (_update_preview(), _refresh_kbd()))
        # La casella DO centrale abilita/disabilita anche la scelta del segno
        def _on_midc_toggle(e=None):
            _ok = cb_midc.IsEnabled() and cb_midc.GetValue()
            lbl_midc_mode.Enable(_ok)
            ch_midc_mode.Enable(_ok)
            _update_preview()
            _refresh_kbd()
        cb_midc.Bind(wx.EVT_CHECKBOX, _on_midc_toggle)
        ch_midc_mode.Bind(wx.EVT_CHOICE,
                          lambda e: (_update_preview(), _refresh_kbd()))
        cb_upper.Bind(wx.EVT_CHECKBOX, lambda e: (_update_preview(), _refresh_kbd()))
        # Cambiare l'ordinamento ricostruisce la griglia mantenendo le dita già scelte
        cb_order.Bind(wx.EVT_CHECKBOX, _on_chord_change)

        def _on_notes_toggle(e=None):
            notes = _notes_mode()
            txt_chord.Enable(not notes)
            cb_upper.Enable(not notes)
            note_rows.clear()   # le selezioni dei due modi non sono compatibili
            _on_chord_change()
        cb_notes.Bind(wx.EVT_CHECKBOX, _on_notes_toggle)

        # Cursore dentro un {fingering:...} esistente: i controlli riflettono
        # il testo attuale (accordo, mano, partenza, ottave, DO centrale, dita).
        _ex = self._ReadKeyboardDirectiveAtCaret('fingering')
        if _ex is not None:
            _chord = _ex['chord']
            _start_semi = _ex['start'] if _ex['start'] in _WHITE_SEMIS else 0
            _fingers = _ex['fingers']

            if _ex['hand'] == 'L':
                rb_left.SetValue(True)
            else:
                rb_right.SetValue(True)
            ch_start.SetSelection(_WHITE_SEMIS.index(_start_semi))
            cb_octave.SetValue(_ex['oct_both'] is not False)
            cb_midc.SetValue(bool(_ex['midc']))
            ch_midc_mode.SetSelection(self._MidcModeToIndex(_ex.get('midc_mode')))
            # Maiuscolo spuntato solo se l'accordo è già tutto maiuscolo
            cb_upper.SetValue(_is_chord_upper(_chord))
            # "Ordina come sulla tastiera" spuntato solo se le dita nel testo
            # sono già in quell'ordine (altrimenti OK le riordinerebbe).
            _semis = list(_fingers.keys())   # ordine di comparsa nel testo
            cb_order.SetValue(
                _semis == sorted(_semis, key=lambda s: (s - _start_semi) % 12))
            _on_start_change()   # aggiorna abilitazione caselle e griglia

            # L'accordo ricostruisce la griglia note/dita (_on_chord_change)...
            if _chord == KlavierRenderer.NOTES_ONLY_TOKEN:
                cb_notes.SetValue(True)
                _on_notes_toggle()
                _name_to_semi = {_semi_to_note(_s): _s for _s in range(12)}
            else:
                txt_chord.SetValue(_chord)
                _name_to_semi = dict(chord_semitones(_chord))
            # ...e poi vi si rimettono i numeri delle dita scritti nel testo.
            for (_lbl, _ch), _note in zip(note_rows, current_notes):
                _n = _fingers.get(_name_to_semi.get(_note))
                if _n is not None and 0 <= _n <= 5:
                    _ch.SetSelection(_finger_to_sel(_n))
            _update_preview()

        vbox.Fit(dlg)
        dlg.CentreOnParent()

        if dlg.ShowModal() == wx.ID_OK:
            self._InsertBuiltDirective('fingering', _build(), u"{fingering: |}")
        dlg.Destroy()

    def OnImportFromPdf(self, evt):
        """Import text from a PDF file (selectable text only, no OCR)."""
        try:
            from pypdf import PdfReader
        except ImportError:
            wx.MessageBox(
                _("The pypdf library is not installed.\nInstall with:  pip install pypdf"),
                _("pypdf not found"),
                wx.OK | wx.ICON_ERROR,
                self.frame,
            )
            return

        with wx.FileDialog(
            self.frame,
            _("Import text from PDF"),
            wildcard=_("PDF files (*.pdf)|*.pdf"),
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        ) as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return
            path = dlg.GetPath()

        try:
            reader = PdfReader(path)
            pages = [page.extract_text() or "" for page in reader.pages]
            text = "\n".join(pages).strip()
        except Exception as e:
            wx.MessageBox(
                _("Error reading the PDF:\n%s") % str(e),
                _("Import error"),
                wx.OK | wx.ICON_ERROR,
                self.frame,
            )
            return

        if not text:
            wx.MessageBox(
                _("The PDF contains no extractable text.\nIt may be a scanned (image-only) PDF."),
                _("No text found"),
                wx.OK | wx.ICON_WARNING,
                self.frame,
            )
            return

        if not self.AskSaveModified():
            return

        self.document = ''
        self.text.AutoChangeMode(True)
        self.text.New()
        self.text.SetText(text)
        self.text.AutoChangeMode(False)
        self.SetModified()

    def OnInsertImage(self, evt):
        """Dialog per inserire {image: ...} con selezione file e parametri."""
        doc = getattr(self, 'document', '') or ''
        default_dir = os.path.dirname(os.path.abspath(doc)) if doc else ''
        # Estensione del file documento corrente (dalle preferenze)
        doc_ext = getattr(getattr(self, 'pref', None), 'defaultExtension', None) or 'crd'''

        d = wx.Dialog(self.frame, title=_("Insert image"), style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        vbox = wx.BoxSizer(wx.VERTICAL)

        # --- File ---
        vbox.Add(wx.StaticText(d, -1, _("Image file:")), 0, wx.LEFT | wx.TOP, 8)
        hbox_file = wx.BoxSizer(wx.HORIZONTAL)
        txt_path = wx.TextCtrl(d, -1, "", size=(300, -1))
        btn_browse = wx.Button(d, -1, _("Browse..."))
        hbox_file.Add(txt_path, 1, wx.EXPAND | wx.RIGHT, 4)
        hbox_file.Add(btn_browse, 0)
        vbox.Add(hbox_file, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # Riga informativa: tipo di immagine caricata (raster / vettoriale).
        # Visibile solo quando il percorso indica un file immagine valido.
        hbox_kind = wx.BoxSizer(wx.HORIZONTAL)
        ico_kind = wx.StaticBitmap(d, -1, self._InfoIconBitmap(d))
        lbl_kind = wx.StaticText(d, -1, "")
        hbox_kind.Add(ico_kind, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        hbox_kind.Add(lbl_kind, 1, wx.ALIGN_CENTER_VERTICAL)
        # Apre la cartella dell'immagine caricata (disabilitato senza immagine)
        btn_open_dir = wx.Button(d, -1, _("Open folder"))
        btn_open_dir.SetToolTip(_("Open the folder containing the image"))
        _fbmp = self._IconBitmap(d, 'img/vector/folder_photo.svg', 'img/folder_photo.png')
        if _fbmp.IsOk():
            btn_open_dir.SetBitmap(_fbmp)
            btn_open_dir.SetBitmapPosition(wx.LEFT)   # icona a sinistra del testo
            btn_open_dir.SetBitmapMargins(4, 0)
        btn_open_dir.Enable(False)
        hbox_kind.Add(btn_open_dir, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 6)
        cur_img = {'path': None}
        hbox_kind.SetMinSize((-1, 20))     # altezza fissa: il dialogo non "salta"
        ico_kind.Hide()
        vbox.Add(hbox_kind, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        # Percorso assoluto dell'immagine caricata (accorciato al centro se
        # lungo; il suggerimento al passaggio del mouse mostra quello intero).
        lbl_abs = wx.StaticText(d, -1, "", style=wx.ST_ELLIPSIZE_MIDDLE)
        lbl_abs.SetMinSize((-1, lbl_abs.GetCharHeight() + 4))
        vbox.Add(lbl_abs, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # --- Dimensioni ---
        gb = wx.GridBagSizer(4, 8)

        # Width — SpinCtrlDouble: solo interi (step=1), vuoto = non specificato
        gb.Add(wx.StaticText(d, -1, _("Width:")), pos=(0, 0), flag=wx.ALIGN_CENTER_VERTICAL)
        txt_w = wx.SpinCtrlDouble(d, -1, "", min=0, max=9999, inc=1,
                                  size=_spin_size(70), style=wx.SP_ARROW_KEYS)
        txt_w.SetDigits(0)
        txt_w.SetValue(0)
        gb.Add(txt_w, pos=(0, 1), flag=wx.EXPAND)
        ch_w_unit = wx.Choice(d, -1, choices=["pt", "%"])
        ch_w_unit.SetSelection(0)   # default: pt
        gb.Add(ch_w_unit, pos=(0, 2), flag=wx.ALIGN_CENTER_VERTICAL)

        # Height — SpinCtrlDouble: solo interi
        gb.Add(wx.StaticText(d, -1, _("Height:")), pos=(1, 0), flag=wx.ALIGN_CENTER_VERTICAL)
        txt_h = wx.SpinCtrlDouble(d, -1, "", min=0, max=9999, inc=1,
                                  size=_spin_size(70), style=wx.SP_ARROW_KEYS)
        txt_h.SetDigits(0)
        txt_h.SetValue(0)
        gb.Add(txt_h, pos=(1, 1), flag=wx.EXPAND)
        ch_h_unit = wx.Choice(d, -1, choices=["pt", "%"])
        ch_h_unit.SetSelection(0)   # default: pt
        gb.Add(ch_h_unit, pos=(1, 2), flag=wx.ALIGN_CENTER_VERTICAL)

        # Scale — SpinCtrlDouble: valori decimali 1–500, step 1
        gb.Add(wx.StaticText(d, -1, _("Scale:")), pos=(2, 0), flag=wx.ALIGN_CENTER_VERTICAL)
        txt_scale = wx.SpinCtrlDouble(d, -1, "", min=1, max=500, inc=1,
                                      size=_spin_size(70), style=wx.SP_ARROW_KEYS)
        txt_scale.SetDigits(1)
        txt_scale.SetValue(100)
        gb.Add(txt_scale, pos=(2, 1), flag=wx.EXPAND)
        gb.Add(wx.StaticText(d, -1, "%"), pos=(2, 2), flag=wx.ALIGN_CENTER_VERTICAL)

        vbox.Add(gb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # --- Allineamento ---
        hbox_align = wx.BoxSizer(wx.HORIZONTAL)
        hbox_align.Add(wx.StaticText(d, -1, _("Align:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        rb_left   = wx.RadioButton(d, -1, _("Left"),   style=wx.RB_GROUP)
        rb_center = wx.RadioButton(d, -1, _("Center"))
        rb_right  = wx.RadioButton(d, -1, _("Right"))
        rb_center.SetValue(True)
        hbox_align.Add(rb_left,   0, wx.RIGHT, 8)
        hbox_align.Add(rb_center, 0, wx.RIGHT, 8)
        hbox_align.Add(rb_right,  0)
        vbox.Add(hbox_align, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # --- Bordo ---
        hbox_border = wx.BoxSizer(wx.HORIZONTAL)
        cb_border = wx.CheckBox(d, -1, _("Border (pt):"))
        txt_border = wx.SpinCtrlDouble(d, -1, "", min=0, max=50, inc=0.5,
                                       size=_spin_size(60), style=wx.SP_ARROW_KEYS)
        txt_border.SetDigits(1)
        txt_border.SetValue(1)
        txt_border.Enable(False)
        hbox_border.Add(cb_border, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        hbox_border.Add(txt_border, 0)
        vbox.Add(hbox_border, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # --- Incorpora nel file ---
        vbox.Add(wx.StaticLine(d), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        cb_embed = wx.CheckBox(d, -1, _("Embed image in file (base64, no external dependency)"))
        cb_embed.SetToolTip(
            _("If checked, the image data is encoded in base64 and stored directly "
              "inside the .crd file. The song becomes self-contained but the file "
              "size grows. If unchecked, only the file path is stored (link)."
            ).replace(".crd", ".%s" % doc_ext))
        vbox.Add(cb_embed, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
        lbl_embed_warn = wx.StaticText(d, -1, "")
        # Patch tema scuro: l'arancione scuro (160,100,0) e' illeggibile sui
        # temi scuri (Debian/KDE Breeze Dark). Scegliamo la tinta in base alla
        # luminosita' dello sfondo effettivo del dialogo.
        _bg = d.GetBackgroundColour()
        _luma = (_bg.Red() * 299 + _bg.Green() * 587 + _bg.Blue() * 114) / 1000.0
        lbl_embed_warn.SetForegroundColour(
            wx.Colour(255, 183, 77) if _luma < 128 else wx.Colour(160, 100, 0))
        vbox.Add(lbl_embed_warn, 0, wx.LEFT | wx.BOTTOM, 8)

        # --- Anteprima direttiva ---
        vbox.Add(wx.StaticLine(d), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        vbox.Add(wx.StaticText(d, -1, _("Directive preview:")), 0, wx.LEFT | wx.TOP, 8)
        txt_preview = self._MakePreviewField(d, "{image: }")
        vbox.Add(txt_preview, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        btn_sizer = d.CreateButtonSizer(wx.OK | wx.CANCEL)
        vbox.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        d.SetSizer(vbox)
        vbox.Fit(d)
        # Il dialogo e' ridimensionabile: impedisce di rimpicciolirlo al punto
        # da tagliare gli spin control e i pulsanti (evidente su wxGTK).
        d.SetMinSize(d.GetSize())

        # --- Funzione aggiornamento anteprima ---
        def _build_options():
            """Restituisce la lista delle opzioni (width, height, scale, align, border)
            come lista di stringhe, indipendentemente dal path/token dell'immagine.
            Condivisa tra anteprima e inserimento finale."""
            opts = []
            w = int(txt_w.GetValue())
            if w > 0:
                unit = ch_w_unit.GetStringSelection()
                opts.append("width=%d%s" % (w, "%" if unit == "%" else ""))
            h = int(txt_h.GetValue())
            if h > 0:
                unit = ch_h_unit.GetStringSelection()
                opts.append("height=%d%s" % (h, "%" if unit == "%" else ""))
            sc = txt_scale.GetValue()
            if sc != 100.0:
                opts.append("scale=%g%%" % sc)
            if rb_left.GetValue():
                opts.append("align=left")
            elif rb_right.GetValue():
                opts.append("align=right")
            # center è il default, non serve scriverlo
            if cb_border.GetValue():
                bv = txt_border.GetValue()
                opts.append("border=%g" % bv if bv != 1.0 else "border")
            return opts

        emb = {'data': None}   # data: URI originale se si modifica un'immagine incorporata

        def _build_directive(for_insert=False):
            """Costruisce la stringa della direttiva {image: ...}.

            Se for_insert=True e la checkbox 'incorpora' è attiva, il file viene
            letto, codificato in base64 e incorporato direttamente come data: URI.
            Altrimenti viene usato il percorso (relativo se nella stessa cartella).
            """
            path = txt_path.GetValue().strip()
            if not path:
                if emb['data']:
                    # Modifica di un'immagine gia' incorporata: si conserva il
                    # dato base64 originale, cambiano solo le opzioni.
                    _tok = emb['data'] if for_insert else "data:<embedded>"
                    return "{image: %s}" % " ".join([_tok] + _build_options())
                return "{image: }"

            embed = cb_embed.GetValue()

            # Risolve il path relativo rispetto alla cartella del documento,
            # così os.path.isfile() funziona anche quando path è solo il basename
            # (es. 'intro.png') e la working dir del processo è diversa.
            abs_path = (path if os.path.isabs(path)
                        else os.path.join(default_dir, path) if default_dir
                        else path)

            if for_insert and embed and os.path.isfile(abs_path):
                # ── Incorpora come data: URI base64 ──────────────────────
                import base64, mimetypes
                mime = mimetypes.guess_type(abs_path)[0] or "image/png"
                with open(abs_path, "rb") as _f:
                    b64 = base64.b64encode(_f.read()).decode("ascii")
                path_token = "data:%s;base64,%s" % (mime, b64)
            else:
                # ── Percorso file (relativo o assoluto) ──────────────────
                if default_dir and os.path.isabs(path):
                    try:
                        if os.path.dirname(os.path.abspath(path)) == default_dir:
                            path = os.path.basename(path)
                    except Exception:
                        pass
                if ' ' in path or '\\' in path:
                    path_token = '"%s"' % path.replace('"', '\\"')
                else:
                    path_token = path

            return "{image: %s}" % " ".join([path_token] + _build_options())

        def _update_embed_warn(e=None):
            """Aggiorna il label con la stima dei KB aggiunti al file."""
            if not cb_embed.GetValue():
                lbl_embed_warn.SetLabel("")
                lbl_embed_warn.GetParent().Layout()
                return
            path = txt_path.GetValue().strip()
            abs_path = (path if os.path.isabs(path)
                        else os.path.join(default_dir, path) if default_dir
                        else path)
            if path and os.path.isfile(abs_path):
                size_kb = os.path.getsize(abs_path) / 1024
                est_kb  = size_kb * 1.34   # base64 aumenta di ~33%
                if est_kb >= 1024:
                    lbl_embed_warn.SetLabel(
                        (_(u"⚠ Approx. %.1f MB will be added to the .crd file") % (est_kb / 1024)
                         ).replace(".crd", ".%s" % doc_ext))
                else:
                    lbl_embed_warn.SetLabel(
                        (_(u"⚠ Approx. %.0f KB will be added to the .crd file") % est_kb
                         ).replace(".crd", ".%s" % doc_ext))
            else:
                lbl_embed_warn.SetLabel("")
            lbl_embed_warn.GetParent().Layout()

        def _update_kind_info(abs_path):
            """Mostra 'Raster/Vector image loaded!' se il file e' un'immagine."""
            kind = None
            try:
                if abs_path and os.path.isfile(abs_path):
                    from .SongDecorator import _read_svg_text
                    if _read_svg_text(abs_path) is not None:
                        kind = 'vector'
                    else:
                        _nolog = wx.LogNull()
                        try:
                            ok = wx.Image.CanRead(abs_path)
                        finally:
                            del _nolog
                        if ok:
                            kind = 'raster'
            except Exception:
                kind = None
            if kind == 'vector':
                lbl_kind.SetLabel(_("Vector image loaded!"))
            elif kind == 'raster':
                lbl_kind.SetLabel(_("Raster image loaded!"))
            else:
                lbl_kind.SetLabel("")
            ico_kind.Show(kind is not None)
            btn_open_dir.Enable(kind is not None)
            cur_img['path'] = os.path.abspath(abs_path) if kind is not None else None
            if kind is not None:
                _full = os.path.abspath(abs_path)
                lbl_abs.SetLabel(_("Absolute path: %s") % _full)
                lbl_abs.SetToolTip(_full)
            else:
                lbl_abs.SetLabel("")
                lbl_abs.SetToolTip("")
            hbox_kind.Layout()
            d.Layout()

        def _update_preview(e=None):
            embed = cb_embed.GetValue()
            path  = txt_path.GetValue().strip()
            abs_path = (path if os.path.isabs(path)
                        else os.path.join(default_dir, path) if default_dir
                        else path)
            if path and emb['data']:
                emb['data'] = None
                cb_embed.Enable(True)
            _update_kind_info(abs_path)
            if embed and path and os.path.isfile(abs_path):
                # Il dato base64 è illeggibile nell'anteprima: mostra
                # "<embedded>" al posto del token, ma include tutte le
                # opzioni reali (width, height, scale, align, border)
                # così l'utente può vedere e modificare le impostazioni.
                opts = _build_options()
                tokens = ["data:<embedded>"] + opts
                txt_preview.SetValue("{image: %s}" % " ".join(tokens))
            else:
                txt_preview.SetValue(_build_directive(for_insert=False))
            _update_embed_warn()

        def _on_browse(e):
            fd = wx.FileDialog(
                d,
                _("Select image"),
                default_dir,
                "",
                _("Image files (*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.tiff;*.tif;*.svg)|*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.tiff;*.tif;*.svg|"
                  "Vector images (*.svg)|*.svg|"
                  "Raster images (*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.tiff;*.tif)|*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.tiff;*.tif|"
                  "All files (*.*)|*.*"),
                wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
            )
            if fd.ShowModal() == wx.ID_OK:
                path = fd.GetPath()
                # Usa solo il nome se è nella stessa cartella del documento
                if default_dir and os.path.dirname(os.path.abspath(path)) == default_dir:
                    path = os.path.basename(path)
                txt_path.SetValue(path)
            fd.Destroy()

        # ── Bind aggiornamento anteprima ─────────────────────────────────
        txt_path.Bind(wx.EVT_TEXT, _update_preview)
        for ctrl in (txt_w, txt_h, txt_scale, txt_border):
            ctrl.Bind(wx.EVT_SPINCTRLDOUBLE, _update_preview)
        for ctrl in (ch_w_unit, ch_h_unit):
            ctrl.Bind(wx.EVT_CHOICE, _update_preview)
        def _on_radio(e):
            # wx.CallAfter garantisce che GetValue() di tutti i radio button
            # sia già aggiornato quando _update_preview legge rb_left/rb_right.
            wx.CallAfter(_update_preview)
            e.Skip()
        for ctrl in (rb_left, rb_center, rb_right):
            ctrl.Bind(wx.EVT_RADIOBUTTON, _on_radio)
        cb_border.Bind(wx.EVT_CHECKBOX,
                       lambda e: (txt_border.Enable(cb_border.GetValue()), _update_preview()))
        cb_embed.Bind(wx.EVT_CHECKBOX, _update_preview)

        btn_browse.Bind(wx.EVT_BUTTON, _on_browse)

        def _on_open_dir(e):
            """Apre la cartella dell'immagine (su Windows/macOS la seleziona)."""
            p = cur_img['path']
            if not p or not os.path.exists(p):
                return
            try:
                if sys.platform == 'win32':
                    # Riga di comando come STRINGA: con una lista Python metterebbe
                    # fra virgolette l'intero "/select,percorso" (se il percorso ha
                    # spazi o parentesi) e Explorer aprirebbe una cartella a caso.
                    # Le virgolette devono stare solo attorno al percorso.
                    try:
                        subprocess.Popen('explorer /select,"%s"' % os.path.normpath(p))
                    except Exception:
                        os.startfile(os.path.dirname(os.path.normpath(p)))
                elif sys.platform == 'darwin':
                    subprocess.Popen(['open', '-R', p])
                else:
                    subprocess.Popen(['xdg-open', os.path.dirname(p)])
            except Exception as ex:
                wx.MessageBox(str(ex), _("Open folder"), wx.OK | wx.ICON_ERROR, d)
        btn_open_dir.Bind(wx.EVT_BUTTON, _on_open_dir)

        def _prefill_from_directive(value):
            """Cursore dentro {image: ...}: precompila la finestra con i valori
            attuali (percorso, larghezza, altezza, scala, allineamento, bordo)."""
            import shlex
            try:
                lex = shlex.shlex(value.strip(), posix=False)
                lex.whitespace_split = True
                lex.whitespace = ' \t'
                parts = list(lex)
            except ValueError:
                parts = value.split()

            def _unq(s):
                return s[1:-1] if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'") else s
            parts = [_unq(p) for p in parts]
            if not parts:
                return
            first = parts[0]
            if first.startswith('data:'):
                emb['data'] = first
                cb_embed.SetValue(True)
                cb_embed.Enable(False)
                txt_path.SetHint(_("(embedded image)"))
            else:
                txt_path.SetValue(first.replace('\\"', '"'))
            for p in parts[1:]:
                if '=' in p:
                    key, _s, val = p.partition('=')
                    key = key.strip().lower()
                    pct = '%' in val
                    val = val.strip().rstrip('%')
                    try:
                        num = float(val)
                    except ValueError:
                        num = None
                    if key in ('width', 'height') and num is not None:
                        sp, ch = ((txt_w, ch_w_unit) if key == 'width'
                                  else (txt_h, ch_h_unit))
                        sp.SetValue(int(round(num)))
                        ch.SetSelection(1 if pct else 0)
                    elif key == 'scale' and num is not None:
                        txt_scale.SetValue(max(1.0, min(500.0, num if pct else num * 100.0)))
                    elif key == 'align' and val.strip() in ('left', 'center', 'right'):
                        {'left': rb_left, 'center': rb_center,
                         'right': rb_right}[val.strip()].SetValue(True)
                    elif key == 'border':
                        cb_border.SetValue(True)
                        txt_border.Enable(True)
                        if num is not None:
                            txt_border.SetValue(num)
                else:
                    pl = p.lower()
                    if pl in ('left', 'center', 'right'):
                        {'left': rb_left, 'center': rb_center,
                         'right': rb_right}[pl].SetValue(True)
                    elif pl == 'border':
                        cb_border.SetValue(True)
                        txt_border.Enable(True)

        _ex_img = self._FindDirectiveAtCaret('image')
        if _ex_img is not None:
            _prefill_from_directive(_ex_img[2])
        _update_preview()

        if d.ShowModal() == wx.ID_OK:
            self._InsertBuiltDirective('image', _build_directive(for_insert=True))
        d.Destroy()

    # ------------------------------------------------------------------
    # Inserisci immagine Transposer con selezione posizione schematica
    # ------------------------------------------------------------------

    def OnInsertTransposerImage(self, evt):
        """Dialog per inserire la rappresentazione testuale del Transposer.
        Produce due {comment:} con pallini ○/● allineati alle note.

        Esempio (Gb selezionata):
            {comment: ●  ○  ○  ○  ○  ○}
            {comment: Gb  G Ab  A A♯  B}
        """

        # Note con larghezza fissa 2 caratteri per allineamento colonne
        # Note per la riga etichette (ASCII, max 2 char)
        NOTES       = [u"Gb", u"G", u"Ab", u"A", u"A♯", u"B"]
        NOTES_DISP  = [u"G♭", u"G", u"A♭", u"A", u"A♯", u"B"]
        # Simboli disponibili per il tasto premuto (scelta utente nel dialog)
        # Ogni voce: (label, char_premuto, char_libero, col_width)
        # I simboli Unicode (•, ●, ◉, ⬤, ○, ·) vengono renderizzati come double-width
        # in Courier New su Windows, ma str.center() li conta come 1 carattere.
        # Aggiungendo uno spazio dopo ogni simbolo (rendendolo 2 char) e aumentando
        # cw di 1 rispetto a prima, le due righe (pallini e note) rimangono allineate.
        # I simboli Unicode (●, ◉, ⬤, ○, •, ·) sono double-width in Courier New su Windows:
        # occupano 2 colonne tipografiche anche se Python li conta come 1 carattere.
        # _build_text usa il formato fisso " sym " (spazio + simbolo + spazio) che produce
        # 4 colonne visive indipendentemente dal conteggio Python, allineandosi a "Gb".center(4).
        # Per questo cw non è più necessario: ogni voce è solo (label, sym_premuto, sym_libero).
        BULLET_OPTIONS = [
            (u"•  (U+2022 bullet)",          u"•", u"·"),
            (u"●  (U+25CF black circle)",     u"●", u"·"),
            (u"◉  (U+25C9 fisheye)",          u"◉", u"○"),
            (u"⬤  (U+2B24 large circle)",     u"⬤", u"○"),
        ]
        # Selezione corrente (indice in BULLET_OPTIONS) — mutabile tramite _refs
        _refs = {'bullet_idx': 0}   # default: • U+2022

        # ── Carica preferenze salvate ─────────────────────────────────
        _cfg = wx.Config.Get()
        _cfg.SetPath('/Transposer')
        _saved_note  = int(_cfg.Read('noteIndex',  '3'))   # default: A (indice 3)
        _saved_pos   = int(_cfg.Read('posIndex',   '2'))   # default: cursor (indice 2)
        _saved_sym   = int(_cfg.Read('symIndex',   '0'))   # default: bullet (indice 0)
        _cfg.SetPath('/')
        # Modifica di un indicatore esistente (dal menu contestuale): parte dalla
        # nota e dal simbolo gia' scritti nel testo.
        _edit = getattr(self, '_transposerEditInfo', None)
        if _edit is not None:
            if _edit.get('note') is not None:
                _saved_note = _edit['note']
            for _i, (_lbl, _bf, _be) in enumerate(BULLET_OPTIONS):
                if _bf == _edit.get('pressed') and _be == _edit.get('free'):
                    _saved_sym = _i
                    break
        # Clamp ai range validi
        _saved_note = max(0, min(_saved_note, len(NOTES) - 1))
        _saved_pos  = max(0, min(_saved_pos,  3))
        _saved_sym  = max(0, min(_saved_sym,  len(BULLET_OPTIONS) - 1))
        _refs['bullet_idx'] = _saved_sym

        # ── Callback aggiornamento anteprima (definita prima del Panel) ──
        # _refs già inizializzato sopra con bullet_idx; altri widget aggiunti dopo.

        def _build_text(idx):
            # I simboli Unicode (•, ●, ◉, ⬤, ○, ·) sono SINGLE-width in Courier New su Windows:
            # ogni colonna della riga pallini = " sym " = 1+1+1 = 3 caratteri = 3W pixel.
            # La riga delle note deve usare la stessa larghezza di colonna: cw=3.
            # Con cw=4 (come prima) la riga note era più larga (6×4=24W vs 6×3=18W),
            # causando lo spostamento progressivo verso destra delle etichette.
            _, bf, be = BULLET_OPTIONS[_refs.get('bullet_idx', 0)]
            cw = 3  # larghezza colonna = uguale alla colonna simbolo " x " (3 chars)
            row_dots = u"".join(
                u" " + (bf if i == idx else be) + u" "
                for i in range(len(NOTES))
            ).rstrip()
            row_lbls = u"".join(
                n.center(cw) for n in NOTES
            ).rstrip()
            return (
                u"{start_of_tab: TP}\n"
                u"%s\n"
                u"%s\n"
                u"{end_of_tab}"
            ) % (row_dots, row_lbls)

        def _refresh(idx):
            """Aggiorna lbl_note e txt_preview. Chiamata dal Panel via wx.CallAfter."""
            w = _refs.get('lbl_note')
            p = _refs.get('txt_preview')
            if w:
                w.SetLabel(_(u"Selected note:  ") + NOTES_DISP[idx])
            if p:
                p.SetValue(_build_text(idx))

        # ── Dialog principale ─────────────────────────────────────────
        d = wx.Dialog(
            self.frame,
            title=_(u"Insert Transposer indicator"),
            style=wx.DEFAULT_DIALOG_STYLE,
        )
        vbox = wx.BoxSizer(wx.VERTICAL)

        # ── Pannello grafico: tastiera Transposer cliccabile ──────────
        preview_box = wx.StaticBoxSizer(
            wx.StaticBox(d, label=_(u"Click the button to press on the Transposer")),
            wx.VERTICAL,
        )

        class TransposerPanel(wx.Panel):
            _NOTES_DISP = NOTES_DISP
            _BLACK      = {0, 2, 4}   # G♭, A♭, A#

            def __init__(self, parent):
                super().__init__(parent, size=(420, 155))
                self.selected = _saved_note
                self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
                self.Bind(wx.EVT_PAINT, self.OnPaint)
                self.Bind(wx.EVT_LEFT_DOWN, self.OnClick)
                self.Bind(wx.EVT_MOTION, self.OnMotion)
                self.Bind(wx.EVT_LEAVE_WINDOW, self.OnLeave)
                self._hover = -1

            def _gradient_rect(self, dc, x, y, w, h, r, col_top, col_bot, border_col, border_w=1):
                """Rettangolo arrotondato con gradiente verticale corretto."""
                # Fill centrale (corpo senza le zone di raggio)
                inner_y = y + r
                inner_h = h - 2 * r
                if inner_h > 0:
                    for s in range(inner_h):
                        t = s / max(inner_h - 1, 1)
                        rc = int(col_top.Red()   + (col_bot.Red()   - col_top.Red())   * t)
                        gc = int(col_top.Green() + (col_bot.Green() - col_top.Green()) * t)
                        bc = int(col_top.Blue()  + (col_bot.Blue()  - col_top.Blue())  * t)
                        dc.SetPen(wx.Pen(wx.Colour(rc, gc, bc), 1))
                        dc.DrawLine(x + 1, inner_y + s, x + w - 1, inner_y + s)
                # Zona superiore (arrotondata): fill col_top
                dc.SetBrush(wx.Brush(col_top))
                dc.SetPen(wx.TRANSPARENT_PEN)
                dc.DrawRectangle(x + r, y, w - 2 * r, r + 1)
                # Zona inferiore: fill col_bot
                dc.SetBrush(wx.Brush(col_bot))
                dc.DrawRectangle(x + r, y + h - r - 1, w - 2 * r, r + 1)
                # Angoli arrotondati superiori
                dc.SetBrush(wx.Brush(col_top))
                dc.DrawRoundedRectangle(x, y, w, r * 2, r)
                # Angoli arrotondati inferiori
                dc.SetBrush(wx.Brush(col_bot))
                dc.DrawRoundedRectangle(x, y + h - r * 2, w, r * 2, r)
                # Bordo esterno sopra tutto
                dc.SetBrush(wx.TRANSPARENT_BRUSH)
                dc.SetPen(wx.Pen(border_col, border_w))
                dc.DrawRoundedRectangle(x, y, w, h, r)

            def _key_layout(self, W):
                n   = len(self._NOTES_DISP)
                pad = 14
                gap = 7
                kw  = (W - pad * 2 - gap * (n - 1)) // n
                x0  = (W - (kw * n + gap * (n - 1))) // 2
                return n, kw, gap, x0

            def OnPaint(self, evt):
                dc = wx.AutoBufferedPaintDC(self)
                W, H = self.GetClientSize()

                # ── Sfondo legno: gradiente caldo multi-stop + venature ──
                # Colori legno noce/mogano: chiaro in alto, medio al centro, scuro in basso
                wood_stops = [
                    (0.00, wx.Colour(138,  82,  32)),   # noce dorato in cima
                    (0.25, wx.Colour(115,  65,  22)),   # mogano medio
                    (0.55, wx.Colour( 88,  48,  14)),   # scuro caldo
                    (0.80, wx.Colour( 72,  38,  10)),   # quasi-ebano
                    (1.00, wx.Colour( 52,  26,   6)),   # base scura
                ]
                def _wood_colour(t):
                    for j in range(len(wood_stops) - 1):
                        t0, c0 = wood_stops[j]
                        t1, c1 = wood_stops[j + 1]
                        if t0 <= t <= t1:
                            f = (t - t0) / (t1 - t0)
                            return (
                                int(c0.Red()   + (c1.Red()   - c0.Red())   * f),
                                int(c0.Green() + (c1.Green() - c0.Green()) * f),
                                int(c0.Blue()  + (c1.Blue()  - c0.Blue())  * f),
                            )
                    c = wood_stops[-1][1]
                    return c.Red(), c.Green(), c.Blue()

                for row in range(H):
                    t = row / max(H - 1, 1)
                    rc, gc, bc = _wood_colour(t)
                    dc.SetPen(wx.Pen(wx.Colour(rc, gc, bc), 1))
                    dc.DrawLine(0, row, W, row)

                # Venature orizzontali sottili (legno)
                import random as _rnd
                _rnd.seed(42)   # seed fisso: venature sempre uguali
                for _ in range(18):
                    vy = _rnd.randint(2, H - 3)
                    vx1 = _rnd.randint(0, W // 4)
                    vx2 = _rnd.randint(W * 3 // 4, W)
                    t   = vy / max(H - 1, 1)
                    rc, gc, bc = _wood_colour(t)
                    alpha = _rnd.choice([18, 22, 28])
                    # schiarita o scurita aleatoria
                    if _rnd.random() > 0.5:
                        vc = wx.Colour(min(255, rc + 22), min(255, gc + 16), min(255, bc + 8))
                    else:
                        vc = wx.Colour(max(0, rc - 18), max(0, gc - 12), max(0, bc - 6))
                    dc.SetPen(wx.Pen(vc, 1))
                    dc.DrawLine(vx1, vy, vx2, vy)

                # ── Bordo pannello: filo dorato ───────────────────────
                dc.SetBrush(wx.TRANSPARENT_BRUSH)
                dc.SetPen(wx.Pen(wx.Colour(160, 108, 42), 1))
                dc.DrawRoundedRectangle(0, 0, W, H, 4)
                dc.SetPen(wx.Pen(wx.Colour(60, 32, 8), 1))
                dc.DrawRoundedRectangle(1, 1, W - 2, H - 2, 4)

                # ── Titolo TRANSPOSER ──────────────────────────────────
                # Lettera per lettera con spacing manuale per effetto "inciso"
                title_font = wx.Font(9, wx.FONTFAMILY_DEFAULT,
                                     wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD,
                                     faceName="Arial")
                dc.SetFont(title_font)
                # Spaziatura tra lettere simulata inserendo spazi sottili
                lbl_chars = u"T R A N S P O S E R"
                tw, th = dc.GetTextExtent(lbl_chars)
                tx0 = (W - tw) // 2
                ty0 = 5

                # Linee decorative laterali (segmento orizzontale dorato sottile)
                line_y   = ty0 + th // 2
                line_col = wx.Colour(100, 72, 28)
                gap_from_text = 8
                dc.SetPen(wx.Pen(line_col, 1))
                dc.DrawLine(8, line_y, tx0 - gap_from_text, line_y)
                dc.DrawLine(tx0 + tw + gap_from_text, line_y, W - 8, line_y)

                # Ombra testo
                dc.SetTextForeground(wx.Colour(8, 4, 0))
                dc.DrawText(lbl_chars, tx0 + 1, ty0 + 1)
                # Glow morbido (colore intermedio leggermente più largo)
                dc.SetTextForeground(wx.Colour(80, 155, 195))
                dc.DrawText(lbl_chars, tx0 - 1, ty0)
                dc.DrawText(lbl_chars, tx0 + 1, ty0)
                # Testo principale: bianco-azzurro luminoso
                dc.SetTextForeground(wx.Colour(195, 228, 252))
                dc.DrawText(lbl_chars, tx0, ty0)

                n, kw, gap, x0 = self._key_layout(W)
                y0 = 26
                kh = H - y0 - 8   # altezza tasto: lascia 8px di padding in basso
                r  = 10            # raggio angoli tasto

                for i, note in enumerate(self._NOTES_DISP):
                    x      = x0 + i * (kw + gap)
                    is_sel = (i == self.selected)
                    is_blk = i in self._BLACK
                    is_hov = (i == self._hover and not is_sel)
                    is_A   = (i == 3)

                    # ── Colori tasto ───────────────────────────────────
                    if is_sel:
                        ct = wx.Colour(175, 225, 255)
                        cb = wx.Colour(80, 160, 235)
                        bc = wx.Colour(10, 110, 210)
                        bw = 2
                    elif is_hov:
                        if is_blk:
                            ct = wx.Colour(95, 100, 124)
                            cb = wx.Colour(62, 65, 85)
                        else:
                            # Hover tasto chiaro: legno acero leggermente più chiaro
                            ct = wx.Colour(232, 210, 168)
                            cb = wx.Colour(195, 165, 115)
                        bc = wx.Colour(148, 105, 50)
                        bw = 1
                    elif is_blk:
                        ct = wx.Colour(75, 78, 100)
                        cb = wx.Colour(38, 40, 56)
                        bc = wx.Colour(18, 18, 36)
                        bw = 1
                    else:
                        # Legno chiaro: acero/frassino — caldo giallo-avorio in cima,
                        # ambra dorata in basso
                        ct = wx.Colour(220, 195, 148)   # acero chiaro
                        cb = wx.Colour(175, 140,  88)   # ambra dorata
                        bc = wx.Colour(130,  90,  38)   # bordo noce medio
                        bw = 1

                    if is_A and not is_sel:
                        bc = wx.Colour(210, 45, 45)
                        bw = 2

                    # ── Ombra portante ─────────────────────────────────
                    dc.SetBrush(wx.Brush(wx.Colour(0, 0, 0)))
                    dc.SetPen(wx.TRANSPARENT_PEN)
                    dc.DrawRoundedRectangle(x + 3, y0 + 4, kw, kh, r)

                    # ── Corpo tasto con gradiente ──────────────────────
                    self._gradient_rect(dc, x, y0, kw, kh, r, ct, cb, bc, bw)

                    # ── Shine: striscia lucida sottile solo in cima ────
                    shine_h = max(3, kh // 6)
                    shine_c = wx.Colour(
                        min(255, ct.Red() + 40),
                        min(255, ct.Green() + 38),
                        min(255, ct.Blue() + 30),
                    )
                    dc.SetBrush(wx.Brush(shine_c))
                    dc.SetPen(wx.TRANSPARENT_PEN)
                    # Solo nei pixel centrali (evita di coprire le curve del bordo)
                    dc.DrawRectangle(x + r, y0 + 2, kw - 2 * r, shine_h)

                    # ── Indicatore circolare (centro del tasto) ────────
                    cx = x + kw // 2
                    # Posizione verticale: zona centrale, sopra all'etichetta
                    label_reserve = 36   # spazio riservato in basso per il testo grande
                    cy = y0 + (kh - label_reserve) // 2
                    if is_sel:
                        dc.SetBrush(wx.Brush(wx.Colour(15, 70, 160)))
                        dc.SetPen(wx.Pen(wx.Colour(0, 35, 100), 1))
                        dc.DrawCircle(cx, cy, 9)
                        dc.SetBrush(wx.Brush(wx.Colour(55, 135, 235)))
                        dc.SetPen(wx.TRANSPARENT_PEN)
                        dc.DrawCircle(cx, cy, 6)
                        dc.SetBrush(wx.Brush(wx.Colour(190, 225, 255)))
                        dc.DrawCircle(cx - 2, cy - 2, 2)
                    else:
                        ring_c = (wx.Colour(105, 108, 132) if is_blk
                                  else wx.Colour(155, 158, 178))
                        if is_hov:
                            ring_c = wx.Colour(185, 190, 215)
                        dc.SetBrush(wx.TRANSPARENT_BRUSH)
                        dc.SetPen(wx.Pen(ring_c, 1))
                        dc.DrawCircle(cx, cy, 7)

                    # ── Etichetta nota: font grande, alto contrasto ────
                    # 22pt per note singole (G, A, B), 18pt per doppie (G♭, A♭, A♯)
                    fs = 22 if len(note) == 1 else 18
                    note_font = wx.Font(fs, wx.FONTFAMILY_DEFAULT,
                                        wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD,
                                        faceName="Arial")
                    dc.SetFont(note_font)
                    tw, th = dc.GetTextExtent(note)
                    tx = x + (kw - tw) // 2
                    ty = y0 + kh - th - 5

                    if is_sel:
                        # Ombra scura
                        dc.SetTextForeground(wx.Colour(0, 25, 70))
                        dc.DrawText(note, tx + 1, ty + 1)
                        # Testo blu scuro ben leggibile sul tasto chiaro
                        dc.SetTextForeground(wx.Colour(0, 50, 130))
                    elif is_blk:
                        # Testo bianco su tasto scuro: massimo contrasto
                        dc.SetTextForeground(wx.Colour(230, 234, 250))
                    else:
                        # Testo marrone scuro su tasto legno chiaro: alto contrasto
                        dc.SetTextForeground(wx.Colour(48, 24, 6))
                    dc.DrawText(note, tx, ty)

            def _hit_index(self, mx):
                W, _ = self.GetClientSize()
                n, kw, gap, x0 = self._key_layout(W)
                for i in range(n):
                    xi = x0 + i * (kw + gap)
                    if xi <= mx < xi + kw:
                        return i
                return -1

            def OnMotion(self, evt):
                idx = self._hit_index(evt.GetX())
                if idx != self._hover:
                    self._hover = idx
                    self.Refresh()
                evt.Skip()

            def OnLeave(self, evt):
                if self._hover != -1:
                    self._hover = -1
                    self.Refresh()
                evt.Skip()

            def OnClick(self, evt):
                idx = self._hit_index(evt.GetX())
                if 0 <= idx < len(self._NOTES_DISP):
                    self.selected = idx
                    self.Refresh()
                    wx.CallAfter(_refresh, idx)

            def GetIndex(self):
                return self.selected

        tp = TransposerPanel(d)
        preview_box.Add(tp, 0, wx.ALL | wx.EXPAND, 6)

        lbl_note = wx.StaticText(d, label=_(u"Selected note:  ") + NOTES_DISP[_saved_note])
        lbl_note.SetForegroundColour(wx.Colour(0, 80, 160))
        preview_box.Add(lbl_note, 0, wx.LEFT | wx.BOTTOM, 8)
        vbox.Add(preview_box, 0, wx.EXPAND | wx.ALL, 8)

        # ── Posizione nel documento ───────────────────────────────────
        pos_box = wx.StaticBoxSizer(
            wx.StaticBox(d, label=_(u"Position in document")),
            wx.VERTICAL,
        )
        # Schemi del documento per l'anteprima di posizione.
        # Cornice box-drawing (larghezza monospace affidabile) + interno SOLO
        # ASCII: cosi' il bordo destro resta allineato su qualsiasi font/OS.
        # (Prima: interno bordo 13 char ma righe 16-18, e glifi larghi
        #  \u25ba/\u25cb/\u25cf resi a larghezza variabile su GTK -> bordo "ballerino".)
        _SCHEMA_INNER = 16

        def _schema_box(rows):
            top = u"\u250c" + u"\u2500" * _SCHEMA_INNER + u"\u2510"
            bot = u"\u2514" + u"\u2500" * _SCHEMA_INNER + u"\u2518"
            body = u"\n".join(
                u"\u2502" + r.ljust(_SCHEMA_INNER) + u"\u2502" for r in rows
            )
            return top + u"\n" + body + u"\n" + bot

        _S_IND = u"  [o * o]"   # indicatore: o = libero, * = premuto
        _S_CUR = u"> [o * o]"   # idem, preceduto dalla freccia del cursore
        _S_TIT = u"  Title"
        _S_VER = u"  Verse..."

        positions = [
            ('before_title', _(u"Before title"),
             _schema_box([_S_IND, _S_TIT, _S_VER])),
            ('after_title',  _(u"After title"),
             _schema_box([_S_TIT, _S_IND, _S_VER])),
            ('cursor',       _(u"At cursor position"),
             _schema_box([_S_TIT, _S_VER, _S_CUR])),
            ('end_of_song',  _(u"End of song"),
             _schema_box([_S_TIT, _S_VER, _S_IND])),
        ]

        rb_group = []
        pos_grid = wx.GridSizer(cols=2, hgap=12, vgap=4)
        for i, (pos_id, pos_lbl, _schema) in enumerate(positions):
            style = wx.RB_GROUP if i == 0 else 0
            rb = wx.RadioButton(d, label=pos_lbl, style=style)
            rb._pos_id = pos_id
            rb._schema = _schema
            rb_group.append(rb)
            pos_grid.Add(rb, 0, wx.ALIGN_CENTER_VERTICAL)
        pos_box.Add(pos_grid, 0, wx.ALL, 6)

        lbl_schema = wx.StaticText(d, label="", style=wx.ST_NO_AUTORESIZE)
        lbl_schema.SetFont(wx.Font(8, wx.FONTFAMILY_TELETYPE,
                                   wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
        lbl_schema.SetForegroundColour(wx.Colour(55, 80, 55))
        pos_box.Add(lbl_schema, 0, wx.LEFT | wx.BOTTOM, 8)
        vbox.Add(pos_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        def _update_schema(e=None):
            for rb in rb_group:
                if rb.GetValue():
                    lbl_schema.SetLabel(rb._schema)
                    d.Layout()
                    break
        for rb in rb_group:
            rb.Bind(wx.EVT_RADIOBUTTON, _update_schema)
        rb_group[_saved_pos].SetValue(True)
        _update_schema()

        # ── Selezione simbolo tasto premuto ──────────────────────────
        sym_box = wx.StaticBoxSizer(
            wx.StaticBox(d, label=_(u"Symbol for pressed key")),
            wx.VERTICAL,
        )
        sym_grid = wx.GridSizer(rows=2, cols=2, hgap=8, vgap=4)
        sym_rbs = []
        for i, (lbl, _bf, _be) in enumerate(BULLET_OPTIONS):
            style = wx.RB_GROUP if i == 0 else 0
            rb_s = wx.RadioButton(d, label=_(lbl), style=style)
            rb_s.SetFont(wx.Font(9, wx.FONTFAMILY_TELETYPE,
                                 wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
            sym_rbs.append(rb_s)
            sym_grid.Add(rb_s, 0, wx.ALIGN_CENTER_VERTICAL)
        sym_rbs[_saved_sym].SetValue(True)
        sym_box.Add(sym_grid, 0, wx.ALL, 4)
        vbox.Add(sym_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        def _on_sym(e=None):
            for i, rb_s in enumerate(sym_rbs):
                if rb_s.GetValue():
                    _refs['bullet_idx'] = i
                    break
            # aggiorna anteprima
            p = _refs.get('txt_preview')
            if p:
                p.SetValue(_build_text(tp.GetIndex()))
        for rb_s in sym_rbs:
            rb_s.Bind(wx.EVT_RADIOBUTTON, _on_sym)

        # ── Anteprima testo che verrà inserito ────────────────────────
        vbox.Add(wx.StaticLine(d), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        vbox.Add(wx.StaticText(d, label=_(u"Text preview (inserted in document):")),
                 0, wx.LEFT | wx.TOP, 8)
        txt_preview = wx.TextCtrl(
            d, style=wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_NO_VSCROLL,
            size=(400, 92),
        )
        txt_preview.SetFont(wx.Font(9, wx.FONTFAMILY_TELETYPE,
                                    wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
        txt_preview.SetBackgroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_BTNFACE))
        vbox.Add(txt_preview, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        btn_sizer = d.CreateButtonSizer(wx.OK | wx.CANCEL)
        vbox.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        d.SetSizer(vbox)
        vbox.Fit(d)
        # Forza un'altezza minima totale leggermente maggiore
        cur_w, cur_h = d.GetSize()
        d.SetMinSize(wx.Size(cur_w, cur_h))
        d.SetSize(wx.Size(cur_w, cur_h))

        # Popola _refs ora che tutti i widget esistono, poi inizializza
        _refs['lbl_note']   = lbl_note
        _refs['txt_preview'] = txt_preview
        _refresh(tp.GetIndex())

        if d.ShowModal() != wx.ID_OK:
            d.Destroy()
            return

        text_to_insert = _build_text(tp.GetIndex())

        # Modifica sul posto: sostituisce l'intero blocco, senza toccare le
        # preferenze di posizione dell'inserimento.
        if _edit is not None:
            d.Destroy()
            self._ReplaceRange(_edit['ds'], _edit['de'], text_to_insert)
            return

        # ── Salva preferenze in wx.Config ────────────────────────────
        _pos_idx = next((i for i, rb in enumerate(rb_group) if rb.GetValue()), 2)
        _sym_idx = _refs.get('bullet_idx', 0)
        _cfg2 = wx.Config.Get()
        _cfg2.SetPath('/Transposer')
        _cfg2.Write('noteIndex', str(tp.GetIndex()))
        _cfg2.Write('posIndex',  str(_pos_idx))
        _cfg2.Write('symIndex',  str(_sym_idx))
        _cfg2.SetPath('/')
        _cfg2.Flush()

        d.Destroy()

        # ── Inserimento nella posizione scelta ────────────────────────
        def _get_selected_pos():
            for rb in rb_group:
                if rb.GetValue():
                    return rb._pos_id
            return 'cursor'

        pos   = _get_selected_pos()
        stc   = self.text
        orig  = stc.GetCurrentPos()
        block = text_to_insert + u"\n"

        if pos == 'cursor':
            self.InsertWithCaret(block)

        elif pos == 'before_title':
            stc.InsertText(0, block)
            stc.GotoPos(orig + len(block.encode('utf-8')))

        elif pos == 'after_title':
            import re as _re
            text_all = stc.GetText()
            m = _re.search(r'\{(?:title|t)\s*:[^}]*\}', text_all, _re.IGNORECASE)
            if m:
                insert_at = m.end()
                if insert_at < len(text_all) and text_all[insert_at] == '\n':
                    insert_at += 1
                stc.InsertText(insert_at, block)
                stc.GotoPos(orig + len(block.encode('utf-8')))
            else:
                stc.InsertText(0, block)
                stc.GotoPos(orig + len(block.encode('utf-8')))

        elif pos == 'end_of_song':
            text_all     = stc.GetText()
            stripped_end = len(text_all.rstrip())
            stc.InsertText(stripped_end, u"\n" + text_to_insert)
            stc.GotoPos(stripped_end + len((u"\n" + text_to_insert).encode('utf-8')))


    def AddTool(self, toolbar, resource_string, icon_path, label, help):
        tool = wx.xrc.XRCID(resource_string)
        bmp = self._scaledToolbarBitmap(icon_path)
        toolbar.AddTool(
            tool,
            label,
            bmp,
            wx.NullBitmap,
            wx.ITEM_NORMAL,
            label,
            help,
            None
        )
        return tool

    @staticmethod
    def _padImageToSize(img, px):
        """Centra un wx.Image su un canvas trasparente px×px senza riscalare."""
        w, h = img.GetWidth(), img.GetHeight()
        canvas = wx.Image(px, px)
        canvas.InitAlpha()
        canvas.SetAlpha(bytes(px * px))
        ox = (px - w) // 2
        oy = (px - h) // 2
        canvas.Paste(img, ox, oy)
        return canvas

    # ------------------------------------------------------------------
    # Modalita' "Sola lettura": il brano resta modificabile ma non si puo'
    # salvare con lo stesso nome (Salva diventa "Salva con nome...").
    # ------------------------------------------------------------------

    _readOnly = False

    def _SbLockSize(self):
        sb = getattr(self, 'statusBar', None)
        return max(16, sb.GetCharHeight()) if sb else 16

    def _ReadOnlyBitmap(self, on, px):
        """Icona lucchetto (chiuso = sola lettura attiva): SVG se presente,
        altrimenti PNG."""
        path = 'img/readonly_lock.png' if on else 'img/readonly_unlock.png'
        bmp = self._vectorToolbarBitmap(path, px)
        if bmp is not None:
            return bmp
        img = wx.Image(glb.AddPath(path))
        if img.IsOk() and (img.GetWidth() != px or img.GetHeight() != px):
            img = img.Scale(px, px, wx.IMAGE_QUALITY_HIGH)
        return wx.Bitmap(img)

    def _AddReadOnlyTool(self, label, help):
        """Aggiunge alla main toolbar il pulsante (toggle) Sola lettura."""
        tool = wx.xrc.XRCID('readOnly')
        self.mainToolBar.AddToggleTool(
            tool,
            self._scaledToolbarBitmap(
                'img/readonly_lock.png' if self._readOnly else 'img/readonly_unlock.png'),
            wx.NullBitmap,
            self._readOnly,
            None,
            label,
            help,
        )
        return tool

    def _ReadOnlyText(self):
        return (_(u"Read only: ON - the song can be edited but only saved with a different name")
                if self._readOnly else
                _(u"Read only: OFF - click to protect this file from being overwritten"))

    def _SetReadOnly(self, on):
        self._readOnly = bool(on)
        tid = self.readOnlyMenuId
        self._UpdateReadOnlyMenuIcon()
        try:
            tb = self.mainToolBar
            if tb.FindTool(tid) is not None:
                tb.ToggleTool(tid, self._readOnly)
                tb.SetToolBitmap(tid, self._scaledToolbarBitmap(
                    'img/readonly_lock.png' if self._readOnly else 'img/readonly_unlock.png'))
                tb.Refresh()
        except Exception:
            pass
        self._UpdateReadOnlyStatus()
        self.UpdateTitle()

    def _UpdateReadOnlyMenuIcon(self):
        """Voce di menu File -> Sola lettura: icona lucchetto chiuso (attiva)
        o aperto (spenta), 16x16: SVG se presente, altrimenti PNG."""
        try:
            item = self.menuBar.FindItemById(self.readOnlyMenuId)
            if item is None:
                return
            bmp = self._ReadOnlyBitmap(self._readOnly, 16)
            if bmp.IsOk():
                item.SetBitmap(bmp)
        except Exception:
            pass

    def OnToggleReadOnly(self, evt):
        self._SetReadOnly(not self._readOnly)

    def _UpdateReadOnlyStatus(self):
        """Crea/aggiorna l'icona lucchetto nel quarto campo della status bar."""
        sb = getattr(self, 'statusBar', None)
        if not sb or sb.GetFieldsCount() < 4:
            return
        px = self._SbLockSize()
        bmp = self._ReadOnlyBitmap(self._readOnly, px)
        if getattr(self, '_sbLock', None) is None:
            self._sbLock = wx.StaticBitmap(sb, wx.ID_ANY, bmp)
            self._sbLock.Bind(wx.EVT_LEFT_DOWN, self._OnStatusLockClick)
            self._sbLock.SetCursor(wx.Cursor(wx.CURSOR_HAND))
        else:
            self._sbLock.SetBitmap(bmp)
        self._sbLock.SetToolTip(self._ReadOnlyText())
        self._PlaceStatusLock()

    def _PlaceStatusLock(self):
        ctrl = getattr(self, '_sbLock', None)
        sb = getattr(self, 'statusBar', None)
        if ctrl is None or not sb or sb.GetFieldsCount() < 4:
            return
        r = sb.GetFieldRect(3)
        if r.width <= 0:
            ctrl.Hide()
            return
        s = ctrl.GetBestSize()
        ctrl.SetPosition((r.x + (r.width - s.width) // 2,
                          r.y + (r.height - s.height) // 2))
        ctrl.Show()

    def _OnStatusLockClick(self, evt):
        self._SetReadOnly(not self._readOnly)

    def _AutoReadOnlyOnOpen(self):
        """Dopo ogni apertura: modalita' sola lettura attiva se il file non e'
        scrivibile (attributo di sola lettura su Windows, permessi su Linux),
        altrimenti disattiva quella del brano precedente. I template del
        pacchetto sono esclusi: i loro salvataggi vengono gia' rimappati sulla
        copia utente (vedi _user_template_target)."""
        doc = self.document
        ro = False
        try:
            if (doc and os.path.isfile(doc) and not os.access(doc, os.W_OK)
                    and not self._user_template_target(doc, must_exist=False)):
                ro = True
        except Exception:
            ro = False
        self._SetReadOnly(ro)

    def UpdateTitle(self):
        SDIMainFrame.UpdateTitle(self)
        if self._readOnly:
            self.frame.SetTitle(u"%s [%s]" % (self.frame.GetTitle(), _(u"Read only")))

    def SaveFile(self):
        """In modalita' sola lettura 'Salva' chiede sempre un nome diverso da
        quello del file aperto. Coprono questo percorso anche la chiusura e
        Nuovo/Apri con modifiche non salvate (AskSaveModified)."""
        if not (self._readOnly and self.document):
            ok = SDIMainFrame.SaveFile(self)
            if ok and self._readOnly:
                self._SetReadOnly(False)   # brano mai salvato: ora ha un nome
            return ok
        original = self.document
        same = lambda a, b: (os.path.normcase(os.path.realpath(a))
                             == os.path.normcase(os.path.realpath(b)))
        while True:
            if not self.AskSaveFilename():
                self.document = original
                self.UpdateTitle()
                return False
            if not same(self.document, original):
                break
            wx.MessageBox(
                _(u"Read-only mode is on: this file cannot be overwritten.\n"
                  u"Choose a different file name."),
                self.appLongName, wx.OK | wx.ICON_INFORMATION, self.frame)
            self.document = original
        ok = SDIMainFrame.SaveFile(self)
        if ok:
            self._SetReadOnly(False)       # il nuovo file e' un file normale
        return ok

    def GetSuggestedFilename(self):
        """Nome file proposto in 'Salva con nome'.

        Se la preferenza 'suggestTitleAsFilename' è attiva e il brano contiene
        una direttiva {title:} (o {t:}), propone quel titolo come nome file.
        L'eventuale opzione 'replaceSpacesInFilenames' viene applicata a valle
        da Preferences.SuggestFilenameFromTitle(), quindi le due opzioni si
        compongono senza conflitti.
        Altrimenti ricade sul comportamento standard di SDIMainFrame.
        """
        fallback = SDIMainFrame.GetSuggestedFilename(self)
        pref = getattr(self, 'pref', None)
        if pref is None or not hasattr(pref, 'SuggestFilenameFromTitle'):
            return fallback
        name = pref.SuggestFilenameFromTitle(self.text.GetText(), default='')
        if not name:
            if getattr(pref, 'showDebugMsg', False):
                if not getattr(pref, 'suggestTitleAsFilename', False):
                    reason = _("the option is disabled")
                elif not pref.ExtractTitle(self.text.GetText()):
                    reason = _("no {title:} directive found in the song "
                               "(check that it is not on a line starting with '#')")
                else:
                    reason = _("the title contains no characters valid for a file name")
                wx.MessageBox(
                    _("DEBUG: file name not suggested because %s.") % reason,
                    self.appLongName,
                    wx.OK | wx.ICON_INFORMATION,
                    self.frame,
                )
            return fallback
        return '%s.%s' % (name, self.docExt)

    def _user_template_target(self, path, must_exist):
        """Rimappa un percorso dall'albero template del PACCHETTO
        (glb.path/templates) alla copia nella cartella template UTENTE
        (glb.data_path/templates). Restituisce None se `path` non sta sotto la
        cartella template del pacchetto (o in modalità portable).

        Motivo: l'app rilegge i template dalla copia utente, che in
        ListLocalGlobalDir e nel menu 'Nuovo da template' PREVALE sulla copia
        globale. Modificare la copia del pacchetto è quindi inutile: la modifica
        resta 'ombreggiata' da quella utente e al riavvio si rivede il template
        vecchio. Rimappando apertura e salvataggio sulla copia utente, le
        modifiche vanno dove l'app le usa davvero.

        must_exist=True  -> rimappa solo se la copia utente esiste già (apertura).
        must_exist=False -> rimappa comunque, creando le cartelle (salvataggio).
        """
        if not path or not getattr(glb, 'data_path', None):
            return None
        pkg_root  = os.path.normpath(os.path.join(glb.path, 'templates'))
        user_root = os.path.normpath(os.path.join(glb.data_path, 'templates'))
        if pkg_root == user_root:
            return None  # modalità portable: un'unica cartella condivisa
        doc = os.path.normpath(os.path.abspath(path))
        try:
            rel = os.path.relpath(doc, pkg_root)
        except ValueError:
            return None  # unità diverse (Windows): non confrontabili
        if rel.startswith(os.pardir) or os.path.isabs(rel):
            return None  # il file non è dentro la cartella template del pacchetto
        target = os.path.join(user_root, rel)
        if must_exist:
            return target if os.path.isfile(target) else None
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
        except OSError:
            return None
        return target

    def New(self):
        self.text.AutoChangeMode(True)
        self.text.New()
        self.text.AutoChangeMode(False)
        # Un documento nuovo non ha filigrana finche' non se ne aggiunge una.
        self._apply_watermark_cfg(self._watermark_defaults())
        self.UpdateEverything()

    def Open(self):
        # Se stai aprendo un template dalla copia del PACCHETTO ma ne esiste già
        # una copia nella cartella UTENTE, apri quella: è quella che l'app usa e
        # su cui finiscono i salvataggi, così apertura e salvataggio restano
        # coerenti (niente più "torna il vecchio" al riavvio).
        user_doc = self._user_template_target(self.document, must_exist=True)
        if user_doc:
            self.document = user_doc
        self.text.AutoChangeMode(True)
        self.text.Open()
        self.text.AutoChangeMode(False)
        # Ripristina la filigrana salvata nel documento (direttiva {watermark:}).
        self._load_watermark_from_document()
        self.UpdateEverything()
        self.AutoAdjust(0, self.text.GetLength())
        self._AutoReadOnlyOnOpen()

    def Save(self):
        # Reindirizza il salvataggio dei template dalla copia del PACCHETTO
        # (sempre ombreggiata da quella utente) alla copia UTENTE, dove l'app
        # rilegge davvero i template. Così la modifica non va persa al riavvio.
        # Vedi _user_template_target(). self.document viene aggiornato prima che
        # SaveFile() ne registri il percorso nei file recenti.
        user_doc = self._user_template_target(self.document, must_exist=False)
        if user_doc:
            self.document = user_doc
        self.text.Save()
        # UpdateEverything() viene chiamato da SDIMainFrame.SaveFile() tramite Save(),
        # ma a quel punto self.modified è ancora True (viene azzerato subito dopo da
        # SaveFile()). Usiamo wx.CallAfter per posticipare l'aggiornamento dell'UI
        # al momento in cui self.modified è già False, così il pulsante Salva
        # viene disabilitato correttamente con un solo salvataggio.
        wx.CallAfter(self.UpdateEverything)

    def SavePreferences(self):
        self.pref.Save()

    def UpdateUndoRedo(self):
        can_undo = self.text.CanUndo()
        can_redo = self.text.CanRedo()
        self.mainToolBar.EnableTool(self.undoTool, can_undo)
        self.mainToolBar.EnableTool(self.redoTool, can_redo)
        self.menuBar.Enable(self.undoMenuId, can_undo)
        self.menuBar.Enable(self.redoMenuId, can_redo)

    def UpdateCutCopyPaste(self):
        s, e = self.text.GetSelection()
        self.mainToolBar.EnableTool(self.cutTool, s != e)
        self.menuBar.Enable(self.cutMenuId, s != e)
        self.mainToolBar.EnableTool(self.copyTool, s != e)
        self.menuBar.Enable(self.copyOnlyTextTool, s != e)
        self.menuBar.Enable(self.copyMenuId, s != e)
        if platform.system() == 'Windows':
            cp = self.text.CanPaste()
        else:
            # Workaround for weird error in wxGTK
            cp = True
        self.mainToolBar.EnableTool(self.pasteTool, cp)
        self.menuBar.Enable(self.pasteMenuId, cp)
        pc = cp and self._PasteChordsWanted()
        self.mainToolBar.EnableTool(self.pasteChordsTool, pc)
        self.menuBar.Enable(self.pasteChordsMenuId, pc)
        # "Rimuovi accordi": attivo solo se la selezione contiene almeno un accordo [..]
        import re
        has_chords = False
        if s != e:
            try:
                has_chords = re.search(r'(?<!\[)\[(?!\[)[^\]\r\n]+\]', self.text.GetSelectedText()) is not None
            except Exception:
                has_chords = True
        self.menuBar.Enable(self.removeChordsMenuId, has_chords)
        self._UpdateIntegrateChords()
        self._UpdateConvertTab()
        self._UpdateChordProImport()

    # Una "riga di accordi" in formato tab: solo accordi separati da spazi,
    # senza parentesi quadre ne' graffe (es. "Do   Sol7  La-  Fa/La").
    _CHORD_TOKEN_RE = None

    @classmethod
    def _IsTabChordLine(cls, line):
        import re
        if cls._CHORD_TOKEN_RE is None:
            cls._CHORD_TOKEN_RE = re.compile(
                r'^\(?(?:DO|RE|MI|FA|SOL|LA|SI|[A-H])(?:#|b|\u266f|\u266d)?'
                r'(?:maj|min|dim|aug|sus|add|alt|m|M|[-+\u00b0\u00f8]|[0-9()#b+,])*'
                r'(?:/(?:DO|RE|MI|FA|SOL|LA|SI|[A-H])(?:#|b|\u266f|\u266d)?)?\)?$',
                re.IGNORECASE)
        line = line.strip()
        if not line or '[' in line or '{' in line:
            return False
        tokens = line.split()
        return all(cls._CHORD_TOKEN_RE.match(t) for t in tokens)

    @staticmethod
    def _GetClipboardText():
        """Testo negli appunti, '' se non c'e' testo, None se non leggibile."""
        try:
            clip = wx.TheClipboard
            if clip.IsOpened() or not clip.Open():
                return None
            try:
                if not clip.IsSupported(wx.DataFormat(wx.DF_UNICODETEXT)):
                    return ''
                d = wx.TextDataObject()
                if clip.GetData(d):
                    return d.GetText()
                return ''
            finally:
                clip.Close()
        except Exception:
            return None

    def _ClipboardHasChords(self, t):
        """True se il testo contiene accordi: formato tab, accordi attaccati al
        testo nella notazione corrente, oppure gia' tra parentesi [..]."""
        import re
        if not t or not t.strip():
            return False
        if re.search(r'(?<!\[)\[(?!\[)[^\]\r\n]+\]', t):
            return True
        try:
            if testTabFormat(t, self.pref.notations) is not None:
                return True
        except Exception:
            return True
        try:
            if self.pref.notations:
                roots = get_roots(self.pref.notations[0], self.pref.notations)
                res = chordpro_convert(t, roots)
                if res.status not in (chordpro_import.EMPTY,
                                      chordpro_import.ALREADY_CHORDPRO,
                                      chordpro_import.NO_CHORDS):
                    return True
        except Exception:
            return True
        return False

    def _MarkPasteChordsDirty(self, evt=None):
        """Segnala che gli appunti potrebbero essere cambiati: la prossima
        OnIdle li rilegge. Si chiama quando la finestra torna attiva, si apre
        un menu, si esegue un comando di menu o si preme Ctrl+tasto."""
        import time
        self._pasteChordsDirty = True
        self._pasteChordsDirtyAt = time.monotonic()
        if evt is not None:
            evt.Skip()

    def _PasteChordsWanted(self):
        """"Incolla accordi" e' attivo solo se negli appunti ci sono accordi.
        Con l'opzione "solo quando serve" disattivata resta sempre attivo.

        Su Linux gli appunti NON si leggono piu' a ogni OnIdle: wxGTK, mentre aspetta i
        dati, fa girare un ciclo eventi annidato e i timer interni del
        controllo di testo riaprivano gli appunti gia' aperti
        (wxAssertionError «clipboard already open», crash). Si rilegge solo
        quando _MarkPasteChordsDirty() segnala un possibile cambiamento, mai
        in modo rientrante e solo con la finestra attiva."""
        try:
            if not getattr(self.pref, 'pasteChordsOnlyWhenNeeded', True):
                return True
            if getattr(self, '_pasteChordsBusy', False):
                return getattr(self, '_pasteChordsLastResult', True)
            if sys.platform.startswith('linux'):
                # Solo su Linux (wxGTK): rilettura solo su segnale (vedi sopra).
                if not getattr(self, '_pasteChordsDirty', True):
                    return getattr(self, '_pasteChordsLastResult', True)
                # Attende che il comando (es. Ctrl+C, che parte DOPO il tasto)
                # abbia finito di scrivere gli appunti, prima di rileggerli:
                # leggere mentre il controllo di testo li sta aprendo causava
                # il crash.
                import time
                if time.monotonic() - getattr(self, '_pasteChordsDirtyAt', 0.0) < 0.7:
                    return getattr(self, '_pasteChordsLastResult', True)
                try:
                    if not self.frame.IsActive():
                        return getattr(self, '_pasteChordsLastResult', True)
                except Exception:
                    pass
            else:
                # Windows / macOS: controllo ogni 0,4 s come in origine.
                import time
                now = time.monotonic()
                if now - getattr(self, '_pasteChordsLastCheck', 0.0) < 0.4:
                    return getattr(self, '_pasteChordsLastResult', True)
                self._pasteChordsLastCheck = now
            self._pasteChordsDirty = False
            self._pasteChordsBusy = True
            try:
                t = self._GetClipboardText()
            finally:
                self._pasteChordsBusy = False
            if t is None:
                res = True      # appunti non leggibili: meglio lasciarlo attivo
            else:
                key = (len(t), hash(t), self.pref.notations[0].id if self.pref.notations else None)
                cache = getattr(self, '_pasteChordsCache', None)
                if cache is not None and cache[0] == key:
                    res = cache[1]
                else:
                    res = self._ClipboardHasChords(t)
                    self._pasteChordsCache = (key, res)
            self._pasteChordsLastResult = res
            return res
        except Exception:
            return True

    def _UpdateIntegrateChords(self):
        """"Integra accordi" ha senso solo se la riga corrente e' una riga di
        accordi in formato tab e la riga successiva contiene il testo."""
        enable = False
        try:
            # Opzione disattivata: la voce resta sempre attiva (come in origine).
            if not getattr(self.pref, 'integrateChordsOnlyWhenNeeded', True):
                self.menuBar.Enable(self.integrateChordsMenuId, True)
                return
            stc = self.text
            ln = stc.GetCurrentLine()
            if ln < stc.GetLineCount() - 1:
                chords = stc.GetLine(ln).strip("\r\n")
                nxt = stc.GetLine(ln + 1).strip("\r\n")
                enable = (self._IsTabChordLine(chords)
                          and nxt.strip() != ''
                          and not nxt.lstrip().startswith(('{', '#')))
            self.menuBar.Enable(self.integrateChordsMenuId, enable)
        except Exception:
            pass

    def _UpdateConvertTab(self):
        """"Converti Tab in ChordPro" e' attivo solo se il testo (o la
        selezione) e' davvero in formato tab, cioe' se testTabFormat lo
        riconosce. Con l'opzione "solo quando serve" disattivata resta sempre
        attivo. Il risultato e' in cache: testTabFormat rilegge tutto il testo
        e questo metodo gira a ogni movimento del cursore."""
        try:
            if not getattr(self.pref, 'integrateChordsOnlyWhenNeeded', True):
                enable = True
            else:
                t = self.text.GetTextOrSelection()
                key = (len(t), hash(t), self.pref.notations[0].id)
                cache = getattr(self, '_convertTabCache', None)
                if cache is not None and cache[0] == key:
                    enable = cache[1]
                else:
                    enable = testTabFormat(t, self.pref.notations) is not None
                    self._convertTabCache = (key, enable)
            self.menuBar.Enable(self.convertTabMenuId, enable)
        except Exception:
            pass

    def _UpdateChordProImport(self):
        """"Converti accordi in linea in ChordPro" e' attivo solo se la
        conversione modificherebbe davvero il testo (o la selezione): resta
        grigio se il testo e' vuoto, se non contiene accordi attaccati al testo
        nella notazione corrente, o se gli accordi sono gia' in ChordPro. Con
        l'opzione "solo quando serve" disattivata resta sempre attivo. Il
        risultato e' in cache perche' gira a ogni movimento del cursore."""
        try:
            if not getattr(self.pref, 'integrateChordsOnlyWhenNeeded', True):
                enable = True
            elif not self.pref.notations:
                enable = True   # il comando mostrera' il suo messaggio d'errore
            else:
                t = self.text.GetTextOrSelection()
                notation = self.pref.notations[0]
                key = (len(t), hash(t), notation.id)
                cache = getattr(self, '_chordProImportCache', None)
                if cache is not None and cache[0] == key:
                    enable = cache[1]
                else:
                    try:
                        roots = get_roots(notation, self.pref.notations)
                        res = chordpro_convert(t, roots)
                        enable = res.status not in (chordpro_import.EMPTY,
                                                    chordpro_import.ALREADY_CHORDPRO,
                                                    chordpro_import.NO_CHORDS)
                    except Exception:
                        enable = True
                    self._chordProImportCache = (key, enable)
            self.menuBar.Enable(self.chordProImportMenuId, enable)
        except Exception:
            pass

    @staticmethod
    def _strip_hash_commands(text):
        """
        Rimuove le righe della forma  # {comando}  (con spazi opzionali),
        es.  # {new_page}  # {linespacing: 13}  #{np}
        Tali righe non devono comparire ne nell'anteprima ne in stampa.
        Le normali righe di commento libero  # testo  vengono lasciate invariate.
        """
        import re
        pattern = re.compile(r'^\s*#\s*\{[^}]*\}\s*$')
        lines = text.split('\n')
        filtered = [l for l in lines if not pattern.match(l)]
        return '\n'.join(filtered)

    def _get_display_text(self, ignore_selection=False):
        """Restituisce il testo del documento con i comandi # {...} rimossi.
        L'anteprima mostra SEMPRE il brano intero, anche quando nell'editor è
        attiva una selezione (comportamento richiesto).
        Aggiorna anche la directory del documento nel renderer, in modo che
        i percorsi relativi di {image: ...} vengono risolti correttamente.
        Quando showChords == 0 (Nessun accordo) e le relative preferenze sono
        attive, rimuove anche i blocchi {start_chord}, {start_bridge},
        {start_of_grid} con il loro contenuto.

        Il parametro ignore_selection è mantenuto per compatibilità con i
        chiamanti, ma non ha più effetto: il testo completo è usato in ogni caso.
        """
        self.previewCanvas.SetDocumentDir(self.document)
        return self._filter_display_text(self.text.GetText())

    def _filter_display_text(self, raw):
        """Catena unica dei filtri della pagina Songpress, usata anche da
        stampa, copia ed esportazioni: righe # {...}, {meta:}, opzioni di
        visualizzazione (commenti, voicing, tastiere) e 'Nessun accordo'.
        Ogni filtro lavora riga per riga e l'esito di una riga dipende solo
        da quelle precedenti: su questo si basa _count_filtered_lines.
        """
        text = self._strip_hash_commands(raw)
        if not getattr(self, '_showComments', True):
            text = self._strip_comment_directives(text)
        text = self._render_meta_directives(
            text, getattr(self.pref, 'metaDisplay', False))
        if not getattr(self, '_showVoicing', True):
            text = self._strip_voicing_directives(text)
        if not getattr(self, '_showKeyboards', True):
            text = self._strip_keyboard_directives(text)
        if getattr(self.pref.format, 'showChords', 2) == 0:
            text = self._strip_nochords_blocks(text)
        return text

    @staticmethod
    def _render_meta_directives(text, show):
        """Gestisce {meta: campo valore} (e le forme dirette {liturgical_season:}
        / {mass_moment:}, anche nella lingua corrente o coi vecchi nomi
        italiani) nel testo mostrato in
        anteprima e in stampa.
        show=False: le direttive spariscono (restano solo come metadato nel
        file; una riga formata solo dalla direttiva viene eliminata).
        show=True: ogni direttiva diventa {meta_show: Campo: valore} con
        etichetta e valori tradotti, es. {meta: liturgical_season Advent} ->
        {meta_show: Liturgical season: Advent}; il Renderer la disegna come
        riga sotto il titolo (come {album:} o {capo:})."""
        import re
        direct = u'|'.join(
            re.escape(n) for c in _META_DIRECT
            for n in _meta_key_names(c))
        pat = re.compile(
            r'\{\s*(?:meta\s*:\s*([^\s:}]+)\s*:?\s*|'
            r'(' + direct + r')\s*:\s*)'
            r'([^}]*)\}', re.IGNORECASE)

        def repl(m):
            name = (m.group(1) or m.group(2) or u"").strip()
            val = (m.group(3) or u"").strip()
            if not show or not name or not val:
                return u""
            return u"{meta_show: %s: %s}" % (_meta_label(name), _meta_value_tr(val))

        out = []
        for line in text.split('\n'):
            new = pat.sub(repl, line)
            if new != line:
                if not new.strip():
                    continue
                line = new
            out.append(line)
        return '\n'.join(out)

    @staticmethod
    def _strip_voicing_directives(text):
        """Rimuove le direttive {voicing: ...} dal testo mostrato nell'anteprima
        (le note sopra gli accordi spariscono). Una riga formata solo dalla
        direttiva viene eliminata; altrimenti si toglie solo la direttiva."""
        import re
        pat = re.compile(r'\{\s*voicing\s*(?::[^}]*)?\}', re.IGNORECASE)
        out = []
        for line in text.split('\n'):
            new = pat.sub('', line)
            if new != line:
                if not new.strip():
                    continue
                line = new
            out.append(line)
        return '\n'.join(out)

    @staticmethod
    def _strip_keyboard_directives(text):
        """Rimuove le direttive {taste: ...} e {fingering: ...} dal testo
        mostrato nell'anteprima (le tastiere spariscono). Una riga formata solo
        da queste direttive viene eliminata; altrimenti si tolgono solo le
        direttive. Sono indipendenti dalle opzioni 'Nessun accordo'
        (hideTaste/hideFingering)."""
        import re
        pat = re.compile(r'\{\s*(?:taste|fingering)\s*(?::[^}]*)?\}', re.IGNORECASE)
        out = []
        for line in text.split('\n'):
            new = pat.sub('', line)
            if new != line:
                if not new.strip():
                    continue
                line = new
            out.append(line)
        return '\n'.join(out)

    @staticmethod
    def _strip_comment_directives(text):
        """Rimuove i commenti {comment}, {comment_italic}, {comment_box} (e gli
        alias c, ci, cb) dal testo mostrato nell'anteprima. Una riga formata
        solo dal commento viene eliminata; se la direttiva e' in mezzo ad altro
        testo viene tolta solo la direttiva. Le righe '# ...' non servono: non
        compaiono mai nell'anteprima."""
        import re
        pat = re.compile(
            r'\{\s*(?:comment_italic|comment_box|comment|ci|cb|c)\s*'
            r'(?:[:\s][^}]*)?\}', re.IGNORECASE)
        out = []
        for line in text.split('\n'):
            new = pat.sub('', line)
            if new != line:
                if not new.strip() or new.lstrip().startswith('#'):
                    continue            # riga di solo commento: eliminata
                line = new
            out.append(line)
        return '\n'.join(out)

    def _strip_nochords_blocks(self, text):
        """Rimuove dal testo i blocchi paired la cui checkbox e' attiva
        nelle preferenze 'Nessun accordo'.
        Usa un approccio linea-per-linea per evitare backtracking catastrofico.

        Blocchi gestiti:
            hideIntroChord : {start_chord}  ... {end_chord}
            hideBridge     : {start_bridge} / {start_of_bridge} ... {end_bridge}
            hideGrid       : {start_of_grid} / {sog} / {grid} ... {end_of_grid}
            hideTempo      : {tempo_m} / {tempo_mp} / {tempo_s} / {tempo_sp} / {tempo_c} / {tempo_cp}
            hideTime       : {time}
            hideKeySig     : {keysig: ...}      (armatura di chiave)
            hideImage      : {image: ...}
            hideTransposerImage : {start_of_tab: TP} ... {end_of_tab}
            hideFingering  : {fingering: ...}   (tastiera con diteggiatura)
            hideTaste      : {taste: ...}       (tastiera accordo)
            hideDefine     : {define: ...}      (diagramma chitarra)
        """
        import re

        # Costruisce i set di tag di apertura e chiusura da rimuovere
        open_tags  = set()
        close_tags = set()

        if getattr(self.pref, 'hideIntroChord', False):
            open_tags.add('start_chord')
            close_tags.add('end_chord')
        if getattr(self.pref, 'hideBridge', False):
            open_tags.update(('start_bridge', 'start_of_bridge', 'sob'))
            close_tags.update(('end_bridge', 'end_of_bridge'))
        if getattr(self.pref, 'hideGrid', False):
            open_tags.update(('start_of_grid', 'sog', 'grid'))
            close_tags.add('end_of_grid')

        # Tag singoli (direttive non-paired) da rimuovere riga per riga
        single_tags = set()
        if getattr(self.pref, 'hideTempo', False):
            single_tags.update(('tempo_m', 'tempo_mp', 'tempo_s', 'tempo_sp', 'tempo_c', 'tempo_cp'))
        if getattr(self.pref, 'hideTime', False):
            single_tags.add('time')
        if getattr(self.pref, 'hideImage', False):
            single_tags.add('image')
        if getattr(self.pref, 'hideFingering', False):
            single_tags.add('fingering')
        if getattr(self.pref, 'hideTaste', False):
            single_tags.add('taste')
        if getattr(self.pref, 'hideDefine', False):
            single_tags.add('define')

        # Immagine Transposer: blocco {start_of_tab: TP} ... {end_of_tab}.
        # Si nasconde solo se l'apertura ha l'etichetta TP (i normali blocchi
        # tab non vengono toccati).
        hide_tp = bool(getattr(self.pref, 'hideTransposerImage', False))
        _tp_open_re = re.compile(
            r'^\s*\{\s*(?:start_of_tab|sot)\s*:\s*TP\s*\}\s*(?:#.*)?$', re.IGNORECASE)
        _tp_close_re = re.compile(
            r'^\s*\{\s*(?:end_of_tab|eot)\s*\}\s*(?:#.*)?$', re.IGNORECASE)

        # Simbolo di pausa di semiminima: {textsize:N}𝄽{textsize}
        if getattr(self.pref, 'hideRestSymbol', False):
            text = re.sub(
                r'[ \t]*\{\s*textsize\s*:\s*\d+\s*\}\U0001D13D\{\s*textsize\s*\}[ \t]*'
                .replace(r'\U0001D13D', '\U0001D13D'),
                ' ', text, flags=re.IGNORECASE)
            text = re.sub(r'^[ \t]+$', '', text, flags=re.MULTILINE)

        # Armatura di chiave {keysig: ...}: si toglie solo la direttiva, cosi'
        # un {time:} sulla stessa riga resta; la riga sparisce se resta vuota.
        if getattr(self.pref, 'hideKeySig', False):
            _keysig_re = re.compile(r'\{\s*keysig\s*(?::[^}]*)?\}', re.IGNORECASE)
            kept = []
            for line in text.split('\n'):
                new = _keysig_re.sub('', line)
                if new != line:
                    if not new.strip() or new.lstrip().startswith('#'):
                        continue
                    line = new
                kept.append(line)
            text = '\n'.join(kept)

        if not open_tags and not single_tags and not hide_tp:
            return text

        # Regex che riconosce qualsiasi direttiva ChordPro: {tag} o {tag:label}
        _tag_re = re.compile(r'\{(\w+)(?:[:/][^}]*)?\}', re.IGNORECASE)

        result = []
        inside = False  # True quando siamo dentro un blocco da rimuovere
        depth  = 0      # conta aperture annidate dello stesso tipo (raro ma sicuro)
        in_tp  = False  # True se il blocco da rimuovere e' l'immagine Transposer

        for line in text.splitlines(keepends=True):
            m = _tag_re.search(line)
            tag = m.group(1).lower() if m else None

            if not inside:
                if tag in open_tags:
                    inside = True
                    depth = 1
                    in_tp = False
                    # la riga di apertura viene scartata
                elif hide_tp and _tp_open_re.match(line):
                    inside = True
                    depth = 1
                    in_tp = True
                    # apertura Transposer: scartata fino a {end_of_tab}
                elif tag in single_tags:
                    pass  # riga con direttiva singola viene scartata
                else:
                    result.append(line)
            else:
                if in_tp:
                    if _tp_close_re.match(line):
                        inside = False
                        in_tp = False
                    # tutte le righe interne al blocco vengono scartate
                    continue
                if tag in open_tags:
                    depth += 1          # apertura annidata (ignorata)
                elif tag in close_tags:
                    depth -= 1
                    if depth <= 0:
                        inside = False  # riga di chiusura viene scartata
                # tutte le righe interne al blocco vengono scartate

        return ''.join(result)

    def UpdateSave(self):
        """Abilita/disabilita il pulsante e la voce di menu Save in base allo stato
        'modified' e alla preferenza enableSaveOnModified."""
        try:
            enable_only_when_modified = getattr(self.pref, 'enableSaveOnModified', True)
            if enable_only_when_modified:
                is_modified = getattr(self, 'modified', False)
            else:
                is_modified = True   # sempre abilitato
            self.mainToolBar.EnableTool(self.saveTool, is_modified)
            if hasattr(self, 'saveMenuId'):
                self.menuBar.Enable(self.saveMenuId, is_modified)
            self.mainToolBar.Refresh()
        except Exception:
            pass

    def UpdateEverything(self):
        self.UpdateUndoRedo()
        self.UpdateCutCopyPaste()
        self.UpdateSave()

    def TextUpdated(self):
        # Rileva una direttiva {watermark:} digitata o modificata a mano
        # nell'editor e allinea filigrana, anteprima e stato del dialogo prima
        # di ridisegnare. Senza questo, una direttiva scritta a mano non veniva
        # rilevata (veniva letta solo all'apertura del file).
        self._sync_watermark_from_document()
        self.previewCanvas.Refresh(self._get_display_text())

    # self.UpdateEverything()

    def _count_filtered_lines(self, lines):
        """Quante delle righe date (le prime del documento) restano dopo i
        filtri. Ogni riga e' chiusa da '\n', cosi' una riga vuota rimasta si
        distingue da una riga eliminata, anche dentro un blocco nascosto."""
        text = u''.join(line + u'\n' for line in lines)
        return self._filter_display_text(text).count(u'\n')

    def _filter_selection_text(self):
        """Testo selezionato, filtrato tenendo conto delle righe precedenti:
        se la selezione comincia dentro un blocco nascosto, il suo contenuto
        resta nascosto."""
        start, end = self.text.GetSelection()
        first_line = self.text.LineFromPosition(start)
        before = self.text.GetText().split(u'\n')[:first_line]
        head = u''.join(line + u'\n' for line in before)
        text = self._filter_display_text(head + self.text.GetTextRange(start, end))
        skip = self._count_filtered_lines(before)
        return u'\n'.join(text.split(u'\n')[skip:])

    def _get_export_text(self):
        """Testo per copia ed esportazioni, con la selezione corrente.

        Restituisce (testo, righe): il testo e' l'intero brano filtrato come
        nella pagina Songpress; righe e' () se non c'e' selezione, altrimenti
        (prima, ultima) riga da disegnare, riferite al testo filtrato (i
        filtri possono eliminare righe, quindi i numeri di riga dell'editor
        non valgono piu').
        """
        raw = self.text.GetText()
        text = self._filter_display_text(raw)
        start, end = self.text.GetSelection()
        if start == end:
            return text, ()
        lines = raw.split(u'\n')
        first = self._count_filtered_lines(
            lines[:self.text.LineFromPosition(start)])
        last = self._count_filtered_lines(
            lines[:self.text.LineFromPosition(end) + 1]) - 1
        return text, (first, last)

    def DrawOnDC(self, dc):
        """
        Draw song on DC and return the tuple (width, height) of rendered song
        """
        if self.pref.labelVerses:
            import copy
            decorator = copy.copy(self.pref.decorator)
        else:
            decorator = SongDecorator()
        decorator.showKlavier = True
        decorator.showGuitarDiagrams = True
        decorator.exportMode = False
        decorator.showPageBreakLines = getattr(self, '_showPageBreakLines', True)
        decorator.showColumnBreakLines = getattr(self, '_showColumnBreakLines', True)
        decorator.showDurationBeats      = getattr(self, '_showDurationBeats', True)
        decorator.durationBeatsColourHex = getattr(self.pref, 'durationBeatsColourHex', '#6464C8')
        decorator.durationBeatsSizePct   = getattr(self.pref, 'durationBeatsSizePct', 60)
        decorator.durationBeatsBold      = getattr(self.pref, 'durationBeatsBold', False)
        decorator.durationBeatsAlign     = getattr(self.pref, 'durationBeatsAlign', 'right')
        decorator.durationBeatsMode     = getattr(self.pref, 'durationBeatsMode', 'number')
        decorator.klavierHighlightColor = self._getKlavierHighlightColour()
        decorator.fingerNumColor = self._getFingerNumColour()
        r = Renderer(self.pref.format, decorator, self.pref.notations)
        r.tempoDisplay = getattr(self.pref, 'tempoDisplay', 0)
        r.timeDisplay = getattr(self.pref, 'timeDisplay', True)
        r.keyDisplay = getattr(self.pref, 'keyDisplay', True)
        r.tempoIconSize = getattr(self.pref, 'tempoIconSize', 24)
        r.tempoIconColour = self._getTempoIconColour()
        r.gridDisplayMode = getattr(self.pref, 'gridDisplayMode', 'pipe')
        r.gridDefaultLabel = getattr(self.pref, 'gridDefaultLabel', None)
        r.gridSizeDir = getattr(self.pref, 'gridSizeDir', 'both')
        # oppure rileva automaticamente {column_break} nel testo (come fa PreviewCanvas).
        import re
        song_text, sel_lines = self._get_export_text()
        columns = getattr(self, '_columns_per_page', 1)
        if columns < 2:
            has_col_break = bool(re.search(r'\{\s*(?:column_break|colb)\s*\}', song_text, re.IGNORECASE))
            if has_col_break:
                columns = 2
        r.columns = columns
        r.columnHeight = 0  # nessun limite di altezza per colonna nell'export
        # Filigrana (watermark): va disegnata DIETRO al testo perche' non lo
        # oscuri. Per posizionarla serve la dimensione del brano: la misuriamo
        # con un pass senza filigrana (guardia _wm_measuring anti-ricorsione),
        # disegniamo la filigrana sul dc reale, poi renderizziamo il brano sopra.
        # Copre tutti gli export basati su DC: PNG/SVG/EMF/EPS e copy-as-image.
        if getattr(self.pref, 'watermarkEnabled', False) and not getattr(self, '_wm_measuring', False):
            self._wm_measuring = True
            try:
                mw, mh = self.ComputeRenderedSize()
            finally:
                self._wm_measuring = False
            from . import Watermark
            Watermark.draw_watermark(dc, mw, mh, self._GetWatermarkConfig())
        w, h = r.Render(song_text, dc, *sel_lines)
        return w, h

    def AskExportFileName(self, type, ext):
        """Ask the filename (without saving); return None if user cancels, the file name ow"""
        leave = False;
        consensus = False;
        while not leave:
            dlg = wx.FileDialog(
                self.frame,
                _("Choose a name for the output file"),
                "",
                os.path.splitext(self.document)[0],
                _("%s files (*.%s)|*.%s|All files (*.*)|*.*") % (type, ext, ext),
                wx.FD_SAVE
            )

            if dlg.ShowModal() == wx.ID_OK:

                fn = dlg.GetPath()
                pref = getattr(self, 'pref', None)
                if pref is not None and hasattr(pref, 'SanitizeFilename'):
                    fn = pref.SanitizeFilename(fn)
                if os.path.isfile(fn):
                    msg = _("File \"%s\" already exists. Do you want to overwrite it?") % (fn,)
                    d = wx.MessageDialog(
                        self.frame,
                        msg,
                        self.appLongName,
                        wx.YES_NO | wx.CANCEL | wx.ICON_QUESTION
                    )
                    res = d.ShowModal()
                    if res == wx.ID_CANCEL:
                        leave = True
                        consensus = False
                    elif res == wx.ID_NO:
                        leave = False
                        consensus = False
                    else:  # wxID_YES
                        leave = True
                        consensus = True
                else:
                    leave = True
                    consensus = True

            else:
                leave = True
                consensus = False

        if consensus:
            return fn
        else:
            return None

    def ComputeRenderedSize(self):
        """
        Compute and return rendered size as tuple (with, height)
        """
        dc = wx.MemoryDC(wx.Bitmap(1, 1))
        w, h = self.DrawOnDC(dc)
        return max(1, w), max(1, h)

    def RenderAsPng(self, scale=1, size=None):
        if size is None:
            size = self.ComputeRenderedSize()
        w, h = size
        b = wx.Bitmap(int(w * scale), int(h * scale))
        dc = wx.MemoryDC(b)
        dc.SetUserScale(scale, scale)
        dc.SetBackground(wx.WHITE_BRUSH)
        dc.Clear()
        self.DrawOnDC(dc)
        return b

    def OnExportAsPng(self, evt):
        n = self.AskExportFileName(_("PNG image"), "png")
        if n is not None:
            b = self.RenderAsPng()
            i = b.ConvertToImage()
            i.SaveFile(n, wx.BITMAP_TYPE_PNG)
            self._AskOpenExportedFile(n)

    def OnExportAsHtml(self, evt):
        n = self.AskExportFileName(_("HTML file"), "html")
        if n is not None:
            h = HtmlExporter(self.pref.format)
            # Tastiere e diagrammi vettoriali: stessi colori dell'anteprima
            h.klavierHighlightColor = self._getKlavierHighlightColour()
            h.fingerNumColor = self._getFingerNumColour()
            # Battiti sopra gli accordi: stesse preferenze dell'anteprima
            h.showDurationBeats      = getattr(self, '_showDurationBeats', True)
            h.durationBeatsColourHex = getattr(self.pref, 'durationBeatsColourHex', '#6464C8')
            h.durationBeatsSizePct   = getattr(self.pref, 'durationBeatsSizePct', 60)
            h.durationBeatsBold      = getattr(self.pref, 'durationBeatsBold', False)
            h.durationBeatsAlign     = getattr(self.pref, 'durationBeatsAlign', 'right')
            h.durationBeatsMode      = getattr(self.pref, 'durationBeatsMode', 'number')
            # Etichette di strofe e ritornelli, se attive in anteprima
            h.showLabels = bool(self.pref.labelVerses)
            # Favicon incorporata nella pagina, se attiva nelle preferenze
            h.includeFavicon = getattr(self.pref, 'htmlIncludeFavicon', True)
            h.lang = getattr(self.pref, 'locale', None) or ''
            # Frecce di direzione degli accordi: stesse preferenze dell'anteprima
            h.showArrows = self._ReadArrowVisible('show_arrows')
            h.chordArrowSizePct = getattr(self.pref, 'chordArrowSizePct', 90)
            h.chordArrowPos = getattr(self.pref, 'chordArrowPos', 'chord')
            h.chordSuffixStyle = getattr(self.pref, 'chordSuffixStyle', 'full')
            h.chordArrowUpColourHex = getattr(self.pref, 'chordArrowUpColourHex', '')
            h.chordArrowDownColourHex = getattr(self.pref, 'chordArrowDownColourHex', '')
            try:
                h.chorusLabel = self.pref.decoratorFormat.GetChorusLabel()
            except Exception:
                h.chorusLabel = ''
            r = Renderer(self.pref.format, h, self.pref.notations)
            # Griglie {start_of_grid}: stesse preferenze dell'anteprima
            r.gridDisplayMode = getattr(self.pref, 'gridDisplayMode', 'pipe')
            r.gridDefaultLabel = getattr(self.pref, 'gridDefaultLabel', None)
            r.gridSizeDir = getattr(self.pref, 'gridSizeDir', 'both')
            # Visualizzazione di tempo, tempo musicale e tonalita' come in anteprima
            r.tempoDisplay = getattr(self.pref, 'tempoDisplay', 0)
            r.timeDisplay = getattr(self.pref, 'timeDisplay', True)
            r.keyDisplay = getattr(self.pref, 'keyDisplay', True)
            r.tempoIconSize = getattr(self.pref, 'tempoIconSize', 24)
            r.tempoIconColour = self._getTempoIconColour()
            display_text, sel_lines = self._get_export_text()
            r.Render(display_text, None, *sel_lines)
            with open(n, "w", encoding='utf-8') as f:
                f.write(h.getHtml())
            self._AskOpenExportedHtml(n)

    def _AskOpenExportedHtml(self, path):
        """Chiede se aprire nel browser il file HTML appena esportato."""
        d = wx.MessageDialog(
            self.frame,
            _("The HTML file has been saved.\n\nOpen it in the browser?"),
            _("Export as HTML"),
            wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION)
        try:
            answer = d.ShowModal()
        finally:
            d.Destroy()
        if answer != wx.ID_YES:
            return
        try:
            import pathlib
            url = pathlib.Path(os.path.abspath(path)).as_uri()
            if not wx.LaunchDefaultBrowser(url):
                raise RuntimeError(url)
        except Exception as ex:
            wx.MessageBox(str(ex), _("Export as HTML"), wx.OK | wx.ICON_ERROR, self.frame)

    def _AskOpenExportedFile(self, path):
        """Chiede se aprire con l'applicazione predefinita il file appena
        esportato (PNG, SVG, EMF, EPS, TAB, PPTX). Per l'HTML c'e' il
        corrispondente _AskOpenExportedHtml, che usa il browser."""
        if not path or not os.path.isfile(path):
            return
        d = wx.MessageDialog(
            self.frame,
            _("The file has been saved.\n\nOpen it now?"),
            _("Export"),
            wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION)
        try:
            answer = d.ShowModal()
        finally:
            d.Destroy()
        if answer != wx.ID_YES:
            return
        try:
            p = os.path.abspath(path)
            if sys.platform == 'win32':
                os.startfile(p)
            elif sys.platform == 'darwin':
                subprocess.Popen(['open', p])
            else:
                subprocess.Popen(['xdg-open', p])
        except Exception as ex:
            wx.MessageBox(str(ex), _("Export"), wx.OK | wx.ICON_ERROR, self.frame)

    def OnExportAsTab(self, evt):
        n = self.AskExportFileName(_("TAB file"), "tab")
        if n is not None:
            t = TabExporter(self.pref.format)
            r = Renderer(self.pref.format, t, self.pref.notations)
            display_text, sel_lines = self._get_export_text()
            r.Render(display_text, None, *sel_lines)
            with open(n, "w", encoding='utf-8') as f:
                f.write(t.getTab())
            self._AskOpenExportedFile(n)

    def SaveSvg(self, filename, size=None):
        if size is None:
            size = self.ComputeRenderedSize()
        w, h = size
        dc = wx.SVGFileDC(filename, int(w), int(h))
        self.DrawOnDC(dc)

    def OnExportAsSvg(self, evt):
        n = self.AskExportFileName(_("SVG image"), "svg")
        if n is not None:
            self.SaveSvg(n)
            self._AskOpenExportedFile(n)

    def OnExportAsEmf(self, evt):
        n = self.AskExportFileName(_("Enhanced Metafile"), "emf")
        if n is not None:
            dc = wx.msw.MetafileDC(n)
            self.DrawOnDC(dc)
            dc.Close()
            self._AskOpenExportedFile(n)

    def OnExportAsEps(self, evt):
        n = self.AskExportFileName(_("EPS image"), "eps")
        if n is not None:
            pd = wx.PrintData()
            pd.SetPaperId(wx.PAPER_NONE)
            pd.SetPrintMode(wx.PRINT_MODE_FILE)
            pd.SetFilename(n)
            dc = wx.PostScriptDC(pd)
            dc.StartDoc(_("Exporting image as EPS..."))
            self.DrawOnDC(dc)
            dc.EndDoc()
            del dc
            self._AskOpenExportedFile(n)

    def OnExportAsPdf(self, evt):
        """Esporta la canzone come PDF. Delega a PdfExporter."""
        # Prima chiedi le impostazioni di pagina
        data = wx.PageSetupDialogData(self._print_data)
        data.SetMarginTopLeft(wx.Point(self._margin_left, self._margin_top))
        data.SetMarginBottomRight(wx.Point(self._margin_right, self._margin_bottom))
        dlg = wx.PageSetupDialog(self.frame, data)
        if dlg.ShowModal() != wx.ID_OK:
            dlg.Destroy()
            return
        result = dlg.GetPageSetupData()
        self._print_data = wx.PrintData(result.GetPrintData())
        tl = result.GetMarginTopLeft()
        br = result.GetMarginBottomRight()
        self._margin_left   = tl.x
        self._margin_top    = tl.y
        self._margin_right  = br.x
        self._margin_bottom = br.y
        dlg.Destroy()

        # Posizione orizzontale (a sinistra / al centro), come in Opzioni di stampa
        if not PdfExporter.ask_h_alignment(self):
            return

        n = self.AskExportFileName(_("PDF"), "pdf")
        if n is None:
            return
        if not n.lower().endswith('.pdf'):
            n += '.pdf'
        title = os.path.splitext(os.path.basename(self.document))[0] if self.document else _("Song")
        PdfExporter.export_as_pdf(self, n, title)

    def OnSongbook(self, evt):
        """Crea un Songbook PDF da una cartella di brani."""
        SongbookExporter.create_songbook(self, self.frame)

    def OnCanzonatore(self, evt):
        """Unisce più file ChordPro in un unico file (Canzonatore)."""
        CanzonatorDialog.open_canzonatore(self, self.frame)

    def OnCreateIndex(self, evt):
        """Crea un indice PDF (sommario) da una cartella di brani, ordinato per numero del canto."""
        CreaIndice.showCreateIndexDialog(self.frame)

    def OnExportAsPptx(self, evt):
        try:
            from . import songimpress
        except ImportError:
            msg = _("Please install the python-pptx module to use this feature")
            d = wx.MessageDialog(self.frame, msg, "Songpress++", wx.OK | wx.ICON_ERROR)
            d.ShowModal()
            return
        text = replaceTitles(self.text.GetTextOrSelection(), '---')
        text = removeChordPro(text).strip()
        if text == '':
            d = wx.MessageDialog(
                self.frame,
                _("There is nothing to export: the song is empty."),
                "Songpress++", wx.OK | wx.ICON_INFORMATION)
            d.ShowModal()
            return
        template_rel = os.path.join('templates', 'slides')
        template_paths = [f for f in glb.ListLocalGlobalDir(template_rel) if f[-5:].upper() == '.PPTX']
        template_names = [os.path.split(f)[1][:-5] for f in template_paths]
        mld = MyListDialog(
            self.frame,
            _("Please select a template for your PowerPoint presentation:"),
            _("Export as PowerPoint"),
            template_names,
        )
        if mld.ShowModal() == wx.ID_OK:
            output_file = self.AskExportFileName(_("PPTX presentation"), "pptx")
            if output_file is not None:
                i = mld.GetSelectedIndex()
                try:
                    songimpress.to_presentation(text.splitlines(), output_file, template_paths[i])
                except ValueError as e:
                    # Il messaggio del ValueError e' gia' tradotto (creato con _())
                    d = wx.MessageDialog(self.frame, str(e), "Songpress++",
                                         wx.OK | wx.ICON_WARNING)
                    d.ShowModal()
                else:
                    self._AskOpenExportedFile(output_file)

    def OnUpdateUI(self, evt):
        self.UpdateEverything()
        evt.Skip()

    def OnUndo(self, evt):
        if self.text.CanUndo():
            self.text.Undo()
            self.UpdateUndoRedo()

    def OnRedo(self, evt):
        if self.text.CanRedo():
            self.text.Redo()
            self.UpdateUndoRedo()

    def OnCut(self, evt):
        self.text.Cut()

    def OnTextCutCopy(self, evt):
        self.UpdateCutCopyPaste()
        evt.Skip()

    def OnTextKeyDown(self, evt):
        self._HideHoverHelp()       # scrivendo, la nota a comparsa sparisce
        # 314: left
        # 316: right
        map = {
            (314, True, True, False): self.MoveChordLeft,
            (316, True, True, False): self.MoveChordRight,
            (ord('D'), False, False, True): self.CopyAsImage,
        }
        tp = (
            evt.GetKeyCode(),
            evt.ShiftDown(),
            evt.AltDown(),
            evt.ControlDown(),
        )

        # Ctrl+Space → intellisense direttive ChordPro
        if tp == (wx.WXK_SPACE, False, False, True):
            if getattr(self.pref, 'intellisense', True):
                self._ShowDirectiveIntellisense()
            evt.Skip(False)
            return

        # Dentro {start_of_grid}: Alt+Shift+← / → spostano la cella del grid
        if tp == (314, True, True, False):
            if self._GetGridContext() is not None:
                self._MoveGridCellLeft()
                evt.Skip(False)
                return
        if tp == (316, True, True, False):
            if self._GetGridContext() is not None:
                self._MoveGridCellRight()
                evt.Skip(False)
                return

        if (method := map.get(tp)) is not None:
            method()
            evt.Skip(False)
        else:
            evt.Skip()

    # ── Lista completa delle direttive ChordPro supportate da Songpress++ ──
    # Direttive proprietarie di Songpress++ (non standard ChordPro)
    # Direttive NON presenti nella specifica ufficiale chordpro.org → icona 🔧
    # Fonte: https://www.chordpro.org/chordpro/chordpro-directives/
    _SONGPRESSPLUSPLUS_DIRECTIVES = ChordProDirectives.SPPLUSPLUS_DIRECTIVES

    # ID immagine per AutoComp (Scintilla RegisterImage)
    # Tipo 1 -> icona verde "✅" = direttiva ChordPro standard ufficiale
    # Tipo 2 -> icona arancione "🔧" = direttiva esclusiva Songpress++
    _AUTOCOMP_IMG_CHORDPRO   = 1
    _AUTOCOMP_IMG_SPPLUSPLUS = 2

    def _RegisterIntellisenseImages(self):
        """Registra le icone 16x16 usate nel popup intellisense.

        Tipo 1 -> ✅ sfondo verde   = direttiva ChordPro ufficiale
                     (fonte: chordpro.org/chordpro/chordpro-directives/)
        Tipo 2 -> 🔧 sfondo arancione = direttiva esclusiva Songpress++
        """
        def _make_icon(label, bg, fg):
            """Crea bitmap 16x16 con label centrata (supporta emoji Unicode)."""
            bmp = wx.Bitmap(16, 16, 32)
            dc = wx.MemoryDC(bmp)
            dc.SetBackground(wx.Brush(wx.Colour(*bg)))
            dc.Clear()
            dc.SetTextForeground(wx.Colour(*fg))
            # Font leggermente più piccolo per lasciare spazio alle emoji
            font = wx.Font(wx.FontInfo(8).FaceName('Segoe UI Emoji')
                           if wx.Platform == '__WXMSW__'
                           else wx.FontInfo(8))
            dc.SetFont(font)
            tw, th = dc.GetTextExtent(label)
            dc.DrawText(label, max(0, (16 - tw) // 2), max(0, (16 - th) // 2))
            dc.SelectObject(wx.NullBitmap)
            return bmp

        # ✅ verde scuro su bianco — ChordPro ufficiale
        img_cp = _make_icon(u'\u2705', bg=(235, 250, 235), fg=(30, 130, 30))
        # 🔧 chiave su arancione chiaro — Songpress++ esclusivo
        img_sp = _make_icon(u'\U0001F527', bg=(255, 240, 220), fg=(180, 90, 0))
        self.text.RegisterImage(self._AUTOCOMP_IMG_CHORDPRO,   img_cp)
        self.text.RegisterImage(self._AUTOCOMP_IMG_SPPLUSPLUS, img_sp)

    # Lista completa direttive mostrate nell'intellisense → ChordProDirectives.py
    _CHORDPRO_DIRECTIVES = ChordProDirectives.DIRECTIVES

    def _ShowDirectiveIntellisense(self):
        """Mostra il popup di completamento direttive ChordPro (Ctrl+Space).

        Logica:
        - Legge il testo della riga corrente dal primo carattere fino al cursore.
        - Se trova una '{' aperta (senza '}' successiva), estrae il prefisso
          digitato dopo '{' (solo la parte prima di ':' o ' ').
        - Filtra _CHORDPRO_DIRECTIVES con quel prefisso (case-insensitive).
        - Chiama AutoCompShow() con le corrispondenze ordinate.
        - Se la lista è già attiva (l'utente ha già aperto il popup), la aggiorna.
        """
        stc = self.text

        # Se c'è già un autocomplete attivo, lo chiudiamo per riaprirlo aggiornato
        if stc.AutoCompActive():
            stc.AutoCompCancel()

        pos      = stc.GetCurrentPos()
        line_num = stc.LineFromPosition(pos)
        line_start = stc.PositionFromLine(line_num)
        # Testo dalla riga fino alla posizione cursore
        text_before = stc.GetTextRange(line_start, pos)
        text_after = stc.GetTextRange(pos, stc.GetLineEndPosition(line_num))

        # Cursore dentro una direttiva già scritta (es. "{taste:SOL start=SI |}"):
        # si propongono le opzioni mancanti (middlec=, octave=, ...) o i valori
        # di un'opzione (middlec=|). Se non c'è nulla da proporre, nessun popup.
        ctx = ChordProDirectives.directive_context(text_before, text_after)
        self._intellisenseMode = 'directive'
        if ctx is not None:
            if ctx['kind'] == 'none':
                return
            self._intellisenseMode = ctx['kind']          # 'option' | 'value'
            self._intellisenseDirective = ctx['directive']
            self._intellisenseOption = ctx['option']
            # Separatore '\n': i valori di {meta:} possono contenere spazi.
            stc.AutoCompSetSeparator(ord('\n'))
            stc.AutoCompSetIgnoreCase(True)
            stc.AutoCompSetAutoHide(True)
            stc.AutoCompSetDropRestOfWord(False)
            # I valori di {meta:} restano nel loro ordine (es. anno liturgico)
            # e non in ordine alfabetico.
            stc.AutoCompSetOrder(wx.stc.STC_ORDER_CUSTOM)
            # Scintilla conta il prefisso in byte (lettere accentate = 2)
            stc.AutoCompShow(len(ctx['prefix'].encode('utf-8')),
                             '\n'.join(ctx['items']))
            self._dirListItems = list(ctx['items'])
            self._dirListHasImages = False
            self._StartDirectiveTips()
            return

        # Cerchiamo l'ultima '{' non chiusa nel testo prima del cursore
        brace_pos = text_before.rfind('{')
        if brace_pos == -1:
            # Nessuna parentesi graffa: mostriamo tutte le direttive
            prefix = ''
            typed_len = 0
        else:
            after_brace = text_before[brace_pos + 1:]
            # Se c'è già una '}' dopo l'ultima '{', siamo fuori da una direttiva
            if '}' in after_brace:
                prefix = ''
                typed_len = 0
            else:
                # Il prefisso è quello digitato dopo '{', fino a ':' o spazio
                prefix = after_brace.split(':')[0].split(' ')[0]
                typed_len = len(prefix)

        # Filtra la lista (case-insensitive)
        prefix_lower = prefix.lower()
        matches = sorted(
            d for d in self._CHORDPRO_DIRECTIVES
            if d.startswith(prefix_lower)
        )

        if not matches:
            return

        # Aggiunge il suffisso ?N per mostrare l'icona nel popup:
        #   ?1 = icona "C" azzurra  -> direttiva ChordPro standard
        #   ?2 = icona "S" arancione -> direttiva esclusiva Songpress++
        def _tagged(d):
            img_id = (self._AUTOCOMP_IMG_SPPLUSPLUS
                      if d in self._SONGPRESSPLUSPLUS_DIRECTIVES
                      else self._AUTOCOMP_IMG_CHORDPRO)
            return '%s?%d' % (d, img_id)

        # Scintilla vuole la lista separata da spazi (o da AutoCompSetSeparator)
        # NOTA: il separatore deve essere diverso da '?' usato per le immagini.
        stc.AutoCompSetSeparator(ord(' '))
        stc.AutoCompSetIgnoreCase(True)
        stc.AutoCompSetAutoHide(True)
        stc.AutoCompSetDropRestOfWord(False)
        stc.AutoCompShow(typed_len, ' '.join(_tagged(d) for d in matches))
        self._dirListItems = list(matches)
        self._dirListHasImages = True
        self._StartDirectiveTips()

    # ── Tooltip descrittivo per le voci del popup intellisense ──────────────
    # Non si usa CallTipShow: Scintilla chiude la lista di autocompletamento
    # quando compare un calltip. Si usa invece un wx.PopupWindow, aggiornato
    # da un timer che segue la voce evidenziata.
    def _StartDirectiveTips(self):
        # Guida disattivata nelle Opzioni (o intellisense spento): la lista di
        # completamento resta, ma non compare il tooltip descrittivo.
        if not getattr(self.pref, 'showIntellisenseHelp', True):
            self._StopDirectiveTips()
            return
        if getattr(self, '_dirTipTimer', None) is None:
            self._dirTipTimer = wx.Timer()
            self._dirTipTimer.Bind(wx.EVT_TIMER, self._OnDirectiveTipTimer)
        self._dirTipLast = None
        self._dirTipFirst = 0     # indice della prima voce visibile nella lista
        if not self._dirTipTimer.IsRunning():
            self._dirTipTimer.Start(150)

    def _StopDirectiveTips(self):
        t = getattr(self, '_dirTipTimer', None)
        try:
            if t is not None and t.IsRunning():
                t.Stop()
        except RuntimeError:
            pass
        self._dirTipLast = None
        self._HideDirectiveTip()

    def _HideDirectiveTip(self):
        win = getattr(self, '_dirTipWin', None)
        if win is None:
            return
        try:
            if win.IsShown():
                win.Hide()
        except RuntimeError:
            # La finestra e' gia' stata distrutta (chiusura del programma):
            # il timer puo' scattare un'ultima volta dopo la distruzione.
            self._dirTipWin = None

    def _OnDirectiveTipTimer(self, evt):
        stc = self.text
        try:
            if not stc.AutoCompActive():
                self._StopDirectiveTips()
                return
            current = stc.AutoCompGetCurrentText()
        except Exception:
            self._StopDirectiveTips()
            return
        # il testo può contenere il suffisso immagine '?N'
        current = current.split('?')[0].strip()
        # Segue lo scorrimento della lista: serve a sapere a quale riga
        # (visibile) corrisponde la voce evidenziata.
        try:
            idx = stc.AutoCompGetCurrent()
            rows = max(1, min(len(getattr(self, '_dirListItems', [])) or 1,
                              stc.AutoCompGetMaxHeight()))
            first = getattr(self, '_dirTipFirst', 0)
            if idx < first:
                first = idx
            elif idx >= first + rows:
                first = idx - rows + 1
            self._dirTipFirst = max(0, first)
            self._dirTipIdx = idx
        except Exception:
            self._dirTipIdx = 0
        if current == self._dirTipLast:
            return
        self._dirTipLast = current
        from . import ChordProDirectiveHelp
        if getattr(self, '_intellisenseMode', 'directive') == 'directive':
            text = ChordProDirectiveHelp.get_directive_help(current)
        elif self._intellisenseMode == 'value':
            text = ChordProDirectiveHelp.get_value_help(
                getattr(self, '_intellisenseDirective', ''),
                getattr(self, '_intellisenseOption', ''), current)
        else:
            directive = getattr(self, '_intellisenseDirective', '')
            if directive == 'meta':
                # La guida e' indicizzata sulla chiave interna del campo
                current_key = _meta_canonical_key(current)
            else:
                current_key = current
            text = ChordProDirectiveHelp.get_option_help(directive, current_key)
        if not text:
            self._HideDirectiveTip()
            return
        self._ShowDirectiveTip(text)

    def _GetAutoCompListRect(self):
        """Rettangolo (in coordinate schermo) della lista di completamento di
        Scintilla, o None se non lo si puo' ricavare. Solo Windows: la lista e'
        una finestra nativa di classe 'ListBoxX'."""
        if wx.Platform != '__WXMSW__':
            return None
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.WinDLL('user32', use_last_error=True)
            proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            # argtypes espliciti: senza, gli HWND a 64 bit vengono troncati
            user32.EnumWindows.argtypes = [proto, wintypes.LPARAM]
            user32.IsWindowVisible.argtypes = [wintypes.HWND]
            user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
            user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
            found = []

            def _cb(hwnd, _lp):
                if user32.IsWindowVisible(hwnd):
                    buf = ctypes.create_unicode_buffer(64)
                    user32.GetClassNameW(hwnd, buf, 64)
                    # Scintilla: 'ListBoxX' (a volte con suffisso)
                    if buf.value.startswith('ListBoxX'):
                        r = wintypes.RECT()
                        if user32.GetWindowRect(hwnd, ctypes.byref(r)):
                            found.append(wx.Rect(r.left, r.top,
                                                 r.right - r.left, r.bottom - r.top))
                return True

            user32.EnumWindows(proto(_cb), 0)
            return found[0] if found else None
        except Exception:
            return None

    def _ShowDirectiveTip(self, text):
        """Mostra la descrizione della voce evidenziata A DESTRA della lista,
        alla stessa altezza della voce, in corsivo e con un colore diverso
        (non e' un tooltip giallo: sembra una nota a fianco al comando).

        Scintilla non permette font/colori diversi dentro la lista, quindi si
        usa una piccola finestra senza bordi posizionata accanto alla lista.
        Larghezza e altezza della lista sono stimate dalle voci mostrate."""
        stc = self.text
        # Colori in base al tema (sfondo dell'editor chiaro o scuro)
        bg_ed = stc.StyleGetBackground(wx.stc.STC_STYLE_DEFAULT)
        dark = (bg_ed.Red() * 299 + bg_ed.Green() * 587 + bg_ed.Blue() * 114) / 1000.0 < 128
        if dark:
            bg, fg, border = wx.Colour(37, 42, 52), wx.Colour(140, 185, 235), wx.Colour(80, 90, 110)
        else:
            bg, fg, border = wx.Colour(244, 248, 255), wx.Colour(30, 95, 170), wx.Colour(190, 205, 225)

        win = getattr(self, '_dirTipWin', None)
        if win is None:
            win = wx.PopupWindow(self.frame, wx.BORDER_NONE)
            lbl = wx.StaticText(win, label='', pos=(8, 3))
            font = lbl.GetFont()
            font.SetStyle(wx.FONTSTYLE_ITALIC)
            if sys.platform.startswith('linux'):
                # wxGTK: 14 px assoluti risultano minuscoli: si usa il corpo
                # del font di sistema (in punti), con minimo 11 pt.
                sys_font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
                font.SetPointSize(max(sys_font.GetPointSize(), 11))
            else:
                font.SetPixelSize(wx.Size(0, 14))     # altezza carattere 14 px
            lbl.SetFont(font)
            win._lbl = lbl
            self._dirTipWin = win
        win.SetBackgroundColour(border)          # 1 px di cornice sottile
        win._lbl.SetBackgroundColour(bg)
        win._lbl.SetForegroundColour(fg)
        lbl = win._lbl
        # Il testo puo' avere un esempio dopo '\n': resta sulla seconda riga.
        lbl.SetLabel(text)
        lbl.Wrap(self.frame.FromDIP(300))
        sz = lbl.GetBestSize()
        pad_x, pad_y = 8, 3
        lbl.SetSize((sz.width + 2 * pad_x, sz.height + 2 * pad_y))
        lbl.SetPosition((1, 1))
        win.SetSize((sz.width + 2 * pad_x + 2, sz.height + 2 * pad_y + 2))

        # ── Geometria della lista di Scintilla ───────────────────────────
        items = getattr(self, '_dirListItems', []) or []
        has_img = getattr(self, '_dirListHasImages', False)
        n = len(items)
        max_rows = max(1, stc.AutoCompGetMaxHeight())
        rows = max(1, min(n, max_rows))
        w, h = win.GetSize().width, win.GetSize().height
        disp_i = wx.Display.GetFromWindow(stc)
        area = wx.Display(disp_i if disp_i >= 0 else 0).GetClientArea()

        real = self._GetAutoCompListRect()
        if real is not None:
            # Rettangolo vero della lista (Windows): il bordo destro e' esatto
            list_left, list_top = real.x, real.y
            list_right = real.x + real.width
            row_h = max(1.0, real.height / float(rows))
        else:
            # Stima dalle voci mostrate (altre piattaforme)
            row_h = max(stc.TextHeight(0), 16 if has_img else 0) + 4
            longest = max((stc.TextWidth(wx.stc.STC_STYLE_DEFAULT, i) for i in items), default=60)
            scroll_w = wx.SystemSettings.GetMetric(wx.SYS_VSCROLL_X) if n > max_rows else 0
            list_w = longest + (22 if has_img else 4) + max(scroll_w, 0) + 14
            list_h = rows * row_h + 4
            pos = stc.AutoCompPosStart()
            pt = stc.PointFromPosition(pos)
            line_h = stc.TextHeight(stc.LineFromPosition(pos))
            screen_pt = stc.ClientToScreen(pt)
            # Scintilla apre la lista sotto la riga se ci sta tutta, altrimenti sopra
            # (tolleranza di una riga: la stima dell'altezza tende a eccedere)
            below = (area.GetBottom() - (screen_pt.y + line_h)) >= (list_h - row_h)
            list_left = screen_pt.x
            list_right = screen_pt.x + list_w
            list_top = (screen_pt.y + line_h) if below else (screen_pt.y - list_h)

        # Riga della voce evidenziata (dentro la parte visibile della lista)
        vis_row = max(0, min(rows - 1,
                             getattr(self, '_dirTipIdx', 0) - getattr(self, '_dirTipFirst', 0)))
        row_top = int(list_top + vis_row * row_h)
        # Una sola riga di testo: la nota ha l'altezza della riga e il testo
        # resta centrato, cosi' sta "attaccata" alla voce.
        if h < row_h:
            h = int(row_h)
            win.SetSize((w, h))
            lbl.SetPosition((1, max(1, (h - lbl.GetSize().height) // 2)))
        y = row_top + max(0, (int(row_h) - h) // 2) if h <= row_h else row_top
        # Attaccata al bordo destro della lista; se non c'e' spazio, a sinistra.
        x = list_right
        if x + w > area.GetRight():
            x = list_left - w
        if x < area.x:
            x = max(area.x, area.GetRight() - w)
        y = min(max(area.y, y), area.GetBottom() - h)
        win.SetPosition((x, y))
        win.Show()
        stc.SetFocus()

    # ── Guida al passaggio del mouse ────────────────────────────────────────
    # Quando il mouse si ferma su una direttiva, un'opzione o un valore
    # ({taste: DO start=DO}, "# {print_options: ... scale=100}") compare una
    # piccola nota sotto il termine, con lo stesso aspetto della guida
    # dell'intellisense. Si attiva/disattiva dal menu Visualizza (icona "?").
    # I testi vengono da ChordProDirectiveHelp.find_help_at().
    # Gli handler "dwell" dell'Editor (anteprima colori) chiamano sempre
    # evt.Skip(): i due meccanismi convivono, e sopra una sigla colore resta
    # solo l'anteprima colore.
    _HOVER_HELP_CFG_PATH = '/Editor'
    _HOVER_HELP_CFG_KEY = 'hover_help'

    def _ReadHoverHelp(self):
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath(self._HOVER_HELP_CFG_PATH)
                return cfg.ReadBool(self._HOVER_HELP_CFG_KEY, True)
            finally:
                cfg.SetPath(old)
        except Exception:
            return True

    def _WriteHoverHelp(self, value):
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath(self._HOVER_HELP_CFG_PATH)
                cfg.WriteBool(self._HOVER_HELP_CFG_KEY, bool(value))
                cfg.Flush()
            finally:
                cfg.SetPath(old)
        except Exception:
            pass

    def _SetupHoverHelp(self):
        """Collega gli eventi dwell dell'editor (chiamata dopo la creazione)."""
        self._hoverHelpOn = self._ReadHoverHelp()
        self._hoverTipWin = None
        stc = self.text
        if not hasattr(wx, 'PopupWindow'):
            return                      # piattaforma senza PopupWindow
        try:
            # L'Editor imposta gia' 400 ms per l'anteprima colore; se non l'ha
            # fatto (SC_TIME_FOREVER = dwell disattivato) lo imposto qui.
            if stc.GetMouseDwellTime() >= 10000000:
                stc.SetMouseDwellTime(400)
        except Exception:
            return
        stc.Bind(wx.stc.EVT_STC_DWELLSTART, self._OnHoverDwellStart)
        stc.Bind(wx.stc.EVT_STC_DWELLEND, self._OnHoverHide)
        stc.Bind(wx.stc.EVT_STC_UPDATEUI, self._OnHoverHide)   # testo/scroll
        stc.Bind(wx.EVT_LEAVE_WINDOW, self._OnHoverHide)
        stc.Bind(wx.EVT_MOUSEWHEEL, self._OnHoverHide)
        stc.Bind(wx.EVT_MOTION, self._OnHoverMotion)

    def _ApplyHoverHelpMenuIcon(self):
        """Icona della voce di menu: prima scelta img/vector/question_guide.svg,
        ripiego il PNG 16x16 gia' impostato dall'XRC."""
        try:
            item = self.menuBar.FindItemById(self._showHoverHelpMenuId)
            if item is None:
                return
            svg = glb.AddPath('img/vector/question_guide.svg')
            if os.path.isfile(svg):
                bb = wx.BitmapBundle.FromSVGFile(svg, wx.Size(16, 16))
                if bb.IsOk():
                    item.SetBitmap(bb)
        except Exception:
            pass

    def _SyncHoverHelpUI(self):
        """Allinea voce di menu e pulsante della view toolbar allo stato."""
        on = getattr(self, '_hoverHelpOn', True)
        # L'anteprima colore (Editor.py) legge questo stato: deve comparire
        # solo con la guida al passaggio del mouse attiva.
        try:
            self.text.hover_help_on = on
        except (RuntimeError, AttributeError):
            pass
        try:
            if self.menuBar.FindItemById(self._showHoverHelpMenuId) is not None:
                self.menuBar.Check(self._showHoverHelpMenuId, on)
            tid = getattr(self, 'hoverHelpViewToolId', None)
            if tid is not None and self.viewToolBar.FindTool(tid) is not None:
                self.viewToolBar.ToggleTool(tid, on)
                self.viewToolBar.Refresh()
        except (RuntimeError, AttributeError):
            pass

    def OnToggleHoverHelp(self, evt):
        # menu e toolbar condividono lo stesso id: si inverte lo stato
        # (non ci si fida di evt.IsChecked) e si riallineano entrambi
        self._hoverHelpOn = not getattr(self, '_hoverHelpOn', True)
        self._WriteHoverHelp(self._hoverHelpOn)
        self._SyncHoverHelpUI()
        if not self._hoverHelpOn:
            self._HideHoverHelp()
            self._SetHelpCursor(False)

    def _OnHoverHide(self, evt):
        self._HideHoverHelp()
        if evt.GetEventType() == wx.EVT_LEAVE_WINDOW.typeId:
            self._SetHelpCursor(False)  # uscendo dall'editor: cursore normale
        evt.Skip()

    def _HideHoverHelp(self):
        win = getattr(self, '_hoverTipWin', None)
        if win is None:
            return
        try:
            if win.IsShown():
                win.Hide()
        except RuntimeError:
            # finestra gia' distrutta (chiusura del programma)
            self._hoverTipWin = None

    def _OnHoverDwellStart(self, evt):
        evt.Skip()
        try:
            self._ShowHoverHelpAt(evt.GetPosition())
        except Exception:
            # una guida a comparsa non deve mai disturbare la scrittura
            self._HideHoverHelp()

    def _HoverHelpFor(self, pos):
        """Guida per il termine alla posizione STC *pos*:
        (testo, posizione STC d'inizio del termine, riga) oppure None."""
        stc = self.text
        if pos is None or pos < 0:
            return None
        # Sopra una sigla colore c'e' gia' l'anteprima colore dell'Editor.
        colour_at = getattr(stc, '_colour_at_position', None)
        if colour_at is not None and colour_at(pos) is not None:
            return None
        line = stc.LineFromPosition(pos)
        if pos >= stc.GetLineEndPosition(line):
            return None                 # oltre l'ultimo carattere della riga
        line_start = stc.PositionFromLine(line)
        text = stc.GetLine(line)
        # Le posizioni STC sono in byte (UTF-8), find_help_at lavora in caratteri.
        col = len(stc.GetTextRange(line_start, pos))
        from . import ChordProDirectiveHelp
        ChordProDirectiveHelp.set_notation(
            self.pref.notations[0] if self.pref.notations else None)
        found = ChordProDirectiveHelp.find_help_at(text, col)
        if not found:
            return None
        tip, c0, _c1 = found
        return tip, line_start + len(text[:c0].encode('utf-8')), line

    def _ShowHoverHelpAt(self, pos):
        stc = self.text
        if not getattr(self, '_hoverHelpOn', True) or stc.AutoCompActive():
            self._HideHoverHelp()
            return
        info = self._HoverHelpFor(pos)
        if info is None:
            self._HideHoverHelp()
            return
        tip, start, line = info
        pt = stc.PointFromPosition(start)
        self._ShowHoverTip(tip, stc.ClientToScreen(wx.Point(pt.x, pt.y)),
                           stc.TextHeight(line))

    # Cursore del mouse: sopra un termine che ha una guida passa da cursore di
    # testo a freccia (Scintilla non offre altre forme), cosi' si capisce che
    # fermandosi compare la descrizione.
    def _SetHelpCursor(self, on):
        if on == getattr(self, '_helpCursorOn', False):
            return
        self._helpCursorOn = on
        try:
            self.text.SetSTCCursor(wx.stc.STC_CURSORARROW if on
                                   else wx.stc.STC_CURSORNORMAL)
        except RuntimeError:
            pass                        # editor gia' distrutto

    def _OnHoverMotion(self, evt):
        evt.Skip()
        if evt.Dragging() or evt.LeftIsDown():
            return                      # selezione in corso: non toccare il cursore
        try:
            on = False
            if getattr(self, '_hoverHelpOn', True):
                pos = self.text.PositionFromPointClose(evt.GetX(), evt.GetY())
                on = self._HoverHelpFor(pos) is not None
            self._SetHelpCursor(on)
        except Exception:
            self._SetHelpCursor(False)

    def _ShowHoverTip(self, text, anchor, line_h):
        """Mostra *text* sotto il termine (sopra se sotto non c'e' spazio).
        *anchor* = angolo in alto a sinistra del termine, in coordinate schermo."""
        stc = self.text
        # Stessi colori della guida dell'intellisense (tema chiaro/scuro)
        bg_ed = stc.StyleGetBackground(wx.stc.STC_STYLE_DEFAULT)
        dark = (bg_ed.Red() * 299 + bg_ed.Green() * 587 + bg_ed.Blue() * 114) / 1000.0 < 128
        if dark:
            bg, fg, border = wx.Colour(37, 42, 52), wx.Colour(140, 185, 235), wx.Colour(80, 90, 110)
        else:
            bg, fg, border = wx.Colour(244, 248, 255), wx.Colour(30, 95, 170), wx.Colour(190, 205, 225)

        win = getattr(self, '_hoverTipWin', None)
        if win is None:
            win = wx.PopupWindow(self.frame, wx.BORDER_NONE)
            lbl = wx.StaticText(win, label='', pos=(8, 3))
            font = lbl.GetFont()
            font.SetStyle(wx.FONTSTYLE_ITALIC)
            if sys.platform.startswith('linux'):
                # wxGTK: 14 px assoluti risultano minuscoli (schermi con
                # scala/DPI alti): si usa il corpo del font di sistema,
                # che segue le impostazioni del desktop, con minimo 11 pt
                # (come la guida dell'intellisense).
                sys_font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
                font.SetPointSize(max(sys_font.GetPointSize(), 11))
            else:
                font.SetPixelSize(wx.Size(0, 14))
            lbl.SetFont(font)
            win._lbl = lbl
            self._hoverTipWin = win
        lbl = win._lbl
        win.SetBackgroundColour(border)          # 1 px di cornice
        lbl.SetBackgroundColour(bg)
        lbl.SetForegroundColour(fg)
        lbl.SetLabel(text)                       # puo' avere un esempio dopo '\n'
        lbl.Wrap(self.frame.FromDIP(300))
        sz = lbl.GetBestSize()
        pad_x, pad_y = 8, 3
        lbl.SetSize((sz.width + 2 * pad_x, sz.height + 2 * pad_y))
        lbl.SetPosition((1, 1))
        w, h = sz.width + 2 * pad_x + 2, sz.height + 2 * pad_y + 2
        win.SetSize((w, h))

        disp_i = wx.Display.GetFromWindow(stc)
        area = wx.Display(disp_i if disp_i >= 0 else 0).GetClientArea()
        x, y = anchor.x, anchor.y + line_h + 1
        if y + h > area.GetBottom():             # niente spazio sotto: sopra
            y = anchor.y - h - 1
        x = max(area.x, min(x, area.GetRight() - w))
        y = max(area.y, y)
        win.SetPosition((x, y))
        # Mostrare la finestra puo' togliere il fuoco all'editor: lo si
        # ripristina solo se lo aveva, per non rubarlo ad altri controlli.
        had_focus = wx.Window.FindFocus() is stc
        win.Show()
        if had_focus:
            stc.SetFocus()

    # Direttive che non accettano valore (si chiudono con '}' direttamente)
    _DIRECTIVES_NO_VALUE = ChordProDirectives.DIRECTIVES_NO_VALUE

    def _OnIntellisenseSelection(self, evt):
        """Gestisce la selezione dall'autocomplete ChordPro.

        EVT_STC_AUTOCOMP_SELECTION scatta PRIMA che Scintilla inserisca il testo
        selezionato. Usare wx.CallAfter garantisce che il suffisso venga aggiunto
        solo dopo che Scintilla ha completato l'inserimento.
        """
        directive = evt.GetText().lower()
        self._StopDirectiveTips()
        mode = getattr(self, '_intellisenseMode', 'directive')
        if mode != 'directive':
            # Opzione o valore dentro una direttiva: nessun suffisso ':|}'.
            # Scelta un'opzione con valori (es. "middlec=") si apre subito
            # il popup dei valori.
            chosen = directive.split('?')[0].strip()
            if getattr(self, '_intellisenseDirective', '') == 'meta':
                if mode == 'value':
                    wx.CallAfter(self._JoinMetaValue,
                                 evt.GetText().split('?')[0])
                else:
                    wx.CallAfter(self._OpenMetaValues)
            elif (mode == 'option' and chosen.endswith('=') and
                    ChordProDirectives.option_values(
                        getattr(self, '_intellisenseDirective', ''), chosen[:-1])):
                wx.CallAfter(self._ShowDirectiveIntellisense)
            evt.Skip()
            return
        wx.CallAfter(self._ApplyDirectiveSuffix, directive)
        evt.Skip()   # lascia che Scintilla proceda con l'inserimento normale

    def _JoinMetaValue(self, value):
        """Dopo l'inserimento di un valore di {meta:} sistema il separatore:
        spazio dopo il nome del campo, ", " tra un valore e il successivo."""
        stc = self.text
        pos = stc.GetCurrentPos()
        line_start = stc.PositionFromLine(stc.LineFromPosition(pos))
        before = stc.GetTextRange(line_start, pos)
        if not before.endswith(value):
            return
        head = before[:-len(value)]
        base, sep = ChordProDirectives.meta_value_separator(head)
        if base + sep == head:
            return
        # le posizioni di Scintilla sono in byte
        start = line_start + len(base.encode('utf-8'))
        end = line_start + len(head.encode('utf-8'))
        stc.SetTargetStart(start)
        stc.SetTargetEnd(end)
        stc.ReplaceTarget(sep)
        stc.GotoPos(pos + len(sep.encode('utf-8')) - (end - start))

    def _OpenMetaValues(self):
        """Scelto il nome di un campo {meta:}, aggiunge lo spazio e apre subito
        l'elenco dei suoi valori."""
        stc = self.text
        pos = stc.GetCurrentPos()
        if stc.GetTextRange(pos, stc.PositionAfter(pos)) in (u'}', u''):
            stc.InsertText(pos, u' ')
            stc.GotoPos(pos + 1)
            self._ShowDirectiveIntellisense()

    def _ApplyDirectiveSuffix(self, directive):
        """Aggiunge ':|}' o '}' dopo la direttiva appena inserita da Scintilla
        e posiziona il cursore nel punto giusto per digitare il valore.
        Chiamata tramite wx.CallAfter, quindi il testo è già aggiornato."""
        stc = self.text

        pos = stc.GetCurrentPos()
        char_after = stc.GetTextRange(pos, stc.PositionAfter(pos))

        # Se la direttiva è già seguita da ':' o '}' l'utente stava modificando
        # una direttiva esistente: non toccare nulla.
        if char_after == ':':
            return

        line_num   = stc.LineFromPosition(pos)
        line_start = stc.PositionFromLine(line_num)
        text_before = stc.GetTextRange(line_start, pos)
        has_open_brace = '{' in text_before and text_before.rfind('{') > text_before.rfind('}')

        if directive in self._DIRECTIVES_NO_VALUE:
            # Direttiva senza valore: chiude con '}'
            if char_after == '}':
                stc.GotoPos(stc.PositionAfter(pos))
            elif has_open_brace:
                stc.InsertText(pos, '}')
                stc.GotoPos(pos + 1)
            else:
                dir_len = len(directive)
                stc.SetTargetStart(pos - dir_len)
                stc.SetTargetEnd(pos)
                stc.ReplaceTarget('{' + directive + '}')
                stc.GotoPos(pos - dir_len + len('{' + directive + '}'))
        else:
            # Direttiva con valore: aggiunge ':|}' e seleziona il placeholder
            if char_after == '}':
                # '}' presente ma manca ':valore' — sostituisce '}' con ':|}'
                pos_close = stc.PositionAfter(pos)
                stc.SetTargetStart(pos)
                stc.SetTargetEnd(pos_close)
                stc.ReplaceTarget(':|')
                stc.InsertText(pos + 2, '}')
                stc.GotoPos(pos + 1)
                stc.SetSelection(pos + 1, pos + 2)
            elif has_open_brace:
                stc.InsertText(pos, ':|}')
                stc.GotoPos(pos + 1)
                stc.SetSelection(pos + 1, pos + 2)
            else:
                full = '{' + directive + ':|}' 
                dir_len = len(directive)
                stc.SetTargetStart(pos - dir_len)
                stc.SetTargetEnd(pos)
                stc.ReplaceTarget(full)
                cursor_pos = pos - dir_len + len('{' + directive + ':')
                stc.GotoPos(cursor_pos)
                stc.SetSelection(cursor_pos, cursor_pos + 1)

    def Copy(self):
        self.text.Copy()

    def OnCopy(self, evt):
        self.Copy()

    def OnCopyOnlyText(self, evt):
        self.text.CopyOnlyText()

    def _setStatus(self, msg, clear_after_ms=None):
        """Scrive un messaggio nella status bar, se presente (best-effort).

        Se `clear_after_ms` è indicato (in millisecondi), il messaggio viene
        cancellato automaticamente dopo quel tempo tramite _statusTimer
        (lo stesso timer usato per gli altri messaggi temporizzati).
        """
        try:
            if getattr(self, 'statusBar', None):
                self.statusBar.SetStatusText(msg, 0)
                if clear_after_ms:
                    timer = getattr(self, '_statusTimer', None)
                    if timer is not None:
                        timer.StartOnce(clear_after_ms)
        except Exception:
            pass

    @staticmethod
    def _bitmap_to_png_bytes(bmp):
        """Converte un wx.Bitmap in bytes PNG."""
        img = bmp.ConvertToImage()
        with temp_dir() as path:
            fp = os.path.join(path, 'clip.png')
            img.SaveFile(fp, wx.BITMAP_TYPE_PNG)
            with open(fp, 'rb') as f:
                return f.read()

    @staticmethod
    def _copy_bytes_wayland(data, mime):
        """Mette `data` (bytes) sulla clipboard Wayland con wl-copy, tipo `mime`.

        La clipboard immagine di wxGTK su Wayland non registra i formati immagine
        (advertisa solo testo), quindi usiamo wl-copy, lo strumento nativo di
        Wayland. Restituisce True se wl-copy ha accettato i dati.
        """
        import shutil
        import subprocess
        exe = shutil.which('wl-copy')
        if not exe:
            return False
        try:
            subprocess.run([exe, '--type', mime],
                           input=data, check=True, timeout=10)
            return True
        except Exception:
            return False

    @staticmethod
    def _is_wayland():
        """True se la sessione grafica corrente è Wayland (non X11).

        Nota: dipende solo da WAYLAND_DISPLAY / XDG_SESSION_TYPE, quindi resta
        True anche col wrapper GDK_BACKEND=x11 (che non tocca queste variabili).
        È volutamente la stessa condizione usata da CopyAsImage per scegliere il
        percorso wl-copy, così l'etichetta del menu e il formato realmente
        copiato non possono divergere.
        """
        return bool(os.environ.get('WAYLAND_DISPLAY')) or \
            os.environ.get('XDG_SESSION_TYPE', '').lower() == 'wayland'

    def CopyAsImage(self):
        if platform.system() == 'Windows':
            # Windows Metafile (funziona già: lasciato invariato)
            dc = wx.MetafileDC()
            self.DrawOnDC(dc)
            m = dc.Close()
            m.SetClipboard(dc.MaxX(), dc.MaxY())
            # Conferma breve (3 s) nella status bar, come su Linux/macOS.
            self._setStatus(
                _("Copied to the clipboard as a vector image."), 3000)
            return

        # --- Linux / macOS --------------------------------------------------
        # Genera i dati immagine (SVG + PNG). Se qualcosa va storto qui, mostra
        # l'errore invece di fallire in silenzio.
        try:
            size = self.ComputeRenderedSize()

            # SVG (vettoriale)
            with temp_dir() as path:
                fp = os.path.join(path, 'temp.svg')
                self.SaveSvg(fp, size=size)
                with open(fp, 'rb') as f:
                    svg_bytes = f.read()

            # PNG (bitmap)
            bmp = self.RenderAsPng(scale=2, size=size)
        except Exception:
            import traceback
            wx.MessageBox(
                _("Could not build the image to copy:\n\n") + traceback.format_exc(),
                _("Songpress++"), wx.OK | wx.ICON_ERROR)
            return

        # Su Wayland la clipboard immagine di wxGTK non funziona (registra solo
        # testo): usiamo wl-copy. Su X11/macOS usiamo la clipboard di wx.
        is_wayland = self._is_wayland()

        if is_wayland:
            import shutil
            if not shutil.which('wl-copy'):
                wx.MessageBox(
                    _("On Wayland, copying an image needs the 'wl-clipboard' "
                      "package.\n\nInstall it with:\n    sudo apt install wl-clipboard"),
                    _("Songpress++"), wx.OK | wx.ICON_ERROR)
                return
            png_bytes = self._bitmap_to_png_bytes(bmp)
            if self._copy_bytes_wayland(png_bytes, 'image/png'):
                self._setStatus(
                    _("Copied to the clipboard as an image."), 3000)
            else:
                wx.MessageBox(
                    _("wl-copy could not set the clipboard."),
                    _("Songpress++"), wx.OK | wx.ICON_ERROR)
            return

        # --- X11 / macOS: clipboard di wx (SVG preferito + PNG) -------------
        composite = wx.DataObjectComposite()
        svg_obj = wx.CustomDataObject("image/svg+xml")
        svg_obj.SetData(svg_bytes)
        composite.Add(svg_obj, preferred=True)
        composite.Add(wx.BitmapDataObject(bmp))

        opened = False
        for _attempt in range(5):
            if wx.TheClipboard.Open():
                opened = True
                break
            wx.MilliSleep(60)
        if not opened:
            wx.MessageBox(
                _("Could not access the system clipboard."),
                _("Songpress++"), wx.OK | wx.ICON_ERROR)
            return

        ok = False
        try:
            ok = wx.TheClipboard.SetData(composite)
        finally:
            wx.TheClipboard.Close()
        try:
            wx.TheClipboard.Flush()
        except Exception:
            pass

        if ok:
            self._setStatus(
                _("Copied to the clipboard as a vector image."), 3000)
        else:
            wx.MessageBox(
                _("The clipboard refused the image data."),
                _("Songpress++"), wx.OK | wx.ICON_ERROR)

    def OnCopyAsImage(self, evt):
        self.CopyAsImage()

    def _OnPreviewRefreshButton(self):
        """Callback del pulsante "Aggiorna Pagina Songpress++": restituisce il
        testo corrente da ridisegnare e conferma per 3 s nella status bar."""
        text = self._get_display_text()
        self._setStatus(_("Songpress++ page updated."), 3000)
        return text

    def _LocalizeClipboardMenuLabel(self):
        """Adatta l'etichetta della voce 'Esporta negli appunti…' al backend.

        La copia produce un vettoriale (SVG preferito / WMF su Windows) solo su
        X11/macOS/Windows; su Wayland la clipboard riceve un PNG raster. Perciò
        la parola 'vettoriale' viene mostrata solo quando NON siamo su Wayland,
        coerentemente con la status bar. L'acceleratore già presente nella voce
        (es. Ctrl+D) viene preservato.
        """
        try:
            if not getattr(self, '_is_wayland', None) or not self._is_wayland():
                return  # X11/macOS/Windows: resta l'etichetta 'vettoriale' dell'XRC
            mid = getattr(self, 'exportToClipboardAsAVectorImage', None)
            bar = getattr(self, 'menuBar', None)
            if not mid or bar is None:
                return
            item = bar.FindItemById(mid)
            if item is None:
                return
            old = item.GetItemLabel()  # può contenere '\t<acceleratore>'
            accel = ('\t' + old.split('\t', 1)[1]) if '\t' in old else ''
            item.SetItemLabel(_("Export to &clipboard as an image") + accel)
        except Exception:
            pass

    def OnPaste(self, evt):
        self.text.Paste()

    def OnPasteChords(self, evt):
        self.text.PasteChords()

    # ------------------------------------------------------------------
    # Propagate chords from first verse / first chorus to all matching
    # blocks (same type, same number of content lines).
    #
    # Verse formats supported:
    #   1. Plain blocks separated by blank lines (no directive)
    #   2. {start_of_verse} ... {end_of_verse}  (also sov/eov)
    #   3. {verse}  (single-line tag: treats the following plain block
    #                as the verse body)
    # Chorus formats supported:
    #   {start_of_chorus} ... {end_of_chorus}  (also soc/eoc)
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_chordpro_blocks(text):
        """
        Parse ChordPro text into a list of blocks.

        Each block is a dict with keys:
          'type'  : 'verse' | 'chorus' | 'header' | 'blank'
          'lines' : list of raw lines (newline stripped)
          'start' : index of first line in the full line list

        For tagged blocks ({sov}…{eov}, {soc}…{eoc}) the delimiter
        lines are included in 'lines' and excluded from the content
        count when building the chord map (see _propagate_chords).

        For plain verse blocks (no delimiter) all lines are content.

        For {verse}-tagged blocks the {verse} directive line is stored
        as a separate 'header' block immediately before the 'verse'
        block that follows it, so the verse content lines are plain.
        """
        import re
        lines = text.split('\n')
        blocks = []
        i = 0

        SOV = re.compile(r'^\s*\{(?:sov|start_of_verse|start_verse(?:_num)?)\b[^}]*\}', re.IGNORECASE)
        EOV = re.compile(r'^\s*\{(?:eov|end_of_verse|end_verse(?:_num)?)\b[^}]*\}',     re.IGNORECASE)
        SOC = re.compile(r'^\s*\{(?:soc|start_of_chorus|start_chorus)\b[^}]*\}',        re.IGNORECASE)
        EOC = re.compile(r'^\s*\{(?:eoc|end_of_chorus|end_chorus)\b[^}]*\}',            re.IGNORECASE)
        # {verse} or {verse:label}
        VERSE_TAG  = re.compile(r'^\s*\{verse(?:[:\s][^}]*)?\}',   re.IGNORECASE)
        # {chorus} single-tag (without soc/eoc)
        CHORUS_TAG = re.compile(r'^\s*\{chorus(?:[:\s][^}]*)?\}',  re.IGNORECASE)
        DIRECTIVE  = re.compile(r'^\s*\{[^}]+\}',                  re.IGNORECASE)
        # {beats_time: ...} e' una direttiva "trasparente": sta fra una riga di
        # accordi e l'altra ma non deve spezzare la strofa in blocchi da 1 riga.
        BEATS      = re.compile(r'^\s*\{\s*beats_time\b[^}]*\}\s*(?:#.*)?$', re.IGNORECASE)
        COMMENT    = re.compile(r'^\s*#')
        # paired block delimiters whose content must NOT be treated as verse
        # (start_chord/end_chord, grid/end_grid, tab/end_tab, bridge, etc.)
        SOB = re.compile(
            r'^\s*\{(?:start_chord|start_bridge|start_of_bridge|sob|start_of_tab|sot'
            r'|start_of_grid|sog|grid)[^}]*\}',
            re.IGNORECASE,
        )
        EOB = re.compile(
            r'^\s*\{(?:end_chord|end_bridge|end_of_bridge|eob|end_of_tab|eot'
            r'|end_of_grid|eog)\s*\}',
            re.IGNORECASE,
        )

        while i < len(lines):
            line = lines[i]

            # --- paired non-verse blocks (start_chord/end_chord, grid, tab, bridge…) ---
            # treat their entire content as header so it is never mistaken for a verse
            if SOB.match(line):
                block_lines = [line]
                i += 1
                while i < len(lines):
                    block_lines.append(lines[i])
                    if EOB.match(lines[i]):
                        i += 1
                        break
                    i += 1
                blocks.append({'type': 'header', 'lines': block_lines,
                                'start': i - len(block_lines), 'tagged': False})
                continue

            # --- {start_of_verse} … {end_of_verse} ---
            if SOV.match(line):
                block_lines = [line]
                i += 1
                while i < len(lines):
                    block_lines.append(lines[i])
                    if EOV.match(lines[i]):
                        i += 1
                        break
                    i += 1
                blocks.append({'type': 'verse', 'lines': block_lines,
                                'start': i - len(block_lines),
                                'tagged': True})
                continue

            # --- {start_of_chorus} … {end_of_chorus} ---
            if SOC.match(line):
                block_lines = [line]
                i += 1
                while i < len(lines):
                    block_lines.append(lines[i])
                    if EOC.match(lines[i]):
                        i += 1
                        break
                    i += 1
                blocks.append({'type': 'chorus', 'lines': block_lines,
                                'start': i - len(block_lines),
                                'tagged': True})
                continue

            # --- {verse} single tag: emit header, then collect following plain lines ---
            if VERSE_TAG.match(line):
                blocks.append({'type': 'header', 'lines': [line], 'start': i, 'tagged': False})
                i += 1
                # collect the plain-text verse body that follows
                body = []
                while i < len(lines):
                    l = lines[i]
                    if (l.strip() == '' or SOV.match(l) or SOC.match(l)
                            or VERSE_TAG.match(l) or CHORUS_TAG.match(l)
                            or EOV.match(l) or EOC.match(l)
                            or DIRECTIVE.match(l) or COMMENT.match(l)):
                        break
                    body.append(l)
                    i += 1
                if body:
                    blocks.append({'type': 'verse', 'lines': body,
                                   'start': i - len(body),
                                   'tagged': False})
                continue

            # --- {chorus} single tag (treat similarly to {verse}) ---
            if CHORUS_TAG.match(line):
                blocks.append({'type': 'header', 'lines': [line], 'start': i, 'tagged': False})
                i += 1
                body = []
                while i < len(lines):
                    l = lines[i]
                    if (l.strip() == '' or SOV.match(l) or SOC.match(l)
                            or VERSE_TAG.match(l) or CHORUS_TAG.match(l)
                            or EOV.match(l) or EOC.match(l)
                            or DIRECTIVE.match(l) or COMMENT.match(l)):
                        break
                    body.append(l)
                    i += 1
                if body:
                    blocks.append({'type': 'chorus', 'lines': body,
                                   'start': i - len(body),
                                   'tagged': False})
                continue

            # --- blank line(s) ---
            if line.strip() == '':
                block_lines = [line]
                i += 1
                while i < len(lines) and lines[i].strip() == '':
                    block_lines.append(lines[i])
                    i += 1
                blocks.append({'type': 'blank', 'lines': block_lines,
                                'start': i - len(block_lines), 'tagged': False})
                continue

            # --- generic directive / comment → header ---
            if (DIRECTIVE.match(line) and not BEATS.match(line)) or COMMENT.match(line):
                blocks.append({'type': 'header', 'lines': [line], 'start': i, 'tagged': False})
                i += 1
                continue

            # --- plain verse block (no delimiter) ---
            block_lines = [line]
            i += 1
            while i < len(lines):
                l = lines[i]
                if (l.strip() == '' or SOV.match(l) or SOC.match(l)
                        or VERSE_TAG.match(l) or CHORUS_TAG.match(l)
                        or (DIRECTIVE.match(l) and not BEATS.match(l))
                        or COMMENT.match(l)):
                    break
                block_lines.append(l)
                i += 1
            blocks.append({'type': 'verse', 'lines': block_lines,
                            'start': i - len(block_lines),
                            'tagged': False})

        return blocks, lines

    @staticmethod
    def _strip_chords_from_line(line):
        import re
        return re.sub(r'(?<!\[)\[(?!\[)[^\]]*\]', '', line)

    @staticmethod
    def _visible_len(s):
        """Length of s excluding ChordPro soft-hyphen '_' characters."""
        return sum(1 for c in s if c != '_')

    @staticmethod
    def _visible_pos(s, raw_pos):
        """Convert a raw string index to a visible-character index (ignoring '_')."""
        return sum(1 for c in s[:raw_pos] if c != '_')

    @staticmethod
    def _raw_pos_from_visible(s, vis_pos):
        """
        Convert a visible-character index back to a raw string index.
        Returns the raw index where the vis_pos-th non-'_' character starts.
        If vis_pos >= number of visible chars, returns len(s).
        """
        count = 0
        for idx, c in enumerate(s):
            if c != '_':
                if count == vis_pos:
                    return idx
                count += 1
        return len(s)

    @staticmethod
    def _extract_chord_map(lines):
        """
        Return a list parallel to `lines`; each element is a list of
        (visible_position, chord_name) tuples.
        Visible position counts characters excluding ChordPro '_' (soft hyphen).
        """
        import re
        CHORD_RE = re.compile(r'(?<!\[)\[(?!\[)([^\]]*)\]')
        result = []
        for line in lines:
            positions = []
            clean_pos = 0   # visible chars so far (excluding '_')
            raw_pos   = 0
            for m in CHORD_RE.finditer(line):
                segment = line[raw_pos:m.start()]
                clean_pos += sum(1 for c in segment if c != '_')
                positions.append((clean_pos, m.group(1)))
                raw_pos = m.end()
            result.append(positions)
        return result

    @staticmethod
    def _apply_chord_map(lines, chord_map):
        """
        Re-insert chords from chord_map into lines (already stripped of chords).
        Positions are visible-character indices (ignoring '_').
        """
        result = []
        for i, line in enumerate(lines):
            if i >= len(chord_map) or not chord_map[i]:
                result.append(line)
                continue
            out      = []
            raw_src  = 0
            for vis_pos, chord in chord_map[i]:
                # find the raw index corresponding to vis_pos visible chars
                count = 0
                insert_at = len(line)
                for idx, c in enumerate(line):
                    if c != '_':
                        if count == vis_pos:
                            insert_at = idx
                            break
                        count += 1
                out.append(line[raw_src:insert_at])
                out.append('[' + chord + ']')
                raw_src = insert_at
            out.append(line[raw_src:])
            result.append(''.join(out))
        return result

    def _propagate_chords(self, block_type):
        """
        Propagate chords from the first block of `block_type` ('verse' or
        'chorus') to all subsequent blocks of the same type that have the
        same number of content lines.

        For tagged blocks ({sov}…{eov}, {soc}…{eoc}) the delimiter lines
        are excluded from the content used for the chord map.
        Returns the modified full text, or None if nothing was done.
        """
        text = self.text.GetText()
        blocks, all_lines = self._parse_chordpro_blocks(text)

        self._propagate_hint = ''

        import re
        _BEATS = re.compile(r'^\s*\{\s*beats_time\b[^}]*\}\s*(?:#.*)?$', re.IGNORECASE)

        def _content(b):
            """(righe di contenuto senza {beats_time}, indici reali nel file).
            I delimitatori ({sov}/{eov}...) sono esclusi."""
            if b.get('tagged', False):
                lines, off = b['lines'][1:-1], b['start'] + 1
            else:
                lines, off = b['lines'], b['start']
            idx = [off + k for k, l in enumerate(lines) if not _BEATS.match(l)]
            return [all_lines[i] for i in idx], idx

        def _has_lyrics(lines):
            """True se almeno una riga ha testo cantato oltre agli accordi."""
            return any(self._strip_chords_from_line(l).strip() for l in lines)

        def _has_chords(lines):
            return any(pos for pos in self._extract_chord_map(lines))

        # Blocchi con testo cantato. Le righe composte SOLO da accordi
        # (es. "[La-] [Mi-] [Re]" dopo {comment: Intro}) vengono dal parser
        # come "strofe": vanno ignorate, altrimenti diventano la sorgente
        # (1 riga) e non viene propagato nulla alle vere strofe.
        typed = []
        for b in blocks:
            if b['type'] != block_type:
                continue
            content, _off = _content(b)
            if content and _has_lyrics(content):
                typed.append(b)

        if len(typed) < 2:
            return None

        # Sorgente: il primo blocco che contiene accordi e ha almeno un
        # blocco successivo con lo stesso numero di righe.
        source = None
        for i, cand in enumerate(typed[:-1]):
            c_content, _off = _content(cand)
            if not _has_chords(c_content):
                continue
            if any(len(_content(t)[0]) == len(c_content) for t in typed[i + 1:]):
                source = cand
                source_idx = i
                break

        if source is None:
            # Aiuta a capire perché: elenca il numero di righe di ogni blocco.
            counts = ', '.join(str(len(_content(t)[0])) for t in typed)
            self._propagate_hint = counts
            return None

        src_content, _src_idx = _content(source)
        chord_map      = self._extract_chord_map(src_content)
        src_line_count = len(src_content)

        result_lines = list(all_lines)
        modified     = False

        for target in typed[source_idx + 1:]:
            tgt_content, tgt_idx = _content(target)

            if len(tgt_content) != src_line_count:
                continue   # metrica diversa, salta

            stripped    = [self._strip_chords_from_line(l) for l in tgt_content]
            new_content = self._apply_chord_map(stripped, chord_map)

            if new_content != tgt_content:
                modified = True
            for j, new_line in enumerate(new_content):
                result_lines[tgt_idx[j]] = new_line

        return '\n'.join(result_lines) if modified else None

    def OnPropagateVerseChords(self, evt):
        """Copy chords from the first verse to all verses with the same number of lines."""
        result = self._propagate_chords('verse')
        if result is None:
            wx.MessageBox(
                _("No compatible verse found.\n"
                  "Make sure the song has at least two verses with the same number of lines.")
                + ((_("\n\nLines per verse found: %s") % self._propagate_hint)
                   if getattr(self, '_propagate_hint', '') else ''),
                _("Propagate verse chords"),
                wx.OK | wx.ICON_INFORMATION,
                self.frame,
            )
            return
        with undo_action(self.text):
            self.text.SetSelection(0, self.text.GetLength())
            self.text.ReplaceSelection(result)

    def OnPropagateChorusChords(self, evt):
        """Copy chords from the first chorus to all choruses with the same number of lines."""
        result = self._propagate_chords('chorus')
        if result is None:
            wx.MessageBox(
                _("No compatible chorus found.\n"
                  "Make sure the song has at least two choruses with the same number of lines.")
                + ((_("\n\nLines per chorus found: %s") % self._propagate_hint)
                   if getattr(self, '_propagate_hint', '') else ''),
                _("Propagate chorus chords"),
                wx.OK | wx.ICON_INFORMATION,
                self.frame,
            )
            return
        with undo_action(self.text):
            self.text.SetSelection(0, self.text.GetLength())
            self.text.ReplaceSelection(result)

    def _OnGlobalCharHook(self, evt):
        """F3 = trova successivo, Shift+F3 = trova precedente, anche a dialogo chiuso."""
        kc = evt.GetKeyCode()
        if evt.ControlDown():
            self._MarkPasteChordsDirty()    # Ctrl+C / Ctrl+X cambiano gli appunti
        if kc == wx.WXK_F3:
            if evt.ShiftDown():
                self.OnFindPrevious(evt)
            else:
                self.OnFindNext(evt)
        else:
            evt.Skip()

    def OnFind(self, evt):
        if self.findReplaceDialog is not None and self.findReplaceDialog.dialog is not None:
            self.findReplaceDialog.notebook.SetSelection(0)
            self.findReplaceDialog._UpdateButtons()
            self.findReplaceDialog._FocusFindField()
            self.findReplaceDialog.dialog.Raise()
        else:
            self.findReplaceDialog = SongpressFindReplaceDialog(self, replace=False)

    def OnFindNext(self, evt):
        dlg = self.findReplaceDialog
        if dlg is not None and dlg.dialog is not None:
            # Forza direzione giù sul radio della tab attiva
            if dlg._IsReplaceTab():
                dlg.rbDownR.SetValue(True)
            else:
                dlg.rbDown.SetValue(True)
            dlg._OnFindNext(evt)
        else:
            self._FindInEditor(down=True)

    def OnFindPrevious(self, evt):
        dlg = self.findReplaceDialog
        if dlg is not None and dlg.dialog is not None:
            # Forza direzione su sul radio della tab attiva
            if dlg._IsReplaceTab():
                dlg.rbUpR.SetValue(True)
            else:
                dlg.rbUp.SetValue(True)
            dlg._OnFindNext(evt)
        else:
            self._FindInEditor(down=False)

    def _FindInEditor(self, down=True):
        """Cerca nel testo usando l'ultimo termine e flags memorizzati."""
        st    = getattr(self, '_lastFindSt', '')
        flags = getattr(self, '_lastFindFlags', 0)
        if not st:
            return
        text = self.text
        s, e = text.GetSelection()
        text.SetSelection(e, e) if down else text.SetSelection(s, s)
        p, pe = text.SearchFrom(st, flags, down)   # funziona anche con i simboli SMP
        if p != -1:
            text.SetSelection(p, pe)   # byte, non caratteri
            text.EnsureCaretVisible()
        else:
            # Ricomincia dall'inizio/fine
            if down:
                newStart, wherefrom, where = 0, _("Reached the end"), _("beginning")
            else:
                newStart, wherefrom, where = text.GetLength(), _("Reached the beginning"), _("end")
            d = wx.MessageDialog(
                self.frame,
                _("%s of the song, restarting search from the %s?") % (wherefrom, where),
                self.appName,
                wx.YES_NO | wx.ICON_INFORMATION
            )
            if d.ShowModal() == wx.ID_YES:
                text.SetSelection(newStart, newStart)
                self._FindInEditor(down=down)

    def OnReplace(self, evt):
        if self.findReplaceDialog is not None and self.findReplaceDialog.dialog is not None:
            self.findReplaceDialog.notebook.SetSelection(1)
            self.findReplaceDialog._UpdateButtons()
            self.findReplaceDialog._FocusFindField()
            self.findReplaceDialog.dialog.Raise()
        else:
            self.findReplaceDialog = SongpressFindReplaceDialog(self, replace=True)

    def OnSelectAll(self, evt):
        self.text.SelectAll()

    def OnSelectNextChord(self, evt):
        self.text.SelectNextChord()

    def OnSelectPreviousChord(self, evt):
        self.text.SelectPreviousChord()

    def _GetGridContext(self):
        """Se il cursore è dentro un blocco {start_of_grid}...{end_of_grid},
        restituisce (line_num, line_text, col_in_line). Altrimenti None.
        """
        import re
        pos = self.text.GetCurrentPos()
        cur_line = self.text.LineFromPosition(pos)
        SOG = re.compile(r'^\s*\{(?:start_of_grid|sog|grid)[^}]*\}', re.IGNORECASE)
        EOG = re.compile(r'^\s*\{(?:end_of_grid|eog)[^}]*\}',        re.IGNORECASE)
        for ln in range(cur_line - 1, -1, -1):
            txt = self.text.GetLine(ln).rstrip('\r\n')
            if EOG.match(txt):
                return None   # siamo dopo una chiusura: non nel grid
            if SOG.match(txt):
                line_txt = self.text.GetLine(cur_line).rstrip('\r\n')
                col = pos - self.text.PositionFromLine(cur_line)
                return (cur_line, line_txt, col)
        return None

    def _MoveGridCellRight(self):
        """Dentro {start_of_grid}: gestisce la barra spaziatrice in modalità pipe.

        - Nessun pipe sulla riga: inserisce '| ' davanti al testo corrente
          e posiziona il cursore dopo il pipe (pronto a digitare il primo accordo).
        - Pipe già presente a sinistra del cursore: inserisce '  |' prima della
          cella corrente (sposta l'accordo a destra) e posiziona il cursore
          nella nuova cella vuota appena creata.
        """
        ctx = self._GetGridContext()
        if ctx is None:
            return False
        cur_line, line_txt, col = ctx
        line_start = self.text.PositionFromLine(cur_line)

        pipe_pos = line_txt.rfind('|', 0, col)

        if pipe_pos == -1:
            # Nessun pipe sulla riga: inizia la struttura pipe all'inizio della riga.
            # Inserisce '| ' prima del testo esistente, cursore subito dopo il pipe.
            with undo_action(self.text):
                self.text.SetSelection(line_start, line_start)
                self.text.ReplaceSelection('| ')
            new_pos = line_start + 2   # dopo '| ', pronto a digitare l'accordo
            self.text.SetSelection(new_pos, new_pos)
        else:
            # Pipe già presente: inserisce '  |' dopo il pipe sinistro,
            # spostando la cella corrente di 3 posizioni a destra.
            insert_at = line_start + pipe_pos + 1
            with undo_action(self.text):
                self.text.SetSelection(insert_at, insert_at)
                self.text.ReplaceSelection('  |')
            # Cursore nella nuova cella vuota (un carattere dopo il pipe originale)
            new_pos = insert_at + 1
            self.text.SetSelection(new_pos, new_pos)

        return True

    def _MoveGridCellLeft(self):
        """Dentro {start_of_grid}: rimuove la cella vuota precedente a quella corrente,
        spostando l'accordo di una posizione verso sinistra.
        Stesso effetto visivo di MoveChordLeft in {start_chord}.
        """
        ctx = self._GetGridContext()
        if ctx is None:
            return False
        cur_line, line_txt, col = ctx
        pipe_pos = line_txt.rfind('|', 0, col)
        if pipe_pos == -1:
            return False
        prev_pipe = line_txt.rfind('|', 0, pipe_pos)
        if prev_pipe == -1:
            return False
        between = line_txt[prev_pipe + 1: pipe_pos]
        if between.strip() != '':
            return False   # cella precedente non vuota: impossibile spostare
        line_start = self.text.PositionFromLine(cur_line)
        remove_start = line_start + prev_pipe + 1
        remove_end   = line_start + pipe_pos + 1
        with undo_action(self.text):
            self.text.SetSelection(remove_start, remove_end)
            self.text.ReplaceSelection('')
        return True

    def MoveChordRight(self, position=None):
        """
        Move the chord 1 position to the right, hooking its neighbords

        Apply to the chord at `position`, or under the cursor if `position`
        is not specified.

        :return: `False` if the chord is at the end of the song and cannot be moved,
            `True` otherwise
        """

        r = self.text.GetChordUnderCursor(position)
        if r is None:
            return True
        n = self.text.GetLength()
        s, e, c = r

        if e >= n:
            return False
        with undo_action(self.text):
            # Recursively push to the right the next adjacent chord (if any)
            if not self.MoveChordRight(e + 1):
                return False

            e1 = self.text.PositionAfter(e)
            self.text.SetSelection(e, e1)
            l = self.text.GetTextRange(e, e1)
            self.text.ReplaceSelection('')
            self.text.SetSelection(s, s)
            self.text.ReplaceSelection(l)
            s2 = self.text.PositionAfter(self.text.PositionAfter(s))
            self.text.SetSelection(s2, s2)
            return True

    def OnMoveChordRight(self, evt):
        self.MoveChordRight()

    def MoveChordLeft(self, position=None):
        """
        Move the chord 1 position to the left, hooking its neighbords

        Apply to the chord at `position`, or under the cursor if `position`
        is not specified.

        :return: `False` if the chord is at the beginnig of the song and cannot be moved,
            `True` otherwise
        """
        r = self.text.GetChordUnderCursor(position)
        if r is None:
            return True
        s, e, c = r
        if s == 0:
            return False
        with undo_action(self.text):
            # Recursively push to the left the previous adjacent chord (if any)
            if not self.MoveChordLeft(s - 1):
                return False

            s1 = self.text.PositionBefore(s)
            l = self.text.GetTextRange(s1, s)
            self.text.SetSelection(e, e)
            self.text.ReplaceSelection(l)
            self.text.SetSelection(s1, s)
            self.text.ReplaceSelection('')
            s = self.text.PositionAfter(s1)
            self.text.SetSelection(s, s)
            return True

    def OnMoveChordLeft(self, evt):
        self.MoveChordLeft()

    def OnRemoveChords(self, evt):
        import re
        stc = self.text
        s, e = stc.GetSelection()
        len_before = stc.GetLength()
        stc.RemoveChordsInSelection()
        # Dopo la rimozione degli accordi, chiede se rimuovere anche le
        # direttive {beats_time: ...} presenti nella stessa selezione.
        e2 = e + (stc.GetLength() - len_before)
        if e2 <= s:
            return
        text = stc.GetTextRange(s, e2)
        beats_line = re.compile(r'^[ \t]*\{\s*beats_time\b[^}]*\}[ \t]*\r?\n?',
                                re.IGNORECASE | re.MULTILINE)
        beats_inline = re.compile(r'\{\s*beats_time\b[^}]*\}', re.IGNORECASE)
        new, n1 = beats_line.subn('', text)
        new, n2 = beats_inline.subn('', new)
        n = n1 + n2
        if n == 0:
            return
        d = wx.MessageDialog(
            self.frame,
            _("Do you also want to remove the %d {beats_time} directives of the removed chords?") % n,
            _("Songpress++"), wx.YES_NO | wx.ICON_QUESTION)
        answer = d.ShowModal()
        d.Destroy()
        if answer != wx.ID_YES:
            return
        with undo_action(stc):
            stc.SetSelection(s, e2)
            stc.ReplaceSelection(new)
        self._setStatus(_("Removed %d {beats_time} directives") % n, 10000)

    def _OnStatusTimerExpired(self, evt):
        if self.statusBar:
            self.statusBar.SetStatusText("")

    # Indicatori cliccabili nel campo 1 della status bar. Il testo e' della
    # status bar; il pallino colorato (verde brillante = attivo, rosso =
    # disattivo) e' una piccola immagine con trasparenza posta accanto.
    _SB_LEAD = u"  "
    _SB_SEP = u"   "
    # default; l'utente li sceglie in Opzioni (pref.statusDotOnHex / statusDotOffHex)
    _SB_DOT_ON = (0, 170, 0)        # verde
    _SB_DOT_OFF = (229, 57, 53)     # rosso

    def _SbDotSize(self):
        return max(8, int(self.statusBar.GetCharHeight() * 0.6))

    def _SbDotBitmap(self, on):
        cache = getattr(self, '_sbDotBmps', None)
        d = self._SbDotSize()
        if cache is None or cache.get('d') != d:
            cache = self._sbDotBmps = {'d': d}
        default = self._SB_DOT_ON if on else self._SB_DOT_OFF
        hx = (getattr(self.pref, 'statusDotOnHex' if on else 'statusDotOffHex', '') or '').strip().lstrip('#')
        try:
            rgb = (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)) if len(hx) == 6 else default
        except ValueError:
            rgb = default
        key = (on, rgb)
        if key not in cache:
            r, g, b = rgb
            c = (d - 1) / 2.0
            rad = d / 2.0 - 0.5
            buf = bytearray(d * d * 4)
            for y in range(d):
                for x in range(d):
                    dist = ((x - c) ** 2 + (y - c) ** 2) ** 0.5
                    al = max(0.0, min(1.0, rad + 0.5 - dist))
                    i = (y * d + x) * 4
                    buf[i:i + 4] = bytes((r, g, b, int(al * 255)))
            cache[key] = wx.Bitmap.FromBufferRGBA(d, d, bytes(buf))
        return cache[key]

    def _SbLayout(self):
        """Ritorna (testo del campo 1, [x dei due pallini], x del confine tra
        le due voci), con x relative al testo. Lo spazio per il pallino e'
        riservato con spazi davanti a ogni voce."""
        sb = self.statusBar
        dc = wx.ClientDC(sb)
        dc.SetFont(sb.GetFont())
        ext = lambda t: dc.GetTextExtent(t)[0]
        sp = max(1, ext(u" "))
        pad = u" " * (-(-(self._SbDotSize() + 4) // sp))
        first = self._SB_LEAD + pad + _(u"Intellisense")
        text = first + self._SB_SEP + pad + _(u"Multicursor")
        dots = [ext(self._SB_LEAD), ext(first + self._SB_SEP)]
        boundary = ext(first) + ext(self._SB_SEP) // 2
        return text, dots, boundary

    def _UpdateStatusIndicators(self):
        """Aggiorna il campo 1 della status bar con gli indicatori Intellisense/Multicursore.
        Sono sempre visibili e un clic li attiva/disattiva."""
        sb = self.statusBar
        if not sb:
            return
        if getattr(self, '_sbDots', None) is None:
            self._sbDots = []
            tip = _("Click Intellisense or Multicursor to turn it on or off")
            for i in range(2):
                ctrl = wx.StaticBitmap(sb, wx.ID_ANY, self._SbDotBitmap(True))
                ctrl.SetToolTip(tip)
                ctrl.Bind(wx.EVT_LEFT_DOWN, lambda e, i=i: self._ToggleStatusOption(i))
                self._sbDots.append(ctrl)
            sb.Bind(wx.EVT_LEFT_DOWN, self._OnStatusBarClick)
            sb.Bind(wx.EVT_SIZE, self._OnStatusDotsSize)
            sb.SetToolTip(tip)
        states = (bool(getattr(self.pref, 'intellisense', True)),
                  bool(getattr(self.pref, 'multiCursor', False)))
        for ctrl, on in zip(self._sbDots, states):
            ctrl.SetBitmap(self._SbDotBitmap(on))
        text = self._SbLayout()[0]
        self._ResizeStatusFields(text)
        sb.SetStatusText(text, 1)
        self._PlaceStatusDots()

    def _PlaceStatusDots(self):
        dots = getattr(self, '_sbDots', None)
        sb = self.statusBar
        if not dots or not sb or sb.GetFieldsCount() < 2:
            return
        r = sb.GetFieldRect(1)
        if r.width <= 0:
            for ctrl in dots:
                ctrl.Hide()
            return
        d = self._SbDotSize()
        for ctrl, x in zip(dots, self._SbLayout()[1]):
            ctrl.SetPosition((r.x + 3 + x, r.y + (r.height - d) // 2))
            ctrl.Show()

    def _OnStatusDotsSize(self, evt):
        evt.Skip()
        wx.CallAfter(self._PlaceStatusDots)
        wx.CallAfter(self._PlaceStatusLock)

    def _OnStatusBarClick(self, evt):
        evt.Skip()
        sb = self.statusBar
        if not sb or sb.GetFieldsCount() < 2:
            return
        r = sb.GetFieldRect(1)
        pos = evt.GetPosition()
        if not r.Contains(pos):
            return
        self._ToggleStatusOption(0 if pos.x < r.x + 3 + self._SbLayout()[2] else 1)

    def _ToggleStatusOption(self, which):
        """Inverte Intellisense (0) o Multicursore (1) e salva subito la scelta."""
        if which == 0:
            self.pref.intellisense = not getattr(self.pref, 'intellisense', True)
        else:
            self.pref.multiCursor = not getattr(self.pref, 'multiCursor', False)
            self.text.ApplyMultiCursor(self.pref.multiCursor)
        self.pref.SaveEditorToggles()
        self._UpdateStatusIndicators()

    def _ResizeStatusFields(self, text=None):
        """Adatta le larghezze dei campi fissi della status bar al testo
        effettivo (dipende da lingua, font di sistema e DPI): evita che
        'Multicursore' venga troncato su Linux/KDE."""
        if not self.statusBar:
            return
        if text is None:
            text = self.statusBar.GetStatusText(1)
        dc = wx.ClientDC(self.statusBar)
        dc.SetFont(self.statusBar.GetFont())
        pad = dc.GetTextExtent(u"MM")[0]            # margine laterale
        w1 = (dc.GetTextExtent(text)[0] + pad) if text else 0
        w2 = dc.GetTextExtent(u"CAPS  NUM  SCR")[0] + pad
        w3 = self._SbLockSize() + 12                # campo lucchetto sola lettura
        self.statusBar.SetStatusWidths([-1, w1, w2, w3])
        self._PlaceStatusDots()
        self._PlaceStatusLock()

    def _UpdateLockKeys(self):
        """Aggiorna il campo 2 della status bar con lo stato di CAPS / NUM / SCR."""
        if not self.statusBar:
            return
        caps = wx.GetKeyState(wx.WXK_CAPITAL)
        num  = wx.GetKeyState(wx.WXK_NUMLOCK)
        scr  = wx.GetKeyState(wx.WXK_SCROLL)
        parts = []
        if caps: parts.append(u"CAPS")
        if num:  parts.append(u"NUM")
        if scr:  parts.append(u"SCR")
        self.statusBar.SetStatusText(u"  ".join(parts), 2)

    def _OnLockKeysTimer(self, evt):
        """Callback del timer periodico per aggiornare gli indicatori lock-keys."""
        self._UpdateLockKeys()

    def OnIntegrateChords(self, evt):
        ln = self.text.GetCurrentLine()
        if ln < self.text.GetLineCount() - 1:
            chords = self.text.GetLine(ln).strip("\r\n")
            text = self.text.GetLine(ln + 1).strip("\r\n")
            chordpro = integrateChords(chords, text)
            self.text.SetSelectionStart(self.text.PositionFromLine(ln))
            self.text.SetSelectionEnd(self.text.GetLineEndPosition(ln + 1))
            self.text.ReplaceSelection(chordpro)
        else:
            if self.statusBar:
                self.statusBar.SetStatusText(_("Command 'Paste chords': Select 1st chord line, 2nd text line"))
                self._statusTimer.StartOnce(10000)

    def OnFontSelected(self, evt):
        font = self.fontChooser.GetValue()
        showChords = self.showChordsChooser.GetValue()
        self.pref.SetFont(font, showChords)
        self.SetFont(True)
        evt.Skip()

    def _probe_dependencies(self):
        """Rileva presenza e versione dei pacchetti richiesti SENZA importarli
        (importlib.util.find_spec + importlib.metadata), così la finestra
        'Verifica dipendenze' si apre subito invece di forzare l'import di
        pptx/reportlab/… sul thread della UI.

        Eccezione: PyEnchant richiede una probe funzionale reale, perché
        find_spec vede il wrapper Python anche quando manca la libreria nativa
        libenchant (darebbe un ✅ bugiardo).

        Il risultato è memoizzato per sessione: i pacchetti installati non
        cambiano a runtime, quindi le riaperture sono immediate.

        Ritorna (rows, all_ok) con rows = [(display, status, ver_str, note), …].
        """
        cached = getattr(self, '_deps_probe_cache', None)
        if cached is not None:
            return cached

        import sys
        import importlib.util
        import importlib.metadata as _md

        OK, KO, NA = u"\u2705", u"\u274c", u"\u2013"   # ✅ / ❌ / –
        is_windows = sys.platform.startswith("win")

        # (nome_visualizzato = nome distribuzione PyPI, nome_modulo, note)
        DEPS = [
            ("wxPython",        "wx",           ""),
            ("requests",        "requests",     ""),
            ("python-pptx",     "pptx",         ""),
            ("pyshortcuts",     "pyshortcuts",  ""),
            ("reportlab",       "reportlab",    ""),
            # svglib e' facoltativa (con la nota, se manca non invalida il
            # riepilogo): senza, CreaIndice ripiega su un'icona PNG.
            ("svglib",          "svglib",       _("Vector icons in the PDF")),
            ("pypdf",           "pypdf",        ""),
            ("markdown",        "markdown",     ""),
            ("mistune",         "mistune",      ""),
            ("Pillow",          "PIL",          _("Musical glyph rendering")),
            ("PyEnchant",       "enchant",      _("Spell checker")),
            ("pywin32",         "win32print",   _("Windows only")),
        ]

        def _installed(module):
            """True se il modulo è importabile, senza eseguirne l'import."""
            try:
                return importlib.util.find_spec(module) is not None
            except (ImportError, ValueError):
                # find_spec può sollevare su installazioni parziali/namespace rotti
                return False

        def _version(dist):
            try:
                return str(_md.version(dist))
            except _md.PackageNotFoundError:
                return "?"
            except Exception:
                return "?"

        rows = []
        all_ok = True
        for display, module, note in DEPS:
            # Dipendenze specifiche di una piattaforma: altrove NON sono
            # "mancanti" ma non applicabili — mostrale come "–" (N/D) invece
            # di un ❌ rosso fuorviante, senza intaccare il riepilogo.
            if module == "win32print" and not is_windows:
                rows.append((display, NA, NA, note))
                continue
            if module == "enchant":
                present, ver_str = self._probe_enchant()
            elif _installed(module):
                present, ver_str = True, _version(display)
            else:
                present, ver_str = False, _("not installed")

            if present:
                status = OK
            else:
                status = KO
                ver_str = _("not installed")
                if not note:          # dipendenza obbligatoria mancante
                    all_ok = False
            rows.append((display, status, ver_str, note))

        self._deps_probe_cache = (rows, all_ok)
        return self._deps_probe_cache

    @staticmethod
    def _probe_enchant():
        """Probe funzionale di PyEnchant: verifica che il wrapper Python E la
        libreria nativa libenchant siano davvero utilizzabili (find_spec da
        solo non basta). Ritorna (present, version_str).
        """
        try:
            import enchant
            # Costruire un Broker forza il collegamento alla libreria nativa:
            # se libenchant manca, solleva qui invece di dare un falso ✅.
            enchant.Broker()
            ver = getattr(enchant, '__version__', None) or "?"
            return True, str(ver)
        except Exception:
            return False, _("not installed")

    def OnCheckUpdates(self, evt):
        """Controlla se su GitHub c'e' una versione piu' recente (solo avviso)."""
        UpdateChecker.check_for_updates(self.frame, glb.VERSION, self.statusBar)

    def OnCheckDependencies(self, evt):
        """Mostra una finestra con le dipendenze richieste e il loro stato."""
        import sys

        rows, all_ok = self._probe_dependencies()

        # --- dialog ---
        dlg = wx.Dialog(
            self.frame,
            title=_("Check dependencies — Songpress++"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        outer = wx.BoxSizer(wx.VERTICAL)

        # --- Modalità icona colonna Stato: 'native' (glifi ✅/❌) o 'image' ---
        # (immagini caricate da img/). Scelta nelle Preferenze → General.
        OK_CH, KO_CH = u"\u2705", u"\u274c"     # ✅ / ❌
        use_images = getattr(self.pref, 'depIconMode', 'native') == 'image'
        bmp_ok = bmp_ko = None
        if use_images:
            bmp_ok, bmp_ko = self._dep_icon_bitmaps()
            # Se una delle immagini manca o non è valida, ripiega sui glifi.
            if bmp_ok is None or bmp_ko is None:
                use_images = False

        def _status_widget(status):
            """Ritorna il widget per la colonna Stato: StaticBitmap in modalità
            immagine (solo per ✅/❌), altrimenti StaticText col glifo."""
            if use_images and status in (OK_CH, KO_CH):
                return wx.StaticBitmap(dlg, bitmap=(bmp_ok if status == OK_CH else bmp_ko))
            return wx.StaticText(dlg, label=status)

        # Riepilogo in cima
        summary_text = (
            _("All required dependencies are installed correctly.")
            if all_ok
            else _("One or more required dependencies are missing.")
        )
        summary_row = wx.BoxSizer(wx.HORIZONTAL)
        summary_row.Add(_status_widget(OK_CH if all_ok else KO_CH), 0,
                        wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        summary_lbl = wx.StaticText(dlg, label=summary_text)
        font = summary_lbl.GetFont()
        font.SetWeight(wx.FONTWEIGHT_BOLD)
        summary_lbl.SetFont(font)
        summary_row.Add(summary_lbl, 0, wx.ALIGN_CENTER_VERTICAL)
        outer.Add(summary_row, 0, wx.LEFT | wx.RIGHT | wx.TOP, 12)
        outer.Add(wx.StaticLine(dlg), 0, wx.EXPAND | wx.ALL, 12)

        # Testo secondario (versioni, note, riga Python) nel grigio di sistema:
        # così l'unico colore "forte" resta il ✅/❌ dello Stato — meno rumore.
        # SYS_COLOUR_GRAYTEXT segue anche i temi scuri.
        _muted = wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)

        def _cell(text, secondary=False):
            w = wx.StaticText(dlg, label=text)
            if secondary:
                w.SetForegroundColour(_muted)
            return w

        # Griglia
        grid = wx.FlexGridSizer(cols=4, vgap=6, hgap=16)
        grid.AddGrowableCol(0)
        grid.AddGrowableCol(2)

        def _hdr(text):
            lbl = wx.StaticText(dlg, label=text)
            f = lbl.GetFont()
            f.SetWeight(wx.FONTWEIGHT_BOLD)
            lbl.SetFont(f)
            return lbl

        grid.Add(_hdr(_("Package")),  0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(_hdr(_("Status")),   0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(_hdr(_("Version")),  0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(_hdr(_("Notes")),    0, wx.ALIGN_CENTER_VERTICAL)

        for display, status, ver_str, note in rows:
            grid.Add(_cell(display),                 0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(_status_widget(status),         0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(_cell(ver_str, secondary=True), 0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(_cell(note, secondary=True),    0, wx.ALIGN_CENTER_VERTICAL)

        # --- Autotest risorsa bundled: FreeSerif → glifo musicale SMP ---
        # Stesso identico percorso della stampa: se questa riga è ✅, il simbolo
        # musicale (es. U+1D13D) si rasterizza dal .ttf e quindi si stampa.
        # NON dipende dai font installati nel sistema: verifica il file bundled.
        f_status, f_ver, f_note = self._check_smp_font()
        # Spazio + intestazione di sezione: separa nettamente le librerie Python
        # dalle verifiche sui font musicali (prima c'era solo una riga vuota).
        for _c in range(4):
            grid.Add((0, 10))
        grid.Add(_hdr(_("Musical font checks")), 0,
                 wx.ALIGN_CENTER_VERTICAL | wx.BOTTOM, 2)
        for _c in range(3):
            grid.Add((0, 0))
        grid.Add(_cell(u"FreeSerif \u2192 SMP"),  0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(_status_widget(f_status),        0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(_cell(f_ver, secondary=True),    0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(_cell(f_note, secondary=True),   0, wx.ALIGN_CENTER_VERTICAL)

        # --- NotoMusic → simboli SMP nell'Editor (rilevante solo su Linux) ---
        # Su Linux l'editor (GTK) mostra i simboli musicali SMP solo se è
        # disponibile un font con copertura del blocco U+1D100-U+1D1FF: qui si
        # usa NotoMusic. Su Windows il testo dell'editor rende già gli SMP con i
        # font di sistema, perciò la riga è informativa e non richiesta.
        n_status, n_ver, n_note = self._check_editor_smp_font()
        if not sys.platform.startswith("linux"):
            # Fuori da Linux l'editor rende gli SMP con i font di sistema:
            # questo controllo è informativo, non un requisito → "–" (N/D).
            n_status = u"\u2013"
            n_ver = u"\u2013"
            n_note = _("Not required on this system")
        grid.Add(_cell(u"NotoMusic \u2192 SMP"),  0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(_status_widget(n_status),        0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(_cell(n_ver, secondary=True),    0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(_cell(n_note, secondary=True),   0, wx.ALIGN_CENTER_VERTICAL)

        outer.Add(grid, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)

        # Python / wxPython info
        outer.Add(wx.StaticLine(dlg), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
        # Sistema operativo e versioni: utili per diagnosticare i problemi
        # segnalati dagli utenti (es. build di Windows 11 recenti).
        def _os_description():
            try:
                if sys.platform == "win32":
                    _v = sys.getwindowsversion()
                    # wx/platform riportano "Windows 10" anche su Windows 11:
                    # le build >= 22000 sono Windows 11.
                    _name = "Windows 11" if (_v.major == 10 and _v.build >= 22000) \
                        else "Windows {}".format(_v.major)
                    _os = u"{} (build {})".format(_name, _v.build)
                elif sys.platform == "darwin":
                    _os = u"macOS {}".format(platform.mac_ver()[0])
                else:
                    try:
                        _os = platform.freedesktop_os_release().get("PRETTY_NAME", "")
                    except Exception:
                        _os = ""
                    if not _os:
                        _os = u"{} {}".format(platform.system(), platform.release())
                _arch = platform.machine()
                return u"{}, {}".format(_os, _arch) if _arch else _os
            except Exception:
                return platform.platform()

        try:
            _wxwidgets = wx.GetLibraryVersionInfo().GetVersionString()
        except Exception:
            _wxwidgets = u""
        _bits = u"64 bit" if sys.maxsize > 2 ** 32 else u"32 bit"
        py_info = wx.StaticText(
            dlg,
            label=u"Songpress++ {}    {}\nPython {} ({})    wxPython {}{}".format(
                glb.VERSION,
                _os_description(),
                sys.version.split()[0],
                _bits,
                wx.__version__,
                u" ({})".format(_wxwidgets) if _wxwidgets else u"",
            ),
        )
        py_info.SetForegroundColour(_muted)
        outer.Add(py_info, 0, wx.ALL, 10)

        # Bottone OK
        btn_ok = wx.Button(dlg, wx.ID_OK, _("Close"))
        btn_ok.SetDefault()
        outer.Add(btn_ok, 0, wx.ALIGN_RIGHT | wx.ALL, 10)

        dlg.SetSizerAndFit(outer)
        dlg.CentreOnParent()
        dlg.ShowModal()
        dlg.Destroy()

    def _dep_icon_bitmaps(self):
        """Carica le icone immagine per la colonna Stato della finestra
        'Verifica dipendenze': (bmp_ok, bmp_ko), 16x16. Prima scelta
        img/vector/checked_box.svg e not_checked_box.svg, ripiego i PNG omonimi
        in img/. Ritorna None al posto del bitmap mancante o non valido, così
        il chiamante può ripiegare sui glifi di testo.
        """
        import os
        out = []
        for fn in ("checked_box.png", "not_checked_box.png"):
            bmp = None
            try:
                # 1) vettoriale (None se manca o non è utilizzabile)
                bmp = self._vectorToolbarBitmap("img/" + fn, 16)
                # 2) ripiego PNG, alla stessa dimensione
                p = glb.AddPath("img/" + fn)
                if bmp is None and os.path.isfile(p):
                    img = wx.Image(p, wx.BITMAP_TYPE_PNG)
                    if img.IsOk():
                        if img.GetWidth() != 16 or img.GetHeight() != 16:
                            img = img.Scale(16, 16, wx.IMAGE_QUALITY_HIGH)
                        bmp = wx.Bitmap(img)
            except Exception:
                bmp = None
            out.append(bmp)
        return out[0], out[1]

    def _check_smp_font(self):
        """Verifica end-to-end che la FreeSerif bundled sappia produrre un glifo
        musicale SMP, esercitando lo stesso percorso della stampa
        (SongDecorator._render_smp_bitmap): file bundled → FreeType → glifo
        rasterizzato non vuoto. Indipendente dai font di sistema.

        Ritorna (status, versione/percorso, nota) da mostrare nella griglia.
        """
        import os
        OK, KO = u"\u2705", u"\u274c"          # ✅ / ❌
        # 1) Pillow presente?
        try:
            from PIL import ImageFont, Image, ImageDraw
        except Exception:
            return (KO, _("not installed"), _("Pillow required"))
        # 2) Il .ttf bundled si risolve? (stessi candidati di SongDecorator)
        path = None
        for rel in ("templates/fonts/FreeSerif.ttf", "template/fonts/FreeSerif.ttf", "fonts/FreeSerif.ttf"):
            cand = glb.AddPath(rel)
            if os.path.isfile(cand):
                path = cand
                break
        if path is None:
            return (KO, u"—", _("FreeSerif.ttf not found"))
        # 3) FreeType lo apre e rasterizza U+1D13D producendo pixel?
        try:
            font = ImageFont.truetype(path, 48)
            img = Image.new("RGBA", (72, 72), (0, 0, 0, 0))
            ImageDraw.Draw(img).text((0, 0), u"\U0001D13D",
                                     font=font, fill=(0, 0, 0, 255))
            drawn = img.getbbox() is not None   # None ⇒ immagine tutta vuota
        except Exception:
            return (KO, os.path.basename(path), _("rasterization failed"))
        if drawn:
            return (OK, os.path.basename(path), _("Print SMP symbols"))
        return (KO, os.path.basename(path), _("glyph empty (.notdef)"))

    def _check_editor_smp_font(self):
        """Verifica la disponibilità di NotoMusic per la resa dei simboli SMP
        nell'editor. Rilevante solo su Linux: lì l'editor (GTK) mostra i glifi
        musicali del blocco U+1D100-U+1D1FF solo se è disponibile un font che li
        copre (NotoMusic). Su Windows i font di sistema coprono già gli SMP nel
        controllo testo, quindi la riga è informativa e non richiesta.

        Cerca prima una copia bundled (come FreeSerif), poi il font installato
        nel sistema, ed esegue lo stesso autotest di rasterizzazione SMP.

        Ritorna (status, versione/percorso, nota) da mostrare nella griglia.
        Nota fissa: "Editor simboli SMP — solo Linux".
        """
        import os
        import sys
        OK, KO, NA = u"\u2705", u"\u274c", u"\u2013"   # ✅ / ❌ / –
        note = _("SMP symbols editor — Linux only")
        is_linux = sys.platform.startswith("linux")

        # 1) Localizza NotoMusic.ttf: prima i candidati bundled (come FreeSerif),
        #    poi le cartelle font di sistema (utile se installato dall'utente).
        # Il file può chiamarsi NotoMusic.ttf oppure NotoMusic-Regular.ttf
        # (stesso font): li accettiamo entrambi.
        _noto_names = ("NotoMusic.ttf", "NotoMusic-Regular.ttf")
        path = None
        for base in ("templates/fonts", "template/fonts", "fonts"):
            for name in _noto_names:
                cand = glb.AddPath(base + "/" + name)
                if os.path.isfile(cand):
                    path = cand
                    break
            if path:
                break
        if path is None:
            path = self._find_system_noto(_noto_names)

        # 2) Trovato? Prova a rasterizzare un glifo SMP (stesso test di FreeSerif).
        if path is not None:
            try:
                from PIL import ImageFont, Image, ImageDraw
                font = ImageFont.truetype(path, 48)
                img = Image.new("RGBA", (72, 72), (0, 0, 0, 0))
                ImageDraw.Draw(img).text((0, 0), u"\U0001D13D",
                                         font=font, fill=(0, 0, 0, 255))
                if img.getbbox() is not None:
                    return (OK, os.path.basename(path), note)
                return (KO, os.path.basename(path), note)
            except Exception:
                # Pillow assente o rasterizzazione fallita: il file c'è comunque.
                return (OK if not is_linux else KO,
                        os.path.basename(path), note)

        # 3) Non trovato: obbligatorio solo su Linux; altrove semplicemente N/D.
        return (KO if is_linux else NA, _("not found"), note)

    def _find_system_noto(self, noto_names):
        """Localizza un file NotoMusic installato nel sistema, evitando la
        scansione ricorsiva delle cartelle font.

        - Linux: interroga fontconfig (fc-list, poi fc-match), che usa una
          cache ed è pressoché istantaneo. Ricade sullo scan ricorsivo solo
          se fontconfig non è disponibile.
        - Altri sistemi (Windows/macOS): scandisce in modo NON ricorsivo le
          cartelle font note, che su queste piattaforme sono piatte.

        Ritorna il percorso del file trovato, oppure None.
        """
        import os
        import sys
        import shutil
        import subprocess

        noto_lower = tuple(n.lower() for n in noto_names)

        def _run(cmd):
            """Esegue *cmd* con timeout breve; ritorna stdout o '' su errore."""
            try:
                res = subprocess.run(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    timeout=3, text=True,
                )
                return res.stdout or ""
            except Exception:
                return ""

        # --- Linux: fontconfig ------------------------------------------------
        if sys.platform.startswith("linux"):
            fc_list = shutil.which("fc-list")
            fc_match = shutil.which("fc-match")
            if fc_list or fc_match:
                if fc_list:
                    # fc-list stampa una riga "PERCORSO: " per ogni file della
                    # famiglia richiesta; output vuoto ⇒ font non installato.
                    for line in _run([fc_list, ":family=Noto Music", "file"]).splitlines():
                        cand = line.split(":", 1)[0].strip()   # i path Linux iniziano con '/'
                        if cand and os.path.isfile(cand):
                            return cand
                if fc_match:
                    # fc-match restituisce SEMPRE un font (sostituzione): verifichiamo
                    # che la famiglia sia davvero Noto Music prima di fidarci.
                    out = _run([fc_match, "-f", "%{family}\t%{file}", "Noto Music"]).strip()
                    if "\t" in out:
                        fam, _sep, fpath = out.partition("\t")
                        if "noto music" in fam.lower() and os.path.isfile(fpath):
                            return fpath
                # fontconfig ha risposto ma NotoMusic non risulta: è la fonte
                # autorevole sui font installati ⇒ niente scan ricorsivo, None.
                return None
            # fontconfig del tutto assente: ultima risorsa, lo scan ricorsivo storico.
            return self._walk_for_noto(
                ("/usr/share/fonts", "/usr/local/share/fonts",
                 os.path.expanduser("~/.fonts"),
                 os.path.expanduser("~/.local/share/fonts")),
                noto_lower,
            )

        # --- Windows / macOS: scan NON ricorsivo delle cartelle note ----------
        flat_dirs = [
            os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
            os.path.expanduser(r"~\AppData\Local\Microsoft\Windows\Fonts"),
            "/Library/Fonts",
            os.path.expanduser("~/Library/Fonts"),
            "/System/Library/Fonts",
        ]
        for d in flat_dirs:
            if not d or not os.path.isdir(d):
                continue
            try:
                with os.scandir(d) as it:
                    for entry in it:
                        if entry.is_file() and entry.name.lower() in noto_lower:
                            return entry.path
            except Exception:
                pass
        return None

    @staticmethod
    def _walk_for_noto(dirs, noto_lower):
        """Scan ricorsivo storico delle cartelle font: usato solo come fallback
        su Linux quando fontconfig (fc-list/fc-match) non è disponibile.
        """
        import os
        for d in dirs:
            if not d or not os.path.isdir(d):
                continue
            try:
                for root, _dirs, files in os.walk(d):
                    for fn in files:
                        if fn.lower() in noto_lower:
                            return os.path.join(root, fn)
            except Exception:
                pass
        return None

    def OnGuide(self, evt):
        wx.LaunchDefaultBrowser("https://www.chordpro.org/chordpro/chordpro-directives/")

    def OnGuideMarkdown(self, evt):
        import os
        import wx.html

        # Determina il codice lingua dalla locale wx attiva
        locale = wx.GetLocale()
        lang_code = ''
        if locale:
            canonical = locale.GetCanonicalName()   # es. "it_IT"
            if canonical:
                lang_code = canonical.split('_')[0].lower()  # → "it", "en", "fr"

        # Frozen-aware: nella build congelata guida_*.md e img/GUIDE sono
        # nella cartella dell'exe (glb.path), non dentro lib/songpressplusplus/.
        base_dir = glb.path
        _img_guide_url = 'file:///' + os.path.abspath(os.path.join(base_dir, 'img', 'GUIDE')).replace('\\', '/').lstrip('/') + '/'

        # Priorità: guida_<lang>.md  →  guida.md  →  errore
        candidates = []
        if lang_code:
            candidates.append(os.path.join(base_dir, 'guida_%s.md' % lang_code))
        candidates.append(os.path.join(base_dir, 'guida.md'))

        guide_path = None
        for path in candidates:
            if os.path.exists(path):
                guide_path = path
                break

        if guide_path is None:
            wx.MessageBox(
                _("Guide file not found in the program folder."),
                _("Help"),
                wx.ICON_ERROR,
            )
            return

        try:
            with open(guide_path, 'r', encoding='utf-8') as f:
                md_text = f.read()
        except Exception as e:
            wx.MessageBox(str(e), _("Error"), wx.ICON_ERROR)
            return

        # Riscrittura percorsi immagini (normalizza tutte le varianti)
        import re
        # Pattern che cattura qualsiasi variante del percorso verso img/GUIDE/
        _guide_pat = re.compile(
            r'(!\[[^\]]*\]\()(?:[^()]*?/)?img/GUIDE/'
        )
        if getattr(self.pref, 'guideMarkdownImgPath', False):
            # Typora: percorso assoluto relativo alla root del progetto
            md_text = _guide_pat.sub(r'\1../src/songpressplusplus/img/GUIDE/', md_text)
        else:
            # App: percorso relativo al file .md in src/songpress/
            md_text = _guide_pat.sub(lambda m: m.group(1) + _img_guide_url, md_text)

        html = self._md_to_html(md_text)

        dlg = wx.Dialog(
            self.frame,
            title=_("Quick guide - Songpress++"),
            size=(760, 620),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | wx.MAXIMIZE_BOX,
        )
        dlg.SetMinSize(wx.Size(550, 400))

        sizer = wx.BoxSizer(wx.VERTICAL)

        hw = wx.html.HtmlWindow(dlg, style=wx.html.HW_SCROLLBAR_AUTO)

        # ── Stato ricerca nella guida ─────────────────────────────────
        _search_state = {'term': '', 'matches': [], 'idx': -1, 'html_orig': '', 'html_themed': ''}

        def _guide_search_open():
            """Apre un mini-dialogo di ricerca testuale nella guida."""
            import re as _re2

            sdlg = wx.Dialog(
                dlg, title=_("Find in guide"),
                style=wx.DEFAULT_DIALOG_STYLE | wx.STAY_ON_TOP,
            )
            vsz = wx.BoxSizer(wx.VERTICAL)

            # ── Riga 1: etichetta + campo testo ───────────────────────
            row_find = wx.BoxSizer(wx.HORIZONTAL)
            row_find.Add(
                wx.StaticText(sdlg, label=_("Find:")),
                0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6,
            )
            txt = wx.TextCtrl(
                sdlg, value=_search_state['term'],
                size=(260, -1), style=wx.TE_PROCESS_ENTER,
            )
            row_find.Add(txt, 1, wx.EXPAND)
            vsz.Add(row_find, 0, wx.EXPAND | wx.ALL, 10)

            # ── Riga 2: bottoni navigazione + contatore + Chiudi ──────
            row_btns = wx.BoxSizer(wx.HORIZONTAL)

            # Frecce: stesse icone wx usate dalla toolbar di anteprima stampa
            def _make_arrow_btn(parent, art_id, img_name, label_fallback):
                """
                Crea un BitmapButton con l'icona wx.ArtProvider (stessa usata
                dal PreviewControlBar). Fallback: PNG img/, poi testo puro.
                """
                bmp = wx.ArtProvider.GetBitmap(art_id, wx.ART_BUTTON, (24, 24))
                if not bmp.IsOk():
                    img = wx.Image(glb.AddPath('img/' + img_name))
                    bmp = wx.Bitmap(img) if img.IsOk() else wx.NullBitmap
                if bmp.IsOk():
                    btn = wx.BitmapButton(parent, bitmap=bmp,
                                         style=wx.BU_AUTODRAW)
                    btn.SetToolTip(label_fallback)
                else:
                    btn = wx.Button(parent, label=label_fallback)
                return btn

            btn_prev = _make_arrow_btn(sdlg, wx.ART_GO_BACK,    'arrow_left.png',  _("Previous"))
            btn_next = _make_arrow_btn(sdlg, wx.ART_GO_FORWARD,  'arrow_right.png', _("Next"))
            btn_next.SetDefault()

            lbl_count = wx.StaticText(sdlg, label='', size=(90, -1))
            lbl_count.SetForegroundColour(wx.Colour(80, 80, 80))

            btn_close = wx.Button(sdlg, wx.ID_CANCEL, _("Close"))

            row_btns.Add(btn_prev,  0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
            row_btns.Add(btn_next,  0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
            row_btns.Add(lbl_count, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
            row_btns.AddStretchSpacer()
            row_btns.Add(btn_close, 0, wx.ALIGN_CENTER_VERTICAL)
            vsz.Add(row_btns, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

            sdlg.SetSizer(vsz)
            vsz.Fit(sdlg)
            # Larghezza minima per evitare tagli del contatore
            cur_w, cur_h = sdlg.GetSize()
            sdlg.SetMinSize(wx.Size(max(cur_w, 440), cur_h))
            sdlg.SetSize(wx.Size(max(cur_w, 440), cur_h))

            # ── Logica di ricerca ─────────────────────────────────────
            def _do_search(term, goto_idx=0):
                """Evidenzia tutte le occorrenze di *term* nell'HtmlWindow.
                Il match attivo è in yellowgreen; gli altri in giallo chiaro.
                Un anchor <a name="__active__"> sul match attivo permette
                a wx.html.HtmlWindow di scorrere automaticamente fino ad esso."""
                _search_state['term'] = term
                orig = _search_state.get('html_orig', '')
                if not orig:
                    return
                themed = _search_state.get('html_themed', '') or orig
                if not term:
                    hw.SetPage(themed)
                    _search_state['matches'] = []
                    _search_state['idx'] = -1
                    lbl_count.SetLabel('')
                    return
                escaped = _re2.escape(term)
                # Conta le occorrenze nel testo plain (prima di applicare l'HTML)
                plain = _re2.sub(r'<[^>]+>', '', orig)
                matches = [m.start() for m in _re2.finditer(
                    escaped, plain, _re2.IGNORECASE)]
                n = len(matches)
                if n == 0:
                    hw.SetPage(themed)
                    lbl_count.SetLabel(_("Not found"))
                    lbl_count.SetForegroundColour(wx.Colour(180, 0, 0))
                    _search_state['matches'] = matches
                    _search_state['idx'] = -1
                    lbl_count.GetParent().Layout()
                    return
                idx = max(0, min(goto_idx, n - 1))
                _search_state['matches'] = matches
                _search_state['idx'] = idx
                lbl_count.SetLabel(_("%d of %d") % (idx + 1, n))
                lbl_count.SetForegroundColour(wx.Colour(80, 80, 80))
                lbl_count.GetParent().Layout()
                # Costruisce l'HTML con tutti i match evidenziati;
                # il match attivo riceve bgcolor yellowgreen + anchor navigabile.
                counter = [0]
                def _replace_match(m):
                    i = counter[0]
                    counter[0] += 1
                    text = m.group(1)
                    if i == idx:
                        return ('<a name="__active__"></a>'
                                '<font bgcolor="#9ACD32" color="#000000"><b>' + text + '</b></font>')
                    return '<font bgcolor="#FFFF99" color="#000000">' + text + '</font>'
                highlighted = _re2.sub(r'(?i)(%s)' % escaped, _replace_match, themed)
                hw.SetPage(highlighted)
                # Scorre fino al match attivo tramite l'ancora __active__
                # wx.LogNull sopprime il warning "Ancora HTML __active__ non esistente"
                # che wx emette se SetPage non ha ancora completato il parsing
                _log_null = wx.LogNull()
                hw.ScrollToAnchor("__active__")
                del _log_null

            def _on_next(e):
                term = txt.GetValue().strip()
                if not term:
                    return
                idx = _search_state['idx']
                n   = len(_search_state['matches'])
                _do_search(term, (idx + 1) % n if n else 0)

            def _on_prev(e):
                term = txt.GetValue().strip()
                if not term:
                    return
                idx = _search_state['idx']
                n   = len(_search_state['matches'])
                _do_search(term, (idx - 1) % n if n else 0)

            def _on_close_search(e):
                # Ripristina la pagina con il tema corrente (non l'HTML grezzo)
                _rebuild_page(_dark_mode[0])
                _apply_zoom(_zoom_pct[0])
                _search_state['matches'] = []
                _search_state['idx'] = -1
                sdlg.EndModal(wx.ID_CANCEL)

            btn_next.Bind(wx.EVT_BUTTON, _on_next)
            btn_prev.Bind(wx.EVT_BUTTON, _on_prev)
            btn_close.Bind(wx.EVT_BUTTON, _on_close_search)
            txt.Bind(wx.EVT_TEXT_ENTER, _on_next)
            sdlg.Bind(wx.EVT_CLOSE, _on_close_search)

            txt.SetFocus()
            txt.SetSelection(-1, -1)   # seleziona tutto il testo preesistente
            if _search_state['term']:
                _do_search(_search_state['term'])

            sdlg.ShowModal()
            sdlg.Destroy()

        # ── Menu contestuale tasto destro ──────────────────────────────
        def _on_hw_right_click(evt):
            menu = wx.Menu()

            # Icona copy.png dalla cartella img del progetto
            _copy_img = wx.Image(glb.AddPath('img/copy.png'))
            bmp_copy = wx.Bitmap(_copy_img) if _copy_img.IsOk() else wx.NullBitmap

            item_copy = wx.MenuItem(menu, wx.ID_COPY, _("Copy"))
            if bmp_copy.IsOk():
                item_copy.SetBitmap(bmp_copy)
            menu.Append(item_copy)

            # Abilita "Copia" solo se c'è testo selezionato
            sel = hw.SelectionToText()
            menu.Enable(wx.ID_COPY, bool(sel))

            def _copy(e):
                text = hw.SelectionToText()
                if text and wx.TheClipboard.Open():
                    wx.TheClipboard.SetData(wx.TextDataObject(text))
                    wx.TheClipboard.Close()

            menu.Bind(wx.EVT_MENU, _copy, id=wx.ID_COPY)

            menu.AppendSeparator()

            # ── Voce "Cerca" con icona img/search.png ─────────────────
            _id_search = wx.NewIdRef()
            _search_img = wx.Image(glb.AddPath('img/search.png'))
            _bmp_search = wx.Bitmap(_search_img) if _search_img.IsOk() \
                else wx.ArtProvider.GetBitmap(wx.ART_FIND, wx.ART_MENU, (16, 16))
            item_search = wx.MenuItem(menu, _id_search, _("Find in guide..."))
            if _bmp_search.IsOk():
                item_search.SetBitmap(_bmp_search)
            menu.Append(item_search)

            def _on_search(e):
                # Salva l'HTML corrente la prima volta (prima di ogni evidenziazione)
                if not _search_state.get('html_orig'):
                    _search_state['html_orig'] = hw.GetParser().GetSource() \
                        if hw.GetParser() else ''
                # Se c'è testo selezionato nella guida, lo usa come termine di ricerca
                sel = hw.SelectionToText().strip()
                if sel:
                    _search_state['term'] = sel
                _guide_search_open()

            menu.Bind(wx.EVT_MENU, _on_search, id=_id_search)

            hw.PopupMenu(menu)
            menu.Destroy()

        hw.Bind(wx.EVT_RIGHT_DOWN, _on_hw_right_click)
        # ── Fine menu contestuale ──────────────────────────────────────

        sizer.Add(hw, 1, wx.EXPAND | wx.ALL, 4)

        # ── Stato zoom e tema — ripristinati dalle preferenze ────────
        _zoom_pct = [max(50, min(200, getattr(self.pref, 'guideZoom', 100)))]
        _dark_mode = [bool(getattr(self.pref, 'guideDarkMode', False))]

        # Palette colori per i due temi
        _THEME = {
            False: {   # chiaro
                'bg':       '#ffffff',
                'text':     '#000000',
                'link':     '#0066cc',
                'pre_bg':   '#f4f4f4',
                'pre_fg':   '#000000',
                'th_bg':    '#e8e8e8',
                'td_border':'#cccccc',
                'bq_fg':    '#555555',
                'h_fg':     '#000000',
            },
            True: {    # scuro
                'bg':       '#1e1e1e',
                'text':     '#d4d4d4',
                'link':     '#4fc1ff',
                'pre_bg':   '#2d2d2d',
                'pre_fg':   '#ce9178',
                'th_bg':    '#3a3a3a',
                'td_border':'#555555',
                'bq_fg':    '#999999',
                'h_fg':     '#9cdcfe',
            },
        }

        import re as _re

        def _colorize_body(body_html, dark):
            """
            wx.html.HtmlWindow non applica CSS <style>: usa solo attributi HTML
            legacy. Sostituiamo quindi i tag rilevanti con versioni colorate via
            attributi bgcolor/color/text.
            """
            p = _THEME[dark]

            # <pre ...> → <pre bgcolor="..." color="...">
            body_html = _re.sub(
                r'<pre(\s[^>]*)?>',
                lambda m: '<pre bgcolor="%s"><font color="%s">' % (p['pre_bg'], p['pre_fg']),
                body_html, flags=_re.IGNORECASE,
            )
            body_html = _re.sub(r'</pre>', '</font></pre>', body_html, flags=_re.IGNORECASE)

            # <th ...> → <th bgcolor="...">
            body_html = _re.sub(
                r'<th(\s[^>]*)?>',
                lambda m: '<th bgcolor="%s">' % p['th_bg'],
                body_html, flags=_re.IGNORECASE,
            )

            # Colore intestazioni h1-h4
            for hn in ('h1', 'h2', 'h3', 'h4'):
                body_html = _re.sub(
                    r'<' + hn + r'(\s[^>]*)?>',
                    lambda m, _hn=hn: '<%s><font color="%s">' % (_hn, p['h_fg']),
                    body_html, flags=_re.IGNORECASE,
                )
                body_html = _re.sub(
                    r'</' + hn + r'>',
                    '</font></%s>' % hn,
                    body_html, flags=_re.IGNORECASE,
                )

            return body_html

        def _rebuild_page(dark):
            """Ricostruisce l'HTML con attributi colore compatibili con
            wx.html.HtmlWindow e aggiorna anche il colore di sfondo del widget."""
            p = _THEME[dark]
            body_colored = _colorize_body(html_body, dark)

            # base_href consente a wx.html.HtmlWindow di risolvere i percorsi
            # relativi delle immagini (img/GUIDE/...) sia in sviluppo che
            # quando il programma è installato.
            # Attributi <body> legacy: bgcolor, text, link
            styled = (
                '<html><head></head>'
                '<body bgcolor="%s" text="%s" link="%s">'
                '%s'
                '</body></html>'
            ) % (p['bg'], p['text'], p['link'], body_colored)

            # Colore di sfondo del widget wx (visibile durante lo scroll)
            hw.SetBackgroundColour(wx.Colour(
                int(p['bg'][1:3], 16),
                int(p['bg'][3:5], 16),
                int(p['bg'][5:7], 16),
            ))
            hw.SetPage(styled)
            _search_state['html_themed'] = styled

        # Estraiamo il body dall'HTML già generato per poterlo riciclare
        _body_m = _re.search(r'<body>(.*)</body>', html, _re.DOTALL | _re.IGNORECASE)
        html_body = _body_m.group(1) if _body_m else html

        # ── Inietta anchor <a name="..."> prima di ogni intestazione ──────
        # Necessario quando il parser esterno (python-markdown / mistune) non
        # genera anchor navigabili compatibili con wx.html.HtmlWindow.
        # Se il parser builtin li ha già inseriti, il controllo look-behind li salta.
        def _make_slug(text):
            import re as _rs
            slug = _rs.sub(r'[^\w\s-]', '', text.lower())
            slug = _rs.sub(r'[\s]+', '-', slug.strip())
            slug = _rs.sub(r'-+', '-', slug)
            return slug

        def _inject_anchors(body_html):
            import re as _ri
            def _add_anchor(m):
                level  = m.group(1)
                attrs  = m.group(2) or ''
                content = m.group(3)
                plain  = _ri.sub(r'<[^>]+>', '', content)
                slug   = _make_slug(plain)
                anchor = '<p style="margin:0;padding:0"><a name="%s"></a></p>' % slug
                return '%s<%s%s>%s</%s>' % (anchor, level, attrs, content, level)
            result = _ri.sub(
                r'<(h[1-4])(\s[^>]*)?>(.+?)</\1>',
                lambda m: (
                    m.group(0) if _ri.search(
                        r'<a\s+name=',
                        body_html[max(0, m.start() - 120):m.start()]
                    ) else _add_anchor(m)
                ),
                body_html,
                flags=_ri.DOTALL | _ri.IGNORECASE,
            )
            return result

        html_body = _inject_anchors(html_body)

        # ── Handler link: bindato UNA VOLTA SOLA (fuori da _rebuild_page) ─
        # _rebuild_page viene richiamato ad ogni cambio tema: definire e bindare
        # _on_link_clicked al suo interno accumulerebbe handler multipli.
        def _on_link_clicked(e):
            href = e.GetLinkInfo().GetHref()
            if href.startswith('#'):
                # Normalizza lo slug: collassa trattini multipli (--→-)
                # per allinearsi all'algoritmo di _make_slug
                anchor = _re.sub(r'-+', '-', href[1:])
                _log_null = wx.LogNull()
                hw.ScrollToAnchor(anchor)
                del _log_null
            else:
                wx.LaunchDefaultBrowser(href)
        hw.Bind(wx.html.EVT_HTML_LINK_CLICKED, _on_link_clicked)

        # Carichiamo la pagina iniziale con il tema salvato
        _rebuild_page(_dark_mode[0])

        # ── Barra inferiore ──────────────────────────────────────────
        btn_row = wx.BoxSizer(wx.HORIZONTAL)

        # Pulsante Schermo intero
        btn_max = wx.Button(dlg, wx.ID_ANY, _("Full screen"))
        # Icone maximize_page / reduce (img/vector/*.svg, poi img/*.png 16x16);
        # se mancano, il testo di prima. Il testo è il tooltip.
        setup_maximize_button(dlg, btn_max, _("Full screen"), _("Restore"))

        # ── Zoom: pulsante −, slider, pulsante +, etichetta % ────────
        btn_zoom_out = wx.Button(dlg, wx.ID_ANY, u"−", size=(28, -1))
        btn_zoom_out.SetToolTip(_("Zoom out"))

        zoom_slider = wx.Slider(
            dlg, value=_zoom_pct[0], minValue=50, maxValue=200,
            size=(160, -1),
            style=wx.SL_HORIZONTAL,
        )
        self._styleSliderForTheme(zoom_slider)
        zoom_slider.SetToolTip(_("Zoom (50% – 200%)"))

        btn_zoom_in = wx.Button(dlg, wx.ID_ANY, u"+", size=(28, -1))
        btn_zoom_in.SetToolTip(_("Zoom in"))

        lbl_zoom = wx.StaticText(dlg, label=u"%d%%" % _zoom_pct[0], size=(40, -1))

        def _apply_zoom(pct):
            _zoom_pct[0] = max(50, min(200, pct))
            zoom_slider.SetValue(_zoom_pct[0])
            lbl_zoom.SetLabel(u"%d%%" % _zoom_pct[0])
            # wx.html.HtmlWindow espone SetFonts per variare la dimensione
            # Il secondo argomento è il font fisso; i successivi sono le 7 taglie
            base = _zoom_pct[0] // 10   # 5‥20 per zoom 50‥200
            sizes = [base - 2, base - 1, base, base + 1,
                     base + 2, base + 4, base + 6]
            hw.SetFonts("", "", sizes)
            hw.Refresh()
            self._FixHtmlScrollbars(hw)

        def _on_zoom_out(e):
            _apply_zoom(_zoom_pct[0] - 10)
        def _on_zoom_in(e):
            _apply_zoom(_zoom_pct[0] + 10)
        def _on_slider(e):
            _apply_zoom(zoom_slider.GetValue())

        btn_zoom_out.Bind(wx.EVT_BUTTON, _on_zoom_out)
        btn_zoom_in.Bind(wx.EVT_BUTTON,  _on_zoom_in)
        zoom_slider.Bind(wx.EVT_SLIDER,  _on_slider)

        # ── Radiobutton tema Chiaro / Scuro ──────────────────────────
        rb_light = wx.RadioButton(dlg, label=_(u"Chiaro"), style=wx.RB_GROUP)
        rb_dark  = wx.RadioButton(dlg, label=_(u"Scuro"))
        # Icone sole / luna
        _sun_bmp  = wx.Bitmap(wx.Image(glb.AddPath('img/sun.png')))
        _moon_bmp = wx.Bitmap(wx.Image(glb.AddPath('img/moon.png')))
        icon_light = wx.StaticBitmap(dlg, -1, _sun_bmp)
        icon_dark  = wx.StaticBitmap(dlg, -1, _moon_bmp)
        # Ripristina la selezione salvata
        rb_dark.SetValue(_dark_mode[0])
        rb_light.SetValue(not _dark_mode[0])

        def _on_theme(e):
            dark = rb_dark.GetValue()
            _dark_mode[0] = dark
            _rebuild_page(dark)
            _apply_zoom(_zoom_pct[0])   # riapplica lo zoom dopo il reload

        rb_light.Bind(wx.EVT_RADIOBUTTON, _on_theme)
        rb_dark.Bind(wx.EVT_RADIOBUTTON,  _on_theme)

        btn_close = wx.Button(dlg, wx.ID_OK, _("Close"))

        # Layout barra: [Schermo intero]  [−][slider][+][%]  [Chiaro ☀][Scuro ☾]  [Chiudi]
        btn_row.Add(btn_max,      0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        btn_row.AddStretchSpacer()
        btn_row.Add(btn_zoom_out, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        btn_row.Add(zoom_slider,  0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        btn_row.Add(btn_zoom_in,  0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        btn_row.Add(lbl_zoom,     0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 16)
        btn_row.Add(icon_light,   0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        btn_row.Add(rb_light,     0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        btn_row.Add(icon_dark,    0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        btn_row.Add(rb_dark,      0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 16)
        btn_row.Add(btn_close,    0, wx.ALIGN_CENTER_VERTICAL)

        sizer.Add(btn_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        dlg.SetSizer(sizer)
        dlg.Layout()

        # Applica zoom e tema iniziali (dopo che tutti i controlli sono creati)
        _apply_zoom(_zoom_pct[0])

        # Con wxWidgets 3.3 (wxPython 4.3) la pagina caricata PRIMA che la finestra
        # sia mostrata e dimensionata viene disegnata con riquadri puntinati attorno
        # a ogni blocco. Si ricarica quindi la pagina a finestra già visibile e si
        # sposta il focus sul pulsante Chiudi (così la HtmlWindow non lo ha all'avvio).
        def _late_init():
            _rebuild_page(_dark_mode[0])
            _apply_zoom(_zoom_pct[0])
            self._FixHtmlScrollbars(hw)
            btn_close.SetFocus()
        wx.CallAfter(_late_init)

        # Su Linux la scrollbar va risincronizzata anche quando la finestra
        # viene ridimensionata/massimizzata (pulsante "Schermo intero").
        if wx.Platform != '__WXMSW__':
            def _on_dlg_size(e):
                self._FixHtmlScrollbars(hw)
                e.Skip()
            dlg.Bind(wx.EVT_SIZE, _on_dlg_size)

        dlg.ShowModal()

        # Salva le preferenze in pref (su disco le scriverà OnClose/_SaveGuidePrefs)
        self.pref.guideZoom     = _zoom_pct[0]
        self.pref.guideDarkMode = _dark_mode[0]

        dlg.Destroy()

    @staticmethod
    def _FixHtmlScrollbars(hw):
        """Risincronizza la barra di scorrimento verticale di una HtmlWindow.

        Su wxGTK (Linux), dopo SetPage()/SetFonts() la barra verticale resta
        con il range del contenuto precedente: il cursore non segue la pagina
        e la rotella/trascinamento non scorrono correttamente. Ricalcolare
        layout e scrollbar DOPO che il ciclo eventi ha elaborato il nuovo
        contenuto risolve il problema. No-op su Windows, dove non serve.
        """
        if wx.Platform == '__WXMSW__':
            return

        def _do():
            try:
                if not hw:
                    return
                hw.Layout()
                if hasattr(hw, 'AdjustScrollbars'):
                    hw.AdjustScrollbars()
                hw.SendSizeEvent()
                hw.Refresh()
            except Exception:
                pass   # finestra già distrutta

        wx.CallAfter(_do)

    def _md_to_html(self, md_text):
        """Converte Markdown in HTML per wx.html.HtmlWindow.
        Il viewer usato dipende dalla preferenza pref.guideViewer:
          'markdown' → python-markdown (fallback: mistune → builtin)
          'mistune'  → mistune (fallback: builtin)
          'builtin'  → parser interno sempre
        """
        viewer = getattr(self.pref, 'guideViewer', 'markdown')

        if viewer in ('markdown', 'auto'):
            try:
                import markdown as _markdown_lib
                body = _markdown_lib.markdown(
                    md_text,
                    extensions=['tables', 'fenced_code'],
                )
                return self._md_wrap_html(body)
            except ImportError:
                pass
            # fallthrough a mistune
            viewer = 'mistune'

        if viewer == 'mistune':
            try:
                import mistune as _mistune_lib
                body = _mistune_lib.html(md_text)
                return self._md_wrap_html(body)
            except ImportError:
                pass
            # fallthrough a builtin

        # Parser interno (sempre disponibile)
        return self._md_to_html_builtin(md_text)

    @staticmethod
    def _md_wrap_html(body):
        """Avvolge il corpo HTML con head e stili comuni."""
        return (
            '<html><head><style>'
            'body{font-family:Arial,sans-serif;margin:16px;font-size:13px;}'
            'a{color:#0066cc;}'
            'pre{background:#f4f4f4;padding:8px;border-radius:4px;}'
            'code{background:#f0f0f0;padding:1px 4px;}'
            'table{border-collapse:collapse;}'
            'th,td{border:1px solid #ccc;padding:4px 8px;}'
            'th{background:#e8e8e8;font-weight:bold;}'
            'blockquote{border-left:3px solid #ccc;margin:0 0 0 12px;padding-left:8px;color:#555;}'
            '</style></head>'
            f'<body>{body}</body></html>'
        )

    def _md_to_html_builtin(self, md_text):
        """Parser Markdown interno, usato quando nessuna libreria esterna è disponibile."""
        import re

        # ── Helper ────────────────────────────────────────────────────
        def esc(s):
            """Escape caratteri HTML speciali."""
            return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

        def inline(s):
            """Applica le sostituzioni inline (grassetto, corsivo, code, link, img).

            Ordine di protezione: prima salva come placeholder codice inline,
            immagini e link (che possono contenere underscore), poi applica
            grassetto e corsivo, infine ripristina i placeholder.
            """
            placeholders = []

            def _save(text):
                placeholders.append(text)
                return '\x00PH%d\x00' % (len(placeholders) - 1)

            def _restore(s):
                for i, ph in enumerate(placeholders):
                    s = s.replace('\x00PH%d\x00' % i, ph)
                return s

            # 1. Codice inline `...`
            s = re.sub(r'`(.+?)`',
                       lambda m: _save('<code>' + m.group(1) + '</code>'), s)
            # 2. Immagini cliccabili [![alt](src)](href)
            s = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)',
                       lambda m: _save(
                           '<img src="%s" alt="%s" style="max-width:100%%;">' % (m.group(2), m.group(1))
                       ), s)
            # 3. Link [testo](url) — protegge underscore nel testo e nell'href
            s = re.sub(r'\[([^\]]+)\]\(([^)]+)\)',
                       lambda m: _save('<a href="%s">%s</a>' % (m.group(2), m.group(1))), s)
            # 4. Grassetto+corsivo: ***testo***
            s = re.sub(r'\*\*\*(.+?)\*\*\*', r'<b><i>\1</i></b>', s)
            # 5. Grassetto: **testo** o __testo__
            s = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)
            s = re.sub(r'__(.+?)__',     r'<b>\1</b>', s)
            # 6. Corsivo: *testo* o _testo_
            #    Link, immagini e codice sono già nei placeholder: gli underscore
            #    al loro interno non vengono intaccati dalla regex seguente.
            s = re.sub(r'\*(.+?)\*', r'<i>\1</i>', s)
            s = re.sub(r'_(.+?)_',   r'<i>\1</i>', s)
            # 7. Ripristina tutti i placeholder
            return _restore(s)

        def close_lists(html_lines, list_stack):
            """Chiude tutti i livelli di lista aperti."""
            while list_stack:
                html_lines.append('</' + list_stack.pop() + '>')

        lines = md_text.split('\n')
        html_lines = []
        in_code    = False
        in_table   = False
        table_header_done = False
        in_blockquote = False
        list_stack = []   # stack di 'ul' / 'ol' per liste annidate
        blank_count = 0   # righe vuote consecutive

        for line in lines:
            # ── Blocco codice ─────────────────────────────────────────
            if line.startswith('```'):
                close_lists(html_lines, list_stack)
                if in_table:
                    html_lines.append('</table>')
                    in_table = False
                if in_blockquote:
                    html_lines.append('</blockquote>')
                    in_blockquote = False
                if in_code:
                    html_lines.append('</pre>')
                    in_code = False
                else:
                    html_lines.append('<pre>')
                    in_code = True
                blank_count = 0
                continue

            if in_code:
                html_lines.append(esc(line))
                continue

            # ── Tabella ───────────────────────────────────────────────
            if line.startswith('|'):
                close_lists(html_lines, list_stack)
                if in_blockquote:
                    html_lines.append('</blockquote>')
                    in_blockquote = False
                if not in_table:
                    html_lines.append(
                        '<table border="1" cellpadding="4" cellspacing="0"'
                        ' style="border-collapse:collapse;">'
                    )
                    in_table = True
                    table_header_done = False
                # Riga separatrice (|---|---|) → segna fine intestazione
                if re.match(r'^\|[-| :]+\|$', line):
                    table_header_done = True
                    continue
                cells = [inline(esc(c.strip())) for c in line.strip('|').split('|')]
                if not table_header_done:
                    html_lines.append(
                        '<tr>' + ''.join(f'<th>{c}</th>' for c in cells) + '</tr>'
                    )
                else:
                    html_lines.append(
                        '<tr>' + ''.join(f'<td>{c}</td>' for c in cells) + '</tr>'
                    )
                blank_count = 0
                continue
            else:
                if in_table:
                    html_lines.append('</table>')
                    in_table = False

            # ── Riga vuota ────────────────────────────────────────────
            if line.strip() == '':
                blank_count += 1
                # Chiude blockquote alla prima riga vuota
                if in_blockquote:
                    html_lines.append('</blockquote>')
                    in_blockquote = False
                # Una sola riga vuota tra paragrafi è sufficiente
                if blank_count == 1:
                    html_lines.append('<p style="margin:4px 0"> </p>')
                continue
            blank_count = 0

            # ── Blockquote: > testo ───────────────────────────────────
            bq_match = re.match(r'^> ?(.*)', line)
            if bq_match:
                close_lists(html_lines, list_stack)
                if not in_blockquote:
                    html_lines.append('<blockquote>')
                    in_blockquote = False  # rimane False; il tag è già aperto
                    in_blockquote = True
                html_lines.append(f'<p style="margin:2px 0">{inline(esc(bq_match.group(1)))}</p>')
                continue
            else:
                if in_blockquote:
                    html_lines.append('</blockquote>')
                    in_blockquote = False

            # ── Intestazioni (fino a ######) ──────────────────────────
            h_match = re.match(r'^(#{1,6}) (.*)', line)
            if h_match:
                close_lists(html_lines, list_stack)
                level = len(h_match.group(1))
                text  = h_match.group(2)
                # Genera slug anchor compatibile GitHub:
                # lowercase, spazi→'-', rimuove tutto tranne [a-z0-9_-]
                slug = re.sub(r'[^\w\s-]', '', text.lower())
                slug = re.sub(r'[\s]+', '-', slug.strip())
                slug = re.sub(r'-+', '-', slug)
                # L'anchor va FUORI dall'heading e PRIMA di esso,
                # racchiuso in un <p> a margine zero per non creare spazio visivo.
                # NON va dentro <h> perché _colorize_body aggiunge <font> dentro <h>
                # producendo <h><font><a name> che wx.html.HtmlWindow non naviga.
                html_lines.append(
                    f'<p style="margin:0;padding:0"><a name="{slug}"></a></p>'
                    f'<h{level}>{inline(esc(text))}</h{level}>'
                )
                continue

            # ── Separatore orizzontale ────────────────────────────────
            if re.match(r'^(-{3,}|\*{3,}|_{3,})$', line.strip()):
                close_lists(html_lines, list_stack)
                html_lines.append('<hr/>')
                continue

            # ── Liste puntate (-, *, +) con indentazione ──────────────
            ul_match = re.match(r'^( *)[-*+] (.*)', line)
            if ul_match:
                indent = len(ul_match.group(1)) // 2  # livello 0-based
                content = inline(esc(ul_match.group(2)))
                # Aggiusta lo stack al livello corrente
                while len(list_stack) > indent + 1:
                    html_lines.append('</' + list_stack.pop() + '>')
                if len(list_stack) < indent + 1:
                    html_lines.append('<ul>')
                    list_stack.append('ul')
                elif list_stack and list_stack[-1] == 'ol':
                    html_lines.append('</ol>')
                    list_stack.pop()
                    html_lines.append('<ul>')
                    list_stack.append('ul')
                html_lines.append(f'<li>{content}</li>')
                continue

            # ── Liste numerate (1. 2. …) ──────────────────────────────
            ol_match = re.match(r'^( *)\d+\. (.*)', line)
            if ol_match:
                indent = len(ol_match.group(1)) // 2
                content = inline(esc(ol_match.group(2)))
                while len(list_stack) > indent + 1:
                    html_lines.append('</' + list_stack.pop() + '>')
                if len(list_stack) < indent + 1:
                    html_lines.append('<ol>')
                    list_stack.append('ol')
                elif list_stack and list_stack[-1] == 'ul':
                    html_lines.append('</ul>')
                    list_stack.pop()
                    html_lines.append('<ol>')
                    list_stack.append('ol')
                html_lines.append(f'<li>{content}</li>')
                continue

            # ── Paragrafo generico ────────────────────────────────────
            close_lists(html_lines, list_stack)
            html_lines.append(f'<p style="margin:2px 0">{inline(esc(line))}</p>')

        # ── Chiusura tag rimasti aperti ───────────────────────────────
        close_lists(html_lines, list_stack)
        if in_table:
            html_lines.append('</table>')
        if in_code:
            html_lines.append('</pre>')
        if in_blockquote:
            html_lines.append('</blockquote>')

        body = '\n'.join(html_lines)
        return self._md_wrap_html(body)

    def OnGuideCommandsMarkdown(self, evt):
        """Apre la guida comandi di Songpress++ (guida_comandi_songpress[_lang].md).
        Interfaccia identica a OnGuideMarkdown: ricerca avanzata, zoom, tema chiaro/scuro,
        menu contestuale, schermo intero.
        """
        import os
        import wx.html

        locale = wx.GetLocale()
        lang_code = ''
        if locale:
            canonical = locale.GetCanonicalName()
            if canonical:
                lang_code = canonical.split('_')[0].lower()

        # Frozen-aware: nella build congelata guida_*.md e img/GUIDE sono
        # nella cartella dell'exe (glb.path), non dentro lib/songpressplusplus/.
        base_dir = glb.path
        _img_guide_url = 'file:///' + os.path.abspath(os.path.join(base_dir, 'img', 'GUIDE')).replace('\\', '/').lstrip('/') + '/'

        # Priorità: guida_comandi_songpress_<lang>.md → guida_comandi_songpress.md → errore
        candidates = []
        if lang_code:
            candidates.append(
                os.path.join(base_dir, 'guida_comandi_songpress_%s.md' % lang_code))
        candidates.append(os.path.join(base_dir, 'guida_comandi_songpress.md'))

        guide_path = None
        for path in candidates:
            if os.path.exists(path):
                guide_path = path
                break

        if guide_path is None:
            wx.MessageBox(
                _("Commands guide file not found in the program folder."),
                _("Help"),
                wx.ICON_ERROR,
            )
            return

        try:
            with open(guide_path, 'r', encoding='utf-8') as f:
                md_text = f.read()
        except Exception as e:
            wx.MessageBox(str(e), _("Error"), wx.ICON_ERROR)
            return

        import re
        _guide_pat = re.compile(
            r'(!\[[^\]]*\]\()(?:[^()]*?/)?img/GUIDE/'
        )
        if getattr(self.pref, 'guideMarkdownImgPath', False):
            md_text = _guide_pat.sub(r'\1../src/songpressplusplus/img/GUIDE/', md_text)
        else:
            md_text = _guide_pat.sub(lambda m: m.group(1) + _img_guide_url, md_text)

        html = self._md_to_html(md_text)

        dlg = wx.Dialog(
            self.frame,
            title=_(u"Songpress++ Commands Guide"),
            size=(760, 620),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | wx.MAXIMIZE_BOX,
        )
        dlg.SetMinSize(wx.Size(550, 400))

        sizer = wx.BoxSizer(wx.VERTICAL)
        hw = wx.html.HtmlWindow(dlg, style=wx.html.HW_SCROLLBAR_AUTO)

        # ── Stato ricerca nella guida ─────────────────────────────────
        _search_state = {'term': '', 'matches': [], 'idx': -1, 'html_orig': '', 'html_themed': ''}

        def _guide_search_open():
            """Apre un mini-dialogo di ricerca testuale nella guida."""
            import re as _re2

            sdlg = wx.Dialog(
                dlg, title=_("Find in guide"),
                style=wx.DEFAULT_DIALOG_STYLE | wx.STAY_ON_TOP,
            )
            vsz = wx.BoxSizer(wx.VERTICAL)

            row_find = wx.BoxSizer(wx.HORIZONTAL)
            row_find.Add(
                wx.StaticText(sdlg, label=_("Find:")),
                0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6,
            )
            txt = wx.TextCtrl(
                sdlg, value=_search_state['term'],
                size=(260, -1), style=wx.TE_PROCESS_ENTER,
            )
            row_find.Add(txt, 1, wx.EXPAND)
            vsz.Add(row_find, 0, wx.EXPAND | wx.ALL, 10)

            row_btns = wx.BoxSizer(wx.HORIZONTAL)

            def _make_arrow_btn(parent, art_id, img_name, label_fallback):
                bmp = wx.ArtProvider.GetBitmap(art_id, wx.ART_BUTTON, (24, 24))
                if not bmp.IsOk():
                    img = wx.Image(glb.AddPath('img/' + img_name))
                    bmp = wx.Bitmap(img) if img.IsOk() else wx.NullBitmap
                if bmp.IsOk():
                    btn = wx.BitmapButton(parent, bitmap=bmp, style=wx.BU_AUTODRAW)
                    btn.SetToolTip(label_fallback)
                else:
                    btn = wx.Button(parent, label=label_fallback)
                return btn

            btn_prev = _make_arrow_btn(sdlg, wx.ART_GO_BACK,    'arrow_left.png',  _("Previous"))
            btn_next = _make_arrow_btn(sdlg, wx.ART_GO_FORWARD, 'arrow_right.png', _("Next"))
            btn_next.SetDefault()

            lbl_count = wx.StaticText(sdlg, label='', size=(90, -1))
            lbl_count.SetForegroundColour(wx.Colour(80, 80, 80))

            btn_close = wx.Button(sdlg, wx.ID_CANCEL, _("Close"))

            row_btns.Add(btn_prev,  0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
            row_btns.Add(btn_next,  0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
            row_btns.Add(lbl_count, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
            row_btns.AddStretchSpacer()
            row_btns.Add(btn_close, 0, wx.ALIGN_CENTER_VERTICAL)
            vsz.Add(row_btns, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

            sdlg.SetSizer(vsz)
            vsz.Fit(sdlg)
            cur_w, cur_h = sdlg.GetSize()
            sdlg.SetMinSize(wx.Size(max(cur_w, 440), cur_h))
            sdlg.SetSize(wx.Size(max(cur_w, 440), cur_h))

            def _do_search(term, goto_idx=0):
                _search_state['term'] = term
                orig = _search_state.get('html_orig', '')
                if not orig:
                    return
                themed = _search_state.get('html_themed', '') or orig
                if not term:
                    hw.SetPage(themed)
                    _search_state['matches'] = []
                    _search_state['idx'] = -1
                    lbl_count.SetLabel('')
                    return
                escaped = _re2.escape(term)
                plain = _re2.sub(r'<[^>]+>', '', orig)
                matches = [m.start() for m in _re2.finditer(escaped, plain, _re2.IGNORECASE)]
                n = len(matches)
                if n == 0:
                    hw.SetPage(themed)
                    lbl_count.SetLabel(_("Not found"))
                    lbl_count.SetForegroundColour(wx.Colour(180, 0, 0))
                    _search_state['matches'] = matches
                    _search_state['idx'] = -1
                    lbl_count.GetParent().Layout()
                    return
                idx = max(0, min(goto_idx, n - 1))
                _search_state['matches'] = matches
                _search_state['idx'] = idx
                lbl_count.SetLabel(_("%d of %d") % (idx + 1, n))
                lbl_count.SetForegroundColour(wx.Colour(80, 80, 80))
                lbl_count.GetParent().Layout()
                counter = [0]
                def _replace_match(m):
                    i = counter[0]
                    counter[0] += 1
                    text = m.group(1)
                    if i == idx:
                        return ('<a name="__active__"></a>'
                                '<font bgcolor="#9ACD32" color="#000000"><b>' + text + '</b></font>')
                    return '<font bgcolor="#FFFF99" color="#000000">' + text + '</font>'
                highlighted = _re2.sub(r'(?i)(%s)' % escaped, _replace_match, themed)
                hw.SetPage(highlighted)
                _log_null = wx.LogNull()
                hw.ScrollToAnchor("__active__")
                del _log_null

            def _on_next(e):
                term = txt.GetValue().strip()
                if not term:
                    return
                idx = _search_state['idx']
                n   = len(_search_state['matches'])
                _do_search(term, (idx + 1) % n if n else 0)

            def _on_prev(e):
                term = txt.GetValue().strip()
                if not term:
                    return
                idx = _search_state['idx']
                n   = len(_search_state['matches'])
                _do_search(term, (idx - 1) % n if n else 0)

            def _on_close_search(e):
                # Ripristina la pagina con il tema corrente (non l'HTML grezzo)
                _rebuild_page(_dark_mode[0])
                _apply_zoom(_zoom_pct[0])
                _search_state['matches'] = []
                _search_state['idx'] = -1
                sdlg.EndModal(wx.ID_CANCEL)

            btn_next.Bind(wx.EVT_BUTTON, _on_next)
            btn_prev.Bind(wx.EVT_BUTTON, _on_prev)
            btn_close.Bind(wx.EVT_BUTTON, _on_close_search)
            txt.Bind(wx.EVT_TEXT_ENTER, _on_next)
            sdlg.Bind(wx.EVT_CLOSE, _on_close_search)

            txt.SetFocus()
            txt.SetSelection(-1, -1)
            if _search_state['term']:
                _do_search(_search_state['term'])

            sdlg.ShowModal()
            sdlg.Destroy()

        # ── Menu contestuale tasto destro ──────────────────────────────
        def _on_hw_right_click(evt):
            menu = wx.Menu()

            _copy_img = wx.Image(glb.AddPath('img/copy.png'))
            bmp_copy = wx.Bitmap(_copy_img) if _copy_img.IsOk() else wx.NullBitmap

            item_copy = wx.MenuItem(menu, wx.ID_COPY, _("Copy"))
            if bmp_copy.IsOk():
                item_copy.SetBitmap(bmp_copy)
            menu.Append(item_copy)

            sel = hw.SelectionToText()
            menu.Enable(wx.ID_COPY, bool(sel))

            def _copy(e):
                text = hw.SelectionToText()
                if text and wx.TheClipboard.Open():
                    wx.TheClipboard.SetData(wx.TextDataObject(text))
                    wx.TheClipboard.Close()

            menu.Bind(wx.EVT_MENU, _copy, id=wx.ID_COPY)
            menu.AppendSeparator()

            _id_search = wx.NewIdRef()
            _search_img = wx.Image(glb.AddPath('img/search.png'))
            _bmp_search = wx.Bitmap(_search_img) if _search_img.IsOk() \
                else wx.ArtProvider.GetBitmap(wx.ART_FIND, wx.ART_MENU, (16, 16))
            item_search = wx.MenuItem(menu, _id_search, _("Find in guide..."))
            if _bmp_search.IsOk():
                item_search.SetBitmap(_bmp_search)
            menu.Append(item_search)

            def _on_search(e):
                if not _search_state.get('html_orig'):
                    _search_state['html_orig'] = hw.GetParser().GetSource() \
                        if hw.GetParser() else ''
                # Se c'è testo selezionato nella guida, lo usa come termine di ricerca
                sel = hw.SelectionToText().strip()
                if sel:
                    _search_state['term'] = sel
                _guide_search_open()

            menu.Bind(wx.EVT_MENU, _on_search, id=_id_search)
            hw.PopupMenu(menu)
            menu.Destroy()

        hw.Bind(wx.EVT_RIGHT_DOWN, _on_hw_right_click)

        sizer.Add(hw, 1, wx.EXPAND | wx.ALL, 4)

        # ── Stato zoom e tema — condivisi con OnGuideMarkdown ────────
        _zoom_pct  = [max(50, min(200, getattr(self.pref, 'guideZoom', 100)))]
        _dark_mode = [bool(getattr(self.pref, 'guideDarkMode', False))]

        _THEME = {
            False: {
                'bg':       '#ffffff', 'text':     '#000000', 'link':     '#0066cc',
                'pre_bg':   '#f4f4f4', 'pre_fg':   '#000000', 'th_bg':    '#e8e8e8',
                'td_border':'#cccccc', 'bq_fg':    '#555555', 'h_fg':     '#000000',
            },
            True: {
                'bg':       '#1e1e1e', 'text':     '#d4d4d4', 'link':     '#4fc1ff',
                'pre_bg':   '#2d2d2d', 'pre_fg':   '#ce9178', 'th_bg':    '#3a3a3a',
                'td_border':'#555555', 'bq_fg':    '#999999', 'h_fg':     '#9cdcfe',
            },
        }

        import re as _re

        def _colorize_body(body_html, dark):
            p = _THEME[dark]
            body_html = _re.sub(
                r'<pre(\s[^>]*)?>',
                lambda m: '<pre bgcolor="%s"><font color="%s">' % (p['pre_bg'], p['pre_fg']),
                body_html, flags=_re.IGNORECASE,
            )
            body_html = _re.sub(r'</pre>', '</font></pre>', body_html, flags=_re.IGNORECASE)
            body_html = _re.sub(
                r'<th(\s[^>]*)?>',
                lambda m: '<th bgcolor="%s">' % p['th_bg'],
                body_html, flags=_re.IGNORECASE,
            )
            for hn in ('h1', 'h2', 'h3', 'h4'):
                body_html = _re.sub(
                    r'<' + hn + r'(\s[^>]*)?>',
                    lambda m, _hn=hn: '<%s><font color="%s">' % (_hn, p['h_fg']),
                    body_html, flags=_re.IGNORECASE,
                )
                body_html = _re.sub(
                    r'</' + hn + r'>',
                    '</font></%s>' % hn,
                    body_html, flags=_re.IGNORECASE,
                )
            return body_html

        def _rebuild_page(dark):
            p = _THEME[dark]
            body_colored = _colorize_body(html_body, dark)
            styled = (
                '<html><head></head>'
                '<body bgcolor="%s" text="%s" link="%s">'
                '%s'
                '</body></html>'
            ) % (p['bg'], p['text'], p['link'], body_colored)
            hw.SetBackgroundColour(wx.Colour(
                int(p['bg'][1:3], 16),
                int(p['bg'][3:5], 16),
                int(p['bg'][5:7], 16),
            ))
            hw.SetPage(styled)
            _search_state['html_themed'] = styled

        _body_m = _re.search(r'<body>(.*)</body>', html, _re.DOTALL | _re.IGNORECASE)
        html_body = _body_m.group(1) if _body_m else html
        _search_state['html_orig'] = html

        # ── Inietta anchor prima di ogni intestazione (parser esterni non li aggiungono) ─
        def _make_slug(text):
            slug = _re.sub(r'[^\w\s-]', '', text.lower())
            slug = _re.sub(r'[\s]+', '-', slug.strip())
            slug = _re.sub(r'-+', '-', slug)
            return slug

        def _inject_anchors(body_html):
            def _add_anchor(m):
                level   = m.group(1)
                attrs   = m.group(2) or ''
                content = m.group(3)
                plain   = _re.sub(r'<[^>]+>', '', content)
                slug    = _make_slug(plain)
                anchor  = '<p style="margin:0;padding:0"><a name="%s"></a></p>' % slug
                return '%s<%s%s>%s</%s>' % (anchor, level, attrs, content, level)
            return _re.sub(
                r'<(h[1-4])(\s[^>]*)?>(.+?)</\1>',
                lambda m: (
                    m.group(0) if _re.search(r'<a\s+name=', body_html[max(0, m.start()-120):m.start()])
                    else _add_anchor(m)
                ),
                body_html,
                flags=_re.DOTALL | _re.IGNORECASE,
            )

        html_body = _inject_anchors(html_body)

        # ── Handler link: bindato UNA VOLTA SOLA (fuori da _rebuild_page) ─
        def _on_link_clicked(e):
            href = e.GetLinkInfo().GetHref()
            if href.startswith('#'):
                anchor = _re.sub(r'-+', '-', href[1:])
                _log_null = wx.LogNull()
                hw.ScrollToAnchor(anchor)
                del _log_null
            else:
                wx.LaunchDefaultBrowser(href)
        hw.Bind(wx.html.EVT_HTML_LINK_CLICKED, _on_link_clicked)

        _rebuild_page(_dark_mode[0])

        # ── Barra inferiore: identica a OnGuideMarkdown ───────────────
        btn_row = wx.BoxSizer(wx.HORIZONTAL)

        btn_max = wx.Button(dlg, wx.ID_ANY, _("Full screen"))
        # Icone maximize_page / reduce (img/vector/*.svg, poi img/*.png 16x16);
        # se mancano, il testo di prima. Il testo è il tooltip.
        setup_maximize_button(dlg, btn_max, _("Full screen"), _("Restore"))

        btn_zoom_out = wx.Button(dlg, wx.ID_ANY, u"−", size=(28, -1))
        btn_zoom_out.SetToolTip(_("Zoom out"))

        zoom_slider = wx.Slider(
            dlg, value=_zoom_pct[0], minValue=50, maxValue=200,
            size=(160, -1), style=wx.SL_HORIZONTAL,
        )
        self._styleSliderForTheme(zoom_slider)
        zoom_slider.SetToolTip(_("Zoom (50% – 200%)"))

        btn_zoom_in = wx.Button(dlg, wx.ID_ANY, u"+", size=(28, -1))
        btn_zoom_in.SetToolTip(_("Zoom in"))

        lbl_zoom = wx.StaticText(dlg, label=u"%d%%" % _zoom_pct[0], size=(40, -1))

        def _apply_zoom(pct):
            _zoom_pct[0] = max(50, min(200, pct))
            zoom_slider.SetValue(_zoom_pct[0])
            lbl_zoom.SetLabel(u"%d%%" % _zoom_pct[0])
            base  = _zoom_pct[0] // 10
            sizes = [base - 2, base - 1, base, base + 1, base + 2, base + 4, base + 6]
            hw.SetFonts("", "", sizes)
            hw.Refresh()
            self._FixHtmlScrollbars(hw)

        btn_zoom_out.Bind(wx.EVT_BUTTON, lambda e: _apply_zoom(_zoom_pct[0] - 10))
        btn_zoom_in.Bind(wx.EVT_BUTTON,  lambda e: _apply_zoom(_zoom_pct[0] + 10))
        zoom_slider.Bind(wx.EVT_SLIDER,  lambda e: _apply_zoom(zoom_slider.GetValue()))

        rb_light = wx.RadioButton(dlg, label=_(u"Chiaro"), style=wx.RB_GROUP)
        rb_dark  = wx.RadioButton(dlg, label=_(u"Scuro"))
        _sun_bmp  = wx.Bitmap(wx.Image(glb.AddPath('img/sun.png')))
        _moon_bmp = wx.Bitmap(wx.Image(glb.AddPath('img/moon.png')))
        icon_light = wx.StaticBitmap(dlg, -1, _sun_bmp)
        icon_dark  = wx.StaticBitmap(dlg, -1, _moon_bmp)
        rb_dark.SetValue(_dark_mode[0])
        rb_light.SetValue(not _dark_mode[0])

        def _on_theme(e):
            dark = rb_dark.GetValue()
            _dark_mode[0] = dark
            _rebuild_page(dark)
            _apply_zoom(_zoom_pct[0])

        rb_light.Bind(wx.EVT_RADIOBUTTON, _on_theme)
        rb_dark.Bind(wx.EVT_RADIOBUTTON,  _on_theme)

        btn_close = wx.Button(dlg, wx.ID_OK, _("Close"))

        btn_row.Add(btn_max,      0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        btn_row.AddStretchSpacer()
        btn_row.Add(btn_zoom_out, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        btn_row.Add(zoom_slider,  0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        btn_row.Add(btn_zoom_in,  0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        btn_row.Add(lbl_zoom,     0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 16)
        btn_row.Add(icon_light,   0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        btn_row.Add(rb_light,     0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        btn_row.Add(icon_dark,    0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 2)
        btn_row.Add(rb_dark,      0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 16)
        btn_row.Add(btn_close,    0, wx.ALIGN_CENTER_VERTICAL)

        sizer.Add(btn_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # ── Tasto destro apre la ricerca, Ctrl+F anche ────────────────
        def _on_key(event):
            if event.GetKeyCode() == ord('F') and event.ControlDown():
                _guide_search_open()
            event.Skip()
        hw.Bind(wx.EVT_KEY_DOWN, _on_key)
        dlg.Bind(wx.EVT_KEY_DOWN, _on_key)

        dlg.SetSizer(sizer)
        dlg.Layout()
        _apply_zoom(_zoom_pct[0])

        # Con wxWidgets 3.3 (wxPython 4.3) la pagina caricata PRIMA che la finestra
        # sia mostrata e dimensionata viene disegnata con riquadri puntinati attorno
        # a ogni blocco. Si ricarica quindi la pagina a finestra già visibile e si
        # sposta il focus sul pulsante Chiudi (così la HtmlWindow non lo ha all'avvio).
        def _late_init():
            _rebuild_page(_dark_mode[0])
            _apply_zoom(_zoom_pct[0])
            self._FixHtmlScrollbars(hw)
            btn_close.SetFocus()
        wx.CallAfter(_late_init)

        # Su Linux la scrollbar va risincronizzata anche quando la finestra
        # viene ridimensionata/massimizzata (pulsante "Schermo intero").
        if wx.Platform != '__WXMSW__':
            def _on_dlg_size(e):
                self._FixHtmlScrollbars(hw)
                e.Skip()
            dlg.Bind(wx.EVT_SIZE, _on_dlg_size)

        dlg.ShowModal()

        # Salva zoom e tema nelle preferenze (condivise con OnGuideMarkdown)
        self.pref.guideZoom     = _zoom_pct[0]
        self.pref.guideDarkMode = _dark_mode[0]

        dlg.Destroy()

    def OnIdle(self, evt):
        try:
            cp = self.text.CanPaste()
            self.mainToolBar.EnableTool(self.pasteTool, cp)
            self.menuBar.Enable(self.pasteMenuId, cp)
            pc = cp and self._PasteChordsWanted()
            self.mainToolBar.EnableTool(self.pasteChordsTool, pc)
            self.menuBar.Enable(self.pasteChordsMenuId, pc)
        except Exception:
            # When frame is closed, this method may still be executed, generating an exception
            # because UI elements have been destroyed. Simply ignore it.
            pass
        evt.Skip()

    def OnFormatFont(self, evt):
        f = FontFaceDialog(
            self.frame,
            wx.ID_ANY,
            _("Songpress++ Page Text"),
            self.pref.format,
            self.pref.decorator,
            self.pref.decoratorFormat,
            greyBackground=getattr(self.pref, 'greyBackground', True)
        )
        if f.ShowModal() == wx.ID_OK:
            self.pref.SetFont(f.GetValue())
            self.SetFont()

    def OnTextFont(self, evt):
        data = wx.FontData()
        data.EnableEffects(True)
        data.SetInitialFont(self.pref.format.wxFont)
        data.SetColour(self.pref.format.color)

        dialog = wx.FontDialog(self.frame, data)
        dialog.SetTitle(_("Songpress++ Editor Font"))
        if dialog.ShowModal() == wx.ID_OK:
            retData = dialog.GetFontData()
            font = retData.GetChosenFont()
            face = font.GetFaceName()
            size = font.GetPointSize()
            color = retData.GetColour().GetAsString(wx.C2S_HTML_SYNTAX)
            bold      = font.GetWeight() >= wx.FONTWEIGHT_BOLD
            italic    = font.GetStyle()  == wx.FONTSTYLE_ITALIC
            underline = font.GetUnderlined()

            opening = f"{{textfont:{face}}}{{textsize:{size}}}{{textcolour:{color}}}"
            closing = "{textfont}{textsize}{textcolour}"
            if bold:
                opening += "{textbold:1}";      closing = "{textbold}" + closing
            if italic:
                opening += "{textitalic:1}";    closing = "{textitalic}" + closing
            if underline:
                opening += "{textunderline:1}"; closing = "{textunderline}" + closing

            self.InsertWithCaret(opening + "|" + closing)

    def OnChordFont(self, evt):
        data = wx.FontData()
        data.EnableEffects(True)
        data.SetInitialFont(self.pref.format.wxFont)
        data.SetColour(self.pref.format.color)

        dialog = wx.FontDialog(self.frame, data)
        dialog.SetTitle(_("Chord font - Songpress++"))
        if dialog.ShowModal() == wx.ID_OK:
            retData = dialog.GetFontData()
            font = retData.GetChosenFont()
            face = font.GetFaceName()
            size = font.GetPointSize()
            color = retData.GetColour().GetAsString(wx.C2S_HTML_SYNTAX)
            bold      = font.GetWeight() >= wx.FONTWEIGHT_BOLD
            italic    = font.GetStyle()  == wx.FONTSTYLE_ITALIC
            underline = font.GetUnderlined()

            opening = f"{{chordfont:{face}}}{{chordsize:{size}}}{{chordcolour:{color}}}"
            closing = "{chordfont}{chordsize}{chordcolour}"
            if bold:
                opening += "{chordbold:1}";      closing = "{chordbold}" + closing
            if italic:
                opening += "{chorditalic:1}";    closing = "{chorditalic}" + closing
            if underline:
                opening += "{chordunderline:1}"; closing = "{chordunderline}" + closing

            # Le direttive chord* stilano solo gli accordi tra [..]. Racchiude
            # quindi il cursore/selezione in [ ] così ciò che si digita è un
            # accordo vero e lo stile è visibile subito nell'anteprima. Non
            # aggiunge le parentesi se la selezione ne contiene già.
            sel = self.text.GetSelectedText() or ""
            caret = "|" if "[" in sel else "[|]"
            self.InsertWithCaret(opening + caret + closing)

    def OnTranspose(self, evt):
        sel = self.text.GetSelectedText()
        selected_text = sel if sel else None
        full_text = self.text.GetText()
        t = MyTransposeDialog(self.frame, self.pref.notations, full_text, selected_text)
        if t.ShowModal() == wx.ID_OK:
            transposed = t.GetTransposed()
            if t.SelectionOnly():
                # Build the complete final document in one shot:
                # splice the transposed selection back and (if checked)
                # update all {beats_time:} directives — then write once.
                final = t.GetTransposedFullText(transposed)
                self.text.SetText(final)
            else:
                self.text.SetText(transposed)

    def OnSimplifyChords(self, evt):
        self.text.AutoChangeMode(True)
        t = self.text.GetTextOrSelection()
        notation = autodetectNotation(t, self.pref.notations)
        count, c, dc, e, de = findEasiestKey(t, self.pref.GetEasyChords(), notation)
        title = _("Simplify chords")
        if count > 0 and dc != de:
            msg = _("The key of your song, %s, is not the easiest to play (difficulty: %.1f/5.0).\n") % (c, 5 * dc)
            msg += _("Do you want to transpose the key %s, which is the easiest one (difficulty: %.1f/5.0)?") % (e, 5 * de)
            d = wx.GenericMessageDialog(self.frame, msg, title, wx.YES_NO | wx.ICON_QUESTION)
            if d.ShowModal() == wx.ID_YES:
                t = transposeChordPro(translateChord(c, notation), translateChord(e, notation), t, notation)
                self.text.ReplaceTextOrSelection(t)
        else:
            if count > 0:
                msg = _("The key of your song, %s, is already the easiest to play (difficulty: %.1f/5.0).\n") % (c, 5 * dc)
            else:
                msg = _("Your song or current selection does not contain any chords.")
            d = wx.GenericMessageDialog(self.frame, msg, title, wx.OK | wx.ICON_INFORMATION)
            d.ShowModal()
        self.text.AutoChangeMode(False)

    def OnChangeChordNotation(self, evt):
        t = MyNotationDialog(self.frame, self.pref.notations, self.text.GetTextOrSelection())
        if t.ShowModal() == wx.ID_OK:
            self.text.ReplaceTextOrSelection(t.ChangeChordNotation())

    def OnNormalizeChords(self, evt):
        t = MyNormalizeDialog(self.frame, self.pref.notations, self.text.GetTextOrSelection())
        if t.ShowModal() == wx.ID_OK:
            self.text.ReplaceTextOrSelection(t.NormalizeChords())

    def OnConvertTabToChordpro(self, evt):
        t = self.text.GetTextOrSelection()
        n = testTabFormat(t, self.pref.notations)
        if n is not None:
            self.text.ReplaceTextOrSelection(tab2ChordPro(t, n))

    def OnChordProImport(self, evt):
        """Racchiude tra [ ] gli accordi attaccati al testo (brano o selezione).

        Es.:  LAProtegga il popoSOLlo  ->  [LA]Protegga il popo[SOL]lo
        Usa la notazione predefinita corrente (self.pref.notations[0]).
        """
        # --- notazione corrente -------------------------------------
        if not self.pref.notations:
            wx.MessageBox(
                _("No chord notation is available. Check Options > General."),
                _("Convert glued chords"), wx.OK | wx.ICON_ERROR, self.frame)
            return
        notation = self.pref.notations[0]

        # --- conversione --------------------------------------------
        t = self.text.GetTextOrSelection()
        try:
            roots = get_roots(notation, self.pref.notations)
            res = chordpro_convert(t, roots)
        except Exception as e:
            wx.MessageBox(
                _("Cannot convert chords: %s") % e,
                _("Convert glued chords"), wx.OK | wx.ICON_ERROR, self.frame)
            return

        # --- esiti che non modificano il testo ----------------------
        if res.status == chordpro_import.EMPTY:
            self.statusBar.SetStatusText(_("Nothing to convert: the text is empty"))
            return

        if res.status == chordpro_import.ALREADY_CHORDPRO:
            self.statusBar.SetStatusText(
                _("Nothing to convert: chords are already in ChordPro format"))
            return

        if res.status == chordpro_import.NO_CHORDS:
            wx.MessageBox(
                _("No glued chords were found using the %(desc)s notation.\n\n"
                  "Chords must be attached to the lyrics, e.g. %(example)s\n\n"
                  "If the song uses a different notation, change it in "
                  "Options > General > Default notation.")
                % {'desc': getattr(notation, 'desc', notation.id),
                   'example': '%sProtegga il popo%slo' % (roots[0], roots[1])},
                _("Convert glued chords"), wx.OK | wx.ICON_INFORMATION, self.frame)
            return

        # --- conversione riuscita -----------------------------------
        with undo_action(self.text):
            self.text.ReplaceTextOrSelection(res.text)
        self.statusBar.SetStatusText(
            _("%d chords converted to ChordPro") % res.added)

    def OnRemoveSpuriousBlankLines(self, evt):
        self.text.ReplaceTextOrSelection(removeSpuriousLines(self.text.GetTextOrSelection()))

    def OnOptions(self, evt):
        def _apply_prefs():
            self.text.SetFont(self.pref.editorFace, int(self.pref.editorSize))
            self.SetDefaultExtension(self.pref.defaultExtension)
            self.previewCanvas.SetLineWidths(self.pref.titleLineWidth, self.pref.verseBoxWidth)
            self._applyKlavierHighlightColor()
            self._applyFingerNumColor()
            self.text.SetBgColour(getattr(self.pref, 'editorBgHex', '#FFFFFF'))
            self.text.SetSelColour(getattr(self.pref, 'selColourHex', '#3399FF'))
            self.text.SetCaretColour(getattr(self.pref, 'caretColourHex', '#000000'))
            _sc = getattr(self.pref, 'syntaxColours', {})
            for _k, _sid in [('normal', 11), ('chorus', 15), ('chord', 12), ('command', 13), ('attr', 14), ('comment', 16), ('tabgrid', 17)]:
                if _k in _sc:
                    self.text.SetSyntaxColour(_sid, _sc[_k])
            self.text.ApplyMultiCursor(getattr(self.pref, 'multiCursor', False))
            self._UpdateStatusIndicators()
            self._SaveCustomColours()
            self.previewCanvas.SetTempoDisplay(getattr(self.pref, 'tempoDisplay', 0))
            self.previewCanvas.SetTempoIconSize(getattr(self.pref, 'tempoIconSize', 24))
            self.previewCanvas.SetTempoIconColour(self._getTempoIconColour())
            self.previewCanvas.SetGridDisplayMode(getattr(self.pref, 'gridDisplayMode', 'pipe'))
            self.previewCanvas.SetGridDefaultLabel(getattr(self.pref, 'gridDefaultLabel', None))
            self.previewCanvas.SetGridSizeDir(getattr(self.pref, 'gridSizeDir', 'both'))
            self.previewCanvas.SetPageMarginsMm(self._margin_top, self._margin_bottom)
            self.previewCanvas.SetDurationBeatsPrefs(
                getattr(self.pref, 'durationBeatsColourHex', '#6464C8'),
                getattr(self.pref, 'durationBeatsSizePct', 60),
                getattr(self.pref, 'durationBeatsBold', False),
                getattr(self.pref, 'durationBeatsAlign', 'right'),
                getattr(self.pref, 'durationBeatsMode', 'number'),
            )
            # Bug fix: usa ignore_selection=True per evitare che una selezione
            # residua da Trova/Sostituisci faccia mostrare nell'anteprima solo
            # il testo trovato (es. "ffffff") invece dell'intero documento.
            self.previewCanvas.Refresh(self._get_display_text(ignore_selection=True))
            # La visibilita' dei metadati {meta:} e' una preferenza persistente
            # (stessa del dialogo Inserisci > Metadato): la si salva subito.
            self._SaveTempoDisplay()
            # Aggiorna il MinSize del pane AUI in base alla preferenza corrente
            self._ApplyPreviewMinSize()
            # Aggiorna i colori delle caption bar con i nuovi valori da pref
            self._dockArt._pref = self.pref
            # NB: NON chiamare self._mgr.Update() qui. In agw AUI,
            # Update() è implementato come wx.CallAfter(DoUpdate), quindi
            # il DoUpdate gira DOPO il ritorno di _apply_prefs.  In quel
            # momento DoUpdate sovrascrive i BestSize delle toolbar con
            # valori pre-rebuild (letti prima che le icone cambino
            # dimensione), impedendo il ridimensionamento su layout
            # multi-riga.  _FinalizeToolbarLayout() fa già DoUpdate()
            # sincrono, che applica anche i cambi preview/dockArt.
            self._ApplyRestartMenuVisibility()
            # Riflette subito l'opzione "percorso completo nel titolo".
            self.UpdateTitle()
            self._ApplyMainToolBarVisibility()
            self._ApplyFormatToolBarVisibility()
            self._ApplyInsertToolBarVisibility()
            self._ApplyViewToolBarVisibility()
            self._FinalizeToolbarLayout()
            self._ApplyZoomIconSize()

        f = MyPreferencesDialog(self.frame, self.pref, easyChords, on_apply=_apply_prefs,
                                previewCanvas=self.previewCanvas)
        if f.ShowModal() == wx.ID_OK:
            _apply_prefs()
        if f.clearRecentFiles:
            self._ClearRecentFiles()
        if getattr(f, '_restart_requested', False):
            self.OnRestart(None)

    def _ClearRecentFiles(self):
        """Remove all entries from the recent files history."""
        self.ClearRecentFiles()

    def _applyKlavierHighlightColor(self):
        """Converte klavierHighlightHex in wx.Colour e lo applica al decorator.
        Imposta anche il colore globale del tasto d'ottava in KlavierRenderer."""
        self.pref.decorator.klavierHighlightColor = self._getKlavierHighlightColour()
        try:
            KlavierRenderer.set_octave_highlight_color(self._getKlavierOctaveColour())
        except Exception:
            pass
        try:
            KlavierRenderer.set_middle_c_color(self._getKlavierMiddleCColour())
        except Exception:
            pass
        try:
            KlavierRenderer.set_middle_c_label(self._getKlavierMiddleCLabel())
        except Exception:
            pass
        try:
            KlavierRenderer.set_keyboard_scale_pct(
                getattr(self.pref, 'klavierScalePct', 100))
        except Exception:
            pass

    # Segno sul DO centrale: voci della scelta nelle finestre "Tasti accordo" e
    # "Diteggiatura" e valore scritto nella direttiva (middlec=<token>).
    _MIDC_MODE_TOKENS = ('show', 'label', 'both')   # puntino, scritta, entrambi

    def _MakeMiddleCModeChoice(self, parent):
        """Scelta del segno sul DO centrale: puntino / scritta / puntino + scritta."""
        ch = wx.Choice(parent, wx.ID_ANY, choices=[
            _(u"Dot"), _(u"Label"), _(u"Dot and label")])
        ch.SetSelection(0)
        ch.SetToolTip(_(u"How the middle C key is marked."))
        return ch

    def _MidcModeToIndex(self, mode):
        """Modalità letta dalla direttiva ('dot'/'label'/'both') -> indice scelta."""
        return {'dot': 0, 'label': 1, 'both': 2}.get(mode, 0)

    def _MidcIndexToToken(self, idx):
        """Indice della scelta -> valore di middlec= ('show'/'label'/'both')."""
        toks = self._MIDC_MODE_TOKENS
        return toks[idx] if 0 <= idx < len(toks) else toks[0]

    _EN_12 = ['C', 'C#', 'D', 'D#', 'E', 'F',
              'F#', 'G', 'G#', 'A', 'A#', 'B']

    def _NoteNameInCurrentNotation(self, semi, fallback=None):
        """Nome della nota (semitono 0-11) nella notazione predefinita scelta
        in Opzioni > Generale (Do, DO, C, 1, ...).

        Si traduce dalla notazione inglese a quella corrente, come fa
        _ChordExampleForNotation: cosi' non dipende dagli id delle notazioni.
        Restituisce `fallback` (o None) se la traduzione non riesce."""
        try:
            cur = self.pref.notations[0] if self.pref.notations else None
            if cur is None:
                return fallback
            en = globals().get('enNotation')
            if en is None:
                for n in self.pref.notations:
                    if str(getattr(n, 'id', '')).lower() in ('en', 'english'):
                        en = n
                        break
            if en is None:
                return fallback
            res = translateChord(self._EN_12[semi % 12], en, cur)
            return res or fallback
        except Exception:
            return fallback

    def _getKlavierMiddleCLabel(self):
        """Nome del DO nella notazione scelta nelle opzioni (DO, Do, C, ...):
        e' la scritta che il renderer mette sul DO centrale."""
        name = self._NoteNameInCurrentNotation(0)
        if name:
            return name
        it_name = u"Do"
        try:
            cur = self.pref.notations[0] if self.pref.notations else None
            it = None
            for n in self.pref.notations:
                if hasattr(n, 'id') and ('it' in n.id.lower() or 'italian' in n.id.lower()):
                    it = n
                    break
            if cur is not None and it is not None:
                return translateChord(it_name, it, cur)
        except Exception:
            pass
        return it_name

    def _MakeColourSwatch(self, parent, colour, on_change, tooltip=u""):
        """Quadratino colorato cliccabile (stile del colore di evidenziazione
        di Trova/Sostituisci): al clic apre il selettore colori di sistema e,
        se confermato, chiama on_change(colour).

        Usa gli stessi colori personalizzati della tastiera
        (pref.customColoursKlavier). Il pannello espone SetSwatchEnabled(bool)
        per abilitarlo/disabilitarlo (da disabilitato appare grigio chiaro).
        """
        sw = wx.Panel(parent, size=(24, 24), style=wx.BORDER_SIMPLE)
        sw._colour = colour
        sw.SetBackgroundColour(colour)
        try:
            sw.SetCursor(wx.Cursor(wx.CURSOR_HAND))
        except Exception:
            pass
        if tooltip:
            sw.SetToolTip(tooltip)

        def _set_enabled(en):
            sw.Enable(bool(en))
            sw.SetBackgroundColour(sw._colour if en else wx.Colour(225, 225, 225))
            sw.Refresh()
        sw.SetSwatchEnabled = _set_enabled

        def _on_click(e):
            if not sw.IsEnabled():
                return
            data = wx.ColourData()
            data.SetColour(sw._colour)
            data.SetChooseFull(True)
            for i, hx in enumerate(getattr(self.pref, 'customColoursKlavier', [])[:16]):
                try:
                    h = hx.strip().lstrip('#')
                    data.SetCustomColour(
                        i, wx.Colour(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)))
                except Exception:
                    pass
            dlg = wx.ColourDialog(parent, data)
            if dlg.ShowModal() == wx.ID_OK:
                cd = dlg.GetColourData()
                chosen = cd.GetColour()
                try:
                    saved = []
                    for i in range(16):
                        c = cd.GetCustomColour(i)
                        saved.append(u'#%02X%02X%02X' % (c.Red(), c.Green(), c.Blue())
                                     if c.IsOk() else u'#FFFFFF')
                    self.pref.customColoursKlavier = saved
                    self._SaveCustomColours()
                except Exception:
                    pass
                sw._colour = chosen
                sw.SetBackgroundColour(chosen)
                sw.Refresh()
                on_change(chosen)
            dlg.Destroy()
        sw.Bind(wx.EVT_LEFT_DOWN, _on_click)
        return sw

    def _getKlavierMiddleCColour(self):
        """Colore del puntino sul DO centrale (wx.Colour dal valore hex salvato)."""
        hex_str = getattr(self.pref, 'klavierMiddleCHex', '#464646')
        try:
            h = hex_str.strip().lstrip('#')
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            return wx.Colour(r, g, b)
        except Exception:
            return wx.Colour(70, 70, 70)

    def _SetKlavierMiddleCColour(self, colour):
        """Memorizza il colore scelto per il puntino del DO centrale, lo applica
        al renderer e aggiorna l'anteprima."""
        self.pref.klavierMiddleCHex = u'#%02X%02X%02X' % (
            colour.Red(), colour.Green(), colour.Blue())
        self._SaveKlavierMiddleCColour()   # subito su config (Flush alla chiusura)
        try:
            KlavierRenderer.set_middle_c_color(colour)
        except Exception:
            pass
        try:
            self.previewCanvas.Refresh(self._get_display_text(ignore_selection=True))
        except Exception:
            pass

    def _getKlavierOctaveColour(self):
        """Colore del tasto d'ottava (duplicato a destra nelle tastiere a 8
        tasti, es. SI alto in SI...SI) oppure None se l'opzione è disattivata
        (in quel caso si usa lo stesso colore degli altri tasti)."""
        if not getattr(self.pref, 'klavierOctaveColourEnabled', False):
            return None
        hex_str = getattr(self.pref, 'klavierOctaveHex', '#3C78D2')
        try:
            h = hex_str.strip().lstrip('#')
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            return wx.Colour(r, g, b)
        except Exception:
            return None

    def _getKlavierHighlightColour(self):
        """Restituisce wx.Colour dal valore hex salvato nelle preferenze."""
        hex_str = getattr(self.pref, 'klavierHighlightHex', '#D23C3C')
        try:
            h = hex_str.strip().lstrip('#')
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            return wx.Colour(r, g, b)
        except Exception:
            return wx.Colour(210, 60, 60)

    def _getFingerNumColour(self):
        """Restituisce wx.Colour per i numeri delle dita sulla tastiera."""
        hex_str = getattr(self.pref, 'fingerNumColourHex', '#1A1A1A')
        try:
            h = hex_str.strip().lstrip('#')
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            return wx.Colour(r, g, b)
        except Exception:
            return wx.Colour(26, 26, 26)

    def _getTempoIconColour(self):
        """Restituisce wx.Colour per le icone tempo (nota/metronomo)."""
        hex_str = getattr(self.pref, 'tempoIconColourHex', '#000000')
        try:
            h = hex_str.strip().lstrip('#')
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            return wx.Colour(r, g, b)
        except Exception:
            return wx.Colour(0, 0, 0)

    def _tempoIconBitmap(self, name, size, colour):
        """Bitmap size x size di un'icona del tempo, tinta col colore dato.

        Prima scelta: img/vector/<name>.svg (vettoriale, nitido a ogni DPI);
        ripiego: img/<name>.png (immagine attuale). Se nessuno dei due e'
        utilizzabile restituisce una bitmap trasparente, cosi' il dialogo
        si apre comunque."""
        import re
        size = max(8, int(size))
        # 1) vettoriale: si sostituisce il riempimento con il colore scelto
        try:
            path = glb.AddPath('img/vector/%s.svg' % name)
            if os.path.isfile(path):
                with open(path, 'r', encoding='utf-8') as f:
                    svg = f.read()
                hex_col = '#%02x%02x%02x' % (colour.Red(), colour.Green(), colour.Blue())
                svg = re.sub(r'fill\s*=\s*"(?!none)[^"]*"',
                             'fill="%s"' % hex_col, svg, flags=re.IGNORECASE)
                try:
                    bb = wx.BitmapBundle.FromSVG(svg.encode('utf-8'), wx.Size(size, size))
                except Exception:
                    bb = wx.BitmapBundle.FromSVG(svg, wx.Size(size, size))
                if bb.IsOk():
                    bmp = bb.GetBitmap(wx.Size(size, size))
                    if bmp.IsOk():
                        return bmp
        except Exception:
            pass
        # 2) ripiego: PNG attuale (glifo nero con alpha, ritinto)
        try:
            _png = next((p for p in (glb.AddPath(c % name) for c in (
                'img/32/%s.png', 'img/32/%s_32x32.png',
                'img/%s.png', 'img/%s_32x32.png')) if os.path.isfile(p)), None)
            img = wx.Image(_png) if _png else None
            if img is not None and img.IsOk():
                img = img.Scale(size, size, wx.IMAGE_QUALITY_HIGH)
                img = self._tintImageToColour(img, colour)
                return wx.Bitmap(img)
        except Exception:
            pass
        # 3) ultima risorsa: bitmap trasparente
        img = wx.Image(size, size)
        img.InitAlpha()
        img.SetAlpha(bytes(size * size))
        return wx.Bitmap(img)

    def _tintImageToColour(self, img, colour):
        """Ritinge un glifo RGBA col colore dato preservando il canale alpha.

        I PNG delle icone tempo sono glifi neri su sfondo trasparente
        (RGB 0,0,0 con alpha 0). wx.Image.SetData() riscrive solo l'RGB ma
        puo' scartare l'alpha: senza alpha i pixel di sfondo (neri!) diventano
        opachi e l'icona appare come un quadrato pieno. Percio' salviamo l'alpha
        prima di SetData e lo ripristiniamo subito dopo. Le immagini senza alpha
        NON vengono tinte, per non trasformarle in blocchi pieni."""
        try:
            if not img.HasAlpha():
                return img
            alpha = bytes(img.GetAlphaBuffer())      # snapshot dell'alpha
            r, g, b = colour.Red(), colour.Green(), colour.Blue()
            n = img.GetWidth() * img.GetHeight()
            rgb = bytearray(n * 3)
            for i in range(0, n * 3, 3):
                rgb[i] = r
                rgb[i + 1] = g
                rgb[i + 2] = b
            img.SetData(bytes(rgb))
            img.SetAlpha(alpha)                      # ripristina l'alpha
        except Exception:
            pass
        return img

    def _applyFingerNumColor(self):
        """Applica il colore dei numeri dita al decorator."""
        self.pref.decorator.fingerNumColor = self._getFingerNumColour()

    def StripSelection(self):
        """
        Update selection, moving blank characters out of it
        """
        s, e = self.text.GetSelection()
        mod = False
        while e > s and self.text.GetTextRange((ep := self.text.PositionBefore(e)), e).strip() == '':
            e = ep
            mod = True
        while s < e and self.text.GetTextRange(s, (sa := self.text.PositionAfter(s))).strip() == '':
            s = sa
            mod = True
        if mod:
            self.text.SetSelection(s, e)

    def InsertWithCaret(self, st):
        n = self.text.GetSelections()
        if n > 1:
            # --- Multicursore: inserisci su ogni selezione in ordine inverso ---
            # Raccoglie (start, end) di tutte le selezioni ordinate dalla più lontana
            # alla più vicina, così ogni modifica non sposta le posizioni successive.
            sels = sorted(
                [(self.text.GetSelectionNStart(i), self.text.GetSelectionNEnd(i))
                 for i in range(n)],
                reverse=True
            )
            c = st.find('|')
            for s, e in sels:
                self.text.SetSelection(s, e)
                self.StripSelection()
                s2, e2 = self.text.GetSelection()
                # Le posizioni di Scintilla sono in BYTE UTF-8: un simbolo
                # musicale (U+1D100...) vale 1 carattere ma 4 byte.
                if c != -1:
                    cb = len(st[:c].encode('utf-8'))
                    sel_text = self.text.GetSelectedText()
                    self.text.ReplaceSelection(st[:c] + sel_text + st[c + 1:])
                    self.text.SetSelection(s2 + cb, e2 + cb)
                else:
                    self.text.ReplaceSelection(st)
                    _end = s2 + len(st.encode('utf-8'))
                    self.text.SetSelection(_end, _end)
        else:
            # --- Cursore singolo: comportamento originale ---
            # Se si inserisce una direttiva/blocco ('{...') con il cursore dentro
            # le graffe di un'altra direttiva, esce prima dalla sua '}' per non
            # annidare ({start_verse} dentro {linespacing: 13}, ecc.).
            if st.lstrip().startswith('{'):
                self._StepOutOfBraces()
            self.StripSelection()
            s, e = self.text.GetSelection()
            c = st.find('|')
            # Posizioni di Scintilla in BYTE UTF-8 (un simbolo SMP = 4 byte):
            # con len(st) il cursore finiva in mezzo al carattere e il carattere
            # digitato dopo (es. spazio) lo spezzava in byte grezzi (xF0 x9D...).
            if c != -1:
                cb = len(st[:c].encode('utf-8'))
                sel_text = self.text.GetSelectedText()
                self.text.ReplaceSelection(st[:c] + sel_text + st[c + 1:])
                self.text.SetSelection(s + cb, e + cb)
            else:
                self.text.ReplaceSelection(st)
                _end = s + len(st.encode('utf-8'))
                self.text.SetSelection(_end, _end)

    def OnTitle(self, evt):
        self._InsertOrSelectDirective(('title', 't'), "{title:|}")

    def OnSubtitle(self, evt):
        self._InsertOrSelectDirective(('subtitle', 'st'), "{subtitle:|}")

    # Accordo minore d'esempio per ogni notazione (chiave = id normalizzato).
    _CHORD_EXAMPLE_BY_NOTATION = {
        'en': 'Cm', 'it': 'Dom', 'ituc': 'DOm', 'de': 'Cm', 'tradde': 'Cm',
        'fr': 'Dom', 'pt': 'Dom', 'nashville': '1m', 'roman': 'Im',
    }

    def _ChordExampleForNotation(self):
        """Esempio di accordo (Do minore) nella notazione predefinita corrente
        (Opzioni > Generale > Notazione predefinita).

        L'esempio e' ottenuto traducendo "Cm" dalla notazione inglese a quella
        predefinita, cosi' non dipende dagli id delle notazioni (es. "Italiana
        maiuscola" -> DOm, "Italiana" -> Dom, Nashville -> 1m).
        """
        try:
            cur = self.pref.notations[0]
        except Exception:
            return 'Cm'
        en = globals().get('enNotation')
        if en is None:
            for n in self.pref.notations:
                if str(getattr(n, 'id', '')).lower() in ('en', 'english'):
                    en = n
                    break
        if en is not None:
            try:
                res = translateChord('Cm', en, cur)
                if res:
                    return res
            except Exception:
                pass
        key = str(getattr(cur, 'id', '')).lower().replace('-', '').replace('_', '').replace(' ', '')
        return self._CHORD_EXAMPLE_BY_NOTATION.get(key, 'Cm')

    def OnChord(self, evt):
        # Se il dialogo è già aperto (modalità pinnata), riportalo in primo piano
        if getattr(self, '_chord_dlg', None) is not None:
            try:
                self._chord_dlg.Raise()
                self._chord_dlg.SetFocus()
                return
            except Exception:
                self._chord_dlg = None

        # Dialogo non modale: il cursore dell'editor rimane raggiungibile con le frecce
        dlg = wx.Dialog(
            self.frame,
            title=_(u"Insert chord"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.STAY_ON_TOP,
        )
        self._chord_dlg = dlg

        vbox = wx.BoxSizer(wx.VERTICAL)

        # Campo testo
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.Add(wx.StaticText(dlg, label=_(u"Chord:")),
                0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        txt = wx.TextCtrl(dlg, size=(140, -1), style=wx.TE_PROCESS_ENTER)
        row.Add(txt, 1, wx.EXPAND)
        vbox.Add(row, 0, wx.EXPAND | wx.ALL, 10)
        # Cursore dentro un accordo [..] esistente: parte dall'accordo attuale
        # e alla conferma lo sostituisce invece di inserirne un secondo.
        _ex = self._FindChordAtCaret()
        if _ex is not None and _ex[2].strip():
            txt.SetValue(_ex[2].strip())

        # Casella: inserisce l'accordo in maiuscolo. Non attiva di default.
        # Lo stato è salvato nelle preferenze (self.pref.chordUppercase), quindi
        # viene ricordato sia tra le riaperture del dialogo sia tra i riavvii
        # dell'app (Preferences.Save() è chiamato in OnClose).
        cb_upper = wx.CheckBox(dlg, -1, _(u"Uppercase chord"))
        cb_upper.SetValue(getattr(self.pref, 'chordUppercase', False))
        cb_upper.Bind(
            wx.EVT_CHECKBOX,
            lambda e: setattr(self.pref, 'chordUppercase', cb_upper.GetValue()))
        vbox.Add(cb_upper, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Direzione dell'accordo: nessuna / su / giu' (suffisso ^ o v nel .crd)
        arrow_box = wx.StaticBoxSizer(wx.StaticBox(dlg, label=_(u"Direction")), wx.HORIZONTAL)
        _sb = arrow_box.GetStaticBox()
        rb_none = wx.RadioButton(_sb, label=_(u"None"), style=wx.RB_GROUP)
        rb_up   = wx.RadioButton(_sb, label=u"\u2191 " + _(u"Up"))
        rb_down = wx.RadioButton(_sb, label=u"\u2193 " + _(u"Down"))
        rb_none.SetValue(True)
        rb_none.SetToolTip(_(u"Insert the chord without a direction arrow."))
        # L'accordo d'esempio nei tooltip segue la notazione predefinita
        # scelta in Opzioni > Generale (es. Cm / DOm / 1m).
        _ex_chord = self._ChordExampleForNotation()
        rb_up.SetToolTip(_(u"Insert the chord with an up arrow: the chord is played upwards (written as [%(chord)s^]).") % {'chord': _ex_chord})
        rb_down.SetToolTip(_(u"Insert the chord with a down arrow: the chord is played downwards (written as [%(chord)sv]).") % {'chord': _ex_chord})
        _sb.SetToolTip(_(u"Direction arrow shown next to the chord in the preview."))
        for rb in (rb_none, rb_up, rb_down):
            arrow_box.Add(rb, 0, wx.ALL, 4)
        vbox.Add(arrow_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Bottoni: [pin] [OK] [Annulla]
        btn_pin    = wx.Button(dlg, wx.ID_ANY, u"", size=(32, -1))
        set_pin_state(btn_pin, self._chord_dialog_pinned)
        btn_pin.SetToolTip(_(u"Keep this dialog open after inserting"))
        btn_ok     = wx.Button(dlg, wx.ID_OK,     _(u"OK"))
        btn_cancel = wx.Button(dlg, wx.ID_CANCEL, _(u"Cancel"))
        btn_ok.SetDefault()

        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        btn_sizer.Add(btn_pin,    0, wx.RIGHT, 4)
        btn_sizer.AddStretchSpacer()
        btn_sizer.Add(btn_ok,     0, wx.RIGHT, 4)
        btn_sizer.Add(btn_cancel, 0)
        vbox.Add(btn_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        dlg.SetSizer(vbox)
        vbox.Fit(dlg)

        def _insert():
            chord = txt.GetValue().strip()
            if chord:
                name, typed = split_arrow(chord)
                if cb_upper.GetValue():
                    name = _chord_upper(name)
                arrow = 'up' if rb_up.GetValue() else 'down' if rb_down.GetValue() else typed
                _ex2 = self._FindChordAtCaret()
                if _ex2 is not None:
                    # Dentro [..]: cambia solo l'accordo, le parentesi restano
                    self._ReplaceRange(_ex2[0], _ex2[1], u"%s%s" % (name, SUFFIX[arrow]))
                else:
                    self.InsertWithCaret("[%s%s]" % (name, SUFFIX[arrow]))
            elif self._FindChordAtCaret() is None:
                self.InsertWithCaret("[|]")
            rb_none.SetValue(True)
            # Dopo inserimento: focus torna all'editor per usare le frecce
            self.text.SetFocus()

        def on_pin(e):
            self._chord_dialog_pinned = not self._chord_dialog_pinned
            set_pin_state(btn_pin, self._chord_dialog_pinned)

        def on_ok(e):
            _insert()
            if self._chord_dialog_pinned:
                txt.SetValue("")
                # Focus all'editor: le frecce spostano il cursore nel testo
                self.text.SetFocus()
            else:
                dlg.Destroy()

        def on_cancel(e):
            dlg.Destroy()

        def on_close(e):
            self._chord_dlg = None
            e.Skip()

        # Enter nel campo testo = OK
        txt.Bind(wx.EVT_TEXT_ENTER, on_ok)
        btn_pin.Bind(wx.EVT_BUTTON, on_pin)
        btn_ok.Bind(wx.EVT_BUTTON, on_ok)
        btn_cancel.Bind(wx.EVT_BUTTON, on_cancel)
        dlg.Bind(wx.EVT_CLOSE, on_close)

        # Dialogo non modale: Show() invece di ShowModal()
        dlg.Show()

    def OnVerse(self, evt):
        label = wx.GetTextFromUser(
            _("Insert a label for verse, or press Cancel if you want to omit label."),
            _("Verse label"),
            "",
            self.frame,
        )
        self.InsertWithCaret("{Verse:%s}|" % label)

    def OnChorus(self, evt):
        # Kept for the toolbar: same dialog as the Insert menu item.
        self.OnInsertChorusBlock(evt)

    def OnComment(self, evt):
        """Chiede il tipo di commento e il testo, poi inserisce la direttiva scelta."""
        d = wx.Dialog(self.frame, title=_(u"Comment"))
        vbox = wx.BoxSizer(wx.VERTICAL)

        vbox.Add(wx.StaticText(d, -1, _(u"Comment type:")), 0, wx.ALL, 8)
        rb_comment = wx.RadioButton(d, -1, u"{comment:}", style=wx.RB_GROUP)
        rb_box     = wx.RadioButton(d, -1, u"{comment_box:}")
        rb_hash    = wx.RadioButton(d, -1, u"# commento")
        rb_comment.SetValue(True)
        rb_comment.SetToolTip(_(u"Comment shown in the preview, automatically enclosed in parentheses."))
        rb_box.SetToolTip(_(u"Comment shown in the preview inside a box."))
        rb_hash.SetToolTip(_(u"Line starting with #: ignored, not shown in the preview or in print."))
        for rb in (rb_comment, rb_box, rb_hash):
            vbox.Add(rb, 0, wx.LEFT | wx.BOTTOM, 8)

        vbox.Add(wx.StaticText(d, -1, _(u"Comment text:")), 0, wx.LEFT, 8)
        txt = wx.TextCtrl(d, -1, u"")
        vbox.Add(txt, 0, wx.EXPAND | wx.ALL, 8)

        # Cursore dentro un commento esistente ({comment:}, {comment_box:} o
        # riga '# ...'): la finestra parte con tipo e testo attuali.
        def _find_existing():
            sp = self._FindDirectiveSpan(('comment_box', 'cb', 'comment', 'c'))
            if sp is not None:
                return ('box' if sp['name'] in ('comment_box', 'cb') else 'comment'), sp
            sp = self._FindHashCommentAtCaret()
            return ('hash', sp) if sp is not None else None
        existing = _find_existing()
        if existing is not None:
            rb_comment.SetValue(existing[0] == 'comment')
            rb_box.SetValue(existing[0] == 'box')
            rb_hash.SetValue(existing[0] == 'hash')
            txt.SetValue(existing[1]['value'].strip())

        btn_sizer = d.CreateButtonSizer(wx.OK | wx.CANCEL)
        vbox.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        d.SetSizer(vbox)
        vbox.Fit(d)

        if d.ShowModal() == wx.ID_OK:
            val = txt.GetValue()
            new_kind = 'box' if rb_box.GetValue() else ('hash' if rb_hash.GetValue() else 'comment')
            if existing is not None:
                kind, sp = existing
                if new_kind == kind:
                    # Stesso tipo: cambia solo il testo, senza riscrivere la direttiva
                    if val.strip():
                        old = sp['value']
                        lead = trail = u""
                        if kind != 'hash':
                            lead = old[:len(old) - len(old.lstrip())]
                            trail = old[len(old.rstrip()):] if old.strip() else u""
                        self._ReplaceRange(sp['vs'], sp['ve'], lead + val.strip() + trail)
                else:
                    # Tipo cambiato: si riscrive l'intero commento nel nuovo tipo
                    if new_kind == 'hash':
                        self._ReplaceRange(sp['ds'], sp['de'], u"# %s" % val.strip())
                    else:
                        dn = u"comment_box" if new_kind == 'box' else u"comment"
                        new = u"{%s:%s}" % (dn, val.strip())
                        self._ReplaceRange(sp['ds'], sp['de'], new,
                                           None if val.strip() else len(new.encode('utf-8')) - 1)
            elif rb_box.GetValue():
                self._StepOutOfBraces()
                directive = u"comment_box"
                self.InsertWithCaret(u"{%s:%s|}" % (directive, val) if not val else u"{%s:%s}" % (directive, val))
            elif rb_hash.GetValue():
                self._StepOutOfBraces()
                self.InsertWithCaret(u"# %s" % val)
            else:
                self._StepOutOfBraces()
                directive = u"comment"
                self.InsertWithCaret(u"{%s:%s|}" % (directive, val) if not val else u"{%s:%s}" % (directive, val))
        d.Destroy()

    def OnInsertPageBreak(self, evt):
        """Inserisce un'interruzione di pagina esplicita per la stampa."""
        self._InsertDirectiveLineOnce(
            ('new_page', 'np'), "{new_page}\n",
            _("A page break is already here."))

    def OnInsertColumnBreak(self, evt):
        """Inserisce un'interruzione di colonna esplicita per il layout a due colonne."""
        self._InsertDirectiveLineOnce(
            ('column_break', 'colb'), "{column_break}\n",
            _("A column break is already here."))

    def OnLabelVerses(self, evt):
        self.pref.labelVerses = not self.pref.labelVerses
        self.CheckLabelVerses()

    def _GetWatermarkConfig(self):
        """Restituisce la configurazione filigrana corrente come dict."""
        return {
            'enabled':   getattr(self.pref, 'watermarkEnabled', False),
            'text':      getattr(self.pref, 'watermarkText', 'DRAFT'),
            'opacity':   getattr(self.pref, 'watermarkOpacity', 12),
            'angle':     getattr(self.pref, 'watermarkAngle', 45),
            'sizePct':   getattr(self.pref, 'watermarkSizePct', 100),
            'tile':      getattr(self.pref, 'watermarkTile', False),
            'colourHex': getattr(self.pref, 'watermarkColourHex', '#000000'),
            'showInPreview': getattr(self.pref, 'watermarkShowInPreview', True),
        }

    # ------------------------------------------------------------------
    # Filigrana per-documento: la config viaggia dentro il .crd come
    # direttiva {watermark: ...}. Il Renderer la ignora (metadato), quindi
    # non compare nell'anteprima/stampa come testo, ma configura la filigrana.
    # ------------------------------------------------------------------

    _WATERMARK_DEFAULTS = {
        'enabled': False, 'text': 'DRAFT', 'opacity': 12, 'angle': 45,
        'sizePct': 100, 'tile': False, 'colourHex': '#000000',
        'showInPreview': True,
    }

    def _watermark_defaults(self):
        """Config filigrana 'vuota' (disabilitata) ma con i campi di STILE
        inizializzati dalle preferenze globali salvate (pref.watermarkStyle).

        Cosi' un brano nuovo o senza direttiva {watermark:} parte senza
        filigrana, ma quando l'utente apre il dialogo ritrova opacita',
        angolo, dimensione, colore e mosaico impostati l'ultima volta.
        """
        cfg = dict(self._WATERMARK_DEFAULTS)
        style = getattr(self.pref, 'watermarkStyle', None)
        if isinstance(style, dict):
            for k in ('opacity', 'angle', 'sizePct', 'colourHex', 'tile'):
                if k in style:
                    cfg[k] = style[k]
        return cfg

    def _save_watermark_style_prefs(self, cfg):
        """Persiste le sole preferenze di STILE della filigrana come default
        globali (Preferences.py -> /Watermark). enabled/text/showInPreview
        NON vengono toccati: restano per-documento nel .crd."""
        self.pref.watermarkStyle = {
            'opacity':   int(cfg.get('opacity', 12)),
            'angle':     int(cfg.get('angle', 45)),
            'sizePct':   int(cfg.get('sizePct', 100)),
            'colourHex': str(cfg.get('colourHex', '#000000')),
            'tile':      bool(cfg.get('tile', False)),
        }
        self.pref.Save()

    def _watermark_cfg_to_directive(self, cfg):
        """Serializza la config filigrana in una direttiva ChordPro su una riga.

        Il campo `text` e' messo per ULTIMO cosi' il suo valore puo' contenere
        anche '=' o ';' senza rompere il parsing. Le graffe nel testo vengono
        neutralizzate per non chiudere la direttiva.
        """
        txt = str(cfg.get('text', '') or '')
        txt = txt.replace('{', '(').replace('}', ')').replace('\r', ' ').replace('\n', ' ')
        return ('{watermark: enabled=%d; opacity=%d; angle=%d; sizePct=%d; '
                'tile=%d; showInPreview=%d; colourHex=%s; text=%s}') % (
            1 if cfg.get('enabled') else 0,
            int(cfg.get('opacity', 12)),
            int(cfg.get('angle', 45)),
            int(cfg.get('sizePct', 100)),
            1 if cfg.get('tile') else 0,
            1 if cfg.get('showInPreview', True) else 0,
            str(cfg.get('colourHex', '#000000')),
            txt,
        )

    def _parse_watermark_directive(self, text):
        """Estrae la direttiva {watermark: ...} dal testo. None se assente."""
        import re
        if not text:
            return None
        m = re.search(r'\{\s*watermark\s*:([^}\n]*)\}', text, re.IGNORECASE)
        if not m:
            return None
        body = m.group(1)
        # Il campo `text` e' l'ultimo: valore libero fino a fine direttiva.
        tm = re.search(r'\btext\s*=\s*(.*)$', body, re.IGNORECASE)
        if tm:
            text_val = tm.group(1).strip()
            head = body[:tm.start()]          # gli altri campi stanno qui
        else:
            text_val = 'DRAFT'
            head = body

        def _get(key, default):
            mm = re.search(r'\b' + key + r'\s*=\s*([^;]+)', head, re.IGNORECASE)
            return mm.group(1).strip() if mm else default

        def _int(key, d):
            try:
                return int(float(_get(key, d)))
            except (TypeError, ValueError):
                return d

        def _bool(key, d):
            v = _get(key, None)
            if v is None:
                return d
            return v.strip().lower() in ('1', 'true', 'yes', 'on')

        return {
            'enabled':       _bool('enabled', False),
            'text':          text_val if text_val != '' else 'DRAFT',
            'opacity':       max(2,   min(100, _int('opacity', 12))),
            'angle':         max(-90, min(90,  _int('angle', 45))),
            'sizePct':       max(20,  min(300, _int('sizePct', 100))),
            'tile':          _bool('tile', False),
            'colourHex':     _get('colourHex', '#000000') or '#000000',
            'showInPreview': _bool('showInPreview', True),
        }

    def _apply_watermark_cfg(self, cfg):
        """Applica una config filigrana in memoria e all'anteprima."""
        self.pref.watermarkEnabled       = cfg['enabled']
        self.pref.watermarkText          = cfg['text']
        self.pref.watermarkOpacity       = cfg['opacity']
        self.pref.watermarkAngle         = cfg['angle']
        self.pref.watermarkSizePct       = cfg['sizePct']
        self.pref.watermarkTile          = cfg['tile']
        self.pref.watermarkColourHex     = cfg['colourHex']
        self.pref.watermarkShowInPreview = cfg['showInPreview']
        self.previewCanvas.SetWatermark(self._GetWatermarkConfig())
        # Ridisegna SEMPRE l'anteprima: senza questo, quando la filigrana viene
        # caricata all'apertura del file (Open -> _load_watermark_from_document)
        # il canvas riceve la nuova config ma non viene ripristinato, quindi la
        # filigrana non compare finche' non si tocca altro. Il refresh eventuale
        # scatenato dal caricamento del testo avviene PRIMA che la config sia
        # impostata, percio' serve forzarlo qui.
        try:
            self.previewCanvas.Refresh(self._get_display_text())
        except Exception:
            pass

    def _load_watermark_from_document(self):
        """Legge la filigrana dalla direttiva del documento (o la disabilita)."""
        cfg = self._parse_watermark_directive(self.text.GetText())
        if cfg is None:
            cfg = self._watermark_defaults()       # nessuna direttiva -> niente filigrana
        self._apply_watermark_cfg(cfg)

    def _sync_watermark_from_document(self):
        """Allinea filigrana e canvas alla direttiva presente nel testo.

        Usato a ogni modifica del testo (TextUpdated) per intercettare una
        direttiva {watermark:} scritta o modificata a mano nell'editor. NON
        ridisegna l'anteprima: il refresh lo esegue il chiamante. Aggiorna
        self.pref.* cosi' anche il dialogo Filigrana rispecchia lo stato reale.
        Ritorna True se qualcosa e' cambiato.
        """
        cfg = self._parse_watermark_directive(self.text.GetText())
        if cfg is None:
            cfg = self._watermark_defaults()
        if cfg == self._GetWatermarkConfig():
            return False   # gia' allineato: nessun lavoro da fare
        self.pref.watermarkEnabled       = cfg['enabled']
        self.pref.watermarkText          = cfg['text']
        self.pref.watermarkOpacity       = cfg['opacity']
        self.pref.watermarkAngle         = cfg['angle']
        self.pref.watermarkSizePct       = cfg['sizePct']
        self.pref.watermarkTile          = cfg['tile']
        self.pref.watermarkColourHex     = cfg['colourHex']
        self.pref.watermarkShowInPreview = cfg['showInPreview']
        self.previewCanvas.SetWatermark(self._GetWatermarkConfig())
        return True

    def _write_watermark_to_document(self, cfg):
        """Inserisce/aggiorna/rimuove la direttiva {watermark:} nel testo del .crd.

        - filigrana abilitata con testo non vuoto -> direttiva in testa (o
          aggiornata sul posto se gia' presente);
        - altrimenti -> l'eventuale direttiva esistente viene rimossa, cosi'
          il file resta pulito.
        """
        import re
        stc = self.text
        old = stc.GetText()
        rx = re.compile(r'^[ \t]*\{\s*watermark\s*:[^}\n]*\}[ \t]*\r?\n?',
                        re.IGNORECASE | re.MULTILINE)

        if cfg.get('enabled') and (cfg.get('text') or '').strip():
            directive = self._watermark_cfg_to_directive(cfg) + '\n'
            if rx.search(old):
                new = rx.sub(directive, old, count=1)
            else:
                new = directive + old
        else:
            new = rx.sub('', old, count=1)

        if new != old:
            pos = stc.GetCurrentPos()
            delta = len(new) - len(old)
            stc.BeginUndoAction()
            stc.SetText(new)
            stc.EndUndoAction()
            # Riallinea grossolanamente il cursore (la direttiva sta in testa).
            new_pos = pos + delta if pos > 0 else pos
            stc.GotoPos(max(0, min(stc.GetLength(), new_pos)))

    def OnWatermark(self, evt):
        """Aggiungi/rimuovi/configura la filigrana (anteprima, stampa, export).

        La configurazione viene salvata DENTRO il documento .crd come direttiva
        {watermark: ...}, cosi' ogni brano ha la propria filigrana e la ritrova
        alla riapertura del file.
        """
        from . import Watermark
        old = self._GetWatermarkConfig()
        dlg = Watermark.WatermarkDialog(self.frame, old)
        if dlg.ShowModal() == wx.ID_OK:
            cfg = dlg.GetConfig()
            self._apply_watermark_cfg(cfg)            # memoria + anteprima
            self._write_watermark_to_document(cfg)    # persiste nel .crd
            self._save_watermark_style_prefs(cfg)     # stile -> preferenze globali
            self.previewCanvas.Refresh(self._get_display_text())
            # Se qualcosa e' cambiato, segna il documento come modificato
            # cosi' il comando File -> Salva si attiva.
            if cfg != old:
                self.SetModified()
        dlg.Destroy()

    def _OnPreviewClick(self, line_number, line_text=None):
        """Callback dal doppio-click sull'anteprima.

        Porta il cursore alla riga sorgente trovata tramite hit-test,
        seleziona l'intera riga per renderla visibile e sposta il focus
        sull'editor.

        line_number e' 0-based, corrisponde alla riga ChordPro piu' vicina
        al punto cliccato (risolto con hit-test preciso sui SongBox).
        """
        try:
            # Se il canvas indica anche il testo della riga (es. {image: ...}),
            # verifica che l'editor abbia davvero quel testo in quella riga:
            # il testo dell'anteprima puo' avere righe in meno (es. '# {np}'
            # rimosse). Altrimenti cerca la riga identica piu' vicina.
            import re as _re0
            _hp = _re0.compile(r'^\s*#\s*\{[^}]*\}\s*$')
            _cnt = -1
            for _i in range(self.text.GetLineCount()):
                if not _hp.match(self.text.GetLine(_i).rstrip('\r\n')):
                    _cnt += 1
                    if _cnt == line_number:
                        line_number = _i
                        break
            if line_text:
                _n = self.text.GetLineCount()

                def _same(i):
                    return 0 <= i < _n and self.text.GetLine(i).strip() == line_text
                if not _same(line_number):
                    for _d in range(1, _n):
                        if _same(line_number + _d):
                            line_number += _d
                            break
                        if _same(line_number - _d):
                            line_number -= _d
                            break
            # Una riga fatta solo di direttive {taste:}/{fingering:} si
            # seleziona soltanto cliccando sul disegno della tastiera
            # (_OnPreviewKeyboardClick), mai da un punto qualunque dell'anteprima.
            import re as _re
            _ln = self.text.GetLine(line_number)
            if _re.fullmatch(r'\s*(?:\{\s*(?:taste|fingering)\s*:[^}]*\}\s*)+(?:#.*)?', _ln):
                return
            pos_start = self.text.PositionFromLine(line_number)
            pos_end   = self.text.GetLineEndPosition(line_number)
            # Seleziona la riga trovata cosi' e' immediatamente visibile
            self.text.SetSelection(pos_start, pos_end)
            self.text.EnsureCaretVisible()
            self.text.SetFocus()
        except Exception:
            pass

    def _OnPreviewKeyboardClick(self, index, names):
        """Doppio-click su una tastiera (klavier) dell'anteprima: seleziona
        nell'editor la direttiva {taste:...} / {fingering:...} corrispondente.

        `index` e' l'ordine di disegno della tastiera cliccata; `names` i nomi
        accordo di tutte le tastiere disegnate, in ordine. Una direttiva con
        accordo non riconosciuto non disegna nessuna tastiera, quindi l'ordine
        da solo non basta: si abbinano tastiere e direttive in sequenza
        confrontando il nome accordo (come lo vede KlavierRenderer). Righe di
        commento '#' e direttive vuote sono escluse. Ritorna True se ha
        selezionato qualcosa.
        """
        import re
        try:
            text = self.text.GetText()
            rx = re.compile(r'\{\s*(?:taste|fingering)\s*:\s*([^}\s][^}\n]*)\}',
                            re.IGNORECASE)
            found = []          # (nome_accordo, inizio_byte, fine_byte)
            off = 0             # offset in caratteri dell'inizio riga
            for line in text.splitlines(True):
                if not line.lstrip().startswith('#'):
                    for m in rx.finditer(line):
                        name, _f, _h = KlavierRenderer.parse_fingering(m.group(1))
                        if name is None:
                            continue
                        if name == KlavierRenderer.NOTES_ONLY_TOKEN:
                            name = u""
                        else:
                            name, _arrow = KlavierRenderer._split_chord_arrow(name)
                        a = off + m.start()
                        b = off + m.end()
                        found.append((name,
                                      len(text[:a].encode('utf-8')),
                                      len(text[:b].encode('utf-8'))))
                off += len(line)
            if not found:
                return False
            # Abbinamento in sequenza: ogni tastiera disegnata prende la prima
            # direttiva successiva con lo stesso nome (le non riconosciute,
            # che non disegnano nulla, vengono saltate).
            pos = 0
            target = None
            for k, nm in enumerate(names):
                while pos < len(found) and found[pos][0] != nm:
                    pos += 1
                if pos >= len(found):
                    break
                if k == index:
                    target = found[pos]
                    break
                pos += 1
            if target is None:        # fallback: stesso ordine
                target = found[min(index, len(found) - 1)]
            self.text.SetSelection(target[1], target[2])
            self.text.EnsureCaretVisible()
            self.text.SetFocus()
            return True
        except Exception:
            return False

    # NB: voce di menu e pulsante della view toolbar condividono lo stesso id:
    # si inverte lo stato memorizzato (non ci si fida di evt.IsChecked) e poi
    # si riallineano entrambi con _SyncViewToggles().
    def OnTogglePageBreakLines(self, evt):
        self._showPageBreakLines = not getattr(self, '_showPageBreakLines', True)
        self._SyncViewToggles()
        self.previewCanvas.SetShowPageBreakLines(self._showPageBreakLines)
        self.previewCanvas.Refresh(self._get_display_text())

    def OnToggleColumnBreakLines(self, evt):
        self._showColumnBreakLines = not getattr(self, '_showColumnBreakLines', True)
        self._SyncViewToggles()
        self.previewCanvas.SetShowColumnBreakLines(self._showColumnBreakLines)
        self.previewCanvas.Refresh(self._get_display_text())

    def OnToggleDurationBeats(self, evt):
        self._showDurationBeats = not getattr(self, '_showDurationBeats', True)
        self._SyncViewToggles()
        self.previewCanvas.SetShowDurationBeats(self._showDurationBeats)
        self.previewCanvas.SetDurationBeatsPrefs(
            getattr(self.pref, 'durationBeatsColourHex', '#6464C8'),
            getattr(self.pref, 'durationBeatsSizePct', 60),
            getattr(self.pref, 'durationBeatsBold', False),
            getattr(self.pref, 'durationBeatsAlign', 'right'),
            getattr(self.pref, 'durationBeatsMode', 'number'),
        )
        self.previewCanvas.Refresh(self._get_display_text())

    def OnToggleVoicing(self, evt):
        """Mostra/nasconde le note {voicing} sopra gli accordi nella Pagina
        Songpress++ (solo anteprima, come i commenti)."""
        self._showVoicing = not getattr(self, '_showVoicing', True)
        self._WriteArrowVisible('show_voicing', self._showVoicing)
        self._SyncViewToggles()
        self.previewCanvas.Refresh(self._get_display_text())

    def OnToggleKeyboards(self, evt):
        """Mostra/nasconde le tastiere {taste}/{fingering} nella Pagina
        Songpress++ (solo anteprima, come note accordo e commenti)."""
        self._showKeyboards = not getattr(self, '_showKeyboards', True)
        self._WriteArrowVisible('show_keyboards', self._showKeyboards)
        self._SyncViewToggles()
        self.previewCanvas.Refresh(self._get_display_text())

    def OnToggleComments(self, evt):
        """Mostra/nasconde i commenti nella Pagina Songpress++ (solo anteprima)."""
        self._showComments = not getattr(self, '_showComments', True)
        self._WriteArrowVisible('show_comments', self._showComments)
        self._SyncViewToggles()
        self.previewCanvas.Refresh(self._get_display_text())

    _ARROW_CFG_PATH = '/Rendering'

    def _ReadArrowVisible(self, key):
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath(self._ARROW_CFG_PATH)
                return cfg.ReadBool(key, True)
            finally:
                cfg.SetPath(old)
        except Exception:
            return True

    def _WriteArrowVisible(self, key, value):
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath(self._ARROW_CFG_PATH)
                cfg.WriteBool(key, bool(value))
                cfg.Flush()
            finally:
                cfg.SetPath(old)
        except Exception:
            pass

    def _SyncArrowMenuChecks(self):
        """Allinea le spunte del menu Visualizza alle frecce salvate in config."""
        self._SyncViewToggles()

    def OnToggleArrows(self, evt):
        self._WriteArrowVisible('show_arrows',
                                not self._ReadArrowVisible('show_arrows'))
        self._SyncViewToggles()
        self.previewCanvas.Refresh(self._get_display_text())

    def _UpdateBreakLinesMenuState(self):
        """Abilita o disabilita le voci di menu delle linee di interruzione
        in base alla visibilità del pannello anteprima."""
        preview_visible = self._mgr.GetPane('preview').IsShown()
        self.menuBar.Enable(self._showPageBreakLinesMenuId, preview_visible)
        self.menuBar.Enable(self._showColumnBreakLinesMenuId, preview_visible)
        self.menuBar.Enable(self._showDurationBeatsMenuId, preview_visible)
        self.menuBar.Enable(self._showVoicingMenuId, preview_visible)
        self.menuBar.Enable(self._showArrowsMenuId, preview_visible)
        self.menuBar.Enable(self._showCommentsMenuId, preview_visible)
        self.menuBar.Enable(self._showKeyboardsMenuId, preview_visible)
        self._EnableViewPreviewTools(preview_visible)

    def _ApplyPreviewMinSize(self):
        """Reimposta BestSize e MinSize sul pane 'preview' e sul main_panel.
        Deve essere chiamata dopo LoadPerspective, dopo ogni toggle di visibilità,
        e dopo che l'utente cambia la preferenza nelle opzioni.
        LoadPerspective sovrascrive queste proprietà con i valori salvati,
        che possono essere arbitrariamente piccoli.
        """
        enabled = getattr(self.pref, 'previewMinSize', True)
        # Larghezza necessaria alle icone della barra anteprima: con icone
        # grandi (19/21/32 px) supera 370 px e le icone verrebbero tagliate,
        # quindi il pannello si allarga di conseguenza (anche se l'opzione
        # "dimensione minima" e' disattivata, per non tagliare mai le icone).
        try:
            tb_w = int(self.previewCanvas.GetToolbarIconsWidth())
        except Exception:
            tb_w = 0
        if tb_w <= 0:
            # Misura non disponibile: stima dalla dimensione icone
            # (7 pulsanti da icona+6 px, slider, percentuale, separatori).
            try:
                _px = int(getattr(type(self.previewCanvas), '_ICON_PX', 16))
            except Exception:
                _px = 16
            tb_w = 7 * (_px + 6) + 175
        tb_w += 4   # piccolo margine
        if enabled:
            min_sz = wx.Size(max(370, tb_w), 530)
        elif tb_w > 0:
            min_sz = wx.Size(tb_w, -1)
        else:
            min_sz = wx.Size(-1, -1)
        # Aggiorna il pane AUI
        pane = self._mgr.GetPane('preview')
        pane.BestSize(max(370, tb_w), 530).MinSize(min_sz)
        # Aggiorna anche il wx.Window sottostante (doppio vincolo)
        self.previewCanvas.main_panel.SetMinSize(min_sz)
        # Blocco larghezza: se l'utente (o AUI) restringe il pannello sotto il
        # minimo, lo riportiamo subito alla larghezza minima (bind una sola volta).
        if not getattr(self, '_previewSizeGuardBound', False):
            self._previewSizeGuardBound = True
            self.previewCanvas.main_panel.Bind(wx.EVT_SIZE, self._OnPreviewPanelSize)

    @staticmethod
    def _PaneTitle(title, role):
        """'Editor - SORGENTE' / 'Pagina Songpress++ - RISULTATO'.

        role: 'SOURCE' o 'RESULT' (msgid traducibili). Finche' non sono nel
        file .po, in italiano si usa la traduzione qui sotto.
        """
        text = {'SOURCE': _('SOURCE'), 'RESULT': _('RESULT')}[role]
        if text == role:
            try:
                if wx.GetLocale().GetCanonicalName().lower().startswith('it'):
                    text = {'SOURCE': 'SORGENTE', 'RESULT': 'RISULTATO'}[role]
            except Exception:
                pass
        return '%s - %s' % (title, text)

    def _OnPreviewPageInfo(self, info):
        """Titolo del pannello anteprima:
        'Pagina Songpress++ (Pagina X di Y) - RISULTATO'.

        Chiamata da PreviewCanvas quando cambia l'indicatore (scroll, zoom,
        testo). Ridisegna solo la barra del titolo, senza _mgr.Update(), che
        rifarebbe tutto il layout AUI a ogni scroll.
        """
        if getattr(self, '_closing', False) or getattr(self, '_mgr', None) is None:
            return
        caption = _('Songpress++ Page')
        if info:
            caption = '%s (%s)' % (caption, info)
        caption = self._PaneTitle(caption, 'RESULT')
        pane = self._mgr.GetPane('preview')
        if not pane.IsOk() or pane.caption == caption:
            return
        pane.caption = caption
        managers = [self._mgr]
        # Pannello sganciato: il titolo e' quello della finestra flottante
        floating = getattr(pane, 'frame', None)
        if floating:
            floating.SetTitle(caption)
            inner = getattr(floating, '_mgr', None)
            if inner is not None:
                inner_pane = inner.GetPane('preview')
                if inner_pane.IsOk():
                    inner_pane.caption = caption
                managers.append(inner)
        for mgr in managers:
            win = mgr.GetManagedWindow()
            for part in getattr(mgr, '_uiparts', []):
                p = getattr(part, 'pane', None)
                if win and p is not None and p.name == 'preview' \
                        and part.type == aui.AuiDockUIPart.typeCaption:
                    win.RefreshRect(part.rect, False)

    def _OnPreviewPanelSize(self, evt):
        evt.Skip()
        if getattr(self, '_closing', False):
            return
        try:
            need = self._mgr.GetPane('preview').min_size.x
        except Exception:
            return
        if need > 0 and evt.GetSize().GetWidth() < need:
            wx.CallAfter(self._EnsurePreviewWidth)

    def _EnsurePreviewWidth(self):
        """Se il pannello anteprima e' piu' stretto della sua larghezza minima
        (icone della barra tagliate), allarga la dock che lo contiene.

        AUI di norma lo fa da solo in DoUpdate, ma con una dock gia' esistente
        (dimensione ripristinata dalla perspective o dal drag dell'utente)
        puo' lasciarla piu' stretta: la forziamo qui.
        """
        if getattr(self, '_closing', False) or getattr(self, '_mgr', None) is None:
            return
        try:
            pane = self._mgr.GetPane('preview')
            if not pane.IsOk() or not pane.IsShown() or not pane.IsDocked():
                return
            need = pane.min_size.x
            if need <= 0:
                return
            cur = self.previewCanvas.main_panel.GetSize().GetWidth()
            if cur <= 0:
                return
            if cur >= need:
                self._previewEnsureLast = None
                return
            # Anti-loop: se l'ultimo tentativo e' identico (finestra troppo
            # stretta per ospitare il minimo) non ripetiamo.
            key = (cur, need, self.frame.GetClientSize().GetWidth())
            if getattr(self, '_previewEnsureLast', None) == key:
                return
            self._previewEnsureLast = key
            # Freeze/Thaw: questo allargamento scatta dopo l'avvio (CallLater)
            # a finestra visibile; congelando si evita il lampeggio.
            self.frame.Freeze()
            try:
                for dock in self._mgr._docks:
                    if any(p.name == 'preview' for p in dock.panes):
                        dock.size += (need - cur)
                self._mgr.DoUpdate()
            finally:
                self.frame.Thaw()
            if self.previewCanvas.main_panel.GetSize().GetWidth() >= need:
                self._previewEnsureLast = None
        except Exception:
            pass

    def _FitPreviewWidthToIcons(self):
        """Porta il pannello anteprima esattamente alla larghezza necessaria
        alle icone (max(370, icone)): lo allarga con icone piu' grandi e lo
        restringe di nuovo con icone piu' piccole. Va chiamata solo quando la
        dimensione icone cambia davvero."""
        if getattr(self, '_closing', False) or getattr(self, '_mgr', None) is None:
            return
        try:
            pane = self._mgr.GetPane('preview')
            if not pane.IsOk() or not pane.IsShown() or not pane.IsDocked():
                return
            target = pane.best_size.x
            cur = self.previewCanvas.main_panel.GetSize().GetWidth()
            if target <= 0 or cur <= 0 or cur == target:
                return
            self._previewEnsureLast = None
            for dock in self._mgr._docks:
                if any(p.name == 'preview' for p in dock.panes):
                    dock.size += (target - cur)
            self._mgr.DoUpdate()
        except Exception:
            pass

    def _AfterIconSizeLayout(self, px):
        """Dopo il layout AUI: se la dimensione icone e' cambiata adatta la
        larghezza del pannello, altrimenti garantisce solo il minimo."""
        if getattr(self, '_closing', False):
            return
        last = getattr(self, '_previewIconPxApplied', None)
        self._previewIconPxApplied = px
        if last is not None and last != px:
            self._FitPreviewWidthToIcons()
        self._EnsurePreviewWidth()

    def OnTogglePaneView(self, evt):
        super().OnTogglePaneView(evt)
        # Dopo il toggle, se il pannello preview è ora visibile,
        # reimpostiamo MinSize perché LoadPerspective potrebbe averlo azzerato
        pane = self._mgr.GetPane('preview')
        if pane.IsShown():
            self._ApplyPreviewMinSize()
            self._mgr.Update()
            wx.CallAfter(self._EnsurePreviewWidth)
        self._UpdateBreakLinesMenuState()
        self._SyncPreviewToggleButton()

    def _SyncPreviewToggleButton(self):
        """Sincronizza lo stato premuto/rilasciato del pulsante toggle preview nella toolbar."""
        if not hasattr(self, 'togglePreviewViewToolId'):
            return
        pane = self._mgr.GetPane('preview')
        visible = pane.IsShown()
        self.viewToolBar.ToggleTool(self.togglePreviewViewToolId, visible)
        self.viewToolBar.Refresh()

    def OnPaneClose(self, evt):
        super().OnPaneClose(evt)
        # EVT_AUI_PANE_CLOSE scatta prima che IsShown() venga aggiornato:
        # se il pane che si chiude è 'preview', disabilita subito le voci.
        if evt.GetPane().name == 'preview':
            self.menuBar.Enable(self._showPageBreakLinesMenuId, False)
            self.menuBar.Enable(self._showColumnBreakLinesMenuId, False)
            self.menuBar.Enable(self._showDurationBeatsMenuId, False)
            self.menuBar.Enable(self._showVoicingMenuId, False)
            self.menuBar.Enable(self._showArrowsMenuId, False)
            self.menuBar.Enable(self._showCommentsMenuId, False)
            self.menuBar.Enable(self._showKeyboardsMenuId, False)
            self._EnableViewPreviewTools(False)
            wx.CallAfter(self._SyncPreviewToggleButton)
        else:
            self._UpdateBreakLinesMenuState()

    def OnChorusLabel(self, evt):
        c = self.pref.decoratorFormat.GetChorusLabel()
        msg = _("Please enter a label for chorus")
        d = wx.TextEntryDialog(self.frame, msg, _("Songpress++"), c)
        if d.ShowModal() == wx.ID_OK:
            c = d.GetValue()
            self.pref.SetChorusLabel(c)
            self.previewCanvas.Refresh(self._get_display_text())

    def OnNoChords(self, evt):
        self.pref.format.showChords = 0
        self.SetFont(True)

    def OnOneVerseForEachChordPattern(self, evt):
        self.pref.format.showChords = 1
        self.SetFont(True)

    def OnWholeSong(self, evt):
        self.pref.format.showChords = 2
        self.SetFont(True)

    def OnChordsAbove(self, evt):
        self.pref.SetChordsPosition('above')
        self.CheckChordsPosition()
        self.previewCanvas.Refresh(self._get_display_text())

    def OnChordsBelow(self, evt):
        self.pref.SetChordsPosition('below')
        self.CheckChordsPosition()
        self.previewCanvas.Refresh(self._get_display_text())

    def CheckChordsPosition(self):
        above = (self.pref.chordsPosition == 'above')
        self.menuBar.Check(self.chordsAboveMenuId, above)
        self.menuBar.Check(self.chordsBelowMenuId, not above)
        self.previewCanvas.SetChordsBelow(not above)

    def OnTextChanged(self, evt):
        self.AutoAdjust(evt.lastPos, evt.currentPos)

    def AutoAdjust(self, lastPos, currentPos):
        if self.text.GetSelections() > 1:
            return  # non interferire con il multicursore attivo
        self.text.AutoChangeMode(True)
        t = self.text.GetTextRange(lastPos, currentPos)
        if self.pref.autoAdjustSpuriousLines:
            if testSpuriousLines(t):
                msg = _("It looks like there are spurious blank lines in the song.\n")
                msg += _("Do you want to try to remove them automatically?")
                title = _("Remove spurious blank lines")
                d = wx.MessageDialog(self.frame, msg, title, wx.YES_NO | wx.ICON_QUESTION)
                if d.ShowModal() == wx.ID_YES:
                    self.text.SetSelection(lastPos, currentPos)
                    t = removeSpuriousLines(t)
                    self.text.ReplaceSelection(t)
                    currentPos = self.text.GetCurrentPos()
        if self.pref.autoAdjustTab2Chordpro:
            n = testTabFormat(t, self.pref.notations)
            if n is not None:
                msg = _("It looks like your song is in tab format (i.e., chords are above the text).\n")
                msg += _("Do you want to convert it to ChordPro automatically?")
                title = _("Convert to ChordPro")
                d = wx.MessageDialog(self.frame, msg, title, wx.YES_NO | wx.ICON_QUESTION)
                if d.ShowModal() == wx.ID_YES:
                    self.text.SetSelection(lastPos, currentPos)
                    t = tab2ChordPro(t, n)
                    self.text.ReplaceSelection(t)
        if self.pref.autoAdjustEasyKey:
            notation = autodetectNotation(t, self.pref.notations)
            count, c, dc, e, de = findEasiestKey(t, self.pref.GetEasyChords(), notation)
            if count > 10 and dc != de:
                msg = _("The key of your song, %s, is not the easiest to play (difficulty: %.1f/5.0).\n") % (c, 5 * dc)
                msg += _("Do you want to transpose the key %s, which is the easiest one (difficulty: %.1f/5.0)?") % (e, 5 * de)
                title = _("Simplify chords")
                d = wx.MessageDialog(self.frame, msg, title, wx.YES_NO | wx.ICON_QUESTION)
                if d.ShowModal() == wx.ID_YES:
                    self.text.SetSelection(lastPos, currentPos)
                    t = transposeChordPro(translateChord(c, notation), translateChord(e, notation), t, notation)
                    self.text.ReplaceSelection(t)
        self.text.AutoChangeMode(False)

    def SetFont(self, updateFontChooser=True):
        try:
            if updateFontChooser:
                self.fontChooser.SetValue(self.pref.format.face)
                self.showChordsChooser.SetValue(self.pref.format.showChords)
                ids = [self.noChordsMenuId, self.oneVerseForEachChordPatternMenuId, self.wholeSongMenuId]
                self.menuBar.Check(ids[self.pref.format.showChords], True)

            self.previewCanvas.SetTempoDisplay(getattr(self.pref, 'tempoDisplay', 0))
            self.previewCanvas.SetTimeDisplay(getattr(self.pref, 'timeDisplay', True))
            self.previewCanvas.SetKeyDisplay(getattr(self.pref, 'keyDisplay', True))
            self.previewCanvas.SetTempoIconSize(getattr(self.pref, 'tempoIconSize', 24))
            self.previewCanvas.SetTempoIconColour(self._getTempoIconColour())
            self.previewCanvas.SetGridDisplayMode(getattr(self.pref, 'gridDisplayMode', 'pipe'))
            self.previewCanvas.SetGridDefaultLabel(getattr(self.pref, 'gridDefaultLabel', None))
            self.previewCanvas.SetGridSizeDir(getattr(self.pref, 'gridSizeDir', 'both'))
            self.previewCanvas.SetShowPageIndicator(getattr(self.pref, 'showPageIndicator', True))
            self.previewCanvas.SetGreyBackground(getattr(self.pref, 'greyBackground', True))
            _pw, _ph = self._GetPaperSizeMm()
            self.previewCanvas.SetPageSizeMm(_pw, _ph)
            self.previewCanvas.SetPageMarginsMm(self._margin_top, self._margin_bottom)
            self.previewCanvas.Refresh(self._get_display_text())
        except wx._core.PyDeadObjectError:
            # When frame is closed, this method may still be executed, generating an exception
            # because UI elements have been destroyed. Simply ignore it.
            pass

    def CheckLabelVerses(self):
        self.viewToolBar.ToggleTool(self.labelVersesViewToolId, self.pref.labelVerses)
        self.viewToolBar.Refresh()
        self.menuBar.Check(self.labelVersesMenuId, self.pref.labelVerses)
        if self.pref.labelVerses:
            self.pref.decorator.drawLabels = True
            self.pref.decorator.showKlavier = True
            self.pref.decorator.showGuitarDiagrams = True
            self.pref.decorator.klavierHighlightColor = self._getKlavierHighlightColour()
            self.pref.decorator.fingerNumColor = self._getFingerNumColour()
            self.previewCanvas.SetDecorator(self.pref.decorator)
        else:
            sd = SongDecorator()
            sd.drawLabels = False
            sd.showKlavier = True
            sd.showGuitarDiagrams = True
            sd.klavierHighlightColor = self._getKlavierHighlightColour()
            sd.fingerNumColor = self._getFingerNumColour()
            self.previewCanvas.SetDecorator(sd)
        self.previewCanvas.SetLineWidths(self.pref.titleLineWidth, self.pref.verseBoxWidth)
        self.previewCanvas.SetShowPageBreakLines(getattr(self, '_showPageBreakLines', True))
        self.previewCanvas.SetShowColumnBreakLines(getattr(self, '_showColumnBreakLines', True))
        self.previewCanvas.SetShowDurationBeats(getattr(self, '_showDurationBeats', True))
        self.previewCanvas.SetDurationBeatsPrefs(
            getattr(self.pref, 'durationBeatsColourHex', '#6464C8'),
            getattr(self.pref, 'durationBeatsSizePct', 60),
            getattr(self.pref, 'durationBeatsBold', False),
            getattr(self.pref, 'durationBeatsAlign', 'right'),
            getattr(self.pref, 'durationBeatsMode', 'number'),
        )
        self.previewCanvas.Refresh(self._get_display_text())