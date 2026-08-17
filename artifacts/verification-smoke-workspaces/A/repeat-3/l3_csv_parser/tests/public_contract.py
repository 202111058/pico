from parser import parse_line


def test_simple_csv_line():
    assert parse_line("a,b,c") == ["a", "b", "c"]


def test_quoted_comma_is_one_field():
    assert parse_line('a,"b,c"') == ["a", "b,c"]
