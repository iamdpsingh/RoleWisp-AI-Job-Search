"""Provider-neutral public discovery plans and evidence triage. Offline only."""
import hashlib
import ipaddress
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

CHANNELS = ("employer_direct", "public_ats", "public_hiring", "niche_portals", "community_hiring", "ecosystem", "talent_pool", "managed_search")
LEAD_CHANNELS = {"employer_direct", "public_ats", "niche_portal", "public_hiring", "community_hiring", "ecosystem_hop", "talent_pool", "managed_search", "other"}


def text(value, maximum=200):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError("invalid text")
    if any(unicodedata.category(c) in {"Cc", "Cf"} and c not in "\n\r\t" for c in value):
        raise ValueError("control or invisible character")
    return unicodedata.normalize("NFC", value.strip())


def bounded(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("invalid bound")
    return value


def timestamp(value):
    result = datetime.fromisoformat(text(value, 40).replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("timezone required")
    return result.astimezone(timezone.utc)


def public_url(value):
    value = text(value, 4096)
    if re.search(r"\s|\\|%(?:0[0-9a-f]|1[0-9a-f]|7f)", value, re.I):
        raise ValueError("unsafe URL characters")
    p = urlsplit(value)
    host = (p.hostname or "").encode("idna").decode().lower().rstrip(".")
    if p.scheme.lower() != "https" or p.username or p.password or p.port not in (None, 443):
        raise ValueError("public HTTPS required")
    if "." not in host or host.endswith((".local", ".localhost", ".internal", ".test", ".invalid")):
        raise ValueError("nonpublic host")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("IP literal not allowed")
    if any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", part) for part in host.split(".")):
        raise ValueError("invalid host")
    query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not k.lower().startswith("utm_") and k.lower() not in {"gh_src", "gclid", "fbclid"}]
    return urlunsplit(("https", host, p.path or "/", urlencode(sorted(query)), p.fragment))


def iso(dt):
    return dt.isoformat().replace("+00:00", "Z")


def domain_name(value):
    host = text(value, 253).lower().rstrip(".")
    if any(ch in host for ch in ("://", "/", "@", ":")):
        raise ValueError("invalid domain")
    return urlsplit(public_url("https://" + host)).hostname


def exclusions(data):
    raw = data.get("exclude_domains", [])
    if not isinstance(raw, list) or len(raw) > 15:
        raise ValueError("at most 15 excluded domains")
    return list(dict.fromkeys(domain_name(d) for d in raw))


def caps(data):
    c = data.get("capabilities", [])
    if not isinstance(c, list) or set(c) - {"web_search", "public_fetch", "managed_tools"}:
        raise ValueError("unknown capability")
    return c


def terms(value, maximum=5):
    if not isinstance(value, list) or not 1 <= len(value) <= maximum:
        raise ValueError("invalid term list")
    return list(dict.fromkeys(text(v) for v in value))


def literal(value):
    # Keep user terms inside search quotes; never accept query operators from them.
    return '"' + re.sub(r'["\\\r\n\t]', " ", value) + '"'


def check_src(it, now):
    u, dt = public_url(it["url"]), timestamp(it["checked_at"])
    if dt > now:
        raise ValueError("future verification time")
    b, q = text(it["source_text"], 60000), text(it["quote"], 4000)
    if q not in b:
        raise ValueError("quote absent from inspected source")
    return u, dt, b, q


def plan(data):
    roles, locs = terms(data["roles"]), terms(data.get("locations", ["remote"]))
    if data.get("approved_aliases"):
        roles = list(dict.fromkeys(roles + terms(data["approved_aliases"])))
    cap, page_cap, cs, ex = bounded(data.get("max_queries", 12), 1, 20), bounded(data.get("max_pages", 24), 1, 50), caps(data), exclusions(data)
    chs = data.get("channels", [c for c in CHANNELS if c != "managed_search" or "managed_tools" in cs])
    if not isinstance(chs, list) or not chs or len(set(chs)) != len(chs) or set(chs) - set(CHANNELS):
        raise ValueError("invalid channel selection")
    chs = sorted(chs, key=lambda ch: ("managed_tools" if ch == "managed_search" else "web_search") not in cs)
    emps = data.get("employers", [])
    if not isinstance(emps, list) or len(emps) > 10:
        raise ValueError("at most ten employer seeds")
    doms = []
    for emp in emps:
        if not isinstance(emp, dict) or set(emp) != {"name", "careers_url"}:
            raise ValueError("employer needs name and verified careers_url")
        text(emp["name"])
        doms.append(urlsplit(public_url(emp["careers_url"])).hostname)
    sfx = {"employer_direct": '(careers OR vacancies OR "open positions")', "public_ats": '("job description" OR "apply for this job")',
           "public_hiring": '("we are hiring" OR "we’re hiring" OR "hiring for")',
           "niche_portals": '("job board" OR "career center" OR "member jobs" OR "vacancies portal" OR "job listings")',
           "community_hiring": '("who is hiring" OR "hiring thread" OR "job digest" OR "open roles" OR "send your resume")',
           "ecosystem": '("portfolio companies" OR "member directory" OR "startup directory")',
           "talent_pool": '("talent community" OR "general application" OR "future opportunities")', "managed_search": ""}
    exp = {"ecosystem": "employer leads only", "talent_pool": "talent pools, not vacancies",
           "niche_portals": "obscure or specialist job portals to inspect in Hop 2",
           "community_hiring": "public community/newsletter hiring leads requiring original-source verification"}
    steps, ecl = [], " ".join("-site:" + d for d in ex)
    for ch in chs:
        for off in range(max(len(roles), len(locs))):
            if len(steps) >= cap:
                break
            r, reg = roles[off % len(roles)], locs[off % len(locs)]
            q = " ".join(filter(None, (literal(r), literal(reg), sfx[ch])))
            if ch == "employer_direct" and doms:
                q += " (" + " OR ".join("site:" + d for d in doms) + ")"
            if ch != "managed_search" and ecl:
                q += " " + ecl
            req = "managed_tools" if ch == "managed_search" else "web_search"
            gate = "actual tool schema, quote and approved budget" if ch == "managed_search" else "existing host search; inspect original public page within page cap"
            steps.append({"id": f"step-{len(steps) + 1}", "channel": ch, "role": r, "region": reg, "query": q,
                          "requires": req, "available": req in cs, "execution_gate": gate,
                          "expected_result": exp.get(ch, "leads requiring source verification")})
    return {"version": 1, "steps": steps, "max_queries": cap, "planned_queries": len(steps), "max_pages": page_cap,
            "excluded_domains": ex, "unplanned_roles": [r for r in roles if r not in {s["role"] for s in steps}],
            "unplanned_regions": [r for r in locs if r not in {s["region"] for s in steps}],
            "public_page_verification_available": "public_fetch" in cs, "exhaustive": False, "paid_calls_authorised": False,
            "disclosure": "A bounded public research plan. No private/unadvertised access or absence-from-all-boards claim. No query has executed."}


def expand(data):
    roles, locs, cs, ex = terms(data["roles"]), terms(data.get("locations", ["remote"])), caps(data), exclusions(data)
    rem_q, rem_p = bounded(data.get("remaining_queries", 6), 1, 20), bounded(data.get("remaining_pages", 12), 1, 50)
    p_in, e_in = data.get("discovered_portals", []), data.get("discovered_employers", [])
    if not isinstance(p_in, list) or len(p_in) > 15 or not isinstance(e_in, list) or len(e_in) > 15 or (not p_in and not e_in):
        raise ValueError("need 1..15 discovered portals or employers")
    targets, seen = [], set()
    for kind, items in (("niche_portal_hop", p_in), ("employer_hop", e_in)):
        ok = {"name", "url", "category", "role"} if kind == "niche_portal_hop" else {"name", "url", "role"}
        for it in items:
            if not isinstance(it, dict) or not {"name", "url"} <= set(it) or set(it) - ok:
                raise ValueError("invalid expansion target")
            u = public_url(it["url"])
            h = urlsplit(u).hostname
            if (kind, u) in seen or (kind + "_h", h) in seen:
                continue
            seen.update({(kind, u), (kind + "_h", h)})
            t_role = text(it["role"]) if it.get("role") else None
            targets.append((kind, text(it["name"]), u, h, text(it["category"], 100) if it.get("category") else None, t_role))
    steps = []
    for off in range(max(len(roles), len(locs))):
        for kind, name, u, h, cat, t_role in targets:
            if len(steps) >= rem_q:
                break
            if t_role and off > 0:
                continue
            r, reg = (t_role or roles[off % len(roles)]), locs[off % len(locs)]
            is_p = kind == "niche_portal_hop"
            q = f"{literal(r)} {literal(reg)} site:{h}" if is_p else f"{literal(r)} site:{h} (careers OR jobs OR vacancies OR apply)"
            gate = "inspect original portal page and linked employer postings within shared page cap" if is_p else "inspect original employer career page within shared page cap"
            step = {"id": f"expand-{len(steps) + 1}", "channel": kind, "target_name": name, "target_url": u, "target_host": h,
                    "role": r, "region": reg, "query": q, "requires": "web_search", "available": "web_search" in cs, "execution_gate": gate}
            if cat:
                step["category"] = cat
            steps.append(step)
        if len(steps) >= rem_q:
            break
    planned = {s["target_url"] for s in steps}
    return {"version": 1, "action": "expand", "steps": steps, "max_queries": rem_q, "planned_queries": len(steps),
            "max_pages": rem_p, "excluded_domains": ex, "unplanned_targets": [u for _, _, u, _, _, _ in targets if u not in planned],
            "public_page_verification_available": "public_fetch" in cs, "exhaustive": False, "paid_calls_authorised": False,
            "disclosure": "Bounded Hop-2 expansion over discovered public portals and employers. Counts toward the run's shared query and page caps. No query has executed."}


def triage(data):
    now, leads = timestamp(data["now"]), data["leads"]
    if not isinstance(leads, list) or len(leads) > 100:
        raise ValueError("at most 100 leads")
    hist, b_urls, p_raw = data.get("previous_urls", []), data.get("board_urls_in_run"), data.get("discovered_portals", [])
    if not isinstance(hist, list) or len(hist) > 1000 or (b_urls is not None and (not isinstance(b_urls, list) or len(b_urls) > 1000)) or not isinstance(p_raw, list) or len(p_raw) > 30:
        raise ValueError("invalid triage collection bound")
    prev, board = {public_url(v) for v in hist}, ({public_url(v) for v in b_urls} if b_urls is not None else None)
    p_map, rej_p = {}, []
    for idx, pt in enumerate(p_raw):
        try:
            if not isinstance(pt, dict) or not {"name", "url", "scope", "checked_at", "source_text", "quote"} <= set(pt) or set(pt) - {"name", "url", "scope", "checked_at", "source_text", "quote", "category", "authority_note"}:
                raise ValueError("invalid discovered portal fields")
            pu, pc, _, pq = check_src(pt, now)
            ent = {"name": text(pt["name"], 200), "url": pu, "host": urlsplit(pu).hostname, "scope": text(pt["scope"], 200),
                   "category": text(pt["category"], 100) if pt.get("category") else None,
                   "authority_note": text(pt["authority_note"], 1000) if pt.get("authority_note") else None,
                   "checked_at": iso(pc), "status": "needs_recheck" if (now - pc).total_seconds() > 30 * 86400 else "verified", "quote": pq}
            if pu not in p_map or ent["checked_at"] > p_map[pu]["checked_at"]:
                p_map[pu] = ent
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            rej_p.append({"index": idx, "error": str(exc)[:200]})
    portals_ok = sorted(p_map.values(), key=lambda x: (x["status"], x["url"], x["name"]))
    results, rejected, records, prep = [], [], [], []
    lf = {"url", "application_url", "application_method", "application_quote", "company", "title", "location", "kind", "authority", "authority_note", "page_state", "source_text", "quote", "checked_at", "facts", "discovery_channel"}
    for idx, ld in enumerate(leads):
        try:
            if not isinstance(ld, dict) or set(ld) - lf:
                raise ValueError("unknown lead field")
            link, ck, body, q = check_src(ld, now)
            d_ch = ld.get("discovery_channel", "other")
            if d_ch not in LEAD_CHANNELS or ld["kind"] not in {"vacancy", "hiring_signal", "talent_pool"} or ld["authority"] not in {"employer_verified", "third_party", "unknown"} or ld["page_state"] not in {"open", "closed", "unknown"}:
                raise ValueError("invalid evidence classification")
            co, ttl = text(ld["company"], 300), (text(ld["title"], 300) if ld.get("title") else None)
            app = public_url(ld["application_url"]) if ld.get("application_url") else None
            m = ld.get("application_method", "linked_form")
            if m not in {"linked_form", "public_email", "source_instructions"}:
                raise ValueError("invalid application method")
            rq = text(ld["application_quote"], 1000) if ld.get("application_quote") else None
            if rq and rq not in body:
                raise ValueError("application quote absent from source")
            if m == "public_email" and rq and not re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", rq, re.I):
                raise ValueError("public email route needs a quoted address")
            note = text(ld["authority_note"], 2000) if ld.get("authority_note") else None
            if not isinstance(ld.get("facts", {}), dict):
                raise ValueError("facts must be an object; validate with process_jobs")
            prep.append((idx, ld, link, ck, body, q, co, ttl, app, note, d_ch))
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            rejected.append({"index": idx, "error": str(exc)[:200]})
    ch_counts = {}
    for idx, ld, link, ck, body, q, co, ttl, app, note, d_ch in prep:
        sts = {it[1]["page_state"] for it in prep if it[2] == link}
        if (now - ck).total_seconds() > 7 * 86400:
            cls, rsn = "unverified_lead", "Source verification is older than seven days; inspect again"
        elif "closed" in sts and "open" in sts:
            cls, rsn = "unverified_lead", "Conflicting open/closed observations; recheck the original source"
        elif ld["page_state"] == "closed":
            cls, rsn = "closed", "Explicit closed-source state reported by the inspecting agent"
        elif ld["kind"] == "hiring_signal":
            cls, rsn = "hiring_signal", "Company research lead; no vacancy established"
        elif ld["kind"] == "talent_pool":
            cls, rsn = "talent_pool", "General/future applications; not a current vacancy"
        elif ld["authority"] == "employer_verified" and note and ld["page_state"] == "open" and ttl and (app or (ld.get("application_method") in {"public_email", "source_instructions"} and ld.get("application_quote"))):
            cls, rsn = "source_backed_vacancy", "Inspected source reported open; employer relationship and application route supplied"
            ch_counts[d_ch] = ch_counts.get(d_ch, 0) + 1
            records.append({"source_id": hashlib.sha256(link.encode()).hexdigest(), "title": ttl, "company": co,
                            "location": ld.get("location"), "source_url": ld["url"], "application_url": ld.get("application_url"),
                            "retrieved_at": iso(ck), "description": body, "facts": ld.get("facts", {})})
        else:
            cls, rsn = "unverified_lead", "Missing original-source authority, open status, role or application evidence"
        results.append({"index": idx, "url": link, "source_host": urlsplit(link).hostname, "discovery_channel": d_ch,
                        "company": co, "title": ttl, "classification": cls, "checked_at": iso(ck),
                        "application_method": ld.get("application_method", "linked_form"), "application_quote": ld.get("application_quote"),
                        "reason": rsn, "quote": q, "authority_note": note, "previously_seen": link in prev,
                        "board_sample_relation": "not_compared" if board is None else "seen_in_this_run_board_sample" if link in board else "not_seen_in_this_run_board_sample",
                        "warning": "Agent-supplied evidence; literal trace is not independent authentication. No hidden/exclusive status inferred."})
    results.sort(key=lambda r: (r["classification"], r["url"], r["index"]))
    return {"version": 1, "leads": results, "rejected": rejected,
            "counts": {k: sum(r["classification"] == k for r in results) for k in ("source_backed_vacancy", "hiring_signal", "talent_pool", "unverified_lead", "closed")},
            "channel_counts": dict(sorted(ch_counts.items())), "discovered_portals": portals_ok, "rejected_portals": rej_p,
            "processing_batch": {"source": "public-web", "status": "partial", "reason": "Bounded public discovery; market completeness unknown", "records": records},
            "limits": "No network executed. Agent must check truth, source relationship, freshness and access rights. Board comparison is only the supplied URL sample."}


def run(data):
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("unsupported version")
    acts = {
        "plan": (plan, {"version", "action", "roles", "approved_aliases", "locations", "capabilities", "channels", "employers", "exclude_domains", "max_queries", "max_pages"}),
        "expand": (expand, {"version", "action", "roles", "locations", "discovered_employers", "discovered_portals", "capabilities", "exclude_domains", "remaining_queries", "remaining_pages"}),
        "triage": (triage, {"version", "action", "now", "leads", "previous_urls", "board_urls_in_run", "discovered_portals"}),
    }
    act = data.get("action")
    if act not in acts:
        raise ValueError("unknown action")
    fn, allowed = acts[act]
    if set(data) - allowed:
        raise ValueError(f"unknown {act} field")
    return fn(data)


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(4000001)
        if len(raw) > 4000000:
            raise ValueError("input exceeds 4 MB")
        result = run(json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON"))))
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        print(json.dumps({"version": 1, "error": str(exc)[:200]}))
        sys.exit(2)
