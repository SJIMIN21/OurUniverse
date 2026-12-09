#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python_bin=".venv/bin/python"
export OMP_NUM_THREADS=1
for seed in 42 913457; do
    for steps in 1024 2048; do
        "$python_bin" -m tests.scalable_reference "$seed" "$steps"
    done
    for outer in 64 128 256; do
        "$python_bin" -m tests.scalable_regions "$seed" "$outer" .01 13.5
    done
done
"$python_bin" -m tests.scalable_regions 42 32 .01 13.5
"$python_bin" -m tests.scalable_regions 42 128 .0025 13.5
"$python_bin" -m tests.scalable_regions 42 128 .01 6
for result in results/phase-3g/region-*.json; do
    "$python_bin" -m tests.scalable_forces "$result"
done
for module in encounter geometry box memory cost summary figures; do
    "$python_bin" -m "tests.scalable_$module"
done
