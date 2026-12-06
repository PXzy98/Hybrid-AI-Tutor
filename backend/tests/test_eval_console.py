"""G1-64: the evaluation scripts print questions and reports that are not ASCII (≥, ×, accents); on a
Windows console that is not UTF-8 (cp1252) a plain print crashed with UnicodeEncodeError. Every script with a
main block switches its own stdout and stderr to UTF-8 first."""
import re
import subprocess
import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).resolve().parents[2] / "eval"
SCRIPTS = sorted(p for p in EVAL.rglob("*.py") if '__name__ == "__main__"' in p.read_text(encoding="utf-8"))


def test_there_are_scripts_to_check():
    assert len(SCRIPTS) > 20


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: str(p.relative_to(EVAL)))
def test_every_eval_script_writes_utf8_to_the_console(script: Path):
    main_block = script.read_text(encoding="utf-8").split('if __name__ == "__main__":', 1)[1]
    assert re.search(r"(sys\.stdout|stream)\.reconfigure\(encoding=\"utf-8\"", main_block), (
        f"{script.relative_to(EVAL)}: reconfigure stdout to UTF-8 at the start of the main block (G1-64)")


def test_the_switch_lets_a_cp1252_console_print_any_text():
    snippet = ("import sys\n"
               "for stream in (sys.stdout, sys.stderr):\n"
               "    stream.reconfigure(encoding='utf-8', errors='replace')\n"
               "print('p ≥ 0.6 × 2, θ ∈ [0, 1], déjà')\n")
    env = {"PYTHONIOENCODING": "cp1252", "SYSTEMROOT": "C:\\Windows", "PATH": ""}
    plain = subprocess.run([sys.executable, "-c", snippet.split("for stream")[0] + "print('≥')"],
                           capture_output=True, env=env)
    assert plain.returncode != 0 and b"UnicodeEncodeError" in plain.stderr  # the crash of G1-64
    fixed = subprocess.run([sys.executable, "-c", snippet], capture_output=True, env=env)
    assert fixed.returncode == 0
    assert fixed.stdout.decode("utf-8").strip() == "p ≥ 0.6 × 2, θ ∈ [0, 1], déjà"
