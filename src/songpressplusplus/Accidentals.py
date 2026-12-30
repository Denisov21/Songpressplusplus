# -*- coding: utf-8 -*-
###############################################################
# Name:         Accidentals.py
# Purpose:      Bemolli e diesis degli accordi: 'b' e '#' oppure i simboli
# Created:      2026-12-29
# License:      GNU GPL v2
# Author:       Denisov21
# Copyright:    Denisov21
# License:      GNU GPL v2
###############################################################
#
# Nel file .crd restano SEMPRE 'b' e '#' (ChordPro, trasposizione, ricerca della
# notazione e controllo sintassi non cambiano). Qui si decide solo come
# scriverli in pagina, secondo Opzioni -> Formato -> Accordi e tastiera:
#
#     'letter'  SIb7, SOL7(b9), FA#-/DO#     (predefinito, come sempre)
#     'symbol'  SI♭7, SOL7(♭9), FA♯-/DO♯
#
# Si convertono solo le 'b' che sono davvero bemolli: quelle dopo il nome di una
# nota (anche al basso) e quelle prima di una cifra. I '#' si convertono in ogni
# accordo riconosciuto. Le parole tra parentesi
# quadre che non sono accordi ([Abbassare]) restano intatte.
###############################################################

import re

import wx

FLAT = u'\u266d'
SHARP = u'\u266f'
STYLES = ('letter', 'symbol')
CFG_KEY = 'chord_flat_style'

# Prima i nomi latini, poi le lettere: "DO" non e' "D" + "O"
_ROOT = (u'(?:sol|do|d\u00f3|re|r\u00e9|mi|fa|f\u00e1|la|l\u00e1|si|[a-h])')
_ROMAN = u'(?:VII|VI|IV|V|III|II|I|vii|vi|iv|v|iii|ii|i)'
_NOTE = u'(?:(?i:%s)(?:bb?|##?)?|[b#]?(?:[1-7]|%s))' % (_ROOT, _ROMAN)
# Cio' che puo' seguire il nome della nota in un accordo
_TAIL = (u'(?:(?i:maj|min|dim|aug|sus|add|omit|no|alt|ma|mi)|m|M|j|'
         u'b(?=\\d)|[0-9#+\\-\u2013\u00b0\u00ba\u00f8\u00d8\u0394\u25b3^*.,()]|'
         u'/b?(?=\\d))')
_CHORD_RE = re.compile(
    u'^(\\(?)(%s)(%s*)(?:/(%s))?(\\)?)$' % (_NOTE, _TAIL, _NOTE))
_HEAD_RE = re.compile(u'^(?i:%s)' % _ROOT)
_DEGREE_RE = re.compile(u'^b[1-7](?:%s)*(?:/b?[1-7])?$' % _TAIL)
_TAIL_FLAT_RE = re.compile(u'b(?=\\d)')


def accidental_style():
    """'letter' o 'symbol'. Letto da wx.Config a ogni chiamata, come le altre
    impostazioni degli accordi: il cambio in Opzioni e' immediato."""
    try:
        cfg = wx.Config.Get(False)
        if cfg is not None:
            old = cfg.GetPath()
            try:
                cfg.SetPath('/Rendering')
                v = (cfg.Read(CFG_KEY, 'letter') or '').strip()
            finally:
                cfg.SetPath(old)
            if v in STYLES:
                return v
    except Exception:
        pass
    return 'letter'


def _nashville():
    """True se la notazione predefinita e' la Nashville: li' 'b7' e' il settimo
    grado abbassato, mentre nella tedesca tradizionale e' un SIb minore 7."""
    try:
        return wx.Config.Get(False).Read('/DefaultNotation', '') == 'nashvilleNotation'
    except Exception:
        return False


def _note(s):
    """Nota con i bemolli in simbolo: 'SIb' -> 'SI♭', 'Bb' -> 'B♭', 'bVII' -> '♭VII'."""
    m = _HEAD_RE.match(s)
    if m and s[m.end():] in ('', 'b', 'bb', '#', '##'):
        return s[:m.end()] + s[m.end():].replace(u'b', FLAT)
    return FLAT + s[1:] if s.startswith(u'b') else s


def _has_accidental(text):
    return bool(text) and (u'b' in text or u'#' in text)


def _token(s, nashville):
    if not _has_accidental(s):
        return s
    if nashville and _DEGREE_RE.match(s):
        return (FLAT + s[1:].replace(u'/b', u'/' + FLAT)).replace(u'#', SHARP)
    c = _CHORD_RE.match(s)
    if c is None:
        return s
    return (c.group(1) + _note(c.group(2))
            + _TAIL_FLAT_RE.sub(FLAT, c.group(3))
            + (u'/' + _note(c.group(4)) if c.group(4) else u'')
            + c.group(5)).replace(u'#', SHARP)


def accidentals_to_symbols(text, nashville=False):
    """Bemolli e diesis in simbolo negli accordi (o note) di *text*, separati da spazi."""
    if not _has_accidental(text):
        return text
    return re.sub(u'\\S+', lambda m: _token(m.group(0), nashville), text)


def chord_text(text):
    """*text* come va scritto in pagina secondo la scelta dell'utente."""
    if not _has_accidental(text) or accidental_style() != 'symbol':
        return text
    return accidentals_to_symbols(text, _nashville())


# ── Disegno ──────────────────────────────────────────────────────────────────
# Arial e quasi tutti i font di testo non hanno ♭ e ♯: il sistema li prende da un
# altro font, spesso molto piu' piccoli delle lettere. Si scrivono allora col
# FreeSerif distribuito col programma, dritti e sulla stessa linea di base.
_FACE = u'FreeSerif'
# Il diesis di FreeSerif scende sotto la riga: si alza (frazione dell'altezza)
SHARP_RAISE = 0.17
_SPLIT_RE = re.compile(u'([%s%s]+)' % (FLAT, SHARP))


def has_symbols(text):
    return bool(text) and (FLAT in text or SHARP in text)


def split_symbols(text):
    """'SI♭7' -> [('SI', False), ('♭', True), ('7', False)]"""
    return [(p, p[0] in (FLAT, SHARP)) for p in _SPLIT_RE.split(text) if p]


def symbol_font(font):
    """Font per ♭ e ♯ da affiancare a `font`, o None se FreeSerif non c'e'."""
    try:
        from .MusicalSymbolDialog import get_smp_faces
        if _FACE not in get_smp_faces():
            return None
        f = wx.Font(font)
        f.SetStyle(wx.FONTSTYLE_NORMAL)
        f.SetUnderlined(False)
        return f if f.SetFaceName(_FACE) and f.IsOk() else None
    except Exception:
        return None


def ascent(dc, font):
    """Altezza sopra la linea di base. Lascia sul DC il font `font`."""
    dc.SetFont(font)
    _w, h, desc, _l = dc.GetFullTextExtent('Mg')
    return h - desc


def symbol_dy(dc, symbol, font, sym):
    """Spostamento in basso di ♭/♯ (font `sym`) accanto a lettere in `font`."""
    a = ascent(dc, font)
    dy = a - ascent(dc, sym)
    if symbol[0] == SHARP:
        dy -= int(round(a * SHARP_RAISE))
    return dy


def _runs(dc, text):
    """[(pezzo, font, larghezza, dy)] col font corrente del DC, o None se il
    testo va scritto normalmente."""
    if not has_symbols(text) or getattr(dc, 'own_accidentals', False):
        return None
    font = dc.GetFont()
    sym = symbol_font(font)
    if sym is None:
        return None
    out = []
    for s, is_sym in split_symbols(text):
        f = sym if is_sym else font
        dy = symbol_dy(dc, s, font, sym) if is_sym else 0
        dc.SetFont(f)
        out.append((s, f, dc.GetTextExtent(s)[0], dy))
    dc.SetFont(font)
    return out


def text_extent(dc, text):
    """Come dc.GetTextExtent, coi simboli misurati nel loro font."""
    runs = _runs(dc, text)
    if runs is None:
        return dc.GetTextExtent(text)
    return sum(r[2] for r in runs), dc.GetTextExtent('Mg')[1]


def draw_text(dc, text, x, y):
    """Come dc.DrawText, coi simboli scritti nel loro font."""
    runs = _runs(dc, text)
    if runs is None:
        dc.DrawText(text, x, y)
        return
    font = dc.GetFont()
    for s, f, w, dy in runs:
        dc.SetFont(f)
        dc.DrawText(s, x, y + dy)
        x += w
    dc.SetFont(font)
