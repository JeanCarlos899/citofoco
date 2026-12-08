"""Baixa e verifica o depósito completo RIVA v1."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
from pathlib import Path
from time import sleep
from urllib.request import Request, urlopen

from scripts.exemplos_riva import ARCHIVE_BYTES, URL

MD5 = "89329be851bac81c7b13bde413ae6a6f"
CHUNK = 8 * 1024 * 1024


def checksum(file):
    with file.open("rb") as handle:
        return file_digest(handle, "md5").hexdigest()


def fetch(part, directory):
    start = part * CHUNK
    end = min(start + CHUNK, ARCHIVE_BYTES) - 1
    expected = end - start + 1
    target = directory / f"{part:04}.part"
    if target.exists() and target.stat().st_size == expected:
        return target
    for attempt in range(4):
        try:
            request = Request(f"{URL}?chunk={start}", headers={"Range": f"bytes={start}-{end}"})
            with urlopen(request, timeout=60) as response:
                if response.headers.get("Content-Range") != f"bytes {start}-{end}/{ARCHIVE_BYTES}":
                    raise OSError("O servidor não retornou o intervalo solicitado.")
                payload = response.read(expected + 1)
            if len(payload) != expected:
                raise OSError("Intervalo incompleto.")
            target.write_bytes(payload)
            return target
        except OSError:
            if attempt == 3:
                raise
            sleep(2 ** attempt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("local/riva-completa.zip"))
    parser.add_argument("--workers", type=int, default=12, choices=range(1, 17))
    args = parser.parse_args()
    if args.out.is_file() and args.out.stat().st_size == ARCHIVE_BYTES and checksum(args.out) == MD5:
        print("Arquivo RIVA já verificado.")
        return
    directory = args.out.with_suffix(".partes")
    directory.mkdir(parents=True, exist_ok=True)
    total = (ARCHIVE_BYTES + CHUNK - 1) // CHUNK
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = [pool.submit(fetch, i, directory) for i in range(total)]
        temporary = args.out.with_suffix(".tmp")
        with temporary.open("wb") as output:
            for i, future in enumerate(pending, 1):
                output.write(future.result().read_bytes())
                if i % 10 == 0 or i == total:
                    print(f"RIVA: {i}/{total} partes", flush=True)
    if checksum(temporary) != MD5:
        raise ValueError("O MD5 diverge do depósito Zenodo.")
    temporary.replace(args.out)
    print(f"RIVA verificada: {args.out}")


if __name__ == "__main__":
    main()
