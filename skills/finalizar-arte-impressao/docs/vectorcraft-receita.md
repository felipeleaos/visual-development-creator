# Vector Craft como motor de arte vetorial (fase 2, testado em 17/10/2026)

Use apenas quando a peca for montada em vetor (arquivo do cliente em SVG/PDF/AI ou layout a partir de
texto). Para artes reconstruidas por geracao de imagem, o caminho continua sendo `pp finalizar`.

Versao testada: VectorCraft 0.12.0 (`vectorcraft-cli`, compilado do codigo-fonte; o release MSI para
Windows instala `C:\Program Files\VectorCraft\vectorcraft-cli.exe`). Fixe a versao e rode o preflight a
cada atualizacao.

## Receita verificada (cartao 90x50 mm, sangria 3 mm, PDF/X-4, preto so no K)

```bash
VC="/c/Program Files/VectorCraft/vectorcraft-cli.exe"
"$VC" run \
 --cmd color.loadProfile --params '{"path":"C:/caminho/arte-para-grafica/icc/ISOcoated_v2_eci.icc"}' \
 --cmd edit.colorSettings --params '{"cmyk":"<nome do perfil devolvido pelo passo anterior>"}' \
 --cmd file.new --params '{"width":"90 mm","height":"50 mm","bleed":8.504,"colorMode":"rgb"}' \
 ... comandos de desenho (shape.*, text.create, file.place) ... \
 --cmd file.documentColorMode --params '{"mode":"cmyk","convert":true,"grays":"black"}' \
 --cmd document.exportPdf --params '{"path":"saida.pdf","standard":"pdfX4","marks":{"trim":true},"bleed":{"useDocument":true},"output":{"conversion":"destination","destination":"<perfil>","outputIntent":"<perfil>"}}'
"$PP" preflight saida.pdf --produto cartao_visita
```

## O que o teste mostrou

| Configuracao | Preto do texto no PDF | Preflight |
|---|---|---|
| `grays` padrao (`profile`) | C83 M72 Y45 K100 (preto de 4 cores, bug #421) | ALERTA preto texto |
| `grays: "black"` | 0/0/0/100 | APROVADO |

Nos dois casos: TrimBox 90x50 mm, BleedBox 3 mm, fonte embutida (subconjunto), OutputIntent FOGRA39.

Regras: `grays: "black"` e obrigatorio; escolher o perfil sozinho nao converte o documento (issue #1242),
entao `file.documentColorMode` com `convert: true` tambem e obrigatorio; o preflight do arte-para-grafica
e o juiz final, nunca o proprio Vector Craft.
