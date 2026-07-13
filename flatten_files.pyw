"""Flatten files from subfolders into the selected folder, prefixing each
filename with its parent folder name or full relative path. Shows a
before/after confirmation dialog with move/copy, separator, and collision
options, then a live progress window and a per-file results report.

Usage: pythonw flatten_files.pyw ["C:\\path\\to\\folder"]
"""

import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QRegularExpression, QSettings, QThread, Signal
from PySide6.QtGui import QColor, QIcon, QRegularExpressionValidator
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QProgressBar, QPushButton, QRadioButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

DEFAULT_SEPARATOR = " - "
COLLISION_BG = QColor(255, 214, 140)   # amber: target name already exists
FAILURE_BG = QColor(255, 170, 170)     # red: operation failed
BLACK = QColor(0, 0, 0)


def plan_moves(root: Path, full_path: bool = False, sep: str = "_",
               on_collision: str = "rename") -> list[tuple[Path, Path, bool]]:
    """Return (source, destination, collided) triples. Skips files already in
    root. `collided` means the target name matched a pre-existing file in
    root; `on_collision` ("rename" | "overwrite" | "skip") decides what
    happens to those. Names claimed by earlier entries in the same run are
    always suffix-renamed so one moved file never clobbers another.
    """
    moves = []
    existing = {p.name.lower() for p in root.iterdir() if p.is_file()}
    planned: set[str] = set()

    for src in sorted(root.rglob("*")):
        if not src.is_file() or src.parent == root:
            continue
        if full_path:
            prefix = sep.join(src.parent.relative_to(root).parts)
        else:
            prefix = src.parent.name
        new_name = f"{prefix}{sep}{src.name}"
        collided = new_name.lower() in existing

        if collided and on_collision == "skip":
            moves.append((src, root / new_name, True))
            continue  # excluded from execution; the name stays unclaimed
        if collided and on_collision == "overwrite" and new_name.lower() not in planned:
            candidate = new_name
        else:
            # Resolve collisions: name_1.ext, name_2.ext, ...
            candidate, n = new_name, 1
            stem, suffix = Path(new_name).stem, Path(new_name).suffix
            while candidate.lower() in existing or candidate.lower() in planned:
                candidate = f"{stem}{sep}{n}{suffix}"
                n += 1
        planned.add(candidate.lower())
        moves.append((src, root / candidate, collided))
    return moves


def remove_empty_dirs(root: Path) -> None:
    # Deepest first so parents empty out as children are removed.
    for d in sorted((p for p in root.rglob("*") if p.is_dir()),
                    key=lambda p: len(p.parts), reverse=True):
        try:
            d.rmdir()  # only succeeds if empty
        except OSError:
            pass


class ConfirmDialog(QDialog):
    COLLISION_MODES = ["rename", "overwrite", "skip"]

    def __init__(self, initial_path: str = "", locked: bool = False):
        super().__init__()
        self.root: Path | None = None
        self.locked = locked
        self.moves: list[tuple[Path, Path, bool]] = []
        self.setWindowTitle("Flatten files")
        self.resize(900, 600)

        layout = QVBoxLayout(self)

        path_row = QHBoxLayout()
        path_row.addWidget(QLabel("Folder:"))
        self.path_edit = QLineEdit(initial_path)
        self.browse_btn = QPushButton("Browse…")
        self.browse_btn.clicked.connect(self.browse)
        path_row.addWidget(self.path_edit)
        path_row.addWidget(self.browse_btn)
        layout.addLayout(path_row)
        if locked:
            self.path_edit.setEnabled(False)
            self.browse_btn.setEnabled(False)

        self.count_label = QLabel()
        layout.addWidget(self.count_label)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Current path (relative)", "New filename"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

        naming = QHBoxLayout()
        self.parent_rb = QRadioButton("Prefix with parent folder")
        self.full_rb = QRadioButton("Prefix with full relative path")
        self.parent_rb.setChecked(True)
        naming_group = QButtonGroup(self)
        naming_group.addButton(self.parent_rb)
        naming_group.addButton(self.full_rb)
        naming.addWidget(self.parent_rb)
        naming.addWidget(self.full_rb)
        naming.addSpacing(24)
        naming.addWidget(QLabel("Separator:"))
        self.sep_edit = QLineEdit(DEFAULT_SEPARATOR)
        self.sep_edit.setMaximumWidth(60)
        # Block characters illegal in Windows filenames; spaces are fine.
        self.sep_edit.setValidator(
            QRegularExpressionValidator(QRegularExpression(r'[^\\/:*?"<>|]*')))
        naming.addWidget(self.sep_edit)
        naming.addSpacing(24)
        naming.addWidget(QLabel("If a file already exists:"))
        self.collision_combo = QComboBox()
        self.collision_combo.addItems(["Rename with suffix", "Overwrite", "Skip"])
        naming.addWidget(self.collision_combo)
        naming.addStretch()
        layout.addLayout(naming)

        op = QHBoxLayout()
        self.move_rb = QRadioButton("Move files")
        self.copy_rb = QRadioButton("Copy files")
        self.move_rb.setChecked(True)
        op_group = QButtonGroup(self)
        op_group.addButton(self.move_rb)
        op_group.addButton(self.copy_rb)
        op.addWidget(self.move_rb)
        op.addWidget(self.copy_rb)
        op.addSpacing(24)
        self.cleanup_box = QCheckBox("Remove empty subfolders afterward")
        self.cleanup_box.setChecked(True)
        op.addWidget(self.cleanup_box)
        op.addStretch()
        layout.addLayout(op)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        self.ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        # Restore before signals are connected so replan() below runs once.
        # A CLI-supplied path (valid or a typo the user may fix) wins over
        # the remembered one.
        self._restore_settings(restore_path=not initial_path)

        # One handler for everything; connecting one button per pair avoids
        # double-firing on radio switches. The path replans on editingFinished,
        # not textChanged: a keystroke-valid prefix like "C:\" would otherwise
        # trigger an rglob over the whole drive mid-typing.
        self.path_edit.editingFinished.connect(self.replan)
        self.parent_rb.toggled.connect(self.replan)
        self.sep_edit.textChanged.connect(self.replan)
        self.collision_combo.currentIndexChanged.connect(self.replan)
        self.move_rb.toggled.connect(self.replan)
        self.replan()

    def _restore_settings(self, restore_path: bool) -> None:
        s = QSettings()
        if restore_path:
            saved = str(s.value("path", ""))
            if saved and Path(saved).is_dir():
                self.path_edit.setText(saved)
        (self.full_rb if s.value("full_path", False, type=bool)
         else self.parent_rb).setChecked(True)
        self.sep_edit.setText(str(s.value("separator", DEFAULT_SEPARATOR)))
        idx = s.value("collision", 0, type=int)
        if isinstance(idx, int) and 0 <= idx < len(self.COLLISION_MODES):
            self.collision_combo.setCurrentIndex(idx)
        (self.copy_rb if s.value("copy", False, type=bool)
         else self.move_rb).setChecked(True)
        self.cleanup_box.setChecked(bool(s.value("cleanup", True, type=bool)))
        geometry = s.value("geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)

    def done(self, result: int) -> None:
        # Fires on OK, Cancel, and window close alike.
        s = QSettings()
        if not self.locked:  # a command-line path is not "most recent"
            s.setValue("path", self.path_edit.text())
        s.setValue("full_path", self.full_rb.isChecked())
        s.setValue("separator", self.sep_edit.text())
        s.setValue("collision", self.collision_combo.currentIndex())
        s.setValue("copy", self.copy_rb.isChecked())
        s.setValue("cleanup", self.cleanup_box.isChecked())
        s.setValue("geometry", self.saveGeometry())
        super().done(result)

    @property
    def collision_mode(self) -> str:
        return self.COLLISION_MODES[self.collision_combo.currentIndex()]

    def executable_ops(self) -> list[tuple[Path, Path, bool]]:
        skip = self.collision_mode == "skip"
        return [m for m in self.moves if not (skip and m[2])]

    def browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select folder",
                                                  self.path_edit.text())
        if folder:
            self.path_edit.setText(folder)
            self.replan()  # setText does not fire editingFinished

    def replan(self) -> None:
        text = self.path_edit.text().strip()
        root = Path(text).resolve() if text else None
        if root is not None and not root.is_dir():
            root = None
        self.root = root
        skip_mode = self.collision_mode == "skip"

        if root is None:
            self.moves = []
            self.setWindowTitle("Flatten files")
            self.count_label.setText("Select a valid folder.")
        else:
            self.setWindowTitle(f"Flatten: {root}")
            self.moves = plan_moves(root, self.full_rb.isChecked(),
                                    self.sep_edit.text(), self.collision_mode)
            n_collide = sum(1 for *_, c in self.moves if c)
            verb = "moved" if self.move_rb.isChecked() else "copied"
            msg = f"{len(self.executable_ops())} file(s) will be {verb} into {root}"
            if n_collide and skip_mode:
                msg += f" ({n_collide} skipped — name exists)"
            elif n_collide and self.collision_mode == "overwrite":
                msg += f" ({n_collide} will overwrite existing files)"
            elif not self.moves:
                msg = "No files found in subfolders."
            self.count_label.setText(msg)

        self.cleanup_box.setEnabled(self.move_rb.isChecked())
        self.ok_btn.setEnabled(bool(self.executable_ops()))

        self.table.setRowCount(len(self.moves))
        if root is None:
            return
        for row, (src, dst, collided) in enumerate(self.moves):
            cur = QTableWidgetItem(str(src.relative_to(root)))
            new = QTableWidgetItem("(skipped — exists)" if skip_mode and collided
                                   else dst.name)
            if collided:
                for item in (cur, new):
                    item.setBackground(COLLISION_BG)
                    item.setForeground(BLACK)
            self.table.setItem(row, 0, cur)
            self.table.setItem(row, 1, new)

    def accept(self) -> None:
        self.replan()  # path may have been edited without losing focus
        if not self.executable_ops():
            return
        if self.collision_mode == "overwrite":
            n = sum(1 for *_, c in self.moves if c)
            if n and QMessageBox.question(
                    self, "Overwrite files",
                    f"{n} existing file(s) will be overwritten. Continue?"
            ) != QMessageBox.StandardButton.Yes:
                return
        super().accept()


class Worker(QThread):
    progress = Signal(int)

    def __init__(self, ops: list[tuple[Path, Path, bool]], do_copy: bool,
                 cleanup: bool, root: Path):
        super().__init__()
        self.ops, self.do_copy, self.cleanup, self.root = ops, do_copy, cleanup, root
        self.results: list[tuple[Path, Path, str | None]] = []

    def run(self) -> None:
        for i, (src, dst, collided) in enumerate(self.ops):
            try:
                if self.do_copy:
                    shutil.copy2(str(src), str(dst))  # overwrites natively
                elif collided:
                    # Atomic overwrite; src and dst are both under root, so
                    # same-volume is guaranteed (barring cross-drive junctions,
                    # which surface here as a logged error, not data loss).
                    os.replace(src, dst)
                else:
                    shutil.move(str(src), str(dst))
                err = None
            except (OSError, shutil.Error) as e:
                err = str(e)
            self.results.append((src, dst, err))
            self.progress.emit(i + 1)
        if self.cleanup:
            remove_empty_dirs(self.root)


class ProgressDialog(QDialog):
    def __init__(self, total: int):
        super().__init__()
        self.total = total
        self.setWindowTitle("Flattening…")
        self.setMinimumWidth(380)
        row = QHBoxLayout(self)
        self.bar = QProgressBar()
        self.bar.setRange(0, total)
        row.addWidget(self.bar)
        self.counter = QLabel(f"0/{total}")
        row.addWidget(self.counter)

    def update_progress(self, done: int) -> None:
        self.bar.setValue(done)
        self.counter.setText(f"{done}/{self.total}")


class ResultsDialog(QDialog):
    def __init__(self, root: Path, results: list[tuple[Path, Path, str | None]],
                 skipped: list[tuple[Path, Path]]):
        super().__init__()
        self.setWindowTitle(f"Flatten results: {root}")
        self.resize(900, 560)
        layout = QVBoxLayout(self)

        fail_count = sum(1 for *_, err in results if err is not None)
        layout.addWidget(QLabel(f"{len(results) - fail_count} succeeded, "
                                f"{fail_count} failed, {len(skipped)} skipped."))

        self.hide_box = QCheckBox("Hide successful ops")
        self.hide_box.toggled.connect(self.apply_filter)
        layout.addWidget(self.hide_box)

        entries = [(src, dst, err or "OK", err is not None) for src, dst, err in results]
        entries += [(src, dst, "Skipped (exists)", False) for src, dst in skipped]
        entries.sort(key=lambda e: str(e[0]))
        self.failed = [failed for *_, failed in entries]

        self.table = QTableWidget(len(entries), 3)
        self.table.setHorizontalHeaderLabels(
            ["Current path (relative)", "New filename", "Result"])
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for row, (src, dst, result, failed) in enumerate(entries):
            for col, val in enumerate((str(src.relative_to(root)), dst.name, result)):
                item = QTableWidgetItem(val)
                if failed:
                    item.setBackground(FAILURE_BG)
                    item.setForeground(BLACK)
                self.table.setItem(row, col, item)
        layout.addWidget(self.table)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def apply_filter(self, hide: bool) -> None:
        for row, failed in enumerate(self.failed):
            self.table.setRowHidden(row, hide and not failed)


def app_version() -> str:
    try:
        # Written by build.py, baked into binaries; absent in source checkouts.
        from _version import VERSION  # pyright: ignore[reportMissingImports]
        return VERSION
    except ImportError:
        pass
    # Source run: latest tag + commits since + short hash (git describe format).
    try:
        return subprocess.check_output(
            ["git", "describe", "--tags", "--always"],
            cwd=Path(__file__).parent, text=True,
            creationflags=subprocess.CREATE_NO_WINDOW).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> int:
    app = QApplication(sys.argv)
    app.setOrganizationName("Lyjia")
    app.setApplicationName("File Flattener")
    app.setApplicationVersion(app_version())
    # Own AppUserModelID so the taskbar shows our icon instead of Python's
    # when running as a script. PNG loading is built into QtGui, no
    # imageformats plugin needed (the build excludes it).
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Lyjia.FileFlattener")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "icon" / "file-flattener.png")))

    initial, locked = "", False
    if len(sys.argv) > 1:
        # The shell expands "%V" with a trailing backslash as C:\foo" — the
        # backslash escapes the closing quote. Strip it before parsing.
        raw = sys.argv[1].strip().rstrip('"')
        root = Path(raw).resolve()
        if root.is_dir():
            initial, locked = str(root), True
            if not plan_moves(root):
                QMessageBox.information(  # stub wants a parent; runtime takes None
                    None, "Flatten", "No files found in subfolders.")  # pyright: ignore[reportArgumentType]
                return 0
        else:
            initial = raw  # let the user correct it in the dialog

    dlg = ConfirmDialog(initial, locked)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return 0

    root = dlg.root
    assert root is not None  # accept() refuses without a valid plan
    ops = dlg.executable_ops()
    do_copy = dlg.copy_rb.isChecked()
    worker = Worker(ops, do_copy,
                    cleanup=not do_copy and dlg.cleanup_box.isChecked(),
                    root=root)
    progress = ProgressDialog(len(ops))
    worker.progress.connect(progress.update_progress)
    worker.finished.connect(progress.accept)
    worker.start()
    progress.exec()
    worker.wait()  # join even if the progress dialog was closed early

    skipped = ([(s, d) for s, d, c in dlg.moves if c]
               if dlg.collision_mode == "skip" else [])
    ResultsDialog(root, worker.results, skipped).exec()
    return 1 if any(err for *_, err in worker.results) else 0


if __name__ == "__main__":
    sys.exit(main())
