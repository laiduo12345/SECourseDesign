"""Check the combined design after bringing all eight review branches together."""
import re
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ADR = ROOT / "docs/adr"


def read(path):
    return path.read_text(encoding="utf-8")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def check_links():
    total = 0
    docs = [*HERE.glob("*.md"), *ADR.glob("*.md"), ROOT / "api/README.md",
            *(ROOT / "api/reference").glob("*.md"), ROOT / "db/README.md"]
    for path in docs:
        for link in re.findall(r"\]\(([^)]+)\)", read(path)):
            if link.startswith("https://"):
                continue
            name, _, anchor = link.partition("#")
            target = (path.parent / name).resolve() if name else path
            require(target.is_file(), link)
            if anchor:
                require(f'id="{anchor}"' in read(target), link)
            total += 1
    return total


def check_decisions():
    index = read(ADR / "README.md")
    architecture = read(HERE / "architecture.md")
    records = set()
    for path in sorted(ADR.glob("ADR-*.md")):
        match = re.fullmatch(r"(ADR-\d{2,})-.+", path.stem)
        require(match, path.name)
        number = match[1]
        require(number not in records, f"duplicate {number}")
        records.add(number)
        text = read(path)
        require(re.match(rf"# {number}\s", text), path.name)
        require(f"[{number}]({path.name})" in index, f"{number} missing from index")
        require(f"](../adr/{path.name})" in architecture, f"{number} missing from architecture")
        sections = re.split(r"^## (.+)$", text, flags=re.M)
        answers = dict(zip(sections[1::2], sections[2::2], strict=True))
        for question in ("选了什么", "为什么", "放弃了什么"):
            require(answers.get(question, "").split("\n---")[0].strip(), f"{number} {question}")
    required = {f"ADR-{n:02}" for n in range(1, 7)}
    require(required <= records, f"missing decisions: {required - records}")
    return len(records)


def check_fields():
    ddl = read(ROOT / "db/schema.sql")
    tables = {}
    for name, body in re.findall(r"CREATE TABLE (\w+) \(\n(.*?)\n\);", ddl, re.S):
        tables[name] = dict(re.findall(r"^    ([a-z_]+) (.+)$", body.replace(",\n", "\n"), re.M))
    require(len(tables) == 53, "unexpected schema size")
    documented = set()
    for name in ("community", "intake", "curation", "governance"):
        parts = re.split(r"^### (\w+) · .*\n", read(HERE / (name + ".md")), flags=re.M)
        for table, section in zip(parts[1::2], parts[2::2], strict=True):
            fields = dict(re.findall(r"^\| `(\w+)` \| `([^`]+)`", section, re.M))
            require(table not in documented and tables.get(table) == fields, table)
            documented.add(table)
    require(documented == set(tables), "dictionary does not match database")
    diagrams = list((ROOT / "models/design").glob("*.mmd"))
    require(len(diagrams) == 5, "expected architecture and four ER diagrams")
    for path in diagrams:
        doc = ElementTree.parse(path.with_suffix(".svg"))
        require(doc.getroot().tag.endswith("svg"), path)
        if path.stem == "architecture":
            continue
        entities = re.findall(r"^    (\w+) \{\n(.*?)\n    \}", read(path), re.M | re.S)
        require(entities, path)
        for table, body in entities:
            for line in body.splitlines():
                field_type, name = line.split()[:2]
                require(tables[table][name].split()[0] == {"int": "integer"}.get(field_type, field_type),
                        f"{path.name} {table}.{name}")
    return tables


def check_trace(tables):
    trace = read(HERE / "traceability.md")
    previous = read(HERE.parent / "requirements-traceability-v1.md")
    api = set(re.findall(r"^ +operationId: (\w+)$", read(ROOT / "api/openapi.yaml"), re.M))
    used = set()
    for key, count in (("UC", 24), ("FR", 22), ("NFR", 8), ("AC", 13)):
        actual = set(re.findall(rf"\b{key}-[0-9]{{2}}", trace))
        require(actual == {f"{key}-{i:02d}" for i in range(1, count + 1)}, key)
    rows = [line for line in trace.splitlines() if line.startswith("| [UC-")]
    require(len(rows) == 24, "one row per use case")
    for i, row in enumerate(rows, 1):
        uc = f"uc-{i:02d}"
        original = next(line for line in previous.splitlines() if f'id="{uc}"' in line)
        cols = row.split("|")
        require("#" + uc in cols[1] and cols[2].strip() in original, uc)
        require(set(re.findall(r"SQ-\d+", cols[3])) == set(re.findall(r"SQ-\d+", original)), uc)
        fields = set(re.findall(r"`(\w+)`", cols[4]))
        require(fields and fields.issubset(tables), uc + " tables")
        endpoints = set(re.findall(r"`(\w+)`", cols[5]))
        require(bool(endpoints) == (i not in (16, 24)), uc + " scope")
        used.update(endpoints)
    require(used == api, used ^ api)
    return len(api)


if __name__ == "__main__":
    print(f"{check_decisions()} architecture decisions")
    schema = check_fields()
    print(f"{len(schema)} tables, {sum(map(len, schema.values()))} columns, 5 diagrams")
    print(f"{check_links()} local links, {check_trace(schema)} operations, 24 use cases PASS")
