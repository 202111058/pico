import re


_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def build_query(table, column, value):
    """Build a SQL query with validated identifiers and an escaped value."""
    if not isinstance(table, str) or not _IDENTIFIER.fullmatch(table):
        raise ValueError("Invalid table name")
    if not isinstance(column, str) or not _IDENTIFIER.fullmatch(column):
        raise ValueError("Invalid column name")

    escaped_value = str(value).replace("'", "''")
    return f"SELECT * FROM {table} WHERE {column} = '{escaped_value}'"
