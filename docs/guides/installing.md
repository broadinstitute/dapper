# Depending on DAPPER by version

An application that validates, mints or converts DAPPER records needs DAPPER's schema, its identity module and its
converter at one release. Until 0.3.4 the only way to have them was to copy the files into the application
(`vendor/dapper/`) and copy them again for each release. From 0.3.4 DAPPER is an installable Python package, so an
application names the release it uses in its dependencies.

## Install a release

The package is installed from the release's tag on GitHub, under the name `dapper-model`. In code it is
`dapper`: `import dapper`, and a `dapper` command.

It is not on PyPI. The install name is not plain `dapper` because that name on PyPI is an unrelated package,
and a dependency written without the git URL would install that one; `dapper-model` without the URL is not
found, which is the safer mistake. Both packages provide a module named `dapper`, so one environment cannot
hold both.

In a project's `pyproject.toml` (or a line of `requirements.txt`):

```toml
dependencies = [
    "dapper-model @ git+https://github.com/broadinstitute/dapper@0.3.5-a2",
]
```

Or from the command line:

```bash
uv add "dapper-model @ git+https://github.com/broadinstitute/dapper@0.3.5-a2"
pip install "dapper-model @ git+https://github.com/broadinstitute/dapper@0.3.5-a2"
```

Use `git+ssh://git@github.com/broadinstitute/dapper.git@0.3.5-a2` where the machine signs in to GitHub with an SSH
key. The build needs `git` (a Docker image that installs dependencies needs it too). Moving to a new release is
changing the tag.

The package needs `pyyaml`, `rdflib`, `linkml-runtime` and `ruamel.yaml`. Three extras add what some scripts
need:

| Extra | For | Adds |
|---|---|---|
| `lint` | `lint/lint_provenance.py` | `linkml` |
| `citations` | `tools/citation_metadata.py` | `jsonschema` |
| `locate` | `tools/locate_in_pdf.py`, `tools/locate_in_data.py` | `pdfplumber`, `openpyxl` |

Ask for one as `dapper-model[lint] @ git+https://…@0.3.5-a2`, or for all three with `[all]`.

## What is installed

The package holds the repository's folders as they are, laid out the same way: `schema/`, `identity/`,
`converter/`, `lint/`, `tools/`, `citations/`, `examples/` and `portal/` (the paper viewer, which
`dapper paper_site` writes out as a static site). DAPPER's modules are standalone scripts that find
the schema and each other by their place in the repository, so the layout is kept and no file is changed.
`root()` is the folder that holds them:

```python
import dapper

dapper.__version__                          # "0.3.5-a2", read from schema/dapper.yaml (pip lists a pre-release as 0.3.5a2)
dapper.root()                               # the folder holding schema/, identity/, converter/, lint/, tools/
dapper.root() / "schema" / "dapper.yaml"

identity = dapper.load("dapper_identity")   # identity/dapper_identity.py
view = identity.load_schema(identity.SCHEMA_PATH)
identity.compute_id(node, "Claim", view)

converter = dapper.load("migrate")          # converter/migrate.py
document, ids, notes = converter.migrate(old_document, "0.3.3")

dapper.manifest()                           # {"version": "0.3.5-a2", "files": {"schema/dapper.yaml": "<sha256>", …}}
```

`load` takes a module's file name without `.py`. It loads each module once, under the name DAPPER's own modules
import it by, from this release's file. If a module of that name is already imported from somewhere else (an
application's own `migrate`, a vendored copy still on `sys.path`), it refuses and says where from: two copies of
one module do not agree about the classes they define.

The same scripts run from the command line, with the arguments they take in a checkout:

```bash
dapper version
dapper root
dapper dapper_identity verify-vectors
dapper migrate old.yaml --from 0.3.3 -o new.yaml --id-map ids.json
dapper lint_provenance --self-test        # needs the lint extra
```

In a checkout, `import dapper` works too (with the repository on `sys.path`, or `pip install -e .`),
and `root()` is the repository.

## Replace a vendored copy

| With a vendored copy | With the package |
|---|---|
| `ROOT / "vendor" / "dapper"` | `dapper.root()` |
| `sys.path.insert(0, str(VENDOR / "identity"))` then `import dapper_identity` | `dapper.load("dapper_identity")` |
| loading `vendor/dapper/converter/migrate.py` by its path | `dapper.load("migrate")` |
| the version read from `vendor/dapper/schema/dapper.yaml` | `dapper.__version__` |
| `VENDOR.json`: the tag, the commit and each file's SHA-256 | the tag is in the dependency (and the lock file records the commit); `dapper.manifest()` gives the version and each file's SHA-256 |
| a script that copies the files of a tag into `vendor/` | change the tag in the dependency |
| `COPY vendor/dapper …` in a Dockerfile | nothing: it is installed with the other dependencies |

The files are the same bytes as the tag's, at the same relative paths, so code that reads
`<vendor>/lint/profiles.yaml` or `<vendor>/citations/citation-record.schema.json` reads them under `root()`.

## Several releases side by side

One Python environment holds one release of a package. An application that also loads earlier releases as code,
to recognise what each minted (the claims repository keeps them in `vendor/dapper-archive/<version>/`), cannot
get them all from its dependencies. The package replaces the *current* copy; the archive stays a set of folders.

- **Releases before 0.3.4** cannot be installed: they have no `pyproject.toml`. Keep the copies you have.
- **From 0.3.4**, a release can be put in an archive folder without copying files by hand:

  ```bash
  uv pip install --no-deps --target vendor/dapper-archive/0.3.4 \
    "dapper-model @ git+https://github.com/broadinstitute/dapper@0.3.4"
  ```

  The release is then under `vendor/dapper-archive/0.3.4/dapper/`, with `schema/`, `identity/` and
  `converter/` inside it as in a vendored copy. Load its modules by path and under their own names, as an archive
  is loaded today; do not put the folder on `sys.path`, or `import dapper` may find it in place of the
  installed release.

## What is not in the package

The agent skills (`skills/`), the guides and the tests are not installed. The paper skills still need a checkout
of the same release, found through `DAPPER_HOME` or the skill's own link (`docs/guides/paper-skills.md` in the
repository). The portal is installed: `dapper paper_site <WORKSPACE> --out <SITE>` writes a paper's viewer as a
static site ([the viewer](locating.md#the-viewer)), and `dapper.root() / "portal" / "paper.html"` is the viewer
as one file.

## For a release

The package's version is the `version:` of `schema/dapper.yaml`; nothing else is raised for it. The test workflow
builds the wheel, installs it into a clean environment and, from outside the checkout, replays the identity
vectors, runs the linter's self-test and loads the converter, so a release whose wheel is missing a file fails
before it is tagged. `pyproject.toml` lists the folders the wheel ships: a new folder that a module reads must be
added there and to `FOLDERS` in `dapper/__init__.py`.
