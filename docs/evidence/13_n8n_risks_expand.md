# 13 · n8n risks[] 위험별 행 펼치기 (P0-2)

> 기록일: 2026-11-16 (KST) · 11.16.md P0-2
> 수정 파일: `n8n/AuditFlow - Expense Workflow.json`

## 수정 전 문제

저장돼 있던 워크플로는 다음과 같았다:

`manualTrigger → Sheets(행 읽기) → HTTP Request(/audit) → IF(risk_type notEmpty) → Sheets(행 추가)`

- **IF 노드**가 응답의 대표값 `risk_type` 하나만 보고 분기했다.
- **Append row** 매핑이 실제 표현식이 아니라 `"HTTP Request의 employee"` 같은 **설명용 문자열**이었다 → 시트에 그 문자열이 그대로 들어갔다.
- `risks[]`에 위험이 2개여도(예: 식대한도 초과 + 영수증누락) 결과 시트에는 **대표 위험 1개만** 기록됐다. 즉 API에서 해결한 복수 위험 보존 문제가 **시트 단계에서 재발**했다.

## 수정 후 동작

`manualTrigger → Sheets(행 읽기) → HTTP Request(/audit) → Code(Expand risks) → Sheets(행 추가)`

1. **IF 노드 제거.** Code 노드가 위험 0개면 item을 0개 반환하므로, "위험 있을 때만 행 추가"가 필터 없이 자연히 성립한다.
2. **Code(Expand risks) 노드 추가.** `/audit` 응답의 `risks[]`를 위험 1개 = item(행) 1개로 펼친다. 각 행에 `audit_id`, `risk_index`, `risk_row_key`(`audit_id:index`), `risk_type`, `risk_reason`, `policy_evidence`, `draft_message`, `draft_source`, `review_status`를 담는다.
3. **Append row 매핑 전면 교체.** 설명 문자열 → `={{ $json.<필드> }}` 실제 표현식. 컬럼도 위 9개 + employee/category/amount로 확장.

> 전제: Code 노드는 `/audit` 응답 구조(`id, employee, category, amount, risks[]`)를 그대로 사용한다. `department/date/vendor`는 `/audit` 응답에 없으므로 결과 행에 넣지 않았다(필요하면 Merge로 원본 행과 조인해야 함 — 미구현).

## 검증 (코드 레벨, n8n 미실행)

Code 노드의 `jsCode`를 파일에서 추출해 Node.js(v24)로 실행, `/audit` 실제 응답 구조를 모사한 입력에 대해 확인했다:

| 입력 시나리오 | API `risks[]` | Code 출력 행 수 | 결과 |
|---|---:|---:|---|
| 영수증 Y, 정상 식대 | 0개 | **0행** | ✅ |
| 영수증 N, 정상 식대 | 1개 | **1행** (`11:1`, 영수증누락/template) | ✅ |
| 식대 35,000 + 영수증 N | 2개 | **2행** (`12:1` 식대한도/llm, `12:2` 영수증누락/needs_review) | ✅ |
| 같은 audit_id 재실행 | — | `risk_row_key` 동일(`12:1,12:2`) 재현 | ✅ |

재현 방법: `n8n/AuditFlow - Expense Workflow.json`에서 `Expand risks` 노드의 `jsCode`를 꺼내 `$input.all()`만 모사하면 동일 결과가 나온다.

## 아직 검증하지 못한 것 (정직)

- **실제 n8n E2E 미검증.** Sheets→n8n→API→Sheets 전체는 본인 n8n 인스턴스 + Google OAuth 자격증명 + 실행 중인 로컬 API가 있어야 재현된다. 이 세션에서는 실행하지 않았다.
- **재실행 중복 방지(멱등성) 미완성.** `risk_row_key`는 **같은 `audit_id` 내** 위험 구분용일 뿐이다. 같은 원본 비용을 `/audit`로 다시 보내면 새 `audit_id`가 발급되어 시트에 중복 행이 쌓인다. 진짜 중복 방지는 **원본 시트 행의 불변 ID(row_number 등) + 위험 식별자**를 기준으로 appendOrUpdate 하거나, 처리한 원본 행을 `processed`로 표시해야 한다 → 미구현.
- Google Sheets `documentId`가 JSON에 그대로 들어 있다(기존과 동일). 공개 저장소면 본인 시트 id 노출 여부를 점검해야 한다.

## 본인이 직접 해야 하는 것

1. n8n에서 수정된 JSON을 다시 import (기존 워크플로 덮어쓰기).
2. 결과 시트(`위험결과`)에 위 12개 컬럼 헤더가 있는지 확인(없으면 추가).
3. 복합 위험 1건(식대 35,000 + 영수증 N)을 입력 시트에 넣고 수동 실행 → 결과 시트에 **2행**이 생기는지 눈으로 확인.
4. `API 응답 JSON → Code 펼친 결과 → 결과 시트 2행` 3단계를 연달아 캡처(6장·8장 포트폴리오용).
