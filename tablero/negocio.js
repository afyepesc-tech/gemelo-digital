/* Modulo "Mi negocio" del portal (Ventas 4): el usuario sube su propio CSV de ventas y recibe el
   pronostico por categoria y el efecto del calendario colombiano.
   Usa $, estado, cerrarSesion(), css() y celda() de app.js, y opcionesBase(), ejeComun(), porcentaje()
   y fechaCorta() de ventas.js (scripts clasicos que comparten el ambito global). */
"use strict";

const negocio = { grafico: null, graficoMeses: null, proyeccion: null, horizonte: 6 };

// $ 1.250.000 · $ 17,9 millones (pesos colombianos, o la moneda que traiga el archivo)
function pesos(x, corto = false) {
  if (x === null || x === undefined) return "—";
  if (corto && Math.abs(x) >= 1e6) return `$ ${(x / 1e6).toLocaleString("es-CO", { maximumFractionDigits: 1, minimumFractionDigits: 1 })} millones`;
  return `$ ${Math.round(x).toLocaleString("es-CO")}`;
}

// Al entrar al módulo se muestra la Tienda La Esquina (simulada), sin subir ningún archivo
window.cargarNegocio = async function cargarNegocio() { await verEjemplo(); };

async function verEjemplo() {
  $("n-ejemplo").disabled = true; $("n-enviar").disabled = true;
  estadoNegocio("Cargando la Tienda La Esquina… (la primera vez tarda unos segundos)");
  try {
    const d = await api("/datos/ventas/negocio/ejemplo");
    estadoNegocio("");
    pintarNegocio(d, "Viendo: Tienda La Esquina, una tienda de barrio simulada (datos inventados para el proyecto). Para ver su negocio, suba su archivo arriba.");
  } catch (e) {
    if (e.message !== "401") estadoNegocio("", e.message === "Error 503"
      ? "Falta el archivo de la Tienda La Esquina (python -m ventas.ejemplo_tienda_esquina)."
      : `No se pudo cargar la Tienda La Esquina (${e.message}).`);
  } finally {
    $("n-ejemplo").disabled = false; $("n-enviar").disabled = false;
  }
}

function estadoNegocio(texto, error) {
  $("n-estado").textContent = texto || "";
  $("n-error").textContent = error || "";
}

async function enviarArchivo(archivo, nombre) {
  const datos = new FormData();
  datos.append("archivo", archivo, nombre);
  $("n-enviar").disabled = true; $("n-ejemplo").disabled = true;
  estadoNegocio("Procesando… probando cuatro métodos por categoría (puede tardar unos segundos).");
  try {
    const r = await fetch("/datos/ventas/negocio", { method: "POST", body: datos,
                                                       headers: { Authorization: `Bearer ${estado.token}` } });
    if (r.status === 401) { cerrarSesion("La sesión venció. Inicie sesión de nuevo."); return; }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) {
      const detalle = typeof j.detail === "string" ? j.detail : "El archivo no tiene el formato esperado";
      estadoNegocio("", r.status === 413 ? "El archivo pesa más de 5 MB." : detalle);
      $("n-resultado").classList.add("oculto");
      return;
    }
    estadoNegocio(`Listo: ${nombre}.`);
    pintarNegocio(j, `Viendo: su archivo (${nombre}). Se procesó en memoria y no se guardó en el servidor.`);
  } catch (e) {
    estadoNegocio("", "No hay conexión con la API.");
  } finally {
    $("n-enviar").disabled = false; $("n-ejemplo").disabled = false;
  }
}

$("n-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const f = $("n-archivo").files[0];
  if (!f) { estadoNegocio("", "Elija primero un archivo CSV."); return; }
  if (f.size > 5 * 1024 * 1024) { estadoNegocio("", "El archivo pesa más de 5 MB."); return; }
  enviarArchivo(f, f.name);
});

$("n-ejemplo").addEventListener("click", verEjemplo);

function pintarNegocio(d, fuente) {
  $("n-resultado").classList.remove("oculto");
  $("n-fuente").textContent = fuente || "";
  $("n-avisos").textContent = (d.avisos || []).join(" · ");
  $("n-avisos").classList.toggle("oculto", !(d.avisos || []).length);

  const unidad = d.frecuencia === "D" ? "días" : "semanas";
  $("n-k-horizonte").textContent = `de los próximos ${d.horizonte} ${unidad}`;
  $("n-k-total").textContent = pesos(d.proximo_total, true);
  const cambio = d.mismo_periodo_anterior ? d.proximo_total / d.mismo_periodo_anterior - 1 : null;
  $("n-k-total-pie").textContent = cambio === null ? "" : `${porcentaje(cambio, 1, true)} frente a los últimos ${d.horizonte} ${unidad} (${pesos(d.mismo_periodo_anterior, true)})`;
  $("n-k-error").textContent = d.error_sistema === null ? "—" : porcentaje(d.error_sistema);
  const ingenuo = (d.metodos || []).find((m) => m.metodo === "ingenuo");
  $("n-k-error-pie").textContent = !d.validado ? "Muy poca historia para validar"
    : ingenuo && ingenuo.error ? `Repetir la semana pasada: ${porcentaje(ingenuo.error)}` : "";
  $("n-k-historia").textContent = `${d.periodos.toLocaleString("es-CO")} ${unidad}`;
  $("n-k-historia-pie").textContent = `${fechaCorta(d.desde)} a ${fechaCorta(d.hasta)} · ${d.categorias} categoría(s) · ventas ${d.nombre_frecuencia}s`;
  const q = (d.calendario || []).find((c) => c.efecto === "pago_quincena");
  $("n-k-quincena").textContent = q && q.periodos ? porcentaje(q.factor - 1, 0, true) : "—";

  pintarSerieNegocio(d);

  const tb = $("n-categorias");
  tb.replaceChildren();
  for (const c of d.categorias_detalle) {
    const tr = document.createElement("tr");
    celda(tr, c.categoria);
    celda(tr, c.nombre_metodo, c.metodo === "calendario" ? "mejor" : "");
    celda(tr, c.error === null ? "—" : porcentaje(c.error), "num");
    celda(tr, c.error_ingenuo === null ? "—" : porcentaje(c.error_ingenuo), "num");
    celda(tr, pesos(c.pronostico.reduce((a, b) => a + b, 0)), "num");
    tb.appendChild(tr);
  }

  const tc = $("n-calendario");
  tc.replaceChildren();
  for (const c of d.calendario) {
    const tr = document.createElement("tr");
    celda(tr, c.nombre);
    celda(tr, c.periodos.toLocaleString("es-CO"), "num");
    const v = c.factor - 1;
    celda(tr, c.periodos ? porcentaje(v, 0, true) : "sin casos", `num ${Math.abs(v) < 0.03 ? "" : v > 0 ? "ok" : "mal"}`);
    tc.appendChild(tr);
  }

  const ul = $("n-especiales");
  ul.replaceChildren();
  for (const e of d.fechas_especiales.length ? d.fechas_especiales : [{ fecha: null, que: "Ninguna en el período pronosticado" }]) {
    const li = document.createElement("li");
    li.textContent = e.fecha ? `${fechaCorta(e.fecha)}: ${e.que}` : e.que;
    ul.appendChild(li);
  }

  const tm = $("n-metodos");
  tm.replaceChildren();
  for (const m of d.metodos) {
    const tr = document.createElement("tr");
    celda(tr, m.nombre);
    celda(tr, m.error === null ? "—" : porcentaje(m.error), "num");
    celda(tr, `${m.elegido_en} de ${d.categorias_detalle.length}`, "num");
    tm.appendChild(tr);
  }

  negocio.proyeccion = d.proyeccion || { disponible: false, motivo: "La API no devolvió la proyección." };
  pintarProyeccion();
}

// ---------------------------------------------------------------- proyección a 3 y 6 meses (Ventas 4b)
const nombreMes = (iso) => {
  const [a, m] = iso.split("-");
  return `${["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"][Number(m) - 1]} ${a.slice(2)}`;
};

for (const [id, n] of [["n-h3", 3], ["n-h6", 6]]) {
  $(id).addEventListener("click", () => {
    negocio.horizonte = n;
    $("n-h3").setAttribute("aria-selected", String(n === 3));
    $("n-h6").setAttribute("aria-selected", String(n === 6));
    pintarProyeccion();
  });
}

function pintarProyeccion() {
  const p = negocio.proyeccion;
  if (!p) return;
  $("n-p-aviso").textContent = p.disponible ? (p.avisos || []).join(" · ") : p.motivo;
  $("n-p-aviso").classList.toggle("oculto", p.disponible && !(p.avisos || []).length);
  $("n-p-cuerpo").classList.toggle("oculto", !p.disponible);
  if (!p.disponible) return;

  const n = negocio.horizonte, tot = n === 3 ? p.total_3 : p.total_6;
  $("n-p-periodo").textContent = `(${nombreMes(tot.desde)} a ${nombreMes(tot.hasta)})`;
  $("n-p-total").textContent = pesos(tot.proyeccion, true);
  $("n-p-rango").textContent = `entre ${pesos(tot.bajo, true)} y ${pesos(tot.alto, true)}`;
  const cambio = tot.anio_anterior ? tot.proyeccion / tot.anio_anterior - 1 : null;
  $("n-p-cambio").textContent = cambio === null ? "—" : porcentaje(cambio, 1, true);
  $("n-p-cambio").className = `kpi-valor ${cambio > 0 ? "ok" : cambio < 0 ? "mal" : ""}`;
  $("n-p-anterior").textContent = tot.anio_anterior ? `el año anterior: ${pesos(tot.anio_anterior, true)}` : "Sin el mismo período del año anterior";
  $("n-p-metodo").textContent = p.nombre_metodo;
  const v = p.validacion && p.validacion.errores && p.validacion.errores[p.metodo];
  $("n-p-validacion").textContent = v
    ? `Validado en ${nombreMes(p.validacion.desde)} a ${nombreMes(p.validacion.hasta.slice(0, 7))}: error mes a mes ${porcentaje(v.mensual)}`
    : "Sin validar (menos de 18 meses de historia)";
  $("n-p-tendencia").textContent = p.tendencia_anual === null ? "—" : `${porcentaje(p.tendencia_anual, 1, true)} al año`;
  $("n-p-crec").textContent = p.crecimiento_90_dias === null ? "Últimos 90 días: sin el año anterior para comparar"
    : `Últimos 90 días frente a los mismos del año anterior: ${porcentaje(p.crecimiento_90_dias, 1, true)}`;

  const filas = p.meses.filter((f) => f.parcial || p.meses.filter((x) => !x.parcial).indexOf(f) < n);
  const tb = $("n-p-meses");
  tb.replaceChildren();
  for (const f of filas) {
    const tr = document.createElement("tr");
    celda(tr, f.nombre);
    celda(tr, pesos(f.proyeccion), "num");
    const m = (x) => (x / 1e6).toLocaleString("es-CO", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
    celda(tr, Math.abs(f.alto) >= 1e6 ? `${m(f.bajo)} – ${m(f.alto)} M` : `${pesos(f.bajo)} – ${pesos(f.alto)}`, "num");
    celda(tr, f.anio_anterior === null ? "—" : pesos(f.anio_anterior), "num");
    celda(tr, f.cambio === null ? "—" : porcentaje(f.cambio, 1, true), `num ${f.cambio > 0 ? "ok" : f.cambio < 0 ? "mal" : ""}`);
    tb.appendChild(tr);
  }
  const tc = $("n-p-categorias");
  tc.replaceChildren();
  for (const c of p.categorias) {
    const tr = document.createElement("tr");
    celda(tr, c.categoria);
    celda(tr, pesos(c.tres_meses), `num ${n === 3 ? "mejor" : ""}`);
    celda(tr, pesos(c.seis_meses), `num ${n === 6 ? "mejor" : ""}`);
    tc.appendChild(tr);
  }

  // Barras: últimos 12 meses reales y los meses proyectados con su rango
  const hist = p.historia_mensual, proy = filas.filter((f) => !f.parcial);
  const etiquetas = hist.map((h) => nombreMes(h.mes)).concat(proy.map((f) => nombreMes(f.mes)));
  const nulos = (k) => Array(k).fill(null);
  const op = opcionesBase();
  op.scales = {
    x: Object.assign(ejeComun(), { grid: { display: false }, stacked: true }),
    y: Object.assign(ejeComun(), { stacked: false, ticks: { color: css("--tenue"), callback: (x) => pesos(x, true).replace(" millones", " M") } }),
  };
  op.plugins.tooltip = { filter: (it) => it.raw !== null,
    callbacks: { label: (ctx) => ` ${ctx.dataset.label}: ${pesos(ctx.raw)}` } };
  if (negocio.graficoMeses) negocio.graficoMeses.destroy();
  negocio.graficoMeses = new Chart($("n-g-meses"), {
    data: { labels: etiquetas, datasets: [
      { type: "bar", label: "Real", data: hist.map((h) => h.valor).concat(nulos(proy.length)), backgroundColor: css("--sli"), borderRadius: 2 },
      { type: "bar", label: "Proyección", data: nulos(hist.length).concat(proy.map((f) => f.proyeccion)), backgroundColor: css("--serie-anticipa"), borderRadius: 2 },
      { type: "line", label: "Rango alto", data: nulos(hist.length).concat(proy.map((f) => f.alto)), borderColor: css("--tenue"), borderDash: [4, 3], borderWidth: 1, pointRadius: 2 },
      { type: "line", label: "Rango bajo", data: nulos(hist.length).concat(proy.map((f) => f.bajo)), borderColor: css("--tenue"), borderDash: [4, 3], borderWidth: 1, pointRadius: 2 },
    ] },
    options: op,
  });
}

function pintarSerieNegocio(d) {
  const h = d.historia, p = d.pronostico;
  const etiquetas = h.fechas.concat(p.fechas);
  const vacio = (n) => Array(n).fill(null);
  const real = h.total.concat(vacio(p.fechas.length));
  // El pronóstico arranca en el último dato real para que la línea quede unida
  const pron = vacio(h.fechas.length - 1).concat([h.total[h.total.length - 1]], p.total);
  const bajo = vacio(h.fechas.length).concat(p.bajo), alto = vacio(h.fechas.length).concat(p.alto);
  const op = opcionesBase();
  op.scales = {
    x: Object.assign(ejeComun(), { grid: { display: false },
      ticks: { color: css("--tenue"), maxRotation: 0, autoSkip: true, maxTicksLimit: 10,
               callback: function (v) { return fechaCorta(this.getLabelForValue(v)).slice(0, 5); } } }),
    y: Object.assign(ejeComun(), { ticks: { color: css("--tenue"), callback: (v) => pesos(v, true).replace(" millones", " M") } }),
  };
  op.plugins.tooltip = { filter: (it) => it.raw !== null && it.datasetIndex !== 2,
    callbacks: { title: (it) => fechaCorta(it[0].label), label: (ctx) => ` ${ctx.dataset.label}: ${pesos(ctx.raw)}` } };
  if (negocio.grafico) negocio.grafico.destroy();
  negocio.grafico = new Chart($("n-g-serie"), {
    type: "line",
    data: { labels: etiquetas, datasets: [
      { label: "Real", data: real, borderColor: css("--sli"), borderWidth: 1.5, pointRadius: 0, tension: 0 },
      { label: "Pronóstico", data: pron, borderColor: css("--serie-anticipa"), borderWidth: 2.5, pointRadius: 0, tension: 0 },
      { label: "bajo", data: bajo, borderWidth: 0, pointRadius: 0, fill: false },
      { label: "Rango alto", data: alto, borderWidth: 0, pointRadius: 0, fill: "-1", backgroundColor: css("--incidente") },
    ] },
    options: op,
  });
}
