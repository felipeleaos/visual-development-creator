#!/usr/bin/env python3
"""Confere se os dados do cliente aparecem LITERALMENTE na arte (PDF ou imagem).

Arte gerada por imagem costuma trocar letras e numeros (telefone, e-mail, CRM). Este script le o
texto da arte (texto do PDF quando existe; senao OCR com Tesseract) e compara campo a campo com
o arquivo de dados aprovado pelo cliente.

dados.json: {"nome": "Ana Souza", "telefone": "(11) 98765-4321", "email": "ana@exemplo.com.br", ...}
Campos cujo nome comeca com "_" sao ignorados.

Uso:
  python pp_conferir_dados.py ARTE.(pdf|png|jpg) dados.json [--saida pasta] [--idioma por+eng]
"""

from __future__ import annotations

import argparse
import difflib
import io
import json
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pp_common import Relatorio, achar_tesseract, ambiente_ocr, codigo_saida, idiomas_disponiveis  # noqa: E402,F401

Image.MAX_IMAGE_PIXELS = 400_000_000


def ocr(im: Image.Image, tess: str, idioma: str, psms=("11", "6")) -> str:
    """Le o texto da imagem: normal e invertida (texto claro em fundo escuro), em paralelo."""
    from concurrent.futures import ThreadPoolExecutor

    g = ImageOps.grayscale(im)
    if g.width < 3000:  # texto pequeno de cartao: ampliar ajuda o OCR
        f = 3000 / g.width
        g = g.resize((round(g.width * f), round(g.height * f)), Image.Resampling.LANCZOS)
    env = ambiente_ocr()
    env["OMP_THREAD_LIMIT"] = "1"  # um nucleo por processo; o paralelismo vem dos varios processos

    def rodar(args):
        try:
            return subprocess.run(
                args, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=240
            ).stdout
        except subprocess.TimeoutExpired:
            return ""

    with tempfile.TemporaryDirectory() as td:
        trabalhos = []
        for n, variante in enumerate((g, ImageOps.invert(g))):
            p = Path(td) / f"v{n}.png"
            variante.save(p)
            trabalhos += [[tess, str(p), "stdout", "-l", idioma, "--psm", psm] for psm in psms]
        with ThreadPoolExecutor(max_workers=4) as ex:
            return "\n".join(ex.map(rodar, trabalhos))


def texto_vivo_pdf(caminho: Path) -> str:
    """Texto selecionavel do PDF (vazio para arte em imagem ou texto em curvas)."""
    from pypdf import PdfReader

    r = PdfReader(io.BytesIO(caminho.read_bytes()))
    if r.is_encrypted:
        try:
            r.decrypt("")
        except Exception:
            return ""
    return "\n".join((p.extract_text() or "") for p in r.pages)


def imagens_para_ocr(caminho: Path, rel: Relatorio) -> list[Image.Image]:
    """Renderiza as paginas do PDF (pega texto em curvas, vetores e imagens) ou abre a imagem."""
    if caminho.suffix.lower() != ".pdf":
        return [ImageOps.exif_transpose(Image.open(caminho))]
    from pypdf import PdfReader

    imgs: list[Image.Image] = []
    # 1) Imagens embutidas na resolucao original (melhor leitura para arte gerada por imagem).
    try:
        r = PdfReader(io.BytesIO(caminho.read_bytes()))
        for p in r.pages:
            for i in p.images:
                im = i.image
                if min(im.size) >= 200:
                    imgs.append(im)
    except Exception:
        pass
    # 2) Pagina renderizada: pega texto em curvas e vetores.
    try:
        import pypdfium2 as pdfium

        doc = pdfium.PdfDocument(str(caminho))
        for i in range(len(doc)):
            pg = doc[i]
            larg_pol = pg.get_width() / 72
            escala = min(450, 6000 / max(larg_pol, 0.1)) / 72  # ate 450 dpi, no maximo ~6000 px de largura
            imgs.append(pg.render(scale=escala).to_pil())
        doc.close()
    except ImportError:
        rel.add(
            "render",
            "ALERTA",
            "pypdfium2 nao instalado: so as imagens do PDF foram lidas (texto em curvas fica de fora).",
        )
    except Exception as e:
        rel.add("render", "ALERTA", f"Nao consegui renderizar o PDF para leitura ({e}).")
    return imgs


def ocr_da_arte(caminho: Path, idioma: str, rel: Relatorio, lista=None, texto_ja_lido: str = "") -> tuple[str, str]:
    tess = achar_tesseract()
    if not tess:
        rel.add(
            "ocr",
            "FALHA",
            "O Tesseract (leitor de texto) nao foi encontrado neste computador. Rode a conferencia no "
            "computador do usuario ou instale o Tesseract (ver LEIAME).",
        )
        return "", "indisponivel"
    disp = idiomas_disponiveis(tess)
    pedidos = [x for x in idioma.split("+") if x in disp] or ["eng"]
    if "por" not in pedidos:
        rel.add(
            "ocr_idioma",
            "ALERTA",
            "Pacote de portugues do Tesseract ausente: acentos podem ser lidos errado (falsos alertas).",
        )
    imgs = [im.convert("RGB") if im.mode not in ("RGB", "L") else im for im in imagens_para_ocr(caminho, rel)]
    lang = "+".join(pedidos)
    txt = "\n".join(ocr(im, tess, lang) for im in imgs)
    # Texto girado (lateral vertical ou arte deitada): so tenta girar se ainda faltar algum campo.
    if lista and any(avaliar(v, texto_ja_lido + "\n" + txt)[0] != "OK" for _, v in lista):
        principal = imgs[:1]  # a melhor fonte (imagem embutida, ou a pagina renderizada)
        for ang in (90, 270):
            txt += "\n" + "\n".join(ocr(im.rotate(ang, expand=True), tess, lang, psms=("11",)) for im in principal)
            if all(avaliar(v, texto_ja_lido + "\n" + txt)[0] == "OK" for _, v in lista):
                break
    return txt, f"OCR ({lang})"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s)
    return re.sub(r"\s+", " ", s).strip()


def sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def digitos(s: str) -> str:
    return re.sub(r"\D", "", s)


def melhor_trecho(valor: str, texto: str) -> tuple[float, str]:
    """Trecho do texto lido mais parecido com o valor esperado (janela deslizante por linha)."""
    melhor = (0.0, "")
    alvo = valor.lower()
    for linha in texto.splitlines():
        linha = norm(linha)
        if not linha:
            continue
        n = len(valor)
        for i in range(0, max(1, len(linha) - n + 1)):
            for tam in (n - 1, n, n + 1):
                trecho = linha[i : i + max(1, tam)]
                r = difflib.SequenceMatcher(None, alvo, trecho.lower()).ratio()
                if r > melhor[0]:
                    melhor = (r, trecho)
    return melhor


def avaliar(v: str, texto: str) -> tuple[str, str]:
    t_norm = norm(texto)
    t_flat = norm(texto.replace("\n", " "))
    if v in t_norm or v in t_flat:
        return "OK", "Encontrado exatamente como no cadastro."
    if re.sub(r"\s", "", v) in re.sub(r"\s", "", t_flat):
        return "OK", "Encontrado (diferenca so de espacos/quebra de linha)."
    dv = digitos(v)
    if len(dv) >= 6 and dv in digitos(t_flat):
        return "ALERTA", "Os numeros conferem, mas a pontuacao/formatacao e diferente do cadastro."
    if v.lower() in t_flat.lower():
        return "ALERTA", "Encontrado com maiusculas/minusculas diferentes. Confirmar se e intencional (estilo da arte)."
    r, trecho = melhor_trecho(v, texto)
    if trecho and sem_acento(v.lower()) == sem_acento(trecho.lower()):
        return "ALERTA", f"Lido como '{trecho}': difere so em acento. Pode ser limitacao do OCR; conferir a olho."
    if r >= 0.6:
        return (
            "FALHA",
            f"Divergente. Esperado '{v}', a arte mostra algo como '{trecho}' (semelhanca {r:.0%}). Corrigir antes de imprimir.",
        )
    return "FALHA", "Nao encontrado na arte."


def campos(dados: dict) -> list[tuple[str, str]]:
    out = []
    for campo, valor in dados.items():
        if str(campo).startswith("_") or valor in (None, ""):
            continue
        for v in valor if isinstance(valor, list) else [valor]:
            if v not in (None, ""):
                out.append((campo, norm(str(v))))
    return out


def conferir(arte: Path, dados: dict, idioma: str) -> Relatorio:
    rel = Relatorio(f"Conferencia de dados: {arte.name}")
    if not arte.is_file():
        raise SystemExit(f"Arquivo nao encontrado: {arte}")
    lista = campos(dados)
    if not lista:
        raise SystemExit("O arquivo de dados nao tem nenhum campo preenchido.")
    texto, fontes = "", []
    if arte.suffix.lower() == ".pdf":
        texto = texto_vivo_pdf(arte)
        if texto.strip():
            fontes.append("texto do PDF")
    # OCR quando nao ha texto vivo ou quando algum campo nao aparece nele (parte em curvas ou em imagem).
    if not texto.strip() or any(avaliar(v, texto)[0] != "OK" for _, v in lista):
        t_ocr, f_ocr = ocr_da_arte(arte, idioma, rel, lista, texto)
        if t_ocr.strip():
            texto = (texto + "\n" + t_ocr) if texto else t_ocr
            fontes.append(f_ocr)
    rel.dados["fonte_texto"] = " + ".join(fontes) or "nenhum"
    rel.dados["texto_lido"] = texto[:6000]
    if not texto.strip():
        if not any(i["status"] == "FALHA" for i in rel.itens):
            rel.add("texto", "FALHA", "Nenhum texto legivel encontrado na arte.")
        return rel
    for campo, v in lista:
        st, msg = avaliar(v, texto)
        rel.add(f"{campo}: {v}", st, msg)
    if any(f.startswith("OCR") for f in fontes):
        rel.add(
            "metodo",
            "INFO",
            "Parte do texto foi lida por OCR: um OK e confiavel; um FALHA pode ser erro de leitura em fonte "
            "decorativa ou muito pequena. Conferir a olho os itens apontados.",
        )
    return rel


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arte")
    ap.add_argument("dados")
    ap.add_argument("--saida")
    ap.add_argument("--idioma", default="por+eng")
    a = ap.parse_args(argv)
    try:
        dados = json.loads(Path(a.dados).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise SystemExit(f"Arquivo de dados nao encontrado: {a.dados}") from None
    except json.JSONDecodeError as e:
        raise SystemExit(f"Arquivo de dados invalido (JSON): {e}") from e
    if not isinstance(dados, dict):
        raise SystemExit('O arquivo de dados precisa ser um objeto JSON: {"campo": "valor", ...}')
    rel = conferir(Path(a.arte), dados, a.idioma)
    if a.saida:
        Path(a.saida).mkdir(parents=True, exist_ok=True)
        rel.salvar(Path(a.saida) / (Path(a.arte).stem + "_dados"))
    print(rel.como_markdown())
    return codigo_saida(rel)


if __name__ == "__main__":
    sys.exit(main())
