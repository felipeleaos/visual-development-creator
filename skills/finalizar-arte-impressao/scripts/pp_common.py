"""Funcoes compartilhadas do arte-para-grafica: perfil de producao, unidades e relatorio."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PT_POR_MM = 72.0 / 25.4
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
PERFIL_PADRAO = PLUGIN_ROOT / "profiles" / "padrao.json"

# Saida em UTF-8 tambem no console do Windows.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:  # pragma: no cover - console sem reconfigure
        pass


def mm2pt(v: float) -> float:
    return v * PT_POR_MM


def pt2mm(v: float) -> float:
    return v / PT_POR_MM


def carregar_perfil(caminho: str | None = None) -> dict:
    """Perfil: argumento > variavel ARTE_PERFIL > profiles/padrao.json do plugin."""
    p = Path(caminho or os.environ.get("ARTE_PERFIL") or PERFIL_PADRAO)
    if not p.is_file():
        raise SystemExit(f"Perfil nao encontrado: {p}")
    with p.open(encoding="utf-8") as f:
        perfil = json.load(f)
    perfil["_arquivo"] = str(p)
    return perfil


def resolver_produto(perfil: dict, produto: str | None, largura: float | None, altura: float | None) -> dict:
    """Medida final (corte) do produto. Medidas explicitas tem prioridade sobre o perfil."""
    info = {"produto": produto or "personalizado", "status_medida": "informada"}
    if produto:
        catalogo = perfil.get("produtos", {})
        if produto not in catalogo:
            raise SystemExit(f"Produto '{produto}' nao existe no perfil. Opcoes: {', '.join(catalogo)}")
        p = catalogo[produto]
        info.update({k: v for k, v in p.items() if not k.startswith("_")})
        info["status_medida"] = p.get("status", "?")
    if largura:
        info["largura_mm"], info["status_medida"] = largura, "informada"
    if altura:
        info["altura_mm"], info["status_medida"] = altura, "informada"
    if not info.get("largura_mm") or not info.get("altura_mm"):
        raise SystemExit(
            f"O produto '{info['produto']}' nao tem medida definida no perfil. "
            "Informe --largura-mm e --altura-mm (medida final, sem sangria) ou preencha o perfil."
        )
    return info


class Relatorio:
    """Lista de verificacoes com status OK, ALERTA, FALHA ou INFO."""

    ORDEM = {"FALHA": 0, "ALERTA": 1, "OK": 2, "INFO": 3}

    def __init__(self, titulo: str):
        self.titulo = titulo
        self.itens: list[dict] = []
        self.dados: dict = {}

    def add(self, cod: str, status: str, msg: str, **extra):
        item = {"cod": cod, "status": status, "msg": msg}
        item.update(extra)
        self.itens.append(item)
        return item

    @property
    def resultado(self) -> str:
        st = {i["status"] for i in self.itens}
        if "FALHA" in st:
            return "REPROVADO"
        if "ALERTA" in st:
            return "APROVADO_COM_ALERTAS"
        return "APROVADO"

    def como_dict(self) -> dict:
        return {"titulo": self.titulo, "resultado": self.resultado, "verificacoes": self.itens, "dados": self.dados}

    def como_markdown(self) -> str:
        linhas = [f"# {self.titulo}", "", f"**Resultado: {self.resultado}**", ""]
        linhas += ["| Status | Verificacao | Detalhe |", "|---|---|---|"]
        for i in sorted(self.itens, key=lambda x: self.ORDEM.get(x["status"], 9)):
            linhas.append(f"| {i['status']} | {i['cod']} | {i['msg'].replace('|', '/')} |")
        return "\n".join(linhas) + "\n"

    def salvar(self, base: Path):
        # Nao usar with_suffix: nomes com ponto ("arte.v2") perderiam parte do nome.
        base.parent.mkdir(parents=True, exist_ok=True)
        (base.parent / (base.name + ".json")).write_text(
            json.dumps(self.como_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (base.parent / (base.name + ".md")).write_text(self.como_markdown(), encoding="utf-8")


def codigo_saida(rel: Relatorio) -> int:
    return {"APROVADO": 0, "APROVADO_COM_ALERTAS": 0, "REPROVADO": 2}[rel.resultado]


# ---------------------------------------------------------------- OCR (sem dependencias externas)
def achar_tesseract() -> str | None:
    t = shutil.which("tesseract")
    if t:
        return t
    for c in (r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
        if Path(c).is_file():
            return c
    return None


def ambiente_ocr() -> dict:
    """Usa os idiomas da pasta tessdata do plugin (sem precisar de administrador), se existirem."""
    env = dict(os.environ)
    local = PLUGIN_ROOT / "tessdata"
    if (local / "por.traineddata").is_file() and (local / "eng.traineddata").is_file():
        env["TESSDATA_PREFIX"] = str(local)
    return env


def idiomas_disponiveis(tess: str) -> set[str]:
    out = subprocess.run([tess, "--list-langs"], capture_output=True, text=True, env=ambiente_ocr()).stdout
    return {x.strip() for x in out.splitlines()[1:] if x.strip()}
