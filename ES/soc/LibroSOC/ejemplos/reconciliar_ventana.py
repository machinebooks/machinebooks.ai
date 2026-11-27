import argparse
from collections import Counter
import json
from pathlib import Path


def read_ids(path):
    values = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    values = [value for value in values if value]
    if not values:
        raise ValueError(f"No hay identificadores en {path.name}")
    return Counter(values)


def main():
    parser = argparse.ArgumentParser(description="Compara dos listados didácticos de eventos")
    parser.add_argument("source", type=Path)
    parser.add_argument("local", type=Path)
    args = parser.parse_args()

    source = read_ids(args.source)
    local = read_ids(args.local)
    report = {
        "source_count": sum(source.values()),
        "local_count": sum(local.values()),
        "missing": sorted(source.keys() - local.keys()),
        "unexpected": sorted(local.keys() - source.keys()),
        "source_duplicates": sorted(key for key, count in source.items() if count > 1),
        "local_duplicates": sorted(key for key, count in local.items() if count > 1),
    }
    report["complete"] = not any(report[key] for key in (
        "missing", "unexpected", "source_duplicates", "local_duplicates"
    ))
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
