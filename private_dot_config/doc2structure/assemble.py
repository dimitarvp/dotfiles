"""Turns one engine's output for one file (elements.jsonl and cells.jsonl, the engine contract) into doc.json,
doc.md and one CSV per table. An engine output that breaks the contract raises ContractError, which fails that
file."""
import csv
import html
import io
import json

TYPES = {
    "heading", "paragraph", "list_item", "table", "code", "figure", "caption", "footnote",
    "page_header", "page_footer", "form_field", "checkbox", "other",
}
SOURCES = {"text_layer", "ocr", "model", "tags"}
PAGE_FURNITURE = ("page_header", "page_footer")


class ContractError(ValueError):
    pass


def read_jsonl(path):
    rows = []
    if not path.exists():
        raise ContractError(f"the engine wrote no {path.name}")
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError as error:
                raise ContractError(f"{path.name} line {number}: not JSON ({error})") from None
            if not isinstance(row, dict):
                raise ContractError(f"{path.name} line {number}: not a JSON object")
            rows.append((number, row))
    return rows


def whole(value, minimum):
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def box(value, where):
    """The contract's [x0, top, x1, bottom] in points, rounded to 0.01 pt; None when the engine gave none."""
    if value is None:
        return None
    if (
        not isinstance(value, list)
        or len(value) != 4
        or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)
    ):
        raise ContractError(f"{where}: bbox is not [x0, top, x1, bottom]")
    return [round(float(v), 2) for v in value]


def page(value, where):
    if value is None:
        return None
    if not whole(value, 1):
        raise ContractError(f"{where}: page is not a whole number from 1")
    return value


def parse_element(number, raw):
    where = f"elements.jsonl line {number}"
    kind = raw.get("type")
    if kind not in TYPES:
        raise ContractError(f"{where}: unknown type {kind!r}")
    if raw.get("source") not in SOURCES:
        raise ContractError(f"{where}: unknown source {raw.get('source')!r}")
    if not isinstance(raw.get("text"), str):
        raise ContractError(f"{where}: text is not a string")
    level = raw.get("level")
    if kind == "heading" and not whole(level, 1):
        raise ContractError(f"{where}: a heading without a level")
    element = {
        "type": kind,
        "level": level if kind == "heading" else None,
        "text": raw["text"],
        "page": page(raw.get("page"), where),
        "bbox": box(raw.get("bbox"), where),
        "source": raw["source"],
    }
    if kind == "table":
        if not whole(raw.get("table"), 0):
            raise ContractError(f"{where}: a table element without its table number")
        element["table"] = raw["table"]
    if isinstance(raw.get("label"), str):
        element["label"] = raw["label"]
    if isinstance(raw.get("checked"), bool):
        element["checked"] = raw["checked"]
    return element


def parse_cell(number, raw):
    where = f"cells.jsonl line {number}"
    for key in ("table", "row", "col"):
        if not whole(raw.get(key), 0):
            raise ContractError(f"{where}: {key} is not a whole number")
    if not isinstance(raw.get("text"), str):
        raise ContractError(f"{where}: text is not a string")
    rowspan = raw.get("rowspan", 1)
    colspan = raw.get("colspan", 1)
    if not whole(rowspan, 1) or not whole(colspan, 1):
        raise ContractError(f"{where}: rowspan or colspan is not a whole number from 1")
    return {
        "table": raw["table"],
        "row": raw["row"],
        "col": raw["col"],
        "rowspan": rowspan,
        "colspan": colspan,
        "header": raw.get("header") is True,
        "text": raw["text"],
        "page": page(raw.get("page"), where),
        "bbox": box(raw.get("bbox"), where),
    }


def build_doc(folder, meta):
    """doc.json as a dict, from FOLDER/elements.jsonl and FOLDER/cells.jsonl. META is doc.json's meta."""
    elements = [parse_element(n, raw) for n, raw in read_jsonl(folder / "elements.jsonl")]
    cells = [parse_cell(n, raw) for n, raw in read_jsonl(folder / "cells.jsonl")]

    # tables are numbered t001, t002, ... in the order their first element stands in the reading order
    table_ids = {}
    for element in elements:
        if element["type"] == "table" and element["table"] not in table_ids:
            table_ids[element["table"]] = f"t{len(table_ids) + 1:03d}"
    orphans = sorted({c["table"] for c in cells} - set(table_ids))
    if orphans:
        raise ContractError(f"cells.jsonl names tables that elements.jsonl does not: {orphans[:10]}")

    furniture = {}
    kept = []
    for element in elements:
        if element["type"] in PAGE_FURNITURE:
            entry = furniture.setdefault(
                (element["type"], element["text"]),
                {"type": element["type"], "text": element["text"], "pages": [], "bbox": element["bbox"]},
            )
            if element["page"] is not None and element["page"] not in entry["pages"]:
                entry["pages"].append(element["page"])
            continue
        kept.append(element)
    for entry in furniture.values():
        entry["pages"].sort()

    out_elements = []
    for number, element in enumerate(kept, 1):
        item = {"id": f"e{number:05d}"}
        item.update(element)
        if element["type"] == "table":
            item["table"] = table_ids[element["table"]]
        out_elements.append(item)

    tables = []
    for native_number, table_id in table_ids.items():
        own = sorted((c for c in cells if c["table"] == native_number), key=lambda c: (c["row"], c["col"]))
        pages = {c["page"] for c in own if c["page"] is not None}
        pages |= {e["page"] for e in kept if e["type"] == "table" and e["table"] == native_number and e["page"]}
        starts = {}
        for cell in own:
            starts.setdefault(cell["row"], []).append(cell["header"])
        tables.append({
            "id": table_id,
            "pages": sorted(pages),
            "n_rows": max((c["row"] + c["rowspan"] for c in own), default=0),
            "n_cols": max((c["col"] + c["colspan"] for c in own), default=0),
            "header_rows": sorted(row for row, flags in starts.items() if all(flags)),
            "cells": [{k: c[k] for k in ("row", "col", "rowspan", "colspan", "header", "text", "page", "bbox")}
                      for c in own],
        })

    return {
        "schema": "doc2structure/1",
        "meta": meta,
        "elements": out_elements,
        "tables": tables,
        "page_headers_footers": list(furniture.values()),
    }


def grid(table):
    """The table as rows of texts; a spanning cell's text stands in its top-left position."""
    rows = [["" for _ in range(table["n_cols"])] for _ in range(table["n_rows"])]
    for cell in table["cells"]:
        rows[cell["row"]][cell["col"]] = cell["text"]
    return rows


def table_csv(table):
    handle = io.StringIO()
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerows(grid(table))
    return handle.getvalue()


def table_markdown(table):
    if not table["cells"]:
        return f"<!-- table {table['id']}: no cells -->"
    spans = any(c["rowspan"] > 1 or c["colspan"] > 1 for c in table["cells"])
    if spans or table["header_rows"] not in ([], [0]):
        return table_html(table)
    rows = grid(table)

    def line(cells):
        return "| " + " | ".join(t.replace("|", "\\|").replace("\n", "<br>") for t in cells) + " |"

    head = rows[0] if table["header_rows"] == [0] else [""] * table["n_cols"]
    body = rows[1:] if table["header_rows"] == [0] else rows
    out = [line(head), "|" + "|".join("---" for _ in range(table["n_cols"])) + "|"]
    out += [line(row) for row in body]
    return "\n".join(out)


def table_html(table):
    out = ["<table>"]
    by_row = {}
    for cell in table["cells"]:
        by_row.setdefault(cell["row"], []).append(cell)
    for row in range(table["n_rows"]):
        parts = []
        for cell in sorted(by_row.get(row, []), key=lambda c: c["col"]):
            tag = "th" if cell["header"] else "td"
            attrs = ""
            if cell["rowspan"] > 1:
                attrs += f' rowspan="{cell["rowspan"]}"'
            if cell["colspan"] > 1:
                attrs += f' colspan="{cell["colspan"]}"'
            parts.append(f"<{tag}{attrs}>{html.escape(cell['text']).replace(chr(10), '<br>')}</{tag}>")
        out.append("<tr>" + "".join(parts) + "</tr>")
    out.append("</table>")
    return "\n".join(out)


def one_line(text):
    return " ".join(text.split())


def fenced(text):
    fence = "```"
    while fence in text:
        fence += "`"
    return f"{fence}\n{text}\n{fence}"


def markdown(doc):
    tables = {t["id"]: t for t in doc["tables"]}
    shown = set()
    blocks = []
    current = None
    for element in doc["elements"]:
        if element["page"] is not None and element["page"] != current:
            current = element["page"]
            blocks.append(f"<!-- page {current} -->")
        kind = element["type"]
        text = element["text"]
        if kind == "heading":
            blocks.append("#" * min(element["level"], 6) + " " + one_line(text))
        elif kind == "list_item":
            blocks.append("- " + text.replace("\n", "\n  "))
        elif kind == "code":
            blocks.append(fenced(text))
        elif kind == "table":
            if element["table"] in shown:
                blocks.append(f"<!-- table {element['table']} continues -->")
            else:
                shown.add(element["table"])
                blocks.append(table_markdown(tables[element["table"]]))
        elif kind == "figure":
            blocks.append(f"![{one_line(text)}]()")
        elif kind == "caption":
            blocks.append(f"*{one_line(text)}*")
        elif kind == "form_field":
            label = element.get("label")
            blocks.append(f"**{one_line(label)}:** {text}" if label else text)
        elif kind == "checkbox":
            mark = "x" if element.get("checked") else " "
            blocks.append(f"- [{mark}] {one_line(element.get('label') or text)}")
        else:
            blocks.append(text)
    return "\n\n".join(blocks) + "\n"


def write(doc, folder):
    """Writes doc.json, doc.md and tables/<id>.csv into FOLDER."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "doc.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (folder / "doc.md").write_text(markdown(doc), encoding="utf-8")
    if doc["tables"]:
        (folder / "tables").mkdir()
        for table in doc["tables"]:
            (folder / "tables" / f"{table['id']}.csv").write_text(table_csv(table), encoding="utf-8")
