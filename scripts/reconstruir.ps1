# Reconstruye datos y modelos del proyecto despues de clonar el repositorio.
# Uso (desde la raiz del proyecto, con el entorno virtual creado y las librerias instaladas):
#     .\scripts\reconstruir.ps1
#     .\scripts\reconstruir.ps1 -SinSpark       # omite el notebook de escalabilidad (no necesita Java)
param([switch]$SinSpark)
$ErrorActionPreference = "Stop"

function Paso($texto) { Write-Host "`n==> $texto" -ForegroundColor Cyan }
function Revisar($que) { if ($LASTEXITCODE -ne 0) { throw "Fallo en: $que (codigo $LASTEXITCODE). Revisa el mensaje de arriba." } }
$inicio = Get-Date

if (-not $env:VIRTUAL_ENV) { & .\.venv\Scripts\Activate.ps1 }

Paso "Comprobando librerias"
python -c "import simpy, pandas, sklearn, xgboost, mlxtend, statsmodels, pymongo; print('Librerias OK')"; Revisar "librerias (ejecuta pip install -r requirements.txt)"

Paso "Comprobando el archivo .env"
if (-not (Test-Path .env)) {
    "MONGO_URI=mongodb://localhost:27017`nMONGO_DB=gemelo_digital" | Set-Content -Encoding ascii .env
    Write-Host "Se creo .env con la configuracion local por defecto"
} else { Write-Host ".env OK" }

Paso "Comprobando MongoDB"
if ((Get-Service MongoDB -ErrorAction SilentlyContinue).Status -ne "Running") {
    Start-Process powershell -Verb RunAs -Wait -ArgumentList "-Command Start-Service MongoDB"
}
python -c "from pymongo import MongoClient; MongoClient(serverSelectionTimeoutMS=3000).server_info(); print('MongoDB OK')"; Revisar "conexion a MongoDB"

Paso "1/7 Restaurando la base de datos desde el respaldo"
python -m scripts.respaldo_mongo restaurar --reiniciar; Revisar "restaurar MongoDB"

Paso "2/7 Descargando el dataset real NAB"
if (-not (Test-Path datos\NAB)) { git clone --depth 1 https://github.com/numenta/NAB.git datos\NAB; Revisar "descargar NAB" } else { Write-Host "Ya existe datos\NAB" }

Paso "3/7 Pipeline ELT del lakehouse"
python -m lakehouse.pipeline_elt; Revisar "pipeline ELT"

Paso "4/7 Particion y variables temporales"
python -m modelos.preparacion; Revisar "particion"
python -m modelos.variables_temporales; Revisar "variables temporales"

Paso "5/7 Ejecutando los notebooks de modelos (en orden)"
$nbs = "03_modelos_regresion","04_modelos_arboles","05_evaluacion_prueba","06_anomalias","07_pca_clustering",
       "08_reglas_asociacion","09_anticipacion","10_series_tiempo","11_logs_nlp"
if (-not $SinSpark) { $nbs += "12_escalabilidad" }
$nbs += "13_recomendador"
foreach ($n in $nbs) {
    Write-Host "   - $n"
    jupyter nbconvert --to notebook --execute --inplace "analisis\$n.ipynb" --ExecutePreprocessor.timeout=1800 --log-level=WARN; Revisar "notebook $n"
}

Paso "6/7 Registro de modelos y deriva de datos (MLOps)"
# Registra las huellas de los modelos recien entrenados: la API solo carga modelos registrados
python -m modelos.registro registrar --nota "Reconstruccion en un equipo nuevo"; Revisar "registro de modelos"
python -m modelos.registro verificar; Revisar "verificacion del registro"
python -m modelos.deriva; Revisar "deriva de datos"

Paso "7/7 Listo"
$min = [math]::Round(((Get-Date) - $inicio).TotalMinutes, 1)
Write-Host "Proyecto reconstruido en $min minutos. Modelos en modelos\artefactos, resultados en modelos\resultados." -ForegroundColor Green
