# UNIVERSE · 로컬 PM 실행

OU에서 다음 명령으로 새 결과를 생성한다. 현재 검증 환경은 Apple Silicon, Python 3.12다.

```sh
OMP_NUM_THREADS=1 .venv/bin/python run.py --out results/new
.venv/bin/python run.py --out results/new --resume
.venv/bin/python -m tests.validate
.venv/bin/python -m tests.energy
```

기본 설정은 32³ 등질량 입자, 64³ 격자, L=64 Mpc/h, z=49→0, 로그 간격 100스텝, seed 42다. CAMB의 z=0 선형 총물질 스펙트럼을 저장한다. h=.674, Ωm=.315, Ωb=.049, As=2.1e−9, ns=.965, 질량 없는 중성미자를 사용한다. 입자는 총물질을 단일 무충돌 성분으로 근사하며 진화 배경은 물질+Λ다. 파일 입력은 --spectrum으로 양의 k[h/Mpc], P[(Mpc/h)³] 두 열을 지정한다. 원본 preview와 동일한 H₀⁻¹ 시간 및 Mpc/h 거리 규약을 사용한다. 정준운동량은 이 단위의 a² dx/dt다.

preview의 CIC stencil, 스펙트럴 Poisson 부호, 성장 ODE, KDK 구적은 유지했다. 시각화용 임의 RMS 정규화는 격자 셀 부피로 정규화한 Gaussian Fourier 초기조건으로 대체했다. 공간 이산화의 영향을 줄이기 위해 초기 입자 Nyquist 이상의 힘 모드를 구형으로 제거한다. 작은 척도의 힘 해상도가 제한되며 비선형 구조의 정확도에는 추가 수렴 시험이 필요하다. 출력 P(k)는 CIC 밀도장의 구각 평균이며 창함수와 shot noise 보정 전이다. 입자 ID는 변경되지 않는 배열 행 번호다.

results/run은 기준 실행이다. 밀도 지도는 공통 색 범위의 전체 깊이 투영, GIF는 5스텝 간격이다. state.h5는 마지막 완료 출력 시점이다. tests/diagnose.py는 ZIP을 푼 디렉터리를 PYTHONPATH로 지정해 원본 구현에서 실행한다. tests/energy.py는 기준 실행의 CAMB 표를 읽어 초기 팽창 구간의 에너지 수지를 별도로 측정한다.

## 두 로컬 Worker로 실행

```sh
python -m distributed.run results/phase-2a/run/initial.h5 /tmp/ou-run/state.h5
python -m visualization.export_snapshot /tmp/ou-run --out /tmp/ou-viewer
python -m tests.distributed_pm
```

Coordinator가 private pipe로 연결된 두 자식 프로세스에 전역 ID 범위별 입자를 배정한다. 각 스텝이 완료될 때 출력 체크포인트를 원자적으로 저장한다. 중단된 실행은 남은 스텝이 있는 출력 체크포인트를 입력으로 지정해 재개한다. exporter는 schema 1과 2를 읽고 실제 스냅샷에 simulation_checkpoint 출처를 기록한다.
