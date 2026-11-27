import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


SOURCE = Path(__file__).parent
ANALYZER = SOURCE / "analizar_c31.py"
FILES = [item["name"] for item in json.loads((SOURCE / "manifiesto.json").read_text(encoding="utf-8"))["files"]]


def run(folder):
    result = subprocess.run([sys.executable, "-B", str(ANALYZER), "--data-dir", str(folder)], capture_output=True, text=True)
    if result.returncode:
        raise ValueError(result.stderr.strip())
    return json.loads(result.stdout)


def refresh_manifest(folder, name):
    path = folder / name
    manifest_path = folder / "manifiesto.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    item = next(entry for entry in manifest["files"] if entry["name"] == name)
    item["size_bytes"] = path.stat().st_size
    item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def stage(folder):
    folder.mkdir()
    for name in FILES + ["manifiesto.json"]:
        shutil.copy2(SOURCE / name, folder / name)


if __name__ == "__main__":
    expected = json.loads((SOURCE / "salida-esperada.json").read_text(encoding="utf-8"))
    assert run(SOURCE) == expected
    print("original: PASS")
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)

        wrong_request = root / "wrong-request"
        stage(wrong_request)
        path = wrong_request / "cloud.csv"
        path.write_text(path.read_text(encoding="utf-8").replace("req-A31,obj-a31,object_created", "req-X31,obj-a31,object_created"), encoding="utf-8", newline="")
        refresh_manifest(wrong_request, "cloud.csv")
        result = run(wrong_request)
        assert result["a_candidate_ids"] == [] and result["link_state_ids"] == []
        print("wrong-request: PASS")

        changed_object = root / "changed-object"
        stage(changed_object)
        path = changed_object / "objeto-a31.csv"
        path.write_text(path.read_text(encoding="utf-8").replace("LAB-A01", "LAB-X01"), encoding="utf-8", newline="")
        refresh_manifest(changed_object, "objeto-a31.csv")
        result = run(changed_object)
        assert result["object_a_bytes_equal_batch_a"] is False and result["a_candidate_ids"] == []
        print("changed-object: PASS")

        link_not_active = root / "link-not-active"
        stage(link_not_active)
        path = link_not_active / "cloud.csv"
        path.write_text(path.read_text(encoding="utf-8").replace("link_configuration_active", "link_configuration_requested"), encoding="utf-8", newline="")
        refresh_manifest(link_not_active, "cloud.csv")
        result = run(link_not_active)
        assert result["a_candidate_ids"] == expected["a_candidate_ids"] and result["link_state_ids"] == []
        print("link-not-active: PASS")

        temporal_inversion = root / "temporal-inversion"
        stage(temporal_inversion)
        path = temporal_inversion / "cloud.csv"
        path.write_text(path.read_text(encoding="utf-8").replace("CL31-A1,2026-06-05T10:01:08Z", "CL31-A1,2026-06-05T09:59:08Z"), encoding="utf-8", newline="")
        refresh_manifest(temporal_inversion, "cloud.csv")
        result = run(temporal_inversion)
        assert result["a_candidate_ids"] == expected["a_candidate_ids"] and result["a_candidate_time_order"] is False
        print("temporal-inversion: PASS")
