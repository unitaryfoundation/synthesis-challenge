"""Check open task-proposal issues and validate new task `source` provenance blocks (issue #663).

Stdlib only. Never auto-closes issues; prints suggestions for maintainers.

Usage:
    python3 verify/check_task_proposals.py [--stale-days 14]
"""

import argparse
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
UNCLEAR_LICENSES = {"NOASSERTION", "custom-unclear"}
_REF_RE = re.compile(r"^(arXiv:\S+|doi:10\.\S+|[A-Za-z0-9][A-Za-z0-9:_-]*)$")


def validate_task_source(source, root=ROOT):
    """Return a list of validation errors for a task's `source` provenance/license dict."""
    errors = []
    if not isinstance(source, dict):
        return ["source must be a JSON object"]
    lic = (source.get("license") or "").strip() if isinstance(source.get("license"), str) else ""
    if not lic:
        errors.append("source.license is required and must be non-empty")
    elif lic in UNCLEAR_LICENSES:
        note = (source.get("license_note") or "").strip() if isinstance(source.get("license_note"), str) else ""
        if not note:
            errors.append(f"source.license={lic!r} requires a non-empty source.license_note")
    cit = (source.get("citation") or "").strip() if isinstance(source.get("citation"), str) else ""
    if not cit or not _REF_RE.fullmatch(cit):
        errors.append("source.citation is required (refs.bib key, arXiv:<id>, or doi:<DOI>)")
    deriv = source.get("derivation")
    if deriv is not None:
        if not isinstance(deriv, str) or not deriv.strip() or not (pathlib.Path(root) / deriv).is_file():
            errors.append(f"source.derivation file does not exist: {deriv!r}")
    return errors


def find_landed_ids(text, suite_ids):
    """Return sorted task/family ids from `suite_ids` mentioned in `text`."""
    return sorted(sid for sid in suite_ids if sid in text)


def load_suite_ids(root=ROOT):
    suite = json.loads((pathlib.Path(root) / "suite" / "suite.json").read_text(encoding="utf-8"))
    return [t["id"] for t in suite.get("tasks", [])] + [f["id"] for f in suite.get("families", [])]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stale-days", type=int, default=14)
    args = ap.parse_args(argv)
    out = subprocess.check_output(
        ["gh", "issue", "list", "--state", "open", "--label", "task-proposal",
         "--limit", "100", "--json", "number,title,body,updatedAt"],
        cwd=ROOT,
        text=True,
    )
    issues = json.loads(out)
    suite_ids = load_suite_ids(ROOT)
    now = dt.datetime.now(dt.timezone.utc)
    for iss in issues:
        text = f"{iss.get('title', '')}\n{iss.get('body', '')}"
        landed = find_landed_ids(text, suite_ids)
        updated = dt.datetime.fromisoformat(iss["updatedAt"].replace("Z", "+00:00"))
        age_days = (now - updated).days
        flags = []
        if landed:
            flags.append(f"mentions landed id(s): {', '.join(landed)}")
        if age_days > args.stale_days:
            flags.append(f"stale ({age_days}d since update)")
        status = "; ".join(flags) if flags else "pending"
        print(f"#{iss['number']} {iss['title']} -> {status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
