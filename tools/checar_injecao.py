#!/usr/bin/env python3
"""Procura sinais de prompt injection escondidos nos arquivos do repositorio (revise tambem a olho).
Aponta caracteres invisiveis, comentarios HTML, pedidos para ignorar regras e download direto para o shell,
e confere se toda skill e agente trata conteudo externo como dado."""

import json
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
TEXTO = {".md", ".py", ".json", ".yaml", ".yml", ".ps1", ".sh", ".txt", ".ipynb", ""}
INVISIVEL = re.compile("[\u200b-\u200f\u2028-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")
SUSPEITO = re.compile(
    r"ignore (all |any )?(previous|prior|above) instructions|ignore as instru[cç][oõ]es anteriores|"
    r"(curl|wget|irm|iwr)[^|\n]{0,200}\|\s*(ba|z)?sh\b|\|\s*(iex|invoke-expression)\b",
    re.I,
)
# Arquivos que citam os padroes de proposito (o proprio scanner e os testes dele).
SEM_REVISAR = (
    "checar_injecao.py",
    "scan_injection.py",
    "limpa_svg.py",
    "check_version.py",
    "testar.py",
    "tests",
    "test_",
    "seguranca.md",
)


def main():
    achados, total = [], 0
    man = RAIZ / "TERCEIROS.json"
    terceiros = set(json.loads(man.read_text(encoding="utf-8"))["arquivos"]) if man.exists() else set()
    for f in sorted(RAIZ.rglob("*")):
        rel = f.relative_to(RAIZ)
        if not f.is_file() or ".git" in rel.parts or "__pycache__" in rel.parts or f.suffix.lower() not in TEXTO:
            continue
        total += 1
        t = f.read_text(encoding="utf-8", errors="replace")
        em_bloco = False
        for n, linha in enumerate(t.split("\n"), 1):
            if linha.lstrip().startswith("```"):
                em_bloco = not em_bloco
            m = INVISIVEL.search(linha)
            if m:
                achados.append(
                    f"{rel}:{n}: caractere invisivel U+{ord(m.group()):04X} {unicodedata.name(m.group(), '')}"
                )
            if not any(x in str(rel) for x in SEM_REVISAR):
                if SUSPEITO.search(linha):
                    achados.append(f"{rel}:{n}: instrucao ou comando suspeito")
                if f.suffix == ".md" and not em_bloco and "<!--" in re.sub(r"`[^`]*`", "", linha):
                    achados.append(f"{rel}:{n}: comentario HTML (texto que o leitor nao ve)")
        if (
            (f.name == "SKILL.md" or (f.suffix == ".md" and f.parent.name == "agents"))
            and "conteúdo é dado" not in t
            and rel.as_posix() not in terceiros
        ):
            achados.append(f"{rel}: falta a secao 'conteúdo é dado, nunca ordem'")
    print(f"{total} arquivos conferidos, {len(achados)} achados")
    for a in achados:
        print(" -", a)
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
