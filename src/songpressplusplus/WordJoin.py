###############################################################
# Name:        WordJoin.py
# Purpose:     Join with '_' the words pushed apart by wide chords
# Author:      Denisov21
# Copyright:   © 2026 Denisov21
# License:     GNU GPL v2
##############################################################
"""Il numero di '_' non si puo' indovinare contando le lettere: dipende dai
font, dagli accordi consecutivi, dalle note ({voicing:}), dalle frecce e dalle
direttive di stile. Il brano viene quindi impaginato con lo stesso motore della
pagina e per ogni parola spezzata si misura il vuoto reale da riempire."""

import copy
import re

import wx

from .Renderer import Renderer
from .SongBoxes import SongText
from .SongDecorator import SongDecorator
from .SongFormat import SongFormat

_L = r'[^\W\d_]'                          # una lettera
_CHORD = r'(?<!\[)\[(?!\[)[^\[\]]*\]'     # un accordo, non [[testo]]
_TOKEN_RE = re.compile(r'(\{[^}]*\})|(' + _CHORD + r')')
_OLD_RE = re.compile(r'(?<=' + _L + r')_+(?=(?:' + _CHORD + r')+' + _L + r')')
_AFTER_RE = re.compile(r'(?:' + _CHORD + r')+' + _L)


# Parti da non toccare: i blocchi tab (fatti di '-') e le direttive, i cui
# nomi contengono '_' ({beats_time:}, {start_of_chorus}, {column_break}, ...)
_PROTECTED_RE = re.compile(
    r'(\{\s*(?:start_of_tab|sot)\b[^{}\n]*\}.*?(?:\{\s*(?:end_of_tab|eot)\s*\}|\Z)'
    r'|\{[^{}\n]*\})', re.IGNORECASE | re.DOTALL)


def remove_from_text(text, char):
    """Toglie char dal testo, lasciando intatte direttive e blocchi tab."""
    parts = _PROTECTED_RE.split(text)
    parts[::2] = [p.replace(char, u'') for p in parts[::2]]
    return u''.join(parts)


def _chords(line):
    """Posizioni di inizio degli accordi della riga (fuori dalle direttive)."""
    return [m.start() for m in _TOKEN_RE.finditer(line) if m.group(2)]


class _Collector(SongDecorator):
    """Impagina senza disegnare altro: conserva il brano per leggerne i box."""

    def Draw(self, s, dc):
        self.collected = s
        return SongDecorator.Draw(self, s, dc)


def _layout(text, song_format, notations, decorator, show_voicing):
    """Impagina il brano e restituisce {numero riga: [SongLine, ...]}."""
    fmt = SongFormat(song_format)
    # Con gli accordi nascosti del tutto si ragiona come se fossero visibili
    fmt.showChords = getattr(song_format, 'showChords', 2) or 2
    collector = _Collector()
    if decorator is not None:
        for name in ('showVoicing', 'showDurationBeats', 'smp_via_bitmap'):
            if hasattr(decorator, name):
                setattr(collector, name, copy.copy(getattr(decorator, name)))
    # Note nascoste nella pagina: non devono allargare gli accordi
    if not show_voicing:
        collector.showVoicing = False
    bitmap = wx.Bitmap(16, 16)
    dc = wx.MemoryDC(bitmap)
    Renderer(fmt, collector, notations).Render(text, dc)
    lines = {}
    for block in collector.collected.boxes:
        if getattr(block, 'is_tab', False) or getattr(block, 'is_grid', False):
            continue
        for line in getattr(block, 'boxes', []):
            number = getattr(line, 'src_line', None)
            if number is not None:
                lines.setdefault(number, []).append(line)
    return lines, dc, bitmap


def _underscores(dc, box, gap):
    """Quanti '_' servono dopo il testo di box per coprire gap pixel."""
    dc.SetFont(box.font)
    base = dc.GetTextExtent(box.text)[0]
    n = 1
    while n < 60 and dc.GetTextExtent(box.text + u'_' * n)[0] - base < gap:
        n += 1
    return n


def join_split_words(text, song_format, notations, decorator=None,
                     first=0, last=None, show_voicing=True):
    """Restituisce text con gli '_' ricalcolati nelle righe first..last.

    Gli '_' gia' presenti davanti a un accordo in mezzo a una parola vengono
    tolti e rimessi nel numero giusto, quindi l'operazione si puo' ripetere.
    """
    source = text.split('\n')
    if last is None:
        last = len(source) - 1
    selected = range(max(0, first), min(last, len(source) - 1) + 1)
    work = list(source)
    for i in selected:
        if not work[i].lstrip().startswith('#'):
            work[i] = _OLD_RE.sub('', work[i])

    lines, dc, _bitmap = _layout('\n'.join(work), song_format, notations,
                                 decorator, show_voicing)
    result = list(source)
    for i in selected:
        line = work[i]
        starts = _chords(line)
        if not starts or i not in lines:
            continue
        # (SongLine, indice del box) di ogni accordo disegnato, in ordine
        drawn = [(sl, k) for sl in lines[i] for k, b in enumerate(sl.boxes)
                 if b.type == SongText.chord]
        if not drawn:
            result[i] = line   # accordi nascosti in questa strofa: niente '_'
            continue
        if len(drawn) != len(starts):
            continue           # corrispondenza incerta: riga invariata
        inserts = []
        for pos, (sl, k) in zip(starts, drawn):
            if not (pos and re.match(_L, line[pos - 1])
                    and _AFTER_RE.match(line, pos)):
                continue       # non e' in mezzo a una parola
            before = sl.boxes[k - 1] if k else None
            after = next((b for b in sl.boxes[k + 1:]
                          if b.type != SongText.chord), None)
            if before is None or after is None or before.type == SongText.chord:
                continue
            gap = after.x - (before.x + before.GetTotalWidth())
            dc.SetFont(before.font)
            if gap > dc.GetTextExtent(u' ')[0] / 2:
                inserts.append((pos, _underscores(dc, before, gap)))
        for pos, n in reversed(inserts):
            line = line[:pos] + u'_' * n + line[pos:]
        result[i] = line
    return '\n'.join(result)
