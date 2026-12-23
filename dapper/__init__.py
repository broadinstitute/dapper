"""DAPPER as an installed package: one release's schema, identity module, converter and linter.

An application that used to vendor a copy of DAPPER installs a release instead and asks this package where it is:

    import dapper

    dapper.__version__                       # "0.3.5-a3", read from schema/dapper.yaml
    dapper.root()                            # the folder that holds schema/, identity/, converter/, lint/, tools/
    dapper.root() / "schema" / "dapper.yaml"
    identity = dapper.load("dapper_identity")
    view = identity.load_schema(identity.SCHEMA_PATH)

`root()` holds the same folders as the DAPPER repository, laid out the same way, because DAPPER's modules are
standalone scripts that find the schema and each other by their place in it. Installed from a wheel, `root()` is
this package's own folder; in a checkout (or an editable install), it is the repository.

One environment holds one release. An application that also needs earlier releases side by side (to recognise
what they minted) keeps those as it does now; docs/guides/installing.md says how.
"""
from __future__ import annotations

import hashlib
import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

__all__ = ["__version__", "root", "load", "manifest", "FOLDERS", "MODULE_FOLDERS"]

_HERE = Path(__file__).resolve().parent

# Every folder the package ships (pyproject.toml lists the same ones), and the ones whose modules import each
# other by bare name (`from dapper_identity import ...`).
FOLDERS = ("schema", "identity", "converter", "lint", "tools", "citations", "examples", "portal")
MODULE_FOLDERS = ("identity", "converter", "lint", "tools")


def root() -> Path:
    """The folder that holds DAPPER's schema/, identity/, converter/, lint/, tools/, citations/, examples/ and
    portal/."""
    for candidate in (_HERE, _HERE.parent):  # a wheel ships them inside the package; a checkout has them beside it
        if (candidate / "schema" / "dapper.yaml").is_file():
            return candidate
    raise FileNotFoundError(f"DAPPER's schema is neither in {_HERE} nor beside it: the installation is incomplete")


def _version() -> str:
    found = re.search(r"(?m)^version:\s*(\S+)", (root() / "schema" / "dapper.yaml").read_text())
    if not found:
        raise ValueError("schema/dapper.yaml states no version")
    return found.group(1)


__version__ = _version()


def load(name: str) -> ModuleType:
    """One of DAPPER's modules, by its file name without `.py`: `dapper_identity`, `migrate`, `lint_provenance`,
    `scientific_claims`, `document_prefixes`, `citation_metadata`, `mint` and the rest of identity/, converter/,
    lint/ and tools/.

    DAPPER's modules import each other by bare name, so each is loaded once under that name, from this release's
    file. If another module of the same name is already imported from elsewhere (an application's own `migrate`,
    a vendored copy), this refuses: two copies of one module disagree about every class they define.
    """
    base = root()
    path = next((base / folder / f"{name}.py" for folder in MODULE_FOLDERS
                 if (base / folder / f"{name}.py").is_file()), None)
    if path is None:
        raise ModuleNotFoundError(f"DAPPER {__version__} has no module {name!r} in " + ", ".join(MODULE_FOLDERS))
    for folder in MODULE_FOLDERS:
        entry = str(base / folder)
        if entry not in sys.path:
            sys.path.append(entry)
    module = sys.modules.get(name)
    if module is not None:
        origin = getattr(module, "__file__", None)
        if origin is None or Path(origin).resolve() != path.resolve():
            raise ImportError(f"a module named {name!r} is already imported from {origin}, not from DAPPER "
                              f"{__version__} at {path}. Import DAPPER's first, or rename the other.")
        return module
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def manifest() -> dict:
    """What this installation holds: the release, and the SHA-256 of every file under `root()`'s DAPPER folders.

    It is what an application recorded in its vendoring record (VENDOR.json): enough to say which DAPPER minted
    an id, and to notice an installation that was edited.
    """
    base = root()
    files = {}
    for folder in FOLDERS:
        for path in sorted((base / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                files[path.relative_to(base).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"repository": "broadinstitute/dapper", "version": __version__, "files": files}
