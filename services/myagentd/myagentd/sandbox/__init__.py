"""Adapter sandbox: bubblewrap (Linux) con fallback fail-safe."""

from __future__ import annotations

from myagentd.sandbox.bwrap import SYSTEM_READONLY_DIRS, BubblewrapSandbox, build_sandbox

__all__ = ["SYSTEM_READONLY_DIRS", "BubblewrapSandbox", "build_sandbox"]
