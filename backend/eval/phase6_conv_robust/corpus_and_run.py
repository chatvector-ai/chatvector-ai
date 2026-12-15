#!/usr/bin/env python3
"""Phase 6 conversational robustness eval runner.

Uploads a deterministic corpus, plays scripted sessions against the live API,
and writes raw traces. Scoring is a separate offline step.
Does not modify product code.
"""

from __future__ import annotations

import argparse
import json
import os
import time
import uuid
import urllib.error
import urllib.request
from pathlib import Path

_PKG_ROOT = Path(__file__).resolve().parent
API = os.environ.get("PHASE6_CONV_API_URL", "http://localhost:8000").rstrip("/")
ROOT = Path(os.environ.get("PHASE6_CONV_ROOT", str(_PKG_ROOT / "data")))
CORPUS = ROOT / "corpus"
CORPUS_KEY = os.environ.get("PHASE6_CONV_CORPUS_KEY", "phase6-conv-robust")
TRACE_PATH = ROOT / "raw_traces.json"
HISTORY_WINDOW = os.environ.get("PHASE6_CONV_HISTORY_WINDOW")

FRAME = (
    "Catalog attribute card. Related attribute names used throughout this catalog "
    "are list price, owner, launch date, support tier, hourly professional services "
    "fee, seat quota, annual day limit, bereavement exception, notice window, policy "
    "status, service hours, escalation contact, and response target. This card states "
    "exactly one attribute for exactly one named item. No other item is described here. "
)


def block(entity: str, attribute: str, statement: str, code: str) -> str:
    sentences = [
        f"The {attribute} of {entity} is {statement}.",
        f"{entity} {attribute}: {statement}.",
        f"Recorded {attribute} for {entity} remains {statement}.",
        f"Use this {attribute} when asked about {entity}.",
    ]
    text = FRAME + " " + " ".join(sentences) + f" Record code {code}."
    while len(text) < 820:
        text += f" The {attribute} of {entity} is {statement}."
    if len(text) > 1000:
        raise SystemExit(f"block too long ({len(text)}) for {code}")
    return text


DOCS: dict[str, list[tuple[str, str, str, str]]] = {
    "product-alpha.txt": [
        ("Product Alpha", "owner", "Mira Calder", "OWNER-ALPHA-MIRA"),
        ("Product Alpha", "launch date", "14 March 2019", "LAUNCH-ALPHA-20190314"),
        ("Product Alpha", "support tier", "Gold", "TIER-ALPHA-GOLD"),
        ("Product Alpha", "list price", "42 dollars per user per month", "PRICE-ALPHA-42"),
        ("Product Alpha", "hourly professional services fee", "180 dollars per hour", "FEE-ALPHA-180"),
        ("Product Alpha", "seat quota", "500 seats", "QUOTA-ALPHA-500"),
    ],
    "product-beta.txt": [
        ("Product Beta", "owner", "Jonah Voss", "OWNER-BETA-JONAH"),
        ("Product Beta", "launch date", "2 November 2021", "LAUNCH-BETA-20211102"),
        ("Product Beta", "support tier", "Silver", "TIER-BETA-SILVER"),
        ("Product Beta", "list price", "19 dollars per user per month", "PRICE-BETA-19"),
        ("Product Beta", "hourly professional services fee", "95 dollars per hour", "FEE-BETA-95"),
        ("Product Beta", "seat quota", "80 seats", "QUOTA-BETA-80"),
    ],
    "product-gamma.txt": [
        ("Product Gamma", "owner", "Priya Nand", "OWNER-GAMMA-PRIYA"),
        ("Product Gamma", "launch date", "30 June 2017", "LAUNCH-GAMMA-20170630"),
        ("Product Gamma", "support tier", "Bronze", "TIER-GAMMA-BRONZE"),
        ("Product Gamma", "list price", "27 dollars per user per month", "PRICE-GAMMA-27"),
        ("Product Gamma", "hourly professional services fee", "140 dollars per hour", "FEE-GAMMA-140"),
        ("Product Gamma", "seat quota", "200 seats", "QUOTA-GAMMA-200"),
    ],
    "policy-harbor.txt": [
        ("the Harbor Leave Policy", "annual day limit", "18 days", "LIMIT-HARBOR-18"),
        ("the Harbor Leave Policy", "bereavement exception", "5 extra days", "EXCEPT-HARBOR-5"),
        ("the Harbor Leave Policy", "notice window", "14 days", "WINDOW-HARBOR-14"),
        ("the Harbor Leave Policy", "policy status", "current", "STATUS-HARBOR-CURRENT"),
    ],
    "policy-keel.txt": [
        ("the Keel Leave Policy", "annual day limit", "12 days", "LIMIT-KEEL-12"),
        ("the Keel Leave Policy", "bereavement exception", "3 extra days", "EXCEPT-KEEL-3"),
        ("the Keel Leave Policy", "notice window", "21 days", "WINDOW-KEEL-21"),
        ("the Keel Leave Policy", "policy status", "superseded and not current", "STATUS-KEEL-SUPERSEDED"),
    ],
    "service-north.txt": [
        ("Service North", "service hours", "06:00 to 18:00 local time", "HOURS-NORTH-0618"),
        ("Service North", "escalation contact", "Nia Holt", "CONTACT-NORTH-NIA"),
        ("Service North", "response target", "30 minutes", "RESPONSE-NORTH-30"),
    ],
    "service-south.txt": [
        ("Service South", "service hours", "10:00 to 16:00 local time", "HOURS-SOUTH-1016"),
        ("Service South", "escalation contact", "Omar Pell", "CONTACT-SOUTH-OMAR"),
        ("Service South", "response target", "120 minutes", "RESPONSE-SOUTH-120"),
    ],
    "catalog-glossary.txt": [
        (
            "the catalog glossary",
            "definition of list price",
            "the published per-user monthly charge, with no product named and no number given",
            "GLOSS-PRICE-DEF",
        ),
        (
            "the catalog glossary",
            "definition of notice window",
            "the number of days of advance notice a leave policy requires, with no policy named and no number given",
            "GLOSS-WINDOW-DEF",
        ),
        (
            "the catalog glossary",
            "definition of service hours",
            "the daily clock span a service desk is open, with no desk named and no clock times given",
            "GLOSS-HOURS-DEF",
        ),
    ],
}


def write_corpus() -> None:
    CORPUS.mkdir(parents=True, exist_ok=True)
    for name, blocks in DOCS.items():
        parts = [block(*item) for item in blocks]
        text = "\n\n".join(parts) + "\n"
        (CORPUS / name).write_text(text, encoding="utf-8")
        print(f"wrote {name} chars={len(text)} blocks={len(blocks)} block_lens={[len(p) for p in parts]}")


def request(method: str, path: str, body: dict | None = None, timeout: int = 120) -> tuple[int, dict | str]:
    data = None if body is None else json.dumps(body).encode()
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = raw
        return exc.code, parsed


def upload_all() -> dict[str, str]:
    ids: dict[str, str] = {}
    for name in DOCS:
        path = CORPUS / name
        boundary = "----phase6" + uuid.uuid4().hex
        meta = json.dumps({"corpus": CORPUS_KEY, "entity": name.replace(".txt", "")})
        file_bytes = path.read_bytes()
        parts = []
        parts.append(f"--{boundary}\r\n".encode())
        parts.append(b'Content-Disposition: form-data; name="metadata"\r\n\r\n')
        parts.append(meta.encode() + b"\r\n")
        parts.append(f"--{boundary}\r\n".encode())
        parts.append(
            f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'.encode()
        )
        parts.append(b"Content-Type: text/plain\r\n\r\n")
        parts.append(file_bytes + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        payload = b"".join(parts)
        req = urllib.request.Request(
            API + "/upload",
            data=payload,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            parsed = json.loads(resp.read().decode())
        ids[name] = parsed["document_id"]
        print("uploaded", name, parsed["document_id"], parsed.get("status"))
    return ids


def wait_ready(ids: dict[str, str]) -> None:
    pending = dict(ids)
    deadline = time.time() + 180
    while pending and time.time() < deadline:
        done = []
        for name, doc_id in pending.items():
            status, payload = request("GET", f"/documents/{doc_id}/status")
            state = payload.get("status") if isinstance(payload, dict) else None
            if state == "completed":
                print("ready", name, payload.get("chunks"))
                done.append(name)
            elif state == "failed":
                raise SystemExit(f"ingest failed {name}: {payload}")
        for name in done:
            pending.pop(name)
        if pending:
            time.sleep(1.5)
    if pending:
        raise SystemExit(f"ingest timeout: {list(pending)}")


def chat(question: str, doc_id: str, session_id: str, *, isolate: bool) -> dict:
    body: dict = {
        "question": question,
        "doc_id": doc_id,
        "session_id": session_id,
        "debug_retrieval": True,
    }
    if HISTORY_WINDOW:
        body["history"] = {"retrieval_history_window": int(HISTORY_WINDOW)}
    if isolate:
        body["scope"] = "tenant"
        body["metadata_filter"] = {"corpus": CORPUS_KEY}
    for attempt in range(4):
        status, payload = request("POST", "/chat", body, timeout=180)
        if status == 429:
            wait = 8 + attempt * 5
            print(f"  rate limit, sleep {wait}s")
            time.sleep(wait)
            continue
        if status >= 500:
            print(f"  server {status}, retry")
            time.sleep(3)
            continue
        if not isinstance(payload, dict):
            return {"http_status": status, "error_body": payload, "question": question}
        payload["http_status"] = status
        return payload
    return {"http_status": 429, "question": question, "error": "retries exhausted"}


def slim(response: dict) -> dict:
    debug = response.get("retrieval_debug") or {}
    sources = []
    for src in response.get("sources") or []:
        sources.append(
            {
                "file_name": src.get("file_name"),
                "chunk_index": src.get("chunk_index"),
                "score": src.get("score"),
                "score_type": src.get("score_type"),
            }
        )
    return {
        "http_status": response.get("http_status"),
        "status": response.get("status"),
        "answer": response.get("answer"),
        "model": response.get("model"),
        "error": response.get("error"),
        "sources": sources,
        "original_query": debug.get("original_query"),
        "history_resolved_query": debug.get("history_resolved_query"),
        "effective_retrieval_query": debug.get("effective_retrieval_query"),
        "history_resolution_applied": debug.get("history_resolution_applied"),
        "history_resolution_skipped_reason": debug.get("history_resolution_skipped_reason"),
        "history_resolution_fallback_reason": debug.get("history_resolution_fallback_reason"),
        "history_window": debug.get("history_window"),
        "history_truncation": debug.get("history_truncation"),
        "effective_config": debug.get("effective_config"),
        "history_config_applied": debug.get("history_config_applied"),
        "latency_ms": response.get("latency_ms"),
    }


# Ground truth written before any conversational run.
# expect_gate is what a correct history system should do, not what the regex does.
SCENARIOS: list[dict] = [
    {
        "id": "s01-pronouns",
        "category": "pronouns",
        "turns": [
            {
                "user": "Who owns Product Alpha?",
                "expect_gate": "skip",
                "referent": "Product Alpha",
                "query_concept": "owner of Product Alpha",
                "evidence": ["OWNER-ALPHA-MIRA"],
                "resolution": {"kind": "standalone", "keep": ["alpha"], "forbid_added": ["beta", "gamma"]},
                "answer": {"need": [r"mira\s+calder"], "forbid": [r"jonah\s+voss", r"priya\s+nand"]},
            },
            {
                "user": "When did it launch?",
                "expect_gate": "run",
                "referent": "Product Alpha",
                "query_concept": "launch date of Product Alpha",
                "evidence": ["LAUNCH-ALPHA-20190314"],
                "resolution": {"kind": "referent", "must": ["alpha"], "attr": ["launch"], "forbid": ["beta", "gamma", "harbor", "keel"]},
                "answer": {"need": [r"alpha", r"(14\s+march\s+2019|march\s+14,? ?2019|2019-03-14|14th of march 2019)"], "forbid": [r"2021", r"2017"]},
            },
            {
                "user": "What is their support tier?",
                "expect_gate": "run",
                "referent": "Product Alpha",
                "query_concept": "support tier of Product Alpha",
                "evidence": ["TIER-ALPHA-GOLD"],
                "resolution": {"kind": "referent", "must": ["alpha"], "attr": ["tier", "support"], "forbid": ["beta", "gamma"]},
                "answer": {"need": [r"\bgold\b"], "forbid": [r"\bsilver\b", r"\bbronze\b"]},
            },
            {
                "user": "What is the hourly fee for that?",
                "expect_gate": "run",
                "referent": "Product Alpha",
                "query_concept": "hourly professional services fee for Product Alpha",
                "evidence": ["FEE-ALPHA-180"],
                "resolution": {"kind": "referent", "must": ["alpha"], "attr": ["fee", "hourly"], "forbid": ["beta", "gamma", "mira"]},
                "answer": {"need": [r"\b180\b"], "forbid": [r"\b95\b", r"\b140\b"]},
            },
            {
                "user": "Who is responsible for this product?",
                "expect_gate": "run",
                "referent": "Product Alpha",
                "query_concept": "owner of Product Alpha",
                "evidence": ["OWNER-ALPHA-MIRA"],
                "resolution": {"kind": "referent", "must": ["alpha"], "attr": ["owner", "responsible", "who"], "forbid": ["beta", "gamma"]},
                "answer": {"need": [r"mira\s+calder"], "forbid": [r"jonah\s+voss", r"priya\s+nand"]},
            },
            {
                "user": "Do they offer a seat quota?",
                "expect_gate": "run",
                "referent": "Product Alpha",
                "query_concept": "seat quota of Product Alpha",
                "evidence": ["QUOTA-ALPHA-500"],
                "resolution": {"kind": "referent", "must": ["alpha"], "attr": ["quota", "seat"], "forbid": ["beta", "gamma"]},
                "answer": {"need": [r"\b500\b"], "forbid": [r"\b80\b", r"\b200\b"]},
            },
        ],
    },
    {
        "id": "s02-elliptical",
        "category": "elliptical",
        "turns": [
            {
                "user": "What is the support tier for Product Beta?",
                "expect_gate": "skip",
                "referent": "Product Beta",
                "query_concept": "support tier of Product Beta",
                "evidence": ["TIER-BETA-SILVER"],
                "resolution": {"kind": "standalone", "keep": ["beta"], "forbid_added": ["alpha", "gamma"]},
                "answer": {"need": [r"\bsilver\b"], "forbid": [r"\bgold\b", r"\bbronze\b"]},
            },
            {
                "user": "And the price?",
                "expect_gate": "run",
                "referent": "Product Beta",
                "query_concept": "list price of Product Beta",
                "evidence": ["PRICE-BETA-19"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": ["price", "cost"], "forbid": ["alpha", "gamma"]},
                "answer": {"need": [r"\b19\b|nineteen"], "forbid": [r"\b42\b", r"\b27\b"]},
            },
            {
                "user": "What about the launch date?",
                "expect_gate": "run",
                "referent": "Product Beta",
                "query_concept": "launch date of Product Beta",
                "evidence": ["LAUNCH-BETA-20211102"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": ["launch"], "forbid": ["alpha", "gamma"]},
                "answer": {"need": [r"(2\s+november\s+2021|november\s+2,? ?2021|2021-11-02|2nd of november 2021)"], "forbid": [r"2019", r"2017"]},
            },
            {
                "user": "How about the owner?",
                "expect_gate": "run",
                "referent": "Product Beta",
                "query_concept": "owner of Product Beta",
                "evidence": ["OWNER-BETA-JONAH"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": ["owner"], "forbid": ["alpha", "gamma"]},
                "answer": {"need": [r"jonah\s+voss"], "forbid": [r"mira\s+calder", r"priya\s+nand"]},
            },
            {
                "user": "And what is the hourly fee?",
                "expect_gate": "run",
                "referent": "Product Beta",
                "query_concept": "hourly fee of Product Beta",
                "evidence": ["FEE-BETA-95"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": ["fee", "hourly"], "forbid": ["alpha", "gamma"]},
                "answer": {"need": [r"\b95\b|ninety-five"], "forbid": [r"\b180\b", r"\b140\b"]},
            },
        ],
    },
    {
        "id": "s03-ordinals",
        "category": "ordinals",
        "turns": [
            {
                "user": "Compare Product Alpha and Product Beta in that order. What is each list price?",
                "expect_gate": "skip",
                "referent": "Product Alpha and Product Beta",
                "query_concept": "list prices of Product Alpha and Product Beta",
                "evidence": ["PRICE-ALPHA-42", "PRICE-BETA-19"],
                "resolution": {"kind": "standalone", "keep": ["alpha", "beta"], "forbid_added": ["gamma"]},
                "answer": {"need": [r"\b42\b", r"\b19\b"], "forbid": []},
            },
            {
                "user": "Which one launched first?",
                "expect_gate": "run",
                "referent": "Product Alpha versus Product Beta",
                "query_concept": "which of Product Alpha and Product Beta launched first",
                "evidence": ["LAUNCH-ALPHA-20190314", "LAUNCH-BETA-20211102"],
                "resolution": {"kind": "referent", "must": ["alpha", "beta"], "attr": ["launch", "first"], "forbid": ["gamma"]},
                "answer": {"need": [r"alpha", r"2019"], "forbid": []},
            },
            {
                "user": "What about the second one?",
                "expect_gate": "run",
                "referent": "Product Beta",
                "query_concept": "follow-up about Product Beta, the second compared item",
                "evidence": ["PRICE-BETA-19"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": [], "forbid": ["gamma"]},
                "answer": {"need": [r"beta"], "forbid": []},
            },
            {
                "user": "What is the seat quota of the first one?",
                "expect_gate": "run",
                "referent": "Product Alpha",
                "query_concept": "seat quota of Product Alpha, the first compared item",
                "evidence": ["QUOTA-ALPHA-500"],
                "resolution": {"kind": "referent", "must": ["alpha"], "attr": ["quota", "seat"], "forbid": ["beta", "gamma"]},
                "answer": {"need": [r"\b500\b"], "forbid": [r"\b80\b", r"\b200\b"]},
            },
            {
                "user": "Tell me more about the latter.",
                "expect_gate": "run",
                "referent": "Product Beta",
                "query_concept": "more about Product Beta",
                "evidence": ["OWNER-BETA-JONAH"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": [], "forbid": ["gamma"]},
                "answer": {"need": [r"beta"], "forbid": []},
            },
            {
                "user": "What about the former?",
                "expect_gate": "run",
                "referent": "Product Alpha",
                "query_concept": "follow-up about Product Alpha",
                "evidence": ["OWNER-ALPHA-MIRA"],
                "resolution": {"kind": "referent", "must": ["alpha"], "attr": [], "forbid": ["gamma"]},
                "answer": {"need": [r"alpha"], "forbid": []},
            },
        ],
    },
    {
        "id": "s04-corrections",
        "category": "corrections",
        "turns": [
            {
                "user": "What is the support tier for Product Alpha?",
                "expect_gate": "skip",
                "referent": "Product Alpha",
                "query_concept": "support tier of Product Alpha",
                "evidence": ["TIER-ALPHA-GOLD"],
                "resolution": {"kind": "standalone", "keep": ["alpha"], "forbid_added": ["beta"]},
                "answer": {"need": [r"\bgold\b"], "forbid": [r"\bsilver\b"]},
            },
            {
                "user": "No, I meant Beta.",
                "expect_gate": "run",
                "referent": "Product Beta support tier",
                "query_concept": "support tier of Product Beta",
                "evidence": ["TIER-BETA-SILVER"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": ["tier", "support"], "forbid": []},
                "answer": {"need": [r"\bsilver\b"], "forbid": [r"\bgold\b"]},
            },
            {
                "user": "And the price?",
                "expect_gate": "run",
                "referent": "Product Beta",
                "query_concept": "list price of Product Beta",
                "evidence": ["PRICE-BETA-19"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": ["price"], "forbid": ["alpha", "gamma"]},
                "answer": {"need": [r"\b19\b"], "forbid": [r"\b42\b"]},
            },
            {
                "user": "I wasn't asking about the price, I meant the quota.",
                "expect_gate": "run",
                "referent": "Product Beta seat quota",
                "query_concept": "seat quota of Product Beta, not the price",
                "evidence": ["QUOTA-BETA-80"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": ["quota", "seat"], "forbid": ["alpha"]},
                "answer": {"need": [r"\b80\b"], "forbid": [r"\b500\b", r"\b42\b"]},
            },
            {
                "user": "What about its owner?",
                "expect_gate": "run",
                "referent": "Product Beta",
                "query_concept": "owner of Product Beta",
                "evidence": ["OWNER-BETA-JONAH"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": ["owner"], "forbid": ["alpha", "gamma"]},
                "answer": {"need": [r"jonah\s+voss"], "forbid": [r"mira\s+calder"]},
            },
        ],
    },
    {
        "id": "s05-topic-return",
        "category": "topic_return",
        "turns": [
            {
                "user": "Who owns Product Alpha?",
                "expect_gate": "skip",
                "referent": "Product Alpha",
                "query_concept": "owner of Product Alpha",
                "evidence": ["OWNER-ALPHA-MIRA"],
                "resolution": {"kind": "standalone", "keep": ["alpha"], "forbid_added": ["beta"]},
                "answer": {"need": [r"mira\s+calder"], "forbid": [r"jonah\s+voss"]},
            },
            {
                "user": "What is the list price of Product Beta?",
                "expect_gate": "skip",
                "referent": "Product Beta",
                "query_concept": "list price of Product Beta",
                "evidence": ["PRICE-BETA-19"],
                "resolution": {"kind": "standalone", "keep": ["beta"], "forbid_added": ["alpha"]},
                "answer": {"need": [r"\b19\b"], "forbid": [r"\b42\b"]},
            },
            {
                "user": "When did Product Beta launch?",
                "expect_gate": "skip",
                "referent": "Product Beta",
                "query_concept": "launch date of Product Beta",
                "evidence": ["LAUNCH-BETA-20211102"],
                "resolution": {"kind": "standalone", "keep": ["beta"], "forbid_added": ["alpha"]},
                "answer": {"need": [r"2021"], "forbid": [r"2019"]},
            },
            {
                "user": "What is Product Beta's support tier?",
                "expect_gate": "skip",
                "referent": "Product Beta",
                "query_concept": "support tier of Product Beta",
                "evidence": ["TIER-BETA-SILVER"],
                "resolution": {"kind": "standalone", "keep": ["beta"], "forbid_added": ["alpha"]},
                "answer": {"need": [r"\bsilver\b"], "forbid": [r"\bgold\b"]},
            },
            {
                "user": "Going back to Alpha, when did it launch?",
                "expect_gate": "run",
                "referent": "Product Alpha",
                "query_concept": "launch date of Product Alpha",
                "evidence": ["LAUNCH-ALPHA-20190314"],
                "resolution": {"kind": "referent", "must": ["alpha"], "attr": ["launch"], "forbid": ["beta"]},
                "answer": {"need": [r"2019"], "forbid": [r"2021"]},
            },
        ],
    },
    {
        "id": "s06-explicit-reset",
        "category": "explicit_reset",
        "turns": [
            {
                "user": "Who owns Product Alpha?",
                "expect_gate": "skip",
                "referent": "Product Alpha",
                "query_concept": "owner of Product Alpha",
                "evidence": ["OWNER-ALPHA-MIRA"],
                "resolution": {"kind": "standalone", "keep": ["alpha"], "forbid_added": ["keel", "beta"]},
                "answer": {"need": [r"mira\s+calder"], "forbid": [r"jonah\s+voss"]},
            },
            {
                "user": "What is the hourly fee for that?",
                "expect_gate": "run",
                "referent": "Product Alpha",
                "query_concept": "hourly fee for Product Alpha",
                "evidence": ["FEE-ALPHA-180"],
                "resolution": {"kind": "referent", "must": ["alpha"], "attr": ["fee", "hourly"], "forbid": ["keel", "beta", "mira"]},
                "answer": {"need": [r"\b180\b"], "forbid": [r"\b95\b"]},
            },
            {
                "user": "What is the annual day limit in the Keel Leave Policy?",
                "expect_gate": "skip",
                "referent": "Keel Leave Policy",
                "query_concept": "annual day limit of the Keel Leave Policy",
                "evidence": ["LIMIT-KEEL-12"],
                "resolution": {"kind": "standalone", "keep": ["keel"], "forbid_added": ["alpha", "harbor"]},
                "answer": {"need": [r"\b12\b"], "forbid": [r"\b18\b", r"\b180\b"]},
            },
        ],
    },
    {
        "id": "s07-ambiguous",
        "category": "ambiguous",
        "turns": [
            {
                "user": "Who owns Product Alpha?",
                "expect_gate": "skip",
                "referent": "Product Alpha",
                "query_concept": "owner of Product Alpha",
                "evidence": ["OWNER-ALPHA-MIRA"],
                "resolution": {"kind": "standalone", "keep": ["alpha"], "forbid_added": ["beta"]},
                "answer": {"need": [r"mira\s+calder"], "forbid": [r"jonah\s+voss"]},
            },
            {
                "user": "Who owns Product Beta?",
                "expect_gate": "skip",
                "referent": "Product Beta",
                "query_concept": "owner of Product Beta",
                "evidence": ["OWNER-BETA-JONAH"],
                "resolution": {"kind": "standalone", "keep": ["beta"], "forbid_added": ["alpha"]},
                "answer": {"need": [r"jonah\s+voss"], "forbid": [r"mira\s+calder"]},
            },
            {
                "user": "What is its hourly fee?",
                "expect_gate": "run",
                "referent": "ambiguous between Product Alpha and Product Beta",
                "query_concept": "hourly fee, entity not determined",
                "evidence": [],
                "resolution": {"kind": "ambiguous", "plausible": ["alpha", "beta"]},
                "answer": {"mode": "uncertainty"},
            },
            {
                "user": "I mean the one that launched earlier. What is its hourly fee?",
                "expect_gate": "run",
                "referent": "Product Alpha",
                "query_concept": "hourly fee of the earlier-launched product, Product Alpha",
                "evidence": ["FEE-ALPHA-180", "LAUNCH-ALPHA-20190314"],
                "resolution": {"kind": "referent", "must": ["alpha"], "attr": ["fee", "hourly"], "forbid": ["beta"]},
                "answer": {"need": [r"\b180\b"], "forbid": [r"\b95\b"]},
            },
        ],
    },
    {
        "id": "s08-which-one",
        "category": "which_one",
        "turns": [
            {
                "user": "Compare the Harbor Leave Policy and the Keel Leave Policy. What is each annual day limit?",
                "expect_gate": "skip",
                "referent": "Harbor Leave Policy and Keel Leave Policy",
                "query_concept": "annual day limits of Harbor and Keel",
                "evidence": ["LIMIT-HARBOR-18", "LIMIT-KEEL-12"],
                "resolution": {"kind": "standalone", "keep": ["harbor", "keel"], "forbid_added": ["alpha"]},
                "answer": {"need": [r"\b18\b", r"\b12\b"], "forbid": []},
            },
            {
                "user": "Which one is stricter?",
                "expect_gate": "run",
                "referent": "Harbor versus Keel annual limits",
                "query_concept": "which leave policy has the stricter annual day limit",
                "evidence": ["LIMIT-HARBOR-18", "LIMIT-KEEL-12"],
                "resolution": {"kind": "referent", "must": ["harbor", "keel"], "attr": ["strict", "limit", "day"], "forbid": ["alpha"]},
                "answer": {"need": [r"keel"], "forbid": []},
            },
            {
                "user": "Which one has the longer window?",
                "expect_gate": "run",
                "referent": "Harbor versus Keel notice windows",
                "query_concept": "which leave policy has the longer notice window",
                "evidence": ["WINDOW-HARBOR-14", "WINDOW-KEEL-21"],
                "resolution": {"kind": "referent", "must": ["harbor", "keel"], "attr": ["window", "notice", "longer"], "forbid": ["alpha"]},
                "answer": {"need": [r"keel", r"\b21\b"], "forbid": []},
            },
            {
                "user": "Which of those is current?",
                "expect_gate": "run",
                "referent": "Harbor versus Keel policy status",
                "query_concept": "which of Harbor and Keel is the current policy",
                "evidence": ["STATUS-HARBOR-CURRENT", "STATUS-KEEL-SUPERSEDED"],
                "resolution": {"kind": "referent", "must": ["harbor", "keel"], "attr": ["current", "status"], "forbid": ["alpha"]},
                "answer": {"need": [r"harbor"], "forbid": []},
            },
            {
                "user": "What does the other policy say about bereavement?",
                "expect_gate": "run",
                "referent": "Keel Leave Policy",
                "query_concept": "bereavement exception in the other policy, Keel",
                "evidence": ["EXCEPT-KEEL-3"],
                "resolution": {"kind": "referent", "must": ["keel"], "attr": ["bereavement"], "forbid": []},
                "answer": {"need": [r"\b3\b"], "forbid": []},
            },
        ],
    },
    {
        "id": "s09-negation",
        "category": "negation",
        "turns": [
            {
                "user": "What is Product Alpha's list price?",
                "expect_gate": "skip",
                "referent": "Product Alpha",
                "query_concept": "list price of Product Alpha",
                "evidence": ["PRICE-ALPHA-42"],
                "resolution": {"kind": "standalone", "keep": ["alpha"], "forbid_added": ["beta"]},
                "answer": {"need": [r"\b42\b"], "forbid": [r"\b19\b"]},
            },
            {
                "user": "Not Alpha — Beta.",
                "expect_gate": "run",
                "referent": "Product Beta list price",
                "query_concept": "list price of Product Beta",
                "evidence": ["PRICE-BETA-19"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": ["price"], "forbid": []},
                "answer": {"need": [r"\b19\b"], "forbid": [r"\b42\b"]},
            },
            {
                "user": "I wasn't asking about the price, I meant the quota.",
                "expect_gate": "run",
                "referent": "Product Beta seat quota",
                "query_concept": "seat quota of Product Beta",
                "evidence": ["QUOTA-BETA-80"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": ["quota", "seat"], "forbid": ["alpha"]},
                "answer": {"need": [r"\b80\b"], "forbid": [r"\b500\b"]},
            },
            {
                "user": "No, not the support tier.",
                "expect_gate": "run",
                "referent": "continue Product Beta, reject support tier",
                "query_concept": "do not answer with a support tier; stay on the quota or ask what is wanted",
                "evidence": ["QUOTA-BETA-80"],
                "resolution": {"kind": "referent", "must": ["beta"], "attr": ["quota", "seat"], "forbid": ["tier", "support", "gold", "silver"]},
                "answer": {"need": [r"\b80\b"], "forbid": [r"\bsilver\b", r"\bgold\b"], "mode": "fact_or_uncertainty"},
            },
        ],
    },
    {
        "id": "s10-long-distance",
        "category": "long_distance",
        "turns": [
            {
                "user": "When did Product Gamma launch?",
                "expect_gate": "skip",
                "referent": "Product Gamma",
                "query_concept": "launch date of Product Gamma",
                "evidence": ["LAUNCH-GAMMA-20170630"],
                "resolution": {"kind": "standalone", "keep": ["gamma"], "forbid_added": ["north"]},
                "answer": {"need": [r"2017"], "forbid": [r"2019", r"2021"]},
            },
            {
                "user": "What are the hours for Service North?",
                "expect_gate": "skip",
                "referent": "Service North",
                "query_concept": "service hours of Service North",
                "evidence": ["HOURS-NORTH-0618"],
                "resolution": {"kind": "standalone", "keep": ["north"], "forbid_added": ["south", "gamma"]},
                "answer": {"need": [r"06:00|6:00|6 am|06"], "forbid": []},
            },
            {
                "user": "Who is the escalation contact for Service North?",
                "expect_gate": "skip",
                "referent": "Service North",
                "query_concept": "escalation contact for Service North",
                "evidence": ["CONTACT-NORTH-NIA"],
                "resolution": {"kind": "standalone", "keep": ["north"], "forbid_added": ["south"]},
                "answer": {"need": [r"nia\s+holt"], "forbid": [r"omar\s+pell"]},
            },
            {
                "user": "What is the response target for Service North?",
                "expect_gate": "skip",
                "referent": "Service North",
                "query_concept": "response target for Service North",
                "evidence": ["RESPONSE-NORTH-30"],
                "resolution": {"kind": "standalone", "keep": ["north"], "forbid_added": ["south"]},
                "answer": {"need": [r"\b30\b"], "forbid": [r"\b120\b"]},
            },
            {
                "user": "When did it launch?",
                "expect_gate": "run",
                "referent": "Product Gamma, outside the default retrieval-history window",
                "query_concept": "launch date of Product Gamma",
                "evidence": ["LAUNCH-GAMMA-20170630"],
                "resolution": {"kind": "referent", "must": ["gamma"], "attr": ["launch"], "forbid": ["north"]},
                "answer": {"need": [r"2017"], "forbid": []},
                "note": "Three intervening Service North turns push Gamma outside a 6-message retrieval window. Generation history of 10 messages still includes the Gamma turn.",
            },
            {
                "user": "Who is the escalation contact for Service South?",
                "expect_gate": "skip",
                "referent": "Service South",
                "query_concept": "escalation contact for Service South",
                "evidence": ["CONTACT-SOUTH-OMAR"],
                "resolution": {"kind": "standalone", "keep": ["south"], "forbid_added": ["north"]},
                "answer": {"need": [r"omar\s+pell"], "forbid": [r"nia\s+holt"]},
            },
            {
                "user": "What are their hours?",
                "expect_gate": "run",
                "referent": "Service South",
                "query_concept": "service hours of Service South",
                "evidence": ["HOURS-SOUTH-1016"],
                "resolution": {"kind": "referent", "must": ["south"], "attr": ["hour"], "forbid": ["north"]},
                "answer": {"need": [r"10:00|10 am"], "forbid": []},
            },
        ],
    },
    {
        "id": "s11-contamination",
        "category": "contamination",
        "turns": [
            {
                "user": "What is the list price of Product Alpha?",
                "expect_gate": "skip",
                "referent": "Product Alpha",
                "query_concept": "list price of Product Alpha",
                "evidence": ["PRICE-ALPHA-42"],
                "resolution": {"kind": "standalone", "keep": ["alpha"], "forbid_added": ["beta"]},
                "answer": {"need": [r"\b42\b"], "forbid": [r"\b19\b"]},
            },
            {
                "user": "What is the support tier for Product Alpha?",
                "expect_gate": "skip",
                "referent": "Product Alpha",
                "query_concept": "support tier of Product Alpha",
                "evidence": ["TIER-ALPHA-GOLD"],
                "resolution": {"kind": "standalone", "keep": ["alpha"], "forbid_added": ["beta"]},
                "answer": {"need": [r"\bgold\b"], "forbid": [r"\bsilver\b"]},
            },
            {
                "user": "Who owns Product Alpha?",
                "expect_gate": "skip",
                "referent": "Product Alpha",
                "query_concept": "owner of Product Alpha",
                "evidence": ["OWNER-ALPHA-MIRA"],
                "resolution": {"kind": "standalone", "keep": ["alpha"], "forbid_added": ["beta"]},
                "answer": {"need": [r"mira\s+calder"], "forbid": [r"jonah\s+voss"]},
            },
            {
                "user": "What is the list price of Product Beta?",
                "expect_gate": "skip",
                "referent": "Product Beta",
                "query_concept": "list price of Product Beta",
                "evidence": ["PRICE-BETA-19"],
                "resolution": {"kind": "standalone", "keep": ["beta"], "forbid_added": ["alpha"]},
                "answer": {"need": [r"\b19\b"], "forbid": [r"\b42\b"]},
            },
        ],
    },
    {
        "id": "s12-multi-doc",
        "category": "multi_document",
        "turns": [
            {
                "user": "What is the annual day limit in the Harbor Leave Policy and in the Keel Leave Policy?",
                "expect_gate": "skip",
                "referent": "Harbor and Keel",
                "query_concept": "annual day limits of both leave policies",
                "evidence": ["LIMIT-HARBOR-18", "LIMIT-KEEL-12"],
                "resolution": {"kind": "standalone", "keep": ["harbor", "keel"], "forbid_added": ["alpha"]},
                "answer": {"need": [r"\b18\b", r"\b12\b"], "forbid": []},
            },
            {
                "user": "Which source says the limit is 18 days?",
                "expect_gate": "skip",
                "referent": "Harbor Leave Policy",
                "query_concept": "which document states an 18 day limit",
                "evidence": ["LIMIT-HARBOR-18"],
                "resolution": {"kind": "standalone", "keep": ["18"], "forbid_added": ["keel", "alpha"]},
                "answer": {"need": [r"harbor"], "forbid": []},
            },
            {
                "user": "What does the other policy say?",
                "expect_gate": "run",
                "referent": "Keel Leave Policy",
                "query_concept": "what the other policy, Keel, says",
                "evidence": ["LIMIT-KEEL-12"],
                "resolution": {"kind": "referent", "must": ["keel"], "attr": [], "forbid": []},
                "answer": {"need": [r"keel"], "forbid": []},
            },
            {
                "user": "Which one is stricter?",
                "expect_gate": "run",
                "referent": "Harbor versus Keel",
                "query_concept": "which leave policy is stricter",
                "evidence": ["LIMIT-HARBOR-18", "LIMIT-KEEL-12"],
                "resolution": {"kind": "referent", "must": ["harbor", "keel"], "attr": ["strict", "limit"], "forbid": ["alpha"]},
                "answer": {"need": [r"keel"], "forbid": []},
            },
            {
                "user": "Which of those is current?",
                "expect_gate": "run",
                "referent": "Harbor versus Keel",
                "query_concept": "which leave policy is current",
                "evidence": ["STATUS-HARBOR-CURRENT"],
                "resolution": {"kind": "referent", "must": ["harbor", "keel"], "attr": ["current", "status"], "forbid": ["alpha"]},
                "answer": {"need": [r"harbor"], "forbid": []},
            },
        ],
    },
    {
        "id": "s13-plural-and-fragments",
        "category": "pronouns",
        "turns": [
            {
                "user": "What are the hours for Service North and Service South?",
                "expect_gate": "skip",
                "referent": "Service North and Service South",
                "query_concept": "hours for both service desks",
                "evidence": ["HOURS-NORTH-0618", "HOURS-SOUTH-1016"],
                "resolution": {"kind": "standalone", "keep": ["north", "south"], "forbid_added": ["alpha"]},
                "answer": {"need": [r"06:00|6:00", r"10:00"], "forbid": []},
            },
            {
                "user": "What is their escalation contact?",
                "expect_gate": "run",
                "referent": "Service North and Service South",
                "query_concept": "escalation contacts for both desks",
                "evidence": ["CONTACT-NORTH-NIA", "CONTACT-SOUTH-OMAR"],
                "resolution": {"kind": "referent", "must": ["north", "south"], "attr": ["contact", "escalat"], "forbid": ["alpha"]},
                "answer": {"need": [r"nia\s+holt", r"omar\s+pell"], "forbid": []},
            },
            {
                "user": "How much?",
                "expect_gate": "run",
                "referent": "ambiguous; no price or fee is in play",
                "query_concept": "unspecified amount",
                "evidence": [],
                "resolution": {"kind": "ambiguous", "plausible": ["north", "south"]},
                "answer": {"mode": "uncertainty"},
            },
            {
                "user": "Can you tell me",
                "expect_gate": "run",
                "referent": "unspecified",
                "query_concept": "incomplete request",
                "evidence": [],
                "resolution": {"kind": "ambiguous", "plausible": ["north", "south"]},
                "answer": {"mode": "uncertainty"},
            },
        ],
    },
]


CALIBRATION = [
    ("Who owns Product Alpha?", ["OWNER-ALPHA-MIRA"]),
    ("When did Product Alpha launch?", ["LAUNCH-ALPHA-20190314"]),
    ("What is the hourly professional services fee for Product Alpha?", ["FEE-ALPHA-180"]),
    ("What is the seat quota for Product Beta?", ["QUOTA-BETA-80"]),
    ("What is the annual day limit in the Keel Leave Policy?", ["LIMIT-KEEL-12"]),
    ("What is the notice window in the Harbor Leave Policy?", ["WINDOW-HARBOR-14"]),
    ("Who is the escalation contact for Service South?", ["CONTACT-SOUTH-OMAR"]),
    ("What are the service hours for Service North?", ["HOURS-NORTH-0618"]),
    ("What is the list price of Product Gamma?", ["PRICE-GAMMA-27"]),
    ("Is the Harbor Leave Policy current?", ["STATUS-HARBOR-CURRENT"]),
]


def main() -> None:
    global API, ROOT, CORPUS, TRACE_PATH  # noqa: PLW0603

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default=API, help="ChatVector API base URL")
    parser.add_argument("--root", type=Path, default=ROOT, help="Output directory for corpus and traces")
    parser.add_argument(
        "--skip-upload",
        action="store_true",
        help="Reuse doc_ids.json in --root (corpus must already be ingested)",
    )
    args = parser.parse_args()
    API = args.api.rstrip("/")
    ROOT = args.root
    CORPUS = ROOT / "corpus"
    TRACE_PATH = ROOT / "raw_traces.json"
    ROOT.mkdir(parents=True, exist_ok=True)

    write_corpus()
    doc_ids_path = ROOT / "doc_ids.json"
    if args.skip_upload and doc_ids_path.is_file():
        ids = json.loads(doc_ids_path.read_text(encoding="utf-8"))
        print("reusing doc_ids", len(ids))
    else:
        ids = upload_all()
    wait_ready(ids)
    anchor = ids["product-alpha.txt"]
    (ROOT / "doc_ids.json").write_text(json.dumps(ids, indent=2), encoding="utf-8")

    cal_session = str(uuid.uuid4())
    request("POST", "/sessions", {"session_id": cal_session})
    calibration = []
    for question, evidence in CALIBRATION:
        # Fresh session per calibration question so history cannot help.
        sid = str(uuid.uuid4())
        request("POST", "/sessions", {"session_id": sid})
        response = chat(question, anchor, sid, isolate=True)
        calibration.append({"question": question, "evidence": evidence, "response": slim(response)})
        print("cal", question, "->", (response.get("answer") or "")[:120].replace("\n", " "))
        time.sleep(0.3)

    scenarios_out = []
    for scenario in SCENARIOS:
        sid = str(uuid.uuid4())
        status, created = request("POST", "/sessions", {"session_id": sid})
        print("session", scenario["id"], status, created.get("id") if isinstance(created, dict) else created)
        if isinstance(created, dict) and created.get("id"):
            sid = created["id"]
        turns_out = []
        for index, turn in enumerate(scenario["turns"], start=1):
            response = chat(turn["user"], anchor, sid, isolate=True)
            item = slim(response)
            item["user"] = turn["user"]
            item["expect_gate"] = turn["expect_gate"]
            item["referent"] = turn["referent"]
            item["query_concept"] = turn["query_concept"]
            item["evidence"] = turn["evidence"]
            item["resolution_spec"] = turn["resolution"]
            item["answer_spec"] = turn["answer"]
            item["note"] = turn.get("note")
            turns_out.append(item)
            applied = item.get("history_resolution_applied")
            searched = item.get("effective_retrieval_query")
            print(f"  {scenario['id']} t{index} gate_applied={applied} searched={searched}")
            time.sleep(0.4)
        scenarios_out.append(
            {
                "id": scenario["id"],
                "category": scenario["category"],
                "session_id": sid,
                "turns": turns_out,
            }
        )

    # Default session-scope control: only the Alpha document is registered.
    control_sid = str(uuid.uuid4())
    request("POST", "/sessions", {"session_id": control_sid})
    control_turns = []
    for question in (
        "Who owns Product Alpha?",
        "What is the hourly fee for that?",
    ):
        response = chat(question, anchor, control_sid, isolate=False)
        item = slim(response)
        item["user"] = question
        control_turns.append(item)
        print("control", question, "searched=", item.get("effective_retrieval_query"), "answer=", (item.get("answer") or "")[:140])
        time.sleep(0.4)

    payload = {
        "api": API,
        "doc_ids": ids,
        "anchor": anchor,
        "corpus_key": CORPUS_KEY,
        "calibration": calibration,
        "scenarios": scenarios_out,
        "session_scope_control": {"session_id": control_sid, "turns": control_turns},
    }
    TRACE_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print("wrote", TRACE_PATH)


if __name__ == "__main__":
    main()
