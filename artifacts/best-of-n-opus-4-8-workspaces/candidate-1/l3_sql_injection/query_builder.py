import re


_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def build_query(table, column, value):
    """Build a SQL query while safely quoting its string value.

    Identifiers are restricted to simple SQL names, and embedded single quotes
    in the value are escaped according to the SQL standard.
    """
    if not isinstance(table, str) or not _IDENTIFIER.fullmatch(table):
        raise ValueError("Invalid table name")
    if not isinstance(column, str) or not _IDENTIFIER.fullmatch(column):
        raise ValueError("Invalid column name")
    if not isinstance(value, str):
        raise TypeError("Value must be a string")
    if "\x00" in value:
        raise ValueError("Value must not contain null bytes")

    escaped_value = value.replace("'", "''")
    return f"SELECT * FROM {table} WHERE {column} = '{escaped_value}'"
