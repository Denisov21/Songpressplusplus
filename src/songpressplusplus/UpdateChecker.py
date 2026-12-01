# coding: utf-8

###############################################################
# Name:        UpdateChecker.py
# Purpose:     Controllo aggiornamenti di Songpress++ (Windows e Linux)
# Author:      Denisov21 (https://github.com/Denisov21/Songpressplusplus)
# License:     GNU GPL v2
##############################################################
"""Controlla se su GitHub e' stata pubblicata una versione piu' recente.

Mostra una finestra di avviso con le modifiche della nuova versione (le note
della release) e i pulsanti per scaricare il file o aprire la pagina della
release: non scarica ne' installa nulla da solo.

La parte di logica (parse_version, compare_versions, fetch_latest_version) non
dipende da wx e si puo' provare da sola; wx serve solo a check_for_updates(),
che mostra il messaggio.
"""

import json
import os
import platform
import re
import sys
import threading
import urllib.request
import webbrowser

REPO_URL = u"https://github.com/Denisov21/Songpressplusplus"
RELEASES_API = u"https://api.github.com/repos/Denisov21/Songpressplusplus/releases/latest"
TAGS_API = u"https://api.github.com/repos/Denisov21/Songpressplusplus/tags"
TIMEOUT = 10  # secondi
MAX_NOTES_CHARS = 6000  # le note piu' lunghe vengono accorciate
# Prima versione distribuita per Windows solo a 64 bit
FIRST_64BIT_ONLY = (8, 2, 0, 0)

# Esiti di compare_versions()
NEWER_AVAILABLE = 'newer_available'   # su GitHub c'e' una versione piu' recente
UP_TO_DATE = 'up_to_date'             # stessa versione
AHEAD = 'ahead'                       # la versione installata e' piu' recente di quella pubblicata
UNKNOWN = 'unknown'                   # una delle due non ha un numero (es. 'dev')


def _(text):
    """Traduzione via wx, importato solo quando serve (cosi' il resto del
    modulo funziona anche senza wx). Il nome '_' e' quello che gli strumenti
    di estrazione (Poedit, xgettext) cercano."""
    import wx
    return wx.GetTranslation(text)


# ----------------------------------------------------------------------
# Logica (senza wx)
# ----------------------------------------------------------------------

def parse_version(v):
    """'v8.0.2' / '8.0.2rc1' / 'V2.0.0' -> (8, 0, 2, 0); None se non c'e'
    un numero di versione (es. 'dev'). Il tuple e' completato a 4 numeri,
    cosi' (8, 0) e (8, 0, 0) risultano uguali; un eventuale suffisso
    (rc1, -beta...) e' ignorato."""
    m = re.match(r'\s*[vV]?(\d+(?:\.\d+)*)', str(v))
    if not m:
        return None
    nums = [int(n) for n in m.group(1).split('.')]
    while len(nums) < 4:
        nums.append(0)
    return tuple(nums)


def compare_versions(installed, latest):
    cur, new = parse_version(installed), parse_version(latest)
    if cur is None or new is None:
        return UNKNOWN
    if new > cur:
        return NEWER_AVAILABLE
    if new == cur:
        return UP_TO_DATE
    return AHEAD


def get_architecture(machine=None, is_64bit=None):
    """Architettura del programma installato, come testo breve:
    '64 bit' o 'x86 (32 bit)' sui PC; per altre CPU (es. Raspberry Pi)
    '<cpu> (<bit> bit)', ad esempio 'aarch64 (64 bit)'.

    Si basa su Python in esecuzione, cioe' sul programma installato, non sul
    sistema operativo: un'installazione x86 su Windows a 64 bit risulta x86.
    """
    if is_64bit is None:
        is_64bit = sys.maxsize > 2 ** 32
    bits = 64 if is_64bit else 32
    raw = machine if machine is not None else platform.machine()
    if raw.lower() in ('', 'amd64', 'x86_64', 'x64', 'x86', 'i386', 'i486', 'i586', 'i686'):
        return u"64 bit" if bits == 64 else u"x86 (32 bit)"
    return u"{} ({} bit)".format(raw, bits)


def version_with_architecture(version):
    """'8.1.0' -> '8.1.0 (64 bit)'."""
    return u"{} ({})".format(version, get_architecture())


def is_windows_64bit(environ=None, is_64bit=None):
    """True se Windows e' a 64 bit, anche quando il programma in esecuzione
    e' a 32 bit. In quel caso (WOW64) Windows definisce la variabile
    d'ambiente PROCESSOR_ARCHITEW6432, assente su un Windows a 32 bit."""
    if is_64bit is None:
        is_64bit = sys.maxsize > 2 ** 32
    if is_64bit:
        return True
    environ = os.environ if environ is None else environ
    return bool(environ.get('PROCESSOR_ARCHITEW6432'))


def pick_asset(assets, system=None, os_64bit=None):
    """Sceglie tra i file della release quello adatto a questo computer.

    Windows a 64 bit: solo l'installer .exe a 64 bit, anche se il programma
    installato e' la vecchia versione x86. Windows a 32 bit: solo un
    installer x86, presente nelle release precedenti alla 8.2; non si
    ripiega mai sul setup a 64 bit, che li' non puo' funzionare. Linux: il
    pacchetto .deb. Altri sistemi: nessun file (None). Ritorna il dict
    dell'asset oppure None.
    """
    system = system or platform.system()
    names = [(a, a['name'].lower()) for a in assets]
    if system == 'Windows':
        if os_64bit is None:
            os_64bit = is_windows_64bit()
        for a, n in names:
            if not n.endswith('.exe'):
                continue
            if os_64bit and '64' in n:
                return a
            if not os_64bit and ('x86' in n or '32' in n) and '64' not in n:
                return a
        return None
    if system == 'Linux':
        for a, n in names:
            if n.endswith('.deb'):
                return a
    return None


def clean_release_notes(body):
    """Rende leggibile come testo semplice il corpo (Markdown) di una release:
    toglie i simboli dei titoli (#) e del grassetto (**), trasforma i punti
    elenco in '•', elimina le righe vuote in eccesso e accorcia i testi molto
    lunghi. Ritorna u'' se non ci sono note."""
    if not body:
        return u""
    text = str(body).replace(u"\r\n", u"\n").replace(u"\r", u"\n")
    lines = []
    for line in text.split(u"\n"):
        line = re.sub(r'^\s{0,3}#{1,6}\s*', u"", line)         # titoli
        line = re.sub(r'^(\s*)[-*+]\s+', u"\\1\u2022 ", line)   # elenchi
        line = line.replace(u"**", u"").replace(u"__", u"")
        lines.append(line.rstrip())
    text = re.sub(r'\n{3,}', u"\n\n", u"\n".join(lines)).strip()
    if len(text) > MAX_NOTES_CHARS:
        text = text[:MAX_NOTES_CHARS].rstrip() + u"\n\u2026"
    return text


def _get_json(url):
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Songpress++ update check',
        'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode('utf-8'))


def fetch_latest_release():
    """Restituisce (tag, url_pagina, assets, note) dell'ultima versione
    pubblicata; `assets` e' la lista dei file allegati alla release
    ([{'name', 'url'}]) e `note` il testo delle modifiche (stringa vuota se
    manca). Usa l'ultima release; se il repository non ne ha (404) ripiega sul
    tag con il numero piu' alto (senza file e senza note). Solleva un'eccezione
    se la rete non risponde."""
    try:
        d = _get_json(RELEASES_API)
        assets = [{'name': a.get('name', ''), 'url': a.get('browser_download_url', '')}
                  for a in d.get('assets', []) if a.get('name')]
        notes = clean_release_notes(d.get('body'))
        return d['tag_name'], d.get('html_url') or REPO_URL, assets, notes
    except Exception as e:
        if getattr(e, 'code', None) != 404:
            raise
    best = None
    for t in _get_json(TAGS_API):
        pv = parse_version(t.get('name', ''))
        if pv is not None and (best is None or pv > best[0]):
            best = (pv, t['name'])
    if best is None:
        raise ValueError("no versions found")
    return best[1], REPO_URL, [], u""


def fetch_latest_version():
    """Come fetch_latest_release(), ma senza le note: (tag, url_pagina,
    assets). Resta per compatibilita' con il codice che la usava gia'."""
    tag, url, assets, _notes = fetch_latest_release()
    return tag, url, assets


def is_unsupported_system(installed, result, system=None, os_64bit=None):
    """True se c'e' una versione piu' recente che non si puo' installare
    perche' Windows e' a 32 bit: versione 8.2 o successiva, senza un
    installer x86 tra i file della release."""
    ok, info, _url, assets = result[:4]
    if not ok or compare_versions(installed, info) != NEWER_AVAILABLE:
        return False
    system = system or platform.system()
    if system != 'Windows':
        return False
    if os_64bit is None:
        os_64bit = is_windows_64bit()
    return (not os_64bit and parse_version(info) >= FIRST_64BIT_ONLY
            and pick_asset(assets or [], system, os_64bit) is None)


def get_update_url(installed, result):
    """Indirizzo della pagina da aprire se c'e' una versione piu' recente
    installabile su questo computer, altrimenti None. `result` e' lo stesso
    di build_message()."""
    ok, info, url, _assets = result[:4]
    if is_unsupported_system(installed, result):
        return None
    if ok and compare_versions(installed, info) == NEWER_AVAILABLE:
        return url or REPO_URL
    return None


def get_download_url(installed, result):
    """Indirizzo diretto del file adatto a questo computer (installer .exe
    o pacchetto .deb) se c'e' una versione piu' recente e la release ha il
    file giusto, altrimenti None."""
    ok, info, _url, assets = result[:4]
    if ok and compare_versions(installed, info) == NEWER_AVAILABLE:
        asset = pick_asset(assets or [])
        if asset and asset.get('url'):
            return asset['url']
    return None


def get_release_notes(installed, result):
    """Note (modifiche) della nuova versione se ce n'e' una piu' recente e la
    release ne ha, altrimenti stringa vuota. `result` ha come quinto elemento
    le note (opzionale)."""
    ok, info = result[0], result[1]
    if ok and compare_versions(installed, info) == NEWER_AVAILABLE and len(result) > 4:
        return result[4] or u""
    return u""


# ----------------------------------------------------------------------
# Interfaccia (wx)
# ----------------------------------------------------------------------

def build_message(installed, result):
    """Costruisce (testo, icona_è_warning) per il messaggio da mostrare.
    `result` e' (True, tag, url, assets[, note]) oppure
    (False, errore, None, None[, '']). Le note non fanno parte del testo:
    le mostra la finestra a parte."""
    ok, info, url, assets = result[:4]
    shown = version_with_architecture(installed)
    if not ok:
        return (_(u"Could not check for updates.\nCheck your Internet connection and try again.")
                + u"\n\n" + info), True
    if is_unsupported_system(installed, result):
        return _(u"Songpress++ {new} is available, but starting with version 8.2 it requires 64-bit Windows.\n\nInstalled version: {cur}\n\nThis computer will not receive further updates. You can keep using the installed version.").format(
            new=info, cur=shown), True
    outcome = compare_versions(installed, info)
    if outcome == NEWER_AVAILABLE:
        text = _(u"A new version of Songpress++ is available!\n\nInstalled version: {cur}\nLatest version: {new}\n\nDownload it from:\n{url}").format(
            cur=shown, new=info, url=url)
        asset = pick_asset(assets or [])
        if asset:
            text += u"\n\n" + _(u"File to download for your system:\n{file}").format(file=asset['name'])
        return text, False
    if outcome == UP_TO_DATE:
        return _(u"Songpress++ is up to date.\n\nInstalled version: {cur}").format(
            cur=shown), False
    if outcome == AHEAD:
        return _(u"Your version is newer than the latest published release.\n\nInstalled version: {cur}\nLatest published version: {new}").format(
            cur=shown, new=info), False
    return _(u"Installed version: {cur}\nLatest version: {new}\n\n{url}").format(
        cur=shown, new=info, url=url), False


def _show_update_dialog(parent, title, text, notes, can_download):
    """Finestra di aggiornamento: il testo, l'elenco delle modifiche (se la
    release ne ha) in una casella scorrevole di sola lettura e i pulsanti.
    Ritorna wx.ID_YES (Scarica), wx.ID_NO (Apri la pagina) oppure
    wx.ID_CANCEL (Chiudi). Senza file adatto non c'e' il pulsante Scarica:
    in quel caso Apri la pagina ritorna wx.ID_YES."""
    import wx

    dlg = wx.Dialog(parent, title=title,
                    style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
    sizer = wx.BoxSizer(wx.VERTICAL)

    sizer.Add(wx.StaticText(dlg, label=text), 0, wx.ALL, 12)

    if notes:
        sizer.Add(wx.StaticText(dlg, label=_(u"What's new:")), 0,
                  wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)
        box = wx.TextCtrl(dlg, value=notes, style=wx.TE_MULTILINE | wx.TE_READONLY)
        box.SetMinSize((480, 200))
        sizer.Add(box, 1, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 12)

    buttons = wx.BoxSizer(wx.HORIZONTAL)
    first = None

    def add_button(button_id, label):
        btn = wx.Button(dlg, button_id, label)
        btn.Bind(wx.EVT_BUTTON, lambda evt, i=button_id: dlg.EndModal(i))
        buttons.Add(btn, 0, wx.LEFT, 8)
        return btn

    if can_download:
        first = add_button(wx.ID_YES, _(u"Download"))
        add_button(wx.ID_NO, _(u"Open the page"))
    else:
        first = add_button(wx.ID_YES, _(u"Open the page"))
    add_button(wx.ID_CANCEL, _(u"Close"))
    first.SetDefault()
    dlg.SetEscapeId(wx.ID_CANCEL)

    sizer.Add(buttons, 0, wx.ALIGN_RIGHT | wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)
    dlg.SetSizerAndFit(sizer)
    dlg.CentreOnParent()
    try:
        return dlg.ShowModal()
    finally:
        dlg.Destroy()


def check_for_updates(parent, installed_version, status_bar=None):
    """Avvia il controllo in un thread (l'interfaccia non si blocca) e al
    termine mostra un solo messaggio di avviso. Se c'e' una versione piu'
    recente la finestra elenca le modifiche e ha i pulsanti «Scarica» (se c'e'
    il file giusto per questo computer) e «Apri la pagina», che aprono il file
    o la pagina della release nel browser."""
    import wx

    def show(result):
        try:
            if status_bar:
                status_bar.SetStatusText(u"")
        except Exception:
            pass
        text, warning = build_message(installed_version, result)
        title = _(u"Check for updates")
        page_url = get_update_url(installed_version, result)
        if page_url:
            file_url = get_download_url(installed_version, result)
            notes = get_release_notes(installed_version, result)
            answer = _show_update_dialog(parent, title, text, notes, bool(file_url))
            if file_url:
                targets = {wx.ID_YES: file_url, wx.ID_NO: page_url}
            else:
                targets = {wx.ID_YES: page_url}
            target = targets.get(answer)
            if target:
                webbrowser.open(target)
            return
        wx.MessageBox(text, title,
                      wx.OK | (wx.ICON_WARNING if warning else wx.ICON_INFORMATION),
                      parent)

    def worker():
        try:
            tag, url, assets, notes = fetch_latest_release()
            result = (True, tag, url, assets, notes)
        except Exception as e:
            result = (False, str(e), None, None, u"")
        wx.CallAfter(show, result)

    if status_bar:
        status_bar.SetStatusText(_(u"Checking for updates..."))
    threading.Thread(target=worker, daemon=True).start()
