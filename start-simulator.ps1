# ╔══════════════════════════════════════════════════════════════════════════════╗
# ║                    CAMPORT - INICIO DE SIMULADOR ÚNICO                       ║
# ╚══════════════════════════════════════════════════════════════════════════════╝

param(
    [int]$IntervalMovement = 3,
    [int]$IntervalTemperature = 5,
    [int]$IntervalBpm = 2,
    [string]$BlackSheep = "",
    [switch]$Help
)

if ($Help) {
    Write-Host ""
    Write-Host "═══════════════════════════════════════════════════════════════" -ForegroundColor Cyan
    Write-Host "  CAMPORT - Simulador de Telemetría de Ganado" -ForegroundColor Cyan
    Write-Host "═══════════════════════════════════════════════════════════════" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "USO:" -ForegroundColor Yellow
    Write-Host "  .\start-simulator.ps1 [opciones]" -ForegroundColor White
    Write-Host ""
    Write-Host "OPCIONES:" -ForegroundColor Yellow
    Write-Host "  -IntervalMovement N       Intervalo de movimiento (default: 3)" -ForegroundColor White
    Write-Host "  -IntervalTemperature N    Intervalo de temperatura (default: 5)" -ForegroundColor White
    Write-Host "  -IntervalBpm N            Intervalo de BPM (default: 2)" -ForegroundColor White
    Write-Host "  -BlackSheep ID            ID de la oveja negra" -ForegroundColor White
    Write-Host "  -Help                     Muestra esta ayuda" -ForegroundColor White
    Write-Host ""
    Write-Host "EJEMPLOS:" -ForegroundColor Yellow
    Write-Host "  .\start-simulator.ps1" -ForegroundColor Gray
    Write-Host "  .\start-simulator.ps1 -IntervalMovement 5 -BlackSheep OVINO-001" -ForegroundColor Gray
    Write-Host ""
    exit 0
}

Write-Host ""
Write-Host "╔══════════════════════════════════════════════════════════════════╗" -ForegroundColor Green
Write-Host "║           CAMPORT - Simulador de Telemetría de Ganado           ║" -ForegroundColor Green
Write-Host "╚══════════════════════════════════════════════════════════════════╝" -ForegroundColor Green
Write-Host ""

Write-Host "⚙️  Activando entorno virtual..." -ForegroundColor Cyan
Set-Location backend
if (Test-Path .\.venv\Scripts\Activate.ps1) {
    & .\.venv\Scripts\Activate.ps1
} elseif (Test-Path .\venv\Scripts\Activate.ps1) {
    & .\venv\Scripts\Activate.ps1
}

Write-Host ""
Write-Host "🚀 Iniciando Simulador CAMPORT (manage.py simulate_collars)" -ForegroundColor Yellow
Write-Host "  🚶 Movimiento: $IntervalMovement segundos" -ForegroundColor White
Write-Host "  🌡️  Temperatura: $IntervalTemperature segundos" -ForegroundColor White
Write-Host "  ❤️  BPM: $IntervalBpm segundos" -ForegroundColor White
if ($BlackSheep) {
    Write-Host "  🐑 Oveja negra: $BlackSheep" -ForegroundColor Magenta
}
Write-Host "Presiona Ctrl+C para detener" -ForegroundColor Yellow
Write-Host ""

$args = @(
    "--interval-movement", $IntervalMovement,
    "--interval-temperature", $IntervalTemperature,
    "--interval-bpm", $IntervalBpm
)
if ($BlackSheep) {
    $args += @("--black-sheep", $BlackSheep)
}

python manage.py simulate_collars @args

Set-Location ..
