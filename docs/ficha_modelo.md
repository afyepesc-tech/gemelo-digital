# Ficha del modelo: detección y anticipación de incidentes en la plataforma de pagos

**Proyecto:** Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
**Materia:** Minería de datos, Universidad San Mateo
**Integrantes:** Andres Felipe Yepes Castillo, Yurley Molina González
**Hito:** 7.4 (ficha del modelo, ética y gobernanza)
**Fecha:** diciembre de 2026

Esta ficha sigue la idea de las *model cards* (Mitchell et al., 2019): en una sola página se cuenta qué hace el modelo, con qué datos se entrenó, qué tan bien funciona, en qué casos funciona peor y para qué **no** se debe usar. La pensamos para alguien que va a operar o auditar el sistema sin haber leído todo el proyecto.

---

## 1. Qué es el sistema

No es un solo modelo, sino cuatro piezas que trabajan juntas detrás de la API (`api/servicio_modelos.py`):

| Pieza | Artefacto en producción | Qué responde | Algoritmo |
|---|---|---|---|
| Detección | `modelo_deteccion_temporal` 1.0.0 (`c1608d4f`) | ¿Hay un incidente en este minuto? | XGBoost con 47 variables temporales |
| Anticipación | `modelo_anticipacion` 1.1.0 (`a5e5d159`) | ¿Empieza un incidente en los próximos 5 minutos? | XGBoost con 47 variables temporales |
| Red de seguridad | `modelo_lof` 1.0.0 (`1e3f8b63`) | ¿Este comportamiento es raro, aunque no se parezca a ninguna falla conocida? | LOF entrenado solo con tráfico normal |
| Recomendación | `modelo_recomendador` 1.0.0 (`352621b6`) | ¿Qué acción del runbook conviene tomar? | k vecinos (k = 5) + reglas + k-means + logs |

El código entre paréntesis son los primeros 8 caracteres del SHA-256 del archivo. La API compara la huella completa con el registro (`modelos/registro/registro_modelos.json`) y no carga un archivo que no coincida.

**Cómo se combinan.** Si la detección alerta, el estado es `incidente`. Si no, pero la anticipación o LOF alertan, el estado es `riesgo`. Si nada alerta, es `normal`. LOF solo alerta cuando su puntaje supera el umbral **dos minutos seguidos** (ver la sección 7).

**Entorno:** Python 3.13.14, scikit-learn 1.9.1, XGBoost 3.4.1, pandas 3.1.1, numpy 2.5.5. Semillas: 2026 para el simulador y 42 para la partición.

## 2. Uso previsto

- **Usuarios:** el equipo de operaciones (SRE) de una plataforma de pagos. El rol `operador` de la API pide predicciones y recomendaciones; el rol `analista` solo consulta.
- **Para qué sirve:** avisar de un incidente lo antes posible (incluso antes de que empiece) y sugerir la primera acción del runbook. El sistema **apoya** la decisión del operador; no ejecuta acciones por su cuenta.
- **Entrada:** la telemetría de la plataforma agregada por minuto (demanda, latencias media y p95, desviación de la latencia, tasa de error, longitud de la cola, uso del pool de la base de datos y si es quincena). Para la detección y la anticipación hacen falta los últimos 60 minutos. El recomendador puede recibir además las líneas de log del incidente.

## 3. Usos fuera de alcance

- **No sirve para evaluar personas.** No mide el desempeño de operadores ni de equipos, y no se debe usar para eso.
- **No toma decisiones sobre clientes ni transacciones.** No bloquea pagos, no detecta fraude y no califica comercios. Si un cliente no puede pagar, la decisión de qué hacer es de una persona.
- **No es un reemplazo del monitoreo básico.** El umbral fijo (p95 > 800 ms o error > 2 % durante 2 minutos) se sigue calculando en la API como respaldo.
- **No se debe usar tal cual en una plataforma real.** Se entrenó con datos simulados. Antes de usarlo en un sistema real habría que reentrenarlo con la telemetría de ese sistema y repetir toda la evaluación (sección 8).

## 4. Datos

| Conjunto | Escenarios (días) | Uso |
|---|---|---|
| Entrenamiento | 65 | Ajustar los modelos |
| Validación | 22 | Elegir hiperparámetros y umbrales |
| Prueba | 21 (5 de quincena) | Evaluación final, se usó una sola vez |
| No vistos | 12 (4 de quincena) | Fallas de un tipo que nunca se vio al entrenar (`lentitud_pasarela`) |

- **Origen:** el simulador de colas en SimPy del proyecto (`simulador/`), con 2 workers de API, un pool de 3 conexiones a la base de datos y la pasarela del banco. Son 120 días simulados, 172.800 minutos y 289 fallas de cuatro tipos (latencia, saturación, errores del banco y lentitud de la pasarela). El 67 % de las fallas tiene un precursor.
- **Partición:** por escenario completo, no por minuto, para que un mismo día no quede repartido entre entrenamiento y prueba. Está estratificada por grupo y por quincena.
- **Desbalance:** hay un incidente activo en el 3,89 % de los minutos, y solo el 0,84 % de los minutos está en los 5 minutos previos a uno.
- **Validación externa:** la idea de detectar anomalías sin etiquetas se probó también con datos reales del NAB (Numenta Anomaly Benchmark), en el hito 4.
- **Trazabilidad:** cada versión del registro guarda la huella SHA-256 de las tablas oro con las que se entrenó (`huella_datos`), el commit de git y las versiones de las librerías.

## 5. Métricas

Medimos lo que le importa a un equipo de operaciones, por evento y no por minuto (`modelos/metricas.py`):

- **Fallas detectadas (recall de incidentes):** porcentaje de fallas con al menos una alerta entre 5 minutos antes de su inicio y su final.
- **MTTD:** minutos desde el inicio de la falla hasta la primera alerta. Si es negativo, el sistema avisó antes de que empezara.
- **Falsas alarmas por día:** alertas que empiezan en un minuto sin incidente y que no están en los 5 minutos previos a uno.
- Como métrica por minuto se reporta el PR-AUC, porque con tan pocos positivos el ROC-AUC sale optimista.

## 6. Resultados

Todas las cifras fueron recalculadas por el registro de modelos a partir de los artefactos, no copiadas a mano.

| Pieza | Conjunto | Fallas detectadas | MTTD (min) | Falsas alarmas/día | PR-AUC |
|---|---|---|---|---|---|
| Detección temporal | Prueba (49 fallas) | 100 % | 1,14 | **0,05** | 0,989 |
| Detección temporal | No vistos (26 fallas) | 100 % | 1,15 | 0,08 | 0,997 |
| Anticipación | Prueba | 98,0 % | **−0,63** | 0,52 | 0,49* |
| Anticipación | No vistos | 100 % | −1,08 | 0,33 | 0,52* |
| LOF (2 minutos) | Prueba | 98,0 % | −0,04 | 0,29 | 0,945 |
| LOF (2 minutos) | No vistos | 100 % | −0,46 | 0,00 | 0,971 |
| *Umbral fijo (referencia)* | *Prueba* | *85,7 %* | *1,48* | *1,76* | — |

\* El PR-AUC de la anticipación se mide solo en minutos sin incidente y es bajo porque anticipar es más difícil que detectar. Aun así, a nivel de evento avisa antes el 82,9 % de las fallas que tienen precursor, con unos 4 minutos de margen (hito 5).

**Recomendador:** acierta la acción en el 100 % de los incidentes de prueba desde el minuto 2. En los escenarios no vistos, a los 3 minutos, acierta el 84,6 %: de las 13 fallas nuevas, 9 se escalan correctamente como novedad y 4 se confunden con latencia. Con los logs llega al 100 % en 10 escenarios nuevos.

## 7. Análisis por subgrupos (sesgos)

En este proyecto no hay personas en los datos, así que no aplica un análisis de sesgo por género, edad u origen. El riesgo equivalente es que el sistema funcione peor en ciertos **contextos de operación**. Los comparamos con `modelos/sesgos.py`:

| Pieza | Falsas alarmas/día en quincena | Falsas alarmas/día en día normal | Fallas detectadas en quincena | Fallas detectadas en día normal |
|---|---|---|---|---|
| Umbral fijo | **5,40** | 0,62 | 84,6 % | 86,1 % |
| Detección temporal | 0,00 | 0,06 | 100 % | 100 % |
| Anticipación | 0,60 | 0,50 | 100 % | 97,2 % |
| LOF | 0,20 | 0,31 | 100 % | 97,2 % |

*Figura H7.5 – Falsas alarmas y fallas detectadas en quincena frente a día normal, y falsas alarmas por franja horaria, en el conjunto de prueba (Hito 7).* Archivo: `docs/evidencias/H7_05_sesgos_quincena.png`.

**Conclusión:** las piezas en producción no muestran una diferencia importante entre quincena y día normal. Quien sí tiene sesgo es la línea base: el umbral fijo da casi 9 veces más falsas alarmas en quincena, y además deja pasar casi la mitad de las saturaciones (53 %). El detalle y las limitaciones de este análisis están en `docs/gobernanza_etica.md`.

## 8. Limitaciones conocidas

1. **Los datos son simulados.** El simulador tiene cuatro tipos de falla con firmas bastante limpias. En una plataforma real habrá fallas mezcladas, telemetría incompleta y cambios de versión. Los resultados de 100 % se deben leer con eso en mente.
2. **Pocos días de quincena en prueba** (5 de 21). Los intervalos de confianza de la sección 7 son anchos.
3. **Deriva por crecimiento.** Si la plataforma crece un 30 %, la detección sigue encontrando todas las fallas, pero las falsas alarmas suben de 0,05 a 3,1 por día (hito 7.3). Hay que vigilar el PSI y reentrenar.
4. **La falla nueva confunde al recomendador** cuando no hay logs: 4 de 13 casos se toman como latencia.
5. **La anticipación tiene más falsas alarmas** que la detección (0,52 frente a 0,05 por día). Por eso solo pone el estado en `riesgo`, no en `incidente`.
6. **El umbral de LOF no está guardado con su regla completa.** El artefacto guarda el umbral, pero no que hacen falta 2 minutos seguidos. Esa regla vive en el código (`SEGUIDAS_ANOMALIA` en `modelos/metricas.py`). Ver el hallazgo en `docs/gobernanza_etica.md`.

## 9. Mantenimiento

- **Responsables:** los integrantes del proyecto (ver la tabla de responsabilidades en `docs/gobernanza_etica.md`).
- **Versiones:** cada cambio de un `.joblib` crea una versión nueva en el registro. Las versiones retiradas no se borran.
- **Cuándo reentrenar:** si el PSI de alguna variable pasa de 0,25, si las falsas alarmas reales superan 1 por día durante una semana, o si aparece un tipo de falla nuevo que el recomendador marque como novedad varias veces.
- **Comandos:** `python -m modelos.registro verificar`, `python -m modelos.deriva` y `python -m modelos.sesgos`.
