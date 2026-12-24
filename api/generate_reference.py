"""Build the API index and all seven handbooks from the bundled OpenAPI 3.1 document."""
import json
from pathlib import Path
from urllib.parse import quote, urlencode

import yaml
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent
GROUPS = {
    "身份与个人空间": "01-identity",
    "内容与讨论": "02-community",
    "采集与审核": "03-intake",
    "评价与精选": "04-curation",
    "社区治理": "05-governance",
    "通知与运营": "06-notifications",
    "知识库": "07-library",
}
JSON = "application/json"


def resolve(spec, part):
    if "$ref" not in part:
        return part
    _, _, group, name = part["$ref"].split("/")
    return spec["components"][group][name]


def check(spec, schema, obj, label):
    model = {**schema, "components": spec["components"]}
    validator = Draft202012Validator(model, format_checker=FormatChecker())
    error = next(validator.iter_errors(obj), None)
    if error:
        raise ValueError(f"{label} {error.json_path}: {error.message}")


def examples(spec, media, label):
    """Media examples take precedence over the referenced schema's examples."""
    schema = media["schema"]
    if "examples" in media:
        values = [(v.get("summary", k), v["value"]) for k, v in media["examples"].items()]
    elif "example" in media:
        values = [("", media["example"])]
    else:
        values = [("", v) for v in resolve(spec, schema).get("examples", [])]
    if not values:
        raise ValueError(f"{label} missing example")
    for _, value in values:
        check(spec, schema, value, label)
    return values


def describe(schema):
    parts = [schema.get("description", "")]
    if "enum" in schema:
        parts.append("可选值 " + "、".join(f"`{v}`" for v in schema["enum"]))
    if "const" in schema:
        parts.append(f"固定值 `{schema['const']}`")
    for field, text in (("minimum", "最小值"), ("maximum", "最大值"), ("minItems", "最少元素"),
                        ("minLength", "最短长度"), ("maxLength", "最长长度"), ("default", "默认值")):
        if field in schema:
            parts.append(f"{text} {schema[field]}")
    if schema.get("uniqueItems"):
        parts.append("元素不可重复")
    pattern = schema.get("pattern")
    if pattern:
        parts.append({"^[1-9][0-9]*$": "正整数的十进制字符串", "^https?://": "仅 HTTP(S)"}.get(pattern, f"`{pattern}`"))
    return "，".join(s.rstrip("。") for s in parts if s) or "—"


def typename(schema):
    if "$ref" in schema:
        return schema["$ref"].split("/")[-1]
    if "oneOf" in schema:
        return " / ".join(typename(x) for x in schema["oneOf"])
    if "items" in schema:
        return typename(schema["items"]) + "[]"
    if "format" in schema:
        return f"{schema['type']} ({schema['format']})"
    return schema.get("type", "string")


def table(head, rows):
    def line(cells):
        return "| " + " | ".join(str(v).replace("|", r"\|").replace("\n", " ") for v in cells) + " |"
    return "\n".join([line(head), line(["---"] * len(head)), *(line(row) for row in rows)])


def fields(spec, schema, prefix="", branch=""):
    node = resolve(spec, schema)
    if "oneOf" in node:
        for index, choice in enumerate(node["oneOf"], 1):
            suffix = typename(choice) if "$ref" in choice else f"方案 {index}"
            yield from fields(spec, choice, prefix, suffix)
    for key, child in node.get("properties", {}).items():
        path = prefix + key
        label = f"{branch} · " if branch else ""
        required = "是" if key in node.get("required", []) else "否"
        yield label + f"`{path}`", typename(child), required, describe(child)
        item = child.get("items", child)
        if any(k in item for k in ("properties", "$ref", "oneOf")):
            yield from fields(spec, item, path + ("[]." if "items" in child else "."), branch)


def body_table(spec, schema):
    return table(["字段", "类型", "必填", "说明与约束"], fields(spec, schema))


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2)


def request_example(spec, method, path, params, login, samples):
    target = spec["servers"][0]["url"] + path
    headers = []
    if login:
        headers.append("Cookie: df_session=demo-session")
    query = {}
    for p in params:
        name = p["name"]
        if "example" not in p and not p.get("required"):
            continue
        val = p["example"]
        check(spec, p["schema"], val, method + " " + path + "." + name)
        value = str(val).lower() if isinstance(val, bool) else str(val)
        if p["in"] == "path":
            target = target.replace("{" + name + "}", quote(value, safe=""))
        elif p["in"] == "query":
            query[name] = value
        elif p["in"] == "header":
            headers.append(f"{name}: {value}")
    if "{" in target:
        raise ValueError(f"Unresolved path parameter in {target}")
    if query:
        target += "?" + urlencode(query)
    body = ""
    if samples:
        headers.append("Content-Type: application/json")
        body = "\n\n" + dump(samples[0][1])
    return "\n".join([f"{method} {target} HTTP/1.1", "Host: community.example.org", *headers]) + body


def operation(spec, method, path, op):
    key = op["operationId"]
    params = [resolve(spec, p) for p in op.get("parameters", [])]
    login = {} not in op.get("security", spec["security"])
    auth = "需要登录" if login else "允许匿名访问，登录后按会话权限处理"
    blocks = [f'<a id="op-{key.lower()}"></a>', f"## {op['summary']} · `{key}`",
              f"`{method} {spec['servers'][0]['url']}{path}`　·　{auth}", op["description"]]
    blocks.append("### 请求参数")
    rows = []
    if login:
        rows.append(("`df_session`", "Cookie", "string", "是", "登录时签发的会话令牌"))
    for p in params:
        where = {"header": "请求头", "path": "路径", "query": "查询"}[p["in"]]
        info = {**p["schema"], "description": p.get("description", "")}
        rows.append((f"`{p['name']}`", where, typename(p["schema"]),
                     "是" if p.get("required") else "否", describe(info)))
    if rows:
        blocks.append(table(["参数", "位置", "类型", "必填", "说明与约束"], rows))
    else:
        blocks.append("无必填请求参数。")
    samples = []
    if "requestBody" in op:
        request = op["requestBody"]
        samples = examples(spec, request["content"][JSON], key)
        schema = request["content"][JSON]["schema"]
        blocks.append(f"**JSON 请求体 · `{typename(schema)}`**　" + ("必填" if request.get("required") else "可选"))
        if "oneOf" in resolve(spec, schema):
            blocks.append("请求体须符合且仅符合一个方案，必填字段按所选方案判断。")
        blocks.append(body_table(spec, schema))
    else:
        blocks.append("无请求体。")
    blocks += ["### 请求示例", "```http\n" + request_example(spec, method, path, params, login, samples) + "\n```"]
    for title, extra in samples[1:]:
        blocks += [f"**{title or '另一种请求体'}**", "```json\n" + dump(extra) + "\n```"]
    errors = []
    if not any(status.startswith("2") for status in op["responses"]):
        raise ValueError(f"{key} missing success response")
    for status, raw in op["responses"].items():
        resp = resolve(spec, raw)
        if not status.startswith("2"):
            example = examples(spec, resp["content"][JSON], key + " " + status)[0][1]
            errors.append((status, resp["description"], "`" + json.dumps(example, ensure_ascii=False) + "`"))
            continue
        if status == "204":
            if "content" in resp:
                raise ValueError(f"{key} 204 must have no body")
            blocks += [f"### 成功响应 · {status}", resp["description"] + "。无响应体。",
                       f"```http\nHTTP/1.1 {status} No Content\n```"]
            continue
        media = resp["content"][JSON]
        schema = media["schema"]
        blocks.append(f"### 成功响应 · {status} · `{typename(schema)}`")
        for name, header in resp.get("headers", {}).items():
            check(spec, header["schema"], header["example"], name)
            blocks.append(f"响应头 `{name}: {header['example']}`。{header['description']}")
        blocks.append(body_table(spec, schema))
        for summary, payload in examples(spec, media, key + " " + status):
            blocks += [f"**{summary or '响应示例'}**", "```json\n" + dump(payload) + "\n```"]
    if not errors:
        raise ValueError(key + " missing error responses")
    blocks += ["### 错误响应", table(["HTTP", "原因", "JSON 示例"], errors)]
    return "\n\n".join(blocks)


def generate(spec):
    groups = {tag: [] for tag in GROUPS}
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            groups[op["tags"][0]].append((method.upper(), path, op))

    categories, index, outputs = [], [], {}
    for tag, slug in GROUPS.items():
        entries = groups[tag]
        filename = f"reference/{slug}.md"
        categories.append((f"[{tag}]({filename})", len(entries),
                           "、".join(x[2]["summary"] for x in entries[:3]) + "等"))
        rows, sections = [], []
        for method, path, op in entries:
            key = op["operationId"]
            anchor = "#op-" + key.lower()
            use_cases = op["description"].split("。")[0]
            rows.append((f"[`{key}`]({anchor})", f"`{method} {path}`", op["summary"], use_cases))
            sections.append(operation(spec, method, path, op))
        header = ["操作", "方法与路径", "用途", "关联用例"]
        links = [(r[0].replace("](#", f"]({filename}#"), *r[1:]) for r in rows]
        index.append(f"### {tag}\n\n" + table(header, links))
        intro = [f"# {tag} · {len(entries)} 个操作",
                 "[接口总览与通用规则](../README.md) · [OpenAPI 契约](../openapi.yaml)",
                 "以下示例使用虚构数据。字段的必填性以所在对象为准，带 `[]` 的路径表示数组元素。"
                 "不同方案互斥，错误码示例仅用于说明。此文件由 `python api/generate_reference.py` 生成。",
                 table(header, rows)]
        outputs[ROOT / filename] = "\n\n".join([*intro, *sections]) + "\n"

    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    total = sum(len(v) for v in groups.values())
    summary = (f"共有 **{len(groups)} 类、{total} 个 HTTP 操作**，分布在 {len(spec['paths'])} 条路径上。"
               "选择分类查看详细手册，或从下方操作索引直接跳到一个接口。\n\n"
               + table(["分类手册", "操作数", "常用操作"], categories))
    for marker, content in [("categories", summary), ("operations", "\n\n".join(index))]:
        start, end = f"<!-- {marker} -->", f"<!-- /{marker} -->"
        head, rest = text.split(start)
        _, tail = rest.split(end)
        text = head + start + "\n\n" + content + "\n\n" + end + tail
    outputs[readme] = text
    return outputs


if __name__ == "__main__":
    contract = yaml.safe_load((ROOT / "openapi.yaml").read_text(encoding="utf-8"))
    for file, content in generate(contract).items():
        file.parent.mkdir(exist_ok=True)
        file.write_text(content, encoding="utf-8", newline="\n")
        print(file.relative_to(ROOT.parent))
