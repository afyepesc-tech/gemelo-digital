# Hito 7. API segura, tablero, MLOps, ética y gobernanza

Proyecto: Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
Integrantes: Andres Felipe Yepes Castillo, Yurley Molina González
Código: `api/`, `tablero/`, `modelos/registro.py`, `modelos/deriva.py`, `modelos/sesgos.py`, `scripts/linea_tiempo_incidente.py`, `tests/`
Documentos de apoyo: `api/README.md`, `modelos/registro/README.md`, `docs/ficha_modelo.md`, `docs/gobernanza_etica.md`, `docs/pruebas_seguridad.md`, `docs/runbook.md`, `docs/postmortem.md`
Resultados: `modelos/registro/registro_modelos.json`, `modelos/resultados/h7_deriva.json`, `h7_sesgos.json`, `h7_postmortem_esc_0015_3.json`

Hasta el hito 6, los modelos vivían en notebooks: daban buenos resultados, pero solo los podía usar quien abriera el notebook. En este hito se convierten en un **servicio que un equipo de operaciones podría usar**, con la seguridad, el control de versiones y las reglas de uso que eso exige. El hito tiene cinco partes:

| Paso | Qué se hizo | Documento de detalle |
|---|---|---|
| 7.1 | API con FastAPI, con login, roles, validación y auditoría | `api/README.md` |
| 7.2 | Tablero web para el ingeniero de guardia | `api/README.md` (sección Tablero) |
| 7.3 | Registro de modelos con huellas SHA-256 y monitoreo de deriva | `modelos/registro/README.md` |
| 7.4 | Ficha del modelo, análisis de sesgos y gobernanza | `docs/ficha_modelo.md`, `docs/gobernanza_etica.md` |
| 7.5 | Pruebas de seguridad, runbook y postmortem | `docs/pruebas_seguridad.md`, `docs/runbook.md`, `docs/postmortem.md` |

Este documento resume las cinco partes y lo que aprendimos. Los detalles están en los documentos de cada paso.

## 1. Cómo quedó armado el sistema

```
 Telemetría por minuto                                   Ingeniero de guardia
 (simulador / MongoDB)                                   (navegador)
          │                                                     │
          ▼                                                     ▼
 ┌──────────────────────────────── API FastAPI (127.0.0.1:8000) ───────────────────────────────┐
 │  /auth/token  → JWT (30 min), argon2id, bloqueo por fuerza bruta                            │
 │  /prediccion  → detección + anticipación + LOF + umbral fijo → estado normal/riesgo/incidente│
 │  /recomendacion → acción del runbook (k vecinos + reglas + k-means + logs)                  │
 │  /datos/escenarios → series y SLIs para el tablero          /tablero/ → HTML + Chart.js     │
 │  /modelos, /modelos/registro → versiones y huellas          /auditoria → quién hizo qué     │
 └────────────┬─────────────────────────────┬──────────────────────────────┬──────────────────┘
              │ carga solo si el SHA-256     │ usuarios y auditoría         │ lee
              │ coincide con el registro     ▼                              ▼
   modelos/artefactos/*.joblib        MongoDB (usuarios, auditoria)   lake oro (Parquet)
              ▲
   modelos/registro/registro_modelos.json  ←  registrar / verificar / promover / retirar
              ▲
   monitoreo: deriva (PSI) · sesgos por subgrupo · pruebas automáticas (69)
```

Los modelos en producción son cuatro: **detección temporal** (XGBoost, 47 variables), **anticipación** (XGBoost, 47 variables), **LOF** como red de seguridad para fallas nuevas y el **recomendador** del hito 6. La API los combina en un solo estado:

- `incidente`: si la detección alerta.
- `riesgo`: si no hay detección, pero alerta la anticipación o LOF (este último con 2 minutos seguidos).
- `normal`: en cualquier otro caso.

## 2. API segura (paso 7.1)

**Rutas y roles.**

| Rol | Qué puede hacer |
|---|---|
| `admin` | Todo, más crear usuarios y leer la auditoría |
| `operador` | Pedir predicciones y recomendaciones (es el ingeniero de guardia) |
| `analista` | Consultar los modelos, el registro y los datos del tablero, sin pedir predicciones |

**Controles de seguridad.**

- **Contraseñas:** se guardan con argon2id, el algoritmo que recomienda OWASP. Nunca se devuelven ni se guardan en la auditoría.
- **Tokens:** JWT firmados con HS256 que vencen a los 30 minutos. Se rechazan los tokens sin firma (`alg=none`), los firmados con otra clave o con otro algoritmo, y los que no traen los campos obligatorios. Además, el rol del token tiene que coincidir con el que está guardado en la base, así que no sirve editarlo a mano.
- **Fuerza bruta:** después de 5 intentos fallidos en 5 minutos (por usuario + IP), el login responde 429. El mensaje de error es el mismo si el usuario no existe o si la contraseña está mal.
- **Validación con pydantic:** rangos, minutos consecutivos, tamaños máximos (1.440 minutos y 5.000 líneas de log), campos desconocidos y valores no finitos se rechazan con 422. Ese 422 no repite lo que mandó el cliente.
- **Errores y cabeceras:** los errores internos responden "Error interno" sin detalles. Se envían las cabeceras `nosniff`, `X-Frame-Options: DENY`, `no-store` y `no-referrer`, y CORS solo acepta localhost.
- **Auditoría:** cada petición queda en MongoDB con el usuario, el rol, la ruta, el resultado, la IP y la duración. En las predicciones se guardan también las probabilidades y la **versión exacta** de cada modelo (por ejemplo, `1.1.0+a5e5d159`).

**Decisiones de diseño.**

- La aplicación se arma con una función (`crear_app`) que recibe el almacén de usuarios. Así las pruebas usan un almacén en memoria y nunca tocan la base real.
- El nombre de usuario no distingue mayúsculas: se guarda y se busca en minúscula. Esto se cambió al crear el usuario de la web (`Admin_1` entra como `admin_1`), y además evita que existan dos cuentas que solo cambian en mayúsculas.
- La clave JWT se genera con `scripts/configurar_api.py` y vive solo en el `.env`, que está en `.gitignore`.

## 3. Tablero para el ingeniero de guardia (paso 7.2)

El tablero lo sirve la misma API en `/tablero/` y pide iniciar sesión con cualquier rol. Está hecho con HTML, CSS y JavaScript propios, más Chart.js 4.4.1. Muestra, para el escenario elegido:

- los **SLIs del día frente a los SLO** (disponibilidad ≥ 99,5 %, minutos con p95 ≤ 800 ms ≥ 99 %, presupuesto de error usado y minutos en incidente);
- el **modelo frente al umbral fijo** en ese día: fallas detectadas, fallas avisadas antes de empezar, MTTD y falsas alarmas;
- los **gráficos** de latencia p95 y tasa de error con las franjas del incidente real, los carriles de alertas y las probabilidades de detección y anticipación;
- la **tabla de incidentes** con la acción del runbook recomendada a los 3 minutos (al hacer clic en una fila se ve ese incidente de cerca);
- el botón **Reproducir el día**, que avanza minuto a minuto y muestra el estado y la recomendación tal como los vería el ingeniero de guardia en ese momento.

*Figura H7.1 – Vista general del tablero en un escenario no visto (`esc_0001`): SLIs frente a SLO, modelo frente a umbral fijo y latencia p95 del día (Hito 7).* `docs/evidencias/H7_01_tablero_general.png`

*Figura H7.2 – Tablero durante la falla nueva (lentitud de la pasarela, 16:01): estado de incidente y recomendación RB-00 de escalar, con el detalle del incidente (Hito 7).* `docs/evidencias/H7_02_tablero_recomendacion.png`

*Figura H7.3 – Carriles de alertas, probabilidades del modelo y tabla de incidentes con la acción recomendada en `esc_0015` (Hito 7).* `docs/evidencias/H7_03_tablero_alertas.png`

La figura H7.3 resume bien el aporte del proyecto: de las tres fallas del día, el umbral fijo **no detecta la saturación de las 18:20** (MTTD "—"), mientras que el modelo la anticipa (MTTD −4 minutos). Ese incidente es el que se analiza en el postmortem (sección 6). Allí la anticipación aparece a las 18:14, 6 minutos antes: el tablero da −4 porque, como todas las métricas del proyecto, solo cuenta las alertas de los 5 minutos previos, y la racha de alertas había empezado un minuto antes de esa ventana.

**Seguridad del tablero.** No tiene scripts ni estilos en línea, y se sirve con una política CSP estricta: solo scripts propios y Chart.js desde cdnjs. El token se guarda en `sessionStorage`, así que se borra al cerrar la pestaña.

## 4. MLOps: registro de modelos y deriva (paso 7.3)

### 4.1 Registro de modelos

`modelos/registro.py` guarda en `registro_modelos.json` (versionado en git) una entrada por cada artefacto, con su historial de versiones. Cada versión tiene:

- la **huella SHA-256** del archivo;
- la **huella de los datos** de entrenamiento (SHA-256 de las tablas oro, de la partición y de la lista de variables);
- el **entorno** (commit de git y versiones de Python y de las librerías);
- las **métricas recalculadas** desde el propio archivo, no copiadas a mano;
- el **estado**: producción, componente, archivado o experimento.

Hay comandos para registrar, verificar, recalcular, promover (o hacer rollback) y retirar.

**La API no carga un modelo que no esté en el registro.** Antes de abrir cada `.joblib`, calcula su SHA-256 y lo compara con la versión en producción. Si no coincide, no arranca (`ModeloNoConfiable`). Esto es importante porque un `.joblib` es un *pickle*: abrirlo ejecuta código, y un archivo cambiado podría ser malicioso.

| Modelo | Estado | Versión | Fallas detectadas (prueba) | Falsas alarmas/día (prueba) |
|---|---|---|---|---|
| Detección temporal | Producción | 1.0.0 | 100 % | 0,05 |
| Anticipación | Producción | 1.1.0 | 98,0 % (MTTD −0,63 min) | 0,52 |
| LOF (2 minutos seguidos) | Producción | 1.0.0 | 98,0 % | 0,29 |
| Recomendador | Producción | 1.0.0 | 100 % de acciones correctas a los 3 min | — |
| k-means, logs NLP, escalador | Componentes | 1.0.0 | — | — |
| XGBoost y Random Forest del hito 3, árbol, logística, Isolation Forest | Archivados | 1.0.0 | — | — |

### 4.2 Monitoreo de deriva (PSI)

Un modelo aprende la distribución de los datos con los que se entrenó. Si la plataforma cambia, el modelo puede empezar a fallar sin avisar. `modelos/deriva.py` mide ese cambio con el **PSI** (*Population Stability Index*) de cada variable frente a entrenamiento, usando solo minutos sin incidente para no confundir la deriva con las fallas. La regla usual: PSI < 0,10 es estable, entre 0,10 y 0,25 es moderado y más de 0,25 es fuerte.

| Conjunto | Demanda | Latencia media | Latencia p95 | Resto de variables |
|---|---|---|---|---|
| Validación | 0,027 | 0,005 | 0,004 | ≤ 0,004 |
| Prueba | 0,006 | 0,001 | 0,002 | ≤ 0,002 |
| No vistos | 0,027 | 0,003 | 0,004 | ≤ 0,003 |
| **Prueba con crecimiento del 30 %** | **0,28** | **1,77** | **1,00** | ≤ 0,002 (desviación 1,21) |

*Figura H7.4 – Deriva de datos (PSI) de cada variable frente a entrenamiento en validación, prueba, no vistos y un escenario de crecimiento del 30 % (Hito 7).* `docs/evidencias/H7_04_deriva_psi.png`

**Lo que dice.** Los conjuntos del proyecto son estables, lo cual es esperable porque salen del mismo simulador. Para ver qué pasaría si la plataforma creciera, simulamos un escenario con 30 % más demanda y latencias 15 % más altas. Ahí la detección **sigue encontrando el 100 % de las fallas**, pero sus falsas alarmas suben de 0,05 a **3,1 por día**, más que el umbral fijo (1,76). Es decir: si la plataforma crece, hay que reentrenar, y el PSI avisa antes de que lo noten los operadores.

## 5. Ficha del modelo, sesgos y gobernanza (paso 7.4)

**Ficha del modelo** (`docs/ficha_modelo.md`). Siguiendo la idea de las *model cards*, una sola página dice qué hace cada pieza, con qué datos se entrenó, sus métricas en prueba y en no vistos, en qué casos funciona peor y, sobre todo, **para qué no se debe usar**: no evalúa personas, no decide sobre clientes ni transacciones, no reemplaza el monitoreo básico y no se debe usar tal cual en una plataforma real sin reentrenarlo con sus datos.

**Análisis de sesgos** (`modelos/sesgos.py`). En los datos no hay personas, así que el sesgo que importa es que el sistema funcione peor en ciertos **contextos de operación**. Comparamos quincena frente a día normal, cuatro franjas horarias y los tipos de falla, con intervalos de confianza por bootstrap porque en prueba solo hay 5 días de quincena.

| Prueba | Falsas alarmas/día en quincena | Falsas alarmas/día en día normal | Fallas detectadas en quincena / normal |
|---|---|---|---|
| Umbral fijo | **5,40** | 0,62 | 84,6 % / 86,1 % |
| Detección temporal | 0,00 | 0,06 | 100 % / 100 % |
| Anticipación | 0,60 | 0,50 | 100 % / 97,2 % |
| LOF | 0,20 | 0,31 | 100 % / 97,2 % |

*Figura H7.5 – Falsas alarmas y fallas detectadas en quincena frente a día normal, y falsas alarmas por franja horaria, en el conjunto de prueba (Hito 7).* `docs/evidencias/H7_05_sesgos_quincena.png`

Las piezas en producción no tienen una brecha importante entre quincena y día normal: todas las diferencias son de 0,11 falsas alarmas por día o menos, y los intervalos incluyen el cero. **El que tiene sesgo es el umbral fijo:** casi 9 veces más falsas alarmas en quincena, concentradas en 2 de los 5 días entre las 11 y las 13 h, que es el pico de pagos. Además detecta solo el 53 % de las saturaciones. Con 5 días de quincena el intervalo es ancho, y así lo reportamos.

**Gobernanza** (`docs/gobernanza_etica.md`):

- **Responsabilidades:** quién entrena, quién aprueba, quién promueve y quién atiende. La regla es que quien entrena un modelo no es quien lo aprueba.
- **Ciclo de vida:** entrenar, registrar, revisar, promover, monitorear y retirar.
- **Criterios para pasar a producción:** recall ≥ el del umbral fijo, ≤ 1 falsa alarma por día, brecha de quincena ≤ 0,5 por día, ≥ 90 % de fallas detectadas en cada tipo, PSI < 0,10, todas las pruebas pasan y la verificación de huellas no da errores. Los tres modelos en producción los cumplen; **el umbral fijo no los cumpliría**.
- **Privacidad:** la telemetría y los logs del simulador no tienen datos personales. La auditoría sí guarda el usuario y la IP de los operadores, así que aplica la Ley 1581 de 2012; proponemos retenerla 180 días.

## 6. Pruebas de seguridad, runbook y postmortem (paso 7.5)

**Pruebas de seguridad** (`tests/test_seguridad.py`, `docs/pruebas_seguridad.md`). Escribimos 44 pruebas que atacan la API siguiendo el OWASP API Security Top 10 (2023): tokens con otro algoritmo o sin campos, usuarios desactivados, intentos de saltarse el bloqueo cambiando mayúsculas, la matriz completa de rutas por rol, CORS desde otro dominio, intentos de leer el `.env` saliéndose de `/tablero/`, valores no finitos, tamaños máximos y búsqueda de secretos en el repositorio. Con las del hito 7.1 son **69 pruebas, todas pasan**.

*Figura H7.7 – Resultado de la ejecución de las 69 pruebas automáticas de funcionalidad y seguridad de la API (Hito 7).* `docs/evidencias/H7_07_pruebas_api.txt`

**Runbook** (`docs/runbook.md`). Es la guía del ingeniero de guardia: severidades, qué hacer en cada estado del tablero, el flujo para atender un incidente, una ficha por acción (RB-00 a RB-04) con sus síntomas y su verificación, y qué hacer cuando el que falla es el propio sistema (API caída, modelo no confiable, deriva, rollback, rotar la clave JWT).

**Postmortem** (`docs/postmortem.md`). Dos casos en formato sin culpables:

- **INC-2026-001, saturación del pool en quincena** (`esc_0015`, 18:20 a 18:52). El pool llegó al 86 %, pero la latencia p95 nunca pasó de 759 ms, así que **el umbral fijo no se disparó**. La anticipación y LOF avisaron a las **18:14**, 6 minutos antes del inicio, gracias a un precursor: el pool saltó del 13 % al 42 % a las 18:13. La detección lo confirmó a las 18:21 y el recomendador dio RB-03 desde el minuto 2.
- **INC-2026-002, la regla de LOF** (ver la sección 7). Es un incidente real del proyecto.

*Figura H7.6 – Línea de tiempo del incidente INC-2026-001 (saturación en quincena, `esc_0015`): latencias, pool y cola, probabilidades de los modelos y carriles de alertas frente al incidente real (Hito 7).* `docs/evidencias/H7_06_linea_tiempo_incidente.png`

## 7. Errores que encontramos en el hito

Este fue el hito en el que más errores encontramos, y casi todos aparecieron gracias a los controles que construimos en el mismo hito. Los reportamos todos:

| # | Error | Cómo se encontró | Corrección | Paso |
|---|---|---|---|---|
| 1 | `modelo_anticipacion.joblib` 1.0.0 contenía el **modelo de detección**: una variable `m` reutilizada en el notebook 09 | Al registrar, las métricas recalculadas de los dos modelos salieron idénticas | Se corrigió el notebook. La versión 1.1.0 está en producción y la 1.0.0 quedó retirada con su motivo. Las métricas del hito 5 no cambiaron; sí la importancia de variables (H5_04) | 7.3 |
| 2 | **LOF se usaba con 1 minuto**, pero se validó con 2 seguidos: 8,95 falsas alarmas por día en vez de 0,29 | El análisis de sesgos mostró 12 falsas alarmas por día de madrugada | Una sola constante (`SEGUIDAS_ANOMALIA`) para la API, el registro y los análisis, más una prueba automática. El `.joblib` no cambió | 7.4 |
| 3 | `NaN` e `Infinity` pasaban la validación y la API respondía con un **error 500** | Pruebas de seguridad (API4) | `allow_inf_nan=False` en los esquemas | 7.5 |
| 4 | Las respuestas 422 **repetían la entrada** del cliente (textos enormes, `<script>`, `NaN`) | Al corregir el error 3 | Manejador propio de errores de validación que no devuelve el valor recibido | 7.5 |

**La lección.** Los errores 1 y 2 tienen algo en común: el modelo estaba bien, y lo que falló fue **lo que lo rodea**, es decir, qué archivo se guarda y con qué regla se usa. Ninguna métrica del notebook los habría detectado. Los encontraron dos prácticas de este hito: **recalcular** las métricas desde el artefacto en vez de copiarlas, y **mirar los resultados por subgrupos**. Para la próxima versión de los modelos, cada artefacto debería guardar su regla de decisión completa (umbral, minutos seguidos y objetivo), no solo el umbral.

## 8. Lo que no salió del todo bien

- **Todo corre en un solo equipo y sin HTTPS.** La API escucha en `127.0.0.1`. Para exponerla en una red haría falta un proxy con TLS y quitar el acceso libre a `/docs`.
- **Riesgos de seguridad sin resolver:** el bloqueo por usuario + IP no frena a quien prueba una contraseña distinta en muchas cuentas, y un token solo se puede revocar desactivando al usuario. No corrimos `pip-audit` ni `bandit`, ni una prueba de carga.
- **Pocos días de quincena** para el análisis de sesgos (5 en prueba): los intervalos son anchos.
- **El tablero no muestra por qué** un minuto está en `riesgo`. El operador ve el estado, pero no qué variable lo provocó. Quedó como acción del postmortem.
- **La política de retención de la auditoría** está propuesta, pero no implementada.
- **El tablero necesita internet** para cargar Chart.js desde cdnjs.
- **Los datos siguen siendo simulados.** Todo lo de este hito (seguridad, registro, deriva, sesgos) funcionaría igual con datos reales, pero los resultados de los modelos habría que volverlos a medir.

## 9. Conclusiones del hito

1. **Los modelos ya son un servicio.** Una API con autenticación, roles, validación y auditoría entrega detección, anticipación, anomalías y la acción recomendada, y un tablero lo hace usable para el ingeniero de guardia, incluso reproduciendo el día minuto a minuto.
2. **Cada predicción es trazable.** Gracias al registro con huellas, cada respuesta dice con qué versión exacta de cada modelo se produjo, y la API se niega a cargar un archivo que no coincida.
3. **Sabemos cuándo hay que reentrenar.** El PSI muestra que los datos actuales son estables y que un crecimiento del 30 % multiplicaría las falsas alarmas por más de 60 (de 0,05 a 3,1 por día) sin afectar la detección.
4. **El sistema es justo con los días de más carga; la alerta tradicional no.** Los modelos funcionan igual en quincena que en un día normal, mientras que el umbral fijo da casi 9 veces más falsas alarmas en quincena y no ve la mitad de las saturaciones.
5. **Construir controles encontró errores.** El registro, el análisis por subgrupos y las pruebas de seguridad descubrieron cuatro errores reales, que quedaron corregidos y documentados.
6. **Para la pregunta del proyecto,** el hito 7 muestra en un caso concreto lo que los hitos 3 a 5 midieron en promedio: en el incidente INC-2026-001, el sistema avisó 6 minutos antes de una falla que la alerta tradicional nunca vio.

## 10. Cómo ejecutar lo del hito

```powershell
python -m scripts.configurar_api
```
```powershell
uvicorn api.main:app --host 127.0.0.1 --port 8000
```
```powershell
python -m pytest tests -v
```
```powershell
python -m modelos.registro verificar
```
```powershell
python -m modelos.deriva
```
```powershell
python -m modelos.sesgos
```
```powershell
python -m scripts.linea_tiempo_incidente esc_0015 3
```

- `configurar_api` se corre una sola vez y agrega la clave JWT al `.env`. El primer usuario se crea con `python -m scripts.crear_usuario <usuario> admin "Nombre"`.
- Con la API encendida, el tablero queda en http://127.0.0.1:8000/tablero/ y la documentación interactiva en http://127.0.0.1:8000/docs.

## 11. Evidencias

- Figura H7.1 – Vista general del tablero en un escenario no visto (`esc_0001`): SLIs frente a SLO, modelo frente a umbral fijo y latencia p95 del día (Hito 7). `docs/evidencias/H7_01_tablero_general.png`
- Figura H7.2 – Tablero durante la falla nueva (lentitud de la pasarela, 16:01): estado de incidente y recomendación RB-00 de escalar, con el detalle del incidente (Hito 7). `docs/evidencias/H7_02_tablero_recomendacion.png`
- Figura H7.3 – Carriles de alertas, probabilidades del modelo y tabla de incidentes con la acción recomendada en `esc_0015` (Hito 7). `docs/evidencias/H7_03_tablero_alertas.png`
- Figura H7.4 – Deriva de datos (PSI) de cada variable frente a entrenamiento en validación, prueba, no vistos y un escenario de crecimiento del 30 % (Hito 7). `docs/evidencias/H7_04_deriva_psi.png`
- Figura H7.5 – Falsas alarmas y fallas detectadas en quincena frente a día normal, y falsas alarmas por franja horaria, en el conjunto de prueba (Hito 7). `docs/evidencias/H7_05_sesgos_quincena.png`
- Figura H7.6 – Línea de tiempo del incidente INC-2026-001 (saturación en quincena, `esc_0015`) (Hito 7). `docs/evidencias/H7_06_linea_tiempo_incidente.png`
- Figura H7.7 – Resultado de la ejecución de las 69 pruebas automáticas de funcionalidad y seguridad de la API (Hito 7). `docs/evidencias/H7_07_pruebas_api.txt`
