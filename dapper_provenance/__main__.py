"""Run one of DAPPER's command-line scripts from an installed release.

    dapper-provenance version                                  # 0.3.4
    dapper-provenance root                                     # the folder that holds schema/, identity/, ...
    dapper-provenance manifest                                 # the release and the SHA-256 of each file
    dapper-provenance dapper_identity verify-vectors           # identity/dapper_identity.py verify-vectors
    dapper-provenance migrate old.yaml --from 0.3.3 -o new.yaml
    dapper-provenance lint_provenance --self-test              # needs the "lint" extra

A script is named by its file name without `.py`, and takes the arguments it takes in a checkout
(`uv run identity/dapper_identity.py verify-vectors`). `python -m dapper_provenance ...` is the same command.
"""
from __future__ import annotations

import json
import runpy
import sys

from . import MODULE_FOLDERS, __version__, manifest, root


def scripts() -> dict:
    return {path.stem: path for folder in MODULE_FOLDERS for path in sorted((root() / folder).glob("*.py"))}


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    available = scripts()
    if not args or args[0] in ("-h", "--help"):
        print(__doc__.strip() + "\n\nScripts: " + ", ".join(sorted(available)))
        return 0 if args else 2
    command, rest = args[0], args[1:]
    if command == "version":
        print(__version__)
        return 0
    if command == "root":
        print(root())
        return 0
    if command == "manifest":
        print(json.dumps(manifest(), indent=2))
        return 0
    if command not in available:
        print(f"dapper-provenance: no script {command!r}. Scripts: " + ", ".join(sorted(available)), file=sys.stderr)
        return 2
    path = available[command]
    argv_before, path_before = sys.argv, list(sys.path)
    sys.argv = [str(path), *rest]
    # The script runs as it does in a checkout: as __main__, with its own folder first on sys.path.
    sys.path.insert(0, str(path.parent))
    try:
        runpy.run_path(str(path), run_name="__main__")
    except SystemExit as stop:
        code = stop.code
        if code is None or isinstance(code, int):
            return code or 0
        print(code, file=sys.stderr)
        return 1
    finally:
        sys.argv, sys.path[:] = argv_before, path_before
    return 0


if __name__ == "__main__":
    sys.exit(main())
