# UNIVERSE Admin Portal

관리자용 Control Center. 사용자 포털(`apps/user-portal`)과 같은 서버 API를 쓰며, 물리 엔진(`engine/`)과 검증 코드는 건드리지 않는다.

## 역할 경계

- 물리 엔진, 수치 검증, Coordinator/Worker, 연산 프로토콜과 데이터 계약은 Codex 담당이다.
- 이 디렉터리는 화면(`src/`)과, 서버 API가 나오기 전까지 쓰는 개발용 서버(`dev_server/`)만 가진다.
- 포털이 서버에 요구하는 API와 데이터는 [REQUIREMENTS.md](REQUIREMENTS.md)에 정리했다. Coordinator가 이 계약을 제공하면 `dev_server/`는 은퇴한다.

## 실행

```sh
cd apps/admin-portal
python -m venv .venv && .venv/bin/pip install -r dev_server/requirements.txt
.venv/bin/python -m dev_server.manage create-admin ops@example.invalid operator,worker_admin,verifier,ledger_auditor,security_admin
.venv/bin/python -m dev_server.manage create-admin audit2@example.invalid ledger_auditor   # 정정 2인 승인용
UNIVERSE_ALLOW_MOCK=1 .venv/bin/python -m dev_server.manage seed-fixtures                 # 선택: MOCK 배지가 붙는 fixture
.venv/bin/uvicorn dev_server.app:app --port 8000

npm install
npm run dev        # http://localhost:5174, /v1 은 localhost:8000 으로 프록시
```

테스트: `.venv/bin/python -m pytest dev_server/tests -q`, 타입 검사: `npm run typecheck`.

## 화면

| 화면 | 실데이터 | fixture(MOCK) 또는 비활성 |
|---|---|---|
| Network Overview | 서버 자원, API 트래픽, 엔진 단계 | 워커·작업 수치와 시계열은 분산 PM 전까지 fixture |
| Simulations | 생성·검증(엔진 capabilities 기준)·시작·일시정지·재개·취소·체크포인트 재시작·브랜치·복제, 감사 기록 | 지원하지 않는 솔버·모듈은 비활성. 시작하면 ROADMAP 2단계까지 대기열 |
| Workers | 페어링·heartbeat·동의(소유자만 변경) | fixture 워커 6대 |
| Scheduler | 큐·의존성 DAG·lease 만료 재배정 로직 | 작업 자체는 fixture |
| Verification | 엔진 자체 테스트·phase gate 결과(results/) | Work Unit 검증은 fixture |
| Credit Ledger | 추가 전용·해시 체인·2인 정정 | fixture 원장은 live 합계와 분리 |
| Scientific Analysis | results/run의 밀도 투영, P(k), 스냅샷 | 가스·온도·별·헤일로·직렬 대 분산 비교는 비활성 |
| Audit Trail | 모든 관리자 변경 | — |

## 불변 조건 (서버에서 강제, `dev_server/tests`에서 검사)

- 관리자 라우트는 모두 권한을 선언하고 서버에서 검사한다. 사용자 세션과 관리자 세션은 서로의 API를 쓸 수 없다.
- Credit은 system이 통과시킨 검증에서만 발행되며, 관리자가 Credit을 만들거나 지우는 API는 없다. 원장·감사 테이블은 UPDATE/DELETE가 트리거로 막혀 있다.
- 정정은 역분개 항목이며 요청자와 다른 관리자가 승인해야 한다.
- 시뮬레이션 설정 버전은 동결되며, 변경은 새 버전 또는 브랜치로만 한다.
- 관리자는 워커 동의·자원 한도를 바꿀 수 없고, 동의하지 않았거나 소유자가 시작하지 않은 워커에는 진단 작업도 보낼 수 없다.
- 취소·체크포인트 재시작·격리·결과 거부·정정은 사유와 대상 이름 재입력을 요구한다.
