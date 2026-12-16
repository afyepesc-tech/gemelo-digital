# Pruebas de seguridad de la API (Hito 7.5)

**Proyecto:** Mi Tienda Inteligente: minería de datos para pronóstico y alertas en pequeños negocios · módulo Monitoreo (gemelo digital de una plataforma de pagos)
**Materia:** Minería de datos, Universidad San Mateo
**Integrantes:** Andres Felipe Yepes Castillo, Yurley Molina González
**Fecha:** diciembre de 2026

En el hito 7.1 la API se construyó con varios controles de seguridad, pero un control que no se prueba es solo una promesa. En este paso escribimos pruebas automáticas que **atacan** la API como lo haría alguien malintencionado, ordenadas según el **OWASP API Security Top 10 (2023)**, que es la lista de riesgos más comunes en APIs.

```powershell
python -m pytest tests -v
```

## 1. Resumen

| | Cantidad |
|---|---|
| Pruebas de funcionalidad y seguridad básica (`tests/test_api.py`, hitos 7.1 a 7.4) | 25 |
| Pruebas de seguridad nuevas (`tests/test_seguridad.py`, hito 7.5) | 44 |
| **Total** | **69, todas pasan** |
| Fallos de seguridad encontrados y corregidos | 2 |

Las pruebas usan un almacén en memoria y una clave JWT aleatoria en cada corrida. No tocan MongoDB ni el `.env`.

## 2. Qué se probó

| Riesgo OWASP | Qué intentamos | Resultado esperado | Pruebas |
|---|---|---|---|
| **API1** Autorización a nivel de objeto | Pedir escenarios con identificadores raros: `esc_1`, `esc_0001' OR 1=1`, `../../.env`, un byte nulo | 404 o 422, nunca datos | 5 |
| **API2** Autenticación rota | Token firmado con HS512 (el servidor usa HS256); tokens sin `exp`, `iat`, `rol` o `sub`; token de un usuario que no existe; usuario desactivado con un token todavía vigente; saltarse el bloqueo cambiando mayúsculas (`OBJETIVO`, `Objetivo`…) | 401, y 429 al quinto intento aunque cambien las mayúsculas | 8 |
| **API3** Exposición de propiedades | Buscar contraseñas, tokens o hashes argon2 en la auditoría, en las respuestas de `/usuarios`, `/auditoria` y `/modelos`, y en `/openapi.json` | Nunca aparecen | 3 |
| **API4** Consumo de recursos sin límite | 1.441 minutos en una predicción, 121 en una recomendación, 6.000 líneas de log, `NaN` e `Infinity` en la latencia, `limite=100000` en la auditoría, cuerpo que no es JSON | 422 | 11 |
| **API5** Autorización a nivel de función | Matriz completa: 8 rutas sensibles × 3 roles, más la petición sin token | Solo los roles permitidos entran; los demás reciben 403, y sin token 401 | 8 |
| **API8** Mala configuración | CORS desde `https://atacante.example`; leer `.env` o `api/config.py` saliéndose de `/tablero/` con `../`, `%2e%2e`, `%2f`, `%5c`; forzar un error interno; cabeceras de seguridad en todas las respuestas; secretos en los archivos de git | Sin cabecera CORS para el atacante, sin archivos fuera de la carpeta, "Error interno" sin detalles, `.env` ignorado por git | 9 |

Además, las pruebas del hito 7.1 ya cubrían la fuerza bruta, la inyección NoSQL en el login, el `alg=none`, los tokens vencidos o firmados con otra clave, el cambio de rol dentro del token, el almacenamiento de contraseñas con argon2id, la validación de campos extra y la verificación SHA-256 de los modelos antes de cargarlos.

## 3. Fallos encontrados

### 3.1 `NaN` e `Infinity` tumbaban la API con un error 500

- **Qué pasaba:** el módulo `json` de Python acepta `NaN`, `Infinity` y números como `1e999` (que se vuelven infinito). Las restricciones de pydantic `ge=0` y `le=600000` no frenaban estos valores, así que pasaban la validación, llegaban al modelo y la respuesta fallaba al convertirse a JSON. El cliente recibía un error 500.
- **Por qué importa:** cualquier operador (o un script con su token) podía provocar errores 500 a voluntad. Además, un `NaN` que llegara al modelo daría probabilidades sin sentido.
- **Corrección:** `allow_inf_nan=False` en la configuración común de los esquemas (`api/esquemas.py`). Ahora responde 422 e indica qué campo falló.

### 3.2 Los errores de validación repetían lo que mandó el cliente

- **Qué pasaba:** al corregir lo anterior apareció un segundo problema. La respuesta 422 de FastAPI incluye por defecto el valor recibido (campo `input`). Con un `NaN` esa respuesta tampoco se podía convertir a JSON, y con un texto enorme la API devolvía de vuelta varios kilobytes de lo que envió el atacante, incluido código como `<script>`.
- **Corrección:** un manejador propio de errores de validación (`api/aplicacion.py`) que devuelve solo el campo, el mensaje y el tipo de error, como máximo 20 errores, y nunca el valor recibido. La prueba `test_error_de_validacion_no_repite_la_entrada` lo verifica.

### 3.3 Falso positivo

El primer intento de buscar secretos en el repositorio marcó `scripts/configurar_api.py`, porque esa línea revisa la longitud de la clave. No había ningún secreto. Se ajustó la prueba para que busque una asignación real (`JWT_SECRETO=` seguido de un valor largo).

## 4. Lo que estas pruebas no cubren

Para ser honestos con el alcance, quedan riesgos que no probamos o que la API todavía no resuelve:

| Riesgo | Situación | Qué haría falta |
|---|---|---|
| **Relleno de credenciales** (probar una contraseña contra muchos usuarios) | El bloqueo es por usuario + IP, así que no frena a quien prueba una contraseña distinta en cada cuenta | Un límite global por IP |
| **Revocar un token antes de que venza** | Solo se puede desactivando al usuario | Una lista de tokens revocados por `jti` |
| **HTTPS** | La API corre en `127.0.0.1` sin TLS | Un proxy con TLS (por ejemplo nginx) si se expone en red |
| **`/docs` público** | La documentación interactiva no pide login | Desactivarla o protegerla en un despliegue real |
| **Vulnerabilidades en librerías** | No se corrió `pip-audit` ni un análisis estático con `bandit` (habría que instalarlos) | Agregarlos a la integración continua |
| **Prueba de carga** | No se midió cuántas peticiones aguanta | Una prueba con `locust` |
| **Inyección NoSQL en MongoDB real** | Las pruebas usan el almacén en memoria. Revisando el código, `AlmacenMongo` siempre arma los filtros con igualdad sobre texto ya validado | Una prueba de integración contra un MongoDB de pruebas |

## 5. Evidencia

*Figura H7.7 – Resultado de la ejecución de las 69 pruebas automáticas de funcionalidad y seguridad de la API (Hito 7).* Archivo: `docs/evidencias/H7_07_pruebas_api.txt` (salida de `python -m pytest tests -v`).
