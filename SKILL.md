---
name: career-report-dashboard
description: Use when the user provides a folder of student career-exploration reports (진로탐구 보고서/전공진로탐구 활동보고서, one hwp/hwpx/pdf/docx file per student subfolder, optionally grouped by class/분반) and wants it analyzed into an Excel workbook + HTML dashboard in the "Classic Navy" design (two-tab Excel with a doughnut chart and target-company TOP-8 tables, offline Chart.js HTML dashboard with matching colors/table/filters). Triggers on requests like "진로탐구 보고서 분석해줘", "이 폴더 학생 보고서로 엑셀/대시보드 만들어줘", "지난번처럼 진로 분석해줘", or explicit mention of this skill. Also covers extracting text from legacy .hwp files without a working pyhwp install.
---

# 학생 진로탐구 보고서 → Excel/HTML 분석 대시보드

매 학기 반복되는 작업: 학생별 「전공진로탐구 활동보고서」(hwp/hwpx/pdf/docx) 폴더를 받아서,
지난번과 동일한 디자인의 Excel 워크북 + HTML 대시보드를 만든다.

## 언제 쓰는가

사용자가 학생 보고서 폴더 경로를 주고 "분석해줘", "엑셀/대시보드 만들어줘", "지난번처럼
해줘" 등을 요청할 때. 입력 폴더 구조는 유연하게 처리된다 (분반 구분 없는 평평한 구조든,
분반/과제명/학생 같은 다단계 LMS export 구조든 `scripts/extract_docs.py`가 자동 인식한다).

## 산출물

1. **Excel** (`scripts/build_excel.py`) — 항상 생성. 2개 탭: "진로 현황 요약"(산업군 도넛차트
   + 표, 목표 대기업/중견기업 TOP8 표), "학생별 상세 데이터"(가나다순 7열).
2. **HTML 대시보드** (`scripts/build_dashboard.py`) — 항상 생성. Excel과 동일한 원자료로
   만든 오프라인 인터랙티브 버전(Chart.js 내장, 검색/정렬/필터, CSV 다운로드). 단, Excel에는
   있는 "목표 직무 분포" 차트와 "목표 중견기업 TOP8" 차트는 HTML에는 넣지 않는다(2026-07-19
   사용자 요청). `job_role`/`target_company`는 학생별 상세 표에는 그대로 표시된다.
3. **MD 상담 가이드 보고서** — 기본 워크플로우에는 없음. 사용자가 별도로 서술형 보고서/상담
   가이드를 요청할 때만 작성한다(구조 예시는 필요 시 이전 산출물을 참고해 직접 작성 —
   전체 트렌드 표, 분야별 심층 분석+상담 체크포인트, 우선 상담 권장 학생 표 등).

## 워크플로우

### 1. 입력 폴더 스캔 & 텍스트 추출

```
python scripts/extract_docs.py <입력폴더> <추출결과폴더>
```

`.hwp`(커스텀 바이너리 파서 — pyhwp 불필요), `.hwpx`, `.pdf`, `.docx`, 확장자 없는 OLE
파일까지 자동 처리한다. 실행 후 `<추출결과폴더>/_manifest.json`에서 `status != "ok"`인
항목이 있으면 원인을 확인하고 필요시 수동 처리한다. 학생 수(x명)는 매번 다를 수 있다 —
고정된 인원수를 가정하지 않는다.

### 2. 구조화 데이터 추출 (판단 필요 — 스크립트화하지 않음)

추출된 텍스트 각각에서 다음을 뽑아 `data-schema.md` 형식의 레코드로 만든다:
학생명, 학번(정규식 `학\s*번[^0-9]{0,15}?(\d{9})`로 대개 추출 가능), 희망 산업군
(`references/category-taxonomy.md` 기본 카테고리 참고, 필요시 조정), 구체적 목표 직무,
대표 목표 기업 + 대기업/중견기업 (`references/company-rules.md`의 선정 규칙 그대로 적용),
준비계획 키워드, 비고.

**인원이 많으면(대략 20명 이상) 그룹(분반 등) 단위로 나눠 백그라운드 `Agent` 도구에 위임**
한다 — 각 서브에이전트 프롬프트에 `company-rules.md` 전문과 카테고리 기본값을 포함시키고,
결과를 지정된 JSON 경로에 쓰게 한다. 여러 그룹을 동시에(병렬로) 실행해 대기 시간을 줄인다.

### 3. 병합 및 직접 검증

서브에이전트 결과를 하나의 배열로 병합한다. **결과를 그대로 신뢰하지 말고**:
- 병합된 레코드 수가 실제 학생 수와 일치하는지 확인
- macOS는 한글 파일명을 NFD로 저장하므로, 파일명 기반 이름과 텍스트 안 이름을 비교할 땐
  `unicodedata.normalize("NFC", ...)`로 맞춰서 비교
- 최소 몇 건은 원문 텍스트와 직접 대조 (특히 대기업/중견기업 매칭이 애매했던 케이스)

### 4. 비고 작성

`company-rules.md`의 "비고 작성 기준"에 해당하는 학생에게 한 문장짜리 `remark`를 채운다.
기준에는 진로 미확정/도내기업 오류 같은 항목 외에 군 복무 계획, 가족 사정, 취업 고민 등
지도교수가 상담 전 알아두면 좋을 개인적 사정도 포함된다 — 목록은 예시일 뿐이니 취지에
맞으면 판단해서 남긴다. 보통 전체의 20~30% 내외가 된다.

### 5. 표준 JSON 저장

`data-schema.md` 형식에 맞춰 배열(또는 `{"title":..., "students":[...]}`)로 저장한다.

### 6. Excel 생성

```
python scripts/build_excel.py <data.json> <출력경로.xlsx> ["제목"]
```

### 7. HTML 대시보드 생성

```
python scripts/build_dashboard.py <data.json> <출력경로.html>
```

### 8. 검증

- **Excel**: `openpyxl.load_workbook()`으로 재로드해 시트명·헤더·행수·수식 문자열 확인.
  가능하면 실제 Excel 앱을 열고 AppleScript(`osascript`)로 라이브 계산값을 조회해 수식
  오류(`#DIV/0!` 등)가 없는지 확인 — 이 방식으로 실제 수식 버그를 잡아낸 전례가 있다.
- **HTML**: 로컬 `python3 -m http.server`로 띄운 뒤 Playwright `browser_navigate` +
  `browser_console_messages`(level: error — favicon 404 1건은 무해하니 무시) +
  `browser_run_code_unsafe`로 캔버스/차트 개수, 테이블 행수, 다크모드 색상 전환을 확인한다.
  `browser_take_screenshot`은 이 환경에서 자주 타임아웃되니 스크린샷 대신 DOM 검증을 우선한다.

### 9. 산출물 경로 안내

절대경로 리스트로 출력. MD 보고서는 요청받았을 때만 추가로 작성한다.

## 파일 구성

- `scripts/extract_docs.py` — 문서 추출 (모듈이 아니라 단독 실행 스크립트)
- `scripts/build_excel.py` — Excel 생성 (인자: data.json, 출력경로, [제목])
- `scripts/build_dashboard.py` — HTML 생성 (인자: data.json, 출력경로)
- `assets/chart.umd.min.js` — Chart.js 오프라인 번들 (build_dashboard.py가 자동으로 읽음)
- `references/data-schema.md` — 두 build 스크립트의 공통 입력 계약
- `references/category-taxonomy.md` — 산업군 카테고리 기본값·조정 절차
- `references/company-rules.md` — 목표기업 추출 규칙, 서브에이전트 위임 가이드, 비고 작성 기준
- `references/design-spec.md` — 색상/레이아웃 상세 (평소엔 안 읽어도 됨, 디자인 변경 시만 참고)
