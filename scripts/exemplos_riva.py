"""Extrai campos do RIVA v1 preservando a lâmina de origem."""
import argparse
import io
import re
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

URL = "https://zenodo.org/records/17288879/files/riva_1.0.zip"
ARCHIVE_BYTES = 1410490548
BLOCK = 512 * 1024
# Os dois primeiros componentes do arquivo identificam a amostra.
SAMPLES = (("HSIL_9", 3), ("LSIL_17", 3), ("SCC_4", 3), ("HSIL_22", 12))


class RemoteArchive(io.RawIOBase):
    def __init__(self):
        self.position = 0
        self.blocks = {}

    def seek(self, offset, whence=0):
        base = (0, self.position, ARCHIVE_BYTES)[whence]
        self.position = base + offset
        return self.position

    def tell(self):
        return self.position

    def seekable(self):
        return True

    def readable(self):
        return True

    def read(self, size=-1):
        end = ARCHIVE_BYTES if size < 0 else min(self.position + size, ARCHIVE_BYTES)
        pieces = []
        while self.position < end:
            start = self.position // BLOCK * BLOCK
            if start not in self.blocks:
                stop = min(start + BLOCK, ARCHIVE_BYTES) - 1
                request = Request(f"{URL}?block={start}", headers={"Range": f"bytes={start}-{stop}"})
                with urlopen(request, timeout=30) as response:
                    expected = f"bytes {start}-{stop}/{ARCHIVE_BYTES}"
                    if response.headers.get("Content-Range") != expected:
                        raise ValueError("Servidor sem suporte a intervalos. Use --zip com o ZIP local.")
                    block = response.read(BLOCK + 1)
                    if len(block) != stop - start + 1:
                        raise ValueError("Intervalo incompleto no download.")
                    self.blocks[start] = block
            stop = min(start + BLOCK, end)
            pieces.append(self.blocks[start][self.position - start:stop - start])
            self.position = stop
        return b"".join(pieces)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path)
    parser.add_argument("--out", type=Path, default=Path("local/exemplos"))
    args = parser.parse_args()
    with ZipFile(args.zip or RemoteArchive()) as archive:
        for n, (sample, count) in enumerate(SAMPLES, 1):
            pattern = re.compile(rf"images/{sample}_(\d+)\.png")
            fields = [(int(match[1]), name) for name in archive.namelist()
                      if (match := pattern.fullmatch(name))]
            if len(fields) < count:
                raise ValueError(f"Amostra {sample} ausente ou incompleta.")
            target = args.out / f"RIVA-{n:02}"
            target.mkdir(parents=True, exist_ok=True)
            for index, name in sorted(fields)[:count]:
                (target / f"campo-{index:03}.png").write_bytes(archive.read(name))
            print(f"{target} · {count} campos", flush=True)

        # Other fields in NILM_1 contain atypia annotations. Keep only the verified field.
        target = args.out / "RIVA-05 (campo NILM)"
        target.mkdir(parents=True, exist_ok=True)
        (target / "campo-004.png").write_bytes(archive.read("images/NILM_1_4.png"))
        print(f"{target} · 1 campo", flush=True)


if __name__ == "__main__":
    main()
