import re
from datetime import date

from ..errors import SarvamError
from .evidence import blocks, incomplete
from .models import Document
from .recovery import (
    ACCOUNT, BANK, PERIOD, candidates, clean, grounded, lines_of, parse, verify_coverage,
)


DISCARDED = "Unverified model rows were discarded."


def extract(gateway, results, digest, handle, *, previous: Document | None = None):
    evidence = previous.evidence if previous else tuple(blocks(results))
    lines = list(lines_of(evidence))
    text = "\n".join(line for _, line in lines)
    numbered = "\n".join(f"{i}: {line}" for i, (_, line) in enumerate(lines, 1))
    rows = list(candidates(lines))
    warnings = []
    blockers = []
    missing_pages = incomplete(results)
    if missing_pages:
        blockers.append("Document AI reported partial results or missing pages.")
    model = {}
    error = None
    limited = len(rows) > 40 or len(numbered) > 60000
    if limited:
        blockers.append("Statement exceeds the single-call limit of 40 rows or 60000 characters.")
    elif previous:
        # v1 retained evidence and reconciled transactions, but no raw model output.
        # Treat cached rows as proposals and revalidate them without a paid call.
        model = {"bank": previous.bank, "transactions": [
            [t.date.isoformat(), t.narration, t.reference, str(t.amount), t.direction, None]
            for t in previous.transactions
        ]}
        warnings.extend(previous.warnings)
        error = previous.error_code
        if previous.status != "complete" and previous.warnings != (DISCARDED,):
            blockers.extend(previous.warnings or ("Previous extraction was incomplete.",))
    elif text.strip():
        try:
            model = gateway.extract_statement(numbered, len(rows))
        except SarvamError as exc:
            error = exc.code
            if error == "statement_truncated":
                blockers.append("The model reported truncated extraction.")
            else:
                warnings.append("Model extraction unavailable. Only verified source rows are shown.")

    periods = set(PERIOD.findall(clean(text)))
    start = end = None
    if len(periods) == 1:
        try:
            first, last = next(iter(periods))
            if first <= last:
                start, end = date.fromisoformat(first), date.fromisoformat(last)
        except ValueError:
            pass
    if not start:
        blockers.append("Statement period missing, invalid or conflicting.")
    accounts = set(ACCOUNT.findall(text))
    banks = {b.strip().upper() for b in BANK.findall(text)}
    conflict = len(accounts) > 1 or len(banks) > 1
    if conflict:
        blockers.append("Conflicting account or bank identifiers.")
    elif not accounts:
        blockers.append("Statement account identity could not be verified.")
    bank = next(iter(banks)) if len(banks) == 1 else None
    if not bank and isinstance(model.get("bank"), str):
        name = model["bank"].strip()
        if name and name in text.splitlines() and len(name) <= 80:
            bank = name.upper()
    inr = bool(re.search(r"\bINR\b|₹|\bRs\.", text, re.I)) and not re.search(
        r"\b(?:USD|EUR|GBP)\b", text, re.I)
    if not inr:
        blockers.append("INR currency could not be verified.")

    proposed = list(model.get("transactions", []))
    unsafe_layout = bool(re.search(r"(?im)^.*\b(?:date|reference)\b.*\bbalance\b", text))
    if unsafe_layout:
        blockers.append("Running balance columns require manual review.")
    assignments = []
    recovered = 0
    for row in rows:
        if not inr or unsafe_layout:
            continue
        source = parse(row, digest)
        for i, item in enumerate(proposed):
            transaction = grounded(item, row, digest)
            if transaction and (source is None or transaction == source):
                proposed.pop(i)
                break
        else:
            transaction = source
            if transaction and (not start or start <= transaction.date <= end):
                recovered += 1
        if not transaction or (start and not start <= transaction.date <= end):
            continue
        assignments.append(((row.page, row.line), transaction))
    transactions = [t for _, t in assignments]
    if proposed and previous:
        blockers.append("Cached transactions do not match the original source.")
    elif proposed:
        warnings.append(DISCARDED)
    verified = verify_coverage(rows, assignments, digest)
    unresolved = len(rows) - len(verified)
    if len(verified) != len(assignments):
        blockers.append("Transaction references repeat or extracted values conflict with source rows.")
    if unresolved:
        blockers.append("Some source rows are ambiguous, incomplete or outside the period.")
    if not transactions:
        blockers.append("No verifiable transactions found.")
        status = "insufficient_evidence"
    elif blockers:
        status = "partial"
    else:
        status = "complete"
    return Document(
        document_id=digest, resume_job_id=handle, status=status,
        warnings=tuple(dict.fromkeys(warnings + blockers)),
        blocking_reasons=blockers, verified_source_count=len(verified),
        discarded_model_count=None if previous else len(proposed),
        error_code=error, start=start, end=end, bank=bank,
        masked_account="****" + next(iter(accounts)) if len(accounts) == 1 else None,
        currency="INR" if inr else None, transactions=transactions,
        extracted_count=len(transactions), candidate_count=len(rows) if rows else None,
        recovered_count=previous.recovered_count if previous else recovered,
        unresolved_count=unresolved,
        evidence_available=bool(evidence), evidence=evidence,
    )
