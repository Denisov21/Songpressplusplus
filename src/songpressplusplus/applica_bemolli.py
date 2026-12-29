# -*- coding: utf-8 -*-
"""Songpress++ - aggiunge l'opzione «Bemolli negli accordi» (lettera b / simbolo).

Uso:  python applica_bemolli.py [cartella songpressplusplus]

Inserisce solo le righe nuove nei file esistenti, senza toccare le altre
modifiche. Prima controlla tutti i file: se uno non corrisponde non scrive
nulla. Gli originali vanno in una cartella backup_bemolli_<data>.
"""
import os
import shutil
import struct
import sys
import time

NEW_MODULE = '# -*- coding: utf-8 -*-\n###############################################################\n# Name:         Accidentals.py\n# Purpose:      Bemolle degli accordi scritto con la lettera \'b\' o col simbolo\n# Created:      2026-12-29\n# License:      GNU GPL v2\n###############################################################\n#\n# Nel file .crd il bemolle resta SEMPRE la lettera \'b\' (ChordPro, trasposizione,\n# ricerca della notazione e controllo sintassi non cambiano). Qui si decide solo\n# come scriverlo in pagina, secondo Opzioni -> Formato -> Accordi e tastiera:\n#\n#     \'letter\'  SIb7, SOL7(b9), LAb/MIb     (predefinito, come sempre)\n#     \'symbol\'  SI♭7, SOL7(♭9), LA♭/MI♭\n#\n# Si convertono solo le \'b\' che sono davvero bemolli: quelle dopo il nome di una\n# nota (anche al basso) e quelle prima di una cifra. Le parole tra parentesi\n# quadre che non sono accordi ([Abbassare]) restano intatte.\n###############################################################\n\nimport re\n\nimport wx\n\nFLAT = u\'\\u266d\'\nFLAT_STYLES = (\'letter\', \'symbol\')\nCFG_KEY = \'chord_flat_style\'\n\n# Prima i nomi latini, poi le lettere: "DO" non e\' "D" + "O"\n_ROOT = (u\'(?:sol|do|d\\u00f3|re|r\\u00e9|mi|fa|f\\u00e1|la|l\\u00e1|si|[a-h])\')\n_ROMAN = u\'(?:VII|VI|IV|V|III|II|I|vii|vi|iv|v|iii|ii|i)\'\n_NOTE = u\'(?:(?i:%s)(?:bb?|#)?|b?(?:[1-7]|%s))\' % (_ROOT, _ROMAN)\n# Cio\' che puo\' seguire il nome della nota in un accordo\n_TAIL = (u\'(?:(?i:maj|min|dim|aug|sus|add|omit|no|alt|ma|mi)|m|M|j|\'\n         u\'b(?=\\\\d)|[0-9#+\\\\-\\u2013\\u00b0\\u00ba\\u00f8\\u00d8\\u0394\\u25b3^*.,()]|\'\n         u\'/b?(?=\\\\d))\')\n_CHORD_RE = re.compile(\n    u\'^(\\\\(?)(%s)(%s*)(?:/(%s))?(\\\\)?)$\' % (_NOTE, _TAIL, _NOTE))\n_HEAD_RE = re.compile(u\'^(?i:%s)\' % _ROOT)\n_DEGREE_RE = re.compile(u\'^b[1-7](?:%s)*(?:/b?[1-7])?$\' % _TAIL)\n_TAIL_FLAT_RE = re.compile(u\'b(?=\\\\d)\')\n\n\ndef flat_style():\n    """\'letter\' o \'symbol\'. Letto da wx.Config a ogni chiamata, come le altre\n    impostazioni degli accordi: il cambio in Opzioni e\' immediato."""\n    try:\n        cfg = wx.Config.Get(False)\n        if cfg is not None:\n            old = cfg.GetPath()\n            try:\n                cfg.SetPath(\'/Rendering\')\n                v = (cfg.Read(CFG_KEY, \'letter\') or \'\').strip()\n            finally:\n                cfg.SetPath(old)\n            if v in FLAT_STYLES:\n                return v\n    except Exception:\n        pass\n    return \'letter\'\n\n\ndef _nashville():\n    """True se la notazione predefinita e\' la Nashville: li\' \'b7\' e\' il settimo\n    grado abbassato, mentre nella tedesca tradizionale e\' un SIb minore 7."""\n    try:\n        return wx.Config.Get(False).Read(\'/DefaultNotation\', \'\') == \'nashvilleNotation\'\n    except Exception:\n        return False\n\n\ndef _note(s):\n    """Nota con i bemolli in simbolo: \'SIb\' -> \'SI♭\', \'Bb\' -> \'B♭\', \'bVII\' -> \'♭VII\'."""\n    m = _HEAD_RE.match(s)\n    if m and s[m.end():] in (\'\', \'b\', \'bb\', \'#\'):\n        return s[:m.end()] + s[m.end():].replace(u\'b\', FLAT)\n    return FLAT + s[1:] if s.startswith(u\'b\') else s\n\n\ndef _token(s, nashville):\n    if u\'b\' not in s:\n        return s\n    if nashville and _DEGREE_RE.match(s):\n        return FLAT + s[1:].replace(u\'/b\', u\'/\' + FLAT)\n    c = _CHORD_RE.match(s)\n    if c is None:\n        return s\n    return (c.group(1) + _note(c.group(2))\n            + _TAIL_FLAT_RE.sub(FLAT, c.group(3))\n            + (u\'/\' + _note(c.group(4)) if c.group(4) else u\'\')\n            + c.group(5))\n\n\ndef flats_to_symbols(text, nashville=False):\n    """Bemolli in simbolo negli accordi (o note) di *text*, separati da spazi."""\n    if not text or u\'b\' not in text:\n        return text\n    return re.sub(u\'\\\\S+\', lambda m: _token(m.group(0), nashville), text)\n\n\ndef chord_text(text):\n    """*text* come va scritto in pagina secondo la scelta dell\'utente."""\n    if not text or u\'b\' not in text or flat_style() != \'symbol\':\n        return text\n    return flats_to_symbols(text, _nashville())\n'

PATCHES = {'GuitarDiagramRenderer.py': [('import wx\n', 'import wx\n\nfrom .Accidentals import chord_text\n'),
                              ('    # ---- Chord name --------------------------------------------------------\n',
                               '    # ---- Chord name --------------------------------------------------------\n'
                               "    name = chord_text(name)   # bemolle 'b' o simbolo, come nel testo\n")],
 'HTML.py': [('class TabExporter(object):\n',
              "class TabExporter(object):\n    plainAccidentals = True   # testo semplice: il bemolle resta 'b'\n\n")],
 'KlavierRenderer.py': [('import re\n', 'import re\n\nfrom .Accidentals import chord_text\n'),
                        ('        dc.SetFont(label_font)\n    _, chord_lh = dc.GetTextExtent(chord_name)\n',
                         '        dc.SetFont(label_font)\n    _, chord_lh = dc.GetTextExtent(chord_text(chord_name))\n'),
                        ('    chord_lw, chord_lh = dc.GetTextExtent(chord_name or u"A")\n',
                         "    chord_name = chord_text(chord_name)   # bemolle 'b' o simbolo, come nel testo\n"
                         '    chord_lw, chord_lh = dc.GetTextExtent(chord_name or u"A")\n')],
 'MyPreferencesDialog.py': [('            self.fingerNumColourSwatch.SetBackgroundColour(self._hex_to_colour(fn_hex))\n',
                             '            self.fingerNumColourSwatch.SetBackgroundColour(self._hex_to_colour(fn_hex))\n'
                             '\n'
                             "        # Bemolli degli accordi: lettera 'b' o simbolo\n"
                             "        if hasattr(self, 'chordFlatSymbol'):\n"
                             "            _cfs = getattr(self.pref, 'chordFlatStyle', 'letter')\n"
                             "            self.chordFlatLetter.SetValue(_cfs != 'symbol')\n"
                             "            self.chordFlatSymbol.SetValue(_cfs == 'symbol')\n"),
                            ('            self.pref.fingerNumColourHex = self.fingerNumHexCtrl.GetValue().strip()\n',
                             '            self.pref.fingerNumColourHex = self.fingerNumHexCtrl.GetValue().strip()\n'
                             "        if hasattr(self, 'chordFlatSymbol'):\n"
                             "            self.pref.chordFlatStyle = 'symbol' if self.chordFlatSymbol.GetValue() else 'letter'\n")],
 'PdfExporter.py': [('import sys\n', 'import re\nimport sys\n'),
                    ('class _VectorDC(object):\n',
                     '# ── Bemolle (U+266D) ─────────────────────────────────────────────────────────\n'
                     '# Arial, Courier New e quasi tutti i font di testo non hanno il glifo: a schermo\n'
                     '# lo sostituisce il sistema, nel PDF lo si prende dal FreeSerif del programma.\n'
                     "_FLAT = u'\\u266d'\n"
                     '_FLAT_FONTS = {}\n'
                     '\n'
                     '\n'
                     'def _flat_font(bold):\n'
                     '    """Nome reportlab del FreeSerif distribuito col programma, o None."""\n'
                     '    if bold not in _FLAT_FONTS:\n'
                     '        name = None\n'
                     '        try:\n'
                     '            from reportlab.pdfbase import pdfmetrics\n'
                     '            from reportlab.pdfbase.ttfonts import TTFont\n'
                     '            path = os.path.join(\n'
                     "                os.path.dirname(os.path.abspath(__file__)), 'templates', 'fonts',\n"
                     "                'FreeSerifBold.ttf' if bold else 'FreeSerif.ttf')\n"
                     "            tt = TTFont('SPPFlat%d' % int(bold), path)\n"
                     '            if ord(_FLAT) in tt.face.charToGlyph:\n'
                     '                pdfmetrics.registerFont(tt)\n'
                     '                name = tt.fontName\n'
                     '        except Exception:\n'
                     '            name = None\n'
                     '        _FLAT_FONTS[bold] = name\n'
                     '    return _FLAT_FONTS[bold]\n'
                     '\n'
                     '\n'
                     'def _flat_runs(text):\n'
                     '    """\'SI♭7\' -> [(0, \'SI\'), (2, \'♭\'), (3, \'7\')]"""\n'
                     '    out, i = [], 0\n'
                     "    for part in re.split(u'(%s)' % _FLAT, text):\n"
                     '        if part:\n'
                     '            out.append((i, part))\n'
                     '            i += len(part)\n'
                     '    return out\n'
                     '\n'
                     '\n'
                     'class _VectorDC(object):\n'),
                    ('        from reportlab.pdfbase.pdfmetrics import stringWidth\n'
                     '        return stringWidth(self._clean(text), _rl_font_name(self._font),\n'
                     '                           self._size_px())\n',
                     '        from reportlab.pdfbase.pdfmetrics import stringWidth\n'
                     '        return sum(stringWidth(s, name, self._size_px())\n'
                     '                   for s, name in self._runs(text))\n'
                     '\n'
                     '    def _runs(self, text):\n'
                     '        """[(testo, font reportlab)]: il bemolle col FreeSerif, il resto coi font base."""\n'
                     '        base = _rl_font_name(self._font)\n'
                     "        flat = _flat_font('Bold' in base) if _FLAT in text else None\n"
                     '        if flat is None:\n'
                     '            return [(self._clean(text), base)]\n'
                     '        return [(part, flat) if part == _FLAT else (self._clean(part), base)\n'
                     '                for _i, part in _flat_runs(text)]\n'),
                    ('        self.c.setFillColorRGB(*self._rgb(self._tcol))\n'
                     '        self.c.setFont(_rl_font_name(self._font), self._size_px() * self.k)\n'
                     '        self.c.drawString(self._x(x), self._y(baseline), self._clean(text))\n',
                     '        self.c.setFillColorRGB(*self._rgb(self._tcol))\n'
                     '        from reportlab.pdfbase.pdfmetrics import stringWidth\n'
                     '        for s, name in self._runs(text):\n'
                     '            self.c.setFont(name, self._size_px() * self.k)\n'
                     '            self.c.drawString(self._x(x), self._y(baseline), s)\n'
                     '            x += stringWidth(s, name, self._size_px())\n'),
                    ('        self._place_image(reader, xdest, ydest, dstWidth, dstHeight)\n\n',
                     '        self._place_image(reader, xdest, ydest, dstWidth, dstHeight)\n'
                     '\n'
                     '    def _draw_with_flats(self, text, x, y, font, flat):\n'
                     '        """Testo con bemolli assenti dal font: ogni pezzo va dove l\'ha misurato\n'
                     '        il layout, tutti sulla stessa riga di base."""\n'
                     '        _w, h, desc, _l = self._m.GetFullTextExtent(text)\n'
                     '        base = y + h - desc\n'
                     '        for i, part in _flat_runs(text):\n'
                     '            px = x + (self._m.GetTextExtent(text[:i])[0] if i else 0)\n'
                     '            if part != _FLAT:\n'
                     '                _pw, ph, pd, _pl = self._m.GetFullTextExtent(part)\n'
                     '                self.DrawText(part, px, base - (ph - pd))\n'
                     '            elif self.c is not None:\n'
                     '                from reportlab.pdfbase.pdfmetrics import stringWidth\n'
                     '                em = _font_em_px(font, self._ppi) * self._sy\n'
                     '                room = (self._m.GetTextExtent(text[:i + 1])[0]\n'
                     '                        - (px - x)) * self._sx\n'
                     '                t = self.c.beginText()\n'
                     '                t.setFont(flat, em)\n'
                     '                t.setFillColorRGB(*self._rgb(self._tcol))\n'
                     '                t.setTextOrigin(\n'
                     '                    px * self._sx + (room - stringWidth(part, flat, em)) / 2.0,\n'
                     '                    -(base * self._sy))\n'
                     '                t.textOut(part)\n'
                     '                self.c.drawText(t)\n'
                     '\n'),
                    ('        cmap = tt.face.charToGlyph\n',
                     '        cmap = tt.face.charToGlyph\n'
                     '        # Anche glifo 0 (.notdef) = assente: Liberation Sans dichiara il\n'
                     '        # carattere ma disegnerebbe un quadratino\n'
                     '        if _FLAT in text and not cmap.get(ord(_FLAT)):\n'
                     '            flat = _flat_font(_font_bold_italic(font)[0])\n'
                     '            if flat is not None:\n'
                     '                self._draw_with_flats(text, x, y, font, flat)\n'
                     '                return\n')],
 'Preferences.py': [("        self.chordArrowPos = p if p in ('chord', 'beats') else 'chord'\n",
                     "        self.chordArrowPos = p if p in ('chord', 'beats') else 'chord'\n"
                     "        # Bemolle negli accordi: lettera 'b' ('letter', default) o simbolo ('symbol')\n"
                     "        p = (self.config.Read('chord_flat_style') or '').strip()\n"
                     "        self.chordFlatStyle = p if p in ('letter', 'symbol') else 'letter'\n"),
                    ("        self.config.Write('chord_arrow_pos', _pos if _pos in ('chord', 'beats') else 'chord')\n",
                     "        self.config.Write('chord_arrow_pos', _pos if _pos in ('chord', 'beats') else 'chord')\n"
                     "        _flat = getattr(self, 'chordFlatStyle', 'letter')\n"
                     "        self.config.Write('chord_flat_style', _flat if _flat in ('letter', 'symbol') else 'letter')\n")],
 'PreferencesDialog.py': [('        grpChords.Add(bSizerArrowSize, 0, wx.EXPAND | wx.ALL, 5)\n',
                           '        grpChords.Add(bSizerArrowSize, 0, wx.EXPAND | wx.ALL, 5)\n'
                           '\n'
                           "        # Bemolli degli accordi: lettera 'b' come scritta nel file, o simbolo\n"
                           '        bSizerFlat = wx.BoxSizer(wx.HORIZONTAL)\n'
                           '        self.labelChordFlat = wx.StaticText(_boxChords, wx.ID_ANY, _(u"Flats in chords"), wx.DefaultPosition, '
                           'wx.DefaultSize, 0)\n'
                           '        self.labelChordFlat.Wrap(-1)\n'
                           '        bSizerFlat.Add(self.labelChordFlat, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)\n'
                           '        self.chordFlatLetter = wx.RadioButton(_boxChords, wx.ID_ANY, _(u"Letter b (Bb)"), style=wx.RB_GROUP)\n'
                           '        self.chordFlatLetter.SetToolTip(_(u"Show flats exactly as they are written in the song"))\n'
                           '        self.chordFlatSymbol = wx.RadioButton(_boxChords, wx.ID_ANY, _(u"Symbol \\u266d (B\\u266d)"))\n'
                           '        self.chordFlatSymbol.SetToolTip(_(u"Show flats with the musical symbol on the page, in print, PDF and HTML. The '
                           'song file is not changed."))\n'
                           '        bSizerFlat.Add(self.chordFlatLetter, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)\n'
                           '        bSizerFlat.Add(self.chordFlatSymbol, 0, wx.ALIGN_CENTER_VERTICAL)\n'
                           '        grpChords.Add(bSizerFlat, 0, wx.EXPAND | wx.ALL, 5)\n')],
 'Renderer.py': [('from .ChordArrow import split_arrow, arrow_glyph\n',
                  'from .ChordArrow import split_arrow, arrow_glyph\nfrom .Accidentals import chord_text\n'),
                 ("        beats_rows = getattr(self, '_grid_beats_rows', None) or None\n",
                  "        beats_rows = getattr(self, '_grid_beats_rows', None) or None\n"
                  '        rows = [[self._ChordText(c) for c in r] for r in rows]\n'),
                 ('                font = format.wxFont\n        t = SongText(text, font, type, format.color)\n',
                  '                font = format.wxFont\n'
                  "        # Bemolle con la 'b' o col simbolo: cambia solo la scritta nel box, `text`\n"
                  "        # resta il nome vero dell'accordo (serve qui sotto per {beats_time:})\n"
                  '        t = SongText(self._ChordText(text) if type == SongText.chord else text,\n'
                  '                     font, type, format.color)\n'),
                 ('            self.currentLine.AddBox(t)\n',
                  '            self.currentLine.AddBox(t)\n'
                  '\n'
                  '    def _ChordText(self, text):\n'
                  '        """Accordo come va scritto in uscita. I formati di solo testo (TAB)\n'
                  '        tengono la \'b\', perche\' vengono riletti come accordi."""\n'
                  "        if getattr(self.sd, 'plainAccidentals', False):\n"
                  '            return text\n'
                  '        return chord_text(text)\n'),
                 ("                            if self.keyDisplay:\n                                _key_label = _(u'Key: %s') % a.strip()\n",
                  '                            if self.keyDisplay:\n'
                  "                                _key_label = _(u'Key: %s') % self._ChordText(a.strip())\n")],
 'SongDecorator.py': [('        haystack = text.text if match_case else text.text.lower()\n',
                       '        haystack = text.text if match_case else text.text.lower()\n'
                       '        if text.type == SongText.chord:\n'
                       "            # In pagina il bemolle puo' essere il simbolo, nell'editor e' 'b'\n"
                       "            haystack = haystack.replace(u'\\u266d', u'b')\n")],
 'Voicing.py': [('        return u""\n    text = u" ".join(notes)\n',
                 '        return u""\n    from .Accidentals import chord_text\n    text = chord_text(u" ".join(notes))\n')],
 'guida.md': [('| **Colore numeri diteggiatura** | `#1A1A1A` | Colore dei numeri di `{fingering:}`. |\n',
               '| **Colore numeri diteggiatura** | `#1A1A1A` | Colore dei numeri di `{fingering:}`. |\n'
               '| **Bemolli negli accordi** | Lettera b | Come scrivere i bemolli in pagina: *Lettera b (SIb)*, come nel file, oppure *Simbolo ♭ '
               '(SI♭)*. Vale per accordi, griglie, note di `{voicing:}`, tonalità, tastiere e diagrammi, in pagina, stampa, PDF e HTML. Il file del '
               "brano non cambia: nell'editor si scrive sempre `b`. L'esportazione TAB mantiene la `b`. |\n")],
 'guida_en.md': [('| **Finger number colour** | `#1A1A1A` | Colour of `{fingering:}` numbers. |\n',
                  '| **Finger number colour** | `#1A1A1A` | Colour of `{fingering:}` numbers. |\n'
                  '| **Flats in chords** | Letter b | How flats are written on the page: *Letter b (Bb)*, as in the file, or *Symbol ♭ (B♭)*. '
                  'Applies to chords, grids, `{voicing:}` notes, key, keyboards and diagrams, on the page, in print, PDF and HTML. The song file is '
                  'not changed: in the editor you always type `b`. TAB export keeps the `b`. |\n')]}

TRANSLATIONS = [('Flats in chords', 'Bemolli negli accordi'),
 ('Letter b (Bb)', 'Lettera b (SIb)'),
 ('Symbol ♭ (B♭)', 'Simbolo ♭ (SI♭)'),
 ('Show flats exactly as they are written in the song', 'Mostra i bemolli così come sono scritti nel brano'),
 ('Show flats with the musical symbol on the page, in print, PDF and HTML. The song file is not changed.',
  "Mostra i bemolli col simbolo musicale in pagina, in stampa, nel PDF e nell'HTML. Il file del brano non cambia.")]

PO = 'locale/it/LC_MESSAGES/PreferencesDialog.po'
MO = 'locale/it/LC_MESSAGES/PreferencesDialog.mo'
OPTIONAL = ('guida.md', 'guida_en.md')


def candidates():
    here = os.path.dirname(os.path.abspath(__file__))
    yield here
    yield os.path.join(here, 'songpressplusplus')
    yield os.path.join(here, 'src', 'songpressplusplus')
    base = os.path.join('Songpress++', 'tools', 'songpressplusplus', 'Lib',
                        'site-packages', 'songpressplusplus')
    if sys.platform == 'win32':
        yield os.path.join(r'E:\Users\Utente\AppData\Local', base)
        yield os.path.join(os.environ.get('LOCALAPPDATA', ''), base)
    yield '/usr/lib/python3/dist-packages/songpressplusplus'


def read(path):
    """(testo con \n, True se il file usa CRLF)"""
    with open(path, encoding='utf-8', newline='') as f:
        s = f.read()
    return s.replace('\r\n', '\n'), '\r\n' in s


def patch_mo(data):
    """Aggiunge le traduzioni a un catalogo .mo gia' compilato."""
    end = '<' if data[:4] == b'\xde\x12\x04\x95' else '>'
    _m, _v, n, o, t = struct.unpack(end + '5I', data[:20])
    cat = {}
    for i in range(n):
        l1, p1 = struct.unpack_from(end + '2I', data, o + 8 * i)
        l2, p2 = struct.unpack_from(end + '2I', data, t + 8 * i)
        cat[data[p1:p1 + l1]] = data[p2:p2 + l2]
    for k, v in TRANSLATIONS:
        cat[k.encode('utf-8')] = v.encode('utf-8')
    keys = sorted(cat)
    n = len(keys)
    pos = 28 + 16 * n
    tabs, blob = [], b''
    for group in (keys, [cat[k] for k in keys]):
        for s in group:
            tabs.append(struct.pack('<2I', len(s), pos + len(blob)))
            blob += s + b'\0'
    return (struct.pack('<7I', 0x950412de, 0, n, 28, 28 + 8 * n, 0, 28)
            + b''.join(tabs) + blob)


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    dirs = [sys.argv[1]] if len(sys.argv) > 1 else list(candidates())
    root = next((d for d in dirs if os.path.isfile(os.path.join(d, 'Renderer.py'))), None)
    if root is None:
        print("❌ Cartella songpressplusplus non trovata. Indicala così:")
        print('   python applica_bemolli.py "percorso\\songpressplusplus"')
        return 1
    print("🎵 Songpress++:", root)
    if os.path.exists(os.path.join(root, 'Accidentals.py')):
        print("✅ Modifica già presente: non c'è nulla da fare.")
        return 0

    out, errors = {'Accidentals.py': NEW_MODULE.encode('utf-8')}, []
    for name, pairs in PATCHES.items():
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            (print if name in OPTIONAL else errors.append)("⚠️  %s: non trovato" % name)
            continue
        s, crlf = read(path)
        bad = 0
        for old, new in pairs:
            if s.count(old) == 1:
                s = s.replace(old, new)
            else:
                bad += 1
        if bad:
            msg = "%s: %d punti su %d non riconosciuti" % (name, bad, len(pairs))
            (print if name in OPTIONAL else errors.append)("⚠️  " + msg)
            continue
        out[name] = (s.replace('\n', '\r\n') if crlf else s).encode('utf-8')
    if errors:
        print("❌ Non ho modificato nulla:")
        print("\n".join("   " + e for e in errors))
        return 1

    if os.path.isfile(os.path.join(root, PO)):
        s, crlf = read(os.path.join(root, PO))
        s = s.rstrip('\n') + '\n'
        for k, v in TRANSLATIONS:
            s += '\nmsgid "%s"\nmsgstr "%s"\n' % (k, v)
        out[PO] = (s.replace('\n', '\r\n') if crlf else s).encode('utf-8')
    if os.path.isfile(os.path.join(root, MO)):
        with open(os.path.join(root, MO), 'rb') as f:
            out[MO] = patch_mo(f.read())

    # Prova di compilazione prima di scrivere
    for name, data in out.items():
        if name.endswith('.py'):
            compile(data, name, 'exec')

    try:
        backup = os.path.join(root, 'backup_bemolli_' + time.strftime('%Y%m%d_%H%M%S'))
        for name in out:
            src = os.path.join(root, name)
            if os.path.isfile(src):
                dst = os.path.join(backup, name)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
        print("💾 Copia degli originali:", backup)
        for name, data in out.items():
            with open(os.path.join(root, name), 'wb') as f:
                f.write(data)
            print("✏️ ", name)
    except PermissionError as e:
        print("❌ Permesso negato:", e)
        print("   Su Linux esegui con sudo; su Windows chiudi prima Songpress++.")
        return 1
    print("✅ Fatto. Riavvia Songpress++: Opzioni → Formattazione → Accordi e tastiera.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
