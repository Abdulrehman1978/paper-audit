"""Create GitHub labels, milestones and issues from docs/tasks.yaml.

Requires the GitHub CLI (`gh`) authenticated with access to the repository.
Idempotent: existing labels, milestones and issues (matched by the "[ID]" title prefix)
are left untouched. Issues for tasks with status "done" are created and closed.

    python scripts/bootstrap_github.py --repo OWNER/paper-audit --dry-run
    python scripts/bootstrap_github.py --repo OWNER/paper-audit
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

from tasklib import load, validate


def gh(args: list[str], dry: bool, capture: bool = False) -> str:
    if dry and not capture:
        print("DRY  gh " + " ".join(args))
        return ""
    res = subprocess.run(["gh", *args], check=True, text=True, capture_output=True)
    return res.stdout


def issue_body(t: dict, ms_title: str) -> str:
    lines = [t["desc"], "", "### 验收标准", ""]
    lines += [f"- [ ] {a}" for a in t["accept"]]
    lines += ["", f"**规模**：{t['size']}　**里程碑**：{ms_title}"]
    if t["deps"]:
        lines.append("**依赖**：" + ", ".join(t["deps"]))
    lines += ["", f"<sub>Generated from docs/tasks.yaml ({t['id']}).</sub>"]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="OWNER/REPO")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    dry, repo = args.dry_run, args.repo

    data = load()
    errors = validate(data)
    if errors:
        print("tasks.yaml is invalid:\n  " + "\n  ".join(errors), file=sys.stderr)
        return 1

    if dry:
        existing_labels, existing_ms, existing_issues = set(), {}, set()
    else:
        existing_labels = {x["name"] for x in json.loads(
            gh(["label", "list", "-R", repo, "--limit", "500", "--json", "name"], dry, True))}
        existing_ms = {m["title"]: m["number"] for m in json.loads(
            gh(["api", f"repos/{repo}/milestones?state=all&per_page=100"], dry, True))}
        existing_issues = {i["title"].split("]")[0] + "]" for i in json.loads(
            gh(["issue", "list", "-R", repo, "--state", "all", "--limit", "1000",
                "--json", "title"], dry, True)) if i["title"].startswith("[")}

    for lb in data["labels"]:
        if lb["name"] not in existing_labels:
            gh(["label", "create", lb["name"], "-R", repo, "--color", lb["color"],
                "--description", lb["description"]], dry)

    ms_title = {m["id"]: m["title"] for m in data["milestones"]}
    for m in data["milestones"]:
        if m["title"] not in existing_ms:
            gh(["api", f"repos/{repo}/milestones", "-f", f"title={m['title']}",
                "-f", f"description={m['goal']}"], dry)

    created = 0
    for t in data["tasks"]:
        prefix = f"[{t['id']}]"
        if prefix in existing_issues:
            continue
        cmd = ["issue", "create", "-R", repo, "--title", f"{prefix} {t['title']}",
               "--body", issue_body(t, ms_title[t["milestone"]]),
               "--milestone", ms_title[t["milestone"]]]
        for lb in t["labels"]:
            cmd += ["--label", lb]
        out = gh(cmd, dry)
        created += 1
        if t["status"] == "done" and not dry:
            url = out.strip().splitlines()[-1]
            gh(["issue", "close", url, "-R", repo, "--reason", "completed"], dry)
    print(f"{'would create' if dry else 'created'} {created} issues")
    return 0


if __name__ == "__main__":
    sys.exit(main())
