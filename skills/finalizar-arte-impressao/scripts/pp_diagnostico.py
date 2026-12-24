#!/usr/bin/env python3
"""Diz o que esta pronto e o que falta neste ambiente (PC, chat ou Cowork) para usar o arte-para-grafica.

Uso: python pp_diagnostico.py [--perfil perfil.json] [--instalar]
  --instalar  tenta instalar com pip as bibliotecas Python que faltarem (nao instala o Tesseract).
"""

import argparse
import importlib
import json
import platform
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

PACOTES = {
    "PIL": "pillow",
    "numpy": "numpy",
    "scipy": "scipy",
    "pypdf": "pypdf",
    "reportlab": "reportlab",
    "pypdfium2": "pypdfium2",
}
ESSENCIAIS = {"PIL", "numpy", "scipy", "pypdf", "reportlab"}


def checar_pacotes():
    st = {}
    for mod, pip in PACOTES.items():
        try:
            m = importlib.import_module(mod)
            st[pip] = getattr(m, "__version__", "ok")
        except Exception:
            st[pip] = None
    return st


def instalar(faltando):
    base = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    r = subprocess.run(base + faltando, capture_output=True, text=True)
    if r.returncode != 0 and "externally-managed" in (r.stderr or ""):
        r = subprocess.run(base + ["--break-system-packages"] + faltando, capture_output=True, text=True)
    return r.returncode == 0, (r.stderr or "")[-400:]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--perfil")
    ap.add_argument("--instalar", action="store_true")
    a = ap.parse_args(argv)
    out = {
        "sistema": f"{platform.system()} {platform.release()}",
        "python": sys.version.split()[0],
        "python_exe": sys.executable,
    }
    pac = checar_pacotes()
    falt = [PACOTES[m] for m in PACOTES if pac[PACOTES[m]] is None]
    if falt and a.instalar:
        ok, err = instalar(falt)
        importlib.invalidate_caches()
        pac = checar_pacotes()
        out["instalacao"] = "ok" if ok else f"falhou: {err}"
    out["bibliotecas"] = pac
    essenciais_ok = all(pac[PACOTES[m]] for m in ESSENCIAIS)

    from pp_common import carregar_perfil
    from pp_common import achar_tesseract, idiomas_disponiveis

    tess = achar_tesseract()
    out["tesseract"] = tess
    out["ocr_idiomas"] = sorted(idiomas_disponiveis(tess)) if tess else []
    ocr_ok = bool(tess) and "por" in out["ocr_idiomas"]

    perfil = carregar_perfil(a.perfil)
    out["perfil"] = perfil["_arquivo"]
    cor = perfil.get("cor") or {}
    icc = cor.get("icc_cmyk")
    if icc and not Path(icc).is_absolute():
        icc = str(Path(perfil["_arquivo"]).parent / icc)
    out["icc_cmyk"] = icc
    out["icc_existe"] = bool(icc and Path(icc).is_file())
    out["valores_assumidos"] = [
        k.strip("_").replace("_status", "") for k, v in perfil.items() if k.endswith("_status") and v == "assumido"
    ]
    out["produtos_sem_medida"] = [p for p, d in perfil.get("produtos", {}).items() if not d.get("largura_mm")]

    pend = []
    if not essenciais_ok:
        pend.append(f"Instalar bibliotecas: pip install {' '.join(falt)} (ou rode com --instalar)")
    if not pac["pypdfium2"]:
        pend.append("Opcional: pip install pypdfium2 (conferir dados em PDF com texto em curvas)")
    if not ocr_ok:
        pend.append(
            "Conferencia de dados (OCR) indisponivel aqui: sem Tesseract com portugues. Usar o computador do usuario."
        )
    if not out["icc_existe"]:
        pend.append("Sem perfil ICC da grafica: o PDF sai em RGB ate configurar cor.icc_cmyk.")
    out["pronto_finalizar_preflight"] = essenciais_ok
    out["pronto_conferir_dados"] = essenciais_ok and ocr_ok
    out["pendencias"] = pend
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if essenciais_ok else 3


if __name__ == "__main__":
    sys.exit(main())
