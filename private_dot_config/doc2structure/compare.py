"""Compares the tables of two results of one file (the doc.json of two engines) and lists where they disagree:
the tables only one engine found, and the table cells on which the two differ, each with page, box and both
texts. Tables are matched by page and the overlap of their boxes, cells by the overlap of their boxes; where an
engine gives no box per cell, cells are matched by row and column when both tables have the same shape, and the
shape difference is reported otherwise."""

# two boxes overlap when their common area is at least this share of the smaller box
OVERLAP = 0.5


def overlap(a, b):
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return width * height / max(smaller, 1e-6)


def union(boxes):
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def table_boxes(doc):
    """Per table id: {page: the box of its table elements on that page}."""
    parts = {}
    for element in doc["elements"]:
        if element["type"] == "table" and element["page"] is not None and element["bbox"] is not None:
            parts.setdefault(element["table"], {}).setdefault(element["page"], []).append(element["bbox"])
    return {table: {page: union(boxes) for page, boxes in pages.items()} for table, pages in parts.items()}


def norm(text):
    return " ".join(text.split())


def cell_view(cell):
    return {"row": cell["row"], "col": cell["col"], "text": cell["text"], "page": cell["page"], "bbox": cell["bbox"]}


def place(cells):
    first = cells[0]
    return first["page"], first["bbox"]


def by_box(table_a, table_b):
    """Cell differences of two matched tables whose cells all carry a box."""
    a_cells, b_cells = table_a["cells"], table_b["cells"]
    parent = list(range(len(a_cells) + len(b_cells)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    b_on_page = {}
    for j, b in enumerate(b_cells):
        b_on_page.setdefault(b["page"], []).append(j)
    for i, a in enumerate(a_cells):
        for j in b_on_page.get(a["page"], []):
            if overlap(a["bbox"], b_cells[j]["bbox"]) >= OVERLAP:
                parent[find(i)] = find(len(a_cells) + j)
    groups = {}
    for i in range(len(a_cells) + len(b_cells)):
        side, index = ("a", i) if i < len(a_cells) else ("b", i - len(a_cells))
        groups.setdefault(find(i), {"a": [], "b": []})[side].append(
            a_cells[index] if side == "a" else b_cells[index])

    found = []
    for group in groups.values():
        a, b = group["a"], group["b"]
        if len(a) == 1 and len(b) == 1:
            if norm(a[0]["text"]) != norm(b[0]["text"]):
                found.append(("text_differs", a, b))
        elif not b:
            found += [("cell_only_in_a", [cell], []) for cell in a if norm(cell["text"])]
        elif not a:
            found += [("cell_only_in_b", [], [cell]) for cell in b if norm(cell["text"])]
        elif len(a) == 1 or len(b) == 1:
            found.append(("one_cell_vs_several", a, b))
        else:
            found.append(("cells_regrouped", a, b))
    return found


def by_position(table_a, table_b):
    """Cell differences of two matched tables of the same shape, matched by row and column."""
    a_at = {(c["row"], c["col"]): c for c in table_a["cells"]}
    b_at = {(c["row"], c["col"]): c for c in table_b["cells"]}
    found = []
    for key in sorted(set(a_at) | set(b_at)):
        a, b = a_at.get(key), b_at.get(key)
        if a and b:
            if norm(a["text"]) != norm(b["text"]):
                found.append(("text_differs", [a], [b]))
        elif a and norm(a["text"]):
            found.append(("cell_only_in_a", [a], []))
        elif b and norm(b["text"]):
            found.append(("cell_only_in_b", [], [b]))
    return found


def compare(doc_a, doc_b):
    boxes_a, boxes_b = table_boxes(doc_a), table_boxes(doc_b)
    candidates = []
    for ia, ta in enumerate(doc_a["tables"]):
        for ib, tb in enumerate(doc_b["tables"]):
            shared = set(boxes_a.get(ta["id"], {})) & set(boxes_b.get(tb["id"], {}))
            score = max((overlap(boxes_a[ta["id"]][p], boxes_b[tb["id"]][p]) for p in shared), default=0.0)
            if score >= OVERLAP:
                candidates.append((-score, ia, ib))
    matched_a, matched_b, pairs = set(), set(), []
    for _, ia, ib in sorted(candidates):
        if ia not in matched_a and ib not in matched_b:
            matched_a.add(ia)
            matched_b.add(ib)
            pairs.append((doc_a["tables"][ia], doc_b["tables"][ib]))

    cells = []
    for ta, tb in pairs:
        with_boxes = all(c["bbox"] is not None and c["page"] is not None for c in ta["cells"] + tb["cells"])
        if with_boxes:
            found = by_box(ta, tb)
        elif (ta["n_rows"], ta["n_cols"]) == (tb["n_rows"], tb["n_cols"]):
            found = by_position(ta, tb)
        else:
            page = sorted(set(ta["pages"]) & set(tb["pages"]) or set(ta["pages"]))[:1]
            cells.append({
                "kind": "shape_differs", "table_a": ta["id"], "table_b": tb["id"],
                "page": page[0] if page else None, "bbox": None,
                "shape_a": [ta["n_rows"], ta["n_cols"]], "shape_b": [tb["n_rows"], tb["n_cols"]],
                "a": [], "b": [],
            })
            continue
        for kind, a, b in found:
            page, bbox = place(a or b)
            cells.append({
                "kind": kind, "table_a": ta["id"], "table_b": tb["id"], "page": page, "bbox": bbox,
                "a": [cell_view(c) for c in a], "b": [cell_view(c) for c in b],
            })

    def only(doc, boxes, matched):
        return [
            {"table": t["id"], "pages": t["pages"], "n_rows": t["n_rows"], "n_cols": t["n_cols"],
             "boxes": [{"page": p, "bbox": b} for p, b in sorted(boxes.get(t["id"], {}).items())]}
            for i, t in enumerate(doc["tables"]) if i not in matched
        ]

    def order(item):
        bbox = item["bbox"] or [0, 0, 0, 0]
        return (item["page"] or 0, bbox[1], bbox[0], item["table_a"], item["kind"])

    cells.sort(key=order)
    only_a = only(doc_a, boxes_a, matched_a)
    only_b = only(doc_b, boxes_b, matched_b)
    counts = {"tables_a": len(doc_a["tables"]), "tables_b": len(doc_b["tables"]), "tables_matched": len(pairs),
              "tables_only_in_a": len(only_a), "tables_only_in_b": len(only_b)}
    for kind in ("text_differs", "one_cell_vs_several", "cells_regrouped", "cell_only_in_a", "cell_only_in_b",
                 "shape_differs"):
        counts[kind] = sum(1 for c in cells if c["kind"] == kind)

    def side(doc):
        meta = doc["meta"]
        return {"engine": meta["engine"], "engine_version": meta["engine_version"], "options": meta["options"]}

    return {
        "schema": "doc2structure-compare/1",
        "file": doc_a["meta"]["file"],
        "sha256": doc_a["meta"]["sha256"],
        "a": side(doc_a),
        "b": side(doc_b),
        "counts": counts,
        "tables_only_in_a": only_a,
        "tables_only_in_b": only_b,
        "cells": cells,
    }
