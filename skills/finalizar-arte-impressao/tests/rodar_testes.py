#!/usr/bin/env python3
"""Teste de aceitacao do arte-para-grafica. Gera os casos, roda as ferramentas e confere o veredito.

Uso: python tests/rodar_testes.py [--icc caminho_cmyk.icc]
Sem --icc, os testes de CMYK sao pulados. Sem Tesseract, os de OCR sao pulados.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
S = RAIZ / "scripts"
sys.path.insert(0, str(S))
sys.path.insert(0, str(RAIZ / "tests"))


def rodar(script, *args):
    r = subprocess.run(
        [sys.executable, str(S / script), *map(str, args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return r.returncode, r.stdout + r.stderr


def status(rel_json: Path) -> dict:
    d = json.loads(rel_json.read_text(encoding="utf-8"))
    return {"resultado": d["resultado"], **{i["cod"]: i["status"] for i in d["verificacoes"]}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--icc")
    a = ap.parse_args()
    import gerar_amostras
    import numpy as np
    from PIL import Image
    from pp_common import achar_tesseract

    ok = falhas = pulados = 0

    def checar(nome, cond, detalhe=""):
        nonlocal ok, falhas
        if cond:
            ok += 1
            print(f"  ok    {nome}")
        else:
            falhas += 1
            print(f"  FALHOU {nome} {detalhe}")

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        am, out = td / "amostras", td / "out"
        gerar_amostras.main(str(am))
        icc = ["--icc", a.icc] if a.icc else ["--rgb"]

        # Casos extras gerados a partir da arte correta.
        base = Image.open(am / "A_correta_com_sangria.png")
        base.rotate(90, expand=True).save(am / "I_cartao_vertical.png", dpi=(350, 350))
        exif = Image.Exif()
        exif[0x0112] = 6  # o visualizador gira 90 graus
        base.rotate(90, expand=True).save(am / "J_rotacao_exif.jpg", quality=95, exif=exif.tobytes())
        base.save(am / "K_nome.com.pontos.png", dpi=(350, 350))

        casos = {
            "A_correta_com_sangria": {
                "resultado": "APROVADO_COM_ALERTAS",
                "sangria": "OK",
                "resolucao": "OK",
                "margem_segura": "OK",
                "fidelidade": "OK",
            },
            "C_sem_sangria": {"sangria": "ALERTA", "fidelidade": "OK", "margem_segura": "OK"},
            "D_baixa_resolucao": {"resultado": "REPROVADO", "resolucao": "FALHA"},
            "E_texto_rente_ao_corte": {"margem_segura": "ALERTA"},
            "F_proporcao_errada": {"resultado": "REPROVADO", "proporcao": "FALHA"},
            "I_cartao_vertical": {"orientacao": "INFO", "sangria": "OK", "fidelidade": "OK"},
            "J_rotacao_exif": {"orientacao_exif": "INFO", "sangria": "OK"},
            "K_nome.com.pontos": {"sangria": "OK", "fidelidade": "OK"},
        }
        print("finalizar:")
        for caso, esperado in casos.items():
            arq = next(am.glob(f"{caso}.*"))
            rodar("pp_finalizar.py", arq, "--produto", "cartao_visita", "--saida", out, *icc)
            rj = out / f"{caso}_relatorio.json"
            if not rj.is_file():
                checar(f"{caso}: relatorio gerado", False, "(nao gerou)")
                continue
            st = status(rj)
            for k, v in esperado.items():
                checar(f"{caso}: {k} = {v}", st.get(k) == v, f"(veio {st.get(k)})")
        checar("nome com pontos gera o PDF certo", (out / "K_nome.com.pontos_impressao.pdf").is_file())
        (td / "x.pdf").write_bytes(b"%PDF-1.4\n")
        rc, msg = rodar("pp_finalizar.py", td / "x.pdf", "--produto", "cartao_visita", "--saida", out)
        checar("PDF como entrada da erro amigavel", rc != 0 and "preflight" in msg, msg[-200:])
        if a.icc:
            st = status(out / "A_correta_com_sangria_relatorio.json")
            checar("CMYK convertido com ICC", st.get("conversao_cmyk") == "OK")
            checar("TAC medido", st.get("tac") in ("OK", "ALERTA"))
            checar("preto puro aplicado", st.get("preto_puro") == "OK")
            from pypdf import PdfReader

            arr = np.asarray(PdfReader(str(out / "A_correta_com_sangria_impressao.pdf")).pages[0].images[0].image)
            s = 350 / 25.4
            reg = arr[int(30 * s) : int(34 * s), int(37 * s) : int(80 * s)]
            escuro = reg[..., 3] > 200
            checar("texto preto sai so no K (C=M=Y=0)", escuro.any() and int(reg[escuro][:, :3].max()) == 0)
            r = PdfReader(str(out / "A_correta_com_sangria_impressao.pdf"))
            checar("OutputIntent gravado", r.trailer["/Root"].get("/OutputIntents") is not None)
        else:
            pulados += 5

        print("preflight:")
        rodar(
            "pp_preflight.py", out / "A_correta_com_sangria_impressao.pdf", "--produto", "cartao_visita", "--saida", out
        )
        st = status(out / "A_correta_com_sangria_impressao_preflight.json")
        checar("PDF gerado passa no preflight (sem FALHA)", st["resultado"] != "REPROVADO", str(st))
        checar("TrimBox 90x50 confere", st.get("medida") == "OK")
        checar("BleedBox 3 mm confere", st.get("sangria") == "OK")
        rodar("pp_preflight.py", out / "I_cartao_vertical_impressao.pdf", "--produto", "cartao_visita", "--saida", out)
        checar(
            "cartao vertical: medida confere",
            status(out / "I_cartao_vertical_impressao_preflight.json").get("medida") == "OK",
        )
        subprocess.run(
            [sys.executable, str(RAIZ / "tests" / "gerar_pdf_problematico.py"), str(out / "G_pdf_problematico.pdf")],
            capture_output=True,
        )
        rodar("pp_preflight.py", out / "G_pdf_problematico.pdf", "--produto", "cartao_visita", "--saida", out)
        st = status(out / "G_pdf_problematico_preflight.json")
        checar("PDF problematico reprovado", st["resultado"] == "REPROVADO")
        checar("detecta falta de TrimBox", st.get("trimbox") == "FALHA")
        checar("detecta fonte nao embutida", st.get("fontes") == "FALHA")
        checar("detecta preto RGB em texto", st.get("preto texto") == "ALERTA")
        checar("detecta preto composto em fio", st.get("preto fio") == "ALERTA")
        # PDF com senha e PDF corrompido
        from pypdf import PdfReader, PdfWriter

        w = PdfWriter(clone_from=PdfReader(str(out / "G_pdf_problematico.pdf")))
        w.encrypt("segredo")
        with open(out / "L_senha.pdf", "wb") as f:
            w.write(f)
        rodar("pp_preflight.py", out / "L_senha.pdf", "--saida", out)
        checar("PDF com senha: FALHA clara", status(out / "L_senha_preflight.json").get("criptografia") == "FALHA")
        (out / "M_corrompido.pdf").write_bytes(b"%PDF-1.4\nlixo")
        rodar("pp_preflight.py", out / "M_corrompido.pdf", "--saida", out)
        checar("PDF corrompido: FALHA clara", status(out / "M_corrompido_preflight.json")["resultado"] == "REPROVADO")

        print("conferir-dados:")
        (td / "ruim.json").write_text("{nome: sem aspas}", encoding="utf-8")
        rc, msg = rodar("pp_conferir_dados.py", am / "A_correta_com_sangria.png", td / "ruim.json")
        checar("JSON invalido da erro amigavel", rc != 0 and "JSON" in msg, msg[-200:])
        if achar_tesseract():
            for caso, esperado in (("A_correta_com_sangria", "APROVADO"), ("B_texto_trocado", "REPROVADO")):
                if caso == "B_texto_trocado":
                    rodar("pp_finalizar.py", am / f"{caso}.png", "--produto", "cartao_visita", "--saida", out, *icc)
                rodar("pp_conferir_dados.py", out / f"{caso}_impressao.pdf", am / "dados_cliente.json", "--saida", out)
                st = status(out / f"{caso}_impressao_dados.json")
                checar(f"{caso}: dados {esperado}", st["resultado"] == esperado, str(st))
            st = status(out / "B_texto_trocado_impressao_dados.json")
            checar("pega telefone trocado", st.get("telefone: (11) 98765-4321") == "FALHA")
            checar("pega e-mail trocado", st.get("email: ana.luiza@exemplo.com.br") == "FALHA")
            # PDF misto: so o nome e texto vivo; o resto esta na imagem. Precisa juntar texto + OCR.
            from reportlab.lib.units import mm
            from reportlab.pdfgen import canvas

            c = canvas.Canvas(str(out / "N_misto.pdf"), pagesize=(96 * mm, 66 * mm))
            c.drawImage(str(am / "A_correta_com_sangria.png"), 0, 10 * mm, 96 * mm, 56 * mm)
            c.setFont("Helvetica", 8)
            c.drawString(4 * mm, 4 * mm, "Ana Luíza Conceição")
            c.save()
            rodar("pp_conferir_dados.py", out / "N_misto.pdf", am / "dados_cliente.json", "--saida", out)
            st = status(out / "N_misto_dados.json")
            checar("PDF misto (texto vivo + imagem): dados APROVADO", st["resultado"] == "APROVADO", str(st))
        else:
            pulados += 6
            print("  pulado: Tesseract nao encontrado")

        print("diagnostico:")
        rc, msg = rodar("pp_diagnostico.py")
        checar("diagnostico roda e reporta", rc in (0, 3) and "pronto_finalizar_preflight" in msg, msg[-200:])
    print(f"\n{ok} ok, {falhas} falharam, {pulados} pulados")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
