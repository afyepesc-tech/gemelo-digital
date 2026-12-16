# Reconstruye datos y modelos del proyecto despues de clonar el repositorio (Monitoreo y Ventas).
# Uso (desde la raiz del proyecto, con el entorno virtual creado y las librerias instaladas):
#     .\scripts\reconstruir.ps1
#     .\scripts\reconstruir.ps1 -SinSpark       # omite el notebook de escalabilidad (no necesita Java)
#     .\scripts\reconstruir.ps1 -SinVentas      # solo el Monitoreo (no descarga el dataset de Ventas)
param([switch]$SinSpark, [switch]$SinVentas)
$ErrorActionPreference = "Stop"

function Paso($texto) { Write-Host "`n==> $texto" -ForegroundColor Cyan }
function Revisar($que) { if ($LASTEXITCODE -ne 0) { throw "Fallo en: $que (codigo $LASTEXITCODE). Revisa el mensaje de arriba." } }
function Notebook($n) {
    Write-Host "   - $n"
    jupyter nbconvert --to notebook --execute --inplace "analisis\$n.ipynb" --ExecutePreprocessor.timeout=1800 --log-level=WARN; Revisar "notebook $n"
}
$inicio = Get-Date

if (-not $env:VIRTUAL_ENV) { & .\.venv\Scripts\Activate.ps1 }

Paso "Comprobando librerias"
python -c "import simpy, pandas, sklearn, xgboost, mlxtend, statsmodels, pymongo, fastapi, argon2, jwt; print('Librerias OK')"; Revisar "librerias (ejecuta pip install -r requirements.txt)"

Paso "Comprobando el archivo .env"
if (-not (Test-Path .env)) {
    "MONGO_URI=mongodb://localhost:27017`nMONGO_DB=gemelo_digital" | Set-Content -Encoding ascii .env
    Write-Host "Se creo .env con la configuracion local por defecto"
} else { Write-Host ".env OK" }
python -m scripts.configurar_api; Revisar "clave JWT de la API"

Paso "Comprobando MongoDB"
if ((Get-Service MongoDB -ErrorAction SilentlyContinue).Status -ne "Running") {
    Start-Process powershell -Verb RunAs -Wait -ArgumentList "-Command Start-Service MongoDB"
}
python -c "from pymongo import MongoClient; MongoClient(serverSelectionTimeoutMS=3000).server_info(); print('MongoDB OK')"; Revisar "conexion a MongoDB"

Paso "1/9 Restaurando la base de datos desde el respaldo"
python -m scripts.respaldo_mongo restaurar --reiniciar; Revisar "restaurar MongoDB"

Paso "2/9 Descargando el dataset real NAB"
if (-not (Test-Path datos\NAB)) { git clone --depth 1 https://github.com/numenta/NAB.git datos\NAB; Revisar "descargar NAB" } else { Write-Host "Ya existe datos\NAB" }

Paso "3/9 Pipeline ELT del lakehouse (Monitoreo)"
python -m lakehouse.pipeline_elt; Revisar "pipeline ELT"

Paso "4/9 Particion y variables temporales"
python -m modelos.preparacion; Revisar "particion"
python -m modelos.variables_temporales; Revisar "variables temporales"

Paso "5/9 Notebooks del Monitoreo (en orden)"
$nbs = "03_modelos_regresion","04_modelos_arboles","05_evaluacion_prueba","06_anomalias","07_pca_clustering",
       "08_reglas_asociacion","09_anticipacion","10_series_tiempo","11_logs_nlp"
if (-not $SinSpark) { $nbs += "12_escalabilidad" }
$nbs += "13_recomendador"
foreach ($n in $nbs) { Notebook $n }

if (-not $SinVentas) {
    Paso "6/9 Descargando el dataset de Ventas (repositorio del curso)"
    $destino = "datos\ventas\retail_kaggle"
    if (-not (Test-Path "$destino\sales.csv")) {
        if (-not (Test-Path datos\ventas\repo_curso)) {
            git clone --depth 1 https://github.com/maxiarmesto/retail_data_analytics.git datos\ventas\repo_curso; Revisar "descargar el dataset de Ventas"
        }
        New-Item -ItemType Directory -Force $destino | Out-Null
        Get-ChildItem datos\ventas\repo_curso -Recurse -Filter *.csv | Copy-Item -Destination $destino
    }
    foreach ($f in "sales","features","stores","users") { if (-not (Test-Path "$destino\$f.csv")) { throw "Falta $destino\$f.csv" } }
    Write-Host "Dataset de Ventas OK"

    Paso "7/9 Lakehouse de Ventas y notebooks 14 a 16 (pronostico, anomalias y segmentos, arbol de decision)"
    python -m ventas.etl; Revisar "ELT de Ventas"
    foreach ($n in "14_ventas_pronostico","15_ventas_anomalias_segmentacion","16_ventas_arbol") { Notebook $n }
    if (-not (Test-Path docs\ejemplos\tienda_la_esquina_simulada.csv)) { python -m ventas.ejemplo_tienda_esquina; Revisar "Tienda La Esquina" }
} else { Write-Host "`n(Se omite Ventas)" }

Paso "8/9 Registro de modelos y deriva de datos (MLOps)"
# Registra las huellas de los modelos recien entrenados: la API solo carga modelos registrados
python -m modelos.registro registrar --nota "Reconstruccion en un equipo nuevo"; Revisar "registro de modelos"
python -m modelos.registro verificar; Revisar "verificacion del registro"
python -m modelos.deriva; Revisar "deriva de datos"

Paso "9/9 Listo"
$min = [math]::Round(((Get-Date) - $inicio).TotalMinutes, 1)
Write-Host "Proyecto reconstruido en $min minutos." -ForegroundColor Green
Write-Host "Falta solo crear tu usuario del portal:  python -m scripts.crear_usuario admin1 admin `"Nombre Apellido`"" -ForegroundColor Green
Write-Host "Y levantar la API:  uvicorn api.main:app --host 127.0.0.1 --port 8000  ->  http://127.0.0.1:8000/tablero/" -ForegroundColor Green
