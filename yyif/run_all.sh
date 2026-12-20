#!/bin/bash
# ./run_all.sh [CIRCUIT_DIR] [OUTPUT>0]   needs: cargo python3 git internet; forge_patch.py in cwd
set -euo pipefail

CIRC="${1:-ghostneuron_public/circuit}"
OUT="${2:-28444}"
Y=$(( OUT + 703 ))

command -v cargo >/dev/null || { echo "need rust: curl https://sh.rustup.rs -sSf | sh -s -- -y; source ~/.cargo/env"; exit 1; }

for f in network.ezkl pk.key vk.json srs settings.json input.json; do
    [ -f "$CIRC/$f" ] || { echo "missing $CIRC/$f"; exit 1; }
done

[ -d ezkl ] || git clone --depth 1 --branch v23.0.5 https://github.com/zkonduit/ezkl.git

grep -q __FG ezkl/src/circuit/ops/layouts.rs || python3 forge_patch.py ezkl/src/circuit/ops/layouts.rs
grep -q '^#!\[warn(' ezkl/src/lib.rs || sed -i.bak 's/^#!\[deny(/#![warn(/' ezkl/src/lib.rs

( cd ezkl && cargo build --release --no-default-features --features "ezkl,no-banner,parallel-poly-read" --bin ezkl )
B="ezkl/target/release/ezkl"

"$B" gen-witness -D "$CIRC/input.json" -M "$CIRC/network.ezkl" -O wit.json

python3 - "$OUT" <<'PY'
import json,sys
p=21888242871839275222246405745257275088548364400416034343698204186575808495617
OUT=int(sys.argv[1])
le=lambda v:(v%p).to_bytes(32,'little').hex(); be=lambda v:'0x'+(v%p).to_bytes(32,'big').hex()
w=json.load(open('wit.json')); w['outputs']=[[le(OUT)]]
if 'pretty_elements' in w: w['pretty_elements']['outputs']=[[be(OUT)]]
json.dump(w,open('wit.json','w')); print('witness output set to', OUT)
PY

Y="$Y" "$B" prove -W wit.json -M "$CIRC/network.ezkl" --pk-path "$CIRC/pk.key" --srs-path "$CIRC/srs" --proof-path proof.json
"$B" verify --proof-path proof.json --vk-path "$CIRC/vk.json" --srs-path "$CIRC/srs" --settings-path "$CIRC/settings.json"
echo "=== proof.json ready. committed output = $OUT ==="
