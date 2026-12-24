#!/usr/bin/env python3
"""Confere que os arquivos de outros autores estao iguais aos registrados em TERCEIROS.json."""

import hashlib
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def main():
    man = json.loads((RAIZ / "TERCEIROS.json").read_text(encoding="utf-8"))
    ruins = [
        c
        for c, h in man["arquivos"].items()
        if not (RAIZ / c).is_file() or hashlib.sha256((RAIZ / c).read_bytes().replace(b"\r\n", b"\n")).hexdigest() != h
    ]
    print(f"{len(man['arquivos'])} arquivos de terceiros, {len(ruins)} diferentes")
    for c in ruins:
        print(" -", c)
    return 1 if ruins else 0


if __name__ == "__main__":
    sys.exit(main())
