"""Do not bootstrap the optional test environment during backend-only collection."""

from importlib.util import find_spec

if find_spec("quant_terminal_mcp") is not None:
    from isolated_backend import anyio_backend, db, history, readonly, terminal  # noqa: F401
