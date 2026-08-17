import csv
from io import StringIO


def parse_line(line):
    reader = csv.reader(StringIO(line))
    return next(reader)
