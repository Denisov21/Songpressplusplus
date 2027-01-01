##############################################################
# Name:         PrintDialog.py
# Purpose:      Tutto il codice di stampa di Songpress++:
#               - SongpressPrintout  (wx.Printout)
#               - PrintManager       (mixin con stato e metodi di stampa)
#               - PrintOptionsDialog (dialog opzioni di stampa ottimizzato)
# Author:       Denisov21
# Created:      2026
# Copyright:    Denisov21 © 2026
#               Basato su Songpress di Luca Allulli (https://www.skeed.it/songpress)
# License:      GNU GPL v2
##############################################################
#
# USO IN SongpressFrame.py
# ────────────────────────
# 1. Aggiungere in cima al file:
#
#       from .PrintDialog import SongpressPrintout, PrintManager
#
# 2. Rimuovere da SongpressFrame.py:
#    • La classe SongpressPrintout   (righe 694-1149)
#    • Il dict  _PAPER_SIZE_MM       (righe 7243-7253)
#    • I metodi _GetPaperSizeMm      (7255-7262)
#    •          OnPageSetup          (7264-7283)
#    •          _reopen_print_options_if_pinned (7286-7316)
#    •          _ask_two_pages_per_sheet        (7318-7491)
#    •          OnPrint              (7493-7525)
#    •          OnPrintPreview       (7527-7758)
#
# 3. Aggiungere PrintManager come base aggiuntiva di SongpressFrame:
#
#       class SongpressFrame(SDIMainFrame, PrintManager):
#           def __init__(self, res):
#               PrintManager.__init__(self)
#               ...
#
##############################################################

import copy
import datetime
import functools
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback

import wx

from .Globals import glb
from .Renderer import Renderer, SongDecorator
from . import KlavierRenderer
from .utils import set_pin_state, safe_set_bitmap
# Controllo della riga «# {print_options: ...}»: la logica vive in
# SyntaxChecker.py (usata anche dal controllo di sintassi dell'editor).
from .SyntaxChecker import (
    PRINT_OPTIONS_SPEC, check_print_options_line, check_print_options_text)

_ = wx.GetTranslation

# ── Diagnostica layout di stampa ──────────────────────────────────────────────
# Attivabile dalla casella «Scrivi log impaginazione» in «Opzioni di stampa»
# (salvata in configurazione). Scrive come viene impaginato il brano in
# songpress_print_debug.log. Su Windows, se Songpress++ è stato installato con
# l'installer (uv tool), il log sta in <cartella di installazione>\logs, cioè
# sulla STESSA unità dell'installazione (non più su C:\...\Temp). Negli altri
# casi (Linux, macOS, avvio da sorgente) si usa la cartella temporanea di
# sistema: /tmp (o $TMPDIR). Utile se un'interruzione di pagina non cade
# dove ci si aspetta.
PRINT_DEBUG = False


def _install_dir():
    """Cartella di installazione dell'installer Windows, oppure None.

    L'installer crea `uv tool install` con UV_TOOL_DIR=<INSTDIR>\\tools, quindi
    l'ambiente Python è <INSTDIR>\\tools\\songpressplusplus e sys.prefix punta lì:
    la cartella di installazione è due livelli sopra. Se la struttura non
    corrisponde (avvio da sorgente, altre installazioni) restituisce None."""
    try:
        prefix = os.path.abspath(sys.prefix)
        tools  = os.path.dirname(prefix)
        if os.path.basename(tools).lower() == 'tools':
            return os.path.dirname(tools)
    except Exception:
        pass
    return None


def _debug_log_path():
    """Percorso del log di impaginazione.

    Windows (installazione da installer): <cartella di installazione>\\logs.
    Altrimenti: cartella temporanea del sistema."""
    name = 'songpress_print_debug.log'
    if wx.Platform == '__WXMSW__':
        base = _install_dir()
        if base:
            return os.path.join(base, 'logs', name)
    return os.path.join(tempfile.gettempdir(), name)


# True = la prossima scrittura riparte da un file vuoto (nuova sessione).
_DBG_RESET = True


def _dbg_new_session():
    """Segna l'inizio di una nuova anteprima/stampa: la prima riga scritta da
    qui in poi azzera il log, così il file non cresce all'infinito e contiene
    solo l'ultima sessione."""
    global _DBG_RESET
    _DBG_RESET = True


def _dbg(msg):
    global _DBG_RESET
    if not PRINT_DEBUG:
        return
    try:
        path = _debug_log_path()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
        except Exception:
            pass
        with open(path, 'w' if _DBG_RESET else 'a', encoding='utf-8') as f:
            if _DBG_RESET:
                # Prima riga del log: data e ora di creazione (nuova sessione)
                f.write('Log creato il %s\n\n'
                        % datetime.datetime.now().strftime('%d/%m/%Y alle %H:%M:%S'))
            f.write(msg + '\n')
        _DBG_RESET = False
    except Exception:
        pass


def _dbg_exc(where):
    """Scrive nel log (se attivo) il traceback dell'eccezione in corso."""
    if PRINT_DEBUG:
        _dbg('%s ERRORE:\n%s' % (where, traceback.format_exc()))


def _open_debug_log_folder():
    """Apre nel file manager la cartella del log (Windows, Linux, macOS).

    Se il file esiste su Windows/macOS viene anche evidenziato; altrimenti si
    apre solo la cartella. Restituisce True se l'apertura è stata avviata."""
    path   = _debug_log_path()
    folder = os.path.dirname(path)
    try:
        if wx.Platform == '__WXMSW__':
            if os.path.isfile(path):
                subprocess.Popen(['explorer', '/select,', os.path.normpath(path)])
            else:
                os.startfile(folder)
            return True
        if wx.Platform == '__WXMAC__':
            subprocess.Popen(['open', '-R', path] if os.path.isfile(path)
                             else ['open', folder])
            return True
        subprocess.Popen(['xdg-open', folder])
        return True
    except Exception:
        pass
    try:
        return bool(wx.LaunchDefaultApplication(folder))
    except Exception:
        return False


# ── Lettura delle impostazioni del driver di sistema ──────────────────────────

def _installed_printers():
    """Nomi delle stampanti installate (solo Windows con pywin32), oppure None."""
    if wx.Platform != '__WXMSW__':
        return None
    try:
        import win32print
        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        names = [p[2] for p in win32print.EnumPrinters(flags, None, 1)]
        return names or None
    except Exception:
        return None


def _read_devmode_info(print_data):
    """
    Legge UNA sola volta le impostazioni reali della stampante selezionata e
    restituisce la tripla (duplex, colore, orientamento).

    Strategia (Windows):
      1. win32print: legge il DEVMODE del driver nativo → fonte più affidabile,
         riflette le impostazioni del pannello del driver (es. Brother). Una
         sola apertura della stampante per tutti e tre i valori (la status bar
         dell'anteprima li rilegge ogni ~1,5 s).
      2. Fallback: wx.PrintData (duplex, colore, orientamento).
    Su macOS / Linux restituisce direttamente i valori wx.

    duplex       : wx.DUPLEX_SIMPLEX | wx.DUPLEX_HORIZONTAL (lato corto) |
                   wx.DUPLEX_VERTICAL (lato lungo)
    colore       : "color" | "mono" | "unknown"
    orientamento : wx.PORTRAIT | wx.LANDSCAPE
    """
    duplex = color = orient = None

    if wx.Platform == '__WXMSW__':
        try:
            import win32print

            # Nome stampante: preferisce quello in print_data, altrimenti default
            printer_name = print_data.GetPrinterName().strip()
            if not printer_name:
                printer_name = win32print.GetDefaultPrinter()

            hprinter = win32print.OpenPrinter(printer_name)
            try:
                # Livello 2 → struttura PRINTER_INFO_2 con DEVMODE
                info = win32print.GetPrinter(hprinter, 2)
            finally:
                win32print.ClosePrinter(hprinter)

            devmode = info.get('pDevMode')
            if devmode is not None:
                # dmDuplex: 1 = simplex, 2 = vertical (long-edge), 3 = horizontal (short-edge)
                dm_duplex = getattr(devmode, 'Duplex', 1)
                if dm_duplex == 2:
                    duplex = wx.DUPLEX_VERTICAL       # rilegatura lato lungo (caso più comune)
                elif dm_duplex == 3:
                    duplex = wx.DUPLEX_HORIZONTAL     # rilegatura lato corto
                else:
                    duplex = wx.DUPLEX_SIMPLEX
                # dmColor: 1 = DMCOLOR_MONOCHROME, 2 = DMCOLOR_COLOR
                dm_color = getattr(devmode, 'Color', None)
                if dm_color == 2:
                    color = "color"
                elif dm_color == 1:
                    color = "mono"
                # dmOrientation: 1 = PORTRAIT, 2 = LANDSCAPE
                dm_orient = getattr(devmode, 'Orientation', None)
                if dm_orient == 2:
                    orient = wx.LANDSCAPE
                elif dm_orient == 1:
                    orient = wx.PORTRAIT
        except Exception:
            pass  # win32print non disponibile o errore → fallback wx sotto
                  # (nessun log: la funzione è interrogata di continuo)

    # ── Fallback: wx.PrintData ────────────────────────────────────────────
    if duplex is None:
        try:
            duplex = print_data.GetDuplex()
        except Exception:
            duplex = wx.DUPLEX_SIMPLEX
    if color is None:
        try:
            color = "color" if print_data.GetColour() else "mono"
        except Exception:
            color = "unknown"
    if orient is None:
        try:
            orient = print_data.GetOrientation()
        except Exception:
            orient = wx.PORTRAIT
    return duplex, color, orient


def _get_duplex_mode(print_data):
    """Modalità duplex reale della stampante (vedi _read_devmode_info)."""
    return _read_devmode_info(print_data)[0]


def _get_color_mode(print_data):
    """Modalità colore reale: "color", "mono" o "unknown"."""
    return _read_devmode_info(print_data)[1]


def _get_orientation(print_data):
    """Orientamento reale: wx.PORTRAIT o wx.LANDSCAPE."""
    return _read_devmode_info(print_data)[2]


def _make_orientation_bitmap(landscape: bool, field_h: int) -> wx.Bitmap:
    """
    Disegna e restituisce un wx.Bitmap che raffigura un foglio A4 stilizzato.

    Portrait:  rettangolo verticale  (proporzione ~√2)
    Landscape: rettangolo orizzontale (stesse dimensioni, ruotato 90°)

    Il bitmap viene disegnato su sfondo trasparente tramite wx.GraphicsContext
    in modo da adattarsi a qualsiasi colore della status bar.

    Parametri
    ----------
    landscape : bool
        True → foglio orizzontale, False → foglio verticale.
    field_h : int
        Altezza in pixel del campo della status bar; l'icona viene
        dimensionata per occuparne circa il 75 %.
    """
    # ── dimensioni icona ──────────────────────────────────────────────────
    icon_h = max(10, int(field_h * 0.75))
    # proporzione A4 ≈ 1 : √2  →  corto = icon_h / √2
    short = max(6, int(icon_h / 1.4142))

    if landscape:
        bmp_w, bmp_h = icon_h, short          # larghezza > altezza
        rect_w, rect_h = icon_h - 2, short - 2
    else:
        bmp_w, bmp_h = short, icon_h          # altezza > larghezza
        rect_w, rect_h = short - 2, icon_h - 2

    bmp = wx.Bitmap(bmp_w, bmp_h, 32)

    # ── disegno tramite GraphicsContext (anti-alias + trasparenza) ────────
    mdc = wx.MemoryDC(bmp)
    gc  = wx.GraphicsContext.Create(mdc)

    # sfondo trasparente
    gc.SetBrush(wx.TRANSPARENT_BRUSH)
    gc.SetPen(wx.TRANSPARENT_PEN)
    gc.DrawRectangle(0, 0, bmp_w, bmp_h)

    # colori
    if landscape:
        fill   = wx.Colour(180, 210, 255)   # azzurro chiaro
        border = wx.Colour( 20, 100, 180)   # blu
    else:
        fill   = wx.Colour(220, 220, 220)   # grigio chiaro
        border = wx.Colour( 80,  80,  80)   # grigio scuro

    gc.SetBrush(wx.Brush(fill))
    gc.SetPen(wx.Pen(border, 1))
    gc.DrawRectangle(1, 1, rect_w, rect_h)

    # angolo ripiegato (dog-ear) in alto a destra — proporzione ~20 % del lato corto
    ear = max(3, int(min(rect_w, rect_h) * 0.22))
    x0  = 1 + rect_w - ear          # x inizio taglio
    y0  = 1                          # y in cima

    # ridisegna solo il corpo del foglio senza l'angolo
    gc.SetBrush(wx.Brush(fill))
    gc.SetPen(wx.Pen(border, 1))
    path = gc.CreatePath()
    path.MoveToPoint(1,            y0)
    path.AddLineToPoint(x0,        y0)
    path.AddLineToPoint(x0 + ear,  y0 + ear)
    path.AddLineToPoint(x0 + ear,  y0 + rect_h)
    path.AddLineToPoint(1,         y0 + rect_h)
    path.CloseSubpath()
    gc.DrawPath(path)

    # triangolino dell'angolo ripiegato (colore leggermente più scuro)
    fold_colour = wx.Colour(
        max(0, fill.Red()   - 40),
        max(0, fill.Green() - 40),
        max(0, fill.Blue()  - 40),
    )
    gc.SetBrush(wx.Brush(fold_colour))
    gc.SetPen(wx.Pen(border, 1))
    fold = gc.CreatePath()
    fold.MoveToPoint(x0,       y0)
    fold.AddLineToPoint(x0 + ear, y0 + ear)
    fold.AddLineToPoint(x0,       y0 + ear)
    fold.CloseSubpath()
    gc.DrawPath(fold)

    mdc.SelectObject(wx.NullBitmap)
    return bmp


def _load_svg_bitmap(svg_path, size=24):
    """
    Carica un file SVG come bitmap vettoriale rasterizzata esattamente a
    size × size pixel (nitida a qualsiasi scala, nessun ridimensionamento
    di un PNG). Usa wx.BitmapBundle.FromSVGFile (wxPython >= 4.1.1 / 4.2).

    Restituisce un wx.Bitmap valido oppure None se l'SVG non esiste o la
    versione di wxPython non supporta gli SVG (il chiamante può ripiegare
    sul PNG).
    """
    try:
        if not os.path.isfile(svg_path):
            return None
        bundle = wx.BitmapBundle.FromSVGFile(svg_path, wx.Size(size, size))
        if not bundle.IsOk():
            return None
        bmp = bundle.GetBitmap(wx.Size(size, size))
        return bmp if bmp.IsOk() else None
    except Exception:
        _dbg_exc('load_svg %s' % svg_path)
        return None


def _icon_svg_png(name, size):
    """Cerca l'icona `name`: prima l'SVG (img/vector/NOME.svg, rasterizzato a
    size x size), altrimenti il PNG (img/NOME.png). Restituisce
    (bitmap_svg | None, percorso_png | None)."""
    bmp = _load_svg_bitmap(glb.AddPath('img/vector/%s.svg' % name), size)
    if bmp is not None:
        return bmp, None
    png = glb.AddPath('img/%s.png' % name)
    return None, (png if os.path.isfile(png) else None)


def _icon_bitmap(name, size=16):
    """Bitmap size x size dell'icona `name` (SVG, ripiego PNG) o None."""
    bmp, png = _icon_svg_png(name, size)
    if bmp is not None:
        return bmp
    if png:
        try:
            img = wx.Image(png, wx.BITMAP_TYPE_PNG)
            if img.GetWidth() != size or img.GetHeight() != size:
                img = img.Scale(size, size, wx.IMAGE_QUALITY_HIGH)
            return wx.Bitmap(img)
        except Exception:
            _dbg_exc('icon_bitmap %s' % png)
    return None


def _orientation_icon(landscape, field_h):
    """Icona 16x16 dell'orientamento del foglio per la barra di stato: SVG
    (img/vector/orient_portrait.svg, orient_landscape.svg), ripiego sul foglio
    disegnato a codice se l'SVG manca o non si carica."""
    bmp = _icon_bitmap('orient_landscape' if landscape else 'orient_portrait', 16)
    if bmp is not None and bmp.IsOk():
        return bmp
    return _make_orientation_bitmap(landscape, field_h)


def _set_button_icon(btn, name, size=16, margins=(4, 0)):
    """Icona `name` sul pulsante `btn` (a sinistra del testo). True se applicata."""
    bmp = _icon_bitmap(name, size)
    if bmp is None or not bmp.IsOk():
        return False
    btn.SetBitmap(bmp)
    btn.SetBitmapPosition(wx.LEFT)
    btn.SetBitmapMargins(*margins)
    return True


def _set_toolbar_icon(btn, name, size):
    """Icona `name` (SVG, ripiego PNG), portata a size x size, su un pulsante
    della barra dell'anteprima. True se un'icona è stata applicata."""
    bmp = _icon_bitmap(name, size)
    if bmp is None or not bmp.IsOk():
        return False
    safe_set_bitmap(btn, bmp, wx.LEFT)
    return True


def _open_driver_settings(print_data, parent_hwnd=None):
    """
    Apre il pannello impostazioni del driver di stampa (DocumentProperties).

    Su Windows prova in ordine:
      1. win32print (pywin32) — usa DEVMODEType allocato correttamente
      2. ctypes puro su winspool.drv — sempre disponibile su Windows
    Su altre piattaforme (o se entrambi falliscono) mostra wx.PageSetupDialog.

    Restituisce il wx.PrintData aggiornato (o quello originale se annullato).
    """

    def _apply_devmode_to_printdata(dm, pd):
        """Copia i campi rilevanti dal DEVMODE (pywin32 object) in wx.PrintData."""
        orient = getattr(dm, 'Orientation', None)
        if orient == 2:
            pd.SetOrientation(wx.LANDSCAPE)
        elif orient == 1:
            pd.SetOrientation(wx.PORTRAIT)

        duplex = getattr(dm, 'Duplex', None)
        if duplex == 2:
            pd.SetDuplex(wx.DUPLEX_VERTICAL)
        elif duplex == 3:
            pd.SetDuplex(wx.DUPLEX_HORIZONTAL)
        elif duplex == 1:
            pd.SetDuplex(wx.DUPLEX_SIMPLEX)

        color = getattr(dm, 'Color', None)
        if color == 2:
            pd.SetColour(True)
        elif color == 1:
            pd.SetColour(False)

        copies = getattr(dm, 'Copies', None)
        if copies is not None and copies > 0:
            pd.SetNoCopies(copies)

        paper = getattr(dm, 'PaperSize', None)
        if paper is not None and paper > 0:
            try:
                pd.SetPaperId(paper)
            except Exception:
                pass

    if wx.Platform == '__WXMSW__':

        # ── Tentativo 1: pywin32 (win32print + pywintypes.DEVMODEType) ─────
        try:
            import win32print
            import win32con
            import pywintypes

            printer_name = print_data.GetPrinterName().strip()
            if not printer_name:
                printer_name = win32print.GetDefaultPrinter()

            hprinter = win32print.OpenPrinter(printer_name)
            try:
                # Prima chiamata: ottieni la dimensione totale del DEVMODE
                # (None, None, 0 → sola query della dimensione)
                dm_size = win32print.DocumentProperties(
                    parent_hwnd or 0, hprinter, printer_name, None, None, 0
                )
                if dm_size <= 0:
                    raise RuntimeError(f"DocumentProperties size query: {dm_size}")

                # Calcola dmDriverExtra = dimensione totale − dimensione fissa
                dm_fixed = pywintypes.DEVMODEType().Size
                driver_extra = max(0, dm_size - dm_fixed)

                # Alloca un DEVMODE con la driverExtra corretta e leggi
                # le impostazioni correnti dal driver (DM_OUT_BUFFER)
                dm = pywintypes.DEVMODEType(driver_extra)
                win32print.DocumentProperties(
                    parent_hwnd or 0, hprinter, printer_name,
                    dm, dm, win32con.DM_OUT_BUFFER
                )

                # Il pannello deve partire dall'orientamento e dal formato carta
                # che il programma sta usando (wx.PrintData), non da quelli di
                # default del driver: altrimenti mostra sempre «Verticale» e
                # confermando si perderebbe l'orientamento scelto in
                # «Imposta pagina».
                try:
                    dm.Orientation = 2 if print_data.GetOrientation() == wx.LANDSCAPE else 1
                    dm.Fields |= win32con.DM_ORIENTATION
                    _pid = print_data.GetPaperId()
                    if _pid and _pid > 0:
                        dm.PaperSize = _pid
                        dm.Fields |= win32con.DM_PAPERSIZE
                except Exception:
                    _dbg_exc('driver_settings: semina DEVMODE (pywin32)')

                # Mostra il pannello del driver con DM_IN_PROMPT
                result = win32print.DocumentProperties(
                    parent_hwnd or 0, hprinter, printer_name,
                    dm, dm,
                    win32con.DM_IN_BUFFER | win32con.DM_OUT_BUFFER | win32con.DM_IN_PROMPT,
                )

                # IDOK = 1
                if result == 1:
                    _apply_devmode_to_printdata(dm, print_data)

            finally:
                win32print.ClosePrinter(hprinter)

            return print_data

        except Exception:
            _dbg_exc('driver_settings (pywin32)')
            # win32print non disponibile o errore → tentativo 2

        # ── Tentativo 2: ctypes puro su winspool.drv ───────────────────────
        try:
            import ctypes
            import ctypes.wintypes as wt

            DM_IN_BUFFER  = 8
            DM_OUT_BUFFER = 2
            DM_IN_PROMPT  = 4

            # Offset nella struttura DEVMODEW (Unicode: dmDeviceName è di 32
            # WCHAR = 64 byte). I valori di prima erano quelli di DEVMODEA.
            _OFF_FIELDS      = 72     # dmFields (DWORD)
            _OFF_ORIENTATION = 76
            _OFF_PAPERSIZE   = 78
            _OFF_COPIES      = 86
            _OFF_COLOR       = 92
            _OFF_DUPLEX      = 94
            DM_ORIENTATION   = 0x1
            DM_PAPERSIZE     = 0x2

            def _short(buf, off):
                return ctypes.c_short.from_buffer_copy(buf[off:off + 2]).value

            winspool = ctypes.WinDLL('winspool.drv', use_last_error=True)

            printer_name = print_data.GetPrinterName().strip()
            if not printer_name:
                buf_size = wt.DWORD(0)
                winspool.GetDefaultPrinterW(None, ctypes.byref(buf_size))
                buf = ctypes.create_unicode_buffer(buf_size.value)
                winspool.GetDefaultPrinterW(buf, ctypes.byref(buf_size))
                printer_name = buf.value

            if not printer_name:
                raise RuntimeError("Nessuna stampante predefinita trovata")

            hprinter = wt.HANDLE()
            if not winspool.OpenPrinterW(printer_name, ctypes.byref(hprinter), None):
                raise ctypes.WinError(ctypes.get_last_error())

            try:
                # Query dimensione
                dm_size = winspool.DocumentPropertiesW(
                    parent_hwnd or 0, hprinter, printer_name, None, None, 0
                )
                if dm_size <= 0:
                    raise RuntimeError(f"DocumentProperties size query: {dm_size}")

                # Leggi impostazioni correnti
                dm_buf = ctypes.create_string_buffer(dm_size)
                ret = winspool.DocumentPropertiesW(
                    parent_hwnd or 0, hprinter, printer_name,
                    dm_buf, None, DM_OUT_BUFFER
                )
                if ret != 1:
                    raise RuntimeError(f"DocumentProperties DM_OUT_BUFFER: {ret}")

                # Semina orientamento e formato carta del programma (vedi il
                # ramo pywin32): senza, il pannello parte dal default del driver.
                try:
                    _flds = ctypes.c_uint32.from_buffer(dm_buf, _OFF_FIELDS)
                    ctypes.c_short.from_buffer(dm_buf, _OFF_ORIENTATION).value = (
                        2 if print_data.GetOrientation() == wx.LANDSCAPE else 1)
                    _flds.value |= DM_ORIENTATION
                    _pid = print_data.GetPaperId()
                    if _pid and _pid > 0:
                        ctypes.c_short.from_buffer(dm_buf, _OFF_PAPERSIZE).value = _pid
                        _flds.value |= DM_PAPERSIZE
                except Exception:
                    _dbg_exc('driver_settings: semina DEVMODE (ctypes)')

                # Mostra dialogo driver
                dm_out = ctypes.create_string_buffer(dm_size)
                ret = winspool.DocumentPropertiesW(
                    parent_hwnd or 0, hprinter, printer_name,
                    dm_out, dm_buf,
                    DM_IN_BUFFER | DM_OUT_BUFFER | DM_IN_PROMPT,
                )

                if ret == 1:
                    orient  = _short(dm_out, _OFF_ORIENTATION)
                    paper   = _short(dm_out, _OFF_PAPERSIZE)
                    copies  = _short(dm_out, _OFF_COPIES)
                    color   = _short(dm_out, _OFF_COLOR)
                    duplex  = _short(dm_out, _OFF_DUPLEX)

                    if orient == 2:
                        print_data.SetOrientation(wx.LANDSCAPE)
                    elif orient == 1:
                        print_data.SetOrientation(wx.PORTRAIT)
                    if paper > 0:
                        try:
                            print_data.SetPaperId(paper)
                        except Exception:
                            pass
                    if copies > 0:
                        print_data.SetNoCopies(copies)
                    if color == 2:
                        print_data.SetColour(True)
                    elif color == 1:
                        print_data.SetColour(False)
                    if duplex == 2:
                        print_data.SetDuplex(wx.DUPLEX_VERTICAL)
                    elif duplex == 3:
                        print_data.SetDuplex(wx.DUPLEX_HORIZONTAL)
                    elif duplex == 1:
                        print_data.SetDuplex(wx.DUPLEX_SIMPLEX)

            finally:
                winspool.ClosePrinter(hprinter)

            return print_data

        except Exception:
            _dbg_exc('driver_settings (ctypes)')
            # ctypes fallito → fallback wx

    # ── Fallback: wx.PageSetupDialog (non-Windows o entrambi i tentativi falliti)
    # SetSetupDialog() è stato rimosso in wxPython 4.x (Phoenix).
    pdd = wx.PageSetupDialogData(print_data)
    dlg = wx.PageSetupDialog(None, pdd)
    try:
        if dlg.ShowModal() == wx.ID_OK:
            print_data = wx.PrintData(dlg.GetPageSetupData().GetPrintData())
    finally:
        dlg.Destroy()
    return print_data


# ── Costanti ──────────────────────────────────────────────────────────────────

_GAP = 8          # margine interno dialogo (px)
_PREVIEW_ICON_SIZE = 24   # lato (px) predefinito delle icone dell'anteprima

_PAPER_SIZE_MM = {
    wx.PAPER_A3:        (297.0, 420.0),
    wx.PAPER_A4:        (210.0, 297.0),
    wx.PAPER_A5:        (148.0, 210.0),
    wx.PAPER_B4:        (250.0, 354.0),
    wx.PAPER_B5:        (176.0, 250.0),
    wx.PAPER_LETTER:    (215.9, 279.4),
    wx.PAPER_LEGAL:     (215.9, 355.6),
    wx.PAPER_TABLOID:   (279.4, 431.8),
    wx.PAPER_EXECUTIVE: (184.1, 266.7),
}

class _BusySpinner(wx.Panel):
    """Rotella «in corso» disegnata a codice (12 raggi che sfumano), colore
    arancione. wx.ActivityIndicator non permette di scegliere il colore (su
    GTK è il GtkSpinner del tema) e, se la finestra è disabilitata, viene
    disegnato sbiadito; questo controllo si disegna da solo e ha lo stesso
    aspetto su Windows, Linux e macOS.

    Stessa interfaccia essenziale di wx.ActivityIndicator: Start() / Stop();
    Show() / Hide() sono quelli di wx.Window. L'animazione è guidata da un
    wx.Timer, quindi gira solo se il ciclo eventi viene servito (lo fa
    _fit_tick di PrintOptionsDialog)."""

    _SPOKES  = 12
    _TICK_MS = 70
    COLOUR   = wx.Colour(235, 120, 0)        # arancione

    def __init__(self, parent, size=24, colour=None):
        wx.Panel.__init__(self, parent, size=wx.Size(size, size),
                          style=wx.BORDER_NONE)
        self.SetMinSize(wx.Size(size, size))
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self._colour = colour if colour is not None else self.COLOUR
        self._step   = 0
        self._timer  = wx.Timer(self)
        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_ERASE_BACKGROUND, lambda e: None)
        self.Bind(wx.EVT_TIMER, self._on_timer, self._timer)
        self.Bind(wx.EVT_WINDOW_DESTROY, self._on_destroy)

    def Start(self):
        if not self._timer.IsRunning():
            self._timer.Start(self._TICK_MS)

    def Stop(self):
        if self._timer.IsRunning():
            self._timer.Stop()

    def _on_destroy(self, evt):
        self.Stop()
        evt.Skip()

    def _current_step(self):
        # Posizione legata al TEMPO, non ai tick del timer: se il calcolo
        # blocca il ciclo eventi per un po', al prossimo disegno la rotella
        # salta alla posizione giusta invece di riprendere da dov'era.
        return int(time.monotonic() * 1000.0 / self._TICK_MS) % self._SPOKES

    def Tick(self):
        """Ridisegna subito (da chiamare ogni volta che si cede il controllo)."""
        self.Refresh()
        self.Update()

    def _on_timer(self, evt):
        self.Tick()

    def _on_paint(self, evt):
        dc = wx.PaintDC(self)
        dc.SetBackground(wx.Brush(self.GetParent().GetBackgroundColour()))
        dc.Clear()
        try:
            gc = wx.GraphicsContext.Create(dc)
        except Exception:
            return
        if gc is None:
            return
        w, h  = self.GetClientSize()
        cx, cy = w / 2.0, h / 2.0
        r_out = max(2.0, min(w, h) / 2.0 - 1.0)
        r_in  = r_out * 0.5
        n     = self._SPOKES
        r, g, b = self._colour.Red(), self._colour.Green(), self._colour.Blue()
        step = self._current_step()
        for i in range(n):
            age   = (step - i) % n                # 0 = raggio in testa
            alpha = max(40, int(255 * (1.0 - age / float(n))))
            pen   = wx.Pen(wx.Colour(r, g, b, alpha), max(2, int(r_out / 5)))
            pen.SetCap(wx.CAP_ROUND)
            gc.SetPen(pen)
            a = 2.0 * math.pi * i / n
            gc.StrokeLine(cx + r_in  * math.sin(a), cy - r_in  * math.cos(a),
                          cx + r_out * math.sin(a), cy - r_out * math.cos(a))


_PAPER_SIZE_CACHE = {}    # paper_id -> (w, h) già risolti fuori tabella


def _paper_size_mm(paper_id):
    """(larghezza, altezza) in mm, in verticale, del formato carta `paper_id`.

    Prima la tabella _PAPER_SIZE_MM; per gli altri formati (A6, buste, ...)
    la misura si chiede al database carta di wx; se manca anche lì si ripiega
    su A4 (e lo si scrive nel log di impaginazione)."""
    size = _PAPER_SIZE_MM.get(paper_id) or _PAPER_SIZE_CACHE.get(paper_id)
    if size:
        return size
    try:
        pdd = wx.PageSetupDialogData()
        pdd.SetPaperId(paper_id)
        pdd.CalculatePaperSizeFromId()
        sz = pdd.GetPaperSize()                       # millimetri
        w, h = float(sz.GetWidth()), float(sz.GetHeight())
        if w > 0 and h > 0:
            size = (min(w, h), max(w, h))
    except Exception:
        _dbg_exc('paper_size id=%s' % paper_id)
    if not size:
        _dbg('paper_size id=%s sconosciuto: ripiego su A4' % paper_id)
        size = (210.0, 297.0)
    _PAPER_SIZE_CACHE[paper_id] = size
    return size


# ══════════════════════════════════════════════════════════════════════════════
# SongpressPrintout
# ══════════════════════════════════════════════════════════════════════════════

def _with_kbd_scale(fn):
    """Esegue il metodo con la dimensione tastiere scelta per la stampa
    (opzione `kbd=` / casella «Dimensione tastiere»). Se il printout non ha un
    valore proprio (None) resta quello delle preferenze. Il valore precedente
    viene sempre ripristinato, così l'anteprima nell'editor non cambia."""
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        pct = getattr(self, '_kbd_scale', None)
        if pct is None:
            return fn(self, *args, **kwargs)
        prev = KlavierRenderer.get_keyboard_scale_pct()
        KlavierRenderer.set_keyboard_scale_pct(pct)
        try:
            return fn(self, *args, **kwargs)
        finally:
            KlavierRenderer.set_keyboard_scale_pct(prev)
    return wrapper


class _OneLineBlock(object):
    """Blocco fittizio con UNA sola riga del brano. Serve a chiedere a
    SongDecorator._BlockBeatsTop il bordo alto della fascia battiti + note
    ({beats_time}, {voicing}) di quella riga: il metodo guarda solo
    `boxes` e `marginTop` del blocco."""

    def __init__(self, block, line):
        self.boxes = [line]
        self.marginTop = block.marginTop


class SongpressPrintout(wx.Printout):
    """
    Printout per Songpress++.

    Supporta interruzioni di pagina esplicite tramite il comando {new_page}:
    il testo viene suddiviso in segmenti, ognuno stampato su una o più pagine.
    All'interno di ciascun segmento il contenuto scorre automaticamente se
    supera l'altezza della pagina.
    """

    _SCREEN_PPI = 96

    def __init__(self, frame_obj, title="Song", two_pages_per_sheet=False,
                 font_scale=100, force_full=False, kbd_scale=None,
                 h_center=False, page_pos=0, page_start=1):
        wx.Printout.__init__(self, title)
        # Numero di pagina (facoltativo), in basso: 0 = nessuno, 1 = a
        # sinistra, 2 = al centro, 3 = a destra. Si numerano le pagine
        # LOGICHE (con «2 pagine per foglio» ogni metà ha il suo numero);
        # il primo numero è `page_start`.
        self._page_pos          = int(page_pos or 0)
        self._page_start        = int(page_start or 1)
        # Posizione orizzontale del contenuto: False = a sinistra (margine),
        # True = centrato nella pagina/colonna. Solo con 1 colonna di testo.
        # Con «2 pagine per foglio» la posizione non si applica (resta a sinistra).
        self._h_center          = bool(h_center) and not two_pages_per_sheet
        self._seg_w_px          = {}     # seg_idx -> larghezza reale (px schermo)
        # Dimensione tastiere (%) solo per questa stampa; None = preferenze
        self._kbd_scale         = kbd_scale
        self.frame_obj          = frame_obj
        self.two_pages_per_sheet = two_pages_per_sheet
        # «Ogni parte {new_page} su un nuovo foglio» (solo con 2 pagine)
        self._per_part = bool(two_pages_per_sheet) and bool(
            getattr(frame_obj, '_sheet_per_part', False))
        self._font_scale        = font_scale / 100.0
        # force_full=True → ignora la selezione e stampa sempre l'intero documento
        self._force_full        = force_full
        self._page_offsets      = None   # list of (segment_idx, y_offset_px)
        self._page_clip_px      = None   # per pagina: altezza max (px schermo) o None
        self._segments          = None   # list of text strings (split on {new_page})
        self._scale_x           = None
        self._scale_y           = None
        self._margin_du         = None
        self._usable_w_du       = None
        self._song_info         = None   # (full_song, sel_text)
        self._col_h_px          = 0      # altezza colonna testo in px schermo (0 = illimitata)
        self._seg_verse_start   = {}     # seg_idx -> (verseCount, labelCount, chorusCount)
        self._col_w_du          = None
        self._gap_du            = None
        # Dimensione pagina in device-unit COERENTE con dc.GetPPI(): calcolata
        # una sola volta in _ensure_layout e riusata in _render_logical_page e
        # OnPrintPage, così tutti i calcoli restano nello stesso frame.
        self._page_w_du         = None
        self._page_h_du         = None
        # Cache dei render per (segmento, scala, limite tastiere): vedi _seg_info.
        self._render_cache      = {}
        # Callback facoltativa (senza argomenti) richiamata prima di ogni
        # render pesante: «Adatta» la usa per far girare la rotella.
        self._progress          = None

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _mm_to_du(self, mm, ppi):
        return int(mm * ppi / 25.4)

    def _page_size_du(self, ppi_x, ppi_y):
        """Dimensione pagina (larghezza, altezza) in device-unit coerenti con `ppi`.

        FIX Linux (wxGTK)
        ─────────────────
        Su GTK, in anteprima di stampa, GetPageSizePixels() restituisce i pixel
        a risoluzione STAMPANTE, mentre dc.GetPPI() (usato per margini e scala)
        restituisce i DPI dello SCHERMO. Mescolare le due unità falsava altezza
        utile, numero di pagine, «colonne per pagina» e «pagine per foglio».

        Ricaviamo quindi la dimensione dalla misura in mm (GetPageSizeMM(),
        indipendente dalla risoluzione) usando gli STESSI ppi del resto del
        layout. Fallback ai pixel nativi se la misura in mm non è disponibile.
        """
        try:
            w_mm, h_mm = self.GetPageSizeMM()
        except Exception:
            w_mm, h_mm = 0, 0
        if w_mm and h_mm:
            return (int(round(w_mm * ppi_x / 25.4)),
                    int(round(h_mm * ppi_y / 25.4)))
        return self.GetPageSizePixels()

    @staticmethod
    def _split_on_new_page(text):
        """
        Divide il testo su comandi {new_page} / {np} (case-insensitive).
        Le righe commentate con '#' vengono ignorate.
        Restituisce una lista di segmenti (almeno uno).
        """
        cmd_pat     = re.compile(r'\{\s*(?:new_page|np)\s*\}', re.IGNORECASE)
        comment_pat = re.compile(r'^\s*#')

        split_positions = []
        offset = 0
        for line in text.splitlines(keepends=True):
            if not comment_pat.match(line):
                for m in cmd_pat.finditer(line):
                    split_positions.append((offset + m.start(), offset + m.end()))
            offset += len(line)

        if not split_positions:
            return [text]

        parts = []
        prev = 0
        for start, end in split_positions:
            parts.append(text[prev:start])
            prev = end
        parts.append(text[prev:])

        return [p for p in parts if p.strip()] or [text]

    def _make_renderer(self):
        # Una copia: pref.decorator e' condiviso con la pagina Songpress++, che
        # non deve prendere le impostazioni valide solo su carta
        decorator = (
            copy.copy(self.frame_obj.pref.decorator)
            if self.frame_obj.pref.labelVerses
            else SongDecorator()
        )
        decorator.chord_sup_print = True   # DO7: apice piu' marcato
        r = Renderer(
            self.frame_obj.pref.format,
            decorator,
            self.frame_obj.pref.notations,
        )
        r.tempoDisplay    = getattr(self.frame_obj.pref, 'tempoDisplay',    0)
        r.timeDisplay     = getattr(self.frame_obj.pref, 'timeDisplay',     True)
        r.keyDisplay      = getattr(self.frame_obj.pref, 'keyDisplay',      True)
        r.tempoIconSize   = getattr(self.frame_obj.pref, 'tempoIconSize',   24)
        if hasattr(self.frame_obj, '_getTempoIconColour'):
            r.tempoIconColour = self.frame_obj._getTempoIconColour()
        r.gridDisplayMode = getattr(self.frame_obj.pref, 'gridDisplayMode', 'pipe')
        r.gridDefaultLabel = getattr(self.frame_obj.pref, 'gridDefaultLabel', None)
        r.gridSizeDir     = getattr(self.frame_obj.pref, 'gridSizeDir',     'both')
        r.columns         = (getattr(self, '_columns_override', None)
                             or getattr(self.frame_obj, '_columns_per_page', 1))
        r.columnHeight    = getattr(self, '_col_h_px', 0)
        # Imposta la directory del documento per risolvere i percorsi relativi
        # delle immagini ({image: intro.png} → cerca nella stessa cartella del .crd)
        doc_path = getattr(self.frame_obj, 'document', None)
        r._document_dir = os.path.dirname(doc_path) if doc_path else ''
        return r

    def _prepare_segments(self):
        """Testo da stampare (selezione o intero brano) diviso in segmenti
        {new_page}. Imposta self._song_info e self._segments."""
        start, end  = self.frame_obj.text.GetSelection()
        # Se force_full è attivo, oppure non c'è selezione → stampa intero documento
        full_song   = self._force_full or (start == end)
        # Stessi filtri della pagina Songpress ({meta:}, opzioni di
        # visualizzazione, 'Nessun accordo')
        full_text   = self.frame_obj._filter_display_text(
            self.frame_obj.text.GetText())

        if full_song:
            sel_text = full_text
        else:
            # Estrae direttamente il testo selezionato, così i comandi
            # {start_of_grid}, {start_chorus}, ecc. presenti nella selezione
            # vengono inclusi senza dipendere dal filtraggio per numero di riga.
            sel_text = self.frame_obj._filter_selection_text()

        self._song_info = (full_song, sel_text)

        if full_song:
            self._segments = self._split_on_new_page(full_text)
        else:
            self._segments = [sel_text]

    def _scaled_mdc(self):
        """DC di misura con la STESSA scala utente usata per disegnare.

        FIX — impaginazione calcolata su metriche diverse da quelle di
        stampa. Le altezze di riga si misurano con GetTextExtent: su un DC a
        scala 1 il font è agganciato alla griglia dei pixel schermo e le righe
        risultano più alte (~1.7%) di quando il DC è in scala di stampa. Il
        Renderer ricalcola il layout dentro Draw() col DC reale, quindi i
        blocchi finivano ~16 px più in alto di quanto previsto dai punti di
        interruzione (il primo accordo di un blocco a fine pagina cadeva
        sopra il taglio, con i suoi numeri dei battiti nella pagina
        sbagliata). Misurando con la scala finale, layout e pagine coincidono."""
        d = wx.MemoryDC(wx.Bitmap(1, 1))
        try:
            d.SetUserScale(self._scale_x or 1.0, self._scale_y or 1.0)
        except Exception:
            pass
        return d

    @_with_kbd_scale
    def compute_fit_scale(self, columns, paper_mm, margins_mm,
                          block_aware=False, ppi=600, shrink=None,
                          min_margin_mm=5.0, progress=None):
        """Scala (frazione di 1.0) da impostare nella casella Scala perché il
        brano entri nelle pagine del foglio senza essere tagliato, tenendo
        conto di «pagine per foglio», «colonne per pagina» e di «Non spezzare
        strofe e ritornelli».

        columns       : 1 o 2 colonne di testo per pagina
        paper_mm      : (larghezza, altezza) del foglio in mm, orientamento incluso
        margins_mm    : (alto, basso, sinistro, destro) in mm
        shrink        : casella «Non spezzare strofe e ritornelli» attiva. Con 1
                        colonna i blocchi non si spezzano fra due pagine (e
                        questo consuma più spazio); con la casella attiva la
                        stampa può anche stringere i margini fino a
                        `min_margin_mm` per recuperare un piccolo sbordo, e il
                        calcolo ne tiene conto.
        block_aware   : vecchio nome di `shrink`, usato solo se `shrink` è None

        Spazio disponibile: il MINIMO numero di fogli. Ogni parte del brano
        ({new_page}) inizia in una nuova pagina; con «2 pagine per foglio» due
        parti stanno affiancate sullo stesso foglio (una per pagina), una parte
        sola può occuparle entrambe. Conta il totale delle pagine, non quelle
        della singola parte. Con «ogni parte su un nuovo foglio» invece ciascuna
        parte ha un foglio tutto suo (2 pagine). Con 2 colonne ogni pagina ne ha due (altezza di colonna fissa).

        Come ragiona la stampa (vedi _ensure_layout):
          • scala effettiva  E = min(scala impostata, E_larghezza): se il
            brano è più largo dello spazio (mezza pagina con «2 pagine», una
            colonna con «2 colonne») la stampa lo riduce DA SOLA in larghezza;
          • il numero di pagine si ricava impaginando COME la stampa: a blocchi
            con «Non spezzare…» e 1 colonna, altrimenti a altezza fissa con le
            guardie dei battiti (_paginate_fixed). Una tastiera spostata nella
            pagina dopo può richiedere una pagina in più.
        Si cerca la scala INTERA più alta (50-100%) che entra: stima analitica
        come limite superiore, poi ricerca binaria sulle misure reali.
        Ogni segmento viene renderizzato una sola volta per scala (_seg_info).

        Ritorna (scala_da_impostare, scala_effettiva, pagine_disponibili,
        pagine_usate, E_larghezza, E_altezza, altezza_utile_px, altezza_max_px).
        pagine_usate è None se non si riesce a rientrare nemmeno al minimo."""
        if shrink is None:
            shrink = bool(block_aware)
        shrink = bool(shrink)
        block_aware = shrink and columns < 2

        w_mm, h_mm = paper_mm
        mt, mb, ml, mr = margins_mm
        usable_h_mm = max(1.0, h_mm - mt - mb)
        usable_w_mm = max(1.0, w_mm - ml - mr)
        n_pages = 2 if self.two_pages_per_sheet else 1
        if self.two_pages_per_sheet:
            usable_w_mm = max(1.0, (usable_w_mm - 5.0) / 2.0)
        text_w_mm = max(1.0, (usable_w_mm - 8.0) / 2.0) if columns >= 2 \
            else usable_w_mm
        px = self._SCREEN_PPI / 25.4          # px logici per mm
        usable_h_logical = usable_h_mm * px
        text_w_logical = text_w_mm * px
        # Margini che la stampa può recuperare (solo con «Non spezzare…» attiva):
        # alto e basso, ciascuno fino a min_margin_mm.
        red_mm = (max(0.0, mt - min_margin_mm)
                  + max(0.0, mb - self._min_bottom_mm(min_margin_mm))) \
            if shrink else 0.0
        red_logical = red_mm * px
        self._col_h_px = usable_h_logical if columns >= 2 else 0
        self._columns_override = columns
        self._prepare_segments()
        self._render_cache = {}
        skip_blank = getattr(self.frame_obj, '_remove_blank_pages', False)
        n_parts = [1]       # parti stampate (aggiornato da measure)

        def capacity():
            """Pagine logiche del minimo numero di fogli possibile."""
            return int(math.ceil(n_parts[0] / float(n_pages))) * n_pages

        def measure(E):
            """(wmax, hmax, pagine_totali) alla scala effettiva E."""
            if progress is not None:
                progress()      # lascia girare la rotella di «Adatta»
            self._scale_x = self._scale_y = ppi / self._SCREEN_PPI * E
            mdc = self._scaled_mdc()
            limit = int(math.ceil(usable_w_mm * px / E))
            wmax = hmax = 1.0
            segs = []
            vc = lc = cc = 0
            for idx, seg_text in enumerate(self._segments):
                self._seg_verse_start[idx] = (vc, lc, cc)
                info = self._seg_info(idx, seg_text, mdc, limit=limit,
                                      breaks=block_aware, guards=not block_aware)
                vc, lc, cc = info['end_counts']
                wmax = max(wmax, float(info['w']))
                hmax = max(hmax, float(info['h']))
                segs.append(info)

            # Altezza di pagina in px del brano (a margini pieni); con
            # «Non spezzare…» la stampa può alzarla stringendo i margini
            # (_ensure_layout, fasi 1 e 2).
            base_ppp = usable_h_logical / E
            ppp = base_ppp
            if red_logical > 0:
                red_px = red_logical / E
                ovf = max((math.fmod(i['h'], base_ppp) if i['h'] > base_ppp
                           else 0.0) for i in segs)
                grow = (self._block_grow_px(
                            [(i['h'], i['ys']) for i in segs], base_ppp, red_px)
                        if block_aware else 0.0)
                if grow > 0:
                    ppp = base_ppp + grow           # blocchi: stessa logica di _compute_layout
                elif ovf > 0:
                    if ovf <= red_px:
                        ppp = base_ppp + ovf        # fase 1: basta poco
                    elif block_aware:
                        # fase 2: solo se un blocco è più alto di una pagina
                        tallest = 0.0
                        for i in segs:
                            edges = [0.0] + list(i['ys']) + [float(i['h'])]
                            tallest = max([tallest] + [e1 - e0 for e0, e1
                                                       in zip(edges, edges[1:])])
                        if tallest > base_ppp:
                            ppp = base_ppp + red_px
                    # 2 colonne: oltre la fase 1 la stampa non cambia nulla

            pages = count = 0
            for info in segs:
                if skip_blank and info['h'] <= 2:
                    continue
                count += 1
                if block_aware:
                    n = len(self._paginate_blocks(info['h'], ppp, info['ys']))
                else:
                    n = len(self._paginate_fixed(info['h'], ppp, info['guards']))
                # un foglio per parte: conta la parte con più pagine
                pages = max(pages, n) if self._per_part else pages + n
            n_parts[0] = 1 if self._per_part else max(1, count)
            return wmax, hmax, max(1, pages)

        try:
            # 1) Stima analitica (limite superiore): larghezza e altezza
            #    dipendono poco dalla scala, quindi bastano poche iterazioni.
            E = 1.0
            fs = 1.0
            e_w = e_h = 1.0
            hmax = 1.0
            for _it in range(5):
                wmax, hmax, pages = measure(E)
                e_w = text_w_logical / wmax
                # la parte più alta ha al massimo le pagine non prese dalle altre
                e_h = ((capacity() - n_parts[0] + 1)
                       * (usable_h_logical + red_logical) / hmax)
                fs  = 1.0 if e_w <= e_h else e_h
                E_new = min(min(fs, 1.0), e_w)
                if abs(E_new - E) < 0.005:
                    E = E_new
                    break
                E = max(0.05, E_new)

            def fits(pct):
                """(entra?, scala effettiva, pagine) con scala impostata pct%."""
                E_p = min(pct / 100.0, e_w)
                _w, _h, n = measure(E_p)
                return n <= capacity(), E_p, n

            fs_hi = min(fs, 1.0)
            hi_pct = int(math.floor(fs_hi * 100.0 + 1e-6))
            if hi_pct < 50:
                # Nemmeno la stima ottimistica arriva al minimo: non entra.
                return (fs_hi, E, capacity(), None, e_w, e_h,
                        usable_h_logical, hmax)

            # 2) Verifica con l'impaginazione vera. Se la stima non entra
            #    (blocchi, tastiere), ricerca binaria sulle percentuali intere
            #    fra il minimo (50) e la stima.
            ok, E_best, used = fits(hi_pct)
            best = hi_pct
            if not ok:
                ok50, E50, used50 = fits(50)
                if not ok50:
                    return (0.5, E50, capacity(), None, e_w, e_h,
                            usable_h_logical, hmax)
                lo, hi = 50, hi_pct - 1
                best, E_best, used = 50, E50, used50
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    ok_m, E_m, used_m = fits(mid)
                    if ok_m:
                        lo, best, E_best, used = mid, mid, E_m, used_m
                    else:
                        hi = mid - 1
            return (best / 100.0, E_best, capacity(), used, e_w, e_h,
                    usable_h_logical, hmax)
        finally:
            self._render_cache = {}

    @staticmethod
    def _ink_bottom(box, margin_top):
        """Fondo (px schermo) dell'ultima riga di un blocco di testo, senza il
        margine inferiore né la spaziatura tra blocchi. None se il box non è un
        blocco di righe (immagine, griglia) o se le misure non sono disponibili."""
        try:
            ln = box.boxes[-1]
            return float(margin_top + box.y + box.marginTop
                         + ln.y + ln.GetTotalHeight())
        except Exception:
            return None

    def _breaks_from_renderer(self, r, seg_idx, seg_h, mdc):
        """Altezze (px schermo) dove si può interrompere la pagina.

        `r` è il Renderer che ha appena eseguito Render() del segmento
        `seg_idx` con il DC `mdc` (lo fa _seg_info, che mette il risultato
        in cache).

        Dopo Renderer.Render() ogni blocco del brano (titolo, strofa,
        ritornello, griglia, immagine…) conosce la propria posizione verticale
        `y`: l'inizio di ciascun blocco (tranne il primo) è un punto valido
        dove andare a capo di pagina. Si usa la stessa formula
        `song.marginTop + block.y` di Renderer.page_break_ys, quindi coincide
        con il layout realmente disegnato. Il punto è alzato di qualche pixel (PAD)
        per non tagliare la cornice/etichetta che il decorator disegna appena
        sopra il blocco.
        Restituisce una lista ordinata (eventualmente vuota)."""
        # La riga dei battiti ({beats_time}, i numeri sopra gli accordi) viene
        # disegnata SOPRA l'inizio del blocco (circa 12 px logici): il punto
        # di interruzione va quindi messo piu' in alto di block.y, ma mai sopra
        # il fondo del blocco precedente.
        PROTRUDE = 24
        # FIX — numeri dei battiti del primo accordo del blocco che finivano
        # in fondo alla pagina PRECEDENTE.
        # ────────────────────────────────────────────────────────────────────
        # Il limite `fondo del blocco precedente + margini` può cadere SOTTO la
        # banda dei battiti del blocco successivo: la pagina finiva dopo i
        # numeri, che restavano in fondo alla colonna sinistra e mancavano in
        # cima a quella destra. Ora la banda reale dei battiti si chiede al
        # decorator (_BlockBeatsTop, la stessa usata per il segno di
        # interruzione di pagina) e il punto di interruzione sale sopra di
        # essa. Come limite inferiore resta il fondo dell'ULTIMA RIGA del
        # blocco precedente (non la sua scatola con margini e spaziatura).
        try:
            margin_top = getattr(r.song, 'marginTop', 0) or 0
            ys = []
            prev = None
            # _BlockBeatsTop misura i font dei battiti: serve il dc, che
            # Render() ha già azzerato. Lo si ripristina a None alla fine.
            r.sd.dc = mdc
            try:
                for box in r.song.boxes:
                    by = getattr(box, 'y', None)
                    if by is None:
                        continue
                    top = float(margin_top + by)
                    y = top - PROTRUDE
                    prev_bottom = None
                    prev_ink = None
                    if prev is not None:
                        try:
                            prev_bottom = (float(margin_top + prev.y)
                                           + float(prev.GetTotalHeight()) + 2.0)
                            y = max(y, prev_bottom)
                        except Exception:
                            prev_bottom = None
                        prev_ink = self._ink_bottom(prev, margin_top)
                    # Banda dei battiti del blocco: il break deve stare sopra.
                    beats_top = None
                    try:
                        beats_top = r.sd._BlockBeatsTop(box, top)
                    except Exception:
                        beats_top = None
                    if beats_top is not None:
                        if prev_ink is not None:
                            floor = prev_ink
                        elif prev_bottom is not None:
                            floor = prev_bottom - 2.0
                        else:
                            floor = None
                        bt = float(beats_top)
                        if floor is not None and floor < bt:
                            # Metà strada fra l'ultima riga e i numeri: lascia
                            # margine da entrambi i lati, anche con gli
                            # arrotondamenti in pixel dell'anteprima.
                            y = min(floor + 1.0, (floor + bt) / 2.0)
                        else:
                            y = bt - 2.0
                    _dbg('  break blk top=%.1f beats_top=%s prev_bottom=%s '
                         'prev_ink=%s -> y=%.1f'
                         % (top, beats_top, prev_bottom, prev_ink, y))
                    prev = box
                    if 0 < y < seg_h - 0.5 and (not ys or y > ys[-1] + 0.5):
                        ys.append(y)
            finally:
                r.sd.dc = None
            for ky in self._kbd_breaks(r, seg_h):
                if not any(abs(ky - y0) < 1.0 for y0 in ys):
                    ys.append(ky)
            _dbg('block_breaks seg=%d h=%s marginTop=%s ys=%s'
                 % (seg_idx, seg_h, margin_top, sorted(ys)))
            return sorted(ys)
        except Exception:
            _dbg('block_breaks seg=%d ERRORE:\n%s' % (seg_idx, traceback.format_exc()))
            return []

    def _kbd_breaks(self, r, seg_h):
        """Punti di interruzione validi per la sezione «Accordi» (tastiere).

        La sezione e' accodata dopo l'ultimo blocco da PostDrawSong, quindi
        nessun blocco ne segnala l'inizio: senza questi punti la pagina viene
        tagliata a meta' di una riga di tastiere. Restituisce le y (px schermo)
        dell'inizio della sezione e di ogni riga di tastiere, ricavate dal
        fondo del segmento con la stessa geometria di draw_klavier_section."""
        try:
            if not getattr(r.sd, 'showKlavier', False):
                return []
            kl = getattr(r.song, 'klavier_list', None)
            if not kl:
                return []
            white_w, kbd_w, kbd_h, pad_x, pad_y = KlavierRenderer._section_metrics()
            row_h = 34 + kbd_h + pad_y
            start_x = int(r.song.marginLeft)
            content_w = r.song.GetTotalWidth() - start_x
            max_x = start_x + KlavierRenderer._effective_row_w(content_w, start_x, kbd_w)
            rows, cur_x, force = 1, start_x, False
            first = True
            for entry in kl:
                if KlavierRenderer.has_new_row(entry):
                    force = True
                name, fmap, hand = KlavierRenderer.parse_fingering(entry)
                if name is None:
                    continue
                if force and cur_x > start_x:
                    cur_x = start_x
                    rows += 1
                force = False
                if cur_x + kbd_w > max_x and not first:
                    cur_x = start_x
                    rows += 1
                first = False
                cur_x += kbd_w + pad_x
            extra = 46 + rows * row_h + 20
            sec_top = float(seg_h) - extra
            ys = [sec_top + 4.0]
            for i in range(1, rows):
                ys.append(sec_top + 10 + 36 + i * row_h - 4.0)
            return [y for y in ys if 0 < y < seg_h - 0.5]
        except Exception:
            _dbg('kbd_breaks ERRORE:\n%s' % traceback.format_exc())
            return []

    @staticmethod
    def _line_ink(box, ln, top):
        """(cima, fondo) in px schermo di ciò che la riga `ln` del blocco `box`
        disegna col testo e gli accordi (senza la fascia di battiti/note e senza
        la spaziatura vuota sopra e sotto). None se la riga e' vuota o le misure
        non sono disponibili. Stesse coordinate di SongDecorator.DrawBoxes."""
        try:
            base = top + box.marginTop + ln.y + ln.marginTop
            tops, bottoms = [], []
            for t in ln.boxes:
                ty = base + t.y + t.marginTop
                tops.append(float(ty))
                bottoms.append(float(ty + t.h))
            if not tops:
                return None
            return min(tops), max(bottoms)
        except Exception:
            return None

    def _guards_from_renderer(self, r, seg_idx, mdc, _sh):
        """Per il taglio a altezza fissa (senza «Non spezzare strofe e ritornelli»):
        lista di (y_inizio_riga, y_fondo_riga) per OGNI riga del brano. Se il
        taglio di pagina cade dentro una riga, la riga intera (con la fascia
        sopra gli accordi: note {voicing:} subito sopra il nome e numeri dei
        battiti {beats_time} sopra le note) passa alla pagina dopo: testo,
        accordi, voicing e battiti restano sempre sulla stessa pagina.

        FIX — prima si proteggeva solo la banda dei battiti della PRIMA riga di
        ogni blocco: un taglio fra la 2ª e la 3ª riga di un ritornello lasciava
        i numeri della 3ª in fondo alla pagina e gli accordi in cima alla
        successiva. La banda di una riga sta nel box della riga stessa
        (LayoutComposeLine) oppure, con {linespacing: N rel}, sporge sopra di
        esso: il suo bordo alto si chiede a SongDecorator._BlockBeatsTop con un
        blocco fittizio che contiene solo quella riga."""
        guards = []
        try:
            margin_top = getattr(r.song, 'marginTop', 0) or 0
            r.sd.dc = mdc
            try:
                prev_ink = None
                for box in r.song.boxes:
                    by = getattr(box, 'y', None)
                    lines = getattr(box, 'boxes', None)
                    if by is None or not lines:
                        continue
                    top = float(margin_top + by)
                    for i, ln in enumerate(lines):
                        ink = self._line_ink(box, ln, top)
                        if ink is None:
                            continue
                        v0, v1 = ink
                        # Fascia battiti + note sopra gli accordi di QUESTA riga
                        try:
                            band = r.sd._BlockBeatsTop(_OneLineBlock(box, ln), top)
                        except Exception:
                            band = None
                        if band is not None and float(band) < v0:
                            v0 = float(band)
                        # Prima riga del blocco: anche il riquadro dell'etichetta
                        # («Rit.», numero della strofa) sta appena sopra
                        if i == 0:
                            v0 = min(v0, top + float(box.marginTop) - 4.0)
                        # Respiro sopra la riga, ma mai dentro l'ultima riga
                        # precedente (metà strada, al massimo 2 px)
                        gap = (v0 - prev_ink) if prev_ink is not None else 4.0
                        g_top = v0 - (min(2.0, gap / 2.0) if gap > 0 else 0.0)
                        guards.append((g_top, v1))
                        prev_ink = v1
            finally:
                r.sd.dc = None
            # Tastiere: un taglio dentro una riga sale all'inizio della riga.
            kys = self._kbd_breaks(r, _sh)
            for i, ky in enumerate(kys):
                nxt = kys[i + 1] if i + 1 < len(kys) else float(_sh)
                guards.append((ky, nxt))
        except Exception:
            _dbg('beats_guards seg=%d ERRORE:\n%s' % (seg_idx, traceback.format_exc()))
            return []
        _dbg('line_guards seg=%d %s' % (seg_idx, guards))
        return guards

    def _seg_info(self, seg_idx, seg_text, mdc, limit=None,
                  breaks=False, guards=False):
        """Renderizza il segmento (UNA volta per scala del DC e limite tastiere)
        e restituisce un dict con tutto ciò che serve all'impaginazione:

            w, h        larghezza e altezza reali (px schermo, almeno 1)
            end_counts  (strofe, etichette, ritornelli) a fine segmento
            ys          punti di interruzione a blocchi  (solo se breaks=True)
            guards      guardie dei battiti per il taglio a altezza fissa
                        (solo se guards=True)

        Prima il layout rifaceva Render() per ogni informazione (altezza,
        interruzioni, guardie, larghezze, pagina vuota): ora il risultato è
        messo in self._render_cache, che va azzerata quando cambiano i
        segmenti (lo fanno _ensure_layout e compute_fit_scale). Si salvano
        solo numeri, mai il Renderer: il decorator è condiviso e un Renderer
        tenuto da parte avrebbe lo stato di un altro render.

        `limit` è il bordo destro (px logici) delle tastiere: vale per tutta
        la durata del calcolo, comprese le interruzioni delle tastiere.
        Il numero di strofe/etichette di partenza si legge da
        self._seg_verse_start[seg_idx] (da impostare prima)."""
        try:
            ux, uy = mdc.GetUserScale()
        except Exception:
            ux, uy = (self._scale_x or 1.0), (self._scale_y or 1.0)
        key = (seg_idx, round(ux, 9), round(uy, 9), limit or None)
        info = self._render_cache.get(key)
        if (info is not None
                and (not breaks or info['ys'] is not None)
                and (not guards or info['guards'] is not None)):
            return info
        prev = info or {'ys': None, 'guards': None}

        if self._progress is not None:
            self._progress()

        r = self._make_renderer()
        vc, lc, cc = self._seg_verse_start.get(seg_idx, (0, 0, 0))
        r.initialVerseCount  = vc
        r.initialLabelCount  = lc
        r.initialChorusCount = cc
        if limit:
            KlavierRenderer.set_content_right_limit(limit)
        try:
            w, h = r.Render(seg_text, mdc)
            w, h = max(1, w), max(1, h)
            info = {
                'w': w, 'h': h,
                'end_counts': (r.song.verseCount, r.song.labelCount,
                               r.song.chorusCount),
                'ys': prev['ys'], 'guards': prev['guards'],
            }
            if breaks and info['ys'] is None:
                info['ys'] = self._breaks_from_renderer(r, seg_idx, h, mdc)
            if guards and info['guards'] is None:
                info['guards'] = self._guards_from_renderer(r, seg_idx, mdc, h)
        finally:
            if limit:
                try:
                    KlavierRenderer.set_content_right_limit(None)
                except Exception:
                    pass
        self._render_cache[key] = info
        return info

    @staticmethod
    def _paginate_blocks(h, ppp, ys):
        """Divide un segmento alto `h` in pagine alte al massimo `ppp`,
        interrompendo solo ai punti `ys` (fine blocco). Se fra due pagine non
        c'è alcun punto valido (blocco più alto di una pagina) taglia a `ppp`.
        Restituisce [(offset_y, altezza_pagina | None)]; None = ultima pagina."""
        ppp = max(1.0, float(ppp))
        pages, start = [], 0.0
        while h - start > ppp + 0.5:
            limit = start + ppp
            cand  = [y for y in ys if start + 1.0 < y <= limit + 0.5]
            end   = max(cand) if cand else limit
            pages.append((start, end - start))
            start = end
        pages.append((start, None))
        return pages

    @staticmethod
    def _paginate_fixed(h, ppp, guards):
        """Divide un segmento alto `h` in pagine alte `ppp` (taglio a altezza
        fissa, senza «Non spezzare strofe e ritornelli»). Se il taglio cadrebbe
        dentro una riga (testo, accordi, note {voicing:} o numeri dei battiti),
        sale sopra la riga, che va nella pagina/colonna successiva per intero
        (`guards` = [(y_inizio_riga_con_fascia, y_fondo_riga)], una per ogni
        riga, vedi _guards_from_renderer). Restituisce [(offset_y, altezza_pagina | None)];
        None = la pagina arriva fino al fondo del clip.
        È la stessa logica usata sia dalla stampa sia da compute_fit_scale."""
        ppp = max(1.0, float(ppp))
        pages, y = [], 0.0
        while y < h:
            end = y + ppp
            clip = None
            if end < h:
                for g_top, g_bot in (guards or ()):
                    if g_top > y + 1.0 and g_top < end < g_bot + 0.5:
                        end = g_top
                        clip = end - y
                        break
            pages.append((y, clip))
            y = end
        return pages

    def _block_grow_px(self, segs, ppp, red_px):
        """Di quanto alzare la pagina (px schermo, entro `red_px`) perché
        l'impaginazione a blocchi usi MENO fogli; 0.0 se non serve o non basta.

        FIX — «Non spezzare strofe e ritornelli» lasciava un vuoto in fondo
        alla pagina quando il blocco successivo sforava di POCO (es. 31 px su
        1422): il blocco saltava alla pagina dopo e un brano che sarebbe
        entrato in 2 pagine ne usava 3 (con 2 pagine per foglio, la terza con
        la sola ultima riga di tastiere). Il recupero dei margini guardava solo
        lo sbordo dell'ULTIMA pagina (fmod), non questi sbordi intermedi.
        Qui si cerca il più piccolo aumento d'altezza (a passi di 1 px) con cui
        i blocchi riempiono meglio le pagine e i fogli diminuiscono; i margini
        verranno ridotti di quel tanto, senza scendere sotto il minimo.

        segs: [(altezza_segmento, punti_di_interruzione_ys)]."""
        if red_px <= 0:
            return 0.0
        ps = 2 if self.two_pages_per_sheet else 1

        def sheets(p):
            n = [len(self._paginate_blocks(h, p, ys)) for h, ys in segs]
            if self._per_part or ps == 1:
                return sum(-(-k // ps) for k in n)
            return -(-sum(n) // ps)          # le parti si affiancano

        n0 = sheets(ppp)
        if n0 <= (len(segs) if self._per_part else -(-len(segs) // ps)):
            return 0.0                       # già il minimo dei fogli
        for d in range(1, int(red_px) + 1):
            if sheets(ppp + d) < n0:
                return min(float(d) + 1.0, float(red_px))   # +1 px: arrotondamenti
        return 0.0

    def _kbd_right_limit(self):
        """Bordo destro (px logici) delle tastiere con la scala CORRENTE.

        FIX — pagina in più con una riga vuota fra le tastiere.
        ──────────────────────────────────────────────────────
        Una riga vuota tra due direttive {taste:}/{fingering:} forza le
        tastiere seguenti su una nuova riga: il numero di righe dipende quindi
        da quante tastiere entrano in una riga, cioè dal limite destro.
        «Adatta» (compute_fit_scale) e il disegno (_render_logical_page)
        usano il bordo REALE della colonna; _ensure_layout invece misurava
        senza limite, e le tastiere andavano a capo al default di 560 px.
        Con la riga vuota le due misure davano un numero di righe diverso
        (es. 6 tastiere in 1 riga contro 2): il brano risultava più alto di
        quanto previsto da «Adatta» e finiva su una pagina in più.
        Ora tutte e tre usano lo stesso valore, calcolato qui.
        None se la scala non è ancora nota."""
        col_w = self._col_w_du if self.two_pages_per_sheet else self._usable_w_du
        if not col_w or not self._scale_x:
            return None
        return int(math.ceil(col_w / self._scale_x))

    def _measure_seg_widths(self, mdc):
        """Larghezza reale (px schermo) di ogni segmento, per centrare il testo.

        Va misurata con lo stesso limite destro delle tastiere che
        _render_logical_page imposta in stampa (larghezza INTERA della
        colonna, in coordinate logiche): senza, le tastiere non andrebbero a
        capo e il brano risulterebbe più largo di com'è disegnato, quindi
        meno centrato. Il limite si calcola sulla colonna piena e non su
        quella ridotta dallo spostamento, così misura e disegno coincidono
        (nessun circolo vizioso). Si usa una misura a parte, senza toccare le
        altezze di impaginazione già calcolate.
        """
        limit = self._kbd_right_limit()
        widths = {}
        try:
            for seg_idx, seg_text in enumerate(self._segments):
                widths[seg_idx] = self._seg_info(
                    seg_idx, seg_text, mdc, limit=limit)['w']
        except Exception:
            _dbg_exc('measure_seg_widths')
            return {}            # misura fallita: nessun centraggio
        return widths

    @_with_kbd_scale
    def _ensure_layout(self, dc):
        if self._page_offsets is not None:
            return

        ppi_x, ppi_y = dc.GetPPI()
        # Su wxGTK usiamo la dimensione derivata dai mm (coerente con GetPPI);
        # su Windows/macOS manteniamo il valore nativo per non alterarne il
        # comportamento (che lì è già corretto).
        if wx.Platform == '__WXGTK__':
            pw, ph = self._page_size_du(ppi_x, ppi_y)
        else:
            pw, ph = self.GetPageSizePixels()
        # Ricorda la pagina REALE su cui si impagina, per «Adatta».
        # ────────────────────────────────────────────────────────────────
        # Su Windows GetPageSizePixels() è l'AREA STAMPABILE, più piccola del
        # foglio (es. 4760x6814 px a 600 ppi contro 4961x7016 di un A4 intero:
        # circa 8,5 mm in meno per lato). «Adatta» calcolava invece sul foglio
        # intero e credeva le pagine più alte di ~43 px: dichiarava «entra»
        # dove l'impaginazione vera sforava e apriva una pagina in più.
        try:
            _fo = self.frame_obj
            _pmm = _fo._GetPaperSizeMm()
            _fo._last_layout_page = {
                'eff_mm':   (pw * 25.4 / ppi_x, ph * 25.4 / ppi_y),
                'paper_mm': (float(_pmm[0]), float(_pmm[1])),
                'ppi':      (ppi_x, ppi_y),
                'orient':   _fo._print_data.GetOrientation(),
            }
        except Exception:
            _dbg_exc('ensure_layout: ricordo pagina reale')
        self._compute_layout(ppi_x, ppi_y, pw, ph)

    @_with_kbd_scale
    def _compute_layout(self, ppi_x, ppi_y, pw, ph, margins_mm=None,
                        columns=None, shrink=None, min_margin_mm=None):
        """Impaginazione vera (offsets di pagina). Separata da _ensure_layout
        perché non dipende dal DC: il pulsante «Adatta» la richiama con
        ppi/foglio/margini/colonne/«non spezzare» scelti nel dialogo (anche se
        non ancora applicati) per VERIFICARE che il risultato entri davvero
        nelle pagine del foglio. Gli argomenti None usano i valori del frame."""
        self._page_w_du, self._page_h_du = pw, ph

        if margins_mm is None:
            _mt = self.frame_obj._margin_top
            _mb = self.frame_obj._margin_bottom
            _ml = self.frame_obj._margin_left
            _mr = self.frame_obj._margin_right
        else:
            _mt, _mb, _ml, _mr = margins_mm
        ml = self._mm_to_du(_ml, ppi_x)
        mr = self._mm_to_du(_mr, ppi_x)
        mt = self._mm_to_du(_mt, ppi_y)
        mb = self._mm_to_du(_mb, ppi_y)
        self._margin_du = (ml, mt, mr, mb)

        columns_per_page = (columns if columns is not None
                            else getattr(self.frame_obj, '_columns_per_page', 1))

        if self.two_pages_per_sheet:
            gap      = self._mm_to_du(5, ppi_x)
            col_w    = (pw - ml - mr - gap) // 2
            usable_w = col_w
            usable_h = ph - mt - mb
            self._col_w_du = col_w
            self._gap_du   = gap
        else:
            usable_w = pw - ml - mr
            usable_h = ph - mt - mb

        if columns_per_page >= 2:
            col_gap_du      = self._mm_to_du(8, ppi_x)
            text_col_w      = (usable_w - col_gap_du) // 2
            self._col_h_px  = usable_h / (ppi_y / self._SCREEN_PPI)
            usable_w_for_scale = text_col_w
        else:
            self._col_h_px      = 0
            usable_w_for_scale  = usable_w

        self._usable_w_du = usable_w
        self._scale_x     = ppi_x / self._SCREEN_PPI * self._font_scale
        self._scale_y     = ppi_y / self._SCREEN_PPI * self._font_scale

        self._prepare_segments()

        mdc = wx.MemoryDC(wx.Bitmap(1, 1))
        self._page_offsets = []
        self._page_clip_px = []

        verse_count = label_count = chorus_count = 0
        for seg_idx, seg_text in enumerate(self._segments):
            if self._progress is not None:
                self._progress()
            r = self._make_renderer()
            r.initialVerseCount  = verse_count
            r.initialLabelCount  = label_count
            r.initialChorusCount = chorus_count
            self._seg_verse_start[seg_idx] = (verse_count, label_count, chorus_count)
            sw, sh = r.Render(seg_text, mdc)
            sw, sh = max(1, sw), max(1, sh)
            verse_count  = r.song.verseCount
            label_count  = r.song.labelCount
            chorus_count = r.song.chorusCount

            natural_w = sw * self._scale_x
            if natural_w > usable_w_for_scale:
                fit = usable_w_for_scale / natural_w
                self._scale_x = min(self._scale_x, self._scale_x * fit)
                self._scale_y = min(self._scale_y, self._scale_y * fit)

        # ── shrink_to_fit (impaginazione a blocchi) ───────────────────
        #
        # Approccio diretto: rendiamo tutti i segmenti su un DC temporaneo
        # con la scala corrente, misuriamo l'altezza reale di ciascuno, e
        # ricaviamo il fattore di scala / la riduzione di margine necessari
        # senza approssimazioni su row_h.
        #
        # Grandezze usate in questo blocco:
        #   px_per_page  = altezza utile in pixel-schermo (unità del Renderer)
        #                = usable_h [device units] / self._scale_y
        #   seg_h_px[]   = altezze reali di ciascun segmento in pixel-schermo
        #   overflow_px  = quanto sporge l'ultimo segmento oltre la sua pagina
        #                  (sempre nell'ultima pagina di quel segmento)
        # ─────────────────────────────────────────────────────────────────────

        # ── Interruzioni di pagina per BLOCCHI (opzione «Non spezzare strofe e ritornelli») ──
        #
        # Con «Non spezzare strofe e ritornelli tra le pagine» una pagina
        # non viene più tagliata a un'altezza fissa: se un blocco (strofa,
        # ritornello…) non entra per intero, passa per intero alla pagina
        # successiva. Il font NON viene rimpicciolito per forzare tutto in una
        # sola pagina. Disponibile con 1 colonna di testo per pagina (con 2
        # colonne la spezzatura è gestita dal Renderer).
        shrink_on   = (bool(shrink) if shrink is not None
                       else bool(getattr(self.frame_obj, '_shrink_to_fit', False)))
        block_aware = shrink_on and columns_per_page < 2

        # Ogni segmento viene renderizzato UNA volta con la scala di stampa:
        # _seg_info ne conserva altezza e punti di interruzione (a blocchi) o
        # guardie dei battiti (taglio fisso). Il calcolo definitivo più sotto
        # li riusa se la scala non cambia; se cambia rifà un solo render.
        self._render_cache = {}
        mdc2 = self._scaled_mdc()
        limit2 = self._kbd_right_limit()

        seg_h_px   = []
        seg_breaks = [[] for _ in self._segments]
        for seg_idx, seg_text in enumerate(self._segments):
            info = self._seg_info(seg_idx, seg_text, mdc2, limit=limit2,
                                  breaks=block_aware, guards=not block_aware)
            seg_h_px.append(info['h'])
            if block_aware:
                seg_breaks[seg_idx] = info['ys']

        _dbg_reducible_du, _dbg_min_margin_mm, _dbg_grow = 0, None, 0.0
        if shrink_on:
            # ── Parametri di margine riducibile ───────────────────────────
            min_margin_mm = float(min_margin_mm if min_margin_mm is not None
                                  else getattr(self.frame_obj, '_min_margin_shrink', 5))
            min_margin_du = self._mm_to_du(min_margin_mm, ppi_y)

            red_top_max = max(0, mt - min_margin_du)
            red_bot_max = max(0, mb - self._mm_to_du(
                self._min_bottom_mm(min_margin_mm), ppi_y))
            reducible_du = red_top_max + red_bot_max   # totale disponibile
            _dbg_reducible_du, _dbg_min_margin_mm = reducible_du, min_margin_mm

            px_per_page = usable_h / self._scale_y   # in px-schermo

            def _overflow_px(h_px, ppp):
                """Pixel che sporgono oltre l'ultima pagina piena di un segmento.
                Se il segmento sta già in una pagina non c'è nulla da recuperare."""
                if ppp <= 0 or h_px <= ppp:
                    return 0.0
                return math.fmod(h_px, ppp)

            max_overflow_px = max(_overflow_px(h, px_per_page) for h in seg_h_px)

            # A blocchi: se alzando un poco la pagina i blocchi riempiono
            # meglio i fogli (vedi _block_grow_px) si recupera SOLO quel tanto.
            if block_aware and self._scale_y:
                _grow = self._block_grow_px(
                    list(zip(seg_h_px, seg_breaks)), px_per_page,
                    reducible_du / self._scale_y)
                if _grow > 0:
                    max_overflow_px = _grow
                    _dbg_grow = _grow

            if max_overflow_px > 0:
                needed_du = max_overflow_px * self._scale_y

                if needed_du <= reducible_du:
                    # Fase 1: i margini bastano a recuperare lo sbordo.
                    if reducible_du > 0:
                        ratio       = needed_du / reducible_du
                        red_top_du  = int(math.ceil(red_top_max * ratio))
                        red_bot_du  = int(math.floor(red_bot_max * ratio))
                    else:
                        red_top_du = red_bot_du = 0

                    mt -= red_top_du
                    mb -= red_bot_du
                    usable_h += red_top_du + red_bot_du
                    self._margin_du = (ml, mt, mr, mb)

                elif block_aware:
                    # Fase 2 (a blocchi): i margini non bastano → il blocco che
                    # non entra va alla pagina dopo. Si interviene su margini e
                    # font SOLO se un singolo blocco è più alto di una pagina.
                    tallest_px = 0.0
                    for seg_idx, h in enumerate(seg_h_px):
                        edges = [0.0] + list(seg_breaks[seg_idx]) + [float(h)]
                        for e0, e1 in zip(edges, edges[1:]):
                            tallest_px = max(tallest_px, e1 - e0)
                    if tallest_px * self._scale_y > usable_h:
                        mt       -= red_top_max
                        mb       -= red_bot_max
                        usable_h += reducible_du
                        self._margin_du = (ml, mt, mr, mb)
                        if tallest_px * self._scale_y > usable_h:
                            f = max(0.5, usable_h / (tallest_px * self._scale_y))
                            self._scale_x *= f
                            self._scale_y *= f

                # Con 2 colonne, se i margini non bastano a recuperare lo sbordo non si
                # tocca nulla: niente riduzione automatica del font (per rimpicciolire
                # c'è il pulsante «Adatta» / la casella Scala).

        # ── calcolo definitivo degli offsets di pagina ─────────────────
        px_per_page = usable_h / self._scale_y

        # Se il riadattamento ha cambiato la scala dopo la prima misura, la
        # cache non ha quella scala e _seg_info fa UN render con la scala
        # finale (altezze e punti di interruzione vanno comunque ricalcolati);
        # se la scala è la stessa, riusa quanto già misurato.
        mdc3 = self._scaled_mdc()
        limit3 = self._kbd_right_limit()      # la scala può essere cambiata
        for seg_idx, seg_text in enumerate(self._segments):
            info = self._seg_info(seg_idx, seg_text, mdc3, limit=limit3,
                                  breaks=block_aware, guards=not block_aware)
            sh = info['h']

            if getattr(self.frame_obj, '_remove_blank_pages', False) and sh <= 2:
                continue

            if block_aware:
                pages = self._paginate_blocks(sh, px_per_page, info['ys'])
            else:
                pages = self._paginate_fixed(sh, px_per_page, info['guards'])
            # nuovo foglio: la metà destra rimasta libera resta bianca
            if self._per_part and len(self._page_offsets) % 2:
                self._page_offsets.append((None, 0.0))
                self._page_clip_px.append(None)
            for start_y, page_h in pages:
                self._page_offsets.append((seg_idx, start_y))
                self._page_clip_px.append(page_h)

        # Posizione «Centrale»: larghezza reale dei segmenti, misurata col
        # STESSO limite tastiere usato in stampa (solo se serve).
        if self._h_center and columns_per_page < 2:
            self._seg_w_px = self._measure_seg_widths(mdc3)

        if not self._page_offsets:
            self._page_offsets = [(0, 0.0)]
            self._page_clip_px = [None]

        _dbg('layout [build fit-v5] shrink_on=%s block_aware=%s cols=%s '
             'two_pages=%s ppp=%.1f scale_y=%.3f page_du=%sx%s '
             'margins_du(l,t,r,b)=%s reducible_du=%s min_margin_mm=%s '
             'grow_px=%.1f offsets=%s clip=%s'
             % (shrink_on, block_aware, columns_per_page, self.two_pages_per_sheet,
                px_per_page, self._scale_y, pw, ph, self._margin_du,
                _dbg_reducible_du, _dbg_min_margin_mm, _dbg_grow,
                self._page_offsets, self._page_clip_px))

        # Rimuovi ultima pagina quasi vuota
        if getattr(self.frame_obj, '_remove_blank_pages', False) and len(self._page_offsets) > 1:
            last_seg_idx, last_y = self._page_offsets[-1]
            sh_last = self._seg_info(
                last_seg_idx, self._segments[last_seg_idx], mdc3,
                limit=limit3,
                breaks=block_aware, guards=not block_aware)['h']
            remaining  = sh_last - last_y
            threshold  = getattr(self.frame_obj, '_blank_page_threshold', 5) / 100.0
            if remaining < px_per_page * threshold:
                self._page_offsets.pop()
                self._page_clip_px.pop()
                if self._page_offsets[-1][0] is None:
                    self._page_offsets.pop()
                    self._page_clip_px.pop()

        self._render_cache = {}      # solo numeri, ma non serve più

    def pages_at_scale(self, pct, paper_mm, margins_mm, columns, shrink,
                       min_margin_mm, ppis=(600, 1200)):
        """Pagine che l'impaginazione VERA (_compute_layout) usa, al caso
        peggiore tra i `ppi` dati, con scala `pct`%. Restituisce il totale delle
        pagine logiche di tutte le parti ({new_page}): è lo stesso
        criterio di compute_fit_scale, ma sull'algoritmo di stampa vero (scala
        sulla larghezza, margini ridotti, interruzioni a blocchi, tastiere).
        Serve a «Adatta» per non fermarsi a una scala che in stampa sfora."""
        w_mm, h_mm = paper_mm
        self._columns_override = columns
        self._font_scale = pct / 100.0
        worst = 1
        for ppi in ppis:
            pw = int(round(w_mm * ppi / 25.4))
            ph = int(round(h_mm * ppi / 25.4))
            self._page_offsets = None
            self._compute_layout(ppi, ppi, pw, ph, margins_mm=margins_mm,
                                 columns=columns, shrink=shrink,
                                 min_margin_mm=min_margin_mm)
            if self._per_part:
                parts = [i for i, _y in self._page_offsets if i is not None]
                n = max([parts.count(i) for i in set(parts)] or [1])
            else:
                n = len(self._page_offsets)
            worst = max(worst, n)
        self._page_offsets = None
        self._render_cache = {}
        return worst

    # ── wx.Printout interface ─────────────────────────────────────────────────

    def _n_sheets(self):
        # Il layout deve essere già stato fatto da OnPreparePrinting (che ha un DC
        # garantito). Se per qualsiasi motivo non è ancora pronto, restituiamo 1
        # come fallback sicuro anziché tentare di ottenere un DC fuori contesto.
        n_logical = len(self._page_offsets) if self._page_offsets else 1
        if self.two_pages_per_sheet:
            return max(1, math.ceil(n_logical / 2))
        return max(1, n_logical)

    def GetPageInfo(self):
        n = self._n_sheets()
        return 1, n, 1, n

    def HasPage(self, page):
        return 1 <= page <= self._n_sheets()

    def OnPreparePrinting(self):
        dc = self.GetDC()
        if dc:
            self._ensure_layout(dc)

    # Con il numero di pagina attivo il margine inferiore non scende sotto
    # questo valore (mm) quando «Non spezzare…» recupera spazio: il numero sta
    # dentro il margine e non deve finire sul testo.
    _PAGENUM_MIN_BOTTOM_MM = 12.0

    def _min_bottom_mm(self, min_margin_mm):
        """Margine inferiore minimo (mm) recuperabile da «Non spezzare…»."""
        if self._page_pos:
            return max(float(min_margin_mm), self._PAGENUM_MIN_BOTTOM_MM)
        return float(min_margin_mm)

    def _draw_page_number(self, dc, logical_idx, origin_x, col_w_du):
        """Scrive il numero della pagina logica `logical_idx` in basso, nel
        margine inferiore, a sinistra / al centro / a destra della pagina (o
        della colonna, con «2 pagine per foglio»).

        Stesso schema del separatore centrale: si disegna nel frame device
        nativo (scala utente e origine azzerate) con la correzione
        `_preview_fit_scale` per l'anteprima wxGTK. Le posizioni sono
        calcolate in unità logiche, così il fattore di anteprima si
        semplifica e il numero resta al suo posto; in stampa reale e su
        Windows/macOS kx = ky = 1. Il carattere ha dimensione fissa (10 pt),
        indipendente dalla scala del brano."""
        if not self._page_pos:
            return
        _sx0, _sy0 = dc.GetUserScale()
        _org0      = dc.GetDeviceOrigin()
        try:
            ppi_x, ppi_y = dc.GetPPI()
            kx, ky = self._preview_fit_scale(dc)
            sx = ppi_x / float(self._SCREEN_PPI)
            sy = ppi_y / float(self._SCREEN_PPI)
            ml, mt, mr, mb = self._margin_du
            ph = self._page_h_du
            # le mezze pagine lasciate bianche non vengono numerate
            blank = sum(1 for seg, _y in self._page_offsets[:logical_idx]
                        if seg is None)
            text = str(self._page_start + logical_idx - blank)

            dc.SetUserScale(sx * kx, sy * ky)
            dc.SetDeviceOrigin(0, 0)
            dc.SetFont(wx.Font(10, wx.FONTFAMILY_SWISS,
                               wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
            dc.SetTextForeground(wx.Colour(0, 0, 0))
            tw, th = dc.GetTextExtent(text)          # unità logiche

            if self._page_pos == 1:                  # sinistra
                x = origin_x / sx
            elif self._page_pos == 3:                # destra
                x = (origin_x + col_w_du) / sx - tw
            else:                                    # centro
                x = (origin_x + col_w_du / 2.0) / sx - tw / 2.0
            # Centro verticale: a metà del margine inferiore (al massimo a
            # 7,5 mm dal bordo), ma mai a meno di 2 mm dal bordo.
            half_h_du = th * sy / 2.0
            cen_du = max(min(mb / 2.0, self._mm_to_du(7.5, ppi_y)),
                         half_h_du + self._mm_to_du(2.0, ppi_y))
            y = (ph - cen_du) / sy - th / 2.0
            dc.DrawText(text, int(round(x)), int(round(y)))
        except Exception:
            _dbg_exc('draw_page_number idx=%s' % logical_idx)
        finally:
            dc.SetUserScale(_sx0, _sy0)
            dc.SetDeviceOrigin(_org0.x, _org0.y)

    def _preview_fit_scale(self, dc):
        """Fattore di adattamento per l'ANTEPRIMA wxGTK.

        In anteprima wxGTK il DC su cui disegna il printout è la bitmap della
        pagina GIÀ RIMPICCIOLITA per entrare nella finestra di preview, mentre
        il layout e i posizionamenti (SetDeviceOrigin) sono calcolati in
        device-unit ricavate dai mm a risoluzione schermo
        (self._page_w_du / self._page_h_du), che sono più grandi della bitmap.
        Manca cioè il fattore standard `dc.GetSize() / dimensione_pagina` che il
        codice di stampa wx applica proprio per gestire lo zoom dell'anteprima.
        Senza correzione le due colonne e la riga di separazione «sforano» a
        destra e il centro cade oltre metà foglio.

        Restituisce (kx, ky) = dimensione REALE del DC / dimensione pagina in du,
        da moltiplicare alle coordinate/scala device in fase di disegno: così
        colonne e separatore rientrano e restano centrati.

        Attivo SOLO in anteprima e SOLO su wxGTK. In stampa reale
        (IsPreview() == False) e su Windows/macOS restituisce (1.0, 1.0)
        → nessun effetto, nessuna regressione.
        """
        try:
            if wx.Platform != '__WXGTK__' or not self.IsPreview():
                return 1.0, 1.0
            dcw, dch = dc.GetSize()
            pw = self._page_w_du or dcw
            ph = self._page_h_du or dch
            kx = (dcw / pw) if pw else 1.0
            ky = (dch / ph) if ph else 1.0
            # Applichiamo solo una RIDUZIONE (anteprima). Scarti trascurabili
            # (~1) o valori anomali (≤0) non toccano nulla, per sicurezza.
            if not (0.0 < kx < 0.999):
                kx = 1.0
            if not (0.0 < ky < 0.999):
                ky = 1.0
            return kx, ky
        except Exception:
            return 1.0, 1.0

    @_with_kbd_scale
    def _render_logical_page(self, dc, logical_page_idx, origin_x, origin_y):
        if (logical_page_idx >= len(self._page_offsets)
                or self._page_offsets[logical_page_idx][0] is None):
            return

        seg_idx, y_offset_px = self._page_offsets[logical_page_idx]
        ml, mt, mr, mb       = self._margin_du
        usable_h_du          = self._page_h_du - mt - mb
        full_song, _ = self._song_info  # sel_text già incluso in self._segments

        seg_text = self._segments[seg_idx]

        # FIX Linux (wxGTK) — anteprima bianca con simboli SMP.
        # ────────────────────────────────────────────────────────────────
        # Su GTK, in anteprima di stampa, il DC della bitmap di preview può
        # non essere ancora "caldo": la prima GetTextExtent() restituisce
        # 0×0 e il layout del testo collassa (pagina bianca). Un'operazione
        # dummy di misura forza GTK a inizializzare il contesto Pango/Cairo
        # prima del render reale. No-op su Windows/macOS e in stampa reale.
        try:
            if wx.Platform == '__WXGTK__':
                _wf = dc.GetFont()
                if _wf and _wf.IsOk():
                    dc.SetFont(_wf)
                dc.GetTextExtent("A")  # warm-up del DC
        except Exception:
            pass

        col_w_du = self._col_w_du if self.two_pages_per_sheet else self._usable_w_du

        # Posizione «Centrale»: sposta a destra l'origine di metà dello spazio
        # avanzato nella pagina/colonna. Con 2 colonne di testo non si applica
        # (le colonne sono già distribuite dal Renderer). Il clip usa la
        # larghezza residua, così il suo bordo destro resta quello della
        # colonna (importante in «2 pagine per foglio»); il limite delle
        # tastiere resta invece quello della colonna piena, come nella misura
        # fatta da _measure_seg_widths.
        dx_du = 0
        if self._h_center and getattr(self.frame_obj, '_columns_per_page', 1) < 2:
            _w_px = self._seg_w_px.get(seg_idx)
            if _w_px and self._scale_x:
                dx_du = max(0, int((col_w_du - _w_px * self._scale_x) // 2))

        # FIX Linux (wxGTK) — «2 pagine per foglio» non divideva a metà
        # ────────────────────────────────────────────────────────────────
        # Impostiamo PRIMA la trasformazione (origine device + scala) e SOLO
        # DOPO la regione di clip, espressa in coordinate LOGICHE relative alla
        # nuova origine. Su wxGTK impostare il clip mentre l'origine è ancora a
        # (0,0) e cambiarla subito dopo faceva "seguire" il clip allo
        # spostamento dell'origine: per la pagina di DESTRA (origin_x grande)
        # la regione di clip finiva fuori dalla metà utile e il testo non
        # restava confinato → le due metà si sovrapponevano e il foglio non
        # appariva diviso a metà.
        #
        # Con quest'ordine la regione risultante in coordinate device è
        # identica a prima su Windows/macOS (dove l'origine ambiente è già
        # l'identità), quindi il comportamento lì non cambia; su GTK diventa
        # corretto perché il clip viene calcolato con la trasformazione finale.
        #
        # FIX Linux (wxGTK) — anteprima: adattamento alla bitmap di preview.
        # kx/ky valgono 1.0 in stampa reale e su Windows/macOS (nessun effetto);
        # in anteprima GTK rimpiccioliscono origine device e scala così la
        # colonna rientra nella bitmap più piccola e resta al posto giusto.
        # NB: il blocco di clip qui sotto NON va toccato — è in coordinate
        # LOGICHE e il fattore k, portato dalla SetUserScale, si semplifica:
        # l'estensione device del clip resta col_w_du * kx, coerente con
        # l'origine e con il separatore.
        kx, ky = self._preview_fit_scale(dc)
        dc.SetDeviceOrigin(
            int(round((origin_x + dx_du) * kx)),
            int(round((origin_y - y_offset_px * self._scale_y) * ky)),
        )
        dc.SetUserScale(self._scale_x * kx, self._scale_y * ky)

        # Clip in coordinate logiche (verrà composto con origine/scala correnti):
        #   x: 0 .. larghezza colonna / scale_x
        #   y: y_offset .. y_offset + altezza utile / scale_y
        # → in device equivale esattamente a
        #   (origin_x, origin_y, col_w_du, usable_h_du).
        sx = self._scale_x if self._scale_x else 1.0
        sy = self._scale_y if self._scale_y else 1.0
        # FIX — bordo sinistro dei box-commento ({comment_box}) tagliato.
        # Il SongDecorator disegna la cornice del box a
        #     x = (bordo sx del testo) - padding      (padding = 2 px LOGICI)
        # quindi per il box più a sinistra il bordo cade a x ≈ -2, cioè appena
        # dentro il margine. La regione di clip è anch'essa in coordinate
        # LOGICHE: partendo da x=0 tagliava via quel bordo. (Dividere il pad per
        # sx era sbagliato: in stampa sx≈6 → pad=1, che non copre il -2.)
        # Spostiamo il lato SINISTRO del clip a un x negativo fisso (in unità
        # logiche) sufficiente a contenere padding + spessore pen, lasciando
        # INVARIATO il bordo destro (clip_x + clip_w costante): essenziale per la
        # modalità «2 pagine per foglio», dove il clip confina la colonna destra.
        # Lo sconfino a sinistra ricade nel margine (colonna sx) o nel gap tra le
        # colonne (colonna dx), quindi non è mai visibile.
        BOX_LEFT_PAD = 4  # px logici: padding box (2) + pen (1) + margine
        clip_x = -BOX_LEFT_PAD
        clip_y = int(y_offset_px)
        clip_w = int(math.ceil((col_w_du - dx_du) / sx)) + BOX_LEFT_PAD
        clip_h = int(math.ceil(usable_h_du / sy))
        # Pagine a blocchi: non disegnare oltre il punto di interruzione, così
        # la prima riga del blocco successivo non resta tagliata in fondo.
        try:
            _ph = self._page_clip_px[logical_page_idx]
        except Exception:
            _ph = None
        if _ph:
            clip_h = min(clip_h, max(1, int(_ph)))
        _dbg('render page=%d seg=%d y_off=%.1f clip=(%s,%s,%s,%s) page_h=%s preview=%s'
             % (logical_page_idx, seg_idx, y_offset_px, clip_x, clip_y, clip_w,
                clip_h, _ph, self.IsPreview()))
        dc.SetClippingRegion(clip_x, clip_y, clip_w, clip_h)

        r = self._make_renderer()
        vc, lc, cc = self._seg_verse_start.get(seg_idx, (0, 0, 0))
        r.initialVerseCount  = vc
        r.initialLabelCount  = lc
        r.initialChorusCount = cc
        # Su DC di stampa (carta/PDF) e in anteprima di stampa i glifi SMP vanno
        # rasterizzati su bitmap: sul PrinterDC di Windows il GraphicsContext li
        # rende come garbage. Il flag è confinato a questo render e ripristinato
        # subito, così l'anteprima live (che condivide pref.decorator) resta sul
        # percorso nitido a GraphicsContext.
        _prev_smp_bmp = getattr(r.sd, 'smp_via_bitmap', False)
        _prev_smp_res = getattr(r.sd, 'smp_device_res', True)

        _is_preview = self.IsPreview()
        _is_gtk     = wx.Platform == '__WXGTK__'

        # FIX — numeri dei battiti ({beats_time}) di un blocco della pagina
        # successiva disegnati in fondo a questa. Il clip del DC è in pixel
        # interi e, specie nell'anteprima ridotta, può lasciar passare la
        # banda dei numeri che sta pochi px sotto il punto di interruzione.
        # Non ci si affida solo al clip: i battiti la cui banda sta
        # INTERAMENTE fuori dall'intervallo verticale della pagina non
        # vengono proprio disegnati. (Il decoratore può essere condiviso con
        # l'anteprima live: l'override è sull'istanza e viene tolto subito.)
        _y_lo = float(clip_y)
        _y_hi = float(clip_y + clip_h)
        _sd = r.sd
        _had_beats_ovr = '_DrawBeatsApex' in _sd.__dict__
        _orig_beats    = _sd.__dict__.get('_DrawBeatsApex')
        _real_beats    = _sd._DrawBeatsApex

        def _guarded_beats(beats, chord_left, chord_w, chord_top, base_font,
                           arrow='', _real=_real_beats, _sd=_sd):
            skip = False
            try:
                apex_h = _sd._BeatsApexHeight(base_font) or 0
                skip = ((chord_top - apex_h) >= _y_hi - 0.5
                        or chord_top <= _y_lo)
            except Exception:
                apex_h = None
            # Diagnostica: solo i battiti vicini ai bordi della pagina.
            try:
                if (abs(chord_top - _y_hi) < 60 or abs(chord_top - _y_lo) < 60):
                    _dbg('  beats page=%d chord_top=%s apex=%s y_lo=%.1f '
                         'y_hi=%.1f x=%s skip=%s devorg=%s uscale=%s clipbox=%s'
                         % (logical_page_idx, chord_top, apex_h, _y_lo, _y_hi,
                            chord_left, skip, tuple(dc.GetDeviceOrigin()),
                            dc.GetUserScale(), tuple(dc.GetClippingBox())))
            except Exception:
                pass
            if skip:
                return
            return _real(beats, chord_left, chord_w, chord_top, base_font,
                         arrow=arrow)

        _sd._DrawBeatsApex = _guarded_beats

        # FIX — tastiera degli accordi (es. SIb) tagliata sul bordo destro.
        # Il layout delle tastiere va a capo in base a una larghezza utile; se
        # il Renderer non gliela passa si usa un default (560 px) più largo
        # della colonna stampata, e l'ultima tastiera della riga esce dal clip.
        # Qui comunichiamo il bordo destro REALE della colonna (coordinate
        # logiche, stessa origine del testo), così le tastiere vanno a capo.
        _kbd_limit_set = False
        try:
            KlavierRenderer.set_content_right_limit(int(math.ceil(col_w_du / sx)))
            _kbd_limit_set = True
        except Exception:
            pass

        # «Mostra interruzione di colonna»: override confinato a questo render
        # (il decorator è condiviso con l'anteprima live) e ripristinato nel
        # finally qui sotto.
        _prev_colbrk = getattr(r.sd, 'showColumnBreakLines', True)
        r.sd.showColumnBreakLines = bool(getattr(self.frame_obj, '_show_column_break', True))

        r.sd.smp_via_bitmap = True
        r.sd.vector_music = not _is_preview   # armatura vettoriale su carta
        # Su carta/PDF (IsPreview False) usa la bitmap a risoluzione device →
        # nitida. In anteprima di stampa (IsPreview True) usa il blit a coordinate
        # logiche, altrimenti la trasformazione di anteprima nasconde il glifo.
        try:
            r.sd.smp_device_res = not _is_preview
        except Exception:
            r.sd.smp_device_res = True

        # FIX Linux (wxGTK) — anteprima bianca con simboli SMP.
        # ────────────────────────────────────────────────────────────────
        # In anteprima GTK il render dei glifi SMP via bitmap può fallire
        # silenziosamente (o sollevare eccezione) e portarsi dietro l'intera
        # pagina, che resta bianca. Se il render solleva un'eccezione in questo
        # contesto, riproviamo una volta col percorso diretto (senza bitmap
        # SMP): la resa dei soli glifi SMP è meno nitida, ma il resto del testo
        # torna visibile — molto meglio di una pagina vuota. Su Windows/macOS e
        # in stampa reale il comportamento non cambia (nessun fallback).
        try:
            r.Render(seg_text, dc)
        except Exception:
            if _is_preview and _is_gtk:
                try:
                    r.sd.smp_via_bitmap = False
                    r.sd.smp_device_res = True
                    r.Render(seg_text, dc)
                except Exception:
                    _dbg_exc('render page %d (ripiego senza bitmap SMP)' % logical_page_idx)
                    # ultimo tentativo fallito: si prosegue comunque
            else:
                raise
        finally:
            r.sd.vector_music = False
            if _had_beats_ovr:
                _sd._DrawBeatsApex = _orig_beats
            else:
                _sd.__dict__.pop('_DrawBeatsApex', None)
            r.sd.smp_via_bitmap = _prev_smp_bmp
            r.sd.smp_device_res = _prev_smp_res
            r.sd.showColumnBreakLines = _prev_colbrk
            if _kbd_limit_set:
                KlavierRenderer.set_content_right_limit(None)

        dc.DestroyClippingRegion()
        dc.SetUserScale(1.0, 1.0)
        dc.SetDeviceOrigin(0, 0)

    def OnPrintPage(self, page):
        dc = self.GetDC()
        self._ensure_layout(dc)

        # FIX Linux (wxGTK) — anteprima bianca con simboli SMP.
        # ────────────────────────────────────────────────────────────────
        # Stabilizza il DC prima di disegnare qualsiasi cosa (filigrana,
        # separatore, colonne). Se la prima misura del testo torna 0×0 il DC
        # non è pronto: impostiamo una font valida per forzare GTK a
        # inizializzare il contesto. No-op su Windows/macOS.
        try:
            if wx.Platform == '__WXGTK__':
                dc.SetFont(wx.Font(10, wx.FONTFAMILY_DEFAULT,
                                   wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
                _w, _h = dc.GetTextExtent("Test")
                if not _w or not _h:
                    dc.SetFont(wx.Font(12, wx.FONTFAMILY_SWISS,
                                       wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
        except Exception:
            pass

        ml, mt, mr, mb = self._margin_du
        pw, ph         = self._page_w_du, self._page_h_du

        # Filigrana DIETRO al contenuto: disegnata prima, cosi' il testo che
        # segue non viene oscurato. Copre stampa ed export PDF Linux/macOS (CUPS).
        self._draw_watermark(dc, pw, ph)

        if self.two_pages_per_sheet:
            left_idx  = (page - 1) * 2
            right_idx = left_idx + 1
            n_logical = len(self._page_offsets)
            if right_idx >= n_logical or self._page_offsets[right_idx][0] is None:
                # Numero dispari di pagine (o brano di una sola pagina): nel
                # foglio finale la metà destra resta bianca. Il testo non viene
                # più ripetuto a destra.
                right_idx = None

            left_x   = ml
            right_x  = ml + self._col_w_du + self._gap_du
            center_x = ml + self._col_w_du + self._gap_du // 2

            # ── Separatore centrale ────────────────────────────────────────
            # center_x / mt / (ph - mb) sono in DEVICE-UNIT: le STESSE unita'
            # che _render_logical_page passa a SetDeviceOrigin per collocare le
            # due colonne. Vanno quindi disegnate nel frame DEVICE nativo del DC.
            #
            # FIX Linux (wxGTK) — linea non centrata (ne' orizzontale ne' verticale)
            # ─────────────────────────────────────────────────────────────────────
            # In ANTEPRIMA wxGTK lascia sul DC una trasformazione «ambiente»:
            #   • SetUserScale  = zoom di anteprima (device stampante -> preview)
            #   • SetDeviceOrigin = offset di centratura della pagina
            # Le colonne non ne risentono perche' _render_logical_page sovrascrive
            # scala e origine. La linea, invece, disegnata "cosi' com'e'", veniva
            # interpretata in quel frame ambiente: con coordinate in pixel-schermo
            # (valori piccoli) finiva in alto a sinistra e accorciata -> non
            # centrata ne in orizzontale ne in verticale.
            # Su Windows/macOS l'ambiente e' gia' l'identita', quindi lì e' un no-op.
            #
            # Azzeriamo scala e origine (salvando/ripristinando lo stato) così la
            # linea usa lo stesso frame device delle colonne su ogni piattaforma.
            #
            # In anteprima wxGTK moltiplichiamo le coordinate per lo STESSO
            # fattore (kx, ky) applicato alle colonne in _render_logical_page:
            # così il separatore rientra nella bitmap di preview e cade
            # esattamente a metà (center_x * kx = larghezza_DC / 2), restando
            # nel gap tra le due colonne. In stampa reale e su Windows/macOS
            # kx = ky = 1.0 → nessun cambiamento.
            kx, ky = self._preview_fit_scale(dc)
            cx = int(round(center_x * kx))
            y0 = int(round(mt * ky))
            y1 = int(round((ph - mb) * ky))
            _sx0, _sy0 = dc.GetUserScale()
            _org0      = dc.GetDeviceOrigin()
            try:
                dc.SetUserScale(1.0, 1.0)
                dc.SetDeviceOrigin(0, 0)
                dc.SetPen(wx.Pen(wx.Colour(180, 180, 180), 1, wx.PENSTYLE_DOT))
                dc.DrawLine(cx, y0, cx, y1)
                dc.SetPen(wx.NullPen)
            finally:
                dc.SetUserScale(_sx0, _sy0)
                dc.SetDeviceOrigin(_org0.x, _org0.y)

            self._render_logical_page(dc, left_idx,  left_x,  mt)
            self._draw_page_number(dc, left_idx, left_x, self._col_w_du)
            if right_idx is not None:
                self._render_logical_page(dc, right_idx, right_x, mt)
                self._draw_page_number(dc, right_idx, right_x, self._col_w_du)
        else:
            page_idx = page - 1
            if page_idx >= len(self._page_offsets):
                return False
            self._render_logical_page(dc, page_idx, ml, mt)
            self._draw_page_number(dc, page_idx, ml, self._usable_w_du)

        return True

    def _draw_watermark(self, dc, pw, ph):
        """Disegna la filigrana sull'intero foglio (se abilitata nelle pref).

        Copre sia la stampa sia l'export PDF su Linux/macOS (che passa da qui
        tramite wx.PRINT_MODE_FILE / CUPS).

        FIX Linux/anteprima
        ───────────────────
        La filigrana DEVE essere tracciata nello STESSO sistema di coordinate
        «foglio» usato per i margini (self._margin_du) e per la linea di
        separazione 2-pagine, cioe' con la scala/origine AMBIENTE che wx ha
        gia' impostato sul DC per la pagina corrente.

        La versione precedente forzava qui SetUserScale(1,1) e
        SetDeviceOrigin(0,0). In stampa reale la scala ambiente e' l'identita',
        quindi non si notava nulla; ma sul backend GTK l'anteprima applica al
        DC una scala device->schermo (es. ~0.16 a 600 dpi). Azzerandola, la
        filigrana veniva disegnata a piena risoluzione stampante (pw x ph in
        pixel «grandi») su un DC di anteprima molto piu' piccolo: il centro del
        testo finiva ben oltre l'area visibile e la filigrana risultava
        «invisibile». Ora NON tocchiamo la trasformazione: disegniamo nello
        stesso frame del separatore, che su Linux funziona correttamente.

        Salviamo/ripristiniamo comunque scala e origine, cosi' questo metodo
        non lascia stato residuo sul DC condiviso (evita effetti collaterali
        sulla riga separatrice quando la filigrana e' attiva in 2-pagine).
        """
        if not getattr(self.frame_obj.pref, 'watermarkEnabled', False):
            return
        try:
            from . import Watermark
            cfg = self.frame_obj._GetWatermarkConfig()
        except Exception:
            _dbg_exc('watermark config')
            return

        # ── Stato ambiente del DC (impostato da wx per questa pagina) ──────────
        try:
            _sx, _sy = dc.GetUserScale()
        except Exception:
            _sx, _sy = 1.0, 1.0
        try:
            _org = dc.GetDeviceOrigin()
            _ox, _oy = _org.x, _org.y
        except Exception:
            _ox, _oy = 0, 0

        try:
            # NB: nessun SetUserScale/SetDeviceOrigin qui. Disegniamo nel frame
            # «foglio» ambiente (identita' in stampa, scala di zoom in anteprima
            # GTK): e' lo stesso frame in cui sono validi pw/ph e i margini.
            Watermark.draw_watermark(dc, pw, ph, cfg)
        except Exception:
            _dbg_exc('watermark draw')
        finally:
            # Ripristino difensivo dello stato ambiente.
            try:
                dc.SetUserScale(_sx, _sy)
                dc.SetDeviceOrigin(_ox, _oy)
            except Exception:
                pass


# ══════════════════════════════════════════════════════════════════════════════
# PrintOptionsDialog  (dialog grafica ottimizzata)
# ══════════════════════════════════════════════════════════════════════════════

class PrintOptionsDialog:
    """
    Dialog «Opzioni di stampa» con grafica a sezioni (wx.StaticBoxSizer).

    Invocato da PrintManager._ask_two_pages_per_sheet(); riceve il frame
    come ``owner`` per poter leggere e scrivere i parametri di stampa.
    """

    def __init__(self, owner, parent=None, on_apply=None, _dlg_ref=None):
        self.owner    = owner
        self.on_apply = on_apply

        dialog_parent = parent if parent is not None else owner.frame

        self.dlg = wx.Dialog(
            dialog_parent,
            title=_("Print options"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.STAY_ON_TOP,
        )
        if _dlg_ref is not None:
            _dlg_ref[0] = self.dlg

        self._build_ui()
        self._bind_events()

        self.dlg.SetSizerAndFit(self._outer)
        self.dlg.CentreOnParent()

    # ── Helper ────────────────────────────────────────────────────────────────

    @staticmethod
    def _make_spin(parent, vmin, vmax, value, width=90):
        """Crea un wx.SpinCtrl senza tagliare i pulsanti +/-.

        FIX Linux (wxGTK)
        ─────────────────
        Su wxGTK le frecce +/- fanno parte del controllo e richiedono una
        larghezza minima propria (che dipende dal tema GTK/Qt). Imporre una
        `size` fissa troppo piccola (es. 90 px) le taglia: si vedeva solo su
        Linux, perché su Windows/macOS quella larghezza basta.

        Qui NON forziamo la size in costruzione: lasciamo che il controllo
        calcoli la sua best size (che INCLUDE le frecce) e imponiamo come
        larghezza minima il massimo tra quella desiderata e la best size.
        Così su Linux i pulsanti restano interi e su Windows/macOS la
        larghezza voluta è comunque rispettata.
        """
        sp = wx.SpinCtrl(parent, min=vmin, max=vmax, value=str(value))
        best = sp.GetBestSize()
        sp.SetMinSize(wx.Size(max(width, best.width), best.height))
        return sp

    # ── Costruzione UI ────────────────────────────────────────────────────────

    def _build_ui(self):
        """Costruisce il dialogo su DUE colonne.

        Schema (le due colonne hanno la stessa larghezza in tutte le righe):

            ┌─ Pagine per foglio ─────┬─ Colonne per pagina ────┐
            │  Posizione: [Centro]    │  ☐ Mostra interruzione  │
            ├─ Interruzioni pagina ───┼─ Scala ─────────────────┤
            │  Non spezzare strofe …  │  Scala (%)       [100%] │
            │    └ Margine minimo     │  Tastiere (%)    [Pred.]│
            │                         ├─ Impostazioni nel brano ┤
            ├─ Opzioni avanzate ──────┤  [Salva] [Carica]       │
            │  Rimuovi pagine bianche │  ☐ Salva anche tastiere │
            │    └ Soglia (%)         │  ℹ messaggio di stato   │
            │                         │                         │
            ├─ Diagnostica ───────────┴─────────────────────────┤
            │  ☐ Scrivi log   percorso del log…   [Apri cartella]│
            └────────────────────────────────────────────────────┘
            [📌]                                     [OK] [Annulla]

        Rispetto alla versione a colonna unica l'altezza passa da ~785 px a
        ~480 px (entra anche negli schermi 1366×768) e le impostazioni che
        dipendono da un'altra (margine minimo, soglia pagina vuota) sono
        rientrate sotto la casella che le abilita, con le caselle numeriche
        incolonnate sul bordo destro.
        """
        owner = self.owner
        dlg   = self.dlg
        PAD   = 6          # spazio interno ai riquadri
        INDENT = 22        # rientro delle impostazioni dipendenti
        self._outer = outer = wx.BoxSizer(wx.VERTICAL)

        def _box(label, orient=wx.VERTICAL):
            return wx.StaticBoxSizer(wx.StaticBox(dlg, label=label), orient)

        def _spin_row(label_ctrl, spin_ctrl, indent=0):
            """Riga «etichetta ........ [spin]» con rientro opzionale."""
            row = wx.BoxSizer(wx.HORIZONTAL)
            if indent:
                row.AddSpacer(indent)
            row.Add(label_ctrl, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, PAD)
            row.Add(spin_ctrl, 0, wx.ALIGN_CENTER_VERTICAL)
            return row

        # ══ Riga 1 · Pagine per foglio | Colonne per pagina ═══════════════
        box_pages = _box(_("Pages per sheet"), wx.VERTICAL)
        row_pages = wx.BoxSizer(wx.HORIZONTAL)
        self.rb_page1 = wx.ToggleButton(dlg, label=_("1 page"))
        self.rb_page2 = wx.ToggleButton(dlg, label=_("2 pages"))
        self.rb_page1.SetValue(not owner._two_pages_per_sheet)
        self.rb_page2.SetValue(owner._two_pages_per_sheet)
        row_pages.Add(self.rb_page1, 1, wx.EXPAND | wx.ALL, PAD)
        row_pages.Add(self.rb_page2, 1, wx.EXPAND | wx.TOP | wx.RIGHT | wx.BOTTOM, PAD)
        box_pages.Add(row_pages, 0, wx.EXPAND)

        box_cols = _box(_("Columns per page"), wx.VERTICAL)
        row_cols = wx.BoxSizer(wx.HORIZONTAL)
        self.rb_col1 = wx.ToggleButton(dlg, label=_("1 column"))
        self.rb_col2 = wx.ToggleButton(dlg, label=_("2 columns"))
        self.rb_col1.SetValue(owner._columns_per_page == 1)
        self.rb_col2.SetValue(owner._columns_per_page == 2)
        row_cols.Add(self.rb_col1, 1, wx.EXPAND | wx.ALL, PAD)
        row_cols.Add(self.rb_col2, 1, wx.EXPAND | wx.TOP | wx.RIGHT | wx.BOTTOM, PAD)
        box_cols.Add(row_cols, 0, wx.EXPAND)
        # Mostra/nasconde l'etichetta «interruzione di colonna» (con la linea
        # tratteggiata tra le colonne): ha senso solo con 2 colonne.
        self.cb_colbreak = wx.CheckBox(dlg, label=_("Show column break marker"))
        self.cb_colbreak.SetValue(bool(getattr(owner, '_show_column_break', True)))
        self.cb_colbreak.SetToolTip(_(
            "Shows or hides the dashed line and the \"column break\" label "
            "between the two columns. Available with 2 columns only."))
        box_cols.Add(self.cb_colbreak, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, PAD)

        # Posizione orizzontale del contenuto (Sinistra / Centrale)
        self.lbl_position = wx.StaticText(dlg, label=_("Position:"))
        self.ch_position = wx.Choice(dlg, choices=[_("Left"), _("Center")])
        self.ch_position.SetSelection(
            1 if getattr(owner, '_print_h_center', False) else 0)
        _pos_tip = _("Horizontal position of the song on the page: against the "
                     "left margin or centered. Not available with 2 columns or 2 pages per sheet.")
        self.lbl_position.SetToolTip(_pos_tip)
        self.ch_position.SetToolTip(_pos_tip)
        box_pages.Add(_spin_row(self.lbl_position, self.ch_position),
                      0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, PAD)
        self._update_position_enabled()

        # ══ Colonna sinistra · Ridimensionamento + Opzioni avanzate ═══════
        left = wx.BoxSizer(wx.VERTICAL)

        box_resize = _box(_("Page breaks"))

        # cb_shrink + nota secondaria
        shrink_panel = wx.Panel(dlg)
        shrink_vsz   = wx.BoxSizer(wx.VERTICAL)
        self.cb_shrink = wx.CheckBox(
            shrink_panel, label=_("Do not split verses and choruses across pages")
        )
        self.cb_shrink.SetValue(owner._shrink_to_fit)
        self.cb_shrink.SetToolTip(_(
            "A verse or chorus that does not fit at the bottom of the page moves "
            "whole to the next page instead of being cut. If the song exceeds the "
            "page by only a little, the margins are reduced first, down to the "
            "minimum below. With 2 columns only the margin reduction applies; use "
            "Fit to shrink the text."))
        note = wx.StaticText(shrink_panel, label=_("(prevent bottom clipping)"))
        note.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        nf = note.GetFont()
        nf.SetPointSize(max(7, nf.GetPointSize() - 1))
        note.SetFont(nf)
        shrink_vsz.Add(self.cb_shrink, 0)
        shrink_vsz.Add(note, 0, wx.LEFT, 20)
        self._shrink_panel = shrink_panel
        shrink_panel.SetSizer(shrink_vsz)
        box_resize.Add(shrink_panel, 0, wx.ALL, PAD)

        # Margine minimo: dipende da cb_shrink → rientrato sotto di essa
        self.lbl_min_margin = wx.StaticText(
            dlg, label=_("Minimum margin to recover space (mm):")
        )
        self.spin_min_margin = self._make_spin(
            dlg, 0, 20, min(20, max(0, int(getattr(owner, '_min_margin_shrink', 5)))),
        )
        box_resize.Add(_spin_row(self.lbl_min_margin, self.spin_min_margin, INDENT),
                       0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, PAD)

        self.cb_per_part = wx.CheckBox(
            dlg, label=_("Every {new_page} part on a separate sheet"))
        self.cb_per_part.SetValue(bool(getattr(owner, '_sheet_per_part', False)))
        self.cb_per_part.SetToolTip(_(
            "Off: Fit uses as few sheets as possible, placing the parts side by "
            "side. On: every part separated by {new_page} starts on a new sheet "
            "and can be larger. Only with 2 pages per sheet and a song that "
            "contains {new_page}."))
        box_resize.Add(self.cb_per_part, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, PAD)
        self._update_per_part_enabled()

        self.lbl_min_margin.Enable(owner._shrink_to_fit)
        self.spin_min_margin.Enable(owner._shrink_to_fit)

        left.Add(box_resize, 0, wx.EXPAND)
        left.AddSpacer(_GAP)

        # ── Opzioni avanzate ──────────────────────────────────────────
        box_adv = _box(_("Advanced options"))


        self.cb_remove_blank = wx.CheckBox(dlg, label=_("Remove blank pages"))
        self.cb_remove_blank.SetValue(owner._remove_blank_pages)
        self.cb_remove_blank.SetToolTip(_("Skip pages that are empty or contain only whitespace, based on the threshold below"))
        box_adv.Add(self.cb_remove_blank, 0, wx.ALL, PAD)

        self.lbl_blank_threshold = wx.StaticText(dlg, label=_("Blank page threshold (%):"))
        self.spin_blank_threshold = self._make_spin(
            dlg, 1, 95, getattr(owner, '_blank_page_threshold', 5),
        )
        box_adv.Add(_spin_row(self.lbl_blank_threshold, self.spin_blank_threshold, INDENT),
                    0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, PAD)

        self.lbl_blank_threshold.Enable(owner._remove_blank_pages)
        self.spin_blank_threshold.Enable(owner._remove_blank_pages)

        # Numero di pagina (facoltativo), in basso: nessuno / sinistra /
        # centro / destra. «Parti da» serve per numerare di seguito a un
        # libro di canti (stampando un brano alla volta).
        self.lbl_pagenum = wx.StaticText(dlg, label=_("Page number:"))
        self.ch_pagenum = wx.Choice(dlg, choices=[
            _("None"), _("Bottom left"), _("Bottom center"), _("Bottom right")])
        self.ch_pagenum.SetSelection(
            min(3, max(0, int(getattr(owner, '_print_page_pos', 0)))))
        _pn_tip = _(
            "Prints the page number at the bottom of each page, inside the "
            "bottom margin (keep it at least 12 mm). With 2 pages per sheet "
            "each half gets its own number.")
        self.lbl_pagenum.SetToolTip(_pn_tip)
        self.ch_pagenum.SetToolTip(_pn_tip)
        box_adv.Add(_spin_row(self.lbl_pagenum, self.ch_pagenum),
                    0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, PAD)

        self.lbl_pagenum_start = wx.StaticText(dlg, label=_("Start numbering from:"))
        self.spin_pagenum_start = self._make_spin(
            dlg, 1, 9999, max(1, int(getattr(owner, '_print_page_start', 1))))
        _ps_tip = _("Number of the first page printed (e.g. the page of the "
                    "song in the songbook).")
        self.lbl_pagenum_start.SetToolTip(_ps_tip)
        self.spin_pagenum_start.SetToolTip(_ps_tip)
        box_adv.Add(_spin_row(self.lbl_pagenum_start, self.spin_pagenum_start, INDENT),
                    0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, PAD)
        self._update_pagenum_enabled()

        left.Add(box_adv, 1, wx.EXPAND)

        # ══ Colonna destra · Scala + Impostazioni nel brano ═══════════════
        right = wx.BoxSizer(wx.VERTICAL)

        # ── Scala (griglia 3 colonne: etichetta | casella | pulsante) ──
        box_scale = _box(_("Scale"))
        grid_scale = wx.FlexGridSizer(2, 3, PAD, PAD)
        grid_scale.AddGrowableCol(0)

        lbl_scale = wx.StaticText(dlg, label=_("Scale (%):"))
        self.spin_font_scale = self._make_spin(
            dlg, 50, 200, getattr(owner, '_print_font_scale', 100),
        )
        # Pulsante che riporta la scala a 100% (aggiorna anche la casella).
        self.btn_scale_reset = wx.Button(dlg, wx.ID_ANY, _("100%"))
        self.btn_scale_reset.SetToolTip(_("Reset scale to 100%"))
        # Pulsante «Adatta»: imposta la scala più alta (max 100%) con cui il
        # brano entra in una pagina senza essere tagliato.
        self.btn_scale_fit = wx.Button(dlg, wx.ID_ANY, _("Fit"))
        self.btn_scale_fit.SetToolTip(_(
            "Set the largest scale (up to 100%) at which the song fits in the "
            "pages of the sheet (1, or 2 with 2 pages per sheet) without being "
            "cut. Takes columns and page size into account. Beat numbers stay "
            "above their chord. The keyboard size is not changed."))
        # Icona 16x16 sul pulsante «Adatta»: SVG (img/vector), ripiego sul PNG (img/)
        _set_button_icon(self.btn_scale_fit, 'auto_focus_print')

        # Dimensione delle tastiere (%): vale solo per la stampa. Parte dal
        # valore delle preferenze; il pulsante «Pref.» ci riporta la casella.
        self.lbl_kbd = lbl_kbd = wx.StaticText(dlg, label=_("Keyboard size (%):"))
        lbl_kbd.SetToolTip(_(
            "Size of the chord keyboards at the bottom of the page, for printing only "
            "(50-200%). Smaller keyboards let more of them fit on each row."))
        self.spin_kbd_scale = self._make_spin(
            dlg, 50, 200,
            getattr(owner, '_print_kbd_scale', None) or self._pref_kbd_scale(),
        )
        self.btn_kbd_reset = wx.Button(dlg, wx.ID_ANY, _("Default"))
        self.btn_kbd_reset.SetToolTip(_("Use the keyboard size set in the preferences"))

        # I due pulsanti «reset» hanno la stessa larghezza (la più grande)
        _bw = max(self.btn_scale_reset.GetBestSize().width,
                  self.btn_scale_fit.GetBestSize().width,
                  self.btn_kbd_reset.GetBestSize().width)
        for _b in (self.btn_scale_reset, self.btn_scale_fit, self.btn_kbd_reset):
            _b.SetMinSize(wx.Size(_bw, _b.GetBestSize().height))

        # Terza colonna della riga «Scala»: [100%] [Adatta] affiancati.
        _scale_btns = wx.BoxSizer(wx.HORIZONTAL)
        _scale_btns.Add(self.btn_scale_reset, 0, wx.ALIGN_CENTER_VERTICAL)
        _scale_btns.AddSpacer(PAD)
        _scale_btns.Add(self.btn_scale_fit, 0, wx.ALIGN_CENTER_VERTICAL)
        # Rotella arancione «in corso» accanto ad «Adatta» (disegnata a codice,
        # vedi _BusySpinner). Nascosta ma con lo spazio riservato, così il
        # dialogo non cambia misura quando compare.
        self.fit_spinner = None
        self._fit_busy = None
        self._fit_last_tick = 0.0
        try:
            self.fit_spinner = _BusySpinner(dlg, 24)
            self.fit_spinner.Hide()
            _scale_btns.AddSpacer(PAD)
            _scale_btns.Add(self.fit_spinner, 0,
                            wx.ALIGN_CENTER_VERTICAL
                            | wx.RESERVE_SPACE_EVEN_IF_HIDDEN)
        except Exception:
            _dbg_exc('fit_spinner')
            self.fit_spinner = None

        grid_scale.Add(lbl_scale, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_scale.Add(self.spin_font_scale, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_scale.Add(_scale_btns, 0, wx.ALIGN_CENTER_VERTICAL)
        for _w in (lbl_kbd, self.spin_kbd_scale, self.btn_kbd_reset):
            grid_scale.Add(_w, 0, wx.ALIGN_CENTER_VERTICAL)
        box_scale.Add(grid_scale, 0, wx.EXPAND | wx.ALL, PAD)

        right.Add(box_scale, 0, wx.EXPAND)
        right.AddSpacer(_GAP)

        # ── Impostazioni nel brano ────────────────────────────────────
        # Salva/carica le impostazioni di stampa in una riga di commento
        # «# {print_options: ...}» come PRIMA riga dell'editor. Le righe
        # «# {...}» non compaiono ne' in anteprima ne' in stampa.
        box_song = _box(_("Settings in the song"))
        row_song = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_save_to_editor = wx.Button(dlg, wx.ID_ANY, _("Save in editor"))
        self.btn_save_to_editor.SetToolTip(_(
            "Write these print settings as a comment line '# {print_options: ...}' "
            "at the top of the song. The line is not shown in the preview or in print."))
        self.btn_load_from_editor = wx.Button(dlg, wx.ID_ANY, _("Load from editor"))
        self.btn_load_from_editor.SetToolTip(_(
            "Read the print settings saved in the first line of the song "
            "and show them here. Press OK to apply them."))
        # Icone vettoriali (SVG) rasterizzate a 16x16; ripiego sul PNG
        for _btn, _name in ((self.btn_save_to_editor,   'save_to_editor'),
                            (self.btn_load_from_editor, 'load_from_editor')):
            _set_button_icon(_btn, _name)
        row_song.Add(self.btn_save_to_editor, 1, wx.RIGHT, PAD)
        row_song.Add(self.btn_load_from_editor, 1)
        box_song.Add(row_song, 0, wx.EXPAND | wx.ALL, PAD)
        # Chiede se scrivere anche la dimensione delle tastiere (`kbd=`) nella
        # riga salvata. Attiva solo se il brano contiene tastiere.
        self.cb_save_kbd = wx.CheckBox(dlg, wx.ID_ANY, _("Also save the keyboard size in the song"))
        self.cb_save_kbd.SetValue(getattr(owner, '_print_kbd_scale', None) is not None)
        box_song.Add(self.cb_save_kbd, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, PAD)
        # Riga di stato con icona «info» all'inizio della frase. Icona SVG
        # (img/vector/info.svg) 16x16; ripiego sul PNG (img/info.png). L'icona
        # compare solo quando c'è un messaggio da mostrare.
        row_status = wx.BoxSizer(wx.HORIZONTAL)
        self.bmp_song_status = None
        _info_bmp = _icon_bitmap('info', 16)
        if _info_bmp is not None and _info_bmp.IsOk():
            self.bmp_song_status = wx.StaticBitmap(dlg, wx.ID_ANY, _info_bmp)
            self.bmp_song_status.Hide()
            row_status.Add(self.bmp_song_status, 0,
                           wx.ALIGN_TOP | wx.RIGHT, 4)
        self.lbl_song_status = wx.StaticText(dlg, label=u"")
        self.lbl_song_status.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        # Spazio riservato per due righe: il messaggio (a capo automatico, vedi
        # _set_song_status) non deve far crescere o tagliare il dialogo.
        self.lbl_song_status.SetMinSize(
            wx.Size(-1, self.lbl_song_status.GetCharHeight() * 2 + 2))
        row_status.Add(self.lbl_song_status, 1, wx.ALIGN_TOP)
        box_song.Add(row_status, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, PAD)
        right.Add(box_song, 1, wx.EXPAND)
        self._refresh_kbd_controls()

        # ══ Griglia 2×2: le due colonne restano allineate su tutte le righe ═
        grid = wx.FlexGridSizer(2, 2, _GAP, _GAP)
        grid.AddGrowableCol(0, 1)
        grid.AddGrowableCol(1, 1)
        grid.AddGrowableRow(1)
        grid.Add(box_pages, 0, wx.EXPAND)
        grid.Add(box_cols,  0, wx.EXPAND)
        grid.Add(left,      0, wx.EXPAND)
        grid.Add(right,     0, wx.EXPAND)
        outer.Add(grid, 0, wx.EXPAND | wx.ALL, _GAP)

        # ══ Diagnostica · a tutta larghezza, su una riga ══════════════════
        box_diag_outer = _box(_("Diagnostics"), wx.VERTICAL)
        box_diag = wx.BoxSizer(wx.HORIZONTAL)       # riga: casella | percorso | pulsante
        box_diag_outer.Add(box_diag, 0, wx.EXPAND)
        self.cb_debug = wx.CheckBox(dlg, label=_("Write page layout log"))
        self.cb_debug.SetValue(getattr(owner, '_print_debug', False))
        self.cb_debug.SetToolTip(
            _("Save how the song is split into pages to this file:") + "\n" + _debug_log_path())
        box_diag.Add(self.cb_debug, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, PAD)

        # Percorso del log: grigio, piccolo, abbreviato al centro se troppo
        # lungo (il percorso completo è nel tooltip).
        lbl_path = wx.StaticText(dlg, label=_debug_log_path(),
                                 style=wx.ST_ELLIPSIZE_MIDDLE)
        lbl_path.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        pf_ = lbl_path.GetFont()
        pf_.SetPointSize(max(7, pf_.GetPointSize() - 1))
        lbl_path.SetFont(pf_)
        lbl_path.SetMinSize(wx.Size(60, -1))     # lascia che si accorci
        lbl_path.SetToolTip(_debug_log_path())
        box_diag.Add(lbl_path, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, PAD)

        self.btn_open_log = wx.Button(dlg, wx.ID_ANY, _("Open folder"))
        self.btn_open_log.SetToolTip(_("Open the folder that contains the log file"))
        # Icona vettoriale (SVG) 16x16 sul pulsante «Apri cartella»; ripiego sul PNG
        _set_button_icon(self.btn_open_log, 'open_log_folder')
        # Stessa altezza dei pulsanti «Salva nell'editor» / «Carica dall'editor»
        self.btn_open_log.SetMinSize(wx.Size(-1, max(
            self.btn_save_to_editor.GetBestSize().height,
            self.btn_load_from_editor.GetBestSize().height,
            self.btn_open_log.GetBestSize().height)))
        box_diag.Add(self.btn_open_log, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, PAD)

        # Sotto il percorso: data e ora dell'ultima modifica del file di log
        self.lbl_log_mtime = wx.StaticText(dlg, label=self._log_mtime_text())
        self.lbl_log_mtime.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        self.lbl_log_mtime.SetFont(pf_)
        box_diag_outer.Add(self.lbl_log_mtime, 0,
                           wx.LEFT | wx.RIGHT | wx.BOTTOM, PAD + 2)
        outer.Add(box_diag_outer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, _GAP)

        # ══ Bottoni ═══════════════════════════════════════════════════════
        outer.Add(wx.StaticLine(dlg), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, _GAP)

        self._pinned = [getattr(owner, '_print_options_pinned', False)]

        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_pin = wx.Button(dlg, wx.ID_ANY, u"", size=(32, -1))
        set_pin_state(self.btn_pin, self._pinned[0])
        self.btn_pin.SetToolTip(_("Keep this dialog open after applying"))
        self.btn_ok     = wx.Button(dlg, wx.ID_OK,     _("OK"))
        self.btn_cancel = wx.Button(dlg, wx.ID_CANCEL, _("Cancel"))
        self.btn_ok.SetDefault()

        btn_sizer.Add(self.btn_pin,    0, wx.RIGHT, 4)
        btn_sizer.AddStretchSpacer()
        btn_sizer.Add(self.btn_ok,     0, wx.RIGHT, 4)
        btn_sizer.Add(self.btn_cancel, 0)
        outer.Add(btn_sizer, 0, wx.EXPAND | wx.ALL, _GAP)

    # ── Bind ──────────────────────────────────────────────────────────────────

    def _bind_events(self):
        self.rb_page1.Bind(wx.EVT_TOGGLEBUTTON, self._on_page1)
        self.rb_page2.Bind(wx.EVT_TOGGLEBUTTON, self._on_page2)
        self.rb_col1.Bind(wx.EVT_TOGGLEBUTTON, self._on_col1)
        self.rb_col2.Bind(wx.EVT_TOGGLEBUTTON, self._on_col2)
        self.cb_shrink.Bind(wx.EVT_CHECKBOX, self._on_shrink_changed)
        self.cb_remove_blank.Bind(wx.EVT_CHECKBOX, self._on_remove_blank_changed)
        self.ch_pagenum.Bind(wx.EVT_CHOICE, self._on_pagenum_changed)
        self.btn_pin.Bind(wx.EVT_BUTTON, self._on_pin)
        self.btn_scale_reset.Bind(wx.EVT_BUTTON, self._on_scale_reset)
        self.btn_scale_fit.Bind(wx.EVT_BUTTON, self._on_scale_fit)
        self.btn_kbd_reset.Bind(wx.EVT_BUTTON, self._on_kbd_reset)
        self.spin_kbd_scale.Bind(wx.EVT_SPINCTRL, self._on_kbd_spin)
        self.btn_open_log.Bind(wx.EVT_BUTTON, self._on_open_log_folder)
        self.btn_ok.Bind(wx.EVT_BUTTON, self._on_ok)
        self.btn_save_to_editor.Bind(wx.EVT_BUTTON, self._on_save_to_editor)
        self.btn_load_from_editor.Bind(wx.EVT_BUTTON, self._on_load_from_editor)

    # ── Handler eventi ────────────────────────────────────────────────────────

    def _on_page1(self, evt):
        self.rb_page1.SetValue(True)
        self.rb_page2.SetValue(False)
        self._update_position_enabled()

    def _on_page2(self, evt):
        self.rb_page2.SetValue(True)
        self.rb_page1.SetValue(False)
        self._update_position_enabled()

    def _update_position_enabled(self):
        """«Posizione» vale solo con 1 colonna di testo per pagina e
        1 pagina per foglio."""
        ok = (not self.rb_col2.GetValue()) and (not self.rb_page2.GetValue())
        was_ok = self.ch_position.IsEnabled()
        if was_ok and not ok:
            # Si ricorda la scelta dell'utente e si mostra «Centrale»
            # (disattivato): con 2 colonne / 2 pagine il brano riempie la
            # colonna, quindi la voce non è modificabile.
            self._pos_saved = self.ch_position.GetSelection()
            self.ch_position.SetSelection(1)
        elif ok and not was_ok:
            self.ch_position.SetSelection(getattr(self, '_pos_saved', 0))
        self.lbl_position.Enable(ok)
        self.ch_position.Enable(ok)
        self._update_per_part_enabled()
        # «Mostra interruzione di colonna» vale solo con 2 colonne.
        self.cb_colbreak.Enable(self.rb_col2.GetValue())

    def _update_per_part_enabled(self):
        """La casella ha effetto solo con 2 pagine per foglio e {new_page}."""
        if getattr(self, 'cb_per_part', None) is None:
            return              # il dialogo è ancora in costruzione
        stc = getattr(self.owner, 'text', None)
        parts = (SongpressPrintout._split_on_new_page(stc.GetText())
                 if stc is not None else [])
        self.cb_per_part.Enable(self.rb_page2.GetValue() and len(parts) > 1)

    def _on_col1(self, evt):
        self.rb_col1.SetValue(True)
        self.rb_col2.SetValue(False)
        self._update_position_enabled()

    def _on_col2(self, evt):
        self.rb_col2.SetValue(True)
        self.rb_col1.SetValue(False)
        self._update_position_enabled()

    @staticmethod
    def _log_mtime_text():
        """Testo con data e ora dell'ultima modifica del file di log
        (formato gg/mm/aaaa hh:mm:ss, ora locale), oppure l'avviso che il
        file non esiste ancora."""
        path = _debug_log_path()
        try:
            ts = datetime.datetime.fromtimestamp(os.path.getmtime(path))
            return _("Log last modified:") + u" " + ts.strftime('%d/%m/%Y %H:%M:%S')
        except OSError:
            return _("Log file not created yet.")

    def _on_open_log_folder(self, evt):
        if not _open_debug_log_folder():
            wx.MessageBox(
                _("Unable to open the folder:") + "\n" + os.path.dirname(_debug_log_path()),
                _("Error"), wx.OK | wx.ICON_ERROR, self.dlg)

    def _on_scale_reset(self, evt):
        # Riporta la scala a 100% aggiornando anche la casella (SpinCtrl).
        self.spin_font_scale.SetValue(100)

    # ── «Adatta»: indicatore di attività ──────────────────────────────────────
    # Il calcolo gira nel thread della GUI (wx.MemoryDC e il Renderer non sono
    # thread-safe), quindi la rotella gira solo se si cede ogni tanto il
    # controllo al ciclo eventi: lo fa _fit_tick(), chiamato fra un passo e
    # l'altro del calcolo e al massimo ~20 volte al secondo.

    def _fit_busy_begin(self):
        self.btn_scale_fit.Disable()
        try:
            self._fit_busy = wx.BusyCursor()
        except Exception:
            self._fit_busy = None
        if self.fit_spinner is not None:
            self.fit_spinner.Show()
            self.fit_spinner.Start()
        self._fit_last_tick = 0.0
        self._fit_tick()            # fa disegnare subito la rotella

    def _fit_busy_end(self):
        """Ferma rotella e cursore di attesa (si può chiamare più volte)."""
        if self.fit_spinner is not None and self.fit_spinner.IsShown():
            self.fit_spinner.Stop()
            self.fit_spinner.Hide()
        self._fit_busy = None       # distrugge il wx.BusyCursor
        self.btn_scale_fit.Enable()

    def _fit_tick(self):
        now = time.monotonic()
        if now - self._fit_last_tick < 0.03:
            return
        self._fit_last_tick = now
        if self.fit_spinner is not None:
            self.fit_spinner.Tick()
        try:
            # SafeYield(None, ...) disabilita l'input di tutte le finestre
            # durante lo yield: niente OK/Annulla premuti a metà calcolo.
            wx.SafeYield(None, True)
        except Exception:
            pass

    def _on_scale_fit(self, evt):
        self._fit_busy_begin()
        try:
            self._do_scale_fit()
        finally:
            self._fit_busy_end()

    def _do_scale_fit(self):
        """Imposta la Scala sul valore più alto (max 100%) con cui il brano
        entra nelle pagine del foglio. Usa le impostazioni mostrate ORA nel
        dialogo (pagine per foglio, colonne, dimensione tastiere, formato e
        margini eventualmente cambiati ma non ancora applicati).

        La dimensione delle tastiere NON viene mai modificata: si regola solo
        la scala del testo. Il risultato viene sempre verificato con
        l'impaginazione VERA (SongpressPrintout.pages_at_scale): se in stampa
        sfora ancora, la scala scende di 1% alla volta finché rientra."""
        o = self.owner
        pend = getattr(self, '_pending_page', None) or {}
        lo = 50
        try:
            # Foglio: formato/orientamento in sospeso oppure quelli correnti.
            pid = pend.get('paper', o._print_data.GetPaperId())
            w_mm, h_mm = _paper_size_mm(pid)
            orient = pend.get('orient', o._print_data.GetOrientation())
            if orient == wx.LANDSCAPE:
                w_mm, h_mm = h_mm, w_mm
            if 'margins' in pend:
                mt, mb, ml, mr = pend['margins']
            else:
                mt, mb, ml, mr = (o._margin_top, o._margin_bottom,
                                  o._margin_left, o._margin_right)
            # Pagina REALE (area stampabile) e risoluzione dell'ultima
            # anteprima/stampa, se nota: sono quelle su cui impagina la stampa.
            ppi_fit, ppis = 600, (600, 1200)
            lp = getattr(o, '_last_layout_page', None)
            if lp:
                try:
                    dw = lp['paper_mm'][0] - lp['eff_mm'][0]
                    dh = lp['paper_mm'][1] - lp['eff_mm'][1]
                    if orient != lp['orient']:
                        dw, dh = dh, dw          # foglio ruotato: scambia
                    if -1.0 <= dw <= 30.0 and -1.0 <= dh <= 30.0:
                        w_mm, h_mm = w_mm - dw, h_mm - dh
                    ppi_fit = int(round(lp['ppi'][0])) or 600
                    ppis = (ppi_fit,)
                except Exception:
                    _dbg_exc('fit_scale: pagina reale')
            cols = 2 if self.rb_col2.GetValue() else 1
            shrink = bool(self.cb_shrink.GetValue())
            block_aware = shrink and cols < 2
            min_m = self.spin_min_margin.GetValue()
            two = self.rb_page2.GetValue()
            pref = self._pref_kbd_scale()
            cur = self.spin_kbd_scale.GetValue()

            # Tastiere: si usa sempre la dimensione impostata nel dialogo.
            kbd = cur
            verified = None
            for kbd in (cur,):
                printout = SongpressPrintout(
                    o, "fit", two_pages_per_sheet=two, font_scale=100,
                    kbd_scale=None if kbd == pref else kbd,
                    page_pos=self.ch_pagenum.GetSelection())
                printout._progress = self._fit_tick
                printout._per_part = bool(two and self.cb_per_part.GetValue())
                (fs, eff, n_avail, n_used, e_w, e_h,
                 h_ok, h_max) = printout.compute_fit_scale(
                    cols, (w_mm, h_mm), (mt, mb, ml, mr), shrink=shrink,
                    min_margin_mm=min_m, ppi=ppi_fit,
                    progress=self._fit_tick)
                pct = min(100, int(math.floor(fs * 100.0 + 1e-6)))
                _dbg('fit_scale pages=%s cols=%s paper=%.0fx%.0f margins=%s '
                     'block=%s kbd=%s fs=%.4f eff=%.4f avail=%s used=%s '
                     'e_width=%.4f e_height=%.4f usable_h=%.1f content_h=%.1f '
                     '-> %d%%'
                     % (2 if two else 1, cols, w_mm, h_mm, (mt, mb, ml, mr),
                        block_aware, kbd, fs, eff, n_avail, n_used,
                        e_w, e_h, h_ok, h_max, pct))
                verified = None
                if n_used is not None and pct >= lo:
                    # Verifica con l'impaginazione vera; scende finché entra.
                    p = pct
                    while p >= lo:
                        self._fit_tick()
                        n_real = printout.pages_at_scale(
                            p, (w_mm, h_mm), (mt, mb, ml, mr), cols, shrink,
                            min_m, ppis=ppis)
                        _dbg('fit_verify kbd=%s scale=%d%% pages=%s avail=%s'
                             % (kbd, p, n_real, n_avail))
                        if n_real <= n_avail:
                            verified = p
                            break
                        p -= 1
                if verified is not None and verified >= 100:
                    break           # entra a scala piena: tastiere sufficienti
        except Exception:
            _dbg_exc('fit_scale')
            self._fit_busy_end()        # niente cursore di attesa sul messaggio
            wx.MessageBox(_("Unable to compute the scale."),
                          _("Error"), wx.OK | wx.ICON_ERROR, self.dlg)
            return

        # Dimensione tastiere scelta (la casella «salva nel brano» si spunta
        # da sola se è diversa dalle preferenze, come quando si usa la casella)
        if kbd != cur:
            self.spin_kbd_scale.SetValue(kbd)
            if self.cb_save_kbd.IsEnabled() and kbd != pref:
                self.cb_save_kbd.SetValue(True)

        if verified is None:
            self.spin_font_scale.SetValue(lo)
            self._fit_busy_end()        # niente cursore di attesa sul messaggio
            wx.MessageBox(
                _("The song does not fit in the pages of the sheet even at "
                  "50%. The scale was set to 50%; the rest continues on the "
                  "next page."),
                _("Print options"), wx.OK | wx.ICON_INFORMATION, self.dlg)
            return
        self.spin_font_scale.SetValue(min(100, verified))

    @staticmethod
    def _pref_kbd_scale():
        """Dimensione tastiere delle preferenze (valore globale, mai quello
        temporaneo di una stampa, che viene ripristinato dopo ogni render)."""
        try:
            return KlavierRenderer.get_keyboard_scale_pct()
        except Exception:
            return 100

    # Direttive che disegnano una tastiera: {taste: ...} e {fingering: ...}
    # con un argomento; le righe di commento («#») non contano.
    _KBD_DIRECTIVE_RE = re.compile(r'\{\s*(?:taste|fingering)\s*:\s*[^}\s]', re.IGNORECASE)

    def _song_has_keyboards(self):
        """True se il brano nell'editor contiene almeno una tastiera."""
        stc = getattr(self.owner, 'text', None)
        if stc is None:
            return False
        try:
            text = stc.GetText()
        except Exception:
            return False
        for line in text.splitlines():
            if line.lstrip().startswith(u'#'):
                continue
            if self._KBD_DIRECTIVE_RE.search(line):
                return True
        return False

    def _refresh_kbd_controls(self):
        """Abilita le impostazioni delle tastiere (dimensione e casella «salva
        nel brano») solo se il brano contiene tastiere."""
        has = self._song_has_keyboards()
        for w in (self.lbl_kbd, self.spin_kbd_scale, self.btn_kbd_reset,
                  self.cb_save_kbd):
            w.Enable(has)
        self.cb_save_kbd.SetToolTip(
            _("Write the keyboard size ('kbd=') in the saved line. "
              "Without it, printing uses the size set in the preferences.")
            if has else
            _("No keyboards found in the song."))

    def _on_kbd_spin(self, evt):
        # Un valore diverso dalle preferenze è quasi certamente voluto: la
        # casella «salva nel brano» si spunta da sola (si può togliere).
        if self.cb_save_kbd.IsEnabled() and \
                self.spin_kbd_scale.GetValue() != self._pref_kbd_scale():
            self.cb_save_kbd.SetValue(True)
        evt.Skip()

    def _on_kbd_reset(self, evt):
        # Riporta la casella al valore delle preferenze (e non lo salva).
        self.spin_kbd_scale.SetValue(self._pref_kbd_scale())
        self.cb_save_kbd.SetValue(False)

    def _on_shrink_changed(self, evt):
        enabled = self.cb_shrink.GetValue()
        self.lbl_min_margin.Enable(enabled)
        self.spin_min_margin.Enable(enabled)
        evt.Skip()

    def _update_pagenum_enabled(self):
        """«Parti da» ha senso solo se il numero di pagina è attivo."""
        on = self.ch_pagenum.GetSelection() > 0
        self.lbl_pagenum_start.Enable(on)
        self.spin_pagenum_start.Enable(on)

    def _on_pagenum_changed(self, evt):
        self._update_pagenum_enabled()
        evt.Skip()

    def _on_remove_blank_changed(self, evt):
        enabled = self.cb_remove_blank.GetValue()
        self.lbl_blank_threshold.Enable(enabled)
        self.spin_blank_threshold.Enable(enabled)
        evt.Skip()

    def _on_pin(self, evt):
        self._pinned[0] = not self._pinned[0]
        self.owner._print_options_pinned = self._pinned[0]
        set_pin_state(self.btn_pin, self._pinned[0])

    def _on_ok(self, evt):
        self._apply_options()
        if not self._pinned[0]:
            self.dlg.EndModal(wx.ID_OK)

    # ── Impostazioni salvate nel brano (prima riga dell'editor) ───────────────

    _PRINT_LINE_RE = re.compile(r'^\s*#\s*\{\s*print_options\s*:\s*([^}]*)\}\s*$',
                                re.IGNORECASE)

    def _collect_settings(self):
        """Raccoglie le impostazioni correnti del dialogo (+ pagina)."""
        o = self.owner
        pend = getattr(self, '_pending_page', None) or {}
        pd = o._print_data
        margins = pend.get('margins') or (
            o._margin_top, o._margin_bottom, o._margin_left, o._margin_right)
        settings = [
            ('pages',    2 if self.rb_page2.GetValue() else 1),
            ('cols',     2 if self.rb_col2.GetValue() else 1),
            ('shrink',   int(self.cb_shrink.GetValue())),
            ('minmargin', self.spin_min_margin.GetValue()),
            ('blank',    int(self.cb_remove_blank.GetValue())),
            ('blankthr', self.spin_blank_threshold.GetValue()),
            ('scale',    self.spin_font_scale.GetValue()),
            ('pos',      self.ch_position.GetSelection()),
            ('colbreak', int(self.cb_colbreak.GetValue())),
            ('paper',    pend.get('paper', pd.GetPaperId())),
            ('orient',   pend.get('orient', pd.GetOrientation())),
            ('margins',  ','.join(str(int(m)) for m in margins)),
        ]
        # 'kbd' è facoltativa: si scrive solo se il brano ha tastiere e la
        # casella «salva la dimensione» è spuntata. Va prima di 'paper'.
        if self.cb_save_kbd.IsEnabled() and self.cb_save_kbd.GetValue():
            _i = [k for k, _v in settings].index('paper')
            settings.insert(_i, ('kbd', self.spin_kbd_scale.GetValue()))
        # 'pagenum' / 'pagestart' sono facoltative: si scrivono solo se il
        # numero di pagina è attivo. Vanno prima di 'paper'.
        if self.ch_pagenum.GetSelection() > 0:
            _i = [k for k, _v in settings].index('paper')
            settings.insert(_i, ('pagenum', self.ch_pagenum.GetSelection()))
            settings.insert(_i + 1, ('pagestart', self.spin_pagenum_start.GetValue()))
        if self.cb_per_part.GetValue():
            _i = [k for k, _v in settings].index('paper')
            settings.insert(_i, ('perpart', 1))
        return settings

    def _first_line(self, stc):
        if stc is None or not stc.GetLineCount():
            return u""
        return stc.GetLine(0).rstrip(u"\r\n")

    def _on_save_to_editor(self, evt):
        stc = getattr(self.owner, 'text', None)
        if stc is None:
            return
        self._refresh_kbd_controls()
        line = u"# {print_options: " + u"; ".join(
            u"%s=%s" % kv for kv in self._collect_settings()) + u"}"
        eol = {0: u"\r\n", 1: u"\r"}.get(stc.GetEOLMode(), u"\n")
        stc.BeginUndoAction()
        try:
            if self._PRINT_LINE_RE.match(self._first_line(stc)):
                stc.SetTargetStart(0)
                stc.SetTargetEnd(stc.GetLineEndPosition(0))
                stc.ReplaceTarget(line)
            else:
                stc.InsertText(0, line + eol)
        finally:
            stc.EndUndoAction()
        self._set_song_status(_("Settings saved in the first line of the editor."))
        self.dlg.Layout()

    def _set_song_status(self, text):
        """Mostra il messaggio di stato (con l'icona info, se disponibile)."""
        self.lbl_song_status.SetLabel(text)
        # A capo automatico entro la larghezza del riquadro (max 2 righe)
        try:
            self.lbl_song_status.Wrap(max(120, self.lbl_song_status.GetSize().width))
        except Exception:
            pass
        if getattr(self, 'bmp_song_status', None) is not None:
            self.bmp_song_status.Show(bool(text))

    def _on_load_from_editor(self, evt):
        stc = getattr(self.owner, 'text', None)
        first = self._first_line(stc)
        problems = check_print_options_line(first)
        m = self._PRINT_LINE_RE.match(first)
        if not m:
            if problems:
                # riga print_options presente ma malformata (es. manca la '}')
                self._show_print_problems(problems)
            else:
                wx.MessageBox(
                    _("No print settings found in the first line of the editor.\n"
                      "Use 'Save in editor' first."),
                    _("Print options"), wx.OK | wx.ICON_INFORMATION, self.dlg)
            return
        kv = {}
        for part in m.group(1).split(u";"):
            if u"=" in part:
                k, v = part.split(u"=", 1)
                kv[k.strip().lower()] = v.strip()

        def _int(key, lo, hi):
            try:
                n = int(kv[key])
            except (KeyError, ValueError):
                return None
            return n if lo <= n <= hi else None

        v = _int('pages', 1, 2)
        if v is not None:
            self.rb_page1.SetValue(v == 1)
            self.rb_page2.SetValue(v == 2)
            self._update_position_enabled()
        v = _int('cols', 1, 2)
        if v is not None:
            self.rb_col1.SetValue(v == 1)
            self.rb_col2.SetValue(v == 2)
            self._update_position_enabled()
        v = _int('shrink', 0, 1)
        if v is not None:
            self.cb_shrink.SetValue(bool(v))
            self.lbl_min_margin.Enable(bool(v))
            self.spin_min_margin.Enable(bool(v))
        v = _int('minmargin', 0, 20)
        if v is not None:
            self.spin_min_margin.SetValue(v)
        v = _int('blank', 0, 1)
        if v is not None:
            self.cb_remove_blank.SetValue(bool(v))
            self.lbl_blank_threshold.Enable(bool(v))
            self.spin_blank_threshold.Enable(bool(v))
        v = _int('blankthr', 1, 95)
        if v is not None:
            self.spin_blank_threshold.SetValue(v)
        v = _int('scale', 50, 200)
        if v is not None:
            self.spin_font_scale.SetValue(v)
        v = _int('pos', 0, 1)
        if v is not None:
            self.ch_position.SetSelection(v)
        v = _int('colbreak', 0, 1)
        if v is not None:
            self.cb_colbreak.SetValue(bool(v))
        # 'perpart' è facoltativa: se manca la casella è disattivata
        self.cb_per_part.SetValue(_int('perpart', 0, 1) == 1)
        # 'kbd' è facoltativa: se manca (o non è valida) si torna al valore
        # delle preferenze, per non portarsi dietro quello di un altro brano.
        v = _int('kbd', 50, 200)
        self.spin_kbd_scale.SetValue(v if v is not None else self._pref_kbd_scale())
        self.cb_save_kbd.SetValue(v is not None)
        # 'pagenum' / 'pagestart' sono facoltative: se mancano il brano non ha
        # numero di pagina (e si riparte da 1), per non portarsi dietro la
        # scelta di un altro brano.
        v = _int('pagenum', 0, 3)
        self.ch_pagenum.SetSelection(v if v is not None else 0)
        v = _int('pagestart', 1, 9999)
        self.spin_pagenum_start.SetValue(v if v is not None else 1)
        self._update_pagenum_enabled()
        # Formato carta, orientamento e margini non hanno controlli in questo
        # dialogo: vengono applicati con OK insieme al resto.
        pend = {}
        v = _int('paper', 0, 200)
        if v is not None:
            pend['paper'] = v
        v = _int('orient', 1, 2)
        if v is not None:
            pend['orient'] = v
        try:
            mg = [int(x) for x in kv.get('margins', u"").split(u",")]
            if len(mg) == 4 and all(0 <= x <= 100 for x in mg):
                pend['margins'] = tuple(mg)
        except ValueError:
            pass
        self._pending_page = pend
        if problems:
            self._set_song_status(_("Settings loaded with warnings. Press OK to apply."))
            self.dlg.Layout()
            self._show_print_problems(problems)
        else:
            self._set_song_status(_("Settings loaded from the editor. Press OK to apply."))
            self.dlg.Layout()

    def _show_print_problems(self, problems):
        """Elenca i problemi trovati nella riga print_options."""
        lines = [u"%s (%s %d): %s" % (
                    _("Error") if sev == 'error' else _("Warning"),
                    _("column"), col, msg)
                 for col, sev, msg in problems]
        icon = wx.ICON_ERROR if any(s == 'error' for _c, s, _m in problems) \
            else wx.ICON_WARNING
        wx.MessageBox(
            _("Problems found in the print settings line:") + u"\n\n" + u"\n".join(lines),
            _("Print options"), wx.OK | icon, self.dlg)

    # ── Logica ────────────────────────────────────────────────────────────────

    def _apply_options(self):
        o = self.owner
        pend = getattr(self, '_pending_page', None)
        if pend:
            if 'margins' in pend:
                (o._margin_top, o._margin_bottom,
                 o._margin_left, o._margin_right) = pend['margins']
            if 'paper' in pend:
                o._print_data.SetPaperId(pend['paper'])
            if 'orient' in pend:
                o._print_data.SetOrientation(pend['orient'])
            self._pending_page = None
        o._two_pages_per_sheet  = self.rb_page2.GetValue()
        o._columns_per_page     = 2 if self.rb_col2.GetValue() else 1
        # (se la casella è disattivata resta la scelta salvata, come «Posizione»)
        o._show_column_break    = self.cb_colbreak.GetValue()
        o._shrink_to_fit        = self.cb_shrink.GetValue()
        o._min_margin_shrink    = self.spin_min_margin.GetValue()
        o._sheet_per_part       = self.cb_per_part.GetValue()
        o._remove_blank_pages   = self.cb_remove_blank.GetValue()
        o._blank_page_threshold = self.spin_blank_threshold.GetValue()
        o._print_font_scale     = self.spin_font_scale.GetValue()
        o._print_page_pos       = self.ch_pagenum.GetSelection()
        o._print_page_start     = self.spin_pagenum_start.GetValue()
        if self.ch_position.IsEnabled():
            o._print_h_center   = (self.ch_position.GetSelection() == 1)
        # (se disattivata resta la scelta salvata: la voce mostra «Centrale»
        # solo perché con 2 colonne / 2 pagine non è applicabile)
        # Uguale alle preferenze -> None: così, cambiando la preferenza,
        # la stampa la segue; un valore diverso vale solo per la stampa.
        _kbd = self.spin_kbd_scale.GetValue()
        o._print_kbd_scale      = None if _kbd == self._pref_kbd_scale() else _kbd
        global PRINT_DEBUG
        o._print_debug          = self.cb_debug.GetValue()
        PRINT_DEBUG             = o._print_debug
        # Persistenza immediata (la scala non viene salvata)
        try:
            o._SavePageMargins()
        except Exception:
            _dbg_exc('apply_options: SavePageMargins')
        if self.on_apply is not None:
            self.on_apply()

    def show(self):
        """Mostra il dialog in modo modale. Restituisce True se confermato."""
        result = self.dlg.ShowModal()
        self.dlg.Destroy()
        return result == wx.ID_OK


# ══════════════════════════════════════════════════════════════════════════════
# PrintManager  (mixin da aggiungere a SongpressFrame)
# ══════════════════════════════════════════════════════════════════════════════

class PrintManager:
    """
    Mixin che raccoglie tutto lo stato e i metodi legati alla stampa.

    Aggiungere come base di SongpressFrame e chiamare PrintManager.__init__(self)
    nel costruttore di SongpressFrame, PRIMA di _LoadPageMargins().
    """

    # ── Dizionario formato carta ───────────────────────────────────────────────

    _PAPER_SIZE_MM = _PAPER_SIZE_MM

    # ── Init ──────────────────────────────────────────────────────────────────

    def __init__(self):
        self._print_data = wx.PrintData()
        self._print_data.SetPaperId(wx.PAPER_A4)
        self._print_data.SetOrientation(wx.PORTRAIT)

        # Margini in mm
        self._margin_top    = 15
        self._margin_bottom = 15
        self._margin_left   = 15
        self._margin_right  = 15

        # Opzioni di stampa
        self._two_pages_per_sheet  = False
        self._columns_per_page     = 1
        self._show_column_break    = True   # mostra «interruzione di colonna» (solo 2 colonne)
        self._remove_blank_pages   = False
        self._blank_page_threshold = 5
        self._shrink_to_fit        = False
        self._min_margin_shrink    = 5
        self._print_font_scale     = 100
        self._sheet_per_part       = False  # ogni parte {new_page} su un foglio
        self._print_h_center       = False  # Posizione: False = sinistra, True = centrale
        self._print_page_pos       = 0      # numero di pagina: 0 nessuno, 1 sx, 2 centro, 3 dx
        self._print_page_start     = 1      # primo numero di pagina
        self._print_kbd_scale      = None   # None = dimensione tastiere delle preferenze
        self._print_options_pinned = False
        self._print_debug          = False

        self._preview_frame = None

    # ── Persist ───────────────────────────────────────────────────────────────

    def _SavePageMargins(self):
        """Salva margini, formato carta, orientamento e TUTTE le opzioni di stampa.

        NOTA: ``_print_font_scale`` (Scala %) non viene mai salvato:
        deve ripartire sempre da 100 ad ogni avvio.

        Con l'opzione «Salva le impostazioni scelte nell'anteprima di stampa»
        disattivata non scrive nulla: le modifiche valgono fino alla chiusura
        del programma e i valori salvati in precedenza restano invariati.
        """
        pref = getattr(self, 'pref', None)
        if not getattr(pref, 'savePrintPreviewOptions', True):
            return
        try:
            self.config.SetPath('/PageSetup')
            self.config.Write('margin_top',           str(self._margin_top))
            self.config.Write('margin_bottom',        str(self._margin_bottom))
            self.config.Write('margin_left',          str(self._margin_left))
            self.config.Write('margin_right',         str(self._margin_right))
            self.config.Write('paper_id',             str(self._print_data.GetPaperId()))
            self.config.Write('orientation',          str(self._print_data.GetOrientation()))
            self.config.Write('printer_name',         self._print_data.GetPrinterName() or '')
            self.config.Write('shrink_to_fit',        '1' if self._shrink_to_fit else '0')
            self.config.Write('min_margin_shrink',    str(self._min_margin_shrink))
            # ── Opzioni del dialog «Opzioni di stampa» ────────────────────
            self.config.Write('two_pages_per_sheet',  '1' if self._two_pages_per_sheet else '0')
            self.config.Write('columns_per_page',     str(self._columns_per_page))
            self.config.Write('show_column_break',    '1' if self._show_column_break else '0')
            self.config.Write('remove_blank_pages',   '1' if self._remove_blank_pages else '0')
            self.config.Write('blank_page_threshold', str(self._blank_page_threshold))
            self.config.Write('print_options_pinned', '1' if self._print_options_pinned else '0')
            self.config.Write('print_debug',          '1' if self._print_debug else '0')
            self.config.Write('print_h_center',       '1' if self._print_h_center else '0')
            self.config.Write('sheet_per_part',       '1' if self._sheet_per_part else '0')
            self.config.Write('print_page_pos',       str(self._print_page_pos))
            self.config.Write('print_page_start',     str(self._print_page_start))
            # Scala volutamente NON salvata (reset a 100 ad ogni riapertura).
            self.config.DeleteEntry('print_font_scale', False)
            # Opzione «Riduci se eccede» rimossa: si elimina il valore rimasto.
            self.config.DeleteEntry('fit_to_page', False)
            # Opzione «Non replicare» rimossa: si elimina il valore rimasto.
            self.config.DeleteEntry('no_mirror_right', False)
            self.config.Flush()
        except Exception:
            _dbg_exc('SavePageMargins')

    def _LoadPageMargins(self):
        """Ripristina margini, formato carta, orientamento e opzioni di riduzione."""
        try:
            self.config.SetPath('/PageSetup')
            top         = self.config.Read('margin_top')
            bottom      = self.config.Read('margin_bottom')
            left        = self.config.Read('margin_left')
            right       = self.config.Read('margin_right')
            if top:    self._margin_top    = int(top)
            if bottom: self._margin_bottom = int(bottom)
            if left:   self._margin_left   = int(left)
            if right:  self._margin_right  = int(right)
            paper_id    = self.config.Read('paper_id')
            if paper_id:
                self._print_data.SetPaperId(int(paper_id))
            orientation = self.config.Read('orientation')
            if orientation:
                self._print_data.SetOrientation(int(orientation))
            # Stampante scelta in «Impostazioni driver»: si riusa solo se è
            # ancora installata (altrimenti resta quella di default).
            printer = self.config.Read('printer_name')
            if printer:
                _inst = _installed_printers()
                if _inst is None or printer in _inst:
                    self._print_data.SetPrinterName(printer)
            shrink      = self.config.Read('shrink_to_fit')
            if shrink:
                self._shrink_to_fit = (shrink == '1')
            min_m       = self.config.Read('min_margin_shrink')
            if min_m:
                self._min_margin_shrink = min(20, max(0, int(min_m)))

            # ── Opzioni del dialog «Opzioni di stampa» ────────────────────
            def _rb(key, current):
                v = self.config.Read(key)
                return (v == '1') if v else current

            def _ri(key, current, lo=None, hi=None):
                v = self.config.Read(key)
                if not v:
                    return current
                try:
                    n = int(v)
                except ValueError:
                    return current
                if lo is not None and n < lo:
                    return current
                if hi is not None and n > hi:
                    return current
                return n

            self._two_pages_per_sheet  = _rb('two_pages_per_sheet',  self._two_pages_per_sheet)
            self._columns_per_page     = _ri('columns_per_page',     self._columns_per_page, 1, 2)
            self._show_column_break    = _rb('show_column_break',    self._show_column_break)
            self._remove_blank_pages   = _rb('remove_blank_pages',   self._remove_blank_pages)
            self._blank_page_threshold = _ri('blank_page_threshold', self._blank_page_threshold, 1, 95)
            self._print_options_pinned = _rb('print_options_pinned', self._print_options_pinned)
            self._print_h_center       = _rb('print_h_center',       self._print_h_center)
            self._sheet_per_part       = _rb('sheet_per_part',       self._sheet_per_part)
            self._print_page_pos       = _ri('print_page_pos',       self._print_page_pos, 0, 3)
            self._print_page_start     = _ri('print_page_start',     self._print_page_start, 1, 9999)
            global PRINT_DEBUG
            self._print_debug = _rb('print_debug', self._print_debug)
            PRINT_DEBUG = self._print_debug

            # Opzione «Non replicare» rimossa: si elimina il valore rimasto.
            self.config.DeleteEntry('no_mirror_right', False)
            self.config.Flush()
            # La scala non è persistente: sempre 100% all'avvio.
            self._print_font_scale = 100
            # Nemmeno la dimensione tastiere di stampa: vale quella delle preferenze.
            self._print_kbd_scale = None
        except Exception:
            _dbg_exc('LoadPageMargins')

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _GetPaperSizeMm(self):
        """Restituisce (w_mm, h_mm) del foglio tenendo conto dell'orientamento."""
        w, h = _paper_size_mm(self._print_data.GetPaperId())
        if self._print_data.GetOrientation() == wx.LANDSCAPE:
            w, h = h, w
        return w, h

    def _make_printout(self, title=None):
        """Crea e restituisce un SongpressPrintout configurato.

        Se c'è una selezione attiva nell'editor, stampa solo quella;
        altrimenti stampa l'intero documento (gestito da _ensure_layout).
        """
        if title is None:
            title = _("Print")
        return SongpressPrintout(
            self, title,
            two_pages_per_sheet=self._two_pages_per_sheet,
            font_scale=getattr(self, '_print_font_scale', 100),
            kbd_scale=getattr(self, '_print_kbd_scale', None),
            h_center=getattr(self, '_print_h_center', False),
            page_pos=getattr(self, '_print_page_pos', 0),
            page_start=getattr(self, '_print_page_start', 1),
        )

    # ── Azioni ────────────────────────────────────────────────────────────────

    def _run_page_setup(self, parent):
        """Mostra «Impostazione pagina» (formato, orientamento, margini) e, se
        confermato, aggiorna self._print_data e i margini. True se confermato.
        Usato sia dal menu sia dal pulsante dell'anteprima."""
        data = wx.PageSetupDialogData(self._print_data)
        data.SetMarginTopLeft(wx.Point(self._margin_left, self._margin_top))
        data.SetMarginBottomRight(wx.Point(self._margin_right, self._margin_bottom))
        dlg = wx.PageSetupDialog(parent, data)
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return False
            result = dlg.GetPageSetupData()
            self._print_data    = wx.PrintData(result.GetPrintData())
            tl                  = result.GetMarginTopLeft()
            br                  = result.GetMarginBottomRight()
            self._margin_left   = tl.x
            self._margin_top    = tl.y
            self._margin_right  = br.x
            self._margin_bottom = br.y
            # Formato carta, orientamento e margini scelti qui devono
            # ritrovarsi alla prossima apertura del programma.
            try:
                self._SavePageMargins()
            except Exception:
                _dbg_exc('run_page_setup: SavePageMargins')
            return True
        finally:
            dlg.Destroy()

    def OnPageSetup(self, evt):
        """Apre il dialog di impostazione pagina (formato, orientamento, margini)."""
        if self._run_page_setup(self.frame):
            w_mm, h_mm = self._GetPaperSizeMm()
            self.previewCanvas.SetPageSizeMm(w_mm, h_mm)
            self.previewCanvas.SetPageMarginsMm(self._margin_top, self._margin_bottom)

    def _show_print_options(self, pf):
        """Mostra «Opzioni di stampa» sopra l'anteprima `pf`.

        Dopo «OK» l'anteprima viene ricreata con le nuove opzioni; se il pin è
        attivo anche il dialogo viene riaperto (vedi
        _reopen_print_options_if_pinned). Usato dal pulsante «Opzioni di
        stampa...» e dalla riapertura automatica."""
        _dlg_ref = [None]

        def _do_apply():
            self.previewCanvas.SetColumns(self._columns_per_page)
            self.previewCanvas.Refresh(self._get_display_text())
            if self._print_options_pinned and _dlg_ref[0] is not None:
                _dlg_ref[0].EndModal(wx.ID_OK)

                def _deferred_reopen():
                    pf.Close()
                    self.OnPrintPreview(None)
                    wx.CallAfter(
                        wx.CallLater, 50,
                        lambda: self._reopen_print_options_if_pinned()
                    )
                wx.CallAfter(_deferred_reopen)
            else:
                pf.Close()
                wx.CallAfter(self.OnPrintPreview, None)

        self._ask_two_pages_per_sheet(parent=pf, on_apply=_do_apply, _dlg_ref=_dlg_ref)

    def _reopen_print_options_if_pinned(self):
        """Riapre il dialog opzioni di stampa se il pin era attivo.
        Chiamato da wx.CallLater dopo che OnPrintPreview ha creato il nuovo pf."""
        if not getattr(self, '_print_options_pinned', False):
            return
        pf = getattr(self, '_preview_frame', None)
        if pf is None or not pf.IsShown():
            return
        self._show_print_options(pf)

    def _ask_two_pages_per_sheet(self, parent=None, on_apply=None, _dlg_ref=None):
        """
        Mostra il dialog «Opzioni di stampa» (grafica ottimizzata).

        Args:
            parent:   finestra padre (default: self.frame)
            on_apply: callable invocato dopo il salvataggio delle opzioni
            _dlg_ref: lista [None] popolata con l'istanza wx.Dialog
        """
        dlg_wrapper = PrintOptionsDialog(
            owner=self,
            parent=parent,
            on_apply=on_apply,
            _dlg_ref=_dlg_ref,
        )
        return dlg_wrapper.show()

    def OnPrint(self, evt):
        """Stampa il brano esattamente come mostrato nell'anteprima."""
        if getattr(self.pref, 'showPrintPreview', True):
            self.OnPrintPreview(evt)
            return

        _dbg_new_session()

        pdd = wx.PrintDialogData(self._print_data)
        dlg = wx.PrintDialog(self.frame, pdd)
        if dlg.ShowModal() != wx.ID_OK:
            dlg.Destroy()
            return
        self._print_data = wx.PrintData(dlg.GetPrintDialogData().GetPrintData())
        dlg.Destroy()

        pdd2    = wx.PrintDialogData(self._print_data)
        printer = wx.Printer(pdd2)
        title   = os.path.splitext(os.path.basename(self.document))[0] \
                  if self.document else _("Print")
        printout = self._make_printout(title)
        success  = printer.Print(self.frame, printout, False)
        if not success:
            if printer.GetLastError() == wx.PRINTER_ERROR:
                wx.MessageBox(
                    _("An error occurred while printing.\nPlease check your printer settings."),
                    _("Print error"),
                    wx.OK | wx.ICON_ERROR,
                    self.frame,
                )
            # In caso di fallimento wx non prende ownership: distruggiamo noi
            printout.Destroy()
        # In caso di successo wx prende ownership del printout: non chiamare Destroy()

    def OnPrintPreview(self, evt):
        """Mostra l'anteprima di stampa del brano."""
        _dbg_new_session()          # il log di impaginazione riparte da zero
        self.previewCanvas.Refresh(self._get_display_text())
        base_title = os.path.splitext(os.path.basename(self.document))[0] \
                     if self.document else _("Print")
        start, end = self.text.GetSelection()
        has_sel    = (start != end)
        if has_sel:
            title = u"{} — {}".format(base_title, _("Selection"))
        else:
            title = base_title

        printout1 = self._make_printout(title)
        printout2 = self._make_printout(title)
        preview   = wx.PrintPreview(printout1, printout2, self._print_data)

        if not preview.IsOk():
            wx.MessageBox(
                _("Unable to create print preview.\nPlease check your printer settings."),
                _("Print preview error"),
                wx.OK | wx.ICON_ERROR,
                self.frame,
            )
            return

        _always_on_top = getattr(getattr(self, 'pref', None), 'printPreviewAlwaysOnTop', False)
        _pf_style = wx.DEFAULT_FRAME_STYLE | wx.STAY_ON_TOP if _always_on_top else wx.DEFAULT_FRAME_STYLE
        pf = wx.PreviewFrame(preview, self.frame, _("Print preview"),
                             style=_pf_style)
        pf.Initialize()
        self._preview_frame = pf

        # ── Personalizzazione toolbar di anteprima ─────────────────────
        ctrl_bar = None
        get_cb   = getattr(pf, 'GetControlBar', None)
        if get_cb is not None:
            ctrl_bar = get_cb()
        if ctrl_bar is None:
            for child in pf.GetChildren():
                if isinstance(child, wx.PreviewControlBar):
                    ctrl_bar = child
                    break

        if ctrl_bar is not None:
            # Rinomina bottoni nativi seguendo la locale attiva
            _label_map = {
                "Print":    _("Print..."),
                "Print...": _("Print..."),
                "Next":     _("Next page"),
                "Prev":     _("Previous page"),
                "Previous": _("Previous page"),
                "First":    _("First page"),
                "Last":     _("Last page"),
                "Close":    _("Close"),
            }
            for child in ctrl_bar.GetChildren():
                if isinstance(child, wx.Button):
                    lbl = child.GetLabel().strip()
                    if lbl in _label_map:
                        child.SetLabel(_label_map[lbl])
            # ATTENZIONE: wx.Window.FindWindowById è di fatto una ricerca
            # GLOBALE (parent=None): con più PreviewFrame in vita — succede
            # quando la preview viene ricreata dopo «OK» in Opzioni di stampa,
            # perché la vecchia finestra è solo in attesa di distruzione —
            # restituisce i bottoni della barra VECCHIA. Cerchiamo quindi
            # esplicitamente solo fra i figli di questa control bar.
            def _find_child_by_id(parent, wid):
                if wid is None:
                    return None
                for ch in parent.GetChildren():
                    if ch.GetId() == wid:
                        return ch
                return None

            _preview_print_id = getattr(wx, 'ID_PREVIEW_PRINT', wx.ID_PRINT)
            btn_print = _find_child_by_id(ctrl_bar, _preview_print_id)
            if btn_print is None:
                btn_print = _find_child_by_id(ctrl_bar, wx.ID_PRINT)
            if btn_print is not None:
                btn_print.SetLabel(_("Print..."))

            # Misura di tutte le icone della barra: fissa oppure uguale a
            # quella delle barre degli strumenti, secondo le preferenze.
            _icon_px = getattr(getattr(self, 'pref', None),
                               'printPreviewIconPx', _PREVIEW_ICON_SIZE)

            # Icona per il bottone «Stampa» nativo della preview bar
            # Grafica VETTORIALE (img/vector/print_icon.svg). Ripiega sul PNG
            # se l'SVG manca o wxPython è troppo vecchio.
            if btn_print is not None:
                _set_toolbar_icon(btn_print, 'print_icon', _icon_px)

            # Icone per i bottoni nativi di zoom (- e +) della preview bar,
            # e per le frecce verdi native Precedente/Successiva/
            # Prima/Ultima pagina. Sono tutti wx.BitmapButton SENZA
            # etichetta testuale: vanno identificati tramite gli ID nativi
            # assegnati da wxWidgets alla control bar, non per label.
            # Zoom − / +: grafica VETTORIALE (SVG) rasterizzata a _icon_px.
            # Se l'SVG manca o wxPython è troppo vecchio, ripiega sui PNG.
            _zoom_in_id  = getattr(wx, 'ID_PREVIEW_ZOOM_IN', 9)
            _zoom_out_id = getattr(wx, 'ID_PREVIEW_ZOOM_OUT', 10)
            _prev_id     = getattr(wx, 'ID_PREVIEW_PREVIOUS', 3)
            _next_id     = getattr(wx, 'ID_PREVIEW_NEXT', 2)
            _first_id    = getattr(wx, 'ID_PREVIEW_FIRST', 6)
            _last_id     = getattr(wx, 'ID_PREVIEW_LAST', 7)

            # Nome dell'icona (img/vector/NOME.svg, ripiego img/NOME.png)
            _nav_icon_by_id = {
                _zoom_out_id: 'minus_printer',
                _zoom_in_id:  'plus_printer',
                _prev_id:     'left',
                _next_id:     'right',
                _first_id:    'first_page',
                _last_id:     'last_page',
            }

            def _iter_descendants(win):
                for ch in win.GetChildren():
                    yield ch
                    yield from _iter_descendants(ch)

            for child in _iter_descendants(ctrl_bar):
                if not isinstance(child, wx.AnyButton):
                    continue
                # Zoom − / + e frecce di navigazione pagine.
                _icon_name = _nav_icon_by_id.get(child.GetId())
                if _icon_name:
                    _set_toolbar_icon(child, _icon_name, _icon_px)

            # Bottone «Impostazioni driver»
            btn_driver = wx.Button(ctrl_bar, wx.ID_ANY, _("Driver settings..."))
            if not _set_toolbar_icon(btn_driver, 'option_printer', _icon_px):
                # Icona di fallback: stampante dal catalogo wxArtProvider
                bmp = wx.ArtProvider.GetBitmap(wx.ART_PRINT, wx.ART_BUTTON,
                                               wx.Size(_icon_px, _icon_px))
                if bmp.IsOk():
                    safe_set_bitmap(btn_driver, bmp, wx.LEFT)

            def on_driver_settings(e):
                hwnd = None
                if wx.Platform == '__WXMSW__':
                    try:
                        hwnd = pf.GetHandle()
                    except Exception:
                        hwnd = None
                # «Impostazioni driver» apre il driver della stampante di
                # default di Windows (spesso «Microsoft Print to PDF»), non
                # quella fisica: si lascia scegliere quale aprire.
                # Con l'opzione «Chiedi quale stampante…» disattivata nelle
                # preferenze si apre, senza chiedere, il driver della stampante
                # di default di Windows (comportamento originale).
                _ask = getattr(getattr(self, 'pref', None), 'askDriverPrinter', True)
                if not _ask:
                    self._print_data.SetPrinterName('')
                _names = _installed_printers() if _ask else None
                if _names and len(_names) > 1:
                    _cur = self._print_data.GetPrinterName().strip()
                    if not _cur:
                        try:
                            import win32print
                            _cur = win32print.GetDefaultPrinter()
                        except Exception:
                            _cur = ''
                    _dlg = wx.SingleChoiceDialog(
                        pf, _("Choose the printer whose driver settings to open:"),
                        _("Driver settings"), _names)
                    if _cur in _names:
                        _dlg.SetSelection(_names.index(_cur))
                    try:
                        if _dlg.ShowModal() != wx.ID_OK:
                            return
                        self._print_data.SetPrinterName(_dlg.GetStringSelection())
                    finally:
                        _dlg.Destroy()
                orient_before = self._print_data.GetOrientation()
                try:
                    self._print_data = _open_driver_settings(self._print_data, parent_hwnd=hwnd)
                except Exception as exc:
                    wx.MessageBox(
                        _("Unable to open the driver settings:\n{err}").format(err=exc),
                        _("Error"), wx.OK | wx.ICON_ERROR, pf
                    )
                    return
                orient_after  = self._print_data.GetOrientation()
                # Salva subito orientamento e formato carta eventualmente
                # cambiati dal pannello del driver.
                try:
                    self._SavePageMargins()
                except Exception:
                    _dbg_exc('driver_settings: SavePageMargins')
                # Aggiorna la status bar (duplex/colore/orientamento possono essere cambiati)
                try:
                    _sb._refresh_labels()
                except Exception:
                    pass
                # Se l'orientamento è cambiato la preview mostra ancora il foglio
                # nel verso sbagliato: bisogna ricrearla con i nuovi dati di stampa.
                if orient_after != orient_before:
                    pf.Close()
                    wx.CallAfter(self.OnPrintPreview, None)

            btn_driver.Bind(wx.EVT_BUTTON, on_driver_settings)

            # Bottone «Opzioni di stampa»
            btn_options = wx.Button(ctrl_bar, wx.ID_ANY, _("Print options..."))
            _set_toolbar_icon(btn_options, 'print_icon2', _icon_px)
            btn_options.Bind(wx.EVT_BUTTON, lambda e: self._show_print_options(pf))

            # Bottone «Impostazione pagina»
            btn_page_setup  = wx.Button(ctrl_bar, wx.ID_ANY, _("Page setup..."))
            _set_toolbar_icon(btn_page_setup, 'file-black-icon', _icon_px)

            def on_page_setup_preview(e):
                # Se confermato, l'anteprima va ricreata con i nuovi dati.
                if self._run_page_setup(pf):
                    pf.Close()
                    wx.CallAfter(self.OnPrintPreview, None)

            btn_page_setup.Bind(wx.EVT_BUTTON, on_page_setup_preview)

            # Bottone «Chiudi»
            btn_close = wx.Button(ctrl_bar, wx.ID_ANY, _("Close"))
            _set_toolbar_icon(btn_close, 'close_print_dialog', _icon_px)
            btn_close.Bind(wx.EVT_BUTTON, lambda e: pf.Close())

            # Rimuove il bottone «Chiudi» nativo della preview control bar
            # (altrimenti compare doppio, senza icona, accanto al nostro).
            # Si cercano TUTTI i candidati fra i figli di *questa* barra:
            # per id wx.ID_PREVIEW_CLOSE/wx.ID_CANCEL oppure per etichetta.
            _close_ids = set()
            for _n in ('ID_PREVIEW_CLOSE', 'ID_CANCEL', 'ID_CLOSE'):
                _v = getattr(wx, _n, None)
                if _v is not None:
                    _close_ids.add(_v)
            _close_labels = {'Close', 'Chiudi', _('Close')}

            _natives = []
            for child in ctrl_bar.GetChildren():
                if child is btn_close or not isinstance(child, wx.Button):
                    continue
                if child.GetId() in _close_ids or child.GetLabel().strip() in _close_labels:
                    _natives.append(child)

            _cb_sizer = ctrl_bar.GetSizer()
            for _native_close in _natives:
                try:
                    if _cb_sizer:
                        _cb_sizer.Detach(_native_close)
                    _native_close.Hide()
                    # Distruzione differita: eliminarlo subito dentro la
                    # costruzione della barra può lasciare il sizer incoerente.
                    wx.CallAfter(_native_close.Destroy)
                except Exception:
                    pass

            # Inserisce i bottoni personalizzati nella toolbar
            # (le etichette duplex/colore sono nella status bar in basso)
            sizer = ctrl_bar.GetSizer()
            if sizer:
                spacer_idx = None
                for i in range(sizer.GetItemCount() - 1, -1, -1):
                    item = sizer.GetItem(i)
                    if item.IsSpacer() and item.GetProportion() > 0:
                        spacer_idx = i
                        break
                ins = (spacer_idx + 1) if spacer_idx is not None else sizer.GetItemCount()
                sizer.Insert(ins,     btn_page_setup, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 2)
                sizer.Insert(ins + 1, btn_driver,     0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 2)
                sizer.Insert(ins + 2, btn_options,    0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 2)
                sizer.Insert(ins + 3, btn_close,      0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 2)

            # Uniforma altezza dei bottoni personalizzati a quella dei
            # bottoni nativi della preview bar (quelli di sinistra).
            def _native_ref_height():
                # Prova prima il bottone «Print» nativo, poi qualunque
                # altro bottone nativo diverso dai nostri custom.
                _custom = (btn_page_setup, btn_driver, btn_options, btn_close)
                ref = btn_print
                if ref is not None and ref not in _custom:
                    h = ref.GetBestSize().height
                    if h > 4:
                        return h
                for child in ctrl_bar.GetChildren():
                    if isinstance(child, wx.Button) and child not in _custom:
                        h = child.GetBestSize().height
                        if h > 4:
                            return h
                return btn_options.GetBestSize().height

            _custom_btns = (btn_page_setup, btn_driver, btn_options, btn_close)

            def _fit_bar_height():
                # Con icone grandi la barra deve alzarsi (e con icone piccole
                # abbassarsi): si ricalcola la sua altezza minima e si
                # reimpagina la finestra di anteprima.
                ctrl_bar.InvalidateBestSize()
                if sizer:
                    ctrl_bar.SetMinSize(wx.Size(-1, sizer.CalcMin().height))
                pf.Layout()
                ctrl_bar.Layout()

            ref_h = _native_ref_height()
            for btn in _custom_btns:
                best = btn.GetBestSize()
                btn.SetMinSize(wx.Size(best.width, max(ref_h, best.height)))
            _fit_bar_height()

            def _equalize_heights():
                try:
                    h = _native_ref_height()
                    if h < 4:
                        return
                    for btn in _custom_btns:
                        best = btn.GetBestSize()
                        bh = max(h, best.height)
                        btn.SetMinSize(wx.Size(best.width, bh))
                        btn.SetSize(wx.Size(best.width, bh))
                    _fit_bar_height()
                except Exception:
                    _dbg_exc('preview: equalize_heights')
            wx.CallAfter(_equalize_heights)

        pf.Show()

        # ── Barra di stato personalizzata (fronte/retro + colore) ─────────────
        # wx.StatusBar nativa non supporta testo colorato per campo su Windows,
        # quindi usiamo un wx.Panel agganciato come StatusBar owner-draw.
        class _ColoredStatusBar(wx.StatusBar):
            """
            Status bar con testo colorato per i campi 1, 2 e icona nel campo 3.

            Campo 0 → testo nativo wxWidgets ("Pagina N di M").
            Campo 1 → stato fronte/retro.
            Campo 2 → modalità colore.
            Campo 3 → icona orientamento foglio (wx.StaticBitmap disegnata a codice).

            Se live_poll=True un wx.Timer interroga il driver ogni _POLL_MS ms
            così le etichette si aggiornano in tempo reale anche mentre il
            pannello del driver è aperto.
            Se live_poll=False la lettura avviene una sola volta all'apertura
            e rimane fissa fino alla chiusura della preview.
            """

            _POLL_MS = 1500   # intervallo di polling in millisecondi

            # ── dizionari statici ──────────────────────────────────────────
            _DUPLEX_LABELS = {
                wx.DUPLEX_SIMPLEX:    (lambda: _("Duplex: off (simplex)"),           wx.Colour(160, 160, 160)),
                wx.DUPLEX_HORIZONTAL: (lambda: _("Duplex: ON — short-edge binding"), wx.Colour( 20, 140,  60)),
                wx.DUPLEX_VERTICAL:   (lambda: _("Duplex: ON — long-edge binding"),  wx.Colour( 20, 140,  60)),
            }
            _COLOR_LABELS = {
                "color":   (lambda: _("Color: color print"),   wx.Colour(  0, 100, 200)),
                "mono":    (lambda: _("Color: black & white"), wx.Colour( 80,  80,  80)),
                "unknown": (lambda: _("Color: unknown"),       wx.Colour(180,  80,   0)),
            }

            def __init__(self, parent, print_data_ref, live_poll=True,
                         scope_text="", scope_colour=None):
                super().__init__(parent, style=wx.STB_DEFAULT_STYLE)
                # print_data_ref: callable → wx.PrintData corrente
                self._get_pd   = print_data_ref
                self._live     = live_poll

                # Campo 4: larghezza fissa per l'icona (bitmap + padding)
                self.SetFieldsCount(5)
                self.SetStatusWidths([-1, -2, -2, -2, 44])

                # Campo 1: fronte/retro
                self._lbl_duplex = wx.StaticText(self, wx.ID_ANY, "")
                _f1 = self._lbl_duplex.GetFont()
                _f1.SetWeight(wx.FONTWEIGHT_BOLD)
                self._lbl_duplex.SetFont(_f1)

                # Campo 2: colore
                self._lbl_color = wx.StaticText(self, wx.ID_ANY, "")
                _f2 = self._lbl_color.GetFont()
                _f2.SetWeight(wx.FONTWEIGHT_BOLD)
                self._lbl_color.SetFont(_f2)

                # Campo 3: ambito di stampa (intero documento / solo selezione).
                # È fisso per la sessione di anteprima, quindi impostato una volta.
                self._lbl_scope = wx.StaticText(self, wx.ID_ANY, scope_text)
                _f3 = self._lbl_scope.GetFont()
                _f3.SetWeight(wx.FONTWEIGHT_BOLD)
                self._lbl_scope.SetFont(_f3)
                if scope_colour is not None:
                    self._lbl_scope.SetForegroundColour(scope_colour)

                # Campo 4: icona orientamento — placeholder, bitmap creata al primo reposition
                self._bmp_orient = _orientation_icon(False, 20)
                self._lbl_orient = wx.StaticBitmap(self, wx.ID_ANY, self._bmp_orient)
                self._last_orient = None   # None → forza primo aggiornamento

                # Stato precedente per evitare refresh inutili
                self._last_duplex = None
                self._last_color  = None

                # Prima lettura sempre immediata
                self._refresh_labels()

                # Timer: avviato solo se live_poll è attivo
                self._timer = wx.Timer(self)
                self.Bind(wx.EVT_TIMER, self._on_timer, self._timer)
                if self._live:
                    self._timer.Start(self._POLL_MS)

                self.Bind(wx.EVT_SIZE, self._on_size)
                wx.CallAfter(self._reposition)

            # ── aggiornamento etichette ────────────────────────────────────

            def _label_duplex(self, mode):
                """Restituisce (text, colour) per la modalità duplex `mode`."""
                entry = self._DUPLEX_LABELS.get(mode)
                if entry:
                    text_fn, colour = entry
                    return text_fn(), colour
                return _("Duplex: unknown (mode {})").format(mode), wx.Colour(180, 80, 0)

            def _label_color(self, mode):
                """Restituisce (text, colour) per la modalità colore `mode`."""
                entry = self._COLOR_LABELS.get(mode)
                if entry:
                    text_fn, colour = entry
                    return text_fn(), colour
                return _("Color: unknown"), wx.Colour(180, 80, 0)

            def _refresh_labels(self):
                """Interroga il driver (UNA lettura per duplex, colore e
                orientamento) e aggiorna le etichette se cambiate."""
                changed = False

                try:
                    duplex, color, orient = _read_devmode_info(self._get_pd())
                    # L'orientamento mostrato deve essere quello con cui si
                    # stampa davvero, cioe' quello di wx.PrintData (usato dal
                    # layout e cambiato da «Imposta pagina»). Il DEVMODE della
                    # stampante resta quello di default del driver e non lo
                    # segue: l'icona non cambiava.
                    _dm_orient = orient
                    try:
                        orient = self._get_pd().GetOrientation()
                    except Exception:
                        pass
                    if getattr(self, '_dbg_orient', None) != (_dm_orient, orient):
                        self._dbg_orient = (_dm_orient, orient)
                        _dbg('status bar orient: driver=%s printdata=%s '
                             '(1=verticale, 2=orizzontale)' % (_dm_orient, orient))
                except Exception:
                    duplex, color, orient = wx.DUPLEX_SIMPLEX, "unknown", wx.PORTRAIT

                d_text, d_colour = self._label_duplex(duplex)
                if d_text != self._last_duplex:
                    self._last_duplex = d_text
                    self._lbl_duplex.SetLabel(d_text)
                    self._lbl_duplex.SetForegroundColour(d_colour)
                    changed = True

                c_text, c_colour = self._label_color(color)
                if c_text != self._last_color:
                    self._last_color = c_text
                    self._lbl_color.SetLabel(c_text)
                    self._lbl_color.SetForegroundColour(c_colour)
                    changed = True

                landscape = (orient == wx.LANDSCAPE)
                if landscape != self._last_orient:
                    self._last_orient = landscape
                    # Ricostruisce il bitmap con l'altezza attuale del campo
                    try:
                        field_h = self.GetFieldRect(4).height
                    except Exception:
                        field_h = 20
                    self._bmp_orient = _orientation_icon(landscape, field_h)
                    self._lbl_orient.SetBitmap(self._bmp_orient)
                    changed = True

                if changed:
                    wx.CallAfter(self._reposition)

            def _on_timer(self, evt):
                self._refresh_labels()

            # ── layout ────────────────────────────────────────────────────

            def _reposition(self):
                try:
                    r1 = self.GetFieldRect(1)
                    r2 = self.GetFieldRect(2)
                    r3 = self.GetFieldRect(3)
                    r4 = self.GetFieldRect(4)
                    pad = 4
                    for lbl, r in ((self._lbl_duplex, r1),
                                   (self._lbl_color, r2),
                                   (self._lbl_scope, r3)):
                        _, h = lbl.GetBestSize()
                        y = r.y + max(0, (r.height - h) // 2)
                        lbl.SetPosition(wx.Point(r.x + pad, y))
                        lbl.SetSize(wx.Size(r.width - pad * 2, h))
                    # Campo 4: icona centrata nel campo
                    bw, bh = self._lbl_orient.GetBestSize()
                    ix = r4.x + max(0, (r4.width  - bw) // 2)
                    iy = r4.y + max(0, (r4.height - bh) // 2)
                    self._lbl_orient.SetPosition(wx.Point(ix, iy))
                except Exception:
                    pass

            def _on_size(self, evt):
                evt.Skip()
                wx.CallAfter(self._reposition)

            def stop_timer(self):
                """Ferma il polling; chiamato alla chiusura della preview."""
                try:
                    if self._timer.IsRunning():
                        self._timer.Stop()
                except Exception:
                    pass

        _live_poll = getattr(self, 'pref', None)
        _live_poll = getattr(_live_poll, 'liveDriverPoll', True) if _live_poll else True
        if has_sel:
            _scope_text   = _("Printing selection only")
            _scope_colour = wx.Colour(180, 80, 0)      # ambra: NON tutto il doc
        else:
            _scope_text   = _("Printing whole document")
            _scope_colour = wx.Colour(20, 140, 60)     # verde: intero documento
        _sb = _ColoredStatusBar(pf, lambda: self._print_data, live_poll=_live_poll,
                                scope_text=_scope_text, scope_colour=_scope_colour)
        pf.SetStatusBar(_sb)

        # Al chiusura della preview: ferma il timer di polling e ripristina il canvas
        def _on_preview_close(e):
            e.Skip()
            _sb.stop_timer()
            # _get_display_text applica gli stessi filtri dell'anteprima
            # ({meta:} compreso)
            wx.CallAfter(
                lambda: self.previewCanvas.Refresh(self._get_display_text()))
        pf.Bind(wx.EVT_CLOSE, _on_preview_close)
        # Dimensiona la finestra di anteprima al 90% dell'area di lavoro
        display_idx = wx.Display.GetFromWindow(self.frame)
        if display_idx == wx.NOT_FOUND:
            display_idx = 0
        display     = wx.Display(display_idx)
        client_area = display.GetClientArea()
        preview_w   = min(int(client_area.width  * 0.90), client_area.width)
        preview_h   = min(int(client_area.height * 0.90), client_area.height)
        pf.SetSize(wx.Size(preview_w, preview_h))
        pf.CentreOnScreen()
