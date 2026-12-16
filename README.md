# Mi Tienda Inteligente

**Minería de datos para pronóstico y alertas en pequeños negocios.**

Proyecto integrador de Minería de datos (apoyo: Modelado y Simulación, SRE + Observabilidad), Universidad San Mateo.
Integrantes: Andres Felipe Yepes Castillo, Yurley Molina González.

El proyecto empezó como un gemelo digital de una plataforma de pagos para detectar incidentes. Después se amplió a ventas, con la meta de que sirva para una tienda pequeña. Tiene dos partes que se ven en un mismo portal web:

- **Monitoreo.** Un simulador (gemelo digital) de una plataforma de pagos genera telemetría con fallas inyectadas. Sobre esos datos se construyen modelos que detectan, anticipan y diagnostican incidentes, y se comparan con la alerta tradicional por umbral fijo.
- **Ventas.** Con datos reales de 45 tiendas (Kaggle) se pronostica la venta de la semana siguiente (XGBoost y un árbol de decisión), se encuentran semanas anormales y se segmentan tiendas y departamentos. El módulo **Mi negocio** lleva lo mismo a una tienda pequeña: pronóstico de 14 días, calendario colombiano (quincenas, prima, festivos) y proyección a 3 y 6 meses. Trae de ejemplo la **Tienda La Esquina** (simulada), que se ve sin subir archivos.

## Empezar

1. **Levantar el proyecto en otro computador:** [INSTALACION.md](INSTALACION.md). Con `.\scripts\reconstruir.ps1` se regeneran datos y modelos.
2. **Abrir el portal:**

```powershell
uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Después se entra a http://127.0.0.1:8000/tablero/ con el usuario que crea cada persona (`python -m scripts.crear_usuario`). No hay contraseñas en el repositorio.

## Documentos

- **Plan y avance por hitos:** [docs/00_plan_proyecto.md](docs/00_plan_proyecto.md). Los documentos de cada hito están en [docs](docs) y las evidencias en [docs/evidencias](docs/evidencias).
- **Informe final:** [docs/Informe_final_mi_tienda_inteligente.pdf](docs/Informe_final_mi_tienda_inteligente.pdf). La presentación está en [docs/presentaciones](docs/presentaciones).
- **Fichas de los modelos:** [Monitoreo](docs/ficha_modelo.md) · [Ventas](docs/ficha_modelo_ventas.md).
- **API, roles y seguridad:** [api/README.md](api/README.md). El registro de modelos está en [modelos/registro/README.md](modelos/registro/README.md).
- **Ejemplo de tienda de barrio:** [docs/ejemplos/LEEME.md](docs/ejemplos/LEEME.md).

| Carpeta | Contenido |
|---|---|
| `simulador/` | Simulador SimPy, fallas, logs de texto y generación de escenarios hacia MongoDB |
| `lakehouse/` | Pipeline ELT con capas bronce, plata y oro (Parquet) |
| `modelos/` | Partición, variables temporales, métricas, registro de modelos (MLOps), deriva y sesgos |
| `ventas/` | Módulo Ventas: ELT, pronóstico (XGBoost y árbol de decisión), anomalías, segmentación, calendario colombiano, Mi negocio y proyección |
| `analisis/` | Notebooks 01 a 16: EDA, modelos, anomalías, clustering, reglas, series de tiempo, NLP, escalabilidad, recomendador y Ventas |
| `api/` y `tablero/` | API FastAPI segura y portal web (Monitoreo, Ventas y Mi negocio) |
| `tests/` | Pruebas automáticas de funcionalidad y seguridad |
| `scripts/` | Reconstrucción completa, respaldo de MongoDB, usuarios de la API e informe final |
| `docs/` | Documentos, evidencias, informe, presentaciones y el archivo de la Tienda La Esquina |
| `datos/respaldo_mongo/` | Respaldo de la base de datos (8 MB) |
