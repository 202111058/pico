def build_query(table, column, value):
    """Build a SQL query with a safely escaped string value."""
    escaped_value = str(value).replace("'", "''")
    query = f"SELECT * FROM {table} WHERE {column} = '{escaped_value}'"
    return query
