from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import __version__
from .anonymize import anonymize_file
from .core import cleanup, detect, extract, registry, unpack
from .writers import write_items

_TEXT_SUFFIXES = {".json", ".jsonl", ".js", ".txt", ".md", ".csv", ".html", ".xml", ".yaml", ".yml"}


def _cmd_list(args: argparse.Namespace) -> int:
    reg = registry()
    if args.json:
        print(json.dumps({name: {"description": cls.description} for name, cls in reg.items()}, indent=2))
        return 0
    width = max(len(name) for name in reg) if reg else 0
    print(f"{len(reg)} extractors available:\n")
    for name, cls in reg.items():
        print(f"  {name.ljust(width)}  {cls.description}")
    print("\nAdd yours: docs/ADD_EXTRACTOR.md")
    return 0


def _cmd_detect(args: argparse.Namespace) -> int:
    path = Path(args.path)
    root, tmp = unpack(path)
    try:
        matches = detect(root)
    finally:
        cleanup(tmp)
    if not matches:
        print(f"No extractor recognises {path}.")
        return 1
    for det in matches:
        rel = det.root.relative_to(root) if det.root != root else Path(".")
        print(f"{det.extractor.name}\t{rel}\t{det.extractor.description}")
    return 0


def _cmd_convert(args: argparse.Namespace) -> int:
    path = Path(args.path)
    outdir = Path(args.output)
    reg = registry()
    chosen = None
    if args.extractor:
        if args.extractor not in reg:
            print(f"Unknown extractor {args.extractor!r}. See `unexport list`.", file=sys.stderr)
            return 2
        chosen = reg[args.extractor]

    root, tmp = unpack(path)
    try:
        items = list(extract(root, chosen))
    finally:
        cleanup(tmp)

    if not items:
        print("Nothing to convert: no items were produced.", file=sys.stderr)
        return 1

    if args.dry_run:
        if args.format == "json":
            rows = [{"source": item.source, "kind": item.kind, "title": item.title} for item in items]
            print(json.dumps({"written": 0, "out": str(outdir), "items": rows}))
            return 0
        for item in items:
            print(f"[{item.source}] {item.kind}: {item.title}")
        print(f"\n{len(items)} items would be written to {outdir}")
        return 0

    written = write_items(items, outdir)
    if args.format == "json":
        with (outdir / "manifest.jsonl").open(encoding="utf-8") as manifest:
            rows = [json.loads(line) for line in manifest]
        print(json.dumps({"written": len(written), "out": str(outdir), "items": rows}))
        return 0

    counts: dict[str, int] = {}
    for item in items:
        counts[item.source] = counts.get(item.source, 0) + 1
    summary = ", ".join(f"{n} {s}" for s, n in sorted(counts.items()))
    print(f"Wrote {len(written)} files to {outdir} ({summary})")
    print(f"Index: {outdir / 'README.md'}")
    return 0


def _iter_text_files(path: Path):
    if path.is_file():
        if path.suffix.lower() in _TEXT_SUFFIXES or path.suffix == "":
            yield path
        return
    for file in sorted(path.rglob("*")):
        if file.is_file() and file.suffix.lower() in _TEXT_SUFFIXES:
            yield file


def _cmd_anonymize(args: argparse.Namespace) -> int:
    src = Path(args.path)
    if not src.exists():
        print(f"Not found: {src}", file=sys.stderr)
        return 1
    dst = Path(args.output) if args.output else src.with_name(src.name + ".scrubbed")
    count = 0
    if src.is_file():
        if args.output is None or Path(args.output).is_dir() or args.output.endswith(("/", "\\")):
            dst.mkdir(parents=True, exist_ok=True)
            target = dst / src.name
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            target = dst
        anonymize_file(src, target)
        count = 1
    else:
        for file in _iter_text_files(src):
            rel = file.relative_to(src)
            anonymize_file(file, dst / rel)
            count += 1
    print(f"Scrubbed {count} file(s) into {dst}")
    return 0


def _cmd_init_extractor(args: argparse.Namespace) -> int:
    name = args.name.lower().strip()
    if not name.replace("-", "").replace("_", "").isalnum():
        print("Extractor name must be lowercase letters, digits and dashes.", file=sys.stderr)
        return 2
    cls_name = "".join(part.capitalize() for part in name.replace("-", "_").split("_")) + "Extractor"
    module = name.replace("-", "_")
    repo_root = Path(__file__).resolve().parent.parent
    ext_path = repo_root / "unexport" / "extractors" / f"{module}.py"
    test_path = repo_root / "tests" / f"test_{module}.py"
    fixture_dir = repo_root / "tests" / "fixtures" / module
    if not (repo_root / "unexport").exists():
        print("Run this from a checkout of the unexport repository.", file=sys.stderr)
        return 1
    if ext_path.exists():
        print(f"{ext_path} already exists.", file=sys.stderr)
        return 1
    ext_path.write_text(_EXTRACTOR_TEMPLATE.format(name=name, cls=cls_name), encoding="utf-8")
    test_path.write_text(_TEST_TEMPLATE.format(name=name, cls=cls_name, module=module), encoding="utf-8")
    fixture_dir.mkdir(parents=True, exist_ok=True)
    (fixture_dir / ".gitkeep").write_text("", encoding="utf-8")
    print(f"Created {ext_path.relative_to(repo_root)}")
    print(f"Created {test_path.relative_to(repo_root)}")
    print(f"Created {fixture_dir.relative_to(repo_root)}/")
    print("Next: edit detect()/extract(), drop a scrub(bed) fixture, run `pytest`.")
    return 0


_EXTRACTOR_TEMPLATE = '''from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from ..core import register
from ..models import Item
from .base import find_first, read_json


class {cls}:
    name = "{name}"
    description = "TODO: one line, shown in `unexport list`"
    homepage = "https://example.com/where-to-download-your-export"
    how_to_export = "TODO: where to click to get the export, and which file we read."

    @classmethod
    def detect(cls, path: Path) -> bool:
        # Return True when `path` (a file or directory) contains this export.
        return find_first(path, ["TODO.json", "*/TODO.json"]) is not None

    @classmethod
    def extract(cls, path: Path) -> Iterator[Item]:
        source = find_first(path, ["TODO.json", "*/TODO.json"])
        data = read_json(source)
        for entry in data:
            yield Item(
                source=cls.name,
                kind="note",
                title=str(entry.get("title", "Untitled")),
                body=str(entry.get("body", "")),
                created_at=entry.get("created_at"),
                metadata={{"entry_id": entry.get("id")}},
                item_id=str(entry.get("id")) if entry.get("id") is not None else None,
            )
'''

_TEST_TEMPLATE = '''from pathlib import Path

from unexport.core import registry
from unexport.extractors.{module} import {cls}

FIXTURE = Path(__file__).parent / "fixtures" / "{module}"


def test_detected():
    assert {cls}.detect(FIXTURE)
    assert "{name}" in registry()


def test_extracts_items():
    items = list({cls}.extract(FIXTURE))
    assert items, "fixture produced no items"
    first = items[0]
    assert first.source == "{name}"
    assert first.title
    assert first.body.strip()
'''


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="unexport", description="Liberate your data from any app's export.")
    parser.add_argument("--version", action="version", version=f"unexport {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("list", help="list available extractors")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=_cmd_list)

    p = sub.add_parser("detect", help="show which extractor recognises a file, folder or zip")
    p.add_argument("path")
    p.set_defaults(func=_cmd_detect)

    p = sub.add_parser("convert", help="convert an export into Markdown + JSON")
    p.add_argument("path", help="export file, folder, or zip")
    p.add_argument("-o", "--output", default="unexported", help="output folder (default: unexported)")
    p.add_argument("-e", "--extractor", help="force a specific extractor")
    p.add_argument("--format", choices=("text", "json"), default="text", help="summary format (default: text)")
    p.add_argument("--dry-run", action="store_true", help="list items without writing files")
    p.set_defaults(func=_cmd_convert)

    p = sub.add_parser("anonymize", help="scrub emails, phones, IPs and tokens from text files")
    p.add_argument("path")
    p.add_argument("-o", "--output", help="output file or folder")
    p.set_defaults(func=_cmd_anonymize)

    p = sub.add_parser("new-extractor", help="scaffold a new extractor (contributors)")
    p.add_argument("name")
    p.set_defaults(func=_cmd_init_extractor)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
