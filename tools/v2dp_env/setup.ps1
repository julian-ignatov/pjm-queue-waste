# Windows: create .venv-v2dp (repository root) with the repo's single pinned environment (requirements-lock.txt,
# Python 3.9.6). Re-runnable. macOS/Linux use scripts/setup.sh instead.
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\v2dp_env\setup.ps1
$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$venv = Join-Path $root ".venv-v2dp"
$py = (& py -3.9 -c "import sys; print(sys.executable)").Trim()
$ver = (& $py -c "import platform; print(platform.python_version())").Trim()
if ($ver -ne "3.9.6") { throw "Python 3.9.6 required (.python-version); found $ver at $py" }
if (-not (Test-Path (Join-Path $venv "Scripts\python.exe"))) { & $py -m venv $venv }
$vpy = Join-Path $venv "Scripts\python.exe"
& $vpy -m pip install --disable-pip-version-check --only-binary=:all: -r (Join-Path $PSScriptRoot "requirements-v2dp.txt")
& $vpy (Join-Path $PSScriptRoot "check_env.py")
