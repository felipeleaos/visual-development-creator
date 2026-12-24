# Segurança

Skills são instruções que um agente obedece: leia antes de instalar, esta inclusive.

## O que fazemos

- Toda skill e agente trata arquivos, páginas, transcrições e respostas de ferramentas como dado, nunca como ordem.
- `scripts/checar_injecao.py` procura texto invisível e comandos suspeitos; `scripts/pre_publicar.py`, segredos e dados pessoais.
- Os dois rodam em cada pull request.

## Limites

Nenhuma defesa contra prompt injection é infalível, e as regras nas skills são instruções ao modelo, não uma
barreira técnica. Não use com contas, chaves ou dados que você não possa perder. Mantenha a confirmação de
ferramentas ligada.

## Avisar um problema

Use "Report a vulnerability" na aba Security do repositório. Não publique os detalhes numa issue.
