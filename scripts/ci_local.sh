#!/usr/bin/env bash
# Local CI. Test dependencies come from requirements-ci.txt in .venv-ci, which
# scripts/ci_bootstrap.sh recreates (venv --clear) whenever that file changes.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

gateway_version="$(sed -n 's/^ARG EBUSGATEWAY_VERSION=//p' helianthus/Dockerfile)"
if [[ ! "$gateway_version" =~ ^[0-9a-f]{40}$ ]]; then
  echo "Invalid EBUSGATEWAY_VERSION in helianthus/Dockerfile: ${gateway_version:-<empty>}" >&2
  exit 1
fi

echo "==> bootstrap test dependencies (.venv-ci from requirements-ci.txt)"
venv=".venv-ci"
./scripts/ci_bootstrap.sh "${venv}" requirements-ci.txt
export PATH="${repo_root}/${venv}/bin:${PATH}"

echo "==> shipped Python import boundary"
python3 scripts/check_runtime_imports.py
python3 -m pytest tests/test_runtime_imports.py -q

echo "==> offline release cohort guard"
python3 scripts/check_release_cohort.py
python3 -m pytest -q tests/test_release_cohort.py
python3 -m pytest -q tests/test_release_promotion_plan.py

echo "==> packaged Explorer command (stand-in package; no network, no device)"
python3 -m pytest -q tests/test_packaged_explorer.py

echo "==> offline candidate metadata validator (synthetic fixtures; no fetch or build)"
python3 -m pytest -q tests/test_candidate_metadata.py

echo "==> offline acceptance index (synthetic manifests; nothing executed, fetched or deployed)"
python3 -m pytest -q tests/test_offline_acceptance_index.py

echo "==> validate JSON syntax"
found=0
while IFS= read -r file; do
  [ -z "${file}" ] && continue
  found=1
  python3 -m json.tool "${file}" >/dev/null
  echo "OK: ${file}"
done < <(git ls-files '*.json')
if [ "${found}" -eq 0 ]; then
  echo "No JSON files found."
fi

echo "==> validate shell syntax"
found=0
while IFS= read -r file; do
  [ -z "${file}" ] && continue
  found=1
  bash -n "${file}"
  echo "OK: ${file}"
done < <(git ls-files '*.sh')
if [ "${found}" -eq 0 ]; then
  echo "No shell files found."
fi

echo "==> terminology gate"
if git grep -nIwiE 'm[a]ster|s[l]ave'; then
  echo "Found legacy terminology in tracked files."
  exit 1
fi

echo "==> validate smoke runbook structure"
python3 scripts/validate_smoke_docs.py

echo "==> eeBUS HA network proof contract"
python3 scripts/check_eebus_ha_network_proof.py --self-test
python3 scripts/check_eebus_ha_network_proof.py --artifact scripts/fixtures/eebus_ha_network_proof_contract_pass.json --mode contract

echo "==> source address wrapper migration"
python3 scripts/check_source_addr_wrapper.py
python3 -m pytest tests/test_source_addr_wrapper_m4.py tests/test_parameter_write_wrapper_offline.py tests/test_public_reference_hygiene.py -q

echo "==> persistent eeBUS wrapper wiring"
python3 scripts/check_eebus_wrapper.py
python3 -m pytest tests/test_eebus_admin_wrapper.py -q

echo "==> Modbus TCP add-on configuration and lifecycle"
python3 -m pytest \
  tests/test_modbus_runtime_guard.py \
  tests/test_modbus_single_process_lifecycle.py \
  -q

echo "==> serial acquisition options (Growatt BMS RS-485, Tesla Gen3 HSC)"
python3 -m pytest tests/test_serial_can_options.py tests/test_growatt_project_can_options.py -q

echo "==> serial adapter-direct address handling (device path, scheme prefix versus protocol)"
python3 -m pytest tests/test_adapter_direct_serial_address.py -q

echo "==> Portal Ingress wiring and minimal startup"
python3 -m pytest tests/test_portal_ingress_wiring.py -q

echo "==> Fronius-to-Home-Assistant rollout contract"
python3 -m pytest tests/test_fronius_ha_rollout.py tests/test_m2m_runtime_wiring.py -q
python3 scripts/check_fronius_ha_rollout.py \
  --artifact scripts/fixtures/fronius_ha_rollout_contract_pass.json \
  --mode contract

echo "==> gateway parity gate readiness"
python3 -m pytest tests/test_gateway_parity_gate.py -q
python3 scripts/check_gateway_parity_gate.py --artifact scripts/fixtures/gateway_parity_artifact_pass.json --source-ref "$gateway_version" --verify-github

echo "==> rollout guardrails"
python3 scripts/check_rollout_guardrails.py --guardrail helianthus/rollout_guardrails.json --artifact scripts/fixtures/gateway_parity_artifact_pass.json --source-ref "$gateway_version"

echo "==> post-parity enablement tasks"
python3 scripts/run_post_parity_enablement.py --guardrail helianthus/rollout_guardrails.json --artifact scripts/fixtures/gateway_parity_artifact_pass.json --source-ref "$gateway_version" --addon-config helianthus/config.json --smoke-runbook SMOKE_RUNBOOK.md

echo "==> add-on option inventory"
python3 scripts/check_addon_options.py
python3 -m pytest -q tests/test_addon_options.py

echo "==> BOM manifest contract"
python3 scripts/bom_manifest.py check
python3 -m pytest tests/test_bom_manifest.py -q

echo "==> test image publication plan"
python3 -m pytest tests/test_test_image_plan.py tests/test_ci_bootstrap.py -q

echo "==> private IPv4 address gate (docs must use placeholders)"
python3 scripts/check_markdown_private_ips.py --self-test
python3 scripts/check_markdown_private_ips.py
