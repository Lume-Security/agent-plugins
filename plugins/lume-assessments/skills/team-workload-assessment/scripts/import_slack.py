#!/usr/bin/env python3
"""Slack workspace export → events.jsonl, for a help channel (full mode: thread replies become touches).

Input is the standard export folder: <dir>/<channel>/YYYY-MM-DD.json message arrays and <dir>/users.json.
Every top-level message that is not a join/leave/system notice is a request; its thread replies are touches.
The parent author is the requester. Reply authors are the Security / IT team when listed in --responders
(user ids or display names), otherwise every human replier who is not the requester. Bot and app authors are
bots. resolved_at is the last reply; a thread with no reply stays open.

  python3 import_slack.py --export-dir slack-export --channel help-it --out work/events.jsonl \
      [--responders "Ana Ruiz,U0123ABC"] [--workspace-url https://acme.slack.com --channel-id C0123]
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bid_common import (BODY_MAX, THREAD_MAX, InterruptEvent, Person, Touch, is_bot_identity,  # noqa: E402
                        load_responders, truncate, write_events)

SKIP_SUBTYPES = {
    "channel_join", "channel_leave", "channel_topic", "channel_purpose", "channel_name", "channel_archive",
    "channel_unarchive", "pinned_item", "unpinned_item", "group_join", "group_leave", "bot_add", "bot_remove",
    "tombstone", "huddle_thread", "sh_room_created",
}
SYSTEM_TEXT = re.compile(r"(has joined the channel|made updates to a canvas|turned on automatic .* notes)", re.I)


def ts_iso(ts: str) -> str:
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat(timespec="seconds")


def person_of(m: dict, users: dict) -> tuple:
    uid = m.get("user") or m.get("bot_id") or "unknown"
    u = users.get(uid) or {}
    prof = u.get("profile") or m.get("user_profile") or {}
    display = u.get("real_name") or prof.get("real_name") or prof.get("display_name") or m.get("username") or u.get("name") or uid
    bot = (bool(u.get("is_bot")) or bool(m.get("bot_id")) or m.get("subtype") == "bot_message" or uid == "USLACKBOT"
           or is_bot_identity(display, prof.get("email", "")))
    return Person(id=uid, display=display, role=prof.get("title") or None, account_type="bot" if bot else "member"), bot


def clean_text(text: str) -> str:
    text = re.sub(r"<@([A-Z0-9]+)\|([^>]+)>", r"@\2", text or "")
    text = re.sub(r"<@([A-Z0-9]+)>", r"@\1", text)
    text = re.sub(r"<(https?://[^|>]+)\|([^>]+)>", r"\2 (\1)", text)
    text = re.sub(r"<(https?://[^>]+)>", r"\1", text)
    return text.strip()


def normalize(messages: list, users: dict, channel_id: str, channel_name: str, responders: set, workspace_url: str) -> list:
    by_thread: dict = {}
    parents = []
    for m in messages:
        if not m.get("ts"):
            continue
        tts = m.get("thread_ts")
        if tts and tts != m["ts"]:
            by_thread.setdefault(tts, []).append(m)
        else:
            parents.append(m)
    events = []
    for p in sorted(parents, key=lambda m: float(m["ts"])):
        if p.get("subtype") in SKIP_SUBTYPES or SYSTEM_TEXT.search(p.get("text") or ""):
            continue
        req, req_bot = person_of(p, users)
        people = {req.id: req}
        touches, lines = [], []
        for r in sorted(by_thread.get(p["ts"], []), key=lambda m: float(m["ts"])):
            who, bot = person_of(r, users)
            if bot:
                role = "bot"
            elif who.id == req.id:
                role = "requester"
            elif not responders or who.id in responders or who.display in responders:
                role = "responder"
            else:
                role = "participant"
            kind = {"requester": "requester_followup", "responder": "work", "participant": "participant_reply", "bot": "work"}[role]
            text = clean_text(r.get("text") or "")
            touches.append(Touch(at=ts_iso(r["ts"]), actor=who, actor_role=role, kind=kind, text=text))
            if not bot:
                people.setdefault(who.id, who)
            lines.append(f"[{ts_iso(r['ts'])[:16]} {who.display} ({role})] {text}")
        resp = [pp for pid, pp in people.items() if pid != req.id and any(t.actor.id == pid and t.actor_role == "responder" for t in touches)]
        req_is_resp = bool(responders) and (req.id in responders or req.display in responders)
        events.append(InterruptEvent(
            id=f"slack:{channel_id}:{p['ts']}", source="slack", created_at=ts_iso(p["ts"]),
            summary=truncate(clean_text(p.get("text") or "").split("\n")[0], 200), requester=req,
            body=truncate(clean_text(p.get("text") or ""), BODY_MAX),
            thread_text=truncate("\n".join(lines), THREAD_MAX),
            first_human_touch_at=next((t.at for t in touches if t.actor_role == "responder"), None),
            resolved_at=touches[-1].at if touches else None,
            responders=resp, participants=list(people.values()), touches=touches,
            raw_ref=f"{workspace_url}/archives/{channel_id}/p{p['ts'].replace('.', '')}" if workspace_url else p["ts"],
            extra={"channel": channel_name, "parent_key": None, "requester_is_responder": req_is_resp,
                   "reporter_is_automated": req_bot, "bot_touches": sum(1 for t in touches if t.actor_role == "bot"),
                   "request_type": None, "issue_type": "slack thread", "status": "replied" if touches else "no reply",
                   "components": [], "updated": touches[-1].at if touches else ts_iso(p["ts"]), "lite": False},
        ))
    return events


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export-dir", required=True)
    ap.add_argument("--channel", required=True, help="channel folder name inside the export")
    ap.add_argument("--channel-id", help="channel id, for links (default: the folder name)")
    ap.add_argument("--responders", default="", help="file or comma list of user ids / display names")
    ap.add_argument("--workspace-url", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    d = Path(a.export_dir)
    messages = []
    for f in sorted(glob.glob(str(d / a.channel / "*.json"))):
        messages += json.loads(Path(f).read_text(encoding="utf-8"))
    if not messages:
        sys.exit(f"no messages in {d / a.channel}/*.json")
    users = {}
    if (d / "users.json").exists():
        users = {u["id"]: u for u in json.loads((d / "users.json").read_text(encoding="utf-8"))}
    events = normalize(messages, users, a.channel_id or a.channel, a.channel, load_responders(a.responders), a.workspace_url.rstrip("/"))
    n = write_events(Path(a.out), events)
    print(f"wrote {n} requests → {a.out}  (from {len(messages)} messages; {sum(1 for e in events if not e.touches)} without a reply)")


if __name__ == "__main__":
    main()
