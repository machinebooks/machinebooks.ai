import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from laguna_c31 import query
from recorrido_c31 import ROOT, run, verified_case


def rejects(folder, output, reason):
    try:
        run(folder, output, "fixture", "es")
    except ValueError as error:
        assert reason in str(error), str(error)
        assert not output.exists()
        return
    raise AssertionError(f"expected rejection: {reason}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="c31-review-") as temporary:
        base = Path(temporary).resolve()

        receipt = run(ROOT, base / "baseline", "fixture", "es")
        assert receipt["approved"] is False
        assert receipt["provider"]["model_called"] is False
        assert receipt["language"] == "es"
        assert verified_case(ROOT)["case_id"] == "C-31"
        print("baseline-receipt: PASS")
        gap = query(ROOT)
        assert gap["AV31-101_before_PV31-03"]
        assert gap["decision_mechanism"] == "undetermined"
        print("request-decision-gap: PASS")

        try:
            run(ROOT, base / "baseline", "fixture", "es")
        except ValueError as error:
            assert "already exists" in str(error)
            print("receipt-overwrite-blocked: PASS")
        else:
            raise AssertionError("existing receipt was overwritten")

        tampered = base / "tampered"
        shutil.copytree(ROOT, tampered)
        path = tampered / "objeto-a31.csv"
        path.write_bytes(path.read_bytes() + b"X")
        rejects(tampered, base / "tampered-output", "manifest mismatch")
        print("source-byte-blocked: PASS")

        conflict = base / "conflict"
        shutil.copytree(ROOT, conflict)
        path = conflict / "variantes/politica-efectiva-v02.csv"
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "PV31-02,2026-06-05T10:03:05Z,A,obj-a31,v1,anyone_with_link",
                "PV31-02,2026-06-05T10:03:05Z,A,obj-a31,v1,tenant_only",
            ),
            encoding="utf-8",
            newline="",
        )
        manifest_path = conflict / "variantes/manifiesto-v02.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        item = next(
            entry for entry in manifest["files"]
            if entry["name"] == path.name
        )
        item["size_bytes"] = path.stat().st_size
        item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        rejects(conflict, base / "conflict-output", "V02 finding changed")
        print("valid-manifest-policy-conflict-blocked: PASS")
        try:
            query(conflict)
        except ValueError as error:
            assert "V02 finding changed" in str(error)
            print("gap-query-conflict-blocked: PASS")
        else:
            raise AssertionError("gap query ignored policy conflict")
