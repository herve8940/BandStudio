Unicode True
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"
Name "BandStudio"
OutFile "${OUTPUT}"
Icon "${ICON}"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\BandStudio"
SetCompressor zlib
AutoCloseWindow true
ShowInstDetails nevershow
Page instfiles
Var stage
Section
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "BandStudio nécessite Windows x64. / BandStudio requires 64-bit Windows."
    SetErrorLevel 1
    Quit
  ${EndIf}
  IfFileExists "$INSTDIR\engine\windows\engine_installer.py" ready
  IfFileExists "$INSTDIR\*.*" conflict
  ${GetParent} "$INSTDIR" $1
  CreateDirectory "$1"
  GetTempFileName $stage "$1"
  IfErrors failed
  Delete "$stage"
  SetOutPath "$stage"
  IfErrors failed
  File /r "${PACKAGE}\*.*"
  SetOutPath "$1"
  Rename "$stage" "$INSTDIR"
  IfErrors failed
ready:
  SetOutPath "$INSTDIR"
  CreateShortCut "$SMPROGRAMS\BandStudio.lnk" "$INSTDIR\BandStudio.exe"
  IfSilent finished
  ClearErrors
  Exec '"$INSTDIR\engine\python\pythonw.exe" "$INSTDIR\engine\windows\engine_installer.py"'
  IfErrors failed
finished:
  SetErrorLevel 0
  Goto end
conflict:
  MessageBox MB_OK|MB_ICONSTOP "Ce dossier existe déjà. Ouvre Réglages dans BandStudio. / This folder already exists. Open Settings in BandStudio."
  SetErrorLevel 1
  Quit
failed:
  ${If} $stage != ""
    RMDir /r "$stage"
  ${EndIf}
  MessageBox MB_OK|MB_ICONSTOP "Impossible de préparer BandStudio. Vérifie l’espace libre puis réessaie. / Could not prepare BandStudio. Check free space and try again."
  SetErrorLevel 1
  Quit
end:
SectionEnd
