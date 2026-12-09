# 사용자·관리자 포털 통합 보고

브랜치 `feature/portal-integration` = main + `admin-portal-mvp`(PR #2) + `user-portal-mvp`(PR #1) + 통합 작업.
엔진·분산 연산 코드(`engine/`, `distributed/`, `tests/`, `results/`)와 Codex 브랜치는 수정하지 않았다. 2026-12-08.

2차(같은 날): Phase 2B(`feature/remote-pm @ 6fc4625`) 원격 PM 검증·성능 지표를 두 포털에 반영했다. 관리자 포털에
**Distributed PM** 화면(전역 중력장 단계, 재배정·통신량·병목, 지원 물리 모듈·알고리즘)을 추가하고, 사용자 포털 Community에
Phase 2B 카드를 넣었다. 실행 스크립트에 테스트 사용자 계정 생성과 pnpm 없는 환경 대응을 넣었다.

## 1. 실행 방법

처음 한 번:

```bash
python3 -m venv .venv && .venv/bin/pip install -r apps/admin-portal/dev_server/requirements.txt -r requirements.txt
```

실행(한 명령, Ctrl-C로 셋 다 종료):

```bash
scripts/dev-portals.sh --fetch      # Phase 2A(feature/distributed-pm), 2B(feature/remote-pm) 결과를 git archive로 읽기 전용 복사
```

- 서버 http://localhost:8000/docs · 사용자 http://localhost:5173 · 관리자 http://localhost:5174
- 결과를 이미 받았으면 `--fetch` 없이, DB를 비우려면 `--reset`. pnpm이 없으면 `npx pnpm@10.28.0`으로 자동 실행한다.
- **테스트 계정**은 처음 실행할 때 만들어지고 비밀번호가 파일에만 한 번 기록된다(둘 다 gitignore):
  - 관리자: `apps/admin-portal/dev_server/data/dev-admins.json` — `admin@dev.local`(전체 역할), `auditor@dev.local`(정정 2인 승인용)
  - 사용자: `apps/admin-portal/dev_server/data/dev-user.json` — `user@dev.local`
  - 사용자 포털의 Join 화면에서 새 계정을 만들어도 된다.
- 모의 Worker 연결: 사용자 포털 *Start Contributing*에 나온 코드로
  `cd apps/admin-portal && ../../.venv/bin/python -m dev_server.dev_worker --code ABC-DEF`
- 브라우저 E2E + 스크린샷: `node scripts/e2e/portals-e2e.mjs` (Playwright 필요. 설치된 Chrome을 쓰려면 `PW_CHANNEL=chrome`)

UI만 볼 때는 기존처럼 `pnpm --filter user-portal dev:fixtures`(픽스처 서버, 포트 8787)도 쓸 수 있다.

## 2. 무엇을 통합했나

| 항목 | 내용 |
|---|---|
| 서버 하나, DB 하나 | `apps/admin-portal/dev_server`(FastAPI + SQLite)를 두 포털의 공용 개발 서버로 사용. 사용자 포털 Vite 프록시 기본값을 8000으로, 관리자 포털을 5174로 고정 |
| 응답 형식 | 두 포털 모두 평평한 리소스 + `provenance`, 목록 `{items, provenance}`, 오류 `{code, message}`. 사용자 클라이언트는 `req()`에서 두 형식을 모두 읽음 |
| 데이터 타입 | `desired_state` = `started/stopped`, 시뮬레이션 상태에 `queued/failed`, `provenance`에 `mixed`, 설정은 사용자 포털 `ComputeSettings` 하나로, 엔진 마일스톤 `{stage,title,state}` |
| 누락 endpoint 추가 | `GET /simulations`, `/simulations/{id}/progress`, `/snapshots`, `/distributed-report`, `/snapshots/{id}/particles`·`density.png`·`checkpoint`, `/me/simulations/{id}/my-work`, `PATCH/DELETE /me/workers/{id}`, `/worker/claim`, `/worker/submit`, `/admin/dev/mock-simulations` |
| 모의 연산 | `dev_server/mock_compute.py`(스케줄러·검증기)와 `dev_worker.py`. 해시 대역 작업이며 물리 계산 없음. 결과 전부 `provenance=mock`, 화면에 "Development data", 관리자 원장은 "Fixture ledger"로 분리 합산 |
| 실제 시각화 | `dev_server/checkpoints.py`가 `results/run`(1B)과 `results/phase-2a/run/{initial,state}.h5`를 직접 읽어 v2 해시 검증 후 LOD를 제공. 시간·redshift 범위는 체크포인트 `schedule`에서 읽음 |
| 원장 | DESIGN.md대로 (작업 ID, 보상 역할) 유일 지급을 DB 트리거로 강제(기존은 할당 ID까지 포함해 재시도마다 지급 가능했음) |
| 빌드 | 두 React 메이저(18/19)가 한 pnpm 작업공간에 있어 사용자 포털 타입 검사가 깨지던 문제를 `hoistPattern`으로 해결 |

## 3. E2E 시나리오 결과 (실제 개발 서버 + 브라우저)

`node scripts/e2e/portals-e2e.mjs`, 전부 통과. 상세: [`test-results.md`](test-results.md), 스크린샷: [`screenshots/`](screenshots/).

| 단계 | 결과 | 스크린샷 |
|---|---|---|
| 사용자 가입·로그인, 페어링 코드 | 통과 | 01 |
| Worker 등록, 동의 전에는 배정 불가 | 통과 | 02 |
| 동의 후 연산 시작 | 통과 | 04 |
| 관리자 포털에서 같은 Worker·소유자·동의·스위치 | 통과 | 03 |
| 관리자가 mock 시뮬레이션 생성·시작, 작업 배정, 서버 검증 | 통과 | 05, 06 |
| 승인 기여도 양쪽 일치 (사용자 7 = 관리자 7, 원장 항목 5 = 5) | 통과 | 07, 08 |
| 사용자 중단 → 관리자 화면 `stopped`, 임대 취소, 이후 지급 없음 | 통과 | 09, 10 |
| Phase 2A 초기(z=49)·최종(z=24) 스냅샷 3D, Worker별 ID 영역 | 통과 | 11 |
| Phase 2B loopback 검증이 두 포털에 같은 값으로, 실시간 Coordinator가 아닌 것으로 표시 | 통과 | 12, 13 |
| 관리자 Distributed PM: 전역 중력장 단계 2개, 케이스별 재배정·통신량 | 통과 | 12 |

## 4. 보안·원장 검증 (서버 테스트 41개 통과)

- 권한 침범: 사용자 세션으로 관리자 API → 403 `wrong_portal`, 관리자 세션으로 사용자 API → 403, Worker 토큰은 세션 아님 → 401, 다른 사용자의 Worker 조회·동의·시작·설정·삭제 → 404, viewer 역할의 변경 → 403.
- 중복 지급 방지: 같은 할당 재제출 409, 승인 재실행 지급 0, 수동 INSERT도 DB가 거부, 만료 후 재시도는 재시도분만 1회 지급.
- 트랜잭션 정합성: 판정과 지급 사이에서 강제로 실패시키면 판정·지급·감사·임대 변경이 모두 롤백. 모든 지급 항목은 같은 트랜잭션의 `verification.decided` 감사 기록에 ID가 남고, 원장·감사 해시 체인 검증 통과.
- 동의 철회·중단: 진행 중 임대 즉시 취소, 늦은 결과 거절, 재시작은 동의 전까지 409, 관리자 진단 작업도 거절.
- 실제 데이터: 변조한 체크포인트는 409 `checkpoint_invalid`. Phase 2A 최종 스냅샷 LOD 0은 Codex의 viewer 출력과 바이트 일치.
- Phase 2B: 결과 파일이 없으면 404(만들어 내지 않음), 허용치를 넘는 오차·재배정 없는 장애 케이스·실패한 2A 재실행은 `fail`.
  2A/2B로 검증된 분산 실행 모드는 Coordinator가 연결되기 전까지 새 시뮬레이션에서 선택할 수 없다(`test_remote_pm.py`).

## 5. 화면별 데이터 출처 (2차 기준)

| 화면 | 실제 데이터(LIVE) | 모의(MOCK) 또는 비활성 |
|---|---|---|
| 관리자 Distributed PM | Phase 2B 6개 케이스, 판정, 바이트·시간·재배정, 2A 분할 검증, 엔진 capabilities | 실시간 Coordinator 없음을 맨 위에 명시 |
| 관리자 Network Overview | 서버 자원, API 트래픽, 엔진 단계 | Worker·WU 수치는 실제 Coordinator 전까지 dev mock |
| 관리자 Scientific Analysis | results/run 밀도 투영, P(k), 진화 | 가스·온도·별·헤일로 비활성 |
| 사용자 Explore | results/run(1B, 100스텝), Phase 2A 초기·최종 스냅샷, Worker별 ID 강조 | 공유 우주(mock) 시뮬레이션은 해시뿐 |
| 사용자 Community | 엔진 단계, 1B 검증, 2A 분할 보고, 2B 네트워크 시험 | 참가자·검증 작업 수는 dev 서버 등록 기준 |

## 6. 알려진 한계와 후속

- 모의 연산은 해시 대역이다. 실제 원격 분산 연산은 Codex Phase 2B Coordinator가 필요하다 → [`coordinator-requirements.md`](coordinator-requirements.md).
- 사용자 포털의 "공유 우주" 카드는 목표를 "today(z=0)"로 표기한다. mock 시뮬레이션의 목표는 z=24라 문구가 맞지 않는다(사용자 포털 스레드에 전달).
- 엔진 검증 요약(`engine-status.json`)은 아직 수기 전사다. Codex의 `gates.json`이 생기면 서버가 직접 읽는다.
- 두 exporter 형식 통합은 제안 단계다 → [`viewer-export-contract.md`](viewer-export-contract.md).
- 개발 서버는 개발 전용이다. 운영 배포용 인증·속도 제한·HTTPS는 범위 밖이다.
- Phase 2B는 한 호스트의 loopback 시험이다. 관리자 화면의 통신량·병목은 그 시험의 값이며 실시간 값이 아니다. 실시간화는 Coordinator 이벤트가 필요하다 → [`coordinator-requirements.md`](coordinator-requirements.md) 4절.
- Phase 2B 화면의 일부 설명(케이스 설명, 8³/16³ 크기)은 report.md 문장에서 전사했다. Codex가 케이스 메타데이터를 파일에 넣으면 교체한다.
- `results/run`(1B 참조 run)은 schema v1이라 해시 검증이 없다. Phase 2B 자체는 스냅샷을 새로 만들지 않아, 3D는 Phase 2A 스냅샷만 있다.
- Global–Local Gravity(ROADMAP 3)는 Codex 개발 예정이라 capabilities에서 `planned`로 둔다.
- 토큰 발행·거래는 구현하지 않았다.
