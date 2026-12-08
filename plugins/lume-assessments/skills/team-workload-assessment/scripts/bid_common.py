"""Shared record shape and rules for the Security / IT Team Workload Assessment skill (method v1).

Every source (Jira, ServiceNow, Zendesk, Freshservice, a generic CSV, a Slack export) maps to one
InterruptEvent. The cost model and the report only ever read this shape, so a new source is a new
importer and nothing else. Written as JSON lines, one event per line. Standard library only.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Iterable, Iterator, Optional

METHOD_VERSION = "v1.2"

# Who acted on a touch, relative to the event.
#   requester   the person who asked
#   responder   a member of the Security / IT team
#   participant any other human who had to contribute (approver, manager, vendor, colleague)
#   bot         a rule engine, a system sender or an agent account
ACTOR_ROLES = ("requester", "responder", "participant", "bot")

# What the touch was (structural only; importers never assign `chase`).
#   work, handoff (assignee changed), status ("status: A → B"), field,
#   requester_followup, participant_reply
TOUCH_KINDS = ("work", "chase", "handoff", "status", "field", "requester_followup", "participant_reply")

BODY_MAX = 2_000
THREAD_MAX = 6_000


@dataclass
class Person:
    id: str
    display: str
    role: Optional[str] = None
    department: Optional[str] = None
    account_type: Optional[str] = None  # jira accountType, "bot" for Slack apps, …


@dataclass
class Touch:
    at: str  # ISO-8601 with offset
    actor: Person
    actor_role: str
    kind: str
    text: str = ""
    public: Optional[bool] = None


@dataclass
class InterruptEvent:
    id: str
    source: str  # jira | servicenow | zendesk | freshservice | csv | slack
    created_at: str
    summary: str
    requester: Person
    body: str = ""
    thread_text: str = ""
    first_human_touch_at: Optional[str] = None
    resolved_at: Optional[str] = None
    reopened: bool = False
    responders: list = field(default_factory=list)
    participants: list = field(default_factory=list)  # every distinct human incl. requester and responders
    touches: list = field(default_factory=list)
    worklog_minutes: Optional[float] = None
    raw_ref: str = ""
    # parent_key, requester_is_responder, reporter_is_automated, bot_touches, request_type,
    # issue_type, status, components, updated, lite (no touch history)
    extra: dict = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


def truncate(text: str, limit: int) -> str:
    text = text or ""
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def write_events(path: Path, events: Iterable[InterruptEvent]) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as fh:
        for ev in events:
            fh.write(ev.to_json() + "\n")
            n += 1
    return n


def read_event_dicts(path: Path) -> Iterator[dict]:
    with Path(path).open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


# --------------------------------------------------------------------------- bots (method §3)

SYSTEM_SENDERS = ("microsoftexchange", "alerts@microsoft", "noreply", "no-reply", "donotreply", "do-not-reply")


def is_bot_identity(name: str = "", email: str = "", account_type: Optional[str] = None) -> bool:
    if account_type in ("app", "bot"):
        return True
    email, name = (email or "").lower(), (name or "").lower()
    return (email.startswith("svc.") or "automation" in email or "automation" in name
            or name.startswith("svc ") or "agent for jira" in name or "merge agent" in name
            or any(k in email for k in SYSTEM_SENDERS) or any(k in name for k in SYSTEM_SENDERS))


def person_is_bot(p: dict) -> bool:
    return is_bot_identity(p.get("display", ""), p.get("id", ""), p.get("account_type"))


def is_agent_account(display: str, agent_prefixes: list) -> bool:
    """An agentic system (valued per action at the agent rate), as opposed to a rule engine. Method §3/§12."""
    d = (display or "").lower()
    return any(d.startswith(p.lower()) for p in agent_prefixes)


def load_responders(spec: Optional[str]) -> set:
    """Responder list: a file of ids/names (one per line) or a comma-separated string."""
    if not spec:
        return set()
    p = Path(spec)
    if p.exists():
        return {l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")}
    return {x.strip() for x in spec.split(",") if x.strip()}


RESPONDER_MIN = 5  # method §3: assigned to, or internally commenting on, this many tickets


def report_team(out: Path, names, how: str) -> str:
    """The team list goes to a file next to the events, for the user to check, instead of into the printout the assistant
    reads: names are personal data, and the assistant only ever needs the count. Returns the printout line."""
    names = sorted(n for n in names if n)
    f = Path(out).parent / "team-members.txt"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("# Security / IT team members as the import found them. Check this list yourself; it stays on this computer.\n"
                 + "".join(n + "\n" for n in names), encoding="utf-8")
    return f"  responders ({how}): {len(names)}, listed in {f} for you to check (names are not printed here)"


# --------------------------------------------------------------------------- time

def get_tz(name: Optional[str]) -> tzinfo:
    """IANA name ("America/New_York"), a fixed offset ("+03:00") or UTC. Stops when the name cannot be loaded: business
    hours computed in UTC under a report that prints the zone asked for would be wrong without anything saying so."""
    if not name or name.upper() == "UTC":
        return timezone.utc
    m = re.fullmatch(r"([+-])(\d{1,2}):?(\d{2})?", name.strip())
    if m:
        off = timedelta(hours=int(m.group(2)), minutes=int(m.group(3) or 0))
        return timezone(off if m.group(1) == "+" else -off)
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:  # a misspelt name, or no tz database here (Windows without tzdata, some sandboxes)
        import sys
        sys.exit(f"timezone {name!r} could not be loaded here. Use an IANA name such as America/New_York, "
                 "or a fixed offset such as +03:00, which always works (on the command line write a negative one as --timezone=-05:00).")


def parse_iso(s: str) -> datetime:
    """fromisoformat that also accepts Jira's -0400 offsets and a trailing Z on older Pythons."""
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    m = re.search(r"([+-])(\d{2})(\d{2})$", s)
    if m and not re.search(r"[+-]\d{2}:\d{2}$", s):
        s = s[: m.start()] + f"{m.group(1)}{m.group(2)}:{m.group(3)}"
    return datetime.fromisoformat(s)


def iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat(timespec="seconds")


def business_hours(a: datetime, b: datetime, tz: tzinfo, start_h: int = 9, end_h: int = 17) -> float:
    """Business hours between two instants: start_h–end_h, Monday to Friday, in tz. Method §6."""
    if b <= a:
        return 0.0
    a, b = a.astimezone(tz), b.astimezone(tz)
    total, d = 0.0, a.replace(hour=0, minute=0, second=0, microsecond=0)
    while d < b:
        if d.weekday() < 5:
            s, e = d.replace(hour=start_h), d.replace(hour=end_h)
            lo, hi = max(s, a), min(e, b)
            if hi > lo:
                total += (hi - lo).total_seconds() / 3600
        d += timedelta(days=1)
    return total
