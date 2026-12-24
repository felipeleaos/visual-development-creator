#!/usr/bin/env python3
"""PDF de cartao com os defeitos mais comuns de arquivo recebido: sem sangria nem TrimBox,
fonte nao embutida, preto RGB em texto, preto composto em fio, imagem RGB em baixa resolucao."""

import sys
from pathlib import Path

from PIL import Image
from reportlab.lib.colors import CMYKColor
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

dest = Path(sys.argv[1] if len(sys.argv) > 1 else "problematico.pdf")
c = canvas.Canvas(str(dest), pagesize=(90 * mm, 50 * mm))
foto = Image.new("RGB", (60, 60), (200, 120, 40))  # 60 px em 20 mm = 76 ppi
c.drawImage(ImageReader(foto), 5 * mm, 25 * mm, 20 * mm, 20 * mm)
c.setFillColorRGB(0, 0, 0)  # preto RGB
c.setFont("Helvetica", 9)  # Helvetica padrao: nao embutida
c.drawString(30 * mm, 30 * mm, "Ana Luiza Conceicao")
c.setStrokeColor(CMYKColor(0.6, 0.5, 0.5, 1))  # preto composto
c.line(30 * mm, 27 * mm, 85 * mm, 27 * mm)
c.setFillColor(CMYKColor(1, 1, 1, 0.9))  # 390% de tinta
c.rect(0, 0, 90 * mm, 4 * mm, fill=1, stroke=0)
c.showPage()
c.save()
print(dest)
