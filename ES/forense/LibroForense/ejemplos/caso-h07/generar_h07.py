from pathlib import Path
import zlib


data = bytearray(512)
data[:8] = b"H07TOY01"
records = [
    (64, b"process=lab-helper;pid=204;state=running", True),
    (192, b"task=weekly-scan;target=lab-helper;enabled=true", True),
    (320, b"connection=203.0.113.9:443;pid=204", False),
]

for offset, payload, valid in records:
    if len(payload) > 64:
        raise ValueError("educational record exceeds 64 bytes")
    checksum = zlib.crc32(payload)
    if not valid:
        checksum ^= 0xFFFFFFFF
    record = b"H07R" + bytes([len(payload)]) + payload + checksum.to_bytes(4, "little")
    data[offset:offset + len(record)] = record

Path(__file__).with_name("captura.bin").write_bytes(data)
