"""The release rules of docs/guides/releasing.md, checked for every release at once.

test_migrate.py tests what each converter step does. This file checks that the steps together make sense, so a
store that applies them in order (the claims repository does, for everything it holds) cannot fail on a gap:

- `STEPS` is one unbroken chain that ends at this checkout's version, so raising `version:` without adding a
  step fails here;
- every release a step starts from has fixtures, copied unchanged from that release, in
  `tests/fixtures/dapper-<version>/`;
- every fixture of every earlier release runs through all the steps after it without a refusal (given the
  inputs its folder's `_inputs.yaml` names, such as DISMECH pages a 0.2.1 record never stored), keeps every
  original record in its id map, verifies, and fits this release's schema (every key a slot of its class, every
  required slot present);
- a converted document is final: migrating it again from this release changes nothing.

Everything is parametrized over `STEPS` and the fixture folders, so a new step is covered the moment it is added.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from conftest import FIXTURES, REPO_ROOT
from dapper_identity import DOC_GROUPS
from migrate import STEPS, Refusal, current_version, migrate

CURRENT = current_version()


def chain() -> list[str]:
    """The releases STEPS leads through, oldest first, ending at the version a step reaches last."""
    targets = {to for to, _ in STEPS.values()}
    starts = [v for v in STEPS if v not in targets]
    assert len(starts) == 1, f"STEPS must be one chain with one oldest release, not {sorted(starts)}"
    order, version = [starts[0]], starts[0]
    while version in STEPS:
        version = STEPS[version][0]
        assert version not in order, f"STEPS loops back to {version}"
        order.append(version)
    return order


def fixture_files(version: str) -> list[Path]:
    return sorted(p for p in (FIXTURES / f"dapper-{version}").glob("*.yaml") if not p.name.startswith("_"))


def inputs(version: str, path: Path) -> dict:
    """migrate()'s keyword arguments for a fixture, from its folder's _inputs.yaml."""
    spec = FIXTURES / f"dapper-{version}" / "_inputs.yaml"
    return (yaml.safe_load(spec.read_text()) or {}).get(path.stem, {}) if spec.exists() else {}


CASES = [(v, p) for v in STEPS for p in fixture_files(v)]


def records(doc: dict):
    for group, cls in DOC_GROUPS.items():
        for r in doc.get(group) or []:
            if isinstance(r, dict):
                yield group, cls, r


# --- the chain ----------------------------------------------------------------------------------------------------

def test_the_steps_form_one_chain_to_this_release():
    order = chain()
    assert order[-1] == CURRENT, (
        f"schema/dapper.yaml is {CURRENT}, but the steps end at {order[-1]}: a release must add a step from "
        f"{order[-1]} to {CURRENT} to STEPS in converter/migrate.py, even one that changes nothing "
        "(docs/guides/releasing.md)")
    assert set(order[:-1]) == set(STEPS), f"steps outside the chain: {sorted(set(STEPS) - set(order))}"


def test_every_schema_module_declares_this_release():
    versions = {}
    for module in sorted((REPO_ROOT / "schema").glob("*.yaml")):
        line = next((l for l in module.read_text().splitlines() if l.startswith("version:")), None)
        if line is not None:
            versions[module.name] = line.split(":", 1)[1].strip()
    assert versions and set(versions.values()) == {CURRENT}, versions


@pytest.mark.parametrize("version", sorted(STEPS))
def test_every_release_a_step_starts_from_has_fixtures(version):
    files = fixture_files(version)
    assert files, (f"no fixtures for DAPPER {version}: copy documents unchanged from the {version} tag into "
                   f"tests/fixtures/dapper-{version}/ (docs/guides/releasing.md)")
    for path in files:
        assert any(True for _ in records(yaml.safe_load(path.read_text()) or {})), f"{path.name} has no records"


def test_there_are_fixtures_to_migrate():
    """Guard: an empty parametrization passes silently."""
    assert CASES


# --- every fixture through every later step -----------------------------------------------------------------------

@pytest.fixture(scope="module")
def migrated():
    cache = {}

    def run(version, path):
        if (version, path) not in cache:
            cache[version, path] = migrate(yaml.safe_load(path.read_text()), version, **inputs(version, path))
        return cache[version, path]
    return run


@pytest.mark.parametrize("version,path", CASES, ids=lambda x: x if isinstance(x, str) else x.stem)
def test_every_fixture_migrates_to_this_release_without_errors(version, path, migrated):
    original = yaml.safe_load(path.read_text())
    try:
        doc, ids, _ = migrated(version, path)
    except Refusal as exc:
        pytest.fail(f"{version} {path.name} refused on its way to {CURRENT}: " + "; ".join(exc.args[0][:10]))
    old_ids = {r["id"] for _, _, r in records(original) if "id" in r}
    new_ids = {r["id"] for _, _, r in records(doc) if "id" in r}
    assert old_ids <= set(ids), f"records missing from the id map: {sorted(old_ids - set(ids))[:5]}"
    assert {ids[i] for i in old_ids} <= new_ids, "an id map entry points at no record of the converted document"


@pytest.mark.parametrize("version,path", CASES, ids=lambda x: x if isinstance(x, str) else x.stem)
def test_every_migrated_record_fits_this_release(version, path, migrated, sv):
    doc, _, _ = migrated(version, path)
    problems = []
    for group, cls, r in records(doc):
        slots = {s.name: s for s in sv.class_induced_slots(cls)}
        problems += [f"{group} {r.get('id')}: {cls} has no slot {k!r}" for k in r if k not in slots and k != "id"]
        problems += [f"{group} {r.get('id')}: {cls} requires {name!r}" for name, s in slots.items()
                     if s.required and name != "id" and r.get(name) in (None, [], "")]
    assert not problems, "\n".join(problems[:20])


@pytest.mark.parametrize("version,path", CASES, ids=lambda x: x if isinstance(x, str) else x.stem)
def test_a_migrated_document_is_final(version, path, migrated):
    doc, _, _ = migrated(version, path)
    again, ids, notes = migrate(doc, CURRENT)
    assert all(old == new for old, new in ids.items()), "migrating a current document changed ids"
    assert not notes and again == doc
