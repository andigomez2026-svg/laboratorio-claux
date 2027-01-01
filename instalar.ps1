# Instalador del Laboratorio Claux para Windows (PowerShell)
# 
$base = "https://raw.githubusercontent.com/andigomez2026-svg/laboratorio-claux/main"
$destino = "$HOME\laboratorio-claux"

$py = $null
foreach ($p in "python", "py") {
    if (Get-Command $p -ErrorAction SilentlyContinue) { $py = $p; break }
}
if (-not $py) {
    Write-Host "Falta Python. Instalalo desde python.org marcando 'Add to PATH'."
    return
}

New-Item -ItemType Directory -Force $destino | Out-Null
foreach ($f in "lab_terminal.py", "lab_pantalla.py") {
    Invoke-WebRequest "$base/$f" -OutFile "$destino\$f" -UseBasicParsing
    if (-not $?) { Write-Host "No pude descargar $f"; return }
}

Write-Host "Instalando librerias (puede tardar)..."
& $py -m pip install torch tokenizers
if ($LASTEXITCODE -ne 0) { Write-Host "Fallo la instalacion de librerias."; return }

Set-Location $destino
Write-Host "Listo. Para abrirlo otro dia:  $py $destino\lab_pantalla.py"
& $py lab_pantalla.py
