"""Impostazioni applicative del workspace (sezione 10 del contratto).

`GET/PATCH /api/v1/settings` (solo listener admin) persistono le quattro
sezioni ``general``/``policy``/``notifications``/``telemetry`` nella tabella
esistente ``app_settings`` (una riga con chiave ``settings``; nessuna nuova
migrazione). La versione è monotona e l'ETag forte è ``"<version>"``.
"""

from __future__ import annotations

from myagentd.settings.service import SECTION_NAMES, SETTINGS_KEY, SettingsService

__all__ = ["SECTION_NAMES", "SETTINGS_KEY", "SettingsService"]
