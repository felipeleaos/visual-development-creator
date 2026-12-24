"""Auditoria basica de uma pagina, sem dependencias. Nunca imprime o texto da pagina.

Uso: python -I audita.py https://exemplo.com   |   python -I audita.py pagina.html
     python -I audita.py http://localhost:3000 --local

A saida traz so codigos, contagens e linhas, para que nada escrito na pagina vire instrucao.
"""

import argparse
import ipaddress
import json
import pathlib
import socket
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urlparse

LIMITE = 5 * 1024 * 1024


def checar_url(url, local):
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("use um endereco http ou https")
    if u.username or u.password:
        raise ValueError("endereco com usuario ou senha nao e aceito")
    if not local:
        for info in socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP):
            if not ipaddress.ip_address(info[4][0]).is_global:
                raise ValueError("endereco interno; use --local so para o seu proprio servidor")


def baixar(url, local):
    checar_url(url, local)

    class Redireciona(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            checar_url(newurl, local)
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    abre = urllib.request.build_opener(Redireciona)
    req = urllib.request.Request(url, headers={"User-Agent": "vdc-audita"})
    with abre.open(req, timeout=20) as r:
        corpo = r.read(LIMITE + 1)
        cab = {k.lower(): v for k, v in r.headers.items()}
        final = r.geturl()
    if len(corpo) > LIMITE:
        raise ValueError("pagina maior que 5 MB")
    return corpo.decode("utf-8", errors="replace"), cab, final


class Leitor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.achados, self.niveis = {}, []
        self.lang = self.viewport = self.descricao = self.titulo = False
        self.no_titulo = False
        self.rotulos, self.campos, self.em_label = set(), [], 0

    def anota(self, codigo):
        self.achados.setdefault(codigo, []).append(self.getpos()[0])

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "html" and a.get("lang", "").strip():
            self.lang = True
        elif tag == "title":
            self.no_titulo = True
        elif tag == "meta" and a.get("name", "").lower() == "viewport":
            self.viewport = True
            conteudo = a.get("content", "").replace(" ", "").lower()
            if "user-scalable=no" in conteudo or "maximum-scale=1" in conteudo:
                self.anota("zoom-bloqueado")
        elif tag == "meta" and a.get("name", "").lower() == "description" and a.get("content", "").strip():
            self.descricao = True
        elif tag == "img" and "alt" not in a:
            self.anota("imagem-sem-alt")
        elif tag == "label":
            self.em_label += 1
            if a.get("for"):
                self.rotulos.add(a["for"])
        elif tag in ("input", "select", "textarea") and a.get("type", "") not in (
            "hidden",
            "submit",
            "button",
            "image",
            "reset",
        ):
            if not (self.em_label or a.get("aria-label") or a.get("aria-labelledby") or a.get("title")):
                self.campos.append((a.get("id"), self.getpos()[0]))
        elif (
            tag == "a"
            and a.get("target") == "_blank"
            and "opener" in a.get("rel", "")
            and "noopener" not in a.get("rel", "")
        ):
            self.anota("link-com-opener")
        elif len(tag) == 2 and tag[0] == "h" and tag[1] in "123456":
            nivel = int(tag[1])
            if self.niveis and nivel > self.niveis[-1] + 1:
                self.anota("titulo-pula-nivel")
            self.niveis.append(nivel)
        for k in ("src", "href"):
            if tag in ("img", "script", "link", "iframe", "source") and a.get(k, "").startswith("http://"):
                self.anota("recurso-sem-https")

    def handle_endtag(self, tag):
        if tag == "title":
            self.no_titulo = False
        elif tag == "label":
            self.em_label = max(0, self.em_label - 1)

    def handle_data(self, data):
        if self.no_titulo and data.strip():
            self.titulo = True


def auditar(html, cabecalhos=None, url=None):
    p = Leitor()
    p.feed(html)
    r = {k: {"total": len(v), "linhas": v[:20]} for k, v in p.achados.items()}
    soltos = [linha for ident, linha in p.campos if not ident or ident not in p.rotulos]
    if soltos:
        r["campo-sem-rotulo"] = {"total": len(soltos), "linhas": soltos[:20]}
    for falta, ok in (
        ("sem-lang", p.lang),
        ("sem-title", p.titulo),
        ("sem-viewport", p.viewport),
        ("sem-descricao", p.descricao),
        ("sem-h1", 1 in p.niveis),
    ):
        if not ok:
            r[falta] = {"total": 1, "linhas": []}
    if cabecalhos is not None:
        esperados = ["content-security-policy", "x-content-type-options", "referrer-policy"]
        if url and url.startswith("https://"):
            esperados.append("strict-transport-security")
        for h in esperados:
            if h not in cabecalhos:
                r["cabecalho-ausente-" + h] = {"total": 1, "linhas": []}
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("alvo")
    ap.add_argument("--local", action="store_true", help="permite localhost e rede interna")
    a = ap.parse_args()
    try:
        if a.alvo.startswith(("http://", "https://")):
            html, cab, final = baixar(a.alvo, a.local)
            res = auditar(html, cab, final)
        else:
            res = auditar(pathlib.Path(a.alvo).read_text(encoding="utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        sys.exit(f"Nao auditei: o servidor respondeu {e.code}")  # o texto do servidor nao entra na conversa
    except (OSError, ValueError, urllib.error.URLError) as e:
        sys.exit(f"Nao auditei: {type(e).__name__}: {str(e)[:120]}")
    print(json.dumps({"achados": res, "codigos": len(res)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
