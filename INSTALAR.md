# Como instalar o vdc

Antes, veja [o que vem de terceiros e o que roda sozinho](README.pt-BR.md).

## Claude Code

```
/plugin marketplace add felipeleaos/vdc-visual-development-creator
```

```
/plugin install vdc@vdc-visual-development-creator
```

Pelo terminal: `claude plugin marketplace add felipeleaos/vdc-visual-development-creator` e `claude plugin install vdc@vdc-visual-development-creator`.
Atualizar: `claude plugin marketplace update vdc-visual-development-creator` e `claude plugin update vdc@vdc-visual-development-creator`.

## Claude no site, app e Cowork

**Customize > Plugins > Add marketplace**, cole `https://github.com/felipeleaos/vdc-visual-development-creator` e instale.
Uma skill só: baixe o .zip na página de [releases](https://github.com/felipeleaos/vdc-visual-development-creator/releases) e envie em
**Plugins > Add > Upload plugin** ou **Customize > Skills > Upload a skill**. Precisa de execução de código ligada.
Skills que usam programas do seu computador pedem Claude Code ou Cowork.

## OpenAI Codex

```
codex plugin marketplace add felipeleaos/vdc-visual-development-creator
codex plugin add vdc@vdc-visual-development-creator
```

## Gemini CLI, Cursor, GitHub Copilot e outros

```
npx skills add felipeleaos/vdc-visual-development-creator -a gemini-cli -a cursor -a github-copilot
```

Sem Node: copie a pasta de cada skill para `~/.agents/skills/` (Gemini CLI e Codex), `~/.claude/skills/` (Claude)
ou `~/.copilot/skills/` (Copilot).

Skills: accessibility-review, auditar-site, design-critique, design-de-interface, design-handoff, design-system, entregar, finalizar-arte-impressao, frontend-a11y, image-generation, make-interfaces-feel-better, motion-foundations, react-native-patterns, research-synthesis, user-research, ux-copy, vdc.

## O que foi testado

Claude Code e Codex CLI, a partir de pasta local. Site e app do Claude, Gemini CLI, Cursor e Copilot seguem a
documentação e não foram executados.
