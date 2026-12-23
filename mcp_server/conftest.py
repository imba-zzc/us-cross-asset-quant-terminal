"""Keep the optional suite out of repository-wide backend-only runs."""

from importlib.util import find_spec

if find_spec("quant_terminal_mcp") is None:
    collect_ignore = ["tests"]
