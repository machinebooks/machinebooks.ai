import csv
import sys
from datetime import datetime, timezone
from pathlib import Path


REQUIRED = {"event_id", "occurred_at"}


def read_events(path):
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not REQUIRED.issubset(reader.fieldnames):
            raise ValueError(f"{path}: faltan columnas obligatorias")
        rows = []
        for number, row in enumerate(reader, start=2):
            value = row["occurred_at"]
            try:
                occurred_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(f"{path}:{number}: fecha inválida") from exc
            if occurred_at.tzinfo is None or occurred_at.utcoffset() != timezone.utc.utcoffset(occurred_at):
                raise ValueError(f"{path}:{number}: se requiere hora UTC explícita")
            rows.append((occurred_at, path.name, number, row))
        return rows


def main():
    if len(sys.argv) != 3:
        raise SystemExit("uso: python ejemplos/cronologia.py autenticacion.csv documentos.csv")
    paths = [Path(value) for value in sys.argv[1:]]
    events = []
    for path in paths:
        rows = read_events(path)
        label = "fila aceptada" if len(rows) == 1 else "filas aceptadas"
        print(f"{path.name}: {len(rows)} {label}", file=sys.stderr)
        events.extend(rows)
    for occurred_at, source, number, row in sorted(events, key=lambda item: (item[0], item[1], item[2])):
        action = row.get("action") or row.get("mechanism") or "sin_tipo"
        print(f"{occurred_at.isoformat()} | {source}:{number} | {row['event_id']} | {action}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from None
