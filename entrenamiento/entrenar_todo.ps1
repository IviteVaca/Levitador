# Compila y ejecuta todo el entrenamiento (necesita g++ y Python con matplotlib y pandas).
#   powershell -ExecutionPolicy Bypass -File entrenamiento\entrenar_todo.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force apoyo\bin, resultados\entrenamiento | Out-Null
$fuentes = Get-ChildItem -Recurse -Filter *.cpp firmware\levitador\src\modos | ForEach-Object FullName

# Cada programa se compila justo antes de usarse, para que incluya los pesos recien generados.
$programas = "entrenamiento\supervisado\Red_Neuronal_Tangente_Hiperbolica\entrenar_tanh",
             "entrenamiento\supervisado\Red_Neuronal_Sigmoide\entrenar_sigmoide",
             "entrenamiento\supervisado\Red_Neuronal_ReLU\entrenar_relu",
             "entrenamiento\no_supervisado\kmeans\entrenar_kmeans",
             "entrenamiento\refuerzo\PPO\entrenar_ppo",
             "entrenamiento\refuerzo\hibrido_atencion\entrenar_atencion",
             "entrenamiento\refuerzo\hibrido_atencion\mapa_atencion",
             "apoyo\evaluar\evaluar"
foreach ($p in $programas) {
    Write-Host "== $p =="
    $exe = "apoyo\bin\$(Split-Path $p -Leaf).exe"
    g++ -std=c++17 -O3 -march=native -ffast-math -static "$p.cpp" $fuentes -o $exe
    if ($LASTEXITCODE -ne 0) { throw "fallo la compilacion de $p" }
    & $exe
    if ($LASTEXITCODE -ne 0) { throw "fallo $p" }
}
python apoyo\graficar.py
