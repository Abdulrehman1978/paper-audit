# Private regression fixtures

Real investigation cases are the best regression tests, but they must **never** enter this
repository (see `ETHICS.md`). Keep them in a directory outside the repo and point the tests at it:

```bash
export PAPERAUDIT_PRIVATE_FIXTURES=/path/outside/repo/paper-audit-private
pytest -m private
```

Without the variable, tests marked `private` are skipped (this is what CI does).

## Layout

```
paper-audit-private/
  case-a/
    expected.yaml
    main.pdf
    si.pdf
  case-b/
    ...
```

## `expected.yaml`

```yaml
case_id: case-a
description: "short note for yourself"
documents:
  - {file: main.pdf, doi: "10.xxxx/...", role: main}
  - {file: si.pdf, role: si}
expect_positive:            # the tool should find these
  - id: P1
    detector: range.metric_domain.v1
    doc: main.pdf
    locator: "Table 3, rows of the proposed method"
    category: numeric_inconsistency
    intent_tags: [D]
    requires_milestone: M-b  # first milestone that can reproduce it
    note: "metric below its mathematical lower bound"
expect_negative:            # the tool must NOT flag these
  - id: N1
    detector: dup.table_rows.v1
    doc: main.pdf
    locator: "Tables 2 and 4"
    note: "same-condition result reported twice; legitimate"
```

Rules:

- Every expectation references a file listed under `documents`.
- `requires_milestone` lets the harness skip expectations that the current code cannot reproduce yet.
- Negatives matter as much as positives: they measure false positives and legitimate reuse.
- These cases were used to design the rules, so they are regression tests only; performance must be
  measured on an independent set (task EVA-04).
