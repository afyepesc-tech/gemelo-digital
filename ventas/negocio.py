"""Pronóstico para pequeños negocios (paso V4).

La idea: el dueño de una tienda exporta sus ventas a un CSV (desde Excel o el sistema de caja), lo sube al
portal y recibe el pronóstico de los próximos días o semanas por categoría, junto con el efecto de las
fechas colombianas que mueven su venta (quincenas, prima, festivos, puentes y diciembre).

Pasos:
  1. leer_archivo   CSV con "," o ";", coma decimal, $ y separador de miles; nombres de columna en español
                    o inglés (fecha/date, categoria/producto, ventas/valor/total...). Varias filas de la misma
                    fecha y categoría (por ejemplo, cada tiquete) se suman.
  2. preparar       formato mínimo (ventas/formato.py), frecuencia diaria o semanal, rejilla completa
                    (un día sin ventas cuenta como 0).
  3. pronosticar    para cada categoría se prueban 4 métodos con validación por cortes (4 cortes de un
                    horizonte cada uno) y se elige el que menos se equivoca. El error es el WAPE:
                    suma de |error| / suma de ventas ("se equivoca en promedio un 12 %").

Métodos:
  ingenuo        igual que el mismo día de la semana pasada (diario) o que la semana pasada (semanal)
  media          promedio de los últimos 4 mismos días de la semana (diario) o de las últimas 4 semanas
  holt_winters   suavizamiento exponencial con tendencia amortiguada y estacionalidad semanal si hay historia
  calendario     la media de los días "normales" multiplicada por el efecto de cada fecha colombiana,
                 estimado con la propia historia del negocio (ventas/calendario.py)
"""
import csv
import io
import re
import unicodedata
import warnings

import numpy as np
import pandas as pd

from ventas.calendario import calendario_colombia
from ventas.formato import FormatoInvalido, validar

LIMITE_BYTES = 5 * 1024 * 1024
LIMITE_FILAS = 200_000
LIMITE_CATEGORIAS = 30
HORIZONTE = {"D": 14, "W": 4}
HISTORIA_MINIMA = {"D": 56, "W": 26}      # para validar: al menos 8 semanas de días o 26 semanas
CORTES = 4
ESTACION = {"D": 7, "W": 52}
NOMBRES_METODO = {"ingenuo": "Igual que la semana pasada", "media": "Promedio de las últimas 4 semanas",
                  "holt_winters": "Holt-Winters", "calendario": "Promedio + calendario colombiano"}
EFECTOS = {"pago_quincena": "Pago de quincena (día de pago y 2 siguientes)",
           "prima": "Prima de servicios (20-30 de junio, 14-20 de diciembre)",
           "temporada_navidad": "Navidad (21-31 de diciembre)",
           "festivo_co": "Festivo", "puente": "Puente festivo (sábado a lunes)"}

ALIAS = {
    "fecha": ["fecha", "date", "dia", "day", "periodo", "semana", "week", "fecha_venta"],
    "categoria": ["categoria", "category", "producto", "product", "departamento", "dept", "linea", "seccion",
                  "familia", "grupo", "item", "articulo"],
    "ventas": ["ventas", "venta", "valor", "total", "monto", "sales", "weekly_sales", "valor_venta", "importe",
               "venta_total", "ingresos"],
    "tienda": ["tienda", "store", "sucursal", "punto_de_venta", "punto", "local", "sede"],
    "cantidad": ["cantidad", "unidades", "quantity", "qty", "cant"],
    "festivo": ["festivo", "isholiday", "holiday", "es_festivo"],
}


# ------------------------------------------------------------------ lectura del archivo
def _normalizar(nombre):
    t = unicodedata.normalize("NFKD", str(nombre)).encode("ascii", "ignore").decode().lower().strip()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")


def numero(serie):
    """Convierte textos como "$ 1.234.567,50", "1,234.50", "1.500" o "-2300" en números.
    Con un solo tipo de separador se usa la costumbre colombiana: "1.500" son mil quinientos."""
    def uno(x):
        if x is None or (isinstance(x, float) and np.isnan(x)):
            return np.nan
        t = re.sub(r"[^\d,.\-]", "", str(x))
        if not t or t in "-.,":
            return np.nan
        if "," in t and "." in t:
            decimal = "," if t.rfind(",") > t.rfind(".") else "."
            t = t.replace("." if decimal == "," else ",", "").replace(",", ".")
        elif "," in t:
            t = t.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+", t) else t.replace(",", ".")
        elif t.count(".") > 1 or re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
            t = t.replace(".", "")
        try:
            return float(t)
        except ValueError:
            return np.nan
    return serie.map(uno)


def leer_archivo(contenido, avisos=None):
    """bytes de un CSV -> DataFrame con los nombres del formato mínimo (sin validar todavía)."""
    avisos = avisos if avisos is not None else []
    if len(contenido) > LIMITE_BYTES:
        raise FormatoInvalido(f"El archivo pesa más de {LIMITE_BYTES // (1024 * 1024)} MB")
    if contenido[:4] == b"PK\x03\x04":
        raise FormatoInvalido("Parece un archivo de Excel (.xlsx). Guárdelo como CSV desde Excel: "
                              "Archivo > Guardar como > CSV (delimitado por comas)")
    for cod in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = contenido.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    if "\x00" in texto[:2000]:
        raise FormatoInvalido("El archivo no parece un CSV de texto")
    try:
        sep = csv.Sniffer().sniff(texto[:5000], delimiters=",;\t|").delimiter
    except csv.Error:
        sep = ";" if texto[:2000].count(";") > texto[:2000].count(",") else ","
    try:
        df = pd.read_csv(io.StringIO(texto), sep=sep, dtype=str, skipinitialspace=True, nrows=LIMITE_FILAS + 1)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as e:
        raise FormatoInvalido(f"No se pudo leer el CSV: {str(e)[:120]}")
    if len(df) > LIMITE_FILAS:
        raise FormatoInvalido(f"El archivo tiene más de {LIMITE_FILAS:,} filas".replace(",", "."))
    if df.empty:
        raise FormatoInvalido("El archivo no tiene filas de datos")

    nombres = {}
    for col in df.columns:
        n = _normalizar(col)
        for destino, alias in ALIAS.items():
            if n in alias and destino not in nombres.values():
                nombres[col] = destino
                break
    df = df.rename(columns=nombres)[list(nombres.values())]
    if "ventas" not in df:
        raise FormatoInvalido("No encontré la columna de ventas (se aceptan: ventas, venta, valor, total, monto, sales)")
    if "fecha" not in df:
        raise FormatoInvalido("No encontré la columna de fecha (se aceptan: fecha, date, dia, periodo, semana)")
    if "categoria" not in df:
        df["categoria"] = "Total"
        avisos.append("El archivo no tiene categorías: se pronostica la venta total")

    df["ventas"] = numero(df["ventas"])
    iso = df["fecha"].astype(str).str.match(r"^\d{4}-\d{2}-\d{2}")
    fechas = pd.to_datetime(df["fecha"].where(iso), errors="coerce", format="mixed")
    fechas = fechas.fillna(pd.to_datetime(df["fecha"].where(~iso), errors="coerce", dayfirst=True, format="mixed"))
    df["fecha"] = fechas.dt.normalize()
    malas = df["fecha"].isna() | df["ventas"].isna()
    if malas.mean() > 0.05:
        raise FormatoInvalido(f"{int(malas.sum())} de {len(df)} filas tienen una fecha o un valor que no se pudo leer")
    if malas.any():
        avisos.append(f"Se ignoraron {int(malas.sum())} filas con fecha o valor ilegible")
        df = df[~malas]
    if "cantidad" in df:
        df["cantidad"] = numero(df["cantidad"])
    if "festivo" in df:
        df["festivo"] = df["festivo"].astype(str).str.strip().str.lower().isin(["1", "true", "si", "sí", "x", "verdadero"])
    return df


def preparar(df, avisos=None):
    """Formato mínimo + suma de filas repetidas + frecuencia. Devuelve (tabla, frecuencia, info)."""
    avisos = avisos if avisos is not None else []
    filas = len(df)
    df = df.copy()
    df["tienda"] = df["tienda"].astype(str).str.strip() if "tienda" in df else "1"
    df["categoria"] = df["categoria"].astype(str).str.strip().replace({"": "Sin categoría", "nan": "Sin categoría"})
    agg = {"ventas": "sum"}
    if "cantidad" in df:
        agg["cantidad"] = "sum"
    if "festivo" in df:
        agg["festivo"] = "max"
    df = df.groupby(["tienda", "categoria", "fecha"], as_index=False).agg(agg)
    if len(df) < filas:
        avisos.append(f"Se sumaron {filas - len(df)} filas que repetían fecha, categoría y tienda (por ejemplo, tiquetes del mismo día)")
    df = validar(df)

    fechas = np.sort(df["fecha"].unique())
    if len(fechas) < 8:
        raise FormatoInvalido(f"Solo hay {len(fechas)} fechas distintas: se necesitan al menos 8 semanas de historia")
    paso = pd.Series(np.diff(fechas)).dt.days.median()
    if paso <= 1.5:
        frec = "D"
    elif 5 <= paso <= 8:
        frec = "W"
    else:
        raise FormatoInvalido(f"Las fechas vienen cada {paso:.0f} días. Por ahora se aceptan ventas diarias o semanales")
    if frec == "W":   # cada semana se alinea al lunes en que empieza
        df["fecha"] = df["fecha"] - pd.to_timedelta(df["fecha"].dt.day_of_week, unit="D")
        df = df.groupby(["tienda", "categoria", "fecha"], as_index=False)["ventas"].sum()

    tot = df.groupby("categoria")["ventas"].sum().sort_values(ascending=False)
    if len(tot) > LIMITE_CATEGORIAS:
        otras = tot.index[LIMITE_CATEGORIAS - 1:]
        df.loc[df["categoria"].isin(otras), "categoria"] = "Otras"
        avisos.append(f"Hay {len(tot)} categorías: se pronostican las {LIMITE_CATEGORIAS - 1} que más venden y el resto va en \"Otras\"")
    info = {"filas_leidas": filas, "tiendas": int(df["tienda"].nunique()), "categorias": int(df["categoria"].nunique()),
            "desde": str(df["fecha"].min().date()), "hasta": str(df["fecha"].max().date())}
    if info["tiendas"] > 1:
        avisos.append(f"El archivo trae {info['tiendas']} tiendas: se pronostica la suma de todas")
    return df, frec, info


def series(df, frec):
    """Tabla fecha x categoría con todas las fechas (las que no tienen ventas quedan en 0)."""
    t = df.pivot_table(index="fecha", columns="categoria", values="ventas", aggfunc="sum")
    rango = pd.date_range(t.index.min(), t.index.max(), freq="D" if frec == "D" else "7D")
    return t.reindex(rango).fillna(0.0)


# ------------------------------------------------------------------ métodos
def _futuras(ultima, frec, h):
    return pd.date_range(ultima + pd.Timedelta(days=1 if frec == "D" else 7), periods=h, freq="D" if frec == "D" else "7D")


def _repetir_semana(y, frec, h, n_semanas):
    """Promedio de los últimos n mismos días de la semana (diario) o de las últimas n semanas (semanal)."""
    v = y.to_numpy()
    if frec == "W":
        return np.repeat(v[-n_semanas:].mean(), h)
    out = []
    for k in range(h):
        pos = len(v) - 7 + (k % 7)
        idx = [pos - 7 * j for j in range(n_semanas) if pos - 7 * j >= 0]
        out.append(v[idx].mean())
    return np.array(out)


def m_ingenuo(y, frec, h, **_):
    return _repetir_semana(y, frec, h, 1)


def m_media(y, frec, h, **_):
    return _repetir_semana(y, frec, h, 4)


def m_holt_winters(y, frec, h, **_):
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    m = ESTACION[frec]
    estacional = "add" if len(y) >= 2 * m + 4 else None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            ajuste = ExponentialSmoothing(y.to_numpy(float), trend="add", damped_trend=True, seasonal=estacional,
                                          seasonal_periods=m if estacional else None,
                                          initialization_method="estimated").fit(use_brute=False)
            p = ajuste.forecast(h)
        except Exception:   # si no converge, queda la media
            return m_media(y, frec, h)
    p = np.asarray(p, float)
    return p if np.isfinite(p).all() else m_media(y, frec, h)


def factores_calendario(y, frec, cal):
    """Efecto multiplicativo de cada fecha colombiana sobre la venta de esta serie.

    Para cada período se compara la venta con su base: la mediana de los mismos días de la semana de las
    4 semanas anteriores (o de las 8 semanas anteriores, en semanal). El efecto es la mediana de esa razón
    en los períodos con la fecha, dividida por la de los períodos sin ninguna fecha especial. Con pocos
    casos el efecto se encoge hacia 1 (sin efecto) para no exagerar."""
    v = y.to_numpy(float)
    paso, n = (7, 4) if frec == "D" else (1, 8)
    corridos = np.vstack([np.r_[np.full(min(paso * j, len(v)), np.nan), v[:max(len(v) - paso * j, 0)]]
                          for j in range(1, n + 1)])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)   # columnas sin historia: mediana vacía
        base = np.nanmedian(corridos, axis=0)
    base[np.isfinite(corridos).sum(axis=0) < 2] = np.nan
    razon = np.full(len(v), np.nan)
    ok = base > 0
    razon[ok] = v[ok] / base[ok]
    especial = cal[list(EFECTOS)].any(axis=1).to_numpy()
    normal = np.nanmedian(razon[~especial]) if np.isfinite(razon[~especial]).any() else 1.0
    out = {}
    for e in EFECTOS:
        sel = cal[e].to_numpy() & np.isfinite(razon)
        k = int(sel.sum())
        f = float(np.median(razon[sel]) / normal) if k >= 3 and normal > 0 else 1.0
        if not np.isfinite(f) or f <= 0:
            f = 1.0
        out[e] = {"factor": 1 + (f - 1) * k / (k + 5), "periodos": k}
    return out


def m_calendario(y, frec, h, cal, cal_fut, **_):
    """Promedio de los períodos normales multiplicado por los efectos del calendario colombiano."""
    f = factores_calendario(y, frec, cal)
    especial = cal[list(EFECTOS)].any(axis=1).to_numpy()
    # Para la base se quitan los períodos especiales (dividiendo por su efecto) y se promedian 4 semanas
    v = y.to_numpy(float).copy()
    for e in EFECTOS:
        sel = cal[e].to_numpy()
        v[sel] = v[sel] / max(f[e]["factor"], 1e-6)
    limpio = pd.Series(v, index=y.index)
    base = _repetir_semana(limpio, frec, h, 4)
    mult = np.ones(h)
    for e in EFECTOS:
        mult *= np.where(cal_fut[e].to_numpy(), f[e]["factor"], 1.0)
    return base * mult


METODOS = {"ingenuo": m_ingenuo, "media": m_media, "holt_winters": m_holt_winters, "calendario": m_calendario}


def wape(real, pred):
    real, pred = np.asarray(real, float), np.asarray(pred, float)
    s = np.abs(real).sum()
    return float(np.abs(real - pred).sum() / s) if s > 0 else np.nan


# ------------------------------------------------------------------ validación y pronóstico
def _calendarios(indice, frec, h):
    fut = _futuras(indice[-1], frec, h)
    cal = calendario_colombia(list(indice) + list(fut), frec).set_index("fecha")
    return cal.iloc[:len(indice)], cal, fut


def validar_metodos(y, frec, cal_total, h, cortes=CORTES):
    """WAPE de cada método en `cortes` ventanas de h períodos al final de la serie (origen móvil)."""
    n = len(y)
    errores = {m: [] for m in METODOS}
    reales = {m: [] for m in METODOS}
    for j in range(cortes, 0, -1):
        corte = n - j * h
        if corte < HISTORIA_MINIMA[frec]:
            continue
        hist, real = y.iloc[:corte], y.iloc[corte:corte + h].to_numpy()
        cal_h, cal_f = cal_total.iloc[:corte], cal_total.iloc[corte:corte + h]
        for nombre, f in METODOS.items():
            p = np.clip(f(hist, frec, len(real), cal=cal_h, cal_fut=cal_f), 0, None)
            errores[nombre].append(np.abs(real - p).sum())
            reales[nombre].append(np.abs(real).sum())
    return {m: (float(sum(errores[m]) / sum(reales[m])) if reales[m] and sum(reales[m]) > 0 else None) for m in METODOS}


def pronosticar_negocio(df, frec, h=None, cortes=CORTES):
    """Elige el mejor método por categoría y pronostica los próximos h períodos."""
    h = h or HORIZONTE[frec]
    t = series(df, frec)
    cal_hist, cal_todo, fut = _calendarios(t.index, frec, h)
    cal_fut = cal_todo.iloc[len(t.index):]
    puede_validar = len(t) >= HISTORIA_MINIMA[frec] + h
    detalle, pred_total, banda = [], np.zeros(h), np.zeros(h)
    for cat in t.columns:
        y = t[cat]
        err = validar_metodos(y, frec, cal_todo.iloc[:len(t)], h, cortes) if puede_validar else {m: None for m in METODOS}
        validos = {m: e for m, e in err.items() if e is not None and np.isfinite(e)}
        elegido = min(validos, key=validos.get) if validos else "media"
        p = np.clip(METODOS[elegido](y, frec, h, cal=cal_hist, cal_fut=cal_fut), 0, None)
        e = validos.get(elegido)
        pred_total += p
        banda += p * (e if e is not None else 0.3)
        detalle.append({"categoria": str(cat), "venta_historica": float(y.sum()), "metodo": elegido,
                        "nombre_metodo": NOMBRES_METODO[elegido], "error": e, "error_ingenuo": err.get("ingenuo"),
                        "mejora": (1 - e / err["ingenuo"]) if e is not None and err.get("ingenuo") else None,
                        "errores": err, "pronostico": [float(x) for x in p],
                        "factores": {k: v["factor"] for k, v in factores_calendario(y, frec, cal_hist).items()}})
    detalle.sort(key=lambda d: -d["venta_historica"])
    peso = np.array([d["venta_historica"] for d in detalle])
    resumen_metodos = []
    for m in METODOS:
        vals = [(d["errores"][m], w) for d, w in zip(detalle, peso) if d["errores"][m] is not None]
        resumen_metodos.append({"metodo": m, "nombre": NOMBRES_METODO[m],
                                "error": float(sum(e * w for e, w in vals) / sum(w for _, w in vals)) if vals else None,
                                "elegido_en": sum(d["metodo"] == m for d in detalle)})
    total = t.sum(axis=1)
    fact_total = factores_calendario(total, frec, cal_hist)
    calendario = [{"efecto": e, "nombre": EFECTOS[e], "factor": round(fact_total[e]["factor"], 4),
                   "periodos": fact_total[e]["periodos"]} for e in EFECTOS]
    especiales = []
    for f, fila in cal_fut.iterrows():
        cosas = [EFECTOS[e].split(" (")[0] for e in EFECTOS if fila[e] and e != "festivo_co"]
        if fila["nombre_festivo"]:
            cosas.insert(0, f"Festivo: {fila['nombre_festivo']}")
        if cosas:
            especiales.append({"fecha": str(f.date()), "que": " · ".join(cosas)})
    ventana = 120 if frec == "D" else 52
    hist = total.iloc[-ventana:]
    error_sistema = None
    if puede_validar and all(d["error"] is not None for d in detalle):
        error_sistema = float(sum(d["error"] * w for d, w in zip(detalle, peso)) / peso.sum())
    return {
        "frecuencia": frec, "nombre_frecuencia": "diaria" if frec == "D" else "semanal", "horizonte": h,
        "periodos": len(t), "validado": bool(puede_validar), "cortes": cortes,
        "historia": {"fechas": [str(x.date()) for x in hist.index], "total": [float(x) for x in hist]},
        "pronostico": {"fechas": [str(x.date()) for x in fut], "total": [float(x) for x in pred_total],
                       "bajo": [float(max(a - b, 0)) for a, b in zip(pred_total, banda)],
                       "alto": [float(a + b) for a, b in zip(pred_total, banda)]},
        "proximo_total": float(pred_total.sum()),
        "mismo_periodo_anterior": float(total.iloc[-h:].sum()),
        "error_sistema": error_sistema,
        "categorias_detalle": detalle, "metodos": resumen_metodos, "calendario": calendario,
        "fechas_especiales": especiales,
    }


def analizar_archivo(contenido):
    """Todo el proceso para la API: bytes -> resultado. Lanza FormatoInvalido con un mensaje claro."""
    avisos = []
    df = leer_archivo(contenido, avisos)
    df, frec, info = preparar(df, avisos)
    r = pronosticar_negocio(df, frec)
    from ventas.proyeccion import proyectar      # paso V4b: proyección mensual a 3 y 6 meses
    r["proyeccion"] = proyectar(series(df, frec), frec)
    if not r["validado"]:
        avisos.append(f"Con menos de {HISTORIA_MINIMA[frec] + r['horizonte']} {'días' if frec == 'D' else 'semanas'} "
                      "de historia no se puede validar: se usa el promedio de las últimas 4 semanas")
    return _limpiar({**info, **r, "avisos": avisos})


def _limpiar(x):
    """NaN e infinito no existen en JSON: se cambian por None (y los tipos de numpy por los de Python)."""
    if isinstance(x, dict):
        return {k: _limpiar(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_limpiar(v) for v in x]
    if isinstance(x, (np.bool_, bool)):
        return bool(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(x) if np.isfinite(x) else None
    return x
