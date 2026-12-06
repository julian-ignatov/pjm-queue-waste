# Create .venv-v2dp (repository root) for Julian's pjm_beta_v2 / pjm_beta_v2dp engine. Leaves the default
# Python 3.13 / V1 environment untouched. Re-runnable.
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\v2dp_env\setup.ps1
$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$venv = Join-Path $root ".venv-v2dp"
$py = (& py -3.9 -c "import sys; print(sys.executable)").Trim()
$ver = (& $py -c "import platform; print(platform.python_version())").Trim()
if ($ver -ne "3.9.6") { throw "Python 3.9.6 required (PINNED_V2); found $ver at $py" }
if (-not (Test-Path (Join-Path $venv "Scripts\python.exe"))) { & $py -m venv $venv }
$vpy = Join-Path $venv "Scripts\python.exe"
& $vpy -m pip install --disable-pip-version-check --only-binary=:all: -r (Join-Path $PSScriptRoot "requirements-v2dp.txt")
& $vpy -m pip freeze --disable-pip-version-check | Out-File -Encoding ascii (Join-Path $PSScriptRoot "installed-v2dp.lock.txt")
& $vpy (Join-Path $PSScriptRoot "check_env.py")
