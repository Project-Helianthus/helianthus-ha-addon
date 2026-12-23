"""Synthetic packaging metadata only; no release or hardware qualification."""

import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/check_release_cohort.py"
# Synthetic Explorer commits, computed from labels.
COMMIT = hashlib.sha1(b"synthetic explorer").hexdigest()
OTHER_COMMIT = hashlib.sha1(b"another synthetic explorer").hexdigest()


def run_guard(tmp_path, addon="0.7.0", explorer="v0.7.1", gateway=None,
              declared=None, dockerfile=None, test_explorer=None, build_args=None, bom=None):
    config = tmp_path / "config.json"
    docker = tmp_path / "Dockerfile"
    workflow = tmp_path / "test-image.yml"
    source = yaml.safe_load((ROOT / ".github/workflows/test-image.yml").read_text(encoding="utf-8"))
    for step in source["jobs"]["build"]["steps"]:
        if step.get("uses", "").startswith("docker/build-push-action@"):
            args = step["with"]["build-args"].splitlines()
            args = [line for line in args if not line.startswith("VRCEXPLORER_VERSION=")]
            if test_explorer is not None:
                args.append(f"VRCEXPLORER_VERSION={test_explorer}")
            step["with"]["build-args"] = "\n".join(args) if build_args is None else build_args
    workflow.write_text(yaml.safe_dump(source), encoding="utf-8")
    config.write_text(json.dumps({"version": addon}), encoding="utf-8")
    docker.write_text(dockerfile if dockerfile is not None else (
        f"ARG VRCEXPLORER_VERSION={explorer}\n"
        "FROM synthetic\n"
        f"ARG EBUSGATEWAY_VERSION={gateway or 'opaque-test-pin'}\n"
        f"ARG VRCEXPLORER_VERSION={explorer}\n"
    ), encoding="utf-8")
    bom_file = tmp_path / "bom.json"
    if bom is not None:
        bom_file.write_text(bom if isinstance(bom, str) else json.dumps(bom), encoding="utf-8")
    before = (config.read_bytes(), docker.read_bytes(), workflow.read_bytes())
    command = [sys.executable, str(SCRIPT), "--addon-config", str(config),
               "--dockerfile", str(docker), "--test-image-workflow", str(workflow),
               "--bom", str(bom_file)]
    if declared is not None:
        command.extend(["--gateway-release-version", declared])
    result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    assert (config.read_bytes(), docker.read_bytes(), workflow.read_bytes()) == before
    return result


@pytest.mark.parametrize("declared", ["0.7.0", "v0.7.9", "v0.7.0-rc.1"])
def test_matching_declared_cohorts(tmp_path, declared):
    result = run_guard(tmp_path, declared=declared)
    assert result.returncode == 0, result.stdout
    assert "declared add-on, Explorer and gateway" in result.stdout
    assert "release readiness remain unverified" in result.stdout


@pytest.mark.parametrize("explorer", ["v0.6.9", "v0.8.0", "latest", "", "v0.70.0"])
def test_explorer_mismatch_or_unknown_fails(tmp_path, explorer):
    result = run_guard(tmp_path, explorer=explorer, declared="0.7.0")
    assert result.returncode == 1
    assert "FAIL:" in result.stdout


@pytest.mark.parametrize("test_explorer", [
    "v0.6.1", "v0.8.0", "latest", "", "${{ inputs.explorer }}",
    "v0.7.1\nVRCEXPLORER_VERSION=v0.6.1",
])
def test_test_image_explorer_override_conflict_or_unknown_fails(tmp_path, test_explorer):
    result = run_guard(tmp_path, declared="0.7.0", test_explorer=test_explorer)
    assert result.returncode == 1
    assert "FAIL:" in result.stdout


@pytest.mark.parametrize("test_explorer", ["v0.7.1", None])
def test_test_image_matching_override_or_dockerfile_default_passes(tmp_path, test_explorer):
    result = run_guard(tmp_path, declared="0.7.0", test_explorer=test_explorer)
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("test_explorer", ["v0.7.9", "v0.7.0-rc.1", "0.7.1"])
def test_test_image_naming_another_release_of_the_cohort_fails(tmp_path, test_explorer):
    result = run_guard(tmp_path, declared="0.7.0", test_explorer=test_explorer)
    assert result.returncode == 1
    assert "test-image names another Explorer than the Dockerfile" in result.stdout


@pytest.mark.parametrize("build_args,code", [
    ('"VRCEXPLORER_VERSION=v0.6.1"', 1),
    ('"VRCEXPLORER_VERSION=v0.7.1"', 0),
    ('"VRCEXPLORER_VERSION=v0.7.9"', 1),
    ('"VRCEXPLORER_VERSION=latest"', 1),
    ('"VRCEXPLORER_VERSION="', 1),
    ('VRCEXPLORER_VERSION=v0.7.1\n"VRCEXPLORER_VERSION=v0.6.1"', 1),
    ('\r\n"OTHER=first\r\nsecond"\r\n"VRCEXPLORER_VERSION=v0.6.1"\r\n', 1),
    ('"OTHER=first,second"\n"VRCEXPLORER_VERSION=v0.7.1"', 0),
    ('OTHER=first,VRCEXPLORER_VERSION=v0.6.1', 0),
    ('"VRCEXPLORER_VERSION=v0.7.1",suffix', 1),
    ('"OTHER=some ""quoted"" text"\n"VRCEXPLORER_VERSION=v0.6.1"', 1),
    ('"VRCEXPLORER_VERSION=v0.6.1', 1),
    ("${{ inputs.build_args }}", 1),
    ("OTHER=x\n${{ inputs.extra_build_args }}\nVRCEXPLORER_VERSION=v0.7.1", 1),
    ("VRCEXPLORER_VERSION=${{ inputs.explorer }}", 1),
    ("BUILD_FROM=${{ matrix.base }}\nVRCEXPLORER_VERSION=v0.7.1", 0),
])
def test_test_image_csv_build_arguments(tmp_path, build_args, code):
    result = run_guard(tmp_path, declared="0.7.0", build_args=build_args)
    assert result.returncode == code, result.stdout
    if code:
        assert "FAIL:" in result.stdout


def test_legacy_test_image_override_remains_unchanged(tmp_path):
    result = run_guard(tmp_path, addon="0.6.58", explorer="v0.6.1", test_explorer="v0.6.1")
    assert result.returncode == 0, result.stdout
    assert "NOT_APPLICABLE" in result.stdout


@pytest.mark.parametrize("declared", ["0.6.9", "v0.8.0", "latest", "", "opaque-test-pin"])
def test_explicit_gateway_conflict_or_invalid_release_fails(tmp_path, declared):
    result = run_guard(tmp_path, declared=declared)
    assert result.returncode == 1
    assert "FAIL:" in result.stdout


def test_opaque_gateway_pin_is_unverified(tmp_path):
    result = run_guard(tmp_path)
    assert result.returncode == 0
    assert "UNVERIFIED: gateway release metadata unavailable" in result.stdout
    assert "declared add-on, Explorer and gateway" not in result.stdout


@pytest.mark.parametrize("gateway,code", [("v0.7.2", 0), ("v0.6.9", 1)])
def test_gateway_release_pin_is_checked(tmp_path, gateway, code):
    result = run_guard(tmp_path, gateway=gateway)
    assert result.returncode == code


def test_declaration_cannot_hide_a_conflicting_release_pin(tmp_path):
    result = run_guard(tmp_path, gateway="v0.6.9", declared="0.7.0")
    assert result.returncode == 1
    assert "gateway release pin cohort differs" in result.stdout


@pytest.mark.parametrize("explorer", ["v0.5.1", "v0.6.1"])
def test_legacy_packaging_is_not_reclassified(tmp_path, explorer):
    result = run_guard(tmp_path, addon="0.6.58", explorer=explorer)
    assert result.returncode == 0
    assert "NOT_APPLICABLE" in result.stdout
    assert "CONSISTENT:" not in result.stdout


@pytest.mark.parametrize("declaration", [
    "", "ARG VRCEXPLORER_VERSION", "ARG VRCEXPLORER_VERSION=v0.6.1",
    "ARG VRCEXPLORER_VERSION=${RELEASE}",
    "ARG VRCEXPLORER_VERSION=v0.7.0#invalid",
    "ARG VRCEXPLORER_VERSION=v0.7.0 # note",
])
def test_missing_or_conflicting_explorer_defaults_fail(tmp_path, declaration):
    dockerfile = f"ARG EBUSGATEWAY_VERSION=opaque-test-pin\n{declaration}\n"
    if declaration:
        dockerfile += "ARG VRCEXPLORER_VERSION=v0.7.0\n"
    result = run_guard(tmp_path, dockerfile=dockerfile)
    assert result.returncode == 1


@pytest.mark.parametrize("name", ["VRCEXPLORER_VERSION", "EBUSGATEWAY_VERSION"])
@pytest.mark.parametrize("later_version,code", [("v0.7.0", 0), ("v0.6.9", 1)])
@pytest.mark.parametrize("continuation", ["\\\n", "\\\r\n", "\\\n# stage default\n\n"])
def test_continued_stage_defaults_are_checked(tmp_path, name, later_version, code, continuation):
    dockerfile = (
        "ARG VRCEXPLORER_VERSION=v0.7.0\n"
        "ARG EBUSGATEWAY_VERSION=v0.7.0\n"
        "FROM synthetic\n"
        f"ARG {continuation}    {name}={later_version}\n"
    )
    result = run_guard(tmp_path, dockerfile=dockerfile)
    assert result.returncode == code, result.stdout
    if code:
        assert f"{name} must have one consistent nonempty default" in result.stdout
    else:
        assert "CONSISTENT: declared add-on, Explorer and gateway" in result.stdout


@pytest.mark.parametrize("addon", [None, 7, "", "0.7", "0.7.0oops"])
def test_invalid_addon_version_fails(tmp_path, addon):
    assert run_guard(tmp_path, addon=addon).returncode == 1


def test_cli_reports_bad_json_and_missing_files(tmp_path):
    config = tmp_path / "config.json"
    config.write_text("{", encoding="utf-8")
    for path in [config, tmp_path / "missing.json"]:
        result = subprocess.run([sys.executable, str(SCRIPT), "--addon-config", str(path)],
                                capture_output=True, text=True, timeout=10)
        assert result.returncode == 1
        assert "FAIL:" in result.stdout


def test_help_documents_usage_and_evidence_limits():
    result = subprocess.run([sys.executable, str(SCRIPT), "--help"],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 0
    for text in ["--gateway-release-version", "UNVERIFIED", "exact-BOM", "Pi success", "release readiness"]:
        assert text in result.stdout


def test_required_gate_registers_guard_and_tests_once():
    gate = (ROOT / "scripts/ci_local.sh").read_text(encoding="utf-8")
    assert gate.count("python3 scripts/check_release_cohort.py\n") == 1
    assert gate.count("tests/test_release_cohort.py") == 1
    assert "python3 -m pytest -q tests/test_release_cohort.py\n" in gate


def test_pr_workflow_enforces_release_cohort():
    workflow = yaml.safe_load((ROOT / ".github/workflows/pr-ci.yml").read_text(encoding="utf-8"))
    job = workflow["jobs"]["syntax-checks"]
    steps = [step for step in job["steps"] if step.get("name") == "Validate release cohort"]
    assert len(steps) == 1
    step = steps[0]
    for scope in (job, step):
        assert "if" not in scope
        assert not scope.get("continue-on-error", False)
    assert step["shell"] == "bash"
    commands = [line.strip() for line in step["run"].splitlines()]
    expected = [
        "set -euo pipefail",
        "python3 -m pip install --quiet --user -r requirements-ci.txt",
        "python3 scripts/check_release_cohort.py",
        "python3 -m pytest -q tests/test_release_cohort.py",
    ]
    assert commands == expected


def bom_with(**entry):
    return {"vrc_explorer": {"tag": None, "commit": COMMIT, "version": "0.7.0", **entry}}


@pytest.mark.parametrize("version", ["0.7.0", "0.7.4", "0.7.0-rc.1"])
def test_commit_pin_takes_the_version_from_the_bill_of_materials(tmp_path, version):
    result = run_guard(tmp_path, explorer=COMMIT, bom=bom_with(version=version), declared="0.7.0")
    assert result.returncode == 0, result.stdout
    assert "declared add-on, Explorer and gateway" in result.stdout


@pytest.mark.parametrize("bom,message", [
    (bom_with(commit=OTHER_COMMIT), "differs from vrc_explorer.commit"),
    (bom_with(commit=None), "differs from vrc_explorer.commit"),
    ({"vrc_explorer": "0.7.0"}, "differs from vrc_explorer.commit"),
    ({}, "differs from vrc_explorer.commit"),
    ([], "differs from vrc_explorer.commit"),
    (bom_with(version="0.6"), "expected a release version"),
    (bom_with(version="0.6.1"), "Explorer release cohort differs from add-on 0.7"),
    (bom_with(version="0.8.0"), "Explorer release cohort differs from add-on 0.7"),
    (bom_with(version=""), "expected a release version"),
    (bom_with(version=None), "records no vrc_explorer.version"),
    ({"vrc_explorer": {"commit": COMMIT, "tag": "v0.7.0"}}, "records no vrc_explorer.version"),
    ("{", "FAIL:"),
    (None, "FAIL:"),
], ids=["other-commit", "null-commit", "entry-not-object", "no-entry", "bom-not-object", "version-0.6",
        "version-0.6.1", "version-0.8.0", "empty-version", "null-version", "no-version", "bad-json", "no-file"])
def test_commit_pin_without_a_matching_bill_of_materials_entry_fails(tmp_path, bom, message):
    result = run_guard(tmp_path, explorer=COMMIT, bom=bom, declared="0.7.0")
    assert result.returncode == 1
    assert "FAIL:" in result.stdout
    assert message in result.stdout


@pytest.mark.parametrize("test_explorer,code", [(COMMIT, 0), (None, 0), (OTHER_COMMIT, 1), ("v0.7.0", 1)])
def test_test_image_explorer_beside_a_commit_pin(tmp_path, test_explorer, code):
    result = run_guard(tmp_path, explorer=COMMIT, bom=bom_with(), test_explorer=test_explorer)
    assert result.returncode == code, result.stdout


def test_commit_pin_is_refused_by_a_caller_that_hands_over_no_bill_of_materials():
    spec = importlib.util.spec_from_file_location("release_cohort_guard", SCRIPT)
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    dockerfile = f"ARG VRCEXPLORER_VERSION={COMMIT}\nARG EBUSGATEWAY_VERSION=opaque-test-pin\n"
    arguments = ({"version": "0.7.0"}, dockerfile, None, {"jobs": {}})
    with pytest.raises(ValueError, match="needs the bill of materials"):
        guard.check(*arguments)
    assert guard.check(*arguments, lambda: bom_with())[0].startswith("CONSISTENT:")


def test_tag_pin_needs_no_bill_of_materials(tmp_path):
    result = run_guard(tmp_path, bom="{", declared="0.7.0")
    assert result.returncode == 0, result.stdout


def release_copy(tmp_path):
    """This checkout's release files as add-on 0.7.0 with a synthetic Explorer commit 0.7.0."""
    copy = tmp_path / "copy"
    for relative in ("scripts/check_release_cohort.py", "scripts/bom_manifest.py", "helianthus/config.json",
                     "helianthus/Dockerfile", "helianthus/bom.json", ".github/workflows/build.yml",
                     ".github/workflows/test-image.yml",
                     "helianthus/rootfs/etc/services.d/helianthus-gateway/run"):
        (copy / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, copy / relative)
    for relative in ("helianthus/Dockerfile", ".github/workflows/build.yml"):
        text, count = re.subn(r"(VRCEXPLORER_VERSION=)\S+$", rf"\g<1>{COMMIT}",
                              (copy / relative).read_text(encoding="utf-8"), flags=re.M)
        assert count, relative
        (copy / relative).write_text(text, encoding="utf-8")
    for relative in ("helianthus/config.json", "helianthus/bom.json"):
        data = json.loads((copy / relative).read_text(encoding="utf-8"))
        if "addon" in data:
            data["addon"]["version"] = "0.7.0"
            data["vrc_explorer"].update(tag=None, commit=COMMIT, version="0.7.0")
        else:
            data["version"] = "0.7.0"
        (copy / relative).write_text(json.dumps(data), encoding="utf-8")
    return copy


def run_in(copy, *command):
    return subprocess.run([sys.executable, str(copy / "scripts" / command[0]), *command[1:]],
                          capture_output=True, text=True, timeout=20)


def test_release_copy_with_an_explorer_commit_passes_both_checks(tmp_path):
    copy = release_copy(tmp_path)
    cohort = run_in(copy, "check_release_cohort.py")
    assert cohort.returncode == 0, cohort.stdout
    assert "add-on and Explorer declare the 0.7 cohort" in cohort.stdout
    plain = run_in(copy, "bom_manifest.py", "check")
    assert plain.returncode == 0, plain.stdout
    # The copy is not frozen, so --frozen reports the other freeze steps and nothing about the Explorer.
    frozen = run_in(copy, "bom_manifest.py", "check", "--frozen")
    assert "freeze.status must be frozen" in frozen.stdout
    assert not [line for line in frozen.stdout.splitlines() if "explorer" in line.lower()], frozen.stdout


def test_release_copy_whose_test_image_names_another_explorer_fails(tmp_path):
    record = "BUILD_FROM=${{ matrix.base }}"
    copy = release_copy(tmp_path)
    workflow = copy / ".github/workflows/test-image.yml"
    text = workflow.read_text(encoding="utf-8")
    assert text.count(record) == 2
    workflow.write_text(text.replace(record, f"VRCEXPLORER_VERSION={OTHER_COMMIT}\n            {record}"),
                        encoding="utf-8")
    result = run_in(copy, "check_release_cohort.py")
    assert result.returncode == 1
    assert "FAIL:" in result.stdout
