"""Create GitHub labels, milestones and issues from docs/tasks.yaml.

Uses only the GitHub REST API through `gh api` (no GraphQL), so it works wherever
`gh` is authenticated with access to the repository.

Idempotent: existing labels, milestones and issues (matched by the "[ID]" title prefix)
are left untouched. Issues for tasks with status "done" are created and then closed.

    python scripts/bootstrap_github.py --repo OWNER/paper-audit --dry-run
    python scripts/bootstrap_github.py --repo OWNER/paper-audit
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time

from tasklib import load, validate


class GH:
    def __init__(self, repo: str, dry: bool):
        self.repo, self.dry = repo, dry

    def _run(self, args: list[str]) -> str:
        res = subprocess.run(["gh", "api", *args], text=True, capture_output=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"gh api {' '.join(args[:3])} failed: {res.stderr.strip()}")
        return res.stdout

    def list(self, path: str, jq: str) -> list[str]:
        if self.dry:
            return []
        out = self._run([f"repos/{self.repo}/{path}", "--paginate", "--jq", jq])
        return [line for line in out.splitlines() if line]

    def post(self, path: str, fields: list[str], method: str = "POST") -> dict:
        if self.dry:
            print(f"DRY  {method} repos/{self.repo}/{path}  " + " ".join(fields[:4]) + " ...")
            return {"number": 0}
        out = self._run([f"repos/{self.repo}/{path}", "-X", method, *fields])
        time.sleep(0.3)   # stay well under secondary rate limits
        return json.loads(out) if out.strip() else {}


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
    gh = GH(args.repo, args.dry_run)

    data = load()
    errors = validate(data)
    if errors:
        print("tasks.yaml is invalid:\n  " + "\n  ".join(errors), file=sys.stderr)
        return 1

    existing_labels = set(gh.list("labels?per_page=100", ".[].name"))
    for lb in data["labels"]:
        if lb["name"] not in existing_labels:
            gh.post("labels", ["-f", f"name={lb['name']}", "-f", f"color={lb['color']}",
                               "-f", f"description={lb['description']}"])

    ms_number: dict[str, int] = {}
    for line in gh.list("milestones?state=all&per_page=100", '.[] | "\\(.number)\\t\\(.title)"'):
        num, title = line.split("\t", 1)
        ms_number[title] = int(num)
    for m in data["milestones"]:
        if m["title"] not in ms_number:
            res = gh.post("milestones", ["-f", f"title={m['title']}",
                                         "-f", f"description={m['goal']}"])
            ms_number[m["title"]] = res.get("number", 0)

    existing = {t.split("]")[0] + "]" for t in gh.list(
        "issues?state=all&per_page=100",
        '.[] | select(.pull_request == null) | .title') if t.startswith("[")}

    ms_title = {m["id"]: m["title"] for m in data["milestones"]}
    created = 0
    for t in data["tasks"]:
        prefix = f"[{t['id']}]"
        if prefix in existing:
            continue
        fields = ["-f", f"title={prefix} {t['title']}",
                  "-f", f"body={issue_body(t, ms_title[t['milestone']])}",
                  "-F", f"milestone={ms_number[ms_title[t['milestone']]]}"]
        for lb in t["labels"]:
            fields += ["-f", f"labels[]={lb}"]
        res = gh.post("issues", fields)
        created += 1
        if t["status"] == "done" and not args.dry_run:
            gh.post(f"issues/{res['number']}", ["-f", "state=closed",
                                                "-f", "state_reason=completed"], method="PATCH")
    print(f"{'would create' if args.dry_run else 'created'} {created} issues")
    return 0


if __name__ == "__main__":
    sys.exit(main())
