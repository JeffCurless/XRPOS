; MIT License with Commons Clause
;
; Copyright (c) 2026 Jeff Curless
;
; Required Notice: Copyright (c) 2026 Jeff Curless.
;
; This software is licensed under the MIT License, subject to the Commons Clause
; License Condition v1.0. You may use, copy, modify, and distribute this software,
; but you may not sell the software itself, offer it as a paid service, or use it
; in a product or service whose value derives substantially from the software
; without prior written permission from the copyright holder.

; Inno Setup script for the Windows installer.  Built by
; .github/workflows/windows-installer.yml:
;   iscc /DAppVersion=0.5.3 /DStage=<dir> /DOutDir=<dir> xrpos.iss
; <Stage> holds "XRP Studio\" (from PyInstaller), firmware\ and book\.
;
; It installs for the current user only and never asks for admin rights:
; %LOCALAPPDATA%\Programs\XRPOS, with Start menu items and an uninstaller
; in Settings > Apps.

#ifndef AppVersion
  #error Pass /DAppVersion=x.y.z
#endif
#ifndef Stage
  #define Stage "stage"
#endif
#ifndef OutDir
  #define OutDir "."
#endif

[Setup]
AppId={{6F1E2B7A-4C1D-4E8B-9A3F-58C0D2E7B941}
AppName=XRP Studio
AppVersion={#AppVersion}
AppVerName=XRP Studio {#AppVersion}
AppPublisher=Jeff Curless
AppPublisherURL=https://github.com/JeffCurless/XRPOS
PrivilegesRequired=lowest
DefaultDirName={autopf}\XRPOS
DefaultGroupName=XRP Studio
DisableProgramGroupPage=yes
LicenseFile=..\..\LICENSE
SetupIconFile=..\..\studio\xrpstudio\icon.ico
UninstallDisplayIcon={app}\XRP Studio\XRP Studio.exe
OutputDir={#OutDir}
OutputBaseFilename=xrpos-{#AppVersion}-windows-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; An upgrade replaces the old program and firmware, not just adds to them.
Type: filesandordirs; Name: "{app}\XRP Studio"
Type: files; Name: "{app}\firmware\*.uf2"

[Files]
Source: "{#Stage}\XRP Studio\*"; DestDir: "{app}\XRP Studio"; Flags: recursesubdirs ignoreversion
Source: "{#Stage}\firmware\*"; DestDir: "{app}\firmware"; Flags: ignoreversion
Source: "{#Stage}\book\*"; DestDir: "{app}\book"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\XRP Studio\XRP Studio"; Filename: "{app}\XRP Studio\XRP Studio.exe"
Name: "{autoprograms}\XRP Studio\XRP Student Book"; Filename: "{app}\book\xrp-student-book.pdf"
Name: "{autoprograms}\XRP Studio\XRPOS firmware"; Filename: "{app}\firmware"
Name: "{autodesktop}\XRP Studio"; Filename: "{app}\XRP Studio\XRP Studio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\XRP Studio\XRP Studio.exe"; Description: "{cm:LaunchProgram,XRP Studio}"; Flags: nowait postinstall skipifsilent
