# Guion de la demostración en vivo (Hito 8.2)

La demostración dura entre 5 y 6 minutos y va en la diapositiva 20 de `docs/presentaciones/Final_mi_tienda_inteligente.pptx`. La idea es mostrar con el sistema funcionando lo mismo que se contó en el postmortem INC-2026-001: el aviso llega antes de que empiece el incidente, el umbral fijo nunca alerta y el recomendador sugiere la acción correcta.

## Antes de la sustentación (el mismo día)

1. Iniciar todo (MongoDB, entorno virtual y VS Code):

   ```powershell
   cd C:\proyectos\gemelo-digital; .\.venv\Scripts\Activate.ps1; if ((Get-Service MongoDB).Status -ne "Running") { Start-Process powershell -Verb RunAs -Wait -ArgumentList "-Command Start-Service MongoDB" }; git pull; code .
   ```

2. Encender la API en una terminal aparte y dejarla abierta. Tarda unos 20 segundos en cargar los modelos:

   ```powershell
   uvicorn api.main:app --host 127.0.0.1 --port 8000
   ```

3. Comprobar que respondió con `{"estado":"ok", ...}` y los 5 modelos:

   ```powershell
   Invoke-RestMethod http://127.0.0.1:8000/salud
   ```

4. Abrir http://127.0.0.1:8000/ en el navegador **antes** de empezar. Tener a mano la contraseña de `admin_1`.
5. Revisar que haya internet: el tablero carga Chart.js desde cdnjs.
6. Dejar abiertas tres ventanas en este orden: la presentación, el navegador con el tablero y una terminal en la carpeta del proyecto con el entorno activo.

## Paso a paso (lo que se hace y lo que se dice)

| # | Tiempo | Qué hacer | Qué decir |
|---|---|---|---|
| 1 | 0:00 | Mostrar la terminal con uvicorn corriendo | "La API está corriendo en el equipo, con FastAPI. Antes de cargar cada modelo verifica su huella SHA-256 contra el registro." |
| 2 | 0:30 | En el tablero, iniciar sesión con `admin_1` | "Para ver datos hay que iniciar sesión. El token dura 30 minutos y se borra al cerrar la pestaña." |
| 3 | 1:00 | En el selector de escenario, elegir `esc_0015` | "Este es un día de quincena del conjunto de prueba. Arriba están los SLIs frente a los SLOs: ese día no se cumplió la disponibilidad ni la latencia." |
| 4 | 1:45 | Señalar el cuadro **Modelo frente a umbral fijo** | "El modelo detecta todas las fallas del día y algunas las avisa antes. El umbral fijo se pierde la saturación." |
| 5 | 2:15 | En **Incidentes del día**, hacer clic en la falla 3 (saturación, 18:20) | "Este es el incidente del postmortem. Fíjense que la latencia nunca pasa de 800 ms: el máximo fue 759. Por eso el umbral no se entera." |
| 6 | 3:00 | Pulsar **Reproducir el día** (o arrastrar la barra hasta cerca de las 18:10) y dejar que avance | "A las 18:14 el estado pasa a *riesgo*, por la anticipación y LOF. El incidente empieza a las 18:20 y a las 18:21 la detección lo marca como *incidente*." |
| 7 | 4:00 | Mostrar la recomendación del incidente | "Desde el minuto 2 recomienda RB-03: liberar conexiones del pool y reiniciar el proceso que las retiene. Es la acción correcta para una saturación." |
| 8 | 4:30 | Pulsar Esc para volver al día completo y abrir http://127.0.0.1:8000/docs | "Esta es la documentación de la API. Cada ruta pide un rol." |
| 9 | 5:00 | En la terminal, correr la prueba de seguridad rápida (abajo) | "Sin token la API responde 401. No entrega datos a nadie que no haya iniciado sesión." |
| 10 | 5:20 | Si queda tiempo, correr las pruebas | "Son 69 pruebas, 44 siguiendo el OWASP API Security Top 10. Tardan unos 25 segundos." |

Comando del paso 9 (debe mostrar `401`):

```powershell
try { Invoke-WebRequest http://127.0.0.1:8000/datos/escenarios -UseBasicParsing } catch { [int]$_.Exception.Response.StatusCode }
```

Comando del paso 10 (debe terminar en `69 passed`):

```powershell
python -m pytest tests -q
```

## Si algo falla en vivo (plan B)

| Problema | Qué hacer |
|---|---|
| La API no arranca o no conecta con MongoDB | Revisar el servicio con `Get-Service MongoDB`. Si no se arregla en 30 segundos, pasar a las capturas H7.1, H7.2 y H7.3 de `docs/evidencias/` |
| El tablero sale sin gráficos | No hay internet para cargar Chart.js. Mostrar las capturas y seguir con `/docs` y las pruebas, que no necesitan internet |
| El login responde 429 | Hubo 5 intentos fallidos en 5 minutos. Esperar o reiniciar la API (el bloqueo se guarda en memoria) |
| El token venció (401 dentro del tablero) | Salir e iniciar sesión otra vez |
| Se acaba el tiempo | Saltar al paso 6 directamente: la reproducción del incidente es lo más importante |

En cualquier caso, la línea de tiempo de la diapositiva 17 (Figura H7.6) cuenta la misma historia que la demostración.

## Después de la demostración

Para apagar la API, pulsar `Ctrl + C` en su terminal. Para apagar todo:

```powershell
Stop-Process -Name Code -ErrorAction SilentlyContinue; Start-Process powershell -Verb RunAs -Wait -ArgumentList "-Command Stop-Service MongoDB"; deactivate
```
