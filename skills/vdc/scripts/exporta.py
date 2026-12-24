"""Exporta o SVG mestre em SVG, PDF, EPS, PNG e AI, com LEIAME e zip.

Uso: python -I exporta.py arte.svg pasta_nova [--largura 2160]
"""

import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

PADRAO = r"C:\Program Files\Inkscape\bin\inkscape.com"
AVISO = """O arquivo .ai desta pasta e compativel com PDF (copia do PDF).
Ele abre no Illustrator, mas NAO guarda as camadas nem os nomes dos grupos.
Para editar elemento por elemento, use o .svg.
"""


def achar_inkscape():
    caminho = os.environ.get("INKSCAPE_BIN", PADRAO)
    if caminho.lower().endswith("inkscape.exe"):
        caminho = caminho[:-4] + ".com"
    if not pathlib.Path(caminho).is_file():
        caminho = os.environ.get("INKSCAPE_BIN") or shutil.which("inkscape") or caminho
    if not pathlib.Path(caminho).is_file():
        sys.exit(f"Inkscape nao encontrado em {caminho}. Defina INKSCAPE_BIN.")
    return caminho


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("svg", type=pathlib.Path)
    ap.add_argument("pasta", type=pathlib.Path)
    ap.add_argument("--largura", type=int, default=2160)
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    origem = a.svg.resolve()
    pasta = a.pasta.resolve()
    if not origem.is_file():
        sys.exit(f"SVG nao encontrado: {origem}")
    if pasta.exists() and any(pasta.iterdir()):
        sys.exit(f"A pasta {pasta} nao esta vazia; escolha outra.")
    if pathlib.Path(f"{pasta}.zip").exists():
        sys.exit(f"{pasta}.zip ja existe; escolha outra pasta (nunca sobrescrevo).")
    pasta.mkdir(parents=True, exist_ok=True)

    ink = achar_inkscape()
    base = pasta / origem.stem
    saidas = {
        "svg": ["--export-plain-svg"],
        "pdf": [],
        "eps": [],
        "png": [f"--export-width={a.largura}"],
    }
    for ext, extras in saidas.items():
        alvo = f"{base}.{ext}"
        r = subprocess.run(
            [ink, str(origem), f"--export-filename={alvo}", *extras],
            capture_output=True,
            text=True,
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=300,
        )
        arquivo = pathlib.Path(alvo)
        if r.returncode or not arquivo.is_file() or not arquivo.stat().st_size:
            sys.exit(f"Falhou ao exportar {ext}: {r.stderr[-500:]}")

    shutil.copyfile(f"{base}.pdf", f"{base}.ai")
    (pasta / "LEIAME.txt").write_text(AVISO, encoding="utf-8")

    elementos = list(ET.parse(origem).getroot().iter())
    tags = [e.tag.rsplit("}", 1)[-1] for e in elementos]
    for proibido in ("image", "text", "filter"):
        if proibido in tags:
            print(f"AVISO: o SVG mestre tem <{proibido}>.")
    grupos = [e.get("id") for e in elementos if e.tag.endswith("}g") and e.get("id")]
    print("grupos nomeados:", ", ".join(grupos) or "NENHUM")

    zip_final = shutil.make_archive(str(pasta), "zip", pasta)
    print("arquivos:", ", ".join(sorted(p.name for p in pasta.iterdir())))
    print("zip:", zip_final)


if __name__ == "__main__":
    main()
