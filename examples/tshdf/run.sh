#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  printf 'Usage: bash run.sh /absolute/path/to/tshdf\n' >&2
  exit 2
fi

example_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
binary=$(realpath -- "$1")
if [[ ! -f "$binary" || ! -x "$binary" ]]; then
  printf 'Expected an executable tshdf file: %s\n' "$binary" >&2
  exit 2
fi

# Use a fresh directory each time so existing results are never overwritten.
mkdir -p -- "$example_dir/results"
run_dir=$(mktemp -d "$example_dir/results/run.XXXXXX")
cp -- "$example_dir/orders.json" "$example_dir/orders.ini" "$example_dir/tshdf.conf" "$run_dir/"
cd -- "$run_dir"
printf 'Run directory: %s\n' "$run_dir"
trap 'printf "tshdf example failed; inspect logs in: %s\n" "$run_dir" >&2' ERR

"$binary" --help > help.log 2>&1
"$binary" --infer-schema json orders.json > schema.log 2>&1
"$binary" --make-ini json orders.json generated.ini > make-ini.log 2>&1
"$binary" --test-run orders.ini 10 > test-run.log 2>&1
"$binary" orders.ini > conversion.log 2>&1

if ! cmp -s -- "$example_dir/expected.sam" orders.sam; then
  printf 'Actual SAM differs from the source-derived expectation.\n' >&2
  diff -u -- "$example_dir/expected.sam" orders.sam || true
  exit 1
fi

printf 'Verified: the actual tshdf output matches expected.sam (6 rows).\n'
printf 'Columns: __parent_id,__seq,order_id,customer_name,sku,quantity\n'
cat -- orders.sam
