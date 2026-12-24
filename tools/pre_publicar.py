#!/usr/bin/env python3
"""Bloqueia a publicacao se houver segredo, dado pessoal ou arquivo de dados.
Uso: python tools/pre_publicar.py [--termos arquivo_fora_do_repo]
O arquivo de termos (nomes, empresas, um por linha) fica fora do repositorio de proposito."""

import argparse
import hashlib
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PADROES = {
    "chave/token": r"sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}|gh[pousr]_[A-Za-z0-9]{36}|hf_[A-Za-z0-9]{34}|-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "e-mail": r"[A-Za-z0-9._%+-]+@(?!(?:exemplo|example|x|mail)\.)[A-Za-z0-9-]+\.(?:com|br|net|org|io)\b",
    "CPF/CNPJ": r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b",
    "telefone": r"\(\d{2}\) ?9\d{4}-?\d{4}|\+55 ?\d{2} ?9\d{4}-?\d{4}",
    "caminho pessoal": r"[A-Z]:[\\/]+Users[\\/]+(?!<|usuario\b)[a-z]{3,}",
    "perfil/id privado": r"linkedin\.com/in/[\w-]+|notion\.(?:so|site)/\S+",
}
# Valores claramente ficticios usados em testes e exemplos.
FICTICIOS = ("98765-4321", "98756-4321", "123.456.789-00", "123.456.789-09", "12.345.678/0001-90")
PROIBIDOS = {
    ".env",
    ".pem",
    ".key",
    ".csv",
    ".xlsx",
    ".xlsm",
    ".docx",
    ".pdf",
    ".jsonl",
    ".opus",
    ".ogg",
    ".m4a",
    ".mp3",
    ".mp4",
    ".wav",
}

# Imagens conferidas a olho: so passam se o conteudo for exatamente este.
IMAGENS_CONFERIDAS = RAIZ / "assets" / "conferidas.sha256"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--termos")
    a = ap.parse_args()
    padroes = {k: re.compile(v, re.I if k == "perfil/id privado" else 0) for k, v in PADROES.items()}
    if a.termos:
        termos = [x.strip() for x in Path(a.termos).read_text(encoding="utf-8").splitlines() if x.strip()]
        if termos:
            padroes["termo privado"] = re.compile(r"\b(?:{})\b".format("|".join(map(re.escape, termos))), re.I)
    achados, total = [], 0
    conferidas = set()
    if IMAGENS_CONFERIDAS.exists():
        conferidas = {x.split()[0] for x in IMAGENS_CONFERIDAS.read_text(encoding="utf-8").splitlines() if x.strip()}
    for f in RAIZ.rglob("*"):
        if (
            not f.is_file()
            or {".git", "__pycache__", ".ruff_cache", "dist"} & set(f.parts)
            or f.resolve() == Path(__file__).resolve()
        ):
            continue
        total += 1
        if f.suffix.lower() in PROIBIDOS or f.name == ".env":
            achados.append(f"{f.relative_to(RAIZ)}: arquivo de dados nao pode ser publicado")
            continue
        try:
            texto = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            if hashlib.sha256(f.read_bytes()).hexdigest() in conferidas:
                continue
            achados.append(f"{f.relative_to(RAIZ)}: arquivo binario, conferir a mao")
            continue
        for n, linha in enumerate(texto.splitlines(), 1):
            for ficticio in FICTICIOS:
                linha = linha.replace(ficticio, "")
            for nome, rx in padroes.items():
                if rx.search(linha):
                    achados.append(f"{f.relative_to(RAIZ)}:{n}: {nome}")
    print(f"{total} arquivos conferidos, {len(achados)} achados")
    for x in achados:
        print(" -", x)
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
