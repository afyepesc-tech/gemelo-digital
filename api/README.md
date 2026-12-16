# API segura del gemelo digital (Hito 7.1)

API hecha con FastAPI que sirve los modelos del proyecto: detección, anticipación, anomalías y el recomendador del runbook. Tiene login, roles, validación de la entrada y auditoría.

## Puesta en marcha (una sola vez)

Desde la raíz del proyecto, con el entorno virtual activo y MongoDB encendido:

```powershell
pip install -r requirements.txt
```
```powershell
python -m scripts.configurar_api
```
```powershell
python -m scripts.crear_usuario admin1 admin "Nombre Apellido"
```

- `configurar_api` agrega al `.env` una clave `JWT_SECRETO` aleatoria. El `.env` no se sube a GitHub.
- `crear_usuario` pide la contraseña por teclado sin mostrarla y guarda solo su hash argon2. La contraseña necesita mínimo 12 caracteres y al menos 3 de estos tipos: minúsculas, mayúsculas, números y símbolos. Los demás usuarios los crea el administrador desde la API (`POST /usuarios`).

## Ejecutar

```powershell
uvicorn api.main:app --host 127.0.0.1 --port 8000
```

La documentación interactiva queda en http://127.0.0.1:8000/docs. El botón **Authorize** sirve para iniciar sesión.

## Rutas y roles

| Ruta | Método | Quién puede | Qué hace |
|---|---|---|---|
| `/salud` | GET | cualquiera | Estado de la API y modelos cargados |
| `/auth/token` | POST | cualquiera | Login (formulario `username`, `password`); devuelve un JWT de 30 min |
| `/auth/estado` | GET | cualquiera | `{"primer_inicio": true}` solo si la base no tiene usuarios y la petición viene del mismo equipo |
| `/auth/primer-usuario` | POST | cualquiera, **solo desde el mismo equipo y solo con la base vacía** | Crea el primer administrador (el rol siempre es `admin`) y devuelve su token. Con un usuario ya creado responde 409; desde otro equipo, 403. Es lo que usa la pantalla *"Bienvenido: cree su usuario"* del portal |
| `/usuarios/yo` | GET | autenticado | Datos del usuario actual |
| `/usuarios` | GET, POST | admin | Listar y crear usuarios |
| `/prediccion` | POST | operador, admin | Estado del último minuto: detección, anticipación, anomalía (LOF) y umbral fijo |
| `/recomendacion` | POST | operador, admin | Runbook recomendado para un incidente (síntomas + logs opcionales) |
| `/modelos` | GET | analista, operador, admin | Descripción, umbral y huella SHA-256 de cada modelo |
| `/auditoria` | GET | admin | Últimos eventos (quién, qué ruta, resultado, IP, duración) |
| `/datos/escenarios` | GET | analista, operador, admin | Lista de escenarios con SLIs del día y conjunto (prueba, no visto, etc.) |
| `/datos/escenarios/{id}` | GET | analista, operador, admin | Serie del día, SLIs vs SLOs, modelo vs umbral fijo e incidentes con runbook |
| `/datos/ventas/opciones` | GET | analista, operador, admin | Módulo Ventas: tiendas (tipo y tamaño), tipos y departamentos para los filtros |
| `/datos/ventas/resumen?tienda=&tipo=&categoria=` | GET | analista, operador, admin | Módulo Ventas: KPIs, serie semanal, top de tiendas y departamentos, festivos, tipos de tienda y calidad del dato |
| `/datos/ventas/pronostico?tienda=&tipo=&categoria=` | GET | analista, operador, admin | Módulo Ventas: pronóstico de la semana siguiente y validación por cortes (lo deja calculado el notebook 14; la API no carga el .joblib) |
| `/datos/ventas/patrones?tienda=&tipo=&categoria=` | GET | analista, operador, admin | Módulo Ventas: semanas anormales, segmentos de tiendas (los deja calculados el notebook 15) y clasificación ABC-XYZ de departamentos (se calcula con el filtro) |
| `/datos/ventas/negocio` | POST (archivo) | analista, operador, admin | Mi negocio (Ventas 4): recibe un CSV propio en el formato mínimo (campo `archivo`, máximo 5 MB y 200.000 filas) y devuelve el pronóstico por categoría con el método que mejor validó y el efecto del calendario colombiano. El archivo se procesa en memoria y no se guarda; la auditoría solo registra su tamaño, su extensión y los primeros 16 caracteres de su SHA-256. Como mucho 2 archivos se procesan a la vez. |
| `/tablero/` | GET | página pública (los datos piden login) | Portal HTML con los módulos Monitoreo (`#monitoreo`) y Ventas (`#ventas`), con Chart.js |

## Tablero (Hito 7.2)

Con la API encendida, abra http://127.0.0.1:8000/ (redirige a `/tablero/`) e inicie sesión con cualquier rol. El tablero muestra:

- **SLIs del día frente a los SLOs:** disponibilidad (≥ 99,5 %), minutos con p95 ≤ 800 ms (≥ 99 %), presupuesto de error usado y minutos en incidente.
- **Modelo frente a umbral fijo en ese día:** fallas detectadas, fallas avisadas antes, MTTD y falsas alarmas.
- **Gráficos:**
  - latencia p95 y tasa de error con su límite y las franjas de incidente real;
  - carriles de alertas (incidente real, modelo y umbral fijo);
  - probabilidades de detección y anticipación.
- **Incidentes del día** con la acción del runbook recomendada a los 3 minutos. Al hacer clic en una fila se ve ese incidente de cerca (Esc vuelve al día completo).
- **Reproducir el día:** avanza minuto a minuto y muestra el estado y la recomendación como los vería el ingeniero de guardia.

El tablero no tiene scripts ni estilos en línea, y se sirve con una política CSP estricta: solo scripts propios y Chart.js 4.4.1 desde cdnjs. Necesita internet para cargar Chart.js. El token se guarda en `sessionStorage`, así que se borra al cerrar la pestaña.

## Controles de seguridad

- **Contraseñas:** se guardan con argon2id y nunca se devuelven ni se auditan.
- **Tokens:** JWT firmado con HS256, con vencimiento de 30 minutos. Se rechazan los tokens vencidos, los que no tienen firma (`alg=none`) y los firmados con otra clave. El rol del token tiene que coincidir con el que está guardado en la base.
- **Fuerza bruta:** después de 5 intentos fallidos en 5 minutos para el mismo usuario e IP, el login responde 429.
- **Login:** el mensaje de error es el mismo si el usuario no existe o si la contraseña está mal, para no revelar qué usuarios existen.
- **Nombres de usuario:** no distinguen mayúsculas. Se guardan y se buscan en minúscula (`Admin_1` entra como `admin_1`), así que no se pueden crear dos cuentas que solo cambien en mayúsculas. La contraseña sí distingue mayúsculas.
- **Validación con pydantic:**
  - rangos (tasa de error y uso del pool entre 0 y 1, latencias ≥ 0, etc.);
  - minutos consecutivos;
  - tamaños máximos (1.440 minutos y 5.000 líneas de log);
  - se rechazan los campos desconocidos (422).
- **Cabeceras:** `nosniff`, `X-Frame-Options: DENY`, `no-store`. CORS solo para localhost.
- **Errores internos:** se responde "Error interno", sin mostrar detalles del servidor.
- **Errores de validación (422):** dicen qué campo falló y por qué, pero no repiten el valor recibido. No se aceptan `NaN` ni infinitos.
- **Auditoría:** cada petición queda en la colección `auditoria` de MongoDB. En las predicciones se guardan también las probabilidades y la versión (SHA-256) de los modelos usados.

## Pruebas

```powershell
python -m pytest tests -v
```

Son 69 pruebas: 25 de funcionalidad y seguridad básica (`tests/test_api.py`) y 44 de seguridad organizadas según el OWASP API Security Top 10 (`tests/test_seguridad.py`, hito 7.5). Usan un almacén en memoria y no tocan MongoDB. El detalle y los fallos que encontraron están en `docs/pruebas_seguridad.md`.
