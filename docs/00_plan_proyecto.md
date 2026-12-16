# Plan del proyecto integrador: detección temprana de incidentes con minería de datos

Proyecto: Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios
Integrantes: Andres Felipe Yepes Castillo, Yurley Molina González
Materia principal: Minería de datos · Apoyo: Modelado y Simulación, SRE + Observabilidad

El proyecto se reorganiza en 8 hitos que siguen los temas del curso. Cada hito tiene un entregable (el "avance del proyecto" que pide el curso) y un peso en el avance total. El trabajo que ya está hecho se conserva y se ubica en el hito que le corresponde.

## Resumen de hitos

| Hito | Tema del curso | Avance que se entrega | Peso | Estado |
|---|---|---|---|---|
| 1 | BI vs. Ciencia de Datos · CRISP-DM y TDSP · entorno | Equipos y dataset | 15 % | ✔ Completo |
| 2 | Data Lake / Lakehouse · ETL vs. ELT · EDA y calidad del dato | Datos limpios y EDA | 12 % | En curso |
| 3 | Regresión y regularización · árboles, Random Forest, XGBoost | Primer modelo | 15 % | Pendiente |
| 4 | Clustering · PCA · reglas de asociación · cierre del Corte 1 | Sustentación del avance | 13 % | Pendiente |
| 5 | Series de tiempo · minería de textos y NLP | Variables temporales y texto | 13 % | Pendiente |
| 6 | Big Data con PySpark · sistemas de recomendación | Prueba de escalabilidad | 10 % | Pendiente |
| 7 | MLOps y API con FastAPI · ética, sesgos y gobernanza | Modelo desplegado | 15 % | Pendiente |
| 8 | Sustentación final | Entrega final | 7 % | Pendiente |

## Hito 1. Equipos y dataset (15 %) ✔

| Paso | Contenido | Estado |
|---|---|---|
| 1.1 | Entorno: Python, Git, GitHub, MongoDB, estructura del repositorio | ✔ |
| 1.2 | Comprensión del negocio (CRISP-DM fase 1): incidente, SLIs/SLOs, criterios de éxito | ✔ `docs/01_comprension_negocio.md` |
| 1.3 | Simulador SimPy: tráfico normal, quincena y 4 tipos de falla | ✔ |
| 1.4 | Dataset: 120 escenarios, 172.800 ventanas en MongoDB, validación del simulador | ✔ `docs/02_simulador.md` |
| 1.5 | Comparación BI vs. Ciencia de Datos y CRISP-DM vs. TDSP aplicada al proyecto | Se agrega al documento del hito 2 |

## Hito 2. Datos limpios y EDA (12 %)

| Paso | Contenido | Estado |
|---|---|---|
| 2.1 | EDA de la telemetría simulada | ✔ `analisis/01_eda_telemetria.ipynb` |
| 2.2 | EDA y calidad del dataset real (NAB) | ✔ `analisis/02_eda_dataset_real.ipynb` |
| 2.3 | Documento de comprensión de los datos | Listo para subir `docs/03_comprension_datos.md` |
| 2.4 | Arquitectura **lakehouse** con capas bronce, plata y oro (MongoDB como fuente y archivos Parquet por capa) y **pipeline ELT**: extraer de MongoDB, cargar en bruto y transformar. Incluye la limpieza del NAB (duplicados y huecos). | Pendiente |

## Hito 3. Primer modelo (15 %)

Objetivo: clasificar si un minuto está en incidente (`incidente_actual`) con las variables del minuto y compararlo con la alerta por umbral fijo.

| Paso | Contenido |
|---|---|
| 3.1 | Partición por escenarios (entrenamiento, validación y prueba) sin fuga de datos, escalado y manejo del desbalance |
| 3.2 | Regresión logística con regularización L1 y L2 (y Ridge/Lasso para predecir la latencia p95 del minuto siguiente) |
| 3.3 | Árbol de decisión, Random Forest y XGBoost |
| 3.4 | Comparación de los modelos contra el umbral fijo: recall, precisión, F1, PR-AUC, falsas alarmas por día y MTTD |

## Hito 4. Sustentación del avance, cierre del Corte 1 (13 %)

| Paso | Contenido |
|---|---|
| 4.1 | Detección de anomalías no supervisada (Isolation Forest y LOF) entrenada solo con tráfico normal, probada con la falla no vista y con el NAB (hipótesis H2) |
| 4.2 | PCA para visualizar los incidentes y reducir dimensiones |
| 4.3 | K-means para agrupar los incidentes y comparar los grupos con el tipo de falla real (hipótesis H3) |
| 4.4 | Reglas de asociación (Apriori) sobre síntomas discretizados, por ejemplo {pool alto, cola alta} → saturación |
| 4.5 | Presentación de avance del Corte 1 |

## Hito 5. Variables temporales y texto (13 %)

| Paso | Contenido |
|---|---|
| 5.1 | Variables temporales: rezagos, medias móviles, tendencia, cambio frente a la ventana anterior y hora (codificación seno/coseno) |
| 5.2 | Modelo de anticipación (`incidente_5min`) y comparación con el primer modelo (hipótesis H1) |
| 5.3 | Pronóstico de la latencia con series de tiempo (Holt-Winters o ARIMA) y alerta por desviación del pronóstico |
| 5.4 | Minería de textos: el simulador genera mensajes de log por solicitud; con TF-IDF se clasifica el tipo de falla a partir de los logs de cada minuto |

## Hito 6. Prueba de escalabilidad (10 %)

| Paso | Contenido |
|---|---|
| 6.1 | Procesamiento de los logs y la telemetría con PySpark (agregaciones y variables) y comparación de tiempos con pandas al aumentar el volumen |
| 6.2 | Sistema de recomendación: dado un incidente nuevo, recomendar la acción del runbook usada en los incidentes pasados más parecidos (vecinos más cercanos) |

## Hito 7. Modelo desplegado (15 %)

| Paso | Contenido |
|---|---|
| 7.1 | MLOps: registro de modelos con versión, métricas y datos de entrenamiento; script reproducible de entrenamiento |
| 7.2 | API con FastAPI: login, roles, contraseñas con hash, validación de entradas, registro de auditoría y endpoint de predicción |
| 7.3 | Tablero web (HTML + Chart.js) con SLIs, SLOs, alertas del modelo frente al umbral y recomendaciones |
| 7.4 | Ética, sesgos y gobernanza: ficha del modelo (model card), análisis de sesgos (por ejemplo quincena vs. día normal), gobierno de datos y seguridad |
| 7.5 | Pruebas de seguridad, runbook y postmortem de un incidente simulado (SRE) |

## Hito 8. Entrega final (7 %)

| Paso | Contenido |
|---|---|
| 8.1 | Informe final sobre la plantilla de la Universidad San Mateo con todas las evidencias |
| 8.2 | Presentación y demostración en vivo |

## Librerías que se agregan

| Librería | Hito | Uso |
|---|---|---|
| pyarrow | 2 | Archivos Parquet del lakehouse |
| xgboost | 3 | Modelo XGBoost |
| mlxtend | 4 | Reglas de asociación (Apriori) |
| statsmodels | 5 | Series de tiempo (Holt-Winters, ARIMA) |
| pyspark | 6 | Procesamiento distribuido (requiere Java 17) |

## Sobre el entorno

Los notebooks se ejecutan en local con VS Code porque leen desde MongoDB en el equipo. Si se necesita mostrar algo en Google Colab, los notebooks también pueden leer las copias en Parquet de la carpeta `datos/lake`.
