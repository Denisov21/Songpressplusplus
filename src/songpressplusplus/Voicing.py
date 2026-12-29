###############################################################
# Name:         Voicing.py
# Purpose:      Direttiva {voicing: ...}: note dell'accordo (rivolto /
#               disposizione) scritte sopra l'accordo, come {beats_time}.
# Author:       Denisov21
# Created:      2026
# Copyright:    Modifications © 2026 Denisov21
# License:      GNU GPL v2
###############################################################
#
# Sintassi (posizionale, una voce per accordo della riga SUCCESSIVA):
#
#     {voicing: DO-MI-SOL  MI-SOL-DO  -  SOL-DO-MI}
#     [DO]  [DO]  [FA]  [DO]
#
#   - le note di una voce si separano con '-' (o ',')
#   - una voce formata dal solo '-' (o '_' / '.') = nessuna scritta
#     su quell'accordo
#   - colore del testo (facoltativo): {voicing: colour=C85A00 DO-MI-SOL ...}
#     (esadecimale con o senza '#', oppure un nome come 'red'); senza
#     l'opzione vale il colore predefinito
#   - dimensione del testo (facoltativa): {voicing: size=small|medium|large ...}
#     (medium e' la predefinita e non si scrive)
#   - una voce tra parentesi tonde, (DO-MI-SOL), viene mostrata tra
#     parentesi quadre [DO MI SOL]: separa bene le note di accordi vicini.
#     (Le quadre non si possono usare nel file: dentro una direttiva
#     verrebbero scambiate per accordi.)
#   - sopra ogni accordo compare la sequenza di note, solo testo
#
# Questo modulo contiene TUTTA la logica della direttiva, senza dipendere da
# wx (tranne le funzioni di disegno, che usano solo l'API di un DC):
#   - parse_voicing / format_voicing / validate_voicing
#   - parse_chord / chord_notes / build_entry : dall'accordo alle note
#     (fondamentale, 1° rivolto, 2° rivolto, 3° rivolto) per la finestra
#   - chords_in_line : accordi [..] di una riga dell'editor
#   - voicing_html : frammento HTML per l'esportazione
#   - voicing_text / voicing_extent / draw_voicing : per SongDecorator
###############################################################

import re

# ── Nomi delle note ───────────────────────────────────────────────────────────
_IT_SHARP = ['DO', 'DO#', 'RE', 'RE#', 'MI', 'FA', 'FA#', 'SOL', 'SOL#', 'LA', 'LA#', 'SI']
_IT_FLAT  = ['DO', 'REb', 'RE', 'MIb', 'MI', 'FA', 'SOLb', 'SOL', 'LAb', 'LA', 'SIb', 'SI']
_EN_SHARP = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
_EN_FLAT  = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B']

_IT_BASE = {'do': 0, 're': 2, 'mi': 4, 'fa': 5, 'sol': 7, 'la': 9, 'si': 11}
_EN_BASE = {'c': 0, 'd': 2, 'e': 4, 'f': 5, 'g': 7, 'a': 9, 'b': 11}

# Radice: i nomi italiani prima dei singoli caratteri inglesi ("Do" non e' "D"+"o")
_ROOT_RE = re.compile(r'^(sol|do|re|mi|fa|la|si|[a-g])([#b♯♭]?)', re.IGNORECASE)
# Una nota sola, per validare le voci scritte a mano
_NOTE_RE = re.compile(r'^(?:sol|do|re|mi|fa|la|si|[a-g])[#b♯♭]?$', re.IGNORECASE)

# Separatori tra le note di una voce, e voce "vuota"
_NOTE_SEP_RE = re.compile(r'[-,]')
_EMPTY_TOKENS = ('-', '_', '.')

DEFAULT_COLOUR = '#C85A00'
_HEX_RE = re.compile(r'^#?([0-9a-fA-F]{6})$')
_NAME_RE = re.compile(r'^[A-Za-z]{3,20}$')


def normalize_colour(text):
    """'#RRGGBB' (maiuscolo) da 'C85A00' / '#c85a00'; un nome ('red') in
    minuscolo; None se non e' un colore riconoscibile."""
    t = (text or '').strip()
    m = _HEX_RE.match(t)
    if m:
        return '#' + m.group(1).upper()
    if _NAME_RE.match(t):
        return t.lower()
    return None


# Dimensione del testo, in % del font dell'accordo. 'medium' = quella
# predefinita del programma (SongDecorator.voicingSizePct, 70 se non cambiata).
SIZES = {'small': 55, 'large': 90}
SIZE_NAMES = ('small', 'medium', 'large')
DEFAULT_SIZE = 'medium'


def normalize_size(text):
    """'small' / 'medium' / 'large' da un testo (qualunque maiuscolo), o None."""
    t = (text or '').strip().lower()
    return t if t in SIZE_NAMES else None


def size_pct(notes, default=70):
    """Dimensione in % per le `notes` (small/large fissi, altrimenti `default`)."""
    return SIZES.get(getattr(notes, 'size', None), default)


class Notes(list):
    """Note di un accordo (lista di testi).
    boxed=True: da mostrare tra [ ];  colour: colore del testo (None = predefinito);
    size: 'small' | 'medium' | 'large' (None = predefinita)."""
    boxed = False
    colour = None
    size = None


# Rivolti proposti dalla finestra (indice = quante note si spostano in cima)
INVERSION_LABELS = ['Root position', '1st inversion', '2nd inversion', '3rd inversion']


def _split_root(text):
    """('sol', '#') + resto, oppure None se `text` non inizia con una nota."""
    m = _ROOT_RE.match(text or '')
    if not m:
        return None
    name, acc = m.group(1), m.group(2).replace('B', 'b')
    return name, acc, text[m.end():]


def _semitone(name, acc):
    low = name.lower()
    base = _IT_BASE.get(low)
    if base is None:
        base = _EN_BASE[low]
    if acc in ('#', '♯'):
        base += 1
    elif acc in ('b', '♭'):
        base -= 1
    return base % 12


def _is_italian(name):
    return name.lower() in _IT_BASE


def note_to_semitone(text):
    """Semitono 0-11 (Do=0) di una nota scritta (IT o EN), None se non valida."""
    if not _NOTE_RE.match((text or '').strip()):
        return None
    name, acc, _rest = _split_root(text.strip())
    return _semitone(name, acc)


# ── Dall'accordo alle note ────────────────────────────────────────────────────
class ParsedChord(object):
    """Accordo scomposto: radice, intervalli, basso (slash chord), notazione."""

    def __init__(self, root, intervals, bass, italian, upper, flats):
        self.root = root              # semitono della fondamentale
        self.intervals = intervals    # semitoni sopra la fondamentale, in ordine
        self.bass = bass              # semitono del basso (DO/MI) o None
        self.italian = italian        # True = nomi italiani, False = inglesi
        self.upper = upper            # True = DO, SOL; False = Do, Sol
        self.flats = flats            # True = nomi con i bemolli (SIb)

    def semitones(self):
        return [(self.root + i) % 12 for i in self.intervals]


def parse_chord(text):
    """Scompone un nome di accordo (senza frecce), es. 'DO', 'MI-', 'Lam7',
    'Sol7', 'Reb', 'F#m', 'Do/Mi'. Ritorna ParsedChord, None se non riconosciuto.

    Qualita' riconosciute: maggiore, minore ('m', 'min', '-'), diminuita
    ('dim', '°'), aumentata ('aug', '+'), sus2/sus4, 6, 7, maj7/M7, m7, dim7.
    Le estensioni oltre la settima (9, 11, 13, add9) non aggiungono note."""
    text = (text or '').strip()
    sp = _split_root(text)
    if not sp:
        return None
    name, acc, rest = sp
    root = _semitone(name, acc)
    upper = name.isupper() or not _is_italian(name)

    bass = None
    if '/' in rest:
        rest, _sep, bass_txt = rest.partition('/')
        bsp = _split_root(bass_txt.strip())
        if bsp and not bsp[2]:
            bass = _semitone(bsp[0], bsp[1])

    r = rest.strip()
    low = r.lower()
    minor = dim = aug = False
    sus = None
    if low.startswith('maj') or r[:1] == 'M':
        pass                                   # maggiore (maj7 / M7 sotto)
    elif low.startswith('min'):
        minor, r, low = True, r[3:], low[3:]
    elif low.startswith('dim'):
        dim, r, low = True, r[3:], low[3:]
    elif low.startswith('aug'):
        aug, r, low = True, r[3:], low[3:]
    elif low.startswith('sus'):
        pass
    elif r[:1] in ('m', '-'):
        minor, r, low = True, r[1:], low[1:]
    elif r[:1] in ('°', 'o'):
        dim, r, low = True, r[1:], low[1:]
    elif r[:1] == '+':
        aug, r, low = True, r[1:], low[1:]

    if 'sus2' in low:
        sus = 2
    elif 'sus' in low:
        sus = 4

    third = 3 if (minor or dim) else 4
    if sus == 2:
        third = 2
    elif sus == 4:
        third = 5
    fifth = 6 if dim else (8 if aug else 7)
    intervals = [0, third, fifth]

    if 'maj7' in low or r.startswith('M7') or '7+' in low:
        intervals.append(11)
    elif '7' in low or '9' in low or '11' in low or '13' in low:
        intervals.append(9 if dim else 10)
    elif '6' in low:
        intervals.append(9)

    flats = acc in ('b', '♭') or (
        (root == 5 and not minor)
        or (minor and root in (0, 2, 3, 5, 7, 10)))
    return ParsedChord(root, intervals, bass, _is_italian(name), upper, flats)


def chord_notes(chord):
    """Semitoni dell'accordo in posizione fondamentale (lista, senza doppioni)."""
    pc = parse_chord(chord) if isinstance(chord, str) else chord
    if pc is None:
        return None
    out = []
    for s in pc.semitones():
        if s not in out:
            out.append(s)
    return out


def max_inversion(chord):
    """Quanti rivolti ha l'accordo (2 per le triadi, 3 per le settime); None
    se l'accordo non e' riconosciuto."""
    notes = chord_notes(chord)
    return None if notes is None else len(notes) - 1


def _case(name, pc):
    """DO / Do secondo il maiuscolo dell'accordo (l'alterazione resta # o b)."""
    if not pc.italian or pc.upper:
        return name
    m = re.match(r'^([A-Za-z]+)([#b]?)$', name)
    return m.group(1).capitalize() + m.group(2) if m else name


def build_entry(chord, inversion=0):
    """Lista di note (testo) dell'accordo nel rivolto richiesto.

    inversion: 0 = fondamentale, 1 = primo rivolto, ... Il valore viene
    limitato al massimo possibile per l'accordo. Con un accordo col basso
    (DO/MI) il rivolto di default parte dal basso. None se l'accordo non
    e' riconosciuto."""
    pc = parse_chord(chord)
    if pc is None:
        return None
    notes = chord_notes(pc)
    if inversion in (None, 0) and pc.bass is not None:
        if pc.bass in notes:
            inversion = notes.index(pc.bass)
        else:
            notes = [pc.bass] + notes     # basso estraneo: in testa
            inversion = 0
    inversion = max(0, min(int(inversion or 0), len(notes) - 1))
    ordered = notes[inversion:] + notes[:inversion]
    names = []
    for s in ordered:
        n = (_IT_FLAT if pc.flats else _IT_SHARP)[s] if pc.italian \
            else (_EN_FLAT if pc.flats else _EN_SHARP)[s]
        names.append(_case(n, pc))
    return names


def build_directive(chords, inversions, boxed=False, colour=None, size=None):
    """Direttiva {voicing: ...} per `chords` con i rivolti `inversions`
    (None = nessuna scritta su quell'accordo). boxed=True: note tra [ ].
    Ritorna None se nessun accordo ha una scritta."""
    entries = []
    for ch, inv in zip(chords, inversions):
        e = None if inv is None else build_entry(ch, inv)
        if e:
            e = Notes(e)
            e.boxed = boxed
        entries.append(e)
    if not any(entries):
        return None
    return u"{voicing: %s}" % format_voicing(entries, colour, size)


# ── Lettura / scrittura del valore ───────────────────────────────────────────
def parse_voicing(value):
    """Valore di {voicing: ...} -> lista con una voce per accordo:
    lista di note (testo) oppure None (= nessuna scritta). Le note non valide
    si scartano; una voce che resta senza note diventa None."""
    out = []
    colour = None
    size = None
    for token in (value or '').strip().split():
        if '=' in token:                       # opzione: colour=... / size=...
            key, _sep, val = token.partition('=')
            if key.strip().lower() in ('colour', 'color'):
                colour = normalize_colour(val)
            elif key.strip().lower() == 'size':
                size = normalize_size(val)
            continue
        boxed = False
        if len(token) >= 2 and token[0] == '(' and token[-1] == ')':
            boxed, token = True, token[1:-1]
        if token in _EMPTY_TOKENS or not token:
            out.append(None)
            continue
        notes = Notes(n for n in _NOTE_SEP_RE.split(token) if _NOTE_RE.match(n))
        if notes:
            notes.boxed = boxed
            out.append(notes)
        else:
            out.append(None)
    for e in out:
        if e:
            if colour:
                e.colour = colour
            if size:
                e.size = size
    return out


def format_voicing(entries, colour=None, size=None):
    """Inverso di parse_voicing: 'DO-MI-SOL  -  SOL-DO-MI'. Con `colour`
    (diverso dal predefinito) il valore comincia con 'colour=RRGGBB'."""
    parts = []
    c = normalize_colour(colour) if colour else None
    if c and c != DEFAULT_COLOUR:
        parts.append(u"colour=%s" % c.lstrip('#'))
    sz = normalize_size(size) if size else None
    if sz and sz != DEFAULT_SIZE:
        parts.append(u"size=%s" % sz)
    for e in entries:
        if not e:
            parts.append(u"-")
        elif getattr(e, 'boxed', False):
            parts.append(u"(%s)" % u"-".join(e))
        else:
            parts.append(u"-".join(e))
    return u"  ".join(parts)


def validate_voicing(value):
    """Messaggi di errore (lista di stringhe) per il valore di {voicing: ...}."""
    problems = []
    for token in (value or '').strip().split():
        if '=' in token:
            key, _sep, val = token.partition('=')
            k = key.strip().lower()
            if k in ('colour', 'color'):
                ok = normalize_colour(val) is not None
            elif k == 'size':
                ok = normalize_size(val) is not None
            else:
                ok = False
            if not ok:
                problems.append(token)
            continue
        if token.startswith('(') != token.endswith(')'):
            problems.append(token)          # parentesi non chiusa / non aperta
            continue
        if token.startswith('(') and len(token) >= 2:
            token = token[1:-1]
        if token in _EMPTY_TOKENS or not token:
            continue
        for n in _NOTE_SEP_RE.split(token):
            if not _NOTE_RE.match(n):
                problems.append(n if n else token)
    return problems


def voicing_text(notes):
    """Scritta da mostrare sopra l'accordo: 'DO MI SOL', oppure '[DO MI SOL]'
    se le note sono marcate "boxed"."""
    if not notes:
        return u""
    from .Accidentals import chord_text
    text = chord_text(u" ".join(notes))
    return u"[%s]" % text if getattr(notes, 'boxed', False) else text


# ── Accordi di una riga dell'editor ──────────────────────────────────────────
_BRACKET_CHORD_RE = re.compile(r'(?<!\[)\[(?!\[)([^\]]+)\]')


def chords_in_line(line):
    """Accordi tra parentesi quadre di una riga ('[DO] testo [SOL]' ->
    ['DO', 'SOL']), senza la freccia di direzione finale (^ / v)."""
    try:
        from .ChordArrow import split_arrow
    except Exception:                         # uso fuori dal programma (test)
        split_arrow = lambda s: (s, '')
    out = []
    for m in _BRACKET_CHORD_RE.finditer(line or ''):
        out.append(split_arrow(m.group(1).strip())[0])
    return out


# ── Esportazione HTML ────────────────────────────────────────────────────────
def voicing_html(notes, colour='#C85A00', size_default=70, bold=False):
    """<span> da mettere sopra l'accordo (stesso schema dei battiti)."""
    if not notes:
        return ''
    from xml.sax.saxutils import escape
    colour = getattr(notes, 'colour', None) or colour
    style = 'color:%s;font-size:%d%%;font-weight:%s' % (
        colour or '#C85A00', int(size_pct(notes, size_default or 70)), 'bold' if bold else 'normal')
    return '<span class="voic" style="%s">%s</span>' % (
        style, escape(voicing_text(notes)))


# ── Disegno su un DC (usato da SongDecorator) ────────────────────────────────
def voicing_extent(dc, notes, font):
    """(larghezza, altezza) della scritta, in pixel del DC."""
    old = dc.GetFont()
    dc.SetFont(font)
    from .Accidentals import text_extent
    w, h = text_extent(dc, voicing_text(notes))
    if old is not None:
        dc.SetFont(old)
    return w, h


def draw_voicing(dc, notes, x, y, font, colour, width=None, align='left'):
    """Disegna la scritta con l'angolo alto-sinistro in (x, y).

    width/align permettono di centrare o allineare a destra la scritta sulla
    larghezza dell'accordo. Ritorna (larghezza, altezza) usati."""
    if not notes:
        return 0, 0
    text = voicing_text(notes)
    dc.SetFont(font)
    dc.SetTextForeground(colour)
    from .Accidentals import text_extent, draw_text
    w, h = text_extent(dc, text)
    if width is not None:
        if align == 'center':
            x += (width - w) / 2.0
        elif align == 'right':
            x += width - w
    draw_text(dc, text, int(round(x)), int(round(y)))
    return w, h
