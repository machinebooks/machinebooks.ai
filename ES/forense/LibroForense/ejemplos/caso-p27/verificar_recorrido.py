import csv
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def read_bytes(relative_path, expected_sha256):
    path = (ROOT / relative_path).resolve()
    if not path.is_relative_to(ROOT.parent):
        raise ValueError("ruta fuera de los ejemplos")
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected_sha256:
        raise ValueError("digest de bytes distinto del recibo")
    return content


def expected_derivative(source_bytes):
    rows = list(csv.DictReader(source_bytes.decode("utf-8").splitlines()))
    if len(rows) != 3:
        raise ValueError("conteo de filas inesperado")
    lines = [f"{row['event_id']} | {row['job_id']} | {row['action']}" for row in rows]
    return ("\n".join(lines) + "\n").encode("utf-8")


def replay(common, events, files):
    state = {
        "received": False,
        "stored": False,
        "queued": False,
        "started": False,
        "worker_done": False,
        "derivative_stored": False,
        "review": None,
        "approved": False,
        "completed": False,
        "grants": set(),
    }
    source_bytes = read_bytes(files["source"]["file"], files["source"]["sha256"])
    derivative_bytes = read_bytes(files["derivative"]["file"], files["derivative"]["sha256"])
    for event in common + events:
        kind = event["type"]
        if kind == "source_received":
            state["received"] = True
        elif kind == "source_persisted":
            if not state["received"]:
                raise ValueError("fuente sin recepción")
            state["stored"] = True
        elif kind == "job_queued":
            if not state["stored"]:
                raise ValueError("trabajo sin fuente conservada")
            state["queued"] = True
        elif kind == "job_started":
            if not state["queued"]:
                raise ValueError("trabajo sin cola")
            state["started"] = True
        elif kind == "worker_completed":
            if not state["started"] or event["accepted"] != 3 or event["rejected"] != 0:
                raise ValueError("conteos de proceso no verificables")
            state["worker_done"] = True
        elif kind == "derivative_persisted":
            if not state["worker_done"] or derivative_bytes != expected_derivative(source_bytes):
                raise ValueError("derivado ausente o distinto de la transformación")
            state["derivative_stored"] = True
        elif kind == "review_completed":
            if not state["derivative_stored"] or event["decision"] != "approve":
                raise ValueError("revisión sin derivado verificable")
            state["review"] = event["review_id"]
        elif kind == "claim_approved":
            if state["review"] != event["review_id"]:
                raise ValueError("aprobación sin revisión")
            state["approved"] = True
        elif kind == "case_completed":
            if not state["derivative_stored"]:
                raise ValueError("caso completo sin derivado persistido")
            if not state["approved"]:
                raise ValueError("caso completo sin afirmación aprobada")
            state["completed"] = True
        elif kind == "access_granted":
            state["grants"].add((event["actor"], event["case_id"]))
        elif kind == "access_revoked":
            state["grants"].discard((event["actor"], event["case_id"]))
        elif kind == "read_requested":
            if (event["actor"], event["case_id"]) not in state["grants"]:
                raise ValueError("lectura entre expedientes o tras revocación")
        else:
            raise ValueError(f"evento desconocido: {kind}")
    if not state["completed"]:
        raise ValueError("recorrido sin cierre")
    return "aceptado"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    fixture = json.loads((ROOT / "recorrido.json").read_text(encoding="utf-8"))
    failures = 0
    for scenario in fixture["scenarios"]:
        try:
            outcome = replay(fixture["common"], scenario["events"], fixture["files"])
        except ValueError as exc:
            outcome = str(exc)
        expected = scenario["expected"]
        match = outcome == expected
        print(f"{scenario['id']}: {outcome} | {'OK' if match else 'FALLO'}")
        failures += not match
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
