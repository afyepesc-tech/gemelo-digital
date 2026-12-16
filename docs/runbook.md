# Runbook de operación (Hito 7.5)

**Proyecto:** Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
**Materia:** Minería de datos, Universidad San Mateo
**Integrantes:** Andres Felipe Yepes Castillo, Yurley Molina González
**Fecha:** diciembre de 2026

Este runbook es para el **ingeniero de guardia**. Dice qué hacer cuando el sistema avisa de un incidente y qué hacer cuando el que falla es el propio sistema de detección. Está escrito para leerse con prisa: primero el flujo general, después una ficha por tipo de falla.

Las acciones por tipo de falla son las mismas que devuelve el recomendador. Salen de `modelos/runbook.py`, así que si cambian allí hay que cambiarlas aquí también.

---

## 1. Severidades

| Severidad | Cuándo | Respuesta | A quién se avisa |
|---|---|---|---|
| **P1** | Los clientes no pueden pagar, o la tasa de error supera el 5 % | Atender ya, máximo 5 minutos | Guardia, comandante de incidentes y soporte al cliente |
| **P2** | La plataforma está lenta pero funciona (p95 alto, cola creciendo) | Máximo 15 minutos | Guardia y responsable del componente |
| **P3** | Estado `riesgo` sin síntomas visibles, o una sola alerta de LOF | Revisar dentro del turno | Guardia |

Los SLO de referencia son disponibilidad ≥ 99,5 % al día (unos 7,2 minutos de presupuesto de error) y p95 ≤ 800 ms en al menos el 99 % de los minutos.

## 2. Qué significa cada estado de la API y del tablero

| Estado | Qué lo dispara | Qué hacer |
|---|---|---|
| 🟢 `normal` | Ningún modelo alerta | Nada |
| 🟡 `riesgo` | La **anticipación** (probabilidad ≥ 0,90 de que empiece un incidente en 5 minutos) o **LOF** (comportamiento raro durante 2 minutos seguidos) | Mirar el tablero, sobre todo el uso del pool de la BD y la cola. Tener listo el runbook. **Todavía no se ejecutan acciones** |
| 🔴 `incidente` | La **detección** (probabilidad ≥ 0,89 de que haya un incidente ahora) | Seguir el flujo de la sección 3 |

**Sobre las falsas alarmas.** En prueba, la detección da 0,05 falsas alarmas por día, la anticipación 0,52 y LOF 0,29. Un `riesgo` que no se convierte en `incidente` en unos 10 minutos probablemente fue una falsa alarma. Hay que anotarlo (sirve para medir la deriva), no ignorarlo.

**La alerta del umbral fijo no es suficiente.** El umbral fijo (p95 > 800 ms o error > 2 %) no ve las saturaciones: detecta solo el 53 % de ellas, porque una saturación sube primero el pool y la cola, no la latencia. Si el modelo dice `incidente` y el umbral fijo no, **se le cree al modelo**. El postmortem `INC-2026-001` es un ejemplo.

## 3. Flujo general ante un incidente

1. **Confirmar (minuto 0–1).** Abrir el tablero y mirar los gráficos de latencia, error, pool y cola. ¿Hay síntomas reales?
2. **Pedir la recomendación (minuto 1–3).** Llamar a `POST /recomendacion` o usar el tablero, que muestra la acción a los 3 minutos. Si hay logs, enviarlos: con logs el recomendador acierta el 100 % en escenarios nuevos.
   - **En el minuto 1 la recomendación puede ser "desconocido" (RB-00)**, porque todavía hay poca información. En prueba acierta el 100 % desde el minuto 2. Si en el minuto 1 sale RB-00, se vuelve a pedir en el minuto 2 antes de escalar.
   - Mirar la **confianza** y los **incidentes parecidos** que devuelve. Si la confianza es baja o hay `novedad: true`, aplicar RB-00.
3. **Mitigar.** Ejecutar los pasos de la ficha que corresponda (sección 4). La acción la ejecuta una persona, nunca el sistema.
4. **Verificar.** Cada ficha tiene un criterio de verificación. El incidente no se cierra hasta que se cumple durante 5 minutos seguidos.
5. **Comunicar.** Usar la plantilla de la sección 6 al abrir el incidente, cada 15 minutos y al cerrar.
6. **Cerrar y escribir el postmortem.** Todo P1, y todo incidente que el sistema no detectó o detectó mal, lleva postmortem en los 5 días hábiles siguientes (plantilla en `docs/postmortem.md`).

## 4. Fichas por tipo de falla

### RB-01 · Latencia en la base de datos (P2)

- **Síntomas:** la latencia p95 y la media suben juntas; la cola de la API crece; los errores siguen bajos.
- **Acción:** revisar las consultas lentas en la base de datos y desviar las lecturas a la réplica.
- **Pasos:**
  1. Abrir el panel de la BD y ordenar las consultas por tiempo promedio.
  2. Cancelar las consultas que llevan más de 30 s.
  3. Activar la lectura desde la réplica para las consultas de saldo.
  4. Si no baja en 5 minutos, escalar al DBA de turno.
- **Responsable:** DBA de turno.
- **Verificación:** p95 < 800 ms y cola de la API cerca de 0.

### RB-02 · Errores de la pasarela del banco (P1)

- **Síntomas:** la tasa de error sube de golpe; en los logs aparece `upstream bank returned 502 Bad Gateway`; la latencia casi no cambia.
- **Acción:** activar los reintentos con espera y abrir un caso con el banco.
- **Pasos:**
  1. Confirmar en los logs que los errores vienen de la pasarela (`status=502`) y de qué banco (`bank=`).
  2. Activar el circuit breaker con reintentos y espera exponencial.
  3. Abrir un caso con el proveedor del banco, con los `request_id` afectados.
  4. Avisar a soporte al cliente si la tasa de error pasa del 5 %.
- **Responsable:** equipo de integraciones.
- **Verificación:** tasa de error < 2 % durante 5 minutos.

### RB-03 · Saturación del pool de conexiones (P1)

- **Síntomas:** el uso del pool de la BD sube por encima del 50–70 % y no baja, y la cola crece a ratos. **La latencia p95 puede seguir por debajo de 800 ms**, por eso el umbral fijo no la ve. Suele tener un precursor: el pool sube unos minutos antes del incidente.
- **Acción:** liberar las conexiones del pool y reiniciar el proceso que las retiene.
- **Pasos:**
  1. Listar las conexiones abiertas por proceso y ubicar la que no se libera.
  2. Reiniciar el worker o proceso que tiene la fuga.
  3. Subir temporalmente el tamaño del pool si la cola sigue creciendo.
  4. Registrar el hallazgo para corregir la fuga en el código.
- **Responsable:** SRE de turno.
- **Verificación:** uso del pool < 50 % y p95 < 800 ms.

### RB-04 · Lentitud de la pasarela del banco (P1)

- **Síntomas:** la latencia sube mucho; en los logs aparecen timeouts (`504`) hacia el banco; los workers de la API quedan bloqueados esperando.
- **Acción:** bajar el timeout hacia el banco, encolar los pagos y conmutar al banco de respaldo.
- **Pasos:**
  1. Confirmar los timeouts (504) hacia el banco en los logs.
  2. Reducir el timeout para no bloquear a los workers de la API.
  3. Encolar los pagos no urgentes para reprocesarlos.
  4. Conmutar al banco de respaldo si la lentitud dura más de 10 minutos.
- **Responsable:** equipo de integraciones.
- **Verificación:** p95 < 800 ms y sin timeouts durante 5 minutos.
- **Nota:** este tipo de falla **no estaba en el entrenamiento** del recomendador. Sin logs, 9 de 13 casos se escalan como RB-00 (lo correcto) y 4 se confunden con latencia (RB-01). Si se sigue RB-01 y la BD está bien, hay que revisar los logs del banco.

### RB-00 · Incidente no reconocido (P1)

- **Cuándo:** el recomendador marca `novedad: true`, la confianza es baja, o ninguna ficha encaja.
- **Acción:** escalar al comandante de incidentes y diagnosticar a mano.
- **Pasos:**
  1. Declarar el incidente y abrir la sala de guerra.
  2. Revisar los logs WARN/ERROR del período y los paneles de SLI.
  3. Documentar los síntomas y la causa en el postmortem.
  4. Agregar el incidente a la base del recomendador con su causa real.
- **Responsable:** comandante de incidentes.
- **Verificación:** causa identificada y SLO recuperado.

## 5. Cuando el que falla es el sistema de detección

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| La API no arranca: `Falta JWT_SECRETO en el .env` | El `.env` no tiene la clave | `python -m scripts.configurar_api` y volver a arrancar |
| La API no arranca: `ModeloNoConfiable` | Un `.joblib` cambió y no coincide con el registro | **No forzar la carga.** Ver con `python -m modelos.registro verificar` cuál es. Si el cambio fue un reentrenamiento legítimo, registrarlo (`registrar`) y que lo revise otra persona antes de promoverlo. Si nadie lo cambió, tratarlo como un incidente de seguridad |
| La API responde 500 en todo, o tarda mucho en el login | MongoDB está apagado | `Get-Service MongoDB`; arrancarlo como administrador |
| Un usuario recibe 429 al entrar | Bloqueo por 5 intentos fallidos en 5 minutos | Esperar 5 minutos. Si sospecha que alguien intenta entrar con su cuenta, revisar `/auditoria?usuario=...` |
| Hay que quitarle el acceso a alguien ya | Persona que sale del equipo o cuenta comprometida | Poner `activo: false` en su usuario en MongoDB. Sus tokens dejan de servir de inmediato |
| Sospecha de que se filtró la clave JWT | El `.env` se compartió o se subió por error | Generar una clave nueva (borrar la línea `JWT_SECRETO` y correr `configurar_api`) y reiniciar la API. Todos los tokens se invalidan |
| Muchas falsas alarmas (más de 1 por día durante una semana) | Deriva: la plataforma cambió | `python -m modelos.deriva`. Si alguna variable tiene PSI > 0,25, reentrenar |
| Las falsas alarmas se concentran en quincena o en cierta franja | Sesgo por contexto | `python -m modelos.sesgos` y revisar la brecha (criterio: ≤ 0,5 por día) |
| Un modelo nuevo funciona peor que el anterior | Mal reentrenamiento | Rollback: `python -m modelos.registro promover <modelo> <versión anterior>` y reiniciar la API |
| El tablero no muestra gráficos | Sin internet para cargar Chart.js desde cdnjs | Revisar la conexión. La API sigue funcionando por `/docs` |

**Arrancar y apagar la API:**

```powershell
uvicorn api.main:app --host 127.0.0.1 --port 8000
```

La API tarda unos 12 segundos en cargar los modelos. Mientras tanto, `/salud` no responde.

## 6. Plantilla de comunicación

```
[INCIDENTE <P1/P2>] <servicio> · <estado: investigando / mitigando / resuelto>
Inicio: <hora>   Detectado por: <modelo / LOF / umbral fijo / cliente>
Impacto: <qué no funciona y a quién afecta>
Causa probable: <tipo de falla> (recomendador: <RB-xx>, confianza <x>)
Acción en curso: <paso del runbook>   Responsable: <nombre>
Próxima actualización: <hora, máximo 15 min>
```

## 7. Comandos útiles

```powershell
python -m modelos.registro listar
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
```powershell
python -m pytest tests -v
```

El último comando sirve para comprobar que la API y sus controles de seguridad siguen funcionando después de cualquier cambio. `linea_tiempo_incidente` reconstruye, para el postmortem, lo que vio el sistema minuto a minuto alrededor de una falla.
