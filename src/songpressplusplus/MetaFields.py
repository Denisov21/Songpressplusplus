#!/usr/bin/env python3
# -*- coding: utf-8 -*-
###############################################################
# Name:        MetaFields.py
# Author:      Denisov21
# Created:     2026
# Copyright:   © 2026 Denisov21
# License:     GNU GPL v2
###############################################################

"""
MetaFields.py — {meta: campo valore} metadata fields (liturgical use)
=====================================================================

Single source of truth for the metadata fields and their known values.
Shared by SongpressFrame.py (Metadata dialog, song info, preview/print) and
CreaIndice.py (split the index by metadata): to add a field or a value, edit
ONLY this file.
"""

import wx

# Same translation hook used across Songpress++ (see SongpressFrame.py).
_ = wx.GetTranslation

# Fields also accepted in the direct form {liturgical_season: ...}
_META_DIRECT = (u"liturgical_season", u"mass_moment")

# ── Metadati {meta: campo valore} (uso liturgico) ────────────────────────────
# Nel codice tutto e' in inglese; nel file del brano si scrivono nome del campo
# e valore nella lingua dell'interfaccia (es. {meta: tempo_liturgico Avvento}
# con interfaccia italiana, {meta: liturgical_season Advent} in inglese).
# In lettura sono riconosciuti sia l'inglese sia la lingua corrente, piu' i
# vecchi nomi italiani (tempo_liturgico, momento, note).
def _meta_fields():
    """[(id inglese, id tradotto, etichetta tradotta, [(valore inglese, tradotto)])]"""
    return [
        (u"liturgical_season", _("liturgical_season"), _("Liturgical season"), [
            (u"Advent", _("Advent")), (u"Christmas", _("Christmas")),
            (u"Lent", _("Lent")), (u"Easter Triduum", _("Easter Triduum")),
            (u"Easter", _("Easter")), (u"Ordinary Time", _("Ordinary Time")),
            (u"Marian", _("Marian")), (u"All year", _("All year")),
        ]),
        (u"mass_moment", _("mass_moment"), _("Mass moment"), [
            (u"Entrance", _("Entrance")),
            (u"Penitential act", _("Penitential act")),
            (u"Psalm", _("Psalm")), (u"Alleluia", _("Alleluia")),
            (u"Offertory", _("Offertory")), (u"Sanctus", _("Sanctus")),
            (u"Lamb of God", _("Lamb of God")),
            (u"Communion", _("Communion")),
            (u"Thanksgiving", _("Thanksgiving")),
            (u"Recessional", _("Recessional")),
        ]),
        (u"notes", _("notes"), _("Notes"), []),
    ]

_META_LEGACY = {u"tempo_liturgico": u"liturgical_season",
                u"momento": u"mass_moment", u"note": u"notes"}


def _meta_key_names(canon):
    """Tutti i nomi con cui il campo `canon` puo' comparire nel file."""
    names = [canon]
    for k, ident, label, vals in _meta_fields():
        if k == canon and ident not in names:
            names.append(ident)
    for old, new in _META_LEGACY.items():
        if new == canon and old not in names:
            names.append(old)
    return names


def _meta_canonical_key(name):
    name = u"_".join((name or u"").strip().split())
    low = name.lower()
    for k, ident, label, vals in _meta_fields():
        if low in (k, ident.lower()):
            return k
    return _META_LEGACY.get(low, name)


def _meta_label(name):
    """Etichetta tradotta di un campo (campo libero: nome con spazi)."""
    key = _meta_canonical_key(name)
    for k, ident, label, vals in _meta_fields():
        if k == key:
            return label
    label = key.replace(u"_", u" ")
    return label[:1].upper() + label[1:]


def _meta_value_tr(val):
    """Mostra i valori nella lingua corrente: quelli inglesi noti vengono
    tradotti, gli altri (gia' tradotti o liberi) restano come scritti."""
    canon = {}
    for k, ident, label, vals in _meta_fields():
        for c, t in vals:
            canon[c] = t
    parts = [p.strip() for p in (val or u"").split(u",")]
    return u", ".join(canon.get(p, p) for p in parts if p)
