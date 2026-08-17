import csv
import io


def parse_line(line):
    """Parse a single CSV line, handling quoted fields, commas inside
    quotes, and escaped double quotes ("")."""
    reader = csv.reader(io.StringIO(line))
    return next(reader)
