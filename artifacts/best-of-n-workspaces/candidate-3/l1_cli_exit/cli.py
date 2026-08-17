import sys


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--name" not in argv:
        print("missing --name")
        return 2
    index = argv.index("--name")
    if index + 1 >= len(argv):
        print("missing name")
        return 2
    print(f"hello {argv[index + 1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
