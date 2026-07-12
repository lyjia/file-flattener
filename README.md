# Recursive File Flattener

To compile it: 
    nuitka --onefile --enable-plugin=pyside6 --windows-console-mode=disable flatten_files.pyw

then point the registry command at the EXE directly (drop the pythonw part). 

Note the onefile PySide6 build will be ~40–60 MB and has a noticeable extraction delay on first launch; --standalone (folder mode) starts faster.