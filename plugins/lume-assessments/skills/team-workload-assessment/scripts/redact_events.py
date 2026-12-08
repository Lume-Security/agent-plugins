#!/usr/bin/env python3
"""Mask credentials and personal data in events.jsonl before any ticket is read for classification.

  python3 redact_events.py --events work/events.jsonl [--out work/events.jsonl] [--key work/people-key.json]

Runs after import (and after merge_events.py, when there are several sources) and before prepare_batches.py, which
refuses events that have not been through this step. Everything happens on this computer; nothing is sent anywhere.

What it does, in every free-text field (summary, description, comments and work notes, status and hand-off text):
  credentials      passwords, passphrases, PINs, one-time codes, API keys, tokens, client secrets, connection-string
                   passwords, private key blocks, credentials in URLs, and well-known token formats (cloud keys,
                   source-control and chat tokens, JSON web tokens) → [CREDENTIAL]
  personal data    email addresses, phone numbers, government and national id numbers, payment card numbers (checked
                   with the Luhn digit), bank account and IBAN numbers, dates of birth, street addresses and IP
                   addresses → [EMAIL], [PHONE], [ID NUMBER], [CARD NUMBER], [ACCOUNT NUMBER], [DATE OF BIRTH],
                   [ADDRESS], [IP ADDRESS]
  people           every person the import saw (requesters, team members, approvers, anyone who wrote a comment)
                   gets a stable pseudonym such as person_3f9a1c7e, in the person fields and wherever their name, login
                   or email address appears in the text. Accounts that are bots by identity (the source says so, or the
                   name is a service or automation account) keep their names, so the cost model can tell rule engines
                   and agents apart. The channel a ticket arrived through never decides this: a person who is the caller on
                   an alert ticket is still a person. A monitoring tool with an ordinary name is given a pseudonym, which
                   costs nothing.

The pseudonyms come from a keyed hash, so the same person gets the same pseudonym in every run that uses the same key
file. The key file (default: people-key.json next to the events) holds that key and the list of pseudonyms with the
names behind them, so the team can look someone up locally. Keep it on this computer: never attach it to the report,
never paste it into a chat.

Limits: a first or last name that is also an ordinary word (Will, Guest, Page) is masked only as part of a full name, so a
bare mention of it can survive; a person named only inside ticket text, who never asked, worked or commented on any ticket in the export, is
not known to the script and can survive. Pattern matching can miss an unusual credential format, or mask a harmless
value. The printout says how much of each kind was masked; spot-check a few tickets before sharing anything.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import re
import secrets
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bid_common import person_is_bot, read_event_dicts  # noqa: E402

REDACTION_VERSION = 1
PSEUDONYM_PREFIX = "person_"
PSEUDONYM_HEX = 8  # 32 bits: two of 5,000 people share one about 0.3% of the time, and a collision stops the run

# --------------------------------------------------------------------------- credentials

_SECRET_LABEL = (r"pass(?:word|wd|code|phrase)?|pwd|pw|pin|otp|one[- ]time code|verification code|mfa code|recovery code|"
                 r"secret|client[ _-]?secret|api[ _-]?key|access[ _-]?key|secret[ _-]?key|private[ _-]?key|"
                 r"(?:auth|access|refresh|bearer|api)?[ _-]?token|shared[ _-]?access[ _-]?key|account[ _-]?key|sas")
# label, then a separator, then the value. After an explicit separator (: = -> =>) the value is masked whatever it looks
# like; after a word (is, was, set to), a dash or a line break it is masked only when it looks like a secret, so "password is expired" keeps its meaning.
LABELLED_SECRET = re.compile(r"(?i)\b(" + _SECRET_LABEL + r")(\s*(?:[:=]|->|=>|\bis\b|\bwas\b|\bset to\b|\s-\s)\s*)([\"']?)([^\s\"',;]{2,})")
_EXPLICIT_SEP = (":", "=", "->", "=>")
# a passphrase is several words: mask the whole phrase, up to the end of the sentence or line
PASSPHRASE = re.compile(r"(?im)\b(pass[ -]?phrase)(\s*(?:[:=]|->|=>|\bis\b|\bwas\b|\bset to\b)\s*)(?:([\"'])([^\n]+?)\3|()([^\n]*?)(?=[.!?;]+(?:\s|$)|$))")
KEY_VALUE_SECRET = re.compile(r"(?i)\b(password|pwd|accountkey|sharedaccesskey|secret|token|sig)=([^;&\s\"']+)")  # connection strings, query strings
URL_CREDENTIALS = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)([^\s/:@]+):([^\s/@]+)@")
PRIVATE_KEY_BLOCK = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S)
BEARER = re.compile(r"(?i)\b(bearer|basic)\s+([A-Za-z0-9._~+/=-]{16,})")
TOKEN_FORMATS = re.compile(
    r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"                      # cloud access key ids
    r"|\bgh[pousr]_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{30,}\b"   # source-control tokens
    r"|\bglpat-[A-Za-z0-9_-]{20,}\b"
    r"|\bxox[abposr]-[A-Za-z0-9-]{10,}\b"                  # chat tokens
    r"|\bAIza[0-9A-Za-z_-]{35}\b"                          # cloud API keys
    r"|\b(?:sk|rk|pk)_(?:live|test)_[0-9A-Za-z]{16,}\b"    # payment API keys
    r"|\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")  # JSON web tokens


_NOT_SECRET_WORDS = {"reset", "expired", "expiring", "locked", "wrong", "incorrect", "invalid", "required", "needed",
                     "changed", "change", "missing", "blank", "empty", "not", "none", "n/a", "na", "unknown", "same",
                     "correct", "the", "my", "a", "an", "still", "now", "also", "working", "rotated", "manager"}


def _looks_secret(value: str) -> bool:
    """After 'is' or 'was', a labelled value is masked only when it looks like a secret, so 'password is expired' keeps its meaning."""
    v = value.strip(".!?)")
    if len(v) < 3 or v.lower() in _NOT_SECRET_WORDS:
        return False
    return bool(re.search(r"\d", v) or re.search(r"[^A-Za-z]", v) or (re.search(r"[a-z]", v) and re.search(r"[A-Z]", v)))


def _mask_labelled(m) -> str:
    label, sep, quote, value = m.groups()
    if "[" in value:  # already masked
        return m.group(0)
    explicit = sep.strip() in _EXPLICIT_SEP and "\n" not in sep  # a value on the next line is judged by its shape
    if not explicit and not _looks_secret(value):
        return m.group(0)
    return f"{label}{sep}{quote}[CREDENTIAL]"


def _mask_passphrase(m) -> str:
    label, sep, q1, quoted, q2, bare = m.groups()
    quote, phrase = (q1, quoted) if q1 else ("", bare)
    if "[" in phrase or not phrase.strip():
        return m.group(0)
    words = [w.strip(".,!?\"'()").lower() for w in phrase.split()]
    if (sep.strip() not in _EXPLICIT_SEP or "\n" in sep) and all(w in _NOT_SECRET_WORDS or not w for w in words):
        return m.group(0)  # 'passphrase is expired' says nothing about the phrase itself
    return f"{label}{sep}{quote}[CREDENTIAL]{quote}"


# --------------------------------------------------------------------------- personal data

EMAIL = re.compile(r"\b[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
IPV4 = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,4})?\b")
PHONE = re.compile(r"(?<![\w-])(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?|\d{3}[\s.-])\d{3,4}[\s.-]\d{4}(?![\w-])"
                   r"|(?<![\w-])\+\d{1,3}(?:[\s.-]?\d{2,4}){3,5}(?![\w-])")
DOB = re.compile(r"(?i)\b(dob|d\.o\.b\.|date of birth|birth ?date|born on)(\s*[:\-]?\s*)(\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}|"
                 r"\d{1,2} [A-Za-z]{3,9},? \d{4}|[A-Za-z]{3,9} \d{1,2},? \d{4})")
LABELLED_ID = re.compile(r"(?i)\b(ssn|social security(?: number| no\.?)?|national (?:id|insurance)(?: number| no\.?)?|ni number|"
                         r"passport(?: number| no\.?)?|driver'?s licen[cs]e(?: number| no\.?)?|tax (?:id|file number)|tin|"
                         r"sin|aadhaar|nhs number)(\s*(?:[:#]|no\.?|number|is)?\s*)(\d{2,4}(?:[ -]\d{2,4}){1,3}|(?:(?-i:[A-Z]{1,3})[ -]?)?\d[A-Za-z0-9]*(?:-[A-Za-z0-9]+|[ ](?:\d[A-Za-z0-9]*|(?-i:[A-Z])\b)){0,5}|(?-i:[a-z]{2})[ -]?\d[A-Za-z0-9]*(?:-[A-Za-z0-9]+|[ ](?:\d[A-Za-z0-9]*|(?-i:[a-z])\b)){0,5}|[A-Za-z0-9-]{5,20})\b")
LABELLED_ACCOUNT = re.compile(r"(?i)\b(bank account(?: number| no\.?)?|account (?:number|no\.?)|acct(?: no\.?| #)?|routing(?: number| no\.?)?|"
                              r"sort code|aba)(\s*[:#]?\s*)(\d[\d -]{4,20}\d)")
ADDRESS = re.compile(r"\b\d{1,5}\s+(?:[A-Z][a-z]+\.?\s){1,3}(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Court|Ct|"
                     r"Way|Place|Pl|Terrace|Close|Crescent|Parkway|Pkwy|Highway|Hwy)\b\.?(?:,?\s(?:Apt|Suite|Unit|#)\s?\w+)?")


def _is_labelled_id(value: str) -> bool:
    """A value after an id label counts only if it has a digit and 5+ letters and digits.
    A lowercase two-letter prefix ("qq 12 34 56 c") needs 6+ digits, so a word such as
    "to 2026" is not taken for an id."""
    if not re.search(r"\d", value) or len(re.sub(r"[^A-Za-z0-9]", "", value)) < 5:
        return False
    if value[:1].islower():
        return len(re.sub(r"\D", "", value)) >= 6
    return True


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
        alt = not alt
    return total % 10 == 0


# Words that are also a person's first or last name, or a role or mailbox name. They are matched as part of a full name
# or an address, never alone, so "System check by admin" and "Will reset later" read as written.
COMMON_WORDS = frozenset("""
    system administrator admin guest service desk help helpdesk support security user users team operations office
    will mark grant bill may june april august rose hope faith grace joy art pat ray dean page long young white black
    brown green hall wood stone field price cook bell king bishop frank rich chase hunter case major sage reed
    """.split())
SYSTEM_NAMES = frozenset({"system", "system administrator", "administrator", "guest"})  # default accounts, not people


class Masker:
    def __init__(self, people: dict):
        """people: {exact string (display, id, login, email) → pseudonym}."""
        self.counts = Counter()
        self.people = people
        exact = sorted((k for k in people if len(k) >= 3), key=len, reverse=True)
        self._exact = re.compile(r"(?<![\w.@-])(" + "|".join(re.escape(k) for k in exact) + r")(?![\w@-])", re.I) if exact else None
        self._lower = {k.lower(): v for k, v in people.items()}
        tokens = {}
        for real, alias in people.items():
            if "@" in real or real.startswith(PSEUDONYM_PREFIX):
                continue
            for part in re.split(r"[\s,.()]+", real):
                if len(part) >= 3 and part[:1].isupper() and not part.isupper() and part.lower() not in COMMON_WORDS:
                    tokens.setdefault(part, set()).add(alias)
        # a first or last name shared by two people becomes a plain [NAME]
        self._tokens = {k: (next(iter(v)) if len(v) == 1 else "[NAME]") for k, v in tokens.items()}
        self._token_re = re.compile(r"\b(" + "|".join(re.escape(k) for k in sorted(self._tokens, key=len, reverse=True)) + r")\b") if self._tokens else None

    def _sub(self, pattern, text, kind, repl):
        def f(m):
            out = repl(m)
            if out != m.group(0):
                self.counts[kind] += 1
            return out
        return pattern.sub(f, text)

    def text(self, s: str) -> str:
        if not s:
            return s
        s = self._sub(PRIVATE_KEY_BLOCK, s, "credential", lambda m: "[CREDENTIAL]")
        s = self._sub(URL_CREDENTIALS, s, "credential", lambda m: f"{m.group(1)}[CREDENTIAL]@")
        s = self._sub(TOKEN_FORMATS, s, "credential", lambda m: "[CREDENTIAL]")
        s = self._sub(BEARER, s, "credential", lambda m: f"{m.group(1)} [CREDENTIAL]")
        s = self._sub(KEY_VALUE_SECRET, s, "credential", lambda m: f"{m.group(1)}=[CREDENTIAL]")
        s = self._sub(PASSPHRASE, s, "credential", _mask_passphrase)
        s = self._sub(LABELLED_SECRET, s, "credential", _mask_labelled)
        # people before generic email masking, so a known address becomes that person's pseudonym
        if self._exact:
            s = self._sub(self._exact, s, "person", lambda m: self._lower.get(m.group(1).lower(), m.group(1)))
        s = self._sub(EMAIL, s, "email", lambda m: "[EMAIL]")
        s = self._sub(DOB, s, "date_of_birth", lambda m: f"{m.group(1)}{m.group(2)}[DATE OF BIRTH]")
        s = self._sub(LABELLED_ID, s, "id_number", lambda m: f"{m.group(1)}{m.group(2)}[ID NUMBER]" if _is_labelled_id(m.group(3)) else m.group(0))  # a word after the label ("passport renewal") is not an id
        s = self._sub(LABELLED_ACCOUNT, s, "account_number", lambda m: f"{m.group(1)}{m.group(2)}[ACCOUNT NUMBER]")
        s = self._sub(SSN, s, "id_number", lambda m: "[ID NUMBER]")
        s = self._sub(IBAN, s, "account_number", lambda m: "[ACCOUNT NUMBER]" if re.search(r"\d.*\d", m.group(0)[4:]) else m.group(0))
        s = self._sub(CARD, s, "card_number", lambda m: "[CARD NUMBER]" if _luhn(re.sub(r"\D", "", m.group(0))) and len(re.sub(r"\D", "", m.group(0))) >= 13 else m.group(0))
        s = self._sub(IPV4, s, "ip_address", lambda m: "[IP ADDRESS]")
        s = self._sub(PHONE, s, "phone", lambda m: "[PHONE]" if len(re.sub(r"\D", "", m.group(0))) >= 10 else m.group(0))
        s = self._sub(ADDRESS, s, "address", lambda m: "[ADDRESS]")
        if self._token_re:
            s = self._sub(self._token_re, s, "person", lambda m: self._tokens[m.group(1)])
        return s


# --------------------------------------------------------------------------- people

def load_key(path: Path) -> dict:
    if path.exists():
        doc = json.loads(path.read_text(encoding="utf-8"))
        if "salt" in doc:
            doc.setdefault("people", {})
            return doc
    return {"salt": secrets.token_hex(16), "people": {}}


def pseudonym(salt: str, ident: str) -> str:
    return PSEUDONYM_PREFIX + hmac.new(bytes.fromhex(salt), ident.strip().lower().encode("utf-8"), hashlib.sha256).hexdigest()[:PSEUDONYM_HEX]


def is_bot_person(p: dict, role: str = "") -> bool:
    """A bot by identity: the source says so (account_type, or the importer's bot role on a touch) or the name is one.
    How a ticket arrived (an alert channel) says nothing about who the caller is, and is never passed in as a role."""
    return role == "bot" or p.get("account_type") in ("bot", "app") or person_is_bot(p)


def collect_people(events: list) -> tuple:
    """Every human person in the events, keyed by id, with every string that names them; and the bot identities."""
    humans, bots = {}, set()

    def add(p, role=""):
        if not p or not (p.get("id") or p.get("display")):
            return
        key = (p.get("id") or p.get("display")).strip()
        if is_bot_person(p, role) or key.lower() in SYSTEM_NAMES:
            bots.update(x for x in (p.get("id"), p.get("display")) if x)
            return
        names = humans.setdefault(key, set())
        names.update(x.strip() for x in (p.get("id"), p.get("display")) if x and x.strip())

    for e in events:
        add(e["requester"])
        for p in e.get("responders") or []:
            add(p)
        for p in e.get("participants") or []:
            add(p)
        for t in e.get("touches") or []:
            add(t.get("actor"), t.get("actor_role", ""))
    # extra.assignee is a display name. When the same person is already known by an id (Jira's accountId), the name is
    # theirs, not a second person; only a name nobody else carries becomes a person of its own.
    known = {n.lower() for names in humans.values() for n in names}
    for e in events:
        asg = e["extra"].get("assignee")
        if isinstance(asg, str) and asg and asg.strip().lower() not in known:
            add({"id": asg, "display": asg})
            known.add(asg.strip().lower())
    return humans, bots


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--events", required=True)
    ap.add_argument("--out", help="default: overwrite --events")
    ap.add_argument("--key", help="pseudonym key and lookup file; default: people-key.json next to the output. Keep it local.")
    a = ap.parse_args()
    src = Path(a.events)
    out = Path(a.out) if a.out else src
    key_path = Path(a.key) if a.key else out.parent / "people-key.json"
    events = list(read_event_dicts(src))
    if not events:
        sys.exit(f"no events in {src}")
    already = sum(1 for e in events if e["extra"].get("redaction"))
    if already == len(events):
        print(f"{src}: all {len(events)} events are already masked (version {events[0]['extra']['redaction'].get('version')}); nothing to do")
        if out != src:
            out.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        return
    if already:
        sys.exit(f"{src} mixes masked and unmasked events ({already} of {len(events)} masked). Re-import, merge, then run this once on the merged file.")

    key = load_key(key_path)
    humans, bots = collect_people(events)
    alias_of = {pid: pseudonym(key["salt"], pid) for pid in humans}
    seen = {}
    for pid, al in alias_of.items():
        if seen.setdefault(al, pid) != pid:
            sys.exit(f"two different people got the pseudonym {al}. Nothing was written. Move {key_path} aside (a new key gives new pseudonyms) and run again.")
    lookup = {}
    for pid, names in humans.items():
        al = alias_of[pid]
        for n in names | {pid}:
            lookup[n] = al
            if "@" in n:  # an email also names its login and the dotted form of the name
                local = n.split("@")[0]
                if len(local) >= 4 and local.lower() not in COMMON_WORDS and not re.fullmatch(r"(?:it|service|help|support)[._-]?(?:desk|team|help|support|admin|ops|requests?)?\d*", local, re.I):
                    lookup.setdefault(local, al)
            elif " " in n:
                lookup.setdefault(re.sub(r"\s+", ".", n.lower()), al)
                parts = n.split()
                lookup.setdefault(f"{parts[-1]}, {' '.join(parts[:-1])}", al)  # "Last, First"
    m = Masker(lookup)

    def person(p, role=""):
        if not p:
            return p
        pid = (p.get("id") or p.get("display") or "").strip()
        if pid in alias_of and not is_bot_person(p, role):
            al = alias_of[pid]
            return {**p, "id": al, "display": al}
        if pid in bots or is_bot_person(p, role):
            return p  # system and bot accounts are not people; their names and addresses are how the cost model recognises them
        return {**p, "id": m.text(p.get("id") or ""), "display": m.text(p.get("display") or "")}

    for e in events:
        before = Counter(m.counts)
        e["requester"] = person(e["requester"])
        e["responders"] = [person(p) for p in e.get("responders") or []]
        e["participants"] = [person(p) for p in e.get("participants") or []]
        for t in e.get("touches") or []:
            t["actor"] = person(t["actor"], t.get("actor_role", ""))
            t["text"] = m.text(t.get("text") or "")
        for f in ("summary", "body", "thread_text"):
            e[f] = m.text(e.get(f) or "")
        x = e["extra"]
        for k, v in list(x.items()):
            if k in ("department", "group", "priority", "status", "issue_type", "source_via", "parent_key", "updated", "channel", "stage", "approval"):
                continue
            if isinstance(v, str) and v:
                x[k] = lookup.get(v.strip(), None) or m.text(v)
            elif isinstance(v, list):
                x[k] = [(lookup.get(i.strip()) or m.text(i)) if isinstance(i, str) else i for i in v]
        if isinstance(x.get("requester_name"), str):
            x["requester_name"] = lookup.get(x["requester_name"], x["requester_name"])
        here = m.counts - before
        x["redaction"] = {"version": REDACTION_VERSION, "masked": dict(here), "people": "pseudonymised"}

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    key["people"].update({alias_of[pid]: sorted(names)[0] if names else pid for pid, names in humans.items()})
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_text(json.dumps({"note": "Local lookup for the pseudonyms in this assessment. Keep it on this computer; never share or attach it.",
                                    "salt": key["salt"], "people": dict(sorted(key["people"].items()))}, indent=1, ensure_ascii=False), encoding="utf-8")

    c = m.counts
    labels = [("credential", "credentials"), ("email", "email addresses"), ("phone", "phone numbers"), ("id_number", "government or national id numbers"),
              ("card_number", "payment card numbers"), ("account_number", "bank account numbers"), ("date_of_birth", "dates of birth"),
              ("address", "street addresses"), ("ip_address", "IP addresses"), ("person", "names, logins or addresses of people in the text")]
    touched = sum(1 for e in events if e["extra"]["redaction"]["masked"])
    print(f"masked {len(events)} events → {out}")
    print(f"  people: {len(humans)} given pseudonyms (person_xxxxxxxx); {len(bots)} bot or system accounts keep their names")
    for k, label in labels:
        print(f"  {label}: {c.get(k, 0)}")
    print(f"  tickets with anything masked: {touched}")
    print(f"  pseudonym key: {key_path}  (keep it on this computer; never share it or attach it to the report)")


if __name__ == "__main__":
    main()
