# Fase 3. Comprensión de los datos

Proyecto: Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
Integrantes: Andres Felipe Yepes Castillo, Yurley Molina González
Metodología: CRISP-DM, fase 2
Notebooks: `analisis/01_eda_telemetria.ipynb` y `analisis/02_eda_dataset_real.ipynb`

## 1. Fuentes de datos

| Fuente | Contenido | Uso en el proyecto |
|---|---|---|
| Telemetría del simulador (MongoDB, colección `telemetry`) | 172.800 ventanas de 1 minuto de 120 escenarios, 8 variables y 3 etiquetas | Entrenar y evaluar todos los modelos |
| Numenta Anomaly Benchmark (NAB) | 24 series reales de 5 minutos (7 de `realKnownCause` y 17 de `realAWSCloudwatch`), con 137.301 puntos y 49 ventanas de anomalía | Validar el detector de anomalías con datos reales (H2) |

## 2. Telemetría simulada

### 2.1 Calidad
Los datos están completos: no hay nulos, duplicados, valores imposibles ni minutos faltantes. Cada escenario tiene sus 1.440 minutos.

### 2.2 Desbalance de clases

| Etiqueta | Positivos | % | Relación normal : positivo |
|---|---|---|---|
| incidente_actual | 6.718 | 3,89 % | 25 : 1 |
| incidente_5min | 1.445 | 0,84 % | 119 : 1 |

Un modelo que nunca avise tendría más de 96 % de exactitud. Por eso la evaluación se hará con recall, precisión, F1 y PR-AUC, y en el entrenamiento se usarán pesos por clase o remuestreo.

### 2.3 Diferencias entre minutos normales y con incidente
En los minutos con incidente, la mediana del p95 es 1,85 veces la normal, el uso del pool de la base de datos es 11 veces mayor y la tasa de error pasa de casi 0 a 5,6 %. Cada tipo de falla deja una firma distinta:
- **Latencia:** sube el p95, el uso del pool y la cola.
- **Errores:** sube casi solo la tasa de error.
- **Saturación:** se ve sobre todo en el pool de la base de datos.

### 2.4 Estacionalidad
La demanda sigue un patrón diario claro y en quincena es 1,76 veces mayor. En minutos normales, la demanda y la latencia tienen una correlación de 0,62, y en las horas pico de quincena hay minutos por encima de 800 ms sin que exista falla. Por eso `hora`, `es_quincena` y `solicitudes_por_min` deben entrar al modelo.

### 2.5 Correlaciones
`tasa_error` y `exito_transacciones` son prácticamente la misma información (Spearman -0,97). Las variables de latencia también están muy relacionadas entre sí: p95 con desviación 0,83 y media con p95 0,76.

### 2.6 Atípicos
De los minutos con latencia p95 atípica, solo el 37 % son incidentes; el 56 % son minutos de quincena sin falla. Un valor alto por sí solo no basta para decir que hay un incidente, que es justo la debilidad del umbral fijo. Los atípicos no se eliminan, porque son la información que el modelo necesita.

### 2.7 Señales antes del incidente
En las fallas con precursor (67 % del total) hay aviso en los 5 minutos previos:

| Tipo de falla | Señal previa (mediana de los 5 min antes) | Valor normal |
|---|---|---|
| Latencia | p95 de unos 670 ms | 485 ms |
| Saturación | uso del pool de 36 % | 3 % |
| Errores | tasa de error de 1,6 % | casi 0 % |

Las fallas abruptas se comportan igual que lo normal hasta que empiezan. La predicción a 5 minutos solo será posible para las fallas con precursor.

## 3. Dataset real (NAB)

### 3.1 Disponibilidad y estructura
El dataset está disponible públicamente en GitHub y se cargó completo con sus etiquetas: 24 series, 137.301 puntos, frecuencia de 5 minutos y 49 ventanas de anomalía. En promedio, el 9,4 % de los puntos están dentro de una ventana de anomalía.

La serie principal (`ec2_request_latency_system_failure`) tiene 4.032 puntos de 14 días, 3 ventanas de anomalía y 8,58 % de puntos en ventana.

### 3.2 Calidad
No hay nulos, pero sí 45 marcas de tiempo duplicadas y 62 huecos (saltos de tiempo mayores al doble de la frecuencia normal). A diferencia de los datos simulados, los datos reales necesitan limpieza: en la Fase 4 se eliminarán los duplicados y se tendrán en cuenta los huecos al calcular las variables móviles.

### 3.3 Dificultad
Solo en 5 de las 23 series con anomalías, más de la mitad de los puntos de la ventana se alejan claramente de lo normal (z robusto > 3). En la mayoría, las anomalías son sutiles o las ventanas son amplias e incluyen puntos que todavía se ven normales. Es una prueba exigente para el detector.

### 3.4 Diferencias con el simulador

| | Simulador | NAB |
|---|---|---|
| Frecuencia | 1 minuto | 5 minutos |
| Variables | 8 por ventana | 1 por serie |
| Etiquetas | Inicio y fin exactos de cada falla | Ventanas amplias alrededor de la anomalía |
| Proporción de anomalía | 3,9 % | 9,4 % |
| Tipo de falla | Sí | No |

## 4. Decisiones para la Fase 4 (preparación de datos)

1. **Variables nuevas:** tendencia de la latencia (pendiente de las últimas 5 ventanas), cambio frente a la ventana anterior y medias móviles, para aprovechar las señales previas.
2. **Redundancia:** no usar `tasa_error` y `exito_transacciones` juntas en la regresión logística, y vigilar las variables de latencia correlacionadas.
3. **Contexto:** mantener `hora`, `es_quincena` y `solicitudes_por_min` para que el modelo distinga picos normales de fallas.
4. **Atípicos:** no eliminarlos.
5. **Desbalance:** pesos por clase y remuestreo solo en entrenamiento.
6. **Partición:** por escenarios completos para evitar fuga de datos.
7. **NAB:** eliminar duplicados, considerar los huecos y construir variables móviles sobre la única métrica de cada serie. Se usa solo para validar el detector de anomalías.
