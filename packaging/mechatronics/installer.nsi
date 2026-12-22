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
!define MUI_WELCOMEFINISHPAGE_BITMAP "..\..\mechatronics\installer-welcome.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "..\..\mechatronics\installer-welcome.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "..\..\mechatronics\installer-header.bmp"
!define MUI_COMPONENTSPAGE_SMALLDESC
!define MUI_UNICON "${STAGE}\studio.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\mechstudio.exe"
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
  ; an engine left from an earlier version, and the old separate-program setup
  nsExec::Exec '"$SYSDIR\taskkill.exe" /F /IM pythonw.exe /FI "MODULES eq python312.dll"'
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "MechatronicsEngine"
  RMDir /r "$SMPROGRAMS\Mechatronics"
  Delete "$SMPROGRAMS\Mechatronics Studio (troubleshoot).lnk"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\mechatronics\app"
  RMDir /r "$INSTDIR\mechatronics\library"
  RMDir /r "$INSTDIR\mechatronics\fasteners"
  SetOutPath "$INSTDIR"
  File /r "${STAGE}\*.*"
  ; the engineering team in LM Studio's chat: adds "mechatronics-team" to LM Studio's mcp.json
  ; (backs it up, keeps other servers, does nothing when the entry is already there)
  SetOutPath "$INSTDIR\mechatronics\app"
  nsExec::Exec '"$INSTDIR\mechatronics\python\python.exe" -m mstudio_team setup-lmstudio --quiet'
  SetOutPath "$INSTDIR"
  CreateShortCut "$SMPROGRAMS\${APPNAME}.lnk" "$INSTDIR\mechstudio.exe" "" "$INSTDIR\studio.ico" 0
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
  CreateShortCut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\mechstudio.exe" "" "$INSTDIR\studio.ico" 0
SectionEnd

Section /o "Open .mechstudio designs with ${APPNAME}" SecAssoc
  WriteRegStr HKCU "Software\Classes\.mechstudio\OpenWithProgids" "MechatronicsStudio.Design" ""
  WriteRegStr HKCU "Software\Classes\MechatronicsStudio.Design" "" "Mechatronics Studio design"
  WriteRegStr HKCU "Software\Classes\MechatronicsStudio.Design\DefaultIcon" "" "$INSTDIR\studio.ico"
  WriteRegStr HKCU "Software\Classes\MechatronicsStudio.Design\shell\open\command" "" '"$INSTDIR\mechstudio.exe" "%1"'
  WriteRegStr HKCU "Software\Classes\.mechstudio" "" "MechatronicsStudio.Design"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMain} "The program, its engineering engine, the parts library and the fasteners."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "A shortcut on the desktop."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecAssoc} "Double-clicking a .mechstudio design opens it here (leave off if Mechatronics Studio itself should open them)."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  nsExec::Exec '"$SYSDIR\taskkill.exe" /F /IM pythonw.exe /FI "MODULES eq python312.dll"'
  Delete "$SMPROGRAMS\${APPNAME}.lnk"
  Delete "$DESKTOP\${APPNAME}.lnk"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "${UNINSTKEY}"
  DeleteRegKey HKCU "Software\${APPID}"
  DeleteRegValue HKCU "Software\Classes\.mechstudio\OpenWithProgids" "MechatronicsStudio.Design"
  ReadRegStr $0 HKCU "Software\Classes\.mechstudio" ""
  StrCmp $0 "MechatronicsStudio.Design" 0 +2
    DeleteRegValue HKCU "Software\Classes\.mechstudio" ""
  DeleteRegKey HKCU "Software\Classes\MechatronicsStudio.Design"
  ; Projects (%USERPROFILE%\sc-eng-team) and settings are kept.
SectionEnd
