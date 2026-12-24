#!/usr/bin/env python3
"""Finaliza uma arte aprovada (PNG/JPG/TIFF gerada inteira) em PDF de impressao.

O que faz, sem tocar no conteudo da arte dentro do corte:
  * confere se a imagem ja traz sangria (pela proporcao) ou sintetiza a sangria espelhando a borda;
  * mede a resolucao efetiva no tamanho final;
  * converte para CMYK com o perfil ICC da grafica (se configurado) e mede a carga de tinta (TAC);
  * monta o PDF com MediaBox, BleedBox, TrimBox, marcas de corte e OutputIntent;
  * gera a prova de conferencia (PNG) com corte, sangria, margem segura e alertas;
  * prova a fidelidade: extrai a imagem do PDF e compara pixel a pixel com a arte de entrada.

Uso:
  python pp_finalizar.py ARTE.png --produto cartao_visita --saida pasta_saida [--perfil perfil.json]
         [--largura-mm 90 --altura-mm 50] [--sangria-mm 3] [--se-sem-sangria espelhar|recusar]
         [--icc caminho.icc] [--rgb] [--nome base]
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageDraw, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pp_common import Relatorio, carregar_perfil, codigo_saida, mm2pt, resolver_produto  # noqa: E402

Image.MAX_IMAGE_PIXELS = 400_000_000
INTENCOES = {
    "perceptual": ImageCms.Intent.PERCEPTUAL,
    "relativa": ImageCms.Intent.RELATIVE_COLORIMETRIC,
    "saturacao": ImageCms.Intent.SATURATION,
    "absoluta": ImageCms.Intent.ABSOLUTE_COLORIMETRIC,
}


# ---------------------------------------------------------------- imagem
def abrir_arte(caminho: Path, rel: Relatorio) -> Image.Image:
    if not caminho.is_file():
        raise SystemExit(f"Arquivo nao encontrado: {caminho}")
    if caminho.suffix.lower() in (".pdf", ".ai", ".eps", ".svg"):
        raise SystemExit(
            "finalizar recebe a arte em imagem (PNG, JPG, TIFF, WEBP). Para PDF use 'pp preflight'; "
            "para vetor (SVG/AI/EPS) veja docs/vectorcraft-receita.md."
        )
    try:
        im = Image.open(caminho)
        im.load()
    except Exception as e:
        raise SystemExit(f"Nao consegui abrir a imagem {caminho.name}: {e}") from e
    icc_src = im.info.get("icc_profile")
    if getattr(im, "n_frames", 1) > 1:
        rel.add("varias_paginas", "ALERTA", f"O arquivo tem {im.n_frames} paginas/quadros; so o primeiro foi usado.")
    try:
        orient = int(im.getexif().get(0x0112, 1) or 1)
    except Exception:
        orient = 1
    if orient != 1:
        im = ImageOps.exif_transpose(im)
        rel.add(
            "orientacao_exif",
            "INFO",
            "A imagem tinha rotacao EXIF; foi aplicada para ficar como aparece no visualizador.",
        )
    rel.dados["entrada"] = {
        "arquivo": str(caminho),
        "modo": im.mode,
        "px": list(im.size),
        "sha256": hashlib.sha256(caminho.read_bytes()).hexdigest(),
    }
    if im.mode in ("I;16", "I;16B", "I;16L", "I", "F"):
        a = np.asarray(im, dtype=np.float64)
        topo = 65535.0 if a.max() > 255 else 255.0
        im = Image.fromarray(np.clip(a / topo * 255.0, 0, 255).astype(np.uint8), "L")
        rel.add("profundidade", "INFO", "Imagem de 16 bits convertida para 8 bits por canal.")
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        alpha = np.asarray(im.convert("RGBA"))[..., 3]
        if alpha.min() < 255:
            rel.add(
                "transparencia",
                "ALERTA",
                f"A arte tem transparencia ({(alpha < 255).mean():.1%} dos pixels). Foi achatada sobre branco.",
            )
        fundo = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(fundo, im.convert("RGBA"))
    if im.mode == "CMYK":
        rel.add("modo_entrada", "INFO", "Entrada ja em CMYK: mantida como esta, sem nova conversao.")
        return im
    if im.mode != "RGB":
        im = im.convert("RGB")
    if icc_src:
        im.info["icc_profile"] = icc_src  # convert() e exif_transpose podem perder o perfil
    return im


def descricao_perfil(icc_bytes: bytes | None) -> str:
    if not icc_bytes:
        return ""
    try:
        return ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(icc_bytes))).strip()
    except Exception:
        return "?"


def para_srgb(im: Image.Image, rel: Relatorio) -> Image.Image:
    """Arte com perfil RGB que nao e sRGB (Display P3, Adobe RGB...) vai para sRGB antes de virar PDF RGB."""
    desc = descricao_perfil(im.info.get("icc_profile"))
    if not desc or "srgb" in desc.lower().replace(" ", ""):
        return im
    try:
        out = ImageCms.profileToProfile(
            im,
            ImageCms.ImageCmsProfile(io.BytesIO(im.info["icc_profile"])),
            ImageCms.createProfile("sRGB"),
            outputMode="RGB",
        )
        rel.add(
            "perfil_origem", "INFO", f"Arte com perfil '{desc}' convertida para sRGB (o PDF RGB nao guarda perfil)."
        )
        return out
    except Exception as e:
        rel.add("perfil_origem", "ALERTA", f"Perfil embutido '{desc}' nao pode ser lido ({e}); usado como sRGB.")
        return im


def detectar_sangria(px_w: int, px_h: int, trim_w: float, trim_h: float, sangria: float, tol: float):
    """Retorna 'com', 'sem' ou None pela proporcao da imagem."""
    r = px_w / px_h
    r_com = (trim_w + 2 * sangria) / (trim_h + 2 * sangria)
    r_sem = trim_w / trim_h
    d_com, d_sem = abs(r / r_com - 1), abs(r / r_sem - 1)
    if min(d_com, d_sem) > tol:
        return None, d_com, d_sem
    return ("com" if d_com <= d_sem else "sem"), d_com, d_sem


def espelhar_borda(im: Image.Image, pad_x: int, pad_y: int) -> Image.Image:
    a = np.asarray(im)
    a = np.pad(a, ((pad_y, pad_y), (pad_x, pad_x), (0, 0)), mode="symmetric")
    return Image.fromarray(a, im.mode)


FLAG_BPC = getattr(getattr(ImageCms, "Flags", None), "BLACKPOINTCOMPENSATION", 0x2000)


def converter_cmyk(im: Image.Image, icc: Path, intencao: str, rel: Relatorio) -> Image.Image:
    origem = None
    if im.info.get("icc_profile"):
        try:
            origem = ImageCms.ImageCmsProfile(io.BytesIO(im.info["icc_profile"]))
            rel.add(
                "perfil_origem",
                "INFO",
                f"Perfil de origem embutido usado: '{descricao_perfil(im.info['icc_profile'])}'.",
            )
        except Exception:
            origem = None
    if origem is None:
        origem = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
        rel.add("perfil_origem", "INFO", "Arte sem perfil ICC embutido: tratada como sRGB.")
    try:
        destino = ImageCms.ImageCmsProfile(str(icc))
    except Exception as e:
        raise SystemExit(f"Perfil ICC invalido ({icc}): {e}") from e
    try:
        out = ImageCms.profileToProfile(
            im, origem, destino, renderingIntent=INTENCOES[intencao], outputMode="CMYK", flags=FLAG_BPC
        )
    except Exception as e:
        raise SystemExit(f"Falha na conversao CMYK com {icc}: {e}. O perfil precisa ser CMYK de saida.") from e
    nome = ImageCms.getProfileDescription(destino).strip()
    rel.dados["cmyk"] = {"icc": str(icc), "descricao": nome, "intencao": intencao, "bpc": True}
    rel.add(
        "conversao_cmyk",
        "OK",
        f"Convertida para CMYK com o perfil '{nome}' (intencao {intencao}, compensacao de ponto preto).",
    )
    return out, origem, destino


def aplicar_preto_puro(rgb: Image.Image, cmyk: Image.Image, origem, destino, ppi: float, rel: Relatorio) -> Image.Image:
    """Texto, fios e detalhes neutros (preto e cinza) passam a sair so no K.

    A conversao ICC transforma preto RGB em preto de 4 cores (ex.: C75 M68 Y67 K90): em texto pequeno isso causa
    halo e risco de fora de registro. Areas neutras grandes e escuras (fundos pretos) ficam com o preto rico do ICC.
    O valor de K reproduz a mesma luminosidade (L*) do cinza original, medida nos proprios perfis.
    """
    from scipy import ndimage

    lab = ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB"))
    k_strip = Image.frombytes("CMYK", (256, 1), bytes(b for k in range(256) for b in (0, 0, 0, k)))
    L_k = np.asarray(ImageCms.applyTransform(k_strip, ImageCms.buildTransform(destino, lab, "CMYK", "LAB")))[
        0, :, 0
    ].astype(float)
    g_strip = Image.frombytes("RGB", (256, 1), bytes(b for g in range(256) for b in (g, g, g)))
    L_g = np.asarray(ImageCms.applyTransform(g_strip, ImageCms.buildTransform(origem, lab, "RGB", "LAB")))[
        0, :, 0
    ].astype(float)
    ordem = np.argsort(L_k)
    lut = np.clip(np.round(np.interp(L_g, L_k[ordem], np.arange(256)[ordem])), 0, 255).astype(np.uint8)

    a = np.asarray(rgb, dtype=np.int16)
    croma = a.max(axis=2) - a.min(axis=2)
    cinza = np.round(a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722).astype(np.uint8)
    neutro = (croma <= 8) & (cinza < 250)
    if not neutro.any():
        return cmyk
    # Areas neutras escuras e solidas (> ~1,5 mm de espessura) mantem o preto rico: medido em resolucao reduzida.
    escuro = neutro & (cinza < 90)
    fator = max(1, int(round(ppi / 100)))
    peq = escuro[::fator, ::fator]
    raio = max(1, int(round(0.75 / 25.4 * (ppi / fator))))
    solido_peq = ndimage.binary_opening(peq, structure=np.ones((2 * raio + 1, 2 * raio + 1), bool))
    solido_peq = ndimage.binary_dilation(solido_peq, iterations=2)
    solido = np.repeat(np.repeat(solido_peq, fator, axis=0), fator, axis=1)[: neutro.shape[0], : neutro.shape[1]]
    alvo = neutro & ~solido
    c = np.asarray(cmyk).copy()
    c[alvo, 0:3] = 0
    c[alvo, 3] = lut[cinza[alvo]]
    escuros_alvo = int((alvo & (cinza < 90)).sum())
    rel.dados["preto_puro"] = {
        "pixels_neutros_so_k": int(alvo.sum()),
        "pixels_escuros_so_k": escuros_alvo,
        "pixels_preto_rico_mantidos": int((neutro & solido).sum()),
    }
    rel.add(
        "preto_puro",
        "OK",
        f"Pretos e cinzas neutros de texto e fios convertidos para sair so no K "
        f"({escuros_alvo} px escuros). Fundos pretos grandes mantem o preto rico.",
    )
    return Image.fromarray(c, "CMYK")


def medir_tac(cmyk: Image.Image, limite: float, rel: Relatorio):
    a = np.asarray(cmyk, dtype=np.uint16).sum(axis=2) * (100.0 / 255.0)
    mx, p999 = float(a.max()), float(np.percentile(a, 99.9))
    acima = float((a > limite + 0.5).mean())
    rel.dados["tac"] = {"maximo": round(mx, 1), "p99_9": round(p999, 1), "fracao_acima": acima, "limite": limite}
    if acima > 0.001:
        rel.add(
            "tac",
            "ALERTA",
            f"Carga de tinta acima de {limite:.0f}% em {acima:.2%} da area (max {mx:.0f}%). "
            "Pode borrar ou demorar a secar; revisar com a grafica.",
        )
    else:
        rel.add("tac", "OK", f"Carga maxima de tinta {mx:.0f}% (limite {limite:.0f}%).")


def analisar_margem(trim_rgb: Image.Image, trim_w: float, trim_h: float, margem: float, rel: Relatorio):
    """Procura elementos com bordas fortes (texto, fios, logos) entre o corte e a margem segura.

    Heuristica: so aponta onde olhar. Fundo com textura forte tambem dispara.
    """
    escala = 10.0  # px por mm (aprox. 254 ppi) para a analise
    w, h = max(1, round(trim_w * escala)), max(1, round(trim_h * escala))
    g = np.asarray(trim_rgb.convert("L").resize((w, h), Image.Resampling.BOX), dtype=np.float32)
    gx = np.zeros_like(g)
    gy = np.zeros_like(g)
    gx[:, 1:-1] = g[:, 2:] - g[:, :-2]
    gy[1:-1, :] = g[2:, :] - g[:-2, :]
    from scipy import ndimage

    borda = np.hypot(gx, gy) > 60
    m = max(1, round(margem * escala))
    zona = np.zeros_like(borda)
    zona[:m, :] = zona[-m:, :] = True
    zona[:, :m] = zona[:, -m:] = True
    # Une tracos de uma mesma letra/palavra (~0,6 mm) em um componente.
    juntos = ndimage.binary_dilation(borda, iterations=3)
    rot, n = ndimage.label(juntos)
    # Componentes que encostam no corte sao fundo sangrado (faixas, fotos, fios que vazam): ignorados.
    anel = np.zeros_like(borda)
    c = max(1, round(0.3 * escala))
    anel[:c, :] = anel[-c:, :] = True
    anel[:, :c] = anel[:, -c:] = True
    sangrados = set(np.unique(rot[anel & juntos]).tolist())
    alertas = []
    for i, sl in enumerate(ndimage.find_objects(rot), start=1):
        if sl is None or i in sangrados:
            continue
        comp = (rot[sl] == i) & borda[sl]
        if not (comp & zona[sl]).any():
            continue
        ys, xs = np.nonzero(comp)  # caixa das bordas reais, sem a dilatacao
        y0, y1 = sl[0].start + ys.min(), sl[0].start + ys.max() + 1
        x0, x1 = sl[1].start + xs.min(), sl[1].start + xs.max() + 1
        alertas.append((x0 / escala, y0 / escala, (x1 - x0) / escala, (y1 - y0) / escala))
    if n > 0 and len(sangrados) and alertas == []:
        rel.dados["margem_segura_ignorados"] = len(sangrados - {0})
    rel.dados["margem_segura"] = {"mm": margem, "celulas_alerta": len(alertas)}
    if alertas:
        perto = min(min(x, y, trim_w - (x + w), trim_h - (y + h)) for x, y, w, h in alertas)
        rel.add(
            "margem_segura",
            "ALERTA",
            f"{len(alertas)} elemento(s) (texto, logo ou fio) invadem a margem segura de {margem:g} mm; "
            f"o mais proximo fica a {max(perto, 0):.1f} mm do corte. Ver destaque magenta na prova.",
        )
    else:
        rel.add("margem_segura", "OK", f"Nenhum detalhe forte dentro da margem segura de {margem} mm.")
    return alertas


# ---------------------------------------------------------------- PDF
def montar_pdf(
    destino: Path,
    im: Image.Image,
    trim_w: float,
    trim_h: float,
    sangria: float,
    img_w_mm: float,
    img_h_mm: float,
    marcas: dict,
    titulo: str,
):
    from reportlab import rl_config
    from reportlab.lib.colors import CMYKColor

    rl_config.useA85 = 0  # binario puro: arquivo ~25% menor
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    extra = marcas["area_extra_mm"]
    pag_w, pag_h = trim_w + 2 * (sangria + extra), trim_h + 2 * (sangria + extra)
    c = canvas.Canvas(str(destino), pagesize=(mm2pt(pag_w), mm2pt(pag_h)), pageCompression=1)
    c.setTitle(titulo)
    c.setAuthor("arte-para-grafica")
    ox, oy = sangria + extra, sangria + extra  # canto inferior esquerdo do corte
    c.setTrimBox((mm2pt(ox), mm2pt(oy), mm2pt(ox + trim_w), mm2pt(oy + trim_h)))
    c.setBleedBox(
        (mm2pt(ox - sangria), mm2pt(oy - sangria), mm2pt(ox + trim_w + sangria), mm2pt(oy + trim_h + sangria))
    )
    c.setArtBox((mm2pt(ox), mm2pt(oy), mm2pt(ox + trim_w), mm2pt(oy + trim_h)))
    ix = ox + trim_w / 2 - img_w_mm / 2
    iy = oy + trim_h / 2 - img_h_mm / 2
    c.saveState()  # a arte nunca passa da BleedBox (nao invade a area das marcas)
    caixa = c.beginPath()
    caixa.rect(mm2pt(ox - sangria), mm2pt(oy - sangria), mm2pt(trim_w + 2 * sangria), mm2pt(trim_h + 2 * sangria))
    c.clipPath(caixa, stroke=0, fill=0)
    c.drawImage(ImageReader(im), mm2pt(ix), mm2pt(iy), mm2pt(img_w_mm), mm2pt(img_h_mm))
    c.restoreState()
    # Marcas de corte em registro (100/100/100/100), fora da sangria.
    c.setStrokeColor(CMYKColor(1, 1, 1, 1))
    c.setLineWidth(marcas["espessura_pt"])
    off, comp = sangria + marcas["offset_mm"], marcas["comprimento_mm"]  # comeca fora da sangria
    for x in (ox, ox + trim_w):
        for y in (oy, oy + trim_h):
            sx = -1 if x == ox else 1
            sy = -1 if y == oy else 1
            c.line(mm2pt(x + sx * off), mm2pt(y), mm2pt(x + sx * (off + comp)), mm2pt(y))
            c.line(mm2pt(x), mm2pt(y + sy * off), mm2pt(x), mm2pt(y + sy * (off + comp)))
    c.showPage()
    c.save()
    return (ox, oy, pag_w, pag_h)


def anexar_output_intent(pdf: Path, icc: Path, descricao: str):
    """Grava /OutputIntents com o perfil CMYK embutido (estilo PDF/X). Nao declara conformidade PDF/X."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import (
        ArrayObject,
        DecodedStreamObject,
        DictionaryObject,
        NameObject,
        NumberObject,
        TextStringObject,
    )

    # Le tudo para a memoria: no Windows, um arquivo aberto nao pode ser substituido.
    r = PdfReader(io.BytesIO(pdf.read_bytes()))
    w = PdfWriter(clone_from=r)
    adicionar = getattr(w, "add_object", None) or w._add_object
    raiz = getattr(w, "root_object", None) or w._root_object
    perfil = DecodedStreamObject()
    perfil.set_data(icc.read_bytes())
    perfil[NameObject("/N")] = NumberObject(4)
    oi = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/OutputIntent"),
            NameObject("/S"): NameObject("/GTS_PDFX"),
            NameObject("/OutputConditionIdentifier"): TextStringObject(descricao),
            NameObject("/Info"): TextStringObject(descricao),
            NameObject("/DestOutputProfile"): adicionar(perfil),
        }
    )
    raiz[NameObject("/OutputIntents")] = ArrayObject([adicionar(oi)])
    buf = io.BytesIO()
    w.write(buf)
    pdf.write_bytes(buf.getvalue())


def provar_fidelidade(pdf: Path, referencia: Image.Image, rel: Relatorio, convertida: bool = False):
    """Extrai a imagem embutida no PDF e compara pixel a pixel com o que foi enviado."""
    from pypdf import PdfReader

    try:
        pg = PdfReader(io.BytesIO(pdf.read_bytes())).pages[0]
        imgs = list(pg.images)
        if len(imgs) != 1:
            rel.add("fidelidade", "ALERTA", f"Esperava 1 imagem no PDF, achou {len(imgs)}.")
            return
        filtro = "?"
        ref = getattr(imgs[0], "indirect_reference", None)
        if ref is not None:
            filtro = str(ref.get_object().get("/Filter"))
        emb = imgs[0].image
    except Exception as e:
        rel.add("fidelidade", "ALERTA", f"Nao consegui extrair a imagem do PDF para comparar ({e}).")
        return
    a = np.asarray(emb.convert(referencia.mode), dtype=np.int16)
    b = np.asarray(referencia, dtype=np.int16)
    if a.shape != b.shape:
        rel.add("fidelidade", "FALHA", f"Imagem do PDF {a.shape} difere da arte {b.shape}.")
        return
    dif = int(np.abs(a - b).max())
    rel.dados["fidelidade"] = {"filtro": filtro, "diferenca_maxima": dif, "px": list(referencia.size)}
    if dif == 0:
        alvo = (
            "a arte apos a conversao de cor (so cor; nenhum elemento mudou de lugar ou forma)"
            if convertida
            else "a arte enviada"
        )
        rel.add("fidelidade", "OK", f"Imagem no PDF identica, pixel a pixel, {alvo} (compressao sem perda {filtro}).")
    else:
        rel.add("fidelidade", "FALHA", f"Imagem no PDF difere da arte (diferenca maxima {dif}).")


# ---------------------------------------------------------------- prova
def gerar_prova(
    destino: Path,
    im_rgb: Image.Image,
    img_w_mm: float,
    img_h_mm: float,
    trim_w: float,
    trim_h: float,
    sangria: float,
    margem: float,
    alertas: list,
    largura_px: int = 1600,
):
    s = largura_px / img_w_mm  # px por mm na prova
    prova = im_rgb.resize((largura_px, max(1, round(img_h_mm * s))), Image.Resampling.LANCZOS).convert("RGB")
    d = ImageDraw.Draw(prova, "RGBA")
    bx, by = (img_w_mm - trim_w) / 2, (img_h_mm - trim_h) / 2  # sangria real na imagem

    def ret(x0, y0, x1, y1, cor, w=2):
        d.rectangle([x0 * s, y0 * s, x1 * s, y1 * s], outline=cor, width=w)

    # Area de sangria escurecida para mostrar o que sera cortado.
    sh = (0, 0, 0, 90)
    d.rectangle([0, 0, prova.width, by * s], fill=sh)
    d.rectangle([0, (by + trim_h) * s, prova.width, prova.height], fill=sh)
    d.rectangle([0, by * s, bx * s, (by + trim_h) * s], fill=sh)
    d.rectangle([(bx + trim_w) * s, by * s, prova.width, (by + trim_h) * s], fill=sh)
    for x, y, w, h in alertas:
        d.rectangle([(bx + x) * s, (by + y) * s, (bx + x + w) * s, (by + y + h) * s], fill=(255, 0, 200, 110))
    ret(bx, by, bx + trim_w, by + trim_h, (0, 200, 255, 255), 3)  # corte
    ret(bx + margem, by + margem, bx + trim_w - margem, by + trim_h - margem, (0, 220, 90, 255), 2)  # seguranca
    ret(0, 0, img_w_mm - 0.01, img_h_mm - 0.01, (255, 60, 60, 255), 2)  # sangria
    legenda = f"Azul: corte {trim_w:g}x{trim_h:g} mm | Verde: margem segura {margem:g} mm | Vermelho: sangria | Magenta: conferir"
    faixa = Image.new("RGB", (prova.width, 34), (250, 250, 250))
    ImageDraw.Draw(faixa).text((10, 10), legenda, fill=(20, 20, 20))
    final = Image.new("RGB", (prova.width, prova.height + faixa.height), (255, 255, 255))
    final.paste(prova, (0, 0))
    final.paste(faixa, (0, prova.height))
    final.save(destino, optimize=True)


# ---------------------------------------------------------------- principal
def finalizar(args) -> Relatorio:
    perfil = carregar_perfil(args.perfil)
    prod = resolver_produto(perfil, args.produto, args.largura_mm, args.altura_mm)
    trim_w, trim_h = float(prod["largura_mm"]), float(prod["altura_mm"])
    sangria = float(args.sangria_mm if args.sangria_mm is not None else perfil["sangria_mm"])
    margem = float(args.margem_mm if args.margem_mm is not None else perfil["margem_segura_mm"])
    entrada = Path(args.arte)
    saida = Path(args.saida)
    saida.mkdir(parents=True, exist_ok=True)
    nome = args.nome or entrada.stem
    rel = Relatorio(f"Finalizacao de arte: {nome}")
    rel.dados.update({"perfil": perfil["_arquivo"], "produto": prod, "sangria_mm": sangria, "margem_mm": margem})
    if prod.get("status_medida") == "assumido":
        rel.add(
            "medida_produto",
            "ALERTA",
            f"Medida {trim_w:g}x{trim_h:g} mm vem do perfil com status 'assumido'. Confirmar o gabarito da grafica.",
        )
    else:
        rel.add("medida_produto", "INFO", f"Medida final {trim_w:g}x{trim_h:g} mm ({prod.get('status_medida')}).")

    im = abrir_arte(entrada, rel)
    px_w, px_h = im.size
    tol = perfil["tolerancia_proporcao"]
    tipo, d_com, d_sem = detectar_sangria(px_w, px_h, trim_w, trim_h, sangria, tol)
    if tipo is None and abs(trim_w - trim_h) > 0.01:
        # Peca na outra orientacao (cartao vertical, timbrado deitado): mesma medida, girada.
        tipo_g, dc_g, ds_g = detectar_sangria(px_w, px_h, trim_h, trim_w, sangria, tol)
        if tipo_g is not None:
            trim_w, trim_h = trim_h, trim_w
            tipo, d_com, d_sem = tipo_g, dc_g, ds_g
            rel.add("orientacao", "INFO", f"Arte na outra orientacao: usada a medida {trim_w:g}x{trim_h:g} mm.")
            rel.dados["produto"]["orientacao"] = "girada"
    if args.arte_tem_sangria in ("sim", "nao"):
        tipo = "com" if args.arte_tem_sangria == "sim" else "sem"
    if tipo is None:
        W, H = trim_w + 2 * sangria, trim_h + 2 * sangria
        if px_w / px_h > W / H:
            alvo = f"{px_w} x {round(px_w * H / W)} px (falta altura)"
        else:
            alvo = f"{round(px_h * W / H)} x {px_h} px (falta largura)"
        rel.add(
            "proporcao",
            "FALHA",
            f"Proporcao da imagem ({px_w}x{px_h}) nao corresponde a {trim_w:g}x{trim_h:g} mm, nem com sangria "
            f"({W:g}x{H:g} mm). Diferenca {d_sem:.1%} / {d_com:.1%}. Para manter esta largura/altura, a arte "
            f"completa com sangria precisaria ter {alvo}. Gere de novo nessa proporcao (ou estenda so o fundo "
            "por geracao); o script nao estica nem corta a arte do cliente.",
        )
        rel.salvar(saida / f"{nome}_relatorio")
        return rel

    if tipo == "com":
        ppi = px_w / ((trim_w + 2 * sangria) / 25.4)
        img_w_mm, img_h_mm = trim_w + 2 * sangria, trim_h + 2 * sangria
        rel.add("sangria", "OK", f"A arte ja traz sangria de {sangria:g} mm (proporcao confere, desvio {d_com:.2%}).")
    else:
        if args.se_sem_sangria == "recusar":
            rel.add(
                "sangria", "FALHA", "A arte esta no tamanho de corte, sem sangria. Gere de novo com a area de sangria."
            )
            rel.salvar(saida / f"{nome}_relatorio")
            return rel
        ppi = px_w / (trim_w / 25.4)
        pad = int(np.ceil(sangria / 25.4 * ppi))
        im = espelhar_borda(im, pad, pad)
        img_w_mm, img_h_mm = im.size[0] / ppi * 25.4, im.size[1] / ppi * 25.4
        rel.add(
            "sangria",
            "ALERTA",
            f"A arte veio sem sangria: {pad}px ({pad / ppi * 25.4:.2f} mm) por lado foram criados espelhando a borda. "
            "Nada dentro do corte mudou, mas confira na prova se a borda espelhada ficou aceitavel (molduras e fios rentes ao corte nao ficam).",
        )
    rel.dados["ppi_efetivo"] = round(ppi, 1)
    if ppi >= perfil["ppi_minimo"] * 0.995:  # tolera arredondamento de pixel
        rel.add("resolucao", "OK", f"Resolucao efetiva {ppi:.0f} ppi no tamanho final (minimo {perfil['ppi_minimo']}).")
    elif ppi >= perfil["ppi_critico"]:
        rel.add(
            "resolucao",
            "ALERTA",
            f"Resolucao efetiva {ppi:.0f} ppi, abaixo de {perfil['ppi_minimo']}. Texto pequeno pode serrilhar.",
        )
    else:
        rel.add(
            "resolucao",
            "FALHA",
            f"Resolucao efetiva {ppi:.0f} ppi, abaixo do critico ({perfil['ppi_critico']}). Gere a arte em resolucao maior.",
        )

    # Margem segura: analisada na regiao de corte.
    bx = round((img_w_mm - trim_w) / 2 / 25.4 * ppi)
    by = round((img_h_mm - trim_h) / 2 / 25.4 * ppi)
    trim_px = im.crop((bx, by, im.size[0] - bx, im.size[1] - by))
    im_rgb = im if im.mode == "RGB" else im.convert("RGB")
    alertas = analisar_margem(trim_px if trim_px.mode == "RGB" else trim_px.convert("RGB"), trim_w, trim_h, margem, rel)

    # Cor
    cor = perfil.get("cor") or {}
    icc = args.icc
    if not icc and cor.get("icc_cmyk"):
        icc = cor["icc_cmyk"]
        if not Path(icc).is_absolute():  # relativo a pasta do perfil: funciona igual no PC e na nuvem
            icc = str(Path(perfil["_arquivo"]).parent / icc)
    final_im, icc_path, icc_desc = im, None, None
    if im.mode == "CMYK":
        final_im = im
        rel.add("cor", "INFO", "Arte ja em CMYK: sem conversao e sem OutputIntent (perfil de origem desconhecido).")
    elif args.rgb:
        final_im = para_srgb(im, rel)
        rel.add("cor", "INFO", "Mantida em RGB por pedido (--rgb).")
    elif icc:
        icc_path = Path(icc)
        if not icc_path.is_file():
            rel.add("cor", "FALHA", f"Perfil ICC nao encontrado: {icc_path}")
            final_im, icc_path = para_srgb(im, rel), None
        else:
            final_im, origem, destino = converter_cmyk(im, icc_path, cor.get("intencao", "relativa"), rel)
            icc_desc = rel.dados["cmyk"]["descricao"]
            if args.preto_icc:
                rel.add("preto_puro", "INFO", "Preto puro desligado (--preto-icc): pretos seguem a conversao do ICC.")
            else:
                final_im = aplicar_preto_puro(im, final_im, origem, destino, ppi, rel)
            medir_tac(final_im, float(cor.get("tac_maximo", 330)), rel)
    else:
        final_im = para_srgb(im, rel)
        rel.add(
            "cor",
            "ALERTA",
            "Sem perfil CMYK da grafica configurado: PDF saiu em RGB. Configure cor.icc_cmyk no perfil ou use --icc.",
        )

    pdf = saida / f"{nome}_impressao.pdf"
    try:
        montar_pdf(pdf, final_im, trim_w, trim_h, sangria, img_w_mm, img_h_mm, perfil["marcas"], nome)
        if icc_path and icc_desc:
            anexar_output_intent(pdf, icc_path, icc_desc)
    except PermissionError:
        raise SystemExit(
            f"Nao consegui gravar {pdf}. Ele esta aberto em outro programa (leitor de PDF)? Feche e rode de novo."
        ) from None
    provar_fidelidade(pdf, final_im, rel, convertida=final_im is not im)
    prova = saida / f"{nome}_prova.png"
    gerar_prova(prova, im_rgb, img_w_mm, img_h_mm, trim_w, trim_h, sangria, margem, alertas)
    rel.dados["arquivos"] = {"pdf": str(pdf), "prova": str(prova)}
    rel.add(
        "pdf",
        "OK",
        f"PDF gerado: {pdf.name} (corte {trim_w:g}x{trim_h:g} mm, sangria {sangria:g} mm, marcas de corte).",
    )
    rel.salvar(saida / f"{nome}_relatorio")
    return rel


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arte")
    ap.add_argument("--saida", required=True)
    ap.add_argument("--produto")
    ap.add_argument("--largura-mm", type=float)
    ap.add_argument("--altura-mm", type=float)
    ap.add_argument("--sangria-mm", type=float)
    ap.add_argument("--margem-mm", type=float)
    ap.add_argument("--perfil")
    ap.add_argument("--icc")
    ap.add_argument("--rgb", action="store_true", help="nao converter para CMYK")
    ap.add_argument("--preto-icc", action="store_true", help="nao forcar texto e fios pretos so no K")
    ap.add_argument("--arte-tem-sangria", choices=["auto", "sim", "nao"], default="auto")
    ap.add_argument("--se-sem-sangria", choices=["espelhar", "recusar"], default="espelhar")
    ap.add_argument("--nome")
    args = ap.parse_args(argv)
    rel = finalizar(args)
    print(rel.como_markdown())
    print(json.dumps({"resultado": rel.resultado, **rel.dados.get("arquivos", {})}, ensure_ascii=False))
    return codigo_saida(rel)


if __name__ == "__main__":
    sys.exit(main())
