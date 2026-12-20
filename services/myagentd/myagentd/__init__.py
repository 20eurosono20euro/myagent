"""mYagent local-first daemon (`myagentd`).

Modulo Python del backend: API, persistenza SQLite, vault dei segreti,
provider pool, runtime agentico. Vedi README.md del modulo e
`docs/02-architecture.md` §4.
"""

from myagentd.core.version import API_VERSION, APP_NAME, DAEMON_NAME, VERSION

__all__ = ["API_VERSION", "APP_NAME", "DAEMON_NAME", "VERSION", "__version__"]
__version__ = VERSION
