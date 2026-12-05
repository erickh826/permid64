"""README and MULTI_PROCESS.md Python snippets must execute as written."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_PY_FENCE = re.compile(r"```python\n(.*?)```", re.DOTALL)

# Default multiplicative encoding of Layout64().compose(42, 0).
_INSTANCE_42_SEQ_0 = 11830928080270838025


def _python_blocks(name: str) -> list[str]:
    text = (ROOT / name).read_text(encoding="utf-8")
    blocks = _PY_FENCE.findall(text)
    assert blocks, f"{name} has no ```python examples"
    return blocks


def _run_blocks(doc: str, blocks: list[str], tmp_path: Path, extra: str = "") -> None:
    script = tmp_path / f"run_{doc.replace('.', '_')}.py"
    body = "\n\n".join(
        f"# {doc} block {index}\n{block.rstrip()}\n" for index, block in enumerate(blocks, start=1)
    )
    script.write_text(body + "\n" + extra, encoding="utf-8")
    env = os.environ.copy()
    env.pop("POD_NAME", None)
    env.pop("INSTANCE_ID", None)
    # Don't inherit a pytest warning filter that would hide a real failure,
    # and don't let PYTHONPATH point at a half-installed tree unexpectedly.
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (
        f"{doc} examples failed\n--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
    )


@pytest.mark.parametrize("doc", ["README.md", "MULTI_PROCESS.md"])
def test_doc_python_examples_run(doc, tmp_path: Path):
    extra = ""
    if doc == "README.md":
        extra = (
            "meta = gen.decode("
            f"{_INSTANCE_42_SEQ_0})\n"
            "assert meta.instance_id == 42, meta\n"
            "assert meta.sequence == 0, meta\n"
        )
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        assert str(_INSTANCE_42_SEQ_0) in readme
        assert re.search(r"^## Migration\s*$", readme, re.MULTILINE)
    _run_blocks(doc, _python_blocks(doc), tmp_path, extra)


def test_package_version_matches_pyproject():
    import permid64

    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{permid64.__version__}"' in text
