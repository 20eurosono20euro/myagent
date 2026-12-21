"""Sandbox dei processi per i tool di esecuzione (A-03, docs/03-security.md §6).

Adapter OS: **bubblewrap** (`bwrap`) su Linux. La sandbox:

- isola tutti i namespace (`--unshare-all`: niente rete, PID/IPC/UTS separati) e
  termina con il processo (`--die-with-parent`, `--new-session`);
- ambiente vuoto (`--clearenv`) con solo `PATH`, `HOME` (root progetto) e
  `LANG`;
- filesystem minimo: solo directory di sistema in **sola lettura**
  (`/usr`, `/bin`, `/sbin`, `/lib*`, `/etc`, `/opt` se esistono), `/proc`,
  `/dev`, `/tmp` tmpfs e la **root del progetto in scrittura**; niente home
  dell'utente né altri path fuori dal progetto;
- con `read_only=True` (modalità `read-only`) la root del progetto è montata
  in **sola lettura** (`--ro-bind`) e anche `/tmp` viene rimontato in sola
  lettura (`--remount-ro`): nessuna scrittura nel filesystem visibile;
- se `bwrap` non è disponibile o la probe fallisce → `available=False`
  (fail-safe: la policy in Autonoma non auto-consente R2 e resta `ask`).

La sandbox non è una garanzia di sicurezza assoluta: è una difesa in profondità
locale; i comandi ammessi restano soggetti ad allowlist e approvazione.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

SYSTEM_READONLY_DIRS = ("/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/libx32", "/etc", "/opt")
SANDBOX_PATH = "/usr/local/bin:/usr/bin:/bin"


class BubblewrapSandbox:
    kind = "bwrap"

    def __init__(
        self,
        *,
        bwrap_path: str = "bwrap",
        enabled: bool = True,
        probe_timeout: float = 5.0,
        which: Any = shutil.which,
        probe: Any = None,
    ) -> None:
        self.bwrap_path_setting = bwrap_path
        self.enabled = enabled
        self.probe_timeout = probe_timeout
        self._which = which
        self._probe = probe
        self._resolved = False
        self._available = False
        self._reason: str | None = None
        self.binary: str | None = None

    # ------------------------------------------------------------------ probe
    def _run_probe(self) -> tuple[bool, str | None]:
        if not self.enabled:
            return False, "sandbox disabilitata (sandbox_mode=disabled)"
        if self._probe is not None:
            try:
                ok = bool(self._probe())
            except Exception:
                ok = False
            return (True, None) if ok else (False, "probe fallita")
        binary = self._which(self.bwrap_path_setting)
        if not binary:
            return False, "bwrap non installato"
        self.binary = binary
        probe_cmd = [binary, "--unshare-all", "--die-with-parent", "--ro-bind", "/", "/"]
        true_bin = self._which("true") or "/bin/true"
        probe_cmd.append(true_bin)
        try:
            completed = subprocess.run(
                probe_cmd,
                capture_output=True,
                text=True,
                timeout=self.probe_timeout,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return False, "probe di bwrap non eseguibile"
        if completed.returncode != 0:
            return False, "bwrap non utilizzabile in questo ambiente (namespace non permessi)"
        return True, None

    def refresh(self) -> None:
        available, reason = self._run_probe()
        self._available = available
        self._reason = reason
        self._resolved = True

    @property
    def available(self) -> bool:
        if not self._resolved:
            self.refresh()
        return self._available

    @property
    def reason(self) -> str | None:
        if not self._resolved:
            self.refresh()
        return self._reason

    # ------------------------------------------------------------------ comando
    def build_command(self, argv: list[str], root: Path, *, read_only: bool = False) -> list[str]:
        """Ritorna il comando bwrap che esegue `argv` dentro la sandbox.

        Con `read_only=False` (default, retrocompatibile) la root del progetto è
        in scrittura (`--bind`) e `/tmp` è un tmpfs scrivibile. Con
        `read_only=True` la root è in sola lettura (`--ro-bind`) e `/tmp` viene
        rimontato in sola lettura (`--remount-ro /tmp`, verificato su bwrap
        0.12): il comando non può scrivere né nel progetto né in `/tmp`.
        """

        binary = self.binary or self._which(self.bwrap_path_setting) or self.bwrap_path_setting
        resolved_root = root.resolve()
        args: list[str] = [binary, "--die-with-parent", "--unshare-all", "--new-session", "--clearenv"]
        for directory in SYSTEM_READONLY_DIRS:
            if os.path.exists(directory):
                try:
                    source = os.path.realpath(directory)
                except OSError:
                    source = directory
                args += ["--ro-bind", source, directory]
        args += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
        # Ricrea le directory antenate della root (es. /home/utente o /tmp/pytest-…)
        # dopo il tmpfs /tmp, così la bind della root ha il mountpoint.
        ancestors: list[str] = []
        for parent in resolved_root.parents:
            if str(parent) == "/":
                break
            ancestors.append(str(parent))
        for ancestor in reversed(ancestors):
            if ancestor in SYSTEM_READONLY_DIRS:
                continue
            args += ["--dir", ancestor]
        if read_only:
            args += ["--ro-bind", str(resolved_root), str(resolved_root)]
            # --remount-ro va dopo la creazione dei mountpoint (anche se la root
            # è sotto /tmp) e prima di --chdir; lascia leggibile /tmp ma non
            # scrivibile.
            args += ["--remount-ro", "/tmp"]
        else:
            args += ["--bind", str(resolved_root), str(resolved_root)]
        args += ["--chdir", str(resolved_root)]
        args += [
            "--setenv",
            "PATH",
            SANDBOX_PATH,
            "--setenv",
            "HOME",
            str(resolved_root),
            "--setenv",
            "LANG",
            "C.UTF-8",
        ]
        args += ["--", *argv]
        return args


def build_sandbox(settings: Any) -> BubblewrapSandbox:
    """Costruisce l'adapter sandbox secondo le impostazioni (auto/disabilitata)."""

    mode = str(getattr(settings, "sandbox_mode", "auto") or "auto")
    bwrap_path = str(getattr(settings, "sandbox_bwrap_path", "bwrap") or "bwrap")
    return BubblewrapSandbox(bwrap_path=bwrap_path, enabled=(mode != "disabled"))


__all__ = ["SYSTEM_READONLY_DIRS", "BubblewrapSandbox", "build_sandbox"]
