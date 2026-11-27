import argparse
import hashlib
import json
from pathlib import Path

from resolver_d44 import analyze


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render(folder, output, lang):
    result = analyze(folder)
    premise_path = folder / "alerta-r0.json"
    premise = json.loads(premise_path.read_text(
        encoding="utf-8"
    ))
    if (premise["case_id"] != "D-44"
            or premise["version"] != "R0"
            or premise["status"] != "rejected_as_finding"):
        raise ValueError("unexpected R0 premise")
    expected = {
        "H-01_download": "unsupported_by_supplied_sources",
        "H-02_request": "observed_in_F-02",
        "H-03_completion": "pending_terminal_source",
    }
    if result["claims"] != expected:
        raise ValueError("claim set changed; review needed")
    if (result["job_59"]["requested_ids"] != ["D-02"]
            or result["job_59"]["queued_ids"] != ["D-03"]):
        raise ValueError("claim citation changed; review needed")
    output.mkdir(parents=True, exist_ok=True)
    technical_en = """# D-44 — technical draft R1

Synthetic teaching material. Not approved or signed.

H-02: F-02/D-02 records export_requested for job-59.
H-01: download is unsupported by supplied sources.
H-03: completion awaits the terminal job source.
Human operator: undetermined.
F-03/C-01 depends on the request; not corroboration.
Coverage: filtered sample, not full job history.
Next check: terminal state and destination, if authorized.
"""
    executive_en = """# D-44 — executive draft R1

Synthetic teaching material. Not approved or signed.

H-02: a request for job-59 is recorded in F-02/D-02.
H-01: the supplied sources do not establish a download.
H-03: completion remains open pending terminal records.
No person can be identified from these data.
Decision: preserve job state; assess proportionate protection.
"""
    technical_es = """# D-44 — borrador técnico R1

Material didáctico sintético. Sin aprobación ni firma.

H-02: F-02/D-02 registra export_requested para job-59.
H-01: las fuentes aportadas no sostienen una descarga.
H-03: la finalización espera el estado terminal del trabajo.
Operador humano: indeterminado.
F-03/C-01 deriva de la solicitud; no corrobora el resultado.
Cobertura: muestra filtrada, no historial completo.
Siguiente paso: estado terminal y destino, si se autoriza.
"""
    executive_es = """# D-44 — borrador ejecutivo R1

Material didáctico sintético. Sin aprobación ni firma.

H-02: F-02/D-02 registra una solicitud de job-59.
H-01: las fuentes aportadas no acreditan descarga.
H-03: finalización pendiente del estado terminal.
No puede identificarse a una persona con estos datos.
Decisión: preservar estado y valorar protección proporcionada.
"""
    technical = technical_es if lang == "es" else technical_en
    executive = executive_es if lang == "es" else executive_en
    (output / "technical.md").write_text(
        technical, encoding="utf-8"
    )
    (output / "executive.md").write_text(
        executive, encoding="utf-8"
    )
    receipt = {
        "case_id": "D-44",
        "version": "R1",
        "language": lang,
        "approved": False,
        "supersedes": "R0-alert-download-claim-rejected",
        "premise_r0_sha256": digest(premise_path),
        "sources_verified": result["verified_sources"],
        "manifest_sha256": digest(
            folder / "manifiesto.json"
        ),
        "source_sha256": {
            name: digest(folder / name)
            for name in (
                "autenticacion.csv", "documentos.csv",
                "aviso.eml"
            )
        },
        "claim_ids": ["H-01", "H-02", "H-03"],
        "claim_state": result["claims"],
        "claim_state_sha256": hashlib.sha256(
            json.dumps(result["claims"], sort_keys=True).encode(
                "utf-8"
            )
        ).hexdigest(),
        "analysis_code_sha256": digest(
            Path(__file__).parent / "resolver_d44.py"
        ),
        "technical_sha256": digest(output / "technical.md"),
        "executive_sha256": digest(output / "executive.md"),
        "review_needed": [
            "source provenance", "terminal job state",
            "human attribution", "scope and authorization"
        ],
    }
    (output / "receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path,
                        default=Path(__file__).parent)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--lang", choices=["es", "en"],
                        default="es")
    args = parser.parse_args()
    try:
        print(json.dumps(render(args.data_dir, args.output,
                                args.lang),
                         ensure_ascii=False, indent=2))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise SystemExit(f"BLOCKED: {exc}") from None
