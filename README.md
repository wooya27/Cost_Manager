# AuditFlow AI · 비용정산 검수 자동화

영수증이 없는 식대 25,000원을 신청하면 **영수증 누락과 식대 한도 초과**를 모두 확인해야 합니다. AuditFlow는 한 거래에서 발견한 위험을 각각 보존하고, 관련 규정과 보완 요청 초안을 검수자에게 제공합니다. 최종 판단은 담당자가 합니다.

**개인 프로젝트** · Python, FastAPI, LangGraph, PostgreSQL, pgvector, Gemini, n8n

[검수 API](api/main.py) · [워크플로](src/agent_workflow.py) · [테스트](tests/) · [설계와 평가 상세](docs/implementation.md) · [배포 기록](docs/evidence/deployment_status.md)

## 핵심 성과

| 검증 항목 | 결과 | 근거 |
|---|---|---|
| 복수 위험 보존 | 초기 합성 58건 중 영수증 누락 19/19 보존, 복합 위험 13건 | [초기 데이터 재검증](docs/evidence/11_initial_58_cases.md) |
| 독립 위험 평가 | 25건, TP 19 / FP 0 / FN 0, F1 1.000 | [평가 방법과 한계](docs/evidence/05_evaluation.md) |
| RAG 검색 성능 | 규정 61개·질의 50개: Keyword 22% → Vector 82% (Hit@3, +60%p) | [재실행 결과](docs/evidence/12_rag_rerun.md) |
| 확장 RAG 평가 | 자동 생성 질의 1,037개, Hit@1 91.2% / Hit@3 98.8% / Hit@5 99.6% | [RAG 평가](docs/implementation.md#13-rag-retrieval-evaluation) |
| 외부 업무도구 연동 | 11/08 초기 Sheets→n8n→API→Sheets E2E 성공 기록, 11/16 위험별 행 펼치기 개선 | [n8n 검증](docs/evidence/06_n8n_status.md) |
| 클라우드 배포 | 11/16 Render Swagger 및 Supabase 조회 연결 확인 기록 | [배포 상태](docs/evidence/deployment_status.md) |

위 수치는 해당 평가 데이터와 당시 실행 환경의 검증 결과이며, 실사용 정확도나 실제 검수시간 절감률을 의미하지 않습니다.

## 한 건의 검수 흐름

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

**문제 해결** · 초기에는 여러 규칙에 걸린 거래에서 일부 사유가 사라졌습니다. 검수 결과와 저장값을 비교하고 위험별 근거와 초안을 `risks[]` 배열에 누적해 PostgreSQL JSONB에 보존했습니다. [초기 58건 재검증](docs/evidence/11_initial_58_cases.md)에서 누락 대상 19건이 모두 남았습니다.

| 결정 | 이유 |
|---|---|
| [규칙 엔진](src/audit_rules.py) | 한도와 증빙 여부를 같은 기준으로 반복 판정합니다. |
| [규정 검색](src/policy_retriever.py) | 표현이 다른 질문을 가상 규정에 연결하고 검색 성능을 별도로 평가합니다. |
| [저장과 검토](src/database.py) | 거래별 위험 수가 달라도 항목을 함께 저장하고 검수 상태를 갱신합니다. |

## API와 시연

| API | 역할 |
|---|---|
| `GET /` | 서버 상태 확인 |
| `POST /audit` | 단건 LangGraph 검수: 탐지 → 규정 검색 → 초안 → 저장 |
| `POST /audit/batch` | 다건 규칙 탐지(중복·평균 기반 이상치 포함); RAG·LLM·DB 저장은 하지 않음 |
| `GET /audit-results` | 저장된 검수 결과 조회 |
| `PATCH /audit-results/{audit_id}/review` | 담당자 검수 상태·메모 수정 |

API 계약과 단건 실행 증거: [API Contract](docs/evidence/02_api_contract.md), [라이브 Audit 기록](docs/evidence/10_live_audit_run.md).

로컬 실행 후 [Swagger](http://localhost:8000/docs)의 `POST /audit`에 다음 합성 예시를 입력하세요.

```json
{
  "employee": "demo",
  "department": "sales",
  "category": "식대",
  "amount": 25000,
  "date": "2026-11-07",
  "vendor": "예시식당",
  "has_receipt": "N"
}
```

응답과 조회 결과를 대조해 누락과 한도 초과가 모두 남는지 확인합니다. 검수 상태는 `unreviewed`에서 시작하며 담당자가 `approved`, `need_revision`, `rejected` 등으로 갱신합니다.

## n8n과 Google Sheets

[워크플로 파일](n8n/) · [위험별 행 분리 검증](docs/evidence/13_n8n_risks_expand.md)

수동 실행으로 시트를 읽어 단건 API를 호출하고, Code 노드에서 위험마다 한 행씩 펼쳐 결과 시트에 추가합니다. n8n과 Google 인증은 별도 설정이 필요합니다. 위험이 없는 거래는 결과 행이 0개이므로 출력 행 수를 처리 건수로 해석하면 안 됩니다.

## 실행 방법

### 로컬 Docker 환경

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

호스트에서 실행할 때는 먼저 위의 Python 의존성을 설치하세요.

종료: `docker compose down`

### 배포 데모

[Render Swagger](https://cost-manager-9aye.onrender.com/docs) · [배포 검증 기록](docs/evidence/deployment_status.md)

- 2026-11-08: Swagger 및 OpenAPI 외부 접속 확인 기록.
- 2026-11-16: 배포자가 Swagger 및 `GET /audit-results`로 Render–Supabase 조회 연결을 확인한 기록.
- Render 무료 플랜의 첫 접속은 콜드스타트로 지연될 수 있으며, 현재 서비스 가용성 및 클라우드 POST의 RAG·LLM 전체 경로는 별도 확인이 필요합니다.
- 인증 기능이 없어 공개 데모는 합성 데이터만 사용해야 합니다.

### 테스트 및 평가

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -m "not integration" -v
python -m pytest -m integration -v
python -m src.agent_workflow
python -m src.rag_evaluator_v2
```

통합 테스트 및 실제 RAG/LLM 실행에는 DB와 API 키가 필요합니다. GitHub Actions CI는 비통합 테스트를 실행하도록 구성되어 있습니다. 테스트 수치 및 실제 실행 기록은 [검증 문서](docs/evidence/09_day1_close.md), [독립 평가](docs/evidence/05_evaluation.md)를 참조합니다.

### 초기 Streamlit UI

```text
streamlit run app.py
```

현재는 구 단일 위험 컬럼을 참조하므로 전체 데모용으로 권장하지 않습니다. CSV 업로드·대시보드·다운로드 UI를 최신 `risks[]` 구조에 맞게 리팩터링할 예정입니다.

## 평가 해석과 남은 과제

- 1,000건 검사는 코드 변경에 따른 회귀를 확인합니다. 사람이 정답을 붙인 독립 평가 25건과 구분합니다.
- Hit@3는 상위 세 검색 결과에 기대 규정이 포함된 비율입니다. 생성된 문장의 정확도는 별도 검증이 필요합니다.
- 복수 위험의 재시도와 대체 경로에는 첫 항목만 처리하는 부분이 남아 있습니다.
- 개선한 n8n 전체 흐름의 재검증과 중복 처리 방지, 사용자 인증과 권한 관리가 남아 있습니다.
- [운영 절차](docs/evidence/07_runbook.md) · [실패 유형](docs/evidence/04_failure_matrix.md) · [기술 설계](docs/evidence/03_architecture_decision.md)
