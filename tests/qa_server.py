"""Loopback-only Stage 6 integration server. Start via integration.cjs."""
import json
import logging
import socket
import sys
from pathlib import Path

import uvicorn

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / "backend/tests")]


def offline(*args, **kwargs):
    raise AssertionError("Outbound traffic disabled during QA")


connect = socket.socket.connect


def local_connect(sock, addr):
    if addr[0] not in ("127.0.0.1", "::1"):
        offline()
    return connect(sock, addr)


socket.socket.connect = local_connect  # Windows asyncio uses a loopback socket pair.
socket.create_connection = socket.getaddrinfo = offline
from backend.app import sarvam_client
from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.sarvam_client import SarvamGateway
import test_subscriptions_api as subs
import test_offers_api as offers
import test_bills_api as bills

sarvam_client.build_sdk_client = offline


def extract(text):
    s = next(s for s in subs.DATA["statements"] if s["start"] in text)
    return json.dumps({"start": s["start"], "end": s["end"], "currency": "INR",
                       "masked_account": "****0042", "bank": "DEMO BANK",
                       "transactions": [[t["date"], t["narration"], t["reference"],
                                         t["amount"], t["direction"], i]
                                        for i, t in enumerate(s["transactions"], 4)]})


sdk = subs.Fake()
logging.disable(logging.INFO)
sdk.answer = extract
settings = Settings(sarvam_api_key="fake-qa", cors_origins=[sys.argv[1]])
app = create_app(settings, SarvamGateway(settings, client=sdk))
app.state.offer_service = offers.scenario_app()[0].app.state.offer_service
app.state.bill_service = bills.make_client()[0].app.state.bill_service


@app.get("/qa/counts")
def counts():
    return sdk.counts


with socket.socket() as listener:
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    print(listener.getsockname()[1], flush=True)
    uvicorn.Server(uvicorn.Config(app, log_level="error")).run(sockets=[listener])
