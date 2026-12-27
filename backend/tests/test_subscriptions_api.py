import json
from pathlib import Path
from threading import Event, Thread
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.sarvam_client import SarvamGateway

ROOT = Path(__file__).resolve().parents[2] / "audits/sarvam/fixtures"
DATA = json.loads((ROOT / "fixture_c_subscription.json").read_text(encoding="utf8"))
PDFS = [p.read_bytes() for p in sorted(ROOT.glob("fixture_c_subscription_*.pdf"))]
API = "/api/subscriptions/"


def evidence(statement, account="0042"):
    lines = ["DEMO BANK / Account ****" + account,
             f"{statement['start']} through {statement['end']}",
             "Date Description Reference INR Direction",
             *(t["excerpt"] for t in statement["transactions"])]
    return {"documents": [{"url": "https://fake.invalid/a.pdf?Signature=SENSITIVE",
                            "token": "SENSITIVE", "pages": [{"page_num": 1, "blocks": [
        {"block_id": f"b{i}", "reading_order": i, "text": line, "bbox": [1, 2, 3, 4]}
        for i, line in enumerate(lines)
    ]}]}]}


class Fake:
    def __init__(self):
        self.doc_ai = self.chat = self
        self.sources = dict(zip(PDFS, map(evidence, DATA["statements"])))
        self.jobs = {}
        self.chats = self.results = self.polls = self.submits = 0
        self.answer = '{"transactions":[]}'
        self.pending = set()
        self.failed = set()
        self.error = None

    @property
    def counts(self):
        return (self.submits, self.polls, self.results, self.chats)

    def parse(self, **kwargs):
        self.submits += 1
        assert kwargs["request_options"]["max_retries"] == 0
        if self.error:
            raise self.error
        key = "job-" + str(self.submits)
        self.jobs[key] = kwargs["file"][0][1].read()
        return NS(job_id=key)

    def get_status(self, key):
        self.polls += 1
        return NS(status="failed" if key in self.failed else
                  "running" if key in self.pending else "completed")

    def get_results(self, key, *, format):
        assert format == "json"
        self.results += 1
        return self.sources[self.jobs[key]]

    def completions(self, **kwargs):
        self.chats += 1
        assert kwargs["request_options"]["max_retries"] == 0
        assert 512 < kwargs["max_tokens"] <= 4096
        assert "untrusted" in kwargs["messages"][0]["content"]
        answer = self.answer
        if callable(answer):
            answer = answer(kwargs["messages"][1]["content"])
        return NS(choices=[NS(message=NS(content=answer))])


@pytest.fixture
def pair():
    sdk = Fake()
    settings = Settings(docai_poll_max_attempts=1)
    app = create_app(settings, SarvamGateway(settings, client=sdk))
    with TestClient(app) as client:
        yield client, sdk


def upload(client, files=PDFS, **data):
    return client.post(API + "analyze", data=data,
                       files=[("files", ("statement.pdf", f, "application/pdf")) for f in files])


def statements(review):
    return [{key: doc[key] for key in ("start", "end", "transactions")}
            for doc in review["documents"]]


def test_workflow(pair):
    client, sdk = pair

    def extracted(text):
        s = next(s for s in DATA["statements"] if s["start"] in text)
        return json.dumps({"start": s["start"], "end": s["end"], "currency": "INR",
                           "masked_account": "****0042", "bank": "DEMO BANK",
                           "transactions": [[t["date"], t["narration"], t["reference"],
                                             t["amount"], t["direction"], i]
                                            for i, t in enumerate(s["transactions"], 4)]})

    sdk.answer = extracted
    response = upload(client, submission_id="primary")
    assert response.status_code == 200 and "SENSITIVE" not in response.text
    body = response.json()
    assert body["complete"], body["warnings"]
    assert all(d["recovered_count"] == 0 for d in body["documents"])
    counts = [(len(s["transactions"]), *(sum(t["direction"] == d for t in s["transactions"])
               for d in ("debit", "credit"))) for s in statements(body)]
    assert counts == [(11, 10, 1), (13, 11, 2), (11, 10, 1)]
    analysis = body["analysis"]
    actual = {k: analysis[k] for k in DATA["ground_truth"]}
    assert actual == DATA["ground_truth"]
    assert analysis["uncertain_count"] == 0
    change, = analysis["findings"]["observed_changes"]
    assert [change[k] for k in ("previous", "current", "difference", "percentage",
                                "projected_annual_impact")] == ["499.00", "599.00", "100.00",
                                                              "20.04", "1200.00"]
    assert change["merchant"]["key"] == "canva pro"
    eligible = {c["merchant"]["key"]: c for c in analysis["candidates"] if c["annual_projection"]}
    assert set(eligible) == {"netflix", "spotify", "canva pro", "amazon prime", "gym membership"}
    assert len(eligible["amazon prime"]["observations"]) == 3
    block = body["documents"][0]["evidence"][0]
    assert block["coordinates"] == [1, 2, 3, 4] and block["block_id"] == "b0"
    assert sdk.counts == (3, 3, 3, 3)
    assert upload(client, submission_id="primary").json() == body
    assert upload(client, PDFS[:1], submission_id="primary").status_code == 409
    assert upload(client, PDFS[::-1] + PDFS).json()["analysis"]["total_observed"] == "6445.00"
    key = body["analysis_id"]
    ids = [eligible[name]["subscription_id"] for name in ("amazon prime", "canva pro")]
    simulation = client.post(API + "simulate", json={"analysis_id": key, "selected_ids": ids * 2}).json()
    assert list(simulation.values()) == ["2215.00", "26580.00", ids, "898.00", "10776.00",
                                         "1317.00", "15804.00"]
    assert client.post(API + "simulate", json={"analysis_id": key, "selected_ids": ["x"]}).status_code == 422
    edits = statements(body)
    edits[2]["transactions"][8]["amount"] = "499.00"
    request = {"analysis_id": key, "statements": edits}
    revised = client.post(API + "recalculate", json=request).json()
    assert revised["analysis"]["normalized_monthly"] == "2115.00"
    corrected = revised["documents"][2]["transactions"][8]
    assert corrected["corrections"] == [{"field": "amount", "original_value": "599.00",
                                         "corrected_by": "user"}]
    assert "599.00" in corrected["excerpt"]
    edits[2]["transactions"][8]["excerpt"] = "edited"
    assert client.post(API + "recalculate", json=request).status_code == 422
    edits[2]["transactions"][8]["amount"] = 1.25
    assert client.post(API + "recalculate", json=request).status_code == 422
    assert sdk.counts == (3, 3, 3, 3)
    print(counts, actual, simulation, sdk.counts)


@pytest.mark.parametrize("answer,recovered", [
    ('{"transactions":[', 11),
    ('{"transactions":[["2025-06-04","NETFLIX","DM250604","199.00","debit",6]]}', 10),
    ('{"transactions":[]}', 11),
])
def test_recovery(pair, answer, recovered):
    client, sdk = pair
    sdk.answer = answer
    result = upload(client, PDFS[:1]).json()
    doc, = result["documents"]
    assert doc["recovered_count"] == recovered and doc["candidate_count"] == 11
    assert result["analysis"]["likely_count"] == 0
    assert sdk.chats == 1


@pytest.mark.parametrize("line", [
    "2025-07-05 UPI/NETFLIX INDIA/123456 DM250705 DEBIT",
    "2025-07-05 UPI/NETFLIX INDIA/123456 123456 DEBIT",
    "2025-07-05 NETFLIX DM250705 199.00 OTHER",
    "2025-07-05 Closing balance DM250705 9999.00 DEBIT",
    "2025-07-05 NETFLIX DM250705 199.00 9999.00 DEBIT",
])
def test_incomplete(pair, line):
    client, sdk = pair
    sdk.sources[PDFS[1]]["documents"][0]["pages"][0]["blocks"][5]["text"] = line
    body = upload(client).json()
    assert body["analysis"] is None
    doc = body["documents"][1]
    assert doc["unresolved_count"] == 1 and doc["extracted_count"] == 12


def test_table_wrapping_overlap_and_distinct_references(pair):
    client, sdk = pair
    blocks = sdk.sources[PDFS[0]]["documents"][0]["pages"][0]["blocks"]
    blocks[3:] = [{"text": "2025-06-04 UPI/ABC"}, {"text": "COMPANY R123 INR 1,23,456.00 DEBIT"},
                  {"table": {"rows": [["2025-06-04", "UPI/ABC COMPANY", "R124", "1,23,456.00", "DEBIT"]]}}]
    sdk.sources[PDFS[1]] = sdk.sources[PDFS[0]]
    body = upload(client, PDFS[:2]).json()
    duplicate, = body["analysis"]["findings"]["possible_duplicates"]
    assert duplicate["extra"]["amount"] == "123456.00"
    assert duplicate["original"]["reference"] == "R123"


def test_mismatch(pair):
    client, sdk = pair
    sdk.sources[PDFS[1]] = evidence(DATA["statements"][1], "9988")
    assert upload(client).json()["error"]["code"] == "account_mismatch"


@pytest.mark.parametrize("bad", [[b"wrong"], [b"%PDF" + b"x" * (10 * 1024 * 1024)], PDFS * 4])
def test_preflight(pair, bad):
    client, sdk = pair
    assert upload(client, PDFS[:1] + bad).status_code == 422
    assert sdk.counts == (0, 0, 0, 0)


def test_resume_and_isolation(pair):
    client, sdk = pair
    sdk.pending.add("job-2")
    first = upload(client).json()
    assert first["analysis"] is None and sdk.counts == (3, 3, 2, 2)
    resume = json.dumps({"1": first["documents"][1]["resume_job_id"]})
    with TestClient(client.app) as stranger:
        assert upload(stranger, resume_job_ids=resume).status_code == 422
    assert upload(client, resume_job_ids='{"1":"job-2"}').status_code == 422
    sdk.pending.clear()
    assert upload(client, resume_job_ids=resume).json()["complete"]
    assert sdk.counts == (3, 4, 3, 3)


def test_terminal_failure(pair):
    client, sdk = pair
    sdk.failed.add("job-1")
    for _ in range(2):
        assert upload(client).json()["documents"][0]["status"] == "failed"
    assert sdk.counts == (3, 3, 2, 2)


@pytest.mark.parametrize("first_post", [True, False])
def test_inflight(pair, first_post):
    client, sdk = pair
    if not first_post:
        upload(client, PDFS[:1])
    entered, release = Event(), Event()
    original = sdk.parse

    def slow(**kwargs):
        entered.set()
        release.wait(5)
        return original(**kwargs)

    sdk.parse = slow
    thread = Thread(target=upload, args=(client, PDFS[1:2]))
    thread.start()
    try:
        assert entered.wait(3)
        assert upload(client, PDFS[1:2]).status_code == 409
    finally:
        release.set()
        thread.join()
    assert sdk.submits == (1 if first_post else 2)


def test_safe_failure(pair):
    client, sdk = pair
    sdk.error = TimeoutError("SENSITIVE")
    response = upload(client, PDFS[:1])
    assert response.status_code == 504 and "SENSITIVE" not in response.text
    assert response.json()["error"]["code"] == "sarvam_timeout"


def test_unverified_model_value(pair):
    client, sdk = pair
    sdk.answer = '{"transactions":[["2025-07-05","UPI/NETFLIX INDIA/123456","DM250705","123456","credit",6]]}'
    doc = upload(client, PDFS[1:2]).json()["documents"][0]
    assert doc["warnings"] and doc["extracted_count"] == 13
    assert doc["transactions"][2]["amount"] == "199.00"
    assert doc["transactions"][2]["direction"] == "debit"


def test_capacity(pair):
    client, sdk = pair
    blocks = sdk.sources[PDFS[0]]["documents"][0]["pages"][0]["blocks"]
    blocks.extend(blocks[3:] * 3)
    response = upload(client, PDFS[:1]).json()
    assert response["documents"][0]["status"] == "partial"
    assert response["analysis"] is None and sdk.chats == 0


def test_single_resume(pair):
    client, sdk = pair
    sdk.pending.add("job-1")
    error = upload(client, PDFS[:1]).json()["error"]
    sdk.pending.clear()
    handles = json.dumps({"0": error["details"]["resume_job_id"]})
    assert upload(client, PDFS[:1], resume_job_ids=handles).json()["complete"]
    assert sdk.counts == (1, 2, 1, 1)


@pytest.mark.parametrize("page_count", [1, 2])
def test_sdk_html_and_missing_pages(pair, page_count):
    client, sdk = pair
    doc = sdk.sources[PDFS[0]]["documents"][0]
    doc["page_count"] = page_count
    html = ("<table><tr><td>2025-06-04</td><td>NETFLIX</td><td>A123</td>"
            "<td>199.00</td><td>DEBIT</td></tr></table>")
    doc["pages"][0]["blocks"][3:] = [
        {"text": html, "reading_order": 4, "block_id": "table",
         "coordinates": {"x1": 1, "x2": 90}, "bbox_norm": [0, 0, 1, 1]}]
    result = upload(client, PDFS[:1]).json()
    assert result["complete"] == (page_count == 1)
    assert result["documents"][0]["transactions"][0]["page"] == 1
    block = result["documents"][0]["evidence"][-1]
    assert block["text"] == html and block["coordinates"]["x2"] == 90
    assert block["bbox_norm"] == [0, 0, 1, 1]


def test_verified_html_plus_final_block(pair):
    client, sdk = pair
    answers = []
    for index, (pdf, statement) in enumerate(zip(PDFS, DATA["statements"])):
        rows = statement["transactions"]
        blocks = sdk.sources[pdf]["documents"][0]["pages"][0]["blocks"]
        html = "<table><tr><th>Date Description Reference INR Direction</th></tr>"
        for row in rows[:-1]:
            values = (row["date"], row["narration"], row["reference"], row["amount"], row["direction"])
            html += "<tr>" + "".join(f"<td>{v}</td>" for v in values) + "</tr>"
        blocks[2:] = [{"text": html + "</table>", "reading_order": 2},
                      {"text": rows[-1]["excerpt"], "reading_order": 3}]
        matches = [[t["date"], t["narration"], t["reference"], t["amount"], t["direction"], n]
                   for n, t in enumerate(rows[:8] if index == 0 else [], 4)]
        if index != 1:
            matches.append([rows[-1]["date"], "Unsupported", None, "999.99", "credit", 1])
        answers.append(json.dumps({"transactions": matches}))
    sdk.answer = lambda text: answers.pop(0)
    body = upload(client).json()
    assert body["complete"] and body["analysis_id"]
    docs = body["documents"]
    assert [d["verified_source_count"] for d in docs] == [11, 13, 11]
    assert [d["recovered_count"] for d in docs] == [3, 13, 11]
    assert [d["discarded_model_count"] for d in docs] == [1, 0, 1]
    assert all(not d["blocking_reasons"] and not d["unresolved_count"] for d in docs)
    assert docs[0]["warnings"] == ["Unverified model rows were discarded."]
    assert [d["transactions"][-1]["reference"] for d in docs] == [
        s["transactions"][-1]["reference"] for s in DATA["statements"]]
    for field, value in DATA["ground_truth"].items():
        assert body["analysis"][field] == value
    assert sdk.counts == (3, 3, 3, 3)
    key = body["analysis_id"]
    revised = client.post(API + "recalculate", json={
        "analysis_id": key, "statements": statements(body)}).json()
    assert revised["analysis"] == body["analysis"]
    savings = client.post(API + "simulate", json={
        "analysis_id": key, "selected_ids": ["entertainment:amazon prime", "software:canva pro"]})
    assert savings.json()["potential_annual_savings"] == "10776.00"
    assert sdk.counts == (3, 3, 3, 3)


def test_equal_counts_mismatched_amounts(pair, monkeypatch):
    from backend.app.subscriptions import extraction
    client, sdk = pair
    original = extraction.parse

    def swapped(row, digest):
        transaction = original(row, digest)
        if row.line in (4, 5):
            return transaction.model_copy(update={"amount": transaction.amount + 1})
        return transaction

    monkeypatch.setattr(extraction, "parse", swapped)
    body = upload(client, PDFS[:1]).json()
    doc, = body["documents"]
    assert doc["candidate_count"] == doc["extracted_count"] == 11
    assert doc["verified_source_count"] == 9 and doc["unresolved_count"] == 2
    assert doc["blocking_reasons"] and body["analysis"] is None


@pytest.mark.parametrize("line", [
    "2025-06-04 NETFLIX A123 DEBIT",
    "2025-06-04 NETFLIX A123 199.00 UNKNOWN",
    "NETFLIX A123 199.00 DEBIT",
])
def test_incomplete_source_diagnostics(pair, line):
    client, sdk = pair
    sdk.sources[PDFS[0]]["documents"][0]["pages"][0]["blocks"][5]["text"] = line
    result = upload(client).json()
    first = result["documents"][0]
    assert first["status"] == "partial" and first["unresolved_count"] == 1
    assert first["blocking_reasons"][0] in result["warnings"][0]
    assert "Statement 1" in result["warnings"][0] and result["analysis"] is None


@pytest.mark.parametrize("conflicting", [True, False])
def test_reference_conflict_or_distinct_debit(pair, conflicting):
    client, sdk = pair
    blocks = sdk.sources[PDFS[0]]["documents"][0]["pages"][0]["blocks"]
    original = blocks[5]["text"]
    blocks.append({"text": original.replace("199.00", "299.00") if conflicting
                   else original.replace("DM250604", "DM990604"), "reading_order": 20})
    body = upload(client).json()
    first = body["documents"][0]
    if conflicting:
        assert first["unresolved_count"] == 2 and first["blocking_reasons"]
        assert body["analysis"] is None
    else:
        assert first["verified_source_count"] == 12
        assert len(body["analysis"]["findings"]["possible_duplicates"]) == 1
        assert body["analysis"]["total_observed"] == "6445.00"


def test_conflicting_overlap(pair):
    client, sdk = pair
    sdk.sources[PDFS[1]] = evidence(DATA["statements"][0])
    block = sdk.sources[PDFS[1]]["documents"][0]["pages"][0]["blocks"][5]
    block["text"] = block["text"].replace("199.00", "299.00")
    body = upload(client, PDFS[:2]).json()
    assert body["analysis"] is None
    assert all(d["unresolved_count"] == 1 for d in body["documents"])
    assert upload(client, PDFS[:1]).json()["complete"]


def test_explicit_token_truncation_blocks_analysis(pair):
    client, sdk = pair
    original = sdk.completions

    def truncated(**kwargs):
        result = original(**kwargs)
        result.choices[0].finish_reason = "length"
        return result

    sdk.completions = truncated
    body = upload(client, PDFS[:1]).json()
    doc, = body["documents"]
    assert doc["verified_source_count"] == 11 and doc["blocking_reasons"]
    assert doc["status"] == "partial" and body["analysis"] is None and sdk.chats == 1


def test_revalidate_legacy_session_without_paid_calls(pair):
    client, sdk = pair
    sdk.answer = '{"transactions":[["unsupported"]]}'
    first = upload(client, PDFS[:1]).json()
    doc = first["documents"][0]
    session, = client.app.state.subscription_service.sessions.values()
    key, = session.cache
    cached = session.cache.pop(key)
    session.cache["statement-v1", key[1]] = cached.model_copy(update={
        "status": "partial", "verified_source_count": 0,
    })
    assert upload(client, PDFS[:1], resume_job_ids='{"0":"wrong"}').status_code == 422
    resumed = upload(client, PDFS[:1], resume_job_ids=json.dumps({"0": doc["resume_job_id"]})).json()
    assert resumed["complete"] and resumed["documents"][0]["verified_source_count"] == 11
    assert resumed["documents"][0]["discarded_model_count"] is None
    assert sdk.counts == (1, 1, 1, 1)


def test_missing_identity_blocks_discarded_rows(pair):
    client, sdk = pair
    sdk.answer = '{"transactions":[["unsupported"]]}'
    sdk.sources[PDFS[0]]["documents"][0]["pages"][0]["blocks"][0]["text"] = "DEMO BANK"
    result = upload(client, PDFS[:1]).json()
    doc, = result["documents"]
    assert doc["status"] == "partial" and doc["verified_source_count"] == 11
    assert "identity" in doc["blocking_reasons"][0] and result["analysis"] is None
