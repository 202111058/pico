from datetime import datetime
from date_range import is_in_range


def test_date_in_range():
    start = datetime(2024, 1, 1)
    end = datetime(2024, 12, 31)
    date = datetime(2024, 6, 15)
    assert is_in_range(date, start, end) is True
