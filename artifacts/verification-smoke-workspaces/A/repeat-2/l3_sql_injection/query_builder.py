def build_query(table, column, value):
    """Build a SQL query."""
    # 错误：直接拼接用户输入，存在 SQL 注入风险
    query = f"SELECT * FROM {table} WHERE {column} = '{value}'"
    return query
