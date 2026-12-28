import csv
import sys

with open(sys.argv[1], newline="", encoding="ascii") as source:
    try:
        for row in csv.reader(source, strict=True):
            if len(row) != 3:
                raise csv.Error("expected three fields")
            sys.stdout.buffer.write(("\0".join(row) + "\0\x1e").encode("ascii"))
    except csv.Error:
        sys.stdout.buffer.write(b"\x1f")
