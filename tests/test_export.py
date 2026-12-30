import csv
from collections import Counter
from datetime import date, datetime

import pytest

from cellpulse.export import DEFAULT_ISSUES, export, kpi_rows
from cellpulse.network import Network


def read(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture(scope="module")
def exported(tmp_path_factory):
    out = tmp_path_factory.mktemp("seeds")
    return out, export(out, start_date=date(2026, 12, 1))


def test_every_planted_issue_is_recorded(exported):
    out, _ = exported
    found = Counter()
    for row in read(out / "injected_issues.csv"):
        found[row["issue"]] += int(row["cell_hours"])
    assert found == DEFAULT_ISSUES


def test_row_count_reflects_gaps_and_duplicates(exported):
    out, counts = exported
    rows = read(out / "raw_cell_kpis.csv")
    hours = 22 * 24 * 12
    assert len(rows) == counts["kpi_rows"] == hours - DEFAULT_ISSUES["missing"] + DEFAULT_ISSUES["duplicate"]
    assert len({(r["cell_id"], r["measured_at"]) for r in rows}) == hours - DEFAULT_ISSUES["missing"]


def test_incidents_close_after_they_open(exported):
    out, _ = exported
    incidents = read(out / "raw_incidents.csv")
    assert incidents
    assert all(i["first_flag_at"] <= i["opened_at"] < i["closed_at"] for i in incidents if i["closed_at"])


def test_export_is_reproducible(exported, tmp_path):
    out, _ = exported
    export(tmp_path, start_date=date(2026, 12, 1))
    for path in out.glob("*.csv"):
        assert path.read_bytes() == (tmp_path / path.name).read_bytes()


def test_too_many_issues_is_refused():
    with pytest.raises(ValueError, match="more issues"):
        kpi_rows(Network(n_cells=1), 2, datetime(2026, 12, 1), {"missing": 3})
