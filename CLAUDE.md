# CLAUDE.md: contexto del proyecto para Claude Code

Este archivo resume una conversación larga de trabajo (noviembre de 2026) en la que se construyó el proyecto paso a paso. Léelo completo antes de continuar.

## 1. Qué es el proyecto

**Nombre (desde el 15 de diciembre de 2026): "Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios".** El módulo Monitoreo sigue siendo el **gemelo digital de una plataforma de pagos para detectar y anticipar incidentes con minería de datos**, que fue el nombre original. Es el proyecto integrador de la materia **Minería de datos** (Universidad San Mateo), con apoyo de Modelado y Simulación y de SRE + Observabilidad.

- **Equipo:** Andres Felipe Yepes Castillo (dueño del repo, usuario GitHub `afyepesc-tech`, correo afyepesc@sanmateo.edu.co) y Yurley Molina González. Hay invitaciones también a `ymolinag-wq`, `bccubillosa-arch` y `cenevaa-design`.
- **Repositorio:** https://github.com/afyepesc-tech/gemelo-digital (privado). En local está en `C:\proyectos\gemelo-digital`.
- **Pregunta:** ¿un modelo de minería de datos detecta y anticipa incidentes mejor que la alerta por umbral fijo (p95 > 800 ms o error > 2 % durante 2 minutos), medido en recall de incidentes, falsas alarmas por día y MTTD?
- **Hipótesis:**
  - **H1:** las variables temporales permiten anticipar el incidente.
  - **H2:** un detector entrenado solo con tráfico normal encuentra fallas nunca vistas.
  - **H3:** los incidentes se agrupan solos según su causa.

**Las tres hipótesis ya están confirmadas.**

## 2. Entorno (Windows 11, PowerShell 5.1)

- **Equipo:** portátil ASUS VivoBook, i5-1035G1 (8 hilos), 20 GB de RAM.
- **Software:** Python 3.13.14 en `.venv`, MongoDB Server 9.0.4 (servicio de Windows) + Compass, Java OpenJDK 17 (`JAVA_HOME` de usuario), PySpark 4.3.0 en `local[*]`, VS Code con las extensiones Python y Jupyter.
- **Kernel de Jupyter:** `.venv` o "Python (gemelo-digital)". **Nunca** el Python de WindowsApps.
- **`.env`:** `MONGO_URI=mongodb://localhost:27017` y `MONGO_DB=gemelo_digital`. Se crea con `Set-Content -Encoding ascii`; con `utf8`, PowerShell 5.1 agrega un BOM y python-dotenv falla.
- **Notebooks:** se ejecutan desde la terminal con `jupyter nbconvert --to notebook --execute --inplace analisis\NN_x.ipynb --ExecutePreprocessor.timeout=1800`. Ejecutarlos en VS Code dio problemas: no guardaba las salidas.
- **Avisos normales que no son errores:** Spark muestra `winutils.exe` y `NativeCodeLoader`; PySpark avisa que no soporta del todo pandas 3; joblib muestra un `KeyError` del resource_tracker en Windows. **Spark no debe escribir archivos** (no hay winutils): solo lee Parquet y hace `collect()`.
- **Iniciar todo:**
  ```powershell
  cd C:\proyectos\gemelo-digital; .\.venv\Scripts\Activate.ps1; if ((Get-Service MongoDB).Status -ne "Running") { Start-Process powershell -Verb RunAs -Wait -ArgumentList "-Command Start-Service MongoDB" }; git pull; code .
  ```
- **Apagar todo:**
  ```powershell
  Stop-Process -Name Code -ErrorAction SilentlyContinue; Start-Process powershell -Verb RunAs -Wait -ArgumentList "-Command Stop-Service MongoDB"; deactivate
  ```

## 3. Estructura del repositorio

| Carpeta o archivo | Contenido |
|---|---|
| `simulador/` | SimPy: `config.py` (parámetros), `plataforma.py` (modelo de colas: 2 workers API, pool BD de 3, pasarela del banco), `fallas.py` (4 tipos de falla con precursor y rampa), `agregacion.py` (ventanas de 1 min y etiquetas), `generar_escenarios.py` (120 escenarios hacia MongoDB, en paralelo), `validar.py`, `logs.py` (logs de texto), `correr_base.py`, `correr_fallas.py` |
| `lakehouse/` | `pipeline_elt.py` (bronce → plata → oro en Parquet, con manifiesto SHA-256 y reporte de calidad) y `diagrama.py` |
| `modelos/` | `preparacion.py` (partición por escenarios, semilla 42), `variables_temporales.py` (47 variables), `metricas.py` (por minuto y por evento), `datos.py` (carga), `artefactos/` (`*.joblib` ignorados por git; `particion.json` y `variables_temporales.json` sí se suben), `resultados/h*.json` |
| `analisis/` | Notebooks 01–13: EDA simulada, EDA del NAB, regresión, árboles, evaluación en prueba, anomalías, PCA y clustering, reglas de asociación, anticipación, series de tiempo, NLP de logs, escalabilidad y recomendador |
| `scripts/` | `respaldo_mongo.py` (exportar o restaurar), `prueba_spark.py`, `reconstruir.ps1` (reconstruye todo en un PC nuevo) |
| `datos/` | `respaldo_mongo/` (8 MB, sí se sube). `NAB/`, `lake/bronce|plata|oro/` y `*.csv` están en `.gitignore` |
| `docs/` | Documentos de cada hito (00 a 08), `evidencias/` (PNG), `presentaciones/Corte1_gemelo_digital.pptx`, `Guia_levantar_proyecto.docx` |
| `api/` | API FastAPI del hito 7 (ver `api/README.md`) |
| `tablero/` | Tablero HTML del hito 7 (lo sirve la API en `/tablero/`) |
| `tests/` | Pruebas de la API con pytest |
| `INSTALACION.md` | Guía completa para levantar el proyecto en otro PC |

**MongoDB `gemelo_digital`:**

| Colección | Documentos |
|---|---|
| `escenarios` | 120 |
| `telemetry` | 172.800 (índice único `id_simulacion + minuto`) |
| `fallas` | 289 |
| `request_logs` | 223.538 (un escenario de muestra) |
| `logs_aplicacion` | 107.902 (índice de texto) |
| `prueba` | 1 (la prueba de conexión del inicio) |

## 4. Plan en 8 hitos y estado (avance total: 100 %)

| Hito | Peso | Estado |
|---|---|---|
| 1. Equipos y dataset | 15 % | ✔ |
| 2. Lakehouse, ELT, datos limpios y EDA | 12 % | ✔ |
| 3. Primer modelo (regresión regularizada, árboles, RF, XGBoost) | 15 % | ✔ |
| 4. Anomalías, PCA, clustering, reglas y presentación del Corte 1 | 13 % | ✔ |
| 5. Variables temporales, series de tiempo y NLP | 13 % | ✔ |
| 6. Escalabilidad (PySpark) y recomendador | 10 % | ✔ (documento `docs/08_escalabilidad.md`) |
| 7. FastAPI segura, tablero, MLOps, ética y gobernanza | 15 % | ✔ (7.1 API, 7.2 tablero, 7.3 MLOps, 7.4 ficha/ética, 7.5 pruebas/runbook/postmortem; 3 % cada una). Documento integrador `docs/09_api_tablero_mlops_gobernanza.md` |
| 8. Informe final y sustentación | 7 % | 8.1 informe ✔ (4 %, diseño sobrio, sin plantilla todavía); 8.2 presentación y guion de la demostración ✔ (3 %) |

**Pendiente inmediato:**
1. ~~Commit de `INSTALACION.md`, `README.md`, `requirements.txt`, `scripts/reconstruir.ps1` y `docs/Guia_levantar_proyecto.docx`~~ ✔ ya están en git.
2. ~~Paso 6.3, recomendador~~ ✔ hecho: `modelos/runbook.py`, `modelos/recomendador.py`, `analisis/13_recomendador.ipynb`, `h6_recomendador.json`, `modelo_recomendador.joblib`, figuras H6_02 a H6_04.
3. ~~Documento del hito 6~~ ✔ `docs/08_escalabilidad.md` (78 %).
4. **Hito 7:**
   - ~~API FastAPI~~ ✔ 7.1: `api/` (aplicacion.py, main.py, seguridad.py, esquemas.py, almacen.py, servicio_modelos.py, README.md), `tests/test_api.py` (20 pruebas), `scripts/configurar_api.py`, `scripts/crear_usuario.py`. Roles admin/operador/analista. Usuarios y auditoría en MongoDB (`usuarios`, `auditoria`). Se ejecuta con `uvicorn api.main:app --host 127.0.0.1 --port 8000`. Necesita `JWT_SECRETO` en `.env`.
   - ~~Tablero~~ ✔ 7.2: `tablero/` (index.html, estilos.css, app.js; Chart.js 4.4.1 de cdnjs, CSP estricta), servido por la API en `/tablero/`; datos en `api/tablero_datos.py` (`/datos/escenarios`). Evidencias H7_01 a H7_03 (capturas del navegador).
   - ~~MLOps~~ ✔ 7.3: `modelos/registro.py` (registrar, verificar, recalcular, promover, retirar, listar) → `modelos/registro/registro_modelos.json` (en git) + `README.md`; `modelos/deriva.py` (PSI) → `h7_deriva.json`, figura H7_04. La API verifica el SHA-256 de cada .joblib contra el registro ANTES de cargarlo (`ModeloNoConfiable`); ruta `/modelos/registro`. 23 pruebas.
   - **Error corregido en 7.3:** `modelo_anticipacion.joblib` 1.0.0 contenía el modelo de detección (variable `m` reutilizada en la celda 12 del notebook 09). Se corrigió el notebook, se reejecutó (métricas del hito 5 idénticas; solo cambió la importancia de variables, H5_04, y la frase de `docs/07`), versión 1.1.0 en producción y 1.0.0 retirada. Las capturas H7_01-03 se rehicieron con el modelo correcto.
   - ~~Ficha y ética~~ ✔ 7.4: `docs/ficha_modelo.md`, `docs/gobernanza_etica.md`, `modelos/sesgos.py` → `h7_sesgos.json`, figura H7_05. Las piezas en producción no tienen brecha quincena/normal; el umbral fijo sí (5,4 frente a 0,62 falsas alarmas por día, concentradas en 2 de 5 quincenas entre las 11 y las 13 h).
   - **Error corregido en 7.4:** LOF se validó con 2 minutos seguidos (notebook 06), pero la API y el registro lo usaban con 1 (8,95 falsas alarmas/día en vez de 0,29). Ahora la regla es `SEGUIDAS_ANOMALIA = 2` en `modelos/metricas.py`; se recalcularon LOF e Isolation Forest en el registro (el .joblib no cambió, sigue la 1.0.0). Prueba nueva `test_lof_exige_dos_minutos_seguidos` (24 pruebas).
   - ~~Pruebas, runbook y postmortem~~ ✔ 7.5: `tests/test_seguridad.py` (44 pruebas OWASP API Top 10; 69 en total), `docs/pruebas_seguridad.md`, `docs/runbook.md`, `docs/postmortem.md` (INC-2026-001 saturación en quincena `esc_0015` falla 3, 18:20-18:52: anticipación y LOF a las 18:14, detección 18:21, umbral fijo nunca; INC-2026-002 la regla de LOF), `scripts/linea_tiempo_incidente.py` → `h7_postmortem_esc_0015_3.json`, figuras H7_06 (línea de tiempo) y H7_07 (salida de pytest, .txt).
   - **Fallos de seguridad corregidos en 7.5:** NaN/Infinity pasaban la validación y daban 500 (`allow_inf_nan=False` en `_ESTRICTO`); los 422 repetían la entrada (manejador propio de `RequestValidationError` en `api/aplicacion.py`).
   - Usuario web del tablero: `admin_1` (rol admin, en MongoDB). El login no distingue mayúsculas en el usuario. `JWT_SECRETO` ya está en `.env`. `.claude/launch.json` (config `api-tablero`) no está en git.
   - ~~Documento integrador del hito 7~~ ✔ `docs/09_api_tablero_mlops_gobernanza.md` (resume 7.1-7.5, tabla de los 4 errores del hito, evidencias H7.1 a H7.7).
5. **Hito 8:**
   - ~~8.1 Informe final~~ ✔ `docs/Informe_final_mi_tienda_inteligente.docx` y `.pdf` (35 páginas, 14 figuras, 20 tablas, diseño sobrio porque aún no hay plantilla de la Universidad San Mateo; desde el 15-dic incluye el capítulo 7 de Ventas con el árbol de decisión V2b, Mi negocio y la proyección, y se quitaron 5 figuras que saturaban: F3_06, H5_12, H6_02, H7_03, H7_05. El 16-dic, por comentarios del equipo: se quitaron 9.4 Errores y 9.5 Limitaciones (queda una frase sobre datos simulados en 9.3), 3.4 pasó a "Aprendizaje supervisado y no supervisado", 3.5 tiene la tabla de fases de CRISP-DM, la introducción y la primera conclusión resaltan la minería de datos, el pie de F2.5 dice "Comparativa de métricas... (diagrama de cajas)" y aparece el enlace del repositorio. Las tablas de hasta 14 filas ya no se parten entre páginas). Se genera con `python -m scripts.construir_informe` (usa `scripts/docx_simple.py`, solo librería estándar) y después `powershell -ExecutionPolicy Bypass -File scripts\actualizar_informe.ps1` (Word actualiza el índice y exporta el PDF). En la portada falta el nombre del docente (`[nombre del docente]`). Si llega la plantilla, el contenido se pasa a ella.
   - ~~8.2 Presentación y demostración en vivo~~ ✔ `docs/presentaciones/Final_mi_tienda_inteligente.pptx` (23 diapositivas; la 4, agregada el 16-dic, es la tabla "Minería de datos: una tarea para cada pregunta"; la 14, agregada el 15-dic, es el árbol de decisión de Ventas con la figura V2b_02; portada con el nombre nuevo; mismo estilo del Corte 1: Cambria/Calibri, verde azulado 0B3D4A/0F7B6C y ámbar E8A33D; notas del orador en cada diapositiva; gráficos nativos en las diapositivas 5 y 11) y `docs/guion_demostracion.md` (10 pasos con `esc_0015` falla 3, plan B). Se generó con pptxgenjs desde un script fuera del repo. Falta solo hacer la sustentación.

## 5. Resultados clave (para no recalcular)

- **Dataset:**
  - 120 escenarios de 1 día: 96 estándar, 12 normales y 12 con la falla no vista.
  - 172.800 minutos y 289 fallas. Incidente activo en el 3,89 % de los minutos e `incidente_5min` en el 0,84 %.
  - El 67 % de las fallas tiene precursor.
- **Partición:** 65 escenarios de entrenamiento, 22 de validación, 21 de prueba y 12 no vistos (estratificada por grupo y quincena).
- **Variables del primer modelo:** 9. Sin `exito_transacciones`, que es redundante con `tasa_error` (Spearman −0,97).
- **Prueba (49 fallas):**

| Modelo | Fallas detectadas | MTTD | Falsas alarmas/día | Precisión |
|---|---|---|---|---|
| Umbral fijo | 85,7 % | 1,48 min | 1,76 | — |
| **XGBoost (elegido)** | 100 % | 0,96 min | **0,24** | **0,975** |
| Random Forest | 100 % | **0,45 min** | 0,43 | — |

  El umbral fijo detecta solo el 53 % de las saturaciones y da 5,4 falsas alarmas por día en quincena (los modelos, 0).
- **Anomalías (H2):**
  - LOF: 98 % de las fallas en prueba y 100 % en los escenarios no vistos, con MTTD negativo.
  - Isolation Forest: 57 % en el simulador, pero 73 % de las ventanas del NAB (la regla z > 3 da 25 %).
- **Clustering (H3):** k = 8 por silueta. Homogeneidad 0,956, completitud 0,63 (los grupos separan además la severidad). La falla no vista forma su propio grupo (10 de 13). PCA: 3 componentes explican el 91 %.
- **Anticipación (H1):**
  - El modelo temporal avisa antes el 82,9 % de las fallas con precursor (frente a 34 % del modelo de detección), con unos 4 minutos de anticipación y 0,52 falsas alarmas por día.
  - Sistema combinado: MTTD de −0,86 min.
  - Detección con variables temporales: PR-AUC 0,989 y 0,05 falsas alarmas por día.
- **Series de tiempo:**
  - Holt-Winters: MAPE de 6,2 % en la demanda (el ingenuo, 11,6 %).
  - ARIMA no aportó (el residuo ya es ruido blanco).
  - Una serie de una sola variable detecta solo el 50 %.
- **NLP:** 107.902 líneas reducidas a 29 plantillas. TF-IDF + regresión logística da F1 = 1,0 en el tipo de falla de los minutos con falla. Lo numérico es mejor para decir si hay o no falla; combinados dan lo mejor.
- **Recomendador (6.3):** k-NN (k = 5) sobre 12 síntomas de los primeros 3 minutos + reglas H4 + k-means H4 + logs H5 (voto 0,5/0,2/0,2/0,6). Novedad si la distancia al vecino supera el cuantil 0,99 de la base o si los logs dicen una causa que no está en la base. Base: 214 incidentes (entrenamiento + validación). Prueba: 100 % de acciones correctas desde el minuto 2. No vistos a 3 min: 84,6 % (9 de 13 `lentitud_pasarela` se escalan, 4 se confunden con latencia). Postmortem: 80,8 %. 10 escenarios nuevos con logs (semillas 9000+): 84,8 % sin logs, 100 % con logs. Las reglas solas aciertan poco (~50 %).
- **Deriva (7.3):** PSI ≤ 0,03 en validación/prueba/no vistos. Crecimiento hipotético de 30 % (demanda ×1,3, latencias ×1,15): PSI 0,28 en demanda y 1,0-1,8 en latencias; la detección temporal mantiene recall 100 % pero las falsas alarmas suben de 0,05 a 3,1/día.
- **Escalabilidad:** a 8,64 millones de filas, pandas tarda 19,2 s y Spark 65,9 s; los dos calculan lo mismo (diferencia < 1e-13). Al multiplicar los datos por 50, el tiempo de pandas crece unas 116 veces (según `h6_escalabilidad.json`) y el de Spark unas 14 veces.

## 6. Forma de trabajar acordada con el usuario (respetar siempre)

1. **Paso a paso:** no pasar al siguiente paso sin cerrar el actual. Cada paso termina con commit y push.
2. **Avance:** indicar el **porcentaje acumulado** al final de cada respuesta, según los pesos de la tabla de la sección 4.
3. **Evidencias:** todas van al informe final. Registrar cada una como *"Figura Hn.m – descripción (Hito n)"*. Los gráficos se guardan en `docs/evidencias/` con el prefijo del hito (`H6_01_...png`).
4. **Idioma y tono:** todo en **español**. Los documentos para la universidad van con tono de estudiante universitario, natural y sencillo, que no suene a texto de IA, con buena estructura y la información completa.
5. **Formato:** los trabajos escritos de las materias van sobre la **plantilla de la Universidad San Mateo**. Si no hay plantilla, se hace un diseño sobrio y se avisa.
6. **Cierre del día:** cuando diga *"dejemos aquí por hoy"*, dar un **resumen del estado** (avance y qué sigue), el **comando de una línea para apagar todo** y el **comando de una línea para iniciar todo**.
7. **Comandos:** siempre para Windows y PowerShell, y listos para copiar.
8. **Antes de entregar:** probar el código. Los notebooks se generan con scripts constructores (`construir_nb_XX.py`, que no están en el repo) y se ejecutan con nbconvert.
9. **Honestidad en los resultados:** reportar también lo que no funcionó, como ARIMA, Isolation Forest en el simulador o Spark más lento en un solo equipo.

## 7. Detalles técnicos que conviene recordar

- **Métricas por evento (`modelos/metricas.py`):**
  - Una alerta en los 5 minutos previos a una falla cuenta como anticipación, no como falsa alarma.
  - MTTD = primer minuto con alerta − inicio + 1; puede ser negativo.
  - Falsa alarma = inicio de una alerta fuera de un incidente y fuera de `incidente_5min`.
- **Umbral fijo:** `alerta_umbral_fijo(df)`, que exige 2 minutos seguidos.
- **Artefactos guardados** (diccionario `{modelo, umbral, variables, escalado, descripcion}`):
  - Hito 3: `modelo_logistica`, `modelo_arbol`, `modelo_random`, `modelo_xgboost`.
  - Hito 4: `modelo_isolation_forest`, `modelo_lof`, `modelo_kmeans_incidentes`.
  - Hito 5: `modelo_anticipacion`, `modelo_deteccion_temporal`, `modelo_logs_nlp`.
  - Otros: `modelo_regresion_latencia` y `escalador.joblib`.
- **Tablas oro** (`datos/lake/oro/`): `telemetria_minuto`, `incidentes` (una fila por falla), `kpi_slo_escenario`, `nab_validacion`, `modelado/*` y `modelado_temporal/*`.
- **Semillas fijas en todo:** el simulador usa SEMILLA_MAESTRA 2026 y la partición usa 42. Los resultados se reproducen.
- **Commits:** el usuario los hace a mano con mensajes del tipo `Hito X.Y: descripcion`. Se le dan los comandos `git add`, `git commit` y `git push`.

## 8. Nueva etapa: portal con dos módulos (desde el 5 de diciembre de 2026)

- **Monitoreo:** todo lo anterior (tablero de incidentes de la plataforma de pagos simulada). En el portal es `#monitoreo`.
- **Ventas:** dataset externo donde se aplica la minería de datos de aquí en adelante. En el portal es `#ventas`. Meta: que sirva también para **pequeños negocios**.
  - **Fuente (desde el 9 de diciembre de 2026):** dataset "Retail Data Analytics" de Kaggle (manjeetsingh/retaildataset), en la versión del repositorio del curso https://github.com/maxiarmesto/retail_data_analytics (`sales.csv`, `features.csv`, `stores.csv`, `users.csv`, rama `master`). Son ventas semanales de 45 tiendas anónimas de EE. UU. (tipos A/B/C) por departamento (81), del 5 de febrero de 2010 al 26 de octubre de 2012 (143 semanas), en dólares. El repositorio no declara licencia: falta revisarla en Kaggle.
  - **Fuente descartada:** "Tienda Virtual del Estado Colombiano - Consolidado" (5 de diciembre). No eran ventas de retail (eran órdenes de compra del Estado) y la descarga quedó truncada (error 500 del portal, faltaban 2018, 2020 y 2021). Sus archivos viejos (`datos/ventas/tvec_consolidado.csv`, `datos/lake/*/ventas_tvec*`, `plata/ventas_ordenes`, `oro/ventas_mensual`) quedaron en disco, ignorados por git, y ya no se usan.
  - **Formato mínimo de ventas (`ventas/formato.py`):** `fecha`, `categoria`, `ventas` obligatorias; `tienda`, `cantidad`, `festivo` opcionales (`validar(df)`, `FormatoInvalido`). Cualquier fuente (Kaggle, el Excel de una tienda, un sistema de caja) se convierte primero a este formato.
  - **ELT:** los CSV van en `datos/ventas/retail_kaggle/` (ignorado por git). `python -m ventas.etl` genera bronce `ventas_{sales,features,stores,users}`, plata `ventas_semanal` (formato mínimo + tienda entera), `ventas_contexto` (temperatura en °C, combustible, IPC, desempleo, `descuento_1..5`), `ventas_tiendas` y `ventas_usuarios_tiendas` (nombres cambiados por código anónimo), y oro `ventas_modelado` (todo unido) y `ventas_tienda_semana`. Reporte en `ventas/resultados/v1_calidad.json` (en git). `nombre_festivo(fecha)` da Super Bowl, Labor Day, Acción de Gracias y Navidad según el mes.
  - **Trampas del repositorio del curso (corregidas):** 4.226 filas duplicadas idénticas (425.796 → 421.570, la cifra original de Kaggle); 41.705 `IsHoliday` vacíos, completados con `features.csv` (0 inconsistencias en las filas que sí lo traían); 6 tiendas sin tamaño (4, 14, 17, 38, 39 y 40), imputado con la mediana de su tipo y marcado en `tamano_imputado`. Hay 1.285 registros con venta negativa (devoluciones; se dejan) y 2.660 de 3.331 series tienda-departamento completas. `features.csv` llega hasta julio de 2013 (semanas sin ventas). Los descuentos solo existen desde el 11 de noviembre de 2011.
  - **Primeros números:** US$ 6.737 M en total, US$ 47,1 M por semana. 2012 vende +2,6 % frente a las mismas 43 semanas de 2011. Las semanas festivas venden +7,8 % (Acción de Gracias +41 %, Navidad −7,7 % porque el dataset marca la semana *después* de Navidad; el pico real es la semana del 24 de diciembre). Tipo A: 22 tiendas, US$ 1,4 M por tienda y semana; B: 17, US$ 823 mil; C: 6, US$ 473 mil.
  - **API:** `api/ventas_datos.py`, rutas `/datos/ventas/opciones`, `/datos/ventas/resumen?tienda=&tipo=&categoria=`, `/datos/ventas/pronostico?...` y `/datos/ventas/patrones?...` (404 si el valor no existe, 422 si el tipo no es válido). Pruebas en `tests/test_ventas.py` (18: API, pronóstico, patrones, anomalías, ABC, calendario, formato mínimo y limpieza; 87 en total).
  - **Portal:** `tablero/ventas.js` (KPIs, ventas por semana con festivos resaltados, pronóstico de la semana siguiente y validación por cortes, top 10 de tiendas y departamentos con "otros" en una nota, efecto de cada festivo, tabla por tipo de tienda y calidad del dato).
  - **Plan de la etapa Ventas (avance propio, aparte del 100 % del plan original):**

    | Paso | Peso | Estado |
    |---|---|---|
    | V1. Datos, ELT, formato mínimo y portal con dos módulos | 15 % | ✔ |
    | V2. Pronóstico de la venta de la semana siguiente | 20 % | ✔ |
    | V2b. Árbol de decisión (modelo supervisado) para el mismo pronóstico (agregado el 15 de diciembre; se tomó 5 % de V2) | 5 % | ✔ |
    | V3. Semanas anormales (anomalías), segmentación de tiendas y departamentos, ABC | 20 % | ✔ |
    | V4. Pequeños negocios: subir un archivo propio en el portal (formato mínimo) y pronosticarlo; calendario colombiano (quincenas, primas, festivos) | 20 % | ✔ |
    | V4b. Proyección a 3 y 6 meses (paso agregado el 14 de diciembre; se tomó 10 % de V5) | 10 % | ✔ |
    | V5. Gobernanza (ficha del modelo, deriva), documento del módulo y material para la sustentación | 10 % | en curso: V5.1 ficha, subgrupos, deriva y licencia ✔ (4 %); faltan el documento del módulo (3 %) y Ventas en el informe y la presentación (3 %) |

    Evidencias de esta etapa: `docs/evidencias/V2_01...png`, registradas como *"Figura V2.1 – descripción (Ventas 2)"*.
  - **V2, pronóstico (`ventas/pronostico.py`, `analisis/14_ventas_pronostico.ipynb`):** rejilla semanal completa (462.053 filas, 40.483 semanas rellenadas con 0, para que el rezago de 52 semanas sea por fecha), 20 variables (rezagos 1-3 y 51-53, medias de 4 y 13 semanas, desviación y máximo de 13, calendario con `semana_antes_navidad` y `accion_gracias`, tienda). XGBoost con `reg:absoluteerror`, festivos con peso 5, semilla 42. Validación por 3 cortes de 13 semanas (fin de año 2011, inicio de 2012, final de los datos), pronóstico a 1 semana. Métrica WMAE de Kaggle sobre filas reales.
    - **El modelo solo pierde en el fin de año** (2.556 frente a 2.254 de la regla estacional, −13,4 %) porque solo vio una Navidad y sin rezago anual. Se probó aprender el residuo sobre la regla estacional (3.219) y agregar variables de "cambio hace un año" (2.616): ninguno ganó. Por eso el **sistema combinado** usa la regla "igual que hace un año" en temporada alta (`TEMPORADA_ALTA = (-14, 35)` días a Navidad, más hasta el 8 de enero) y el modelo el resto.
    - **Resultado (WMAE, sistema combinado frente a la mejor regla ingenua):** fin de año 2.118 frente a 2.254 (6,1 % mejor), inicio de 2012 1.468 frente a 1.928 (23,9 %), final 1.176 frente a 1.649 (28,7 %); promedio 19,6 %. Gana en el 68 % al 75 % de las series. El contexto (IPC, desempleo, combustible, temperatura, descuentos) empeora entre 0,1 % y 3,6 %. Holt-Winters sobre el total de la cadena le gana al modelo en el corte de inicio de 2012 (MAPE 3,5 % frente a 3,9 %) y pierde en el final (1,5 % frente a 1,3 %); en el primer corte no hay 2 años de historia. Importancia: `media4` 42 %, `lag1` 38 %, `media13` 16 %, `lag52` 1,5 %.
    - **Salidas:** `modelos/artefactos/modelo_pronostico_ventas.joblib` (en el registro MLOps como `modelo_pronostico_ventas`, `evaluar: "ventas:v2_pronostico"`), `ventas/resultados/v2_pronostico.json`, oro `ventas_pronostico_validacion` y `ventas_pronostico_siguiente` (la API lee estas tablas; no carga el .joblib). Pronóstico de la semana del 2 de noviembre de 2012: US$ 48,5 M (3.101 series activas). Figuras V2_01 a V2_04. El notebook tarda unos 5 minutos.
  - **V2b, árbol de decisión (`ventas/arbol.py`, `analisis/16_ventas_arbol.ipynb`, ~5 min):** `DecisionTreeRegressor` (sklearn, error cuadrático, hoja mínima 50, festivos ×5, vacíos = −1) con las 20 variables de V2, mismos 3 cortes y WMAE. La profundidad se elige en cada corte con las 13 semanas anteriores al corte; rejilla 4-28 (la primera rejilla 4-15 siempre elegía 15 y se amplió: 15 sigue ganando por poco). **Resultado (WMAE promedio):** XGBoost combinado 1.587 (en uso), XGBoost solo 1.733, **árbol + regla de temporada alta 1.802** (7,9 % mejor que la mejor regla ingenua, 1.944), árbol ajustado solo 2.396 (pierde mucho en fin de año: 4.023 frente a 2.254 de la regla estacional; gana a la regla en inicio de 2012 y final), **árbol de profundidad 3: 4.281** (más que el doble: el costo de que sea legible). Importancia: `media4` 66 %, `media13` 15 %, `lag1` 12 %, `lag52` 4 %. Las 8 reglas de profundidad 3 solo usan el promedio de 4 y 13 semanas y la venta de la semana pasada. Salidas: `modelo_arbol_ventas.joblib` (registro 1.0.0, estado **componente**, `ventas:v2b_arbol`), `ventas/resultados/v2b_arbol.json`, columna `arbol` en oro `ventas_pronostico_validacion`, figuras V2b_01 (comparación), V2b_02 (árbol de profundidad 3), V2b_03 (importancia). En el portal: fila "Árbol de decisión solo" en la validación y tarjeta con la tabla por corte y las reglas. Pruebas en `tests/test_arbol.py` (4; 132 en total).
  - **Mi negocio sin subir archivos (15-dic):** `GET /datos/ventas/negocio/ejemplo` devuelve el análisis de `docs/ejemplos/tienda_la_esquina_simulada.csv` (se calcula una vez, ~10 s, y queda en memoria); el portal lo muestra al entrar a `#negocio` con el aviso "Viendo: Tienda La Esquina (simulada)". Subir un CSV propio sigue disponible.
  - **Guía de inicio (15-dic):** `INSTALACION.md`, `README.md` y `scripts/reconstruir.ps1` (`-SinSpark`, `-SinVentas`) incluyen Ventas (clonar `maxiarmesto/retail_data_analytics` en `datos\ventas\repo_curso` y copiar los CSV a `datos\ventas\retail_kaggle`), `ventas.etl`, notebooks 14 a 16, `configurar_api`, `crear_usuario`, el portal, Mi negocio y una tabla de credenciales sin valores (no hay APIs externas con clave).
  - **V3, patrones (`ventas/anomalias.py`, `ventas/segmentacion.py`, `ventas/calendario.py`, `analisis/15_ventas_anomalias_segmentacion.ipynb`, ~30 s):**
    - **Semanas anormales por tienda:** cubo tienda × semana × departamento; variables `r_estacional` (frente a hace un año ajustado al nivel), `r_reciente` (frente a la mediana de 5 semanas), `r_doble` (lo que se repite en las dos; 0 si los signos difieren, así Acción de Gracias y el "eco" de una semana rara del año pasado no alertan) y `mezcla` (cambio del reparto entre departamentos). Escala robusta (MAD) por tienda con la referencia 2011-05-06 a 2011-12-30; umbral = cuantil 0,98. Evaluación con anomalías inyectadas en el 3 % de 2012 (caída, pico, quiebre del departamento más grande; 5 semillas; las 4 semanas siguientes no cuentan como falsa alarma).
    - **Resultado:** regla doble (en producción) 82 % detectadas (caída 86 %, pico 76 %, quiebre 83 %), 0,56 falsas alarmas por tienda y año, precisión 0,69. Regla del 20 % frente al año pasado: 61 % (quiebre 3 %), 1,14. Isolation Forest 84 % y 1,24; LOF 91 % pero 3,09 (el nivel de 2012 se movió frente a 2011); regla doble o LOF 90 % y 2,6. **En los datos reales:** 56 alertas de 3.510 tiendas-semana (la regla del 20 % da 107), 54 por mezcla, 33 (59 %) cerca de fechas que el dataset no marca: semana después de Navidad 2011 (13 tiendas) y Semana Santa 2012 (12). Única caída fuerte: tienda 18, 2 de septiembre de 2011 (−49 %). Otras: inicio de temporada del Depto 16 en marzo.
    - **Segmentación de tiendas:** 9 rasgos (venta, tamaño, crecimiento, volatilidad, temporada, festivos, departamentos, 2 ejes PCA de la mezcla que explican 62 % y 26 %). k-means, silueta elige k = 2 (0,46; ≥ 3 da ≤ 0,29: estructura débil). "Tiendas grandes y medianas estables" (35: 20 A, 15 B) y "Tiendas pequeñas poco navideñas" (10: 6 C, más las B 3 y 5 y las A 33 y 36, que miden ~37-40 mil pies²). ARI frente al tipo 0,25. En departamentos k-means solo aparta 10 marginales (0,6 % de la venta): se usa ABC-XYZ.
    - **ABC-XYZ (80/95 %; CV 0,25/0,5):** A 29 departamentos (80,6 %), B 20 (14,7 %), C 32 (4,7 %). X 45, Y 14, Z 22. AX 20 (61,7 % de la venta). AZ: 72, 07, 05 (Navidad) y 16 (primavera). Cada tienda tiene de 12 a 30 departamentos A. **Error relativo del pronóstico V2 por clase:** A 8,5 %, B 13 %, C 21 %; X 7,6 %, Y 13,8 %, Z 16,5 %; el sistema combinado gana a la mejor regla en todas (11 % a 23 %).
    - **Salidas:** `modelo_anomalias_ventas.joblib` y `modelo_segmentos_ventas.joblib` (registro 1.0.0, `ventas:v3_anomalias` y `ventas:v3_segmentacion`), `ventas/resultados/v3_anomalias.json` y `v3_segmentacion.json`, oro `ventas_anomalias`, `ventas_segmentos_tiendas`, `ventas_segmentos_departamentos`, `ventas_abc_tienda`. Figuras V3_01 a V3_05. En el portal: semanas anormales (por semana o la serie de la tienda elegida), evaluación, segmentos (dispersión) y ABC-XYZ (Pareto, matriz y error por clase); el ABC se calcula en la API con el filtro.
  - **V4, pequeños negocios (`ventas/calendario.py`, `ventas/negocio.py`, `ventas/ejemplo_negocio.py`, `ventas/evaluar_negocio.py`, ~3,5 min):**
    - **Calendario colombiano:** `festivos_colombia(anio)` (Ley 51 de 1983: 6 fijos, 7 trasladables al lunes, 5 desde la Pascua; en 2025 San Pedro y Sagrado Corazón caen el mismo 30 de junio → 17 fechas), `dias_pago` (15 y último día del mes, al día hábil anterior), `calendario_colombia(fechas, "D"|"W")` con `festivo_co`, `puente`, `pago_quincena` (día de pago y 2 siguientes), `prima` (20-30 jun y 14-20 dic), `temporada_navidad` (21-31 dic).
    - **Archivo propio:** `leer_archivo` acepta CSV con `,`/`;`, coma decimal, `$` y miles con punto ("1.500" = 1500), fechas día/mes/año, alias en español e inglés; sin categoría pronostica el total; suma filas repetidas (tiquetes); rechaza Excel (.xlsx: no hay openpyxl), mensual y < 8 fechas. Límites: 5 MB, 200.000 filas, 30 categorías (el resto va en "Otras").
    - **Pronóstico:** por categoría prueba 4 métodos (igual que la semana pasada, promedio de 4 semanas por día de la semana, Holt-Winters amortiguado con `use_brute=False`, promedio + calendario colombiano con efectos multiplicativos estimados con la propia historia y encogidos hacia 1 con k/(k+5)) en 4 cortes de un horizonte (14 días o 4 semanas) y elige el de menor WAPE. Validar exige 70 días o 30 semanas; si no, usa el promedio. Unos 5 s por archivo de 5 categorías y 2 años.
    - **Evaluación con ventanas que el sistema no ve** (`ventas/resultados/v4_negocio.json`): ejemplo simulado (5 categorías, 1-ene-2025 a 30-nov-2026, efectos conocidos, `tablero/ejemplo_tienda_barrio.csv`), 6 ventanas de 14 días: sistema 13,4 % frente a 20,4 % de "igual que la semana pasada" (34 % mejor), Holt-Winters 15,2 %, calendario solo 13,1 % (elegir por categoría cuesta un poco). Efectos recuperados con error medio 0,056 (máximo 0,22, en Navidad). **La ventana de Navidad 2025 es la peor (19,7 %):** sin un diciembre anterior en la historia no se puede aprender el efecto de Navidad. El festivo de Bebidas sale 1,16 (real 1,0) porque los lunes festivos también son puente. Datos reales: 6 tiendas tipo C de Kaggle (30 departamentos, semanal), 3 ventanas de 4 semanas: sistema 5,7 % frente a 8,2 % del ingenuo (30 % mejor), igual a Holt-Winters (5,7 %); el calendario colombiano empeora en datos de EE. UU. (6,7 %), como se esperaba, y la selección casi no lo elige (64 de 540). Figuras V4_01 (Navidad), V4_02 (efectos estimados frente a verdaderos), V4_03 (tiendas tipo C).
    - **API:** `POST /datos/ventas/negocio` (campo `archivo`; analista, operador, admin; 413 si pasa de 5 MB; 422 con mensaje claro; como mucho 2 a la vez). No guarda el archivo: la auditoría solo tiene bytes, extensión y 16 caracteres del SHA-256. **Portal:** módulo `#negocio` "Mi negocio" (`tablero/negocio.js`), con plantilla `tablero/plantilla_ventas.csv` y botón "Probar con el ejemplo". Pruebas en `tests/test_negocio.py` (29; 116 en total).
  - **V4b, proyección a 3 y 6 meses (`ventas/proyeccion.py`, `ventas/evaluar_proyeccion.py`, ~6 min):** viene dentro de la respuesta de `POST /datos/ventas/negocio` (clave `proyeccion`) y en el portal, sección "Proyección a 3 y 6 meses" con selector 3/6, tabla por mes con rango y año anterior, total por categoría y gráfico de 12 meses reales + proyección.
    - **Métodos:** A igual que el año anterior (364 días, mismo día de la semana); B = A × crecimiento de los últimos 90 días frente a los mismos del año anterior (necesita ≥ 15 meses); C regresión ridge sobre log(venta) con tendencia, día de la semana, calendario colombiano y mes del año si hay ≥ 15 meses, proyectada día por día y sumada por mes; días cerrados (día de la semana o festivos cerrados ≥ 80 % de las últimas 8 semanas) en 0. **En uso: BC = promedio de B y C** (si no hay 15 meses, C). Proyecta el resto del mes actual más 6 meses completos; los totales de 3 y 6 meses cuentan solo meses completos. Menos de un año de historia: no proyecta.
    - **Rango:** error de BC al proyectar los 6 meses anteriores al último dato (mínimo ±5 %); con menos de 18 meses, ±15 % sin validar.
    - **Hallazgo:** la primera versión elegía el método con menor error en esa validación y salió peor que usar B siempre (3,1 % frente a 2,1 % mes a mes en el primer semestre de 2012, mediana de 45 tiendas), porque la validación cae en otra temporada (jul-dic) y a veces premiaba A; el rango con mínimo 2-3 % solo cubría el 44-53 % de las tiendas. **La regla BC + mínimo 5 % se decidió después de ver esa primera prueba** y la confirman la segunda prueba y el ejemplo.
    - **Resultados** (`ventas/resultados/v4b_proyeccion.json`, mediana de las 45 tiendas de Kaggle, error mes a mes): ene-jun 2012 (historia hasta dic 2011) A 3,5 %, B 2,1 %, C 3,4 %, **BC 2,4 %** (gana a A en 71 % de las tiendas; total de 3 meses 1,3 %); may-sep 2012 A 4,0 %, B 2,3 %, C 2,6 %, **BC 2,0 %** (gana a A en 82 %). La venta real de 3 meses cae dentro del rango en el 96 % de las tiendas en las dos pruebas. Cadena completa: 1,5 % y 0,7 %. En las 6 tiendas tipo C, B solo es mejor que BC (1,5-2,4 % frente a 2,5-2,8 %). Ejemplo simulado (historia de un solo año, ene-jun 2026): C 0,9 % y A 7,3 %, pero C está favorecido porque la simulación tiene esa misma forma. Figuras V4b_01 (ejemplo), V4b_02 (cajas por método en las 45 tiendas), V4b_03 (cadena, primer semestre 2012). Pruebas en `tests/test_proyeccion.py` (10; 126 en total).
    - **Archivo para probar Mi negocio:** `docs/ejemplos/tienda_la_esquina_simulada.csv` (`python -m ventas.ejemplo_tienda_esquina`, semilla 2026; explicado en `docs/ejemplos/LEEME.md`). Tienda de barrio inventada: 10 categorías, 2-ene-2024 a 30-nov-2026, 30.280 filas (una por turno), `Fecha;Turno;Producto;Cantidad;Valor venta` con `$` y miles con punto; cierra 1-ene y 25-dic; precios +5,2 % y +5,1 % cada enero; supermercado de descuento desde el 1-ago-2025 (abarrotes −10 %, aseo −8 %). En el portal: quincena +21 %, prima +15 %; error a 14 días 12,9 %; proyección BC validada con 1,1 % mes a mes. `proyeccion.py` deja en 0 las fechas fijas que cerraron todos los años anteriores (sin contar los años en que cayeron en un día de la semana que se cierra).
  - **V5.1 (`ventas/gobernanza.py`, `docs/ficha_modelo_ventas.md`, `ventas/resultados/v5_gobernanza.json`, figuras V5_01 y V5_02):** subgrupos del pronóstico V2 (WAPE, 3 cortes): tipo A 8,7 %, B 10,7 %, **C 6,9 %**; tercio pequeño por tamaño 9,8 % frente a 8,8 % del grande; semanas con festivo 11,1 % (mejora solo 9 %); **temporada alta 12,8 % (mejora 0 %, usa la regla estacional)**. Deriva (PSI frente al primer año): todo ≤ 0,05; con inflación 6 % y demanda +10 %, la venta por tienda llega a 0,14 (moderada); reentrenar si pasa de 0,25. **Licencia en Kaggle: CC0 Public Domain** (revisada el 14-dic-2026), pero la descripción coincide con la competencia "Walmart Recruiting – Store Sales Forecasting", cuyas reglas limitaban el uso: solo uso académico, sin redistribuir.
    - **Cuidado en PowerShell 5.1:** `Get-Content` sin `-Encoding UTF8` lee los .py como ANSI y daña las tildes; editar con Python o con `-Encoding UTF8`.
  - **Idea para pequeños negocios:** pronóstico ingenuo frente a modelo (WMAE de Kaggle, festivos ×5), Holt-Winters, alertas de semanas anormales (LOF), segmentación de tiendas, ABC de categorías y efecto de quincenas, primas y festivos colombianos. Para canasta y clientes (RFM) haría falta un dataset con tiquetes, por ejemplo Online Retail II (UCI, CC BY 4.0).
