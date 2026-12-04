@echo off
setlocal DisableDelayedExpansion
set "RANR_PROJECT_ROOT=%~dp0"
set "RANR_GAMA_HOME=%~1"
echo GAMA RANR - Windows / GAMA 1.9.3
echo Close GAMA before installing. No running process will be stopped.
if not defined RANR_GAMA_HOME set /p "RANR_GAMA_HOME=GAMA folder containing Gama.exe: "
if not defined RANR_GAMA_HOME goto failed
powershell.exe -NoProfile -Command ^
 "$ErrorActionPreference='Stop'; $project=$env:RANR_PROJECT_ROOT; $install=$env:RANR_GAMA_HOME.Trim([char]34);" ^
 "$core=Get-ChildItem -LiteralPath (Join-Path $install 'plugins') -Filter 'msi.gama.core_1.9.3*.jar'; if(-not $core){throw 'Select the GAMA 1.9.3 installation folder.'};" ^
 "$info=Join-Path $install 'configuration/org.eclipse.equinox.simpleconfigurator/bundles.info'; if(-not (Test-Path -LiteralPath $info)){throw 'GAMA bundles.info is missing.'}; if(-not (Select-String -LiteralPath $info -Pattern '^org.eclipse.equinox.p2.reconciler.dropins,' -Quiet)){throw 'GAMA dropins reconciler is unavailable.'};" ^
 "$running=Get-Process Gama -ErrorAction SilentlyContinue | Where-Object {$_.Path -and [IO.Path]::GetDirectoryName($_.Path) -eq $install}; if($running){throw 'Close this GAMA installation first; no process has been stopped.'};" ^
 "$proof=Get-Content -LiteralPath (Join-Path $project 'extensions/ranrkernel/build.json') -Raw | ConvertFrom-Json; if($proof.kind -ne 'portable_native_GAMA_1.9.3_bundle'){throw 'Invalid plugin source inventory.'}; foreach($entry in $proof.artifacts){$file=Join-Path $project $entry.path; if((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant() -ne $entry.sha256){throw ('Source/plugin hash mismatch: '+$entry.path)}};" ^
 "$source=Join-Path $project 'extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar'; $dropins=Join-Path $install 'dropins'; New-Item -ItemType Directory -Path $dropins -Force | Out-Null; $target=Join-Path $dropins 'evstation.ranrkernel_1.0.0.jar';" ^
 "if(Test-Path -LiteralPath $target){if((Get-FileHash -LiteralPath $target).Hash -ne (Get-FileHash -LiteralPath $source).Hash){throw 'A different RANR plugin is already installed; preserve it before choosing an updated installation.'}}else{$tmp=Join-Path $dropins ([guid]::NewGuid().ToString()+'.tmp'); try{Copy-Item -LiteralPath $source -Destination $tmp; [IO.File]::Move($tmp,$target)}finally{if(Test-Path -LiteralPath $tmp){Remove-Item -LiteralPath $tmp}}};" ^
 "if((Get-FileHash -LiteralPath $target).Hash -ne (Get-FileHash -LiteralPath $source).Hash){throw 'Installed plugin hash mismatch.'}; $state=Join-Path $project '.gama_gui'; New-Item -ItemType Directory -Path $state -Force | Out-Null; @{gama_home=$install} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $state 'platform.json') -Encoding UTF8; Write-Host ('Verified plugin installed: '+$target)"
if errorlevel 1 goto failed
pushd "%RANR_PROJECT_ROOT%"
if exist ".venv\Scripts\python.exe" goto environment_ready
where py >nul 2>nul
if errorlevel 1 goto python_command
py -3 -m venv .venv
if errorlevel 1 goto environment_failed
goto environment_ready
:python_command
python -m venv .venv
if errorlevel 1 goto environment_failed
:environment_ready
".venv\Scripts\python.exe" -c "import sys; assert (3,10) <= sys.version_info[:2] < (3,14), 'Use Python 3.10-3.13 (64-bit)'"
if errorlevel 1 goto environment_failed
".venv\Scripts\python.exe" -m pip install -e ".[collect-audit]"
if errorlevel 1 goto environment_failed
popd
echo.
echo SETUP COMPLETE. Restart GAMA, refresh the whole project, open models/main.gaml.
echo If old errors remain, start Gama.exe once with -clean, then Project / Clean.
pause
exit /b 0
:environment_failed
popd
:failed
echo.
echo SETUP FAILED. Keep the error above. Nothing was killed or force-replaced.
echo Python 3.10-3.13 and write permission to the GAMA dropins folder are required.
pause
exit /b 1
