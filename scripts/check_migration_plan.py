#!/usr/bin/env python3
"""Validate a migration plan written in markdown.

Usage:
    python -I check_migration_plan.py migration.md

Layout is in references/phase-patterns.md. Sections are matched by keyword in
their heading. Phases are headings that start with "Phase N".

Checks: scope with a size and owner, current and target state, phase count and
order (expand before contract), a rollback and a verify line with an expected
number in every phase, verification queries in code blocks with
expected results, shadow reads with a mismatch threshold, a flag ramp with three
or more percentages, a rollback table, one point of no return that sits between
verification and contract, a restore before any destructive step, comms timing,
go and no-go checkboxes, a final status line, red-flag phrases, placeholders.

Exit code is always 0. The report prints OK, WARN and FAIL lines and a score.
Score: OK counts 1, WARN counts 0.5, FAIL counts 0, divided by all checks.
"""
import argparse
import re

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
PHASE_TITLE_RE = re.compile(r"^phase\s+(\d+)\s*[:.\-]?\s*(.*)$")
ROLLBACK_LINE_RE = re.compile(r"(?im)^\s*[-*]?\s*\**rollback\**\s*:")
VERIFY_LINE_RE = re.compile(r"(?im)^\s*[-*]?\s*\**verify\**\s*:.*\d")
PNR_RE = re.compile(r"(?im)^\s*[-*]?\s*\**point of no return\**\s*:\s*\**\s*phase\s+(\d+)")
DESTRUCTIVE_RE = re.compile(r"(?i)\bdrop (table|column|index|database)\b|\btruncate\b|\bdelete from\b")
STATUS_LINE_RE = re.compile(r"^Status:\s*(DONE|DONE_WITH_CONCERNS|BLOCKED)\s*$")
CHECKBOX_RE = re.compile(r"^\s*[-*]\s+\[( |x|X)\]")
PLACEHOLDER_RE = re.compile(r"(?i)\b(tbd|todo|xxx|lorem)\b")
RED_FLAGS_FAIL = ["no rollback", "rollback is not possible", "rollback not possible"]
RED_FLAGS_WARN = ["big bang", "we will fix the data later", "trust the backfill",
                  "should be fine", "looks right", "downtime is fine"]


class Report:
    def __init__(self):
        self.rows = []

    def add(self, status, msg):
        self.rows.append((status, msg))

    def score(self):
        if not self.rows:
            return 0
        ok = sum(1 for s, _ in self.rows if s == "OK")
        warn = sum(1 for s, _ in self.rows if s == "WARN")
        return round(100 * (ok + 0.5 * warn) / len(self.rows))


def parse_sections(lines):
    sections = []
    current = {"title": "(preamble)", "body": []}
    for line in lines:
        m = HEADING_RE.match(line)
        if m:
            sections.append(current)
            current = {"title": m.group(2).lower(), "body": []}
        else:
            current["body"].append(line)
    sections.append(current)
    return sections


def find(sections, keyword):
    return [l for s in sections if keyword in s["title"] for l in s["body"]]


def has_section(sections, keyword):
    return any(keyword in s["title"] for s in sections)


def check_title(lines, r):
    if any((m := HEADING_RE.match(l)) and len(m.group(1)) == 1 for l in lines):
        r.add("OK", "title present (level 1 heading)")
    else:
        r.add("WARN", "no level 1 title heading")


def require(sections, r, label, keyword, level):
    if has_section(sections, keyword):
        r.add("OK", f"{label} section present")
        return True
    r.add(level, f"{label} section missing")
    return False


def check_scope(sections, r):
    if not require(sections, r, "scope gate", "scope", "FAIL"):
        return
    text = "\n".join(find(sections, "scope"))
    if re.search(r"\d", text):
        r.add("OK", "scope gives a row count or size")
    else:
        r.add("WARN", "scope has no row count, byte size or request rate")
    if re.search(r"(?i)owner", text):
        r.add("OK", "scope names an owner")
    else:
        r.add("WARN", "scope names no owner")


def parse_phases(sections):
    phases = []
    for s in sections:
        m = PHASE_TITLE_RE.match(s["title"])
        if m:
            phases.append({"n": int(m.group(1)), "name": m.group(2), "body": "\n".join(s["body"])})
    return phases


def check_phases(sections, r):
    phases = parse_phases(sections)
    if len(phases) < 3:
        r.add("FAIL", f"plan has {len(phases)} phase(s); write at least three")
        return phases
    r.add("OK", f"plan has {len(phases)} phases")
    numbers = [p["n"] for p in phases]
    if numbers != list(range(1, len(numbers) + 1)):
        r.add("WARN", f"phase numbers are not 1..{len(numbers)} in order: {numbers}")
    expand = [p["n"] for p in phases if "expand" in p["name"].lower()]
    contract = [p["n"] for p in phases if "contract" in p["name"].lower()]
    if not expand:
        r.add("FAIL", "no expand phase; add the new shape before anything moves")
    if not contract:
        r.add("FAIL", "no contract phase; the old shape must be removed at the end")
    if expand and contract and max(expand) > min(contract):
        r.add("FAIL", "contract phase comes before expand; reorder the phases")
    elif expand and contract:
        r.add("OK", "expand comes before contract")
    missing_rb = [p["n"] for p in phases if not ROLLBACK_LINE_RE.search(p["body"])]
    if missing_rb:
        r.add("FAIL", f"phase(s) {missing_rb} have no 'Rollback:' line")
    else:
        r.add("OK", "every phase has a rollback")
    missing_v = [p["n"] for p in phases if not VERIFY_LINE_RE.search(p["body"])]
    if missing_v:
        r.add("WARN", f"phase(s) {missing_v} have no 'Verify:' line with an expected number")
    else:
        r.add("OK", "every phase verifies against an expected number")
    return phases


def check_pnr(sections, r, phases):
    text = "\n".join(l for s in sections for l in s["body"])
    found = [int(n) for n in PNR_RE.findall(text)]
    if not found:
        r.add("FAIL", "no 'Point of no return: phase N' line")
        return None
    if len(found) > 1:
        r.add("FAIL", f"{len(found)} points of no return; mark exactly one")
        return None
    n = found[0]
    verify = [p["n"] for p in phases if "verif" in p["name"].lower()]
    contract = [p["n"] for p in phases if "contract" in p["name"].lower()]
    lo = max(verify) if verify else 1
    hi = max(contract) if contract else n
    if n < lo or n > hi or n not in [p["n"] for p in phases]:
        r.add("FAIL", f"point of no return at phase {n} is outside verification (phase {lo}) to contract (phase {hi})")
    else:
        r.add("OK", f"point of no return marked at phase {n}")
    if not re.search(r"(?i)approv", text):
        r.add("WARN", "point of no return names no approver")
    return n


def check_destructive(phases, r, pnr, text):
    early = [p for p in phases if pnr is not None and DESTRUCTIVE_RE.search(p["body"]) and p["n"] < pnr]
    if early:
        r.add("FAIL", f"destructive step in phase(s) {[p['n'] for p in early]} before the point of no return")
    elif any(DESTRUCTIVE_RE.search(p["body"]) for p in phases):
        r.add("OK", "destructive steps come at or after the point of no return")
    else:
        r.add("OK", "no destructive steps found")
    if any(DESTRUCTIVE_RE.search(p["body"]) for p in phases) and not re.search(r"(?i)restore", text):
        r.add("FAIL", "destructive step with no tested restore of a snapshot")


def check_verification(sections, r):
    if not require(sections, r, "verification", "verification", "FAIL"):
        return
    body = "\n".join(find(sections, "verification"))
    blocks = body.count("```") // 2
    if blocks == 0:
        r.add("WARN", "verification has no query in a code block")
    else:
        r.add("OK", f"verification has {blocks} query block(s)")
    if re.search(r"(?i)count|checksum|sum\(", body):
        r.add("OK", "verification counts or checksums rows")
    else:
        r.add("WARN", "verification does not count or checksum rows")
    if re.search(r"(?i)expected", body):
        r.add("OK", "verification states expected results")
    else:
        r.add("WARN", "verification states no expected result")


def check_shadow(text, r):
    if "shadow" not in text.lower():
        r.add("WARN", "no shadow reads before reads move")
    elif re.search(r"(?i)mismatch[^\n]*\d+(\.\d+)?\s*%|\d+(\.\d+)?\s*%[^\n]*mismatch", text):
        r.add("OK", "shadow reads have a mismatch threshold")
    else:
        r.add("WARN", "shadow reads have no mismatch threshold in percent")


def check_flags(sections, r):
    if not require(sections, r, "feature flag", "feature flag", "WARN"):
        return
    body = "\n".join(find(sections, "feature flag"))
    if re.search(r"`[A-Za-z0-9_\-.]+`", body):
        r.add("OK", "flags are named in backticks")
    else:
        r.add("WARN", "no flag name in backticks")
    pcts = set(re.findall(r"\d+(?:\.\d+)?%", body))
    if len(pcts) >= 3:
        r.add("OK", f"flag ramp has {len(pcts)} steps")
    else:
        r.add("WARN", f"flag ramp has {len(pcts)} step(s); ramp in at least three percentages")


def check_rollback_table(sections, r, phases):
    if not has_section(sections, "rollback"):
        return
    body = [l for s in sections if "rollback" in s["title"] for l in s["body"]]
    rows = [l for l in body if re.match(r"^\s*\|.*\|\s*$", l) or re.match(r"^\s*[-*]\s+\S", l)]
    if len(rows) < len(phases):
        r.add("WARN", f"rollback section has {len(rows)} row(s) for {len(phases)} phases")
    else:
        r.add("OK", f"rollback section covers all {len(phases)} phases")
    if not re.search(r"(?i)\b(min|minute|minutes|hour|hours|h)\b", "\n".join(body)):
        r.add("WARN", "rollback section gives no time to roll back")


def check_comms(sections, r):
    if not (has_section(sections, "comms") or has_section(sections, "communication")):
        r.add("WARN", "comms section missing")
        return
    r.add("OK", "comms section present")
    body = "\n".join(find(sections, "comms") + find(sections, "communication"))
    if re.search(r"T-\d|days? before|hours? before|T0", body):
        r.add("OK", "comms has timing relative to the change")
    else:
        r.add("WARN", "comms has no timing relative to the change")


def check_gates(sections, r):
    if not require(sections, r, "go and no-go", "no-go", "FAIL"):
        return
    boxes = [l for l in find(sections, "no-go") if CHECKBOX_RE.match(l)]
    if not boxes:
        r.add("FAIL", "go and no-go has no checkboxes")
    else:
        r.add("OK", f"{len(boxes)} go and no-go checkbox(es)")
        bare = [l for l in boxes if not re.search(r"\d", l)]
        if bare:
            r.add("WARN", f"{len(bare)} gate(s) have no metric threshold")


def check_status(lines, r):
    tail = [l.strip() for l in lines if l.strip()]
    last = tail[-1] if tail else ""
    m = STATUS_LINE_RE.match(last)
    if not m:
        r.add("FAIL", "last line is not 'Status: DONE', 'Status: DONE_WITH_CONCERNS' or 'Status: BLOCKED'")
        return None
    r.add("OK", f"final status is {m.group(1)}")
    return m.group(1)


def check_phrases(lines, r):
    text = "\n".join(lines).lower()
    fails = [p for p in RED_FLAGS_FAIL if p in text]
    if fails:
        r.add("FAIL", f"red-flag phrase(s) {fails}; a rollback is required for every phase")
    else:
        r.add("OK", "no 'no rollback' style phrases")
    warns = [p for p in RED_FLAGS_WARN if p in text]
    if warns:
        r.add("WARN", f"red-flag phrase(s) {warns}; replace with a check or a number")
    else:
        r.add("OK", "no vague migration phrases")
    hits = [i for i, l in enumerate(lines, 1) if PLACEHOLDER_RE.search(l)]
    if hits:
        r.add("WARN", f"{len(hits)} placeholder line(s) (TBD, TODO, XXX)")
    else:
        r.add("OK", "no placeholders left")


def lint(text, r):
    lines = text.splitlines()
    sections = parse_sections(lines)
    check_title(lines, r)
    check_scope(sections, r)
    require(sections, r, "current state", "current state", "FAIL")
    require(sections, r, "target state", "target state", "WARN")
    phases = check_phases(sections, r)
    check_verification(sections, r)
    check_shadow(text, r)
    check_flags(sections, r)
    check_rollback_table(sections, r, phases)
    pnr = check_pnr(sections, r, phases)
    check_destructive(phases, r, pnr, text)
    require(sections, r, "point of no return", "point of no return", "FAIL")
    check_comms(sections, r)
    check_gates(sections, r)
    status = check_status(lines, r)
    if status == "DONE" and PLACEHOLDER_RE.search(text):
        r.add("FAIL", "status is DONE but the plan still has placeholders")
    check_phrases(lines, r)


def main():
    parser = argparse.ArgumentParser(description="Validate a migration plan (.md).")
    parser.add_argument("path", help="migration plan markdown file")
    args = parser.parse_args()
    r = Report()
    try:
        with open(args.path, encoding="utf-8") as fh:
            lint(fh.read(), r)
    except OSError as exc:
        r.add("FAIL", f"could not read migration plan: {exc}")
    for status, msg in r.rows:
        print(f"{status:<5} {msg}")
    ok = sum(1 for s, _ in r.rows if s == "OK")
    warn = sum(1 for s, _ in r.rows if s == "WARN")
    fail = sum(1 for s, _ in r.rows if s == "FAIL")
    print(f"\nScore: {r.score()}/100  (OK {ok}, WARN {warn}, FAIL {fail})")


if __name__ == "__main__":
    main()
