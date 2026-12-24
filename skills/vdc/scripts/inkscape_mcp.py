"""Liga ou desliga o Inkscape MCP sob demanda (so quando o usuario pedir).

Uso:
  python -I inkscape_mcp.py status
  python -I inkscape_mcp.py ligar      # vale a partir da proxima conversa
  python -I inkscape_mcp.py desligar

O plugin NAO sobe o MCP sozinho: servidor de plugin abre uma janela do uv em toda
sessao. Aqui ele e registrado no escopo do usuario so enquanto precisa.
"""

import os
import shutil
import subprocess
import sys

NOME = "inkscape_mcp"
INKSCAPE = os.environ.get("INKSCAPE_BIN", (shutil.which("inkscape") or r"C:\Program Files\Inkscape\bin\inkscape.exe"))
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def claude(*args):
    exe = shutil.which("claude")
    if not exe:
        sys.exit("Comando 'claude' nao encontrado no PATH. Rode o comando na mao.")
    r = subprocess.run(
        [exe, "mcp", *args], capture_output=True, text=True, errors="replace", timeout=120, creationflags=SEM_JANELA
    )
    return r.returncode, (r.stdout + r.stderr).strip()


def main():
    acao = sys.argv[1] if len(sys.argv) > 1 else ""
    sys.stdout.reconfigure(encoding="utf-8")
    if acao == "status":
        codigo, texto = claude("get", NOME)
        print("ligado" if codigo == 0 else "desligado")
        print(texto[:400])
    elif acao == "ligar":
        codigo, texto = claude(
            "add",
            NOME,
            "-s",
            "user",
            "-e",
            f"INKSCAPE_BIN={INKSCAPE}",
            "--",
            "uvx",
            "--from",
            "inkscape-mcp==2.0.0",
            NOME,
        )
        print(texto or "ok")
        print("Ligado. Vale a partir da PROXIMA conversa; avise o usuario." if codigo == 0 else "Falhou ao ligar.")
    elif acao == "desligar":
        codigo, texto = claude("remove", NOME, "-s", "user")
        print(texto or "ok")
        print("Desligado. Avise o usuario." if codigo == 0 else "Falhou ao desligar.")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
