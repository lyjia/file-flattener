"""Self-check for plan_moves. Run: python test_flatten.py"""

import importlib.util
import tempfile
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "flatten_files", Path(__file__).parent / "app" / "flatten_files.pyw")
assert spec is not None and spec.loader is not None
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "a" / "b").mkdir(parents=True)
    (root / "a" / "x.txt").write_text("1")
    (root / "a" / "b" / "x.txt").write_text("2")
    (root / "b_x.txt").write_text("collision")  # a/b/x.txt targets this name

    # Rename mode (default): a/x.txt -> a_x.txt; a/b/x.txt collides with
    # existing b_x.txt -> b_x_1.txt, flagged.
    flags = {d.name: c for _, d, c in mod.plan_moves(root, full_path=False, sep="_")}
    assert flags == {"a_x.txt": False, "b_x_1.txt": True}, flags

    # Overwrite mode: keeps the clean name, flags the collision.
    flags = {d.name: c for _, d, c in
             mod.plan_moves(root, full_path=False, sep="_", on_collision="overwrite")}
    assert flags == {"a_x.txt": False, "b_x.txt": True}, flags

    # Skip mode: same names/flags; callers exclude flagged rows from execution.
    flags = {d.name: c for _, d, c in
             mod.plan_moves(root, full_path=False, sep="_", on_collision="skip")}
    assert flags == {"a_x.txt": False, "b_x.txt": True}, flags

    # Full-relative-path mode, dash separator.
    dests = {d.name for _, d, _ in mod.plan_moves(root, full_path=True, sep="-")}
    assert dests == {"a-x.txt", "a-b-x.txt"}, dests

    # Intra-batch collision in overwrite mode: two sources map to b_x.txt;
    # the second is suffixed so it never clobbers the first.
    (root / "z" / "b").mkdir(parents=True)
    (root / "z" / "b" / "x.txt").write_text("4")
    dests = sorted(d.name for _, d, _ in
                   mod.plan_moves(root, full_path=False, sep="_", on_collision="overwrite"))
    assert dests == ["a_x.txt", "b_x.txt", "b_x_1.txt"], dests

print("ok")
