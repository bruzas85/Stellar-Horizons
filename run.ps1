# run.ps1 — активация venv и запуск main.py для Stellar Horizons

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$venvPath = Join-Path $scriptDir "venv\Scripts\Activate.ps1"

if (Test-Path $venvPath) {
    & $venvPath
    Write-Host "Виртуальное окружение активировано." -ForegroundColor Green
} else {
    Write-Host "Не найдено виртуальное окружение по пути: $venvPath" -ForegroundColor Red
    exit 1
}

Write-Host "Запуск Stellar Horizons (main.py)..." -ForegroundColor Cyan
python main.py
