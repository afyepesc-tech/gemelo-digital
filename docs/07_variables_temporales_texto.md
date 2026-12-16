# Hito 5. Variables temporales, series de tiempo y minería de textos

Proyecto: Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
Integrantes: Andres Felipe Yepes Castillo, Yurley Molina González
Código: `modelos/variables_temporales.py`, `simulador/logs.py`
Notebooks: `analisis/09_anticipacion.ipynb`, `analisis/10_series_tiempo.ipynb`, `analisis/11_logs_nlp.ipynb`

## 1. Variables temporales

El primer modelo solo veía el minuto actual. A cada minuto se le agregó información de los minutos anteriores del mismo escenario. Por cada señal (latencia p95, latencia media, tasa de error, uso del pool, cola y demanda) se calculó:

| Variable | Qué captura |
|---|---|
| `rezago_1` | Valor del minuto anterior |
| `cambio_1` | Cuánto cambió frente al minuto anterior |
| `media_5`, `media_15` | Nivel reciente (medias móviles de 5 y 15 minutos) |
| `pendiente_5` | Tendencia de los últimos 5 minutos (pendiente de una recta) |
| `z_15` | Qué tan lejos está el valor de su media reciente, en desviaciones |

Además se agregaron la hora como seno y coseno (para que las 23:59 queden cerca de las 00:00) y la demanda frente a la última hora. En total se pasó de 9 a **47 variables**.

Todas usan solo el pasado y el presente, y los cálculos se reinician en cada escenario. Se verificó que ningún rezago cruce de un escenario a otro.

## 2. Anticipación del incidente (hipótesis H1)

- **Objetivo:** `incidente_5min`, es decir, que empiece una falla en los próximos 5 minutos.
- **Modelo:** XGBoost, entrenado con los minutos que todavía no están en incidente.
- **Umbral:** elegido en validación con un criterio operativo, anticipar el máximo de fallas con a lo sumo 1 falsa alarma por día.
- **Cuándo cuenta como anticipada:** si hay una alerta en los 5 minutos previos a su inicio.

**Resultados en prueba (49 fallas)**

| Modelo | Fallas avisadas antes (todas) | Con precursor | Abruptas | Minutos antes (promedio) | Falsas alarmas/día |
|---|---|---|---|---|---|
| Umbral fijo | 22,4 % | 31,4 % | 0 % | 2,45 | 1,76 |
| XGBoost de detección (hito 3) | 24,5 % | 34,3 % | 0 % | 2,58 | 0,24 |
| Anticipación sin memoria (9 variables) | 55,1 % | 77,1 % | 0 % | 3,96 | 0,57 |
| **Anticipación con variables temporales (47)** | **59,2 %** | **82,9 %** | 0 % | 3,76 | **0,52** |

En los escenarios con la falla no vista, el modelo temporal anticipa el 80 % de las fallas con precursor, con 0,33 falsas alarmas por día frente a 0,67 del modelo sin memoria.

**Detección con variables temporales (prueba)**

| Modelo | PR-AUC | F1 | Fallas detectadas | MTTD (min) | Falsas alarmas/día |
|---|---|---|---|---|---|
| XGBoost del hito 3 (9 variables) | 0,964 | 0,935 | 100 % | 0,96 | 0,24 |
| XGBoost temporal (47 variables) | **0,989** | **0,964** | 100 % | 1,14 | **0,05** |

**Sistema combinado (anticipación + detección temporal), en prueba:** detecta el 100 % de las fallas, anticipa 30 de 49, tiene un **MTTD de −0,86 minutos** y da 0,57 falsas alarmas por día.

**Análisis**
- **H1 se confirma.** Se pasó de avisar antes el 34 % de las fallas con precursor (modelo de detección) al 83 %, con una mediana de **4 minutos de anticipación** y menos de una falsa alarma por día.
- **La mayor parte de la ganancia viene de entrenar para el objetivo correcto.** Un modelo pensado para anticipar, aun sin memoria, ya llega al 77 %. Las variables temporales suman 6 puntos y, sobre todo, reducen las falsas alarmas en los escenarios no vistos.
- **Las fallas abruptas no se pueden anticipar:** 0 % con todos los métodos. Es un límite real, no del modelo. Ahí solo queda detectar rápido.
- **Las variables más usadas** por el modelo de anticipación están repartidas. Las que más pesan son el uso del pool (0,063) y la latencia media (0,062) del minuto actual, seguidas de la media de 5 minutos de la tasa de error (0,039). En conjunto, las variables temporales suman el 76 % de la importancia, y 7 de las 10 primeras son temporales (por ejemplo, el z de 15 minutos de la latencia media y la pendiente de 5 minutos del p95).
  *Corrección (hito 7.3): en la primera versión de este documento las importancias eran las del modelo de detección temporal, por un error de nombres en el notebook 09 que también hizo que se guardara el modelo equivocado como artefacto de anticipación. Se detectó al construir el registro de modelos (ver `modelos/registro/README.md`). Las métricas de anticipación de esta sección no cambian, porque se calcularon con el modelo correcto.*
- **En detección,** las variables temporales casi no cambian el recall, que ya era del 100 %, pero reducen las falsas alarmas de 0,24 a 0,05 por día (5 veces menos).

## 3. Series de tiempo

Para tener series largas y continuas, con el simulador se generaron 14 días seguidos sin fallas (para entrenar) y 4 días seguidos con 12 fallas (para probar), agregados a intervalos de 5 minutos (288 por día).

**Descomposición y autocorrelación**
- **La estacionalidad diaria explica el 93,3 % de la variación de la demanda alrededor de su tendencia.**
- **ACF de la demanda:** tiene picos cada 288 intervalos (un día).
- **ACF y PACF de la latencia:** muestran dependencia solo en los primeros rezagos.

**Pronóstico de la demanda del día siguiente (planeación de capacidad)**

| Método | MAE (solicitudes / 5 min) | MAPE | RMSE |
|---|---|---|---|
| **Holt-Winters** (aditivo, estacionalidad de 288) | **22,8** | **6,2 %** | **29,0** |
| Ingenuo estacional ("igual que ayer") | 56,0 | 11,6 % | 67,5 |

Holt-Winters reduce el error del pronóstico a casi la mitad.

**Alerta por desviación del pronóstico de la latencia (prueba, 12 fallas)**

| Método | Fallas detectadas | MTTD (min) | Falsas alarmas/día |
|---|---|---|---|
| Umbral fijo (p95 > 800 ms) | 50 % | 8,3 | 2,0 |
| Desviación frente a Holt-Winters (k = 4) | 50 % | 9,2 | 2,0 |
| Holt-Winters + ARIMA(1,0,1) sobre el residuo | 50 % | 8,3 | 2,0 |

**Análisis**
- **ARIMA no aportó sobre Holt-Winters.** La desviación del residuo fue prácticamente la misma (0,0829 en ambos casos): lo que deja Holt-Winters ya es casi ruido blanco, sin dependencia de corto plazo que modelar.
- **Una serie de una sola variable solo ve las fallas que mueven esa variable.** De las 12 fallas de prueba, 7 eran errores del banco y 4 saturaciones, que no cambian la latencia. Por eso todos los métodos se quedan en 50 %.
- Esto refuerza la conclusión del hito 3: **la detección necesita varias variables a la vez.** Las series de tiempo aportan sobre todo a la **planeación** (pronóstico de demanda) y a la construcción de variables temporales.

## 4. Minería de textos sobre los logs

**Datos**
- **Volumen:** el simulador generó **107.902 líneas de log** en 16 días con fallas, en inglés y con el formato de un servicio real. Incluyen mensajes de ruido: heartbeats, caché, reintentos y errores genéricos.
- **MongoDB:** las líneas se guardaron en la colección `logs_aplicacion`, con un **índice de texto**. Una búsqueda de "timeout bank" devuelve 9.950 líneas. Este tipo de dato semiestructurado es justo para el que sirve una base no relacional.

**Normalización y plantillas.** Se quitó la fecha y se reemplazaron números, identificadores y nombres de banco por marcadores. Las 107.902 líneas quedaron reducidas a **29 plantillas**, que es la idea detrás de algoritmos de análisis de logs como Drain.

**Clasificación del tipo de falla por minuto.**
- Cada minuto con alguna línea WARN o ERROR se convirtió en un documento (3.716 de entrenamiento y 1.188 de prueba, en escenarios distintos).
- Los documentos se representaron con **TF-IDF** de palabras y pares de palabras (vocabulario de 190 términos).

| Modelo | F1 macro (incluye "sin falla") | Exactitud | F1 del tipo de falla (minutos con falla) |
|---|---|---|---|
| Solo métricas numéricas | **0,939** | **0,976** | 0,786 |
| Texto: Naive Bayes | 0,907 | 0,963 | 0,750 |
| Texto: regresión logística | 0,891 | 0,933 | **1,000** |
| **Texto + numérico** | 0,937 | 0,966 | **1,000** |

**Términos más asociados a cada tipo** (regresión logística sobre TF-IDF):

| Tipo | Términos |
|---|---|
| Errores del banco | "upstream bank", "returned", "bad" (502 Bad Gateway) |
| Base de datos lenta | "slow query", "on table", "duration_ms" |
| Lentitud de la pasarela | "bank response", "response slow", "gateway bank" |
| Saturación | "pool", "usage high", "waiting", "connection pool" |

**Análisis**
- **El texto es el mejor para decir qué falla es.** En los minutos con falla, la regresión logística sobre TF-IDF clasificó el tipo sin errores (F1 = 1,0), mientras que las métricas numéricas confunden algunos tipos (F1 = 0,79).
- **Las métricas son mejores para decir si hay o no una falla.** El texto se confunde con el ruido de los minutos normales: un error genérico o un aviso de caché aparecen en cualquier momento.
- **Combinados dan lo mejor de los dos.** Es lo mismo que hace un equipo de guardia: las métricas avisan y los logs explican. Los términos aprendidos coinciden con lo que un ingeniero buscaría a mano, así que el modelo es interpretable.

## 5. Conclusiones del hito

1. **H1 confirmada:** con un modelo entrenado para anticipar y variables temporales, el 83 % de las fallas con precursor se avisan con unos 4 minutos de anticipación y menos de una falsa alarma por día. El sistema combinado lleva el MTTD a −0,86 minutos.
2. **Las variables temporales** también mejoran la detección: menos falsas alarmas (0,05 por día) y un PR-AUC de 0,989.
3. **Las series de tiempo** son muy útiles para pronosticar la demanda (MAPE de 6,2 % con Holt-Winters), pero una serie de una sola variable no basta para detectar todas las fallas.
4. **La minería de textos** permite diagnosticar el tipo de falla a partir de los logs con F1 = 1,0 en los minutos con falla, y se complementa con las métricas numéricas.
5. **Para el despliegue (hito 7)** se usarán el modelo de detección temporal, el de anticipación, el detector de anomalías (LOF) como red de seguridad y el clasificador de logs para sugerir la causa.
