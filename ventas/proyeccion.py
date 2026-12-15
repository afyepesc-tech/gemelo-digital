"""Proyección de la venta a 3 y 6 meses (paso V4b).

Para planear un semestre (compras, flujo de caja, metas), el pronóstico de 14 días no alcanza. Aquí se
proyecta la venta mes a mes. Métodos:

  A  igual que el mismo período del año anterior (día por día, alineado por día de la semana: 364 días)
  B  A multiplicado por el crecimiento: los últimos 90 días frente a los mismos 90 días del año anterior
  C  regresión sobre el logaritmo de la venta con tendencia, día de la semana, calendario colombiano
     (quincena, prima, Navidad, festivos, puentes) y, si hay más de 15 meses de historia, el mes del año.
     Se proyecta día por día con el calendario del período que viene (Semana Santa cambia de mes, cada mes
     tiene distinta cantidad de sábados y festivos) y se suma por mes.
  BC el promedio de B y C. ES EL QUE SE USA cuando hay historia para medir el crecimiento (15 meses o más);
     si no, se usa C. A queda solo como referencia.

Por qué no se elige "el mejor" con la validación: en la primera versión se elegía el método con menor
error en los 6 meses anteriores al último dato. Con los datos reales de Kaggle eso salió peor que usar B
siempre (3,1 % frente a 2,1 % de error mes a mes en el primer semestre de 2012): la validación cae en otra
temporada (julio a diciembre) y a veces premiaba a A. El promedio de B y C fue estable en las dos pruebas
(2,4 % y 2,0 %). Esta regla se decidió después de ver la primera prueba; la segunda y el ejemplo la
confirman (ventas/evaluar_proyeccion.py).

Validación y rango: se corta la historia 6 meses antes del último dato, se proyectan esos 6 meses con lo
anterior y se comparan con lo real. El error del método en uso da el rango, con un mínimo de ±5 %. Con
menos de 18 meses de historia no se puede validar y el rango es de ±15 %.

Días cerrados: si un día de la semana (o los festivos) estuvo cerrado en la mayoría de las últimas 8
semanas, se proyecta en 0 y no entra al ajuste de la regresión.
"""
import warnings

import numpy as np
import pandas as pd

from ventas.calendario import calendario_colombia

EFECTOS = ["pago_quincena", "prima", "temporada_navidad", "festivo_co", "puente"]
NOMBRES = {"A": "Igual que el año anterior", "B": "Año anterior + crecimiento",
           "C": "Tendencia + día de la semana + calendario colombiano",
           "BC": "Promedio de: año anterior + crecimiento, y tendencia + calendario"}
RANGO_MINIMO = 0.05
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
MESES_PROYECCION = 6
RANGO_SIN_VALIDAR = 0.15
MESES_PARA_MES_DEL_ANIO = 15
LAMBDA = 1.0     # ridge suave: estabiliza los coeficientes con pocos casos de un efecto


def _paso(frec):
    return pd.Timedelta(days=1 if frec == "D" else 7)


def _anio(frec):
    return 364 if frec == "D" else 52      # períodos en un año, conservando el día de la semana


def _mes_de(fechas, frec):
    """Mes al que pertenece cada período (en semanal, el del jueves de la semana)."""
    f = pd.DatetimeIndex(fechas) + (pd.Timedelta(days=3) if frec == "W" else pd.Timedelta(0))
    return f.to_period("M")


def _futuro(ultima, frec, meses=MESES_PROYECCION):
    """Del período siguiente al último dato hasta el final del mes número `meses` después del actual."""
    fin = (ultima.to_period("M") + meses).to_timestamp(how="end").normalize()
    return pd.date_range(ultima + _paso(frec), fin, freq="D" if frec == "D" else "7D")


# ------------------------------------------------------------------ método C: regresión
def _matriz(fechas, frec, t0, con_mes):
    fechas = pd.DatetimeIndex(fechas)
    cal = calendario_colombia(fechas, frec)
    cols = [np.ones(len(fechas)), (fechas - t0).days / 365.25]
    nombres = ["base", "tendencia"]
    if frec == "D":
        for k in range(1, 7):
            cols.append((fechas.day_of_week == k).astype(float))
            nombres.append(f"dia_{k}")
    for e in EFECTOS:
        cols.append(cal[e].to_numpy(float))
        nombres.append(e)
    if con_mes:
        mes = _mes_de(fechas, frec).month
        for m in range(2, 13):
            cols.append((mes == m).astype(float))
            nombres.append(f"mes_{m}")
    return np.column_stack(cols), nombres


def _cerrados(y, frec, futuras, cal_hist, cal_fut):
    """Máscara de los períodos futuros que se proyectan en 0 (día de la semana o festivo que se cierra)."""
    cerrado = np.zeros(len(futuras), bool)
    if frec != "D":
        return cerrado
    ult = y.iloc[-56:]
    dias_cerrados = set()
    for k in range(7):
        dias = ult[ult.index.day_of_week == k]
        if len(dias) and (dias <= 0).mean() >= 0.8:
            cerrado |= futuras.day_of_week == k
            dias_cerrados.add(k)
    fest = y[cal_hist["festivo_co"].to_numpy()]
    if len(fest) >= 3 and (fest <= 0).mean() >= 0.8:
        cerrado |= cal_fut["festivo_co"].to_numpy()
    # Fechas fijas en que el negocio cierra todos los años (por ejemplo, 25 de diciembre y 1 de enero).
    # No cuentan los años en que esa fecha cayó en un día de la semana que el negocio cierra siempre.
    for i, f in enumerate(futuras):
        antes = [f - pd.DateOffset(years=k) for k in (1, 2, 3)]
        vistos = [y.get(d) for d in antes if y.index[0] <= d <= y.index[-1] and d.day_of_week not in dias_cerrados]
        if vistos and all(v is not None and v <= 0 for v in vistos):
            cerrado[i] = True
    return cerrado


def metodo_c(y, frec, futuras):
    """Devuelve (proyección por período, tendencia anual estimada)."""
    t0 = y.index[0]
    meses_hist = (y.index[-1] - y.index[0]).days / 30.44
    con_mes = meses_hist >= MESES_PARA_MES_DEL_ANIO
    abiertos = y > 0
    if abiertos.sum() < 20:
        return np.repeat(y.mean(), len(futuras)), None
    X, nombres = _matriz(y.index, frec, t0, con_mes)
    c = max(1.0, 0.01 * float(y[abiertos].median()))
    z = np.log(y[abiertos].to_numpy(float) + c)
    Xa = X[abiertos.to_numpy()]
    pen = LAMBDA * np.eye(X.shape[1])
    pen[0, 0] = pen[1, 1] = 0.0        # la base y la tendencia no se penalizan
    beta = np.linalg.solve(Xa.T @ Xa + pen, Xa.T @ z)
    resid = z - Xa @ beta
    ajuste = float(np.mean(np.exp(resid)))      # corrección al volver del logaritmo (smearing de Duan)
    Xf, _ = _matriz(futuras, frec, t0, con_mes)
    pred = np.exp(Xf @ beta) * ajuste - c
    cal_hist = calendario_colombia(y.index, frec)
    cal_fut = calendario_colombia(futuras, frec)
    pred[_cerrados(y, frec, futuras, cal_hist, cal_fut)] = 0.0
    return np.clip(pred, 0, None), float(np.exp(beta[1]) - 1)


# ------------------------------------------------------------------ métodos A y B
def metodo_a(y, frec, futuras):
    """Mismo período del año anterior. None si la historia no alcanza a cubrirlo."""
    atras = futuras - pd.Timedelta(days=364)
    if atras.min() < y.index[0]:
        return None
    pos = y.index.get_indexer(atras)
    if (pos < 0).any():          # período anterior al año pasado aún no visto: se repite el año de antes
        pos = np.where(pos < 0, y.index.get_indexer(atras - pd.Timedelta(days=364)), pos)
        if (pos < 0).any():
            return None
    return y.to_numpy(float)[pos]


def crecimiento(y, frec):
    """Últimos 90 días (13 semanas) frente a los mismos del año anterior; None si no hay con qué comparar."""
    n = 90 if frec == "D" else 13
    a = _anio(frec)
    if len(y) < a + n:
        return None
    reciente, antes = y.iloc[-n:].sum(), y.iloc[-n - a:-a].sum()
    return float(reciente / antes - 1) if antes > 0 else None


def metodo_b(y, frec, futuras):
    a, g = metodo_a(y, frec, futuras), crecimiento(y, frec)
    return None if a is None or g is None else a * (1 + g)


def metodo_bc(y, frec, futuras):
    b = metodo_b(y, frec, futuras)
    return None if b is None else (b + metodo_c(y, frec, futuras)[0]) / 2


METODOS = {"A": metodo_a, "B": metodo_b, "C": lambda y, f, fut: metodo_c(y, f, fut)[0], "BC": metodo_bc}


# ------------------------------------------------------------------ proyección completa
def _por_mes(fechas, valores, frec):
    s = pd.Series(np.asarray(valores, float), index=_mes_de(fechas, frec))
    return s.groupby(level=0).sum()


def _proyectar_tabla(t, frec, futuras):
    """{método: proyección total por período} sumando categorías (None si el método no aplica)."""
    out = {}
    for m, f in METODOS.items():
        partes = [f(t[c], frec, futuras) for c in t.columns]
        out[m] = None if any(p is None for p in partes) else np.sum(partes, axis=0)
    return out


def validar(t, frec, meses=MESES_PROYECCION):
    """Proyecta los últimos `meses` meses completos con la historia anterior y mide el error de cada método."""
    ultimo_mes = _mes_de(t.index[-1:], frec)[0]
    if (t.index[-1] + _paso(frec)).to_period("M") == ultimo_mes:     # el último mes está incompleto
        ultimo_mes -= 1
    inicio = (ultimo_mes - meses + 1).to_timestamp()
    hist = t[t.index < inicio]
    if len(hist) == 0 or (hist.index[-1] - hist.index[0]).days < 365:
        return None
    real = t[(t.index >= inicio) & (_mes_de(t.index, frec) <= ultimo_mes)]
    preds = _proyectar_tabla(hist, frec, real.index)
    real_mes = _por_mes(real.index, real.sum(axis=1), frec)
    errores = {}
    for m, p in preds.items():
        if p is None:
            continue
        pm = _por_mes(real.index, p, frec)
        errores[m] = {
            "mensual": float(np.abs(pm - real_mes).sum() / real_mes.sum()),
            "tres_meses": float(abs(pm.iloc[:3].sum() / real_mes.iloc[:3].sum() - 1)),
            "seis_meses": float(abs(pm.sum() / real_mes.sum() - 1)),
            "meses": [{"mes": str(k), "real": float(real_mes[k]), "proyeccion": float(pm[k])} for k in real_mes.index],
        }
    return {"desde": str(inicio.date()), "hasta": str(real.index[-1].date()), "errores": errores}


def proyectar(t, frec, meses=MESES_PROYECCION):
    """t: tabla fecha x categoría (negocio.series). Devuelve la proyección mensual para la API."""
    avisos = []
    dias_hist = (t.index[-1] - t.index[0]).days
    if dias_hist < 365 - 7:
        return {"disponible": False,
                "motivo": f"Se necesita al menos un año de historia para proyectar meses; el archivo trae {dias_hist // 30} meses."}
    val = validar(t, frec, meses)
    futuras = _futuro(t.index[-1], frec, meses)
    total_hist = t.sum(axis=1)
    preds = _proyectar_tabla(t, frec, futuras)
    metodo = "BC" if preds["BC"] is not None else "C"
    if metodo == "C":
        avisos.append("Con menos de 15 meses de historia no se puede medir el crecimiento frente al año anterior: "
                      "se usa solo la tendencia con el calendario")
    err = val["errores"].get(metodo) if val and val["errores"] else None
    if err:
        r_mes, r3, r6 = (max(err[k], RANGO_MINIMO) for k in ("mensual", "tres_meses", "seis_meses"))
    else:
        r_mes = r3 = r6 = RANGO_SIN_VALIDAR
        avisos.append("Con menos de 18 meses de historia no se puede validar la proyección: el rango de ±15 % es una guía, no una medida")
    p = preds[metodo]
    _, tendencia = metodo_c(total_hist, frec, futuras)
    pm = _por_mes(futuras, p, frec)
    meses_hist = _por_mes(total_hist.index, total_hist, frec)
    actual = _mes_de(t.index[-1:], frec)[0]
    filas = []
    for k, v in pm.items():
        parcial = k == actual
        anterior = meses_hist.get(k - 12)
        filas.append({"mes": str(k), "nombre": f"{MESES[k.month - 1]} {k.year}" + (" (resto del mes)" if parcial else ""),
                      "parcial": bool(parcial), "proyeccion": float(v), "bajo": float(v * (1 - r_mes)),
                      "alto": float(v * (1 + r_mes)), "anio_anterior": None if anterior is None else float(anterior),
                      "cambio": None if not anterior else float(v / anterior - 1)})
    completos = [f for f in filas if not f["parcial"]]

    def total(n, r):
        v = sum(f["proyeccion"] for f in completos[:n])
        ant = [f["anio_anterior"] for f in completos[:n]]
        return {"meses": n, "desde": completos[0]["mes"], "hasta": completos[n - 1]["mes"], "proyeccion": v,
                "bajo": v * (1 - r), "alto": v * (1 + r),
                "anio_anterior": sum(ant) if all(a is not None for a in ant) else None}

    categorias = []
    for c in t.columns:
        pc = METODOS[metodo](t[c], frec, futuras)
        if pc is None:
            pc = METODOS["C"](t[c], frec, futuras)
        pmc = _por_mes(futuras, pc, frec)
        pmc = pmc[[not (k == actual) for k in pmc.index]]
        categorias.append({"categoria": str(c), "tres_meses": float(pmc.iloc[:3].sum()), "seis_meses": float(pmc.iloc[:6].sum())})
    categorias.sort(key=lambda x: -x["seis_meses"])
    ultimos = meses_hist[[not ((k == actual) and (t.index[-1] + _paso(frec)).to_period("M") == actual) for k in meses_hist.index]]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = crecimiento(total_hist, frec)
    return {
        "disponible": True, "metodo": metodo, "nombre_metodo": NOMBRES[metodo], "validado": bool(err),
        "validacion": val, "rango_mensual": r_mes, "tendencia_anual": tendencia, "crecimiento_90_dias": g,
        "meses": filas, "total_3": total(3, r3), "total_6": total(min(6, len(completos)), r6),
        "categorias": categorias,
        "historia_mensual": [{"mes": str(k), "valor": float(v)} for k, v in ultimos.iloc[-12:].items()],
        "avisos": avisos,
    }
