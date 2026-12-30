"""Parse the SQL that dbt generates for BigQuery, without needing a Google account.

    dbt compile --target bigquery_offline --no-populate-cache --no-introspect --target-path target/bigquery
    python check_bigquery_sql.py

This catches syntax that BigQuery's dialect doesn't have. It doesn't replace a real run.
"""

import sys
from pathlib import Path

import sqlglot

ROOT = Path(__file__).parent / "target" / "bigquery" / "compiled"


def main() -> int:
    files = sorted(p for p in ROOT.rglob("*.sql") if p.is_file())
    if not files:
        print("No compiled SQL found; run dbt compile first.")
        return 1
    for path in files:
        sqlglot.parse_one(path.read_text(), read="bigquery")
    print(f"{len(files)} files parse as BigQuery SQL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
