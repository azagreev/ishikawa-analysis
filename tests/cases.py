"""Проверить набор или вывести одну реплику без ключа оценки."""

import json
from pathlib import Path
import sys


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError
    return fields


def nonempty_text(value):
    return isinstance(value, str) and bool(value.strip().encode("utf-8"))


def load_cases():
    source = Path(__file__).with_name("cases.json")
    cases = json.loads(source.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(cases, list) or not cases:
        raise ValueError

    titles, dialogues = set(), set()
    for number, case in enumerate(cases, 1):
        if not isinstance(case, dict) or set(case) != {"id", "title", "turns", "must", "fail"}:
            raise ValueError
        if case["id"] != f"T{number:02d}" or not nonempty_text(case["title"]):
            raise ValueError
        for key in ("turns", "must", "fail"):
            items = case[key]
            if not isinstance(items, list) or not items or not all(map(nonempty_text, items)):
                raise ValueError
            if len({item.strip() for item in items}) != len(items):
                raise ValueError

        title = case["title"].strip()
        dialogue = tuple(turn.strip() for turn in case["turns"])
        if title in titles or dialogue in dialogues:
            raise ValueError
        titles.add(title)
        dialogues.add(dialogue)
    return cases


def main(args):
    try:
        cases = load_cases()
    except (OSError, ValueError, RecursionError):
        print("Не удалось прочитать или проверить набор.", file=sys.stderr)
        return 1

    if not args:
        print(f"Проверено примеров: {len(cases)}")
        return 0
    if len(args) == 2:
        for case in cases:
            if case["id"] == args[0]:
                for number, turn in enumerate(case["turns"], 1):
                    if str(number) == args[1]:
                        sys.stdout.write(turn)
                        return 0
    print("Укажите существующий код примера и номер реплики от 1.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
