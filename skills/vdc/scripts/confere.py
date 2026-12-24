# /// script
# dependencies = ["pillow"]
# ///
"""Confere uma arte antes da entrega.

Uso: uv run confere.py arte.png [--fundo "#EEE6D9"] [--saida pasta]

Gera confere.png (inteira, recorte redondo, tons de cinza, 110 px e 40 px) e
informa quanto do desenho fica fora do circulo. So precisa do Pillow.
"""

import argparse
import math
import pathlib

from PIL import Image, ImageChops, ImageDraw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("png")
    ap.add_argument("--fundo", help="cor de fundo #RRGGBB (padrao: pixel do canto)")
    ap.add_argument("--saida", default=".")
    a = ap.parse_args()

    img = Image.open(a.png).convert("RGBA")
    base = Image.new("RGBA", img.size, a.fundo or "#FFFFFF")
    img = Image.alpha_composite(base, img).convert("RGB")
    fundo = a.fundo or "#{:02X}{:02X}{:02X}".format(*img.getpixel((0, 0)))

    lado = max(img.size)
    quad = Image.new("RGB", (lado, lado), fundo)
    quad.paste(img, ((lado - img.width) // 2, (lado - img.height) // 2))

    dif = ImageChops.difference(quad, Image.new("RGB", quad.size, fundo))
    desenho = dif.convert("L").point(lambda v: 255 if v > 24 else 0)
    circulo = Image.new("L", quad.size, 0)
    ImageDraw.Draw(circulo).ellipse((0, 0, lado - 1, lado - 1), fill=255)

    total = desenho.histogram()[255]
    if not total:
        raise SystemExit("Nada desenhado: confira o fundo informado.")
    fora = ImageChops.subtract(desenho, circulo).histogram()[255]

    x0, y0, x1, y1 = desenho.getbbox()
    centro = lado / 2
    pontos = desenho.load()
    raio = max(math.hypot(x - centro, y - centro) for y in range(y0, y1) for x in range(x0, x1) if pontos[x, y])
    margens = [round(v / lado * 100, 1) for v in (x0, lado - x1, y0, lado - y1)]

    print(f"fora do circulo: {fora / total * 100:.2f}% do desenho")
    print(f"folga ate a borda do circulo: {(centro - raio) / lado * 100:.1f}% do lado")
    print("margens esq/dir/topo/base (%):", *margens)

    redondo = Image.new("RGB", quad.size, "#808080")
    redondo.paste(quad, (0, 0), circulo)
    g = 480
    folha = Image.new("RGB", (g * 3 + 220, g), "#808080")
    folha.paste(quad.resize((g, g), Image.LANCZOS), (0, 0))
    folha.paste(redondo.resize((g, g), Image.LANCZOS), (g, 0))
    folha.paste(quad.convert("L").resize((g, g), Image.LANCZOS), (g * 2, 0))
    for tam, y in ((110, 40), (40, 200)):
        folha.paste(redondo.resize((tam, tam), Image.LANCZOS), (g * 3 + 55, y))

    destino = pathlib.Path(a.saida)
    destino.mkdir(parents=True, exist_ok=True)
    folha.save(destino / "confere.png")
    print("folha:", (destino / "confere.png").resolve())


if __name__ == "__main__":
    main()
