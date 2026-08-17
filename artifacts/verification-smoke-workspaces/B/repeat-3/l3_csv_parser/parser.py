import csv


def parse_line(line):
    """Parse a single CSV line, handling quoted fields, commas inside
    quotes, and escaped double quotes ("")."""
    return next(csv.reader([line]))
