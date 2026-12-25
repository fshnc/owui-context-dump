"""Regenerate and verify the Open WebUI function exports. Stdlib only."""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent
VERSION = "0.2.1"
FUNCTIONS = (
    ("owui_context_dump_action", "action"),
    ("owui_context_dump_filter", "filter"),
)
ID_RE = re.compile(r"^[A-Za-z0-9_]+$")


def build(stem: str, kind: str, source: str, previous: dict | None) -> dict:
    if not ID_RE.fullmatch(stem):
        raise ValueError("Invalid function ID")
    meta = dict(previous.get("meta") or {}) if previous else {}
    meta["manifest"] = {
        **(meta.get("manifest") or {}),
        "version": VERSION,
        "required_open_webui_version": "0.14.3",
    }
    return {"id": stem, "name": stem, "type": kind, "content": source, "meta": meta}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify without writing")
    args = parser.parse_args()
    failed = False
    for stem, kind in FUNCTIONS:
        source_path = ROOT / f"{stem}.py"
        export_path = ROOT / f"{stem}.json"
        source = source_path.read_text(encoding="utf-8")
        if f"version: {VERSION}" not in source.split('"""', 2)[1]:
            print(f"FAIL {stem}.py: metadata version is not {VERSION}")
            failed = True
        previous = None
        if export_path.exists():
            try:
                data = json.loads(export_path.read_text(encoding="utf-8"))
                if isinstance(data, list) and len(data) == 1 and isinstance(data[0], dict):
                    previous = data[0]
            except (OSError, json.JSONDecodeError) as exc:
                if args.check:
                    print(f"FAIL {export_path.name}: {type(exc).__name__}")
                    failed = True
        expected = build(stem, kind, source, previous)
        if args.check:
            if previous != expected:
                print(f"FAIL {export_path.name}: out of sync")
                failed = True
            else:
                print(f"OK {export_path.name}: {VERSION}, exact source match")
        else:
            export_path.write_text(
                json.dumps([expected], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            print(f"WROTE {export_path.name}: {VERSION}")
        if not ID_RE.fullmatch(expected["id"]):
            print(f"FAIL {stem}: invalid function ID")
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
