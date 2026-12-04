# Registro de modelos y monitoreo de deriva (Hito 7.3, MLOps)

## Qué guarda el registro

`registro_modelos.json` (versionado en git) tiene una entrada por cada artefacto de `modelos/artefactos/`, con su historial de versiones. Cada versión guarda:

| Campo | Para qué sirve |
|---|---|
| `version` | Versión semántica (1.0.0, 1.1.0…). Se crea una nueva cada vez que el archivo cambia |
| `sha256` | Huella del `.joblib`. Identifica exactamente qué archivo está en uso |
| `huella_datos` | SHA-256 de las tablas oro de entrenamiento, de la partición y de la lista de variables, más la fecha de la ejecución del lakehouse y las semillas |
| `entorno` | Commit de git, versión de Python y de las librerías |
| `metricas` | Recall de fallas, MTTD, falsas alarmas por día y PR-AUC en prueba y en no vistos, **recalculados** al registrar (no copiados a mano) |
| `estado` | `produccion`, `componente` (lo usa otro modelo), `archivado` o `experimento` |
| `retirada` | Si una versión se retiró, la fecha y el motivo. No se borra del historial |

## Comandos

```powershell
python -m modelos.registro listar
```
```powershell
python -m modelos.registro registrar --nota "por que se reentreno"
```
```powershell
python -m modelos.registro verificar
```
```powershell
python -m modelos.registro recalcular modelo_anticipacion
```
```powershell
python -m modelos.registro promover modelo_anticipacion 1.1.0
```
```powershell
python -m modelos.registro retirar modelo_anticipacion 1.0.0 --motivo "texto"
```
```powershell
python -m modelos.deriva
```
```powershell
python -m modelos.sesgos
```

- `listar` muestra la tabla de modelos, el estado y la versión en producción.
- `registrar` agrega una versión nueva solo a los artefactos que cambiaron.
- `verificar` devuelve el código de salida 1 si algún modelo en producción no coincide con su huella.
- `recalcular` vuelve a calcular las métricas de la versión en producción.
- `promover` vuelve a una versión anterior (rollback) o sube una nueva.
- `retirar` marca una versión como retirada; queda en el historial con su motivo.
- `deriva` calcula el PSI de cada variable frente a entrenamiento y genera `H7_04_deriva_psi.png`.
- `sesgos` compara los modelos en quincena frente a día normal, por franja horaria y por tipo de falla, y genera `H7_05_sesgos_quincena.png` (hito 7.4).

## Cómo lo usa la API

Antes de cargar cada `.joblib`, la API calcula su SHA-256 y lo compara con la versión en producción del registro. Si no coincide, o si el modelo no está registrado, **no lo carga** y no arranca (`ModeloNoConfiable`). Lo hace así porque un `.joblib` es un *pickle*, y cargarlo ejecuta código: un archivo cambiado podría ser malicioso.

Cada predicción queda en la auditoría con la versión de los modelos que la produjeron (por ejemplo, `1.1.0+a5e5d159`).

## Lo que encontró el registro

Al registrar los modelos por primera vez, las métricas recalculadas de `modelo_anticipacion` salieron **idénticas** a las de `modelo_deteccion_temporal`. La causa estaba en la celda 12 del notebook 09: un ciclo reutilizaba la variable `m`, y por eso se guardó el modelo de detección como si fuera el de anticipación.

- Se corrigió el notebook y se volvió a ejecutar.
- La versión 1.1.0 es la correcta.
- La 1.0.0 quedó retirada con su motivo.
- Las métricas reportadas en el hito 5 no cambian, porque se calcularon con el modelo correcto antes de que la variable se sobrescribiera.
- Sí cambió la importancia de variables (figura H5_04).

En el hito 7.4, el análisis de sesgos encontró un segundo problema. LOF se validó en el notebook 06 exigiendo **2 minutos seguidos** sobre el umbral, pero el artefacto solo guarda el umbral, así que el registro y la API lo aplicaban con 1 minuto (8,95 falsas alarmas por día en vez de 0,29). La regla ahora está en `SEGUIDAS_ANOMALIA` (`modelos/metricas.py`), la usan el registro, la API y `modelos/sesgos.py`, y las métricas de LOF e Isolation Forest se recalcularon. El `.joblib` no cambió, así que la versión sigue siendo la 1.0.0. El detalle está en `docs/gobernanza_etica.md`.

## Deriva de datos (PSI)

PSI < 0,10 es estable; entre 0,10 y 0,25 es deriva moderada (hay que vigilar); > 0,25 es deriva fuerte (hay que reentrenar). Se mide en minutos sin incidente, para no confundir la deriva con las fallas.

- Validación, prueba y no vistos: estables (PSI ≤ 0,03 en todas las variables).
- Escenario hipotético de **crecimiento del 30 %** (demanda × 1,3 y latencias × 1,15): deriva fuerte en la demanda (0,28) y en las latencias (1,0 a 1,8). El modelo de detección sigue encontrando el 100 % de las fallas, pero sus falsas alarmas suben de 0,05 a **3,1 por día**, más que el umbral fijo (1,76). Si la plataforma crece, hay que reentrenar, y el PSI avisa antes de que lo noten los operadores.
