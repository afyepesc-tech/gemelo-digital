# Postmortems (Hito 7.5)

**Proyecto:** Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
**Materia:** Minería de datos, Universidad San Mateo
**Integrantes:** Andres Felipe Yepes Castillo, Yurley Molina González
**Fecha:** diciembre de 2026

Un postmortem es el documento que se escribe después de un incidente para entender qué pasó y qué cambiar para que no se repita. Seguimos el formato **sin culpables** (*blameless*) que se usa en SRE: la pregunta no es "¿quién se equivocó?" sino "¿qué permitió que pasara?".

Incluimos dos casos que se complementan:

- **INC-2026-001:** un incidente de la **plataforma de pagos** (simulada), reconstruido minuto a minuto con los modelos reales. Muestra el sistema funcionando bien donde la alerta tradicional falla.
- **INC-2026-002:** un incidente **real** del propio sistema de minería de datos, que ocurrió durante el proyecto. Muestra que el sistema también puede fallar, y cómo lo encontramos.

Al final queda una plantilla para los próximos postmortems.

---

## INC-2026-001 · Saturación del pool de la base de datos en quincena

| Campo | Valor |
|---|---|
| Escenario | `esc_0015`, conjunto de prueba (el modelo nunca vio este día), **día de quincena** |
| Inicio y fin | 18:20 a 18:52 (33 minutos) |
| Tipo de falla | Saturación: una fuga de conexiones que llena el pool de la BD (3 conexiones) |
| Severidad | P1 |
| Detectado por | Anticipación y LOF a las **18:14** (6 minutos antes del inicio); detección a las 18:21 |
| El umbral fijo | **No se disparó en ningún momento** |
| Acción recomendada | RB-03, liberar las conexiones del pool y reiniciar el proceso que las retiene |

### Resumen

A las 18:20 de un día de quincena, con unas 210 solicitudes por minuto (en prueba, un día normal promedia 91 y uno de quincena 169), un proceso empezó a retener conexiones del pool de la base de datos. El uso del pool pasó del 13 % promedio a un 72 % promedio durante el incidente, con un máximo del 86 %. La alerta tradicional no se enteró, porque la latencia p95 nunca pasó de 800 ms (máximo 759 ms) y la tasa de error se quedó por debajo del 1 %.

El sistema de minería de datos sí lo vio, y antes de que empezara: la anticipación y LOF pusieron el estado en `riesgo` a las 18:14, la detección lo marcó como `incidente` a las 18:21 y el recomendador sugirió la acción correcta (RB-03) desde el minuto 2.

### Impacto

- **Visible para los clientes: bajo.** La latencia y los errores se mantuvieron dentro de los límites, aunque la cola de la API tuvo picos.
- **Riesgo: alto.** Con el pool al 86 %, la plataforma quedó a menos de una conexión de agotarlo. Si eso pasa en hora pico de quincena, los pagos se quedan esperando una conexión y empiezan los timeouts.
- **SLO del día:** ese día no se cumplió el SLO (disponibilidad 99,09 % frente a 99,5 %; presupuesto de error usado: 182 %). Hubo tres fallas en el día, con 99 minutos de incidente en total; esta aportó 33.

### Línea de tiempo

| Hora | Qué pasó | Qué vio el sistema |
|---|---|---|
| 18:00–18:12 | Tráfico de quincena, unas 210 solicitudes/min. Pool entre 6 % y 17 % | Todo `normal` |
| **18:13** | **Precursor:** el pool salta a 42 % sin que haya más tráfico | La probabilidad de anticipación sube a 0,62; el puntaje de LOF pasa su umbral (2,54 frente a 1,64) |
| **18:14** | El pool sigue en 42 % | **Anticipación: 0,99 → alerta. LOF: segundo minuto seguido → alerta.** Estado `riesgo` |
| 18:15–18:19 | El pool oscila entre 33 % y 50 % | La probabilidad de detección sube poco a poco (0,02 → 0,80), todavía bajo su umbral (0,89) |
| **18:20** | **Inicio del incidente** (según la etiqueta del simulador) | La recomendación en el minuto 1 es RB-00: con un solo minuto no reconoce el patrón y marca novedad |
| **18:21** | El pool sube a 56 % | **Detección: 0,996 → estado `incidente`.** En el minuto 2, el recomendador dice **RB-03** (saturación), con confianza 1,0 |
| 18:22–18:51 | El pool se mantiene entre 67 % y 86 %; la cola tiene picos de hasta 0,5; p95 entre 480 y 760 ms | `incidente` todo el tiempo; RB-03 en los minutos 2 y 3 |
| 18:25 | Máximo de la latencia p95 en el incidente: 759 ms | El umbral fijo sigue sin alertar (le faltan 41 ms) |
| 18:50 | Máximo del pool: 86 % | — |
| **18:52** | **Fin del incidente.** El pool baja a 33 % y luego a 8 % | La detección baja a 0,05 en el minuto siguiente; todo vuelve a `normal` a las 18:53 |

*Figura H7.6 – Línea de tiempo del incidente INC-2026-001 (saturación en quincena, `esc_0015`): latencias, pool y cola, probabilidades de los modelos y carriles de alertas frente al incidente real (Hito 7).* Archivo: `docs/evidencias/H7_06_linea_tiempo_incidente.png`. Datos: `modelos/resultados/h7_postmortem_esc_0015_3.json`.

> En el simulador la falla termina sola cuando se cumple su duración programada. En una plataforma real, el fin dependería de que el operador aplicara RB-03. La línea de tiempo muestra lo que el sistema **habría permitido** hacer: con el aviso de las 18:14, el operador tenía 6 minutos para revisar el pool antes de que empezara el incidente.

### Causa raíz

**Causa directa:** un proceso que no libera sus conexiones a la base de datos (la falla de "saturación" del simulador, `simulador/fallas.py`).

**Por qué la alerta tradicional no la vio** (los 5 porqués):

1. ¿Por qué no alertó el umbral fijo? Porque la latencia p95 nunca pasó de 800 ms ni el error del 2 %.
2. ¿Por qué no subió la latencia si el pool estaba casi lleno? Mientras quede alguna conexión libre, las solicitudes esperan poco. Con un uso promedio del 72 % (unas 2 de las 3 conexiones ocupadas), casi siempre había una disponible; la espera solo se nota en los picos de la cola.
3. ¿Por qué el umbral no mira el pool? Porque se diseñó con las dos señales clásicas, latencia y error, que son las que siente el cliente.
4. ¿Por qué eso es un problema? Porque la saturación es una falla que **se acumula**: cuando por fin sube la latencia, ya no queda margen.
5. ¿Por qué no se ajustó antes? Porque nadie había medido el desempeño del umbral por tipo de falla. Lo mostramos en el hito 3: el umbral detecta solo el 53 % de las saturaciones.

### Qué salió bien

- La **anticipación** cumplió su función: avisó 6 minutos antes, gracias al precursor (el salto del pool a las 18:13).
- **LOF**, que nunca vio una falla etiquetada, avisó al mismo tiempo. Las dos señales independientes coincidieron, lo que da más confianza.
- La **detección** no se apresuró: esperó a que el patrón fuera claro (18:21) y por eso tiene tan pocas falsas alarmas.
- El **recomendador** dio la acción correcta desde el minuto 2.
- No hubo **sesgo de quincena**: la carga alta de ese día no generó falsas alarmas.

### Qué salió mal o se puede mejorar

- **El umbral fijo no sirve para esta falla.** Si el equipo dependiera solo de él, no habría tenido ninguna alerta.
- **El recomendador en el minuto 1 dijo "desconocido".** No es grave (lo correcto es escalar si no sabe), pero un operador apurado podría declarar un P1 innecesario. El runbook ya dice que hay que volver a pedir la recomendación en el minuto 2.
- **El estado `riesgo` no dice por qué.** El operador ve `riesgo` pero no que la causa es el pool. Habría que mostrar las variables que más empujaron la predicción.

### Acciones

| # | Acción | Tipo | Responsable | Estado |
|---|---|---|---|---|
| 1 | Agregar a la regla tradicional una condición sobre el pool (> 70 % durante 3 minutos), como respaldo si los modelos fallan | Prevenir | SRE | Propuesta |
| 2 | Documentar en el runbook que en saturación el p95 puede seguir normal y que se le cree al modelo | Mitigar | Equipo del proyecto | ✔ Hecho (`docs/runbook.md`, RB-03) |
| 3 | Documentar que la recomendación del minuto 1 puede ser RB-00 y que hay que repetirla en el minuto 2 | Mitigar | Equipo del proyecto | ✔ Hecho (`docs/runbook.md`, sección 3) |
| 4 | Mostrar en la API y el tablero las 3 variables que más pesan en cada alerta de `riesgo` | Detectar | Científico de datos | Pendiente |
| 5 | Agregar un detector de fugas en el código del worker (conexiones abiertas por más de N segundos) | Prevenir | Desarrollo | Fuera del alcance del proyecto |

---

## INC-2026-002 · LOF funcionaba en producción con una regla distinta a la validada

| Campo | Valor |
|---|---|
| Sistema afectado | API de incidentes, componente LOF (`modelo_lof` 1.0.0) |
| Período | Desde el registro del modelo (28 de noviembre de 2026) hasta la corrección (3 de diciembre de 2026) |
| Severidad | P3: no hubo usuarios reales, pero en producción habría sido P2 por la fatiga de alertas |
| Detectado por | El análisis de sesgos del hito 7.4 (`modelos/sesgos.py`) |
| Corrección | Commit `a4da1ce` (Hito 7.4) |

### Resumen

En el hito 4, LOF se validó con la regla "alertar si el puntaje supera el umbral **dos minutos seguidos**". Con esa regla detecta el 98 % de las fallas con 0,29 falsas alarmas por día. Pero el archivo del modelo solo guarda el umbral, no los dos minutos. Cuando en el hito 7 escribimos la API y el registro, aplicamos el umbral sobre **un solo minuto**. Con eso, LOF daba **8,95 falsas alarmas por día**: la API ponía el estado en `riesgo` unas nueve veces al día sin motivo.

### Impacto

- En la API, unas 9 alertas falsas de `riesgo` por día. En un equipo real eso es fatiga de alertas: después de unos días, nadie mira el estado `riesgo`, y se pierde justamente el aviso anticipado que hace valioso al sistema (ver INC-2026-001).
- El registro de modelos guardó la cifra de 8,95 como métrica oficial de LOF, en contradicción con el documento del hito 4, y nadie lo notó.
- Las métricas reportadas en el hito 4 **no estaban mal**: se calcularon con la regla correcta. Lo que estaba mal era el uso.
- El tablero no usa LOF, así que sus capturas no se vieron afectadas.

### Línea de tiempo

| Fecha | Qué pasó |
|---|---|
| Hito 4 | El notebook 06 valida LOF con `alertas(..., seguidas=2)` y guarda `modelo_lof.joblib` con el umbral, sin la regla de los 2 minutos |
| 28 nov 2026 | Se registra LOF en el registro de modelos (hito 7.3). Las métricas recalculadas dan 8,95 falsas alarmas por día; no hay ninguna verificación que lo compare con el hito 4 |
| Hito 7.1 | La API usa `puntaje >= umbral` del último minuto |
| 3 dic 2026 | El análisis de sesgos muestra a LOF con 12 falsas alarmas por día de madrugada. Al comparar con el hito 4 se encuentra la diferencia y, revisando el notebook 06, la causa |
| 3 dic 2026 | Se corrige: la regla queda en `SEGUIDAS_ANOMALIA = 2`, se recalcula el registro (0,29 por día) y se agrega una prueba automática |

### Causa raíz (5 porqués)

1. ¿Por qué LOF daba tantas falsas alarmas? Porque se aplicaba con 1 minuto en vez de 2.
2. ¿Por qué con 1 minuto? Porque la API y el registro solo tenían el umbral, que era lo que estaba en el artefacto.
3. ¿Por qué el artefacto no tenía la regla? Porque en el hito 4 se pensó el `.joblib` como "el modelo y su umbral", y la regla de los 2 minutos quedó en el código del notebook.
4. ¿Por qué nadie lo notó al registrar? Porque el registro recalcula las métricas pero no las compara con las reportadas en los documentos.
5. ¿Por qué no había una prueba? Porque las pruebas de la API revisaban seguridad y formato de las respuestas, no que el comportamiento coincidiera con la validación.

**Es la segunda vez que pasa algo de este tipo.** En el hito 7.3 se encontró que `modelo_anticipacion` 1.0.0 contenía en realidad el modelo de detección (una variable reutilizada en el notebook 09). En los dos casos el modelo estaba bien; lo que falló fue **lo que rodea al modelo**: qué archivo se guarda y con qué regla se usa.

### Qué salió bien

- La práctica de **recalcular** las métricas en el registro, en vez de copiarlas, dejó la evidencia del problema a la vista (el 8,95 estaba ahí).
- El **análisis por subgrupos** sirvió para algo más que buscar sesgos: un número raro en una franja horaria llevó a la causa.
- La corrección fue pequeña y no hubo que reentrenar: el `.joblib` no cambió, así que su huella y su versión siguen iguales.

### Acciones

| # | Acción | Tipo | Estado |
|---|---|---|---|
| 1 | Una sola constante para la regla (`SEGUIDAS_ANOMALIA` en `modelos/metricas.py`), usada por la API, el registro y los análisis | Corregir | ✔ Hecho |
| 2 | Prueba automática `test_lof_exige_dos_minutos_seguidos` | Detectar | ✔ Hecho |
| 3 | Recalcular las métricas de LOF e Isolation Forest en el registro | Corregir | ✔ Hecho |
| 4 | Guardar la **regla de decisión completa** dentro de cada artefacto (umbral, minutos seguidos y objetivo) en la próxima versión de los modelos | Prevenir | Pendiente |
| 5 | Que `registrar` avise si las métricas recalculadas difieren más de un 20 % de las de `modelos/resultados/h*.json` | Detectar | Pendiente |

---

## Plantilla para los próximos postmortems

```markdown
## INC-AAAA-NNN · <título corto>

| Campo | Valor |
|---|---|
| Inicio y fin | |
| Severidad | P1 / P2 / P3 |
| Detectado por | modelo / LOF / umbral fijo / cliente / persona |
| Tiempo hasta detectar (MTTD) | |
| Tiempo hasta mitigar | |
| Acción del runbook | RB-xx (recomendada) / RB-yy (aplicada) |

### Resumen
(3 a 5 líneas: qué pasó, a quién afectó y cómo se resolvió)

### Impacto
(clientes, transacciones, SLO y presupuesto de error)

### Línea de tiempo
(python -m scripts.linea_tiempo_incidente <escenario> <falla>)

### Causa raíz
(5 porqués; sin culpables)

### Qué salió bien / Qué salió mal

### Acciones
| # | Acción | Tipo (prevenir / detectar / mitigar) | Responsable | Fecha | Estado |

### ¿Hay que actualizar el recomendador?
(si la causa no estaba en la base, agregar el incidente con su causa real)
```
