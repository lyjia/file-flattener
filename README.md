# Recursive File Flattener
![](https://github.com/lyjia/file-flattener/blob/master/app/icon/file-flattener.png?raw=true "File Flattener Logo")

A small Windows GUI tool that moves (or copies) every file from a folder's
subfolders up into the folder itself, prefixing each filename with its parent
folder name — or its full relative path — so nothing collides and nothing
loses context.

```
photos\                         photos\
├── 2023\beach.jpg              ├── 2023 - beach.jpg
├── 2023\city.jpg      ──►      ├── 2023 - city.jpg
└── 2024\hike.jpg               └── 2024 - hike.jpg
```

## For users

### Running it

Launch `flatten_files.exe` (or `flatten_files.pyw` if running from source),
pick a folder, and review the before/after preview. Nothing is touched until
you click OK.

Options in the confirmation dialog:

- **Prefix** — parent folder name only, or the full relative path.
- **Separator** — the string between prefix and filename (default `" - "`).
- **Collisions** — when a target name already exists: rename with a numeric
  suffix, overwrite (asks for confirmation), or skip. Affected rows are
  highlighted amber in the preview.
- **Move or copy** — moving can optionally remove the emptied subfolders
  afterward.

A progress bar runs during the operation, followed by a per-file results
report; failures are highlighted and can be filtered to the top.

Your folder choice, options, and window size are remembered between runs
(stored under `HKCU\Software\Lyjia\flatten-files`).

### Explorer context menu

`install_context_menu.reg` adds a "Flatten files here..." entry to the
right-click menu of folders and folder backgrounds. Edit the two `command`
paths to point at your copy first — either the built exe:

```
@="\"C:\\Path\\To\\flatten_files.exe\" \"%1\""
```

or the script via `pythonw.exe` as written in the file. When launched this
way the folder is fixed and the path field is locked; the invoked path is
not saved as your most recent folder.

## For developers

### Setup

Python 3.12. Create a venv and install `requirements.txt` (PySide6, plus
Nuitka and imageio for building):

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

### Layout

| File | Purpose |
|------|---------|
| `app/flatten_files.pyw` | The whole app: planning logic + Qt dialogs |
| `test_flatten.py` | Assert-based self-check of `plan_moves` |
| `build.py` | Nuitka onefile build |
| `install_context_menu.reg` | Explorer integration |

Run configurations for the IDE (with/without a target-dir argument, and the
Nuitka build) are shared in `.idea/runConfigurations/`.

### Tests

```
python test_flatten.py
```

Covers the collision-handling matrix of `plan_moves` (rename/overwrite/skip,
intra-batch collisions, both prefix modes).

### Building the exe

```
python build.py
```

Produces `build\flatten_files.exe` (~18 MB onefile; expect a short
extraction delay on first launch). The flags in `build.py` are deliberate:

- `--lto=no` — Nuitka's default `--lto=auto` enables MSVC `/LTCG`, which
  ICEs (C1001) on the generated PySide6 binding module with cl 14.3.
- `--noinclude-qt-plugins=...` — one flag per plugin: Nuitka 4.1.3 does not
  split this option on commas (unlike `--include-qt-plugins`), so a
  comma-joined list is silently ignored.
- `--nofollow-import-to=PySide6.QtNetwork` — `PySide6/__init__.py` imports
  QtNetwork inside a guarded OpenSSL check that never runs in standard
  wheels; following it costs ~8 MB of Qt network + OpenSSL DLLs.

The remaining `libcrypto-3.dll` in the dist belongs to CPython's `_hashlib`,
not Qt; removing it would rely on hashlib's fallback internals and isn't
worth the ~1.5 MB.
