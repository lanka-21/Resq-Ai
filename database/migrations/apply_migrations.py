"""Versioned migration runner for ResQAI.

Dry-run by default: it only parses and prints the statements it would execute.
Pass --apply to actually run them. Nothing is ever dropped or truncated here.

    python database/migrations/apply_migrations.py            # preview
    python database/migrations/apply_migrations.py --apply    # execute

Applied versions are recorded in the schema_migrations table so a migration
never runs twice. Statements that fail with MySQL "already exists" errors
(1060 duplicate column, 1061 duplicate key, 1050 table exists) are treated as
already applied, which makes each migration safe to re-run.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MIGRATIONS_DIR = Path(__file__).resolve().parent

TOLERATED_ERRORS = {
    1050: "table already exists",
    1060: "column already exists",
    1061: "index already exists",
}

SCHEMA_MIGRATIONS_DDL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version VARCHAR(255) PRIMARY KEY,
    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    statements_applied INT NOT NULL DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


def split_statements(sql: str) -> list[str]:
    """Split a migration file into executable statements.

    Full-line "--" comments are dropped. Migration files in this repository
    contain no string literals with semicolons, so splitting on ";" is safe.
    """
    lines = [
        line
        for line in sql.splitlines()
        if not line.lstrip().startswith("--")
    ]
    cleaned = "\n".join(lines)
    return [stmt.strip() for stmt in cleaned.split(";") if stmt.strip()]


def discover_migrations() -> list[tuple[str, Path]]:
    files = sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql"))
    return [(path.stem, path) for path in files]


def _applied_versions(cursor) -> set[str]:
    cursor.execute("SELECT version FROM schema_migrations")
    return {row[0] for row in cursor.fetchall()}


def apply_all() -> int:
    from database.connection import get_connection

    migrations = discover_migrations()
    if not migrations:
        print("No migration files found.")
        return 0

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(SCHEMA_MIGRATIONS_DDL)
        connection.commit()

        applied = _applied_versions(cursor)

        for version, path in migrations:
            if version in applied:
                print(f"[skip] {version} (already applied)")
                continue

            statements = split_statements(path.read_text(encoding="utf-8"))
            print(f"[apply] {version} ({len(statements)} statements)")
            executed = 0

            for index, statement in enumerate(statements, start=1):
                try:
                    cursor.execute(statement)
                    executed += 1
                except Exception as exc:
                    code = getattr(exc, "errno", None)
                    if code in TOLERATED_ERRORS:
                        print(f"         statement {index}: already applied ({TOLERATED_ERRORS[code]})")
                        continue
                    print(f"         statement {index} FAILED: {exc}")
                    print("         stopping. Inspect the schema before retrying.")
                    connection.rollback()
                    return 1

            cursor.execute(
                "INSERT INTO schema_migrations (version, statements_applied) "
                "VALUES (%s, %s)",
                (version, executed),
            )
            connection.commit()
            print(f"[done ] {version}")

        return 0
    finally:
        cursor.close()
        connection.close()


def preview() -> int:
    migrations = discover_migrations()
    if not migrations:
        print("No migration files found.")
        return 0

    for version, path in migrations:
        statements = split_statements(path.read_text(encoding="utf-8"))
        print(f"\n=== {version} ({len(statements)} statements) ===")
        for index, statement in enumerate(statements, start=1):
            first_line = statement.splitlines()[0]
            print(f"  {index:>2}. {first_line}")

    print("\nDry run only. Re-run with --apply to execute.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="actually execute pending migrations (default: preview only)",
    )
    args = parser.parse_args()
    return apply_all() if args.apply else preview()


if __name__ == "__main__":
    raise SystemExit(main())
