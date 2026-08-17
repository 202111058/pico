import re


_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class ParameterizedQuery(tuple):
    """A ``(statement, parameters)`` pair for use with DB-API cursors."""

    def __new__(cls, statement, parameters):
        return super().__new__(cls, (statement, parameters))

    def __contains__(self, item):
        # Preserve the original public contract without interpolating values.
        return super().__contains__(item) or item in self[1]


def build_query(table, column, value):
    """Build a parameterized SQL query.

    Use the result as ``cursor.execute(*build_query(...))``. Table and column
    names cannot be bound as parameters, so only simple SQL identifiers are
    accepted.
    """
    if not isinstance(table, str) or not _IDENTIFIER.fullmatch(table):
        raise ValueError("invalid table name")
    if not isinstance(column, str) or not _IDENTIFIER.fullmatch(column):
        raise ValueError("invalid column name")

    statement = f"SELECT * FROM {table} WHERE {column} = %s"
    return ParameterizedQuery(statement, (value,))
