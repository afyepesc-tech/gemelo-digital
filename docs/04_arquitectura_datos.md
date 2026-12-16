# Hito 2. Arquitectura de datos, ELT y datos limpios

Proyecto: Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
Integrantes: Andres Felipe Yepes Castillo, Yurley Molina González
Código: `lakehouse/pipeline_elt.py` · Diagrama: `docs/evidencias/H2_01_arquitectura_lakehouse.png`

## 1. Marco del proyecto

### 1.1 BI vs. Ciencia de Datos en este proyecto

| | Inteligencia de negocios (BI) | Ciencia de datos |
|---|---|---|
| Pregunta | ¿Qué pasó? | ¿Qué va a pasar y por qué? |
| En el proyecto | Disponibilidad, cumplimiento del SLO de latencia, minutos en incidente y presupuesto de error por escenario (tabla `oro.kpi_slo_escenario`) | Modelos que detectan el incidente, lo anticipan 5 minutos antes y agrupan los tipos de falla |
| Tipo de resultado | Indicadores y tableros | Predicciones, probabilidades y patrones |
| Ejemplo | "El escenario 7 usó el 300 % de su presupuesto de error" | "Hay 82 % de probabilidad de incidente en los próximos 5 minutos" |

Las dos se complementan. El tablero final mostrará los KPIs de BI y, al lado, las alertas del modelo.

### 1.2 CRISP-DM vs. TDSP

| Fase CRISP-DM | Equivalente en TDSP | Dónde está en el proyecto |
|---|---|---|
| Comprensión del negocio | Business understanding | Hito 1: `docs/01_comprension_negocio.md` |
| Comprensión de los datos | Data acquisition and understanding | Hito 2: EDA y `docs/03_comprension_datos.md` |
| Preparación de los datos | Data acquisition and understanding | Hito 2: pipeline ELT y lakehouse |
| Modelado | Modeling | Hitos 3, 4 y 5 |
| Evaluación | Modeling (evaluación) | Hitos 3 a 5, comparación con el umbral |
| Despliegue | Deployment / Customer acceptance | Hito 7: API, tablero y MLOps |

Seguimos CRISP-DM como metodología principal porque es la más usada en minería de datos. Del TDSP tomamos lo que le falta a CRISP-DM para trabajar en equipo y desplegar: el repositorio con estructura estándar, el control de versiones en GitHub, los roles del equipo y la aceptación final del modelo.

## 2. Arquitectura lakehouse

Un **lakehouse** junta las dos ideas: guarda los datos en archivos abiertos y baratos, como un data lake, pero organizados en capas con esquema y calidad controlada, como un data warehouse. Usamos la arquitectura de medallón con tres capas:

| Capa | Qué contiene | Regla |
|---|---|---|
| **Bronce** | Copia fiel de las fuentes (MongoDB y NAB) | No se modifica nada; si algo sale mal, siempre se puede volver a transformar desde aquí |
| **Plata** | Datos limpios y validados | Tipos correctos, rangos válidos, sin duplicados, nulos imputados con reglas documentadas |
| **Oro** | Tablas listas para el análisis y los modelos | Cada tabla responde a un uso concreto |

Todas las tablas se guardan en **Parquet**, un formato por columnas que comprime bien, guarda los tipos de dato y lo leen pandas, PySpark y Colab. Esto será útil en el hito 6.

```mermaid
flowchart LR
    A[Simulador SimPy] --> B[(MongoDB)]
    B -- Extraer y cargar --> C[BRONCE]
    N[NAB GitHub] -- Extraer y cargar --> C
    C -- Transformar --> D[PLATA]
    D -- Transformar --> E[ORO]
    E --> F[Notebooks y modelos]
    E --> G[API y tablero]
    E --> H[KPIs de SLO]
```

## 3. ¿ETL o ELT?

| | ETL | ELT |
|---|---|---|
| Orden | Extraer → Transformar → Cargar | Extraer → Cargar → Transformar |
| Dónde se transforma | Antes de guardar, en un proceso aparte | Después de guardar, dentro del lago |
| Datos originales | Se pierden si la transformación los cambia | Quedan guardados en bronce |

Elegimos **ELT** por tres razones:
1. Guardamos el dato tal como vino. Si después cambiamos una regla de limpieza (por ejemplo, cómo imputar nulos), basta con volver a ejecutar desde bronce sin volver a simular.
2. Es más fácil auditar. Se puede comparar bronce contra plata y ver exactamente qué cambió.
3. Es el enfoque típico de los lakehouse modernos y escala bien con herramientas como PySpark.

## 4. Reglas de calidad aplicadas

### 4.1 Telemetría simulada

| Chequeo | Filas afectadas | Acción |
|---|---|---|
| Duplicados por (id_simulacion, minuto) | 0 | Eliminar la copia |
| Tasa de error, éxito o uso del pool fuera de [0, 1] | 0 | Recortar al rango |
| Variables de conteo o latencia negativas | 0 | Marcar como nulo |
| Nulos en latencia_desv | 0 | Mediana del mismo escenario y hora |
| Nulos en exito_transacciones | 0 | 1 − tasa_error |
| Escenarios con minutos faltantes | 0 | Reportar |

Los datos simulados salieron limpios, como se esperaba. Las reglas se dejan igual en el pipeline: si más adelante se generan escenarios nuevos, o el modelo recibe datos en producción, la limpieza ya está lista.

### 4.2 Dataset real (NAB)

| Chequeo | Puntos afectados | Acción |
|---|---|---|
| Valores nulos | 0 | Tratar como hueco |
| Marcas de tiempo duplicadas | 45 | Promediar en un solo punto |
| Puntos faltantes en la malla regular | 4.155 | Crear el punto vacío |
| Huecos cortos (hasta 3 puntos, 15 min) | 111 | Interpolación lineal |
| Huecos largos | 4.044 | Marcar con `hueco = 1` y excluir de la validación |

Aquí sí se nota que los datos reales necesitan limpieza. Casi todos los puntos faltantes vienen de unos pocos huecos largos. Interpolarlos sería inventar datos, así que solo se rellenan los huecos cortos.

## 5. Resultado del pipeline

Ejecución del 23/11/2026, leyendo desde MongoDB, en 17,6 segundos.

| Capa | Tabla | Filas | Columnas | Uso |
|---|---|---|---|---|
| Bronce | telemetry | 172.800 | 18 | Copia de MongoDB |
| Bronce | fallas | 289 | 8 | Copia de MongoDB |
| Bronce | escenarios | 120 | 12 | Copia de MongoDB |
| Bronce | request_logs | 223.538 | 6 | Copia de MongoDB |
| Bronce | nab_series | 137.301 | 4 | Copia del NAB |
| Bronce | nab_ventanas | 49 | 4 | Etiquetas del NAB |
| Plata | telemetria | 172.800 | 20 | Telemetría validada, con fecha real e indicador de imputación |
| Plata | fallas | 289 | 9 | Fallas validadas, con indicador de precursor |
| Plata | request_logs | 223.538 | 9 | Logs con clase de código (2xx, 4xx, 5xx) y minuto |
| Plata | nab | 141.408 | 9 | Series en malla regular, con huecos e interpolación marcados |
| Oro | telemetria_minuto | 172.800 | 20 | Base de los modelos supervisados (hitos 3 y 5) |
| Oro | incidentes | 289 | 23 | Un registro por falla: clustering, reglas de asociación y recomendador (hitos 4 y 6) |
| Oro | kpi_slo_escenario | 120 | 9 | Vista BI: disponibilidad, cumplimiento de latencia y presupuesto de error |
| Oro | nab_validacion | 137.364 | 9 | Validación del detector de anomalías con datos reales (hito 4) |

## 6. Trazabilidad y gobernanza

Cada ejecución genera dos archivos que sí se suben al repositorio:
- `datos/lake/_manifiesto.json`: fecha de ejecución, origen de los datos y, por cada tabla, la capa, las filas, las columnas, el tamaño y la **huella SHA-256** del archivo. Con la huella se puede comprobar que un modelo se entrenó exactamente con esa versión de los datos.
- `datos/lake/_reporte_calidad.csv`: cada regla de calidad, cuántas filas afectó y qué se hizo.

Las tablas Parquet no se suben a GitHub porque pesan y se pueden regenerar en cualquier momento con:

```
python -m simulador.generar_escenarios --escenarios 120 --reiniciar
python -m lakehouse.pipeline_elt
```

Como el simulador usa semillas fijas, los datos regenerados son idénticos. Esto se retoma en el hito 7, con la ficha del modelo y la gobernanza.
