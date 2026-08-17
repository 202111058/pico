from datetime import datetime


def is_in_range(date, start, end):
    """Check if date is in range [start, end] (inclusive)."""
    return start <= date <= end
