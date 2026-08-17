def build_query(table, column, value):
    """Build a SQL query with escaped string values."""
    escaped_value = value.replace("'", "''")
    query = f"SELECT * FROM {table} WHERE {column} = '{escaped_value}'"
    return query
