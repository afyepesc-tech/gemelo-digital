# Archivos de ejemplo para el módulo "Mi negocio"

> **Datos simulados.** Ninguno de estos archivos es de un negocio real. Se generan con un programa del proyecto y sirven para probar el portal y para comparar lo que estima con lo que se puso en la simulación.

## `tienda_la_esquina_simulada.csv`

Ventas de la "Tienda La Esquina", una tienda de barrio colombiana **inventada**, como las exportaría un sistema de caja.

| Dato | Valor |
|---|---|
| Período | 2 de enero de 2024 a 30 de noviembre de 2026 (35 meses, dos diciembres completos) |
| Filas | 30.280: una por día, turno (mañana, tarde, noche) y categoría |
| Columnas | `Fecha` (día/mes/año), `Turno`, `Producto`, `Cantidad`, `Valor venta` (con `$` y miles con punto) |
| Separador | punto y coma (`;`), como lo guarda Excel en Colombia |
| Categorías | Abarrotes, Lácteos y huevos, Bebidas y gaseosas, Cerveza y licores, Panadería, Aseo y hogar, Frutas y verduras, Carnes frías y embutidos, Mecato y dulces, Cigarrillos |
| Venta total | unos $ 1.650 millones en los 35 meses |

**Cómo usarlo:** en el portal, módulo **Mi negocio**, botón *Seleccionar archivo*, elegir este CSV y *Pronosticar*. El portal suma los turnos de cada día (avisa que sumó 19.680 filas), ignora la columna `Turno`, pronostica los próximos 14 días por categoría y proyecta de diciembre de 2026 a mayo de 2027.

### Lo que se puso en la simulación (para comparar con el portal)

- **Semana:** viernes y sábado venden más; el domingo abre medio día. La cerveza vende casi el doble el sábado.
- **Cierra** el 1 de enero y el 25 de diciembre: esos días no tienen filas.
- **Pago de quincena:** abarrotes +30 %, aseo +40 %, carnes frías +25 %, cerveza +35 %, el resto +10 %.
- **Prima** (20-30 de junio y 14-20 de diciembre): cerveza +30 %, carnes frías +25 %, abarrotes +15 %, el resto +8 %.
- **Navidad** (21-31 de diciembre): cerveza +80 %, panadería +50 %, carnes frías +40 %, abarrotes y mecato +30 %, el resto +10 %.
- **Festivos:** cerveza +40 %, panadería +5 %, el resto −15 %. **Puentes:** cerveza +25 %, mecato +10 %.
- **Precios:** suben 5,2 % en enero de 2025 y 5,1 % en enero de 2026. El volumen crece 3 % al año.
- **Competencia:** el 1 de agosto de 2025 abre un supermercado de descuento cerca: abarrotes −10 % y aseo −8 % desde ese día. El modelo no lo sabe; lo va notando con los datos.

El efecto que muestra el portal se calcula con la **venta total** de la tienda, así que queda en medio de los valores por categoría (por ejemplo, la quincena da cerca de +21 %).

Para regenerarlo (sale idéntico, semilla 2026):

```powershell
python -m ventas.ejemplo_tienda_esquina
```

## `tablero/ejemplo_tienda_barrio.csv`

El ejemplo más pequeño que usa el botón *Probar con el ejemplo*: 5 categorías, una fila por día, de enero de 2025 a noviembre de 2026. Se genera con `python -m ventas.ejemplo_negocio`.
