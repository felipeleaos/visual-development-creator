#!/usr/bin/env python3
"""Gera artes de teste que imitam a saida de uma reconstrucao por geracao de imagem.

Cliente ficticio. Variacoes cobrem os erros que mais geram retrabalho na grafica.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
]

DADOS = {
    "nome": "Ana Luíza Conceição",
    "cargo": "Diretora Comercial",
    "telefone": "(11) 98765-4321",
    "email": "ana.luiza@exemplo.com.br",
    "site": "www.exemplo.com.br",
}


def fonte(bold: bool, px: int):
    for f in (FONTES[1], FONTES[3]) if bold else (FONTES[0], FONTES[2]):
        if Path(f).is_file():
            return ImageFont.truetype(f, px)
    return ImageFont.load_default(px)


def cartao(ppi: float, sangria_mm: float, dados: dict, texto_rente_mm: float | None = None) -> Image.Image:
    W, H = 90 + 2 * sangria_mm, 50 + 2 * sangria_mm
    s = ppi / 25.4  # px por mm
    im = Image.new("RGB", (round(W * s), round(H * s)), (255, 255, 255))
    d = ImageDraw.Draw(im)
    b = sangria_mm
    # Faixa lateral azul sangrando para fora do corte (lado esquerdo e topo/baixo).
    d.rectangle([0, 0, (b + 28) * s, im.height], fill=(18, 46, 92))
    # Logo ficticio: circulo com iniciais.
    cx, cy, r = (b + 14) * s, (b + 25) * s, 9 * s
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(242, 179, 61), width=max(2, round(0.8 * s)))
    d.text((cx, cy), "PE", font=fonte(True, round(7 * s)), fill=(242, 179, 61), anchor="mm")
    x = (b + 34) * s
    d.text((x, (b + 10) * s), dados["nome"], font=fonte(True, round(4.2 * s)), fill=(18, 46, 92))
    d.text((x, (b + 16) * s), dados["cargo"], font=fonte(False, round(3 * s)), fill=(90, 90, 90))
    d.line([x, (b + 22) * s, (b + 84) * s, (b + 22) * s], fill=(242, 179, 61), width=max(1, round(0.3 * s)))
    for i, k in enumerate(("telefone", "email", "site")):
        d.text((x, (b + 27 + i * 5.5) * s), dados[k], font=fonte(False, round(2.8 * s)), fill=(30, 30, 30))
    if texto_rente_mm is not None:
        d.text(
            ((b + 90 - texto_rente_mm) * s, (b + 48.6) * s),
            "CNPJ 12.345.678/0001-90",
            font=fonte(False, round(2.2 * s)),
            fill=(30, 30, 30),
            anchor="rs",
        )
    im.info["dpi"] = (ppi, ppi)
    return im


def main(destino: str):
    out = Path(destino)
    out.mkdir(parents=True, exist_ok=True)
    (out / "dados_cliente.json").write_text(json.dumps(DADOS, ensure_ascii=False, indent=2), encoding="utf-8")
    cartao(350, 3, DADOS).save(out / "A_correta_com_sangria.png", dpi=(350, 350))
    erro = dict(DADOS, telefone="(11) 98756-4321", email="ana.luzia@exemplo.com.br")
    cartao(350, 3, erro).save(out / "B_texto_trocado.png", dpi=(350, 350))
    cartao(350, 0, DADOS).save(out / "C_sem_sangria.png", dpi=(350, 350))
    cartao(120, 3, DADOS).save(out / "D_baixa_resolucao.png", dpi=(120, 120))
    cartao(350, 3, DADOS, texto_rente_mm=0.8).save(out / "E_texto_rente_ao_corte.png", dpi=(350, 350))
    cartao(350, 3, DADOS).resize((1400, 700)).save(out / "F_proporcao_errada.png")
    print(f"Amostras em {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "amostras")
