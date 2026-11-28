# Guía para levantar el proyecto en otro computador

Proyecto: Gemelo digital de una plataforma de pagos para detectar y anticipar incidentes
Repositorio: https://github.com/afyepesc-tech/gemelo-digital

Esta guía es para Windows 10/11 con PowerShell. Los comandos se ejecutan en orden.

## 1. Requisitos de software

| Programa | Versión | Para qué | Instalación |
|---|---|---|---|
| Python | 3.13 (o 3.11 o más reciente) | Todo el proyecto | python.org, marcando **Add python.exe to PATH** |
| Git | 2.40 o más reciente | Descargar el repositorio | `winget install --id Git.Git -e --source winget` |
| MongoDB Community Server | 8 o más reciente (se usó la 9.0.4) | Base de datos del simulador | `winget install --id MongoDB.Server -e --source winget` |
| MongoDB Compass | Cualquiera | Ver la base de datos (opcional) | `winget install --id MongoDB.Compass.Full -e --source winget` |
| Java (OpenJDK) | 17 | PySpark (solo hito 6) | `winget install --id Microsoft.OpenJDK.17 -e --source winget` |
| Visual Studio Code | Cualquiera | Abrir los notebooks | code.visualstudio.com, con las extensiones **Python** y **Jupyter** de Microsoft |

**Equipo recomendado:** 8 GB de RAM como mínimo (16 GB o más para la prueba de escalabilidad con ×50) y unos 3 GB libres en disco.

Después de instalar Git, Python o Java, **cierra PowerShell y ábrelo de nuevo** para que reconozca los comandos.

## 2. Descargar el proyecto

```powershell
mkdir C:\proyectos
git clone https://github.com/afyepesc-tech/gemelo-digital.git C:\proyectos\gemelo-digital
cd C:\proyectos\gemelo-digital
```

El repositorio es privado: la cuenta de GitHub tiene que haber aceptado la invitación de colaborador. Si pide usuario y contraseña, la contraseña es un **token** (GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic), con permiso `repo`).

## 3. Entorno de Python

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned      # solo la primera vez en ese PC
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m ipykernel install --user --name gemelo-digital --display-name "Python (gemelo-digital)"
```

Comprobación:
```powershell
python -c "import simpy, pandas, sklearn, xgboost, mlxtend, statsmodels, pymongo, pyspark; print('Todo OK')"
```

## 4. Configuración (archivo `.env`)

El archivo `.env` no se sube a GitHub porque es de configuración local. Créalo a partir del ejemplo:

```powershell
"MONGO_URI=mongodb://localhost:27017`nMONGO_DB=gemelo_digital" | Set-Content -Encoding ascii .env
```

Usa `-Encoding ascii`: con `utf8`, Windows PowerShell 5.1 agrega un carácter invisible (BOM) y Python no encuentra la primera variable.

## 5. Java para PySpark (solo hito 6)

```powershell
$jdk = (Get-ChildItem "C:\Program Files\Microsoft" -Directory -Filter "jdk-17*" | Select-Object -First 1).FullName; [Environment]::SetEnvironmentVariable("JAVA_HOME", $jdk, "User"); $env:JAVA_HOME = $jdk
python -m scripts.prueba_spark
```

Debe terminar con "PySpark funciona correctamente". Los avisos de `winutils.exe` y `NativeCodeLoader` son normales en Windows.

## 6. Reconstruir los datos y los modelos

**Qué viene en el repositorio y qué no:**

| Viene en GitHub | No viene (se regenera) |
|---|---|
| Código del simulador, del lakehouse y de los modelos | Base de datos MongoDB (viene su **respaldo**) |
| Notebooks con sus salidas | Dataset NAB (se descarga) |
| Documentos y evidencias (`docs/`) | Capas bronce, plata y oro del lakehouse |
| Respaldo de MongoDB (`datos/respaldo_mongo/`, 8 MB) | Modelos entrenados (`*.joblib`) |
| Resultados de los modelos (`modelos/resultados/*.json`) | Archivos CSV de `datos/` |

**Opción A: automática (recomendada).** Un solo script hace todo, en unos 30 a 45 minutos:
```powershell
.\scripts\reconstruir.ps1
```

**Opción B: paso a paso.**

```powershell
# 6.1 Base de datos: restaurar el respaldo (2 min) en lugar de volver a simular (10 min)
python -m scripts.respaldo_mongo restaurar
#    alternativa: python -m simulador.generar_escenarios --escenarios 120 --reiniciar

# 6.2 Dataset real NAB
git clone --depth 1 https://github.com/numenta/NAB.git datos\NAB

# 6.3 Lakehouse (bronce, plata y oro)
python -m lakehouse.pipeline_elt

# 6.4 Partición y variables temporales
python -m modelos.preparacion
python -m modelos.variables_temporales

# 6.5 Notebooks de modelos, en este orden (cada uno usa lo que guardó el anterior)
$nbs = "03_modelos_regresion","04_modelos_arboles","05_evaluacion_prueba","06_anomalias","07_pca_clustering",
       "08_reglas_asociacion","09_anticipacion","10_series_tiempo","11_logs_nlp","12_escalabilidad"
foreach ($n in $nbs) { jupyter nbconvert --to notebook --execute --inplace "analisis\$n.ipynb" --ExecutePreprocessor.timeout=1800 }
```

Los notebooks `01_eda_telemetria` y `02_eda_dataset_real` son de exploración: no generan nada que usen los demás, así que se pueden ejecutar cuando se quiera.

Como el simulador y los modelos usan **semillas fijas**, los datos y los resultados salen iguales a los del computador original. Puede haber diferencias menores en los modelos de árboles por versiones de librerías.

## 7. Uso diario

**Iniciar:**
```powershell
cd C:\proyectos\gemelo-digital; .\.venv\Scripts\Activate.ps1; if ((Get-Service MongoDB).Status -ne "Running") { Start-Process powershell -Verb RunAs -Wait -ArgumentList "-Command Start-Service MongoDB" }; git pull; code .
```

**Apagar:**
```powershell
Stop-Process -Name Code -ErrorAction SilentlyContinue; Start-Process powershell -Verb RunAs -Wait -ArgumentList "-Command Stop-Service MongoDB"; deactivate
```

En VS Code, al abrir un notebook, el kernel debe ser **.venv** o **Python (gemelo-digital)**. Si aparece el Python de `WindowsApps`, cámbialo con **Select Kernel → Python Environments**.

## 8. Problemas frecuentes

| Problema | Solución |
|---|---|
| `git`, `python` o `java` "no se reconoce" | Cerrar y abrir PowerShell después de instalar. Revisar que Python se instaló con "Add to PATH". |
| `Activate.ps1` no se puede ejecutar | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `ModuleNotFoundError` en un notebook | El kernel no es el del `.venv`: cambiarlo en VS Code. |
| `ServerSelectionTimeoutError` (MongoDB) | MongoDB está apagado: `Start-Service MongoDB` como administrador. |
| `Repository not found` al clonar o hacer push | Credenciales de otra cuenta: `cmdkey /delete:git:https://github.com` y volver a intentar con el token. |
| `FileNotFoundError` de un `.parquet` o `.joblib` | Falta ejecutar un paso anterior de la sección 6, en el orden indicado. |
| Spark tarda mucho en arrancar la primera vez | Es normal (de 30 a 60 s). Los avisos de `winutils.exe` no son errores. |
| Aviso "PySpark does not yet fully support pandas >= 3.0" | Es solo una advertencia; no afecta al proyecto. |
