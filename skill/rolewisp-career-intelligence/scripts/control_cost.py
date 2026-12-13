"""Offline search-plan and quote-ledger checks. Does not call or pay any tool."""
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation


def money(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,12})?", value):
        raise ValueError("money must be a decimal string")
    amount = Decimal(value)
    if not amount.is_finite() or amount < 0 or amount > Decimal(1000000):
        raise ValueError("invalid money")
    return amount


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timezone required")
    return dt.astimezone(timezone.utc)


def identifier(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 200 or any(ord(c) < 32 for c in value):
        raise ValueError("invalid identifier")
    return value


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def run(data):
    if type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("unsupported version")
    action = data["action"]
    if action == "plan":
        queries = data["queries"]
        tools = data["tools"]
        pages = data["max_pages_per_query"]
        if not isinstance(queries, list) or not 1 <= len(queries) <= 3:
            raise ValueError("one to three search intents")
        if not isinstance(tools, list) or not 1 <= len(tools) <= 2 or len(set(tools)) != len(tools):
            raise ValueError("one or two distinct catalogue-verified tools")
        if type(pages) is not int or not 1 <= pages <= 2:
            raise ValueError("one or two pages per query")
        for value in queries + tools:
            identifier(value)
        return {"version": 1, "intents": queries, "tools": tools, "maximum_calls": len(queries) * len(tools) * pages,
                "max_pages_per_query": pages, "live_ready": False,
                "next": "Discover exact schemas and quotes. Reduce plan to approved call cap. No provider parameters are implied."}
    if action == "init":
        approval = data["approval"]
        if approval.get("explicit") is not True:
            raise ValueError("explicit user approval required")
        money(approval["budget"])
        if type(approval["call_cap"]) is not int or not 1 <= approval["call_cap"] <= 20:
            raise ValueError("call cap must be 1..20")
        currency = approval["currency"]
        if not isinstance(currency, str) or len(currency) != 3 or not currency.isalpha() or not currency.isupper():
            raise ValueError("currency code required")
        return {"version": 1, "approval": {"explicit": True, "budget": approval["budget"], "currency": currency,
                "call_cap": approval["call_cap"], "reference": identifier(approval["reference"])}, "entries": []}
    ledger = data["ledger"]
    if ledger.get("version") != 1 or ledger["approval"].get("explicit") is not True:
        raise ValueError("unapproved ledger")
    approval = ledger["approval"]
    budget = money(approval["budget"])
    entries = ledger["entries"]
    if not isinstance(entries, list) or type(approval["call_cap"]) is not int or not 1 <= approval["call_cap"] <= 20 or len(entries) > approval["call_cap"]:
        raise ValueError("invalid ledger bounds")
    identifiers = set()
    used = Decimal(0)
    for entry in entries:
        qid = identifier(entry["quote_id"])
        if qid in identifiers or entry["state"] not in {"reserved", "settled"}:
            raise ValueError("invalid ledger entry")
        identifiers.add(qid)
        quote = money(entry["quoted"])
        charged = money(entry["actual"]) if entry["state"] == "settled" else quote
        if charged > quote:
            raise ValueError("charge exceeds reservation")
        used += charged
    if used > budget:
        raise ValueError("ledger exceeds budget")
    if action == "reserve":
        quote = data["quote"]
        qid = identifier(quote["id"])
        tool = identifier(quote["tool_id"])
        request_hash = digest(data["request"])
        if quote["request_sha256"] != request_hash:
            raise ValueError("quote does not bind this request")
        if quote["currency"] != approval["currency"]:
            raise ValueError("quote currency differs")
        if timestamp(quote["expires_at"]) <= timestamp(data["now"]):
            raise ValueError("quote expired")
        quoted = money(quote["amount"])
        # Never return an old execute permission. Reconcile quote_status instead.
        if qid in identifiers:
            raise ValueError("quote already reserved; check quote_status; do not rerun")
        if len(entries) >= approval["call_cap"] or used + quoted > budget:
            raise ValueError("approved call or budget limit reached")
        entries.append({"quote_id": qid, "tool_id": tool, "request_sha256": request_hash,
                        "quoted": quote["amount"], "state": "reserved", "expires_at": quote["expires_at"]})
        return {"version": 1, "ledger": ledger, "reserved_quote": qid, "request_sha256": request_hash,
                "remaining_after_reservations": str(budget - used - quoted),
                "instruction": "Agent may run this exact quote once under the recorded approval. Save ledger first. Recheck expiry at execution."}
    if action == "settle":
        qid = identifier(data["quote_id"])
        matches = [e for e in entries if e["quote_id"] == qid]
        if len(matches) != 1:
            raise ValueError("unknown quote")
        entry = matches[0]
        if data["outcome"] not in {"succeeded", "failed_confirmed", "ambiguous"}:
            raise ValueError("invalid outcome")
        if data["outcome"] == "ambiguous":
            return {"version": 1, "ledger": ledger, "next": "Check quote_status. Keep reservation. Do not retry acquisition."}
        actual = money(data["actual"])
        if actual > money(entry["quoted"]) or (data["outcome"] == "failed_confirmed" and actual != 0):
            raise ValueError("invalid confirmed charge")
        if entry["state"] == "settled" and (money(entry["actual"]) != actual or entry["outcome"] != data["outcome"]):
            raise ValueError("conflicting settlement")
        entry.update(state="settled", actual=data["actual"], outcome=data["outcome"], receipt=identifier(data["receipt"]))
        return {"version": 1, "ledger": ledger, "next": "Report actual charges and remaining reservations; no automatic top-up."}
    raise ValueError("unknown action")


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(100001)
        if len(raw) > 100000:
            raise ValueError("input too large")
        result = run(json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON"))))
        print(json.dumps(result, sort_keys=True, ensure_ascii=False, allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, InvalidOperation, OverflowError, RecursionError) as exc:
        print(json.dumps({"version": 1, "error": str(exc)[:200]}))
        sys.exit(2)
