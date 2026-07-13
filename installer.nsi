; NSIS installer for File Flattener. Built by build.py (makensis installer.nsi).
; Per-user install: no UAC, registry keys under HKCU to match install_context_menu.reg.

!include "MUI2.nsh"

!ifndef VERSION
  !define VERSION "dev"  ; build.py passes /DVERSION=<git tag or describe>
!endif

Name "File Flattener"
OutFile "build\FileFlattenerSetup.exe"
Unicode true
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\FileFlattener"
InstallDirRegKey HKCU "Software\Lyjia\FileFlattener" "InstallDir"

!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\FileFlattener"
!define SHELL_KEY "Software\Classes\Directory\shell\FlattenFiles"
!define SHELL_BG_KEY "Software\Classes\Directory\Background\shell\FlattenFiles"

!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Section "File Flattener (required)" SecApp
  SectionIn RO
  SetOutPath "$INSTDIR"
  File "build\flatten_files.exe"
  WriteRegStr HKCU "Software\Lyjia\FileFlattener" "InstallDir" "$INSTDIR"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "File Flattener"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "Lyjia"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\flatten_files.exe"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
SectionEnd

Section "Explorer context menu" SecCtx
  ; Right-click on a folder
  WriteRegStr HKCU "${SHELL_KEY}" "" "Flatten files here..."
  WriteRegStr HKCU "${SHELL_KEY}" "Icon" "imageres.dll,-5302"
  WriteRegStr HKCU "${SHELL_KEY}\command" "" '"$INSTDIR\flatten_files.exe" "%1"'
  ; Right-click on the background inside a folder
  WriteRegStr HKCU "${SHELL_BG_KEY}" "" "Flatten files here..."
  WriteRegStr HKCU "${SHELL_BG_KEY}" "Icon" "imageres.dll,-5302"
  WriteRegStr HKCU "${SHELL_BG_KEY}\command" "" '"$INSTDIR\flatten_files.exe" "%V"'
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecApp} "The File Flattener application."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecCtx} "Add 'Flatten files here...' to the right-click menu of folders."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  Delete "$INSTDIR\flatten_files.exe"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${SHELL_KEY}"
  DeleteRegKey HKCU "${SHELL_BG_KEY}"
  DeleteRegKey HKCU "${UNINST_KEY}"
  DeleteRegKey HKCU "Software\Lyjia\FileFlattener"
SectionEnd
