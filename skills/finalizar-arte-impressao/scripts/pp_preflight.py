#!/usr/bin/env python3
"""Preflight de PDF para impressao: confere o arquivo antes de mandar para a grafica.

Verifica: TrimBox e BleedBox contra a medida do produto e a sangria do perfil; fontes embutidas;
resolucao efetiva de cada imagem (no tamanho em que foi posicionada); espaco de cor de imagens e
de vetores; preto de texto e fios so no K; carga de tinta de vetores; OutputIntent; transparencia.

Uso:
  python pp_preflight.py ARQUIVO.pdf [--produto cartao_visita | --largura-mm 90 --altura-mm 50]
         [--perfil perfil.json] [--saida pasta] [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pypdf import PdfReader
from pypdf.generic import ContentStream

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pp_common import Relatorio, carregar_perfil, codigo_saida, pt2mm, resolver_produto  # noqa: E402


def _mul(m, n):
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return [a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D, e * A + f * C + E, e * B + f * D + F]


def _cs_nome(cs) -> str:
    try:
        cs = cs.get_object()
    except AttributeError:
        pass
    if isinstance(cs, list) or hasattr(cs, "__getitem__") and not isinstance(cs, str):
        try:
            nome = str(cs[0])
            if nome == "/ICCBased":
                n = int(cs[1].get_object().get("/N", 0))
                return {1: "Gray(ICC)", 3: "RGB(ICC)", 4: "CMYK(ICC)"}.get(n, f"ICC{n}")
            if nome in ("/Indexed",):
                return "Indexed/" + _cs_nome(cs[1])
            if nome in ("/Separation", "/DeviceN"):
                return "Spot"
            return nome.strip("/")
        except Exception:
            return "?"
    return str(cs).strip("/").replace("Device", "")


class Coletor:
    def __init__(self, perfil):
        self.perfil = perfil
        self.imagens, self.vetores, self.problemas_preto, self.tac_vetor = [], {}, [], []
        self.transparencia = False
        self.fontes = {}
        self.fontes_usadas: set[str] = set()
        self.registro = 0
        self.inline = 0

    def _pintado(self, cor, onde):
        modelo, v = cor
        self.vetores[modelo] = self.vetores.get(modelo, 0) + 1
        if modelo.startswith("RGB") and len(v) == 3 and max(v) < 0.05:
            self.problemas_preto.append(("RGB", onde, v))
        elif modelo.startswith("CMYK") and len(v) == 4:
            c, mm, y, k = v
            if min(v) >= 0.99:  # cor de registro: marcas de corte
                self.registro += 1
                return
            if k >= 0.9 and max(c, mm, y) > 0.02:
                self.problemas_preto.append(("CMYK", onde, v))
            self.tac_vetor.append((c + mm + y + k) * 100)

    def fontes_de(self, recursos):
        fontes = (recursos or {}).get("/Font") or {}
        for nome, ref in fontes.get_object().items():
            f = ref.get_object()
            base = str(f.get("/BaseFont", nome))
            alvo = f
            if f.get("/Subtype") == "/Type0" and f.get("/DescendantFonts"):
                alvo = f["/DescendantFonts"][0].get_object()
            desc = alvo.get("/FontDescriptor")
            desc = desc.get_object() if desc else None
            emb = bool(desc and any(k in desc for k in ("/FontFile", "/FontFile2", "/FontFile3")))
            if f.get("/Subtype") == "/Type3":
                emb = True
            self.fontes[base] = emb

    def varrer(self, conteudo, recursos, ctm, pdf):
        recursos = recursos.get_object() if recursos else {}
        self.fontes_de(recursos)
        gs = recursos.get("/ExtGState") or {}
        for g in gs.get_object().values() if gs else []:
            g = g.get_object()
            if float(g.get("/ca", 1)) < 1 or float(g.get("/CA", 1)) < 1 or g.get("/SMask", "/None") != "/None":
                self.transparencia = True
        xobjs = recursos.get("/XObject") or {}
        xobjs = xobjs.get_object() if xobjs else {}
        pilha, m = [], list(ctm)
        # Estado de cor: (modelo, valores). Avaliado quando algo e pintado, nao quando e definido.
        fill, stroke = ("Gray", [0.0]), ("Gray", [0.0])
        fontes_rec = recursos.get("/Font") or {}
        fontes_rec = fontes_rec.get_object() if fontes_rec else {}
        fonte_atual = None
        try:
            ops = ContentStream(conteudo, pdf).operations
        except Exception as e:  # conteudo ilegivel
            self.vetores["erro_conteudo"] = str(e)
            return
        for operandos, op in ops:
            op = op.decode("latin-1") if isinstance(op, bytes) else op
            if op == "q":
                pilha.append((list(m), fill, stroke))
            elif op == "Q" and pilha:
                m, fill, stroke = pilha.pop()
            elif op == "cm":
                m = _mul([float(x) for x in operandos], m)
            elif op in ("rg", "RG", "k", "K", "g", "G"):
                modelo = {"rg": "RGB", "k": "CMYK", "g": "Gray"}[op.lower()]
                cor = (modelo, [float(x) for x in operandos])
                if op.islower():
                    fill = cor
                else:
                    stroke = cor
            elif op in ("cs", "CS"):
                nome = str(operandos[0])
                css = recursos.get("/ColorSpace") or {}
                css = css.get_object() if css else {}
                rotulo = _cs_nome(css[nome]) if nome in css else nome.strip("/").replace("Device", "")
                if op == "cs":
                    fill = (rotulo, [])
                else:
                    stroke = (rotulo, [])
            elif op in ("sc", "scn", "SC", "SCN"):
                vals = [float(x) for x in operandos if isinstance(x, (int, float)) or hasattr(x, "as_numeric")]
                if op in ("sc", "scn"):
                    fill = (fill[0], vals)
                else:
                    stroke = (stroke[0], vals)
            elif op in ("INLINE IMAGE", "BI"):
                self.inline += 1
            elif op == "Tf":
                fonte_atual = str(operandos[0])
            elif op in ("Tj", "TJ", "'", '"'):
                if fonte_atual and fonte_atual in fontes_rec:
                    self.fontes_usadas.add(str(fontes_rec[fonte_atual].get_object().get("/BaseFont", fonte_atual)))
                self._pintado(fill, "texto")
            elif op in ("f", "F", "f*"):
                self._pintado(fill, "area")
            elif op in ("S", "s"):
                self._pintado(stroke, "fio")
            elif op in ("B", "B*", "b", "b*"):
                self._pintado(fill, "area")
                self._pintado(stroke, "fio")
            elif op == "Do":
                nome = str(operandos[0])
                if nome not in xobjs:
                    continue
                xo = xobjs[nome].get_object()
                if xo.get("/Subtype") == "/Image":
                    w_pt = (m[0] ** 2 + m[1] ** 2) ** 0.5
                    h_pt = (m[2] ** 2 + m[3] ** 2) ** 0.5
                    pw, ph = int(xo.get("/Width", 0)), int(xo.get("/Height", 0))
                    ppi = min(pw / (w_pt / 72) if w_pt else 0, ph / (h_pt / 72) if h_pt else 0)
                    if xo.get("/SMask"):
                        self.transparencia = True
                    cs = "Mascara" if xo.get("/ImageMask") else _cs_nome(xo.get("/ColorSpace", "/DeviceGray"))
                    self.imagens.append(
                        {
                            "nome": nome,
                            "px": [pw, ph],
                            "mm": [round(pt2mm(w_pt), 2), round(pt2mm(h_pt), 2)],
                            "ppi": round(ppi, 1),
                            "cor": cs,
                            "filtro": str(xo.get("/Filter")),
                        }
                    )
                elif xo.get("/Subtype") == "/Form":
                    fm = [float(x) for x in xo.get("/Matrix", [1, 0, 0, 1, 0, 0])]
                    self.varrer(xo, xo.get("/Resources") or recursos, _mul(fm, m), pdf)


def preflight(pdf_path: Path, perfil: dict, prod: dict | None) -> Relatorio:
    import io

    rel = Relatorio(f"Preflight: {pdf_path.name}")
    if not pdf_path.is_file():
        raise SystemExit(f"Arquivo nao encontrado: {pdf_path}")
    try:
        r = PdfReader(io.BytesIO(pdf_path.read_bytes()))
    except Exception as e:
        rel.add("leitura", "FALHA", f"O arquivo nao e um PDF valido ou esta corrompido ({e}).")
        return rel
    if r.is_encrypted:
        try:
            aberto = r.decrypt("")
        except Exception:
            aberto = 0
        if not aberto:
            rel.add("criptografia", "FALHA", "PDF protegido por senha. A grafica precisa de um arquivo sem senha.")
            return rel
        rel.add(
            "criptografia",
            "ALERTA",
            "PDF com restricoes de permissao (sem senha de abertura). Algumas graficas recusam; exporte sem seguranca.",
        )
    sangria = float(perfil["sangria_mm"])
    tol = float(perfil.get("tolerancia_medida_mm", 0.2))
    rel.dados.update({"arquivo": str(pdf_path), "paginas": len(r.pages), "versao_pdf": r.pdf_header})
    rel.add("paginas", "INFO", f"{len(r.pages)} pagina(s), {r.pdf_header}.")
    oi = r.trailer["/Root"].get("/OutputIntents")
    cor_cmyk = (perfil.get("cor") or {}).get("saida") == "cmyk"
    for i, pg in enumerate(r.pages, 1):
        sufixo = f" (pag. {i})" if len(r.pages) > 1 else ""
        mb = [float(x) for x in pg.mediabox]
        tem_trim = "/TrimBox" in pg
        tb = [float(x) for x in pg.trimbox]
        bb = [float(x) for x in pg.bleedbox] if "/BleedBox" in pg else None
        tw, th = pt2mm(tb[2] - tb[0]), pt2mm(tb[3] - tb[1])
        rel.dados.setdefault("paginas_info", []).append(
            {
                "trim_mm": [round(tw, 2), round(th, 2)],
                "media_mm": [round(pt2mm(mb[2] - mb[0]), 2), round(pt2mm(mb[3] - mb[1]), 2)],
            }
        )
        if not tem_trim:
            rel.add(
                "trimbox" + sufixo,
                "FALHA",
                "Sem TrimBox: a grafica nao sabe onde cortar. Exporte com 'usar caixa de corte' ou marcas e sangria.",
            )
        if prod:
            ew, eh = float(prod["largura_mm"]), float(prod["altura_mm"])
            ok = (abs(tw - ew) <= tol and abs(th - eh) <= tol) or (abs(tw - eh) <= tol and abs(th - ew) <= tol)
            fonte_medida = "" if tem_trim else " (pagina inteira, sem TrimBox)"
            if ok:
                rel.add(
                    "medida" + sufixo,
                    "OK",
                    f"Medida final {tw:.1f}x{th:.1f} mm{fonte_medida} confere com {ew:g}x{eh:g} mm.",
                )
            else:
                rel.add(
                    "medida" + sufixo,
                    "FALHA",
                    f"Medida final {tw:.1f}x{th:.1f} mm{fonte_medida}, esperado {ew:g}x{eh:g} mm.",
                )
        if bb is None:
            rel.add("sangria" + sufixo, "FALHA", f"Sem BleedBox: nao ha sangria declarada (exigido {sangria:g} mm).")
        else:
            lados = [pt2mm(tb[0] - bb[0]), pt2mm(tb[1] - bb[1]), pt2mm(bb[2] - tb[2]), pt2mm(bb[3] - tb[3])]
            menor = min(lados)
            if menor + tol / 2 >= sangria:
                rel.add(
                    "sangria" + sufixo, "OK", f"Sangria de {menor:.2f} mm em todos os lados (exigido {sangria:g} mm)."
                )
            else:
                rel.add(
                    "sangria" + sufixo,
                    "FALHA",
                    f"Sangria menor que a exigida: {', '.join(f'{x:.2f}' for x in lados)} mm (minimo {sangria:g}).",
                )

        col = Coletor(perfil)
        try:
            conteudo = pg.get_contents()
            if conteudo is not None:
                col.varrer(conteudo, pg.get("/Resources"), [1, 0, 0, 1, 0, 0], r)
        except Exception as e:
            rel.add(
                "conteudo" + sufixo,
                "ALERTA",
                f"Parte do conteudo nao pode ser analisada ({e}); confira fontes e imagens no leitor da grafica.",
            )
        if col.vetores.get("erro_conteudo"):
            rel.add(
                "conteudo" + sufixo,
                "ALERTA",
                f"Conteudo ilegivel em parte da pagina: {col.vetores.pop('erro_conteudo')}",
            )
        if col.inline:
            rel.add(
                "imagens inline" + sufixo,
                "INFO",
                f"{col.inline} imagem(ns) embutida(s) direto no conteudo (inline) nao tiveram a resolucao medida.",
            )
        # Fontes
        usadas = {f: col.fontes.get(f, False) for f in col.fontes_usadas}
        nao_emb = [f for f, e in usadas.items() if not e]
        if not usadas:
            rel.add("fontes" + sufixo, "INFO", "Nenhum texto vivo no arquivo (texto em curvas ou arte em imagem).")
        elif nao_emb:
            rel.add(
                "fontes" + sufixo, "FALHA", f"Fontes nao embutidas: {', '.join(nao_emb)}. Embuta ou converta em curvas."
            )
        else:
            rel.add("fontes" + sufixo, "OK", f"{len(usadas)} fonte(s) usada(s), todas embutidas.")
        if col.registro:
            rel.add("registro" + sufixo, "INFO", f"{col.registro} objeto(s) em cor de registro (marcas de corte).")
        # Imagens
        for im in col.imagens:
            st = (
                "OK"
                if im["ppi"] >= perfil["ppi_minimo"] * 0.995
                else ("ALERTA" if im["ppi"] >= perfil["ppi_critico"] else "FALHA")
            )
            rel.add(
                f"imagem {im['nome']}" + sufixo,
                st,
                f"{im['px'][0]}x{im['px'][1]} px em {im['mm'][0]:.1f}x{im['mm'][1]:.1f} mm = {im['ppi']:.0f} ppi efetivos, cor {im['cor']}.",
            )
            if cor_cmyk and "RGB" in im["cor"]:
                rel.add(
                    f"cor imagem {im['nome']}" + sufixo,
                    "ALERTA",
                    "Imagem em RGB: a conversao fica por conta da grafica e as cores podem mudar.",
                )
        rel.dados.setdefault("imagens", []).extend(col.imagens)
        # Vetores
        if col.vetores:
            rel.dados["vetores_por_cor"] = col.vetores
            if cor_cmyk and any("RGB" in k for k in col.vetores):
                rel.add("cor vetores" + sufixo, "ALERTA", f"Ha objetos vetoriais em RGB ({col.vetores}).")
        vistos = set()
        for modelo, onde, v in col.problemas_preto:
            chave = (modelo, onde, tuple(round(x, 2) for x in v))
            if chave in vistos or len(vistos) >= 6:
                continue
            vistos.add(chave)
            st = "ALERTA" if onde in ("texto", "fio") else "INFO"
            if modelo == "RGB":
                rel.add(
                    f"preto {onde}" + sufixo,
                    st,
                    f"Preto em RGB em {onde}: na conversao vira preto de 4 cores (risco de halo e fora de registro). Use 0/0/0/100.",
                )
            else:
                dica = (
                    "Para texto e fios, use so K (0/0/0/100)."
                    if st == "ALERTA"
                    else "Em area grande pode ser intencional (preto rico)."
                )
                rel.add(
                    f"preto {onde}" + sufixo,
                    st,
                    f"Preto composto em {onde}: C{v[0] * 100:.0f} M{v[1] * 100:.0f} Y{v[2] * 100:.0f} K{v[3] * 100:.0f}. {dica}",
                )
        if col.tac_vetor:
            mx = max(col.tac_vetor)
            lim = float(perfil["cor"].get("tac_maximo", 330))
            if mx > lim:
                rel.add("tac vetores" + sufixo, "ALERTA", f"Cor vetorial com {mx:.0f}% de tinta (limite {lim:.0f}%).")
        if col.transparencia:
            rel.add(
                "transparencia" + sufixo,
                "INFO",
                "Ha transparencia. Aceita em PDF/X-4; em PDF/X-1a precisa ser achatada.",
            )
    if cor_cmyk:
        if oi:
            info = oi[0].get_object()
            rel.add("output_intent", "OK", f"OutputIntent presente: {info.get('/OutputConditionIdentifier')}.")
        else:
            rel.add("output_intent", "ALERTA", "Sem OutputIntent: o PDF nao diz para qual perfil CMYK foi preparado.")
    return rel


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("--produto")
    ap.add_argument("--largura-mm", type=float)
    ap.add_argument("--altura-mm", type=float)
    ap.add_argument("--perfil")
    ap.add_argument("--saida")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    perfil = carregar_perfil(a.perfil)
    prod = resolver_produto(perfil, a.produto, a.largura_mm, a.altura_mm) if (a.produto or a.largura_mm) else None
    rel = preflight(Path(a.pdf), perfil, prod)
    if a.saida:
        Path(a.saida).mkdir(parents=True, exist_ok=True)
        rel.salvar(Path(a.saida) / (Path(a.pdf).stem + "_preflight"))
    print(json.dumps(rel.como_dict(), ensure_ascii=False, indent=2) if a.json else rel.como_markdown())
    return codigo_saida(rel)


if __name__ == "__main__":
    sys.exit(main())
