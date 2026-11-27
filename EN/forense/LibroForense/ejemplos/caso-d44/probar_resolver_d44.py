import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from resolver_d44 import analyze
from generar_informes import render


SOURCE = Path(__file__).parent


def copy_case(target):
    target.mkdir()
    for name in ("manifiesto.json", "autenticacion.csv", "documentos.csv", "aviso.eml", "alerta-r0.json"):
        shutil.copy2(SOURCE / name, target / name)


def update_manifest(target, event_ids):
    path = target / "manifiesto.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    item = next(source for source in manifest["sources"] if source["source_id"] == "F-02")
    raw = (target / "documentos.csv").read_bytes()
    item["size_bytes"] = len(raw)
    item["sha256"] = hashlib.sha256(raw).hexdigest()
    item["event_ids"] = event_ids
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def expect_blocked(target):
    try:
        analyze(target)
    except ValueError:
        return True
    return False


def update_email_manifest(target):
    path = target / "manifiesto.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    item = next(source for source in manifest["sources"]
                if source["source_id"] == "F-03")
    raw = (target / "aviso.eml").read_bytes()
    item["size_bytes"] = len(raw)
    item["sha256"] = hashlib.sha256(raw).hexdigest()
    path.write_text(json.dumps(manifest, ensure_ascii=False,
                               indent=2), encoding="utf-8")


def report_blocked(target, output):
    try:
        render(target, output, "es")
    except ValueError:
        return not output.exists()
    return False


def main():
    with tempfile.TemporaryDirectory(prefix="d44-test-") as temporary:
        root = Path(temporary)
        baseline = root / "baseline"
        copy_case(baseline)
        result = analyze(baseline)
        baseline_ok = result["claims"]["H-03_completion"] == "pending_terminal_source"

        tamper = root / "tamper"
        copy_case(tamper)
        path = tamper / "documentos.csv"
        path.write_bytes(path.read_bytes() + b"\n")
        tamper_blocked = expect_blocked(tamper)

        no_zone = root / "no-zone"
        copy_case(no_zone)
        path = no_zone / "documentos.csv"
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("01:43:03Z", "01:43:03"), encoding="utf-8")
        update_manifest(no_zone, ["D-01", "D-02", "D-03"])
        no_zone_blocked = expect_blocked(no_zone)

        other_job = root / "other-job"
        copy_case(other_job)
        path = other_job / "documentos.csv"
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("D-03,2026-05-12T01:43:03Z,D-44,ses-17,job-59,export_queued",
                                     "N-02,2026-05-12T01:43:03Z,D-44,ses-17,job-60,export_queued"), encoding="utf-8")
        update_manifest(other_job, ["D-01", "D-02", "N-02"])
        changed = analyze(other_job)
        other_job_separated = changed["job_59"]["queued_ids"] == [] and changed["job_59"]["requested_ids"] == ["D-02"]

        wrong_doc = root / "wrong-doc"
        copy_case(wrong_doc)
        path = wrong_doc / "documentos.csv"
        path.write_text(path.read_text(encoding="utf-8").replace(
            "D-02,2026-05-12T01:43:02Z,D-44",
            "D-02,2026-05-12T01:43:02Z,D-99"),
            encoding="utf-8")
        update_manifest(wrong_doc, ["D-01", "D-02", "D-03"])
        wrong_document_blocked = expect_blocked(wrong_doc)

        wrong_mail = root / "wrong-mail"
        copy_case(wrong_mail)
        path = wrong_mail / "aviso.eml"
        path.write_text(path.read_text(encoding="utf-8").replace(
            "D-44", "D-99"), encoding="utf-8")
        update_email_manifest(wrong_mail)
        wrong_mail_blocked = expect_blocked(wrong_mail)

        renamed = root / "renamed"
        copy_case(renamed)
        path = renamed / "documentos.csv"
        path.write_text(path.read_text(encoding="utf-8").replace(
            "D-02,2026-05-12", "N-02,2026-05-12"),
            encoding="utf-8")
        update_manifest(renamed, ["D-01", "N-02", "D-03"])
        renamed_citation_blocked = report_blocked(
            renamed, root / "renamed-report")

        terminal = root / "terminal"
        copy_case(terminal)
        path = terminal / "documentos.csv"
        text = path.read_text(encoding="utf-8").rstrip("\n")
        path.write_text(text + "\n" +
            "D-04,2026-05-12T01:43:05Z,D-44,ses-17,job-59,export_completed\n",
            encoding="utf-8")
        update_manifest(terminal, ["D-01", "D-02", "D-03", "D-04"])
        terminal_state_seen = (analyze(terminal)["claims"]
            ["H-03_completion"] == "review_terminal_semantics")
        stale_report_blocked = report_blocked(
            terminal, root / "terminal-report")

    results = {
        "baseline_pending": baseline_ok,
        "tampered_bytes_blocked": tamper_blocked,
        "timestamp_without_zone_blocked": no_zone_blocked,
        "job_60_not_joined_to_job_59": other_job_separated,
        "wrong_document_blocked": wrong_document_blocked,
        "wrong_mail_blocked": wrong_mail_blocked,
        "renamed_citation_blocked": renamed_citation_blocked,
        "terminal_state_seen": terminal_state_seen,
        "stale_report_blocked": stale_report_blocked,
    }
    if not all(results.values()):
        raise ValueError(results)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
