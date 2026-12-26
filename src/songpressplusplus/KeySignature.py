###############################################################
# Name:         KeySignature.py
# Purpose:      Armatura di chiave ({keysig: 3#} / {keysig: 2b}):
#               lettura del valore e disegno in SVG, con l'eventuale
#               indicazione di tempo ({time: 2/4}) sul rigo.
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
# I tracciati delle chiavi di violino e di basso, della graffa, diesis, bemolle, cifre e
# simboli del tempo vengono dal font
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
_TIME_GAP = 170         # distacco del tempo dall'armatura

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


# Cifre dell'indicazione di tempo: (larghezza, tracciato), centrate sull'origine
# in verticale e alte due spazi del rigo.
_TIME_DIGITS = {
    '0': (470, (
        'M450 0C450 -139 354 -251 235 -251C116 -251 20 -139 20 0C20 138 116 '
        '250 235 250C354 250 450 138 450 0ZM235 -220C276 -220 310 -125 310 '
        '-7C310 110 276 205 235 205C193 205 160 110 160 -7C160 -125 193 '
        '-220 235 -220Z'
    )),
    '1': (334, (
        'M24 -13C24 -13 20 -7 20 0C20 5 23 11 31 14C35 15 39 16 40 16C50 16 '
        '54 7 54 7C54 7 97 -62 108 -81C112 -88 116 -91 118 -91C122 -91 124 '
        '-83 124 -77V181C124 204 101 219 80 219C73 219 63 222 63 234C63 245 '
        '72 250 85 250H298C314 250 314 234 314 234C314 234 314 219 299 '
        '219C285 219 267 201 267 184V-228C267 -244 261 -250 247 -251C233 '
        '-251 208 -247 195 -247C176 -247 158 -248 143 -250C141 -250 139 '
        '-251 138 -251C128 -251 124 -241 120 -232Z'
    )),
    '2': (446, (
        'M421 91C421 79 416 77 409 77C401 77 398 81 396 87C396 88 395 89 '
        '395 90C385 114 377 133 356 133C351 133 346 132 339 130C326 125 319 '
        '124 309 119C289 111 242 95 201 95C188 95 175 97 164 101C186 65 271 '
        '35 293 29C308 25 350 17 383 -10C407 -29 426 -58 426 -102C426 -149 '
        '406 -183 380 -205C329 -248 251 -254 229 -254C202 -254 168 -253 142 '
        '-247C107 -240 72 -219 48 -191C31 -170 20 -145 20 -118C20 -104 23 '
        '-90 29 -75C44 -44 75 -20 111 -20C172 -20 181 -83 181 -108C181 -168 '
        '112 -171 112 -191C114 -205 132 -229 191 -229C280 -229 281 -162 281 '
        '-133C281 -95 269 -60 247 -31C211 17 183 41 134 71C79 106 40 155 23 '
        '218C23 220 22 222 22 224C22 235 29 248 40 255C43 257 46 257 48 '
        '257C70 257 82 196 141 196C181 196 196 250 285 250C328 250 405 246 '
        '421 91Z'
    )),
    '3': (421, (
        'M213 -248C208 -248 203 -249 198 -249C112 -249 26 -192 26 -139C26 '
        '-106 45 -62 107 -58H112C156 -58 178 -90 178 -123V-131C175 -168 150 '
        '-170 145 -172C140 -174 125 -172 125 -186V-190C127 -207 158 -215 '
        '167 -215C252 -215 260 -162 260 -138V-131C260 -57 201 -28 138 '
        '-25C128 -24 114 -19 114 -8C114 4 131 4 139 4C254 4 263 82 263 '
        '95C263 201 209 213 187 213C183 213 179 212 178 212C170 211 151 211 '
        '150 196V191C150 169 172 154 173 125C173 115 172 104 168 94C157 69 '
        '128 53 101 53C97 53 94 53 90 54C73 57 54 67 42 80C25 95 20 119 20 '
        '141C22 219 93 249 191 251H200C299 251 401 200 401 112V105C400 91 '
        '398 77 392 64C388 54 381 44 373 35C367 27 359 20 349 14L328 2L295 '
        '-7C290 -8 287 -8 285 -12C284 -14 284 -15 284 -17C284 -21 285 -25 '
        '288 -26C299 -29 310 -30 319 -35C334 -42 347 -49 358 -62C374 -80 '
        '380 -103 380 -126C380 -218 255 -245 213 -248Z'
    )),
    '4': (470, (
        'M362 74V-140C362 -148 361 -157 350 -157C341 -157 336 -155 330 '
        '-148L235 -33C231 -28 226 -22 226 -10V74H91C171 6 331 -221 334 '
        '-232C334 -234 335 -235 335 -237C335 -245 328 -251 320 -251C311 '
        '-251 270 -249 252 -249C234 -249 189 -251 181 -251C172 -251 158 '
        '-248 158 -232C158 -108 60 31 30 73L24 81C24 82 23 83 23 84C21 88 '
        '20 92 20 95C20 105 28 112 40 112H226V175C226 202 204 210 186 '
        '210C170 210 163 219 163 229C163 239 167 250 182 250H395C405 250 '
        '415 243 415 229C415 215 403 209 393 209C383 209 362 203 362 '
        '171V112H435C445 112 450 105 450 93C450 81 446 74 435 74Z'
    )),
    '5': (403, (
        'M76 -59C76 -59 80 -115 81 -124C82 -132 87 -137 96 -137H100C110 '
        '-135 157 -128 198 -128C337 -128 342 -208 342 -224C342 -237 339 '
        '-245 328 -245C315 -245 237 -236 205 -236C173 -236 87 -244 70 '
        '-246C52 -246 47 -237 46 -229L35 -7V-5C35 8 45 10 55 10C65 10 66 1 '
        '77 -10C87 -20 111 -43 145 -43C179 -43 248 -24 248 87C248 197 189 '
        '211 163 211C155 211 147 211 140 208C135 205 129 201 128 194C128 '
        '187 135 183 140 180C163 166 178 141 178 113C178 69 143 35 100 '
        '35C46 35 24 74 21 109C20 115 20 121 20 127C20 210 74 251 197 '
        '251C317 251 383 177 383 87C383 -4 309 -78 218 -78C160 -78 117 -68 '
        '85 -49C83 -48 81 -48 80 -48C76 -48 76 -52 76 -55Z'
    )),
    '6': (434, (
        'M260 -100C272 -88 289 -83 305 -83C313 -83 322 -85 330 -87C361 -95 '
        '385 -127 385 -159C385 -163 385 -166 384 -170C379 -203 351 -227 321 '
        '-238C297 -248 268 -251 242 -251C166 -250 95 -213 59 -145C37 -103 '
        '20 -50 20 -3V1C21 47 29 99 51 139C72 177 106 218 145 235C170 246 '
        '200 249 225 249C270 249 320 242 356 213C391 185 414 140 414 95C414 '
        '39 384 5 352 -19C325 -39 294 -50 263 -50C231 -50 198 -38 172 '
        '-15C170 -13 168 -13 166 -13C160 -13 157 -21 157 -37C160 -222 219 '
        '-227 240 -227C260 -227 273 -222 273 -212C273 -198 254 -186 248 '
        '-174C243 -165 241 -155 241 -145C241 -130 246 -115 256 -104C257 '
        '-102 259 -101 260 -100ZM222 -2C254 -2 281 48 281 110C281 172 254 '
        '222 222 222C190 222 164 172 164 110C164 48 190 -2 222 -2Z'
    )),
    '7': (441, (
        'M421 -204C421 -231 421 -244 404 -244C403 -244 387 -240 383 '
        '-233C376 -221 362 -164 337 -164C312 -164 265 -249 182 -249C124 '
        '-249 109 -226 95 -213C81 -200 75 -196 68 -195C60 -195 47 -209 42 '
        '-219C40 -223 35 -226 30 -226C25 -226 20 -223 20 -214V-49C20 -49 21 '
        '-33 31 -33C39 -33 42 -42 46 -53C56 -78 69 -136 114 -136C154 -136 '
        '202 -61 260 -61C288 -61 302 -76 310 -82C313 -84 317 -86 319 '
        '-86C323 -86 325 -83 326 -77C326 -49 249 7 189 78C151 122 120 180 '
        '120 219C120 240 120 250 139 250C157 250 179 241 204 241C229 241 '
        '276 250 286 250C296 250 302 242 302 213C302 46 421 -97 421 -200Z'
    )),
    '8': (436, (
        'M334 -36C370 -59 394 -92 394 -142C394 -244 247 -259 220 -259C104 '
        '-259 25 -206 25 -122C25 -53 64 -16 112 11C60 36 20 69 20 132C20 '
        '219 110 259 209 259C309 259 416 216 416 81C416 21 381 -12 334 '
        '-36ZM282 -59C202 -87 117 -104 117 -167C117 -209 174 -230 218 '
        '-230C250 -230 335 -214 335 -144C335 -104 315 -78 282 -59ZM205 '
        '226C138 226 77 192 77 127C77 87 112 50 156 33C229 65 303 86 303 '
        '152C303 192 272 226 205 226Z'
    )),
    '9': (434, (
        'M174 98C162 86 145 81 129 81C121 81 112 83 104 85C73 93 49 125 49 '
        '157C49 161 49 164 50 168C55 201 83 225 113 236C137 246 166 249 192 '
        '249C268 248 339 211 375 143C397 101 414 48 414 1V-3C413 -49 405 '
        '-101 383 -141C362 -179 328 -220 289 -237C264 -248 234 -251 209 '
        '-251C164 -251 114 -244 78 -215C43 -187 20 -142 20 -97C20 -41 50 -7 '
        '82 17C109 37 140 48 171 48C203 48 236 36 262 13C264 11 266 11 268 '
        '11C274 11 277 19 277 35C274 220 215 225 194 225C174 225 161 220 '
        '161 210C161 196 180 184 186 172C191 163 193 153 193 143C193 128 '
        '188 113 178 102C177 100 175 99 174 98ZM212 0C180 0 153 -50 153 '
        '-112C153 -174 180 -224 212 -224C244 -224 270 -174 270 -112C270 -50 '
        '244 0 212 0Z'
    )),
}


# Simboli del tempo: C (4/4) e C tagliato (2/2), centrati come le cifre sulla
# terza linea: (larghezza, tracciato, scritta Unicode).
_TIME_SYMBOLS = {
    'common': (424, (
        'M233 -251C203 -251 168 -243 141 -231C52 -192 5 -85 5 10C5 19 5 '
        '28 6 37C11 91 37 142 70 182C108 228 163 249 223 249C398 249 '
        '424 90 424 61C424 39 413 39 409 39C401 39 394 40 394 57C394 '
        '186 284 216 252 216C171 216 128 137 128 -28C128 -193 204 -227 '
        '258 -227C310 -227 331 -203 331 -193C331 -184 328 -171 313 '
        '-171C273 -171 250 -128 250 -97C250 -40 299 -22 327 -22C327 -22 '
        '403 -25 403 -108C403 -239 252 -251 233 -251Z'
    ), u'\U0001D134'),
    'cut': (418, (
        'M398 40C394 40 388 42 388 57C388 185 278 215 246 215C236 215 '
        '228 214 220 212C216 211 210 205 210 197V-199C210 -206 228 -223 '
        '235 -224C241 -225 247 -225 252 -225C303 -225 325 -201 325 '
        '-191C325 -183 322 -169 307 -169C267 -169 244 -126 244 -95C244 '
        '-39 293 -21 321 -21C321 -21 397 -24 397 -107C397 -237 246 -249 '
        '227 -249C225 -249 228 -248 221 -248C215 -249 210 -266 210 '
        '-271V-344C210 -352 203 -361 192 -361C184 -361 175 -352 175 '
        '-344V-256C175 -249 165 -240 163 -240L136 -230C46 -191 0 -85 0 '
        '10C0 19 0 29 1 38C6 91 31 141 66 182C90 211 121 231 156 '
        '240C163 243 175 256 175 265V342C175 351 184 359 192 359C203 '
        '359 210 351 210 342V263C210 257 214 252 221 249C391 246 418 90 '
        '418 59C417 40 407 40 402 40ZM175 163C175 172 172 175 169 '
        '175C167 175 165 174 164 172C137 134 123 67 123 -26C123 -102 '
        '139 -149 161 -180C162 -182 163 -182 164 -182C169 -182 175 -174 '
        '175 -166Z'
    ), u'\U0001D135'),
}
_SYMBOL_H = 720         # altezza del riquadro dei simboli (asta di C tagliato)

# {time: 4/4 symbol}: parola che chiede il simbolo al posto dei numeri
TIME_SYMBOL_WORD = 'symbol'
_SYMBOL_OF = {('4', '4'): 'common', ('2', '2'): 'cut'}


def time_symbol(value):
    """Separa il valore di {time:} dalla parola 'symbol'.

    Ritorna (numeri, simbolo): simbolo e' 'common' (C) per '4/4 symbol', 'cut'
    (C tagliato) per '2/2 symbol', None negli altri casi (solo 4/4 e 2/2 hanno
    un simbolo: con gli altri tempi la parola viene ignorata)."""
    text = (value or '').strip()
    m = re.fullmatch(r'(.*\S)\s+' + TIME_SYMBOL_WORD, text, re.IGNORECASE)
    if not m:
        return text, None
    text = m.group(1)
    return text, symbol_for(text)


def symbol_for(numbers):
    """'common' per '4/4', 'cut' per '2/2', None per gli altri tempi."""
    return _SYMBOL_OF.get(tuple(p.strip() for p in (numbers or '').split('/')))


def time_inline(value):
    """Il tempo come testo semplice: il carattere del simbolo oppure i numeri."""
    text, symbol = time_symbol(value)
    return _TIME_SYMBOLS[symbol][2] if symbol else text


def symbol_aspect(symbol):
    """Rapporto larghezza/altezza del disegno di symbol_svg."""
    return _TIME_SYMBOLS[symbol][0] / float(_SYMBOL_H)


def symbol_svg(symbol, height, colour='#000000'):
    """SVG del solo simbolo ('common' o 'cut'), alto *height* pixel."""
    width, path, _char = _TIME_SYMBOLS[symbol]
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%.2f" height="%.2f" '
            'viewBox="0 %d %d %d"><g fill="%s"><path d="%s"/></g></svg>'
            % (height * symbol_aspect(symbol), height,
               -_SYMBOL_H // 2, width, _SYMBOL_H, colour, path))


def parse_time(value):
    """('2', '4') da '2/4', ('common',) da '4/4 symbol', ('cut',) da
    '2/2 symbol'; None se il valore non si puo' scrivere sul rigo
    (per esempio un intervallo come '2-4/4'), che resta quindi come testo."""
    text, symbol = time_symbol(value)
    if symbol:
        return (symbol,)
    m = re.fullmatch(r'([1-9]\d?)\s*/\s*([1-9]\d?)', text)
    return m.groups() if m else None


# Direttive che separano {time:} da {keysig:}: aprono un blocco o cambiano pagina
_TIME_STOP_RE = re.compile(
    r'\{\s*(?:start_\w+|end_\w+|so\w|eo\w|grid|verse|chorus|row|r'
    r'|new_page|np|new_song|ns)\s*[:}]', re.IGNORECASE)
_TIME_RE = re.compile(r'\{\s*time\s*:([^}]*)\}', re.IGNORECASE)


def find_time(before, after):
    """Tempo che finira' sul rigo di un {keysig:} posto fra i testi *before* e
    *after* (stessa regola del Renderer): l'ultimo {time:} che precede,
    altrimenti il primo che segue, senza strofe in mezzo. None se non c'e'."""
    for lines, last in ((reversed(before.split('\n')), True),
                        (after.split('\n'), False)):
        for line in lines:
            if line.lstrip().startswith('#'):
                continue
            if (_TIME_STOP_RE.search(line)
                    or re.sub(r'\{[^}]*\}', '', line).split('#')[0].strip()):
                break
            found = [v.strip() for v in _TIME_RE.findall(line) if parse_time(v)]
            if found:
                return found[-1 if last else 0]
    return None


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


def _digits_width(num):
    return sum(_TIME_DIGITS[c][0] for c in num)


def _time_width(time):
    """Spazio occupato sul rigo dal tempo ('2', '4') o dal simbolo ('common',),
    distacco compreso."""
    if not time:
        return 0
    if len(time) == 1:
        return _TIME_GAP + _TIME_SYMBOLS[time[0]][0]
    return _TIME_GAP + max(_digits_width(n) for n in time)


def _staff(count, kind, clef, left, top, width, time=None):
    """Un rigo (linee, chiave 'G' o 'F', alterazioni, tempo) con la quinta linea
    a quota *top* e il bordo sinistro a *left*."""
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
    if time and len(time) == 1:
        # C o C tagliato, centrato sulla terza linea
        out.append('<path transform="translate(%d %d)" d="%s"/>'
                   % (x + _TIME_GAP, top + 2 * _SPACE, _TIME_SYMBOLS[time[0]][1]))
    elif time:
        # Numeratore sulla quarta linea, denominatore sulla seconda, centrati
        # l'uno sull'altro; uguali in chiave di sol e di fa
        x += _TIME_GAP
        full = max(_digits_width(n) for n in time)
        for num, line in zip(time, (1, 3)):
            dx = x + (full - _digits_width(num)) // 2
            for c in num:
                adv, path = _TIME_DIGITS[c]
                out.append('<path transform="translate(%d %d)" d="%s"/>'
                           % (dx, top + line * _SPACE, path))
                dx += adv
    return ''.join(out)


def build_svg(count, kind, size=100, clef='G', time=None):
    """SVG con chiave di sol ('G'), di fa ('F') o doppio rigo ('both') e
    *count* diesis ('#') o bemolli ('b'); *time* e' il tempo da scrivere dopo
    l'armatura, es. '2/4' o '4/4 symbol' (None o non scrivibile = nessuno)."""
    time = parse_time(time)
    width = (940 + count * (275 if kind == '#' else 245) + _time_width(time)
             + 220)
    if clef == 'both':
        left = _BRACE_W
        bass_top = _BASS_TOP
        bottom = bass_top + 4 * _SPACE
        # graffa stirata sull'altezza dei due righi, poi stanghetta iniziale
        body = ('<path transform="translate(0 %d) scale(%.3f %.3f)" d="%s"/>'
                % (bottom, _BRACE_SX, bottom / 1000.0, _BRACE)
                + '<rect x="%d" y="-15" width="40" height="%d"/>'
                % (left, bottom + 30)
                + _staff(count, kind, 'G', left, 0, width, time)
                + _staff(count, kind, 'F', left, bass_top, width, time))
        view_h = bottom - _VIEW_TOP + 400
    else:
        left = 0
        body = _staff(count, kind, clef, left, 0, width, time)
        view_h = _VIEW_H_G if clef == 'G' else _VIEW_H
    scale = _SPACE_PX * size / 100.0 / _SPACE
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
            'viewBox="0 %d %d %d"><g fill="#000000">%s</g></svg>'
            % (round((left + width) * scale), round(view_h * scale),
               _VIEW_TOP, left + width, view_h, body))


def data_uri(count, kind, size=100, clef='G', time=None):
    """L'SVG come data: URI, accettato da SongImageBox."""
    svg = build_svg(count, kind, size, clef, time).encode('utf-8')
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
