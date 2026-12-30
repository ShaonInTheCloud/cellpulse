"""Run each query in analyses/ on the local DuckDB build and save the answer as Markdown.

    dbt build && dbt compile && python make_samples.py
"""

from pathlib import Path

import duckdb

HERE = Path(__file__).parent
COMPILED = HERE / "target" / "compiled" / "cellpulse_warehouse" / "analyses"


def cell(value) -> str:
    return "" if value is None else str(value)


def main():
    con = duckdb.connect(str(HERE / "cellpulse.duckdb"), read_only=True)
    for source in sorted((HERE / "analyses").glob("*.sql")):
        question = [line[3:] for line in source.read_text().splitlines() if line.startswith("-- ")]
        result = con.sql((COMPILED / source.name).read_text())
        lines = [" ".join(question), "", f"Query: [`{source.name}`](../analyses/{source.name})", "",
                 "| " + " | ".join(result.columns) + " |", "|" + "---|" * len(result.columns)]
        lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in result.fetchall()]
        (HERE / "sample_results" / f"{source.stem}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("wrote", source.stem)


if __name__ == "__main__":
    main()
