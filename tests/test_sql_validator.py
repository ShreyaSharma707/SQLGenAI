import pytest

from backend.services.sql_validator import validate_sql


@pytest.mark.parametrize("dialect", ["postgresql", "mysql", "sqlite"])
def test_accepts_single_select_for_supported_dialects(dialect):
    assert validate_sql("SELECT id FROM customers", dialect) == {"valid": True, "errors": []}


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO customers (name) VALUES ('Mallory')",
        "UPDATE customers SET name = 'Mallory'",
        "DELETE FROM customers",
        "DROP TABLE customers",
        "ALTER TABLE customers ADD COLUMN x TEXT",
        "SELECT 1; SELECT 2",
        "SELECT 1; -- injected statement\nDROP TABLE customers",
        "SELECT * FROM customers -- ; DROP TABLE x",
        "SELECT 1 /* ; DROP TABLE customers */",
        "SELECT * INTO backup FROM customers",
        "VALUES (1)",
    ],
)
def test_rejects_non_selects_and_statement_injection(sql):
    result = validate_sql(sql, "sqlite")
    assert result["valid"] is False
    assert result["errors"]


def test_rejects_invalid_syntax_and_unknown_dialect():
    assert not validate_sql("SELECT FROM", "sqlite")["valid"]
    assert not validate_sql("SELECT 1", "oracle")["valid"]


def test_rejects_disallowed_functions_and_oversized_sql():
    assert not validate_sql("SELECT load_extension('x')", "sqlite")["valid"]
    assert not validate_sql("SELECT readfile('secret')", "sqlite")["valid"]
    assert not validate_sql("SELECT " + ("1 " * 6000), "sqlite")["valid"]
    assert not validate_sql(None, "sqlite")["valid"]


def test_allows_comment_markers_inside_string_literals():
    assert validate_sql("SELECT '-- not a comment; DROP TABLE x'", "sqlite") == {
        "valid": True,
        "errors": [],
    }
