# Gemelo digital: detección temprana de incidentes con minería de datos

Proyecto integrador de Minería de datos (apoyo: Modelado y Simulación, SRE + Observabilidad), Universidad San Mateo.
Integrantes: Andres Felipe Yepes Castillo, Yurley Molina González.

Un simulador (gemelo digital) de una plataforma de pagos genera telemetría con fallas inyectadas. Sobre esos datos se construyen
modelos que detectan, anticipan y diagnostican incidentes, y se comparan con la alerta tradicional por umbral fijo.

- **Cómo levantar el proyecto en otro computador:** [INSTALACION.md](INSTALACION.md)
- **Plan y avance por hitos:** [docs/00_plan_proyecto.md](docs/00_plan_proyecto.md)
- **Documentos de cada hito:** carpeta [docs](docs) · **evidencias:** [docs/evidencias](docs/evidencias)

| Carpeta | Contenido |
|---|---|
| `simulador/` | Simulador SimPy, fallas, logs de texto y generación de escenarios hacia MongoDB |
| `lakehouse/` | Pipeline ELT con capas bronce, plata y oro (Parquet) |
| `modelos/` | Partición, variables temporales, métricas, resultados y artefactos |
| `analisis/` | Notebooks de EDA, modelos, anomalías, clustering, reglas, series de tiempo, NLP y escalabilidad |
| `scripts/` | Respaldo de MongoDB, prueba de PySpark y reconstrucción completa |
| `datos/respaldo_mongo/` | Respaldo de la base de datos (8 MB) |
