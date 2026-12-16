# Guía para levantar el proyecto en otro computador

Proyecto: Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios
Repositorio: https://github.com/afyepesc-tech/gemelo-digital

Esta guía es para Windows 10/11 con PowerShell. Los comandos se ejecutan en orden. Al final queda funcionando el **portal** (http://127.0.0.1:8000/tablero/) con sus tres módulos:

| Módulo | Qué muestra |
|---|---|
| **Monitoreo** | Incidentes de la plataforma de pagos simulada: detección, anticipación, alertas y runbook |
| **Ventas** | 45 tiendas (dataset de Kaggle): pronóstico de la semana siguiente con XGBoost y con un árbol de decisión, semanas anormales, segmentos y ABC-XYZ |
| **Mi negocio** | La Tienda La Esquina (simulada) **sin subir nada**: pronóstico de 14 días, efecto del calendario colombiano y proyección a 3 y 6 meses. También se puede subir el CSV de un negocio propio |

### Camino corto (recomendado)

Con Python, Git y MongoDB instalados (sección 1) y el repositorio descargado (sección 2):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\primer_inicio.ps1 -Reconstruir -Abrir
```

El script crea el entorno de Python, el `.env` con la clave de la API, enciende MongoDB, reconstruye los datos y los modelos (45-60 minutos) y abre el portal. **La primera vez, el portal muestra un formulario para crear tu usuario** (será el administrador). No hace falta ningún usuario ni contraseña del equipo original. El resto de la guía explica cada paso por si algo falla.

## 1. Requisitos de software

| Programa | Versión | Para qué | Instalación |
|---|---|---|---|
| Python | 3.13 (o 3.11 o más reciente) | Todo el proyecto | python.org, marcando **Add python.exe to PATH** |
| Git | 2.40 o más reciente | Descargar el repositorio y los datos | `winget install --id Git.Git -e --source winget` |
| MongoDB Community Server | 8 o más reciente (se usó la 9.0.4) | Base de datos del simulador, usuarios y auditoría de la API | `winget install --id MongoDB.Server -e --source winget` |
| MongoDB Compass | Cualquiera | Ver la base de datos (opcional) | `winget install --id MongoDB.Compass.Full -e --source winget` |
| Java (OpenJDK) | 17 | PySpark (solo el notebook de escalabilidad) | `winget install --id Microsoft.OpenJDK.17 -e --source winget` |
| Visual Studio Code | Cualquiera | Abrir los notebooks | code.visualstudio.com, con las extensiones **Python** y **Jupyter** de Microsoft |
| Microsoft Word | Opcional | Solo para regenerar el PDF del informe final | — |

**Equipo recomendado:** 8 GB de RAM como mínimo (16 GB o más para la prueba de escalabilidad con ×50), unos 4 GB libres en disco y conexión a internet (para bajar los datos y para que el portal cargue Chart.js).

Después de instalar Git, Python o Java, **cierra PowerShell y ábrelo de nuevo** para que reconozca los comandos.

## 2. Descargar el proyecto

```powershell
mkdir C:\proyectos
```
```powershell
git clone https://github.com/afyepesc-tech/gemelo-digital.git C:\proyectos\gemelo-digital
```
```powershell
cd C:\proyectos\gemelo-digital
```

El repositorio es privado: la cuenta de GitHub tiene que haber aceptado la invitación de colaborador. Si pide usuario y contraseña, la contraseña es un **token** (GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic), con permiso `repo`).

## 3. Entorno de Python

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```
```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1; python -m pip install --upgrade pip; pip install -r requirements.txt
```
```powershell
python -m ipykernel install --user --name gemelo-digital --display-name "Python (gemelo-digital)"
```

El primer comando solo hace falta la primera vez en ese computador. Para comprobar que quedó todo:

```powershell
python -c "import simpy, pandas, sklearn, xgboost, mlxtend, statsmodels, pymongo, pyspark, fastapi, argon2, jwt; print('Todo OK')"
```

## 4. Configuración (archivo `.env`) y credenciales

El archivo `.env` no se sube a GitHub porque es configuración local y tiene la clave de la API. Se crea así:

```powershell
"MONGO_URI=mongodb://localhost:27017`nMONGO_DB=gemelo_digital" | Set-Content -Encoding ascii .env
```

Usa `-Encoding ascii`: con `utf8`, Windows PowerShell 5.1 agrega un carácter invisible (BOM) y Python no encuentra la primera variable.

**Credenciales que usa el proyecto.** No hay ninguna API externa con clave. Todo es local:

| Qué | Dónde | Cómo se crea |
|---|---|---|
| MongoDB | `mongodb://localhost:27017`, base `gemelo_digital`, sin usuario ni contraseña (solo escucha en el propio equipo) | Al instalar MongoDB |
| Clave que firma los tokens de la API (`JWT_SECRETO`) | En el `.env`; nunca se sube a GitHub | `python -m scripts.configurar_api` (sección 7) |
| Usuario del portal | Colección `usuarios` de MongoDB; la contraseña se guarda solo como hash argon2 | **En el propio portal la primera vez** (formulario de primer inicio), o con `python -m scripts.crear_usuario` (sección 7) |

Cada persona crea su propio usuario y su propia contraseña en su equipo: no hay contraseñas compartidas en el repositorio, y un usuario creado en otro computador **no** viaja con el proyecto (la base de datos es local).

## 5. Java para PySpark (solo el notebook 12)

```powershell
$jdk = (Get-ChildItem "C:\Program Files\Microsoft" -Directory -Filter "jdk-17*" | Select-Object -First 1).FullName; [Environment]::SetEnvironmentVariable("JAVA_HOME", $jdk, "User"); $env:JAVA_HOME = $jdk
```
```powershell
python -m scripts.prueba_spark
```

Debe terminar con "PySpark funciona correctamente". Los avisos de `winutils.exe` y `NativeCodeLoader` son normales en Windows. Si no se va a usar Spark, se puede saltar esta sección y reconstruir con `-SinSpark`.

## 6. Reconstruir los datos y los modelos

**Qué viene en el repositorio y qué no:**

| Viene en GitHub | No viene (se regenera) |
|---|---|
| Código del simulador, del lakehouse, de los modelos, de Ventas, de la API y del portal | Base de datos MongoDB (viene su **respaldo**) |
| Notebooks con sus salidas | Dataset NAB y dataset de Ventas (se descargan) |
| Documentos, evidencias, informe final y presentaciones (`docs/`) | Capas bronce, plata y oro del lakehouse |
| Respaldo de MongoDB (`datos/respaldo_mongo/`, 8 MB) | Modelos entrenados (`*.joblib`) |
| Resultados (`modelos/resultados/*.json`, `ventas/resultados/*.json`) y registro de modelos | Archivos CSV de `datos/` |
| **Archivo de la Tienda La Esquina** (`docs/ejemplos/tienda_la_esquina_simulada.csv`) | El `.env` |

**Opción A: automática (recomendada).** Un solo script hace todo, en unos 45 a 60 minutos:

```powershell
.\scripts\reconstruir.ps1
```

Sin Java: `.\scripts\reconstruir.ps1 -SinSpark`.

**Opción B: paso a paso.** Son los mismos pasos del script, por si alguno falla y se quiere repetir solo ese:

| Paso | Comando | Tiempo |
|---|---|---|
| 6.1 Base de datos (restaurar el respaldo en vez de volver a simular) | `python -m scripts.respaldo_mongo restaurar --reiniciar` | 2 min |
| 6.2 Dataset real NAB | `git clone --depth 1 https://github.com/numenta/NAB.git datos\NAB` | 1 min |
| 6.3 Lakehouse del Monitoreo | `python -m lakehouse.pipeline_elt` | 1 min |
| 6.4 Partición y variables temporales | `python -m modelos.preparacion` y luego `python -m modelos.variables_temporales` | 1 min |
| 6.5 Notebooks del Monitoreo, en orden: 03, 04, 05, 06, 07, 08, 09, 10, 11, 12 y 13 | `jupyter nbconvert --to notebook --execute --inplace analisis\NN_nombre.ipynb --ExecutePreprocessor.timeout=1800` | 20-30 min |
| 6.6 Datos de Ventas (repositorio del curso) | ver abajo | 1 min |
| 6.7 Lakehouse de Ventas | `python -m ventas.etl` | 1 min |
| 6.8 Notebooks de Ventas: 14 (pronóstico), 15 (anomalías y segmentos) y 16 (árbol de decisión) | igual que 6.5 | 10-15 min |
| 6.9 Registro de modelos y deriva | `python -m modelos.registro registrar --nota "Equipo nuevo"`, `python -m modelos.registro verificar` y `python -m modelos.deriva` | 2 min |

Para el paso 6.6 (datos de Ventas):

```powershell
git clone --depth 1 https://github.com/maxiarmesto/retail_data_analytics.git datos\ventas\repo_curso; New-Item -ItemType Directory -Force datos\ventas\retail_kaggle | Out-Null; Get-ChildItem datos\ventas\repo_curso -Recurse -Filter *.csv | Copy-Item -Destination datos\ventas\retail_kaggle
```

Debe dejar `sales.csv`, `features.csv`, `stores.csv` y `users.csv` en `datos\ventas\retail_kaggle`. Es el dataset "Retail Data Analytics" de Kaggle (licencia CC0 en Kaggle; ver `docs/ficha_modelo_ventas.md`, sección 9): se usa solo con fines académicos y no se redistribuye.

Los notebooks `01_eda_telemetria` y `02_eda_dataset_real` son de exploración: no generan nada que usen los demás.

Como el simulador y los modelos usan **semillas fijas**, los datos y los resultados salen iguales a los del computador original. Puede haber diferencias menores en los modelos de árboles por versiones de librerías.

## 7. Levantar la API y el portal

Solo la primera vez, crear la clave de la API (si se usó `primer_inicio.ps1`, ya está hecho):

```powershell
python -m scripts.configurar_api
```

`configurar_api` agrega al `.env` una clave `JWT_SECRETO` aleatoria. No cambia la que ya exista.

**El primer usuario se crea en el portal.** Si la base de datos no tiene ningún usuario y el portal se abre desde el mismo equipo, en lugar del inicio de sesión aparece *"Bienvenido: cree su usuario"*. Ese usuario queda como administrador y la pantalla no vuelve a aparecer. La contraseña debe tener mínimo 12 caracteres y al menos 3 de estos tipos: minúsculas, mayúsculas, números y símbolos. El usuario no distingue mayúsculas.

Si se prefiere la consola (o para crear más usuarios):

```powershell
python -m scripts.crear_usuario admin1 admin "Nombre Apellido"
```

Pide la contraseña dos veces sin mostrarla. Los roles son `admin`, `operador` y `analista`.

Cada vez que se quiera usar el portal:

```powershell
uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Tarda unos 12 segundos en cargar los modelos. Después se abre **http://127.0.0.1:8000/tablero/** y se inicia sesión con el usuario creado. La documentación de la API queda en http://127.0.0.1:8000/docs. Para apagarla: `Ctrl + C` en esa ventana.

**Probar Mi negocio sin archivos:** al entrar al módulo *Mi negocio* se muestra sola la **Tienda La Esquina**, una tienda de barrio simulada con 10 categorías y casi 3 años de ventas: pronóstico de 14 días, efecto de la quincena, la prima y los festivos, y la proyección a 3 y 6 meses. La primera vez tarda unos 10 segundos. Para ver un negocio real se sube su CSV (fecha, categoría y ventas; hay una plantilla en el mismo módulo). Lo que tiene escondido la simulación está en `docs/ejemplos/LEEME.md`.

**Comprobar que todo funciona:**

```powershell
python -m pytest tests -v
```

Son 141 pruebas de funcionalidad y seguridad (no tocan MongoDB). Si faltan los modelos o los datos, las que los necesitan se saltan solas.

## 8. Uso diario

**Iniciar:**
```powershell
cd C:\proyectos\gemelo-digital; .\.venv\Scripts\Activate.ps1; if ((Get-Service MongoDB).Status -ne "Running") { Start-Process powershell -Verb RunAs -Wait -ArgumentList "-Command Start-Service MongoDB" }; git pull; code .
```

**Apagar:**
```powershell
Stop-Process -Name Code -ErrorAction SilentlyContinue; Start-Process powershell -Verb RunAs -Wait -ArgumentList "-Command Stop-Service MongoDB"; deactivate
```

En VS Code, al abrir un notebook, el kernel debe ser **.venv** o **Python (gemelo-digital)**. Si aparece el Python de `WindowsApps`, cámbialo con **Select Kernel → Python Environments**.

## 9. Problemas frecuentes

| Problema | Solución |
|---|---|
| `git`, `python` o `java` "no se reconoce" | Cerrar y abrir PowerShell después de instalar. Revisar que Python se instaló con "Add to PATH". |
| `Activate.ps1` no se puede ejecutar | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `ModuleNotFoundError` en un notebook | El kernel no es el del `.venv`: cambiarlo en VS Code. |
| `ServerSelectionTimeoutError` (MongoDB) | MongoDB está apagado: `Start-Service MongoDB` como administrador. |
| `Repository not found` al clonar o hacer push | Credenciales de otra cuenta: `cmdkey /delete:git:https://github.com` y volver a intentar con el token. |
| `FileNotFoundError` de un `.parquet` o `.joblib` | Falta ejecutar un paso anterior de la sección 6, en el orden indicado. |
| La API no arranca: `Falta JWT_SECRETO en el .env` | `python -m scripts.configurar_api` |
| La API no arranca: `ModeloNoConfiable` | Un `.joblib` no coincide con el registro (por ejemplo, se reentrenó): `python -m modelos.registro registrar` y luego `verificar`. |
| El portal dice "Faltan las tablas de ventas" | Faltan los pasos 6.6 a 6.8. |
| No puedo entrar al portal (429) | 5 intentos fallidos en 5 minutos: esperar 5 minutos. |
| "Usuario o contraseña incorrectos" en un equipo recién instalado | Los usuarios son de cada equipo: el de otro computador no existe aquí. Si la base no tiene usuarios, el portal muestra el formulario para crear el primero; si ya se creó uno y se olvidó la contraseña, crear otro con `python -m scripts.crear_usuario`. |
| El portal pide iniciar sesión y no deja entrar con Live Server (puerto 5500) | El portal solo funciona servido por la API: http://127.0.0.1:8000/tablero/ |
| Mi negocio rechaza un archivo de Excel | Guardarlo como CSV: Archivo › Guardar como › CSV (delimitado por comas). |
| Los gráficos del portal no aparecen | Sin internet no carga Chart.js (cdnjs). La API sigue funcionando en `/docs`. |
| Spark tarda mucho en arrancar la primera vez | Es normal (de 30 a 60 s). Los avisos de `winutils.exe` no son errores. |
| Aviso "PySpark does not yet fully support pandas >= 3.0" | Es solo una advertencia; no afecta al proyecto. |
| Las tildes salen dañadas al editar un `.py` con PowerShell | `Get-Content` sin `-Encoding UTF8` lee el archivo como ANSI. Editar con VS Code o usar `-Encoding UTF8`. |
