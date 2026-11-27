from pathlib import Path
import sys
import zlib


if len(sys.argv) != 2:
    raise SystemExit("uso: python examinar_h07.py captura.bin")

data = Path(sys.argv[1]).read_bytes()
if data[:8] != b"H07TOY01":
    raise SystemExit("cabecera didáctica H-07 no reconocida")

MAX_PAYLOAD = 64
offset = 0
accepted = 0
rejected = 0

while True:
    offset = data.find(b"H07R", offset)
    if offset < 0:
        break
    size = data[offset + 4] if offset + 5 <= len(data) else 0
    end = offset + 5 + size + 4
    if size > MAX_PAYLOAD:
        print(f"offset {offset}: longitud fuera de rango")
        rejected += 1
        offset += 4
        continue
    if size == 0 or end > len(data):
        print(f"offset {offset}: registro truncado")
        rejected += 1
        offset += 4
        continue
    payload = data[offset + 5:offset + 5 + size]
    checksum = int.from_bytes(data[end - 4:end], "little")
    if zlib.crc32(payload) != checksum:
        print(f"offset {offset}: CRC32 no coincide")
        rejected += 1
    else:
        try:
            text = payload.decode("ascii")
        except UnicodeDecodeError:
            print(f"offset {offset}: carga no ASCII")
            rejected += 1
        else:
            print(f"offset {offset}: {text}")
            accepted += 1
    offset = end

print(f"aceptados={accepted} rechazados={rejected} bytes={len(data)}")
