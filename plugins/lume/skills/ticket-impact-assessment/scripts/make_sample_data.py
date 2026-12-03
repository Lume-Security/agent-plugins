#!/usr/bin/env python3
"""Write a synthetic service-desk export for demos and tests: assets/sample/service-desk-sample.csv.

Every name, ticket and company in it is invented ("Example Holdings"). Columns follow a ServiceNow-style
export so the column-mapping step has something real to do. Deterministic (fixed seed): re-running it
writes the same file.

  python3 make_sample_data.py [--out ../assets/sample/service-desk-sample.csv] [--n 360]

It also writes assets/sample/servicenow/: the same kind of desk as a multi-table ServiceNow export (incident,
sc_req_item, sc_task, sc_request, metric_instance) with journal cells, for the ServiceNow path; and
assets/sample/jira/: a Jira Service Management project as Jira search-result page files, plus the same tickets as a CSV.
"""
from __future__ import annotations

import argparse
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIRST = ["Avery", "Bram", "Calla", "Dorian", "Elowen", "Fenn", "Greer", "Hollis", "Ines", "Jory", "Kestrel", "Lark", "Marlo", "Nell", "Orrin",
         "Perrin", "Quinby", "Rook", "Saffi", "Tamsin", "Ulric", "Vesper", "Wren", "Xanthe", "Yarrow", "Zeph", "Briony", "Corwin", "Delphine", "Ember"]
LAST = ["Quillfeather", "Tollingham", "Marrowgate", "Brindlecombe", "Ashworthy", "Fennimore", "Glasswick", "Hartcastle", "Inglebrook", "Juniperly",
        "Kettleby", "Larkspur", "Mosswood", "Nettlefold", "Oakhurst", "Pebbleton", "Quarrington", "Rushbrook", "Saltmarsh", "Thistlewood"]
TEAM = ["Morwenna Glasswick", "Tobias Kettleby", "Ottilie Rushbrook", "Caspian Mosswood", "Isolde Pebbleton", "Leander Saltmarsh"]
APPS = ["the CRM", "the expense system", "the data warehouse", "the HR portal", "the trading dashboard", "the contract repository", "the BI workspace", "the document vault"]
FOLDERS = ["Finance > Q3 Close", "Legal > Contracts 2026", "Deals > Project Heron", "HR > Policies", "Investments > Pipeline"]

# (category, summary template, description, hours-to-resolve range, comments, share)
BUSINESS = [
    ("Access", "Access request: {app}", "Hi, I need access to {app} for my new responsibilities. My manager has approved. Thanks", (6, 120), "Sent to the application owner for approval.|Following up with the approver, any update?|Access granted, please sign out and back in to see it.", 9),
    ("Access", "Please add me to the {folder} folder", "I can't open {folder}, it says I don't have permission. Need it for the month-end pack today.", (3, 60), "Checked with the site owner.|Added you to the members group, should work within the hour.", 6),
    ("Access", "Admin rights to install a tool", "Can I get local admin for an afternoon to install a plotting tool?", (24, 200), "Raised for security review.|Approved for 4 hours, rights expire automatically.", 2),
    ("Identity", "Locked out of my account", "I'm locked out after the password change, can't log in to anything.", (0.3, 3), "Unlocked and reset, user confirmed sign-in.", 6),
    ("Identity", "MFA prompts not arriving on new phone", "Got a new phone and the authenticator didn't transfer. Can't approve sign-ins.", (1, 8), "Re-registered the authenticator with the user on a call.", 4),
    ("Identity", "Blocked signing in while travelling", "I'm in Singapore for a client meeting and sign-in is blocked. I can't get to email or files.", (8, 30), "Travel exception needs approval from security.|Approved, added a temporary location exception until Friday.", 2),
    ("Software", "{app} keeps crashing", "{app} closes every time I export a report. Tried restarting.", (4, 72), "Cleared the local cache and repaired the install, user to confirm.|Still crashing? Can you send a screenshot of the error?", 6),
    ("Software", "Licence needed for diagramming tool", "Need a licence for the diagramming tool for a client deliverable next week.", (24, 160), "Requested budget approval from the department head.|Licence assigned.", 3),
    ("Software", "Usage limit reached on the writing assistant", "Hit the monthly limit on the writing assistant again, can it be raised?", (20, 140), "Checking current seats and policy with the approver.|Limit raised for this month.", 3),
    ("Software", "New software request: survey tool", "Our team wants to use an online survey tool for client feedback. Can IT review it?", (100, 400), "Sent the vendor questionnaire to the security team.|Review complete, approved with SSO.", 2),
    ("Email", "Email from a client is stuck in quarantine", "A client says they sent me the signed agreement but I never got it.", (1, 10), "Released from quarantine and allow-listed the sender domain.", 4),
    ("Email", "Outlook not syncing on laptop", "Outlook shows 'disconnected' since this morning, can't send.", (1, 12), "Rebuilt the profile, mail syncing again.", 4),
    ("Email", "Delegate access to the CEO calendar", "Please give me delegate access to the CEO's calendar so I can book meetings.", (4, 48), "Confirmed with the executive office.|Delegation set up.", 2),
    ("Hardware", "Laptop very slow", "My laptop takes ten minutes to boot and freezes in calls.", (8, 96), "Ran diagnostics, disk nearly full and failing health check.|Swapped to a loaner while the drive is replaced.", 5),
    ("Hardware", "Second monitor not detected", "The dock doesn't see my second monitor since the update.", (2, 30), "Updated the dock firmware, both screens working.", 3),
    ("Hardware", "Headset microphone not working in calls", "People can't hear me in calls with the headset.", (2, 48), "Replaced the headset.", 2),
    ("Hardware", "Printer on 4th floor jammed", "The 4th floor printer shows a jam but there's no paper stuck.", (2, 24), "Cleared the rear tray and restarted the queue.", 2),
    ("Onboarding", "New starter: {name} starting {date}", "Please set up laptop, accounts and access for {name}, joining Finance on {date}.", (48, 260), "Account created, laptop being imaged.|Waiting for the hiring manager to confirm application access.|All set, credentials sent to the manager.", 4),
    ("Offboarding", "Leaver: {name}, last day {date}", "{name} leaves on {date}. Please remove access and collect the laptop.", (24, 160), "Access removed and mailbox converted.|Laptop collected.", 3),
    ("Data", "Report in the BI workspace not refreshing", "The weekly sales report shows last month's numbers.", (6, 120), "Gateway credentials had expired; refreshed and rescheduled.", 3),
    ("Data", "Need a new data extract for the board pack", "Can we get a monthly extract of client balances for the board pack?", (40, 300), "Scoped with the data team.|Extract scheduled for the first of each month.", 2),
    ("Security", "Suspicious email asking me to update bank details", "Got an email that looks like it's from our CFO asking to update bank details. Phishing?", (0.5, 6), "Confirmed phishing, blocked the sender and purged from all mailboxes.", 3),
    ("Facilities", "Meeting room screen won't connect", "The screen in room Harbour won't pick up my laptop.", (1, 24), "Reset the room controller.", 2),
    ("Facilities", "Badge not opening the 5th floor", "My badge stopped working on the 5th floor doors.", (2, 30), "Re-enabled the floor on the badge profile.", 2),
    ("How-to", "How do I share a large file with a client?", "What's the approved way to send a 2GB file to a client?", (0.5, 8), "Sent the guide for secure external sharing links.", 4),
    ("How-to", "Where do I find the VPN instructions?", "Working from home tomorrow, how do I connect?", (0.5, 6), "Shared the remote access guide.", 2),
]
INTERNAL = [
    ("Infrastructure", "Monthly patch cycle: servers", "Monthly server patching window.", (24, 72), "Patched 41 servers, two needed a second reboot.", 4),
    ("Infrastructure", "Renew TLS certificate for the client portal", "Certificate expires in 21 days.", (24, 200), "Renewed and deployed, checked chain.", 1),
    ("Infrastructure", "Firewall rule for new vendor integration", "Open outbound to the vendor's API range.", (24, 240), "Change approved at CAB.|Rule in place and tested.", 2),
    ("Security", "Quarterly vulnerability scan remediation", "Remediate the high findings from the quarterly scan.", (100, 600), "Remediated 12 of 15, three need vendor patches.", 1),
]
MACHINE = [
    ("Monitoring", "Disk space warning on SRV-APP-{n:02d}", "Volume D: is above 90% used.", "svc.monitoring@example-holdings.test", (1, 48), "", 10, "system_alert"),
    ("Monitoring", "Backup job completed with warnings: NIGHTLY-{n:02d}", "Backup job finished with 2 warnings.", "noreply@backup.example-holdings.test", (1, 30), "", 8, "system_alert"),
    ("Mail", "Undeliverable: Re: invoice {n}", "Delivery has failed to these recipients.", "MicrosoftExchange329e71ec88ae4615bbc36ab6ce41109e@example-holdings.test", (0.5, 20), "", 6, "system_alert"),
    ("Checks", "Daily health check - Floor {n}", "Walk the floor checklist: room panels, screens, printers.", "Service Desk Automation", (2, 10), "Checklist completed", 18, "process_generated"),
    ("Leaver", "Leaver access confirmation - {app} - {name}", "Confirm access to {app} has been removed for {name}.", "svc.hr-feed@example-holdings.test", (8, 120), "Confirmed removed.", 8, "process_generated"),
]

# Security-team work added in skill 1.3: leavers, vulnerabilities, patching, alerts. Generated with their own random
# stream and their own number range, after the tickets above, so the earlier tickets keep their ids and content.
# (kind, category, summary, description, caller for machine rows, hours-to-resolve range, notes, count, priority)
SECURITY = [
    ("b", "Offboarding", "Urgent leaver: disable {name} today", "{name} has left with immediate effect. Please disable sign-in, revoke sessions and recover the laptop today.", "", (2, 40),
     "Sign-in disabled and sessions revoked.|Waiting on the manager to confirm who takes over the mailbox and shared files.|Mailbox delegated, licences released, laptop collected.", 7, "2 - High"),
    ("b", "Offboarding", "Contractor finished: remove access for {name}", "The contract for {name} ended last week. Their accounts still look active in {app}.", "", (20, 200),
     "Found active accounts in three applications.|Asked each application owner to confirm removal.|All access removed and recorded.", 6, "2 - High"),
    ("b", "Security", "Lost laptop reported", "I left my laptop in a taxi last night. It has client files on it.", "", (1, 20),
     "Device locked and wiped remotely, sign-in sessions revoked.|Replacement laptop issued.", 3, "1 - Critical"),
    ("b", "Security", "Website blocked by the web filter, needed for client work", "The client's document portal is blocked as 'uncategorised'. I need it for a deadline this week.", "", (4, 60),
     "Checked the site reputation and the client contract.|Allowed for the deal team only, review in 90 days.", 4, "3 - Moderate"),
    ("i", "Security", "Critical vulnerability: remote access gateway firmware (finding VULN-{n4})", "The scanner reports a critical finding on the remote access gateway. A vendor patch is available.", "", (48, 400),
     "Change raised for an emergency window.|Waiting on the network vendor to confirm the upgrade path.|Firmware upgraded and rescanned clean.", 4, "1 - Critical"),
    ("i", "Security", "High vulnerability: outdated encryption library on {n} application servers (finding VULN-{n4})", "High finding from the weekly scan. The library is bundled with several applications.", "", (120, 900),
     "Identified the owning team for each server.|Patched in two waves after the application owners tested.|Rescan confirms the finding is closed.", 6, "2 - High"),
    ("i", "Security", "High vulnerability: unsupported browser version on {n2} laptops (finding VULN-{n4})", "Laptops that missed the last update ring are still on an unsupported browser version.", "", (72, 500),
     "Pushed the update to the missed devices.|Eleven laptops have not checked in; chasing their users.|All but two updated; the last two are on leave.", 5, "2 - High"),
    ("i", "Security", "Patch vulnerable logging package in the client portal (finding VULN-{n4})", "A vulnerable version of a logging package is in the client portal build.", "", (48, 360),
     "Confirmed the package version in the build.|Waiting on the portal vendor for a tested release.|Deployed the fixed build and rescanned.", 4, "2 - High"),
    ("i", "Infrastructure", "Emergency patch: operating system update for the file servers", "Out-of-cycle operating system update for an actively exploited flaw.", "", (24, 160),
     "Patched the passive nodes, failed over, patched the rest.", 4, "2 - High"),
    ("i", "Security", "Quarterly access review: {app}", "Review who has access to {app} and confirm each with their manager.", "", (100, 500),
     "Exported the member list and sent it to the managers.|Chasing four managers who have not replied.|Removed nine accounts nobody claimed; evidence filed.", 4, "3 - Moderate"),
    ("i", "Security", "Third-party breach notice: check our exposure to a vendor incident", "A vendor has disclosed a security incident. Check what data and credentials we share with them.", "", (24, 200),
     "Listed the integrations and shared credentials with this vendor.|Rotated the two shared secrets and confirmed no unusual access.", 2, "2 - High"),
    ("m", "Security", "Endpoint protection: malware blocked on LT-{n3}", "A malicious file was blocked and quarantined.", "svc.endpoint@example-holdings.test", (1, 30),
     "Checked the device and the user's recent downloads; no further action.", 8, "3 - Moderate"),
    ("m", "Security", "Sign-in risk alert: unfamiliar location for {name}", "A sign-in from an unfamiliar country was flagged as risky.", "svc.identity-protection@example-holdings.test", (1, 24),
     "Confirmed with the user that they are travelling; dismissed.", 6, "2 - High"),
    ("m", "Security", "Vulnerability scan: new high findings this week", "The weekly scan found new high findings. See the attached report.", "svc.vulnscan@example-holdings.test", (24, 300),
     "", 5, "2 - High"),
]
# Security and compliance work added in skill 1.7, in every sample: vulnerability updates, patching, audit evidence and
# incident investigation. Generated after the existing tickets with their own random stream and number range, so the
# earlier tickets keep their ids and content.
# (kind b = asked by the business / i = raised by the team, category, summary, description, hours range, notes, priority)
SEC_WORK = [
    ("i", "Security", "Vulnerability update: {cve} in the VPN client, {n2} devices outstanding", "Weekly update on the remediation of {cve}. Track the devices still on the vulnerable version until the count reaches zero.", (72, 600),
     "Week 1: about 60% of devices updated through the normal ring.|Week 2: chased the owners of the devices that have not checked in.|Week 3: every device updated or retired; rescan clean.", "2 - High"),
    ("b", "Audit", "Audit evidence request: user access list for {app}", "The external auditors need the list of users with access to {app} as of quarter end, with their roles and last sign-in. They have asked for it by the end of next week.", (8, 120),
     "Exported the user list and roles.|Asked the application owner to confirm the admin accounts.|Evidence uploaded to the audit folder.", "3 - Moderate"),
    ("b", "Security", "Suspicious email: I clicked the link and entered my password", "I think I fell for a phishing email this morning. I entered my password on the page before I noticed the address was wrong.", (1, 30),
     "Password reset and sessions revoked.|Reviewed the sign-in logs and mailbox rules; one forwarding rule removed.|No further activity seen; user briefed.", "1 - Critical"),
    ("i", "Infrastructure", "Monthly patch cycle: workstations", "Monthly workstation patching through the pilot and broad rings.", (48, 200),
     "Pilot ring patched.|Broad ring patched; 14 laptops deferred by their users.|Chased the deferred laptops; all compliant.", "3 - Moderate"),
    ("i", "Security", "Critical vendor advisory: {cve} in the firewall operating system", "The firewall vendor has published a critical advisory with a fixed release. Our version is affected.", (24, 300),
     "Confirmed the affected version on both firewalls.|Emergency change approved; waiting for the maintenance window.|Upgraded both nodes and verified the fixed version.", "1 - Critical"),
    ("i", "Audit", "Collect evidence: quarterly backup restore test", "Run the quarterly restore test and file the evidence for the control.", (8, 80),
     "Restored the sample set to the isolated environment.|Screenshots and timings filed against the control.", "3 - Moderate"),
    ("i", "Security", "Investigate: impossible-travel sign-ins for {name}", "Two sign-ins for {name} within an hour from different countries. Establish whether the account is compromised.", (2, 48),
     "Pulled the sign-in logs; the second location is a mobile carrier gateway.|Confirmed with the user and their manager that they were travelling; no compromise.", "2 - High"),
    ("b", "Infrastructure", "Patch exception request: finance application server cannot take this month's update", "The finance application vendor has not certified this month's update. Requesting an exception until their next release so month-end close is not put at risk.", (24, 240),
     "Checked the vendor's support statement.|Exception approved by the security lead for 30 days with a compensating control.|Recorded in the exceptions register.", "3 - Moderate"),
    ("b", "Audit", "Audit evidence request: joiners and leavers for the quarter", "For the access-control test the auditors need every joiner and leaver this quarter with the dates their accounts were created and disabled.", (16, 160),
     "Pulled the joiner and leaver lists from the HR feed.|Matched each one to the directory audit log by hand.|Three leavers needed an explanation; evidence and notes sent to the audit lead.", "3 - Moderate"),
    ("i", "Security", "Vulnerability scan finding: default credentials on a network printer (finding VULN-{n4})", "The scanner found a printer still using the manufacturer's default administrator password.", (24, 200),
     "Found the printer and its owner.|Password changed and the admin page restricted to the management network.|Rescan confirms the finding is closed.", "2 - High"),
    ("i", "Security", "Incident investigation: malware detected on LT-{n3}, containment and root cause", "Endpoint protection flagged and quarantined a malicious file. Contain the device and establish how it arrived.", (8, 100),
     "Device isolated from the network.|Traced the file to a download from a personal webmail account.|Device rebuilt, user briefed, indicators added to the block list.", "2 - High"),
    ("i", "Audit", "Collect evidence: MFA enforcement and conditional access policies", "The auditors have asked for evidence that multi-factor sign-in is enforced for all users, including the exclusions.", (4, 60),
     "Exported the policies and the exclusion group.|Two service accounts in the exclusion group needed a written justification; added.", "3 - Moderate"),
    ("i", "Infrastructure", "Monthly patch cycle: network devices", "Firmware and operating system updates for switches, wireless controllers and firewalls.", (24, 120),
     "Updated the access switches floor by floor.|Wireless controllers updated after hours; one access point needed a manual reset.", "3 - Moderate"),
    ("b", "Security", "Possible data sent to the wrong recipient", "I sent a spreadsheet with client details to the wrong external address. Can it be recalled?", (4, 80),
     "Recalled the message where possible and asked the recipient to confirm deletion.|Logged with the privacy lead for assessment.|Assessed as low risk; recorded.", "2 - High"),
    ("b", "Audit", "Auditor follow-up: evidence that leaver {name} was disabled on time", "The auditors have picked {name} as a sample and want proof the account was disabled on the leave date.", (8, 100),
     "Pulled the sign-in and directory logs for the account.|The request reached us two days after the leave date; explained the gap to the auditor.|Evidence and explanation filed.", "3 - Moderate"),
    ("i", "Security", "Investigate: unusual volume of file downloads by {name}", "The data-loss alerting flagged several thousand downloads from the document vault in one afternoon.", (8, 120),
     "Pulled the audit log for the document vault.|Asked the manager whether the activity was expected.|Confirmed as a planned migration; closed with a note.", "2 - High"),
    ("i", "Infrastructure", "Third-party application patching: PDF reader and browser plugins", "Out-of-band updates for the PDF reader and browser plugins after this month's vendor bulletins.", (24, 160),
     "Packaged and tested the updates.|Deployed to all laptops; nine have not checked in.", "3 - Moderate"),
    ("b", "Audit", "Client security questionnaire: vulnerability and patching status", "A client's due-diligence questionnaire asks for our open critical and high vulnerabilities, our patching timelines and the date of the last penetration test. Due Friday.", (8, 80),
     "Pulled the open findings from the scanner and three months of closure times.|Reviewed the wording with the security lead.|Answers sent to the client team.", "2 - High"),
    ("i", "Security", "Post-incident review: phishing campaign targeting the finance team", "Write up last week's phishing campaign: who received it, who clicked, what was contained and what changes follow.", (24, 200),
     "Collected the mail trace and the click reports.|Interviewed the two people who entered credentials.|Review circulated; mail filter rule and training follow-up agreed.", "3 - Moderate"),
    ("i", "Audit", "Annual penetration test: gather scoping information and evidence", "Prepare the scope, network diagrams and test accounts for the annual penetration test, and collect the remediation evidence afterwards.", (40, 300),
     "Scope and diagrams sent to the testers.|Test accounts created with an expiry date.|Findings received; remediation tickets raised and linked.", "3 - Moderate"),
]


def sec_work(seed: int, people: list, start: datetime, as_of: datetime, count: int) -> list:
    """count tickets drawn from SEC_WORK (every template at least once when count allows), as neutral records the
    per-format writers below turn into rows."""
    rng = random.Random(seed)
    out = []
    for j in range(count):
        kind, cat, summ, desc, (lo, hi), notes, prio = SEC_WORK[j % len(SEC_WORK)] if j < len(SEC_WORK) else rng.choice(SEC_WORK)
        recent = rng.random() < 0.45
        day0 = (as_of - timedelta(days=58)) if recent else start
        opened = day0 + timedelta(seconds=rng.random() * (as_of - timedelta(days=2) - day0).total_seconds())
        while opened.weekday() >= 5:
            opened += timedelta(days=1)
        opened = opened.replace(hour=rng.choice([8, 9, 10, 11, 13, 14, 15, 16]), minute=rng.randrange(60), second=0, microsecond=0)
        kw = dict(name=rng.choice(people), app=rng.choice(APPS), n2=rng.randrange(12, 60), n3=f"{rng.randrange(100, 999)}", n4=f"{rng.randrange(1000, 9999)}",
                  cve=f"CVE-2026-{rng.randrange(20000, 49999)}")
        hours = rng.uniform(lo, hi)
        done = opened + timedelta(hours=hours)
        is_open = done > as_of or rng.random() < 0.1
        lines = [c for c in notes.split("|") if c]
        if is_open:
            lines = lines[:max(1, len(lines) - 1)]
        end = min(as_of, done)
        stamps = [min(end, opened + timedelta(hours=hours * (k + 0.5) / len(lines))) for k in range(len(lines))]
        if not is_open:
            stamps[-1] = done
        out.append({"kind": kind, "cat": cat, "summary": summ.format(**kw), "desc": desc.format(**kw), "opened": opened, "hours": hours, "done": None if is_open else done,
                    "notes": list(zip(stamps, lines)), "priority": prio, "requester": rng.choice(TEAM[3:]) if kind == "i" else rng.choice(people),
                    "assignee": rng.choice(TEAM[3:]), "waits": kind == "b" or "approved" in notes or "Waiting" in notes or "waiting" in notes,
                    "chase": kind == "b" and rng.random() < 0.3})
    return sorted(out, key=lambda r: r["opened"])


DEPARTMENTS = ["Finance", "Finance", "Investments", "Investments", "Investments", "Legal", "Operations", "Operations", "Client Services", "Client Services", "HR", "Executive Office"]


def security_rows(people: list, start: datetime, as_of: datetime) -> list:
    rng = random.Random(20261201)
    rows, j = [], 0
    for kind, cat, summ, desc, bot, (lo, hi), notes, count, prio in SECURITY:
        for _ in range(count):
            recent = rng.random() < 0.45  # enough of these in the last two months to show in the recent section
            day0 = (as_of - timedelta(days=58)) if recent else start
            opened = day0 + timedelta(seconds=rng.random() * (as_of - timedelta(days=2) - day0).total_seconds())
            while opened.weekday() >= 5:
                opened += timedelta(days=1)
            opened = opened.replace(hour=rng.choice([8, 9, 10, 11, 13, 14, 15, 16]), minute=rng.randrange(60))
            kw = dict(name=rng.choice(people), app=rng.choice(APPS), n=rng.randrange(4, 40), n2=rng.randrange(12, 60), n3=f"{rng.randrange(100, 999)}", n4=f"{rng.randrange(1000, 9999)}")
            hours = rng.uniform(lo, hi)
            resolved = opened + timedelta(hours=hours)
            state = "Resolved"
            if resolved > as_of or (kind == "i" and rng.random() < 0.12):
                resolved, state = None, rng.choice(["In Progress", "Awaiting Approval", "On Hold"])
            updated = resolved or min(as_of, opened + timedelta(hours=rng.uniform(1, max(2, hours * 0.5))))
            lines = [c for c in notes.split("|") if c]
            if state != "Resolved":
                lines = lines[:max(1, len(lines) - 1)]
            caller = bot if kind == "m" else rng.choice(TEAM[4:]) if kind == "i" else rng.choice(people)
            rows.append({
                "number": "", "short_description": summ.format(**kw), "description": desc.format(**kw), "caller_id": caller,
                "assigned_to": "" if (kind == "m" and rng.random() < 0.3) else rng.choice(TEAM[3:]),
                "assignment_group": "Security" if cat == "Security" else "Service Desk" if kind == "b" else "Infrastructure",
                "opened_at": opened.strftime("%Y-%m-%d %H:%M:%S"), "resolved_at": resolved.strftime("%Y-%m-%d %H:%M:%S") if resolved else "",
                "sys_updated_on": updated.strftime("%Y-%m-%d %H:%M:%S"), "state": state, "category": cat, "priority": prio,
                "comments_and_work_notes": "\n".join(lines),
            })
            j += 1
    rows.sort(key=lambda r: r["opened_at"])
    for j, r in enumerate(rows):
        r["number"] = f"INC{1045000 + j:07d}"
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(HERE.parent / "assets" / "sample" / "service-desk-sample.csv"))
    ap.add_argument("--n", type=int, default=360)
    a = ap.parse_args()
    rng = random.Random(20261025)
    people = sorted({f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(160)} - set(TEAM))[:90]
    start, as_of = datetime(2026, 4, 1, 8, 0), datetime(2026, 9, 30, 18, 0)
    span = (as_of - start).total_seconds()

    def when():
        while True:
            t = start + timedelta(seconds=rng.random() * span)
            if t.weekday() < 5 or rng.random() < 0.08:
                return t.replace(hour=rng.choice([8, 9, 9, 10, 11, 13, 14, 15, 16, 17]), minute=rng.randrange(60))

    def fill(s, **kw):
        return s.format(app=kw.get("app", rng.choice(APPS)), folder=kw.get("folder", rng.choice(FOLDERS)), name=kw.get("name", rng.choice(people)),
                        date=kw.get("date", ""), n=kw.get("n", rng.randrange(1, 12)))

    rows = []
    pools = [("b", x) for x in BUSINESS] + [("i", x) for x in INTERNAL] + [("m", x) for x in MACHINE]
    weights = [x[-1] for x in BUSINESS] + [x[-1] for x in INTERNAL] + [x[-2] for x in MACHINE]
    for i in range(a.n):
        kind, t = rng.choices(pools, weights=weights)[0]
        opened = when()
        app, folder, name = rng.choice(APPS), rng.choice(FOLDERS), rng.choice(people)
        hire = (opened + timedelta(days=rng.randrange(5, 20))).strftime("%Y-%m-%d")
        if kind == "m":
            cat, summ, desc, caller, (lo, hi), notes, _, _ = t
        else:
            cat, summ, desc, (lo, hi), notes, _ = t
            caller = rng.choice(TEAM) if kind == "i" else rng.choice(people)
        kw = dict(app=app, folder=folder, name=name, date=hire, n=rng.randrange(1, 12))
        hours = rng.uniform(lo, hi) * (3 if rng.random() < 0.06 else 1)
        resolved = opened + timedelta(hours=hours)
        state = "Resolved"
        if resolved > as_of or rng.random() < 0.05:
            resolved, state = None, rng.choice(["In Progress", "Awaiting Approval", "On Hold"])
        updated = (resolved or min(as_of, opened + timedelta(hours=rng.uniform(1, max(2, hours * 0.6)))))
        if state != "Resolved" and rng.random() < 0.5:
            updated = min(as_of, opened + timedelta(days=rng.uniform(0.5, 4)))  # went quiet
        assignee = "" if (kind == "m" and rng.random() < 0.4) else rng.choice(TEAM[:4] if kind == "b" else TEAM)
        comment_lines = [c for c in notes.split("|") if c] if notes else []
        if kind == "b" and rng.random() < 0.15:
            comment_lines.insert(1 if comment_lines else 0, "Just checking in, any update on this? It's holding me up.")
        rows.append({
            "number": f"INC{1040000 + i:07d}" if kind != "b" or cat not in ("Access", "Onboarding", "Offboarding") else f"RITM{2050000 + i:07d}",
            "short_description": fill(summ, **kw), "description": fill(desc, **kw), "caller_id": caller,
            "assigned_to": assignee, "assignment_group": "Service Desk" if kind == "b" else "Infrastructure" if kind == "i" else "Operations",
            "opened_at": opened.strftime("%Y-%m-%d %H:%M:%S"), "resolved_at": resolved.strftime("%Y-%m-%d %H:%M:%S") if resolved else "",
            "sys_updated_on": updated.strftime("%Y-%m-%d %H:%M:%S"), "state": state, "category": cat,
            "priority": rng.choice(["4 - Low", "3 - Moderate", "3 - Moderate", "2 - High"]),
            "comments_and_work_notes": "\n".join(comment_lines),
        })
    rows.sort(key=lambda r: r["opened_at"])
    for i, r in enumerate(rows):  # number in date order, as a real desk would
        r["number"] = r["number"][:4] + f"{1040000 + i:07d}" if r["number"].startswith("RITM") else f"INC{1040000 + i:07d}"
    rows += security_rows(people, start, as_of)
    for j, t in enumerate(sec_work(20261203, people, start, as_of, 24)):
        note_lines = [text for _, text in t["notes"]]
        if t["chase"]:
            note_lines.insert(1, "Just checking in, any update on this? The deadline is close.")
        rows.append({"number": f"INC{1046000 + j:07d}", "short_description": t["summary"], "description": t["desc"], "caller_id": t["requester"], "assigned_to": t["assignee"],
                     "assignment_group": "Security" if t["cat"] != "Infrastructure" else "Infrastructure", "opened_at": t["opened"].strftime("%Y-%m-%d %H:%M:%S"),
                     "resolved_at": t["done"].strftime("%Y-%m-%d %H:%M:%S") if t["done"] else "", "sys_updated_on": (t["done"] or t["notes"][-1][0]).strftime("%Y-%m-%d %H:%M:%S"),
                     "state": "Resolved" if t["done"] else "In Progress", "category": t["cat"], "priority": t["priority"], "comments_and_work_notes": "\n".join(note_lines)})
    rows.sort(key=lambda r: r["opened_at"])
    drng = random.Random(20261202)  # department per person, from its own stream
    dept = {p: drng.choice(DEPARTMENTS) for p in people}
    for r in rows:
        r["u_department"] = "Security and IT" if r["caller_id"] in TEAM else dept.get(r["caller_id"], "")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} synthetic tickets → {out}")
    servicenow_set(out.parent / "servicenow")
    jira_set(out.parent / "jira")
    azure_devops_set(out.parent / "azure-devops")


def servicenow_set(out_dir: Path, n: int = 150) -> None:
    """The same invented desk as a ServiceNow export: incident, sc_req_item, sc_task, sc_request and metric_instance
    CSVs, with the journal in a 'comments_and_work_notes' cell exactly as a list export writes it."""
    rng = random.Random(20261130)
    people = sorted({f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(120)} - set(TEAM))[:60]
    start, as_of = datetime(2026, 4, 6, 8, 0), datetime(2026, 9, 30, 18, 0)
    fmt = "%Y-%m-%d %H:%M:%S"
    inc, ritm, task, req, metric = [], [], [], [], []
    catalog = {"Access", "Onboarding", "Offboarding"}
    pools = [("b", x) for x in BUSINESS] + [("i", x) for x in INTERNAL] + [("m", x) for x in MACHINE[:2]]
    weights = [x[-1] for x in BUSINESS] + [x[-1] for x in INTERNAL] + [x[-2] for x in MACHINE[:2]]
    stamps = sorted(start + timedelta(seconds=rng.random() * (as_of - start).total_seconds()) for _ in range(n))
    for i, opened in enumerate(stamps):
        opened = opened.replace(hour=rng.choice([8, 9, 10, 11, 13, 14, 15, 16]), minute=rng.randrange(60), second=0)
        if opened.weekday() > 4:
            opened -= timedelta(days=2)
        kind, t = rng.choices(pools, weights=weights)[0]
        name = rng.choice(people)
        kw = dict(app=rng.choice(APPS), folder=rng.choice(FOLDERS), name=name, date=(opened + timedelta(days=10)).strftime("%Y-%m-%d"), n=rng.randrange(1, 12))
        if kind == "m":
            cat, summ, desc, _caller, (lo, hi), notes, _, _ = t
            caller, channel = "Event Management", "Monitoring"
        else:
            cat, summ, desc, (lo, hi), notes, _ = t
            caller, channel = (rng.choice(TEAM) if kind == "i" else rng.choice(people)), rng.choice(["Self-service", "Email", "Phone", "Self-service"])
        hours = rng.uniform(lo, hi)
        done = opened + timedelta(hours=hours)
        is_open = done > as_of or rng.random() < 0.04
        who = rng.choice(TEAM[:4] if kind == "b" else TEAM)
        entries, lines = [], [c for c in notes.split("|") if c]
        for j, text in enumerate(lines):
            at = opened + timedelta(hours=hours * (j + 0.3) / max(len(lines), 1))
            last = j == len(lines) - 1
            entries.append((at, who, "Additional comments" if last and kind == "b" else "Work notes", text))
        if kind == "b" and rng.random() < 0.2:
            entries.append((opened + timedelta(hours=hours * 0.5), caller, "Additional comments", "Just checking in, any update on this? It is holding me up."))
        entries = [e for e in entries if e[0] <= as_of and (not is_open or e[0] < opened + timedelta(hours=hours * 0.6))]
        journal = "\n\n".join(f"{at.strftime(fmt)} - {w} ({k})\n{text}" for at, w, k, text in sorted(entries, reverse=True))  # newest first, as ServiceNow shows it
        updated = max([e[0] for e in entries] + [opened]) if is_open else done
        short, long = summ.format(**kw), desc.format(**kw)
        if kind == "b" and cat in catalog:
            num, rq = f"RITM{20000 + i:07d}", f"REQ{30000 + i:07d}"
            req.append({"number": rq, "requested_for": caller, "opened_by": caller})
            ritm.append({"number": num, "short_description": short, "description": long, "request": rq, "cat_item": {"Access": "Access request", "Onboarding": "New starter", "Offboarding": "Leaver"}[cat],
                         "opened_by": caller, "assigned_to": who, "assignment_group": "Service Desk", "opened_at": opened.strftime(fmt), "closed_at": "" if is_open else done.strftime(fmt),
                         "sys_updated_on": updated.strftime(fmt), "state": "Work in Progress" if is_open else "Closed Complete", "approval": "Requested" if is_open else "Approved",
                         "stage": "Waiting for Approval" if is_open else "Completed", "comments_and_work_notes": journal})
            for k in range(rng.choice([1, 1, 2])):
                t_open = min(as_of, opened + timedelta(hours=hours * 0.5))  # nothing in an export is dated after the export
                tw = rng.choice(TEAM)
                task.append({"number": f"SCTASK{40000 + i * 2 + k:07d}", "short_description": f"Fulfil: {short}"[:80], "request_item": num, "assigned_to": tw, "assignment_group": "Service Desk",
                             "opened_at": t_open.strftime(fmt), "closed_at": "" if is_open else done.strftime(fmt), "sys_updated_on": (t_open if is_open else done).strftime(fmt),
                             "state": "Open" if is_open else "Closed Complete",
                             "comments_and_work_notes": "" if is_open else f"{done.strftime(fmt)} - {tw} (Work notes)\nCompleted the fulfilment step and confirmed with the requester."})
        else:
            num = f"INC{10000 + i:07d}"
            hold = kind == "b" and hours > 30 and rng.random() < 0.5
            inc.append({"number": num, "short_description": short, "description": long, "caller_id": caller, "opened_by": "system" if kind == "m" else caller,
                        "assigned_to": "" if kind == "m" and rng.random() < 0.5 else who, "assignment_group": "Operations" if kind == "m" else "Infrastructure" if kind == "i" else "Service Desk",
                        "opened_at": opened.strftime(fmt), "resolved_at": "" if is_open else done.strftime(fmt), "closed_at": "", "sys_updated_on": updated.strftime(fmt),
                        "state": ("On Hold" if hold else "In Progress") if is_open else "Resolved", "hold_reason": "Awaiting Vendor" if hold and is_open else "",
                        "category": cat, "subcategory": "", "contact_type": channel, "priority": rng.choice(["4 - Low", "3 - Moderate", "3 - Moderate", "2 - High"]),
                        "reassignment_count": str(rng.choice([0, 0, 0, 1, 2])), "comments_and_work_notes": journal})
            if kind != "m":
                seq = [("New", opened), ("In Progress", opened + timedelta(hours=hours * 0.1))]
                if hold:
                    seq += [("On Hold", opened + timedelta(hours=hours * 0.3)), ("In Progress", opened + timedelta(hours=hours * 0.8))]
                if not is_open:
                    seq.append(("Resolved", done))
                seq = [(v, a) for v, a in seq if a <= as_of]
                for j, (val, at) in enumerate(seq):
                    metric.append({"definition": "Incident State Duration", "id": f"Incident: {num}", "value": val, "start": at.strftime(fmt), "end": seq[j + 1][1].strftime(fmt) if j + 1 < len(seq) else ""})
                metric.append({"definition": "Assigned to Duration", "id": f"Incident: {num}", "value": who, "start": (opened + timedelta(minutes=20)).strftime(fmt), "end": ""})
    for j, t in enumerate(sec_work(20261204, people, start, as_of, 30)):
        num, who, caller = f"INC{15000 + j:07d}", t["assignee"], t["requester"]
        entries = [(at, who, "Additional comments" if t["kind"] == "b" and k == len(t["notes"]) - 1 and t["done"] else "Work notes", text) for k, (at, text) in enumerate(t["notes"])]
        if t["chase"] and len(entries) > 1:
            entries.append((entries[0][0] + (entries[1][0] - entries[0][0]) / 2, caller, "Additional comments", "Just checking in, any update on this? The deadline is close."))
        journal = "\n\n".join(f"{at.strftime(fmt)} - {w} ({k})\n{text}" for at, w, k, text in sorted(entries, reverse=True))
        hold = t["waits"] and len(t["notes"]) > 1
        inc.append({"number": num, "short_description": t["summary"], "description": t["desc"], "caller_id": caller, "opened_by": caller, "assigned_to": who,
                    "assignment_group": "Infrastructure" if t["cat"] == "Infrastructure" else "Security", "opened_at": t["opened"].strftime(fmt),
                    "resolved_at": t["done"].strftime(fmt) if t["done"] else "", "closed_at": "", "sys_updated_on": (t["done"] or max(e[0] for e in entries)).strftime(fmt),
                    "state": "Resolved" if t["done"] else ("On Hold" if hold else "In Progress"), "hold_reason": "Awaiting Change" if hold and not t["done"] else "",
                    "category": t["cat"], "subcategory": "", "contact_type": "Self-service", "priority": t["priority"], "reassignment_count": "0", "comments_and_work_notes": journal})
        seq = [("New", t["opened"]), ("In Progress", t["opened"] + timedelta(minutes=40))]
        if hold:
            seq.append(("On Hold", t["notes"][0][0]))
            if t["done"] or len(t["notes"]) > 2:
                seq.append(("In Progress", t["notes"][-1][0] - timedelta(hours=1) if t["done"] else t["notes"][-1][0]))
        if t["done"]:
            seq.append(("Resolved", t["done"]))
        seq = sorted((v, a) for v, a in seq if a <= as_of)
        seq.sort(key=lambda x: x[1])
        for k, (val, at) in enumerate(seq):
            metric.append({"definition": "Incident State Duration", "id": f"Incident: {num}", "value": val, "start": at.strftime(fmt), "end": seq[k + 1][1].strftime(fmt) if k + 1 < len(seq) else ""})
        metric.append({"definition": "Assigned to Duration", "id": f"Incident: {num}", "value": who, "start": (t["opened"] + timedelta(minutes=20)).strftime(fmt), "end": ""})
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in (("incident", inc), ("sc_req_item", ritm), ("sc_task", task), ("sc_request", req), ("metric_instance", metric)):
        with (out_dir / f"{name}.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(f"wrote ServiceNow-style set → {out_dir}: {len(inc)} incidents, {len(ritm)} requested items, {len(task)} catalog tasks, {len(req)} requests, {len(metric)} metric rows")


def jira_set(out_dir: Path, n: int = 150) -> None:
    """The same invented desk as a Jira Service Management project (key HELP): page-NNN.json files exactly as
    the Jira search API returns them (comments, change history, sub-tasks, request types), plus the same tickets as an
    issue-navigator CSV for the lite path."""
    import json
    rng = random.Random(20261201)
    people = sorted({f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(120)} - set(TEAM))[:60]
    start, as_of = datetime(2026, 4, 6, 8, 0), datetime(2026, 9, 30, 18, 0)
    jfmt = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S.000-0400")  # noqa: E731
    cfmt = lambda d: d.strftime("%d/%b/%y %-I:%M %p")  # noqa: E731
    acct = lambda name, kind="atlassian": {"accountId": "u-" + name.lower().replace(" ", "-"), "displayName": name, "accountType": kind}  # noqa: E731
    bot = acct("Automation for Jira", "app")
    monitor = acct("Monitoring Integration", "app")
    needs_approval = ("Access request", "Admin rights", "Licence needed", "New software request", "Usage limit", "Firewall rule")
    rtype = {"Access": "Request access", "Onboarding": "Onboard a new starter", "Offboarding": "Offboard a leaver", "Software": "Get software help",
             "Hardware": "Report a hardware problem", "Identity": "Fix a sign-in problem", "Email": "Get email help", "How-to": "Ask a question",
             "Data": "Get data help", "Security": "Report a security concern", "Facilities": "Office and rooms"}
    pools = [("b", x) for x in BUSINESS] + [("i", x) for x in INTERNAL] + [("m", x) for x in MACHINE[:2]] + [("c", MACHINE[3])]
    weights = [x[-1] for x in BUSINESS] + [x[-1] for x in INTERNAL] + [x[-2] for x in MACHINE[:2]] + [MACHINE[3][-2]]
    stamps = sorted(start + timedelta(seconds=rng.random() * (as_of - start).total_seconds()) for _ in range(n))
    issues, rows, key_n = [], [], 1000

    def issue(key, summary, desc, itype, reporter, assignee, created, resolved, status, comments, histories, request_type=None, parent=None, prio="Medium"):
        updated = max([created] + [c[0] for c in comments] + [h[0] for h in histories])
        return {"id": str(10000 + int(key.split("-")[1])), "key": key, "fields": {
            "summary": summary, "description": desc, "issuetype": {"name": itype},
            "status": {"name": status, "statusCategory": {"key": "done" if resolved else "indeterminate"}},
            "priority": {"name": prio}, "created": jfmt(created), "updated": jfmt(updated), "resolutiondate": jfmt(resolved) if resolved else None,
            "resolution": {"name": "Done"} if resolved else None, "reporter": reporter, "assignee": assignee, "labels": [], "components": [],
            "comment": {"comments": [{"author": a, "created": jfmt(at), "body": text, "jsdPublic": pub} for at, a, text, pub in sorted(comments, key=lambda c: c[0])]},
            "timespent": None, "parent": {"key": parent} if parent else None,
            "customfield_10010": {"requestType": {"name": request_type}} if request_type else None},
            "changelog": {"histories": [{"author": a, "created": jfmt(at), "items": [{"field": f, "fromString": frm, "toString": to}]} for at, a, f, frm, to in sorted(histories, key=lambda h: h[0])]}}

    for opened in stamps:
        opened = opened.replace(hour=rng.choice([8, 9, 10, 11, 13, 14, 15, 16]), minute=rng.randrange(60), second=0)
        if opened.weekday() > 4:
            opened -= timedelta(days=2)
        kind, t = rng.choices(pools, weights=weights)[0]
        name = rng.choice(people)
        kw = dict(app=rng.choice(APPS), folder=rng.choice(FOLDERS), name=name, date=(opened + timedelta(days=10)).strftime("%Y-%m-%d"), n=rng.randrange(1, 12))
        if kind in ("m", "c"):
            cat, summ, desc, _caller, (lo, hi), notes, _, _ = t
            reporter = monitor if kind == "m" else bot
        else:
            cat, summ, desc, (lo, hi), notes, _ = t
            reporter = acct(rng.choice(TEAM) if kind == "i" else rng.choice(people))
        hours = rng.uniform(lo, hi)
        done = opened + timedelta(hours=hours)
        is_open = done > as_of or rng.random() < 0.04
        who = acct(rng.choice(TEAM[:4] if kind == "b" else TEAM))
        key_n += 1
        key = f"HELP-{key_n}"
        short, long = summ.format(**kw), desc.format(**kw)
        end = as_of if is_open else done
        at = lambda frac: min(end, opened + timedelta(hours=hours * frac))  # noqa: E731
        comments, hist = [], [(opened + timedelta(minutes=1), bot, "priority", None, "Medium")]
        assigned = kind != "m" or rng.random() < 0.5
        if assigned:
            hist.append((opened + timedelta(minutes=rng.randrange(10, 50)), acct(TEAM[0]), "assignee", None, who["displayName"]))
        approval = kind == "b" and short.startswith(needs_approval)
        if kind in ("b", "i"):
            hist.append((at(0.1), who, "status", "Waiting for support", "In Progress"))
            lines = [c for c in notes.split("|") if c]
            for j, text in enumerate(lines):
                last = j == len(lines) - 1
                if is_open and last:
                    break
                comments.append((at((j + 0.4) / max(len(lines), 1)), who, text, bool(last and kind == "b")))
            if approval:
                hist += [(at(0.25), who, "status", "In Progress", "Waiting for approval")] + ([] if is_open else [(at(0.8), who, "status", "Waiting for approval", "In Progress")])
            elif kind == "b" and hours > 20 and rng.random() < 0.3:
                hist += [(at(0.35), who, "status", "In Progress", "Waiting for customer"), (at(0.6), reporter, "status", "Waiting for customer", "In Progress")]
                comments.append((at(0.6), reporter, "Here is the screenshot you asked for. Still happening this morning.", True))
            if kind == "b" and rng.random() < 0.2:
                comments.append((at(0.55), reporter, "Just checking in, any update on this? It is holding me up.", True))
            if kind == "b" and hours > 30 and rng.random() < 0.2:
                other = acct(rng.choice([x for x in TEAM if x != who["displayName"]]))
                hist.append((at(0.5), who, "assignee", who["displayName"], other["displayName"]))
                comments.append((at(0.7), other, "Picked this up from the queue; reviewed the history and continuing with the fix.", False))
        elif kind == "c" and not is_open:
            comments.append((done, who, "Checklist completed", False))
        if not is_open:
            status = "Resolved"
            closer = who if assigned else bot
            hist.append((done, closer, "status", "Waiting for approval" if False else ("In Progress" if kind in ("b", "i") else "Waiting for support"), "Resolved"))
        else:
            status = "Waiting for approval" if approval else ("In Progress" if kind in ("b", "i") else "Waiting for support")
        itype = "Service Request" if kind == "b" and cat in ("Access", "Onboarding", "Offboarding", "Software") else "Task" if kind in ("i", "c") else "Incident"
        rt = rtype.get(cat) if kind == "b" else None
        issues.append(issue(key, short, long, itype, reporter, who if assigned else None, opened, None if is_open else done, status, comments, hist, rt))
        rows.append((issues[-1], comments))
        if kind == "b" and cat in ("Onboarding", "Offboarding"):
            for step in (["Create accounts and mailbox", "Prepare and hand over laptop"] if cat == "Onboarding" else ["Remove access and convert mailbox"]):
                key_n += 1
                tw = acct(rng.choice(TEAM))
                s_open, s_done = at(0.15), at(0.9)
                sc = [] if is_open else [(s_done, tw, f"{step}: done and confirmed with the manager.", False)]
                sh = [(s_open + timedelta(minutes=5), acct(TEAM[0]), "assignee", None, tw["displayName"])] + ([] if is_open else [(s_done, tw, "status", "To Do", "Done")])
                issues.append(issue(f"HELP-{key_n}", f"{step} - {name}", "", "Sub-task", who, tw, s_open, None if is_open else s_done, "To Do" if is_open else "Done", sc, sh, parent=key))
                rows.append((issues[-1], sc))

    for t in sec_work(20261205, people, start, as_of, 30):
        key_n += 1
        who, reporter = acct(t["assignee"]), acct(t["requester"])
        comments = [(at, who, text, bool(t["kind"] == "b" and k == len(t["notes"]) - 1 and t["done"])) for k, (at, text) in enumerate(t["notes"])]
        hist = [(t["opened"] + timedelta(minutes=1), bot, "priority", None, "Medium"), (t["opened"] + timedelta(minutes=25), acct(TEAM[0]), "assignee", None, who["displayName"]),
                (t["opened"] + timedelta(minutes=50), who, "status", "Waiting for support", "In Progress")]
        waiting = t["waits"] and len(t["notes"]) > 1
        if waiting:
            hist.append((t["notes"][0][0], who, "status", "In Progress", "Waiting for approval"))
            if t["done"] or len(t["notes"]) > 2:
                hist.append((t["notes"][-1][0] - timedelta(minutes=30), who, "status", "Waiting for approval", "In Progress"))
                waiting = False
        if t["chase"] and len(comments) > 1:
            comments.append((comments[0][0] + (comments[1][0] - comments[0][0]) / 2, reporter, "Just checking in, any update on this? The deadline is close.", True))
        if t["done"]:
            hist.append((t["done"], who, "status", "In Progress", "Resolved"))
        status = "Resolved" if t["done"] else ("Waiting for approval" if waiting else "In Progress")
        rt = {"Audit": "Request audit evidence", "Security": "Report a security concern", "Infrastructure": "Request a change"}[t["cat"]] if t["kind"] == "b" else None
        prio = {"1 - Critical": "Highest", "2 - High": "High"}.get(t["priority"], "Medium")
        issues.append(issue(f"HELP-{key_n}", t["summary"], t["desc"], "Service Request" if t["kind"] == "b" else "Task", reporter, who, t["opened"], t["done"], status, comments, hist, rt, prio=prio))
        rows.append((issues[-1], comments))
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("page-*.json"):
        f.unlink()
    for i in range(0, len(issues), 100):
        doc = {"issues": issues[i:i + 100], "names": {"customfield_10010": "Request Type"}}
        if i + 100 < len(issues):
            doc["nextPageToken"] = f"sample-{i + 100}"
        (out_dir / f"page-{i // 100 + 1:03d}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    ncom = max(len(c) for _, c in rows)
    with (out_dir / "jira-export.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Summary", "Issue key", "Issue id", "Issue Type", "Status", "Priority", "Assignee", "Reporter", "Created", "Updated", "Resolved", "Description",
                    "Custom field (Request Type)", "Parent"] + ["Comment"] * ncom)
        for it, comments in rows:
            f = it["fields"]
            d = lambda v: cfmt(datetime.strptime(v[:19], "%Y-%m-%dT%H:%M:%S")) if v else ""  # noqa: E731
            parent_id = str(10000 + int(f["parent"]["key"].split("-")[1])) if f["parent"] else ""
            cs = [f"{cfmt(at)};{a['displayName']};{text}" for at, a, text, _ in sorted(comments, key=lambda c: c[0])]
            w.writerow([f["summary"], it["key"], it["id"], f["issuetype"]["name"], f["status"]["name"], f["priority"]["name"], (f["assignee"] or {}).get("displayName", ""),
                        f["reporter"]["displayName"], d(f["created"]), d(f["updated"]), d(f["resolutiondate"]), f["description"],
                        (f["customfield_10010"] or {}).get("requestType", {}).get("name", "") if f["customfield_10010"] else "", parent_id] + cs + [""] * (ncom - len(cs)))
    (out_dir / "config.json").write_text('{"organisation": "Example Holdings", "source_label": "Jira Service Management project HELP (synthetic sample)",\n'
                                         ' "timezone": "America/New_York", "as_of": "2026-09-30"}\n', encoding="utf-8")
    subs = sum(1 for it in issues if it["fields"]["parent"])
    print(f"wrote Jira-style set → {out_dir}: {len(issues) - subs} tickets and {subs} sub-tasks in {(len(issues) + 99) // 100} page files, plus jira-export.csv")


def azure_devops_set(out_dir: Path, n: int = 64) -> None:
    """An invented security and infrastructure board in Azure DevOps (project "Security Engineering"): page files exactly
    as the work item APIs return them, each work item with its updates and comments."""
    import json
    rng = random.Random(20261206)
    people = sorted({f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(120)} - set(TEAM))[:60]
    start, as_of = datetime(2026, 4, 6, 8, 0), datetime(2026, 9, 30, 18, 0)
    z = lambda d: (d + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731  local (UTC-4) → UTC, as the API returns it
    who = lambda name: {"displayName": name, "uniqueName": name.lower().replace(" ", ".") + "@example-holdings.test", "id": "ado-" + name.lower().replace(" ", "-")}  # noqa: E731
    org, project = "https://dev.azure.com/example-holdings", "Security Engineering"
    area = {"Audit": "Compliance", "Security": "Security Operations", "Infrastructure": "Infrastructure"}
    items = []
    for j, t in enumerate(sec_work(20261207, people, start, as_of, n)):
        wid = 4200 + j
        req, asg = who(t["requester"]), who(t["assignee"])
        wtype = "Issue" if t["kind"] == "b" else "Task"
        sev = {"1 - Critical": "1 - Critical", "2 - High": "2 - High"}.get(t["priority"], "3 - Medium")
        waiting = t["waits"] and len(t["notes"]) > 1
        updates = [{"id": 1, "rev": 1, "revisedBy": req, "revisedDate": z(t["opened"] + timedelta(minutes=30)),
                    "fields": {"System.State": {"newValue": "To Do"}, "System.CreatedDate": {"newValue": z(t["opened"])}, "System.ChangedDate": {"newValue": z(t["opened"])}}},
                   {"id": 2, "rev": 2, "revisedBy": who(TEAM[0]), "fields": {"System.AssignedTo": {"newValue": asg}, "System.State": {"oldValue": "To Do", "newValue": "Doing"},
                                                                            "System.ChangedDate": {"oldValue": z(t["opened"]), "newValue": z(t["opened"] + timedelta(minutes=30))}}}]
        state = "Doing"
        if waiting:
            at = t["notes"][0][0]
            updates.append({"id": 3, "rev": 3, "revisedBy": asg, "fields": {"System.State": {"oldValue": "Doing", "newValue": "Waiting on others"}, "System.ChangedDate": {"newValue": z(at)}}})
            state = "Waiting on others"
            if t["done"] or len(t["notes"]) > 2:
                at = t["notes"][-1][0] - timedelta(minutes=30)
                updates.append({"id": 4, "rev": 4, "revisedBy": asg, "fields": {"System.State": {"oldValue": "Waiting on others", "newValue": "Doing"}, "System.ChangedDate": {"newValue": z(at)}}})
                state = "Doing"
        if t["done"]:
            updates.append({"id": len(updates) + 1, "rev": len(updates) + 1, "revisedBy": asg, "revisedDate": "9999-01-01T00:00:00Z",
                            "fields": {"System.State": {"oldValue": state, "newValue": "Done"}, "System.ChangedDate": {"newValue": z(t["done"])}}})
            state = "Done"
        comments = [{"commentId": k + 1, "workItemId": wid, "text": f"<div>{text}</div>", "createdBy": asg, "createdDate": z(at)} for k, (at, text) in enumerate(t["notes"])]
        if t["chase"] and len(comments) > 1:
            mid = t["notes"][0][0] + (t["notes"][1][0] - t["notes"][0][0]) / 2
            comments.append({"commentId": len(comments) + 1, "workItemId": wid, "text": "<div>Just checking in, any update on this? The deadline is close.</div>", "createdBy": req, "createdDate": z(mid)})
        last = t["done"] or t["notes"][-1][0]
        fields = {"System.Id": wid, "System.TeamProject": project, "System.AreaPath": f"{project}\\{area[t['cat']]}", "System.WorkItemType": wtype, "System.State": state,
                  "System.Title": t["summary"], "System.Description": f"<div>{t['desc']}</div>", "System.CreatedDate": z(t["opened"]), "System.CreatedBy": req,
                  "System.ChangedDate": z(last), "System.AssignedTo": asg, "System.Tags": "; ".join([t["cat"].lower()] + (["audit-evidence"] if t["cat"] == "Audit" else [])),
                  "Microsoft.VSTS.Common.Priority": 1 if sev.startswith("1") else 2, "Microsoft.VSTS.Common.Severity": sev}
        if t["done"]:
            fields["Microsoft.VSTS.Common.ClosedDate"] = z(t["done"])
        items.append({"id": wid, "rev": len(updates), "fields": fields, "url": f"{org}/_apis/wit/workItems/{wid}", "updates": updates, "comments": sorted(comments, key=lambda c: c["createdDate"])})
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("page-*.json"):
        f.unlink()
    for i in range(0, len(items), 100):
        (out_dir / f"page-{i // 100 + 1:03d}.json").write_text(json.dumps({"org_url": org, "project": project, "workItems": items[i:i + 100]}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (out_dir / "config.json").write_text('{"organisation": "Example Holdings", "source_label": "Azure DevOps project Security Engineering (synthetic sample)",\n'
                                         ' "timezone": "America/New_York", "as_of": "2026-09-30", "third_party_states": ["Waiting on others"]}\n', encoding="utf-8")
    print(f"wrote Azure DevOps-style set → {out_dir}: {len(items)} work items with updates and comments")


if __name__ == "__main__":
    main()
