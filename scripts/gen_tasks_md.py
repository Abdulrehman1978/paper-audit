"""Generate docs/TASKS.md from docs/tasks.yaml.

    python scripts/gen_tasks_md.py           # write docs/TASKS.md
    python scripts/gen_tasks_md.py --check   # exit 1 if TASKS.md is out of date (used in CI)
"""

from __future__ import annotations

import sys
from collections import Counter

from tasklib import ROOT, critical_path, load, validate

OUT = ROOT / "docs" / "TASKS.md"
STATUS_MARK = {"done": "✅", "partial": "🟡", "todo": "⬜"}


def render(data: dict) -> str:
    tasks = data["tasks"]
    by_ms: dict[str, list[dict]] = {m["id"]: [] for m in data["milestones"]}
    for t in tasks:
        by_ms[t["milestone"]].append(t)
    status_count = Counter(t["status"] for t in tasks)

    lines = [
        "# 任务清单",
        "",
        "> 本文件由 `scripts/gen_tasks_md.py` 从 `docs/tasks.yaml` 生成，请勿手改。",
        "> 修改任务请编辑 `docs/tasks.yaml`，然后重新生成。",
        "",
        (f"共 {len(tasks)} 项：✅ 已完成 {status_count['done']} · "
         f"🟡 部分完成 {status_count['partial']} · ⬜ 未开始 {status_count['todo']}"),
        "",
        "规模：S ≤ 1 天 · M 2–4 天 · L ≥ 1 周",
        "",
        "## 里程碑总览",
        "",
        "| 里程碑 | 目标 | 任务数 | 已完成 |",
        "|---|---|---:|---:|",
    ]
    for m in data["milestones"]:
        ts = by_ms[m["id"]]
        done = sum(t["status"] == "done" for t in ts)
        lines.append(f"| {m['title']} | {m['goal']} | {len(ts)} | {done} |")

    cp = critical_path(data)
    lines += ["", "## 关键路径（按规模加权的最长依赖链，未完成部分）", "",
              " → ".join(f"`{x}`" for x in cp), ""]

    for m in data["milestones"]:
        lines += [f"## {m['title']}", "", f"**目标**：{m['goal']}", "",
                  "| | ID | 任务 | 规模 | 依赖 | 标签 |", "|---|---|---|---|---|---|"]
        for t in by_ms[m["id"]]:
            deps = ", ".join(t["deps"]) or "—"
            labels = ", ".join(t["labels"])
            lines.append(f"| {STATUS_MARK[t['status']]} | [{t['id']}](#{t['id'].lower()}) | "
                         f"{t['title']} | {t['size']} | {deps} | {labels} |")
        lines.append("")
        for t in by_ms[m["id"]]:
            heading = (f"**{t['title']}** "
                       f"（{STATUS_MARK[t['status']]} {t['status']} · 规模 {t['size']}）")
            lines += [f"### {t['id']}", "", heading, "",
                      t["desc"], "", "验收标准：", ""]
            lines += [f"- {a}" for a in t["accept"]]
            if t["deps"]:
                lines += ["", "依赖：" + ", ".join(f"[{d}](#{d.lower()})" for d in t["deps"])]
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    data = load()
    errors = validate(data)
    if errors:
        print("tasks.yaml is invalid:\n  " + "\n  ".join(errors), file=sys.stderr)
        return 1
    text = render(data)
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("docs/TASKS.md is out of date; run scripts/gen_tasks_md.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(data['tasks'])} tasks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
