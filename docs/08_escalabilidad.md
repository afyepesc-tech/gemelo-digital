# Hito 6. Escalabilidad con PySpark y recomendador de acciones

Proyecto: Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
Integrantes: Andres Felipe Yepes Castillo, Yurley Molina González
Código: `scripts/prueba_spark.py`, `modelos/runbook.py`, `modelos/recomendador.py`
Notebooks: `analisis/12_escalabilidad.ipynb`, `analisis/13_recomendador.ipynb`
Resultados: `modelos/resultados/h6_escalabilidad.json`, `modelos/resultados/h6_recomendador.json`

Este hito tiene dos partes. En la primera se revisa si el procesamiento del proyecto aguantaría que la plataforma creciera, comparando pandas con Apache Spark. En la segunda se cierra el ciclo de la detección: cuando hay un incidente, el sistema no solo avisa sino que **recomienda qué hacer**.

## 1. Spark en el equipo del proyecto (paso 6.1)

- **Instalación:** PySpark 4.3.0 con Java OpenJDK 17, en modo `local[*]`. En este modo Spark usa los 8 hilos del portátil (i5-1035G1, 20 GB de RAM) como si fueran un clúster pequeño.
- **Prueba:** `scripts/prueba_spark.py` arranca Spark, lee la tabla oro `telemetria_minuto` en Parquet y hace una agregación sencilla. Sirve para comprobar el entorno en cualquier PC nuevo.
- **Restricción en Windows:** sin `winutils.exe`, Spark no puede escribir archivos. Por eso en el proyecto Spark **solo lee Parquet** y trae los resultados con `collect()`. Los avisos de `winutils` y `NativeCodeLoader` que aparecen al arrancar son normales y no afectan los cálculos.

## 2. Prueba de escalabilidad: pandas frente a Spark (paso 6.2)

**Pregunta.** Todo el proyecto se procesó con pandas, que trabaja en la memoria de un solo computador. Si la plataforma creciera (más servicios, más días o telemetría por segundo), ¿seguiría alcanzando?

**Experimento.** La misma tarea se ejecutó con pandas y con Spark sobre la telemetría multiplicada ×1, ×5, ×10, ×25 y ×50. La copia más grande tiene 8,64 millones de minutos, lo que equivale a unos 6.000 días de operación. La tarea es una que el proyecto sí hace:
1. **Variables temporales** por escenario: rezago, cambio y medias móviles de 5 y 15 minutos de la latencia p95, la tasa de error y el uso del pool. Son ventanas por escenario ordenadas por minuto. En Spark se escriben con `Window.partitionBy("id_simulacion").orderBy("minuto")`.
2. **KPIs de SLO por escenario:** minutos, disponibilidad, % del tiempo en incidente y p95 promedio.

El tiempo se midió hasta tener el resultado final. Spark usa evaluación perezosa: primero arma un plan y solo calcula cuando se le pide un resultado, por eso el tiempo se cuenta hasta el `collect()`.

**Resultados**

| Factor | Filas | pandas (s) | Spark (s) | Spark / pandas | Memoria de la tabla en pandas |
|---|---|---|---|---|---|
| ×1 | 172.800 | 0,16 | 4,58 | 27,8 | 12 MB |
| ×5 | 864.000 | 1,36 | 12,36 | 9,1 | 60 MB |
| ×10 | 1.728.000 | 3,20 | 15,25 | 4,8 | 121 MB |
| ×25 | 4.320.000 | 9,49 | 33,23 | 3,5 | 305 MB |
| ×50 | 8.640.000 | 19,16 | 65,94 | 3,4 | 612 MB |

**Control de calidad.** Los dos motores calculan lo mismo. La suma de las medias móviles difiere en menos de 1e-13 en términos relativos, que es solo el redondeo de los números decimales.

**Análisis**
- **En un solo portátil, pandas es más rápido en todos los tamaños.** Con 8,64 millones de filas tarda 19,2 s y Spark 65,9 s. Lo reportamos tal cual: con estos volúmenes no vale la pena usar Spark en un solo equipo.
- **La diferencia se cierra a medida que crecen los datos.** Con la tabla original Spark es 28 veces más lento, porque casi todo su tiempo se va en arrancar procesos, planear y repartir el trabajo. Con ×50 la diferencia baja a 3,4 veces.
- **El crecimiento de cada motor es distinto.** Al multiplicar los datos por 50, el tiempo de pandas crece unas 116 veces (más que proporcional, por el ordenamiento y las ventanas por grupo), mientras que el de Spark crece unas 14 veces. Su rendimiento pasa de 38 mil a 131 mil filas por segundo, porque el costo fijo se reparte entre más datos. El de pandas baja de 1,05 millones a 451 mil filas por segundo.
- **El verdadero límite de pandas es la memoria.** Con ×50 la tabla de 7 columnas ocupa 612 MB. Si la telemetría fuera **por segundo** en lugar de por minuto, serían unos 518 millones de filas, alrededor de 37 GB solo para esas columnas. Eso no cabe en los 20 GB del portátil. Spark puede trabajar por particiones, pasar a disco y, sobre todo, crecer a un clúster sin cambiar el código.

**Conclusión de la parte 1.** Para el tamaño actual del proyecto, pandas es la herramienta correcta y lo seguiremos usando. Spark queda listo y probado para cuando los datos ya no quepan en memoria: el código con ventanas por escenario ya está escrito y da los mismos resultados.

## 3. Recomendador de acciones del runbook (paso 6.3)

Con los modelos de los hitos 3 a 5 ya sabemos detectar y anticipar los incidentes. Faltaba responder lo que se pregunta el ingeniero de guardia cuando suena la alerta: **¿y ahora qué hago?**

### 3.1 El runbook

Primero se necesitaba algo que recomendar. Se definió un runbook con una acción por tipo de falla, pensada a partir de cómo se modeló cada falla en el simulador. Quedó en `modelos/runbook.py` para que la API del hito 7 lo pueda usar.

| Código | Tipo de falla | Acción principal | Responsable | Prioridad |
|---|---|---|---|---|
| RB-01 | Latencia (BD lenta) | Revisar consultas lentas y desviar lecturas a la réplica | DBA de turno | P2 |
| RB-02 | Errores de la pasarela (502) | Activar reintentos con espera (circuit breaker) y abrir caso con el banco | Integraciones | P1 |
| RB-03 | Saturación del pool de la BD | Liberar conexiones y reiniciar el proceso que las retiene | SRE de turno | P1 |
| RB-04 | Lentitud de la pasarela (504) | Bajar el timeout, encolar pagos y conmutar al banco de respaldo | Integraciones | P1 |
| RB-00 | Desconocido | Escalar al comandante de incidentes y diagnosticar a mano | Comandante de incidentes | P1 |

Cada entrada tiene además los pasos a seguir y la forma de verificar que el problema se resolvió (por ejemplo, "tasa de error < 2 % durante 5 minutos").

### 3.2 Cómo funciona

La idea es la de los **k vecinos más cercanos**: si un incidente nuevo se parece a incidentes pasados, lo más probable es que la solución sea la misma.

- **Síntomas:** por cada una de las 4 señales (latencia p95, tasa de error, uso del pool y cola) se calculan el máximo, la media y la subida frente a los 5 minutos anteriores. Son 12 variables, las mismas del clustering del hito 4. Como al empezar un incidente solo se conocen sus primeros minutos, los síntomas se calculan con **1, 2, 3 o 5 minutos observados**, y también con el incidente completo. Con el incidente completo, la función da exactamente lo mismo que la tabla `oro.incidentes` (diferencia 0).
- **Base de incidentes:** los 214 incidentes de los escenarios de entrenamiento y validación.
- **Voto entre cuatro fuentes:**

| Fuente | Origen | Peso |
|---|---|---|
| k vecinos más cercanos (k = 5, ponderados por distancia) | este hito | 0,5 |
| Reglas de diagnóstico | reglas de asociación del hito 4 | 0,2 |
| Grupo de k-means de incidentes | clustering del hito 4 | 0,2 |
| Clasificador de logs TF-IDF, minuto a minuto | minería de textos del hito 5 (si hay logs) | 0,6 × su probabilidad |

  Los logs pesan más porque en el hito 5 el texto identificó el tipo de falla con F1 = 1,0.
- **Incidentes nuevos.** El recomendador no tiene por qué saberlo todo, y es mejor que lo reconozca. Si la distancia al vecino más cercano supera el cuantil 99 de las distancias dentro de la base, el incidente se marca como **nuevo** y se recomienda escalar (RB-00). Lo mismo pasa si los logs señalan con seguridad (probabilidad ≥ 0,8) una causa que no está en la base; en ese caso se sugiere el runbook que indican los logs, para que el operador lo confirme antes de ejecutarlo.
- **Explicación.** Cada recomendación trae los 5 incidentes parecidos con su distancia, la regla que se cumplió, el grupo de k-means y lo que dicen los logs. Así el operador sabe por qué se le recomienda algo.

**Ejemplo de salida** (incidente de saturación en prueba, con 3 minutos observados):

```
-> RB-03 (saturacion, confianza 1.00, prioridad P1): Liberar conexiones del pool de la BD y reiniciar el proceso que las retiene
   responsable: SRE de turno | novedad: False (distancia 0.424 / umbral 1.17)
   - regla: pool BD saturado (> 90 %) -> saturacion (conf. 1,00)
   - k-means: grupo 6 (saturacion)
   vecinos: esc_0096#1 saturacion (d=0.424), esc_0008#2 saturacion (d=0.825), ...
```

### 3.3 Elección de k

Con la base de entrenamiento y evaluando en validación (3 minutos observados), los vecinos aciertan el tipo del 100 % de los incidentes **con cualquier k** entre 1 y 15. Se dejó k = 5, porque con k = 1 un solo incidente raro decide todo.

El acierto combinado en validación fue de 90,4 %. La diferencia se debe a 5 saturaciones muy fuertes que quedaron más lejos que el umbral y se mandaron a escalar: en los 162 incidentes de entrenamiento no había saturaciones tan severas. Escalar no hace daño, pero es más lento que actuar directo. Con la base completa (entrenamiento + validación) esto ya no pasó en prueba.

### 3.4 Resultados

**Acción correcta según los minutos observados**

| Minutos observados | Prueba (49 fallas conocidas) | No vistos (26 fallas, 13 nuevas) | Fallas nuevas que se escalan | Conocidas mandadas a escalar |
|---|---|---|---|---|
| 1 | 95,9 % | 57,7 % | 3 de 13 | 0 |
| 2 | **100 %** | 73,1 % | 6 de 13 | 0 |
| **3 (punto de operación)** | **100 %** | **84,6 %** | **9 de 13** | 0 |
| 5 | 100 % | 92,3 % | 11 de 13 | 0 |
| Incidente completo | 100 % | 92,3 % | 11 de 13 | 0 |

En los escenarios no vistos, lo correcto para las fallas de tipo conocido es su runbook, y para la falla nueva (`lentitud_pasarela`) es escalar, porque la base nunca la ha visto.

**Cada fuente por separado** (prueba, 3 minutos): vecinos 100 %, k-means 93,9 %, reglas 53,1 %. La recomendación ingenua (siempre la acción del tipo más frecuente) acierta el 30,6 %.

**Aprendizaje con el postmortem.** El último paso de RB-00 es agregar el incidente a la base con su causa real. Para medirlo se tomó cada escenario no visto por separado: se agregaron a la base las fallas nuevas de los otros 11 y se probó en el que quedó por fuera. El acierto queda en 80,8 %. 8 de las 13 fallas nuevas ya reciben su runbook propio (RB-04), pero 5 se recomiendan como latencia.

**Prueba con escenarios nuevos y con logs.** Los logs de texto solo existen para los escenarios del hito 5, así que se simularon **10 escenarios nuevos** con semillas que no se habían usado (9000 en adelante). Tienen 33 fallas de los cuatro tipos. Para cada falla se usaron los síntomas y los logs WARN/ERROR de sus primeros 3 minutos.

| | Acción correcta |
|---|---|
| Sin logs | 84,8 % (las 24 conocidas bien; de las 9 nuevas, 4 se escalan y 5 se confunden con latencia) |
| **Con logs** | **100 %** (las 9 nuevas reciben RB-04) |

**Análisis**
- **A los 3 minutos ya se sabe qué hacer.** Desde el segundo minuto el recomendador acierta la acción del 100 % de las fallas conocidas, y nunca manda a escalar una falla conocida en prueba. Se eligió 3 minutos como punto de operación: esperar a 5 minutos reconoce 2 fallas nuevas más, pero retrasa la acción 2 minutos en **todos** los incidentes. Es una decisión de negocio y la dejamos anotada.
- **Los vecinos hacen casi todo el trabajo**, y las reglas y el k-means sirven sobre todo para explicar la recomendación. Las reglas solas aciertan poco porque se minaron con el incidente completo y con umbrales fijos: muchos incidentes no cumplen ninguna y entonces no votan.
- **La falla nueva es el caso difícil.** Al principio, la lentitud del banco se parece a una base de datos lenta: las dos suben la latencia y llenan la cola de la API. Con solo números, 4 de las 13 se confunden con latencia a los 3 minutos. RB-01 no resolvería el problema, aunque su último paso (escalar si no baja en 5 minutos) limita el daño.
- **Los logs resuelven esa confusión.** El clasificador de texto reconoce los timeouts del banco (504), y como esa causa no existe en la base, el recomendador la trata como incidente nuevo y sugiere RB-04. Es la misma conclusión del hito 5: los números sirven para saber **que** hay una falla, y los logs para saber **cuál**.

**Lo que no salió del todo bien**
- Los números solos, a los 3 minutos, no distinguen 4 de las 13 fallas nuevas, y el postmortem con 12 ejemplos tampoco alcanza para separarlas.
- El umbral de novedad (cuantil 99) **no se pudo ajustar con datos**, porque en validación no hay fallas nuevas. Se fijó desde antes.
- Hay dos fuentes que sí habían visto la falla nueva:
  - el **clasificador de logs**, entrenado en el hito 5 con ejemplos de `lentitud_pasarela`;
  - el **k-means**, ajustado con los 289 incidentes, incluidos los de prueba y los no vistos.

  Por eso los vecinos son la medida más limpia de lo que se generaliza. Ellos solos aciertan el 100 % en prueba.
- El runbook es una propuesta nuestra a partir del simulador. No viene de un equipo real de operaciones.

## 4. Conclusiones del hito

1. **Escalabilidad:** en un solo portátil, pandas es entre 3,4 y 28 veces más rápido que Spark para el tamaño del proyecto. Los dos dan los mismos resultados. Spark escala mejor (su tiempo crece 14 veces cuando los datos crecen 50, frente a 116 veces en pandas) y es la opción cuando los datos no quepan en memoria, por ejemplo con telemetría por segundo.
2. **Recomendador:** con 3 minutos de incidente elige la acción correcta del runbook en el 100 % de las fallas conocidas de prueba, y en escenarios nuevos con logs acierta el 100 % de las fallas, incluida la falla no vista.
3. **Reutilización:** el recomendador junta lo construido en los hitos anteriores (reglas de asociación, clustering y minería de textos) en una sola salida útil para operación, con explicación incluida.
4. **Para el hito 7:** el recomendador quedó guardado en `modelo_recomendador.joblib` (ignorado por git, se regenera con el notebook 13). Devuelve una estructura lista para un endpoint de la API: código del runbook, acción, responsable, prioridad, confianza, si es un incidente nuevo, vecinos y explicación.

## 5. Evidencias

- Figura H6.1 – Tiempo y rendimiento de pandas frente a Spark según el tamaño de los datos (Hito 6). `docs/evidencias/H6_01_escalabilidad.png`
- Figura H6.2 – Acierto del recomendador según los minutos observados del incidente, en prueba y en escenarios no vistos (Hito 6). `docs/evidencias/H6_02_recomendador_minutos.png`
- Figura H6.3 – Runbook recomendado para cada tipo de falla con 3 minutos observados (Hito 6). `docs/evidencias/H6_03_matriz_recomendador.png`
- Figura H6.4 – Aporte de los logs al recomendador en 10 escenarios nuevos (Hito 6). `docs/evidencias/H6_04_recomendador_logs.png`
