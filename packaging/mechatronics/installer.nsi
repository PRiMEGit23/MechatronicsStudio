; Mechatronics Studio — per-user Windows installer (no admin rights needed).
; Built by .github/workflows/mechatronics-studio.yml from target/mechatronics-stage.
Unicode true
!include "MUI2.nsh"
!ifndef VERSION
  !define VERSION "0.0.0"
!endif
!ifndef STAGE
  !define STAGE "..\..\target\mechatronics-stage"
!endif
!define APPNAME "Mechatronics Studio"
!define APPID "MechatronicsStudio"
!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}"

Name "${APPNAME}"
OutFile "..\..\target\Mechatronics-Studio-Setup-${VERSION}.exe"
InstallDir "$LOCALAPPDATA\Programs\${APPID}"
InstallDirRegKey HKCU "Software\${APPID}" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "${APPNAME} ${VERSION}"

; what Explorer's Details tab shows; the four numbers leave out "-beta.1"
!searchparse "${VERSION}-" "" VERSION_NUMBERS "-"
VIProductVersion "${VERSION_NUMBERS}.0"
VIFileVersion "${VERSION_NUMBERS}.0"
VIAddVersionKey "ProductName" "${APPNAME}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "FileDescription" "${APPNAME} setup"
VIAddVersionKey "CompanyName" "Mechatronics Studio contributors"
VIAddVersionKey "LegalCopyright" "MIT OR Apache-2.0"

; Before files are replaced or removed: ask for the app to be closed, then stop this copy's own
; background programs (its engine, the team server LM Studio started). Only programs that run from
; the install folder are touched.
!macro StopApp un
Function ${un}StopApp
  retry:
  IfFileExists "$INSTDIR\mstudio.exe" 0 stopped
  ClearErrors
  FileOpen $0 "$INSTDIR\mstudio.exe" a
  IfErrors 0 closed
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "${APPNAME} is open. Save your work and close it, then choose Retry." /SD IDCANCEL IDRETRY retry
  SetErrorLevel 2
  Abort "${APPNAME} is still open."
  closed:
  FileClose $0
  System::Call 'kernel32::SetEnvironmentVariable(t "MSTUDIO_INSTALL", t "$INSTDIR")'
  ; Sysnative: this setup is a 32-bit program, and 32-bit PowerShell cannot see where 64-bit programs run
  nsExec::Exec '"$WINDIR\Sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "Get-Process python,pythonw,mstudio-mcp,mstudio-cli,mstudio-cli-full -ErrorAction SilentlyContinue | Where-Object { $$_.Path -and $$_.Path.StartsWith($$env:MSTUDIO_INSTALL + [char]92, [StringComparison]::OrdinalIgnoreCase) } | Stop-Process -Force -PassThru | Wait-Process -Timeout 15"'
  Pop $0
  stopped:
FunctionEnd
!macroend
!insertmacro StopApp ""
!insertmacro StopApp "un."

!define MUI_ICON "${STAGE}\studio.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "..\..\mechatronics\installer-welcome.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "..\..\mechatronics\installer-welcome.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "..\..\mechatronics\installer-header.bmp"
!define MUI_COMPONENTSPAGE_SMALLDESC
!define MUI_UNICON "${STAGE}\studio.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\mstudio.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Start ${APPNAME}"
!define MUI_WELCOMEPAGE_TEXT "This installs ${APPNAME} ${VERSION} for your Windows account: CAD for mechatronics with its departments built in: design, a 2,900-part library (about 100 SBCs, boards with working LEDs, machine elements) and a fasteners catalogue (screws, lock nuts, brass inserts, standoffs, clips, rivets), wiring harnesses, circuits and PCBs, firmware, stress analysis, motion and URDF export, 3D printing and machining checks, mechanism generators, and an AI engineering team.$\r$\n$\r$\nCalculiX, Gmsh, KiCad, PlatformIO, ngspice and your local model server are separate free programs; each department says when one it needs is missing."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${STAGE}\LICENSE.txt"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Section "${APPNAME}" SecMain
  SectionIn RO
  Call StopApp
  ; an earlier version's files, and the old separate-program setup
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "MechatronicsEngine"
  RMDir /r "$SMPROGRAMS\Mechatronics"
  Delete "$SMPROGRAMS\Mechatronics Studio (troubleshoot).lnk"
  IfFileExists "$INSTDIR\mstudio.exe" 0 +3
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\mechatronics\app"
  RMDir /r "$INSTDIR\mechatronics\python"
  RMDir /r "$INSTDIR\mechatronics\library"
  RMDir /r "$INSTDIR\mechatronics\fasteners"
  SetOutPath "$INSTDIR"
  File /r "${STAGE}\*.*"
  ; the engineering team in LM Studio's chat: adds "mechatronics-team" to LM Studio's mcp.json
  ; (backs it up, keeps other servers, does nothing when the entry is already there)
  SetOutPath "$INSTDIR\mechatronics\app"
  nsExec::Exec '"$INSTDIR\mechatronics\python\python.exe" -m mstudio_team setup-lmstudio --quiet'
  SetOutPath "$INSTDIR"
  ; design files (this and earlier releases') and mstudio:// links list this app
  nsExec::Exec '"$INSTDIR\mstudio-cli-full.exe" file-types register'
  CreateShortCut "$SMPROGRAMS\${APPNAME}.lnk" "$INSTDIR\mstudio.exe" "" "$INSTDIR\studio.ico" 0
  WriteRegStr HKCU "Software\${APPID}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTKEY}" "Publisher" "Mechatronics Studio contributors"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayIcon" "$INSTDIR\studio.ico"
  WriteRegStr HKCU "${UNINSTKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoRepair" 1
  WriteUninstaller "$INSTDIR\Uninstall.exe"
SectionEnd

Section "Desktop shortcut" SecDesktop
  CreateShortCut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\mstudio.exe" "" "$INSTDIR\studio.ico" 0
SectionEnd

Section /o "Open .mstudio designs with ${APPNAME}" SecAssoc
  nsExec::Exec '"$INSTDIR\mstudio-cli-full.exe" file-types register --default'
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMain} "The program, its engineering engine, the parts library and the fasteners."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "A shortcut on the desktop."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecAssoc} "Double-clicking a design opens it here, including designs from earlier versions, unless another program already opens that file type."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  Call un.StopApp
  ; the team's entry in LM Studio's mcp.json, when it is this copy's
  SetOutPath "$INSTDIR\mechatronics\app"
  nsExec::Exec '"$INSTDIR\mechatronics\python\python.exe" -m mstudio_team remove-lmstudio --quiet'
  SetOutPath "$TEMP"
  Delete "$SMPROGRAMS\${APPNAME}.lnk"
  Delete "$DESKTOP\${APPNAME}.lnk"
  nsExec::Exec '"$INSTDIR\mstudio-cli-full.exe" file-types unregister'
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
  ; only what setup put there: designs someone saved in this folder stay
  RMDir /r "$INSTDIR\mechatronics"
  Delete "$INSTDIR\mstudio.exe"
  Delete "$INSTDIR\mstudio-cli.exe"
  Delete "$INSTDIR\mstudio-cli-full.exe"
  Delete "$INSTDIR\mstudio-mcp.exe"
  Delete "$INSTDIR\studio.ico"
  Delete "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\LICENSE-MIT"
  Delete "$INSTDIR\LICENSE-APACHE"
  Delete "$INSTDIR\NOTICE"
  Delete "$INSTDIR\THIRD-PARTY-LICENSES.txt"
  Delete "$INSTDIR\THIRD_PARTY_LICENSES.md"
  Delete "$INSTDIR\PYTHON-LICENSES.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINSTKEY}"
  DeleteRegKey HKCU "Software\${APPID}"
  ; Projects (%USERPROFILE%\mstudio-team) and settings are kept.
SectionEnd
