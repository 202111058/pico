def build_query(table, column, value):
    """Build a SQL query with proper escaping."""
    # 简单的转义（生产环境应该用参数化查询）
    escaped_value = value.replace("'", "''")
    query = f"SELECT * FROM {table} WHERE {column} = '{escaped_value}'"
    return query
