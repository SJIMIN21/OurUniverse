# Codex 실제 Coordinator 연동 요구사항 (포털 관점)

작성: Claude (포털 통합). 대상: Codex (Phase 2B Remote Distributed PM). 2026-12-08.

포털은 Coordinator와 서버 API를 **소비만** 한다. 아래는 개발용 대역(`apps/admin-portal/dev_server`)으로 두 포털을 끝까지 돌려 보며
확인한, 실제 Coordinator가 제공해야 포털이 그대로 연결되는 항목이다. 이름과 형식은 Codex 계약이 우선이며 포털이 맞춘다.
화면별 세부 필드는 [`engine-data-requirements.md`](engine-data-requirements.md)(사용자 포털)와
[`../../apps/admin-portal/REQUIREMENTS.md`](../../apps/admin-portal/REQUIREMENTS.md)(관리자 포털)에 있다.

## 1. 반드시 지켜야 하는 불변식 (포털 테스트가 이미 검사하는 것)

`apps/admin-portal/dev_server/tests/test_integration.py`의 각 테스트는 실제 Coordinator에 그대로 돌릴 수 있는 인수 시험으로 쓸 수 있다.

| 불변식 | 대역 서버의 구현 | 테스트 |
|---|---|---|
| 페어링은 동의가 아니다. 동의·시작 없이는 작업을 배정하지 않는다 | 설정 v1 `consent_granted=0`, claim이 409 | `test_end_to_end…`, `test_consent_withdrawal…` |
| 사용자가 중단하거나 동의를 철회하면 진행 중 임대를 즉시 끝내고, 늦게 온 결과는 받지 않고 지급하지 않는다 | 할당 `cancelled`, submit 409 `lease_ended` | `test_stop_releases_the_lease…` |
| 관리자는 동의·시작을 대신할 수 없다 | 관리자 라우트에 해당 쓰기 없음, 사용자 라우트는 관리자 세션 거부 | `test_user_and_admin_sessions_cannot_cross` |
| 승인·결과 참조·크레딧 발행·감사 기록이 한 트랜잭션 | `BEGIN IMMEDIATE` 안에서 처리, 중간 실패 시 전부 롤백 | `test_verification_credit_and_audit_commit_together` |
| (작업 ID, 보상 역할)당 지급 1회. 재시도·중복 제출·재검증 모두 | SQLite 트리거 + 코드 검사, 정정(역분개) 후에만 재지급 가능 | `test_duplicate_submission…`, `test_expired_lease_retry…` |
| 만료된 임대의 제출 거절, 재배정된 시도만 지급 | 할당 `expired` → 재임대 attempt 2 | `test_expired_lease_retry_pays_only_the_retry` |
| 틀린 결과는 지급 0, 작업 재대기 | 검증 `failed`, Worker 이벤트 기록 | `test_wrong_result_fails_verification…` |
| 원장·감사는 추가만, 해시 체인 | UPDATE/DELETE 트리거 거부, chain-check | `test_every_credit_has_its_audit_event…` |
| 정정은 두 번째 관리자 승인, 양쪽 포털에 역분개로 표시 | `four_eyes` | 같은 테스트 |

## 2. Worker 프로토콜

DESIGN.md("인증 토큰으로 claim, heartbeat, submit")를 따른 대역 형식은 [`api-contract.md`](api-contract.md) 5절. 포털이 필요로 하는 것:

1. **페어링 코드**: 사용자 포털이 짧은 코드를 발급(`POST /v1/me/pairing-codes`)하고 Worker가 그 코드로 등록. Worker 토큰은 사용자 세션과 다른 종류.
2. **heartbeat 응답**에 `desired_state`, `consent_granted`, `may_compute` + `reason`(`consent_required | stopped_by_owner | worker_suspended | paused_by_rule …`), 설정과 버전, 대기 명령, 현재 임대. 포털은 이 값으로 "연산 중 / 중단 대기 / 일시정지 사유"를 보여 준다.
3. **heartbeat 요청**에 `activity`(`idle | computing | paused_by_rule | stopped`), `activity_reason`, 사용량(cpu/gpu/memory), `applied_settings_version`. "computing"은 Worker 자신의 보고일 때만 표시한다.
4. **명령 확인**: `POST /v1/me/workers/{id}/commands`가 돌려준 `command_id`를 Worker가 받았는지(acknowledged) 조회 가능해야 한다.
5. **임대**: `assignment_id`(재시도마다 새 ID), `work_id`(불변 명세 해시), `lease_expires_at`, attempt. 제출은 `assignment_id` 기준.
6. **제출 결과**: verdict와 지급량을 즉시 또는 조회로 알 수 있어야 사용자 포털의 대기(pending)/승인(verified)이 맞는다.

## 3. 데이터 계약

| 항목 | 요청 |
|---|---|
| 작업 명세 | `kind`, `step`, `a_start/a_end`, 입자 ID 범위 `[lo, hi)`(또는 영역 ID), `input_hash`, 사전 고정 `cost_units`, 엔진 빌드, 의존 작업. Phase 2A 보고서의 "작업 ID = 전송 바이트 SHA-256"을 그대로 노출 |
| 검증 기록 | 방법(bitwise/tolerance), 원본·기준 출력 해시, 최대 절대·상대 오차와 허용치, 검사 항목별 결과, `decided_by=system` |
| 스텝 commit | 스텝의 모든 청크 승인 후 체크포인트 ID·`state_hash`·`a`를 원자적으로 전진. `accepted_snapshot_id` 갱신 |
| 체크포인트 | schema v2 그대로. 초기 상태와 출력 시점을 보존(`initial.h5`, `snapshots/*.h5`). 시각화 export는 [`viewer-export-contract.md`](viewer-export-contract.md) |
| 분할 | run마다 `partition.json`(Worker별 ID 범위). 지금은 포털이 `distributed/local.py`에서 재구성 |
| 판정 | 단계별 `gates.json`(name, measured, tolerance, passed). 지금은 `criteria.md` 문장에서 전사 |
| provenance | 모든 레코드에 `live/mock/example`. Coordinator가 실제 계산한 것은 `live`, 시험·주입은 별도 표시 |

## 4. 포털 쪽 남은 연결 작업 (Coordinator가 나오면)

- 대역 서버의 `mock_compute.py`(스케줄러·검증기)를 Coordinator 호출로 교체. 포털 화면과 공개/관리자 API 형식은 유지.
- `dev_worker.py`를 Codex Worker로 교체. 사용자 포털 페어링 화면의 명령 안내를 Worker 설치 방법으로 교체.
- 서버 시뮬레이션의 스냅샷도 실제 run과 같은 `/snapshots/{id}/particles` 경로로 제공(지금 mock 체크포인트는 해시만 있음).
- 통합 테스트(`test_integration.py`)를 Coordinator 대상으로 실행할 수 있게 클라이언트 픽스처를 HTTP로 바꾸기.
