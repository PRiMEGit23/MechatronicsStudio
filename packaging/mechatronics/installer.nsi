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

!define MUI_ICON "${STAGE}\studio.ico"
!define MUI_UNICON "${STAGE}\studio.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\solidcraft.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Start ${APPNAME}"
!define MUI_WELCOMEPAGE_TEXT "This installs ${APPNAME} ${VERSION} for your Windows account: 3D CAD with stress analysis, electronics and PCB, firmware, requirements and reviews, and an AI engineering team, in one program.$\r$\n$\r$\nCalculiX, Gmsh, KiCad, PlatformIO and your local model server are separate free programs; Help in the Engineering workspace shows which are found."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${STAGE}\LICENSE.txt"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Section "Install"
  ; an engine left from an earlier version, and the old separate-program setup
  nsExec::Exec '"$SYSDIR\taskkill.exe" /F /IM pythonw.exe /FI "MODULES eq python312.dll"'
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "MechatronicsEngine"
  RMDir /r "$SMPROGRAMS\Mechatronics"
  Delete "$SMPROGRAMS\Mechatronics Studio (troubleshoot).lnk"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\mechatronics\app"
  RMDir /r "$INSTDIR\mechatronics\library"
  SetOutPath "$INSTDIR"
  File /r "${STAGE}\*.*"
  CreateShortCut "$SMPROGRAMS\${APPNAME}.lnk" "$INSTDIR\solidcraft.exe" "" "$INSTDIR\studio.ico" 0
  CreateShortCut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\solidcraft.exe" "" "$INSTDIR\studio.ico" 0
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

Section "Uninstall"
  nsExec::Exec '"$SYSDIR\taskkill.exe" /F /IM pythonw.exe /FI "MODULES eq python312.dll"'
  Delete "$SMPROGRAMS\${APPNAME}.lnk"
  Delete "$DESKTOP\${APPNAME}.lnk"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "${UNINSTKEY}"
  DeleteRegKey HKCU "Software\${APPID}"
  ; Projects (%USERPROFILE%\sc-eng-team) and settings are kept.
SectionEnd
