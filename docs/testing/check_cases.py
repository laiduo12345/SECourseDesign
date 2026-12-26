"""Check planned coverage against the SRS and design. No application tests run here."""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOCS = HERE.parent


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rows(text):
    for line in text.splitlines():
        if line.startswith("|"):
            yield [cell.strip() for cell in line.strip("|").split("|")]


def identifiers(text, prefix):
    return set(re.findall(rf"\b{prefix}-[0-9]{{2}}\b", text))


def parse_list(value):
    items = value.split("、")
    require(all(items) and len(items) == len(set(items)), f"Invalid list: {value}")
    return set(items)


def check(cases, srs, design):
    # Functional links are explicit in both source matrices. UC-22/23 are NFR cases.
    mapping = dict(re.findall(r"^\| (FR-\d{2}) / (UC-\d{2}) ", srs, re.M))
    specs = {cells[0][:6] for cells in rows(srs) if cells[0].startswith("NFR-")}
    trace = {}
    for cells in rows(design):
        if cells[0].startswith("[UC-"):
            uc = cells[0][1:6]
            require(uc not in trace, f"Duplicate design row: {uc}")
            trace[uc] = cells[1], identifiers(cells[2], "ER")
    for fr, uc in mapping.items():
        require(uc in trace and trace[uc][0] == fr, f"Design mismatch: {fr} / {uc}")
    scenarios = {}
    for cells in rows(srs):
        if not cells[0].startswith("AC-"):
            continue
        ac, values = cells[0].split(" · UC-")
        numbers = set()
        for value in values.split("、"):
            limits = value.split("～")
            numbers.update(range(int(limits[0]), int(limits[-1]) + 1))
        scenarios[ac] = {f"UC-{n:02d}" for n in numbers}

    allowed = set(mapping) | specs | set(scenarios)
    require(len(trace) == 24 and len(mapping) == 22 and len(specs) == 8
            and len(scenarios) == 13, "Review the requirements baseline")
    seen, covered, acceptance, quality = set(), set(), set(), set()
    for cells in rows(cases):
        if cells[0] in {"编号", "---"}:
            continue
        require(len(cells) == 7 and all(cells), f"Incomplete row: {cells}")
        key, stage, uc_list, ref_list, model, _, _ = cells
        require(re.fullmatch(r"(AT|FT|IT|QT|EX)-\d{2}", key) and key not in seen,
                f"Invalid or duplicate case: {key}")
        seen.add(key)
        require(stage in {"I1", "I2", "I3", "E"} and
                (stage == "E") == key.startswith("EX-"), f"{key}: wrong iteration")
        ucs, refs = parse_list(uc_list), parse_list(ref_list)
        require(ucs <= trace.keys() and refs <= allowed, f"{key}: unknown reference")
        require(any(model in trace[uc][1] for uc in ucs), f"{key}: model mismatch")
        for ref in refs & mapping.keys():
            require(mapping[ref] in ucs, f"{key}: mismatched {ref}")
        if key.startswith("AT-"):
            ac = "AC-" + key[3:]
            require(refs == {ac} and scenarios[ac] == ucs, f"{key}: scenario mismatch")
            acceptance.add(ac)
        if key.startswith("QT-"):
            nfr = "NFR-" + key[3:]
            require(refs == {nfr}, f"{key}: quality requirement mismatch")
            quality.add(nfr)
        covered.update(ucs)

    require(acceptance == scenarios.keys(), f"Missing AC: {scenarios.keys() - acceptance}")
    require(quality == specs, f"Missing NFR: {specs - quality}")
    require(covered == trace.keys(), f"Missing UC: {trace.keys() - covered}")
    return (f"{len(seen)} test designs, {len(covered)} use cases, {len(mapping)} FR links, "
            f"{len(acceptance)} acceptance scenarios, {len(quality)} NFR mappings PASS")


if __name__ == "__main__":
    print(check((HERE / "cases.md").read_text(encoding="utf-8"),
                (DOCS / "srs.md").read_text(encoding="utf-8"),
                (DOCS / "design/traceability.md").read_text(encoding="utf-8")))
