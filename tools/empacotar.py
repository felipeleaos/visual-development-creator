#!/usr/bin/env python3
"""Gera dist/<skill>.zip (com a pasta da skill dentro), para enviar no app do Claude, e dist/SHA256SUMS."""

import hashlib
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def main():
    dist = RAIZ / "dist"
    dist.mkdir(exist_ok=True)
    somas, nomes = [], set()
    for skill in sorted(RAIZ.glob("skills/*/SKILL.md")):
        pasta = skill.parent
        if pasta.name in nomes:
            sys.exit(f"duas skills com o nome {pasta.name}")
        nomes.add(pasta.name)
        alvo = dist / f"{pasta.name}.zip"
        with zipfile.ZipFile(alvo, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(pasta.rglob("*")):
                if f.is_file() and not f.is_symlink() and "__pycache__" not in f.parts:
                    z.write(f, f"{pasta.name}/{f.relative_to(pasta).as_posix()}")
        somas.append(f"{hashlib.sha256(alvo.read_bytes()).hexdigest()}  {alvo.name}")
    (dist / "SHA256SUMS").write_text("\n".join(somas) + "\n", encoding="utf-8")
    print(f"{len(somas)} pacotes em dist/")


if __name__ == "__main__":
    main()
