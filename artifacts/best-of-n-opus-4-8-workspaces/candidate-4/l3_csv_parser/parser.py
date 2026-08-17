import csv


def parse_line(line):
    """Parse a single CSV line, including quoted and escaped fields."""
    if line == "":
        return [""]

    return next(csv.reader([line]))
