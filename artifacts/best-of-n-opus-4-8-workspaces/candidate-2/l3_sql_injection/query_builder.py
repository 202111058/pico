import re


_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def build_query(table, column, value):
    """Build a parameterized SQL query and its parameters."""
    if not isinstance(table, str) or not _IDENTIFIER.fullmatch(table):
        raise ValueError("Invalid table name")
    if not isinstance(column, str) or not _IDENTIFIER.fullmatch(column):
        raise ValueError("Invalid column name")

    query = f"SELECT * FROM {table} WHERE {column} = %s"
    return query, (value,)
