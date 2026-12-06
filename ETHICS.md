# Ethics and responsible use

paper-audit is a **screening** tool. It surfaces checkable discrepancies in published material so that a qualified human can decide what they mean. It is not an adjudicator.

## Principles built into the tool

1. **Findings are not accusations.** A report lists discrepancies with anchors (page, figure, table cell, verbatim text) and the benign explanations that were tried. It never states that a person committed misconduct. The "intent assessment" section is always left empty for a human to write.
2. **Every finding must be checkable.** No anchor → no finding above `info`. Values that could not be extracted reliably are marked `extraction_uncertain` and cannot support a `major` or `critical` finding.
3. **Negative and opposite-direction results are reported.** Papers and checks that came back clean, and errors that go *against* the authors' claims, are listed alongside the rest.
4. **Repetition of one root cause is one finding.** Many identical cells produced by a single copy error are not counted as many independent problems.
5. **People are identified by a human.** Author disambiguation is always confirmed by the user. Name matches alone never link a paper to a person.
6. **No facts from memory.** Language models may propose and explain; they may not supply DOIs, numbers or citations that are not present in fetched documents.
7. **Legitimate reuse is recognised.** Disclosed reuse with a consistent experimental identity is recorded as `legit_reuse`, not as a problem.

## Rules for users

- Do not publish a report, or parts of it, as an allegation without independent expert review. Prefer asking the authors for raw data first; the tool drafts such requests.
- Respect publishers' terms of access. The tool does not bypass paywalls; supply only files you are entitled to use. Page renders in evidence packs are for personal verification.
- Do not use the tool to target individuals for reasons unrelated to the content of their published work.
- Treat a clean report as "no issue found within the tested scope", not as proof that a paper is sound.

## Data in this repository

The repository contains no real case studies that name papers, authors or institutions. Test fixtures are synthetic or based on publicly corrected/retracted papers whose corrections are a matter of public record.
