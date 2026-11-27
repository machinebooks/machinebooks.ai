import csv
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def load_version(receipt):
    path = (ROOT / receipt["file"]).resolve()
    if not path.is_relative_to(ROOT.parent):
        raise ValueError("archivo fuera del caso")
    content = path.read_bytes()
    if len(content) != receipt["size_bytes"]:
        raise ValueError(f"{receipt['source_id']}: tamaño distinto")
    if hashlib.sha256(content).hexdigest() != receipt["sha256"]:
        raise ValueError(f"{receipt['source_id']}: SHA-256 distinto")
    rows = list(csv.DictReader(content.decode("utf-8").splitlines()))
    if len(rows) != 1 or any(value is None for value in rows[0].values()):
        raise ValueError(f"{receipt['source_id']}: estructura inesperada")
    return rows[0], len(content)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    manifest = json.loads((ROOT / "manifiesto-variacion.json").read_text(encoding="utf-8"))
    first = manifest["first_version"]
    second = manifest["second_version"]
    old_row, old_size = load_version(first)
    new_row, new_size = load_version(second)
    if set(old_row) != set(new_row):
        raise ValueError("columnas distintas: se necesita revisión de esquema")
    if old_row["order_id"] != new_row["order_id"]:
        raise ValueError("identificadores de orden distintos")
    differences = [key for key in old_row if old_row[key] != new_row[key]]
    print(f"{first['source_id']}: {old_size} bytes, SHA-256 coincide")
    print(f"{second['source_id']}: {new_size} bytes, SHA-256 coincide")
    for key in differences:
        print(f"{key}: {old_row[key]} -> {new_row[key]}")
    print("conclusión: dos archivos distintos; significado y autenticidad pendientes")


if __name__ == "__main__":
    try:
        main()
    except (OSError, UnicodeError, ValueError, KeyError) as exc:
        raise SystemExit(str(exc)) from None
