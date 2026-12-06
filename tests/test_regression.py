"""Private regression harness. Real cases are skipped unless PAPERAUDIT_PRIVATE_FIXTURES is set."""

import pytest
import yaml

from paperaudit.regression import ExpectedCase, load_cases

SYNTHETIC = """
case_id: synthetic-1
documents:
  - {file: paper.pdf}
expect_positive:
  - {id: P1, detector: range.metric_domain.v1, doc: paper.pdf, locator: "Table 1", requires_milestone: M-b}
expect_negative:
  - {id: N1, detector: dup.table_rows.v1, doc: paper.pdf, note: "same-condition re-report is legitimate"}
"""


def test_expected_format_parses(tmp_path):
    case_dir = tmp_path / "synthetic-1"
    case_dir.mkdir()
    (case_dir / "expected.yaml").write_text(SYNTHETIC)
    cases = load_cases(tmp_path)
    assert len(cases) == 1 and cases[0][1].expect_positive[0].id == "P1"


def test_expected_format_rejects_unknown_doc():
    data = yaml.safe_load(SYNTHETIC)
    data["expect_positive"][0]["doc"] = "other.pdf"
    with pytest.raises(ValueError):
        ExpectedCase.model_validate(data)


def test_no_cases_without_env(monkeypatch):
    monkeypatch.delenv("PAPERAUDIT_PRIVATE_FIXTURES", raising=False)
    assert load_cases() == []


@pytest.mark.private
def test_private_cases_are_well_formed():
    cases = load_cases()
    assert cases, "PAPERAUDIT_PRIVATE_FIXTURES is set but contains no */expected.yaml"
    for case_dir, case in cases:
        for doc in case.documents:
            assert (case_dir / doc.file).exists(), f"{case.case_id}: missing {doc.file}"
