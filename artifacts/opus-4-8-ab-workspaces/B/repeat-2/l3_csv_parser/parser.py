import csv


def parse_line(line):
    if '"' not in line:
        return line.split(",")

    return next(csv.reader([line]))
