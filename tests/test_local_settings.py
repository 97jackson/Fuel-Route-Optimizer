import os
import subprocess
import sys
from pathlib import Path
from shutil import copyfile

import pytest


@pytest.mark.parametrize("exported_key", [None, "key-from-shell"])
def test_settings_load_project_env_and_preserve_exported_values(tmp_path, exported_key):
    config = tmp_path / "config"
    config.mkdir()
    project_settings = Path(__file__).resolve().parents[1] / "config" / "settings.py"
    copyfile(project_settings, config / "settings.py")
    (tmp_path / ".env").write_text("DJANGO_SECRET_KEY=key-from-file\n", encoding="utf-8")
    env = os.environ.copy()
    env.pop("DJANGO_SECRET_KEY", None)
    if exported_key is not None:
        env["DJANGO_SECRET_KEY"] = exported_key

    result = subprocess.run(
        [sys.executable, "-c", "import runpy; print(runpy.run_path('settings.py')['SECRET_KEY'])"],
        cwd=config, env=env, capture_output=True, text=True, check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == (exported_key or "key-from-file")
