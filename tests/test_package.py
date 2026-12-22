"""DAPPER as an installable package (pyproject.toml, dapper/).

An application pins a release (`dapper-model @ git+https://github.com/broadinstitute/dapper@<tag>`) instead
of vendoring a copy. The wheel ships the repository's folders as they are, under the package, because DAPPER's
modules find the schema and each other by their place in the repository. These tests check the package from the
checkout and the contents of a built wheel; .github/workflows/test.yml also installs the wheel and runs it from
outside the checkout, which no test here can show.
"""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from conftest import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT))

import dapper  # noqa: E402
from dapper.__main__ import main, scripts  # noqa: E402

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    tomllib = None

PYPROJECT = REPO_ROOT / "pyproject.toml"
# What the claims repository and REVEAL copy into their vendor folders today (their VENDOR.json): the package
# must hold all of it, at the same relative paths. attribution.yaml and provenance.yaml hold what core.yaml held
# until 0.3.5; dapper.yaml imports both, so an application that loads the schema needs them beside it.
VENDORED = ["schema/dapper.yaml", "schema/core.yaml", "schema/attribution.yaml", "schema/provenance.yaml",
            "schema/claims.yaml", "identity/dapper_identity.py",
            "identity/test_vectors.json", "converter/migrate.py", "lint/lint_provenance.py", "lint/profiles.yaml",
            "tools/scientific_claims.py", "tools/citation_metadata.py", "tools/document_prefixes.py",
            "citations/citation-record.schema.json"]


def schema_version() -> str:
    return re.search(r"(?m)^version:\s*(\S+)", (REPO_ROOT / "schema" / "dapper.yaml").read_text()).group(1)


def package_version() -> str:
    """The version as the build writes it in the wheel's file name. A pre-release is normalised: the schema's
    0.3.5-a1 is 0.3.5a1 there, while dapper.__version__ stays the schema's spelling."""
    from packaging.version import Version

    return str(Version(schema_version()))


def test_in_a_checkout_the_root_is_the_repository():
    assert dapper.root() == REPO_ROOT
    assert dapper.__version__ == schema_version()
    for folder in dapper.FOLDERS:
        assert (dapper.root() / folder).is_dir(), folder


def test_a_module_is_loaded_once_under_its_own_name():
    """DAPPER's modules import each other by bare name; `load` must hand back that same module, not a second copy
    whose classes (Refusal, the lint findings) would not match."""
    import dapper_identity
    import migrate
    assert dapper.load("dapper_identity") is dapper_identity
    assert dapper.load("migrate") is migrate
    assert dapper.load("migrate").current_version() == dapper.__version__
    assert dapper.load("scientific_claims") is sys.modules["scientific_claims"]


def test_a_missing_or_shadowed_module_is_refused(monkeypatch, tmp_path):
    with pytest.raises(ModuleNotFoundError, match="no module 'nonesuch'"):
        dapper.load("nonesuch")
    other = tmp_path / "migrate.py"
    other.write_text("STEPS = {}\n")
    import importlib.util
    spec = importlib.util.spec_from_file_location("migrate", other)
    stranger = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "migrate", stranger)
    with pytest.raises(ImportError, match="already imported from"):
        dapper.load("migrate")


def test_the_manifest_names_the_release_and_hashes_its_files():
    manifest = dapper.manifest()
    assert manifest["version"] == schema_version() and manifest["repository"] == "broadinstitute/dapper"
    for path in VENDORED:
        assert manifest["files"][path] == hashlib.sha256((REPO_ROOT / path).read_bytes()).hexdigest(), path
    assert not any("__pycache__" in path or path.endswith(".pyc") for path in manifest["files"])


def test_the_command_runs_a_script_as_a_checkout_does(capsys):
    assert main(["version"]) == 0 and capsys.readouterr().out.strip() == schema_version()
    assert main(["root"]) == 0 and capsys.readouterr().out.strip() == str(REPO_ROOT)
    assert {"dapper_identity", "migrate", "lint_provenance", "mint"} <= set(scripts())
    assert main(["dapper_identity", "verify-vectors"]) == 0
    assert "vector" in capsys.readouterr().out.lower()
    assert main(["nonesuch"]) == 2 and "no script 'nonesuch'" in capsys.readouterr().err


def declared(script: Path) -> list[str]:
    """The dependencies a script declares for `uv run` (its PEP 723 block)."""
    block = re.search(r"(?m)^# /// script\n((?:#.*\n)+?)# ///", script.read_text())
    listed = re.search(r"dependencies = \[(.*?)\]", block.group(1) if block else "", re.S)
    return re.findall(r'"([^"]+)"', listed.group(1)) if listed else []


def name_of(requirement: str) -> str:
    return re.split(r"[\[<>=!~; ]", requirement, maxsplit=1)[0].lower().replace("_", "-")


@pytest.mark.skipif(tomllib is None, reason="tomllib needs Python 3.11")
def test_the_package_declares_what_its_scripts_need():
    """Each script names its own dependencies for `uv run`. Installed, the package's metadata must name them too,
    or `dapper.load` fails in an environment that passed its install."""
    project = tomllib.loads(PYPROJECT.read_text())["project"]
    core = {name_of(r) for r in project["dependencies"]}
    extras = {name_of(r) for group, reqs in project["optional-dependencies"].items() if group != "all" for r in reqs}
    # tools/build_docs.py builds the documentation site from docs/, which only a checkout has.
    checkout_only = {"build_docs"}
    for stem, path in scripts().items():
        needs = {name_of(r) for r in declared(path)}
        missing = needs - core - extras
        if stem not in checkout_only:
            assert not missing, f"{path.relative_to(REPO_ROOT)} needs {sorted(missing)}: add them to pyproject.toml"
    # What every application loads must not need an extra.
    for stem in ("dapper_identity", "migrate", "scientific_claims", "document_prefixes"):
        assert {name_of(r) for r in declared(scripts()[stem])} <= core, stem


@pytest.mark.skipif(tomllib is None, reason="tomllib needs Python 3.11")
def test_the_wheel_ships_every_folder_the_package_reads():
    wheel = tomllib.loads(PYPROJECT.read_text())["tool"]["hatch"]["build"]["targets"]["wheel"]
    assert wheel["force-include"] == {folder: f"dapper/{folder}" for folder in dapper.FOLDERS}


@pytest.fixture(scope="module")
def wheel(tmp_path_factory) -> zipfile.ZipFile:
    uv = shutil.which("uv")
    if not uv:
        pytest.skip("uv is not installed")
    out = tmp_path_factory.mktemp("dist")
    done = subprocess.run([uv, "build", "--wheel", "--out-dir", str(out), str(REPO_ROOT)],
                          capture_output=True, text=True)
    if done.returncode != 0 and re.search(r"(?i)network|connect|dns|resolve host|offline|timed? ?out", done.stderr):
        pytest.skip("the build backend could not be downloaded (offline)")
    assert done.returncode == 0, done.stdout + done.stderr
    built = list(out.glob("*.whl"))
    assert len(built) == 1, built
    return zipfile.ZipFile(built[0])


def test_a_built_wheel_holds_the_release_laid_out_as_the_repository(wheel):
    names = set(wheel.namelist())
    assert Path(wheel.filename).name.startswith(f"dapper_model-{package_version()}-")
    for path in VENDORED:
        inside = f"dapper/{path}"
        assert inside in names, f"{path} is not in the wheel"
        assert wheel.read(inside) == (REPO_ROOT / path).read_bytes(), f"{path} differs from the repository's"
    for module in (REPO_ROOT / "schema").glob("*.yaml"):  # dapper.yaml imports every module
        assert f"dapper/schema/{module.name}" in names, module.name
    assert "dapper/__init__.py" in names and "dapper/__main__.py" in names
    stray = [n for n in names if "__pycache__" in n or n.endswith(".pyc") or n.endswith(".DS_Store")]
    assert not stray, stray
    metadata = wheel.read(next(n for n in names if n.endswith(".dist-info/METADATA"))).decode()
    # The build normalises the file name; the metadata carries either spelling, depending on the backend's release.
    assert "Name: dapper-model\n" in metadata
    assert any(f"Version: {v}\n" in metadata for v in (schema_version(), package_version())), metadata[:200]
    entry = wheel.read(next(n for n in names if n.endswith(".dist-info/entry_points.txt"))).decode()
    assert "dapper = dapper.__main__:main" in entry
