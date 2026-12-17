"""Validate the design contract and the examples shipped with it."""
from pathlib import Path
import re

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from openapi_spec_validator import validate

root = Path(__file__).parent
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
        if key not in {"register", "login", "logout"}:
            if "#/components/parameters/Key" not in headers:
                raise ValueError("Missing idempotency key for " + key)
        if key not in {"register", "login"}:
            if operation.get("security", spec["security"]) != [{"sessionCookie": []}]:
                raise ValueError("Missing session for " + key)

catalog = (root / "README.md").read_text(encoding="utf-8")
listed = re.findall(r"^\| `(\w+)` \| `(?:GET|PUT|DELETE|POST) /", catalog, re.M)
if len(set(listed)) != len(listed) or set(listed) != seen:
    raise ValueError("Operation index mismatch: " + str(set(listed) ^ seen))
count = 0
for name, schema in spec["components"]["schemas"].items():
    model = {**schema, "components": spec["components"]}
    validator = Draft202012Validator(model, format_checker=FormatChecker())
    for example in schema.get("examples", []):
        validator.validate(example)
        count += 1
print(f"OpenAPI {spec['openapi']}: {len(seen)} operations, {count} examples PASS")
