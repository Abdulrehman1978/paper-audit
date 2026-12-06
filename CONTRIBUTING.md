# Contributing

Thanks for helping. A few rules keep the tool trustworthy.

## Development setup

```bash
pip install -e ".[dev,pdf,image]"
pytest
ruff check .
```

## Adding a detector

1. Put it in `src/paperaudit/detectors/<tier>/` and register it with `@register`.
2. Declare `requires` honestly. If a prerequisite is missing, the detector must return `not_run`, never `pass`.
3. Report `n_tested` as the number of records actually checked after extraction validation.
4. Ship **at least one known-positive and one known-negative fixture** in `tests/`. Fixtures must be synthetic or come from publicly corrected/retracted work.
5. Document in the docstring: what the detector checks, its assumptions, and the common benign explanations of a hit.

## Adding a metric or physical bound

Edit `src/paperaudit/config/metrics.yaml` or `physics.yaml`. Give a source or derivation for every bound in the `note` field.

## Things we will not merge

- Code that outputs a probability or verdict of misconduct.
- Fixtures or examples that name real papers, authors or institutions under investigation.
- Code that circumvents access controls.
- LLM prompts that ask the model to supply DOIs, numbers or citations from memory.

## Commit style

Small, focused commits. Describe *why* in the message. Run the tests before opening a pull request.
