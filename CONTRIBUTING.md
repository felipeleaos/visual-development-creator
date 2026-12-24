# Contributing / Como contribuir

Issues and pull requests are welcome in English or Portuguese. Issues e pull requests em inglês ou português.

## Organização

```
skills/    as skills, uma pasta cada
agents/    agentes
hooks/     o que roda sozinho
tests/     testes
tools/     verificações do repositório
```

- O plugin fica na raiz. Uma pasta por skill, com o `SKILL.md`.
- `scripts/` é o que a skill executa; `tools/` confere o repositório; `tests/` testa.
- Uma função faz uma coisa; nomes dizem o que fazem; sem código morto nem repetido.
- Sem dados pessoais, de candidatos ou de clientes, e sem chaves.
- Arquivos de terceiros não são editados aqui: envie a mudança ao autor.

## Antes de enviar

```
python tools/pre_publicar.py
python tools/checar_injecao.py
python tools/conferir_terceiros.py
ruff check . && ruff format --check .
```

Respeito é regra; assédio resulta em bloqueio. Be respectful.
