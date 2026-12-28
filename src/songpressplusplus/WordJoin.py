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
# Accordi (e '_' gia' messi) in mezzo a una parola: Re__[SOL-]___[FA]sta
_INSIDE_RE = re.compile(
    r'(?<=' + _L + r')(?=_*\[)(?:_|' + _CHORD + r')+(?=' + _L + r')')

# Sillabe scritte staccate: tra due lettere solo accordi, spazi, '-' e '_'
# (Re - [SOL-] - [FA]sta)
_SPACED_RE = re.compile(
    r'(?<=' + _L + r')(?:' + _CHORD + r'|[ \t_-])+(?=' + _L + r')')
_CHORD_RE = re.compile(_CHORD)
# '-' ripetuto, con o senza accordi in mezzo: di certo divide in sillabe
_HYPHENS_RE = re.compile(r'-[ \t]*(?:' + _CHORD + r'[ \t]*)+-|-[ \t]+-')
# Un accordo isolato tra spazi e poi uno attaccato alla sillaba che segue
_ISOLATED_RE = re.compile(
    r'[ \t](?:' + _CHORD + r')+[ \t]+(?:' + _CHORD + r')+\Z')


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


def _song_words(lines):
    """Le parole intere cantate nel brano, in minuscolo."""
    text = '\n'.join(l for l in lines if not l.lstrip().startswith('#'))
    text = _CHORD_RE.sub('', _PROTECTED_RE.sub(' ', text)).replace('_', '')
    return {w.lower() for w in re.findall(_L + r'+', text)}


def _close_syllables(line, words):
    """Toglie spazi e '-' tra le sillabe di una stessa parola.

    'Re - [SOL-] - [FA]sta' diventa 'Re[SOL-][FA]sta'. Un '-' solo puo' essere
    punteggiatura e uno spazio puo' dividere due parole: in quei casi si unisce
    solo se la parola intera compare gia' altrove nel brano (words).
    """
    def close(part):
        def repl(m):
            span = m.group(0)
            chords = u''.join(_CHORD_RE.findall(span))
            bare = _CHORD_RE.sub('', span)
            if not chords or not bare.strip('_'):
                return span    # niente accordi, oppure sillabe gia' attaccate
            left = re.search(_L + r'+\Z',
                             _CHORD_RE.sub('', part[:m.start()])).group(0)
            right = re.match(_L + r'+',
                             _CHORD_RE.sub('', part[m.end():])).group(0)
            if right[0].isupper() and not left.isupper():
                return span    # maiuscola: comincia un'altra parola
            if not _HYPHENS_RE.search(span):
                if (left + right).lower() not in words:
                    return span
                if '-' not in bare and not _ISOLATED_RE.search(span):
                    return span
            return chords
        return _SPACED_RE.sub(repl, part)

    parts = re.split(r'(\{[^}]*\})', line)
    parts[::2] = [close(p) for p in parts[::2]]
    return u''.join(parts)


def _strip_joins(line):
    """Toglie gli '_' tra gli accordi in mezzo a una parola."""
    return _INSIDE_RE.sub(lambda m: u''.join(_CHORD_RE.findall(m.group(0))), line)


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
    Le sillabe scritte staccate (Re - [SOL-] - [FA]sta) vengono riavvicinate.
    """
    source = text.split('\n')
    if last is None:
        last = len(source) - 1
    selected = range(max(0, first), min(last, len(source) - 1) + 1)
    work = list(source)
    for i in selected:
        if not work[i].lstrip().startswith('#'):
            work[i] = _strip_joins(work[i])
    words = _song_words(work)
    for i in selected:
        if not work[i].lstrip().startswith('#'):
            work[i] = _close_syllables(work[i], words)
            # Tra due accordi di fila serve un '_' su cui allungare la parola:
            # messi tutti prima del primo, lo sposterebbero e il vuoto
            # davanti alla sillaba successiva resterebbe
            work[i] = _INSIDE_RE.sub(
                lambda m: m.group(0).replace('][', ']_['), work[i])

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
            # accordi nascosti in questa strofa: niente '_'
            result[i] = _strip_joins(line)
            continue
        if len(drawn) != len(starts):
            continue           # corrispondenza incerta: riga invariata
        inside = {m.start() + c.start() for m in _INSIDE_RE.finditer(line)
                  for c in _CHORD_RE.finditer(m.group(0))}
        inserts = []
        for pos, (sl, k) in zip(starts, drawn):
            if pos not in inside:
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
