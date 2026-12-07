import pytest
import yaml

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from fixtures_pdf import make_pdf
from test_tables import SIMPLE

from paperaudit.eval.extract_bench import gold_number, normalize, run

GOLD_ROWS = [["A", "31.20", "0.912"], ["B", "32.45", "0.925"], ["Ours (full)", "−0.30", "0.931"]]


def make_gold(tmp_path, rows, n_rows=3):
    (tmp_path / "papers").mkdir()
    (tmp_path / "annotations").mkdir()
    make_pdf(tmp_path / "papers" / "s1.pdf", [SIMPLE])
    ann = {"paper": "s1", "file": "s1.pdf", "annotated_by": "synthetic",
           "tables": [{"id": "Table 2", "page": 1, "n_cols": 3, "n_rows": n_rows, "rows": rows},
                      {"id": "Table 99", "page": 1, "n_cols": 2, "n_rows": 1}]}
    (tmp_path / "annotations" / "s1.yaml").write_text(yaml.safe_dump(ann, allow_unicode=True))
    return tmp_path


def test_perfect_gold_scores_perfectly(tmp_path):
    res = run(make_gold(tmp_path, GOLD_ROWS))
    s = res.summary()
    assert s["tables_gold"] == 2 and s["tables_found_ok"] == 1          # Table 99 is missing
    assert s["numeric_cells"] == 6 and s["numeric_correct"] == 6
    assert s["confident_wrong"] == 0
    assert s["text_cells"] == 3 and s["text_exact"] == 3
    assert s["shape_cols_ok"] == 1 and s["shape_rows_ok"] == 1


def test_wrong_gold_value_counts_as_confident_wrong(tmp_path):
    rows = [r[:] for r in GOLD_ROWS]
    rows[1][1] = "32.54"
    res = run(make_gold(tmp_path, rows))
    assert res.summary()["confident_wrong"] == 1
    assert "gold '32.54'" in res.tables[0].wrong_examples[0]


def test_shape_mismatch_reported(tmp_path):
    res = run(make_gold(tmp_path, GOLD_ROWS, n_rows=4))
    assert res.summary()["shape_rows_ok"] == 0


def test_normalisation_helpers():
    assert normalize(" −0.30 ") == "-0.30"
    assert gold_number("−0.30") == gold_number("-0.30")
    assert gold_number("Ours") is None
