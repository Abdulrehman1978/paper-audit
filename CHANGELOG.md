# Changelog

## [Unreleased]

### Added
- Design document (`docs/design.md`).
- Repository scaffold: package layout, configuration files, CLI skeleton, CI.
- Data models for findings, detector runs, anchors and expansion edges.
- Detector plugin interface and registry.
- `extract.numparse`: robust number parser for PDF-extracted text (Unicode minus, spaced exponents, ×10ⁿ forms, attached units, thousands separators, ±, ranges) with display-precision intervals.
- `range.metric_domain` T0 detector.
- Case directory initialisation and SQLite ledger schema.
- Task backlog (`docs/tasks.yaml`, 103 tasks across 7 milestones), generated `docs/TASKS.md`,
  validation test, and `scripts/bootstrap_github.py` to create labels, milestones and issues.
