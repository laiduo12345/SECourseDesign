from pathlib import Path

import yaml

SPEC = yaml.safe_load((Path(__file__).resolve().parents[2] / "api/openapi.yaml").read_text("utf-8"))
PREFIX = SPEC["servers"][0]["url"]


def resolve(value):
    if "$ref" not in value:
        return value
    target = SPEC
    for key in value["$ref"].removeprefix("#/").split("/"):
        target = target[key]
    return target


def shape(schema):
    if isinstance(schema, list):
        return [shape(value) for value in schema]
    if isinstance(schema, dict):
        return {
            key: sorted(value) if key == "required" and isinstance(value, list) else shape(value)
            for key, value in schema.items()
            if key not in {"description", "examples", "example", "default"}
            and not (key == "title" and isinstance(value, str))
            and (key, value) != ("format", "password")
        }
    return schema
