"""Ponte segura com o Inkscape pela linha de comando: sem MCP e sem janela.

Uso:
  python -I ink.py verifica
  python -I ink.py info   arte.svg
  python -I ink.py render arte.svg prova.png [--largura 1080] [--id elemento]
  python -I ink.py acoes  arte.svg saida.svg "select-by-id:a,b;path-union"

Caminhos: absolutos, na pasta padrao ou na temporaria (VDC_PASTAS troca a padrao).
O arquivo de saida nunca sobrescreve um existente.
"""

import argparse
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

PADRAO = r"C:\Program Files\Inkscape\bin\inkscape.com"
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ACAO_OK = re.compile(r"^[a-z0-9-]+(:[^;]*)?$")
ACAO_BARRADA = ("extension", "file-open", "file-new", "export-", "action-")


def achar_inkscape():
    caminho = os.environ.get("INKSCAPE_BIN", PADRAO)
    if caminho.lower().endswith("inkscape.exe"):
        caminho = caminho[:-4] + ".com"
    if not pathlib.Path(caminho).is_file():
        caminho = os.environ.get("INKSCAPE_BIN") or shutil.which("inkscape") or caminho
    if not pathlib.Path(caminho).is_file():
        sys.exit(f"Inkscape nao encontrado em {caminho}. Defina INKSCAPE_BIN.")
    return caminho


def pasta_padrao():
    """D:\\ quando existe; senao, a pasta VDC em Documentos."""
    if os.path.isdir("D:\\"):
        return "D:\\"
    return os.path.join(os.path.expanduser("~"), "Documents", "VDC")


def pastas_liberadas():
    extra = (os.environ.get("VDC_PASTAS") or pasta_padrao()).split(";")
    return [os.path.normcase(os.path.realpath(p)) for p in [*extra, tempfile.gettempdir()] if p]


def checar_caminho(texto):
    real = os.path.normcase(os.path.realpath(texto))
    dentro = os.path.isabs(texto) and any(
        real == base or real.startswith(os.path.join(base, "")) for base in pastas_liberadas()
    )
    if not dentro:
        sys.exit(
            f"Caminho fora das pastas liberadas (use caminho absoluto em uma pasta liberada, veja VDC_PASTAS): {texto}"
        )
    return pathlib.Path(real)


def rodar(args, timeout=300):
    r = subprocess.run(
        [achar_inkscape(), *args],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout,
        creationflags=SEM_JANELA,
    )
    return r.returncode, r.stdout, r.stderr


def saida_nova(texto):
    destino = checar_caminho(texto)
    if destino.exists():
        sys.exit(f"{destino} ja existe; escolha outro nome (nunca sobrescrevo).")
    destino.parent.mkdir(parents=True, exist_ok=True)
    return destino


def cmd_verifica(_a):
    print("inkscape:", achar_inkscape())
    codigo, out, _ = rodar(["--version"], 60)
    print("versao:", out.strip() or f"erro {codigo}")
    print("python:", sys.version.split()[0])
    try:
        import PIL

        print("pillow:", PIL.__version__, "(confere.py roda com python)")
    except ImportError:
        print("pillow: ausente (rode confere.py com: uv run confere.py ...)")
    print("uv:", "ok" if shutil.which("uv") else "ausente")
    print("illustrator: opcional, nao verificado")


def cmd_info(a):
    origem = checar_caminho(a.svg)
    codigo, out, err = rodar(["--query-all", str(origem)], 120)
    if codigo:
        sys.exit(err[-500:])
    linhas = out.strip().splitlines()
    print(f"{len(linhas)} objetos (id, x, y, largura, altura):")
    print("\n".join(linhas[:200]))
    if len(linhas) > 200:
        print(f"... e mais {len(linhas) - 200}; use render --id para ver um elemento.")


def cmd_render(a):
    origem = checar_caminho(a.svg)
    destino = saida_nova(a.png)
    args = [str(origem), f"--export-filename={destino}", f"--export-width={a.largura}", "--export-background-opacity=0"]
    if a.id:
        args += [f"--export-id={a.id}", "--export-id-only"]
    codigo, _, err = rodar(args)
    if codigo or not destino.is_file():
        sys.exit(f"Falhou: {err[-500:]}")
    print("png:", destino)


def cmd_acoes(a):
    origem = checar_caminho(a.svg)
    destino = saida_nova(a.saida)
    for passo in filter(None, (p.strip() for p in a.acoes.split(";"))):
        if not ACAO_OK.match(passo) or passo.startswith(ACAO_BARRADA):
            sys.exit(f"Acao nao permitida: {passo}")
    if ";" in str(destino):
        sys.exit("O nome do arquivo de saida nao pode ter ponto e virgula.")
    lista = a.acoes.strip().rstrip(";")
    lista += f";export-filename:{destino};export-plain-svg;export-do"
    codigo, _, err = rodar([str(origem), f"--actions={lista}"])
    if codigo or not destino.is_file():
        sys.exit(f"Falhou: {err[-500:]}")
    print("svg:", destino)
    print("Lembrete: booleanas podem perder a cor; reaplique o preenchimento e olhe o render.")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verifica").set_defaults(f=cmd_verifica)
    p = sub.add_parser("info")
    p.add_argument("svg")
    p.set_defaults(f=cmd_info)
    p = sub.add_parser("render")
    p.add_argument("svg")
    p.add_argument("png")
    p.add_argument("--largura", type=int, default=1080)
    p.add_argument("--id")
    p.set_defaults(f=cmd_render)
    p = sub.add_parser("acoes")
    p.add_argument("svg")
    p.add_argument("saida")
    p.add_argument("acoes")
    p.set_defaults(f=cmd_acoes)
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    a.f(a)


if __name__ == "__main__":
    main()
