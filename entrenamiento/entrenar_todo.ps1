# Compila y ejecuta todo el entrenamiento (necesita g++ y Python con matplotlib y pandas).
#   powershell -ExecutionPolicy Bypass -File entrenamiento\entrenar_todo.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force entrenamiento\bin, resultados\entrenamiento | Out-Null
$ctl = "firmware\levitador\src\control"
$fuentes = "controlador", "modo_difuso", "modo_neuronal", "modo_refuerzo", "modo_hibrido" |
    ForEach-Object { "$ctl\$_.cpp" }

# Cada programa se compila justo antes de usarse, para que incluya los pesos recien generados.
foreach ($p in "entrenar_neuronal", "entrenar_refuerzo", "entrenar_hibrido", "evaluar") {
    Write-Host "== $p =="
    g++ -std=c++17 -O3 -march=native -ffast-math -static "entrenamiento\$p.cpp" $fuentes -o "entrenamiento\bin\$p.exe"
    if ($LASTEXITCODE -ne 0) { throw "fallo la compilacion de $p" }
    & "entrenamiento\bin\$p.exe"
    if ($LASTEXITCODE -ne 0) { throw "fallo $p" }
}
python entrenamiento\graficar.py
