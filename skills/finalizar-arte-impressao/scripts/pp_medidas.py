#!/usr/bin/env python3
"""Mostra as medidas que a arte gerada precisa ter ANTES de gerar: corte, sangria, proporcao e pixels.

Uso: python pp_medidas.py --produto cartao_visita [--ppi 350] [--perfil perfil.json]
     python pp_medidas.py --largura-mm 220 --altura-mm 110
"""

import argparse
import json
import sys
from math import ceil, gcd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pp_common import carregar_perfil, resolver_produto  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--produto")
    ap.add_argument("--largura-mm", type=float)
    ap.add_argument("--altura-mm", type=float)
    ap.add_argument("--ppi", type=float)
    ap.add_argument("--perfil")
    a = ap.parse_args(argv)
    perfil = carregar_perfil(a.perfil)
    p = resolver_produto(perfil, a.produto, a.largura_mm, a.altura_mm)
    s = float(perfil["sangria_mm"])
    w, h = float(p["largura_mm"]), float(p["altura_mm"])
    W, H = w + 2 * s, h + 2 * s
    ppi = a.ppi or max(float(perfil["ppi_minimo"]), 300.0)
    px_w, px_h = ceil(W / 25.4 * ppi), ceil(H / 25.4 * ppi)
    g = gcd(round(W * 10), round(H * 10))
    out = {
        "produto": p["produto"],
        "status_medida": p["status_medida"],
        "corte_mm": [w, h],
        "sangria_mm": s,
        "arte_com_sangria_mm": [W, H],
        "proporcao_com_sangria": f"{round(W * 10) // g}:{round(H * 10) // g} ({W / H:.4f})",
        "ppi": ppi,
        "pixels_minimos": [px_w, px_h],
        "margem_segura_mm": perfil["margem_segura_mm"],
        "instrucao_geracao": (
            f"Gerar a arte COMPLETA em {W:g} x {H:g} mm (proporcao {W / H:.4f}), com o fundo "
            f"estendido {s:g} mm alem do corte em todos os lados, e manter textos e logos a pelo menos "
            f"{perfil['margem_segura_mm']:g} mm do corte. Minimo {px_w} x {px_h} px."
        ),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
