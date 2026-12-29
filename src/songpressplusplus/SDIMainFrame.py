"""Framework providing common functionality for SDI Main Frames

The module provides an (abstract) class loads an XRC resource describing a SDI Frame.
It expects to find some menu elements, characterized by their XRC name:
    - new
    - open
    - save
    - saveAs
    - exit
    - about
"""
# Gestisce anhce il comando File Salva solo in caso di modifiche al file
###############################################################
# Name:             SDIMainFrame.py
# Purpose:     Abstract class for SDI Main Frames
# Author:         Luca Allulli (webmaster@roma21.it)
# Modified by:  Denisov21
# Created:     2009-01-16
# Copyright: Luca Allulli (https://www.skeed.it/songpress)
#               Modifications copyright Denisov21
# License:     GNU GPL v2
##############################################################

import os
import sys
import platform
import socket
import threading
import time

import wx
import wx.adv
# import wx.aui as aui
from wx.lib.agw import aui
from wx import xrc

from . import i18n


_ = wx.GetTranslation

class SDIDropTarget(wx.FileDropTarget):
    def __init__(self, sdi):
        wx.FileDropTarget.__init__(self)
        self.sdi = sdi

    def OnDropFiles(self, x, y, arr):
        return self.sdi.OnDropFiles(arr)


class _WinMutexHandle(object):
    """Tiene aperto l'handle del mutex; close() lo rilascia."""
    def __init__(self, k32, handle):
        self._k32, self._h = k32, handle

    def close(self):
        if self._h:
            self._k32.CloseHandle(self._h)
            self._h = None


class SDIMainFrame(object):
    """Abstract class. Override methods New, Open, Save"""
    ###UI generation###

    def __init__(
        self,
        res,
        frameName='MainFrame',
        appName='SDIApp',
        authorName='Nobody',
        docType='document',
        docExt='txt',
        appLongName=None,
        icon=None,
        version="1.0",
        url="",
        copyright = "",
        licensing = "",
        thanks = "",
        importFormats = [] # List of tuples: (format name, [extensions])
    ):
        self.config = wx.Config.Get()
        # localizeXrc re-loads the XRC with the active wx.Locale so that
        # wx.GetTranslation() translates all <label> and <help> strings
        # during XmlResource.Load().  The incoming `res` argument is
        # intentionally replaced by the localised resource.
        self.res = i18n.localizeXrc('xrc/songpress.xrc')
        self.appName = appName
        self.appLongName = self.appName if appLongName == None else appLongName
        self.authorName = authorName
        self.modified = False
        self.version = version
        self.url = url
        self.copyright = copyright
        self.licensing = licensing
        self.thanks = thanks
        self.document = ''
        self.docType = docType
        self.docExt = docExt
        self.importFormats = importFormats
        wx.Config.Set(self.config)
        self.frame = self.res.LoadFrame(None, frameName)
        self.frame.SetMinSize(wx.Size(400, 520)) #dimensione minima finestra
        if icon != None:
            self.icon = icon
            self.frame.SetIcon(wx.Icon(icon, wx.BITMAP_TYPE_ICO))
        else:
            self.icon = None
        self.BindMenu()
        self.frame.Bind(wx.EVT_CLOSE, self.OnClose, self.frame)
        dt = SDIDropTarget(self)
        self.frame.SetDropTarget(dt)
        self.UpdateTitle()
        self._mgr = aui.AuiManager(self.frame, aui.AUI_MGR_ALLOW_FLOATING | aui.AUI_MGR_LIVE_RESIZE | aui.AUI_MGR_HINT_FADE)
        self._mgr.Bind(aui.EVT_AUI_PANE_CLOSE, self.OnPaneClose)
        self.menuBar = self.frame.GetMenuBar()
        self.panesByMenu = {}
        self.menusByPane = {}
        self._captionsByPane = {}
        self.RetrieveRecentFileList()

    def Bind(self, event, handler, xrcname):
        """Bind an event, coming from a control by xrc name, to a handler"""
        self.frame.Bind(event, handler, id=xrc.XRCID(xrcname))

    def BindMenu(self):
        """Bind a menu item, by xrc name, to a handler"""
        def Bind(handler, xrcname):
            self.Bind(wx.EVT_MENU, handler, xrcname)

        Bind(self.OnNew, 'new')
        Bind(self.OnOpen, 'open')
        Bind(self.OnSave, 'save')
        Bind(self.OnSaveAs, 'saveAs')
        Bind(self.OnExit, 'exit')
        Bind(self.OnAbout, 'about')
        
    def SetDefaultExtension(self, ext):
        self.docExt = ext

    def OnNew(self, evt):
        """Menu handler for File->New"""
        if self.AskSaveModified():
            self.document = ''
            self.New()
            self.modified = False
            self.UpdateTitle()

    def _GetDefaultOpenDir(self):
        """Cartella iniziale scelta nelle opzioni per "Apri" e per "Salva con
        nome" di un brano nuovo. Restituisce "" (decide il sistema, come prima)
        se non e' impostata o non e' raggiungibile, p.es. chiavetta scollegata."""
        folder = getattr(getattr(self, 'pref', None), 'defaultOpenDir', '')
        folder = os.path.expanduser(folder) if folder else ""
        return folder if folder and os.path.isdir(folder) else ""

    def OnOpen(self, evt):
        """Menu handler for File->Open"""
        if self.AskSaveModified():
            if self.importFormats == []:
                filter = _("%s files (*.%s)|%s") % (
                        self.docExt,
                        self.docExt,
                        self.docExt,
                    )
            else:
                filter = "|".join(["%s|%s" % (x[0], ";".join(["*." + y for y in x[1]])) for x in self.importFormats])
            filter += _("|All files (*.*)|*.*")
            dlg = wx.FileDialog(
                self.frame,
                _("Open file"),
                self._GetDefaultOpenDir(),
                "",
                filter,
                wx.FD_OPEN
            )

            if dlg.ShowModal() == wx.ID_OK:
                fn = dlg.GetPath()
                if os.path.isfile(fn):
                    self.document = fn
                    self.Open()
                    self.UpdateRecentFileList(fn)
                    self.modified = False
                    self.UpdateTitle()
                else:
                    msg = _("File \"%s\" does not exist.") % (fn, )
                    d = wx.MessageDialog(
                        self.frame,
                        msg,
                        self.appLongName,
                        wx.OK | wx.ICON_ERROR
                    )
                    d.ShowModal()

    def OnSave(self, evt):
        """Menu handler for File->Save"""
        self.SaveFile()

    def OnSaveAs(self, evt):
        """Menu handler for File->Save As"""
        if self.AskSaveFilename():
            self.SaveFile()

    def OnExit(self, evt):
        """Menu handler for File->Exit"""
        self.frame.Close()

    def OnAbout(self, evt):
        """Menu handler for ?->About"""
        info = wx.adv.AboutDialogInfo()
        info.SetName(self.appLongName)
        info.SetVersion(self.version)
        info.SetCopyright(self.copyright)
        info.SetDescription(self.url + "\n\n" + self.licensing + "\n\n" + self.thanks)
        if self.icon:
            try:
                bmp = wx.Bitmap(self.icon, wx.BITMAP_TYPE_ICO)
                if bmp.IsOk():
                    img = bmp.ConvertToImage().Scale(64, 64, wx.IMAGE_QUALITY_HIGH)
                    info.SetIcon(wx.Icon(img.ConvertToBitmap()))
            except Exception:
                pass
        wx.adv.AboutBox(info, self.frame)

    def OnDropFiles(self, arr):
        """Handler for drop action: opens the dropped file, if it is exactly one"""
        import os as _os
        from .Globals import startup_log as _log
        _log(f"OnDropFiles arr={arr}")
        if len(arr) == 1:
            fn = arr[0]
            exists = os.path.isfile(fn)
            _log(f"  fn={fn!r}  exists={exists}")
            if exists and self.AskSaveModified():
                self.document = fn
                try:
                    self.Open()
                    _log("  Open() OK")
                except Exception as e:
                    _log(f"  Open() EXCEPTION: {e}")
                    raise
                self.UpdateRecentFileList(fn)
                self.modified = False
                self.UpdateTitle()
                return True
            elif not exists:
                _log(f"  SKIP: file not found")
        return False

    def OnClose(self, evt):
        """Handler for windows close event"""
        if self.AskSaveModified(evt.CanVeto()):
            try:
                self.config.SetPath('/SDIMainFrame')
                self.config.Write("Version", self.version)
                p = self._mgr.SavePerspective()
                self.config.Write("Perspective", p)
                self._mgr.UnInit()
                del self._mgr
            except AttributeError:
                # Handle the case where _mgr has already been deleted
                pass
            self._StopSingleInstanceServer()
            self.SavePreferences()
            self.frame.Destroy()
        else:
            evt.Veto()

    ###Ordinary methods###

    def SetModified(self, m = True):
        """Set the modified flag, if main document is modified"""
        self.modified = m
        self.UpdateTitle()
        # Aggiorna anche lo stato del comando Salva (pulsante e voce di menu):
        # la sottoclasse definisce UpdateSave() che abilita/disabilita il Salva
        # in base a self.modified. Senza questa chiamata il flag cambiava (e il
        # titolo mostrava '*') ma il comando Salva restava disabilitato.
        if hasattr(self, 'UpdateSave'):
            self.UpdateSave()

    def UpdateTitle(self):
        """Updates form title; to be called when the filename or the modified status changes"""
        if self.modified:
            mod = '* '
        else:
            mod = ''
        if self.document == '':
            doc = _('Untitled')
        else:
            pref = getattr(self, 'pref', None)
            if pref is not None and getattr(pref, 'showFullPathInTitle', False):
                # Percorso completo del file aperto (con estensione).
                doc = self.document
            else:
                # Solo il nome del file, senza estensione (comportamento storico).
                doc = os.path.basename(self.document)
                (doc, ext) = os.path.splitext(doc)
        self.frame.SetTitle(u"%s%s - %s" % (mod, doc, self.appLongName))

    def AskSaveModified(self, canCancel = True):
        """If file has been modified, propose to save changes. Return False if cancelled, True otherwise"""
        if not self.modified:
            return True

        if canCancel:
            cc = wx.CANCEL
        else:
            cc = 0

        d = wx.MessageDialog(self.frame, _("Your %s has been modified. Do you want to save it?") % (self.docType), self.appLongName, wx.YES_NO | wx.ICON_INFORMATION | cc)
        res = d.ShowModal()
        if res == wx.ID_CANCEL:
            return False
        elif res == wx.ID_NO:
            return True
        else: #wxID_YES
            return self.SaveFile();

    def GetSuggestedFilename(self):
        """To be overridden: file name (with extension, no path) proposed by
        default in the 'Save as' dialog. Returns '' to leave the field empty."""
        if self.document:
            return os.path.basename(self.document)
        return ''

    def AskSaveFilename(self):
        """Ask and updates the filename (without saving); return False if user cancels, True otherwise"""
        leave = False;
        consensus = False;
        defaultDir = os.path.dirname(self.document) if self.document else self._GetDefaultOpenDir()
        try:
            defaultFile = self.GetSuggestedFilename() or ""
        except Exception:
            defaultFile = ""
        while not leave:
            dlg = wx.FileDialog(
                self.frame,
                _("Choose a name for the file"),
                defaultDir,
                defaultFile,
                _("%s files (*.%s)|*.%s|All files (*.*)|*.*") % (
                        self.docExt,
                        self.docExt,
                        self.docExt,
                    ),
                wx.FD_SAVE
            )

            if dlg.ShowModal() == wx.ID_OK:

                fn = dlg.GetPath()
                preferences = getattr(self, 'pref', None)
                if preferences is not None and hasattr(preferences, 'SanitizeFilename'):
                    fn = preferences.SanitizeFilename(fn)
                if os.path.isfile(fn):
                    msg = _("File \"%s\" already exists. Do you want to overwrite it?") % (fn, )
                    d = wx.MessageDialog(
                        self.frame,
                        msg,
                        self.appLongName,
                        wx.YES_NO | wx.CANCEL | wx.ICON_WARNING
                    )
                    res = d.ShowModal()
                    if res == wx.ID_CANCEL:
                        leave = True
                        consensus = False
                    elif res == wx.ID_NO:
                        leave = False
                        consensus = False
                    else: #wxID_YES
                        leave = True
                        consensus = True
                else:
                    leave = True
                    consensus = True

            else:
                leave = True
                consensus = False

        if consensus:
            if platform.system() == 'Linux':
                # Since wxPython file dialog in Linux does not add default extension
                # when it has not been specified by user, we add it ourselves
                pref, ext = os.path.splitext(fn)
                if ext == '':
                    fn = '%s.%s' % (fn, self.docExt)
            self.document = fn
            self.UpdateTitle()
            return True
        else:
            return False

    def SaveFile(self):
        """Save file, asking for file name if necessary. Return False if user cancels, True otherwise"""
        if self.document == '':
            if not self.AskSaveFilename():
                return False
        self.Save()
        self.UpdateRecentFileList(self.document)
        self.modified = False
        self.UpdateTitle()
        return True

    def New(self):
        """To be overridden: create a blank document"""
        pass

    def Open(self):
        """To be overridden: open a document"""
        pass

    def Save(self):
        """To be overridden: save a document"""
        return True

    def SavePreferences(self):
        """To be overridden: save preferences to wxConfig object"""
        pass

    def AddMainPane(self, window):
        self._mgr.AddPane(window, aui.AuiPaneInfo().CenterPane().Name('_main'))

    def AddPane(self, window, info, caption, menuName):
        self._mgr.AddPane(window, info.Name(menuName).Caption(caption))
        menuid = xrc.XRCID(menuName)
        self.panesByMenu[menuid] = menuName
        self.menusByPane[menuName] = menuid
        self._captionsByPane[menuName] = caption
        self.Bind(wx.EVT_MENU, self.OnTogglePaneView, menuName)

    def OnTogglePaneView(self, evt):
        status = evt.GetInt()
        menu = evt.GetId()
        pane = self._mgr.GetPane(self.panesByMenu[menu])
        pane.Show(status)
        self.frame.Freeze()
        try:
            self._mgr.Update()
        finally:
            self.frame.Thaw()

    def OnPaneClose(self, evt):
        pane = evt.GetPane()
        menuid = self.menusByPane[pane.name]
        self.menuBar.Check(menuid, False)

    def RetrieveRecentFileList(self):
        self.recentMenuBase = 800
        self.config.SetPath('/SDIMainFrame/RecentFiles')
        self.recentFiles = []
        self._showRecentFiles = True  # default: mostra i file recenti
        self._recentMenuCount = 0     # quante voci sono effettivamente nel menu
        for i in range(1, 5):
            f = self.config.Read(str(i))
            if f:
                self.recentFiles.append(f)
            self.frame.Bind(wx.EVT_MENU, self.OnRecentFile, id = self.recentMenuBase + i)
        self.UpdateRecentFileMenu()

    def EmptyRecentFileMenu(self):
        """Rimuove dal menu File solo le voci effettivamente presenti."""
        fileMenu = self.menuBar.GetMenu(0)
        for i in range(1, self._recentMenuCount + 1):
            fileMenu.Remove(self.recentMenuBase + i)
        self._recentMenuCount = 0

    def SetShowRecentFiles(self, show):
        """Abilita o disabilita la visualizzazione dei file recenti nel menu File.
        Se show=False, il menu viene svuotato; se show=True, viene ripopolato."""
        self._showRecentFiles = show
        self.EmptyRecentFileMenu()
        if show:
            self.UpdateRecentFileMenu()

    def UpdateRecentFileMenu(self):
        if not self._showRecentFiles:
            return
        i = 1
        fileMenu = self.menuBar.GetMenu(0)
        self.config.SetPath('/SDIMainFrame/RecentFiles')
        for k in self.recentFiles:
            d, f = os.path.split(k)
            if len(d) > 25:
                d = d[:25] + "..."
            fileMenu.Append(self.recentMenuBase + i, os.path.join(d, f))
            self.config.Write(str(i), k)
            i += 1
        self._recentMenuCount = len(self.recentFiles)

    def UpdateRecentFileList(self, name):
        self.EmptyRecentFileMenu()
        if name in self.recentFiles:
            self.recentFiles.remove(name)
        self.recentFiles.insert(0, name)
        if len(self.recentFiles) > 4:
            self.recentFiles.pop()
        self.UpdateRecentFileMenu()

    def ClearRecentFiles(self):
        """Cancella la lista dei file recenti dal menu e dalla configurazione."""
        self.EmptyRecentFileMenu()
        self.recentFiles = []
        self.config.SetPath('/SDIMainFrame/RecentFiles')
        for i in range(1, 5):
            self.config.DeleteEntry(str(i), False)
        self.config.Flush()

    def OnRecentFile(self, evt):
        i = evt.GetId() - self.recentMenuBase
        fn = self.recentFiles[i-1]
        if os.path.isfile(fn) and self.AskSaveModified():
            self.document = fn
            self.Open()
            self.UpdateRecentFileList(fn)
            self.modified = False
            self.UpdateTitle()

    def FinalizePaneInitialization(self, show=True):
        """Completa l'inizializzazione dei pannelli AUI.

        show=True (default): mostra subito il frame (comportamento storico).
        show=False: il frame resta nascosto (ma congelato) e il chiamante deve
        fare Thaw() e poi Show() quando posizione e dimensione sono definitive;
        evita che la finestra compaia nella posizione di default e poi salti.
        """
        import os as _os
        from .Globals import startup_log as _log
        _log(f"FinalizePaneInitialization  argv={sys.argv}")
        self.config.SetPath('/SDIMainFrame')
        v = self.config.Read("Version", "0.0")
        vs = v.split('.')
        svs = self.version.split('.')
        p = False
        if vs[:2] == svs[:2]:
            p = self.config.Read("Perspective")
        #print "Config: " + str(p)
        if p:
            self._mgr.LoadPerspective(p)
            # LoadPerspective ripristina i caption dalla stringa serializzata,
            # che può contenere la lingua precedente. Li riscriviamo con i
            # valori tradotti attuali, ricavati da menusByPane (nome pane ->
            # caption passato ad AddPane, già tradotto da _()).
            for paneName, caption in self._captionsByPane.items():
                pane = self._mgr.GetPane(paneName)
                if pane.IsOk():
                    pane.Caption(caption)
            for menuid in self.panesByMenu:
                self.menuBar.Check(menuid, self._mgr.GetPane(self.panesByMenu[menuid]).IsShown())
        else:
            self._mgr.Update()
        # Freeze prima di Show(): il frame diventa visibile ma non ridisegna
        # finché SongpressFrame.__init__ non chiama Thaw() dopo
        # RestoreWindowGeometry(). In questo modo la finestra appare già
        # nella posizione e dimensione corrette, senza sfarfallio.
        self.frame.Freeze()
        if show:
            self.frame.Show()
        # Avvia il server single-instance PRIMA di aprire il file da argv,
        # così il socket è in ascolto il prima possibile ed evita la race
        # condition in cui una seconda istanza trova la porta libera perché
        # il server non era ancora partito.
        # NB: su Linux il socket può essere già stato acquisito in anticipo
        # da _AcquireSingleInstanceEarly (in cima a __init__): NON azzerarlo,
        # altrimenti perderemmo la porta già vinta. Lo inizializziamo a None
        # solo se non è ancora stato valorizzato.
        if getattr(self, '_singleInstanceServer', None) is None:
            self._singleInstanceServer = None
        self._StartSingleInstanceServer()
        if len(sys.argv) > 1:
            fn = sys.argv[1]
            _log(f"Scheduled OnDropFiles for: {fn!r}  exists={_os.path.isfile(fn)}")
            wx.CallAfter(self.OnDropFiles, [fn])

    # ------------------------------------------------------------------ #
    #  Single-instance support (localhost socket)                          #
    # ------------------------------------------------------------------ #

    _SINGLE_INSTANCE_PORT = 47833  # arbitrary local port
    # Socket del server single-instance. Definito a livello di classe così
    # esiste sempre come attributo (default None) anche prima che venga
    # eventualmente valorizzato dall'acquisizione anticipata su Linux.
    _singleInstanceServer = None
    _singleInstanceLock = None   # file con flock tenuto dal primario (Linux)

    @classmethod
    def _TrySendToExistingInstance(cls, filepath):
        """Try to forward *filepath* to an already-running instance.

        Returns True if the message was delivered (caller should exit),
        False if no instance is listening (caller should start normally).
        """
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(1.0)
            s.connect(('127.0.0.1', cls._SINGLE_INSTANCE_PORT))
            s.sendall(filepath.encode('utf-8'))
            s.close()
            return True
        except (ConnectionRefusedError, OSError):
            return False

    def _AcquireSingleInstanceEarlyWindows(self):
        """Elezione del primario anticipata e atomica su Windows.

        Come su Linux, ma l'arbitro e' un mutex con nome (CreateMutexW):
        creazione atomica a livello di kernel, rilasciato da solo se il
        processo muore. Chi lo crea per primo e' il primario, tiene il mutex
        e mette subito in listen() il socket; chi trova il mutex gia' esistente
        (ERROR_ALREADY_EXISTS) inoltra il file al primario, riprovando fino a
        ~10 s, ed esce con os._exit(0) senza aprire una seconda finestra.
        Su Windows SO_REUSEADDR permette a piu' processi di fare bind sulla
        stessa porta: per questo il socket del primario usa
        SO_EXCLUSIVEADDRUSE e non ci si affida al bind come arbitro.
        """
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL('kernel32', use_last_error=True)
            k32.CreateMutexW.restype = wintypes.HANDLE
            k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL,
                                         wintypes.LPCWSTR]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
        except Exception:
            return
        ERROR_ALREADY_EXISTS = 183
        payload = sys.argv[1] if len(sys.argv) > 1 else '__RAISE__'
        name = 'Local\\SongpressPlusPlusSingleInstance'
        for _attempt in range(100):
            ctypes.set_last_error(0)
            h = k32.CreateMutexW(None, False, name)
            if not h:
                return   # errore imprevisto: avvio normale
            if ctypes.get_last_error() != ERROR_ALREADY_EXISTS:
                # Mutex creato da noi: siamo il primario.
                self._singleInstanceLock = _WinMutexHandle(k32, h)
                try:
                    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    srv.setsockopt(socket.SOL_SOCKET,
                                   getattr(socket, 'SO_EXCLUSIVEADDRUSE', -5), 1)
                    srv.bind(('127.0.0.1', self._SINGLE_INSTANCE_PORT))
                    srv.listen(16)
                    self._singleInstanceServer = srv
                except OSError:
                    pass  # _StartSingleInstanceServer riprovera'
                return
            # Un primario esiste: rilascia il nostro handle e inoltra il file.
            k32.CloseHandle(h)
            if self._TrySendToExistingInstance(payload):
                os._exit(0)
            time.sleep(0.1)

    def _AcquireSingleInstanceEarly(self, single_instance):
        """Elezione del primario ANTICIPATA e atomica - SOLO su Linux.

        L'arbitro e' un lock di file (fcntl.flock) invece del solo bind della
        porta TCP: con SO_REUSEADDR, su Linux, due processi possono fare bind
        sulla stessa porta finche' nessuno e' ancora in listen(), quindi con
        click ravvicinati piu' processi potevano credersi "primari". flock e'
        atomico a livello di kernel e si libera da solo se il processo muore.

        - Vince il lock  -> primario: tiene il lock per tutta la sessione e
          mette subito in listen() il socket (i file inoltrati dagli altri
          processi si accodano nel backlog finche' parte il thread).
        - Perde il lock  -> inoltra il file al primario riprovando per qualche
          secondo (il primario potrebbe non essere ancora in ascolto, oppure
          essere in chiusura/riavvio) ed esce con os._exit(0), che non puo'
          essere intercettato da wx: nessuna seconda finestra.
        - Se dopo ~10 s non e' riuscito ne' a prendere il lock ne' a inoltrare,
          avvio normale (meglio una finestra in piu' che un click che non fa
          nulla).
        """
        if not single_instance:
            return
        if platform.system() == 'Windows':
            self._AcquireSingleInstanceEarlyWindows()
            return
        if platform.system() != 'Linux':
            return
        try:
            import fcntl
        except ImportError:
            return
        import tempfile
        base = os.environ.get('XDG_RUNTIME_DIR') or tempfile.gettempdir()
        lock_path = os.path.join(base, 'songpressplusplus-%d.lock' % os.getuid())
        try:
            fd = open(lock_path, 'a+')
        except OSError:
            return
        payload = sys.argv[1] if len(sys.argv) > 1 else '__RAISE__'
        for _attempt in range(100):
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                # Un primario esiste: gli passiamo il file e ci ritiriamo.
                if self._TrySendToExistingInstance(payload):
                    os._exit(0)
                time.sleep(0.1)
                continue
            # Lock acquisito: siamo il primario.
            self._singleInstanceLock = fd
            try:
                srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                srv.bind(('127.0.0.1', self._SINGLE_INSTANCE_PORT))
                srv.listen(16)
                self._singleInstanceServer = srv
            except OSError:
                pass  # porta occupata da altro: _StartSingleInstanceServer riprovera'
            return
        try:
            fd.close()
        except Exception:
            pass

    def _StartSingleInstanceServer(self):
        """Bind to the local port and listen for file-open requests.

        Called via wx.CallAfter after the frame is shown, so it never
        blocks the main thread.  A daemon thread handles incoming
        connections, dispatching wx.CallAfter(self.OnDropFiles, …) so
        the UI update always happens on the main thread.
        """
        # Only start if the preference is set (default: True)
        pref = getattr(self, 'pref', None)
        if pref is not None and not getattr(pref, 'singleInstance', True):
            return
        srv = getattr(self, '_singleInstanceServer', None)
        if srv is None:
            # Il socket non è stato acquisito in anticipo (piattaforme diverse
            # da Linux, oppure acquisizione anticipata saltata): facciamo ora
            # il bind, come in origine.
            try:
                srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                srv.bind(('127.0.0.1', self._SINGLE_INSTANCE_PORT))
                srv.listen(5)
                self._singleInstanceServer = srv
            except OSError:
                # Port already in use — another instance is running; nothing to do.
                return
        # else: su Linux il socket è già in bind+listen dall'acquisizione
        # anticipata (_AcquireSingleInstanceEarly): riusiamolo così com'è e
        # avviamo semplicemente il thread di ascolto.

        def _listen():
            while True:
                try:
                    conn, _ = srv.accept()
                except OSError:
                    break  # server socket closed on exit
                try:
                    data = b''
                    while True:
                        chunk = conn.recv(4096)
                        if not chunk:
                            break
                        data += chunk
                    conn.close()
                    filepath = data.decode('utf-8').strip()
                    # La finestra potrebbe non esistere ancora se una richiesta
                    # arriva prestissimo (backlog del listen creato in anticipo):
                    # in tal caso ignoriamo in sicurezza.
                    if not hasattr(self, 'frame') or self.frame is None:
                        continue
                    if filepath == '__RAISE__':
                        wx.CallAfter(self.frame.Raise)
                        wx.CallAfter(self.frame.RequestUserAttention)
                    elif filepath:
                        wx.CallAfter(self._RaiseAndOpen, filepath)
                except Exception:
                    pass

        t = threading.Thread(target=_listen, daemon=True)
        t.start()

    def _RaiseAndOpen(self, filepath):
        """Bring the window to the front and open *filepath*."""
        self.frame.Raise()
        self.frame.RequestUserAttention()
        if filepath and os.path.isfile(filepath):
            # Stesso file gia' aperto in questa finestra: niente riapertura
            # (eviterebbe anche la richiesta "Salvare?"), solo un avviso.
            try:
                if self.document and os.path.samefile(self.document, filepath):
                    msg = _("File already open")
                    if hasattr(self, '_setStatus'):
                        self._setStatus(msg, 5000)
                    elif getattr(self, 'statusBar', None):
                        self.statusBar.SetStatusText(msg, 0)
                    return
            except OSError:
                pass
            self.OnDropFiles([filepath])

    def _StopSingleInstanceServer(self):
        """Close the server socket (called from OnClose)."""
        if self._singleInstanceServer is not None:
            srv = self._singleInstanceServer
            # Su Linux close() da solo NON sveglia il thread bloccato in
            # accept(): il socket resta in ascolto finche' il thread non
            # termina e la porta risulta ancora occupata. Al riavvio la nuova
            # istanza la troverebbe "piena", inoltrerebbe il file al vecchio
            # processo ed uscirebbe, senza aprire nessuna finestra.
            # shutdown() fa uscire subito accept() e libera la porta.
            try:
                srv.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass  # su Windows (e socket gia' chiuso) e' normale che fallisca
            try:
                srv.close()
            except Exception:
                pass
            self._singleInstanceServer = None
        lock = self._singleInstanceLock
        if lock is not None:
            try:
                lock.close()   # chiudere il file rilascia il flock
            except Exception:
                pass
            self._singleInstanceLock = None
