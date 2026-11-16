# 배포 상태 (P0-1)

> 기록일: 2026-11-16 (KST) · 11.16.md P0-1

## 확정된 현재 실행 방식

- **제공자:** Render (클라우드)
- **공개 URL:** `https://cost-manager-9aye.onrender.com` · Swagger `…/docs`
- **특징:** Render 무료 티어 → 첫 접속 시 콜드스타트 30~60초 기동
- **로컬 대안:** `docker compose up -d --build` 후 `http://localhost:8000/docs`

## 검증 수준 (정직)

- **배포 사실 = 배포자(프로젝트 소유자) 직접 접속 확인 (2026-11-16).** 브라우저로 다음을 확인함:
  - `GET /audit-results` → **JSON 데이터(행들) 반환됨** → Render API가 **Supabase에 저장된 데이터를 읽어온다** = Render + Supabase 둘 다 라이브·연결됨.
  - `GET /docs` → Swagger 문서 화면 정상 표시.
- **DB 연결 위치:** 로컬 `.env`의 `DATABASE_URL`은 `127.0.0.1:5433`(로컬 Postgres)을 가리킨다. Supabase 연결은 **Render 대시보드의 환경변수**에 설정돼 있으며, 로컬 레포에는 없다.
- **이 작업 세션(에이전트)에서는** 아웃바운드 네트워크가 차단되어 직접 curl/psycopg로 확인하지 못했다. 위 검증은 **배포자 본인의 브라우저 접속**으로 이뤄졌다.

## 본인이 직접 해야 하는 것 (증거 보강)

1. 배포 URL `…/docs` 접속 → Swagger 화면 캡처(접속 날짜 포함).
2. `POST /audit`에 합성 비용 1건을 넣어 `risks[]` 응답 캡처. **API 키·DB 주소·개인정보는 화면에서 가린다.**
3. 엔드포인트별 응답(최소 `GET /`, `GET /audit-results`) 상태코드 확인 후 캡처.
4. 인증이 없으므로 공개 데모에는 **합성 데이터만** 올린다(실제 비용/이름 금지).

## 표현 일치 점검 (완료)

- `docs/portfolio.html`: 'LIVE 배포'·Render URL 유지, 미완료 항목의 낡은 'LangGraph API 미연결' 문구 수정.
- `docs/portfolio_content.md`: '클라우드 배포 미검증' → 'Render 배포(접속 가능)'로 정정, 'LangGraph 독립 구현' → '연결됨'.
- `README.md`: 배포 데모 로컬 URL 유지(배포 URL은 본인 확인 후 기재 가능).
