# Cost_Manager — AuditFlow AI

> **문제:** 비용정산 검수에서 영수증·한도·중복 확인 → 규정 검색 → 보완요청 작성이 매 건 반복된다.
> **처리:** `POST /audit → LangGraph → 위험별 규정검색·초안 생성 → PostgreSQL(JSONB) 저장 → Human Review(PATCH)`
> **기술:** Python · FastAPI · PostgreSQL/pgVector · Gemini(LLM·Embedding) · LangGraph · n8n/Google Sheets · pytest/GitHub Actions · Docker · Render/Supabase
> **데모:** [Render Swagger](https://cost-manager-9aye.onrender.com/docs) · 로컬 `http://localhost:8000/docs` (2026-11-16 배포자 접속 확인 기록, 현재 가용성은 미재검증)
> **검증 기록:** 독립 평가 25건 TP19·FP0·FN0·F1=1.000(가상 규정·소표본) · 1,000건 회귀 테스트 · RAG Hit@3(자동 생성 질의) · 초기 n8n E2E 및 배포 접속 검증. 최신 커밋에서 전체 테스트를 재실행한 결과는 아닙니다.

## 핵심 성과

| 검증 항목 | 결과 | 근거 |
|---|---|---|
| 복수 위험 보존 | 초기 합성 58건 중 영수증 누락 19/19 보존, 복합 위험 13건 | [초기 데이터 재검증](docs/evidence/11_initial_58_cases.md) |
| 독립 위험 평가 | 25건, TP 19 / FP 0 / FN 0, F1 1.000 | [평가 방법과 한계](docs/evidence/05_evaluation.md) |
| RAG 검색 성능 | 규정 61개·질의 50개: Keyword 22% → Vector 82% (Hit@3, +60%p) | [재실행 결과](docs/evidence/12_rag_rerun.md) |
| 확장 RAG 평가 | 자동 생성 질의 1,037개, Hit@1 91.2% / Hit@3 98.8% / Hit@5 99.6% | [RAG 평가](#13-rag-retrieval-evaluation) |
| 외부 업무도구 연동 | 11/08 초기 Sheets→n8n→API→Sheets E2E 성공 기록, 11/16 위험별 행 펼치기 개선 | [n8n 검증](docs/evidence/06_n8n_status.md) |
| 클라우드 배포 | 11/16 Render Swagger 및 Supabase 조회 연결 확인 기록 | [배포 상태](docs/evidence/deployment_status.md) |

위 수치는 해당 평가 데이터와 당시 실행 환경의 검증 결과이며, 실사용 정확도나 실제 검수시간 절감률을 의미하지 않습니다.

## 1. 프로젝트 소개

**AuditFlow AI**는 비용정산 데이터를 입력받아 위험 가능성이 있는 비용 건을 자동으로 탐지하고, 관련 사내 규정을 RAG로 검색한 뒤 LLM을 활용해 보완 요청 초안을 생성하는 **비용정산 1차 검수 시스템**입니다.

AI의 결과를 바로 최종 판단으로 사용하지 않고 담당자가 마지막으로 확인하는 **Human-in-the-loop** 구조를 적용했습니다.

주요 목표는 다음과 같습니다.

- 반복적인 비용정산 1차 검수 자동화
- 위험 비용 후보 조기 탐지
- 관련 사내 규정 자동 검색
- 규정 근거 기반 보완 요청 초안 생성
- 담당자 검수 및 검수 상태 저장
- RAG 검색 성능의 정량적 평가

---

## 2. 해결하려는 업무 문제

비용정산 업무에서는 담당자가 많은 신청 건을 직접 확인하면서 다음과 같은 문제를 찾아야 합니다.

- 영수증 누락
- 중복 신청
- 비용 한도 초과
- 사용 사유 누락
- 추가 승인 필요 비용
- 이상 비용 후보

문제가 발견된 후에도 담당자는 다시 사내 규정을 확인하고 신청자에게 보낼 보완 요청 문구를 직접 작성해야 합니다.

이 과정은 반복적이며 신청 건수가 증가할수록 검수 시간이 크게 늘어납니다.

AuditFlow AI는 다음 흐름을 자동화하여 담당자가 **위험 건과 근거를 중심으로 검수**할 수 있도록 하는 것을 목표로 합니다.

```text
비용 신청
↓
위험 후보 탐지
↓
관련 규정 검색
↓
규정 근거 확인
↓
보완 요청 초안 생성
↓
초안 및 위험 결과 저장
↓
담당자 검수 및 검수 상태 업데이트
```

---

## 3. 전체 시스템 흐름

### 3.1 비용정산 처리 흐름

```text
비용 데이터 입력
↓
FastAPI / Pydantic 입력 검증
↓
LangGraph audit: Pandas 기반 위험 탐지
↓
risks[]
↓
위험별 risk_reason → Embedding → pgVector Top-3 검색
↓
processed_risks[] (규정 근거 + LLM/Template 초안)
↓
PostgreSQL JSONB 저장 (unreviewed)
↓
GET /audit-results → 담당자 검수
↓
PATCH /audit-results/{id}/review → 검수 상태 저장
```

### 3.2 RAG Indexing 흐름

RAG 검색을 위해 사내 규정 문서를 미리 Vector DB에 저장합니다.

```text
policy.txt
↓
규정 문단 분리
↓
Chunk 생성
↓
Gemini Embedding
↓
768차원 Vector
↓
PostgreSQL + pgVector 저장
```

현재 RAG v2 기준으로 **61개의 비용 규정**을 Vector DB에 저장했습니다.

### 3.3 RAG Retrieval 흐름

비용 위험이 탐지되면 위험 사유를 검색 Query로 사용합니다.

```text
risk_reason
↓
Query Embedding
↓
pgVector Similarity Search
↓
Top-K 규정
↓
policy_evidence
```

검색된 규정 근거는 LLM의 Context로 전달됩니다.

---

## 4. 주요 기능

### 4.1 비용정산 데이터 처리

비용정산 CSV 데이터를 Pandas DataFrame으로 읽어 위험 탐지와 분석에 사용합니다.

Streamlit은 초기 CSV 업로드·검수 UI입니다. 현재 복수 위험 배열과 호환되도록 추가 리팩터링이 필요하여 공식 데모는 Swagger API를 사용합니다.

---

### 4.2 위험 후보 자동 탐지

업무 규칙을 기반으로 비용 데이터를 검사하여 위험 후보를 탐지합니다.

현재 주요 위험 유형은 다음과 같습니다.

- 영수증 누락
- 식대 한도 초과
- 택시비 사유 부족
- 사무용품 추가 승인
- 중복 신청 의심
- 교통비 한도 초과
- 이상 비용 후보

단건에서 탐지된 위험은 각각 규정 검색으로 전달됩니다. 중복 신청과 카테고리 평균 기반 이상치는 여러 행이 필요한 비교형 규칙이므로 `/audit/batch`에서 검사합니다.

```text
비용 데이터
↓
detect_risks()
↓
risks[]
↓
risk_type
risk_reason
```

---

### 4.3 Vector 기반 규정 검색

탐지된 위험의 `risk_reason`을 Embedding으로 변환하고 PostgreSQL pgVector에 저장된 규정 Vector와 유사도를 비교합니다.

```text
risk_reason
↓
Embedding
↓
pgVector
↓
Vector Similarity Search
↓
Top-K 규정
```

검색 결과 중 관련 규정을 `policy_evidence`로 사용합니다.

기존 Keyword Search는 삭제하지 않고 **Baseline**으로 유지하여 Vector Search와 검색 성능을 비교했습니다.

---

### 4.4 LLM 기반 보완 요청 초안 생성

비용 정보, 위험 사유, 검색된 규정 근거를 LLM Prompt에 전달하여 신청자에게 보낼 보완 요청 초안을 생성합니다.

```text
비용 정보
+
risk_reason
+
policy_evidence
↓
LLM
↓
draft_message
```

검색 근거가 부족하거나 LLM 호출 과정에 문제가 발생하면 자동 결과를 최종 판단으로 사용하지 않고 **fallback 또는 Human Review 경로**로 전달하도록 설계했습니다.

---

### 4.5 Human Review

AI가 생성한 결과는 최종 결정이 아닙니다. 초기 결과를 `unreviewed`로 DB에 저장한 뒤, 담당자가 조회하고 PATCH API로 `approved`, `need_revision`, `rejected` 등 검수 상태와 메모를 변경합니다. LangGraph 내부의 review 노드는 검수 대기 상태를 준비하며, 사람의 결정을 기다리는 interrupt 기능은 구현하지 않았습니다.

담당자는 다음 정보를 확인합니다.

- 위험 유형
- 위험 사유
- 관련 규정 근거
- 보완 요청 초안
- 초안 출처
- 검수 상태

검수 상태는 `review_status`로 관리합니다.

---

### 4.6 PostgreSQL 저장

Audit 결과와 검수 정보를 PostgreSQL에 저장합니다.

주요 저장 정보:

- 신청자 정보
- 비용 정보
- risks
- risk_type
- risk_reason
- policy_evidence
- draft_message
- draft_source
- review_status
- review_note
- 생성 및 수정 시간

`risks`는 JSONB 배열로 저장하여 위험별 규정 근거·초안을 보존합니다. 기존 응답과의 호환을 위해 대표 위험 필드도 유지하되, 전체 위험은 `risks[]`를 기준으로 확인합니다. 이를 통해 API 호출이 끝난 이후에도 검수 상태와 결과를 다시 조회할 수 있습니다.

---

### 4.7 FastAPI Audit API

FastAPI를 이용해 비용 신청을 Backend API로 처리합니다.

주요 흐름:

```text
POST /audit
↓
위험 탐지
↓
Vector Search
↓
규정 근거 연결
↓
LLM 초안 생성
↓
DB 저장
```

| API | 역할 |
|---|---|
| `GET /` | 서버 상태 확인 |
| `POST /audit` | 단건 LangGraph 검수: 탐지 → 규정 검색 → 초안 → 저장 |
| `POST /audit/batch` | 다건 규칙 탐지(중복·평균 기반 이상치 포함); RAG·LLM·DB 저장은 하지 않음 |
| `GET /audit-results` | 저장된 검수 결과 조회 |
| `PATCH /audit-results/{id}/review` | 담당자 검수 상태·메모 수정 |

API 계약과 단건 실행 증거: [API Contract](docs/evidence/02_api_contract.md), [라이브 Audit 기록](docs/evidence/10_live_audit_run.md).

---

### 4.8 Dashboard

초기 Streamlit Dashboard의 구현 범위는 다음과 같습니다. 현재 UI는 구 컬럼을 참조하므로 `risks[]` 호환 리팩터링이 필요합니다.

- 전체 신청 건수
- 위험 건수
- 총 신청 금액
- 위험 유형별 현황

---

### 4.9 검수 결과 CSV 다운로드

초기 UI에는 검수 결과 CSV 다운로드 기능을 구성했습니다. 최신 `risks[]` 기반 전체 UI 실행은 재검증이 필요합니다.

---

## 5. Agent 역할 구조

AuditFlow AI는 하나의 기능이 모든 업무를 처리하지 않고 역할별로 책임을 분리했습니다.

### AuditRuleAgent

비용 데이터를 검사하고 위험 후보를 탐지합니다.

```text
비용 데이터
↓
업무 규칙 검사
↓
risks[]
```

### PolicySearchAgent

위험 사유를 이용해 관련 사내 규정을 검색합니다.

현재는 pgVector 기반 Vector Search를 사용합니다.

```text
risk_reason
↓
Embedding
↓
Vector Search
↓
policy_evidence
```

### DraftMessageAgent

비용 정보와 규정 근거를 바탕으로 LLM을 호출하여 보완 요청 초안을 생성합니다.

### ReviewSupportAgent

위험 사유, 규정 근거, 보완 요청 초안을 담당자가 확인할 수 있도록 지원합니다.

역할을 분리한 이유는 다음과 같습니다.

- 각 기능의 책임을 명확하게 분리
- 오류 발생 위치 확인 용이
- 기능별 수정 및 테스트 용이
- Agent Workflow로 확장하기 쉬운 구조
- 현재 `src/agent_workflow.py`의 LangGraph 노드에서 탐지·검색·생성·검수 대기·저장 기능을 연결

---

## 6. 현재 Agent Workflow (LangGraph)

`POST /audit`는 `src/agent_workflow.py`의 `run_workflow()`를 실제 호출합니다. StateGraph의 상태·노드·조건 분기로 업무 흐름을 구성했습니다.

```mermaid
flowchart TD
    A[POST /audit] --> B[audit: 위험 탐지]
    B -->|위험 없음| S[save: PostgreSQL 저장]
    B -->|위험 있음| C[retrieve: 위험별 규정 검색]
    C -->|처리 대상 있음| D[generate: 위험별 초안]
    C -->|처리 대상 없음| H[review: 검수 대기 상태]
    D -->|정상 처리| H
    D -->|error 상태| E[retry]
    E -->|실패| F[fallback]
    E -->|성공| H
    F --> H
    H --> S
    S --> G[GET /audit-results]
    G --> I[사람 검수 및 PATCH]
```

### 위험별 처리와 안전 경로

- `retrieve_node`: 각 위험의 사유로 pgVector Top-3 검색, `processed_risks[]`에 개별 근거 누적.
- `generate_node`: 근거가 있는 위험별로 Gemini 초안 생성. 생성 실패 시 템플릿 사용, 근거가 없으면 LLM을 호출하지 않고 `draft_source=needs_review`.
- `save_node`: 전체 위험 배열을 JSONB에 저장하고 `audit_id` 반환.
- 별도 `retry_node`와 `fallback_node`는 아직 대표 위험 중심의 레거시 구조이므로 위험별 재시도 상태 관리 개선이 필요합니다.
- 실제 Human Review는 저장 이후 API에서 이루어집니다. 자동 승인이나 자동 보완 요청 발송은 수행하지 않습니다.

### 문제 해결: 복수 위험 소실 방지

기존 단일 위험 필드 구조에서는 한 비용에 영수증 누락과 식대 한도 초과가 동시에 발생하면 일부 위험이 덮어써질 수 있었습니다. 위험을 배열에 누적하고 각 위험별 근거·초안까지 유지하도록 API와 DB를 변경했습니다. 초기 58건 재검증에서 영수증 누락 19건을 모두 보존했고 복합 위험 13건을 확인했습니다. 배치에서만 판단 가능한 중복 8건 및 이상비용 8건도 확인했습니다.

[구조 수정 전후 증거](docs/evidence/11_initial_58_cases.md) · [실제 DB·RAG·LLM 실행 기록](docs/evidence/10_live_audit_run.md)

### 6.1 n8n 업무 자동화

```text
Google Sheets 입력
↓
n8n Manual Trigger + Sheets Read
↓
HTTP Request: POST /audit
↓
Code: Expand risks (위험 1개 → 결과 1행)
↓
Google Sheets Append
```

- 2026-11-08: 초기 IF 기반 워크플로의 로컬 E2E 실행 성공 기록.
- 2026-11-16: IF와 대표 위험 필드 중심 처리에서 Code 노드와 `risks[]` 기반 처리로 변경. Append 표현식을 실제 필드 매핑으로 수정.
- Code 노드 단독 검증: 위험 0개·1개·2개 입력에 각각 0행·1행·2행 출력 확인.
- 최신 워크플로 전체 E2E 재실행 및 재호출 시 중복 방지(멱등성)는 아직 미검증/미구현입니다. 현재 HTTP Request는 로컬 API를 대상으로 합니다.

[초기 E2E 기록](docs/evidence/06_n8n_status.md) · [위험별 행 펼치기 개선 및 검증](docs/evidence/13_n8n_risks_expand.md)

---

## 7. 프로젝트 구조

```text
Cost_Manager/
│
├── app.py
│   └── Streamlit UI 및 Dashboard
│
├── policy.txt
│   └── RAG v2 비용정산 규정 61개
│
├── policy_v1.txt
│   └── RAG v1 규정 백업
│
├── rag_eval_set_v1.csv
│   └── RAG v1 평가 질의 50개
│
├── rag_eval_set_v2.csv
│   └── RAG v2 평가 질의 1,037개
│
├── sample_expenses_500.csv
│   └── 테스트용 비용정산 데이터
│
├── api/
│   └── main.py
│       └── FastAPI Audit / Review API
│
├── src/
│   ├── audit_rules.py
│   │   └── 위험 후보 탐지 규칙
│   │
│   ├── policy_retriever.py
│   │   └── Keyword / Vector 기반 규정 검색
│   │
│   ├── llm_generator.py
│   │   └── Gemini LLM 기반 보완 요청 초안 생성
│   │
│   ├── draft_generator.py
│   │   └── 규칙 기반 템플릿 초안 생성 (LLM 실패 시 Fallback)
│   │
│   ├── database.py
│   │   └── PostgreSQL / pgVector 연결 및 저장
│   │
│   ├── agent_workflow.py
│   │   └── LangGraph StateGraph / 위험별 처리 및 조건 분기
│   │
│   ├── observability.py
│   │   └── Workflow 실행 로그
│   │
│   ├── generate_rag_eval_set.py
│   │   └── RAG 평가 질의 자동 생성
│   │
│   ├── validate_rag_eval_set.py
│   │   └── 평가 데이터 품질 검증
│   │
│   ├── rag_evaluator.py
│   │   └── RAG v1 검색 성능 평가
│   │
│   └── rag_evaluator_v2.py
│       └── RAG v2 Hit@1 / Hit@3 / Hit@5 평가
│
├── n8n/
│   ├── AuditFlow - Expense Workflow.json
│   └── AuditFlow Error Handler.json
├── tests/                  # 규칙·API·Workflow·회귀 테스트
├── docs/evidence/          # 검증 및 배포 근거
├── .github/workflows/      # GitHub Actions CI
├── docker-compose.yml      # API + pgVector DB
├── logs/                   # 실행 시 생성되는 JSONL 로그
│
└── README.md
```

### 왜 파일을 분리했는가?

모든 기능을 `app.py` 하나에 작성하면 UI, 업무 규칙, DB, RAG, LLM 로직이 서로 섞여 수정과 테스트가 어려워집니다.

따라서 역할별로 파일을 분리했습니다.

```text
app.py
= UI

api/main.py
= Backend API

audit_rules.py
= 위험 판단

policy_retriever.py
= 규정 검색

llm_generator.py
= Gemini LLM 초안 생성

draft_generator.py
= 규칙 기반 템플릿 초안 (Fallback)

database.py
= PostgreSQL / pgVector

agent_workflow.py
= 업무 처리 순서

observability.py
= 실행 기록

rag_evaluator*.py
= RAG 성능 평가
```

---

## 8. 기술 스택

### Python

프로젝트의 주요 업무 로직, RAG, API 및 평가 코드를 구현했습니다.

### Pandas

CSV 데이터를 DataFrame으로 불러오고 위험 탐지, 필터링, 집계 및 평가 데이터 처리에 사용했습니다.

### Streamlit

비용 데이터 업로드, 위험 결과 확인, 상세 검수, Dashboard 및 CSV 다운로드 UI 구현에 사용했습니다.

### FastAPI

비용정산 Audit API 및 검수 관련 Backend API 구현에 사용했습니다.

### PostgreSQL

Audit 결과, 검수 상태 및 규정 데이터를 저장합니다.

### pgVector

규정 Embedding을 PostgreSQL에 저장하고 Vector Similarity Search를 수행합니다.

### Gemini API

다음 기능에 사용합니다.

- 규정 Embedding 생성
- Query Embedding 생성
- LLM 기반 보완 요청 초안 생성
- RAG 평가 질의 생성

### LangGraph

StateGraph, 조건 분기 및 위험별 처리 상태를 관리하며 단건 API와 연결합니다.

### n8n / Google Sheets

외부 업무 데이터와 Audit API를 연결하고 위험별 결과 행을 기록합니다.

### Docker / Render / Supabase

로컬 API·pgVector DB를 Docker Compose로 구성하고, 클라우드에서는 Render API와 Supabase DB를 연결한 배포 기록이 있습니다.

### JSONL

Workflow 및 LLM 실행 이력을 한 줄 단위로 기록합니다.

### Git / GitHub

소스 코드 버전 관리와 개발 이력 관리에 사용합니다.

---

## 9. 안전 설계

AuditFlow AI는 자동 탐지 및 LLM 결과를 바로 최종 판단으로 사용하지 않습니다.

```text
위험 탐지
↓
관련 규정 검색
↓
규정 근거 확인
↓
보완 요청 초안 생성
↓
담당자 검수
```

즉 시스템의 역할은 **판단 보조**입니다.

최종 결정은 담당자가 수행합니다.

### Human-in-the-loop

```text
AI / 자동화 결과
↓
사람 확인
↓
최종 판단
```

### 근거 기반 생성

LLM에 비용 정보만 전달하지 않고 검색된 `policy_evidence`를 함께 전달합니다.

```text
위험 정보
+
검색된 규정 근거
↓
LLM
```

### 근거 부족

관련 규정을 확보하지 못한 경우 임의의 규정을 만들어내는 대신 Human Review 경로로 전달합니다.

### LLM 실패

LLM 호출 과정에서 문제가 발생하더라도 전체 Workflow가 중단되지 않도록 fallback 구조를 사용합니다.

---

## 10. 실행 방법

### 10.1 로컬 Docker 환경

```text
git clone https://github.com/wooya27/Cost_Manager.git
cd Cost_Manager
```

`.env.example`을 복사해 `.env`를 생성하고 PostgreSQL 설정 및 Gemini API 키를 입력합니다. 실제 비밀번호·API 키는 커밋하지 않습니다.

```text
docker compose up -d --build
```

새 DB에서 RAG 검색을 사용하려면 규정 임베딩을 한 번 적재해야 합니다. 호스트에서 Python 환경과 `.env`의 로컬 DB 접속 설정(포트 5433)을 준비한 뒤 실행합니다.

```text
pip install -r requirements.txt
python -m src.policy_retriever
```

Swagger: [http://localhost:8000/docs](http://localhost:8000/docs)

API를 호스트에서 실행하려면 API 컨테이너와 포트가 겹치지 않도록 DB만 실행합니다.

```text
docker compose up -d db
python -m uvicorn api.main:app --reload
```

종료: `docker compose down`

### 10.2 배포 데모

[Render Swagger](https://cost-manager-9aye.onrender.com/docs) · [배포 검증 기록](docs/evidence/deployment_status.md)

- 2026-11-08: Swagger 및 OpenAPI 외부 접속 확인 기록.
- 2026-11-16: 배포자가 Swagger 및 `GET /audit-results`로 Render–Supabase 조회 연결을 확인한 기록.
- Render 무료 플랜의 첫 접속은 콜드스타트로 지연될 수 있으며, 현재 서비스 가용성 및 클라우드 POST의 RAG·LLM 전체 경로는 별도 확인이 필요합니다.
- 인증 기능이 없어 공개 데모는 합성 데이터만 사용해야 합니다.

### 10.3 테스트 및 평가

```text
python -m pytest -m "not integration" -v
python -m pytest -m integration -v
python -m src.agent_workflow
python -m src.rag_evaluator_v2
```

통합 테스트 및 실제 RAG/LLM 실행에는 DB와 API 키가 필요합니다. GitHub Actions CI는 비통합 테스트를 실행하도록 구성되어 있습니다. 테스트 수치 및 실제 실행 기록은 [검증 문서](docs/evidence/09_day1_close.md), [독립 평가](docs/evidence/05_evaluation.md)를 참조합니다.

### 10.4 초기 Streamlit UI

```text
streamlit run app.py
```

현재는 구 단일 위험 컬럼을 참조하므로 전체 데모용으로 권장하지 않습니다. CSV 업로드·대시보드·다운로드 UI를 최신 `risks[]` 구조에 맞게 리팩터링할 예정입니다.

---

## 11. 현재 한계

- 위험 탐지는 현재 업무 규칙 기반으로 동작합니다. (규정 임계값 기반·결정론적)
- **정확도 vs 회귀 구분:** 1,000건 테스트(`test_regression_1000.py`)는 기대값을 **코드 출력에서 생성**한 **회귀 테스트**이므로 "코드가 안 깨졌다"는 의미이며 **정확도가 아닙니다.** 규정 기준 **정확도**는 사람이 정답을 매긴 **독립 평가셋 25건**(`tests/data/independent_*.csv`, `expense_id × risk_type` 단위 TP19·FP0·FN0)에서 측정했고 이 소표본에서 Precision/Recall/F1 = 1.000입니다(가상 규정·소표본이라 실사용 전반 정확도는 아님).
- **RAG Hit@3는 "검색 성공률" 지표**이며, 평가 질의 1,037개는 **자동 생성** 데이터입니다(실사용 질의와 다름). 아래 13절 수치는 당시 측정 기록이며, 수치 인용 시 **검색지표·자동생성 질의**라는 한계를 함께 표기합니다.
- 현재 RAG 지식베이스는 포트폴리오용으로 구성한 61개의 가상 비용 규정을 사용합니다.
- **단건 `/audit` ≠ `/audit/batch`:** 단건은 RAG·LLM·DB 저장까지 수행하고, `/audit/batch`는 여러 행이 필요한 규칙(중복/평균 이상치) **탐지만** 수행하며 RAG·LLM·DB 저장은 하지 않습니다. "batch가 N건 탐지"를 "N건 RAG+LLM 처리"로 표기하지 않습니다.
- **LangGraph는 `POST /audit`에 연결되어 있습니다**(6절 참조). 다만 위험별 재시도/Fallback 분기 통일은 아직 개선 대상입니다(`retry_node`/`fallback_node`가 `risks[0]`만 처리).
- Vector Search에는 Reranking, Keyword+Vector Hybrid Search를 아직 적용하지 않았습니다.
- Langfuse 기반 Observability는 아직 적용하지 않았습니다(현재 JSONL 로깅).
- 사용자 인증 및 사용자별 권한/검수 이력 관리 기능은 아직 구현하지 않았습니다.
- 실제 기업 ERP 또는 비용정산 시스템과는 아직 연동하지 않았습니다.
- **n8n:** 초기 워크플로 E2E는 11/08 성공 기록이 있으며, 11/16 개선 버전의 Code 노드는 별도 검증했습니다. 최신 전체 E2E 및 중복 방지는 남아 있습니다.
- **클라우드:** 11/16 Render–Supabase 조회 확인 기록이 있으며, 현재 가용성 및 배포 환경에서 POST/RAG/LLM까지 전체 재검증은 필요합니다.

---

## 12. 향후 확장

**이미 적용된 것** (완료)
- LangGraph State / Node / Conditional Edge Workflow 구현 + **`POST /audit`에 연결**(응답 계약 유지)
- LLM 성공/실패 분기, Template Fallback, 근거 없음 → needs_review
- LLM 초안 평문화(마크다운 `**`·제목·목록 제거, 2026-11-16)
- pytest 기반 자동 테스트 + GitHub Actions CI
- 회귀 테스트(1,000건)와 독립 평가(수기 정답 25건) 분리
- n8n 초기 E2E 검증 기록 및 복수 위험별 행 펼치기 코드 개선
- Render 배포 및 Supabase 조회 연동 확인 기록

**다음 단계** (예정)
- LangGraph 위험별 재시도/Fallback 분기 통일(현재 `risks[0]`만 처리)
- LLM Timeout/Retry 세분화, Langfuse 기반 Observability
- RAG 실패 사례 분석, Reranking, Keyword + Vector Hybrid Search 비교
- 개선된 Sheets→n8n→API→Sheets 전체 E2E 재검증, 원본 행 기준 중복 방지 및 클라우드 POST 검증
- Streamlit UI의 `risks[]` 호환 리팩터링
- 사용자 인증/권한 및 사용자별 검수 이력 관리
- 실제 사내 비용 규정 및 ERP 시스템 연동

---

## 13. RAG Retrieval Evaluation

### v1 — 소규모 Baseline 비교

평가 환경:

- Policies: 6
- Evaluation queries: 50
- Metric: Hit@3

결과:

- Keyword Search Hit@3: **15 / 50 = 30.0%**
- Vector Search Hit@3: **50 / 50 = 100.0%**

Keyword Search는 질문에 규정 키워드가 직접 포함되지 않는 경우 관련 규정을 놓치는 사례가 발생했습니다.

반면 Vector Search는 표현이 달라도 의미 기반으로 관련 규정을 검색할 수 있었습니다.

다만 v1은 전체 검색 후보가 6개이고 Top-3를 평가하는 소규모 실험이므로 검색 난이도가 낮다는 한계가 있습니다.

> **현재(61개 규정) 재실행 결과 (2026-11-07, `python -m src.rag_evaluator`):**
> 동일 50질의를 **규정 61개** 풀에서 다시 측정하면 **Keyword 22.0%(11/50) / Vector 82.0%(41/50)**입니다.
> 규정 풀이 6→61개로 커져 난이도가 올라가 Vector 100%→82%로 하락했으며, **이 수치가 더 현실적**입니다(`docs/evidence/12_rag_rerun.md`). 위 100% 수치는 규정 6개 기준의 과거 기록임을 명시합니다.

---

### v2 — 규정 및 평가셋 확장

검색 후보를 61개의 규정으로 확장했습니다.

각 규정별로 17개의 평가 질의를 구성하여 총 1,037개의 평가 질의를 생성했습니다.

평가 환경:

- Policies: **61**
- Evaluation queries: **1,037**
- Questions per policy: **17**

평가 데이터 검증 결과:

- 전체 데이터: **1,037**
- 빈 query: **0**
- 중복 query: **0**
- 평가 대상 규정: **61**
- 규정별 평가 질의: **17**

Vector Search 평가 결과:

- Hit@1: **946 / 1,037 = 91.2%**
- Hit@3: **1,025 / 1,037 = 98.8%**
- Hit@5: **1,033 / 1,037 = 99.6%**

### 결과 해석

Hit@1 91.2%는 1,037개의 평가 질의 중 946개에서 정답 규정을 검색 결과 1위로 반환했다는 의미입니다.

Hit@3 98.8%는 1,025개의 질의에서 정답 규정이 검색 결과 상위 3개 안에 포함되었다는 의미입니다.

Hit@5 99.6%는 1,033개의 질의에서 정답 규정이 상위 5개 안에 포함되었다는 의미입니다.

v1보다 규정 후보 수를 크게 늘렸음에도 높은 Top-K 검색 성공률을 유지했습니다.

다만 평가 질의는 자동 생성한 포트폴리오용 데이터이므로 이 결과를 실제 운영 환경의 검색 정확도와 동일하게 해석하지 않습니다.

향후 실제 사용자 질의 및 실패 사례를 추가하고 Reranking과 Hybrid Search를 적용하여 검색 성능을 추가 검증할 예정입니다.

---

## 14. 현재까지 구현한 RAG 구조

```text
사내 비용 규정
↓
Chunking
↓
Embedding
↓
PostgreSQL + pgVector
↓
Vector Search
↓
관련 규정 Top-K
↓
policy_evidence
↓
LLM Prompt
↓
draft_message
↓
Human Review
```

RAG를 단순히 연결하는 것에서 끝내지 않고 다음 과정을 통해 검색 성능을 검증했습니다.

```text
RAG 구현
↓
Keyword Baseline 구성
↓
평가셋 생성
↓
Hit@K 측정
↓
규정 및 평가 데이터 확장
↓
재평가
```

---

## 15. 프로젝트 핵심 정리

AuditFlow AI는 단순한 비용정산 CSV 조회 프로그램이 아니라 다음 과정을 연결한 **비용정산 검수 지원 시스템**입니다.

```text
업무 데이터
↓
업무 규칙 기반 위험 탐지
↓
Vector RAG 기반 규정 검색
↓
LLM 기반 보완 요청 초안
↓
PostgreSQL JSONB 저장
↓
Human Review (조회·상태 업데이트)
↓
검색 및 업무 규칙 평가
```

현재까지 FastAPI, PostgreSQL, pgVector, Gemini API를 실제 업무 흐름 안에서 연결했고, LangGraph로 Workflow의 상태·조건 분기·실패 및 복구 경로를 명시적으로 관리하는 구조를 `POST /audit`에 연결했습니다. 다음 단계에서는 위험별 재시도/Fallback 분기 통일과 Observability를 보강할 예정입니다.
