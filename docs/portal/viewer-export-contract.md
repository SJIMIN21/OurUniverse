# 공용 스냅샷 뷰어 export 계약 (제안)

작성: Claude (포털 통합). 대상: Codex 검토용 제안. Codex 브랜치는 수정하지 않았다. 2026-12-08.

## 1. 현재 두 exporter

| 항목 | Codex `visualization/export_snapshot.py` (feature/distributed-pm) | Claude `visualization/portal_export.py` (user-portal-mvp) |
|---|---|---|
| 형식 이름 | `universe-viewer/1` | `universe-viewer/2` |
| 입력 | `state.h5` 하나, `engine.storage.load`로 읽음(엔진 import, 엔진 검증 포함) | `snapshots/*.h5` + `state.h5` (+ 포털 dev 서버는 `initial.h5`도), h5py로 직접 읽고 v2 해시를 같은 규칙으로 독립 검증 |
| 스냅샷 수 | 1 (최종) | 여러 개, step 순 |
| 출력 경로 | `out/<run>/lod<k>.{pos.f32,ids.u32}` | `out/<run>/step-NNNN/lod<k>.{pos.f32,ids.u32}` |
| LOD | 8,192 / 전체 | 8,192 / 65,536 / 전체 (65,536은 32³에서 전체와 같아 중복 제거) |
| 행 순서 | `default_rng(0).permutation(n)` | 같음 (모든 스냅샷이 공유) |
| 좌표 | float32 LE, `mod(x/box, 1)`, 1.0 반올림은 0으로 | 같음 |
| ID | uint32 LE, `ids.max() ≥ 2³²`이면 거부 | 같음, ID 오름차순·유일성도 검사 |
| 매니페스트 메타 | `source`, `step`, `a`, `box_mpc_h`, `particles_per_side`, `mesh`, `engine_version`, `positions_sha256`(float64 원본 x) | `run`, `box_mpc_h`, `particles_per_side`, `mesh`, `omega_m`, `particle_count`, `schedule{total_steps,a_start,a_end}`, 스냅샷별 `step`,`a`,`schema`,`engine`,`state_hash`,`source` |

**확인한 사실:** 포털 dev 서버가 `results/phase-2a/run/state.h5`에서 직접 만든 LOD 0 바이트는 Codex가 커밋한
`results/phase-2a/viewer/run/lod0.{pos.f32,ids.u32}`와 바이트 단위로 같다(`tests/test_snapshots.py::test_phase_2a_initial_and_final`).
즉 좌표 변환·순열·LOD 규칙은 이미 일치하고, 차이는 **스냅샷 개수와 매니페스트 구조**뿐이다.

## 2. 제안: `universe-viewer/3`

두 형식을 합치되 바이트 규칙은 그대로 둔다. 기존 v1 파일은 "스냅샷 1개짜리 v3"로 읽을 수 있다.

```jsonc
{
  "format": "universe-viewer/3",
  "run": "phase-2a/run",
  "engine": "pm-interlaced-cic-1",          // checkpoint manifest.engine
  "engine_build": "3891c9e",                 // git commit, null이면 미상
  "config": {"box": 64.0, "mesh": 64, "particles": 32, "omega_m": 0.315},
  "config_hash": "c236…",                    // checkpoint manifest.config_hash
  "particle_count": 32768,
  "units": {"position": "box fraction [0,1)", "box": "Mpc/h"},
  "schedule": {"total_steps": 20, "a": [0.02, …, 0.04]},   // 체크포인트 schedule 데이터셋 전체
  "permutation": {"rng": "numpy.default_rng", "seed": 0},
  "lod_counts": [8192, 32768],
  "id_dtype": "<u4",                         // 2^32 이상이면 "<u8"
  "partition": {                             // 분산 실행일 때만. 엔진이 기록
    "scheme": "contiguous_id_ranges", "declared_by": "engine",
    "workers": [{"worker": "local-1", "id_start": 0, "id_end": 16384}, {"worker": "local-2", "id_start": 16384, "id_end": 32768}]
  },
  "snapshots": [
    {"id": "step-0000", "step": 0, "a": 0.02, "schema": 2, "state_hash": "5834…",
     "positions_sha256": "…",                // float64 x 원본 해시 (v1의 positions_sha256)
     "source": "results/phase-2a/run/initial.h5",
     "lods": [{"level": 0, "particle_count": 8192, "positions": "step-0000/lod0.pos.f32", "ids": "step-0000/lod0.ids.u32"}, …]}
  ]
}
```

규칙:

1. 원본은 schema-2 체크포인트. export 전에 `state_hash`를 검증하고 불일치면 실패한다.
2. 초기 상태(`initial.h5`)와 출력 시점(`snapshots/*.h5`), 최종 상태(`state.h5`)를 모두 포함한다. 저장되지 않은 시점은 만들지 않는다.
3. 행 순서는 run 전체에서 하나(seed 0 순열). 같은 행 = 같은 입자. ID 파일은 확인용으로 스냅샷마다 둔다.
4. `schedule`, `config`, `partition`은 엔진이 기록한 값을 복사한다. 포털이 코드에서 추정하면 `declared_by: "portal"`.
5. 뷰어는 `format` 접두사로 v1/v2/v3를 모두 읽는다.

## 3. 소유와 다음 단계

- exporter 구현은 Codex가 소유하는 것을 권장한다(엔진 로더 검증을 그대로 쓸 수 있음). 포털은 매니페스트만 소비한다.
- 그 전까지 포털 dev 서버는 exporter 출력에 의존하지 않고 체크포인트를 직접 읽어 같은 바이트를 만든다(`dev_server/checkpoints.py`).
- Codex에 요청: run 폴더에 `partition.json`, 기계 판독 `gates.json` 저장(`docs/portal/engine-data-requirements.md` 4.1절).
