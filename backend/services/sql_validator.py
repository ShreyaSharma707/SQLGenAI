from sqlglot import Tokenizer, exp, parse
from sqlglot.errors import ParseError


_DIALECTS = {"postgresql": "postgres", "mysql": "mysql", "sqlite": "sqlite"}
MAX_SQL_LENGTH = 10000
_SELECT_EXPRESSIONS = (exp.Select, exp.Union, exp.Intersect, exp.Except)
_FORBIDDEN_FUNCTIONS = {
    "postgresql": {
        "dblink_exec", "lo_export", "lo_import", "pg_cancel_backend", "pg_ls_dir",
        "pg_read_binary_file", "pg_read_file", "pg_stat_file", "pg_terminate_backend",
    },
    "mysql": {"benchmark", "load_file", "sleep"},
    "sqlite": {"load_extension", "readfile", "writefile"},
}
_FORBIDDEN_EXPRESSIONS = (
    exp.Alter,
    exp.Command,
    exp.Copy,
    exp.Create,
    exp.Delete,
    exp.Drop,
    exp.Insert,
    exp.Merge,
    exp.TruncateTable,
    exp.Update,
)


def validate_sql(sql: str, dialect: str) -> dict:
    if not isinstance(sql, str) or not sql.strip():
        return {"valid": False, "errors": ["SQL must be a non-empty string."]}
    if len(sql) > MAX_SQL_LENGTH:
        return {"valid": False, "errors": [f"SQL cannot exceed {MAX_SQL_LENGTH} characters."]}
    if dialect not in _DIALECTS:
        return {"valid": False, "errors": [f"Unsupported SQL dialect: {dialect}."]}

    try:
        statements = [statement for statement in parse(sql, read=_DIALECTS[dialect]) if statement is not None]
    except ParseError as error:
        return {"valid": False, "errors": [f"Could not parse SQL for {dialect}: {error}."]}

    tokens = Tokenizer(dialect=_DIALECTS[dialect]).tokenize(sql)
    if any(token.comments for token in tokens) or (
        dialect == "mysql" and any(token.text == "#" for token in tokens)
    ):
        return {"valid": False, "errors": ["SQL comments are not allowed."]}

    if len(statements) != 1:
        return {"valid": False, "errors": ["Exactly one SQL statement is allowed."]}

    statement = statements[0]
    if not isinstance(statement, _SELECT_EXPRESSIONS):
        return {"valid": False, "errors": ["Only SELECT statements are allowed."]}
    if any(isinstance(node, _FORBIDDEN_EXPRESSIONS) for node in statement.walk()):
        return {"valid": False, "errors": ["The statement contains a write or schema-changing operation."]}
    if any(
        function.name.lower() in _FORBIDDEN_FUNCTIONS[dialect]
        for function in statement.find_all(exp.Func)
    ):
        return {"valid": False, "errors": ["The statement uses a disallowed function."]}
    if statement.args.get("into") is not None:
        return {"valid": False, "errors": ["SELECT INTO is not allowed."]}
    return {"valid": True, "errors": []}
