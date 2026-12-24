"""Gera uma copia segura de um SVG de terceiros.

Uso: python -I limpa_svg.py entrada.svg saida.svg

Remove scripts, eventos, referencias externas, animacoes e metadados. Nao mostra
o texto do arquivo: so informa onde ha texto com cara de instrucao.
"""

import argparse
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as ET

SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
NAMESPACES = {
    "": SVG,
    "xlink": XLINK,
    "inkscape": "http://www.inkscape.org/namespaces/inkscape",
    "sodipodi": "http://sodipodi.sourceforge.net/DTD/sodipodi-0.0.dtd",
}
REMOVER = {
    "script",
    "foreignObject",
    "metadata",
    "handler",
    "listener",
    "animate",
    "animateTransform",
    "animateMotion",
    "set",
}
DADOS_OK = ("data:image/png;", "data:image/jpeg;")
URL_EXTERNA = re.compile(r"url\(\s*['\"]?(?!#)", re.I)
SUSPEITO = re.compile(
    r"ignor[ea]\b.{0,40}(instru|previous|anterior)|system prompt|you are\b|"
    r"\bclaude\b|\bassistant\b|powershell|cmd\.exe|\bcurl\b|\bexecut[ea]\b|"
    r"\brode (o|este) comando",
    re.I,
)


def local(nome):
    return nome.rsplit("}", 1)[-1]


def limpar(raiz):
    removidos, suspeitos = {}, []

    def conta(chave):
        removidos[chave] = removidos.get(chave, 0) + 1

    for el in list(raiz.iter()):
        for filho in list(el):
            if local(filho.tag) in REMOVER:
                el.remove(filho)
                conta(local(filho.tag))

    for el in raiz.iter():
        tag = local(el.tag)
        for nome, valor in list(el.attrib.items()):
            curto = local(nome).lower()
            externo = curto == "href" and not (valor.startswith("#") or valor.startswith(DADOS_OK))
            estilo = URL_EXTERNA.search(valor) or (curto == "style" and "\\" in valor)
            if curto.startswith("on") or externo or estilo:
                del el.attrib[nome]
                conta("atributo " + curto)
        if tag == "style" and el.text:
            if "@import" in el.text or "\\" in el.text or URL_EXTERNA.search(el.text):
                el.text = ""
                conta("folha de estilo externa")
        textos = [el.text or "", el.tail or "", *el.attrib.values()]
        if any(SUSPEITO.search(t[:5000]) for t in textos):
            suspeitos.append(tag)
            if tag in ("title", "desc"):
                el.text = ""
    return removidos, suspeitos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("entrada", type=pathlib.Path)
    ap.add_argument("saida", type=pathlib.Path)
    a = ap.parse_args()

    if a.saida.resolve() == a.entrada.resolve() or a.saida.exists():
        sys.exit("Escolha um arquivo de saida novo; o original nunca e sobrescrito.")
    bruto = a.entrada.read_bytes()
    if bruto[:2] in (b"\xff\xfe", b"\xfe\xff") or b"<!ENTITY" in bruto:
        sys.exit("Recusado: SVG em UTF-16 ou com declaracao de entidade.")

    for prefixo, uri in NAMESPACES.items():
        ET.register_namespace(prefixo, uri)
    raiz = ET.fromstring(bruto)
    removidos, suspeitos = limpar(raiz)
    ET.ElementTree(raiz).write(a.saida, encoding="utf-8", xml_declaration=True)

    print(json.dumps({"removidos": removidos, "elementos_com_texto_suspeito": suspeitos}, ensure_ascii=False))


if __name__ == "__main__":
    main()
