def parse_line(line):
    fields = []
    field = []
    in_quotes = False
    index = 0

    while index &lt; len(line):
        char = line[index]

        if char == '"':
            if in_quotes and index + 1 &lt; len(line) and line[index + 1] == '"':
                field.append('"')
                index += 2
                continue
            in_quotes = not in_quotes
        elif char == "," and not in_quotes:
            fields.append("".join(field))
            field = []
        else:
            field.append(char)

        index += 1

    fields.append("".join(field))
    return fields
