#!/usr/bin/env python3
"""events.jsonl → classification batches for the assistant (method §4).

The events must have been through redact_events.py first (credentials and personal data masked, people given
pseudonyms); this script stops on events that have not.

  python3 prepare_batches.py --events work/events.jsonl --out work/classify [--batch 50]
      [--profile full|chat] [--max-business N] [--max-other N] [--seed 7]

Parents only: sub-tasks roll into their parent. Three routes:
  1. rule        obvious machine noise (bounces, out-of-office, delivery failures from system senders) is classified
                 here by rule → out_rules.jsonl. Nothing from a person is ever rule-classified.
  2. families    tickets from bots and system senders that repeat the same summary template (5+ times) are grouped;
                 The assistant classifies each family once (families.jsonl → out_families.jsonl).
  3. batches     everything else, ~50 per file (batch_NNN.jsonl → out_NNN.jsonl), one judgement per ticket.
Sampling (large exports): every likely request from the business up to --max-business, a stratified sample
beyond that and of the rest (strata = likely origin × request type × month). Each sampled ticket carries a
weight (stratum size / sampled) in weights.json; the cost model extrapolates per theme with it. The sample
size is printed and recorded.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from redact_events import REDACTION_VERSION  # noqa: E402
from bid_common import parse_iso, person_is_bot, read_event_dicts  # noqa: E402

NOISE = re.compile(r"(undeliverable|delivery (status notification|has failed|failure)|mail delivery (failed|subsystem)|"
                   r"returned mail|automatic reply|auto(matic)?[- ]?reply|out of (the )?office|message (blocked|could not be delivered))", re.I)
FAMILY_MIN = 5


def template(summary: str) -> str:
    """A summary with the changing parts (numbers, dates, ids, emails, quoted names) taken out."""
    s = summary.lower()
    s = re.sub(r"\S+@\S+", "<email>", s)
    s = re.sub(r"\b[a-z]+-\d+\b", "<key>", s)
    s = re.sub(r"\d+([:/.-]\d+)*", "#", s)
    s = re.sub(r"[\"'“”‘’][^\"'“”‘’]{1,60}[\"'“”‘’]", "<name>", s)
    s = re.sub(r"\s*[-–—:|]\s*[^-–—:|]{1,40}$", " <tail>", s) if len(s) > 40 else s
    return re.sub(r"\s+", " ", s).strip()


def hrs(a, b):
    if not a or not b:
        return None
    return round((parse_iso(b) - parse_iso(a)).total_seconds() / 3600, 1)


def record(e: dict, kids: list) -> dict:
    x = e["extra"]
    it_comments = [t["text"] for t in e["touches"] if t["actor_role"] == "responder" and t["kind"] == "work" and t["text"]]
    excerpt = " || ".join(c[:160].replace("\n", " ") for c in it_comments[:4])
    if not excerpt and e.get("thread_text"):  # lite mode: the export's comments column
        excerpt = e["thread_text"][:500].replace("\n", " ")
    auto = x.get("reporter_is_automated") or person_is_bot(e["requester"])
    return {
        "id": e["id"],
        "type": f"{x.get('request_type') or '-'} / {x.get('issue_type') or x.get('category') or '-'}",
        "req": e["requester"]["display"] + (" (IT)" if x.get("requester_is_responder") else "") + (" [auto]" if auto else ""),
        "comps": ",".join(x.get("components") or [])[:60],
        "summary": e["summary"][:140],
        "body": (e.get("body") or "")[:300].replace("\n", " "),
        "it_comments": excerpt[:500],
        "it_touches": sum(1 for t in e["touches"] if t["actor_role"] == "responder"),
        "requester_followups": sum(1 for t in e["touches"] if t["kind"] == "requester_followup"),
        "participants": len(e.get("participants") or []),
        "bot_touches": x.get("bot_touches", 0),
        "subtasks": len(kids),
        "hours_to_resolve": hrs(e["created_at"], e.get("resolved_at")),
        "status": x.get("status"), "resolution": x.get("resolution"),
    }


def likely_origin(e: dict) -> str:
    x = e["extra"]
    if x.get("reporter_is_automated") or person_is_bot(e["requester"]):
        return "machine"
    return "team" if x.get("requester_is_responder") else "business"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--events", required=True)
    ap.add_argument("--out", required=True, help="classification folder (batches, families, outputs)")
    ap.add_argument("--batch", type=int, default=50)
    ap.add_argument("--profile", choices=["full", "chat"], default="full",
                    help="full: up to 1,500 business requests + 600 others (coding agents with parallel workers); "
                         "chat: up to 300 + 100, so one chat conversation can classify them all")
    ap.add_argument("--max-business", type=int, help="override the profile's cap on likely business requests")
    ap.add_argument("--max-other", type=int, help="override the profile's cap on other tickets")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--discard-judgements", action="store_true", help="delete out_*.jsonl already in --out; without it the script stops when it finds any")
    a = ap.parse_args()
    caps = {"full": (1500, 600), "chat": (300, 100)}[a.profile]
    a.max_business = a.max_business or caps[0]
    a.max_other = a.max_other or caps[1]
    ev = list(read_event_dicts(Path(a.events)))
    unmasked = sum(1 for e in ev if not (isinstance(e["extra"].get("redaction"), dict) and e["extra"]["redaction"].get("version") == REDACTION_VERSION))
    if unmasked:
        sys.exit(f"{unmasked} of {len(ev)} events in {a.events} have not been masked. Run "
                 f"python3 scripts/redact_events.py --events {a.events} first: it masks credentials and personal data and gives "
                 "people pseudonyms before any ticket is read for classification.")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    old = sorted(f.name for f in out.glob("out_*.jsonl") if f.name not in ("out_rules.jsonl", "out_family_members.jsonl"))
    if old and not a.discard_judgements:
        sys.exit(f"{out} already holds judgements ({', '.join(old[:4])}{' …' if len(old) > 4 else ''}). Batches and family ids are numbered by position, "
                 "so after a new import the old judgements would land on different tickets. Use a new --out folder, or pass --discard-judgements to delete them and start again.")
    for f in out.glob("out_*.jsonl"):
        f.unlink()
    for f in list(out.glob("batch_*.jsonl")) + [out / "families.jsonl", out / "weights.json"]:
        if f.exists():
            f.unlink()

    kids = defaultdict(list)
    for e in ev:
        if e["extra"].get("parent_key"):
            kids[e["extra"]["parent_key"]].append(e)
    parents = [e for e in ev if not e["extra"].get("parent_key")]

    rules, fam_members, rest = [], defaultdict(list), []
    for e in parents:
        lo = likely_origin(e)
        if lo == "machine" and NOISE.search(e["summary"]):
            rules.append({"id": e["id"], "origin": "system_alert", "theme": "noise", "sub_theme": "bounce_or_undeliverable",
                          "blocking": "none", "direct_minutes": 1, "criticality": 1, "third_party_needed": False,
                          "chase_touches": 0, "confidence": 0.9, "note": "rule: machine-sent bounce or auto-reply"})
        elif lo == "machine":
            fam_members[template(e["summary"])].append(e)
        else:
            rest.append(e)
    families = {}
    for tpl, members in fam_members.items():
        if len(members) >= FAMILY_MIN:
            families[tpl] = members
        else:
            rest.extend(members)

    # sampling: all business up to the cap, stratified beyond it and across the rest
    rng = random.Random(a.seed)
    def stratum(e):
        return (likely_origin(e), e["extra"].get("request_type") or e["extra"].get("category") or "-", e["created_at"][:7])
    def stratified(pool, k):
        if len(pool) <= k:
            return pool, {e["id"]: 1.0 for e in pool}
        groups = defaultdict(list)
        for e in pool:
            groups[stratum(e)].append(e)
        chosen, weights = [], {}
        for g in groups.values():  # proportional allocation, at least one per stratum
            take = max(1, round(k * len(g) / len(pool)))
            pick = rng.sample(g, min(take, len(g)))
            chosen += pick
            for e in pick:
                weights[e["id"]] = len(g) / len(pick)
        return chosen, weights
    business = [e for e in rest if likely_origin(e) == "business"]
    other = [e for e in rest if likely_origin(e) != "business"]
    b_sel, b_w = stratified(business, a.max_business)
    o_sel, o_w = stratified(other, a.max_other)
    sampled = len(b_sel) < len(business) or len(o_sel) < len(other)
    weights = {**b_w, **o_w}

    selected = sorted(b_sel + o_sel, key=lambda e: e["created_at"])
    n_batches = 0
    for i in range(0, len(selected), a.batch):
        with (out / f"batch_{i // a.batch:03d}.jsonl").open("w", encoding="utf-8") as fh:
            for e in selected[i:i + a.batch]:
                fh.write(json.dumps(record(e, kids.get(e["id"], [])), ensure_ascii=False) + "\n")
        n_batches += 1
    with (out / "out_rules.jsonl").open("w", encoding="utf-8") as fh:
        for r in rules:
            fh.write(json.dumps(r) + "\n")
    fam_index = {}
    with (out / "families.jsonl").open("w", encoding="utf-8") as fh:
        for n, (tpl, members) in enumerate(sorted(families.items(), key=lambda kv: -len(kv[1]))):
            fid = f"family:{n:03d}"
            fam_index[fid] = [m["id"] for m in members]
            ex = [record(m, kids.get(m["id"], [])) for m in members[:3]]
            fh.write(json.dumps({"id": fid, "template": tpl, "members": len(members), "requesters": sorted({m["requester"]["display"] for m in members})[:5],
                                 "examples": ex}, ensure_ascii=False) + "\n")
    (out / "family_members.json").write_text(json.dumps(fam_index), encoding="utf-8")
    census = {"parents": len(parents), "subtasks_rolled_up": len(ev) - len(parents), "rule_classified": len(rules),
              "family_count": len(families), "family_tickets": sum(len(v) for v in families.values()),
              "likely_business": len(business), "likely_other": len(other),
              "sampled": sampled, "sample_business": len(b_sel), "sample_other": len(o_sel), "batches": n_batches, "batch_size": a.batch,
              "prepared_at": datetime.now().isoformat(timespec="seconds")}
    (out / "weights.json").write_text(json.dumps({"census": census, "weights": weights if sampled else {}}, indent=1), encoding="utf-8")

    print(f"{len(parents)} parent tickets ({census['subtasks_rolled_up']} sub-tasks roll into their parents)")
    print(f"  rule-classified machine noise: {len(rules)} → out_rules.jsonl")
    print(f"  machine families: {len(families)} families covering {census['family_tickets']} tickets → families.jsonl (classify each once)")
    print(f"  individual judgements: {len(selected)} tickets in {n_batches} batches of up to {a.batch} → batch_NNN.jsonl")
    if sampled:
        print(f"  SAMPLED: {len(b_sel)} of {len(business)} likely business requests and {len(o_sel)} of {len(other)} other tickets are classified;"
              f" results are extrapolated per theme with the weights in weights.json. Sample size: {len(selected)}.")
    else:
        print("  no sampling: every ticket gets a judgement")


if __name__ == "__main__":
    main()
