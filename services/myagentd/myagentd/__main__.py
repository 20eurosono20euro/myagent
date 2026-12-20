"""Permette `python -m myagentd ...`."""

from __future__ import annotations

from myagentd.cli.main import main

if __name__ == "__main__":
    raise SystemExit(main())
