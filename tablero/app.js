/* Portal de Mi Tienda Inteligente (Hito 7.2 y módulo Ventas). Habla solo con la API de este mismo servidor. */
"use strict";

const $ = (id) => document.getElementById(id);
const estado = { token: null, rol: null, datos: null, graficos: {}, vista: [0, 1439], cursor: 1439, timer: null };

// ---------------------------------------------------------------- sesion (token en sessionStorage)
function guardarSesion(t, rol, usuario) {
  estado.token = t; estado.rol = rol;
  try { sessionStorage.setItem("sesion", JSON.stringify({ t, rol, usuario })); } catch (e) { /* modo privado */ }
}
function leerSesion() {
  try { return JSON.parse(sessionStorage.getItem("sesion") || "null"); } catch (e) { return null; }
}
function cerrarSesion(mensaje) {
  estado.token = null;
  try { sessionStorage.removeItem("sesion"); } catch (e) { /* nada */ }
  cargados.clear();
  detener();
  $("vista-tablero").classList.add("oculto");
  $("vista-ventas").classList.add("oculto");
  $("vista-negocio").classList.add("oculto");
  $("form-primer").classList.add("oculto");
  $("form-login").classList.remove("oculto");
  $("n-resultado").classList.add("oculto");   // los resultados de un archivo no quedan a la vista de otro usuario
  $("modulos").classList.add("oculto");
  $("sesion").classList.add("oculto");
  $("vista-login").classList.remove("oculto");
  $("error-login").textContent = mensaje || "";
}

async function api(ruta) {
  const r = await fetch(ruta, { headers: { Authorization: `Bearer ${estado.token}` } });
  if (r.status === 401) { cerrarSesion("La sesión venció. Inicie sesión de nuevo."); throw new Error("401"); }
  if (!r.ok) throw new Error(`Error ${r.status}`);
  return r.json();
}

$("form-login").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  $("error-login").textContent = "";
  const cuerpo = new URLSearchParams({ username: $("usuario").value.trim(), password: $("clave").value });
  try {
    const r = await fetch("/auth/token", { method: "POST", body: cuerpo });
    const j = await r.json();
    if (!r.ok) { $("error-login").textContent = j.detail || "No se pudo iniciar sesión"; return; }
    $("clave").value = "";
    guardarSesion(j.access_token, j.rol, $("usuario").value.trim());
    await entrar($("usuario").value.trim(), j.rol);
  } catch (e) {
    $("error-login").textContent = "No hay conexión con la API";
  }
});
$("salir").addEventListener("click", () => cerrarSesion());

async function entrar(usuario, rol) {
  $("quien").textContent = `${usuario} · ${rol}`;
  $("sesion").classList.remove("oculto");
  $("vista-login").classList.add("oculto");
  $("modulos").classList.remove("oculto");
  await mostrarModulo();
}

// ---------------------------------------------------------------- modulos (Monitoreo y Ventas), segun el #hash
const MODULOS = {
  monitoreo: { vista: "vista-tablero", titulo: "Monitoreo", sub: "Plataforma de pagos simulada · SLIs, SLOs, alertas y runbook",
               pie: "datos simulados", cargar: cargarMonitoreo },
  ventas: { vista: "vista-ventas", titulo: "Ventas", sub: "Cadena de 45 tiendas · ventas semanales por departamento (2010-2012)",
            pie: "dataset Retail Data Analytics (Kaggle)", cargar: () => window.cargarVentas() },
  negocio: { vista: "vista-negocio", titulo: "Mi negocio", sub: "Pronóstico con sus propias ventas y el calendario colombiano",
             pie: "el archivo se procesa en memoria y no se guarda", cargar: () => window.cargarNegocio() },
};
const cargados = new Set();
async function mostrarModulo() {
  if (!estado.token) return;
  const nombre = MODULOS[location.hash.slice(1)] ? location.hash.slice(1) : "monitoreo";
  const m = MODULOS[nombre];
  if (nombre !== "monitoreo") detener();
  for (const [n, x] of Object.entries(MODULOS)) $(x.vista).classList.toggle("oculto", n !== nombre);
  for (const a of document.querySelectorAll("#modulos a")) {
    if (a.dataset.modulo === nombre) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  $("titulo-modulo").textContent = m.titulo;
  $("sub-modulo").textContent = m.sub;
  $("pie").textContent = `Proyecto integrador de Minería de datos · Universidad San Mateo · ${m.pie}`;
  document.title = `${m.titulo} · Mi Tienda Inteligente`;
  if (!cargados.has(nombre)) { cargados.add(nombre); await m.cargar(); }
}
window.addEventListener("hashchange", mostrarModulo);

async function cargarMonitoreo() {
  try {
    llenarSelector(await api("/datos/escenarios"));
  } catch (e) {
    cargados.delete("monitoreo");
    if (e.message !== "401") avisar(`No se pudieron cargar los escenarios (${e.message}).`);
  }
}

// ---------------------------------------------------------------- utilidades
const hhmm = (m) => `${String(Math.floor((m % 1440) / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
const pct = (x, d = 1) => (x === null || x === undefined ? "—" : `${(100 * x).toFixed(d).replace(".", ",")} %`);
const num = (x, d = 2) => (x === null || x === undefined ? "—" : x.toFixed(d).replace(".", ","));
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
function celda(fila, texto, clase) {
  const td = document.createElement("td");
  td.textContent = texto;
  if (clase) td.className = clase;
  fila.appendChild(td);
  return td;
}
const NOMBRE_CONJUNTO = { prueba: "Prueba", no_visto: "No vistos (falla nueva)", validacion: "Validación", entrenamiento: "Entrenamiento" };

// ---------------------------------------------------------------- selector de escenario
function llenarSelector(lista) {
  const sel = $("escenario");
  sel.replaceChildren();
  for (const c of ["prueba", "no_visto", "validacion", "entrenamiento"]) {
    const g = document.createElement("optgroup");
    g.label = NOMBRE_CONJUNTO[c];
    for (const e of lista.filter((x) => x.conjunto === c)) {
      const o = document.createElement("option");
      o.value = e.id;
      o.textContent = `${e.id} · ${e.grupo} · ${e.fallas} falla(s) · disp. ${e.disponibilidad_pct.toFixed(2).replace(".", ",")} %`;
      g.appendChild(o);
    }
    sel.appendChild(g);
  }
  const inicial = lista.find((e) => e.id === "esc_0015") || lista.find((e) => e.conjunto === "prueba" && e.fallas > 1) || lista[0];
  sel.value = inicial.id;
  cargarEscenario(inicial.id);
}
$("escenario").addEventListener("change", (ev) => cargarEscenario(ev.target.value));

function avisar(texto) {
  const a = $("aviso");
  a.textContent = texto;
  a.classList.remove("oculto");
}

async function cargarEscenario(id) {
  detener();
  let d;
  try {
    d = await api(`/datos/escenarios/${encodeURIComponent(id)}`);
  } catch (e) {
    if (e.message !== "401") avisar(`No se pudo cargar el escenario ${id} (${e.message}).`);
    return;
  }
  estado.datos = d;
  estado.vista = [0, 1439];
  estado.cursor = 1439;
  $("cursor").value = 1439;
  const avisos = [];
  if (d.conjunto === "entrenamiento" || d.conjunto === "validacion") {
    avisos.push(`Este escenario es de ${NOMBRE_CONJUNTO[d.conjunto].toLowerCase()}: los modelos ya lo vieron al entrenar o ajustar umbrales, así que sus resultados aquí son optimistas. Para evaluar, use escenarios de prueba o no vistos.`);
  } else if (d.conjunto === "no_visto") {
    avisos.push("Escenario con la falla nueva (lentitud de la pasarela), que los modelos supervisados nunca vieron al entrenar.");
  }
  if (typeof Chart === "undefined") avisos.push("No se pudo cargar Chart.js desde cdnjs: los gráficos no se muestran (revise la conexión a internet).");
  if (avisos.length) avisar(avisos.join(" ")); else $("aviso").classList.add("oculto");
  pintarKpis(d);
  pintarComparacion(d);
  pintarIncidentes(d);
  if (typeof Chart !== "undefined") pintarGraficos(d);
  actualizarCursor();
}

// ---------------------------------------------------------------- KPIs (SLIs vs SLOs)
function pintarKpis(d) {
  const s = d.slis, slo = d.slo;
  const disp = $("k-disp");
  disp.textContent = `${s.disponibilidad_pct.toFixed(2).replace(".", ",")} %`;
  disp.className = `kpi-valor ${s.cumple_disponibilidad ? "ok" : "mal"}`;
  $("k-disp-slo").textContent = `SLO ≥ ${String(slo.disponibilidad_pct).replace(".", ",")} % · ${s.cumple_disponibilidad ? "✓ cumple" : "✗ no cumple"}`;
  const p95 = $("k-p95");
  p95.textContent = `${s.minutos_p95_ok_pct.toFixed(1).replace(".", ",")} %`;
  p95.className = `kpi-valor ${s.cumple_latencia ? "ok" : "mal"}`;
  $("k-p95-slo").textContent = `SLO ≥ ${slo.minutos_p95_ok_pct} % de los minutos · ${s.cumple_latencia ? "✓ cumple" : "✗ no cumple"}`;
  const pres = $("k-pres");
  pres.textContent = `${s.presupuesto_usado_pct.toFixed(0)} %`;
  pres.className = `kpi-valor ${s.presupuesto_usado_pct <= 100 ? "ok" : "mal"}`;
  $("k-inc").textContent = s.minutos_incidente;
  $("k-fallas").textContent = `${d.incidentes.length} falla(s) inyectada(s)`;
}

function pintarComparacion(d) {
  const u = d.metricas.umbral_fijo, m = d.metricas.modelo_combinado, cuerpo = $("comparacion");
  cuerpo.replaceChildren();
  const filas = [
    ["Fallas detectadas", u.fallas ? `${Math.round(u.recall_incidentes * u.fallas)} de ${u.fallas}` : "sin fallas",
     m.fallas ? `${Math.round(m.recall_incidentes * m.fallas)} de ${m.fallas}` : "sin fallas", u.recall_incidentes, m.recall_incidentes, true],
    ["Avisadas antes de empezar", String(u.anticipadas), String(m.anticipadas), u.anticipadas, m.anticipadas, true],
    ["MTTD promedio (min)", num(u.mttd_min, 1), num(m.mttd_min, 1), u.mttd_min, m.mttd_min, false],
    ["Falsas alarmas en el día", num(u.falsas_alarmas_dia, 0), num(m.falsas_alarmas_dia, 0), u.falsas_alarmas_dia, m.falsas_alarmas_dia, false],
  ];
  for (const [nombre, tu, tm, vu, vm, masEsMejor] of filas) {
    const tr = document.createElement("tr");
    celda(tr, nombre);
    let mejorU = false, mejorM = false;
    if (vu !== null && vm !== null && vu !== vm) {
      mejorM = masEsMejor ? vm > vu : vm < vu;
      mejorU = !mejorM;
    }
    celda(tr, tu, mejorU ? "mejor" : "");
    celda(tr, tm, mejorM ? "mejor" : "");
    cuerpo.appendChild(tr);
  }
}

function pintarIncidentes(d) {
  const cuerpo = $("incidentes");
  cuerpo.replaceChildren();
  if (!d.incidentes.length) {
    const tr = document.createElement("tr");
    const td = celda(tr, "Este día no tuvo fallas.");
    td.colSpan = 8;
    cuerpo.appendChild(tr);
    return;
  }
  for (const i of d.incidentes) {
    const tr = document.createElement("tr");
    tr.className = "clic";
    tr.title = "Ver este incidente de cerca";
    celda(tr, `${hhmm(i.inicio)}–${hhmm(i.fin)}`, "mono");
    celda(tr, i.tipo);
    celda(tr, `${i.duracion_min} min`);
    celda(tr, i.mttd_umbral === null ? "—" : `${i.mttd_umbral} min`);
    celda(tr, i.mttd_modelo === null ? "—" : `${i.mttd_modelo} min`);
    const tdr = celda(tr, "");
    const et = document.createElement("span");
    et.className = "etiqueta";
    et.textContent = i.runbook + (i.novedad ? " · nuevo" : "");
    tdr.appendChild(et);
    celda(tr, i.accion);
    celda(tr, pct(i.confianza, 0));
    tr.addEventListener("click", () => enfocar(i));
    cuerpo.appendChild(tr);
  }
}

// ---------------------------------------------------------------- graficos
const comunes = () => ({
  responsive: true, maintainAspectRatio: false, animation: false, parsing: false, normalized: true,
  interaction: { mode: "index", axis: "x", intersect: false },
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: { title: (it) => (it.length ? `Minuto ${hhmm(it[0].parsed.x)}` : "") },
      filter: (it) => !it.dataset.sinTooltip && it.parsed.y !== null,
    },
  },
  scales: {
    x: { type: "linear", min: 0, max: 1439, grid: { color: css("--rejilla") }, border: { color: css("--eje") },
         ticks: { color: css("--tenue"), maxTicksLimit: 13, callback: (v) => hhmm(v) } },
  },
});

function puntos(serie, transform = (v) => v) {
  const m = estado.datos.serie.minuto;
  return serie.map((v, k) => ({ x: m[k], y: v === null ? null : transform(v) }));
}
function banda(valor) {   // franja vertical donde hubo incidente real
  const d = estado.datos.serie;
  return d.incidente.map((v, k) => ({ x: d.minuto[k], y: v ? valor : null }));
}

function crear(id, datasets, ejeY) {
  if (estado.graficos[id]) estado.graficos[id].destroy();
  const op = comunes();
  op.scales.y = Object.assign({ grid: { color: css("--rejilla") }, border: { display: false },
                                ticks: { color: css("--tenue") } }, ejeY);
  estado.graficos[id] = new Chart($(id), { type: "line", data: { datasets }, options: op });
  // Copia completa de los datos, para recortar con el cursor
  estado.graficos[id].$completo = datasets.map((ds) => ds.data.slice());
}

function linea(etiqueta, data, color, extra = {}) {
  return Object.assign({ label: etiqueta, data, borderColor: color, backgroundColor: color, borderWidth: 2,
                         pointRadius: 0, pointHoverRadius: 4, spanGaps: false }, extra);
}
function constante(etiqueta, valor) {
  const m = estado.datos.serie.minuto;
  return linea(etiqueta, [{ x: m[0], y: valor }, { x: m[m.length - 1], y: valor }], css("--tenue"),
               { borderDash: [5, 4], borderWidth: 1.5, pointHoverRadius: 0, sinTooltip: true });
}
function franja(valor, base) {
  return linea("Incidente real", banda(valor), "transparent",
               { fill: { value: base }, backgroundColor: css("--incidente"), borderWidth: 0, stepped: true,
                 pointHoverRadius: 0, sinTooltip: true });
}

function pintarGraficos(d) {
  const s = d.serie;
  const maxP95 = Math.max(...s.p95, 1000) * 1.3;
  crear("g-latencia", [
    franja(maxP95, 100),
    constante("SLO", d.slo.p95_ms),
    linea("p95 (ms)", puntos(s.p95), css("--sli"), { borderWidth: 1.5 }),
  ], { type: "logarithmic", min: 100, max: maxP95,
       ticks: { color: css("--tenue"), callback: (v) => ([100, 200, 500, 800, 2000, 5000, 10000, 20000].includes(v) ? v : "") } });

  const maxErr = Math.min(100, Math.ceil(Math.max(...s.error.map((v) => v * 100), 4) * 1.15 / 5) * 5);
  crear("g-error", [
    franja(maxErr, 0),
    constante("Límite", d.slo.error_max * 100),
    linea("Error (%)", puntos(s.error, (v) => v * 100), css("--sli"), { borderWidth: 1.5 }),
  ], { min: 0, max: maxErr, ticks: { color: css("--tenue"), callback: (v) => (Number.isInteger(v) ? `${v} %` : "") } });

  const fila = (serie, nivel) => serie.map((v, k) => ({ x: s.minuto[k], y: v ? nivel : null }));
  crear("g-alertas", [
    linea("Incidente real", fila(s.incidente, 3), css("--critico"), { borderWidth: 10, borderCapStyle: "butt" }),
    linea("Alerta del modelo", fila(s.alerta_modelo, 2), css("--serie-modelo"), { borderWidth: 10, borderCapStyle: "butt" }),
    linea("Alerta de umbral fijo", fila(s.alerta_umbral, 1), css("--serie-umbral"), { borderWidth: 10, borderCapStyle: "butt" }),
  ], { min: 0.4, max: 3.6, grid: { display: false },
       ticks: { color: css("--tinta-2"), stepSize: 1, callback: (v) => ({ 1: "Umbral fijo", 2: "Modelo", 3: "Incidente" }[v] || "") } });

  crear("g-prob", [
    franja(1.05, 0),
    constante("Umbral detección", d.umbrales.deteccion),
    linea("Detección", puntos(s.p_det), css("--serie-modelo"), { borderWidth: 1.5 }),
    linea("Anticipación", puntos(s.p_ant), css("--serie-anticipa"), { borderWidth: 1.5 }),
  ], { min: 0, max: 1.05, ticks: { color: css("--tenue"), callback: (v) => (v <= 1 ? `${Math.round(v * 100)} %` : "") } });
}

// ---------------------------------------------------------------- cursor, reproduccion y zoom
function actualizarCursor() {
  const c = estado.cursor, d = estado.datos;
  $("hora-cursor").textContent = hhmm(c);
  for (const g of Object.values(estado.graficos)) {
    g.data.datasets.forEach((ds, k) => {
      if (ds.sinTooltip && ds.label !== "Incidente real") return;  // lineas constantes completas
      ds.data = g.$completo[k].filter((p) => p.x <= c);
    });
    g.options.scales.x.min = estado.vista[0];
    g.options.scales.x.max = estado.vista[1];
    g.update("none");
  }
  // Estado del minuto del cursor
  const k = d.serie.minuto.indexOf(c);
  if (k < 0) return;
  const pd = d.serie.p_det[k], pa = d.serie.p_ant[k];
  const est = pd >= d.umbrales.deteccion ? "incidente" : pa >= d.umbrales.anticipacion ? "riesgo" : "normal";
  $("estado-minuto").textContent = hhmm(c);
  const chip = $("estado-chip");
  chip.className = `chip ${est}`;
  chip.textContent = { normal: "Normal", riesgo: "Riesgo: posible incidente en 5 min", incidente: "Incidente detectado" }[est];
  $("e-det").textContent = pct(pd, 1);
  $("e-ant").textContent = pct(pa, 1);
  $("e-fijo").textContent = d.serie.alerta_umbral[k] ? "Sí" : "No";

  const caja = $("e-rec");
  const activo = d.incidentes.find((i) => c >= i.inicio && c <= i.fin);
  caja.replaceChildren();
  if (!activo) { caja.classList.add("oculto"); return; }
  caja.classList.remove("oculto");
  const h = document.createElement("h2");
  if (c < activo.inicio + 2) {
    h.textContent = "Recomendación: esperando 3 minutos de síntomas…";
    caja.appendChild(h);
    return;
  }
  h.textContent = `Recomendación ${activo.runbook}${activo.novedad ? " (incidente nuevo)" : ""} · confianza ${pct(activo.confianza, 0)}`;
  const p = document.createElement("p");
  p.textContent = activo.accion;
  caja.append(h, p);
  if (activo.pasos && activo.pasos.length) {
    const ol = document.createElement("ol");
    for (const paso of activo.pasos) { const li = document.createElement("li"); li.textContent = paso; ol.appendChild(li); }
    caja.appendChild(ol);
  }
  const pie = document.createElement("p");
  pie.className = "nota";
  pie.textContent = `Responsable: ${activo.responsable || "—"} · tipo real (simulador): ${activo.tipo}`;
  caja.appendChild(pie);
}

$("cursor").addEventListener("input", (ev) => { detener(); estado.cursor = Number(ev.target.value); actualizarCursor(); });

function detener() {
  if (estado.timer) { clearInterval(estado.timer); estado.timer = null; }
  $("reproducir").textContent = "▶ Reproducir el día";
}
$("reproducir").addEventListener("click", () => {
  if (estado.timer) { detener(); return; }
  estado.vista = [0, 1439];
  if (estado.cursor >= 1439) estado.cursor = 0;
  $("reproducir").textContent = "❚❚ Pausar";
  estado.timer = setInterval(() => {
    estado.cursor = Math.min(1439, estado.cursor + 4);
    $("cursor").value = estado.cursor;
    actualizarCursor();
    if (estado.cursor >= 1439) detener();
  }, 50);
});

function enfocar(i) {
  detener();
  estado.vista = [Math.max(0, i.inicio - 30), Math.min(1439, i.fin + 30)];
  estado.cursor = Math.min(1439, i.inicio + 4);
  $("cursor").value = estado.cursor;
  actualizarCursor();
  $("g-latencia").scrollIntoView({ behavior: "smooth", block: "center" });
}
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && estado.datos) { estado.vista = [0, 1439]; actualizarCursor(); }
});

// ---------------------------------------------------------------- arranque
// El portal habla con la API en su misma dirección. Si se abre con Live Server (puerto 5500) o con
// doble clic en el archivo, no hay API detrás y el login no puede funcionar: se avisa con el enlace correcto.
const URL_PORTAL = "http://127.0.0.1:8000/tablero/";
async function hayApi() {
  if (location.protocol === "file:") return false;
  try {
    const r = await fetch("/salud", { cache: "no-store" });
    return r.ok && (await r.json()).estado === "ok";
  } catch (e) {
    return false;
  }
}

// Primer inicio: si la base no tiene usuarios, en lugar del login se muestra el formulario para crear el primero
async function esPrimerInicio() {
  try {
    const r = await fetch("/auth/estado", { cache: "no-store" });
    if (!r.ok || !(await r.json()).primer_inicio) return false;
  } catch (e) {
    return false;
  }
  $("form-login").classList.add("oculto");
  $("form-primer").classList.remove("oculto");
  return true;
}

$("form-primer").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const err = $("error-primer");
  err.textContent = "";
  if ($("p-clave").value !== $("p-clave2").value) { err.textContent = "Las contraseñas no coinciden."; return; }
  const usuario = $("p-usuario").value.trim().toLowerCase();
  try {
    const r = await fetch("/auth/primer-usuario", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usuario, contrasena: $("p-clave").value, rol: "admin", nombre: $("p-nombre").value.trim() }),
    });
    const j = await r.json().catch(() => ({}));
    if (r.status === 409) {   // otra pestaña ya lo creó: se vuelve al login normal
      $("form-primer").classList.add("oculto"); $("form-login").classList.remove("oculto");
      $("error-login").textContent = "Ya existe un usuario: inicie sesión.";
      return;
    }
    if (!r.ok) {
      err.textContent = typeof j.detail === "string" ? j.detail
        : "Revise los datos: el usuario solo admite letras, números, punto, guion y guion bajo, y la contraseña debe cumplir las reglas.";
      return;
    }
    $("p-clave").value = ""; $("p-clave2").value = "";
    $("form-primer").classList.add("oculto"); $("form-login").classList.remove("oculto");
    guardarSesion(j.access_token, j.rol, usuario);
    await entrar(usuario, j.rol);
  } catch (e) {
    err.textContent = "No hay conexión con la API.";
  }
});

window.addEventListener("DOMContentLoaded", async () => {
  if (!(await hayApi())) {
    $("error-login").textContent = "";
    const aviso = document.createElement("p");
    aviso.className = "aviso";
    aviso.append("Esta página no está conectada a la API, así que no se puede iniciar sesión aquí. Encienda la API (uvicorn api.main:app --host 127.0.0.1 --port 8000) y abra el portal en ");
    const a = document.createElement("a");
    a.href = URL_PORTAL; a.textContent = URL_PORTAL;
    aviso.append(a, ". No sirve abrirlo con Live Server ni con doble clic en el archivo.");
    $("form-login").prepend(aviso);
    return;
  }
  if (await esPrimerInicio()) return;
  if (typeof Chart === "undefined") {
    $("error-login").textContent = "No se pudo cargar Chart.js (revise la conexión a internet).";
  }
  const s = leerSesion();
  if (s && s.t) {
    estado.token = s.t; estado.rol = s.rol;
    try { await entrar(s.usuario, s.rol); } catch (e) { /* cerrarSesion ya actuo */ }
  }
});
