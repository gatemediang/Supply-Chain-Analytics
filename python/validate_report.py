"""Validates every PBIR JSON file against Microsoft's published schemas (local clone of
github.com/microsoft/json-schemas). Usage: python python/validate_report.py <path-to-json-schemas-repo>"""
import json, sys
from pathlib import Path
from jsonschema import Draft7Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
schemas_root = Path(sys.argv[1] if len(sys.argv) > 1 else "../ms-schemas")
PREFIX = "https://developer.microsoft.com/json-schemas/"

def retrieve(uri):
    path = schemas_root / uri.replace(PREFIX, "")
    return Resource.from_contents(json.loads(path.read_text(encoding="utf-8")))

registry = Registry(retrieve=retrieve)
errors = 0
files = list((ROOT / "pbip" / "ParcelNetwork.Report").rglob("*.json")) + [ROOT / "pbip/ParcelNetwork.Report/definition.pbir"]
for f in files:
    doc = json.loads(f.read_text(encoding="utf-8"))
    sid = doc.get("$schema")
    if not sid or "item/report" not in sid:
        continue
    schema = retrieve(sid).contents
    v = Draft7Validator(schema, registry=registry)
    errs = sorted(v.iter_errors(doc), key=lambda e: list(e.path))
    for e in errs[:5]:
        errors += 1
        print(f"{f.relative_to(ROOT)} :: {'/'.join(map(str, e.path))} :: {e.message[:200]}")
print(f"checked {len(files)} files, {errors} errors")
sys.exit(1 if errors else 0)
