"""Self-check for plan_moves. Run: python test_flatten.py"""

import importlib.util
import tempfile
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "flatten_files", Path(__file__).parent / "flatten_files.pyw")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "a" / "b").mkdir(parents=True)
    (root / "a" / "x.txt").write_text("1")
    (root / "a" / "b" / "x.txt").write_text("2")
    (root / "b_x.txt").write_text("collision")  # forces suffix on parent mode

    # Parent-folder mode, underscore: a/x.txt -> a_x.txt; a/b/x.txt collides
    # with existing b_x.txt -> b_x_1.txt.
    dests = {d.name for _, d in mod.plan_moves(root, full_path=False, sep="_")}
    assert dests == {"a_x.txt", "b_x_1.txt"}, dests

    # Full-relative-path mode, dash separator.
    dests = {d.name for _, d in mod.plan_moves(root, full_path=True, sep="-")}
    assert dests == {"a-x.txt", "a-b-x.txt"}, dests

print("ok")
