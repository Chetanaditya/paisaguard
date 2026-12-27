"""Project standard Document AI results onto an allowlist of evidence fields."""
import re

from .models import Block

SECRET = re.compile(
    r"(?i)(?:bearer\s+|(?:api[_ -]?key|token|password|secret|authorization|credential)"
    r"\s*[:=]\s*)\S+|https?://\S+"
)


def _text(node):
    if isinstance(node, str):
        return node
    if isinstance(node, dict):
        for field in ("text", "markdown", "content", "value"):
            if isinstance(node.get(field), str) and node[field].strip():
                return node[field]
    return ""


def _geometry(value):
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, list):
        return [_geometry(x) for x in value]
    if isinstance(value, dict):
        return {k: _geometry(v) for k, v in value.items()
                if k in {"x", "y", "x0", "x1", "y0", "y1", "x2", "y2", "width", "height",
                         "left", "top", "right", "bottom", "points", "vertices"}}
    return None


def _table(node):
    table = node.get("table") or node
    if not isinstance(table, dict):
        return ""
    lines = []
    for row in table.get("rows") or []:
        cells = row.get("cells") if isinstance(row, dict) else row
        if isinstance(cells, list):
            lines.append(" | ".join(_text(c) for c in cells))
    return "\n".join(lines)


def blocks(node, page=None):
    if isinstance(node, str):
        node = {"text": node}
    if not isinstance(node, dict):
        return
    number = node.get("page_num", node.get("page_number", node.get("page", page)))
    if isinstance(number, int):
        page = number
    for key in ("documents", "pages", "blocks", "result"):
        children = node.get(key)
        if children:
            if not isinstance(children, list):
                children = [children]
            if key == "blocks":
                children = sorted(children, key=lambda b: b["reading_order"]
                                  if isinstance(b, dict) and isinstance(b.get("reading_order"), int)
                                  else 0)
            found = False
            for child in children:
                for block in blocks(child, page):
                    found = True
                    yield block
            if found:
                return
    text = _text(node) or _table(node)
    if text.strip():
        coords = node.get("coordinates") or node.get("bbox") or node.get("bounding_box")
        identity = node.get("block_id", node.get("id"))
        order = node.get("reading_order")
        yield Block(page=page, text=SECRET.sub("[redacted]", text),
                    reading_order=order if isinstance(order, int) else None,
                    block_id=SECRET.sub("[redacted]", str(identity)) if isinstance(identity, (str, int)) else None,
                    bbox_norm=_geometry(node["bbox_norm"]) if isinstance(node.get("bbox_norm"), list) else None,
                    coordinates=_geometry(coords) if isinstance(coords, (list, dict)) else None)


def incomplete(node):
    if not isinstance(node, dict):
        return False
    if node.get("partial") or str(node.get("status")).lower() in {
        "failed", "partial", "error", "skipped", "incomplete"
    }:
        return True
    pages = node.get("pages") or []
    if node.get("page_count") and node["page_count"] != len(pages):
        return True
    return (any(incomplete(p) or not any(blocks(p)) for p in pages)
            or any(incomplete(d) for d in node.get("documents") or [])
            or incomplete(node.get("result")))
