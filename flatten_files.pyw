"""Flatten files from subfolders into the selected folder, prefixing each
filename with its parent folder name or full relative path. Shows a
before/after confirmation dialog with move/copy and separator options.

Usage: pythonw flatten_files.pyw "C:\\path\\to\\folder"
"""

import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QDialog, QDialogButtonBox,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QRadioButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

DEFAULT_SEPARATOR = " - "

def plan_moves(root: Path, full_path: bool = False, sep: str = "_") -> list[tuple[Path, Path]]:
    """Return (source, destination) pairs. Skips files already in root."""
    moves = []
    taken = {p.name.lower() for p in root.iterdir() if p.is_file()}

    for src in sorted(root.rglob("*")):
        if not src.is_file() or src.parent == root:
            continue
        if full_path:
            prefix = sep.join(src.parent.relative_to(root).parts)
        else:
            prefix = src.parent.name
        new_name = f"{prefix}{sep}{src.name}"
        # Resolve collisions: name_1.ext, name_2.ext, ...
        candidate, n = new_name, 1
        stem, suffix = Path(new_name).stem, Path(new_name).suffix
        while candidate.lower() in taken:
            candidate = f"{stem}{sep}{n}{suffix}"
            n += 1
        taken.add(candidate.lower())
        moves.append((src, root / candidate))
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
    def __init__(self, root: Path):
        super().__init__()
        self.root = root
        self.moves: list[tuple[Path, Path]] = []
        self.setWindowTitle(f"Flatten: {root}")
        self.resize(900, 560)

        layout = QVBoxLayout(self)
        self.count_label = QLabel()
        layout.addWidget(self.count_label)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Current path (relative)", "New filename"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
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

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        # One handler for everything; connecting one button per pair avoids
        # double-firing on radio switches.
        self.parent_rb.toggled.connect(self.replan)
        self.sep_edit.textChanged.connect(self.replan)
        self.move_rb.toggled.connect(self.replan)
        self.replan()

    def replan(self) -> None:
        self.moves = plan_moves(self.root, self.full_rb.isChecked(),
                                self.sep_edit.text())
        verb = "moved" if self.move_rb.isChecked() else "copied"
        self.count_label.setText(f"{len(self.moves)} file(s) will be {verb} into {self.root}")
        self.cleanup_box.setEnabled(self.move_rb.isChecked())

        self.table.setRowCount(len(self.moves))
        for row, (src, dst) in enumerate(self.moves):
            self.table.setItem(row, 0, QTableWidgetItem(str(src.relative_to(self.root))))
            self.table.setItem(row, 1, QTableWidgetItem(dst.name))


def main() -> int:
    app = QApplication(sys.argv)

    if len(sys.argv) < 2:
        QMessageBox.critical(None, "Flatten", "No folder argument supplied.")
        return 1
    root = Path(sys.argv[1]).resolve()
    if not root.is_dir():
        QMessageBox.critical(None, "Flatten", f"Not a folder: {root}")
        return 1

    if not plan_moves(root):
        QMessageBox.information(None, "Flatten", "No files found in subfolders.")
        return 0

    dlg = ConfirmDialog(root)
    if dlg.exec() != QDialog.Accepted:
        return 0

    do_copy = dlg.copy_rb.isChecked()
    op = shutil.copy2 if do_copy else shutil.move
    errors = []
    for src, dst in dlg.moves:
        try:
            op(str(src), str(dst))
        except OSError as e:
            errors.append(f"{src.name}: {e}")

    if not do_copy and dlg.cleanup_box.isChecked():
        remove_empty_dirs(root)

    if errors:
        verb = "copies" if do_copy else "moves"
        QMessageBox.warning(None, "Flatten", f"Some {verb} failed:\n\n" + "\n".join(errors[:20]))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
