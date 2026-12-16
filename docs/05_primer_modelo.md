# Hito 3. Primer modelo

Proyecto: Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
Integrantes: Andres Felipe Yepes Castillo, Yurley Molina González
Notebooks: `analisis/03_modelos_regresion.ipynb`, `analisis/04_modelos_arboles.ipynb`, `analisis/05_evaluacion_prueba.ipynb`
Código: `modelos/preparacion.py`, `modelos/metricas.py`, `modelos/datos.py`

## 1. Planteamiento

- **Problema:** clasificación binaria. ¿El minuto actual está dentro de un incidente? (`incidente_actual`)
- **Variables (9), solo del minuto actual:** solicitudes por minuto, latencia media, p95 y desviación, tasa de error, longitud de la cola, uso del pool de la base de datos, hora y quincena. Se dejó fuera `exito_transacciones` por ser casi la misma información que `tasa_error` (Spearman −0,97). Las variables temporales (tendencias, rezagos) se agregan en el hito 5, para poder medir cuánto aportan.
- **Línea base:** la alerta por umbral fijo definida en la Fase 1 (p95 > 800 ms o error > 2 % durante 2 minutos seguidos).

## 2. Partición sin fuga de datos

| Conjunto | Escenarios | Minutos | % en incidente | % quincena | Uso |
|---|---|---|---|---|---|
| Entrenamiento | 65 | 93.600 | 3,95 % | 27,7 % | Ajustar los modelos |
| Validación | 22 | 31.680 | 3,94 % | 27,3 % | Elegir hiperparámetros y umbrales |
| Prueba | 21 | 30.240 | 3,74 % | 23,8 % | Evaluación final (se usó una sola vez) |
| No visto | 12 | 17.280 | 3,70 % | 33,3 % | Generalización a una falla nueva |

- Se partió por **escenarios completos**, no por filas: los minutos de un mismo día están relacionados y repartirlos dejaría pasar información de la prueba al entrenamiento.
- La partición se estratificó por grupo y tipo de día y es reproducible (semilla 42, `modelos/artefactos/particion.json`).
- El escalador se ajustó solo con entrenamiento.
- El desbalance (un minuto de incidente por cada 24 normales) se compensó con pesos por clase: `class_weight` en scikit-learn y `scale_pos_weight` en XGBoost.

## 3. Métricas

- **Por minuto:** precisión, recall, F1 y PR-AUC. Se usó PR-AUC y no exactitud, porque con 96 % de minutos normales un modelo que nunca avise tendría 96 % de exactitud.
- **Por evento (visión SRE):**
  - **Recall de incidentes:** porcentaje de fallas con al menos una alerta.
  - **MTTD:** minutos desde el inicio de la falla hasta la primera alerta.
  - **Falsas alarmas por día:** alertas que empiezan fuera de un incidente y no son previas a uno.
  - Una alerta en los 5 minutos previos a una falla cuenta como **anticipación**, no como falsa alarma.

## 4. Regresión y regularización

**Regresión logística.** Se compararon el modelo sin regularización, L2 y L1 con C entre 0,0001 y 100.
- Con C muy pequeño el modelo queda demasiado restringido: el PR-AUC baja hasta 0,86 con L1 y C = 0,0001.
- Desde C ≈ 0,1 se estabiliza en torno a 0,968.
- Por parsimonia se eligió el modelo más regularizado dentro de una tolerancia de 0,002 en PR-AUC: **L1 con C = 0,1**.
- Sin regularización, `latencia_p95` sale con coeficiente negativo, un efecto de su colinealidad con `latencia_media` y `latencia_desv`. La regularización reduce esa inestabilidad.

**Regresión de la latencia p95 del minuto siguiente.** El objetivo se trabajó en escala logarítmica.
- Ganó **Lasso con alpha = 0,01**: RMSE de 255 ms, MAE de 65 ms y R² de 0,835 en validación.
- Lasso puso en cero 5 de las 9 variables, un buen ejemplo de selección de variables con L1.
- El error crece mucho justo cuando empieza una falla, porque el modelo solo ve el minuto actual. Esa diferencia entre lo esperado y lo real se aprovechará como señal en el hito 5.

## 5. Árboles, Random Forest y XGBoost

- **Sobreajuste del árbol.** Al aumentar la profundidad, el PR-AUC de entrenamiento sigue subiendo, pero el de validación se estanca. Exigir un mínimo de muestras por hoja lo controla.
- **Árbol legible.** El árbol de profundidad 3 da reglas fáciles de explicar. Una de ellas: con más de 326 solicitudes por minuto (pico de quincena), un uso moderado del pool **no** se considera incidente. Es justo la distinción que el umbral fijo no sabe hacer.
- **Mejores configuraciones en validación:**

| Modelo | Configuración | PR-AUC |
|---|---|---|
| Árbol de decisión | profundidad 12 | 0,960 |
| Random Forest | 200 árboles, profundidad 14 | 0,971 |
| XGBoost | profundidad 3, 300 árboles | 0,973 |

- **Importancia por permutación (XGBoost):** la tasa de error (0,276) y el uso del pool de la base de datos (0,248) concentran casi toda la importancia. Les sigue la latencia media (0,027). La hora y la quincena casi no aportan por sí solas.

## 6. Resultados en el conjunto de prueba

21 escenarios y 49 fallas que ningún modelo había visto.

| Modelo | PR-AUC | Precisión | Recall (min) | F1 | Fallas detectadas | MTTD (min) | Falsas alarmas/día |
|---|---|---|---|---|---|---|---|
| Umbral fijo | — | 0,910 | 0,769 | 0,834 | 85,7 % | 1,48 | 1,76 |
| Regresión logística | 0,963 | 0,965 | 0,902 | 0,932 | 100 % | 1,27 | 1,14 |
| Árbol de decisión | 0,942 | 0,961 | 0,901 | 0,930 | 98,0 % | 0,48 | 0,62 |
| Random Forest | **0,966** | 0,960 | **0,912** | 0,935 | 100 % | **0,45** | 0,43 |
| **XGBoost** | 0,964 | **0,975** | 0,898 | 0,935 | 100 % | 0,96 | **0,24** |

### 6.1 Criterios de éxito de la Fase 1

| Criterio | Umbral fijo | Logística | Árbol | Random Forest | XGBoost |
|---|---|---|---|---|---|
| Recall de incidentes ≥ 85 % | ✔ (por poco) | ✔ | ✔ | ✔ | ✔ |
| Precisión ≥ 70 % | ✔ | ✔ | ✔ | ✔ | ✔ |
| Falsas alarmas ≤ 2 por día | ✔ | ✔ | ✔ | ✔ | ✔ |
| MTTD menor que el umbral fijo | — | ✔ | ✔ | ✔ | ✔ |

### 6.2 Intervalos de confianza (bootstrap de escenarios, 500 réplicas)

| Modelo | Fallas detectadas | MTTD (min) | Falsas alarmas/día |
|---|---|---|---|
| Umbral fijo | 0,71 – 0,96 | 0,88 – 1,96 | 0,45 – 3,52 |
| Regresión logística | 1,00 – 1,00 | 0,78 – 1,68 | 0,74 – 1,64 |
| Árbol de decisión | 0,93 – 1,00 | −0,13 – 1,07 | 0,33 – 1,05 |
| Random Forest | 1,00 – 1,00 | −0,17 – 1,07 | 0,14 – 0,76 |
| XGBoost | 1,00 – 1,00 | 0,45 – 1,43 | 0,05 – 0,48 |

El intervalo del umbral fijo es muy ancho: sus falsas alarmas dependen mucho de cuántos días de quincena caigan en la muestra. Los modelos de árboles son mucho más estables. En el MTTD, el árbol y el Random Forest llegan a valores negativos en algunas réplicas, porque a veces avisan antes de que empiece la falla.

### 6.3 ¿Dónde está la diferencia?

**Fallas detectadas por tipo (prueba):**

| Tipo (n) | Umbral fijo | Logística | Árbol | Random Forest | XGBoost |
|---|---|---|---|---|---|
| Errores (14) | 100 % | 100 % | 92,9 % | 100 % | 100 % |
| Latencia (20) | 100 % | 100 % | 100 % | 100 % | 100 % |
| Saturación (15) | **53,3 %** | 100 % | 100 % | 100 % | 100 % |

**Falsas alarmas por día según el tipo de día:**

| Modelo | Día normal | Quincena |
|---|---|---|
| Umbral fijo | 0,63 | **5,40** |
| Regresión logística | 1,44 | 0,20 |
| Árbol de decisión | 0,75 | 0,20 |
| Random Forest | 0,56 | 0,00 |
| XGBoost | 0,31 | 0,00 |

Estas dos tablas explican toda la mejora:
1. Los modelos **detectan las saturaciones silenciosas**, que no pasan los 800 ms ni el 2 % de error pero sí llenan el pool de conexiones. El umbral fijo se pierde la mitad.
2. Los modelos **no se confunden con la quincena**. El umbral fijo da 5,4 falsas alarmas por día en quincena porque la latencia sube con la demanda; los modelos de árboles dan 0, porque aprenden que un p95 alto con mucha demanda es normal.

### 6.4 Falla no vista (12 escenarios con `lentitud_pasarela`)

| Modelo | Fallas detectadas | MTTD (min) | Falsas alarmas/día |
|---|---|---|---|
| Umbral fijo | 88,5 % | 0,96 | 1,25 |
| Regresión logística | 100 % | 0,85 | 1,25 |
| Árbol de decisión | 100 % | 0,46 | 0,42 |
| Random Forest | 100 % | 0,00 | 0,25 |
| XGBoost | 100 % | 0,81 | 0,17 |

Todos los modelos detectaron el 100 % de las fallas `lentitud_pasarela`, aunque nunca la vieron en el entrenamiento. La razón es que sus síntomas (latencia muy alta y timeouts) se parecen a los de fallas conocidas. Es una buena noticia, pero con matices: una falla nueva con síntomas realmente distintos podría pasar desapercibida. Por eso en el hito 4 se agrega un detector de anomalías no supervisado, que no depende de las fallas conocidas.

## 7. Modelo elegido

Se elige **XGBoost** como modelo principal para el despliegue:
- Detecta el 100 % de las fallas, en prueba y en los escenarios no vistos.
- Tiene la **menor cantidad de falsas alarmas** (0,24 por día, 7 veces menos que el umbral fijo) y el intervalo de confianza más estrecho (0,05 – 0,48).
- Tiene la **mayor precisión** (97,5 %): cuando avisa, casi siempre es un incidente real. Esto reduce la fatiga de alertas del equipo de guardia.

Su desventaja frente a Random Forest es el MTTD (0,96 frente a 0,45 minutos). Random Forest queda como alternativa si se prioriza detectar unos segundos antes, a cambio de casi el doble de falsas alarmas.

## 8. Limitaciones

- Los datos son simulados. Las fallas fuertes son relativamente fáciles de separar, así que las métricas son optimistas frente a un sistema real. La validación con datos reales del NAB se hace en el hito 4.
- Con 21 escenarios de prueba hay incertidumbre; por eso se reportan intervalos de confianza.
- El primer modelo solo **detecta**: mira el minuto actual y no anticipa. La anticipación (`incidente_5min`) con variables temporales es el objetivo del hito 5 y de la hipótesis H1.
