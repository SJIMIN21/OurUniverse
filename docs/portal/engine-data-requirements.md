# Portal → Engine data requirements

작성: Claude (웹 플랫폼·시각화). 대상: Codex (엔진·분산 연산). 2026-12-08 기준.

포털은 엔진 출력과 서버 API를 **읽기만** 한다. 아래는 사용자·관리자 포털이 실제 데이터를 보여주기 위해 필요한 항목이며, 형식은 Codex가 정의하는 데이터 계약을 따른다. 이름이 다르면 계약 쪽 이름에 맞춰 포털을 고친다. 각 항목에 현재 상태와 포털의 임시 처리를 적었다.

## 1. 시각화용 스냅샷 (우선순위 높음)

| 요청 | 이유 | 현재 상태 | 포털 임시 처리 |
|---|---|---|---|
| 출력 시점마다 입자 상태 보존. 예: `results/<run>/snapshots/state-NNN.h5` (schema v2 그대로) | 3D 구조 형성 재생. 지금은 `state.h5`가 마지막 시점으로 덮어써짐 | `results/run`은 최종 1개 (v1, step 100) | 3D는 최종 시점만, 중간 시점은 밀도 PNG만 표시. 임의 생성 없음 |
| 위 파일의 위치·주기를 계약에 명시 (예: 5스텝마다) | exporter가 자동 탐색 | 없음 | `snapshots/*.h5`와 `state.h5`를 모두 읽음 |
| 용량이 문제라면 시각화 전용 경량 출력 허용: float32 위치 + uint64 ID + 매니페스트(step, a, 원본 state_hash) | 1024³ 이상에서 전체 체크포인트 보존 비용 | 없음 | exporter가 같은 포맷으로 변환 가능 |
| 밀도 투영을 PNG와 함께 원시 배열로도 저장 (예: `density-NNN.npy`, float32, log 이전 값) | 포털에서 색 범위·컬러맵을 통일하고 확대 시 선명하게 | PNG만 | PNG 그대로 표시 |

포털 측 구현: `visualization/portal_export.py`(포털 전용, 형식 `universe-viewer/2`)는 schema v1(행 번호 = ID)과 v2(정렬된 uint64 ID, SHA-256 `state_hash`)를 모두 읽는다. v2 해시는 `engine/storage.py`와 같은 규칙으로 검증하며(엔진이 쓴 v2 파일로 확인), 불일치 파일은 거부한다. 모든 스냅샷에 같은 ID 순서를 사용해 입자를 시점 간 추적한다. 뷰어 ID는 현재 uint32이며 2³²개를 넘으면 확장이 필요하다.

## 2. 실행(run) 매니페스트

`results/<run>/run.json` (또는 서버 API) 하나로 다음을 제공해 주길 요청한다.

- run 이름, 엔진 버전(`engine`), 빌드 커밋, 설정(`config`)과 `config_hash`
- 초기조건 출처: 스펙트럼 파일과 해시, seed, 정규화 방식
- 시간표(schedule), 출력 시점 목록과 각 파일 경로·`state_hash`
- 이 run이 어떤 검증 결과(아래 3절)에 해당하는 빌드로 계산됐는지

현재는 포털이 디렉터리 이름과 파일명 규칙(`density-NNN.png`)으로 추정한다.

## 3. 검증 결과 (기계 판독용)

`results/fix-1b/gates.txt`의 JSON처럼 측정값은 이미 기계 판독 가능하다. 다음을 한 파일에 같이 두면 포털이 수기 전사 없이 바로 읽을 수 있다.

```json
{ "phase": "1B", "build": "467dd0a", "approved": true,
  "gates": [ { "id": "energy", "measured": 0.00644, "threshold": "< 0.01", "passed": true, "config": "32³/64³ weak field" } ],
  "scope": "early linear regime, k≈0.098 h/Mpc, a=0.02–0.04" }
```

현재 포털은 `apps/user-portal/dev/fixtures/engine-status.json`에 값을 옮겨 적고 출처 커밋을 표시한다.

## 4. 분산 연산 (Phase 2A) 연동에 필요한 정보

포털은 서버 API(DESIGN.md 포털 공통 API v1)로 받는다. 서버가 Coordinator에서 얻어야 하는 값은 다음과 같다.

| 화면 | 필요한 값 |
|---|---|
| 내 컴퓨터 | worker_id, connected, computing(Worker 자체 보고), current_work_id, 마지막 heartbeat, 일시중지 사유(배터리·사용 중·온도), CPU/GPU/메모리 사용량, 적용된 설정 버전 |
| 시작/중단 | `POST /v1/me/workers/{id}/commands` → command_id, 이후 Worker가 적용했는지 확인 가능한 상태 |
| 작업 내역 | work_id, kind(질량 할당·kick/drift·검증), step, a_start/a_end, 입자 ID 범위, input_hash, output_hash, 상태(임대·제출·검증 중·승인·거절), 시각 |
| 우주 진행 | 현재 step, a, target_a, 스텝 내 단계(deposit·FFT·kick/drift·검증·commit), 청크 총수/임대/제출/승인 수, 마지막 commit 시각, accepted_snapshot_id |
| 내 기여 입자 | 사용자별로 승인된 작업의 입자 ID 범위 목록 (3D에서 강조) |
| 기여도 | 승인 작업 × 사전 고정 비용 (pending/verified/lifetime_work), 원장 항목 |

포털이 가정한 필드는 `apps/user-portal/src/api/types.ts`에 있다. `[DESIGN]` 표시는 DESIGN.md의 최소 계약이고 나머지는 제안이다. Phase 2A 계약 문서가 나오면 그에 맞춰 타입과 화면을 고친다.

### 4.1 Phase 2A 결과(feature/distributed-pm @ 3891c9e)를 포털이 읽는 방식

- 3D: `results/phase-2a/run/initial.h5`(step 0, a=0.02)와 `state.h5`(step 20, a=0.04)를 `portal_export.py`로 내보내 초기·최종 두 시점을 표시한다. 두 파일 모두 v2 해시를 검증했다. 중간 스텝은 저장되지 않았으므로 보간하거나 만들지 않는다. `results/phase-2a/viewer/run`(universe-viewer/1, 최종 1개)은 포털 export가 없을 때 대체 입력으로 읽는다.
- Worker 영역: `distributed/local.py`의 `np.array_split(arange(n), 2)`로 Worker 1 = ID [0, 16384), Worker 2 = [16384, 32768)이다. 이 분할은 결과 파일에 기록되어 있지 않아서 포털이 코드에서 재구성했고, 화면에도 그렇게 표시한다. **요청:** run 폴더에 `partition.json`(`{scheme, workers:[{worker, id_start, id_end}]}` 또는 스텝별 작업 목록)을 저장해 주면 포털은 그 값을 그대로 쓴다.
- 검증·성능: `measurements.json`(normal/recovery, steps 오차, accepted, retries, duplicate_rejections)과 `standalone.json`을 읽는다. 허용 기준은 `criteria.md` 문장에서 옮겨 적었다(위치·운동량 < 1e-10, 파워 < 1e-9, 질량 < 1e-12). **요청:** 기준과 판정을 기계 판독 형식(`gates.json`: name, measured, tolerance, passed)으로 함께 저장.
- 실행 일정: 매니페스트의 `schedule`(total_steps, a_start, a_end)은 체크포인트의 `schedule` 데이터셋에서 계산한다.
- 실제/모의 구분: 이 실행은 한 컴퓨터의 로컬 프로세스 2개로, 화면에서 "local_distributed"로 표시하고 원격 참여자나 사용자의 기여로 표시하지 않는다. 원격 Worker API가 생기기 전까지 내 컴퓨터·작업·크레딧 화면은 "Simulated connection" 안내와 함께 개발용 픽스처 데이터만 보여 준다.

### 4.2 Exporter 충돌 정리

feature/distributed-pm은 포털이 만든 `visualization/export_snapshot.py`를 같은 경로에서 수정했다(엔진 로더 사용, `universe-viewer/1` 단일 스냅샷, `visualization/__init__.py` 삭제). 같은 파일을 두 브랜치가 다르게 바꾸면 main에서 충돌이 나므로 다음과 같이 나눈다.

- `visualization/export_snapshot.py`는 Codex 소유로 넘긴다. 포털 브랜치는 이 파일을 merge-base(0646a36) 상태 그대로 두어 Codex 버전이 충돌 없이 들어가게 한다.
- 포털 exporter는 `visualization/portal_export.py`(+ `test_portal_export.py`)로 옮겼다. 엔진을 import하지 않고 v1/v2를 읽고, v2 해시를 독립 검증하며, 여러 스냅샷과 `schedule`을 담은 `universe-viewer/2`를 쓴다. `--engine-check`를 주면 엔진 로더 검사를 추가로 실행한다.
- `__init__.py` 삭제는 그대로 받아도 된다(네임스페이스 패키지로 `python -m visualization.portal_export`가 동작).
- 두 형식을 하나로 합치는 뷰어 계약은 포털 통합 작업에서 `docs/portal/`에 제안한다. 그 전까지 포털 dev 서버는 두 형식을 모두 읽는다.

## 5. 포털이 지키는 규칙

- 엔진·검증 코드와 `results/`는 수정하지 않는다. 읽기만 한다.
- 실제 엔진 출력은 "Real engine output", 개발용 fixture는 "Development data", 절차적 예시는 "Illustrative example"로 구분 표시한다.
- 엔진이 아직 계산하지 않는 물리량(halo, 가스, 온도, 별, 금속량)은 ROADMAP 단계와 함께 비활성으로만 표시한다.
- 저장되지 않은 중간 시점은 보간이나 생성으로 채우지 않는다.
