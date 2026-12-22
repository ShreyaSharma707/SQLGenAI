import sqlite3
import time
from contextlib import closing
from pathlib import Path

import sqlglot

from backend.services.sql_validator import validate_sql


def execute_read_only(sql: str, dialect: str, database_path: Path, timeout_seconds: float = 2.0,
                      row_limit: int = 100) -> dict:
    validation = validate_sql(sql, dialect)
    if not validation["valid"]:
        raise ValueError("; ".join(validation["errors"]))
    if timeout_seconds <= 0 or row_limit <= 0:
        raise ValueError("Execution timeout and row limit must be positive.")

    sqlite_statements = sqlglot.transpile(sql, read={"postgresql": "postgres", "mysql": "mysql", "sqlite": "sqlite"}[dialect],
                                          write="sqlite")
    if len(sqlite_statements) != 1:
        raise ValueError("Exactly one SQL statement is allowed.")

    deadline = time.monotonic() + timeout_seconds
    uri = f"{Path(database_path).resolve().as_uri()}?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            connection.execute("PRAGMA query_only = ON")

            def enforce_deadline():
                return int(time.monotonic() >= deadline)

            connection.set_progress_handler(enforce_deadline, 1000)
            connection.set_authorizer(_read_only_authorizer)
            cursor = connection.execute(sqlite_statements[0])
            columns = [column[0] for column in cursor.description or []]
            rows = cursor.fetchmany(row_limit + 1)
            truncated = len(rows) > row_limit
            return {
                "success": True,
                "columns": columns,
                "rows": [list(row) for row in rows[:row_limit]],
                "row_limit": row_limit,
                "truncated": truncated,
            }
    except sqlite3.OperationalError as error:
        if "interrupted" in str(error).lower() and time.monotonic() >= deadline:
            raise RuntimeError(f"Query exceeded the {timeout_seconds:g}-second execution timeout.") from error
        raise RuntimeError(f"SQLite rejected the query: {error}") from error
    except sqlite3.Error as error:
        raise RuntimeError(f"SQLite rejected the query: {error}") from error


def _read_only_authorizer(action, arg1, arg2, database_name, trigger_name):
    if action == sqlite3.SQLITE_FUNCTION and (arg2 or arg1 or "").lower() in {
        "load_extension", "readfile", "writefile",
    }:
        return sqlite3.SQLITE_DENY
    allowed = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
        getattr(sqlite3, "SQLITE_RECURSIVE", -1),
    }
    return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY
