#!/usr/bin/env bash
# G1 PoC only. A single supported G1 binding and a single new host-SIL run.
set -euo pipefail
READER="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
E="$(dirname "$READER")"
T="$READER/tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 GIT_OPTIONAL_LOCKS=0
unset PYTHONPATH PYTHONHOME
SVF=2379d071fd54e00a84397151f94fddbedb50d3a5
OBSW=a4c56715cbf57e34d7812b71a4d5f32cf9285b18
PRODUCER=d0206f11d31922581a05b96ee76d05bf7b0d6870
CATALOG_CORE=8037759580f251714b3d0ddd9b5ed7058e161d3c
SOURCE=d3756262f9bc2f22bde789a8c06db8944b6dc120
GUARD_CORE=4377d6656c62aa1dc19a7ed81d2de872b6b22ccd
ADAPTER=d6d9cdac7c8e9f37fee8336668b4c49b50e45151
WHEEL_SHA=020149135c96bc0eb063095dd128d7378cb301b8e1bc7fee81ef76a4af5c0695
DESC_SHA=254d2a7dbc85178f8e6c64da113bf2a5c14f5a96bea1234f72a26a8b3754a7af
ORACLE_SHA=5b0361cea7b850655fb86955f840bc9f58c7ab3ffe1422be1bf4e8159eae421e
PYTHON="${G1_PYTHON:-python3.12}"
fail(){ printf 'G1 BLOCKED: %s\n' "$*" >&2; exit 2; }
usage(){ echo 'Usage: reproduce.sh --offline | --prepare | --live | --all'; echo 'Set G1_WORK_ROOT to a NEW absolute directory outside the repository for --prepare/--all; reuse that exact directory for --live.'; }
offline(){
  "$PYTHON" "$E/g1_offline_evaluator_v0_4.py" --self-test
  "$PYTHON" "$E/test_g1_cplus.py"
  "$PYTHON" -m unittest discover -s "$READER/tests" -v
  "$PYTHON" -m unittest discover -s "$READER/ux" -v
  (cd "$E/fixtures"; sha256sum -c g1-thermal-ab.sha256; sha256sum -c g1-thermal-c.sha256; sha256sum -c g1-offline-verdicts-v0_4.sha256)
  printf '%s  %s\n' d73df85e728eec9fca01fe817263a9a27aaddd5d19b77b0fa42158f0d46f11f7 "$E/g1_offline_evaluator_v0_4.py" | sha256sum -c -
  echo 'G1 CONSOLIDATED OFFLINE: PASS (no live claim)'
}
clone_pin(){
  local url="$1" pin="$2" dest="$3"
  git clone --quiet --no-checkout "$url" "$dest"
  git -C "$dest" checkout --quiet --detach "$pin"
  [[ "$(git -C "$dest" rev-parse HEAD)" == "$pin" ]] || fail "source pin $dest"
}
work_config(){
  [[ "${G1_WORK_ROOT:-}" == /* ]] || fail 'set absolute G1_WORK_ROOT'
  WORK="$(realpath -m "$G1_WORK_ROOT")"
  [[ "$WORK" != "$E" && "$WORK" != "$E/"* ]] || fail 'work root must be outside experiment directory'
  GF="$WORK/native"
  V="$GF/.venv/bin/python"
  ORACLE="$WORK/oracle/R108C31B_SEMANTIC_ORACLE"
  OZIP="$WORK/R108_SEMANTIC_ORACLE_PUBLIC_V2.zip"
  REF="$ORACLE/reference/g1"
  PROFILE="$READER/profiles/g1-svf14.yaml"
  GUARD="$WORK/guard-host/bin/python"
  ATTEMPT="$WORK/attempts/g1"
}
prepare(){
  work_config
  [[ ! -e "$WORK" ]] || fail "work root exists; preserve it and use a new directory: $WORK"
  for x in "$PYTHON" git cmake ninja cc curl unzip; do command -v "$x" >/dev/null || fail "missing $x"; done
  "$PYTHON" -c 'import sys; assert sys.version_info[:2] == (3,12), "Python 3.12 required"'
  mkdir -p "$GF/upstream" "$GF/build" "$WORK/attempts" "$WORK/oracle"
  clone_pin https://github.com/lipofefeyt/opensvf.git "$SVF" "$GF/upstream/opensvf"
  clone_pin https://github.com/lipofefeyt/openobsw.git "$OBSW" "$GF/upstream/openobsw"
  clone_pin https://github.com/OrbitFabric/orbitfabric.git "$PRODUCER" "$GF/upstream/orbitfabric"
  "$PYTHON" -m venv "$GF/.venv"
  "$V" -m pip install "$GF/upstream/orbitfabric"
  "$V" -m pip install -e "$GF/upstream/openobsw/srdb"
  "$V" -m pip install -e "$GF/upstream/opensvf[dev]"
  PATH="$GF/.venv/bin:$PATH" cmake -S "$GF/upstream/openobsw" -B "$GF/build/openobsw" -G Ninja \
     -DCMAKE_BUILD_TYPE=Release -DOBSW_BUILD_TESTS=OFF -DOBSW_BUILD_SIM=ON -DPython3_EXECUTABLE="$V"
  PATH="$GF/.venv/bin:$PATH" cmake --build "$GF/build/openobsw" --target obsw_sim
  mkdir -p "$GF/upstream/opensvf/bin"
  cp "$GF/build/openobsw/sim/obsw_sim" "$GF/upstream/opensvf/bin/obsw_sim"
  printf '%s  %s\n' 4672bdc9473d6097b6a7dfba4085992b4013b6e99b84f4f1e97c628ef662ba7b "$GF/upstream/opensvf/bin/obsw_sim" | sha256sum -c -
  "$V" -m pip check
  "$V" -m pip freeze --all > "$GF/python-dependencies.lock.txt"
  "$V" "$T/r0_build_identity.py" --work "$GF" --svf-pin "$SVF" --obsw-pin "$OBSW" --write "$GF/r0-build-record.json"
  "$GF/.venv/bin/orbitfabric" lint "$E/mission" --warnings-as-errors
  # Keep the qualified producer/consumer/guard environments distinct.
  "$PYTHON" -m venv "$WORK/catalog-host"
  CP="$WORK/catalog-host/bin/python"
  "$CP" -m pip install "git+https://github.com/OrbitFabric/orbitfabric.git@$CATALOG_CORE"
  "$CP" -m pip install --no-deps "git+https://github.com/OrbitFabric/orbitfabric-github-release-source.git@$SOURCE"
  "$CP" -m pip check
  "$CP" -m pip freeze --all > "$WORK/catalog-host-freeze.txt"
  # Optional authenticated metadata only. Public asset downloads remain anonymous.
  if [[ -z "${GH_TOKEN:-}" ]] && command -v gh >/dev/null && gh auth status >/dev/null 2>&1; then
    GH_TOKEN="$(gh auth token)" "$CP" "$T/acquire_release.py" --work "$WORK"
  else
    "$CP" "$T/acquire_release.py" --work "$WORK"
  fi
  "$PYTHON" -m venv "$WORK/guard-host"
  "$GUARD" -m pip install "https://github.com/OrbitFabric/orbitfabric/archive/$GUARD_CORE.zip#sha256=c4b83a8383fe295bf9b208879eb7ec81d1716be753a2b2dbc4152e25773db721"
  "$GUARD" -m pip check
  "$GUARD" -m pip freeze --all > "$WORK/guard-host-freeze.txt"
  "$GUARD" "$T/install_release.py" --work "$WORK"
  clone_pin https://github.com/OrbitFabric/orbitfabric-openobsw-opensvf-adapter.git "$ADAPTER" "$WORK/adapter-source"
  curl -fsSL --retry 2 -o "$OZIP" https://github.com/OrbitFabric/spacecraft-recovery-evidence-poc/releases/download/qualification-oracle-v2/R108_SEMANTIC_ORACLE_PUBLIC_V2.zip
  printf '%s  %s\n' "$ORACLE_SHA" "$OZIP" | sha256sum -c -
  unzip -q "$OZIP" -d "$WORK/oracle"
  "$V" "$READER/tests/check_svf14_oracle_delta.py" --oracle-archive "$OZIP"
  # Oracle v2 already carries the frozen, reviewed Core 1.3.0 Integration Input Set.
  # Do not silently substitute a newly exported model for those exact bytes.
  INSTANCE="$("$GUARD" -c 'import json,sys; print(json.load(open(sys.argv[1]))["instance_id"])' "$WORK/install.json")"
  WHEEL="$("$GUARD" -c 'import json,sys; print(json.load(open(sys.argv[1]))["wheel_path"])' "$WORK/acquisition.json")"
  OPENOBSW_ROOT="$GF/upstream/openobsw" OPENSVF_ROOT="$GF/upstream/opensvf" \
     "$GUARD" "$T/g1_svf14_guard.py" \
     --adapter-source "$WORK/adapter-source" --instance "$INSTANCE" --state-root "$WORK/adapter-state" --workspace "$WORK/attempts" \
     --output "$ATTEMPT" --core-manifest "$REF/core/integration_input_manifest.json" \
     --profile "$PROFILE" --wheel "$WHEEL" --wheel-sha "$WHEEL_SHA" \
     --descriptor-sha "$DESC_SHA" --oracle-archive "$OZIP" --oracle-root "$ORACLE" > "$WORK/guard-receipt.json"
  "$V" -c 'import sys; sys.path.insert(0,sys.argv[1]); from g1_reobservation import admit_release_guard; from pathlib import Path; admit_release_guard(*map(Path,sys.argv[2:])); print("G1 SVF14 POC BINDING DELTA: PASS")' \
     "$T" "$WORK/guard-receipt.json" "$ATTEMPT/integration_result.json" "$ATTEMPT/existing_target_bindings.json"
  echo "G1 PREPARATION: PASS (no host-SIL executed); work=$WORK"
}
live(){
  work_config
  [[ -f "$WORK/guard-receipt.json" && -x "$V" ]] || fail 'run --prepare first'
  OUT="$WORK/final-run"
  [[ ! -e "$OUT" ]] || fail 'final-run already exists; preserve it'
  common=(--integration-result "$ATTEMPT/integration_result.json" --bindings "$ATTEMPT/existing_target_bindings.json"
          --profile "$PROFILE" --core-manifest "$REF/core/integration_input_manifest.json"
          --openobsw "$GF/upstream/openobsw" --opensvf "$GF/upstream/opensvf")
  "$V" "$T/g1_cplus_adapter_live.py" --gf "$GF" --core-dir "$REF/core" --evaluator "$E/g1_offline_evaluator_v0_4.py" \
     --build-record "$GF/r0-build-record.json" --guard-receipt "$WORK/guard-receipt.json" --out "$OUT" "${common[@]}"
  (cd "$OUT" && sha256sum -c g1-cplus.sha256)
  "$V" "$T/r105b_runtime_receipt.py" --run "$OUT" --bindings "$ATTEMPT/existing_target_bindings.json"
  "$V" "$T/r105_g1_assessment.py" "${common[@]}" --run "$OUT" --out "$OUT/adapter-observation"
  (cd "$OUT/adapter-observation" && sha256sum -c r105-decoding.sha256)
  "$V" "$T/r0_build_identity.py" --work "$GF" --svf-pin "$SVF" --obsw-pin "$OBSW" --verify "$GF/r0-build-record.json"
  echo "G1 Q1 LOCAL EXECUTION: PASS (independent review and publication pending); evidence=$OUT"
}
[[ $# == 1 ]] || { usage; exit 2; }
case "$1" in
  --offline) offline;;
  --prepare) prepare;;
  --live) live;;
  --all) offline; prepare; live;;
  --help|-h) usage;;
  *) usage; exit 2;;
esac
