# Ética, sesgos y gobernanza del modelo (Hito 7.4)

**Proyecto:** Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
**Materia:** Minería de datos, Universidad San Mateo
**Integrantes:** Andres Felipe Yepes Castillo, Yurley Molina González
**Fecha:** diciembre de 2026

Este documento acompaña la ficha del modelo (`docs/ficha_modelo.md`). Allí está el resumen de qué hace el sistema. Aquí revisamos tres preguntas: **¿trata igual a todos los contextos de operación?** (sesgos), **¿qué datos toca y qué riesgos tiene?** (ética y privacidad) y **¿quién responde por él y cómo se controla?** (gobernanza).

---

## 1. Por qué hablar de ética en un modelo de infraestructura

A primera vista un detector de incidentes no tiene problemas éticos, porque no decide nada sobre personas. Pero sí tiene efectos sobre ellas:

- **Clientes y comercios:** si el sistema no avisa a tiempo, la plataforma se cae y la gente no puede pagar. En quincena eso afecta a mucha más gente, porque es cuando se pagan nóminas y servicios.
- **Operadores:** si el sistema da muchas falsas alarmas, el equipo se cansa y empieza a ignorarlas (la llamada *fatiga de alertas*). Ahí una alerta verdadera se puede perder.
- **La organización:** confiar en un modelo que nadie entiende, o que cambió sin que nadie lo supiera, es un riesgo operativo.

Por eso el análisis de sesgos se enfoca en una pregunta concreta: **¿el sistema funciona peor justo en los momentos en que más gente depende de la plataforma?**

## 2. Análisis de sesgos

### 2.1 Qué comparamos y cómo

En los datos no hay personas, así que no hay atributos como género, edad u origen. Los "grupos" son contextos de operación:

| Subgrupo | Por qué importa |
|---|---|
| **Quincena frente a día normal** | En quincena la demanda casi se duplica (169 frente a 91 solicitudes por minuto en prueba) y la latencia p95 sube (649 frente a 542 ms). Es el día de más riesgo y de más impacto |
| **Franja horaria** (madrugada, mañana, tarde, noche) | De madrugada hay poco tráfico y de día está el pico. Un modelo podría confundir "poco tráfico" con "algo raro" |
| **Tipo de falla** | Si un tipo de falla se detecta peor, los clientes afectados por esa falla quedan desprotegidos |

El script `modelos/sesgos.py` calcula las alertas sobre el día completo, como pasaría en producción, y después asigna cada falla y cada falsa alarma al subgrupo en el que empezó. Así las métricas son las mismas de todo el proyecto, solo que repartidas. Como en prueba solo hay 5 días de quincena, la diferencia entre grupos lleva un intervalo de confianza del 95 % por *bootstrap*: se remuestrean escenarios completos dentro de cada grupo 2.000 veces, con semilla 42.

```powershell
python -m modelos.sesgos
```

Salida: `modelos/resultados/h7_sesgos.json` y la figura H7_05.

### 2.2 Quincena frente a día normal

**Prueba (5 días de quincena y 16 normales):**

| Modelo | Falsas alarmas/día, quincena | Falsas alarmas/día, normal | Brecha (IC 95 %) | Fallas detectadas, quincena | Fallas detectadas, normal |
|---|---|---|---|---|---|
| Umbral fijo | **5,40** | 0,62 | +4,78 (−0,43 a 10,03) | 84,6 % | 86,1 % |
| XGBoost del hito 3 (archivado) | 0,00 | 0,31 | −0,31 (−0,63 a −0,06) | 100 % | 100 % |
| **Detección temporal** | 0,00 | 0,06 | −0,06 (−0,19 a 0,00) | 100 % | 100 % |
| **Anticipación** | 0,60 | 0,50 | +0,10 (−0,56 a 0,95) | 100 % | 97,2 % |
| **LOF** | 0,20 | 0,31 | −0,11 (−0,50 a 0,35) | 100 % | 97,2 % |

**No vistos (4 días de quincena y 8 normales):**

| Modelo | Falsas alarmas/día, quincena | Falsas alarmas/día, normal | Fallas detectadas, quincena | Fallas detectadas, normal |
|---|---|---|---|---|
| Umbral fijo | 1,75 | 1,00 | 100 % | 82,4 % |
| Detección temporal | 0,25 | 0,00 | 100 % | 100 % |
| Anticipación | 0,00 | 0,50 | 100 % | 100 % |
| LOF | 0,00 | 0,00 | 100 % | 100 % |

*Figura H7.5 – Falsas alarmas y fallas detectadas en quincena frente a día normal, y falsas alarmas por franja horaria, en el conjunto de prueba (Hito 7).* Archivo: `docs/evidencias/H7_05_sesgos_quincena.png`.

**Lo que se ve:**

- **El sesgo grande es el del umbral fijo.** En quincena da casi 9 veces más falsas alarmas que en un día normal. La explicación es sencilla: en quincena la latencia normal ya está cerca de los 800 ms, así que el umbral se cruza solo por la carga. Las 27 falsas alarmas de quincena se concentran en 2 de los 5 días y casi todas entre las 11 y las 13 h, que es el pico de pagos. Por eso el intervalo de confianza es tan ancho y toca el cero: con 5 días no se puede afirmar con el 95 % de confianza que la brecha exista en cualquier quincena, aunque cuando aparece es muy grande. Esto coincide con lo que ya habían mostrado las reglas de asociación del hito 4.
- **Las piezas en producción no tienen una brecha importante.** Todas las diferencias son de una falsa alarma o menos en todo el conjunto, y los intervalos incluyen el cero. La detección temporal incluso da menos falsas alarmas en quincena. La razón es que usa la variable `demanda_vs_hora` y la quincena como entrada: aprendió que "mucha demanda en quincena" es normal.
- **En no vistos, la detección temporal da 0,25 falsas alarmas por día en quincena y 0 en día normal.** Es una sola falsa alarma en 4 días. Lo dejamos anotado, pero no alcanza para hablar de un sesgo.
- **El MTTD no tiene un patrón estable.** En prueba la anticipación avisa antes en quincena (−1,23 frente a −0,40 minutos), pero en no vistos pasa lo contrario. Con tan pocas fallas por grupo (13 en quincena en prueba), esa diferencia es ruido.

### 2.3 Franja horaria

| Falsas alarmas por día equivalente (prueba) | Madrugada | Mañana | Tarde | Noche |
|---|---|---|---|---|
| Umbral fijo | 1,71 | 0,38 | **3,81** | 1,14 |
| Detección temporal | 0,19 | 0,00 | 0,00 | 0,00 |
| Anticipación | 0,19 | 0,38 | 0,76 | 0,76 |
| LOF | 0,19 | 0,38 | 0,19 | 0,38 |

"Por día equivalente" significa que las falsas alarmas de cada franja se dividen por los minutos de esa franja y se pasan a una escala de 1.440 minutos, para poder compararlas.

- El umbral fijo se dispara sobre todo en la tarde, de nuevo por la carga.
- La anticipación tiene un poco más de falsas alarmas en la tarde y la noche. Son unas 4 alertas en cada franja en 21 días, pero es el punto que más conviene vigilar con datos reales.
- Una preocupación que teníamos era que LOF confundiera la madrugada (muy poco tráfico) con una anomalía. Con la regla de 2 minutos seguidos eso no pasa (0,19 por día).

### 2.4 Tipo de falla

| Fallas detectadas (prueba) | Errores del banco | Latencia | Saturación |
|---|---|---|---|
| Umbral fijo | 100 % | 100 % | **53,3 %** |
| Detección temporal | 100 % | 100 % | 100 % |
| Anticipación | 92,9 % | 100 % | 100 % |
| LOF | 92,9 % | 100 % | 100 % |

En no vistos, todas las piezas en producción detectan el 100 % de los cuatro tipos, incluida la falla nueva (`lentitud_pasarela`). El umbral fijo detecta solo el 50 % de las saturaciones. Es otro sesgo de la línea base: una saturación sube la cola y el uso de conexiones antes que la latencia, y el umbral no mira esas variables.

### 2.5 Limitaciones de este análisis

- **Muestra pequeña:** 5 días de quincena en prueba y 4 en no vistos. Por eso reportamos intervalos de confianza y no sacamos conclusiones de diferencias de una sola alerta.
- **Los subgrupos vienen del simulador.** En una plataforma real habría otros grupos que revisar: por banco, por tipo de comercio, por región o por versión del código. Los logs ya traen el banco (`bank=banco_1`), así que el mismo script se podría extender si hubiera datos reales.
- **Medimos desempeño, no impacto.** Una falla en quincena afecta a más clientes que una de madrugada. Un análisis más completo pesaría cada falla por el número de transacciones afectadas.

## 3. Privacidad y manejo de datos

| Dato | ¿Tiene información personal? | Manejo |
|---|---|---|
| Telemetría por minuto | No. Son agregados de la plataforma | Se guarda en MongoDB y en el lakehouse |
| Logs de aplicación | No en el simulador: traen `request_id` aleatorio, el banco y el componente | Índice de texto en MongoDB |
| Usuarios de la API | Sí: nombre de usuario y rol | Contraseñas con Argon2id. La API nunca devuelve el hash |
| Auditoría de la API | Sí: usuario, dirección IP, ruta y hora | Solo la consulta el rol `admin` |

**Si el sistema se usara con datos reales**, habría que tener en cuenta:

1. **Los logs reales sí pueden traer datos personales** (correos, números de documento, fragmentos de tarjetas). Antes de pasarlos al modelo de NLP habría que enmascararlos, por ejemplo cambiando cualquier secuencia de 13 a 19 dígitos por `<TARJETA>`. El modelo de NLP trabaja con plantillas de log, así que no pierde información útil.
2. **En Colombia aplica la Ley 1581 de 2012** de protección de datos personales. La dirección IP y el usuario en la auditoría son datos personales de los operadores, así que se deben usar solo para seguridad y con una política de retención definida. Proponemos 180 días; todavía **no** está implementada en la API (queda como pendiente).
3. **Minimización:** el modelo no necesita saber quién pagó ni cuánto. Solo usa agregados por minuto, y así debe seguir.

## 4. Transparencia y supervisión humana

- **Cada predicción dice por qué.** La API devuelve la probabilidad, el umbral usado y la versión exacta de cada modelo (por ejemplo, `1.1.0+a5e5d159`). El recomendador devuelve además la explicación, los 5 incidentes parecidos, la confianza, las fuentes que votaron y si el caso parece nuevo.
- **El sistema no actúa solo.** Sugiere una acción del runbook, pero la ejecuta una persona. Cuando detecta algo que no se parece a nada de su base (novedad), la recomendación es escalar, no adivinar.
- **El umbral fijo se sigue mostrando** al lado de los modelos, para que el operador pueda comparar y para tener un respaldo si los modelos fallan.
- **Todo queda registrado:** quién pidió qué predicción, cuándo y con qué versión de los modelos (colección `auditoria`).

## 5. Gobernanza

### 5.1 Responsabilidades

| Actividad | Responsable | Aprueba | Se informa |
|---|---|---|---|
| Reentrenar un modelo y registrarlo | Científico de datos (Andres Yepes) | Revisor (Yurley Molina) | Operaciones |
| Promover una versión a producción | Revisor | Responsable del servicio | Operaciones y analistas |
| Retirar una versión o hacer rollback | Responsable del servicio | — | Todos |
| Revisar deriva (PSI) y sesgos | Científico de datos | Revisor | Responsable del servicio |
| Crear usuarios y revisar la auditoría | Administrador (rol `admin`) | Responsable del servicio | — |
| Atender una alerta | Operador de turno | — | Responsable del servicio |

En un equipo de dos personas los papeles se cruzan, pero la regla que mantuvimos fue que **quien entrena un modelo no es quien lo aprueba**.

### 5.2 Ciclo de vida de un modelo

```
entrenar (notebook) → registrar (huella + métricas recalculadas) → revisar criterios → promover
      ↑                                                                                   ↓
   retirar ← reentrenar si hay deriva o sesgo ← monitorear (PSI, sesgos, falsas alarmas reales)
```

Cada paso tiene su comando en `modelos/registro.py` (registrar, verificar, recalcular, promover, retirar, listar). Las versiones retiradas no se borran: quedan en el historial con su motivo.

### 5.3 Criterios para pasar a producción

Una versión nueva de la detección o de la anticipación solo se promueve si cumple todo esto en el conjunto de prueba:

| Criterio | Límite | Detección temporal 1.0.0 | Anticipación 1.1.0 | LOF 1.0.0 |
|---|---|---|---|---|
| Fallas detectadas | ≥ las del umbral fijo (85,7 %) | 100 % ✔ | 98,0 % ✔ | 98,0 % ✔ |
| Falsas alarmas por día | ≤ 1 | 0,05 ✔ | 0,52 ✔ | 0,29 ✔ |
| Brecha de falsas alarmas quincena − normal | ≤ 0,5 por día | −0,06 ✔ | +0,10 ✔ | −0,11 ✔ |
| Fallas detectadas en cada tipo de falla | ≥ 90 % | 100 % ✔ | 92,9 % ✔ | 92,9 % ✔ |
| PSI de las variables en prueba | < 0,10 | ≤ 0,03 ✔ | ≤ 0,03 ✔ | ≤ 0,03 ✔ |
| Pruebas automáticas de la API | todas pasan | 24 de 24 ✔ | ✔ | ✔ |
| `python -m modelos.registro verificar` | sin errores | ✔ | ✔ | ✔ |

Con estos mismos criterios, **el umbral fijo no pasaría**: su brecha en quincena es de +4,78 falsas alarmas por día y en saturaciones detecta solo el 53 %.

### 5.4 Controles que ya están implementados

| Control | Dónde está | Qué evita |
|---|---|---|
| Registro de modelos con SHA-256 | `modelos/registro.py`, `registro_modelos.json` | Usar un modelo sin saber de dónde salió |
| Verificación de la huella antes de cargar | `api/servicio_modelos.py` (`ModeloNoConfiable`) | Cargar un `.joblib` cambiado, que podría ejecutar código malicioso |
| Métricas recalculadas, no copiadas | `registro.py` (`metricas`) | Que el registro diga algo distinto de lo que hace el archivo |
| Monitoreo de deriva | `modelos/deriva.py` | Que el modelo se degrade sin que nadie lo note |
| Análisis de sesgos repetible | `modelos/sesgos.py` | Que el modelo funcione peor en quincena o en cierta franja |
| Roles y autenticación JWT | `api/seguridad.py` | Que cualquiera pida predicciones o vea la auditoría |
| Auditoría | colección `auditoria` | No saber quién hizo qué |

## 6. Hallazgos de esta revisión

Hacer el análisis de sesgos sirvió también como auditoría del sistema. Encontramos un error.

**LOF se usaba en producción con una regla distinta a la que se validó.**

- En el notebook 06 (hito 4), LOF se evaluó exigiendo que el puntaje superara el umbral **2 minutos seguidos**. Con esa regla da 98 % de fallas detectadas y 0,29 falsas alarmas por día, que son las cifras del documento del hito 4.
- Pero el artefacto `modelo_lof.joblib` solo guarda el umbral, no los 2 minutos. La API y el registro aplicaban la alerta con **un solo minuto**, y con eso LOF daba **8,95 falsas alarmas por día** en prueba y 7,5 en no vistos. En la API eso significaba poner el estado en `riesgo` unas nueve veces al día sin motivo.
- El registro había guardado ese 8,95 sin que nadie lo notara. Lo descubrimos porque el análisis de sesgos mostraba a LOF con 12 falsas alarmas por día en la madrugada.

**Corrección:**

1. La regla quedó en una sola constante, `SEGUIDAS_ANOMALIA = 2`, en `modelos/metricas.py`. La usan el registro, la API y el análisis de sesgos.
2. La API ahora calcula el puntaje de los 2 últimos minutos y solo alerta si los dos superan el umbral. La respuesta incluye la regla en el campo `regla`.
3. Se recalcularon las métricas de LOF y de Isolation Forest en el registro. LOF quedó en 98,0 %, MTTD −0,04 min y 0,29 falsas alarmas por día, igual que en el hito 4. El archivo `.joblib` no cambió, así que su huella y su versión (1.0.0) siguen siendo las mismas.
4. Se agregó la prueba `test_lof_exige_dos_minutos_seguidos` en `tests/test_api.py`.
5. El tablero no usa LOF, así que las capturas H7_01 a H7_03 no cambian.

**Lección:** es el segundo error del mismo tipo. En el hito 7.3 se había guardado el modelo de detección como si fuera el de anticipación. En los dos casos el problema no estaba en el modelo, sino en lo que rodea al modelo: qué archivo se guarda y con qué regla se usa. Para una versión futura, el artefacto debería guardar la **regla de decisión completa** (umbral, minutos seguidos y objetivo), no solo el umbral.

## 7. Riesgos y mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|
| La plataforma crece y suben las falsas alarmas | Alta | Medio | PSI semanal; reentrenar si pasa de 0,25 |
| Aparece una falla nueva que nadie conoce | Media | Alto | LOF como red de seguridad; el recomendador escala las novedades |
| Fatiga de alertas en los operadores | Media | Alto | Criterio de ≤ 1 falsa alarma por día; la anticipación solo marca `riesgo` |
| Alguien cambia un `.joblib` | Baja | Alto | Verificación SHA-256 antes de cargar |
| Se confía ciegamente en la recomendación | Media | Medio | La acción la ejecuta una persona; se muestran la confianza y los vecinos |
| Datos personales en logs reales | Media | Alto | Enmascarar antes del NLP (pendiente si se usan datos reales) |
| La regla de uso del modelo no coincide con la validada | Ocurrió dos veces | Medio | Métricas recalculadas en el registro y pruebas automáticas |

## 8. Pendientes

- Política de retención de la auditoría (180 días) en la API.
- Guardar la regla de decisión completa dentro de cada artefacto en la próxima versión de los modelos.
- Enmascarar datos personales en los logs si el sistema se conecta a una plataforma real.
- Extender el análisis de sesgos por banco cuando haya más escenarios con logs.
