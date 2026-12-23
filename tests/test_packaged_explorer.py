"""The packaged `helianthus_vrc_explorer` command, started offline.

A stand-in package takes the place of the Explorer, so this proves the command,
the module path and the argument forwarding. The image build installs the real
package into that path. No network and no device are used.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMMAND = ROOT / "helianthus/rootfs/usr/bin/helianthus_vrc_explorer"
DOCKERFILE = ROOT / "helianthus/Dockerfile"
PACKAGE_DIR = "/opt/helianthus-vrc-explorer"
STAND_IN = """\
import json
import sys

print(json.dumps({"origin": __ORIGIN__, "file": __file__, "args": sys.argv[1:]}))
"""


def _package(directory: Path, origin: str) -> Path:
    package = directory / "helianthus_vrc_explorer"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    main = package / "__main__.py"
    main.write_text(STAND_IN.replace("__ORIGIN__", json.dumps(origin)), encoding="utf-8")
    return main


def _start(tmp_path: Path, args: list[str], pythonpath: Path | None = None) -> tuple[dict, Path]:
    """Run the command's script with the image's package directory moved under tmp_path."""
    installed = tmp_path / "opt explorer"
    main = _package(installed, "packaged")
    text = COMMAND.read_text(encoding="utf-8")
    assert text.count(PACKAGE_DIR) == 1
    script = tmp_path / "helianthus_vrc_explorer"
    script.write_text(text.replace(PACKAGE_DIR, str(installed)), encoding="utf-8")
    interpreters = tmp_path / "bin"
    interpreters.mkdir()
    (interpreters / "python3").symlink_to(sys.executable)
    env = {"PATH": f"{interpreters}{os.pathsep}{os.environ['PATH']}", "PYTHONDONTWRITEBYTECODE": "1"}
    if pythonpath is not None:
        env["PYTHONPATH"] = str(pythonpath)
    # The image's interpreter line (`with-contenv bashio`) exists only in the add-on; bash runs the body.
    result = subprocess.run([shutil.which("bash"), str(script), *args], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout), main


@pytest.mark.parametrize("flag", ["--version", "--help"])
def test_packaged_command_starts_the_installed_module_with_its_arguments(tmp_path, flag):
    started, main = _start(tmp_path, [flag])
    assert started == {"origin": "packaged", "file": str(main), "args": [flag]}


@pytest.mark.parametrize("flag", ["--version", "--help"])
def test_packaged_module_takes_precedence_over_an_inherited_python_path(tmp_path, flag):
    _package(tmp_path / "inherited", "inherited")
    started, main = _start(tmp_path, [flag], pythonpath=tmp_path / "inherited")
    assert started == {"origin": "packaged", "file": str(main), "args": [flag]}


def test_image_installs_the_command_and_its_package_where_the_command_looks():
    assert os.access(COMMAND, os.X_OK)
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    assert "python -m pip install --no-cache-dir --target /out/python" in dockerfile
    assert f"COPY --from=vrc-explorer /out/python {PACKAGE_DIR}\n" in dockerfile
    assert "COPY rootfs/ /\n" in dockerfile
