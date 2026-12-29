"""Validate the design contract and the examples shipped with it."""
from pathlib import Path
import sys

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from openapi_spec_validator import validate

sys.dont_write_bytecode = True
from generate_reference import generate

root = Path(__file__).resolve().parent
spec = yaml.safe_load((root / "openapi.yaml").read_text(encoding="utf-8"))
validate(spec)
seen = set()
for path, methods in spec["paths"].items():
    for verb, operation in methods.items():
        key = operation["operationId"]
        if key in seen:
            raise ValueError("Duplicate operation: " + key)
        seen.add(key)
        if verb == "get":
            continue
        headers = {p.get("$ref") for p in operation.get("parameters", [])}
        if "#/components/parameters/CSRF" not in headers:
            raise ValueError("Missing CSRF token for " + key)
        if key in {"replaceDraft", "removeDraft", "publish"} and "#/components/parameters/DraftVersion" not in headers:
            raise ValueError("Missing draft version for " + key)
        if key in {"editPost", "deletePost"} and "#/components/parameters/PostVersion" not in headers:
            raise ValueError("Missing post version for " + key)
        if key not in {"register", "login", "logout"}:
            if "#/components/parameters/Key" not in headers:
                raise ValueError("Missing idempotency key for " + key)
        if key not in {"register", "login"}:
            if operation.get("security", spec["security"]) != [{"sessionCookie": []}]:
                raise ValueError("Missing session for " + key)

outputs = generate(spec)
manuals = set((root / "reference").glob("*.md"))
if manuals - set(outputs):
    raise ValueError(f"Stale reference files: {manuals - set(outputs)}")
for path, expected in outputs.items():
    if not path.exists() or path.read_text(encoding="utf-8") != expected:
        raise ValueError(f"Outdated {path.name}. Run python api/generate_reference.py")

count = 0
for name, schema in spec["components"]["schemas"].items():
    if not schema.get("examples"):
        raise ValueError(f"Missing examples for {name}")
    model = {**schema, "components": spec["components"]}
    validator = Draft202012Validator(model, format_checker=FormatChecker())
    for example in schema["examples"]:
        validator.validate(example)
        count += 1
print(f"OpenAPI {spec['openapi']}: {len(seen)} operations, {len(manuals)} handbooks, "
      f"{count} schema examples PASS")
