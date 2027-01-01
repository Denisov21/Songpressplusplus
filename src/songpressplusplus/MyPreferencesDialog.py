###############################################################
# Name:             PreferencesDialog.py
# Purpose:     Allow user to set preferences
# Author:         Luca Allulli (webmaster@roma21.it)
# Modified by:  Denisov21
# Created:     2009-10-02
# Copyright: Luca Allulli (https://www.skeed.it/songpress)
#               Modifications copyright Denisov21
# License:     GNU GPL v2
##############################################################

import os
import wx

from .SongDecorator import _svg_to_wximage
from . import i18n
from .PreferencesDialog import PreferencesDialog
from .MyDecoSlider import MyDecoSlider
from .Transpose import *
from .Globals import glb
from .utils import set_pin_state


_ = wx.GetTranslation


class MyPreferencesDialog(PreferencesDialog):
    def __init__(self, parent, preferences, easyChords, on_apply=None, previewCanvas=None, on_theme_change=None, on_valign_change=None):
        self.pref = preferences
        self.frame = self
        PreferencesDialog.__init__(self, parent)

        self._pinned = False
        self._on_apply = on_apply  # callback chiamato ad ogni OK con pin attivo
        self._restart_requested = False  # True se l'utente ha scelto «Riavvia ora»
        self._on_theme_change = on_theme_change  # callback chiamato quando la lista temi cambia (salva/elimina)
        self._previewCanvas = previewCanvas  # riferimento opzionale per applicare subito le opzioni anteprima
        self._on_valign_change = on_valign_change  # callback opzionale: rinfresca l'anteprima durante il drag dell'abbassamento simbolo
        self.easyChords = easyChords
        self.clearRecentFiles = False

        # ── Scheda "Toolbar Inserisci" — costruita programmaticamente ──
        self._BuildInsertToolBarTab()
        # ────────────────────────────────────────────────────────────────
        self._AddExportImportButtons()

        self.fontCB.Bind(wx.EVT_TEXT_ENTER, self.OnFontSelected, self.fontCB)
        self.fontCB.Bind(wx.EVT_COMBOBOX, self.OnFontSelected, self.fontCB)

        previewSong = _("#Comment\n{t:My Bonnie}\n\nMy [D]Bonnie lies [G]over the [D]ocean\noh [G]bring back my [A]Bonnie to [D]me!\n\n{soc}\n[D]Bring back, [E-]bring back,\n[A]bring back my Bonnie to [D]me!\n{eoc}\n\n{start_of_grid}\n| [A] | [D] | [Mi] |\n{end_of_grid}")
        self.editor.SetText(previewSong)
        self.editor.SetFont(self.pref.editorFace, self.pref.editorSize)
        self.sizeCB.SetValue(str(self.pref.editorSize))
        self.editor.SetReadOnly(True)
        self.autoRemoveBlankLines.SetValue(self.pref.autoAdjustSpuriousLines)
        self.autoTab2Chordpro.SetValue(self.pref.autoAdjustTab2Chordpro)
        self.autoAdjustEasyKey.SetValue(self.pref.autoAdjustEasyKey)
        if self.pref.locale is None:
            lang = i18n.getLang()
        else:
            lang = self.pref.locale
        import os as _os
        def _make_flag_bmp(lang_code):
            # prima la bandiera vettoriale (nitida a ogni DPI), poi il PNG
            try:
                _svg_path = glb.AddPath('img/vector/flags/%s.svg' % lang_code)
                if _os.path.isfile(_svg_path):
                    with open(_svg_path, encoding='utf-8') as _f:
                        _size = self.FromDIP(wx.Size(20, 14))
                        _img = _svg_to_wximage(_f.read(), _size.width, _size.height)
                    if _img is not None:
                        return wx.Bitmap(_img)
            except Exception:
                pass
            try:
                _path = glb.AddPath('img/flags/%s.png' % lang_code)
                if not _os.path.isfile(_path):
                    return wx.NullBitmap
                _img = wx.Image(_path, wx.BITMAP_TYPE_PNG)
                if not _img.IsOk():
                    return wx.NullBitmap
                _img = _img.Scale(20, 14, wx.IMAGE_QUALITY_HIGH)
                return wx.Bitmap(_img)
            except Exception:
                return wx.NullBitmap
        for l in glb.languages:
            _bmp = _make_flag_bmp(l)
            i = self.langCh.Append(glb.languages[l], _bmp)
            self.langCh.SetClientData(i, l)
            if lang == l:
                self.langCh.SetSelection(i)
        exts = ["crd", "pro", "chopro", "chordpro", "cho", "sng"]
        i = 0
        for e in exts:
            self.extension.Append(e)
            if e == self.pref.defaultExtension:
                self.extension.SetSelection(i)
            i += 1

        # Default notation
        for n in self.pref.notations:
            i = self.notationCh.Append(n.desc)
            self.notationCh.SetClientData(i, n.id)
        self.notationCh.SetSelection(0)

        # Easy chords
        simplifyGrid = wx.FlexGridSizer(len(easyChords), 2, 0, 0)
        simplifyGrid.AddGrowableCol(1, 1)
        self.simplifyPanel.SetSizer(simplifyGrid)
        self.simplifyPanel.Layout()

        self.decoSliders = {}
        for k in easyChordsOrder:
            simplifyGrid.Add(wx.StaticText(self.simplifyPanel, wx.ID_ANY, getEasyChordsDescription(easyChords[k]), wx.DefaultPosition, wx.DefaultSize, 0), 0, wx.ALL | wx.ALIGN_CENTER_HORIZONTAL, 5)
            ds = MyDecoSlider(self.simplifyPanel)
            self.decoSliders[k] = ds
            ds.slider.SetValue(self.pref.GetEasyChordsGroup(k))
            simplifyGrid.Add(ds, 1, wx.EXPAND, 5)

        simplifyGrid.FitInside(self.simplifyPanel)

        # Format tab - inizializza con i valori correnti delle preferenze
        self.titleLineWidthSpin.SetValue(self.pref.titleLineWidth)
        self.verseBoxWidthSpin.SetValue(self.pref.verseBoxWidth)

        # Context menu visibility — valori già caricati da Preferences.Load()
        self.cmUndo.SetValue(self.pref.cmUndo)
        self.cmRedo.SetValue(self.pref.cmRedo)
        self.cmCut.SetValue(self.pref.cmCut)
        self.cmCopy.SetValue(self.pref.cmCopy)
        self.cmPaste.SetValue(self.pref.cmPaste)
        self.cmDelete.SetValue(self.pref.cmDelete)
        self.cmConfirmDelete.SetValue(getattr(self.pref, 'cmConfirmDelete', False))
        self.cmPasteChords.SetValue(self.pref.cmPasteChords)
        self.cmPropagateVerseChords.SetValue(getattr(self.pref, 'cmPropagateVerseChords', True))
        self.cmPropagateChorusChords.SetValue(getattr(self.pref, 'cmPropagateChorusChords', True))
        self.cmCopyTextOnly.SetValue(self.pref.cmCopyTextOnly)
        self.cmEditDirective.SetValue(getattr(self.pref, 'cmEditDirective', True))
        self.cmSelectAll.SetValue(self.pref.cmSelectAll)
        self.cmShowIcons.SetValue(getattr(self.pref, 'cmShowIcons', True))

        # Klavier highlight colour
        default_hex = getattr(self.pref, 'klavierHighlightHex', '#D23C3C')
        self.klavierHexCtrl.SetValue(default_hex)
        self.klavierColourSwatch.SetBackgroundColour(self._hex_to_colour(default_hex))
        # Klavier size (%)
        if hasattr(self, 'klavierScaleSpin'):
            self.klavierScaleSpin.SetValue(max(50, min(int(getattr(self.pref, 'klavierScalePct', 100)), 200)))

        # DecoSlider bar colour
        deco_hex = getattr(self.pref, 'decoSliderBarColourHex', '#2980B9')
        self.decoBarHexCtrl.SetValue(deco_hex)
        self.decoBarColourSwatch.SetBackgroundColour(self._hex_to_colour(deco_hex))
        self.decoBarColourSwatch.Refresh()
        # Finger number colour
        fn_hex = getattr(self.pref, 'fingerNumColourHex', '#1A1A1A')
        if hasattr(self, 'fingerNumHexCtrl'):
            self.fingerNumHexCtrl.SetValue(fn_hex)
            self.fingerNumColourSwatch.SetBackgroundColour(self._hex_to_colour(fn_hex))

        # Bemolli e diesis degli accordi: 'b' e '#' o simboli
        if hasattr(self, 'chordFlatSymbol'):
            _cfs = getattr(self.pref, 'chordFlatStyle', 'letter')
            self.chordFlatLetter.SetValue(_cfs != 'symbol')
            self.chordFlatSymbol.SetValue(_cfs == 'symbol')

        # Chord suffix (full size / superscript)
        if hasattr(self, 'chordSuffixSuper'):
            _sup = getattr(self.pref, 'chordSuffixStyle', 'full') == 'super'
            (self.chordSuffixSuper if _sup else self.chordSuffixFull).SetValue(True)
            self.chordSupSizeSpin.SetValue(getattr(self.pref, 'chordSupSizePct', 80))
            self._UpdateChordSupSizeEnable()
            self.chordSuffixFull.Bind(wx.EVT_RADIOBUTTON, self._UpdateChordSupSizeEnable)
            self.chordSuffixSuper.Bind(wx.EVT_RADIOBUTTON, self._UpdateChordSupSizeEnable)

        # Chord arrow (size + colour)
        if hasattr(self, 'chordArrowSizeSpin'):
            self.chordArrowSizeSpin.SetValue(getattr(self.pref, 'chordArrowSizePct', 90))
            _cap = getattr(self.pref, 'chordArrowPos', 'chord')
            self.chordArrowPosChord.SetValue(_cap != 'beats')
            self.chordArrowPosBeats.SetValue(_cap == 'beats')
            for _d in ('Up', 'Down'):
                _ca_hex = getattr(self.pref, 'chordArrow%sColourHex' % _d, '')
                _cb = getattr(self, 'chordArrow%sColourCB' % _d)
                _hx = getattr(self, 'chordArrow%sHexCtrl' % _d)
                _sw = getattr(self, 'chordArrow%sColourSwatch' % _d)
                _bt = getattr(self, 'chordArrow%sColourBtn' % _d)
                _cb.SetValue(bool(_ca_hex))
                _hx.SetValue(_ca_hex or _hx.GetValue())
                _sw.SetBackgroundColour(self._hex_to_colour(_hx.GetValue()))
                self._UpdateChordArrowEnable(_d)
                _cb.Bind(wx.EVT_CHECKBOX, lambda e, d=_d: self._OnChordArrowToggled(e, d))
                _hx.Bind(wx.EVT_TEXT, lambda e, d=_d: self._OnChordArrowHexChanged(e, d))
                _bt.Bind(wx.EVT_BUTTON, lambda e, d=_d: self._OnChordArrowPickColour(e, d))

        # Tempo icon colour
        ti_hex = getattr(self.pref, 'tempoIconColourHex', '#000000')
        if hasattr(self, 'tempoIconColourHexCtrl'):
            self.tempoIconColourHexCtrl.SetValue(ti_hex)
            self.tempoIconColourSwatch.SetBackgroundColour(self._hex_to_colour(ti_hex))
            self.tempoIconColourSwatch.Refresh()

        # Editor background colour
        bg_hex = getattr(self.pref, 'editorBgHex', '#FFFFFF')
        if hasattr(self, 'editorBgHexCtrl'):
            self.editorBgHexCtrl.SetValue(bg_hex)
            self.editorBgSwatch.SetBackgroundColour(self._hex_to_colour(bg_hex))
            self._applyEditorBg(bg_hex)

        # Selection colour
        sel_hex = getattr(self.pref, 'selColourHex', '#C0C0C0')
        if hasattr(self, 'selColourHexCtrl'):
            self.selColourHexCtrl.SetValue(sel_hex)
            self.selColourSwatch.SetBackgroundColour(self._hex_to_colour(sel_hex))
            self._applySelColour(sel_hex)

        # Colori dei pallini nella barra di stato
        for _a, _k, _d in (('statusDotOn', 'statusDotOnHex', '#00AA00'),
                           ('statusDotOff', 'statusDotOffHex', '#E53935')):
            _h = getattr(self.pref, _k, _d)
            getattr(self, _a + 'HexCtrl').SetValue(_h)
            getattr(self, _a + 'Swatch').SetBackgroundColour(self._hex_to_colour(_h))

        # Caret colour
        caret_hex = getattr(self.pref, 'caretColourHex', '#000000')
        if hasattr(self, 'caretColourHexCtrl'):
            self.caretColourHexCtrl.SetValue(caret_hex)
            self.caretColourSwatch.SetBackgroundColour(self._hex_to_colour(caret_hex))
            self._applyCaretColour(caret_hex)

        # Caption Editor colour
        cap_ed_hex = getattr(self.pref, 'captionEditorActiveHex', '#4682C8')
        self.capEditorHexCtrl.SetValue(cap_ed_hex)
        self.capEditorSwatch.SetBackgroundColour(self._hex_to_colour(cap_ed_hex))
        self.capEditorSwatch.Refresh()

        # Caption Preview colour
        cap_pv_hex = getattr(self.pref, 'captionPreviewActiveHex', '#329B82')
        self.capPreviewHexCtrl.SetValue(cap_pv_hex)
        self.capPreviewSwatch.SetBackgroundColour(self._hex_to_colour(cap_pv_hex))
        self.capPreviewSwatch.Refresh()

        # Syntax colours
        sc = getattr(self.pref, 'syntaxColours', {})
        defaults = getattr(self.pref.__class__, 'SYNTAX_COLOUR_DEFAULTS',
                           {'normal': '#000000', 'chorus': '#000000', 'chord': '#FF0000',
                            'command': '#0000FF', 'attr': '#008000', 'comment': '#808080', 'tabgrid': '#8B5A00'})
        for key in self.syntaxHexCtrls:
            hex_val = sc.get(key, defaults.get(key, '#000000'))
            self.syntaxHexCtrls[key].SetValue(hex_val)
            self.syntaxSwatches[key].SetBackgroundColour(self._hex_to_colour(hex_val))
            self.syntaxSwatches[key].Refresh()
            self._applySyntaxColour(key, hex_val)

        # Themes
        saved_theme = getattr(self.pref, 'syntaxThemeName', '') or ''
        self._refreshThemeList(select_name=saved_theme or None)
        # tema applicato = quello salvato (se esiste ancora), altrimenti nessuno
        self._theme_applied = saved_theme if saved_theme in self._theme_names else None
        # Riallinea la lista al contenuto reale della cartella quando l'utente
        # sta per aprire la tendina: così i temi cancellati (o aggiunti) fuori
        # dall'app — da file manager o terminale — non restano voci fantasma.
        self.themeCh.Bind(wx.EVT_SET_FOCUS, self._OnThemeChoiceFocus)

        # Show print preview
        self.showPrintPreviewCB.SetValue(getattr(self.pref, 'showPrintPreview', True))
        self.savePrintPreviewOptionsCB.SetValue(
            getattr(self.pref, 'savePrintPreviewOptions', True))

        # Multi-cursor
        self.multiCursorCB.SetValue(getattr(self.pref, 'multiCursor', False))

        # Anteprima colore al passaggio del mouse
        self.colourPreviewCB.SetValue(getattr(self.pref, 'colourPreview', True))

        # Enable Save only when modified
        self.enableSaveOnModifiedCB.SetValue(getattr(self.pref, 'enableSaveOnModified', True))

        # Integra accordi: attivo solo quando serve
        self.integrateChordsOnlyWhenNeededCB.SetValue(getattr(self.pref, 'integrateChordsOnlyWhenNeeded', True))
        self.pasteChordsOnlyWhenNeededCB.SetValue(getattr(self.pref, 'pasteChordsOnlyWhenNeeded', True))

        # Salvataggio geometria finestra
        self.saveWindowGeometryCB.SetValue(getattr(self.pref, 'saveWindowGeometry', True))

        # Sostituzione spazi con '_' nei nomi file salvati
        self.replaceSpacesInFilenamesCB.SetValue(getattr(self.pref, 'replaceSpacesInFilenames', False))

        # Cartella predefinita per l'apertura
        self.defaultOpenDirTC.SetValue(getattr(self.pref, 'defaultOpenDir', '') or '')

        # Suggerisci {title:} come nome file in "Salva con nome"
        self.suggestTitleAsFilenameCB.SetValue(getattr(self.pref, 'suggestTitleAsFilename', False))

        # Esporta come HTML: includi la favicon
        self.htmlIncludeFaviconCB.SetValue(getattr(self.pref, 'htmlIncludeFavicon', True))

        # Dimensione icone toolbar
        _tbSz = getattr(self.pref, 'toolbarIconSize', 'small')
        if _tbSz == 'xlarge':
            self.tbIconSizeXLarge.SetValue(True)
        elif _tbSz == 'large':
            self.tbIconSizeLarge.SetValue(True)
        elif _tbSz == 'medium':
            self.tbIconSizeMedium.SetValue(True)
        else:
            self.tbIconSizeSmall.SetValue(True)

        # Dimensione icone anteprima di stampa
        if getattr(self.pref, 'printPreviewIconMode', 'fixed') == 'toolbar':
            self.pvIconSizeToolbar.SetValue(True)
        else:
            self.pvIconSizeFixed.SetValue(True)

        # Icona finestra "Verifica dipendenze"
        if getattr(self.pref, 'depIconMode', 'native') == 'image':
            self.depIconImage.SetValue(True)
        else:
            self.depIconNative.SetValue(True)

        # Pulsanti modalita' del Righello a schermo: icone o scritte
        if getattr(self.pref, 'rulerModeButtons', 'icons') == 'text':
            self.rulerBtnText.SetValue(True)
        else:
            self.rulerBtnIcons.SetValue(True)
        if getattr(self.pref, 'rulerOptionsLayout', 'inline') == 'list':
            self.rulerOptList.SetValue(True)
        else:
            self.rulerOptInline.SetValue(True)
        # Tolleranza del righello (condivisa con la barra del righello)
        self.rulerToleranceSpin.SetValue(getattr(self.pref, 'rulerTolerance', 30))
        self.rulerShowToleranceCB.SetValue(getattr(self.pref, 'rulerShowTolerance', True))

        # Debug messages
        self.showDebugMsgCB.SetValue(getattr(self.pref, 'showDebugMsg', False))

        # Intellisense direttive
        self.intellisenseCB.SetValue(getattr(self.pref, 'intellisense', True))
        # Guida direttive: sotto-opzione, attiva solo con intellisense abilitato
        self.intellisenseHelpCB.SetValue(getattr(self.pref, 'intellisenseHelp', True))
        self.intellisenseHelpCB.Enable(self.intellisenseCB.GetValue())
        self.intellisenseCB.Bind(wx.EVT_CHECKBOX, self._OnIntellisenseToggled)

        # Single instance
        self.singleInstanceCB.SetValue(getattr(self.pref, 'singleInstance', True))
        self.showRestartMenuItemCB.SetValue(getattr(self.pref, 'showRestartMenuItem', True))
        self.showFullPathInTitleCB.SetValue(getattr(self.pref, 'showFullPathInTitle', False))

        # Opzioni anteprima (tab Songpress)
        self.showPageIndicatorCB.SetValue(getattr(self.pref, 'showPageIndicator', True))
        self.greyBackgroundCB.SetValue(getattr(self.pref, 'greyBackground', True))
        self.debounceRefreshCB.SetValue(getattr(self.pref, 'debounceRefresh', True))
        self.dblClickFocusCB.SetValue(getattr(self.pref, 'dblClickFocus', True))
        self.previewMinSizeCB.SetValue(getattr(self.pref, 'previewMinSize', True))
        self.liveDriverPollCB.SetValue(getattr(self.pref, 'liveDriverPoll', True))
        self.askDriverPrinterCB.SetValue(getattr(self.pref, 'askDriverPrinter', True))
        self.printPreviewAlwaysOnTopCB.SetValue(getattr(self.pref, 'printPreviewAlwaysOnTop', False))
        self.metaDisplayCB.SetValue(getattr(self.pref, 'metaDisplay', False))

        # Stile dei metadati {meta:}
        _ml = getattr(self.pref, 'metaLabelColourHex', '#6E6E6E')
        self.metaLabelHexCtrl.SetValue(_ml)
        self.metaLabelColourSwatch.SetBackgroundColour(self._hex_to_colour(_ml))
        self.metaLabelSizeSpin.SetValue(int(getattr(self.pref, 'metaLabelSizePct', 85)))
        self.metaValueBoldCB.SetValue(getattr(self.pref, 'metaValueBold', True))
        self.metaValueItalicCB.SetValue(getattr(self.pref, 'metaValueItalic', True))
        try:
            _faces = sorted(set(wx.FontEnumerator().GetFacenames()), key=lambda f: f.lower())
        except Exception:
            _faces = []
        self.metaValueFaceCombo.Set([u""] + _faces)
        self.metaValueFaceCombo.SetValue(getattr(self.pref, 'metaValueFace', ''))
        _mv = getattr(self.pref, 'metaValueColourHex', '')
        self.metaValueHexCtrl.SetValue(_mv)
        self.metaValueColourSwatch.SetBackgroundColour(
            self._hex_to_colour(_mv) if _mv else wx.NullColour)
        _sc = getattr(self.pref, 'metaSeasonColours', None) or {}
        for _k, _l, _d in self._metaSeasonRows:
            _h = _sc.get(_k, _d)
            getattr(self, 'metaSeason_%s_HexCtrl' % _k).SetValue(_h)
            getattr(self, 'metaSeason_%s_Swatch' % _k).SetBackgroundColour(
                self._hex_to_colour(_h))
        _mode = getattr(self.pref, 'metaColourMode', 'fixed')
        self.metaColourFixed.SetValue(_mode != 'season')
        self.metaColourSeason.SetValue(_mode == 'season')
        self._UpdateMetaColourEnable()

        # Nessun accordo: blocchi da nascondere
        self.hideIntroChordCB.SetValue(getattr(self.pref, 'hideIntroChord', False))
        self.hideBridgeCB.SetValue(getattr(self.pref, 'hideBridge', False))
        self.hideGridCB.SetValue(getattr(self.pref, 'hideGrid', False))
        self.hideTempoCB.SetValue(getattr(self.pref, 'hideTempo', False))
        self.hideTimeCB.SetValue(getattr(self.pref, 'hideTime', False))
        self.hideKeySigCB.SetValue(getattr(self.pref, 'hideKeySig', False))
        self.hideRestSymbolCB.SetValue(getattr(self.pref, 'hideRestSymbol', False))
        self.hideImageCB.SetValue(getattr(self.pref, 'hideImage', False))
        self.hideTransposerImageCB.SetValue(getattr(self.pref, 'hideTransposerImage', False))
        self.hideFingeringCB.SetValue(getattr(self.pref, 'hideFingering', False))
        self.hideTasteCB.SetValue(getattr(self.pref, 'hideTaste', False))
        self.hideDefineCB.SetValue(getattr(self.pref, 'hideDefine', False))

        # Viewer guida rapida
        viewer = getattr(self.pref, 'guideViewer', 'auto')
        _viewer_map = {'auto': 0, 'markdown': 1, 'mistune': 2, 'builtin': 3}
        self.guideViewerCh.SetSelection(_viewer_map.get(viewer, 0))

        # Dimensione icone tempo
        sz = getattr(self.pref, 'tempoIconSize', 24)
        self.tempoIconSize16.SetValue(sz == 16)
        self.tempoIconSize24.SetValue(sz == 24)
        self.tempoIconSize32.SetValue(sz == 32)

        # Modalità visualizzazione griglia accordi
        _gm = getattr(self.pref, 'gridDisplayMode', 'pipe')
        self.gridModePipe.SetValue(_gm == 'pipe')
        self.gridModePlain.SetValue(_gm == 'plain')
        self.gridModeTable.SetValue(_gm == 'table')
        self.gridDefaultLabelCtrl.SetValue(getattr(self.pref, 'gridDefaultLabel', _("Grid")))
        self.gridSpaceAsPipeCB.SetValue(getattr(self.pref, 'gridSpaceAsPipe', True))

        # Simbolo musicale
        self.symbolScaleCB.SetValue(getattr(self.pref, 'symbolScaleEnabled', False))
        self.symbolSizeSpin.SetValue(getattr(self.pref, 'symbolFontSize', 24))
        self.symbolSizeSpin.Enable(getattr(self.pref, 'symbolScaleEnabled', False))
        self.symbolInsertVerseCB.SetValue(getattr(self.pref, 'symbolInsertVerse', False))
        # Abbassamento verticale del simbolo: valore all'apertura + refresh live
        self.symbolValignSpin.SetValue(getattr(self.pref, 'symbolValignPct', 0))
        self.symbolValignSpin.Bind(wx.EVT_SPINCTRL, self.OnSymbolValignChanged)
        # Qualità (sovracampionamento) simbolo SMP — ha effetto SOLO su Linux
        # (wxGTK), dove i simboli SMP in anteprima passano da una bitmap. Su
        # Windows/macOS il glifo è vettoriale e il valore è inerte: mostriamo il
        # controllo ma lo DISABILITIAMO (spin + etichetta in grigio), e non
        # agganciamo nemmeno il refresh live.
        self.symbolOversampleSpin.SetValue(getattr(self.pref, 'symbolOversample', 3))
        if wx.Platform == '__WXGTK__':
            self.symbolOversampleSpin.Bind(wx.EVT_SPINCTRL, self.OnSymbolOversampleChanged)
        else:
            self.symbolOversampleSpin.Enable(False)
            if hasattr(self, 'symbolOversampleLbl'):
                self.symbolOversampleLbl.Enable(False)
        _sd = getattr(self.pref, 'gridSizeDir', 'both')
        self.gridSizeDirBoth.SetValue(_sd == 'both')
        self.gridSizeDirH.SetValue(_sd == 'horizontal')
        self.gridSizeDirV.SetValue(_sd == 'vertical')

        # Beat count ({beats_time})
        dur_hex = getattr(self.pref, 'durationBeatsColourHex', '#6464C8')
        self.durationBeatsHexCtrl.SetValue(dur_hex)
        self.durationBeatsColourSwatch.SetBackgroundColour(self._hex_to_colour(dur_hex))
        self.durationBeatsSizeSpin.SetValue(getattr(self.pref, 'durationBeatsSizePct', 60))
        self.durationBeatsBoldCB.SetValue(getattr(self.pref, 'durationBeatsBold', False))
        _da = getattr(self.pref, 'durationBeatsAlign', 'right')
        self.durationBeatsAlignLeft.SetValue(_da == 'left')
        self.durationBeatsAlignCenter.SetValue(_da == 'center')
        self.durationBeatsAlignRight.SetValue(_da == 'right')
        _dm = getattr(self.pref, 'durationBeatsMode', 'number')
        self.durationModeNumber.SetValue(_dm == 'number')
        self.durationModeDots.SetValue(_dm == 'dots')
        self.durationModeBoth.SetValue(_dm == 'both')

        # File associations (solo Windows)
        if self._fileAssocAvailable:
            import sys as _sys
            exe = _sys.executable if not getattr(_sys, 'frozen', False) else _sys.executable
            for ext, cb in self._fileAssocCBs.items():
                cb.SetValue(self._IsExtAssociated(ext, exe))

    # ------------------------------------------------------------------
    # Scheda visibilità toolbar (Standard, Formato, Inserisci)
    # ------------------------------------------------------------------

    def _BuildToolbarsTab(self):
        """Aggiunge la scheda 'Toolbar' al notebook principale del dialogo.
        Al suo interno un notebook secondario con tre sotto-schede:
        Standard, Formato, Inserisci.
        """
        from .SongpressToolbars import SongpressToolbarsMixin

        outer = wx.Panel(self.notebook)
        outer_vbox = wx.BoxSizer(wx.VERTICAL)

        # Seleziona / Deseleziona tutto: IN ALTO, sopra le sotto-schede, e
        # agiscono sulla sotto-scheda aperta. In fondo, su Linux/GTK, finivano
        # tagliati: con due notebook annidati (Toolbar › Inserisci) GTK mostra
        # meno spazio di quello che wx assegna e l'ultima riga spariva.
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        btn_all  = wx.Button(outer, -1, _("Select all"))
        btn_none = wx.Button(outer, -1, _("Deselect all"))
        btn_sizer.Add(btn_all,  0, wx.RIGHT, 6)
        btn_sizer.Add(btn_none, 0)
        outer_vbox.Add(btn_sizer, 0, wx.LEFT | wx.RIGHT | wx.TOP, 6)

        inner_nb = wx.Notebook(outer)
        self._tb_checkboxes = {}   # pref_key → wx.CheckBox (tutte le barre)
        _page_keys = []            # per ogni sotto-scheda: le sue pref_key

        def _set_current(value):
            idx = inner_nb.GetSelection()
            if 0 <= idx < len(_page_keys):
                for k in _page_keys[idx]:
                    self._tb_checkboxes[k].SetValue(value)
        btn_all.Bind(wx.EVT_BUTTON, lambda e: _set_current(True))
        btn_none.Bind(wx.EVT_BUTTON, lambda e: _set_current(False))

        # Helper: costruisce una sotto-scheda con checkbox + Seleziona/Deseleziona
        def _make_sub_tab(items, sep_after_set, title):
            panel = wx.Panel(inner_nb)
            vbox  = wx.BoxSizer(wx.VERTICAL)

            scroll = wx.ScrolledWindow(panel, style=wx.VSCROLL)
            scroll.SetScrollRate(0, 12)
            # L'elenco non deve imporre la propria altezza alla scheda:
            # altrimenti, se la finestra e' bassa, l'elenco sconfina e i
            # pulsanti Seleziona/Deseleziona tutto spariscono sotto OK/Annulla.
            # Con un'altezza minima piccola l'elenco scorre e i pulsanti
            # restano sempre visibili.
            scroll.SetMinSize(wx.Size(-1, 80))
            grid = wx.BoxSizer(wx.VERTICAL)

            prev = None
            for xrc_name, label, pref_key in items:
                if prev is not None and prev in sep_after_set:
                    grid.Add(wx.StaticLine(scroll), 0,
                             wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 6)
                cb = wx.CheckBox(scroll, -1, label)
                cb.SetValue(getattr(self.pref, pref_key, True))
                self._tb_checkboxes[pref_key] = cb
                grid.Add(cb, 0, wx.LEFT | wx.TOP, 6)
                prev = xrc_name

            # margine in fondo: l'ultima voce non resta attaccata al bordo
            grid.AddSpacer(62)
            scroll.SetSizer(grid)
            grid.FitInside(scroll)
            scroll.SetVirtualSize(grid.GetMinSize())

            # voci di questa sotto-scheda, per Seleziona/Deseleziona tutto
            _page_keys.append([pk for _, _, pk in items])

            vbox.Add(scroll, 1, wx.EXPAND | wx.ALL, 6)
            panel.SetSizer(vbox)
            inner_nb.AddPage(panel, title)

        # ── Scheda Standard ──────────────────────────────────────────
        _make_sub_tab(
            SongpressToolbarsMixin.MAIN_TOOLBAR_ITEMS,
            SongpressToolbarsMixin._MAIN_TOOLBAR_SEPARATORS_AFTER,
            _("Standard"),
        )

        # ── Scheda Formato ───────────────────────────────────────────
        _make_sub_tab(
            SongpressToolbarsMixin.FORMAT_TOOLBAR_ITEMS,
            SongpressToolbarsMixin._FORMAT_TOOLBAR_SEPARATORS_AFTER,
            _("Format"),
        )

        # ── Scheda Inserisci ─────────────────────────────────────────
        _make_sub_tab(
            SongpressToolbarsMixin.INSERT_TOOLBAR_ITEMS,
            SongpressToolbarsMixin._INSERT_TOOLBAR_SEPARATORS_AFTER,
            _("Insert"),
        )

        # ── Scheda Visualizza ────────────────────────────────────────
        # Le voci che replicano il menu Visualizza prendono l'etichetta
        # (già tradotta) direttamente dalla voce di menu corrispondente.
        try:
            _menubar = self.GetParent().GetMenuBar()
        except Exception:
            _menubar = None
        _view_items = [
            (n,
             SongpressToolbarsMixin._MenuItemLabel(_menubar, n, l)
             if n in SongpressToolbarsMixin._VIEW_MENU_LABELLED else l,
             k)
            for n, l, k in SongpressToolbarsMixin.VIEW_TOOLBAR_ITEMS
        ]
        _make_sub_tab(
            _view_items,
            set(),   # nessun separatore nella barra View
            _("View"),
        )

        inner_nb.SetMinSize(wx.Size(-1, 150))
        # In basso margine piu' ampio: su GTK la scheda risulta qualche pixel
        # piu' alta della parte visibile e il fondo (pulsanti Seleziona /
        # Deseleziona tutto) finirebbe sotto i pulsanti OK/Annulla.
        outer_vbox.Add(inner_nb, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 4)
        outer_vbox.AddSpacer(16)
        outer.SetMinSize(wx.Size(-1, 150))
        outer.SetSizer(outer_vbox)
        self.notebook.AddPage(outer, _("Toolbars"))

    # Alias per compatibilità con il codice esistente che chiama _BuildInsertToolBarTab
    _BuildInsertToolBarTab = _BuildToolbarsTab

    def _OnIntellisenseToggled(self, evt):
        # La guida delle direttive ha senso solo con l'intellisense attivo:
        # la casella rientrata si disabilita (grigia) quando e' spento.
        self.intellisenseHelpCB.Enable(self.intellisenseCB.GetValue())
        evt.Skip()

    def _hex_to_colour(self, hex_str):
        try:
            h = hex_str.strip().lstrip('#')
            if len(h) == 6:
                return wx.Colour(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except Exception:
            pass
        return wx.Colour(255, 255, 255)

    def _applyEditorBg(self, hex_str):
        """Applica il colore di sfondo all'editor di anteprima nelle preferenze."""
        self.editor.SetBgColour(hex_str)

    def _applySelColour(self, hex_str):
        """Applica il colore di selezione all'editor di anteprima nelle preferenze."""
        self.editor.SetSelColour(hex_str)

    def _applyCaretColour(self, hex_str):
        """Applica il colore del cursore (caret) all'editor di anteprima nelle preferenze."""
        self.editor.SetCaretForeground(self._hex_to_colour(hex_str))

    def _colour_to_hex(self, colour):
        if not colour.IsOk():
            return '#FFFFFF'
        return '#{:02X}{:02X}{:02X}'.format(colour.Red(), colour.Green(), colour.Blue())

    def _apply_custom_colours(self, data, pref_attr):
        """Carica i colori personalizzati salvati in pref nel ColourData."""
        colours = getattr(self.pref, pref_attr, [])
        for i, hex_str in enumerate(colours[:16]):
            try:
                h = hex_str.strip().lstrip('#')
                if len(h) == 6:
                    c = wx.Colour(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
                    data.SetCustomColour(i, c)
            except Exception:
                pass

    def _read_custom_colours(self, data, pref_attr):
        """Legge i 16 colori personalizzati dal ColourData e li salva in pref."""
        setattr(self.pref, pref_attr, [
            self._colour_to_hex(data.GetCustomColour(i)) for i in range(16)
        ])

    def OnKlavierHexChanged(self, evt):
        c = self._hex_to_colour(self.klavierHexCtrl.GetValue())
        self.klavierColourSwatch.SetBackgroundColour(c)
        self.klavierColourSwatch.Refresh()
        evt.Skip()

    def OnKlavierPickColour(self, evt):
        current = self._hex_to_colour(self.klavierHexCtrl.GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursKlavier')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            self._read_custom_colours(result_data, 'customColoursKlavier')
            self.klavierHexCtrl.SetValue(self._colour_to_hex(chosen))
            self.klavierColourSwatch.SetBackgroundColour(chosen)
            self.klavierColourSwatch.Refresh()
        dlg.Destroy()

    def _OnKlavierOctavePickColour(self, evt):
        """Come OnKlavierPickColour, con la stessa tavolozza di colori
        personalizzati dei tasti klavier."""
        current = self._hex_to_colour(self.klavierOctaveHexCtrl.GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursKlavier')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            self._read_custom_colours(result_data, 'customColoursKlavier')
            self.klavierOctaveHexCtrl.SetValue(self._colour_to_hex(chosen))
            self.klavierOctaveColourSwatch.SetBackgroundColour(chosen)
            self.klavierOctaveColourSwatch.Refresh()
        dlg.Destroy()

    def OnFingerNumHexChanged(self, evt):
        c = self._hex_to_colour(self.fingerNumHexCtrl.GetValue())
        self.fingerNumColourSwatch.SetBackgroundColour(c)
        self.fingerNumColourSwatch.Refresh()
        evt.Skip()

    def OnFingerNumPickColour(self, evt):
        current = self._hex_to_colour(self.fingerNumHexCtrl.GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursFingerNum')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            self._read_custom_colours(result_data, 'customColoursFingerNum')
            self.fingerNumHexCtrl.SetValue(self._colour_to_hex(chosen))
            self.fingerNumColourSwatch.SetBackgroundColour(chosen)
            self.fingerNumColourSwatch.Refresh()
        dlg.Destroy()

    def _UpdateChordSupSizeEnable(self, evt=None):
        """La grandezza dell'apice serve solo con «In apice»."""
        on = self.chordSuffixSuper.GetValue()
        self.labelChordSupSize.Enable(on)
        self.chordSupSizeSpin.Enable(on)
        if evt is not None:
            evt.Skip()

    def _UpdateChordArrowEnable(self, d):
        on = getattr(self, 'chordArrow%sColourCB' % d).GetValue()
        getattr(self, 'chordArrow%sHexCtrl' % d).Enable(on)
        getattr(self, 'chordArrow%sColourBtn' % d).Enable(on)
        getattr(self, 'chordArrow%sColourSwatch' % d).Enable(on)

    def _OnChordArrowToggled(self, evt, d):
        self._UpdateChordArrowEnable(d)
        evt.Skip()

    def _OnChordArrowHexChanged(self, evt, d):
        sw = getattr(self, 'chordArrow%sColourSwatch' % d)
        sw.SetBackgroundColour(self._hex_to_colour(getattr(self, 'chordArrow%sHexCtrl' % d).GetValue()))
        sw.Refresh()
        evt.Skip()

    def _OnChordArrowPickColour(self, evt, d):
        hx = getattr(self, 'chordArrow%sHexCtrl' % d)
        sw = getattr(self, 'chordArrow%sColourSwatch' % d)
        data = wx.ColourData()
        data.SetColour(self._hex_to_colour(hx.GetValue()))
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursChordArrow')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            self._read_custom_colours(result_data, 'customColoursChordArrow')
            hx.SetValue(self._colour_to_hex(chosen))
            sw.SetBackgroundColour(chosen)
            sw.Refresh()
        dlg.Destroy()

    # ── Stile dei metadati {meta:} ─────────────────────────────────────────
    def _UpdateMetaColourEnable(self):
        """Il colore fisso e' usato solo in modalita' «fisso» (in modalita'
        «per tempo liturgico» vale solo per i campi diversi dal tempo)."""
        # Resta attivo anche in modalita' stagione: serve ai campi non liturgici
        # e ai tempi non riconosciuti. Si limita a evidenziare la differenza.
        season = self.metaColourSeason.GetValue()
        for _k, _l, _d in self._metaSeasonRows:
            for _s in ('HexCtrl', 'Btn', 'Swatch'):
                getattr(self, 'metaSeason_%s_%s' % (_k, _s)).Enable(season)
        self.metaSeasonResetBtn.Enable(season)
        self.metaValueColourBtn.SetToolTip(
            _(u"Colour used for the other fields and for unrecognised seasons")
            if season else
            _(u"Colour of the value. Leave empty to use the subtitle colour."))

    def OnMetaSeasonReset(self, evt):
        for _k, _l, _d in self._metaSeasonRows:
            getattr(self, 'metaSeason_%s_HexCtrl' % _k).SetValue(_d)

    def OnMetaColourModeChanged(self, evt):
        self._UpdateMetaColourEnable()
        evt.Skip()

    def _MetaHexChanged(self, hexctrl, swatch):
        txt = hexctrl.GetValue().strip()
        swatch.SetBackgroundColour(self._hex_to_colour(txt) if txt else wx.NullColour)
        swatch.Refresh()

    def _MetaPickColour(self, hexctrl, swatch):
        current = self._hex_to_colour(hexctrl.GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursMeta')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            self._read_custom_colours(result_data, 'customColoursMeta')
            hexctrl.SetValue(self._colour_to_hex(chosen))
            swatch.SetBackgroundColour(chosen)
            swatch.Refresh()
        dlg.Destroy()

    def OnMetaLabelHexChanged(self, evt):
        self._MetaHexChanged(self.metaLabelHexCtrl, self.metaLabelColourSwatch)
        evt.Skip()

    def OnMetaLabelPickColour(self, evt):
        self._MetaPickColour(self.metaLabelHexCtrl, self.metaLabelColourSwatch)

    def OnMetaValueHexChanged(self, evt):
        self._MetaHexChanged(self.metaValueHexCtrl, self.metaValueColourSwatch)
        evt.Skip()

    def OnMetaValuePickColour(self, evt):
        self._MetaPickColour(self.metaValueHexCtrl, self.metaValueColourSwatch)

    def OnTempoIconColourHexChanged(self, evt):
        c = self._hex_to_colour(self.tempoIconColourHexCtrl.GetValue())
        self.tempoIconColourSwatch.SetBackgroundColour(c)
        self.tempoIconColourSwatch.Refresh()
        evt.Skip()

    def OnTempoIconColourPickColour(self, evt):
        current = self._hex_to_colour(self.tempoIconColourHexCtrl.GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursTempoIcon')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            self._read_custom_colours(result_data, 'customColoursTempoIcon')
            self.tempoIconColourHexCtrl.SetValue(self._colour_to_hex(chosen))
            self.tempoIconColourSwatch.SetBackgroundColour(chosen)
            self.tempoIconColourSwatch.Refresh()
        dlg.Destroy()

    def OnDurationBeatsHexChanged(self, evt):
        c = self._hex_to_colour(self.durationBeatsHexCtrl.GetValue())
        self.durationBeatsColourSwatch.SetBackgroundColour(c)
        self.durationBeatsColourSwatch.Refresh()

    def OnDurationBeatsPickColour(self, evt):
        current = self._hex_to_colour(self.durationBeatsHexCtrl.GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursDurationBeats')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            self._read_custom_colours(result_data, 'customColoursDurationBeats')
            self.durationBeatsHexCtrl.SetValue(self._colour_to_hex(chosen))
            self.durationBeatsColourSwatch.SetBackgroundColour(chosen)
            self.durationBeatsColourSwatch.Refresh()
        dlg.Destroy()

    def OnEditorBgHexChanged(self, evt):
        hex_val = self.editorBgHexCtrl.GetValue()
        c = self._hex_to_colour(hex_val)
        self.editorBgSwatch.SetBackgroundColour(c)
        self.editorBgSwatch.Refresh()
        self._applyEditorBg(hex_val)
        evt.Skip()

    def OnSelColourHexChanged(self, evt):
        hex_val = self.selColourHexCtrl.GetValue()
        c = self._hex_to_colour(hex_val)
        self.selColourSwatch.SetBackgroundColour(c)
        self.selColourSwatch.Refresh()
        self._applySelColour(hex_val)
        evt.Skip()

    def OnSelColourPickColour(self, evt):
        current = self._hex_to_colour(self.selColourHexCtrl.GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursSelColour')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            hex_val = self._colour_to_hex(chosen)
            self._read_custom_colours(result_data, 'customColoursSelColour')
            self.selColourHexCtrl.SetValue(hex_val)
            self.selColourSwatch.SetBackgroundColour(chosen)
            self.selColourSwatch.Refresh()
            self._applySelColour(hex_val)
        dlg.Destroy()

    def _StatusDotHexChanged(self, prefix, evt):
        c = self._hex_to_colour(getattr(self, prefix + 'HexCtrl').GetValue())
        sw = getattr(self, prefix + 'Swatch')
        sw.SetBackgroundColour(c)
        sw.Refresh()
        evt.Skip()

    def _StatusDotPick(self, prefix):
        ctrl = getattr(self, prefix + 'HexCtrl')
        data = wx.ColourData()
        data.SetColour(self._hex_to_colour(ctrl.GetValue()))
        data.SetChooseFull(True)
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            chosen = dlg.GetColourData().GetColour()
            ctrl.SetValue(self._colour_to_hex(chosen))
            sw = getattr(self, prefix + 'Swatch')
            sw.SetBackgroundColour(chosen)
            sw.Refresh()
        dlg.Destroy()

    def OnStatusDotOnHexChanged(self, evt):
        self._StatusDotHexChanged('statusDotOn', evt)

    def OnStatusDotOnPickColour(self, evt):
        self._StatusDotPick('statusDotOn')

    def OnStatusDotOffHexChanged(self, evt):
        self._StatusDotHexChanged('statusDotOff', evt)

    def OnStatusDotOffPickColour(self, evt):
        self._StatusDotPick('statusDotOff')

    def OnCaretColourHexChanged(self, evt):
        hex_val = self.caretColourHexCtrl.GetValue()
        c = self._hex_to_colour(hex_val)
        self.caretColourSwatch.SetBackgroundColour(c)
        self.caretColourSwatch.Refresh()
        self._applyCaretColour(hex_val)
        evt.Skip()

    def OnCaretColourPickColour(self, evt):
        current = self._hex_to_colour(self.caretColourHexCtrl.GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursCaretColour')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            hex_val = self._colour_to_hex(chosen)
            self._read_custom_colours(result_data, 'customColoursCaretColour')
            self.caretColourHexCtrl.SetValue(hex_val)
            self.caretColourSwatch.SetBackgroundColour(chosen)
            self.caretColourSwatch.Refresh()
            self._applyCaretColour(hex_val)
        dlg.Destroy()

    def OnCapEditorHexChanged(self, evt):
        hex_val = self.capEditorHexCtrl.GetValue()
        c = self._hex_to_colour(hex_val)
        self.capEditorSwatch.SetBackgroundColour(c)
        self.capEditorSwatch.Refresh()
        evt.Skip()

    def OnCapEditorPickColour(self, evt):
        current = self._hex_to_colour(self.capEditorHexCtrl.GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursCapEditor')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            self._read_custom_colours(result_data, 'customColoursCapEditor')
            hex_val = self._colour_to_hex(chosen)
            self.capEditorHexCtrl.SetValue(hex_val)
            self.capEditorSwatch.SetBackgroundColour(chosen)
            self.capEditorSwatch.Refresh()
        dlg.Destroy()

    def OnCapPreviewHexChanged(self, evt):
        hex_val = self.capPreviewHexCtrl.GetValue()
        c = self._hex_to_colour(hex_val)
        self.capPreviewSwatch.SetBackgroundColour(c)
        self.capPreviewSwatch.Refresh()
        evt.Skip()

    def OnCapPreviewPickColour(self, evt):
        current = self._hex_to_colour(self.capPreviewHexCtrl.GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursCapPreview')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            self._read_custom_colours(result_data, 'customColoursCapPreview')
            hex_val = self._colour_to_hex(chosen)
            self.capPreviewHexCtrl.SetValue(hex_val)
            self.capPreviewSwatch.SetBackgroundColour(chosen)
            self.capPreviewSwatch.Refresh()
        dlg.Destroy()

    # ------------------------------------------------------------------
    # Syntax colours (normal, chorus, chord, command, attr, comment, tabgrid)
    # ------------------------------------------------------------------

    # Map from style key to STC style id (must match Editor.py constants)
    _SYNTAX_KEY_TO_STC = {
        'normal':   11,  # STC_STYLE_NORMAL
        'chorus':   15,  # STC_STYLE_CHORUS
        'chord':    12,  # STC_STYLE_CHORD
        'command':  13,  # STC_STYLE_COMMAND
        'attr':     14,  # STC_STYLE_ATTR
        'comment':  16,  # STC_STYLE_COMMENT
        'tabgrid':  17,  # STC_STYLE_TAB_GRID
    }

    def _syntaxKeyFromWidget(self, widget):
        """Restituisce la chiave sintassi associata al TextCtrl o Button dato."""
        for key in self.syntaxHexCtrls:
            if self.syntaxHexCtrls[key] is widget:
                return key
            if self.syntaxPickBtns[key] is widget:
                return key
        return None

    def _applySyntaxColour(self, key, hex_val):
        """Applica il colore sintattico all'editor di anteprima."""
        style_id = self._SYNTAX_KEY_TO_STC.get(key)
        if style_id is not None:
            self.editor.SetSyntaxColour(style_id, hex_val)

    def OnSyntaxHexChanged(self, evt):
        key = self._syntaxKeyFromWidget(evt.GetEventObject())
        if key is None:
            evt.Skip()
            return
        hex_val = self.syntaxHexCtrls[key].GetValue()
        c = self._hex_to_colour(hex_val)
        self.syntaxSwatches[key].SetBackgroundColour(c)
        self.syntaxSwatches[key].Refresh()
        self._applySyntaxColour(key, hex_val)
        evt.Skip()

    def OnSyntaxPickColour(self, evt):
        key = self._syntaxKeyFromWidget(evt.GetEventObject())
        if key is None:
            evt.Skip()
            return
        current = self._hex_to_colour(self.syntaxHexCtrls[key].GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        pref_attr = 'customColoursSyntax_' + key
        self._apply_custom_colours(data, pref_attr)
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            hex_val = self._colour_to_hex(chosen)
            self._read_custom_colours(result_data, pref_attr)
            self.syntaxHexCtrls[key].SetValue(hex_val)
            self.syntaxSwatches[key].SetBackgroundColour(chosen)
            self.syntaxSwatches[key].Refresh()
            self._applySyntaxColour(key, hex_val)
        dlg.Destroy()

    # ------------------------------------------------------------------
    # Themes  (templates/themes/<name>.ini)
    # ------------------------------------------------------------------

    # Chiavi scritte/lette nel file tema — stessa struttura del registro
    _THEME_COLOUR_KEYS = [
        ('bg',         'editorBgHex',            '#FFFFFF'),
        ('sel',        'selColourHex',            '#C0C0C0'),
        ('caret',      'caretColourHex',          '#000000'),
        ('capeditor',  'captionEditorActiveHex',  '#4682C8'),
        ('cappreview', 'captionPreviewActiveHex', '#329B82'),
    ]
    _THEME_SYNTAX_KEYS = ['normal', 'chorus', 'chord', 'command', 'attr', 'comment', 'tabgrid']

    def _get_themes_dir(self):
        """Restituisce la cartella templates/themes/ scrivibile.

        Delega a _get_templates_dir(), così temi e template vivono sempre nella
        stessa radice (quella del pacchetto dove è scrivibile — Windows, venv,
        portable — altrimenti la cartella dati utente) ed è esattamente quella
        che il pulsante "Apri cartella template" mostra all'utente.
        """
        import os as _os
        try:
            return _os.path.join(self._get_templates_dir(), 'themes')
        except OSError as e:
            wx.MessageBox(
                _(u"Cannot create themes folder:\n%s\n\n%s")
                % (_os.path.join('templates', 'themes'), e),
                _(u"Songpress++"), wx.OK | wx.ICON_ERROR, self
            )
            # Ultimo ripiego: la home, così il dialogo non resta senza cartella.
            themes_dir = _os.path.join(
                _os.path.expanduser('~'), '.Songpress++', 'templates', 'themes')
            _os.makedirs(themes_dir, exist_ok=True)
            return themes_dir

    def _theme_roots(self):
        """Tutte le cartelle themes/ da cui leggere, in ordine di precedenza
        crescente: prima la radice globale del pacchetto, poi quella locale
        (dati utente), che sovrascrive la globale a parità di nome.

        _get_themes_dir() restituisce solo la radice *scrivibile*: usarla da
        sola nasconde i temi distribuiti con il pacchetto, perché la data dir
        utente viene creata vuota da Globals.InitDataPath().
        """
        import os as _os
        roots = []
        pkg_path = getattr(glb, 'path', None) or \
            _os.path.dirname(_os.path.abspath(__file__))
        roots.append(_os.path.join(pkg_path, 'templates', 'themes'))
        try:
            roots.append(self._get_themes_dir())
        except OSError:
            pass
        # dedup preservando l'ordine (le due radici coincidono in modalità
        # portable / venv, dove data_path punta al pacchetto stesso)
        seen = []
        for r in roots:
            r = _os.path.normpath(r)
            if r not in seen:
                seen.append(r)
        return seen

    def _theme_files(self):
        """Nomi dei temi disponibili, unione di radice globale e locale."""
        import os as _os
        names = set()
        for d in self._theme_roots():
            try:
                for f in _os.listdir(d):
                    if f.lower().endswith('.ini'):
                        names.add(f[:-4])
            except OSError:
                continue  # cartella inesistente o illeggibile: la salto
        return sorted(names, key=lambda s: s.lower())

    def _find_theme_path(self, name):
        """Percorso del file .ini del tema, dando precedenza alla radice locale."""
        import os as _os
        for d in reversed(self._theme_roots()):  # locale prima, poi globale
            path = _os.path.join(d, name + '.ini')
            if _os.path.isfile(path):
                return path
        return None

    def _theme_is_dark(self, name):
        """True se il tema e' scuro.

        Legge la riga '# Type : dark|light' dall'intestazione del file; se
        manca (temi vecchi) la deduce dalla luminosita' del colore di sfondo.
        """
        import re as _re
        path = self._find_theme_path(name)
        if path is None:
            return False
        try:
            with open(path, 'r', encoding='utf-8') as f:
                text = f.read()
        except (OSError, UnicodeError):
            return False
        m = _re.search(r'^#\s*Type\s*:\s*(dark|light)\b', text, _re.I | _re.M)
        if m:
            return m.group(1).lower() == 'dark'
        m = _re.search(r'^\s*bg\s*=\s*#?([0-9A-Fa-f]{6})\b', text, _re.M)
        if not m:
            return False
        h = m.group(1)
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return (0.299 * r + 0.587 * g + 0.114 * b) < 128

    def _theme_label(self, name):
        """Testo mostrato nella tendina: simbolo chiaro/scuro + nome."""
        return (u"\u263E " if self._theme_is_dark(name) else u"\u2600 ") + name

    def _theme_name_at(self, idx):
        """Nome reale (senza simbolo) del tema alla posizione idx."""
        if idx == wx.NOT_FOUND or idx < 0 or idx >= len(self._theme_names):
            return u''
        return self._theme_names[idx]

    def _refreshThemeList(self, select_name=None):
        self.themeCh.Clear()
        names = self._theme_files()
        self._theme_names = list(names)
        for n in names:
            self.themeCh.Append(self._theme_label(n))
        if select_name and select_name in names:
            self.themeCh.SetSelection(names.index(select_name))
        elif names:
            self.themeCh.SetSelection(0)
        # abilita/disabilita tasti
        has = len(names) > 0
        self.themeLoadBtn.Enable(has)
        self.themeDeleteBtn.Enable(has)

    def _theme_names_in_list(self):
        """Nomi attualmente mostrati nel controllo themeCh."""
        return list(getattr(self, '_theme_names', []))

    def _syncThemeListFromDisk(self):
        """Riallinea la lista temi al contenuto reale della cartella.

        Serve quando un file .ini viene rimosso (o aggiunto) *esternamente*,
        da file manager o terminale, mentre il dialogo è già aperto: in quel
        caso _refreshThemeList() non è mai stato richiamato e la dropdown mostra
        voci fantasma (o nasconde temi nuovi).

        Ricostruisce il controllo solo se il contenuto è effettivamente
        cambiato: nel caso normale non tocca il wx.Choice, così non interferisce
        con l'apertura della tendina (evita il classico "il primo click non apre
        la tendina" su Windows quando il controllo viene ricreato durante il
        focus). Conserva, quando possibile, il tema selezionato.

        Restituisce True se la lista è stata modificata.
        """
        disk = self._theme_files()
        if disk == self._theme_names_in_list():
            return False
        prev = self._theme_name_at(self.themeCh.GetSelection())
        self._refreshThemeList(select_name=prev if prev in disk else None)
        return True

    def _OnThemeChoiceFocus(self, evt):
        # Al focus (l'utente sta per aprire la tendina) riallinea al disco.
        try:
            self._syncThemeListFromDisk()
        except Exception:
            pass
        evt.Skip()

    def _theme_to_dict(self):
        """Raccoglie tutti i colori dal dialogo corrente in un dict."""
        d = {}
        d['bg']         = self.editorBgHexCtrl.GetValue().strip()
        d['sel']        = self.selColourHexCtrl.GetValue().strip()
        d['caret']      = self.caretColourHexCtrl.GetValue().strip()
        d['capeditor']  = self.capEditorHexCtrl.GetValue().strip()
        d['cappreview'] = self.capPreviewHexCtrl.GetValue().strip()
        for key in self._THEME_SYNTAX_KEYS:
            d['syntax_' + key] = self.syntaxHexCtrls[key].GetValue().strip()
        return d

    def _apply_theme_dict(self, d):
        """Applica un dict colori a tutti i controlli del dialogo."""
        def _set(ctrl, swatch, val, apply_fn=None):
            ctrl.SetValue(val)
            swatch.SetBackgroundColour(self._hex_to_colour(val))
            swatch.Refresh()
            if apply_fn:
                apply_fn(val)

        _set(self.editorBgHexCtrl,    self.editorBgSwatch,    d.get('bg',         '#FFFFFF'), self._applyEditorBg)
        _set(self.selColourHexCtrl,   self.selColourSwatch,   d.get('sel',        '#C0C0C0'), self._applySelColour)
        _set(self.caretColourHexCtrl, self.caretColourSwatch, d.get('caret',      '#000000'), self._applyCaretColour)
        _set(self.capEditorHexCtrl,   self.capEditorSwatch,   d.get('capeditor',  '#4682C8'))
        _set(self.capPreviewHexCtrl,  self.capPreviewSwatch,  d.get('cappreview', '#329B82'))
        for key in self._THEME_SYNTAX_KEYS:
            val = d.get('syntax_' + key, '#000000')
            self.syntaxHexCtrls[key].SetValue(val)
            self.syntaxSwatches[key].SetBackgroundColour(self._hex_to_colour(val))
            self.syntaxSwatches[key].Refresh()
            self._applySyntaxColour(key, val)

    @staticmethod
    def _dict_kind(d):
        """'dark' o 'light' in base alla luminosita' del colore di sfondo."""
        h = (d.get('bg') or '#FFFFFF').lstrip('#')
        try:
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        except ValueError:
            return 'light'
        return 'dark' if (0.299 * r + 0.587 * g + 0.114 * b) < 128 else 'light'

    def _save_theme_file(self, name, d):
        import os as _os
        import configparser
        import datetime
        path = _os.path.join(self._get_themes_dir(), name + '.ini')
        cfg = configparser.ConfigParser()
        cfg['colours'] = d
        header = (
            "# Songpress++ colour theme\n"
            "# Name    : {name}\n"
            "# Saved   : {date}\n"
            "# Version : 1.0\n"
            "# Type    : {kind}\n"
            "#\n"
            "# This file can be edited manually.\n"
            "# Place it in templates/themes/ to make it available in Songpress++.\n"
            "#\n"
        ).format(
            name=name,
            date=datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
            kind=self._dict_kind(d),
        )
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(header)
                cfg.write(f)
        except Exception as e:
            wx.MessageBox(
                _(u"Cannot save theme file:\n%s") % path + "\n\n" + str(e),
                _(u"Songpress++"), wx.OK | wx.ICON_ERROR, self
            )
            return False
        return True

    def _load_theme_file(self, name):
        import os as _os
        import configparser
        path = self._find_theme_path(name)
        if path is None:
            return {}
        cfg = configparser.ConfigParser()
        try:
            cfg.read(path, encoding='utf-8')
        except (OSError, configparser.Error):
            return {}
        return dict(cfg['colours']) if 'colours' in cfg else {}

    def _ShowThemeHint(self, show):
        """Mostra/nasconde il messaggio 'premi Carica per applicare'."""
        sizer = getattr(self, '_themeHintSizer', None)
        if sizer is None:
            return
        self._grpSyntax.Show(sizer, show, True)
        self.general.Layout()
        self.general.FitInside()
        self._ScheduleRefit(100)

    def OnThemeChoice(self, evt):
        # Tema scelto nella tendina diverso da quello attuale: avvisa che per
        # applicarlo bisogna premere Carica.
        name = self._theme_name_at(self.themeCh.GetSelection())
        self._ShowThemeHint(bool(name) and name != self._theme_applied)
        evt.Skip()

    def OnThemeLoad(self, evt):
        # Riallinea al disco: un tema cancellato fuori dall'app non deve essere
        # caricabile e non deve restare selezionato.
        self._syncThemeListFromDisk()
        idx = self.themeCh.GetSelection()
        if idx == wx.NOT_FOUND:
            return
        name = self._theme_name_at(idx)
        if self._find_theme_path(name) is None:
            self._syncThemeListFromDisk()
            wx.MessageBox(
                _(u"Theme «%s» no longer exists.") % name,
                _(u"Songpress++"), wx.OK | wx.ICON_INFORMATION, self
            )
            return
        d = self._load_theme_file(name)
        if d:
            self._apply_theme_dict(d)
            self._theme_applied = name
            self._ShowThemeHint(False)

    def OnThemeSave(self, evt):
        # Riallinea al disco: il nome suggerito non deve venire da una voce
        # fantasma di un tema già cancellato fuori dall'app.
        self._syncThemeListFromDisk()
        idx = self.themeCh.GetSelection()
        current = self._theme_name_at(idx)
        dlg = wx.TextEntryDialog(self, _(u"Theme name:"), _(u"Save theme"), current)
        result = dlg.ShowModal()
        name = dlg.GetValue().strip()
        dlg.Destroy()
        if result != wx.ID_OK or not name:
            return
        import re as _re
        import os as _os
        name = _re.sub(r'[\\/:*?"<>|]', '_', name)
        themes_dir = self._get_themes_dir()
        path = _os.path.join(themes_dir, name + '.ini')
        if getattr(self.pref, 'showDebugMsg', False):
            wx.MessageBox(
                _(u"DEBUG: saving theme to:\n%s\n\n(folder exists: %s)") % (
                    path, str(_os.path.isdir(themes_dir))
                ),
                u"Songpress++ DEBUG", wx.OK | wx.ICON_INFORMATION, self
            )
        d = self._theme_to_dict()
        if self._save_theme_file(name, d):
            self._refreshThemeList(select_name=name)
            self._theme_applied = name
            self._ShowThemeHint(False)
            if self._on_theme_change is not None:
                self._on_theme_change()

    def OnThemeDelete(self, evt):
        # Riallinea al disco: se il tema è già stato cancellato fuori dall'app,
        # la voce fantasma viene rimossa qui invece di restare nella lista.
        if self._syncThemeListFromDisk():
            # La lista è cambiata: la selezione ora punta a un tema reale
            # (o non c'è nulla da cancellare). Non proseguo sulla vecchia voce.
            return
        idx = self.themeCh.GetSelection()
        if idx == wx.NOT_FOUND:
            return
        name = self._theme_name_at(idx)
        if self._find_theme_path(name) is None:
            # Sparito tra il sync e ora: riallinea e avvisa.
            self._syncThemeListFromDisk()
            wx.MessageBox(
                _(u"Theme «%s» no longer exists.") % name,
                _(u"Songpress++"), wx.OK | wx.ICON_INFORMATION, self
            )
            return
        if wx.MessageBox(
            _(u"Delete theme «%s»?") % name,
            _(u"Songpress++"),
            wx.YES_NO | wx.ICON_QUESTION, self
        ) == wx.YES:
            import os as _os
            path = self._find_theme_path(name)
            if path is None:
                return
            try:
                _os.remove(path)
            except OSError as e:
                # Tema distribuito con il pacchetto (root su Debian di sistema,
                # Program Files su Windows): non è cancellabile dall'utente.
                wx.MessageBox(
                    _(u"Cannot delete theme «%s»:\n%s\n\n%s") % (name, path, e),
                    _(u"Songpress++"), wx.OK | wx.ICON_ERROR, self
                )
                return
            self._refreshThemeList()
            # i colori mostrati non corrispondono più a un tema esistente
            self._theme_applied = None
            self._ShowThemeHint(False)
            if self._on_theme_change is not None:
                self._on_theme_change()

    def OnEditorBgPickColour(self, evt):
        current = self._hex_to_colour(self.editorBgHexCtrl.GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursEditorBg')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            hex_val = self._colour_to_hex(chosen)
            self._read_custom_colours(result_data, 'customColoursEditorBg')
            self.editorBgHexCtrl.SetValue(hex_val)
            self.editorBgSwatch.SetBackgroundColour(chosen)
            self.editorBgSwatch.Refresh()
            self._applyEditorBg(hex_val)
        dlg.Destroy()

    def OnClearRecentFiles(self, evt):
        self.clearRecentFiles = True
        self.clearRecentFilesBtn.Disable()
        evt.Skip()

    # Sottocartelle di templates/ che devono sempre esistere ed essere visibili
    # quando si preme "Apri cartella template" (parità con Windows).
    #   fonts/      → font personalizzati usati nell'anteprima/esportazione
    #   slides/     → template PowerPoint (.pptx)
    #   songs/      → template di brani (.crd)
    #   themes/     → temi colore dell'editor (.ini)
    #
    # NON contiene local_dir/: quella è lo *scheletro* che vive dentro il
    # pacchetto; ricrearne una copia vuota nella cartella dell'utente sarebbe un
    # doppione inutile. Il suo contenuto (local_dir/templates/*) viene fuso
    # direttamente nell'albero dell'utente da TemplateSeed.seed_user_templates().
    # Allineata a Globals.USER_TEMPLATE_SUBDIRS.
    _TEMPLATE_SUBDIRS = ('fonts', 'slides', 'songs', 'themes')

    @classmethod
    def _is_writable_templates_dir(cls, path):
        """Crea le sottocartelle di templates/ e verifica che siano scrivibili.

        Non basta che makedirs() riesca: su un'installazione di sistema
        (.deb) le cartelle esistono già ma appartengono a root, e
        makedirs(..., exist_ok=True) ritorna senza errore pur essendo la
        cartella in sola lettura. Serve quindi un test esplicito.
        """
        import os as _os
        try:
            # La radice deve essere creabile/scrivibile per prima.
            _os.makedirs(path, exist_ok=True)
            if not _os.access(path, _os.W_OK | _os.X_OK):
                return False
            for sub in cls._TEMPLATE_SUBDIRS:
                d = _os.path.join(path, sub)
                _os.makedirs(d, exist_ok=True)
                if not _os.access(d, _os.W_OK | _os.X_OK):
                    return False
            return True
        except OSError:
            return False

    def _get_user_data_dir(self):
        """Cartella dati utente dell'applicazione.

        Preferisce glb.data_path (valorizzata da Globals.InitDataPath()); se
        non è ancora disponibile ripiega su wx.StandardPaths, che restituisce
        %APPDATA%\\<AppName> su Windows e ~/.<appname> su Linux/macOS — cioè
        esattamente la stessa cartella, purché wx.App.SetAppName() sia stato
        chiamato all'avvio.
        """
        data_path = getattr(glb, 'data_path', None)
        if data_path:
            return data_path
        return wx.StandardPaths.Get().GetUserDataDir()

    def _get_templates_dir(self):
        """Restituisce la cartella templates/ da aprire con "Apri cartella
        template", creando tutte le sottocartelle di _TEMPLATE_SUBDIRS.

        Criterio: deve essere la STESSA cartella che l'app rilegge, altrimenti
        le modifiche fatte dall'utente restano "ombreggiate" e al riavvio si
        rivede il template vecchio. La lettura (_theme_roots(),
        SongpressFrame._BuildNewFromTemplateMenu(), Globals.ListLocalGlobalDir())
        scandisce entrambe le radici ma fa **prevalere la copia utente**
        (glb.data_path/templates). Quindi il pulsante apre proprio quella.

        Non è più vuota: al primo avvio (e di nuovo qui, in modo idempotente)
        TemplateSeed.seed_user_templates() vi copia tutti i template distribuiti
        con l'applicazione. Ordine dei candidati:

          1. glb.data_path/templates → cartella dati utente, scrivibile e
             popolata dal seeding. È quella che l'app usa: modifiche e
             salvataggi qui hanno effetto immediato e persistono al riavvio.
          2. glb.path/templates → radice del pacchetto: solo ripiego quando la 1
             non è disponibile/scrivibile (es. modalità portable, dove comunque
             data_path == path e le due coincidono).
          3. wx.StandardPaths → rete di sicurezza (dentro _get_user_data_dir).
        """
        import os as _os

        candidates = []

        # 1. cartella dati utente: è quella che l'app RILEGGE (vince nella
        #    de-duplicazione) ed è popolata dal seeding con i template
        #    distribuiti. Aprire questa evita che le modifiche restino
        #    "ombreggiate" dalla copia utente.
        candidates.append(_os.path.join(self._get_user_data_dir(), 'templates'))

        # 2. radice del pacchetto: solo se la 1 non è disponibile/scrivibile.
        pkg_path = getattr(glb, 'path', None) or \
            _os.path.dirname(_os.path.abspath(__file__))
        candidates.append(_os.path.join(pkg_path, 'templates'))

        for path in candidates:
            if self._is_writable_templates_dir(path):
                return path

        raise OSError(
            _(u"Cannot create a writable templates folder. Tried:\n%s")
            % '\n'.join(candidates))

    def _get_templates_dir_to_open(self):
        """Cartella mostrata nel file manager da "Apri cartella template".

        Deve essere **scrivibile** — altrimenti il pulsante serve solo a
        guardare — e deve **contenere i template distribuiti** con
        l'applicazione, altrimenti l'utente apre una cartella vuota.

        Le due cose stanno insieme grazie al *seeding*: al primo avvio
        TemplateSeed.seed_user_templates() copia tutto il contenuto di
        <pacchetto>/templates/ dentro la cartella dati utente
        (~/.Songpress++/templates/ su Linux). Il pulsante apre quindi
        _get_templates_dir(), cioè la radice scrivibile, che a quel punto
        contiene sia gli esempi sia i file dell'utente.

        La copia non può essere fatta dal postinst del .deb: dpkg gira come
        root, non conosce la home dell'utente e i file risulterebbero di
        proprietà di root, cioè di nuovo non scrivibili.

        Il seeding è ripetuto qui (oltre che in Globals.InitDataPath) perché è
        idempotente e a costo nullo: garantisce la cartella popolata anche se
        l'utente aggiorna solo questo file.
        """
        path = self._get_templates_dir()
        self._seed_templates_dir(path)
        return path

    @staticmethod
    def _seed_templates_dir(user_templates):
        """Copia i template del pacchetto in `user_templates` (mai due volte,
        mai sovrascrivendo i file dell'utente). Silenzioso in caso di errore.

        Delega a Globals.SeedUserTemplates() quando la cartella da popolare è
        proprio la cartella dati (il caso normale con il .deb); altrimenti —
        radice diversa, es. installazione portable/venv — chiama direttamente
        TemplateSeed.
        """
        import os as _os
        try:
            from .TemplateSeed import seed_user_templates
        except ImportError:
            return 0

        data_path = getattr(glb, 'data_path', None)
        if data_path and _os.path.normpath(user_templates) == \
                _os.path.normpath(_os.path.join(data_path, 'templates')):
            seeder = getattr(glb, 'SeedUserTemplates', None)
            if callable(seeder):
                return seeder()

        pkg_path = getattr(glb, 'path', None) or \
            _os.path.dirname(_os.path.abspath(__file__))
        return seed_user_templates(
            _os.path.join(pkg_path, 'templates'), user_templates)

    def OnBrowseDefaultOpenDir(self, evt):
        current = os.path.expanduser(self.defaultOpenDirTC.GetValue().strip().strip('"').strip())
        dlg = wx.DirDialog(
            self, _(u"Choose the default folder for opening files"),
            current if os.path.isdir(current) else "",
            wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST)
        try:
            if dlg.ShowModal() == wx.ID_OK:
                self.defaultOpenDirTC.SetValue(dlg.GetPath())
        finally:
            dlg.Destroy()

    def OnClearDefaultOpenDir(self, evt):
        self.defaultOpenDirTC.SetFocus()
        self.defaultOpenDirTC.SetValue("")

    def OnDefaultOpenDirChanged(self, evt):
        self.defaultOpenDirClearBtn.Enable(bool(self.defaultOpenDirTC.GetValue()))
        evt.Skip()

    def OnOpenTemplatesFolder(self, evt):
        import os as _os
        import sys as _sys
        import subprocess

        path = None
        try:
            path = self._get_templates_dir_to_open()

            if _sys.platform == 'win32':
                # Gestisce correttamente spazi e caratteri non ASCII nel percorso
                # e non lascia processi appesi (a differenza di Popen(['explorer', ...])).
                _os.startfile(path)                    # pylint: disable=no-member
            elif _sys.platform == 'darwin':
                subprocess.Popen(['open', path])
            else:
                # Linux/BSD: xdg-open è lo standard freedesktop; su KDE inoltra
                # a kde-open/Dolphin, su GNOME a Nautilus. Fornito da xdg-utils.
                subprocess.Popen(
                    ['xdg-open', path],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
        except FileNotFoundError:
            # xdg-open (o 'open') non installato: ripiego sul gestore
            # predefinito di wxWidgets.
            if not (path and wx.LaunchDefaultApplication(path)):
                wx.MessageBox(
                    _(u"Cannot open the templates folder:\n%s\n\n"
                      u"On Debian/Ubuntu install the 'xdg-utils' package:\n"
                      u"    sudo apt install xdg-utils") % (path or ''),
                    _("Songpress++"), wx.OK | wx.ICON_ERROR, self)
        except Exception as e:
            wx.MessageBox(str(e), _("Songpress++"), wx.OK | wx.ICON_ERROR, self)
        evt.Skip()

    def OnFontSelected(self, evt):
        f, s = self.GetFont()
        self.editor.SetFont(f, s)
        evt.Skip()

    def GetFont(self):
        face = self.fontCB.GetValue()
        try:
            s = int(self.sizeCB.GetValue())
        except:
            s = 12
        return (face, s)

    def GetLanguage(self):
        return self.langCh.GetClientData(self.langCh.GetSelection())

    def GetNotation(self):
        return self.notationCh.GetClientData(self.notationCh.GetSelection())

    # ------------------------------------------------------------------
    # File associations (Windows e Linux)
    # ------------------------------------------------------------------

    def _GetExePath(self):
        """Restituisce il percorso dell'eseguibile di Songpress++."""
        import sys as _sys
        return _sys.executable

    # ---- Windows ----

    def _GetLaunchCmd(self, exe):
        """Restituisce la stringa comando per aprire un file con Songpress++ (Windows)."""
        import sys as _sys
        import os as _os
        if getattr(_sys, 'frozen', False):
            return '"{}" "%1"'.format(exe)
        pkg_dir  = _os.path.dirname(_os.path.abspath(__file__))
        src_dir  = _os.path.dirname(pkg_dir)
        root_dir = _os.path.dirname(src_dir)
        main_py  = _os.path.join(root_dir, 'main.py')
        if not _os.path.isfile(main_py):
            main_py = _os.path.join(src_dir, 'main.py')
            root_dir = src_dir
        launcher = self._EnsureWinLauncher(root_dir, main_py)
        pythonw = _os.path.join(_os.path.dirname(exe), 'pythonw.exe')
        if not _os.path.isfile(pythonw):
            pythonw = exe
        return '"{}" "{}" "%1"'.format(pythonw, launcher)

    def _EnsureWinLauncher(self, root_dir, main_py):
        """Crea/aggiorna lo script launcher .pyw nella cartella dati dell'app (Windows).

        Usa runpy.run_module invece di exec(open(main_py).read()) perché main.py
        contiene import relativi (from .Globals import glb) che non funzionano
        se il file viene eseguito con exec fuori dal package.
        """
        import os as _os
        launcher_dir = _os.path.join(_os.path.expanduser('~'), 'AppData', 'Local',
                                     'Songpress', 'launcher')
        _os.makedirs(launcher_dir, exist_ok=True)
        launcher_path = _os.path.join(launcher_dir, 'songpress_open.pyw')
        script = (
            'import sys, runpy\n'
            'sys.path.insert(0, {root!r})\n'
            '# sys.argv[1] è il file da aprire, già presente grazie a Windows\n'
            'runpy.run_module("songpress.main", run_name="__main__", alter_sys=True)\n'
        ).format(root=root_dir)
        with open(launcher_path, 'w', encoding='utf-8') as f:
            f.write(script)
        return launcher_path

    def _IsExtAssociated(self, ext, exe):
        """Controlla se l'estensione è associata a Songpress++."""
        import platform as _platform
        if _platform.system() == 'Windows':
            return self._IsExtAssociatedWin(ext)
        elif _platform.system() == 'Linux':
            return self._IsExtAssociatedLinux(ext)
        return False

    # ProgID condiviso — deve corrispondere a quello usato dal NSIS installer
    _WIN_PROG_ID = 'SongpressPlusPlus.ChordPro'
    # ProgID legacy scritti da versioni precedenti (da pulire in fase di associazione)
    _WIN_LEGACY_PROG_IDS = ['Songpress.crd', 'Songpress.pro', 'Songpress.chopro',
                             'Songpress.chordpro', 'Songpress.cho', 'Songpress.tab',
                             'Songpress.ChordPro']

    def _IsExtAssociatedWin(self, ext):
        """Controlla l'associazione in HKCU (Windows).
        Verifica solo che il ProgID punti al nostro — non controlla il percorso exe.
        """
        try:
            import winreg
            prog_id = self._WIN_PROG_ID
            key_path = r'Software\Classes\.{}'.format(ext)
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as k:
                current = winreg.QueryValue(k, '')
            return current == prog_id
        except Exception:
            return False

    def _AssociateExt(self, ext, exe):
        """Associa l'estensione a Songpress++."""
        import platform as _platform
        if _platform.system() == 'Windows':
            self._AssociateExtWin(ext, exe)
        elif _platform.system() == 'Linux':
            self._AssociateExtLinux(ext, exe)

    def _GetWinAppExeName(self):
        """Restituisce il nome exe simbolico usato per Software\\Classes\\Applications\\."""
        import sys as _sys
        import os as _os
        if getattr(_sys, 'frozen', False):
            return _os.path.basename(_sys.executable)
        # In modalità sviluppo usiamo sempre un nome fisso e riconoscibile
        return 'songpress++.exe'

    def _GetWinWrapperCmd(self, exe):
        """In modalità sviluppo crea un wrapper .bat con nome fisso e lo restituisce.
        Win 11 abbina Applications\\<exe> al comando tramite il nome dell'exe nel path.
        """
        import sys as _sys
        import os as _os
        if getattr(_sys, 'frozen', False):
            return '"{}" "%1"'.format(exe)
        # Costruisci il comando reale (pythonw + launcher)
        pkg_dir  = _os.path.dirname(_os.path.abspath(__file__))
        src_dir  = _os.path.dirname(pkg_dir)
        root_dir = _os.path.dirname(src_dir)
        main_py  = _os.path.join(root_dir, 'main.py')
        if not _os.path.isfile(main_py):
            main_py = _os.path.join(src_dir, 'main.py')
            root_dir = src_dir
        launcher = self._EnsureWinLauncher(root_dir, main_py)
        pythonw = _os.path.join(_os.path.dirname(exe), 'pythonw.exe')
        if not _os.path.isfile(pythonw):
            pythonw = exe
        real_cmd = '"{}" "{}" "%1"'.format(pythonw, launcher)
        # Crea un wrapper .bat con nome fisso "songpress++.exe" (come .bat)
        # ma registralo come se fosse l'exe — Win 11 usa il nome nel path del comando
        bat_dir = _os.path.join(_os.path.expanduser('~'), 'AppData', 'Local',
                                'Songpress', 'launcher')
        _os.makedirs(bat_dir, exist_ok=True)
        bat_path = _os.path.join(bat_dir, 'songpress++.bat')
        bat_content = '@echo off\n{}\n'.format(
            real_cmd.replace('%1', '%*')
        )
        with open(bat_path, 'w', encoding='utf-8') as f:
            f.write(bat_content)
        # Il comando registrato nel registro punta al .bat
        return '"{}" "%1"'.format(bat_path)

    def _AssociateExtWin(self, ext, exe):
        """Associa l'estensione a Songpress++ in HKCU (compatibile Win 11)."""
        import winreg
        import os as _os
        prog_id  = self._WIN_PROG_ID
        app_name = self._GetWinAppExeName()          # nome fisso per Applications\
        cmd      = self._GetLaunchCmd(exe)           # comando nel ProgID
        app_cmd  = self._GetWinWrapperCmd(exe)       # comando in Applications\ (con wrapper)
        ico_path = _os.path.normpath(glb.AddPath('img/songpress++.ico'))

        # 0. Pulizia ProgID legacy per questa estensione (da versioni precedenti)
        for legacy_id in self._WIN_LEGACY_PROG_IDS:
            try:
                self._DeleteRegKeyRecursive(winreg.HKEY_CURRENT_USER,
                                            r'Software\Classes\{}'.format(legacy_id))
            except Exception:
                pass
            for owp in [r'Software\Classes\.{}\OpenWithProgids'.format(ext),
                        r'Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.{}\OpenWithProgids'.format(ext)]:
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, owp,
                                        access=winreg.KEY_SET_VALUE) as k:
                        winreg.DeleteValue(k, legacy_id)
                except Exception:
                    pass

        # 1. ProgID: descrizione, DefaultIcon, shell\open (MUIVerb+Icon), command
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r'Software\Classes\{}'.format(prog_id)) as k:
            winreg.SetValue(k, '', winreg.REG_SZ, 'Songpress++ ChordPro file')
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                                  r'Software\Classes\{}\DefaultIcon'.format(prog_id)) as k:
                winreg.SetValue(k, '', winreg.REG_SZ, '{},0'.format(ico_path))
        except Exception:
            pass
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r'Software\Classes\{}\shell\open'.format(prog_id)) as k:
            winreg.SetValueEx(k, 'MUIVerb', 0, winreg.REG_SZ, 'Songpress++')
            winreg.SetValueEx(k, 'Icon', 0, winreg.REG_SZ, ico_path)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r'Software\Classes\{}\shell\open\command'.format(prog_id)) as k:
            winreg.SetValue(k, '', winreg.REG_SZ, cmd)

        # 2. Applications\<app_name>: FriendlyAppName, DefaultIcon, command, SupportedTypes
        #    Questa chiave è ciò che Win 11 usa per mostrare icona+nome in "Apri con"
        app_key = r'Software\Classes\Applications\{}'.format(app_name)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, app_key) as k:
            winreg.SetValueEx(k, 'FriendlyAppName', 0, winreg.REG_SZ, 'Songpress++')
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                                  r'{}\DefaultIcon'.format(app_key)) as k:
                winreg.SetValue(k, '', winreg.REG_SZ, '{},0'.format(ico_path))
        except Exception:
            pass
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r'{}\shell\open\command'.format(app_key)) as k:
            winreg.SetValue(k, '', winreg.REG_SZ, app_cmd)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r'{}\SupportedTypes'.format(app_key)) as k:
            for s_ext in ["crd", "cho", "chordpro", "chopro", "pro", "tab", "sng"]:
                winreg.SetValueEx(k, '.{}'.format(s_ext), 0, winreg.REG_SZ, '')

        # 3. OpenWithList: collega l'app_name all'estensione
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r'Software\Classes\.{}\OpenWithList\{}'.format(ext, app_name)) as k:
            pass

        # 4. Default dell'estensione → nostro ProgID
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r'Software\Classes\.{}'.format(ext)) as k:
            winreg.SetValue(k, '', winreg.REG_SZ, prog_id)

        # 5. OpenWithProgids
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r'Software\Classes\.{}\OpenWithProgids'.format(ext)) as k:
            winreg.SetValueEx(k, prog_id, 0, winreg.REG_NONE, b'')

        # 6. Explorer FileExts OpenWithProgids (Win 10/11)
        try:
            uc_path = r'Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.{}\UserChoice'.format(ext)
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, uc_path,
                                access=winreg.KEY_READ) as k:
                current_prog = winreg.QueryValueEx(k, 'ProgId')[0]
        except Exception:
            current_prog = None
        if current_prog != prog_id:
            try:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                                      r'Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.{}\OpenWithProgids'.format(ext)) as k:
                    winreg.SetValueEx(k, prog_id, 0, winreg.REG_NONE, b'')
            except Exception:
                pass

    def _UnassociateExt(self, ext):
        """Rimuove l'associazione Songpress++."""
        import platform as _platform
        if _platform.system() == 'Windows':
            self._UnassociateExtWin(ext)
        elif _platform.system() == 'Linux':
            self._UnassociateExtLinux(ext)

    def _UnassociateExtWin(self, ext):
        """Rimuove completamente l'associazione Songpress++ per l'estensione in HKCU."""
        import winreg
        prog_id  = self._WIN_PROG_ID
        app_name = self._GetWinAppExeName()

        # 1. Rimuovi il valore default dell'estensione (solo se è il nostro ProgID)
        try:
            key_path = r'Software\Classes\.{}'.format(ext)
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path,
                                access=winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
                current = winreg.QueryValue(k, '')
                if current == prog_id:
                    winreg.DeleteValue(k, '')
        except Exception:
            pass

        # 2. Rimuovi da OpenWithProgids e OpenWithList
        for owp_path in [
            r'Software\Classes\.{}\OpenWithProgids'.format(ext),
            r'Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.{}\OpenWithProgids'.format(ext),
        ]:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, owp_path,
                                    access=winreg.KEY_SET_VALUE) as k:
                    winreg.DeleteValue(k, prog_id)
            except Exception:
                pass
        try:
            self._DeleteRegKeyRecursive(
                winreg.HKEY_CURRENT_USER,
                r'Software\Classes\.{}\OpenWithList\{}'.format(ext, app_name)
            )
        except Exception:
            pass

        # 3. Elimina il ProgID e Applications\<app_name> solo se nessuna altra ext lo usa ancora.
        #    Il ProgID è condiviso: non va rimosso finché almeno un'altra estensione è associata.
        other_exts = [e for e in ["crd", "cho", "chordpro", "chopro", "pro", "tab", "sng"] if e != ext]
        if not any(self._IsExtAssociatedWin(e) for e in other_exts):
            try:
                self._DeleteRegKeyRecursive(
                    winreg.HKEY_CURRENT_USER,
                    r'Software\Classes\{}'.format(prog_id)
                )
            except Exception:
                pass
            try:
                self._DeleteRegKeyRecursive(
                    winreg.HKEY_CURRENT_USER,
                    r'Software\Classes\Applications\{}'.format(app_name)
                )
            except Exception:
                pass

    @staticmethod
    def _DeleteRegKeyRecursive(hive, key_path):
        """Elimina ricorsivamente una chiave di registro e tutte le sue sottochiavi."""
        import winreg
        try:
            with winreg.OpenKey(hive, key_path, access=winreg.KEY_READ) as k:
                subkey_count = winreg.QueryInfoKey(k)[0]
                subkeys = [winreg.EnumKey(k, i) for i in range(subkey_count)]
        except FileNotFoundError:
            return  # già assente
        for subkey in subkeys:
            MyPreferencesDialog._DeleteRegKeyRecursive(
                hive, '{}\\{}'.format(key_path, subkey))
        winreg.DeleteKey(hive, key_path)

    # ---- Linux (XDG) ----

    # MIME type usato per tutti i file ChordPro/CRD
    _LINUX_MIME_TYPE = 'text/x-chordpro'
    # Tutte le estensioni condividono lo stesso MIME type
    _LINUX_MIME_EXTS = ["crd", "cho", "chordpro", "chopro", "pro", "tab", "sng"]

    def _GetLinuxLaunchCmd(self, exe):
        """Restituisce il comando Exec per il file .desktop (Linux)."""
        import sys as _sys
        import os as _os
        if getattr(_sys, 'frozen', False):
            return '{} %f'.format(exe)
        pkg_dir  = _os.path.dirname(_os.path.abspath(__file__))
        src_dir  = _os.path.dirname(pkg_dir)
        root_dir = _os.path.dirname(src_dir)
        main_py  = _os.path.join(root_dir, 'main.py')
        if not _os.path.isfile(main_py):
            main_py = _os.path.join(src_dir, 'main.py')
        return '{} {} %f'.format(exe, main_py)

    def _GetLinuxDesktopPath(self):
        import os as _os
        apps_dir = _os.path.join(_os.path.expanduser('~'), '.local', 'share', 'applications')
        _os.makedirs(apps_dir, exist_ok=True)
        return _os.path.join(apps_dir, 'songpress.desktop')

    def _GetLinuxMimeXmlPath(self):
        import os as _os
        mime_dir = _os.path.join(_os.path.expanduser('~'), '.local', 'share', 'mime', 'packages')
        _os.makedirs(mime_dir, exist_ok=True)
        return _os.path.join(mime_dir, 'songpress-mime.xml')

    def _EnsureLinuxDesktop(self, exe):
        """Crea/aggiorna il file .desktop per Songpress++ (~/.local/share/applications/)."""
        import os as _os
        desktop_path = self._GetLinuxDesktopPath()
        exec_cmd = self._GetLinuxLaunchCmd(exe)
        # Percorso icona: preferisce il .png, fallback al .ico
        ico_path = glb.AddPath('img/songpress++.png')
        if not _os.path.isfile(ico_path):
            ico_path = glb.AddPath('img/songpress++.ico')
        mime_list = ';'.join(
            ['{}+{}'.format(self._LINUX_MIME_TYPE, ext) for ext in self._LINUX_MIME_EXTS]
            + [self._LINUX_MIME_TYPE]
        ) + ';'
        content = (
            '[Desktop Entry]\n'
            'Type=Application\n'
            'Name=Songpress++\n'
            'Comment=ChordPro song editor\n'
            'Exec={exec_cmd}\n'
            'Icon={icon}\n'
            'MimeType={mime}\n'
            'Categories=Audio;Music;\n'
            'Terminal=false\n'
        ).format(exec_cmd=exec_cmd, icon=ico_path, mime=mime_list)
        with open(desktop_path, 'w', encoding='utf-8') as f:
            f.write(content)
        return desktop_path

    def _EnsureLinuxMimeXml(self):
        """Crea/aggiorna il file XML del MIME type personalizzato."""
        xml_path = self._GetLinuxMimeXmlPath()
        # Costruisce i glob per ogni estensione
        globs = '\n    '.join(
            '<glob pattern="*.{}"/>'.format(ext) for ext in self._LINUX_MIME_EXTS
        )
        content = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">\n'
            '  <mime-type type="{mime}">\n'
            '    <comment>ChordPro song file</comment>\n'
            '    <comment xml:lang="it">File canzone ChordPro</comment>\n'
            '    <icon name="songpress"/>\n'
            '    {globs}\n'
            '  </mime-type>\n'
            '</mime-info>\n'
        ).format(mime=self._LINUX_MIME_TYPE, globs=globs)
        with open(xml_path, 'w', encoding='utf-8') as f:
            f.write(content)
        return xml_path

    def _IsExtAssociatedLinux(self, ext):
        """Controlla se l'estensione è associata a Songpress++ via XDG."""
        import subprocess
        try:
            mime = self._LINUX_MIME_TYPE
            result = subprocess.run(
                ['xdg-mime', 'query', 'default', mime],
                capture_output=True, text=True, timeout=5
            )
            return 'songpress' in result.stdout.lower()
        except Exception:
            return False

    def _AssociateExtLinux(self, ext, exe):
        """Associa le estensioni ChordPro a Songpress++ via XDG (Linux).
        Tutte le estensioni condividono lo stesso MIME type, quindi
        questa operazione si esegue una volta sola per tutte.
        """
        import subprocess
        import os as _os
        # 1. Installa il MIME type personalizzato
        xml_path = self._EnsureLinuxMimeXml()
        try:
            subprocess.run(['update-mime-database',
                            _os.path.join(_os.path.expanduser('~'), '.local', 'share', 'mime')],
                           timeout=10)
        except Exception:
            pass
        # 2. Installa il file .desktop
        desktop_path = self._EnsureLinuxDesktop(exe)
        try:
            subprocess.run(['update-desktop-database',
                            _os.path.join(_os.path.expanduser('~'), '.local', 'share', 'applications')],
                           timeout=10)
        except Exception:
            pass
        # 3. Imposta Songpress++ come default per il MIME type
        try:
            subprocess.run(
                ['xdg-mime', 'default', 'songpress.desktop', self._LINUX_MIME_TYPE],
                timeout=10
            )
        except Exception:
            pass

    def _UnassociateExtLinux(self, ext):
        """Rimuove il file .desktop e la registrazione MIME (Linux)."""
        import os as _os
        import subprocess
        # Rimuovi il file .desktop
        desktop_path = self._GetLinuxDesktopPath()
        try:
            if _os.path.isfile(desktop_path):
                _os.remove(desktop_path)
                subprocess.run(['update-desktop-database',
                                _os.path.join(_os.path.expanduser('~'), '.local', 'share', 'applications')],
                               timeout=10)
        except Exception:
            pass
        # Rimuovi il MIME xml
        xml_path = self._GetLinuxMimeXmlPath()
        try:
            if _os.path.isfile(xml_path):
                _os.remove(xml_path)
                subprocess.run(['update-mime-database',
                                _os.path.join(_os.path.expanduser('~'), '.local', 'share', 'mime')],
                               timeout=10)
        except Exception:
            pass

    def OnApplyFileAssoc(self, evt):
        """Applica immediatamente le associazioni file selezionate."""
        import platform as _platform
        exe = self._GetExePath()
        errors = []
        for ext, cb in self._fileAssocCBs.items():
            try:
                if cb.GetValue():
                    self._AssociateExt(ext, exe)
                else:
                    self._UnassociateExt(ext)
            except Exception as e:
                errors.append('.{}: {}'.format(ext, e))
        # Notifica il sistema del cambiamento
        if _platform.system() == 'Windows':
            try:
                import ctypes
                ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
            except Exception:
                pass
        if errors:
            wx.MessageBox(
                _("Some associations could not be changed:\n") + "\n".join(errors),
                _("Songpress++"), wx.OK | wx.ICON_WARNING, self
            )
        else:
            wx.MessageBox(
                _("File associations updated successfully."),
                _("Songpress++"), wx.OK | wx.ICON_INFORMATION, self
            )
        evt.Skip()

    def OnAssociateAll(self, evt):
        """Seleziona tutti i checkbox delle estensioni file."""
        if self._fileAssocAvailable:
            for cb in self._fileAssocCBs.values():
                cb.SetValue(True)
        evt.Skip()

    def OnUnassociateAll(self, evt):
        """Deseleziona tutti i checkbox delle estensioni file."""
        if self._fileAssocAvailable:
            for cb in self._fileAssocCBs.values():
                cb.SetValue(False)
        evt.Skip()

    def OnShowDebugMsgChanged(self, evt):
        """Aggiorna pref.showDebugMsg immediatamente, senza attendere OK."""
        self.pref.showDebugMsg = self.showDebugMsgCB.GetValue()
        evt.Skip()

    def OnCmConfirmDeleteChanged(self, evt):
        """Aggiorna pref.cmConfirmDelete immediatamente, senza attendere OK."""
        self.pref.cmConfirmDelete = self.cmConfirmDelete.GetValue()

    def OnCmShowIconsChanged(self, evt):
        """Aggiorna pref.cmShowIcons immediatamente, senza attendere OK."""
        self.pref.cmShowIcons = self.cmShowIcons.GetValue()
        evt.Skip()

    def OnSymbolValignChanged(self, evt):
        """Aggiornamento in tempo reale dell'abbassamento simbolo.
        Scrive subito il valore in wx.Config (stessa chiave /Rendering/smp_valign_offset_pct
        letta da SongDecorator) e rinfresca l'anteprima, senza attendere l'OK."""
        pct = max(0, min(int(self.symbolValignSpin.GetValue()), 25))
        self.pref.symbolValignPct = pct
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath(self.pref._SMP_VALIGN_CFG_PATH)
                cfg.WriteInt(self.pref._SMP_VALIGN_CFG_KEY, pct)
                cfg.Flush()
            finally:
                cfg.SetPath(old)
        except Exception:
            pass
        # Rinfresca l'anteprima principale col canale disponibile (callback
        # dedicata se fornita dal frame, altrimenti la callback di apply).
        cb = self._on_valign_change or self._on_apply
        if callable(cb):
            try:
                cb()
            except Exception:
                pass
        evt.Skip()

    def OnSymbolOversampleChanged(self, evt):
        """Aggiornamento in tempo reale della qualità del simbolo SMP (solo Linux).
        Scrive subito il valore in wx.Config (stessa chiave /Rendering/smp_oversample
        letta da SongDecorator) e rinfresca l'anteprima, senza attendere l'OK.
        Su Windows/macOS il valore è innocuo: il glifo SMP lì è vettoriale."""
        val = max(1, min(int(self.symbolOversampleSpin.GetValue()), 4))
        self.pref.symbolOversample = val
        try:
            cfg = wx.Config.Get()
            old = cfg.GetPath()
            try:
                cfg.SetPath(self.pref._SMP_OVERSAMPLE_CFG_PATH)
                cfg.WriteInt(self.pref._SMP_OVERSAMPLE_CFG_KEY, val)
                cfg.Flush()
            finally:
                cfg.SetPath(old)
        except Exception:
            pass
        cb = self._on_valign_change or self._on_apply
        if callable(cb):
            try:
                cb()
            except Exception:
                pass
        evt.Skip()

    def OnOk(self, evt):
        # Assign ALL values to pref BEFORE Save() so everything is persisted
        self.pref.editorFace, self.pref.editorSize = self.GetFont()
        l = self.GetLanguage()
        self.pref.locale = l
        self.pref.SetDefaultNotation(self.GetNotation())
        self.pref.autoAdjustSpuriousLines = self.autoRemoveBlankLines.GetValue()
        self.pref.autoAdjustTab2Chordpro = self.autoTab2Chordpro.GetValue()
        self.pref.autoAdjustEasyKey = self.autoAdjustEasyKey.GetValue()
        for k in self.decoSliders:
            self.pref.SetEasyChordsGroup(k, self.decoSliders[k].slider.GetValue())
        self.pref.defaultExtension = self.extension.GetString(self.extension.GetSelection())
        self.pref.titleLineWidth = self.titleLineWidthSpin.GetValue()
        self.pref.verseBoxWidth = self.verseBoxWidthSpin.GetValue()
        self.pref.klavierHighlightHex = self.klavierHexCtrl.GetValue().strip()
        if hasattr(self, 'klavierScaleSpin'):
            self.pref.klavierScalePct = max(50, min(int(self.klavierScaleSpin.GetValue()), 200))
        # Secondo colore per il tasto d'ottava (tastiere a 8 tasti)
        if hasattr(self, 'klavierOctaveCB'):
            _oct_on, _oct_hex = self.GetKlavierOctaveColourValues()
            self.pref.klavierOctaveColourEnabled = _oct_on
            if _oct_hex:
                self.pref.klavierOctaveHex = _oct_hex
        self.pref.decoSliderBarColourHex = self.decoBarHexCtrl.GetValue().strip()
        if hasattr(self, 'fingerNumHexCtrl'):
            self.pref.fingerNumColourHex = self.fingerNumHexCtrl.GetValue().strip()
        if hasattr(self, 'chordFlatSymbol'):
            self.pref.chordFlatStyle = 'symbol' if self.chordFlatSymbol.GetValue() else 'letter'
        if hasattr(self, 'chordSuffixSuper'):
            self.pref.chordSuffixStyle = 'super' if self.chordSuffixSuper.GetValue() else 'full'
            self.pref.chordSupSizePct = max(50, min(int(self.chordSupSizeSpin.GetValue()), 90))
        if hasattr(self, 'chordArrowSizeSpin'):
            self.pref.chordArrowSizePct = max(30, min(int(self.chordArrowSizeSpin.GetValue()), 150))
            self.pref.chordArrowPos = 'beats' if self.chordArrowPosBeats.GetValue() else 'chord'
            for _d in ('Up', 'Down'):
                setattr(self.pref, 'chordArrow%sColourHex' % _d,
                        getattr(self, 'chordArrow%sHexCtrl' % _d).GetValue().strip()
                        if getattr(self, 'chordArrow%sColourCB' % _d).GetValue() else '')
        if hasattr(self, 'tempoIconColourHexCtrl'):
            self.pref.tempoIconColourHex = self.tempoIconColourHexCtrl.GetValue().strip()
        if hasattr(self, 'editorBgHexCtrl'):
            self.pref.editorBgHex = self.editorBgHexCtrl.GetValue().strip()
        if hasattr(self, 'selColourHexCtrl'):
            self.pref.selColourHex = self.selColourHexCtrl.GetValue().strip()
        if hasattr(self, 'caretColourHexCtrl'):
            self.pref.caretColourHex = self.caretColourHexCtrl.GetValue().strip()
        # Colori pallini barra di stato (valori non validi -> default)
        self.pref.statusDotOnHex = self.pref._ValidHex(
            self.statusDotOnHexCtrl.GetValue(), self.pref.STATUS_DOT_ON_DEFAULT)
        self.pref.statusDotOffHex = self.pref._ValidHex(
            self.statusDotOffHexCtrl.GetValue(), self.pref.STATUS_DOT_OFF_DEFAULT)
        # Caption bar colours
        self.pref.captionEditorActiveHex  = self.capEditorHexCtrl.GetValue().strip()
        self.pref.captionPreviewActiveHex = self.capPreviewHexCtrl.GetValue().strip()
        # Syntax colours
        if not hasattr(self.pref, 'syntaxColours') or self.pref.syntaxColours is None:
            self.pref.syntaxColours = {}
        for key in self.syntaxHexCtrls:
            self.pref.syntaxColours[key] = self.syntaxHexCtrls[key].GetValue().strip()
        # Show print preview
        self.pref.showPrintPreview = self.showPrintPreviewCB.GetValue()
        self.pref.savePrintPreviewOptions = self.savePrintPreviewOptionsCB.GetValue()
        # Multi-cursor
        self.pref.multiCursor = self.multiCursorCB.GetValue()
        # Anteprima colore al passaggio del mouse
        self.pref.colourPreview = self.colourPreviewCB.GetValue()
        self.pref.enableSaveOnModified = self.enableSaveOnModifiedCB.GetValue()
        self.pref.integrateChordsOnlyWhenNeeded = self.integrateChordsOnlyWhenNeededCB.GetValue()
        self.pref.pasteChordsOnlyWhenNeeded = self.pasteChordsOnlyWhenNeededCB.GetValue()
        # Salvataggio geometria finestra
        self.pref.saveWindowGeometry = self.saveWindowGeometryCB.GetValue()
        # Sostituzione spazi con '_' nei nomi file salvati
        self.pref.replaceSpacesInFilenames = self.replaceSpacesInFilenamesCB.GetValue()
        # Suggerisci {title:} come nome file in "Salva con nome"
        self.pref.suggestTitleAsFilename = self.suggestTitleAsFilenameCB.GetValue()
        # Cartella predefinita per l'apertura (toglie anche le virgolette di
        # "Copia come percorso" di Windows)
        self.pref.defaultOpenDir = self.defaultOpenDirTC.GetValue().strip().strip('"').strip()
        # Esporta come HTML: includi la favicon
        self.pref.htmlIncludeFavicon = self.htmlIncludeFaviconCB.GetValue()
        # Dimensione icone toolbar
        if self.tbIconSizeXLarge.GetValue():
            self.pref.toolbarIconSize = 'xlarge'
        elif self.tbIconSizeLarge.GetValue():
            self.pref.toolbarIconSize = 'large'
        elif self.tbIconSizeMedium.GetValue():
            self.pref.toolbarIconSize = 'medium'
        else:
            self.pref.toolbarIconSize = 'small'
        # Dimensione icone anteprima di stampa (vale dalla prossima apertura)
        self.pref.printPreviewIconMode = 'toolbar' if self.pvIconSizeToolbar.GetValue() else 'fixed'
        # Icona finestra "Verifica dipendenze"
        if self.depIconImage.GetValue():
            self.pref.depIconMode = 'image'
        else:
            self.pref.depIconMode = 'native'
        # Pulsanti modalita' del Righello a schermo (vale dalla prossima apertura)
        self.pref.rulerModeButtons = 'text' if self.rulerBtnText.GetValue() else 'icons'
        self.pref.rulerOptionsLayout = 'list' if self.rulerOptList.GetValue() else 'inline'
        self.pref.rulerTolerance = max(0, min(255, self.rulerToleranceSpin.GetValue()))
        self.pref.rulerShowTolerance = self.rulerShowToleranceCB.GetValue()
        self.pref.showDebugMsg = self.showDebugMsgCB.GetValue()
        # Intellisense direttive
        self.pref.intellisense = self.intellisenseCB.GetValue()
        self.pref.intellisenseHelp = self.intellisenseHelpCB.GetValue()
        # Single instance
        self.pref.singleInstance = self.singleInstanceCB.GetValue()
        self.pref.showRestartMenuItem = self.showRestartMenuItemCB.GetValue()
        self.pref.showFullPathInTitle = self.showFullPathInTitleCB.GetValue()
        # Opzioni anteprima (tab Songpress)
        self.pref.showPageIndicator = self.showPageIndicatorCB.GetValue()
        self.pref.greyBackground    = self.greyBackgroundCB.GetValue()
        self.pref.debounceRefresh   = self.debounceRefreshCB.GetValue()
        self.pref.dblClickFocus     = self.dblClickFocusCB.GetValue()
        self.pref.previewMinSize    = self.previewMinSizeCB.GetValue()
        self.pref.liveDriverPoll    = self.liveDriverPollCB.GetValue()
        self.pref.askDriverPrinter  = self.askDriverPrinterCB.GetValue()
        self.pref.printPreviewAlwaysOnTop = self.printPreviewAlwaysOnTopCB.GetValue()
        self.pref.metaDisplay = self.metaDisplayCB.GetValue()
        # Stile dei metadati (Save() lo salva e lo applica al Renderer)
        _lh = self.metaLabelHexCtrl.GetValue().strip()
        self.pref.metaLabelColourHex = self.pref._ValidHex(_lh, '#6E6E6E')
        self.pref.metaLabelSizePct = max(50, min(120, int(self.metaLabelSizeSpin.GetValue())))
        self.pref.metaValueBold = self.metaValueBoldCB.GetValue()
        self.pref.metaValueItalic = self.metaValueItalicCB.GetValue()
        self.pref.metaValueFace = self.metaValueFaceCombo.GetValue().strip()
        _vh = self.metaValueHexCtrl.GetValue().strip()
        self.pref.metaValueColourHex = self.pref._ValidHex(_vh, '') if _vh else ''
        self.pref.metaColourMode = 'season' if self.metaColourSeason.GetValue() else 'fixed'
        self.pref.metaSeasonColours = {
            _k: self.pref._ValidHex(
                getattr(self, 'metaSeason_%s_HexCtrl' % _k).GetValue(), _d)
            for _k, _l, _d in self._metaSeasonRows}
        # Viewer guida rapida
        _viewer_keys = ['auto', 'markdown', 'mistune', 'builtin']
        sel = self.guideViewerCh.GetSelection()
        self.pref.guideViewer = _viewer_keys[sel] if 0 <= sel < len(_viewer_keys) else 'auto'
        # Nessun accordo: blocchi da nascondere
        self.pref.hideIntroChord = self.hideIntroChordCB.GetValue()
        self.pref.hideBridge     = self.hideBridgeCB.GetValue()
        self.pref.hideGrid        = self.hideGridCB.GetValue()
        self.pref.hideTempo       = self.hideTempoCB.GetValue()
        self.pref.hideTime        = self.hideTimeCB.GetValue()
        self.pref.hideKeySig      = self.hideKeySigCB.GetValue()
        self.pref.hideRestSymbol  = self.hideRestSymbolCB.GetValue()
        self.pref.hideImage       = self.hideImageCB.GetValue()
        self.pref.hideTransposerImage = self.hideTransposerImageCB.GetValue()
        self.pref.hideFingering   = self.hideFingeringCB.GetValue()
        self.pref.hideTaste       = self.hideTasteCB.GetValue()
        self.pref.hideDefine      = self.hideDefineCB.GetValue()
        # Applica subito sul previewCanvas se disponibile
        if self._previewCanvas is not None:
            self._previewCanvas.SetShowPageIndicator(self.pref.showPageIndicator)
            self._previewCanvas.SetGreyBackground(self.pref.greyBackground)
            self._previewCanvas.SetDebounce(self.pref.debounceRefresh)
            self._previewCanvas.SetDblClickFocus(self.pref.dblClickFocus)
            # Nota: previewMinSize è applicato dal callback _apply_prefs in SongpressFrame
            # tramite _ApplyPreviewMinSize() + _mgr.Update(), che aggiorna sia il pane AUI
            # che il main_panel. Non va gestito qui per evitare incoerenze.
        # Dimensione icone tempo
        if self.tempoIconSize16.GetValue():
            self.pref.tempoIconSize = 16
        elif self.tempoIconSize32.GetValue():
            self.pref.tempoIconSize = 32
        else:
            self.pref.tempoIconSize = 24
        # Modalità visualizzazione griglia accordi
        if self.gridModePlain.GetValue():
            self.pref.gridDisplayMode = 'plain'
        elif self.gridModeTable.GetValue():
            self.pref.gridDisplayMode = 'table'
        else:
            self.pref.gridDisplayMode = 'pipe'
        lbl = self.gridDefaultLabelCtrl.GetValue().strip()
        self.pref.gridDefaultLabel = lbl if lbl else _("Grid")
        self.pref.gridSpaceAsPipe = self.gridSpaceAsPipeCB.GetValue()

        # Simbolo musicale
        self.pref.symbolScaleEnabled = self.symbolScaleCB.GetValue()
        self.pref.symbolFontSize     = self.symbolSizeSpin.GetValue()
        self.pref.symbolInsertVerse  = self.symbolInsertVerseCB.GetValue()
        self.pref.symbolValignPct    = max(0, min(int(self.symbolValignSpin.GetValue()), 25))
        self.pref.symbolOversample   = max(1, min(int(self.symbolOversampleSpin.GetValue()), 4))
        if self.gridSizeDirH.GetValue():
            self.pref.gridSizeDir = 'horizontal'
        elif self.gridSizeDirV.GetValue():
            self.pref.gridSizeDir = 'vertical'
        else:
            self.pref.gridSizeDir = 'both'
        # Beat count ({beats_time})
        self.pref.durationBeatsColourHex = self.durationBeatsHexCtrl.GetValue().strip()
        self.pref.durationBeatsSizePct   = self.durationBeatsSizeSpin.GetValue()
        self.pref.durationBeatsBold      = self.durationBeatsBoldCB.GetValue()
        if self.durationBeatsAlignLeft.GetValue():
            self.pref.durationBeatsAlign = 'left'
        elif self.durationBeatsAlignCenter.GetValue():
            self.pref.durationBeatsAlign = 'center'
        else:
            self.pref.durationBeatsAlign = 'right'
        if self.durationModeNumber.GetValue():
            self.pref.durationBeatsMode = 'number'
        elif self.durationModeDots.GetValue():
            self.pref.durationBeatsMode = 'dots'
        else:
            self.pref.durationBeatsMode = 'both'
        # Context menu visibility — scritti in pref, Save() chiama _SaveContextMenu()
        self.pref.cmUndo         = self.cmUndo.GetValue()
        self.pref.cmRedo         = self.cmRedo.GetValue()
        self.pref.cmCut          = self.cmCut.GetValue()
        self.pref.cmCopy         = self.cmCopy.GetValue()
        self.pref.cmPaste        = self.cmPaste.GetValue()
        self.pref.cmDelete       = self.cmDelete.GetValue()
        self.pref.cmConfirmDelete = self.cmConfirmDelete.GetValue()
        self.pref.cmPasteChords           = self.cmPasteChords.GetValue()
        self.pref.cmPropagateVerseChords  = self.cmPropagateVerseChords.GetValue()
        self.pref.cmPropagateChorusChords = self.cmPropagateChorusChords.GetValue()
        self.pref.cmCopyTextOnly          = self.cmCopyTextOnly.GetValue()
        self.pref.cmEditDirective         = self.cmEditDirective.GetValue()
        self.pref.cmSelectAll    = self.cmSelectAll.GetValue()
        self.pref.cmShowIcons    = self.cmShowIcons.GetValue()
        # Visibilità icone toolbar Inserisci
        for pref_key, cb in self._tb_checkboxes.items():
            setattr(self.pref, pref_key, cb.GetValue())
        # Ricorda l'ultimo tema applicato, per riselezionarlo alla riapertura
        self.pref.syntaxThemeName = self._theme_applied or ''
        self.pref.Save()
        lang = i18n.getLang()
        l = self.GetLanguage()
        if l is not None and l != lang:
            msg = _("Language settings will be applied when you restart Songpress++.")
            # YES = riavvia ora, NO = riavvia più tardi (predefinito con NO_DEFAULT).
            # SetEscapeId(wx.ID_NONE) fa ignorare del tutto la pressione di ESC,
            # così l'utente deve scegliere esplicitamente uno dei due pulsanti.
            # Serve la versione *generica* del dialogo: il MessageDialog nativo
            # (GtkMessageDialog su KDE/GTK) non rispetta SetEscapeId, perché ESC
            # lo gestisce direttamente GTK. GenericMessageDialog è una wx.Dialog
            # vera e propria e onora ID_NONE.
            d = wx.GenericMessageDialog(
                self, msg, _("Songpress++"),
                wx.YES_NO | wx.NO_DEFAULT | wx.ICON_INFORMATION,
            )
            d.SetEscapeId(wx.ID_NONE)
            d.SetYesNoLabels(_("Restart now"), _("Restart later"))
            if d.ShowModal() == wx.ID_YES:
                self._restart_requested = True
        # Se il pin è attivo: applica il callback senza chiudere il dialogo
        if self._pinned:
            if self._on_apply is not None:
                self._on_apply()
        else:
            evt.Skip(True)
        # Riavvio richiesto: chiude il dialogo preferenze (se ancora aperto)
        # SongpressFrame intercetterà il flag e chiamerà OnRestart.
        if self._restart_requested and not self._pinned:
            self.EndModal(wx.ID_OK)

    def OnDecoBarHexChanged(self, evt):
        c = self._hex_to_colour(self.decoBarHexCtrl.GetValue())
        self.decoBarColourSwatch.SetBackgroundColour(c)
        self.decoBarColourSwatch.Refresh()
        # Aggiorna subito tutti gli slider visibili
        self._apply_deco_bar_colour(self.decoBarHexCtrl.GetValue().strip())
        evt.Skip()

    def OnDecoBarPickColour(self, evt):
        current = self._hex_to_colour(self.decoBarHexCtrl.GetValue())
        data = wx.ColourData()
        data.SetColour(current)
        data.SetChooseFull(True)
        self._apply_custom_colours(data, 'customColoursDecoBar')
        dlg = wx.ColourDialog(self, data)
        if dlg.ShowModal() == wx.ID_OK:
            result_data = dlg.GetColourData()
            chosen = result_data.GetColour()
            self._read_custom_colours(result_data, 'customColoursDecoBar')
            self.decoBarHexCtrl.SetValue(self._colour_to_hex(chosen))
            self.decoBarColourSwatch.SetBackgroundColour(chosen)
            self.decoBarColourSwatch.Refresh()
            self._apply_deco_bar_colour(self._colour_to_hex(chosen))
        dlg.Destroy()

    def _apply_deco_bar_colour(self, hex_str):
        """Aggiorna BAR_COLOUR_FULL in MyDecoSlider e ridisegna tutti gli slider."""
        try:
            from . import MyDecoSlider as _mds
            c = self._hex_to_colour(hex_str)
            if c.IsOk():
                _mds.BAR_COLOUR_FULL = c
                for ds in self.decoSliders.values():
                    ds.panel.Refresh()
        except Exception:
            pass

    def _AddExportImportButtons(self):
        """Aggiunge «Esporta…» e «Importa…» nella barra bottoni, dopo il pin."""
        sizer = self.btnPin.GetContainingSizer()
        self.exportPrefsBtn = wx.Button(self, wx.ID_ANY, _(u"Export…"))
        self.importPrefsBtn = wx.Button(self, wx.ID_ANY, _(u"Import…"))
        self.exportPrefsBtn.SetToolTip(_(u"Save all preferences to a file (backup, or to move them to another computer)"))
        self.importPrefsBtn.SetToolTip(_(u"Load preferences from a file created with Export"))
        flags = wx.ALL | wx.ALIGN_CENTER_VERTICAL
        sizer.Insert(1, self.exportPrefsBtn, 0, flags, 4)
        sizer.Insert(2, self.importPrefsBtn, 0, flags, 4)
        self.exportPrefsBtn.Bind(wx.EVT_BUTTON, self.OnExportPrefs)
        self.importPrefsBtn.Bind(wx.EVT_BUTTON, self.OnImportPrefs)
        self.Layout()

    def OnExportPrefs(self, evt):
        dlg = wx.FileDialog(
            self, _(u"Export preferences"), wildcard=_(u"Songpress++ preferences (*.json)|*.json"),
            defaultFile=u"songpress-preferences.json",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT)
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return
            path = dlg.GetPath()
        finally:
            dlg.Destroy()
        if not os.path.splitext(path)[1]:
            path += u".json"
        try:
            n = self.pref.ExportToFile(path)
        except Exception as e:
            wx.MessageBox(_(u"Could not export the preferences:\n%s") % e,
                          _(u"Songpress++"), wx.OK | wx.ICON_ERROR, self)
            return
        wx.MessageBox(
            _(u"%d preferences exported.\n\nOnly saved preferences are included: "
              u"press OK in this window first to include the changes you just made.") % n,
            _(u"Songpress++"), wx.OK | wx.ICON_INFORMATION, self)

    def OnImportPrefs(self, evt):
        dlg = wx.FileDialog(
            self, _(u"Import preferences"), wildcard=_(u"Songpress++ preferences (*.json)|*.json"),
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST)
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return
            path = dlg.GetPath()
        finally:
            dlg.Destroy()
        if wx.MessageBox(
                _(u"Importing will replace your current preferences with those in the file. Continue?"),
                _(u"Songpress++"), wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, self) != wx.YES:
            return
        try:
            n = self.pref.ImportFromFile(path)
        except ValueError as e:
            wx.MessageBox(_(u"Could not import the preferences:\n%s") % e,
                          _(u"Songpress++"), wx.OK | wx.ICON_ERROR, self)
            return
        d = wx.GenericMessageDialog(
            self, _(u"%d preferences imported. Restart Songpress++ to apply them everywhere.") % n,
            _(u"Songpress++"), wx.YES_NO | wx.NO_DEFAULT | wx.ICON_INFORMATION)
        d.SetEscapeId(wx.ID_NONE)
        d.SetYesNoLabels(_(u"Restart now"), _(u"Restart later"))
        if d.ShowModal() == wx.ID_YES:
            self._restart_requested = True
        d.Destroy()
        # Il dialogo mostra ancora i vecchi valori: chiuderlo senza passare da
        # OnOk, che li riscriverebbe sopra quelli importati.
        self.EndModal(wx.ID_OK)

    def OnPin(self, evt):
        """Toggling del pin button: mantiene il dialogo aperto dopo OK."""
        self._pinned = not self._pinned
        set_pin_state(self.btnPin, self._pinned)
