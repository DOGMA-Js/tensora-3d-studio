@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
set "TS_MESSAGES=%~dp0launcher_app\startup-errors.json"
set "TS_STAGE=folder"
cd /d "%~dp0" || goto fail
title TENSORA 3D Studio 1.0.1 by CHIEFLEE
if not exist "studio.py" goto extract
if not exist "engine\runtime.py" goto extract
if not exist "static\index.html" goto extract
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONNOUSERSITE=1"
set "PYTHONPATH="
set "PYTHONHOME="
set "PORT=18462"
set "TS_SETUP="
set "TS_STAGE=temp"
if not exist "tmp" mkdir "tmp"
if not exist "tmp\" goto fail
set "TEMP=%CD%\tmp"
set "TMP=%TEMP%"
set "TS_BASE=%CD%"
set "TS_VENV=%CD%\.venv"
set "PY_CHECK=import sys,sysconfig,venv,ensurepip;sys.exit(0 if sys.implementation.name=='cpython' and sys.version_info[:2]==(3,12) and sysconfig.get_platform()=='win-amd64' else 1)"
if /i "%GNM_HOME%"=="%CD%" goto local
if defined GNM_HOME goto select_python
if defined GNM_PYTHON goto local
if exist ".venv\Scripts\python.exe" goto local
if exist "models\v4_0\gnm_body.npz" goto local
if not defined LOCALAPPDATA goto local
if not exist "%LOCALAPPDATA%\TENSORA-3D-Studio\preview-home.txt" goto local
set /p "GNM_HOME="<"%LOCALAPPDATA%\TENSORA-3D-Studio\preview-home.txt"
if not defined GNM_HOME goto local
set "PORT=18468"
goto select_python

:local
set "GNM_HOME=%CD%"
if defined GNM_PYTHON goto select_python
rem Keep complete working installations, including manual installations, in place.
if not exist ".venv\Scripts\python.exe" goto choose_base
".venv\Scripts\python.exe" -I -B -c "%PY_CHECK%" >nul 2>&1 || goto recover
if not exist ".venv\.tensora-setup-incomplete" if exist "models\v4_0\gnm_body.npz" goto select_python

:choose_base
if not exist "%PS%" goto powershell
rem Leave room for pip's source tree and TensorFlow's 188-character suffix.
if not "%TS_BASE:~60,1%"=="" goto compact
"%PS%" -NoLogo -NoProfile -NonInteractive -Command "if ($env:TS_BASE -match '[^\x00-\x7f]') { exit 1 }" || goto compact
goto select_python

:recover
echo The previous Python environment cannot start. Keeping it and preparing a separate one.
:compact
rem Derive an installation-specific key, never take a path or command from a job file.
if not defined LOCALAPPDATA goto short_path
if not exist "%PS%" goto powershell
set "TS_KEY="
for /f "delims=" %%K in ('%PS% -NoLogo -NoProfile -NonInteractive -Command "$h=[Security.Cryptography.SHA256]::Create(); [BitConverter]::ToString($h.ComputeHash([Text.Encoding]::UTF8.GetBytes($env:TS_BASE.ToUpperInvariant())),0,6).Replace('-','')"') do set "TS_KEY=%%K"
if not defined TS_KEY goto short_path
set "TS_CACHE=%LOCALAPPDATA%\TS3D\%TS_KEY%"
set "TS_TRY=0"
:find_slot
set "TS_BASE=%TS_CACHE%\%TS_TRY%"
if not "%TS_BASE:~60,1%"=="" goto short_path
"%PS%" -NoLogo -NoProfile -NonInteractive -Command "if ($env:TS_BASE -match '[^\x00-\x7f]') { exit 1 }" || goto short_path
set "TS_VENV=%TS_BASE%\.venv"
if not exist "%TS_VENV%\" goto select_python
if not exist "%TS_VENV%\Scripts\python.exe" goto next_slot
"%TS_VENV%\Scripts\python.exe" -I -B -c "%PY_CHECK%" >nul 2>&1 && goto select_python
:next_slot
set /a TS_TRY+=1 >nul
if %TS_TRY% LSS 10 goto find_slot
goto short_path

:select_python
if defined GNM_PYTHON goto check
if /i "%GNM_HOME%"=="%CD%" set "GNM_PYTHON=%TS_VENV%\Scripts\python.exe"
if not defined GNM_PYTHON if exist ".venv\Scripts\python.exe" set "GNM_PYTHON=%TS_VENV%\Scripts\python.exe"
if not defined GNM_PYTHON set "GNM_PYTHON=%GNM_HOME%\.venv\Scripts\python.exe"
:check
if exist "%TS_VENV%\.tensora-setup-incomplete" goto setup
if not exist "%GNM_PYTHON%" goto setup
if not exist "%GNM_HOME%\models\v4_0\gnm_body.npz" goto setup
goto verify

:setup
if /i not "%GNM_HOME%"=="%CD%" goto existing
if /i not "%GNM_PYTHON%"=="%TS_VENV%\Scripts\python.exe" goto existing
echo First setup needs internet and about 20 GiB of free space.
echo Read NOTICE and README.md for the software and model terms.
echo Uses Python 3.12 x64 if available. Otherwise downloads a verified
echo copy from python.org. No admin access or PATH changes.
echo Python and setup files: "%TS_BASE%"
echo Model files and your projects stay in the Studio folder.
echo Installs packages, Google GNM and eight model files. Git is not needed.
choice /c YN /n /m "Start installation [Y/N]? "
if errorlevel 2 exit /b 1
if not errorlevel 1 exit /b 1
set "TS_SETUP=1"
set "TS_STAGE=python"
echo [1/5] Preparing Python 3.12 x64...
if not exist "%PS%" goto powershell
set "TEMP=%TS_BASE%\tmp"
set "TMP=%TEMP%"
set "TMPDIR=%TEMP%"
if not exist "%TEMP%\" mkdir "%TEMP%" || goto fail
if not defined PROCESSOR_ARCHITEW6432 if /i not "%PROCESSOR_ARCHITECTURE%"=="AMD64" goto architecture
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="
if exist "%TS_VENV%\Scripts\python.exe" goto prepared
rem Probe registered installations without opening a Microsoft Store alias.
"%PS%" -NoLogo -NoProfile -NonInteractive -Command ^
  "$ErrorActionPreference='Stop';" ^
  "$py=(Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source;" ^
  "if ($py) { try { & $py -3.12 -I -B -c $env:PY_CHECK 2>$null; if ($LASTEXITCODE -eq 0) { & $py -3.12 -I -m venv $env:TS_VENV; exit $LASTEXITCODE } } catch {} };" ^
  "$paths=@(Get-Command python.exe -CommandType Application -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source });" ^
  "foreach ($key in 'HKCU:\Software\Python\PythonCore\3.12\InstallPath','HKLM:\Software\Python\PythonCore\3.12\InstallPath') {" ^
  "  if (Test-Path -LiteralPath $key) { $paths += (Get-Item -LiteralPath $key).GetValue('ExecutablePath') }" ^
  "};" ^
  "foreach ($exe in $paths) {" ^
  "  if (!$exe -or $exe -like '*\WindowsApps\*' -or !(Test-Path -LiteralPath $exe -PathType Leaf)) { continue };" ^
  "  try { & $exe -I -B -c $env:PY_CHECK 2>$null } catch { continue };" ^
  "  if ($LASTEXITCODE -eq 0) { & $exe -I -m venv $env:TS_VENV; exit $LASTEXITCODE }" ^
  "}; exit 42"
if "%errorlevel%"=="42" goto private_python
if errorlevel 1 goto fail
goto prepared

:private_python
rem Official x64 build from https://www.python.org/ftp/python/index-windows.json
set "PRIVATE_PY=%TS_BASE%\runtime\python-3.12.10-amd64"
echo Preparing private Python from python.org (31 MiB on first setup)...
"%PS%" -NoLogo -NoProfile -NonInteractive -Command ^
  "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue';" ^
  "$dest=$env:PRIVATE_PY; $src=$dest;" ^
  "if (!(Test-Path -LiteralPath $dest)) {" ^
  "  $stage=Join-Path $env:TEMP ('python-'+[Guid]::NewGuid().ToString('N'));" ^
  "  [void][IO.Directory]::CreateDirectory($stage); $archive=Join-Path $stage 'python.zip'; $src=Join-Path $stage 'unpacked';" ^
  "  [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;" ^
  "  Invoke-WebRequest -UseBasicParsing -MaximumRedirection 0 -TimeoutSec 180 -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.zip' -OutFile $archive;" ^
  "  if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne '8649692de846c56a7189d6dae5c322ab20deb1b5908b6f39426b62a36f39415d') { throw 'Python archive failed SHA-256 verification.' };" ^
  "  Add-Type -AssemblyName System.IO.Compression.FileSystem; [IO.Compression.ZipFile]::ExtractToDirectory($archive,$src);" ^
  "  Remove-Item -LiteralPath $archive" ^
  "};" ^
  "foreach ($name in 'python.exe','python312.dll') {" ^
  "  $sig=Get-AuthenticodeSignature -LiteralPath (Join-Path $src $name);" ^
  "  if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.GetNameInfo('SimpleName',$false) -ne 'Python Software Foundation') { throw ('Python signature verification failed for '+$name) }" ^
  "};" ^
  "if ($src -ne $dest) { [void][IO.Directory]::CreateDirectory((Split-Path -Parent $dest)); [IO.Directory]::Move($src,$dest); [IO.Directory]::Delete($stage) }"
if errorlevel 1 goto fail
"%PRIVATE_PY%\python.exe" -I -B -c "%PY_CHECK%" || goto fail
"%PRIVATE_PY%\python.exe" -I -m venv "%TS_VENV%" || goto fail

:prepared
if not exist "%TS_VENV%\Scripts\python.exe" goto fail
"%GNM_PYTHON%" -I -B -c "%PY_CHECK%" || goto incompatible
echo setup>"%TS_VENV%\.tensora-setup-incomplete"
if errorlevel 1 goto fail
set "HF_HOME=%TEMP%\hf"
set "TS_STAGE=packages"
echo [2/5] Downloading and installing Python packages...
echo Large packages can take several minutes. Keep this window open.
echo New package records are checked every 5 seconds. Quiet steps show elapsed time.
"%GNM_PYTHON%" -I -B tools\install-packages.py || goto fail
set "TS_STAGE=models"
echo [3/5] Setting up eight model files...
"%GNM_PYTHON%" -B setup_models.py || goto fail
:verify
set "TS_STAGE=verify"
if defined TS_SETUP echo [4/5] Verifying local model files...
if not defined TS_SETUP echo Checking local model files...
"%GNM_PYTHON%" -B setup_models.py --verify-only || goto fail
if exist "%TS_VENV%\.tensora-setup-incomplete" del /q "%TS_VENV%\.tensora-setup-incomplete"
if defined TS_SETUP echo Installation complete. Python packages and models are ready.
call :ensure_shortcuts
if not defined TENSORA_SKIP_UPDATE_CHECK if exist "%CD%\launcher_app\updater.py" (
  echo Checking for updates...
  "%GNM_PYTHON%" -B "%CD%\launcher_app\updater.py" --apply --base-dir "%CD%" --timeout 5
)
if defined TS_SETUP echo [5/5] Starting TENSORA 3D Studio...
if not defined TS_SETUP echo Starting TENSORA 3D Studio...
set "TS_STAGE=launch"
"%GNM_PYTHON%" -B studio.py --port %PORT% --open
rem The launcher already reported 74. A declined restart returns 75.
if "%errorlevel%"=="74" exit /b 74
if "%errorlevel%"=="75" exit /b 75
if not "%errorlevel%"=="0" goto fail
echo Studio is ready. Local address: http://127.0.0.1:%PORT%/welcome/
if defined TS_SETUP "%PS%" -NoLogo -NoProfile -NonInteractive -Command "Start-Sleep -Seconds 4"
exit /b 0

:ensure_shortcuts
if not exist "%PS%" exit /b 0
set "TS_SC_DIR=%CD%"
set "TS_SC_NAME=START Tensora 3D Studio.lnk"
set "TS_SC_TARGET=%CD%\Start-TENSORA-3D-Studio.cmd"
set "TS_SC_ICON=%CD%\static\tensora.ico"
if not exist "%CD%\%TS_SC_NAME%" (
  "%PS%" -NoLogo -NoProfile -NonInteractive -Command ^
    "$ws=New-Object -ComObject WScript.Shell;" ^
    "$s=$ws.CreateShortcut((Join-Path $env:TS_SC_DIR $env:TS_SC_NAME));" ^
    "$s.TargetPath=$env:TS_SC_TARGET; $s.WorkingDirectory=$env:TS_SC_DIR;" ^
    "$s.Description='START Tensora 3D Studio';" ^
    "if (Test-Path -LiteralPath $env:TS_SC_ICON) { $s.IconLocation=($env:TS_SC_ICON+',0') };" ^
    "$s.Save()" >nul 2>&1
  if exist "%CD%\%TS_SC_NAME%" echo Created folder shortcut: "%TS_SC_NAME%"
)
if defined TENSORA_SKIP_SHORTCUT_PROMPT exit /b 0
if exist "%CD%\tmp\.shortcut-prompted" exit /b 0
echo.
choice /c YN /n /m "Create a Desktop shortcut 'START Tensora 3D Studio' [Y/N]? "
if errorlevel 2 (
  echo Skipped Desktop shortcut. You can use "%TS_SC_NAME%" in this folder anytime.
) else (
  "%PS%" -NoLogo -NoProfile -NonInteractive -Command ^
    "$desk=[Environment]::GetFolderPath('Desktop');" ^
    "if ($desk) {" ^
    "  $ws=New-Object -ComObject WScript.Shell;" ^
    "  $s=$ws.CreateShortcut((Join-Path $desk $env:TS_SC_NAME));" ^
    "  $s.TargetPath=$env:TS_SC_TARGET; $s.WorkingDirectory=$env:TS_SC_DIR;" ^
    "  $s.Description='START Tensora 3D Studio';" ^
    "  if (Test-Path -LiteralPath $env:TS_SC_ICON) { $s.IconLocation=($env:TS_SC_ICON+',0') };" ^
    "  $s.Save()" ^
    "}" >nul 2>&1
  echo Created Desktop shortcut: "%TS_SC_NAME%"
)
if not exist "%CD%\tmp" mkdir "%CD%\tmp" >nul 2>&1
echo done>"%CD%\tmp\.shortcut-prompted"
exit /b 0

:extract
set "TS_STAGE=extract"
echo Extract the entire ZIP before opening Studio.
goto fail
:short_path
set "TS_STAGE=short_path"
echo Windows cannot provide a short Python folder. Extract a fresh ZIP to a short
echo private ASCII path such as C:\TS and run the launcher there. Keep the old folder.
goto fail
:powershell
set "TS_STAGE=powershell"
echo Windows PowerShell 5.1 is needed for automatic setup. See README.md for manual setup.
goto fail
:architecture
set "TS_STAGE=architecture"
echo This version requires Windows x64.
goto fail
:incompatible
set "TS_STAGE=incompatible"
echo The existing .venv is incompatible. Extract to a new folder and try again.
goto fail
:existing
set "TS_STAGE=existing"
echo Check GNM_PYTHON and GNM_HOME or the local preview setting. See README.md.
:fail
echo TENSORA 3D Studio could not start [%TS_STAGE%]. Review the message above.
if not exist "%PS%" goto console_error
rem The popup receives only a fixed stage code. No arguments or traces are copied.
"%PS%" -NoLogo -NoProfile -NonInteractive -Command ^
  "$ErrorActionPreference='Stop'; $stage=$env:TS_STAGE;" ^
  "$msg='Studio could not start. Check the installation and try again.';" ^
  "try { $map=Get-Content -LiteralPath $env:TS_MESSAGES -Encoding UTF8 -Raw | ConvertFrom-Json; if ($map.$stage) { $msg=$map.$stage } } catch {};" ^
  "$box=New-Object -ComObject WScript.Shell;" ^
  "[void]$box.Popup($msg,0,('TENSORA 3D Studio ['+$stage+']'),65552)" 2>nul
if not "%errorlevel%"=="0" goto console_error
exit /b 1

:console_error
pause
exit /b 1
