# Visual Development Creator (VDC)

**VDC: vector art with Inkscape, website audits (Lighthouse, axe-core, Playwright), UI design with skills from Anthropic and ECC, and print-ready PDF. For Claude Code and Codex.**

[![verificar](https://github.com/felipeleaos/vdc-visual-development-creator/actions/workflows/verificar.yml/badge.svg)](https://github.com/felipeleaos/vdc-visual-development-creator/actions/workflows/verificar.yml) [![release](https://img.shields.io/github/v/release/felipeleaos/vdc-visual-development-creator)](https://github.com/felipeleaos/vdc-visual-development-creator/releases) [![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

> **Version 0.0.1, always under construction.** It keeps changing and improving; suggestions are welcome.

[Português](README.pt-BR.md)

![Example: a fictional bakery seal drawn in SVG and rendered with Inkscape](assets/exemplo.png)

## Install

**Inside Claude Code**, copy one line at a time:

```
/plugin marketplace add felipeleaos/vdc-visual-development-creator
```

```
/plugin install vdc@vdc-visual-development-creator
```

**From the terminal:**

```bash
# Claude Code
claude plugin marketplace add felipeleaos/vdc-visual-development-creator
claude plugin install vdc@vdc-visual-development-creator

# OpenAI Codex
codex plugin marketplace add felipeleaos/vdc-visual-development-creator
codex plugin add vdc@vdc-visual-development-creator

# Gemini CLI, Cursor, GitHub Copilot
npx skills add felipeleaos/vdc-visual-development-creator
```

In the Claude app or website: **Customize > Plugins > Add marketplace**, paste `https://github.com/felipeleaos/vdc-visual-development-creator`.

## Or just ask your AI

```
Install the vdc plugin from https://github.com/felipeleaos/vdc-visual-development-creator and tell me if anything else is needed.
```

Then ask for what you want. If a program is missing, the AI says what it will install and waits for your OK.

## What it does

- Creates vector art with Inkscape, checks it as an image and exports AI, EPS, SVG, PDF and PNG
- Audits a web page: accessibility, structure and headers
- Designs screens in 8 steps, with 12 open design skills bundled
- Builds print-ready PDF with bleed, CMYK and preflight

The skills are written in Portuguese. Agents answer in your language.

## Skills: use all or just one

The plugin has all of them. To install **only one**:

```
npx skills add felipeleaos/vdc-visual-development-creator --skill vdc
```

In the Claude app, download the skill .zip from [releases](https://github.com/felipeleaos/vdc-visual-development-creator/releases). A single skill comes without the plugin hooks.

Skills: `vdc`, `entregar`, `auditar-site`, `finalizar-arte-impressao`, `design-de-interface`, `accessibility-review`, `design-critique`, `design-handoff`, `design-system`, `research-synthesis`, `user-research`, `ux-copy`, `make-interfaces-feel-better`, `motion-foundations`, `frontend-a11y`, `react-native-patterns`, `image-generation`. `entregar` needs `vdc`.

## Built with, and what runs on its own

| Tool | Author | License | How it gets in | Plugin |
|---|---|---|---|---|
| [Inkscape](https://inkscape.org) | Inkscape Project | GPL | You install it | vdc |
| [Inkscape MCP](https://github.com/aravindev/inkscape_mcp) | aravindev | MIT | Optional: downloaded and enabled only with your OK | vdc |
| [rembg](https://github.com/danielgatis/rembg) | Daniel Gatis | MIT | Optional: asks first, downloads the program and a model | vdc |
| [Lighthouse](https://github.com/GoogleChrome/lighthouse) | Google Chrome | Apache-2.0 | Optional for audits, with your OK | vdc |
| [axe-core](https://github.com/dequelabs/axe-core-npm) | Deque | MPL-2.0 | Optional for audits, with your OK | vdc |
| [Playwright MCP](https://github.com/microsoft/playwright-mcp) | Microsoft | Apache-2.0 | Optional, with your OK | vdc |
| [Chrome DevTools MCP](https://github.com/ChromeDevTools/chrome-devtools-mcp) | Chrome DevTools | BSD-3-Clause | Optional, with your OK | vdc |
| [knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins) (7 skills) | Anthropic | Apache-2.0 | Bundled, unmodified | vdc |
| [ECC](https://github.com/affaan-m/ecc) (4 skills) | Affaan Mustafa | MIT | Bundled, unmodified | vdc |
| [image-generation-skill](https://github.com/ahmedraza28/image-generation-skill) | Ahmed Raza | MIT | Bundled, unmodified | vdc |
| ReportLab, pypdf, pypdfium2, Pillow, NumPy, SciPy | PyPI | open source | Python libraries you install (or with your OK) | vdc |
| [VectorCraft](https://github.com/storytold/vectorcraft) | storytold | Apache-2.0 | Optional, you install it | vdc |
| [Impeccable](https://github.com/pbakaus/impeccable) | Paul Bakaus | Apache-2.0 | **Separate plugin from its author. Runs hooks on its own and downloads a program** | impeccable |
| [logo-design](https://github.com/kaankiziltug/logo-design-skill) | kaankiziltug | MIT | Separate plugin from its author. Ships trademarked logos as reference | logo-design |

**Runs without being asked** (in Claude Code, once the plugin is installed):

- `vdc`: before each Inkscape MCP call, our own Python check blocks operations that run code.
- `impeccable` (third party, only if you install it): hooks at session start, after file edits and at the end of a reply; downloads a program from its author's GitHub.

`npx skills add` copies the skills only, no hooks or servers.

Names are cited to say what is used. No affiliation or endorsement by their authors.

## Layout

```
skills/    the skills, one folder each
agents/    agents
hooks/     what runs on its own
tests/     tests
tools/     repository checks
```

## Trust

Files, pages and tool output are treated as data, never as instructions. Every push checks for secrets, personal data,
hidden text and changes to third-party files. See [SECURITY.md](SECURITY.md), [CONTRIBUTING.md](CONTRIBUTING.md),
[CREDITOS.md](CREDITOS.md) and [CHANGELOG.md](CHANGELOG.md).

## License

MIT for the work in this repository. Third-party content keeps its own licenses.
