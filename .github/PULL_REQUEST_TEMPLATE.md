## What and why

<!-- Link the task: "Closes #<issue>" -->

## Checklist

- [ ] Tests pass locally (`pytest`) and `ruff check .` is clean
- [ ] New or changed detectors have at least one known-positive and one known-negative fixture
- [ ] Missing prerequisites lead to `not_run`, never `pass`
- [ ] No real papers, authors or institutions under investigation appear in code, tests or docs
- [ ] No LLM prompt asks for DOIs, numbers or citations that are not in the supplied text
- [ ] `docs/tasks.yaml` status updated and `python scripts/gen_tasks_md.py` re-run (if applicable)
- [ ] CHANGELOG updated
