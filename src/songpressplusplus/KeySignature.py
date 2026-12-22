###############################################################
# Name:         KeySignature.py
# Purpose:      Armatura di chiave ({keysig: 3#} / {keysig: 2b}):
#               lettura del valore e disegno in SVG.
# Author:       Denisov21
# Created:      2026
# Copyright:    Modifications © 2026 Denisov21
# License:      GNU GPL v2
###############################################################
#
# Modulo senza dipendenze da wx: il disegno e' un SVG passato al Renderer
# come {image:} incorporata, quindi zoom, stampa ed esportazioni grafiche
# funzionano come per le altre immagini.
#
# I tracciati delle chiavi di violino e di basso, della graffa, diesis e bemolle vengono dal font
# Bravura, Copyright © 2019 Steinberg Media Technologies GmbH,
# SIL Open Font License 1.1 (https://openfontlicense.org).

import base64
import re

DIRECTIVES = ('keysig',)

SIZE_MIN, SIZE_MAX = 30, 300        # size= in percentuale

# clef=: chiave di sol (predefinita), di fa, o doppio rigo del pianoforte
_CLEFS = {'g': 'G', 'sol': 'G', 'f': 'F', 'fa': 'F', 'both': 'both'}

_SHARP_WORDS = ('#', u'♯', 'diesis', 'sharp', 'sharps')
_FLAT_WORDS = ('b', u'♭', 'bemolle', 'bemolli', 'flat', 'flats')

# Posizione di ogni alterazione, in spazi del rigo dalla linea piu' alta
# (0 = quinta linea, 4 = prima linea), nell'ordine in cui compaiono in chiave.
_SHARP_Y = (0, 1.5, -0.5, 1, 2.5, 0.5, 2)      # FA DO SOL RE LA MI SI
_FLAT_Y = (2, 0.5, 2.5, 1, 3, 1.5, 3.5)        # SI MI LA RE SOL DO FA

_SPACE = 250            # unita' del font per uno spazio del rigo
_SPACE_PX = 8           # pixel logici per spazio del rigo con size=100%
_VIEW_TOP = -520        # margine sopra il rigo (testa della chiave di violino)
_VIEW_H = 2000
_VIEW_H_G = 2300        # chiave di violino: la chiave scende sotto il rigo,
                        # serve piu' spazio prima del testo che segue (Intro...)
_BASS_TOP = 8 * _SPACE  # doppio rigo: quinta linea del rigo di fa
_BRACE_SX = 2.2         # allargamento della graffa
_BRACE_W = 230          # spazio a sinistra riservato alla graffa

_GCLEF = (
    'M376 -415C374 -427 376 -428 382 -434C490 -535 572 -662 572 -815C572 '
    '-902 548 -988 507 -1048C492 -1070 466 -1098 455 -1098C441 -1098 410 '
    '-1072 390 -1050C316 -968 292 -843 292 -739C292 -681 299 -616 306 '
    '-575C308 -563 309 -561 297 -551C153 -432 0 -289 0 -87C0 87 119 252 364'
    ' 252C387 252 413 250 433 246C444 244 446 243 448 255C460 322 475 409 '
    '475 456C475 604 375 622 316 622C262 622 236 606 236 593C236 586 245 '
    '583 268 576C299 567 335 540 335 482C335 427 300 380 239 380C172 380 '
    '132 433 132 495C132 560 171 658 322 658C389 658 519 628 519 458C519 '
    '401 501 306 490 244C488 232 489 233 503 227C604 187 671 102 671 '
    '-11C671 -139 577 -252 430 -252C404 -252 404 -252 401 -270ZM470 '
    '-943C503 -943 530 -916 530 -861C530 -750 435 -660 356 -591C349 -585 '
    '345 -586 343 -599C339 -625 337 -659 337 -691C337 -847 409 -943 470 '
    '-943ZM361 -262C364 -243 364 -244 346 -238C258 -208 201 -129 201 '
    '-44C201 46 248 110 316 133C324 136 336 139 343 139C351 139 355 134 355'
    ' 128C355 121 347 118 340 115C298 97 268 54 268 8C268 -49 307 -92 368 '
    '-109C384 -113 386 -112 388 -101L438 197C440 208 439 208 424 211C408 '
    '214 388 216 368 216C193 216 80 119 80 -20C80 -79 90 -158 173 -252C233 '
    '-319 279 -356 326 -394C336 -402 338 -401 340 -390ZM430 -103C428 -115 '
    '429 -118 441 -117C522 -110 589 -42 589 46C589 109 551 160 495 188C483 '
    '194 481 194 479 182Z'
)

_FCLEF = (
    'M252 -262C78 -262 0 -135 0 -39C0 41 42 110 123 110C186 110 229 66 229 '
    '4C229 -60 182 -100 133 -100C106 -100 96 -93 83 -93C70 -93 67 -101 67 -'
    '111C67 -151 127 -224 229 -224C335 -224 381 -120 381 37C381 316 243 472'
    ' 10 605C1 610 -5 615 -5 623C-5 629 -1 635 8 635C13 635 19 633 25 630C2'
    '71 510 531 332 531 28C531 -146 425 -262 252 -262ZM629 -180C598 -180 57'
    '4 -156 574 -125C574 -94 598 -70 629 -70C660 -70 684 -94 684 -125C684 -'
    '156 660 -180 629 -180ZM630 71C599 71 576 94 576 125C576 156 599 179 63'
    '0 179C661 179 684 156 684 125C684 94 661 71 630 71Z'
)

_BRACE = (
    'M20 -498C49 -516 82 -587 82 -646C82 -651 82 -657 81 -662C74 -722 44 -8'
    '15 44 -869C44 -921 67 -971 72 -980C75 -986 77 -987 77 -990C77 -993 74 '
    '-997 71 -997C69 -997 67 -995 63 -990C41 -963 14 -905 14 -805C14 -706 4'
    '9 -666 49 -603C49 -556 30 -530 2 -498C20 -478 49 -462 49 -397C49 -327 '
    '14 -265 14 -192C14 -92 41 -34 63 -6C67 -1 69 0 71 0C74 0 77 -3 77 -6C7'
    '7 -9 76 -11 72 -17C67 -25 44 -75 44 -128C44 -181 74 -275 81 -334C82 -3'
    '39 82 -344 82 -350C82 -409 49 -480 20 -498Z'
)

_SHARP = (
    'M237 -118C244 -121 249 -129 249 -135V-206C249 -211 246 -214 242 '
    '-214C240 -214 239 -214 237 -213C237 -213 217 -205 212 -204C205 -204 '
    '198 -209 198 -217V-339C198 -345 192 -350 184 -350C174 -350 168 -345 '
    '168 -339V-209C167 -199 164 -186 155 -180C143 -173 109 -159 92 -155C83 '
    '-155 80 -167 80 -175V-295C80 -301 73 -306 66 -306C56 -306 50 -301 50 '
    '-295V-160C50 -146 44 -136 38 -133C32 -130 12 -122 12 -122C5 -120 0 '
    '-112 0 -106V-35C0 -29 3 -26 9 -26L11 -27C12 -27 27 -33 35 -37L36 '
    '-38C44 -38 50 -28 50 -20V79C50 90 45 99 39 102C33 104 12 113 12 113C5 '
    '115 0 123 0 129V200C0 206 3 209 9 209L11 208C12 208 26 202 35 199C36 '
    '198 37 198 38 198C45 198 50 209 50 214V337C50 343 56 348 63 348C73 348'
    ' 80 343 80 337V198C80 185 85 178 90 176L151 151C151 151 152 151 152 '
    '151L154 150C163 150 168 162 168 168V293C168 299 174 304 181 304C192 '
    '304 198 299 198 293V151C198 143 202 131 209 128C216 125 237 117 237 '
    '117C244 114 249 106 249 100V29C249 24 246 21 242 21C240 21 239 21 237 '
    '22L211 32C205 32 198 26 198 14V-79C198 -86 203 -105 211 -108ZM168 '
    '45C162 65 115 85 92 85C86 85 81 83 80 80C78 76 77 54 77 30C77 -1 78 '
    '-36 80 -44C82 -61 128 -82 153 -82C160 -82 166 -80 168 -76C170 -71 172 '
    '-46 172 -19C172 8 170 36 168 45Z'
)

_FLAT = (
    'M12 170C15 174 18 175 21 175C24 175 27 173 27 173C57 156 81 129 106 '
    '112C195 50 226 -11 226 -57C226 -114 182 -150 136 -153C119 -153 95 -145'
    ' 81 -136C75 -131 64 -122 59 -122C57 -122 56 -122 54 -123C47 -126 43 '
    '-133 43 -140C44 -162 50 -402 50 -422C50 -433 41 -439 31 -439C17 -439 1'
    ' -429 0 -411C0 -411 4 160 12 170ZM47 81C47 81 44 21 44 -19C44 -35 45 '
    '-47 46 -51C53 -71 93 -100 116 -100C145 -100 157 -67 157 -42C157 12 111'
    ' 66 68 93C64 95 61 96 58 96C49 96 47 86 47 81Z'
)


def _parse_signature(text):
    """(numero, '#'|'b') da '3#', '#3', '###', '2 bemolli', '0'; None se errato."""
    s = text.strip().lower()
    if s == '0':
        return 0, '#'
    for kind, words in (('#', _SHARP_WORDS), ('b', _FLAT_WORDS)):
        word = '(?:%s)' % '|'.join(
            re.escape(w) for w in sorted(words, key=len, reverse=True))
        m = (re.fullmatch(r'(\d+)\s*' + word, s)
             or re.fullmatch(word + r'\s*(\d+)', s))
        if m:
            n = int(m.group(1))
            return (n, kind) if n <= 7 else None
        # simboli ripetuti: ### oppure bbb
        if re.fullmatch(u'[#♯]{1,7}' if kind == '#' else u'[b♭]{1,7}', s):
            return len(s), kind
    return None


def parse(value):
    """Analizza il valore della direttiva.

    Ritorna (dati, errori): dati e' un dict {count, kind, align, size, clef}
    oppure None se il numero di alterazioni manca o non e' valido;
    errori e' la lista dei token non riconosciuti.
    """
    align, size, clef = 'left', 100, 'G'
    rest, errors = [], []
    for tok in (value or '').split():
        low = tok.lower()
        if low in ('left', 'center', 'right'):
            align = low
        elif '=' in low:
            key, _sep, val = low.partition('=')
            m = re.fullmatch(r'(\d+)%?', val)
            if key == 'size' and m and SIZE_MIN <= int(m.group(1)) <= SIZE_MAX:
                size = int(m.group(1))
            elif key == 'clef' and val in _CLEFS:
                clef = _CLEFS[val]
            else:
                errors.append(tok)
        else:
            rest.append(tok)
    sig = _parse_signature(' '.join(rest))
    if sig is None:
        errors.append(' '.join(rest) or (value or '').strip())
        return None, errors
    return {'count': sig[0], 'kind': sig[1], 'align': align,
            'size': size, 'clef': clef}, errors


def _staff(count, kind, clef, left, top, width):
    """Un rigo (linee, chiave 'G' o 'F', alterazioni) con la quinta linea a
    quota *top* e il bordo sinistro a *left*."""
    glyph, positions, advance = ((_SHARP, _SHARP_Y, 275) if kind == '#'
                                 else (_FLAT, _FLAT_Y, 245))
    # La chiave di sol poggia sulla seconda linea, quella di fa sulla quarta;
    # in chiave di fa le alterazioni stanno tutte uno spazio piu' in basso.
    clef_path, clef_y, shift = ((_FCLEF, 1, 1) if clef == 'F'
                                else (_GCLEF, 3, 0))
    out = ['<rect x="%d" y="%d" width="%d" height="30"/>'
           % (left, top + i * _SPACE - 15, width) for i in range(5)]
    out.append('<path transform="translate(%d %d)" d="%s"/>'
               % (left + 130, top + clef_y * _SPACE, clef_path))
    x = left + 940
    for y in positions[:count]:
        out.append('<path transform="translate(%d %d)" d="%s"/>'
                   % (x, top + int((y + shift) * _SPACE), glyph))
        x += advance
    return ''.join(out)


def build_svg(count, kind, size=100, clef='G'):
    """SVG con chiave di sol ('G'), di fa ('F') o doppio rigo ('both') e
    *count* diesis ('#') o bemolli ('b')."""
    width = 940 + count * (275 if kind == '#' else 245) + 220
    if clef == 'both':
        left = _BRACE_W
        bass_top = _BASS_TOP
        bottom = bass_top + 4 * _SPACE
        # graffa stirata sull'altezza dei due righi, poi stanghetta iniziale
        body = ('<path transform="translate(0 %d) scale(%.3f %.3f)" d="%s"/>'
                % (bottom, _BRACE_SX, bottom / 1000.0, _BRACE)
                + '<rect x="%d" y="-15" width="40" height="%d"/>'
                % (left, bottom + 30)
                + _staff(count, kind, 'G', left, 0, width)
                + _staff(count, kind, 'F', left, bass_top, width))
        view_h = bottom - _VIEW_TOP + 400
    else:
        left = 0
        body = _staff(count, kind, clef, left, 0, width)
        view_h = _VIEW_H_G if clef == 'G' else _VIEW_H
    scale = _SPACE_PX * size / 100.0 / _SPACE
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
            'viewBox="0 %d %d %d"><g fill="#000000">%s</g></svg>'
            % (round((left + width) * scale), round(view_h * scale),
               _VIEW_TOP, left + width, view_h, body))


def data_uri(count, kind, size=100, clef='G'):
    """L'SVG come data: URI, accettato da SongImageBox."""
    svg = build_svg(count, kind, size, clef).encode('utf-8')
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg).decode('ascii')


def outlines(svg, steps=12):
    """Contorni a poligoni di un SVG creato da build_svg, per il disegno
    vettoriale su un wx.DC. Ritorna (larghezza, altezza, forme) in unita' del
    viewBox, con l'origine in alto a sinistra; ogni forma e' una lista di
    contorni chiusi (quelli interni sono i buchi, regola pari-dispari)."""
    vx, vy, vw, vh = (float(v) for v in
                      re.search(r'viewBox="([^"]*)"', svg).group(1).split())
    shapes = []
    for tag, attrs in re.findall(r'<(rect|path) ([^>]*)/>', svg):
        a = dict(re.findall(r'(\w+)="([^"]*)"', attrs))
        if tag == 'rect':
            x, y, w, h = (float(a[k]) for k in ('x', 'y', 'width', 'height'))
            contours = [[(x, y), (x + w, y), (x + w, y + h), (x, y + h)]]
            tx = ty = 0.0
            sx = sy = 1.0
        else:
            t = a.get('transform', '')
            m = re.search(r'translate\(([-\d.]+) ([-\d.]+)\)', t)
            tx, ty = (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)
            m = re.search(r'scale\(([-\d.]+) ([-\d.]+)\)', t)
            sx, sy = (float(m.group(1)), float(m.group(2))) if m else (1.0, 1.0)
            contours = _flatten(a['d'], steps)
        shapes.append([[(tx + px * sx - vx, ty + py * sy - vy) for px, py in c]
                       for c in contours])
    return vw, vh, shapes


def _flatten(d, steps):
    """Percorso SVG (comandi assoluti M L H V C Z) -> lista di contorni."""
    contours, current = [], []
    x = y = 0.0
    for cmd, args in re.findall(r'([MLHVCZ])([^MLHVCZ]*)', d):
        n = [float(v) for v in re.findall(r'-?\d+(?:\.\d+)?', args)]
        if cmd == 'M':
            x, y = n[0], n[1]
            current = [(x, y)]
            contours.append(current)
            for i in range(2, len(n), 2):
                x, y = n[i], n[i + 1]
                current.append((x, y))
        elif cmd in 'LHV':
            step = 2 if cmd == 'L' else 1
            for i in range(0, len(n), step):
                x, y = ((n[i], n[i + 1]) if cmd == 'L' else
                        (n[i], y) if cmd == 'H' else (x, n[i]))
                current.append((x, y))
        elif cmd == 'C':
            for i in range(0, len(n), 6):
                x1, y1, x2, y2, x3, y3 = n[i:i + 6]
                for k in range(1, steps + 1):
                    t = k / float(steps)
                    u = 1.0 - t
                    current.append((
                        u**3 * x + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x3,
                        u**3 * y + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y3))
                x, y = x3, y3
    return contours
