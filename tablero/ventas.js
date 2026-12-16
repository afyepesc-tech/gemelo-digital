/* Modulo Ventas del portal: ventas semanales de 45 tiendas (dataset Retail Data Analytics de Kaggle).
   Usa api(), $, css() y celda() de app.js (scripts clasicos que comparten el ambito global). */
"use strict";

const ventas = { graficos: {}, opciones: null, pronostico: null, corte: 0 };

// US$ 1,2 M · US$ 6.737,2 M (montos en dolares, con formato colombiano)
function dolares(x, d = 1) {
  if (x === null || x === undefined) return "—";
  const f = (v, n) => v.toLocaleString("es-CO", { minimumFractionDigits: n, maximumFractionDigits: n });
  if (Math.abs(x) >= 1e6) return `US$ ${f(x / 1e6, d)} M`;
  if (Math.abs(x) >= 1e3) return `US$ ${f(x / 1e3, d)} mil`;
  return `US$ ${f(x, 0)}`;
}
const entero = (x) => (x === null || x === undefined ? "—" : x.toLocaleString("es-CO"));
const porcentaje = (x, d = 1, signo = false) => {
  if (x === null || x === undefined) return "—";
  const t = `${(100 * x).toLocaleString("es-CO", { maximumFractionDigits: d, minimumFractionDigits: d })} %`;
  return signo && x > 0 ? `+${t}` : t;
};
const fechaCorta = (iso) => {
  const [a, m, d] = iso.split("-");
  return `${d}/${m}/${a}`;
};

function avisoVentas(texto) {
  $("v-aviso").textContent = texto || "";
  $("v-aviso").classList.toggle("oculto", !texto);
}

window.cargarVentas = async function cargarVentas() {
  if (!ventas.opciones) {
    try {
      ventas.opciones = await api("/datos/ventas/opciones");
    } catch (e) {
      if (e.message !== "401") avisoVentas(`No se pudieron cargar los datos de ventas (${e.message}). ¿Se ejecutó python -m ventas.etl?`);
      return;
    }
    for (const t of ventas.opciones.tipos) $("v-tipo").add(new Option(`Tipo ${t}`, t));
    for (const c of ventas.opciones.categorias) $("v-categoria").add(new Option(c, c));
    llenarTiendas();
  }
  await pintarVentas();
};

// La lista de tiendas se limita al tipo elegido
function llenarTiendas() {
  const sel = $("v-tienda"), tipo = $("v-tipo").value, actual = sel.value;
  sel.replaceChildren(new Option("Todas", ""));
  for (const t of ventas.opciones.tiendas.filter((x) => !tipo || x.tipo === tipo)) {
    sel.add(new Option(`Tienda ${t.tienda} · tipo ${t.tipo} · ${entero(t.tamano)} pies²`, String(t.tienda)));
  }
  sel.value = [...sel.options].some((o) => o.value === actual) ? actual : "";
}
$("v-tipo").addEventListener("change", () => { llenarTiendas(); pintarVentas(); });
$("v-tienda").addEventListener("change", pintarVentas);
$("v-categoria").addEventListener("change", pintarVentas);
$("v-limpiar").addEventListener("click", () => {
  $("v-tipo").value = ""; $("v-categoria").value = "";
  llenarTiendas(); $("v-tienda").value = "";
  pintarVentas();
});

async function pintarVentas() {
  const q = new URLSearchParams();
  for (const [param, id] of [["tipo", "v-tipo"], ["tienda", "v-tienda"], ["categoria", "v-categoria"]]) {
    if ($(id).value) q.set(param, $(id).value);
  }
  let d;
  const pedidoPronostico = api(`/datos/ventas/pronostico?${q}`).catch((e) => ({ disponible: false, motivo: e.message }));
  const pedidoPatrones = api(`/datos/ventas/patrones?${q}`).catch((e) => ({ disponible: false, motivo: e.message }));
  try {
    d = await api(`/datos/ventas/resumen?${q}`);
  } catch (e) {
    if (e.message !== "401") avisoVentas(e.message === "Error 404"
      ? "Esa combinación de filtros no tiene ventas." : `No se pudo cargar el resumen (${e.message}).`);
    return;
  }
  avisoVentas(d.kpis.semanas ? "" : "Esa combinación de filtros no tiene ventas.");
  pintarKpisVentas(d.kpis);
  pintarSemanal(d.semanal);
  barras("v-g-tiendas", d.tiendas, d.kpis.ventas_total);
  barras("v-g-categorias", d.categorias, d.kpis.ventas_total);
  pintarFestivos(d.festivos);
  pintarTipos(d.por_tipo);
  pintarCalidad(d.calidad || {});
  pintarPronostico(await pedidoPronostico);
  pintarPatrones(await pedidoPatrones);
}

// ---------------------------------------------------------------- pronostico (Ventas 2)
const NOMBRE_METODO = { combinado: "Sistema combinado", modelo: "Modelo XGBoost solo", ingenuo: "Ingenuo (semana pasada)",
                        estacional: "Estacional (hace un año)", media4: "Media de 4 semanas", arbol: "Árbol de decisión solo" };

function pintarPronostico(p) {
  ventas.pronostico = p;
  const hay = p && p.disponible;
  $("v-p-cuerpo").classList.toggle("oculto", !hay);
  $("v-p-aviso").classList.toggle("oculto", !!hay);
  if (!hay) {
    $("v-p-aviso").textContent = `El pronóstico no está disponible (${(p && p.motivo) || "sin datos"}).`;
    $("v-cortes").replaceChildren(); $("v-p-tabla").replaceChildren();
    return;
  }
  const s = p.siguiente;
  $("v-p-fecha").textContent = fechaCorta(s.fecha);
  $("v-p-valor").textContent = dolares(s.pronostico);
  const dif = (base) => (base ? ` (${porcentaje(s.pronostico / base - 1, 1, true)} el pronóstico)` : "");
  $("v-p-ingenuo").textContent = `${dolares(s.ingenuo)}${dif(s.ingenuo)}`;
  $("v-p-estacional").textContent = `${dolares(s.estacional)}${dif(s.estacional)}`;
  $("v-p-series").textContent = entero(s.series);
  $("v-p-fuente").textContent = Object.entries(s.fuente)
    .map(([k, n]) => `${k === "modelo" ? "modelo XGBoost" : "regla de hace un año (temporada alta)"} en ${entero(n)} series`).join(" · ") || "—";
  $("v-p-registro").textContent = p.registro ? `v${p.registro.version} · ${p.registro.sha256}` : "sin registrar";

  // Ultimas 13 semanas reales y el punto pronosticado
  const etiquetas = [...p.historia.fecha, s.fecha];
  const nulos = p.historia.fecha.map(() => null);
  const op = opcionesBase();
  op.scales = {
    x: Object.assign(ejeComun(), { grid: { display: false }, ticks: { color: css("--tenue"), maxRotation: 0, autoSkip: true, maxTicksLimit: 7,
      callback: function (v) { return fechaCorta(this.getLabelForValue(v)).slice(0, 5); } } }),
    y: Object.assign(ejeComun(), { ticks: { color: css("--tenue"), callback: (v) => dolares(v, 0) } }),
  };
  op.plugins.tooltip = { callbacks: { title: (it) => `Semana del ${fechaCorta(it[0].label)}`, label: (ctx) => ` ${ctx.dataset.label}: ${dolares(ctx.raw, 2)}` } };
  const punto = (label, valor, color, estilo) => ({ type: "line", label, data: [...nulos, valor], borderColor: color, backgroundColor: color,
                                                    pointRadius: 6, pointStyle: estilo, showLine: false });
  nuevo("v-g-siguiente", {
    data: { labels: etiquetas, datasets: [
      { type: "line", label: "Real", data: [...p.historia.ventas, null], borderColor: css("--sli"), backgroundColor: css("--sli"),
        borderWidth: 2, pointRadius: 2, tension: 0.2 },
      punto("Pronóstico", s.pronostico, css("--serie-anticipa"), "circle"),
      punto("Semana pasada", s.ingenuo, css("--tenue"), "rectRot"),
      punto("Hace un año", s.estacional, css("--serie-umbral"), "triangle"),
    ] },
    options: op,
  });

  const cont = $("v-cortes");
  cont.replaceChildren();
  ventas.corte = Math.min(ventas.corte, p.cortes.length - 1);
  p.cortes.forEach((c, i) => {
    const b = document.createElement("button");
    b.type = "button"; b.setAttribute("role", "tab");
    b.textContent = c.corte;
    b.setAttribute("aria-selected", String(i === ventas.corte));
    b.addEventListener("click", () => { ventas.corte = i; pintarPronostico(ventas.pronostico); });
    cont.appendChild(b);
  });
  pintarCorte(p.cortes[ventas.corte]);
  pintarArbol(p.arbol);
}

// ---------------------------------------------------------------- árbol de decisión (Ventas 2b)
function pintarArbol(a) {
  $("v-arbol").classList.toggle("oculto", !a);
  if (!a) return;
  const tb = $("v-arbol-cortes");
  tb.replaceChildren();
  for (const c of a.cortes) {
    const tr = document.createElement("tr");
    celda(tr, c.corte);
    celda(tr, `${c.profundidad_elegida} (${entero(c.hojas)} hojas)`, "num");
    const mejor = Math.min(c.wmae_modelo, c.wmae_xgboost, c.wmae_mejor_ingenuo, c.wmae_arbol_3);
    for (const v of [c.wmae_arbol_3, c.wmae_modelo, c.wmae_xgboost, c.wmae_mejor_ingenuo]) {
      celda(tr, entero(Math.round(v)), `num ${v === mejor ? "mejor" : ""}`);
    }
    tb.appendChild(tr);
  }
  const ul = $("v-arbol-reglas");
  ul.replaceChildren();
  const reglas = [...a.reglas_profundidad_3].sort((x, y) => y.parte_de_las_filas - x.parte_de_las_filas);
  for (const r of reglas) {
    const li = document.createElement("li");
    li.textContent = `Si ${r.texto} → ${dolares(r.venta_pronosticada)} por semana (${porcentaje(r.parte_de_las_filas)} de los casos)`;
    ul.appendChild(li);
  }
  const imp = Object.entries(a.importancia).slice(0, 5);
  $("v-arbol-imp").textContent = imp.map(([k, v]) => `${k} ${porcentaje(v, 0)}`).join(" · ");
  $("v-arbol-registro").textContent = a.registro ? `v${a.registro.version} · ${a.registro.sha256}` : "sin registrar";
}

function pintarCorte(c) {
  if (!c) return;
  const sem = c.semanas, mejor = c.mejor_ingenuo || "estacional";
  const op = opcionesBase();
  op.scales = {
    x: Object.assign(ejeComun(), { grid: { display: false }, ticks: { color: css("--tenue"), maxRotation: 0, autoSkip: true, maxTicksLimit: 7,
      callback: function (v) { return fechaCorta(this.getLabelForValue(v)).slice(0, 5); } } }),
    y: Object.assign(ejeComun(), { ticks: { color: css("--tenue"), callback: (v) => dolares(v, 0) } }),
  };
  op.plugins.tooltip = { callbacks: { title: (it) => `Semana del ${fechaCorta(it[0].label)}${sem.temporada_alta[it[0].dataIndex] ? " · temporada alta" : ""}`,
                                      label: (ctx) => ` ${ctx.dataset.label}: ${dolares(ctx.raw, 2)}` } };
  const valores = [...sem.real, ...sem.combinado, ...sem[mejor]];
  const maximo = Math.max(...valores) * 1.04, minimo = Math.min(...valores) * 0.96;
  op.scales.y.min = minimo; op.scales.y.max = maximo;
  op.plugins.tooltip.filter = (it) => it.dataset.label !== "Temporada alta";
  nuevo("v-g-validacion", {
    data: { labels: sem.fecha, datasets: [
      { type: "bar", label: "Temporada alta", data: sem.temporada_alta.map((t) => (t ? [minimo, maximo] : null)), backgroundColor: css("--incidente"),
        barPercentage: 1, categoryPercentage: 1, order: 9 },
      { type: "line", label: "Real", data: sem.real, borderColor: css("--sli"), backgroundColor: css("--sli"), borderWidth: 2, pointRadius: 2, order: 1 },
      { type: "line", label: "Sistema combinado", data: sem.combinado, borderColor: css("--serie-anticipa"), backgroundColor: css("--serie-anticipa"),
        borderWidth: 2, pointRadius: 0, order: 2 },
      { type: "line", label: NOMBRE_METODO[mejor], data: sem[mejor], borderColor: css("--serie-umbral"), backgroundColor: css("--serie-umbral"),
        borderWidth: 1.5, borderDash: [5, 4], pointRadius: 0, order: 3 },
    ] },
    options: op,
  });
  const tb = $("v-p-tabla");
  tb.replaceChildren();
  const base = c.wmae[mejor];
  for (const m of ["combinado", "modelo", "arbol", "ingenuo", "estacional", "media4"].filter((x) => x in c.wmae)) {
    const tr = document.createElement("tr");
    const v = c.wmae[m];
    celda(tr, NOMBRE_METODO[m] + (m === mejor ? " · mejor regla" : ""), m === "combinado" ? "mejor" : "");
    celda(tr, v === null ? "—" : entero(Math.round(v)), "num");
    const rel = v !== null && base ? v / base - 1 : null;
    celda(tr, m === mejor ? "—" : porcentaje(rel, 1, true), `num ${rel === null ? "" : rel < 0 ? "ok" : rel > 0 ? "mal" : ""}`);
    tb.appendChild(tr);
  }
}

function pintarKpisVentas(k) {
  $("v-total").textContent = dolares(k.ventas_total);
  $("v-total-pie").textContent = `${entero(k.tiendas)} tienda(s) · ${entero(k.categorias)} departamento(s) · ${entero(k.semanas)} semanas`;
  $("v-semanal").textContent = dolares(k.promedio_semanal);
  $("v-semanal-pie").textContent = k.mejor_semana ? `Mejor semana: ${fechaCorta(k.mejor_semana.fecha)} (${dolares(k.mejor_semana.ventas)})` : "";
  $("v-crec").textContent = porcentaje(k.crecimiento_2012, 1, true);
  $("v-crec").className = `kpi-valor ${k.crecimiento_2012 > 0 ? "ok" : k.crecimiento_2012 < 0 ? "mal" : ""}`;
  $("v-crec-pie").textContent = k.semanas_comparadas ? `${k.semanas_comparadas} semanas de febrero a octubre` : "Sin semanas para comparar";
  $("v-fest").textContent = porcentaje(k.efecto_festivo, 1, true);
  $("v-fest-pie").textContent = "Venta promedio de las semanas con festivo";
}

function opcionesBase() {
  return { responsive: true, maintainAspectRatio: false, animation: false,
           interaction: { mode: "index", intersect: false }, plugins: { legend: { display: false } }, scales: {} };
}
const ejeComun = () => ({ grid: { color: css("--rejilla") }, border: { display: false }, ticks: { color: css("--tenue") } });

function nuevo(id, config) {
  if (ventas.graficos[id]) ventas.graficos[id].destroy();
  ventas.graficos[id] = new Chart($(id), config);
}

function pintarSemanal(s) {
  const normal = css("--serie-modelo"), festivo = css("--serie-umbral");
  const op = opcionesBase();
  op.scales = {
    x: Object.assign(ejeComun(), { grid: { display: false },
      ticks: { color: css("--tenue"), maxRotation: 0, autoSkip: true, maxTicksLimit: 12,
               callback: function (v) { const f = this.getLabelForValue(v); return f.slice(0, 7); } } }),
    y: Object.assign(ejeComun(), { ticks: { color: css("--tenue"), callback: (v) => dolares(v, 0) } }),
  };
  op.plugins.tooltip = { callbacks: {
    title: (it) => `Semana del ${fechaCorta(it[0].label)}${s.festivo[it[0].dataIndex] ? " · con festivo" : ""}`,
    label: (ctx) => ` ${dolares(ctx.raw, 2)}` } };
  nuevo("v-g-semanal", {
    type: "bar",
    data: { labels: s.fecha, datasets: [{ data: s.ventas, backgroundColor: s.festivo.map((f) => (f ? festivo : normal)),
                                          borderRadius: 1, barPercentage: 1, categoryPercentage: 0.9 }] },
    options: op,
  });
}

// Top 10 en barras; el resto ("Otros") va en una nota, porque como barra aplastaria a las demas
function barras(id, filas, total) {
  const otros = filas.find((f) => f.nombre.startsWith("Otros ("));
  const top = filas.filter((f) => f !== otros);
  $(`${id}-nota`).textContent = otros
    ? `${otros.nombre.replace("Otros (", "Las otras ").replace(")", "")} suman ${dolares(otros.ventas)} (${porcentaje(total ? otros.ventas / total : null)} del total).`
    : "";
  const op = opcionesBase();
  op.indexAxis = "y";
  op.interaction = { mode: "nearest", axis: "y", intersect: false };
  op.scales = {
    x: Object.assign(ejeComun(), { ticks: { color: css("--tenue"), callback: (v) => dolares(v, 0) } }),
    y: Object.assign(ejeComun(), { grid: { display: false }, ticks: { color: css("--tinta-2") } }),
  };
  op.plugins.tooltip = { callbacks: { label: (ctx) => ` ${dolares(ctx.raw, 2)} · ${porcentaje(total ? ctx.raw / total : null)} del total` } };
  nuevo(id, {
    type: "bar",
    data: { labels: top.map((f) => f.nombre),
            datasets: [{ data: top.map((f) => f.ventas), borderRadius: 2, maxBarThickness: 20, backgroundColor: css("--serie-modelo") }] },
    options: op,
  });
}

function pintarFestivos(lista) {
  const tb = $("v-festivos");
  tb.replaceChildren();
  for (const f of lista) {
    const tr = document.createElement("tr");
    celda(tr, f.festivo);
    celda(tr, f.semanas.map(fechaCorta).join(", "));
    celda(tr, dolares(f.ventas_promedio), "num");
    celda(tr, porcentaje(f.frente_a_normal, 1, true), `num ${f.frente_a_normal > 0 ? "ok" : "mal"}`);
    tb.appendChild(tr);
  }
}

function pintarTipos(lista) {
  const tb = $("v-tipos");
  tb.replaceChildren();
  for (const t of lista) {
    const tr = document.createElement("tr");
    celda(tr, `Tipo ${t.tipo}`);
    celda(tr, entero(t.tiendas), "num");
    celda(tr, entero(t.tamano_mediano), "num");
    celda(tr, dolares(t.promedio_tienda_semana), "num");
    celda(tr, dolares(t.ventas), "num");
    tb.appendChild(tr);
  }
}

function pintarCalidad(c) {
  const dl = $("v-calidad");
  dl.replaceChildren();
  const par = (k, v) => {
    const dt = document.createElement("dt"); dt.textContent = k;
    const dd = document.createElement("dd"); dd.textContent = v;
    dl.append(dt, dd);
  };
  par("Filas en sales.csv", entero(c.filas_sales));
  par("Filas duplicadas quitadas", entero(c.filas_duplicadas));
  par("Filas limpias (plata)", entero(c.filas_plata));
  par("Festivos vacíos completados", entero(c.festivo_vacio));
  par("Registros con venta negativa (devoluciones)", entero(c.ventas_negativas));
  par("Tiendas con tamaño imputado", (c.tamano_imputado || []).join(", ") || "ninguna");
  par("Series tienda-departamento completas", c.series ? `${entero(c.series_completas)} de ${entero(c.series)}` : "—");
  par("Rango de fechas", (c.rango_fechas || []).map(fechaCorta).join(" a "));
  par("Descuentos disponibles desde", c.descuentos_desde ? fechaCorta(c.descuentos_desde) : "—");
}

// ---------------------------------------------------------------- patrones (Ventas 3)
function pintarPatrones(p) {
  const hay = p && p.disponible;
  $("v-a-aviso").textContent = hay ? "" : (p && p.motivo) || "Sin datos de patrones.";
  $("v-a-aviso").classList.toggle("oculto", hay);
  if (p && p.abc) pintarAbc(p.abc);
  if (!hay) return;
  pintarAnomalias(p.anomalias, p.filtros);
  pintarSegmentos(p.segmentos);
}

function pintarAnomalias(a, filtros) {
  $("v-a-alertas").textContent = entero(a.alertas);
  $("v-a-evento").textContent = entero(a.con_evento);
  $("v-a-regla").textContent = `${entero(a.alertas_regla_20)} alertas`;
  $("v-a-registro").textContent = a.registro ? `v${a.registro.version} · ${a.registro.sha256}` : "—";
  const fuerte = css("--serie-umbral"), azul = css("--serie-modelo"), tinta = css("--sli");
  const op = opcionesBase();
  op.scales = {
    x: Object.assign(ejeComun(), { grid: { display: false },
      ticks: { color: css("--tenue"), maxRotation: 0, autoSkip: true, maxTicksLimit: 10,
               callback: function (v) { return this.getLabelForValue(v).slice(0, 7); } } }),
  };
  if (a.tienda) {   // serie de la tienda: venta, esperado y semanas con alerta
    $("v-a-leyenda").replaceChildren();
    const t = a.tienda;
    op.scales.y = Object.assign(ejeComun(), { ticks: { color: css("--tenue"), callback: (v) => dolares(v, 0) } });
    op.plugins.legend = { display: true, labels: { color: css("--tinta-2"), boxWidth: 12, font: { size: 11 } } };
    op.plugins.tooltip = { callbacks: { title: (it) => `Semana del ${fechaCorta(it[0].label)}`, label: (ctx) => ` ${ctx.dataset.label}: ${dolares(ctx.raw, 1)}` } };
    nuevo("v-g-anomalias", { type: "line", options: op, data: { labels: t.fecha, datasets: [
      { label: "venta", data: t.ventas, borderColor: tinta, borderWidth: 1.5, pointRadius: 0 },
      { label: "esperado por el año pasado", data: t.esperado, borderColor: azul, borderWidth: 1, borderDash: [4, 3], pointRadius: 0 },
      { label: "alerta", data: t.ventas.map((v, i) => (t.alerta[i] ? v : null)), showLine: false, pointRadius: 5,
        pointBackgroundColor: fuerte, borderColor: fuerte },
    ] } });
  } else {          // alertas por semana, separando las que caen cerca de una fecha especial
    $("v-a-leyenda").replaceChildren(...leyendaAnomalias());
    const s = a.semanal;
    op.scales.x.stacked = true;
    op.scales.y = Object.assign(ejeComun(), { stacked: true, ticks: { color: css("--tenue"), precision: 0 } });
    op.plugins.tooltip = { callbacks: { title: (it) => `Semana del ${fechaCorta(it[0].label)}`,
      label: (ctx) => ` ${ctx.dataset.label}: ${ctx.raw}`,
      footer: (it) => `Regla del 20 %: ${s.regla_20[it[0].dataIndex]} alertas` } };
    nuevo("v-g-anomalias", { type: "bar", options: op, data: { labels: s.fecha, datasets: [
      { label: "cerca de una fecha especial", data: s.con_evento, backgroundColor: fuerte, barPercentage: 1, categoryPercentage: 0.85 },
      { label: "sin fecha especial", data: s.alertas.map((x, i) => x - s.con_evento[i]), backgroundColor: azul, barPercentage: 1, categoryPercentage: 0.85 },
    ] } });
  }

  const tb = $("v-a-lista");
  tb.replaceChildren();
  for (const r of a.lista.slice(0, 8)) {
    const tr = document.createElement("tr");
    celda(tr, `Tienda ${r.tienda}`);
    celda(tr, fechaCorta(r.fecha));
    celda(tr, r.motivo === "venta"
      ? `${r.direccion === "baja" ? "Vendió menos" : "Vendió más"} (${porcentaje(r.cambio_vs_esperado, 0, true)} frente a lo esperado)`
      : `Cambió la mezcla (${porcentaje(r.cambio_vs_esperado, 0, true)} en el total)`);
    celda(tr, r.motivo === "venta" ? `${r.departamento} (${dolares(r.cambio_departamento, 0)})`
                                   : `${r.departamento} (${porcentaje(r.cambio_departamento, 1, true).replace(" %", " pp")})`);
    celda(tr, r.evento || "—");
    tb.appendChild(tr);
  }
  if (!a.lista.length) {
    const tr = document.createElement("tr");
    celda(tr, filtros.categoria ? `Sin alertas explicadas por ${filtros.categoria} con este filtro.` : "Sin semanas anormales con este filtro.");
    tr.firstChild.colSpan = 5;
    tb.appendChild(tr);
  }
  $("v-a-nota").textContent = `Desde el 06/05/2011 (hace falta un año de historia). ${a.lista.length > 8 ? "Se muestran las 8 de mayor puntaje. " : ""}`
    + "La mayoría de las alertas reales son cambios de mezcla cerca de fechas que el dataset no marca como festivo (Semana Santa y la semana después de Navidad).";

  const ev = $("v-a-eval");
  ev.replaceChildren();
  for (const m of a.evaluacion) {
    const tr = document.createElement("tr");
    if (m.metodo === a.metodo_produccion) tr.className = "elegida";
    celda(tr, m.nombre);
    for (const k of ["recall_caida", "recall_pico", "recall_quiebre"]) celda(tr, porcentaje(m[k], 0), "num");
    celda(tr, m.falsas_por_tienda_anio.toLocaleString("es-CO", { maximumFractionDigits: 2, minimumFractionDigits: 2 }), "num");
    ev.appendChild(tr);
  }
}

function leyendaAnomalias() {
  const partes = [];
  for (const [clase, texto] of [["umbral", "cerca de una fecha especial"], ["modelo", "sin fecha especial"]]) {
    const i = document.createElement("i"); i.className = `ley ${clase}`;
    partes.push(i, document.createTextNode(texto + " "));
  }
  return partes;
}

function pintarSegmentos(s) {
  const colores = [css("--serie-modelo"), css("--serie-umbral"), css("--serie-anticipa"), css("--sli")];
  const nombres = s.resumen.map((r) => r.nombre_segmento);
  const op = opcionesBase();
  op.interaction = { mode: "nearest", intersect: true };
  op.plugins.legend = { display: true, labels: { color: css("--tinta-2"), boxWidth: 10, font: { size: 11 } } };
  op.plugins.tooltip = { callbacks: { label: (ctx) => {
    const t = ctx.raw.t;
    return ` Tienda ${t.tienda} (tipo ${t.tipo}) · ${entero(t.tamano)} pies² · ${dolares(t.venta_semanal)} por semana · temporada ${porcentaje(t.temporada, 0, true)}`;
  } } };
  op.scales = {
    x: Object.assign(ejeComun(), { title: { display: true, text: "tamaño (miles de pies²)", color: css("--tenue") },
                                   ticks: { color: css("--tenue"), callback: (v) => entero(v / 1000) } }),
    y: Object.assign(ejeComun(), { title: { display: true, text: "venta semanal media", color: css("--tenue") },
                                   ticks: { color: css("--tenue"), callback: (v) => dolares(v, 1) } }),
  };
  nuevo("v-g-segmentos", { type: "scatter", options: op, data: { datasets: nombres.map((n, i) => {
    const ts = s.tiendas.filter((t) => t.segmento === n);
    return { label: n, data: ts.map((t) => ({ x: t.tamano, y: t.venta_semanal, t })),
             backgroundColor: colores[i % colores.length], borderColor: css("--tinta"),
             pointRadius: ts.map((t) => (t.elegida ? 8 : 4)), pointBorderWidth: ts.map((t) => (t.elegida ? 2 : 0)),
             pointStyle: ts.map((t) => ({ A: "circle", B: "rect", C: "triangle" }[t.tipo] || "circle")) };
  }) } });

  const tb = $("v-s-tabla");
  tb.replaceChildren();
  for (const r of s.resumen) {
    const tr = document.createElement("tr");
    celda(tr, r.nombre_segmento);
    celda(tr, entero(r.tiendas), "num");
    celda(tr, Object.entries(r.tipos).map(([t, n]) => `${n} ${t}`).join(" · "));
    celda(tr, dolares(r.venta_semanal), "num");
    celda(tr, porcentaje(r.temporada, 0, true), "num");
    tb.appendChild(tr);
  }
  const raras = s.tiendas.filter((t) => t.tipo !== "C" && s.resumen.length > 1 && t.segmento === s.resumen[s.resumen.length - 1].nombre_segmento);
  $("v-s-nota").textContent = `k-means con ${s.k} grupos (silueta ${s.silueta.toLocaleString("es-CO", { maximumFractionDigits: 2 })}; con más grupos baja de 0,3: las tiendas no forman grupos marcados). `
    + `Acuerdo con el tipo A/B/C: ARI ${s.ari_frente_al_tipo.toLocaleString("es-CO", { maximumFractionDigits: 2 })}. `
    + (raras.length ? `Se comportan como tiendas pequeñas aunque su tipo diga otra cosa: ${raras.map((t) => `tienda ${t.tienda} (${t.tipo})`).join(", ")}. ` : "")
    + "Círculo: tipo A, cuadrado: B, triángulo: C.";
}

function pintarAbc(abc) {
  const color = { X: css("--serie-anticipa"), Y: css("--serie-modelo"), Z: css("--serie-umbral") };
  const cs = abc.categorias;
  const op = opcionesBase();
  op.interaction = { mode: "index", intersect: false };
  op.scales = {
    x: Object.assign(ejeComun(), { grid: { display: false }, ticks: { display: false } }),
    y: Object.assign(ejeComun(), { ticks: { color: css("--tenue"), callback: (v) => porcentaje(v, 0) } }),
    y2: { position: "right", min: 0, max: 1, grid: { display: false }, border: { display: false },
          ticks: { color: css("--tenue"), callback: (v) => porcentaje(v, 0) } },
  };
  op.plugins.tooltip = { callbacks: {
    title: (it) => { const c = cs[it[0].dataIndex]; return `${c.categoria} · clase ${c.abc}${c.xyz}${c.categoria === abc.elegida ? " (elegido)" : ""}`; },
    label: (ctx) => (ctx.datasetIndex === 0
      ? ` ${porcentaje(ctx.raw, 2)} de la venta (${dolares(cs[ctx.dataIndex].ventas)}) · CV ${cs[ctx.dataIndex].cv === null ? "—" : cs[ctx.dataIndex].cv.toLocaleString("es-CO", { maximumFractionDigits: 2 })}`
      : ` acumulado ${porcentaje(ctx.raw, 1)}`) } };
  nuevo("v-g-abc", { type: "bar", options: op, data: { labels: cs.map((c) => c.categoria), datasets: [
    { data: cs.map((c) => c.participacion), backgroundColor: cs.map((c) => color[c.xyz]), barPercentage: 1, categoryPercentage: 0.85,
      borderColor: css("--tinta"), borderWidth: cs.map((c) => (c.categoria === abc.elegida ? 2 : 0)) },
    { type: "line", data: cs.map((c) => c.acumulado), yAxisID: "y2", borderColor: css("--sli"), borderWidth: 1.5, pointRadius: 0 },
  ] } });

  $("v-abc-alcance").textContent = `· ${entero(cs.length)} departamentos con venta`;
  const tb = $("v-abc-matriz");
  tb.replaceChildren();
  for (const a of ["A", "B", "C"]) {
    const tr = document.createElement("tr");
    celda(tr, `${a} (${entero(abc.conteo[a])})`);
    for (const x of ["X", "Y", "Z"]) {
      const m = abc.matriz[a][x];
      const td = document.createElement("td");
      td.className = "celda-abc";
      td.textContent = entero(m.departamentos);
      const sm = document.createElement("small");
      sm.textContent = porcentaje(m.participacion, 1);
      td.appendChild(sm);
      tr.appendChild(td);
    }
    tb.appendChild(tr);
  }

  const te = $("v-abc-error");
  te.replaceChildren();
  const filas = abc.error_pronostico || [];
  for (const r of filas) {
    const tr = document.createElement("tr");
    celda(tr, `${r.grupo} · ${r.clase}`);
    celda(tr, porcentaje(r.combinado, 1), "num");
    celda(tr, porcentaje(r.mejor_regla, 1), "num");
    celda(tr, porcentaje(r.mejora, 0), "num ok");
    te.appendChild(tr);
  }
  $("v-abc-error-nota").textContent = filas.length
    ? "Error relativo (WMAE / venta) de la validación por cortes del pronóstico, para toda la cadena. El error crece de A a C y de X a Z, y el sistema combinado gana en todas las clases."
    : "La tabla de error por clase se muestra para toda la cadena (sin filtro de tipo ni tienda).";
}
