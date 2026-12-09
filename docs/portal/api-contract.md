# Portal API v1 계약 (사용자·관리자 공통 개발 서버)

작성: Claude (포털 통합). 기준: DESIGN.md "포털 공통 API v1". 2026-12-08, 브랜치 `feature/portal-integration`.

이 문서는 두 포털이 함께 쓰는 개발 서버 `apps/admin-portal/dev_server`(FastAPI + SQLite 1개)가 제공하는 계약이다.
이 서버는 Codex의 Coordinator가 생길 때까지 쓰는 **개발용 대역**이며, 실제 Coordinator가 이 계약을 그대로 따를 필요는 없다.
Codex가 계약을 정하면 포털이 그쪽 이름에 맞춘다. 기계 판독용 스키마는 [`openapi.json`](openapi.json)
(`python -m dev_server.manage export-openapi`로 생성).

## 1. 공통 규칙 (두 포털 동일)

| 항목 | 규칙 |
|---|---|
| 리소스 | 평평한 JSON 객체. 모든 응답에 `provenance` 포함 |
| 목록 | `{items: [...], provenance}` |
| 오류 | `{code, message[, detail]}`. 401 미인증, 403 권한 부족 또는 다른 포털 세션(`wrong_portal`), 404, 409 상태 충돌, 422 입력 오류 |
| 미생성 값 | `null` (0이나 빈 문자열로 채우지 않음) |
| 시각 | ISO-8601 UTC, `Z` 접미사 |
| 크레딧·비용 | 실수(float). 지급량 = 승인 작업의 사전 고정 `cost_units` × 정책 비율. 실행 시간과 무관 |
| provenance | `live` 실제 서버 상태 또는 실제 엔진 출력 · `mock` 개발용 대역(모의 연산 포함) · `example` 절차적 예시 · `mixed` live와 mock이 섞인 요약 |
| 바이너리 | 입자 데이터는 `application/octet-stream`, 헤더 `x-provenance`, `x-state-hash`, `x-step`, `x-a` |
| 인증 | `Authorization: Bearer <token>`. 사용자 세션, 관리자 세션, Worker 토큰은 서로 다른 종류이며 교차 사용 불가 |

사용자 포털 클라이언트(`src/api/client.ts`)는 이 형식과 UI 픽스처 서버의 envelope(`{data, provenance, generated_at}`)을 모두 읽는다.

## 2. 같은 데이터, 두 API

공개 API는 키를 `<리소스>_id`로, 관리자 API는 DB 행 그대로 `id`로 준다. 값과 타입은 같으며
`tests/test_integration.py`가 같은 Worker·원장 항목·기여도를 양쪽에서 읽어 일치를 검사한다.

| 개체 | 공개 API (`/v1`) | 관리자 API (`/v1/admin`) |
|---|---|---|
| 사용자 | `user_id` (= `account_id`) | `owner_id`, `account_id` |
| Worker | `worker_id`, `desired_state`, `consent.granted`, `status` | `id`, `desired_state`, `consent.granted`, `status` |
| 작업 | `work_id`, `particle_range: [lo, hi]` | `id`, `particle_range: "lo-hi"` |
| 원장 | `entry_id`, `work_id`, `amount`, `reverses_entry_id` | `id`, `work_unit_id`, `amount`, `reverses_entry_id` |
| 시뮬레이션 | `simulation_id` | `id` |
| 스냅샷 | `snapshot_id` | 체크포인트 `id` |

통일한 열거값:

- `desired_state`: `started | stopped` (사용자 포털의 `computing`을 `started`로 바꿈)
- 시뮬레이션 `status`: `draft | queued | running | paused | completed | cancelled | failed`
- Worker `status`: `active | suspended | quarantined | retired` (`retired` = 사용자가 컴퓨터 연결 해제)
- 작업 `status`: `blocked | ready | leased | submitted | verifying | verified | rejected`
- 할당 `status`: `pending | leased | submitted | expired | reassigned | cancelled`
- 설정(`ComputeSettings`): 사용자 포털 형식 하나로 통일(`cpu_limit_pct`, `memory_limit_gb`, …, `schedule{enabled,start,end,days}`). 관리자는 읽기만 한다

## 3. 공개 API (사용자 포털)

| 요청 | 응답 / 비고 |
|---|---|
| `POST /auth/signup` `{email, password, display_name}` | 201 `{token, account_id, user{user_id, display_name, email, created_at}}` |
| `POST /auth/signin` | 같은 형식. 관리자 계정은 거부 |
| `POST /auth/signout`, `GET /me` | |
| `POST /auth/demo` | 404 `demo_unavailable` (UI 픽스처 서버 전용) |
| `GET /me/workers`, `GET/PATCH/DELETE /me/workers/{id}` | DELETE = 동의 철회 + 임대 종료 + 토큰 폐기, 행은 원장·감사를 위해 `retired`로 보존 |
| `POST /me/pairing-codes` | `{code: "ABC-DEF", expires_at}` (10분) |
| `POST /me/workers/{id}/consent` `{granted: bool}` | 철회 시 `desired_state=stopped`, 진행 중 임대 즉시 취소 |
| `GET/PUT /me/workers/{id}/settings` | PUT 본문은 `ComputeSettings` 또는 `{settings, base_version}`(낙관적 동시성, 409 `stale_settings`) |
| `POST /me/workers/{id}/commands` `{command: start\|stop, request_id}` | 202 `{command_id}`. 같은 `request_id`는 같은 결과. start는 동의 없으면 409 `consent_required`. stop은 임대 즉시 취소 |
| `GET /me/contribution` | DESIGN 필드(`pending_credits`, `verified_credits`, `lifetime_work`) + `completed_work_units`, `by_kind`, `by_simulation`, `timeline`(60일), `achievements` |
| `GET /me/ledger`, `GET /me/work-units` | 본인 항목만 |
| `GET /me/simulations/{id}/my-work` | 본인의 승인·지급된 작업이 다룬 입자 ID 범위 |
| `GET /simulations` | 실제 엔진 run(`sim_ref_<key>`) + 서버 시뮬레이션(초안 제외) |
| `GET /simulations/{id}` | DESIGN 필드 + `total_steps`, `a_start`, `z_start`, `z_end`, `current_z`, `time_start_h0inv`, `time_end_h0inv`, `box_mpc_h`, `particles_per_side`, `mesh`, `mode`(`reference \| local_distributed \| distributed`), `partition`, `compute`(`engine \| mock`) |
| `GET /simulations/{id}/progress` | 서버로 계산하는 시뮬레이션만. 현재 스텝의 청크 수·상태, `phase` |
| `GET /simulations/{id}/snapshots`, `GET /snapshots/{id}` | 실제 run: 체크포인트 파일마다 하나(`ref.<key>.<step:03d>`). mock: 해시뿐인 체크포인트, `lods: []` |
| `GET /snapshots/{id}/particles?lod=&field=positions\|ids` | float32 xyz(상자 단위 [0,1)) 또는 uint32 전역 ID. 모든 LOD·스냅샷이 같은 순열(seed 0)을 공유 |
| `GET /snapshots/{id}/density.png`, `/checkpoint` | 엔진이 쓴 PNG, 원본 HDF5 |
| `GET /simulations/{id}/distributed-report` | Phase 2A 분산 대 직렬 검증 (`DistributedReport` 타입) |
| `GET /network/stats`, `GET /engine/status` | 네트워크 요약, 엔진 단계·검증(전사본 + 실시간 게이트) |
| `GET /engine/remote-validation` | Phase 2B 원격 분산 PM loopback 검증(`RemoteValidation` 타입). `results/phase-2b`가 없으면 404. 아래 4절 참고 |

시간·redshift 범위는 고정값이 아니다. `a_start`, `target_a`, `total_steps`는 체크포인트의 `schedule` 데이터셋에서,
각 스냅샷의 `a`·`step`은 파일 메타데이터에서 읽는다. `time_*_h0inv`는 그 `a`와 설정의 `omega_m`으로 평탄 ΛCDM
나이를 1/H₀ 단위로 계산한 값이다(엔진 단위계와 동일, `h`를 가정하지 않음).

## 4. 관리자 API

기존 PR #2 계약 그대로이며(`apps/admin-portal/REQUIREMENTS.md`) 다음만 추가했다.

| 요청 | 비고 |
|---|---|
| `GET /admin/me` | `dev_mock_compute: bool` 추가 |
| `POST /admin/dev/mock-simulations` `{steps}` | **개발 전용.** `UNIVERSE_ALLOW_MOCK=1`이 아니면 403 `mock_disabled`. 권한 `sim:control`. 결과물 전부 `provenance=mock` |

| `GET /admin/engine/remote-validation` | 공개 `/engine/remote-validation`과 **같은 본문**(권한 `read`). 관리자 Distributed PM 화면이 사용 |

`/admin/engine/status`의 `milestones`는 공개 API와 같은 `{stage, title, state}` 형식으로 맞췄다.

### Phase 2B 원격 검증 응답 (`remote_pm.py`)

Codex의 `results/phase-2b`(`loopback.json`, `cli.json`, `phase2a-regression.txt`, `report.md`)를 그대로 읽는다. 판정 기준은
report.md가 밝힌 값(x/p 1e-10, 셸 파워 상대 1e-9, 질량 상대 1e-12)이며 서버는 비교만 한다.

| 필드 | 내용 |
|---|---|
| `verdict` | 모든 판정 가능한 check가 통과하면 `pass` |
| `source` | `{branch, commit, location, files}`. `fetch-results.sh`가 쓰는 `SOURCE.json`에서 읽음 |
| `scope` | `host`, `not_measured`(교차 하드웨어 재현성, WAN, NAT, 실제 배포) |
| `pipeline` | 한 스텝의 작업 단계(`deposit-start → reduce+FFT → drift → deposit-end → reduce+FFT → finish → commit`), `global=true`는 전역 중력장 계산 |
| `cases[]` | `normal/limited/disconnect/stall/duplicate/heartbeat`별 바이트, 실패 임대 바이트·시간, 재배정, heartbeat, 계산/전송+대기/reduce+FFT 시간, 최대 x/p/P 오차, 판정 |
| `checks[]` | `{name, measured, tolerance, passed}` |
| `phase2a_regression[]`, `cli`, `field_reuse` | Phase 2A 재실행, CLI 통합 지표, 장 재사용 절약량(기본 꺼짐) |
| `caveats[]` | 시간 합산 겹침, 대역 제한은 측정이 아님, 프레임 바이트만, **기여도 회계에 쓰지 않음** |
| `live_coordinator` | 항상 `{connected: false, note}`. 실제 Coordinator API가 생기기 전까지 실시간 상태로 보이지 않게 한다 |

엔진 capabilities의 `execution`·`domain_decomposition`에 `validated:phase-2a`, `validated:phase-2b-loopback` 상태를 추가했다.
`supported`가 아니므로 포털에서 새 시뮬레이션에 고를 수 없다(`test_validated_distributed_modes_stay_unselectable`).

## 5. Worker 프로토콜 (개발용 대역)

| 요청 | 비고 |
|---|---|
| `POST /worker/pair` `{code, name, worker_version, hardware}` | 201 `{worker_id, token}`. 페어링은 동의가 아니다: 설정 v1은 `consent_granted=0` |
| `POST /worker/heartbeat` `{activity, activity_reason, usage, applied_settings_version}` | `{desired_state, status, consent_granted, may_compute, reason, settings_version, settings, commands, lease}` |
| `POST /worker/claim` | `{lease: {assignment_id, work_id, kind, step, input_hash, spec, lease_expires_at, compute}}` 또는 `{lease: null}`. 동의·시작·활성 상태가 아니면 409와 사유 |
| `POST /worker/submit` `{assignment_id, output_hash, wall_seconds}` | 서버 검증기가 즉시 재계산 → `{verdict, credited}`. 중복 제출 409 `duplicate_submission`, 만료 임대 409 `stale_lease`, 취소된 임대 409 `lease_ended` |

모의 연산은 `output_hash = sha256("mock-compute-v1|" + input_hash)`이며 물리 계산이 아니다. 작업 `spec.compute = "mock"`,
시뮬레이션 이름 "DEV mock compute (no physics)", 모든 작업·할당·검증·체크포인트·크레딧이 `provenance=mock`이다.
Worker 자체(페어링·동의·시작/중단·임대)는 실제 코드 경로이므로 `live`다.
