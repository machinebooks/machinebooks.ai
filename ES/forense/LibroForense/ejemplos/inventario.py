"""Create a small teaching manifest for one local file."""

import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Describe one local practice file")
    parser.add_argument("file", type=Path)
    args = parser.parse_args()

    if not args.file.is_file():
        parser.error("file does not exist or is not a regular file")

    digest = hashlib.sha256()
    byte_count = 0
    with args.file.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
            byte_count += len(chunk)

    print(json.dumps({
        "file": args.file.name,
        "bytes_read": byte_count,
        "sha256": digest.hexdigest(),
    }, sort_keys=True))


if __name__ == "__main__":
    main()
