# Primer inicio de Mi Tienda Inteligente en un equipo nuevo (despues de clonar el repositorio).
# Deja listo lo necesario para entrar al portal:
#   1. el entorno de Python (.venv) con las librerias,
#   2. el archivo .env con la clave de la API (JWT_SECRETO),
#   3. MongoDB encendido,
#   4. y, si se pide, los datos y modelos (reconstruir.ps1) y la API encendida.
# El usuario NO se crea aqui: al abrir el portal por primera vez aparece un formulario para crear el primer
# administrador (solo mientras la base no tenga usuarios). Tambien se puede crear por consola con
#     python -m scripts.crear_usuario <usuario> admin "Nombre"
#
# Uso (desde la raiz del proyecto):
#     powershell -ExecutionPolicy Bypass -File scripts\primer_inicio.ps1                  # solo lo basico
#     powershell -ExecutionPolicy Bypass -File scripts\primer_inicio.ps1 -Reconstruir     # ademas datos y modelos (45-60 min)
#     powershell -ExecutionPolicy Bypass -File scripts\primer_inicio.ps1 -Abrir           # al final enciende la API y abre el portal
param([switch]$Reconstruir, [switch]$Abrir)
$ErrorActionPreference = "Stop"
function Paso($texto) { Write-Host "`n==> $texto" -ForegroundColor Cyan }
function Revisar($que) { if ($LASTEXITCODE -ne 0) { throw "Fallo en: $que (codigo $LASTEXITCODE). Revisa el mensaje de arriba." } }

if (-not (Test-Path requirements.txt)) { throw "Ejecuta este script desde la carpeta del proyecto (donde esta requirements.txt)." }

Paso "1/4 Entorno de Python"
if (-not (Test-Path .venv\Scripts\python.exe)) {
    python --version; Revisar "Python (instalalo desde python.org marcando 'Add python.exe to PATH')"
    python -m venv .venv; Revisar "crear .venv"
    & .\.venv\Scripts\python.exe -m pip install --upgrade pip; Revisar "actualizar pip"
    & .\.venv\Scripts\python.exe -m pip install -r requirements.txt; Revisar "instalar librerias"
} else { Write-Host ".venv ya existe" }
& .\.venv\Scripts\python.exe -c "import fastapi, argon2, jwt, pymongo, pandas, sklearn, xgboost; print('Librerias OK')"; Revisar "librerias (pip install -r requirements.txt)"

Paso "2/4 Archivo .env y clave de la API"
if (-not (Test-Path .env)) {
    "MONGO_URI=mongodb://localhost:27017`nMONGO_DB=gemelo_digital" | Set-Content -Encoding ascii .env
    Write-Host "Se creo .env con la configuracion local"
} else { Write-Host ".env ya existe" }
& .\.venv\Scripts\python.exe -m scripts.configurar_api; Revisar "clave JWT"

Paso "3/4 MongoDB"
$svc = Get-Service MongoDB -ErrorAction SilentlyContinue
if (-not $svc) { throw "No esta instalado MongoDB. Instala con: winget install --id MongoDB.Server -e --source winget" }
if ($svc.Status -ne "Running") { Start-Process powershell -Verb RunAs -Wait -ArgumentList "-Command Start-Service MongoDB" }
& .\.venv\Scripts\python.exe -c "from pymongo import MongoClient; MongoClient(serverSelectionTimeoutMS=3000).server_info(); print('MongoDB OK')"; Revisar "conexion a MongoDB"
& .\.venv\Scripts\python.exe -c "from pymongo import MongoClient; n=MongoClient()['gemelo_digital']['usuarios'].count_documents({}); print(f'Usuarios en la base: {n}' + (' -> al abrir el portal se pedira crear el primero' if n == 0 else ''))"

Paso "4/4 Datos y modelos"
$faltan = -not (Test-Path datos\lake\oro\telemetria_minuto.parquet) -or -not (Test-Path modelos\artefactos\modelo_recomendador.joblib)
if ($Reconstruir) {
    & .\scripts\reconstruir.ps1; Revisar "reconstruir"
} elseif ($faltan) {
    Write-Host "Faltan los datos y los modelos (no vienen en GitHub). Sin ellos la API no arranca." -ForegroundColor Yellow
    Write-Host "Ejecuta:  powershell -ExecutionPolicy Bypass -File scripts\primer_inicio.ps1 -Reconstruir   (45-60 min)" -ForegroundColor Yellow
} else { Write-Host "Datos y modelos OK" }

if ($Abrir -and -not $faltan) {
    Paso "Encendiendo la API (Ctrl + C para apagarla)"
    Start-Job { Start-Sleep 15; Start-Process "http://127.0.0.1:8000/tablero/" } | Out-Null
    & .\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
} else {
    Write-Host "`nListo. Para entrar al portal:" -ForegroundColor Green
    Write-Host "   .\.venv\Scripts\Activate.ps1" -ForegroundColor Green
    Write-Host "   uvicorn api.main:app --host 127.0.0.1 --port 8000" -ForegroundColor Green
    Write-Host "   y abre http://127.0.0.1:8000/tablero/ (no con Live Server). La primera vez te pedira crear tu usuario." -ForegroundColor Green
}
