import csv
from io import StringIO


def parse_line(line):
    return next(csv.reader(StringIO(line)))
