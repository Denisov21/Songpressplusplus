###############################################################
# Name:         ChordProDirectiveHelp.py
# Purpose:      Short descriptions of ChordPro / Songpress++ directives,
#               shown as a tooltip next to the editor intellisense popup.
# Author:       Denisov21
# Created:      2026
# Copyright:    Modifications © 2026 Denisov21
# License:      GNU GPL v2
###############################################################
#
# To add a description: add an entry to _HELP (English text, it is
# translated at display time through wx.GetTranslation).
# Aliases (t, st, c, ...) point to their canonical directive.

import re

import wx

# alias -> canonical directive
_ALIASES = {
    't': 'title', 'st': 'subtitle', 'c': 'comment', 'ci': 'comment_italic',
    'cb': 'comment_box', 'np': 'new_page',
    'soc': 'start_of_chorus', 'eoc': 'end_of_chorus',
    'sov': 'start_of_verse', 'eov': 'end_of_verse',
    'sob': 'start_of_bridge', 'eob': 'end_of_bridge',
    'sot': 'start_of_tab', 'eot': 'end_of_tab',
    'sop': 'start_of_part', 'eop': 'end_of_part',
    'sog': 'start_of_grid', 'grid': 'start_of_grid', 'eog': 'end_of_grid',
    'colb': 'column_break', 'r': 'row',
    'textcolor': 'textcolour', 'chordcolor': 'chordcolour',
}

# directive -> (description, example or '')
_HELP = {
    # ── Metadata ─────────────────────────────────────────────────────────
    'title':      ("Song title.", ""),
    'subtitle':   ("Subtitle, shown under the title.", ""),
    'artist':     ("Artist or performer.", ""),
    'composer':   ("Composer of the music.", ""),
    'lyricist':   ("Author of the lyrics.", ""),
    'copyright':  ("Copyright notice.", ""),
    'album':      ("Album the song belongs to.", ""),
    'year':       ("Year of publication.", ""),
    'key':        ("Musical key of the song.", ""),
    'keysig':     ("Draws the key signature on a staff: number "
                   "of sharps (3#) or flats (2b), from 0 to 7.",
                   "{keysig: 3#}"),
    'time':       ("Time signature.", ""),
    'tempo':      ("Tempo in beats per minute.", ""),
    'capo':       ("Capo position (fret number).", ""),
    'duration':   ("Duration of the song.", "{duration: 3:40}"),
    'sorttitle':  ("Title used for sorting in indexes.", ""),
    'meta':       ("Custom metadata: name followed by its value.", "{meta: label value}"),
    'arranger':   ("Arranger of the song.", ""),
    'beats_time': ("Duration in beats of each chord on the line below, as "
                   "Chord=beats. Shown above the chords in the preview.",
                   "{beats_time: @C@=4 @G@=2 @Am@=2 @F@=4}"),
    'voicing':    ("Notes of each chord on the line below (inversion), written "
                   "above the chords in small text. One entry per chord; '-' = no "
                   "label; (Do-Mi-Sol) = shown in brackets.",
                   "{voicing: @C@-@E@-@G@ @E@-@G@-@C@}"),
    'keywords':   ("Keywords for searching.", ""),
    'topic':      ("Topic of the song.", ""),
    'collection': ("Collection or songbook the song belongs to.", ""),
    'language':   ("Language of the lyrics.", ""),
    'tempo_label': ("Tempo marking in words (e.g. Allegro).", ""),
    'ccli':       ("CCLI licence number of the song. Stored only, not displayed (Songpress++).", ""),
    'pagetype':   ("Page type (ChordPro 6). Accepted for compatibility, not rendered.", ""),
    'columns':    ("Number of columns (ChordPro 6). Accepted for compatibility, "
                   "not rendered.", ""),
    'transpose':  ("Transposition in semitones (ChordPro 6). Accepted for "
                   "compatibility, ignored.", ""),
    'watermark':  ("Watermark of this song (diagonal text behind the lyrics), "
                   "written by File > Watermark.",
                   "{watermark: text=DRAFT; opacity=12; ...}"),
    'tempo_m':    ("Tempo variant (Songpress++).", ""),
    'tempo_mp':   ("Tempo variant (Songpress++).", ""),
    'tempo_s':    ("Tempo variant (Songpress++).", ""),
    'tempo_sp':   ("Tempo variant (Songpress++).", ""),
    'tempo_c':    ("Tempo variant (Songpress++).", ""),
    'tempo_cp':   ("Tempo variant (Songpress++).", ""),
    # ── Structure ────────────────────────────────────────────────────────
    'start_of_chorus': ("Begins a chorus.", ""),
    'end_of_chorus':   ("Ends the chorus.", ""),
    'start_of_verse':  ("Begins a verse.", ""),
    'end_of_verse':    ("Ends the verse.", ""),
    'start_chorus':    ("Begins a chorus, with an optional label (Songpress++ form).",
                        "{start_chorus: Label}"),
    'end_chorus':      ("Ends the chorus.", ""),
    'start_bridge':    ("Begins a bridge, with an optional label (without a label it has no label and no number).",
                        "{start_bridge: Label}"),
    'end_bridge':      ("Ends the bridge.", ""),
    'verse':           ("Opens a verse with a custom label.", "{verse: 1}"),
    'start_of_bridge': ("Begins a bridge.", ""),
    'end_of_bridge':   ("Ends the bridge.", ""),
    'start_of_tab':    ("Begins a tablature block (monospaced).", ""),
    'end_of_tab':      ("Ends the tablature block.", ""),
    'start_of_grid':   ("Begins a chord grid.", ""),
    'end_of_grid':     ("Ends the chord grid.", ""),
    'new_page':        ("Forces a page break.", ""),
    'column_break':    ("Forces a column break.", ""),
    'new_song':        ("Starts a new song in the same file.", ""),
    'start_of_part':   ("Begins a generic part (Songpress++).", ""),
    'end_of_part':     ("Ends the part.", ""),
    'start_verse':     ("Begins an unnumbered verse, with an optional label.", ""),
    'end_verse':       ("Ends the verse.", ""),
    'start_verse_num': ("Begins a numbered verse (Songpress++).", ""),
    'end_verse_num':   ("Ends the numbered verse.", ""),
    'start_chord':     ("Begins an intro chord block, with an optional label "
                        "(default: Intro).", ""),
    'end_chord':       ("Ends the chord-only block.", ""),
    'row':             ("Inserts a blank spacer row (vertical space). Takes no value.", ""),
    'bar':             ("Explicit bar separator inside a grid block.", ""),
    # ── Formatting ───────────────────────────────────────────────────────
    'comment':         ("Comment line, shown highlighted.", ""),
    'comment_italic':  ("Comment line in italic.", ""),
    'comment_box':     ("Comment line inside a box.", ""),
    'image':           ("Inserts an image.", "{image: file.png}"),
    'textfont':        ("Font of the lyrics from here on.", ""),
    'textsize':        ("Size of the lyrics from here on.", ""),
    'textcolour':      ("Colour of the lyrics from here on.", ""),
    'chordfont':       ("Font of the chords from here on.", ""),
    'chordsize':       ("Size of the chords from here on.", ""),
    'chordcolour':     ("Colour of the chords from here on.", ""),
    'linespacing':     ("Line spacing (Songpress++).", ""),
    'chordtopspacing': ("Space above the chords (Songpress++).", ""),
    'chordbold':       ("Chords in bold (Songpress++).", ""),
    'chorditalic':     ("Chords in italic (Songpress++).", ""),
    'chordunderline':  ("Chords underlined (Songpress++).", ""),
    'textbold':        ("Lyrics in bold (Songpress++).", ""),
    'textitalic':      ("Lyrics in italic (Songpress++).", ""),
    'textunderline':   ("Lyrics underlined (Songpress++).", ""),
    # ── Chord diagrams / keyboard ───────────────────────────────────────
    'define':     ("Defines the fingering of a chord.", ""),
    'taste':      ("Draws a piano keyboard with the chord notes highlighted. "
                   "A blank line before the next directive starts a new row.",
                   "{taste: @C@ start=@C@}"),
    'fingering':  ("Draws a keyboard with finger numbers on the keys. "
                   "Use - instead of the chord to pick only some notes "
                   "(0=NOTE = dot only, key not coloured).",
                   "{fingering: @C@ hand=R 1=@C@ 3=@E@ 5=@G@}"),
    # ── Comment line ('#') ──────────────────────────────────────────────
    # Not a directive: a line starting with '#'. Used by find_help_at().
    '#': ("Comment line: treated as a blank line, it does not appear in the "
          "preview or in print.", "# This is a comment"),
    # ── Print settings stored in the song ───────────────────────────────
    # Not a real directive: it is a comment line ("# {print_options: ...}")
    # that must be the first line of the song. Written by Print options >
    # "Save in editor".
    'print_options': ("Print settings saved in the song. It is a comment on "
                      "the first line of the file: create it with "
                      "Print options > Save in editor.",
                      "# {print_options: pages=2; cols=1; scale=100; ...}"),
}

# option -> description (options offered inside an already written directive)
_OPTION_HELP = {
    'start':   "Note the keyboard starts from (e.g. start=SI).",
    'octave':  "On 8-key keyboards: both = highlight the octave key at both ends; one, single or first = left end only.",
    'hand':    "R = right hand, L = left hand (label above the keyboard).",
    'middlec': "Marks the middle C key: show = dot, label = note name, both = dot and note name, hide = no mark (on, off, yes, no, 1, 0 also work).",
    'size':    "Grid scale factor (e.g. size=1.5).",
    'chordtopspacing': "Space above the chords, inside this grid only.",
    'linespacing':     "Line spacing, inside this grid only.",
    'sizedir': "Direction the size applies to: horizontal, vertical or both.",
    'nolabel': "Grid without a label: the grey box above the grid is not drawn.",
    'width':   "Image width.",
    'height':  "Image height.",
    'scale':   "Image scale (e.g. scale=50% or scale=0.5).",
    'align':   "Image alignment: left, center or right.",
    'border':  "Draws a border around the image.",
    'left':    "Aligns the image to the left.",
    'center':  "Centres the image.",
    'right':   "Aligns the image to the right.",
    'rel':     "Relative mode, to be used with {beats_time}: spacing is relative to the chord-to-text distance.",
}

# option -> value -> description (values offered after "option=")
_SHOW = "Marks the middle C key with a dot."
_LABEL = "Writes the note name (e.g. DO) on the middle C key."
_BOTH = "Marks the middle C key with a dot and the note name."
_HIDE = "Hides the mark on the middle C key."
_OCT_BOTH = "Highlights the octave key at both ends."
_OCT_ONE = "Highlights the octave key at the left end only."
_VALUE_HELP = {
    'hand': {'R': "Right hand", 'L': "Left hand"},
    'octave': {'both': _OCT_BOTH, 'one': _OCT_ONE, 'single': _OCT_ONE, 'first': _OCT_ONE},
    'middlec': {'show': _SHOW, 'dot': _SHOW, 'on': _SHOW, 'yes': _SHOW, '1': _SHOW,
                'label': _LABEL, 'name': _LABEL, 'text': _LABEL,
                'both': _BOTH, 'dotlabel': _BOTH,
                'hide': _HIDE, 'off': _HIDE, 'no': _HIDE, '0': _HIDE},
    'align': {'left': "Aligns the image to the left.",
              'center': "Centres the image.",
              'right': "Aligns the image to the right."},
    'sizedir': {'horizontal': "Applies the size horizontally only.",
                'vertical': "Applies the size vertically only.",
                'both': "Applies the size in both directions."},
}


# Closing tags: the same directive written WITHOUT a value (e.g. "{textsize}")
# restores the default, so it ends the effect of the previous one: the hover
# text must say "up to here", not "from here on".
_CLOSE_HELP = {
    'textfont':    "Closing tag: resets the lyrics font.",
    'textsize':    "Closing tag: resets the lyrics size.",
    'textcolour':  "Closing tag: resets the lyrics colour.",
    'chordfont':   "Closing tag: resets the chords font.",
    'chordsize':   "Closing tag: resets the chords size.",
    'chordcolour': "Closing tag: resets the chords colour.",
}


# Directive-specific option help. When a directive is listed here ONLY its own
# table is used (the generic _OPTION_HELP / _VALUE_HELP are not consulted):
# the same name can mean different things, e.g. 'scale' is a percentage for
# print_options but a factor or percentage of the image for {image:}.
_DIRECTIVE_OPTION_HELP = {
    'time': {
        'symbol': "Shows the C symbol instead of the numbers: C for 4/4, cut C for 2/2.",
    },
    'keysig': {
        'clef':   "Clef: G = treble (default), F = bass, both = piano grand staff.",
        'size':   "Size of the staff in % (30-300, default 100).",
        'left':   "Aligns the key signature to the left (default).",
        'center': "Centres the key signature.",
        'right':  "Aligns the key signature to the right.",
    },
    'print_options': {
        'pages':     "Pages per sheet: 1 or 2.",
        'cols':      "Columns per page: 1 or 2.",
        'shrink':    "Do not split verses and choruses across pages (0 = off, 1 = on): "
                     "avoids clipping at the bottom.",
        'minmargin': "Minimum margin, in mm, to recover space when "
                     "\"Do not split\" is on (0-20).",
        'blank':     "Remove blank pages (0 = off, 1 = on).",
        'blankthr':  "Blank page threshold, in %: a page filled less than this "
                     "is considered blank (1-95).",
        'scale':     "Scale of the whole printed content, in % (50-200, default 100).",
        'pos':       "Horizontal position of the song on the page: 0 = left, "
                     "1 = centered (only with 1 column and 1 page per sheet). Optional.",
        'colbreak':  "Shows (1) or hides (0) the \"column break\" marker between "
                     "the two columns (only with 2 columns). Optional.",
        'perpart':   "1 = every {new_page} part starts on a new sheet (only with "
                     "2 pages per sheet). Optional.",
        'kbd':       "Size of the chord keyboards, in %, for printing only (50-200). "
                     "Optional.",
        'paper':     "Paper size, as a numeric ID (3 = A4).",
        'orient':    "Orientation: 1 = portrait, 2 = landscape.",
        'margins':   "Page margins in mm: top, bottom, left, right (0-100 each).",
    },

    # Written by File > Watermark: "{watermark: enabled=1; opacity=12; ...}".
    # Option names are looked up in lower case.
    'watermark': {
        'enabled':       "Watermark on (1) or off (0) for this song.",
        'text':          "Watermark text (default DRAFT).",
        'opacity':       "Opacity, in % (2-100, default 12).",
        'angle':         "Rotation angle, in degrees (-90 to 90, default 45).",
        'sizepct':       "Size of the text, in % (20-300, default 100).",
        'tile':          "Tile: 1 = the text is repeated over the whole page, "
                         "0 = a single watermark.",
        'showinpreview': "Show in the preview: 1 = also in the preview, "
                         "0 = only in print and exports.",
        'colourhex':     "Colour of the watermark, as #RRGGBB (default #000000).",
    },

    'voicing': {
        'colour': "Colour of the notes: RRGGBB (e.g. colour=C85A00) or a name (e.g. red).",
        'color':  "Colour of the notes: RRGGBB (e.g. colour=C85A00) or a name (e.g. red).",
        'size':   "Size of the notes: small, medium (default) or large.",
    },
}

# {fingering:} numeric keys (1=DO 3=MI ...) are handled in get_option_help;
# the other fingering options use the generic _OPTION_HELP table.
_BEATS_HELP = "Duration in beats of this chord (on the chord line below)."

_FINGER_HELP = ("Finger number = note. 0=NOTE draws only a dot "
                "(the key is not coloured).")

_WM_ON = "The watermark is on."
_WM_OFF = "The watermark is off."
_WM_TILE = "The text is repeated over the whole page."
_WM_ONE = "A single watermark."
_WM_PREV = "Shown in the preview, in print and in exports."
_WM_NOPREV = "Shown only in print and exports."

_DIRECTIVE_VALUE_HELP = {
    'watermark': {
        'enabled': {'1': _WM_ON, 'true': _WM_ON, 'yes': _WM_ON, 'on': _WM_ON,
                    '0': _WM_OFF, 'false': _WM_OFF, 'no': _WM_OFF,
                    'off': _WM_OFF},
        'tile': {'1': _WM_TILE, 'true': _WM_TILE, 'yes': _WM_TILE,
                 'on': _WM_TILE,
                 '0': _WM_ONE, 'false': _WM_ONE, 'no': _WM_ONE, 'off': _WM_ONE},
        'showinpreview': {'1': _WM_PREV, 'true': _WM_PREV, 'yes': _WM_PREV,
                          'on': _WM_PREV,
                          '0': _WM_NOPREV, 'false': _WM_NOPREV,
                          'no': _WM_NOPREV, 'off': _WM_NOPREV},
    },
    'keysig': {
        'clef': {'G': "Treble clef (default).", 'F': "Bass clef.",
                 'both': "Piano grand staff: treble and bass joined by a brace."},
    },
    'voicing': {
        'colour': {
                   'red': "Red notes.",
                   'orange': "Orange notes.",
                   'green': "Green notes.",
                   'blue': "Blue notes.",
                   'purple': "Purple notes.",
                   'brown': "Brown notes.",
                   'gray': "Gray notes.",
                   'black': "Black notes.",
        },
        'size': {'small': "Small notes (55% of the chord size).",
                 'medium': "Medium notes (default).",
                 'large': "Large notes (90% of the chord size)."},
    },
    'print_options': {
        'pages':    {'1': "One page per sheet.", '2': "Two pages per sheet."},
        'cols':     {'1': "One column per page.", '2': "Two columns per page."},
        'shrink':   {'0': "Verses and choruses may be split across pages.",
                     '1': "Verses and choruses are not split across pages."},
        'colbreak': {'0': "Column break marker hidden.",
                     '1': "Column break marker shown."},
        'blank':    {'0': "Blank pages are kept.", '1': "Blank pages are removed."},
        'pos':      {'0': "Left, against the margin.", '1': "Centered on the page."},
        'perpart':  {'0': "The parts are placed side by side.",
                     '1': "Every part starts on a new sheet."},
        'orient':   {'1': "Portrait.", '2': "Landscape."},
        'paper':    {'3': "A4 paper."},
    },
}


def _canon(directive):
    d = (directive or '').strip().lower()
    return _ALIASES.get(d, d)


def get_value_help(directive, option, value):
    """Return the translated tooltip for an option value, or ''."""
    opt = (option or '').strip().lower()
    d = _canon(directive)
    if d in _DIRECTIVE_VALUE_HELP:
        vals = _DIRECTIVE_VALUE_HELP[d].get(opt, {})
    else:
        vals = _VALUE_HELP.get(opt, {})
    v = (value or '').strip()
    desc = vals.get(v) or vals.get(v.lower()) or vals.get(v.upper())
    return wx.GetTranslation(desc) if desc else ''


def get_option_help(directive, option):
    """Return the translated tooltip for a directive option, or ''."""
    key = (option or '').strip().lower().rstrip('=')
    d = _canon(directive)
    if d == 'fingering' and key.isdigit():
        return wx.GetTranslation(_FINGER_HELP)
    if d == 'beats_time' and key:           # Chord=N: any chord name is valid
        return wx.GetTranslation(_BEATS_HELP)
    if d in _DIRECTIVE_OPTION_HELP:
        desc = _DIRECTIVE_OPTION_HELP[d].get(key)
    else:
        desc = _OPTION_HELP.get(key)
    return wx.GetTranslation(desc) if desc else ''


# Examples are kept in _HELP but not shown by default; set to True to show them.
SHOW_EXAMPLES = False

# Chords in the examples are written @C@ (English notation) and shown in the
# user's preferred notation. The frame calls set_notation() before a lookup.
_notation = None
_CHORD_MARK = re.compile(r'@([^@\s]+)@')


def set_notation(notation):
    """Set the chord notation used to display example chords (None = English)."""
    global _notation
    _notation = notation


def _localize_example(text):
    def conv(m):
        chord = m.group(1)
        if _notation is None:
            return chord
        try:
            try:
                from .Transpose import translateChord, enNotation
            except ImportError:
                from Transpose import translateChord, enNotation
            return translateChord(chord, enNotation, _notation)
        except Exception:
            return chord
    return _CHORD_MARK.sub(conv, text)


def get_directive_help(name):
    """Return the translated tooltip text for a directive, or '' if none."""
    key = (name or '').strip().lower()
    key = _ALIASES.get(key, key)
    entry = _HELP.get(key)
    if not entry:
        return ''
    desc, example = entry
    text = wx.GetTranslation(desc)
    if example and SHOW_EXAMPLES:
        text += u'\n' + _localize_example(example)
    return text


def get_directive_help_for(name, args):
    """Like get_directive_help, but *args* is the text written after the name.
    A directive of _CLOSE_HELP with no value is a closing tag."""
    key = _canon(name)
    if key in _CLOSE_HELP and not (args or '').strip(' \t:'):
        return wx.GetTranslation(_CLOSE_HELP[key])
    return get_directive_help(name)


# ── Help for the term under the mouse pointer ────────────────────────────────
# A directive is written "{name: arg arg key=value}" (print_options uses
# "key=value; key=value"). The text of the line is examined, not the editor.

_BRACE_RE = re.compile(r'\{([^{}]*)(?:\}|$)')
_NAME_RE = re.compile(r'\s*([A-Za-z_]+)')
_TOKEN_RE = re.compile(r'[^\s;]+')


def find_help_at(line, col):
    """Help for the term at character index *col* of *line*.

    Returns (text, start, end) -- *start*/*end* are the character indexes of the
    hovered term in *line*, used to anchor the popup -- or None when the
    position is not on a directive name, option or option value that has a
    description. Works on any line, including "# {print_options: ...}"."""
    if not line or col is None or col < 0:
        return None
    line = line.rstrip('\r\n')
    # '#' as first non-blank character: comment line. Only that '#' is
    # described; a '#' elsewhere is part of a chord ([C#]), a colour
    # ({textcolor:#A52A2A}) or the lyrics.
    hash_at = len(line) - len(line.lstrip())
    if line[hash_at:hash_at + 1] == '#' and col == hash_at:
        return get_directive_help('#'), hash_at, hash_at + 1
    for bm in _BRACE_RE.finditer(line):
        if not (bm.start() <= col < bm.end()):
            continue
        inner, base = bm.group(1), bm.start(1)
        nm = _NAME_RE.match(inner)
        if not nm:
            return None
        name = nm.group(1)
        name_start, name_end = base + nm.start(1), base + nm.end(1)
        rest = inner[nm.end():]                 # text after the name
        if col < name_end:                      # '{', spaces or the name itself
            text = get_directive_help_for(name, rest)
            return (text, name_start, name_end) if text else None
        args_off = base + nm.end()
        for tm in _TOKEN_RE.finditer(inner[nm.end():]):
            ts, te = args_off + tm.start(), args_off + tm.end()
            if not (ts <= col < te):
                continue
            tok = tm.group(0)
            if tok.startswith(':'):             # "{name:arg ..." separator
                if col == ts:                   # the ':' itself -> the directive
                    text = get_directive_help_for(name, rest)
                    return (text, name_start, name_end) if text else None
                tok, ts = tok[1:], ts + 1
            if '=' in tok:
                key, _eq, val = tok.partition('=')
                key_end = ts + len(key)
                if col > key_end:               # on the value
                    text = get_value_help(name, key, val)
                    if text:
                        return text, key_end + 1, te
                text = get_option_help(name, key)
                return (text, ts, key_end) if text else None
            text = get_option_help(name, tok)
            return (text, ts, te) if text else None
        return None
    return None


def get_help_at(line, col):
    """Translated help text for the term at *col* of *line*, or ''."""
    found = find_help_at(line, col)
    return found[0] if found else ''
