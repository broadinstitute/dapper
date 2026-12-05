#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "openpyxl"]
# ///
"""Write and check ValueLocators for values in data files: a cell of a CSV, TSV or workbook, or a line of a log.

    uv run tools/locate_in_data.py FILE --cell C12 [--sheet NAME] [--delimiter tab] [--part 1.59] [--occurrence N]
    uv run tools/locate_in_data.py FILE --line 120 [--part 0.83]
    uv run tools/locate_in_data.py FILE --derive SUM --cell B2 --cell B5 [--sheet NAME]   (--cell D9=1.59: part of a cell)
    uv run tools/locate_in_data.py FILE --derive MEAN --range B2:B31 [--sheet NAME]
    uv run tools/locate_in_data.py FILE --derive PERCENTAGE --derived urn:draft:der-sum=1851868 --cell C2   (in order)
    uv run tools/locate_in_data.py --verify DOC.yaml --root DIR

A file whose bytes are its text (.csv, .tsv, .txt, .log, ...) is located by a byte span, which can be the
number itself inside a cell or a line: '1.59' in '1.59 (1.53-1.65)'. The span is written with a `selector` in
the fragment syntax Web Annotation names for the media type: RFC 7111 'cell=ROW,COL' for CSV, and for TSV by
analogy (counted from 1, the header line being row 1) and RFC 5147 'line=N-1,N' for a line of text (RFC 5147 counts the
boundaries between lines from 0, so 'line=119,120' is line 120).

A workbook (.xlsx) is zipped, so it is located by `sheet` and `cell` in A1 notation, and by `text_start` and
`text_end` when the value is part of the cell's text. A cell's text is what the workbook stores: a string as
stored, a number in its shortest round-trip form ('0.888', not the '88.8%' the sheet displays), a formula's
stored result.

--part picks the value out of the cell or line; it must occur there once, or give --occurrence (from 1).
The first form prints the locator fields as YAML, to be given an `id` and a `file` and added to a document.

--derive computes a number from several values (a ValueDerivation): the cells given by --cell, in order, then
the non-empty cells of each --range block (A1 notation, 'B2:B31'). It prints the operation, a locator for each
--cell (each to be given an `id` and a `file`, and listed as `operands`), the ranges with how many values each
held, and the result. Operations: SUM, MEAN, MEDIAN, COUNT, MINIMUM, MAXIMUM, DIFFERENCE (first minus second),
RATIO (first / second), PRODUCT, PERCENTAGE (100 x first / second).

--verify reads every ValueLocator of DOC.yaml that gives a byte span or a cell, finds its File's bytes under
--root (by the File's filename, or its location relative to --root), checks the File's sha256 when it has one,
and checks that the bytes or the cell hold value_text. Exit 1 when any does not.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

import yaml

TEXT_SUFFIXES = {".csv": ",", ".tsv": "\t", ".tab": "\t"}
WORKBOOK_SUFFIXES = {".xlsx", ".xlsm"}
A1 = re.compile(r"([A-Z]{1,3})([1-9][0-9]*)")
OPERATIONS = ("SUM", "MEAN", "MEDIAN", "COUNT", "MINIMUM", "MAXIMUM", "DIFFERENCE", "RATIO", "PRODUCT", "PERCENTAGE")
MEDIA = {".csv": "text/csv", ".tsv": "text/tab-separated-values", ".tab": "text/tab-separated-values"}


def a1_to_row_col(cell: str) -> tuple[int, int]:
    """'C12' -> (12, 3): the row and column counted from 1."""
    m = A1.fullmatch(cell or "")
    if not m:
        raise ValueError(f"cell {cell!r} is not in A1 notation (column letters, then the row from 1)")
    col = 0
    for ch in m.group(1):
        col = col * 26 + ord(ch) - 64
    return int(m.group(2)), col


def row_col_to_a1(row: int, col: int) -> str:
    letters = ""
    while col:
        col, rem = divmod(col - 1, 26)
        letters = chr(65 + rem) + letters
    return f"{letters}{row}"


def cell_text(value) -> str | None:
    """A workbook cell's stored value as text: shortest round-trip form for numbers."""
    if value is None:
        return None
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return repr(value) if isinstance(value, float) else str(value)


def text_fields(data: bytes, delimiter: str) -> list[list[tuple[int, int]]]:
    """Byte spans of every field of a CSV or TSV file, row by row; a quoted field's span excludes its quotes.
    Doubled quotes inside a quoted field are kept in the span (a value containing them cannot be one span)."""
    rows, row, i, n = [], [], 0, len(data)
    d, q = delimiter.encode(), b'"'
    start = 0
    while i <= n:
        if i < n and data[i:i + 1] == q and i == start:
            j = i + 1
            while j < n:
                if data[j:j + 1] == q:
                    if data[j + 1:j + 2] == q:
                        j += 2
                        continue
                    break
                j += 1
            row.append((i + 1, j))
            i = j + 1
            if data[i:i + 1] == b"\r":
                i += 1
            if i >= n or data[i:i + 1] == b"\n":
                rows.append(row)
                row = []
            i += 1
            start = i
            continue
        if i == n or data[i:i + 1] in (d, b"\n"):
            end = i - 1 if i > start and data[i - 1:i] == b"\r" else i
            if not (i == n and start == n and not row):
                row.append((start, end))
            if i == n or data[i:i + 1] == b"\n":
                if row:
                    rows.append(row)
                row = []
            i += 1
            start = i
            continue
        i += 1
    return rows


def line_span(data: bytes, line: int) -> tuple[int, int]:
    """Byte span of line `line` (from 1), without its line ending."""
    starts = [0] + [m.end() for m in re.finditer(rb"\n", data)]
    if not 1 <= line <= len(starts) or (line == len(starts) and starts[-1] == len(data)):
        raise ValueError(f"the file has no line {line}")
    a = starts[line - 1]
    b = starts[line] - 1 if line < len(starts) else len(data)
    if b > a and data[b - 1:b] == b"\r":
        b -= 1
    return a, b


def pick(text: str, part: str | None, occurrence: int | None) -> tuple[int, int]:
    """Code-point span of `part` in `text` (all of it when no part)."""
    if not part:
        return 0, len(text)
    hits = [m.start() for m in re.finditer(re.escape(part), text)]
    if not hits:
        raise ValueError(f"{part!r} is not in {text!r}")
    if occurrence is None and len(hits) > 1:
        raise ValueError(f"{part!r} occurs {len(hits)} times in {text!r}; give --occurrence")
    k = (occurrence or 1) - 1
    if not 0 <= k < len(hits):
        raise ValueError(f"{part!r} has no occurrence {occurrence} in {text!r}")
    return hits[k], hits[k] + len(part)


def read_cell(path: Path, sheet: str, cell: str) -> str | None:
    import openpyxl
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if sheet not in book.sheetnames:
        raise ValueError(f"no sheet {sheet!r} (sheets: {', '.join(book.sheetnames[:12])})")
    row, col = a1_to_row_col(cell)
    for r in book[sheet].iter_rows(min_row=row, max_row=row, min_col=col, max_col=col, values_only=True):
        return cell_text(r[0])
    return None


def locate(path: Path, *, cell: str | None = None, sheet: str | None = None, line: int | None = None,
           part: str | None = None, occurrence: int | None = None, delimiter: str | None = None) -> dict:
    """The fields of a ValueLocator for one value of a data file (no id, no file). A text file other than .csv
    and .tsv is read as a table only when its delimiter is given."""
    suffix = path.suffix.lower()
    if suffix in WORKBOOK_SUFFIXES:
        if not cell or not sheet or line:
            raise ValueError("a workbook value is located by --sheet and --cell")
        text = read_cell(path, sheet, cell)
        if text is None:
            raise ValueError(f"{sheet}!{cell} is empty")
        a, b = pick(text, part, occurrence)
        out = {"value_text": text[a:b], "sheet": sheet, "cell": cell}
        if (a, b) != (0, len(text)):
            out.update(text_start=a, text_end=b)
        return out
    data = path.read_bytes()
    if cell:
        delimiter = delimiter or TEXT_SUFFIXES.get(suffix)
        if not delimiter:
            raise ValueError(f"cells of a {suffix} file are read only with --delimiter; or give --line")
        row, col = a1_to_row_col(cell)
        rows = text_fields(data, delimiter)
        if row > len(rows) or col > len(rows[row - 1]):
            raise ValueError(f"the file has no cell {cell}")
        a, b = rows[row - 1][col - 1]
        selector = f"cell={row},{col}"
        media = "text/csv" if delimiter == "," else "text/tab-separated-values" if delimiter == "\t" else "text/plain"
    elif line:
        a, b = line_span(data, line)
        selector, media = f"line={line - 1},{line}", "text/plain"
    else:
        raise ValueError("give --cell or --line")
    text = data[a:b].decode("utf-8")
    s, e = pick(text, part, occurrence)
    start = a + len(text[:s].encode("utf-8"))
    value = text[s:e]
    return {"value_text": value, "byte_start": start, "byte_length": len(value.encode("utf-8")),
            "selector": selector, "media_type": media}


def check(locator: dict, path: Path) -> str | None:
    """None when the file holds the locator's value where it says; otherwise what was found."""
    want = locator.get("value_text")
    if locator.get("byte_start") is not None:
        data = path.read_bytes()
        a = locator["byte_start"]
        got = data[a:a + locator.get("byte_length", 0)].decode("utf-8", errors="replace")
        return None if got == want else f"bytes {a}..{a + locator.get('byte_length', 0)} hold {got!r}"
    if locator.get("cell") is not None:
        text = read_cell(path, locator.get("sheet"), locator["cell"])
        if text is None:
            return f"{locator.get('sheet')}!{locator['cell']} is empty"
        if locator.get("text_start") is not None:
            text = text[locator["text_start"]:locator.get("text_end")]
        return None if text == want else f"{locator.get('sheet')}!{locator['cell']} holds {text!r}"
    return "the locator gives neither a byte span nor a cell"


def number_of(text: str) -> float:
    """A cell's or span's text as a number: thousands separators, a Unicode minus and a trailing % are allowed."""
    try:
        return float(str(text).replace(",", "").replace("\u2212", "-").strip().rstrip("%").strip())
    except ValueError:
        raise ValueError(f"{text!r} is not a number") from None


def read_range(path: Path, cell_range: str, *, sheet: str | None = None, delimiter: str | None = None) -> list[str]:
    """The non-empty cells of a block, row by row, as text (a workbook's stored values in shortest form)."""
    first, _, last = cell_range.partition(":")
    (r1, c1), (r2, c2) = a1_to_row_col(first), a1_to_row_col(last)
    if r2 < r1 or c2 < c1:
        raise ValueError(f"range {cell_range!r} must run from its top-left to its bottom-right cell")
    if path.suffix.lower() in WORKBOOK_SUFFIXES:
        import openpyxl
        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        if sheet not in book.sheetnames:
            raise ValueError(f"no sheet {sheet!r} (sheets: {', '.join(book.sheetnames[:12])})")
        out = []
        for row in book[sheet].iter_rows(min_row=r1, max_row=r2, min_col=c1, max_col=c2, values_only=True):
            out += [t for t in (cell_text(v) for v in row) if t not in (None, "")]
        return out
    delimiter = delimiter or TEXT_SUFFIXES.get(path.suffix.lower())
    if not delimiter:
        raise ValueError(f"cells of a {path.suffix} file are read only with --delimiter")
    data = path.read_bytes()
    rows = text_fields(data, delimiter)
    out = []
    for r in range(r1, min(r2, len(rows)) + 1):
        for c in range(c1, min(c2, len(rows[r - 1])) + 1):
            a, b = rows[r - 1][c - 1]
            text = data[a:b].decode("utf-8")
            if text.strip():
                out.append(text)
    return out


def compute(operation: str, texts: list[str]) -> float:
    """The number an operation gives over values read as text."""
    if operation not in OPERATIONS:
        raise ValueError(f"operation must be one of {', '.join(OPERATIONS)}")
    if operation == "COUNT":
        return float(len(texts))
    values = [number_of(t) for t in texts]
    if not values:
        raise ValueError("no values to compute from")
    if operation in ("DIFFERENCE", "RATIO", "PERCENTAGE"):
        if len(values) != 2:
            raise ValueError(f"{operation} takes exactly two values, in order; got {len(values)}")
        a, b = values
        if operation == "DIFFERENCE":
            return a - b
        if b == 0:
            raise ValueError(f"{operation} divides by zero")
        return a / b if operation == "RATIO" else 100 * a / b
    if operation == "SUM":
        return sum(values)
    if operation == "PRODUCT":
        out = 1.0
        for v in values:
            out *= v
        return out
    if operation == "MEAN":
        return sum(values) / len(values)
    if operation == "MEDIAN":
        v, n = sorted(values), len(values)
        return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2
    return min(values) if operation == "MINIMUM" else max(values)


def derive(path: Path, operation: str, *, cells: list[str] = (), ranges: list[str] = (), sheet: str | None = None,
           delimiter: str | None = None) -> dict:
    """A ValueDerivation's fields for a number computed from cells of one file: a locator for each cell (no id,
    no file), each range with its count of values, and the result. A cell given as "derived:ID=RESULT" is an
    operand computed by another derivation: its id is listed in its place."""
    inputs, texts = [], []
    for c in cells:
        if c.startswith("derived:"):
            ident, _, result = c[len("derived:"):].partition("=")
            if not ident or not result:
                raise ValueError(f"--derived takes ID=RESULT, not {c[len('derived:'):]!r}")
            inputs.append(ident)
            texts.append(result)
            continue
        # "D9=1.59": the operand is that part of the cell's text ("1.59 (1.53-1.65)"), as --part gives it
        found = locate(path, cell=c.partition("=")[0], part=c.partition("=")[2] or None, sheet=sheet,
                       delimiter=delimiter)
        inputs.append(found)
        texts.append(found["value_text"])
    blocks = []
    for r in ranges:
        found = read_range(path, r, sheet=sheet, delimiter=delimiter)
        block = {"cell_range": r, "value_count": len(found)}
        if path.suffix.lower() in WORKBOOK_SUFFIXES:
            block = {"sheet": sheet, **block}
        else:
            (r1, c1), (r2, c2) = (a1_to_row_col(x) for x in r.split(":"))
            block["selector"] = f"cell={r1},{c1}-{r2},{c2}"
            used = delimiter or TEXT_SUFFIXES.get(path.suffix.lower())
            if used not in (",", "\t"):
                raise ValueError("a range of a text table is recorded only for commas or tabs")
            block["media_type"] = "text/csv" if used == "," else "text/tab-separated-values"
        blocks.append(block)
        texts += found
    out = {"operation": operation, "operands": inputs, "ranges": blocks, "result": compute(operation, texts)}
    return {k: v for k, v in out.items() if v != []}


def check_derivation(derivation: dict, locators: dict, path_of, derivations: dict | None = None,
                     _seen: tuple = ()) -> tuple[float | None, str | None]:
    """Recompute a ValueDerivation from its files. `locators` maps locator ids to records, `derivations` the ids
    of other ValueDerivations an operand may name (each is recomputed first); `path_of(file_id)` gives the bytes'
    path. Returns (the result, None), or (None, what is wrong)."""
    derivations = derivations or {}
    texts = []
    for lid in derivation.get("operands") or []:
        if lid in derivations:
            if lid in _seen or lid == derivation.get("id"):
                return None, f"operand {lid} names a derivation that depends on this one"
            inner, problem = check_derivation(derivations[lid], locators, path_of, derivations,
                                              _seen + (derivation.get("id"),))
            if problem:
                return None, f"operand {lid}: {problem}"
            texts.append(repr(inner))
            continue
        loc = locators.get(lid)
        if loc is None:
            return None, f"operand {lid!r} is neither a ValueLocator nor a ValueDerivation"
        path = path_of(loc.get("file"))
        if path is None:
            return None, f"operand {lid}: the file {loc.get('file')!r} is not under sources/"
        problem = check(loc, path)
        if problem:
            return None, f"operand {lid}: {problem}, not {loc.get('value_text')!r}"
        texts.append(loc["value_text"])
    for block in derivation.get("ranges") or []:
        path = path_of(block.get("file"))
        if path is None:
            return None, f"range {block.get('cell_range')}: the file {block.get('file')!r} is not under sources/"
        try:
            delimiter = {"text/csv": ",", "text/tab-separated-values": "\t"}.get(block.get("media_type"))
            found = read_range(path, block["cell_range"], sheet=block.get("sheet"), delimiter=delimiter)
        except (ValueError, KeyError) as exc:
            return None, f"range {block.get('cell_range')}: {exc}"
        if block.get("value_count") is not None and block["value_count"] != len(found):
            return None, f"range {block['cell_range']} holds {len(found)} values, not {block['value_count']}"
        texts += found
    try:
        result = compute(derivation.get("operation"), texts)
    except ValueError as exc:
        return None, str(exc)
    given = derivation.get("result")
    if given is not None and abs(result - float(given)) > 1e-9 * max(1.0, abs(result)):
        return None, f"the operation gives {result!r}, not the recorded result {given!r}"
    return result, None


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(document: Path, root: Path) -> int:
    doc = yaml.safe_load(document.read_text())
    files = {f["id"]: f for f in doc.get("files") or [] if isinstance(f, dict) and f.get("id")}
    bad = checked = 0
    for loc in doc.get("value_locators") or []:
        if loc.get("byte_start") is None and loc.get("cell") is None:
            continue  # a paged-document locator: tools/locate_in_pdf.py --verify
        f = files.get(loc.get("file")) or {}
        candidates = [root / str(f.get(k)) for k in ("location", "filename") if f.get(k)]
        path = next((c for c in candidates if c.is_file()), None)
        if path is None:
            print(f"{loc.get('id')}: the bytes of {loc.get('file')} are not under {root}")
            bad += 1
            continue
        if f.get("sha256") and sha256_of(path) != f["sha256"]:
            print(f"{loc.get('id')}: {path} is not the File's bytes (sha256 differs)")
            bad += 1
            continue
        problem = check(loc, path)
        checked += 1
        if problem:
            print(f"{loc.get('id')}: {problem}, not {loc.get('value_text')!r}")
            bad += 1
    print(f"{checked} locator(s) checked, {bad} problem(s)")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("file", type=Path, nargs="?")
    ap.add_argument("--cell", action="append", default=[],
                    help="A1 reference, e.g. C12 (repeat with --derive; C12=1.59 takes that part of the cell)")
    ap.add_argument("--derived", action="append", dest="cell", type=lambda v: "derived:" + v, metavar="ID=RESULT",
                    help="with --derive, an operand computed by another derivation: its id and result")
    ap.add_argument("--range", action="append", default=[], dest="ranges", help="A1 block for --derive, e.g. B2:B31")
    ap.add_argument("--derive", choices=OPERATIONS, help="compute a number from the cells and ranges given")
    ap.add_argument("--sheet", help="worksheet name, for a workbook")
    ap.add_argument("--line", type=int, help="line number, from 1")
    ap.add_argument("--part", help="the value, when it is part of the cell or line")
    ap.add_argument("--occurrence", type=int)
    ap.add_argument("--delimiter", help="field delimiter of a text table that is not .csv or .tsv ('tab' for a tab)")
    ap.add_argument("--verify", type=Path, metavar="DOC.yaml")
    ap.add_argument("--root", type=Path, default=Path("."))
    args = ap.parse_args()
    if args.verify:
        return verify(args.verify, args.root)
    only_derived = args.derive and args.cell and not args.ranges and all(c.startswith("derived:") for c in args.cell)
    if not args.file and not only_derived:
        ap.error("give FILE, or --verify DOC.yaml")
    try:
        delimiter = "\t" if args.delimiter == "tab" else args.delimiter
        if args.derive:
            if args.part:
                raise ValueError("with --derive, give the part with each cell: --cell D9=1.59")
            out = derive(args.file, args.derive, cells=args.cell, ranges=args.ranges, sheet=args.sheet,
                         delimiter=delimiter)
        else:
            if len(args.cell) > 1 or args.ranges or any(c.startswith("derived:") for c in args.cell):
                raise ValueError("several cells, a range or a derived operand are read only with --derive")
            out = locate(args.file, cell=args.cell[0] if args.cell else None, sheet=args.sheet, line=args.line,
                         part=args.part, occurrence=args.occurrence, delimiter=delimiter)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(yaml.safe_dump(out, sort_keys=False, allow_unicode=True), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
