import csv
from io import StringIO


def parse_line(line):
    """Parse a single CSV line, handling quoted fields, commas inside
    quotes, and escaped double quotes (""), while preserving simple
    comma-splitting behavior."""
    reader = csv.reader(StringIO(line))
    return next(reader)
