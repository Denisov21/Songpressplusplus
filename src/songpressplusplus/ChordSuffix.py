# -*- coding: utf-8 -*-
###############################################################
# Name:             ChordSuffix.py
# Purpose:     Split a chord name into full-size and superscript parts
# Author:         Denisov21
# Copyright: Denisov21
# License:     GNU GPL v2
###############################################################
"""Suffisso degli accordi in apice (DO7 -> DO + 7 piccolo in alto).

Vale solo per il disegno: il testo dell'accordo nel brano non cambia.
In apice va TUTTO il suffisso (7, 7+, maj7, sus4, add9, 7(b9), dim...).
Restano a grandezza intera la fondamentale con la sua alterazione (FA#, SIb),
il minore (-, m, min) e il basso (/SOL).
"""
import re

_ROOT = (
    u'(?:'
    u'(?i:(?:sol|d[oó]|r[eé]|mi|f[aá]|l[aá]|si)\u0301?)[#bB♯♭]?'     # italiana/francese/portoghese
    u'|[#b♯♭]?(?:VII|VI|IV|V|III|II|I|vii|vi|iv|v|iii|ii|i)'  # gradi romani
    u'|[#b♯♭]?[1-7]'                                          # Nashville
    u'|[A-Ha-h](?:is|es|s|[#b♯♭])?'                          # inglese/tedesca
    u')'
)
# 'm' di maj non e' minore; 'M' maiuscola e' maggiore, quindi suffisso
_MINOR = u'(?:-|min|mi|m(?!aj))?'
_ITEM = (
    u'(?:(?i:maj|min|dim|aug|sus|add|omit|alt|dom|no)'
    u'|1[13]|[2-9]|[Mm#b♯♭+\\-°ºoøØΔ(),.])'
)
# 6/9: la barra seguita da una cifra fa parte del suffisso...
_SUFFIX = u'%s+(?:/%s+)*' % (_ITEM, _ITEM)
# ...mentre /SOL (o /3 dopo un grado Nashville) e' il basso
_BASS = u'/%s' % _ROOT

_CHORD_RE = re.compile(
    u'^(?P<head>\\(?%s%s)(?P<sup>%s)?(?P<bass>%s)?(?P<tail>[)*]*[\\^v]?)$'
    % (_ROOT, _MINOR, _SUFFIX, _BASS))
_NASHVILLE_BASS_RE = re.compile(
    u'^(?P<head>[#b♯♭]?[1-7]%s)(?P<sup>%s+)?(?P<bass>/[#b♯♭]?[1-7])(?P<tail>)$'
    % (_MINOR, _ITEM))


def _split_one(name):
    m = _NASHVILLE_BASS_RE.match(name) or _CHORD_RE.match(name)
    if not m or not m.group('sup'):
        return [(name, False)]
    sup, tail = m.group('sup'), m.group('tail')
    # «(DO7)»: la parentesi che chiude l'intero accordo non e' suffisso
    while sup.endswith(')') and sup.count(')') > sup.count('('):
        sup, tail = sup[:-1], ')' + tail
    if not sup:
        return [(name, False)]
    out = [(m.group('head'), False), (sup, True)]
    rest = (m.group('bass') or u'') + tail
    if rest:
        out.append((rest, False))
    return out


def split_suffix(text):
    """'DO7/SOL' -> [('DO', False), ('7', True), ('/SOL', False)].

    Accetta anche piu' accordi separati da spazi (celle delle griglie). Cio'
    che non e' riconosciuto come accordo resta intatto. La concatenazione dei
    pezzi restituisce sempre il testo di partenza."""
    out = []
    for piece in re.split(u'(\\s+)', text or u''):
        if not piece:
            continue
        for run, sup in ([(piece, False)] if piece.isspace() else _split_one(piece)):
            if out and out[-1][1] == sup:
                out[-1] = (out[-1][0] + run, sup)
            else:
                out.append((run, sup))
    return out
