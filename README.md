# career-report-dashboard

A [Claude Code](https://claude.com/claude-code) skill that turns a folder of
student career-exploration reports (진로탐구 보고서 / 전공진로탐구 활동보고서 —
one hwp/hwpx/pdf/docx file per student, optionally grouped by class) into:

1. An **Excel workbook** with a summary tab (industry doughnut chart + target
   company TOP-8 tables) and a per-student detail tab.
2. An **offline HTML dashboard** (Chart.js bundled locally, no network needed)
   with search, sort, filters, and CSV export — in a matching "Classic Navy"
   design.

It also includes a standalone `.hwp` text extractor that works without a
working `pyhwp` install.

## Install

Copy this folder into your Claude Code skills directory:

- Personal (all projects): `~/.claude/skills/career-report-dashboard`
- Project-scoped: `<project>/.claude/skills/career-report-dashboard`

```bash
git clone https://github.com/04michael4/career-report-dashboard.git \
  ~/.claude/skills/career-report-dashboard
```

Claude Code will pick it up automatically — no build step required.

## Usage

Point Claude Code at a folder of student reports and ask it to analyze them
into an Excel/dashboard, e.g. "이 폴더 학생 보고서로 엑셀/대시보드 만들어줘".
See `SKILL.md` for the full workflow and `references/` for the data schema,
category taxonomy, and design spec.

## License

MIT
