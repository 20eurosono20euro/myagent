"""Checkpoint del workspace e rewind (CKPT-01..03): store ombra locale.

Distinto dal checkpoint di run (resume/approvazioni). I contenuti dei file sono
salvati in uno store content-addressed sotto `data_dir/workspace_checkpoints/`
(0700) con blob 0600; mai commit/stash nel repository Git dell'utente.
"""

from __future__ import annotations

from myagentd.checkpoints.service import (
    REWIND_ALLOWED_STATUSES,
    WorkspaceCheckpointService,
)
from myagentd.checkpoints.store import (
    DEFAULT_EXCLUDED_DIRS,
    DEFAULT_EXCLUDED_PATTERNS,
    ScannedFile,
    ScanResult,
    ShadowStore,
    safe_restore_path,
    scan_workspace,
)

__all__ = [
    "DEFAULT_EXCLUDED_DIRS",
    "DEFAULT_EXCLUDED_PATTERNS",
    "REWIND_ALLOWED_STATUSES",
    "ScanResult",
    "ScannedFile",
    "ShadowStore",
    "WorkspaceCheckpointService",
    "safe_restore_path",
    "scan_workspace",
]
