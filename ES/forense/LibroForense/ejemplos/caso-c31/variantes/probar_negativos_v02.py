import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from comparar_v02 import analyze


SOURCE = Path(__file__).parent
ORIGINAL = SOURCE.parent
FILES = [item["name"] for item in json.loads((SOURCE / "manifiesto-v02.json").read_text(encoding="utf-8"))["files"]]


def stage(folder):
    folder.mkdir()
    for name in FILES + ["manifiesto-v02.json"]:
        shutil.copy2(SOURCE / name, folder / name)


def refresh(folder, name):
    path = folder / name
    manifest_path = folder / "manifiesto-v02.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = next(item for item in manifest["files"] if item["name"] == name)
    entry["size_bytes"] = path.stat().st_size
    entry["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rejects(folder, reason):
    try:
        analyze(folder, ORIGINAL)
    except ValueError as error:
        assert reason in str(error), str(error)
        return
    raise AssertionError(f"expected rejection: {reason}")


if __name__ == "__main__":
    expected = json.loads((SOURCE / "salida-esperada-v02.json").read_text(encoding="utf-8"))
    assert analyze(SOURCE, ORIGINAL) == expected
    print("v02-original: PASS")
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)

        missing_row = root / "missing-row"
        stage(missing_row)
        path = missing_row / "accesos-v02.csv"
        path.write_text("\n".join(line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("AV31-102,")) + "\n", encoding="utf-8", newline="")
        refresh(missing_row, "accesos-v02.csv")
        rejects(missing_row, "row count")
        print("missing-row: PASS")

        wrong_policy = root / "wrong-policy"
        stage(wrong_policy)
        path = wrong_policy / "politica-efectiva-v02.csv"
        path.write_text(path.read_text(encoding="utf-8").replace("PV31-02,2026-06-05T10:03:05Z,A,obj-a31,v1,anyone_with_link", "PV31-02,2026-06-05T10:03:05Z,A,obj-a31,v1,tenant_only"), encoding="utf-8", newline="")
        refresh(wrong_policy, "politica-efectiva-v02.csv")
        result = analyze(wrong_policy, ORIGINAL)
        assert result["anonymous_success_event_ids"] == [] and result["policy_access_conflict_event_ids"] == ["AV31-101"] and result["policy_access_consistent"] is False
        print("wrong-policy: PASS")

        sequence_gap = root / "sequence-gap"
        stage(sequence_gap)
        path = sequence_gap / "accesos-v02.csv"
        path.write_text(path.read_text(encoding="utf-8").replace("AV31-103,103,", "AV31-103,105,"), encoding="utf-8", newline="")
        refresh(sequence_gap, "accesos-v02.csv")
        rejects(sequence_gap, "sequence gap")
        print("sequence-gap: PASS")

        changed_semantics = root / "changed-semantics"
        stage(changed_semantics)
        path = changed_semantics / "alcance-v02.json"
        path.write_text(path.read_text(encoding="utf-8").replace("bytes del cuerpo de respuesta declarados por el registro; no captura de red independiente", "bytes totales de respuesta, incluidas cabeceras"), encoding="utf-8", newline="")
        refresh(changed_semantics, "alcance-v02.json")
        rejects(changed_semantics, "body byte semantics")
        print("changed-semantics: PASS")
