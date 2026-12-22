"""Backup e ripristino del backend (B-11).

Modulo pubblico: `BackupService` (stato/job/CLI) e il formato artefatto in
`archive`. Nessun segreto è mai restituito o loggato.
"""

from myagentd.backup.archive import BackupError
from myagentd.backup.service import BackupService

__all__ = ["BackupError", "BackupService"]
