###############################################################
# Name:         VoicingDialog.py
# Purpose:      Finestra "Inserisci {voicing:}" (note / rivolto sopra gli
#               accordi), sul modello di quella di {beats_time:}.
# Author:       Denisov21
# Created:      2026
# Copyright:    Modifications © 2026 Denisov21
# License:      GNU GPL v2
###############################################################
#
# Si usa come mixin del frame (come CopyAIBeatsPromptMixin):
#
#     from .VoicingDialog import VoicingDialogMixin
#     class SongpressFrame(..., VoicingDialogMixin, ...):
#     Bind(self.OnInsertVoicing, 'insertVoicing')
#
# Comportamento (come {beats_time}):
#   - cursore singolo o multicursore: agisce sulla riga di accordi vicina
#     (riga del cursore, poi la successiva, poi la precedente)
#   - selezione su piu' righe: agisce su tutte le righe con accordi coperte
#   - se sopra la riga accordi c'e' gia' una {voicing:} la finestra si apre
#     con i suoi valori e la sostituisce
#   - tutto in un unico blocco undo
#
# Le funzioni "pure" (nessun wx) sono in cima al file e funzionano su
# qualunque oggetto che si comporti come lo Scintilla dell'editor: cosi' si
# possono provare senza aprire il programma.
###############################################################

import re

try:
    import wx
    _ = wx.GetTranslation
except ImportError:                 # prove fuori dal programma
    wx = None
    _ = lambda s: s

from . import Voicing

try:
    from .utils import undo_action
except Exception:                   # prove fuori dal programma
    from contextlib import contextmanager

    @contextmanager
    def undo_action(_stc):
        yield

_VO_LINE_RE = re.compile(r'^\s*\{\s*voicing\s*:([^}]*)\}', re.IGNORECASE)
_BT_ONLY_RE = re.compile(r'^\s*\{\s*beats_time\b[^}]*\}\s*(?:#.*)?$', re.IGNORECASE)
_GRID_OPEN_RE = re.compile(r'^\s*\{\s*(?:start_of_grid|sog|grid)\b', re.IGNORECASE)
_GRID_CLOSE_RE = re.compile(r'\{\s*(?:end_of_grid|eog)\s*\}', re.IGNORECASE)


# ══ Funzioni pure sull'editor ════════════════════════════════════════════════
def _line(stc, idx):
    return stc.GetLine(idx).rstrip('\r\n')


def line_in_grid(stc, idx):
    """True se la riga idx sta dentro un blocco {start_of_grid}: li' le note
    non vengono disegnate, quindi non si propone nulla."""
    for i in range(idx - 1, -1, -1):
        t = stc.GetLine(i)
        if _GRID_CLOSE_RE.search(t):
            return False
        if _GRID_OPEN_RE.match(t):
            return True
    return False


def chords_at(stc, idx):
    """Accordi [..] della riga idx (lista vuota se non e' una riga accordi)."""
    if not (0 <= idx < stc.GetLineCount()):
        return []
    if line_in_grid(stc, idx):
        return []
    return Voicing.chords_in_line(_line(stc, idx))


def nearest_chord_line(stc, cur):
    """Indice della riga accordi piu' vicina a `cur` (cur, poi cur+1, poi
    cur-1), -1 se non ce ne sono."""
    for c in (cur, cur + 1, cur - 1):
        if chords_at(stc, c):
            return c
    return -1


def find_target_lines(stc):
    """Righe accordi su cui agire, dall'alto in basso, senza doppioni.
    Ritorna (lista_indici, modalita') con modalita' 'selection' o 'cursor'."""
    n = stc.GetSelections()
    ranges = [(stc.GetSelectionNStart(i), stc.GetSelectionNEnd(i)) for i in range(n)]
    if any(s != e for s, e in ranges):
        lines = set()
        for s, e in ranges:
            if s == e:
                continue
            l0, l1 = stc.LineFromPosition(s), stc.LineFromPosition(e)
            if stc.PositionFromLine(l1) == e and l1 > l0:
                l1 -= 1                       # fine selezione all'inizio di riga
            for ln in range(l0, l1 + 1):
                if chords_at(stc, ln):
                    lines.add(ln)
        return sorted(lines), 'selection'
    lines = set()
    for s, _e in ranges or [(stc.GetCurrentPos(), 0)]:
        ci = nearest_chord_line(stc, stc.LineFromPosition(s))
        if ci >= 0:
            lines.add(ci)
    return sorted(lines), 'cursor'


def existing_voicing_index(stc, chord_idx):
    """Indice della riga {voicing:} che precede la riga accordi (saltando
    eventuali {beats_time:} in mezzo), oppure -1."""
    j = chord_idx - 1
    while j >= 0:
        t = _line(stc, j)
        if _VO_LINE_RE.match(t):
            return j
        if _BT_ONLY_RE.match(t):
            j -= 1
            continue
        break
    return -1


def existing_entries(stc, chord_idx):
    """Voci della {voicing:} gia' presente sopra la riga accordi, o None."""
    j = existing_voicing_index(stc, chord_idx)
    if j < 0:
        return None
    return Voicing.parse_voicing(_VO_LINE_RE.match(_line(stc, j)).group(1))


def apply_directives(stc, mapping):
    """Scrive le direttive. mapping: {indice_riga_accordi: testo | None}.

    - testo: sostituisce la {voicing:} esistente o la inserisce sopra la riga
      accordi (dopo un eventuale {beats_time:})
    - None: toglie la {voicing:} esistente (se c'e')
    Si procede dal basso verso l'alto per non spostare le righe ancora da
    trattare. Un solo blocco undo."""
    with undo_action(stc):
        for ci in sorted(mapping, reverse=True):
            directive = mapping[ci]
            j = existing_voicing_index(stc, ci)
            if j >= 0:
                start = stc.PositionFromLine(j)
                if directive is None:
                    stc.SetSelection(start, stc.PositionFromLine(j + 1))
                    stc.ReplaceSelection(u"")
                else:
                    stc.SetSelection(start, stc.GetLineEndPosition(j))
                    stc.ReplaceSelection(directive)
            elif directive is not None:
                pos = stc.PositionFromLine(ci)
                stc.SetSelection(pos, pos)
                stc.ReplaceSelection(directive + u"\n")


def song_chord_lines(stc, skip_existing=True):
    """Tutte le righe accordi del brano (fuori dalle griglie). Con
    skip_existing salta quelle che hanno gia' una {voicing:} sopra."""
    out = []
    for i in range(stc.GetLineCount()):
        if not chords_at(stc, i):
            continue
        if skip_existing and existing_voicing_index(stc, i) >= 0:
            continue
        out.append(i)
    return out


def text_to_entry(text):
    """Testo scritto nella casella ('DO MI SOL', 'do-mi-sol', 'Do, Mi, Sol')
    -> (note_valide, note_non_valide). Lista vuota = nessuna scritta."""
    toks = [t for t in re.split(r'[\s,\-]+', (text or '').strip()) if t]
    good = [t for t in toks if Voicing.note_to_semitone(t) is not None]
    bad = [t for t in toks if Voicing.note_to_semitone(t) is None]
    return good, bad


def directive_from_texts(texts, boxed=False, colour=None, size=None):
    """{voicing: ...} da una lista di testi (uno per accordo); None se
    nessun accordo ha note. boxed=True: note di ogni accordo tra [ ]
    (nel file: tra parentesi tonde)."""
    entries = []
    for t in texts:
        good = text_to_entry(t)[0]
        if good:
            n = Voicing.Notes(good)
            n.boxed = boxed
            entries.append(n)
        else:
            entries.append(None)
    if not any(entries):
        return None
    return u"{voicing: %s}" % Voicing.format_voicing(entries, colour, size)


# ══ Mixin del frame ══════════════════════════════════════════════════════════
class VoicingDialogMixin(object):
    """Aggiunge al frame il comando OnInsertVoicing (menu Inserisci)."""

    def OnInsertVoicing(self, evt):
        stc = self.text
        targets, mode = find_target_lines(stc)

        if not targets:
            wx.MessageBox(
                _(u"No chord line found near the cursor.\n"
                  u"Place the cursor on or next to a line containing chords."),
                _(u"Voicing — chord notes"),
                wx.OK | wx.ICON_INFORMATION, self.frame)
            return

        dlg = wx.Dialog(self.frame, title=_(u"Voicing — chord notes"),
                        style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        outer = wx.BoxSizer(wx.VERTICAL)

        outer.Add(wx.StaticText(
            dlg, label=_(u"Choose the inversion for each chord: the notes are written\n"
                         u"above the chord. You can also edit the notes by hand.")),
            0, wx.ALL, 10)

        if mode == 'selection' or len(targets) > 1:
            badge = wx.Panel(dlg, style=wx.BORDER_NONE)
            badge.SetBackgroundColour(wx.Colour(0, 100, 180))
            bs = wx.BoxSizer(wx.HORIZONTAL)
            bl = wx.StaticText(
                badge, label=u"  ●  " + _(u"%d chord lines") % len(targets) + u"  ")
            bl.SetForegroundColour(wx.Colour(255, 255, 255))
            f = bl.GetFont()
            f.SetWeight(wx.FONTWEIGHT_BOLD)
            bl.SetFont(f)
            bs.Add(bl, 0, wx.TOP | wx.BOTTOM, 4)
            badge.SetSizer(bs)
            badge.Fit()
            outer.Add(badge, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # ── Sezioni: una per riga di accordi ───────────────────────────────
        scroll = wx.ScrolledWindow(dlg, style=wx.VSCROLL)
        scroll.SetScrollRate(0, 12)
        sc_sizer = wx.BoxSizer(wx.VERTICAL)

        all_rows = []        # tutte le righe-accordo (per "Apply to all")
        _any_existing = False   # c'e' gia' una {voicing:} sopra almeno una riga
        _any_boxed = False      # ...e almeno una voce e' tra [ ]
        _exist_colour = None    # colore gia' scritto in una {voicing:} esistente
        _exist_size = None      # dimensione gia' scritta in una {voicing:} esistente
        sections = []        # [{'line': idx, 'rows': [row...], 'preview': StaticText}]

        def _items_for(chord):
            """Voci del menu per un accordo: [(etichetta, rivolto|None|'custom')]."""
            items = [(_(u"(none)"), None)]
            mx = Voicing.max_inversion(chord)
            if mx is not None:
                for k in range(mx + 1):
                    items.append((_(Voicing.INVERSION_LABELS[k]), k))
            items.append((_(u"Custom"), 'custom'))
            return items

        for ci in targets:
            chords = chords_at(stc, ci)
            existing = existing_entries(stc, ci)
            if existing is not None:
                _any_existing = True
                _any_boxed = _any_boxed or any(
                    getattr(e, 'boxed', False) for e in existing if e)
                for _e in existing:
                    if _e:
                        if _exist_colour is None and getattr(_e, 'colour', None):
                            _exist_colour = _e.colour
                        if _exist_size is None and getattr(_e, 'size', None):
                            _exist_size = _e.size
            box = wx.StaticBox(scroll, label=_(u"Line %d") % (ci + 1))
            bsz = wx.StaticBoxSizer(box, wx.VERTICAL)
            grid = wx.FlexGridSizer(cols=3, hgap=8, vgap=5)
            rows = []
            for i, chord in enumerate(chords):
                items = _items_for(chord)
                lbl = wx.StaticText(box, label=chord)
                lf = lbl.GetFont()
                lf.SetWeight(wx.FONTWEIGHT_BOLD)
                lbl.SetFont(lf)
                choice = wx.Choice(box, choices=[it[0] for it in items])
                txt = wx.TextCtrl(box, size=(150, -1))
                txt.SetToolTip(_(u"Notes written above the chord, e.g. Do Mi Sol"))

                # Valore iniziale: dalla direttiva esistente, altrimenti fondamentale
                sel = 1 if len(items) > 2 else 0
                text = u""
                if existing is not None:
                    ent = existing[i] if i < len(existing) else None
                    if not ent:
                        sel, text = 0, u""
                    else:
                        text = u" ".join(ent)
                        sel = len(items) - 1          # Custom, salvo corrispondenza
                        for pos, (_l, kind) in enumerate(items):
                            if isinstance(kind, int):
                                cand = Voicing.build_entry(chord, kind)
                                if cand and [n.upper() for n in cand] == [n.upper() for n in ent]:
                                    sel = pos
                                    break
                elif items[sel][1] is not None and items[sel][1] != 'custom':
                    text = u" ".join(Voicing.build_entry(chord, items[sel][1]) or [])
                choice.SetSelection(sel)
                txt.ChangeValue(text)

                grid.Add(lbl, 0, wx.ALIGN_CENTER_VERTICAL)
                grid.Add(choice, 0, wx.ALIGN_CENTER_VERTICAL)
                grid.Add(txt, 1, wx.ALIGN_CENTER_VERTICAL | wx.EXPAND)
                row = {'chord': chord, 'items': items, 'choice': choice, 'text': txt}
                rows.append(row)
                all_rows.append(row)
            bsz.Add(grid, 0, wx.ALL, 6)
            prev = wx.StaticText(box, label=u"")
            pf = prev.GetFont()
            pf.SetFamily(wx.FONTFAMILY_TELETYPE)
            prev.SetFont(pf)
            prev.SetForegroundColour(wx.Colour(Voicing.DEFAULT_COLOUR))   # poi segue il selettore
            bsz.Add(prev, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
            sc_sizer.Add(bsz, 0, wx.EXPAND | wx.BOTTOM, 8)
            sections.append({'line': ci, 'rows': rows, 'preview': prev})

        scroll.SetSizer(sc_sizer)
        sc_sizer.Fit(scroll)
        scroll.SetMinSize((-1, min(sc_sizer.GetMinSize().height, 330)))
        outer.Add(scroll, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # ── Riga "Tutti" ────────────────────────────────────────────────────
        all_items = [_(u"(none)")] + [_(l) for l in Voicing.INVERSION_LABELS]
        all_row = wx.BoxSizer(wx.HORIZONTAL)
        all_choice = wx.Choice(dlg, choices=all_items)
        try:
            all_choice.SetSelection(
                max(0, min(len(all_items) - 1,
                           int(self.config.Read('voicingAllChoice', u'1')))))
        except ValueError:
            all_choice.SetSelection(1)
        btn_all = wx.Button(dlg, label=_(u"Apply to all"))
        all_row.AddStretchSpacer()
        all_row.Add(wx.StaticText(dlg, label=_(u"All:")), 0,
                    wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        all_row.Add(all_choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        all_row.Add(btn_all, 0, wx.ALIGN_CENTER_VERTICAL)
        outer.Add(all_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # ── Casella: note di ogni accordo tra parentesi [ ] ────────────────
        # Utile quando gli accordi sono vicini e le note si confondono
        # (nel file le voci diventano (DO-MI-SOL)). Con una {voicing:} gia'
        # presente vale il suo stato; altrimenti l'ultima scelta salvata.
        cb_box = wx.CheckBox(dlg, label=_(u"Enclose each chord's notes in brackets [ ]"))
        cb_box.SetValue(_any_boxed if _any_existing
                        else self.config.ReadBool('voicingBoxed', False))
        cb_box.SetToolTip(
            _(u"Shows [Do Mi Sol] instead of Do Mi Sol, to tell apart the notes\n"
              u"of neighbouring chords. In the file: {voicing: (DO-MI-SOL) ...}"))
        outer.Add(cb_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # ── Colore del testo ────────────────────────────────────────────────
        # Con una {voicing:} gia' presente vale il suo colore; altrimenti
        # l'ultimo scelto. Il colore predefinito non scrive nulla nel file;
        # uno diverso viene scritto come {voicing: colour=RRGGBB ...}.
        _col_hex = (Voicing.normalize_colour(_exist_colour) if _exist_colour else None) \
            or Voicing.normalize_colour(
                self.config.Read('voicingColour', Voicing.DEFAULT_COLOUR)) \
            or Voicing.DEFAULT_COLOUR
        _wxcol = wx.Colour(_col_hex)
        if not _wxcol.IsOk():
            _wxcol = wx.Colour(Voicing.DEFAULT_COLOUR)
        colour_picker = wx.ColourPickerCtrl(dlg, colour=_wxcol)
        colour_picker.SetToolTip(_(u"Colour of the notes written above the chords"))
        btn_defcol = wx.Button(dlg, label=_(u"Default"))
        btn_defcol.SetToolTip(_(u"Back to the default colour (nothing is written in the file)"))
        col_row = wx.BoxSizer(wx.HORIZONTAL)
        col_row.Add(wx.StaticText(dlg, label=_(u"Text colour:")), 0,
                    wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        col_row.Add(colour_picker, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        col_row.Add(btn_defcol, 0, wx.ALIGN_CENTER_VERTICAL)
        outer.Add(col_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # ── Dimensione del testo: piccolo / medio / grande ──────────────────
        # Con una {voicing:} gia' presente vale la sua; altrimenti l'ultima
        # scelta. "Medio" e' la predefinita e non scrive nulla nel file.
        _size_labels = [_(u"Small"), _(u"Medium"), _(u"Large")]
        size_radio = wx.RadioBox(dlg, label=_(u"Text size:"),
                                 choices=_size_labels,
                                 majorDimension=3, style=wx.RA_SPECIFY_COLS)
        size_radio.SetToolTip(_(u"Size of the notes written above the chords"))
        _sz0 = Voicing.normalize_size(_exist_size) if _exist_size else None
        _sz0 = _sz0 or Voicing.normalize_size(
            self.config.Read('voicingSize', Voicing.DEFAULT_SIZE)) or Voicing.DEFAULT_SIZE
        size_radio.SetSelection(Voicing.SIZE_NAMES.index(_sz0))
        outer.Add(size_radio, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # ── Riga "Tutto il brano" ───────────────────────────────────────────
        song_row = wx.BoxSizer(wx.HORIZONTAL)
        song_hint = wx.StaticText(
            dlg, label=_(u"Uses the \"All\" choice; lines that already have a {voicing} are skipped."))
        hf = song_hint.GetFont()
        hf.SetPointSize(max(hf.GetPointSize() - 1, 7))
        hf.SetStyle(wx.FONTSTYLE_ITALIC)
        song_hint.SetFont(hf)
        song_hint.SetForegroundColour(wx.Colour(100, 100, 100))
        btn_song = wx.Button(dlg, label=_(u"Apply to whole song…"))
        btn_song.SetToolTip(_(u"Insert {voicing} before every chord line in the whole song"))
        song_row.Add(song_hint, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 10)
        song_row.Add(btn_song, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 8)
        outer.Add(song_row, 0, wx.EXPAND | wx.TOP | wx.BOTTOM, 6)

        # ── OK / Annulla ────────────────────────────────────────────────────
        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        btn_ok = wx.Button(dlg, wx.ID_OK, _(u"OK"))
        btn_cancel = wx.Button(dlg, wx.ID_CANCEL, _(u"Cancel"))
        btn_ok.SetDefault()
        btn_row.AddStretchSpacer()
        btn_row.Add(btn_ok, 0, wx.RIGHT, 4)
        btn_row.Add(btn_cancel, 0)
        outer.Add(btn_row, 0, wx.EXPAND | wx.ALL, 8)

        dlg.SetSizerAndFit(outer)
        dlg.SetMinSize((460, -1))
        self._VoicingRestoreGeometry(dlg)

        # ── Logica ─────────────────────────────────────────────────────────
        def _row_text_for(row, sel):
            kind = row['items'][sel][1]
            if kind is None:
                return u""
            if kind == 'custom':
                return row['text'].GetValue()
            return u" ".join(Voicing.build_entry(row['chord'], kind) or [])

        def _cur_size():
            """'small' | 'medium' | 'large' secondo i radiobutton."""
            return Voicing.SIZE_NAMES[max(0, size_radio.GetSelection())]

        def _cur_colour():
            """Colore scelto come '#RRGGBB'."""
            return Voicing.normalize_colour(
                colour_picker.GetColour().GetAsString(wx.C2S_HTML_SYNTAX))

        def _update_preview(_evt=None):
            for sec in sections:
                texts = [r['text'].GetValue() for r in sec['rows']]
                bad_any = False
                for r in sec['rows']:
                    bad = text_to_entry(r['text'].GetValue())[1]
                    r['text'].SetBackgroundColour(
                        wx.Colour(255, 215, 215) if bad else wx.NullColour)
                    r['text'].Refresh()
                    bad_any = bad_any or bool(bad)
                d = directive_from_texts(texts, cb_box.GetValue(), _cur_colour(), _cur_size())
                sec['preview'].SetForegroundColour(colour_picker.GetColour())
                label = d if d else _(u"(no voicing: the directive will be removed)")
                if bad_any:
                    label += u"   ⚠ " + _(u"unrecognized notes are ignored")
                sec['preview'].SetLabel(label)
                sec['preview'].Wrap(max(200, dlg.GetClientSize().width - 70))
            dlg.Layout()

        def _make_choice_handler(row):
            def _h(_e):
                sel = row['choice'].GetSelection()
                if row['items'][sel][1] != 'custom':
                    row['text'].ChangeValue(_row_text_for(row, sel))
                _update_preview()
            return _h

        def _make_text_handler(row):
            def _h(_e):
                # Scritto a mano: se non coincide con il rivolto scelto -> "Custom"
                sel = row['choice'].GetSelection()
                kind = row['items'][sel][1]
                if kind != 'custom':
                    gen = _row_text_for(row, sel)
                    cur = row['text'].GetValue()
                    if [t.upper() for t in text_to_entry(cur)[0]] != \
                       [t.upper() for t in text_to_entry(gen)[0]]:
                        row['choice'].SetSelection(len(row['items']) - 1)
                _update_preview()
            return _h

        for row in all_rows:
            row['choice'].Bind(wx.EVT_CHOICE, _make_choice_handler(row))
            row['text'].Bind(wx.EVT_TEXT, _make_text_handler(row))

        def _apply_all(_evt=None):
            k = all_choice.GetSelection() - 1          # -1 = (none)
            for row in all_rows:
                items = row['items']
                if k < 0:
                    pos = 0
                else:
                    invs = [(p, kind) for p, (_l, kind) in enumerate(items)
                            if isinstance(kind, int)]
                    if not invs:
                        continue                      # accordo non riconosciuto
                    # rivolto richiesto, limitato al massimo che l'accordo ha
                    want = min(k, invs[-1][1])
                    pos = [p for p, kd in invs if kd == want][0]
                row['choice'].SetSelection(pos)
                row['text'].ChangeValue(_row_text_for(row, pos))
            _update_preview()

        def _do_song(_evt=None):
            k = all_choice.GetSelection() - 1
            if k < 0:
                wx.MessageBox(_(u"Choose an inversion in \"All\" first."),
                              _(u"Voicing — chord notes"),
                              wx.OK | wx.ICON_INFORMATION, dlg)
                return
            lines = song_chord_lines(stc, skip_existing=True)
            mapping = {}
            for ci in lines:
                chords = chords_at(stc, ci)
                texts = []
                for ch in chords:
                    mx = Voicing.max_inversion(ch)
                    texts.append(u"" if mx is None else
                                 u" ".join(Voicing.build_entry(ch, min(k, mx)) or []))
                d = directive_from_texts(texts, cb_box.GetValue(), _cur_colour(), _cur_size())
                if d:
                    mapping[ci] = d
            if not mapping:
                wx.MessageBox(
                    _(u"No chord lines found without {voicing} already set."),
                    _(u"Voicing — chord notes"),
                    wx.OK | wx.ICON_INFORMATION, dlg)
                return
            apply_directives(stc, mapping)
            self._VoicingRefreshPreview()
            wx.MessageBox(_(u"%d {voicing} directives inserted.") % len(mapping),
                          _(u"Voicing — chord notes"),
                          wx.OK | wx.ICON_INFORMATION, dlg)

        btn_all.Bind(wx.EVT_BUTTON, _apply_all)
        all_choice.Bind(wx.EVT_CHOICE, _apply_all)
        btn_song.Bind(wx.EVT_BUTTON, _do_song)
        cb_box.Bind(wx.EVT_CHECKBOX, _update_preview)
        colour_picker.Bind(wx.EVT_COLOURPICKER_CHANGED, _update_preview)
        size_radio.Bind(wx.EVT_RADIOBOX, _update_preview)

        def _default_colour(_evt=None):
            colour_picker.SetColour(wx.Colour(Voicing.DEFAULT_COLOUR))
            _update_preview()
        btn_defcol.Bind(wx.EVT_BUTTON, _default_colour)
        dlg.Bind(wx.EVT_SIZE, lambda e: (e.Skip(), wx.CallAfter(_update_preview)))

        _update_preview()
        result = dlg.ShowModal()

        # Salva tutte le preferenze alla chiusura (OK, Annulla o X): scelta di
        # "All", parentesi, colore, dimensione e posizione della finestra
        try:
            self.config.Write('voicingAllChoice', str(all_choice.GetSelection()))
            self.config.WriteBool('voicingBoxed', cb_box.GetValue())
            self.config.Write('voicingColour', _cur_colour() or Voicing.DEFAULT_COLOUR)
            self.config.Write('voicingSize', _cur_size())
            self._VoicingSaveGeometry(dlg)
            self.config.Flush()
        except Exception:
            pass

        if result == wx.ID_OK:
            mapping = {}
            for sec in sections:
                mapping[sec['line']] = directive_from_texts(
                    [r['text'].GetValue() for r in sec['rows']], cb_box.GetValue(),
                    _cur_colour(), _cur_size())
            apply_directives(stc, mapping)
            self._VoicingRefreshPreview()
        dlg.Destroy()

    def _VoicingRestoreGeometry(self, dlg):
        """Riapre la finestra con dimensione e posizione dell'ultima volta (se la
        posizione salvata e' ancora su uno schermo); altrimenti la centra."""
        def _rd(key):
            try:
                return int(self.config.Read(key, u''))
            except (TypeError, ValueError):
                return None
        w, h = _rd('voicingDlgW'), _rd('voicingDlgH')
        x, y = _rd('voicingDlgX'), _rd('voicingDlgY')
        best = dlg.GetBestSize()
        if w and h:
            # larghezza salvata; altezza salvata ma mai sotto quella necessaria
            dlg.SetSize((max(w, best.width), max(h, best.height)))
        if x is not None and y is not None and \
                wx.Display.GetFromPoint(wx.Point(x + 20, y + 20)) != wx.NOT_FOUND:
            dlg.Move(x, y)
        else:
            dlg.CentreOnParent()

    def _VoicingSaveGeometry(self, dlg):
        """Salva dimensione e posizione della finestra (non se ridotta a icona)."""
        if dlg.IsIconized():
            return
        sz, ps = dlg.GetSize(), dlg.GetPosition()
        self.config.Write('voicingDlgW', str(sz.width))
        self.config.Write('voicingDlgH', str(sz.height))
        self.config.Write('voicingDlgX', str(ps.x))
        self.config.Write('voicingDlgY', str(ps.y))

    def _VoicingRefreshPreview(self):
        """Aggiorna l'anteprima dopo l'inserimento (come {beats_time})."""
        def _finalize():
            try:
                self.text.SetEmptySelection(self.text.GetCurrentPos())
                self.previewCanvas.Refresh(
                    self._get_display_text(ignore_selection=True))
            except Exception:
                pass
        wx.CallAfter(_finalize)
