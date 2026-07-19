# 표준 데이터 스키마

`scripts/build_excel.py`와 `scripts/build_dashboard.py`가 공통으로 받는 입력 형식이다.
추출·분류 단계(SKILL.md 2~5단계)의 산출물은 반드시 이 형식으로 정리한 뒤 두 스크립트에 넘긴다.

## 파일 형식

JSON 배열 그대로, 또는 `{"title": "...", "students": [...]}` 형태의 객체.
`title`은 Excel 1번 시트 상단 배너와 HTML `<title>`에 쓰인다. 생략 시 스크립트가 기본 제목을 사용한다.

```json
{
  "title": "OO학과 N학년 진로 현황 요약",
  "students": [
    {
      "student": "강하랑",
      "class": "3분반",
      "student_id": "202311129",
      "industry_bucket": "에너지/열관리",
      "job_role": "열관리 엔지니어",
      "target_company": "LG전자",
      "daegi_company": "LG전자",
      "junggyun_company": "GST",
      "prep_keywords": "Python 독학, 학점관리, 토익, 자기개발",
      "remark": ""
    }
  ]
}
```

## 필드 설명

| 필드 | 필수 | 설명 |
|---|---|---|
| `student` | O | 학생명. 정렬 기준(가나다순)이자 표/카드의 행 식별자 |
| `class` | 선택 | 분반/그룹명. 있으면 Excel 각주와 HTML "분반별 비교" 차트에 반영, 2개 미만이면 비교 차트는 자동 생략 |
| `student_id` | 선택(권장) | 학번. 없으면 빈 문자열로 표시 |
| `industry_bucket` | O | 희망 산업군 대분류. 카테고리 목록/판단 기준은 `category-taxonomy.md` 참고. 상위 8개까지만 도넛차트/배지 색이 배정됨(8개 초과 시 스크립트가 경고 출력) |
| `job_role` | O | 구체적 목표 직무 (자유 텍스트, 원문 표현 최대한 보존) |
| `target_company` | 선택 | "대표 목표 기업" 1개. 선정 규칙은 `company-rules.md` 참고 |
| `daegi_company` | 선택 | 목표 대기업 (Excel/HTML 공통 TOP8 표/차트용). 없으면 `null` |
| `junggyun_company` | 선택 | 목표 중견기업 (Excel TOP8 표 전용 — HTML 대시보드에는 표시하지 않음, 사용자 요청으로 제외됨). 없으면 `null` |
| `prep_keywords` | O | 진로 준비계획 요약 (자유 텍스트, 쉼표로 나열된 짧은 키워드 나열 권장 — HTML 대시보드의 "준비계획 키워드" 차트가 이 필드에서 키워드를 스캔함) |
| `remark` | 선택 | 비고(특이사항). 빈 문자열 또는 생략 시 "비고 없음"으로 처리. 작성 기준은 SKILL.md 5단계 참고 |

## 설계 원칙

- `class`가 아예 없는 데이터셋(분반 구분이 없는 학과/과목)도 정상 동작하도록 두 스크립트 모두 `class` optional로 처리한다.
- `daegi_company`/`junggyun_company`가 전원 없는 데이터셋이면 Excel TOP8 표를 "데이터 없음"으로 건너뛴다. `daegi_company`가 전원 없으면 HTML의 "목표 대기업 TOP8" 차트도 건너뛴다.
- HTML 대시보드는 "목표 직무 분포"·"목표 중견기업 TOP8" 차트를 표시하지 않는다(2026-07-19 사용자 요청으로 제외). `job_role`/`target_company`는 학생별 상세 표에는 계속 표시된다.
- 이 스키마에 없는 추가 필드를 데이터에 넣어도 무시될 뿐 에러는 나지 않는다.
