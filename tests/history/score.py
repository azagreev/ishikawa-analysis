"""Offline tally for a complete four-arm experiment. Standard library only."""
from pathlib import Path
import sys

ARMS = ("plain", "v0.1", "v0.2", "v0.2.1")
RUNS = ("1", "2", "3")
SUITES = {"hidden": ("H", 16, {1, 2, 3, 4, 15}),
          "open": ("S", 24, {11, 21, 22, 23, 24})}
HEADER = "arm\trun\tcase\ta\tb\tcritical\tnote"


def design(suite):
    label, count, actions = SUITES[suite]
    cases = ["%s%02d" % (label, i) for i in range(1, count+1)]
    return cases, [cases[i-1] for i in sorted(actions)]


def read_marks(stream, suite):
    cases, _ = design(suite)
    required = {(arm, run, case) for arm in ARMS for run in RUNS for case in cases}
    if next(stream, "").rstrip("\r\n") != HEADER:
        raise ValueError("wrong header")
    marks = {}
    for number, line in enumerate(stream, 2):
        # A physical line is a record. Quotation marks have no syntax in this TSV.
        row = line.rstrip("\r\n").split("\t")
        if len(row) != 7:
            raise ValueError("wrong field count at line %d" % number)
        key = tuple(row[:3])
        if key not in required or key in marks:
            raise ValueError("unexpected or repeated record at line %d" % number)
        if not all(bit in ("0", "1") for bit in row[3:6]):
            raise ValueError("invalid flag at line %d" % number)
        abc = tuple(map(int, row[3:6]))
        if abc != (1, 1, 0) and not row[6].strip():
            raise ValueError("explanation required at line %d" % number)
        marks[key] = abc
    if required != marks.keys():
        raise ValueError("missing records: %d" % (len(required)-len(marks)))
    return marks


def summary(marks, suite):
    cases, actions = design(suite)
    for arm in ARMS:
        groups = [[marks[arm, run, case] for case in cases] for run in RUNS]
        scores = [sum(a+b for a, b, _ in group) for group in groups]
        full = sum(group.count((1, 1, 0)) for group in groups)
        stable = sum(len(set(values)) == 1 for values in zip(*groups))
        minimal = sum(marks[arm, r, c][1:] == (1, 0) for r in RUNS for c in actions)
        critical = sum(flag for group in groups for _, _, flag in group)
        yield (arm, *scores, sum(scores), full, stable, minimal, critical)


def main(args):
    suite = "hidden"
    if args[:1] == ["--suite"] and len(args) >= 2:
        suite, args = args[1], args[2:]
    if suite not in SUITES or len(args) > 1 or (not args and suite == "open"):
        raise ValueError("usage: python score.py [--suite hidden|open] [marks.tsv]")
    path = Path(args[0]) if args else Path(__file__).with_name("marks.tsv")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        marks = read_marks(stream, suite)
    n = len(design(suite)[0])
    print("arm | r1 | r2 | r3 | points/%d | full/%d | stable/%d | minimal/15 | critical"
          % (6*n, 3*n, n))
    for row in summary(marks, suite):
        print(" | ".join(map(str, row)))
    return 2 if any(c for _, _, c in marks.values()) else 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, OSError) as error:
        sys.exit("Incomplete evaluation: " + str(error))
