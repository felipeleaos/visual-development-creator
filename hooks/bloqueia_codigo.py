"""Hook PreToolUse: barra as operacoes do Inkscape MCP que rodam codigo.

Saida 2 = chamada bloqueada; o texto em stderr volta para o Claude.
"""

import json
import os
import sys
import tempfile

PERMITIDO_AO_VIVO = {"ping"}
EXTENSAO_BARRADA = {"run", "run_live"}
CAMPOS_DE_CAMINHO = ("input_path", "output_path", "output_dir", "input_file", "output_file", "input_paths")


def pasta_padrao():
    """D:\\ quando existe; senao, a pasta VDC em Documentos."""
    if os.path.isdir("D:\\"):
        return "D:\\"
    return os.path.join(os.path.expanduser("~"), "Documents", "VDC")


def pastas_liberadas():
    """Pasta padrao e temporaria; troque com VDC_PASTAS (separadas por ;)."""
    extra = (os.environ.get("VDC_PASTAS") or pasta_padrao()).split(";")
    return [os.path.normcase(os.path.realpath(p)) for p in [*extra, tempfile.gettempdir()] if p]


def fora_das_pastas(entrada):
    liberadas = pastas_liberadas()
    for campo in CAMPOS_DE_CAMINHO:
        valor = entrada.get(campo)
        for caminho in valor if isinstance(valor, list) else [valor]:
            if not caminho:
                continue
            texto = str(caminho)
            real = os.path.normcase(os.path.realpath(texto))
            dentro = os.path.isabs(texto) and any(
                real == base or real.startswith(os.path.join(base, "")) for base in liberadas
            )
            if not dentro:
                return texto
    return None


def motivo(ferramenta, operacao):
    if ferramenta.endswith("inkscape_live") and operacao not in PERMITIDO_AO_VIVO:
        return "inkscape_live executa codigo e acoes livres no Inkscape aberto"
    if ferramenta.endswith("inkscape_extension") and operacao in EXTENSAO_BARRADA:
        return "rodar extensao do Inkscape e executar codigo"
    if ferramenta.endswith("inkscape_system") and operacao == "execute_extension":
        return "rodar extensao do Inkscape e executar codigo"
    return None


def main():
    try:
        dados = json.load(sys.stdin)
        ferramenta = dados["tool_name"]
        entrada = dados.get("tool_input", {})
        operacao = str(entrada.get("operation", ""))
        caminho = fora_das_pastas(entrada)
    except (ValueError, KeyError, AttributeError, OSError):
        print("VDC: nao consegui ler a chamada, bloqueada.", file=sys.stderr)
        sys.exit(2)

    razao = motivo(ferramenta, operacao)
    if not razao and caminho:
        razao = f"caminho fora das pastas liberadas (use caminho absoluto em uma pasta liberada, veja VDC_PASTAS): {caminho}"
    if razao:
        print(
            f"VDC bloqueou {ferramenta} ({operacao}): {razao}. Use inkscape_vector, inkscape_file ou edite o SVG.",
            file=sys.stderr,
        )
        sys.exit(2)


if __name__ == "__main__":
    main()
