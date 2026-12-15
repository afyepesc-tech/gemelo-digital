/* Modulo "Mi negocio" del portal (Ventas 4): el usuario sube su propio CSV de ventas y recibe el
   pronostico por categoria y el efecto del calendario colombiano.
   Usa $, estado, cerrarSesion(), css() y celda() de app.js, y opcionesBase(), ejeComun(), porcentaje()
   y fechaCorta() de ventas.js (scripts clasicos que comparten el ambito global). */
"use strict";

const negocio = { grafico: null };

// $ 1.250.000 · $ 17,9 millones (pesos colombianos, o la moneda que traiga el archivo)
function pesos(x, corto = false) {
  if (x === null || x === undefined) return "—";
  if (corto && Math.abs(x) >= 1e6) return `$ ${(x / 1e6).toLocaleString("es-CO", { maximumFractionDigits: 1, minimumFractionDigits: 1 })} millones`;
  return `$ ${Math.round(x).toLocaleString("es-CO")}`;
}

window.cargarNegocio = async function cargarNegocio() { /* nada que cargar hasta que suban un archivo */ };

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
    pintarNegocio(j);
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

$("n-ejemplo").addEventListener("click", async () => {
  try {
    const r = await fetch("ejemplo_tienda_barrio.csv");
    if (!r.ok) throw new Error(String(r.status));
    enviarArchivo(await r.blob(), "ejemplo_tienda_barrio.csv");
  } catch (e) {
    estadoNegocio("", "No se encontró el archivo de ejemplo (python -m ventas.ejemplo_negocio).");
  }
});

function pintarNegocio(d) {
  $("n-resultado").classList.remove("oculto");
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
