"""
Build the "Classic Navy" career-analysis Excel workbook from a canonical
student-records JSON (see references/data-schema.md).

Usage:
    python build_excel.py <data.json> <output.xlsx> [title]

<data.json> is either a JSON array of student records, or an object
{"title": "...", "students": [...]}. `title` (CLI arg) overrides both.
"""
import sys
import json
import math
from collections import Counter
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import DoughnutChart, Reference
from openpyxl.chart.series import DataPoint
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.shapes import GraphicalProperties

FONT_NAME = "Arial"
NAVY = "1B365D"
LIGHT_BLUE_HILITE = "F0F4F8"
ZEBRA_EVEN = "F9FAFB"
ZEBRA_ODD = "FFFFFF"
BORDER_GRAY = "D9D9D9"

# Fixed-order dataviz categorical palette (8 CVD-safe hues, never cycled —
# assign to whichever categories appear this run, most-common first).
DATAVIZ_HUES = ["2A78D6", "008300", "E87BA4", "EDA100", "1BAF7A", "EB6834", "4A3AA7", "E34948"]


def badge_tint(hue_hex, alpha=0.12):
    r, g, b = int(hue_hex[0:2], 16), int(hue_hex[2:4], 16), int(hue_hex[4:6], 16)
    br = round(r * alpha + 255 * (1 - alpha))
    bgc = round(g * alpha + 255 * (1 - alpha))
    bb = round(b * alpha + 255 * (1 - alpha))
    return f"{br:02X}{bgc:02X}{bb:02X}"


def _rel_lum(hex6):
    def f(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = int(hex6[0:2], 16), int(hex6[2:4], 16), int(hex6[4:6], 16)
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _contrast(hex1, hex2):
    l1, l2 = _rel_lum(hex1), _rel_lum(hex2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def badge_text(bg_hex):
    return NAVY if _contrast(bg_hex, NAVY) > _contrast(bg_hex, "FFFFFF") else "FFFFFF"


def load_data(path):
    raw = json.load(open(path, encoding="utf-8"))
    if isinstance(raw, dict):
        return raw.get("students", []), raw.get("title")
    return raw, None


def main():
    if len(sys.argv) < 3:
        print("Usage: python build_excel.py <data.json> <output.xlsx> [title]", file=sys.stderr)
        sys.exit(1)
    data_path, out_path = sys.argv[1], sys.argv[2]
    cli_title = sys.argv[3] if len(sys.argv) > 3 else None

    data, json_title = load_data(data_path)
    data.sort(key=lambda d: d["student"])
    title = cli_title or json_title or "학생 진로 현황 요약"
    total_n = len(data)

    industry_counts = Counter(d["industry_bucket"] for d in data)
    ordered_industries = [name for name, _ in industry_counts.most_common(8)]
    if len(industry_counts) > 8:
        print(f"WARNING: {len(industry_counts)} distinct industry_bucket values found; "
              f"only the top 8 by count get a chart slice/table row. Consider consolidating "
              f"rare categories into a shared 'other' bucket before re-running.", file=sys.stderr)
    INDUSTRY_STYLE = {}
    for i, name in enumerate(ordered_industries):
        tint = badge_tint(DATAVIZ_HUES[i])
        INDUSTRY_STYLE[name] = {"hue": DATAVIZ_HUES[i], "badge": tint, "text": badge_text(tint)}

    thin = Side(style="thin", color=BORDER_GRAY)
    cell_border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_font = Font(name=FONT_NAME, size=11, bold=True, color="FFFFFF")
    # The 희망 분야 (산업군) summary is the headline table on this sheet — a
    # size step up from the 목표기업 TOP N tables below it keeps it reading
    # as the primary table rather than same-weight supporting detail.
    industry_header_font = Font(name=FONT_NAME, size=12, bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor=NAVY)
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left_wrap = Alignment(horizontal="left", vertical="center", wrap_text=True)

    def weighted_len(s):
        return sum(2 if ("가" <= ch <= "힣" or "㄰" <= ch <= "㆏") else 1 for ch in str(s))

    def _wrap_line_count(text, chars_per_line):
        """Greedy word-wrap simulation (wraps at spaces, like Excel's own
        Wrap Text). Dividing total length by chars-per-line (the previous
        approach) assumes every line fills perfectly, but real word-wrapped
        text leaves leftover space at each break — e.g. three comma-separated
        phrases of uneven length need 3 lines even though their combined
        length would "fit" 2 lines on paper. That mismatch is what let real
        rows render taller than estimated and clip text at the bottom."""
        words = str(text).split(" ")
        lines, cur = 1, 0
        for word in words:
            wlen = weighted_len(word)
            if wlen > chars_per_line:
                if cur > 0:
                    lines += 1
                lines += math.ceil(wlen / chars_per_line) - 1
                cur = wlen % chars_per_line or chars_per_line
                continue
            sep = 1 if cur > 0 else 0
            if cur + sep + wlen > chars_per_line:
                lines += 1
                cur = wlen
            else:
                cur += sep + wlen
        return max(1, lines)

    def row_height_for(texts_widths):
        max_lines = 1
        for text, w in texts_widths:
            # Conservative chars-per-line: column width units run wider than
            # the rendered glyph width of Arial 10.5 accounts for, so this is
            # deliberately lower than a literal unit conversion — better to
            # slightly over-estimate a row's height than clip its content.
            chars_per_line = max(4, w * 1.3)
            lines = _wrap_line_count(text, chars_per_line)
            max_lines = max(max_lines, lines)
        # Calibrated against Microsoft Excel's own AutoFit output at this
        # font/size (Arial 10.5, wrap text): height(n_lines) ≈ 7.5*(n+1)pt.
        return max(22, round(7.5 * (max_lines + 1), 1))

    wb = Workbook()

    # ============ Sheet 1: 진로 현황 요약 ============
    ws1 = wb.active
    ws1.title = "진로 현황 요약"
    ws1.sheet_view.showGridLines = True

    ws1.merge_cells("A1:E1")
    ws1["A1"] = title
    ws1["A1"].font = Font(name=FONT_NAME, size=14, bold=True, color="FFFFFF")
    ws1["A1"].fill = header_fill
    ws1["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws1.row_dimensions[1].height = 30
    ws1.row_dimensions[2].height = 8  # spacer

    HEADER_ROW = 3
    for col, h in enumerate(["희망 분야 (산업군)", "학생 수", "비율"], start=1):
        c = ws1.cell(row=HEADER_ROW, column=col, value=h)
        c.font = industry_header_font
        c.fill = header_fill
        c.border = cell_border
        c.alignment = center
    ws1.row_dimensions[HEADER_ROW].height = 27

    first_data_row = HEADER_ROW + 1
    total_row = first_data_row + len(ordered_industries)
    r = first_data_row
    for ind in ordered_industries:
        style = INDUSTRY_STYLE[ind]
        cnt = industry_counts[ind]
        ws1.cell(row=r, column=1, value=ind)
        ws1.cell(row=r, column=2, value=cnt)
        ws1.cell(row=r, column=3, value=f"=B{r}/$B${total_row}")
        ws1.cell(row=r, column=1).font = Font(name=FONT_NAME, size=11.5, bold=True, color=style["text"])
        ws1.cell(row=r, column=1).fill = PatternFill("solid", fgColor=style["badge"])
        ws1.cell(row=r, column=1).alignment = Alignment(horizontal="left", vertical="center", indent=1)
        zebra = ZEBRA_EVEN if (r - first_data_row) % 2 == 1 else ZEBRA_ODD
        for col in (2, 3):
            cc = ws1.cell(row=r, column=col)
            cc.font = Font(name=FONT_NAME, size=11.5)
            cc.fill = PatternFill("solid", fgColor=zebra)
            cc.alignment = center
        ws1.cell(row=r, column=3).number_format = "0.0%"
        for col in range(1, 4):
            ws1.cell(row=r, column=col).border = cell_border
        ws1.row_dimensions[r].height = 23
        r += 1

    assert total_row == r
    ws1.cell(row=total_row, column=1, value="총계")
    ws1.cell(row=total_row, column=2, value=f"=SUM(B{first_data_row}:B{total_row - 1})")
    ws1.cell(row=total_row, column=3, value=f"=SUM(C{first_data_row}:C{total_row - 1})")
    ws1.cell(row=total_row, column=3).number_format = "0.0%"
    for col in range(1, 4):
        cc = ws1.cell(row=total_row, column=col)
        cc.font = Font(name=FONT_NAME, size=12, bold=True, color=NAVY)
        cc.fill = PatternFill("solid", fgColor=LIGHT_BLUE_HILITE)
        cc.border = Border(left=thin, right=thin, top=Side(style="medium", color=NAVY), bottom=Side(style="medium", color=NAVY))
        cc.alignment = center
    ws1.row_dimensions[total_row].height = 25

    ws1.column_dimensions["A"].width = 24
    ws1.column_dimensions["B"].width = 12
    ws1.column_dimensions["C"].width = 12
    ws1.column_dimensions["D"].width = 3

    class_counts = Counter(d["class"] for d in data if d.get("class"))
    if class_counts:
        breakdown = " + ".join(f"{cls} {cnt}명" for cls, cnt in class_counts.items())
        footnote_text = f"* 작성 기준: 총 {total_n}명 ({breakdown}), 학생 진로탐구 활동보고서 전수 분석"
    else:
        footnote_text = f"* 작성 기준: 총 {total_n}명, 학생 진로탐구 활동보고서 전수 분석"
    footnote_row = total_row + 2
    ws1.cell(row=footnote_row, column=1, value=footnote_text)
    ws1.cell(row=footnote_row, column=1).font = Font(name=FONT_NAME, size=9, italic=True, color="898781")

    # Doughnut chart
    chart = DoughnutChart()
    chart.title = "희망 산업군 분포"
    chart.height = 3 * 2.54   # 5x3 in inches (openpyxl chart dimensions are in cm)
    chart.width = 5 * 2.54
    chart.style = 10
    data_ref = Reference(ws1, min_col=2, min_row=HEADER_ROW, max_row=total_row - 1)
    cats_ref = Reference(ws1, min_col=1, min_row=first_data_row, max_row=total_row - 1)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats_ref)
    chart.dataLabels = DataLabelList()
    chart.dataLabels.showCatName = False
    chart.dataLabels.showPercent = False
    series = chart.series[0]
    series.dPt = []
    for i, ind in enumerate(ordered_industries):
        dpt = DataPoint(idx=i)
        dpt.graphicalProperties = GraphicalProperties(solidFill=INDUSTRY_STYLE[ind]["hue"])
        series.dPt.append(dpt)
    ws1.add_chart(chart, "E3")

    chart_labels = []  # (idx, "N명 P%", text_hex) for post-save XML injection
    for i, ind in enumerate(ordered_industries):
        cnt = industry_counts[ind]
        pct = round(cnt / total_n * 100)
        text_hex = badge_text(INDUSTRY_STYLE[ind]["hue"])
        chart_labels.append((i, f"{cnt}명 {pct}%", text_hex))

    # ---- 목표 대기업 / 중견기업 TOP 8 tables (below the chart) ----
    daegi_valid = [d.get("daegi_company") for d in data if d.get("daegi_company")]
    jung_valid = [d.get("junggyun_company") for d in data if d.get("junggyun_company")]
    daegi_counts = Counter(daegi_valid).most_common(8)
    jung_counts = Counter(jung_valid).most_common(8)

    chart_height_pt = chart.height * 28.3465
    cum = 0.0
    chart_bottom_row = HEADER_ROW
    for rr in range(HEADER_ROW, 200):
        h = ws1.row_dimensions[rr].height or 15
        cum += h
        if cum >= chart_height_pt:
            chart_bottom_row = rr
            break
    company_table_row = max(chart_bottom_row, footnote_row) + 3

    def build_company_table(ws, start_row, start_col, base_title, rows, valid_n, distinct_n):
        # "TOP 8" only makes sense when there are actually 8+ distinct companies
        # to cut down to; a 10-student run might only have 4 distinct 대기업
        # (heavy overlap on 현대자동차 등), so label with however many rows are
        # really shown instead of a hardcoded, sometimes-misleading "TOP 8".
        shown_n = len(rows)
        table_title = f"{base_title} TOP {shown_n}" if shown_n else f"{base_title} TOP 8"
        ws.cell(row=start_row, column=start_col, value=table_title)
        ws.cell(row=start_row, column=start_col).font = Font(name=FONT_NAME, size=12, bold=True, color=NAVY)
        ws.row_dimensions[start_row].height = 20

        hdr_row = start_row + 1
        for j, h in enumerate(["기업명", "관심 학생 수", "비율"]):
            c = ws.cell(row=hdr_row, column=start_col + j, value=h)
            c.font = header_font
            c.fill = header_fill
            c.border = cell_border
            c.alignment = center
        ws.row_dimensions[hdr_row].height = 22

        if not rows:
            ws.cell(row=hdr_row + 1, column=start_col, value="(데이터 없음)")
            ws.cell(row=hdr_row + 1, column=start_col).font = Font(name=FONT_NAME, size=10, italic=True, color="898781")
            return hdr_row + 1

        for k, (name, cnt) in enumerate(rows):
            r_ = hdr_row + 1 + k
            ws.cell(row=r_, column=start_col, value=name)
            ws.cell(row=r_, column=start_col + 1, value=cnt)
            ws.cell(row=r_, column=start_col + 2, value=cnt / valid_n)
            zebra = ZEBRA_EVEN if k % 2 == 1 else ZEBRA_ODD
            for j in range(3):
                c = ws.cell(row=r_, column=start_col + j)
                c.font = Font(name=FONT_NAME, size=10.5)
                c.fill = PatternFill("solid", fgColor=zebra)
                c.border = cell_border
                c.alignment = center if j != 0 else Alignment(horizontal="left", vertical="center", indent=1)
            ws.cell(row=r_, column=start_col + 2).number_format = "0.0%"
            ws.row_dimensions[r_].height = 19

        note_row = hdr_row + 1 + len(rows)
        note = (f"* 실명 기재 {valid_n}명 중 서로 다른 {distinct_n}개 기업 언급, 상위 {shown_n}개만 표시"
                if distinct_n > shown_n else
                f"* 실명 기재 {valid_n}명 중 서로 다른 {distinct_n}개 기업 언급, 전체 표시")
        ws.cell(row=note_row, column=start_col, value=note)
        ws.cell(row=note_row, column=start_col).font = Font(name=FONT_NAME, size=8.5, italic=True, color="898781")
        return note_row

    build_company_table(ws1, company_table_row, 1, "목표 대기업", daegi_counts, len(daegi_valid), len(set(daegi_valid)))
    build_company_table(ws1, company_table_row, 5, "목표 중견기업", jung_counts, len(jung_valid), len(set(jung_valid)))

    for col in ("A", "E"):
        ws1.column_dimensions[col].width = max(ws1.column_dimensions[col].width or 0, 20)
    for col in ("B", "C", "F", "G"):
        ws1.column_dimensions[col].width = max(ws1.column_dimensions[col].width or 0, 12)

    # ============ Sheet 2: 학생별 상세 데이터 ============
    ws2 = wb.create_sheet("학생별 상세 데이터")
    ws2.sheet_view.showGridLines = True

    headers2 = ["학생명", "학번", "희망 산업군", "구체적 목표 직무", "대표 목표 기업", "주요 진로 준비 계획 및 특징", "비고"]
    ws2.append(headers2)
    for col in range(1, len(headers2) + 1):
        c = ws2.cell(row=1, column=col)
        c.font = header_font
        c.fill = header_fill
        c.border = cell_border
        c.alignment = center
    ws2.row_dimensions[1].height = 26

    col_widths = {1: 11, 2: 13, 3: 15, 4: 27, 5: 20, 6: 45, 7: 30}

    # 학생명/학번/희망 산업군/대표 목표 기업은 내용이 길어도 항상 한 줄로
    # 보여야 하는 식별용 필드다 (wrap_text=True 였을 때 "현대자동차(로보틱스랩)"
    # 같은 긴 회사명이 실제 Excel에서 2줄로 접혀 보이는 문제가 있었음).
    # wrap을 끄는 대신, 잘리지 않도록 실제 값 길이에 맞춰 열 너비를 넓힌다.
    NOWRAP_FIELD_BY_COL = {1: "student", 2: "student_id", 3: "industry_bucket", 5: "target_company"}
    for col, field in NOWRAP_FIELD_BY_COL.items():
        longest = max(
            [weighted_len(headers2[col - 1])] +
            [weighted_len(d.get(field) or "") for d in data]
        )
        col_widths[col] = max(col_widths[col], round(longest / 1.3 + 3.0, 1))

    center_nowrap = Alignment(horizontal="center", vertical="center", wrap_text=False)
    industry_nowrap = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=False)

    for i, d in enumerate(data, start=1):
        remark = d.get("remark") or ""
        industry = d["industry_bucket"]
        row_vals = [d["student"], d.get("student_id", ""), industry, d["job_role"],
                    d.get("target_company", ""), d["prep_keywords"], remark]
        ws2.append(row_vals)
        r_ = i + 1
        zebra = ZEBRA_EVEN if r_ % 2 == 0 else ZEBRA_ODD
        for col in range(1, len(headers2) + 1):
            c = ws2.cell(row=r_, column=col)
            c.font = Font(name=FONT_NAME, size=10.5)
            c.border = cell_border
            if col in (1, 2, 5):
                c.alignment = center_nowrap
                c.fill = PatternFill("solid", fgColor=zebra)
            elif col == 3:
                style = INDUSTRY_STYLE.get(industry, {"badge": "F0F0F0", "text": "555555"})
                c.font = Font(name=FONT_NAME, size=10.5, bold=True, color=style["text"])
                c.fill = PatternFill("solid", fgColor=style["badge"])
                c.alignment = industry_nowrap
            else:
                c.alignment = left_wrap
                c.fill = PatternFill("solid", fgColor=zebra)
        ws2.row_dimensions[r_].height = row_height_for([
            (d["job_role"], col_widths[4]),
            (d["prep_keywords"], col_widths[6]),
            (remark, col_widths[7]),
        ])

    for col, w in col_widths.items():
        ws2.column_dimensions[get_column_letter(col)].width = w

    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = f"A1:G{len(data) + 1}"

    wb.save(out_path)
    # Must run before _patch_chart_labels: this reopens/resaves via openpyxl,
    # which would silently discard _patch_chart_labels' hand-injected chart
    # XML (openpyxl's chart object model can't represent it, so a later
    # round-trip regenerates chart1.xml from scratch and drops it).
    # This is the hard requirement, not a nice-to-have: every cell in
    # "학생별 상세 데이터" must render fully, with nothing clipped — so this
    # loops against Excel's own AutoFit until it converges instead of taking
    # a single best-effort pass (see the function's own docstring for why a
    # single pass previously slipped through with rows still too short).
    _refine_dimensions_via_excel(out_path, "학생별 상세 데이터", first_row=2, last_row=len(data) + 1,
                                  nowrap_cols=list(NOWRAP_FIELD_BY_COL))
    _patch_chart_labels(out_path, chart_labels)
    print("saved", out_path)
    print("industries:", ordered_industries, "total_row=", total_row)


def _refine_dimensions_via_excel(path, sheet_name, first_row, last_row, nowrap_cols, max_rounds=3, timeout=45):
    """Hard requirement, not a nice-to-have: no cell in `sheet_name` may ever
    render clipped. No pure-Python estimate — including the word-wrap
    simulation and weighted_len() width heuristic above — can perfectly
    predict real Arial glyph widths/wrapped line counts, so this measures
    against Microsoft Excel's own AutoFit (macOS only) and grows row heights
    + the no-wrap columns' widths to match.

    Runs as a loop, not a single best-effort pass: a single pass previously
    slipped through with rows still too short whenever a stale Excel window
    was already open on this same path (its "active workbook" then resolves
    to the wrong instance and the measurement round trip returns garbage).
    Each round explicitly closes any window already open on this path before
    reopening its own, then re-measures; looping to convergence (a round
    that needs to grow nothing) means a single bad round gets corrected by
    the next one instead of shipping silently. Only returns False if Excel
    itself isn't installed — everything else retries."""
    import subprocess
    import os as _os

    if sys.platform != "darwin" or not _os.path.isdir("/Applications/Microsoft Excel.app"):
        print("WARNING: Microsoft Excel not found — cannot verify against real "
              "AutoFit; heuristic row heights/column widths may clip long "
              "cell content in " + sheet_name, file=sys.stderr)
        return False

    abs_path = _os.path.abspath(path)
    esc_path = abs_path.replace("\\", "\\\\").replace('"', '\\"')
    esc_sheet = sheet_name.replace("\\", "\\\\").replace('"', '\\"')
    esc_name = _os.path.basename(abs_path).replace("\\", "\\\\").replace('"', '\\"')
    col_list = "{" + ", ".join(str(c) for c in nowrap_cols) + "}"

    converged = False
    for round_n in range(1, max_rounds + 1):
        script = f'''
        tell application "Microsoft Excel"
            -- "repeat ... in workbooks" (collection iteration) errors (-50)
            -- in this Excel's AppleScript dictionary; index-based access
            -- works. Compare by filename, not full path: Excel reports
            -- "/tmp/..." while Python's abspath keeps "/private/tmp/..." for
            -- the same file (macOS symlink), so a full-path match silently
            -- never fires. Reverse order so closing doesn't skip an index.
            set wbCount to count of workbooks
            repeat with i from wbCount to 1 by -1
                if (name of workbook i) is "{esc_name}" then
                    close workbook i saving no
                end if
            end repeat
            open POSIX file "{esc_path}"
            delay 1.2
            set wb to active workbook
            set ws to sheet "{esc_sheet}" of wb
            set fullRange to range ("A{first_row}:A{last_row}") of ws
            autofit (entire row of fullRange)
            delay 0.2
            set out to "H" & linefeed
            repeat with r from {first_row} to {last_row}
                set h to height of (row r of ws)
                set out to out & (r as string) & ":" & (h as string) & linefeed
            end repeat
            set out to out & "W" & linefeed
            repeat with colIdx in {col_list}
                set colRange to column colIdx of ws
                autofit colRange
                delay 0.1
                set w to width of colRange
                set out to out & (colIdx as string) & ":" & (w as string) & linefeed
            end repeat
            close wb saving no
            return out
        end tell
        '''
        try:
            result = subprocess.run(
                ["osascript", "-"], input=script, capture_output=True, text=True, timeout=timeout,
            )
        except Exception as exc:
            print(f"WARNING: Excel autofit round {round_n} raised {exc!r}, retrying", file=sys.stderr)
            continue
        if result.returncode != 0 or not result.stdout.strip():
            print(f"WARNING: Excel autofit round {round_n} failed: "
                  f"{result.stderr.strip()[:300]}", file=sys.stderr)
            continue

        heights, widths_pt, mode = {}, {}, None
        for line in result.stdout.strip().splitlines():
            if line in ("H", "W"):
                mode = line
                continue
            if mode is None or ":" not in line:
                continue
            k_str, v_str = line.split(":", 1)
            try:
                k, v = int(k_str), float(v_str)
            except ValueError:
                continue
            (heights if mode == "H" else widths_pt)[k] = v
        if not heights and not widths_pt:
            print(f"WARNING: Excel autofit round {round_n} returned no measurements, retrying", file=sys.stderr)
            continue

        from openpyxl import load_workbook
        wb2 = load_workbook(path)
        ws2 = wb2[sheet_name]
        changed = False
        for r, h in heights.items():
            # Only ever grow, never shrink below what's already stored — a
            # defensive floor in case a measurement round under-reports.
            current = ws2.row_dimensions[r].height or 0
            if h > current:
                ws2.row_dimensions[r].height = h
                changed = True
        for c, w_pt in widths_pt.items():
            letter = get_column_letter(c)
            # Excel AppleScript reports width in points; openpyxl's width
            # unit is character-count based. Empirically 6.0pt/unit at this
            # font/size (an openpyxl width=20 column round-trips as 120pt
            # here) — +0.75 char margin on top since AutoFit sizes to the
            # glyphs exactly, with zero breathing room before the border.
            needed = round(w_pt / 6.0 + 0.75, 1)
            current = ws2.column_dimensions[letter].width or 0
            if needed > current:
                ws2.column_dimensions[letter].width = needed
                changed = True
        if changed:
            wb2.save(path)
        else:
            converged = True
            break

    if not converged:
        print(f"WARNING: row/column autofit did not converge after {max_rounds} "
              f"rounds — {sheet_name} may still clip some cell content; "
              f"re-run or check manually.", file=sys.stderr)
    return converged


def _patch_chart_labels(path, labels):
    """openpyxl's DataLabel has no rich-text override, so inject the exact
    per-slice "N명 P%" labels directly into chart1.xml after saving."""
    import zipfile
    import re as _re
    import os

    dlbl_items = []
    for idx, text, text_hex in labels:
        dlbl_items.append(
            f'<dLbl><idx val="{idx}"/>'
            f'<tx><rich><a:bodyPr xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" wrap="square" anchor="ctr"/>'
            f'<a:lstStyle xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"/>'
            f'<a:p xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            f'<a:pPr algn="ctr"><a:defRPr sz="1100" b="1"><a:solidFill><a:srgbClr val="{text_hex}"/></a:solidFill></a:defRPr></a:pPr>'
            f'<a:r><a:rPr lang="ko-KR" sz="1100" b="1"><a:solidFill><a:srgbClr val="{text_hex}"/></a:solidFill></a:rPr>'
            f'<a:t>{text}</a:t></a:r></a:p></rich></tx>'
            f'<showLegendKey val="0"/><showVal val="0"/><showCatName val="0"/>'
            f'<showSerName val="0"/><showPercent val="0"/><showBubbleSize val="0"/></dLbl>'
        )
    new_dlbls = (
        "<dLbls>" + "".join(dlbl_items) +
        '<showLegendKey val="0"/><showVal val="0"/><showCatName val="0"/>'
        '<showSerName val="0"/><showPercent val="0"/><showBubbleSize val="0"/></dLbls>'
    )

    tmp_path = path + ".tmp"
    with zipfile.ZipFile(path, "r") as zin, zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            blob = zin.read(item.filename)
            if item.filename == "xl/charts/chart1.xml":
                xml = blob.decode("utf-8")
                xml2 = _re.sub(r"<dLbls>.*?</dLbls>", new_dlbls, xml, count=1, flags=_re.S)
                assert xml2 != xml, "dLbls block not found/replaced"
                blob = xml2.encode("utf-8")
            zout.writestr(item, blob)
    os.replace(tmp_path, path)


if __name__ == "__main__":
    main()
