import re


_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def build_query(table, column, value):
    """Build a SQL query while safely quoting identifiers and values.

    Table and column names are restricted to simple SQL identifiers. String
    values are escaped by doubling single quotes before being enclosed in a
    SQL string literal.
    """
    if not isinstance(table, str) or not _IDENTIFIER.fullmatch(table):
        raise ValueError("Invalid table name")
    if not isinstance(column, str) or not _IDENTIFIER.fullmatch(column):
        raise ValueError("Invalid column name")

    escaped_value = str(value).replace("'", "''")
    return f"SELECT * FROM {table} WHERE {column} = '{escaped_value}'"
