"""Only accept a charge in an explicit amount position next to its direction."""
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import InvalidOperation
from html import unescape

from ..money import round_money
from .schemas import Transaction

ISO = r"\d{4}-\d{2}-\d{2}"
PERIOD = re.compile(rf"({ISO})\s*(?:to|through|until|[-–—])\s*({ISO})", re.I)
ACCOUNT = re.compile(r"(?<!\w)(?:[*Xx]{2,}[- ]?)(\d{4})\b")
BANK = re.compile(r"(?im)^\s*(?:bank(?: name)?\s*:\s*)?([a-z][a-z .&-]{0,60}?\bbank)\b")
START = re.compile(rf"^({ISO})\b")
DIRECTION = re.compile(r"\b(debit|credit|dr|cr)\s*$", re.I)
AMOUNT = r"(?:\d{1,12}|\d{1,3}(?:,\d{2,3})*,\d{3})\.\d{2}"
ROW = re.compile(
    rf"({ISO})\s+(.+?)\s+(?:(?P<ref>[A-Z0-9_-]{{3,50}})\s+)?"
    rf"(?P<prefix>INR|Rs\.?|₹)?\s*(?P<amount>{AMOUNT})\s+(DEBIT|CREDIT|DR|CR)", re.I
)
EXCLUDE = re.compile(r"\b(balance|total|opening|closing|account|phone|page|summary)\b", re.I)


@dataclass
class Row:
    line: int
    page: int | None
    excerpt: str


def lines_of(evidence):
    for block in evidence:
        text = re.sub(r"(?i)</tr\s*>", "\n", block.text)
        text = re.sub(r"(?i)</?(?:table|tr|td|th|tbody|thead)\b[^>]*>", " ", text)
        for line in unescape(text).splitlines():
            if line.strip():
                yield block.page, line


def clean(line):
    return " ".join(line.replace("|", " ").split())


def candidates(lines):
    active = None
    for index, (page, original) in enumerate(lines, 1):
        line = clean(original)
        if PERIOD.search(line):
            continue
        if START.match(line):
            if active:
                yield active
            active = Row(index, page, original)
        elif active and active.page == page and len(active.excerpt) < 1024:
            active.excerpt += "\n" + original
        elif (re.search(AMOUNT, line) or DIRECTION.search(line)) and not EXCLUDE.search(line):
            yield Row(index, page, original)
        if active and DIRECTION.search(line) and re.search(AMOUNT, active.excerpt):
            yield active
            active = None
    if active:
        yield active


def parse(row, digest):
    text = clean(row.excerpt)
    if len(text) > 1024 or EXCLUDE.search(text) or len(re.findall(ISO, text)) != 1:
        return None
    match = ROW.fullmatch(text)
    if not match:
        return None
    day, description, ref, prefix, amount, direction = match.groups()
    # Bare references must be identifiable. An unlabelled integer is never money.
    if ref and not any(ch.isdigit() for ch in ref):
        description += " " + ref
        ref = None
    if not ref and not prefix and "|" not in row.excerpt:
        return None
    if re.search(AMOUNT, description) or re.search(r"\b(?:USD|EUR|GBP)\b", description, re.I):
        return None
    try:
        return Transaction(
            date=date.fromisoformat(day), merchant=description, narration=description,
            amount=amount, direction="debit" if direction.lower() in ("debit", "dr") else "credit",
            reference=ref, document_id=digest, excerpt=row.excerpt,
            page=row.page if row.page and row.page > 0 else None,
        )
    except (ValueError, InvalidOperation):
        return None


def grounded(item, row, digest):
    """Check each model field against one source occurrence, never across rows."""
    if isinstance(item, dict):
        item = [item.get("date"), item.get("description") or item.get("narration"),
                item.get("reference"), item.get("amount"), item.get("direction"), item.get("line")]
    if not isinstance(item, list) or len(item) != 6:
        return None
    day, description, ref, amount, direction, line = item
    if not all(isinstance(v, str) and v.strip() for v in (day, description, amount, direction)):
        return None
    if line not in (None, row.line) or direction.lower() not in ("debit", "credit"):
        return None
    if ref is not None and (not isinstance(ref, str) or not re.fullmatch(r"[\w/-]{3,60}", ref)):
        return None
    text = clean(row.excerpt)
    if len(text) > 1024 or EXCLUDE.search(text) or re.search(AMOUNT, description):
        return None
    # Match the supplied field boundaries against the complete source line. The
    # model can resolve unusual references and direction-before-amount layouts.
    prefix = " ".join([day, description] + ([ref] if ref else []))
    if not text.startswith(prefix + " "):
        return None
    tail = text[len(prefix) + 1:]
    marker = direction.upper()
    if tail.upper().startswith(marker + " "):
        value = tail[len(marker) + 1:]
    elif tail.upper().endswith(" " + marker):
        value = tail[:-len(marker) - 1]
    else:
        return None
    if not re.fullmatch(rf"(?:INR|Rs\.?|₹)?\s*{AMOUNT}", value, re.I):
        return None
    try:
        if round_money(value) != round_money(amount):
            return None
        return Transaction(date=date.fromisoformat(day), merchant=description,
                           narration=description, amount=value, direction=direction.lower(),
                           reference=ref, document_id=digest, excerpt=row.excerpt,
                           page=row.page if row.page and row.page > 0 else None)
    except (ValueError, TypeError, InvalidOperation):
        return None


def verify_coverage(rows, assignments, digest):
    """Verify each source occurrence independently of model order and count."""
    locations = Counter((r.page, r.line) for r in rows)
    assigned = Counter(location for location, _ in assignments)
    references = Counter(t.reference for _, t in assignments if t.reference)
    by_location = dict(assignments)
    verified = set()
    for row in rows:
        location = (row.page, row.line)
        if locations[location] != 1 or assigned[location] != 1:
            continue
        t = by_location[location]
        if t.amount is None or (t.reference and references[t.reference] > 1):
            continue
        # Rebuild the transaction at this location, including its original
        # excerpt. For alternate layouts require a full literal row match.
        expected = parse(row, digest)
        if expected is None:
            expected = grounded([t.date.isoformat(), t.narration, t.reference,
                                 str(t.amount), t.direction, row.line], row, digest)
        if expected == t:
            verified.add(location)
    return verified
