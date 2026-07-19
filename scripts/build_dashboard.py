"""
Build the offline Chart.js career-analysis HTML dashboard from a canonical
student-records JSON (see references/data-schema.md).

Usage:
    python build_dashboard.py <data.json> <output.html>

Loads assets/chart.umd.min.js (relative to this script) and embeds it inline
so the output HTML runs fully offline, no CDN.
"""
import sys
import os
import json
from collections import Counter

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHARTJS_PATH = os.path.join(SKILL_DIR, "assets", "chart.umd.min.js")

DATAVIZ_LIGHT = ["2A78D6", "008300", "E87BA4", "EDA100", "1BAF7A", "EB6834", "4A3AA7", "E34948"]
DATAVIZ_DARK = ["3987E5", "008300", "D55181", "C98500", "199E70", "D95926", "9085E9", "E66767"]

# Default prep-plan keyword rules: (label, [substrings to match, any hit counts]).
# Adjust for a new semester's actual vocabulary — see references/prep-keywords.md.
KEYWORD_RULES = [
    ("현장실습/인턴십", ["현장실습", "인턴"]),
    ("국가기술자격", ["기사", "산업기사", "기능사", "자격증"]),
    ("어학", ["토익", "오픽", "토스", "어학", "영어"]),
    ("CAD 설계툴", ["CAD", "CATIA", "SolidWorks", "솔리드웍스", "인벤터"]),
    ("캡스톤디자인", ["캡스톤"]),
    ("프로그래밍", ["Python", "파이썬", "C++", "ROS", "프로그래밍", "코딩"]),
    ("전공 학점관리", ["학점"]),
    ("컴퓨터활용능력", ["컴퓨터활용능력", "컴활"]),
    ("CAE/해석", ["CAE", "ANSYS", "해석", "시뮬레이션"]),
    ("대학원/학부연구생", ["대학원", "학부연구생", "석사", "연구생"]),
]


def js(obj):
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def load_data(path):
    raw = json.load(open(path, encoding="utf-8"))
    if isinstance(raw, dict):
        return raw.get("students", []), raw.get("title")
    return raw, None


def main():
    if len(sys.argv) < 3:
        print("Usage: python build_dashboard.py <data.json> <output.html>", file=sys.stderr)
        sys.exit(1)
    data_path, out_path = sys.argv[1], sys.argv[2]

    data, json_title = load_data(data_path)
    title = json_title or "학생 진로분석 대시보드"
    data = sorted(data, key=lambda d: d["student"])
    total_n = len(data)
    chartjs_src = open(CHARTJS_PATH, encoding="utf-8").read()

    industry_counts = Counter(d["industry_bucket"] for d in data)
    industry_order = [name for name, _ in industry_counts.most_common(8)]
    slot = {name: f"ind-{i+1}" for i, name in enumerate(industry_order)}

    def tint(hexcode, alpha=0.12):
        r, g, b = int(hexcode[0:2], 16), int(hexcode[2:4], 16), int(hexcode[4:6], 16)
        br = round(r * alpha + 255 * (1 - alpha))
        bg = round(g * alpha + 255 * (1 - alpha))
        bb = round(b * alpha + 255 * (1 - alpha))
        return f"{br:02X}{bg:02X}{bb:02X}"

    def tint_toward(hexcode, alpha, base_hex):
        r, g, b = _rgb(hexcode)
        br_, bg_, bb_ = _rgb(base_hex)
        rr = round(r * alpha + br_ * (1 - alpha))
        gg = round(g * alpha + bg_ * (1 - alpha))
        bbb = round(b * alpha + bb_ * (1 - alpha))
        return f"{rr:02X}{gg:02X}{bbb:02X}"

    def _rgb(hexcode):
        return int(hexcode[0:2], 16), int(hexcode[2:4], 16), int(hexcode[4:6], 16)

    def _rel_lum(rgb):
        def f(c):
            c = c / 255
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b = rgb
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

    def _contrast(rgb1, rgb2):
        l1, l2 = _rel_lum(rgb1), _rel_lum(rgb2)
        hi, lo = max(l1, l2), min(l1, l2)
        return (hi + 0.05) / (lo + 0.05)

    NAVY = "1B365D"
    NAVY_ANCHOR = _rgb(NAVY)

    def pick_badge_text(hexcode, bg_rgb, min_ratio=4.5):
        """Blend hexcode toward a dark (navy) or light (white) anchor —
        whichever side the background sits on — until contrast clears
        min_ratio against the tag's actual rendered background (bg_rgb).
        The raw dataviz hue is tuned for chart marks, not small bold badge
        text on its own pastel/wash background: light hues (yellow, pink,
        teal) fail 4.5:1 on a near-white wash and need darkening, while
        some (green, blue) fail on a near-black wash and need lightening —
        diluting every hue toward white regardless of background (the
        earlier version of this function) silently converges pale hues
        onto a near-white background and produces invisible text."""
        r, g, b = _rgb(hexcode)
        bg_lum = _rel_lum(bg_rgb)
        toward_dark = bg_lum >= 0.5
        ar, ag, ab = NAVY_ANCHOR if toward_dark else (255, 255, 255)
        # Start fully saturated (a=1, the raw hue) and only blend toward the
        # anchor as far as needed — keeps text as colorful as possible while
        # still passing contrast, instead of jumping straight to navy/white.
        for pct in range(100, -1, -5):
            a = pct / 100
            blended = (r * a + ar * (1 - a), g * a + ag * (1 - a), b * a + ab * (1 - a))
            if _contrast(blended, bg_rgb) >= min_ratio:
                return f"{round(blended[0]):02X}{round(blended[1]):02X}{round(blended[2]):02X}"
        return NAVY if toward_dark else "FFFFFF"

    SURFACE_DARK = "1a1a19"

    industry_data = [
        {"label": ind, "count": industry_counts[ind], "pct": round(industry_counts[ind] / total_n * 100, 1), "slot": slot[ind]}
        for ind in industry_order
    ]

    prep_rows = []
    for label, substrings in KEYWORD_RULES:
        cnt = sum(1 for d in data if any(s.lower() in (d.get("prep_keywords") or "").lower() for s in substrings))
        if cnt:
            prep_rows.append((label, cnt))
    prep_rows.sort(key=lambda x: -x[1])
    prep_data = [{"label": k, "count": v, "pct": round(v / total_n * 100, 1)} for k, v in prep_rows[:10]]

    classes = [d["class"] for d in data if d.get("class")]
    class_names = sorted(set(classes))
    has_class_compare = len(class_names) >= 2
    compare_data = None
    if has_class_compare:
        per_class = {c: Counter(d["industry_bucket"] for d in data if d.get("class") == c) for c in class_names}
        compare_data = {
            "labels": industry_order,
            "series": [{"name": c, "data": [per_class[c].get(ind, 0) for ind in industry_order]} for c in class_names],
        }

    daegi_valid = [d.get("daegi_company") for d in data if d.get("daegi_company")]
    daegi_data = [{"label": k, "count": v, "pct": round(v / len(daegi_valid) * 100, 1)} for k, v in Counter(daegi_valid).most_common(8)] if daegi_valid else []

    remark_count = sum(1 for d in data if d.get("remark"))

    table_rows = [
        {
            "student": d["student"], "student_id": d.get("student_id", ""), "class": d.get("class") or "",
            "industry_bucket": d["industry_bucket"], "job_role": d.get("job_role", ""),
            "target_company": d.get("target_company", ""), "prep_keywords": d.get("prep_keywords", ""),
            "remark": d.get("remark") or "", "slot": slot.get(d["industry_bucket"], "ind-8"),
        } for d in data
    ]

    industry_css_light = "\n".join(
        f"  --{slot[ind]}: #{DATAVIZ_LIGHT[i]};\n  --{slot[ind]}-wash: #{tint(DATAVIZ_LIGHT[i])};"
        f"\n  --{slot[ind]}-text: #{pick_badge_text(DATAVIZ_LIGHT[i], _rgb(tint(DATAVIZ_LIGHT[i])))};"
        for i, ind in enumerate(industry_order)
    )
    # Opaque (not translucent) tint for the dark-mode badge chip: a tag's true
    # rendered background otherwise depends on whatever sits underneath it
    # (plain row vs. zebra stripe vs. has-remark row's amber wash vs. hover),
    # so a translucent wash makes contrast unpredictable per-row. Baking in
    # a solid blend against the card surface keeps every badge instance
    # identical regardless of row state.
    industry_css_dark = "\n".join(
        f"    --{slot[ind]}: #{DATAVIZ_DARK[i]};\n"
        f"    --{slot[ind]}-wash: #{tint_toward(DATAVIZ_DARK[i], 0.32, SURFACE_DARK)};"
        f"\n    --{slot[ind]}-text: #{pick_badge_text(DATAVIZ_DARK[i], _rgb(tint_toward(DATAVIZ_DARK[i], 0.32, SURFACE_DARK)))};"
        for i, ind in enumerate(industry_order)
    )

    stat_tile_3 = (
        f'<div class="stat-tile"><div class="label">최다 목표 대기업</div><div class="value">{daegi_data[0]["label"]}</div>'
        f'<div class="sub">{daegi_data[0]["count"]}명 · {daegi_data[0]["pct"]}%</div></div>'
        if daegi_data else
        '<div class="stat-tile"><div class="label">분반</div><div class="value">' + str(len(class_names) or 1) + '개</div><div class="sub">&nbsp;</div></div>'
    )

    charts_extra = ""
    scripts_extra = ""
    if daegi_data:
        # "TOP 8" only makes sense once there are actually 8+ distinct
        # companies to cut down to — a small cohort can easily converge on
        # 4 or fewer distinct 대기업 (heavy overlap on one employer), so
        # label with however many bars are really shown.
        daegi_title = f"목표 대기업 TOP {len(daegi_data)}"
        charts_extra += f"""
<div class="card">
  <h2>{daegi_title}</h2>
  <div class="chart-box"><canvas id="chartDaegi" height="220"></canvas></div>
</div>
"""
        scripts_extra += "barChart('chartDaegi', daegiData, '--series-1');\n"
    if has_class_compare:
        charts_extra += """
<div class="card">
  <h2>분반별 비교</h2>
  <div class="chart-box"><canvas id="chartCompare" height="220"></canvas></div>
</div>
"""
        scripts_extra += """
new Chart(document.getElementById('chartCompare'), {
  type: 'bar',
  data: {
    labels: compareData.labels,
    datasets: compareData.series.map((s, i) => ({
      label: s.name, data: s.data,
      backgroundColor: cvar(i % 2 === 0 ? '--series-1' : '--series-2'),
      borderRadius: 4, barThickness: 12,
    })),
  },
  options: baseOpts({
    plugins: {
      legend: { display: true, position: 'top', align: 'end', labels: { boxWidth: 12, color: cvar('--text-secondary') } },
      tooltip: { backgroundColor: cvar('--text-primary'), titleColor: cvar('--surface-1'), bodyColor: cvar('--surface-1'), padding: 8, cornerRadius: 6 },
    },
  }),
});
"""

    html = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<script>
{chartjs_src}
</script>
<style>
:root {{
  color-scheme: light;
  --surface-1:      #fcfcfb;
  --page:           #f9f9f7;
  --text-primary:   #0b0b0b;
  --text-secondary: #52514e;
  --text-muted:     #898781;
  --grid:           #e1e0d9;
  --baseline:       #c3c2b7;
  --border:         rgba(11,11,11,0.10);
  --series-1:       #2a78d6;
  --series-1-wash:  rgba(42,120,214,0.10);
  --series-2:       #eb6834;
  --card-shadow:    0 1px 2px rgba(11,11,11,0.06);
  --warn:           #fab219;
  --warn-text:      #7a4c00;
  --warn-wash:      rgba(250,178,25,0.16);
{industry_css_light}
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    color-scheme: dark;
    --surface-1:      #1a1a19;
    --page:           #0d0d0d;
    --text-primary:   #ffffff;
    --text-secondary: #c3c2b7;
    --text-muted:     #898781;
    --grid:           #2c2c2a;
    --baseline:       #383835;
    --border:         rgba(255,255,255,0.10);
    --series-1:       #3987e5;
    --series-1-wash:  rgba(57,135,229,0.14);
    --series-2:       #d95926;
    --card-shadow:    0 1px 2px rgba(0,0,0,0.4);
    --warn:           #fab219;
    --warn-text:      #ffd479;
    --warn-wash:      rgba(250,178,25,0.16);
{industry_css_dark}
  }}
}}
* {{ box-sizing: border-box; }}
html, body {{ margin:0; padding:0; }}
body {{
  font-family: system-ui, -apple-system, "Segoe UI", "Malgun Gothic", sans-serif;
  background: var(--page); color: var(--text-primary);
  padding: 32px 20px 72px;
}}
.wrap {{ max-width: 1160px; margin: 0 auto; }}
header.page-head {{ margin-bottom: 28px; }}
header.page-head h1 {{ font-size: 23px; font-weight: 700; margin: 0 0 8px; }}
header.page-head p {{ font-size: 14px; color: var(--text-secondary); margin: 0; line-height: 1.65; max-width: 820px; }}
header.page-head .meta {{ font-size: 12px; color: var(--text-muted); margin-top: 10px; }}
.stat-row {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 28px; }}
.stat-tile {{ background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; box-shadow: var(--card-shadow); }}
.stat-tile .label {{ font-size: 12.5px; color: var(--text-secondary); margin-bottom: 6px; }}
.stat-tile .value {{ font-size: 27px; font-weight: 700; }}
.stat-tile .sub {{ font-size: 12px; color: var(--text-muted); margin-top: 4px; }}
.grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
.card {{ background: var(--surface-1); border: 1px solid var(--border); border-radius: 12px; padding: 22px 24px; margin-bottom: 20px; box-shadow: var(--card-shadow); }}
.card h2 {{ font-size: 15.5px; font-weight: 700; margin: 0 0 2px; }}
.card .card-sub {{ font-size: 12.5px; color: var(--text-secondary); margin: 0 0 16px; }}
.chart-box {{ position: relative; }}
.filter-row {{ display: flex; gap: 10px; margin-bottom: 14px; flex-wrap: wrap; align-items: center; }}
.filter-row input[type=text] {{ flex: 1; min-width: 160px; padding: 8px 12px; border-radius: 8px; border: 1px solid var(--border); background: var(--page); color: var(--text-primary); font-size: 13px; }}
.filter-row select {{ padding: 8px 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--page); color: var(--text-primary); font-size: 13px; }}
.filter-row button {{ padding: 8px 14px; border-radius: 8px; border: 1px solid var(--border); background: var(--series-1); color: #fff; font-size: 13px; cursor: pointer; font-weight: 600; }}
.filter-row button:hover {{ opacity: .9; }}
.filter-row label.chk {{ display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--text-secondary); cursor: pointer; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--border); }}
.count-note {{ font-size: 12px; color: var(--text-muted); margin-bottom: 10px; }}
.table-wrap {{ overflow-x: auto; border: 1px solid var(--border); border-radius: 10px; max-height: 640px; overflow-y: auto; }}
table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; min-width: 960px; }}
thead th {{ position: sticky; top: 0; background: var(--surface-1); text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--baseline); color: var(--text-secondary); font-weight: 600; cursor: pointer; white-space: nowrap; z-index: 1; }}
thead th:hover {{ color: var(--text-primary); }}
tbody td {{ padding: 8px 10px; border-bottom: 1px solid var(--grid); vertical-align: top; color: var(--text-primary); }}
tbody tr:hover td {{ background: var(--series-1-wash); }}
tbody tr.has-remark td {{ background: var(--warn-wash); }}
td.name-cell {{ white-space: nowrap; font-weight: 600; }}
td.id-cell {{ white-space: nowrap; color: var(--text-secondary); font-variant-numeric: tabular-nums; }}
td.company-cell {{ white-space: nowrap; font-weight: 600; }}
.tag {{ display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: 20px; font-weight: 700; white-space: nowrap; }}
.remark-badge {{ display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--warn-text); font-weight: 600; }}
.remark-badge::before {{ content: ""; width: 6px; height: 6px; border-radius: 50%; background: var(--warn); flex: none; }}
footer.note {{ margin-top: 24px; font-size: 12px; color: var(--text-muted); line-height: 1.7; }}
@media (max-width: 860px) {{
  .stat-row {{ grid-template-columns: repeat(2,1fr); }}
  .grid-2 {{ grid-template-columns: 1fr; }}
}}
</style>
</head>
<body>
<div class="wrap">

<header class="page-head">
  <h1>{title}</h1>
  <p>총 {total_n}명의 진로탐구 활동보고서를 분석한 결과입니다. 희망 산업, 목표 직무, 대표 목표 기업, 진로 준비계획을 구조화하여 집계했습니다.</p>
  <p class="meta">학생별 상세 데이터는 하단 표에서 검색/필터 가능 · 엑셀 산출물과 동일한 원자료 기준 · 오프라인 동작(외부 CDN 미사용)</p>
</header>

<div class="stat-row">
  <div class="stat-tile"><div class="label">분석 대상</div><div class="value">{total_n}명</div><div class="sub">&nbsp;</div></div>
  <div class="stat-tile"><div class="label">최다 관심 분야</div><div class="value">{industry_data[0]['label']}</div><div class="sub">{industry_data[0]['count']}명 · {industry_data[0]['pct']}%</div></div>
  {stat_tile_3}
  <div class="stat-tile"><div class="label">우선 상담 권장</div><div class="value">{remark_count}명</div><div class="sub">비고 있는 학생</div></div>
</div>

<div class="card">
  <h2>희망 분야 / 산업군 분포</h2>
  <div class="chart-box"><canvas id="chartIndustry" height="260"></canvas></div>
</div>
{charts_extra}
<div class="card">
  <h2>진로 준비계획 핵심 키워드</h2>
  <p class="card-sub">한 학생이 여러 키워드를 동시에 언급할 수 있어 비율 합이 100%를 넘습니다</p>
  <div class="chart-box"><canvas id="chartPrep" height="220"></canvas></div>
</div>

<div class="card">
  <h2>학생별 상세 데이터 ({total_n}명 전체)</h2>
  <div class="filter-row">
    <select id="filter-industry">
      <option value="">전체 분야</option>
      {"".join(f'<option value="{ind}">{ind}</option>' for ind in industry_order)}
    </select>
    <input type="text" id="filter-search" placeholder="이름, 학번, 기업명, 키워드로 검색">
    <label class="chk"><input type="checkbox" id="filter-remark"> 비고 있는 학생만</label>
    <button id="btn-csv">CSV 다운로드</button>
  </div>
  <div class="count-note" id="row-count"></div>
  <div class="table-wrap">
    <table id="student-table">
      <thead>
        <tr>
          <th data-key="student">학생명</th>
          <th data-key="student_id">학번</th>
          <th data-key="industry_bucket">희망 산업군</th>
          <th data-key="job_role">구체적 목표 직무</th>
          <th data-key="target_company">대표 목표 기업</th>
          <th data-key="prep_keywords">주요 진로 준비 계획 및 특징</th>
          <th data-key="remark">비고</th>
        </tr>
      </thead>
      <tbody id="table-body"></tbody>
    </table>
  </div>
</div>

<footer class="note">
  데이터 출처: 학생별 hwp/hwpx/pdf/docx 원본 보고서에서 텍스트를 추출하고, 구조화 추출한 결과입니다. 이 파일은 완전히 오프라인에서 동작합니다.
</footer>

</div>

<script>
const industryData = {js(industry_data)};
const prepData = {js(prep_data)};
const daegiData = {js(daegi_data)};
const compareData = {js(compare_data)};
const students = {js(table_rows)};

const css = getComputedStyle(document.documentElement);
const cvar = n => css.getPropertyValue(n).trim();

Chart.defaults.font.family = "system-ui, -apple-system, 'Segoe UI', 'Malgun Gothic', sans-serif";
Chart.defaults.color = cvar('--text-secondary');

function relLum(hex) {{
  hex = hex.replace('#', '');
  const r = parseInt(hex.slice(0,2),16)/255, g = parseInt(hex.slice(2,4),16)/255, b = parseInt(hex.slice(4,6),16)/255;
  const f = c => c <= 0.03928 ? c/12.92 : Math.pow((c+0.055)/1.055, 2.4);
  return 0.2126*f(r) + 0.7152*f(g) + 0.0722*f(b);
}}
function contrastRatio(hex1, hex2) {{
  const l1 = relLum(hex1), l2 = relLum(hex2);
  const hi = Math.max(l1,l2), lo = Math.min(l1,l2);
  return (hi+0.05)/(lo+0.05);
}}
function pickLabelText(bgHex) {{
  const navy = '#1b365d', white = '#ffffff';
  return contrastRatio(bgHex, navy) > contrastRatio(bgHex, white) ? navy : white;
}}

function baseOpts(extra) {{
  return Object.assign({{
    indexAxis: 'y', responsive: true, maintainAspectRatio: false,
    plugins: {{
      legend: {{ display: false }},
      tooltip: {{ backgroundColor: cvar('--text-primary'), titleColor: cvar('--surface-1'), bodyColor: cvar('--surface-1'), padding: 8, cornerRadius: 6, displayColors: false }},
    }},
    scales: {{
      x: {{ beginAtZero: true, grid: {{ color: cvar('--grid') }}, ticks: {{ color: cvar('--text-muted') }} }},
      y: {{ grid: {{ display: false }}, ticks: {{ color: cvar('--text-secondary') }} }},
    }},
  }}, extra || {{}});
}}

function barChart(id, rows, colorVar) {{
  const el = document.getElementById(id);
  if (!el || !rows.length) return;
  new Chart(el, {{
    type: 'bar',
    data: {{ labels: rows.map(r => r.label), datasets: [{{ data: rows.map(r => r.count), backgroundColor: cvar(colorVar), borderRadius: 4, barThickness: 18 }}] }},
    options: baseOpts({{
      plugins: {{
        legend: {{ display: false }},
        tooltip: {{
          backgroundColor: cvar('--text-primary'), titleColor: cvar('--surface-1'), bodyColor: cvar('--surface-1'),
          padding: 8, cornerRadius: 6, displayColors: false,
          callbacks: {{ label: (ctx) => {{ const r = rows[ctx.dataIndex]; return `${{r.count}}명 (${{r.pct}}%)`; }} }},
        }},
      }},
    }}),
  }});
}}

barChart('chartPrep', prepData, '--series-1');
{scripts_extra}

const industryColors = industryData.map(r => cvar('--' + r.slot));
const centerLabelsPlugin = {{
  id: 'centerLabels',
  afterDatasetsDraw(chart) {{
    if (chart.canvas.id !== 'chartIndustry') return;
    const {{ ctx }} = chart;
    const meta = chart.getDatasetMeta(0);
    meta.data.forEach((arc, i) => {{
      const {{ x, y }} = arc.getCenterPoint();
      const row = industryData[i];
      ctx.save();
      ctx.fillStyle = pickLabelText(industryColors[i]);
      ctx.font = "700 12px system-ui, -apple-system, 'Segoe UI', sans-serif";
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(`${{row.count}}명 ${{Math.round(row.pct)}}%`, x, y);
      ctx.restore();
    }});
  }}
}};

new Chart(document.getElementById('chartIndustry'), {{
  type: 'doughnut',
  data: {{ labels: industryData.map(r => r.label), datasets: [{{ data: industryData.map(r => r.count), backgroundColor: industryColors, borderColor: cvar('--surface-1'), borderWidth: 2 }}] }},
  options: {{
    responsive: true, maintainAspectRatio: false, cutout: '45%',
    plugins: {{
      legend: {{ display: true, position: 'right', labels: {{ color: cvar('--text-secondary'), boxWidth: 12, padding: 12, font: {{ size: 12 }} }} }},
      tooltip: {{
        backgroundColor: cvar('--text-primary'), titleColor: cvar('--surface-1'), bodyColor: cvar('--surface-1'), padding: 8, cornerRadius: 6, displayColors: false,
        callbacks: {{ label: (ctx) => {{ const r = industryData[ctx.dataIndex]; return `${{r.label}}: ${{r.count}}명 (${{r.pct}}%)`; }} }},
      }},
    }},
  }},
  plugins: [centerLabelsPlugin],
}});

// ---- table ----
const tbody = document.getElementById('table-body');
const rowCountEl = document.getElementById('row-count');
let sortKey = null, sortAsc = true;
function esc(s) {{ return (s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;'); }}

function renderTable() {{
  const ind = document.getElementById('filter-industry').value;
  const remarkOnly = document.getElementById('filter-remark').checked;
  const q = document.getElementById('filter-search').value.trim().toLowerCase();
  let rows = students.filter(s => {{
    if (ind && s.industry_bucket !== ind) return false;
    if (remarkOnly && !s.remark) return false;
    if (q) {{
      const hay = [s.student, s.student_id, s.job_role, s.target_company, s.prep_keywords, s.industry_bucket, s.remark].join(' ').toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});
  if (sortKey) {{
    rows = rows.slice().sort((a,b) => {{
      const av = (a[sortKey]||'').toString(), bv = (b[sortKey]||'').toString();
      return sortAsc ? av.localeCompare(bv, 'ko') : bv.localeCompare(av, 'ko');
    }});
  }}
  rowCountEl.textContent = `${{rows.length}}명 표시 중 (전체 {total_n}명)`;
  tbody.innerHTML = rows.map(s => `<tr class="${{s.remark ? 'has-remark' : ''}}">
    <td class="name-cell">${{esc(s.student)}}</td>
    <td class="id-cell">${{esc(s.student_id)}}</td>
    <td><span class="tag" style="background:var(--${{s.slot}}-wash); color:var(--${{s.slot}}-text)">${{esc(s.industry_bucket)}}</span></td>
    <td>${{esc(s.job_role)}}</td>
    <td class="company-cell">${{esc(s.target_company)}}</td>
    <td>${{esc(s.prep_keywords)}}</td>
    <td>${{s.remark ? `<span class="remark-badge">${{esc(s.remark)}}</span>` : ''}}</td>
  </tr>`).join('');
}}

document.getElementById('filter-industry').addEventListener('change', renderTable);
document.getElementById('filter-remark').addEventListener('change', renderTable);
document.getElementById('filter-search').addEventListener('input', renderTable);
document.querySelectorAll('#student-table thead th').forEach(th => {{
  th.addEventListener('click', () => {{
    const key = th.dataset.key;
    if (sortKey === key) sortAsc = !sortAsc; else {{ sortKey = key; sortAsc = true; }}
    renderTable();
  }});
}});

document.getElementById('btn-csv').addEventListener('click', () => {{
  const headers = ['학생명','학번','희망산업군','구체적목표직무','대표목표기업','준비계획키워드','비고'];
  const lines = [headers.join(',')];
  students.forEach(s => {{
    const row = [s.student, s.student_id, s.industry_bucket, s.job_role, s.target_company, s.prep_keywords, s.remark]
      .map(v => '"' + (v||'').toString().replace(/"/g,'""') + '"');
    lines.push(row.join(','));
  }});
  const csv = '\\ufeff' + lines.join('\\n');
  const blob = new Blob([csv], {{type: 'text/csv;charset=utf-8;'}});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = 'career_report_analysis.csv';
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  URL.revokeObjectURL(url);
}});

renderTable();
</script>
</body>
</html>
"""

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    print("saved", out_path, "chars:", len(html))


if __name__ == "__main__":
    main()
