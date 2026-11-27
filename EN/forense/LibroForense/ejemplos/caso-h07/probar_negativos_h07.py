import subprocess
import sys
import tempfile
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ORIGINAL = (ROOT / "captura.bin").read_bytes()


def run_variant(data):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "variant.bin"
        path.write_bytes(data)
        result = subprocess.run(
            [sys.executable, str(ROOT / "examinar_h07.py"), str(path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if result.returncode:
            raise ValueError(result.stderr or result.stdout)
        return result.stdout


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cases = []

    oversized = bytearray(ORIGINAL)
    oversized[68] = 255
    cases.append((
        "longitud-fuera-de-rango",
        run_variant(oversized),
        ("offset 64: longitud fuera de rango", "offset 192: task=weekly-scan", "aceptados=1 rechazados=2 bytes=512"),
    ))

    non_ascii = bytearray(ORIGINAL)
    size = non_ascii[68]
    non_ascii[69] = 255
    checksum = zlib.crc32(non_ascii[69:69 + size])
    non_ascii[69 + size:73 + size] = checksum.to_bytes(4, "little")
    cases.append((
        "carga-no-ascii",
        run_variant(non_ascii),
        ("offset 64: carga no ASCII", "offset 192: task=weekly-scan", "aceptados=1 rechazados=2 bytes=512"),
    ))

    truncated = bytearray(ORIGINAL)
    truncated[505:509] = b"H07R"
    truncated[509] = 4
    cases.append((
        "registro-truncado",
        run_variant(truncated),
        ("offset 505: registro truncado", "aceptados=2 rechazados=2 bytes=512"),
    ))

    failures = 0
    for label, output, checks in cases:
        passed = all(item in output for item in checks)
        print(f"{label}: {'OK' if passed else 'FALLO'}")
        failures += not passed
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
