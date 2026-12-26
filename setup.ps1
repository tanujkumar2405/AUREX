$ErrorActionPreference = "Stop"
Write-Host "AUREX 1.0 setup" -ForegroundColor Cyan

if (-not (Test-Path ".venv")) {
    py -3 -m venv .venv
}
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
& ".\.venv\Scripts\Activate.ps1"
python -m pip install --upgrade pip
pip install -r requirements.txt

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
}
$envText = Get-Content ".env" -Raw
if ($envText -match "REPLACE_WITH_A_LONG_RANDOM_TOKEN") {
    $token = python -c "import secrets; print(secrets.token_urlsafe(32))"
    $envText = $envText.Replace("REPLACE_WITH_A_LONG_RANDOM_TOKEN", $token.Trim())
    Set-Content ".env" $envText -Encoding utf8
    Write-Host "Generated a private AUREX pairing token in .env. Do not share it." -ForegroundColor Green
}
Write-Host "Setup complete. Start AUREX with: .\start.ps1" -ForegroundColor Green
