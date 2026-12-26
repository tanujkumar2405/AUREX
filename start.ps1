$ErrorActionPreference = "Stop"
if (-not (Test-Path ".env")) {
    Write-Error "Missing .env. Run .\setup.ps1 first."
}
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Error "Missing Python environment. Run .\setup.ps1 first."
}
& ".\.venv\Scripts\Activate.ps1"
python app.py
