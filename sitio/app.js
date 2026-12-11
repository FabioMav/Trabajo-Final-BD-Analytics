// Dashboard: todo se calcula a partir de data/dashboard.json y data/monitoreo.json,
// que genera Python en GitHub Actions. No hay números escritos a mano en esta página.
const COLOR = { farmacorp: '#2a78d6', hipermaxi: '#eb6834' };
const NOMBRE = { farmacorp: 'Farmacorp', hipermaxi: 'Hipermaxi' };
const FORMAS_UNIDAD = ['capsula', 'tableta', 'sobre', 'gomita', 'ampolla'];
const graficos = {};
let D = null, M = null;

const $ = (id) => document.getElementById(id);
const fmt = (x, d = 1) => (x === null || x === undefined || Number.isNaN(x)) ? '—' :
  x.toLocaleString('es-BO', { minimumFractionDigits: d, maximumFractionDigits: d });
const mediana = (a) => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y); const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

function mostrarError(msg) {
  const e = $('error');
  e.hidden = false;
  e.textContent = 'Error de lectura de datos: ' + msg + '. Los indicadores no se muestran para no presentar valores falsos.';
  ['k1', 'k2', 'k3'].forEach((k) => { $(k).textContent = 'sin datos'; });
}

async function leer(url) {
  const r = await fetch(url + '?v=' + Date.now());
  if (!r.ok) throw new Error(`${url} respondió ${r.status}`);
  return r.json();
}

// ---------------------------------------------------------------- indicadores
function calcularKpis(prod, pares) {
  const k1 = {}, k3 = {};
  for (const f of ['farmacorp', 'hipermaxi']) {
    const p = prod.filter((x) => x.fuente === f);
    k1[f] = new Set(p.map((x) => x.id_producto)).size;
    k3[f] = p.length ? 100 * p.filter((x) => x.en_promocion).length / p.length : null;
  }
  const k2 = pares.length ? pares.reduce((s, x) => s + x.brecha_pct, 0) / pares.length : null;
  return { k1, k2, k3 };
}

function pintarKpis(k, filtrado) {
  $('k1').textContent = `${k.k1.farmacorp} | ${k.k1.hipermaxi}`;
  $('k2').textContent = k.k2 === null ? 'sin pares' : `${k.k2 >= 0 ? '+' : ''}${fmt(k.k2)} %`;
  $('k3').textContent = `${fmt(k.k3.farmacorp, 0)} % | ${fmt(k.k3.hipermaxi, 0)} %`;
  if (filtrado) { ['k1c', 'k2c', 'k3c'].forEach((i) => { $(i).textContent = 'Valor filtrado por forma.'; }); return; }
  const py = D.kpis_python;   // contraste con el cálculo de Python (sin filtro)
  const ok1 = py.k1_productos.farmacorp === k.k1.farmacorp && py.k1_productos.hipermaxi === k.k1.hipermaxi;
  const ok2 = py.k2_brecha_media_pct === null ? k.k2 === null : Math.abs(py.k2_brecha_media_pct - k.k2) < 0.01;
  const ok3 = Math.abs(py.k3_promocion_pct.farmacorp - k.k3.farmacorp) < 0.01 && Math.abs(py.k3_promocion_pct.hipermaxi - k.k3.hipermaxi) < 0.01;
  $('k1c').textContent = ok1 ? '✓ Coincide con Python' : '✗ No coincide con Python';
  $('k2c').textContent = ok2 ? `✓ Coincide con Python (${fmt(py.k2_brecha_media_pct, 2)} %)` : '✗ No coincide con Python';
  $('k3c').textContent = ok3 ? '✓ Coincide con Python' : '✗ No coincide con Python';
}

// ---------------------------------------------------------------- gráficos
function g1(prod, forma) {
  const formas = forma ? (FORMAS_UNIDAD.includes(forma) ? [forma] : []) : FORMAS_UNIDAD;
  $('g1nota').textContent = formas.length ? '' : 'Esta forma se vende por peso o volumen: no tiene precio por unidad.';
  const series = ['farmacorp', 'hipermaxi'].map((f) => {
    const datos = formas.map((fo) => {
      const v = prod.filter((x) => x.fuente === f && x.forma === fo && x.precio_unitario_bs !== null).map((x) => x.precio_unitario_bs);
      return { y: mediana(v), n: v.length };
    });
    return { label: NOMBRE[f], backgroundColor: COLOR[f], borderRadius: 4, data: datos.map((d) => d.y), n: datos.map((d) => d.n) };
  });
  graficos.g1?.destroy();
  graficos.g1 = new Chart($('g1'), {
    type: 'bar', data: { labels: formas, datasets: series },
    options: { maintainAspectRatio: false, scales: { y: { title: { display: true, text: 'Bs por unidad (mediana)' }, beginAtZero: true } },
      plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: Bs ${fmt(c.raw, 2)} (n = ${c.dataset.n[c.dataIndex]})` } } } },
  });
}

function g2(prod) {
  const series = ['farmacorp', 'hipermaxi'].map((f) => ({
    label: NOMBRE[f], backgroundColor: COLOR[f] + 'cc', pointRadius: 3.5,
    data: prod.filter((x) => x.fuente === f).map((x) => ({ x: x.estimado_bs, y: x.precio_lista_bs, nombre: x.nombre })),
  }));
  const max = Math.max(10, ...prod.map((x) => Math.max(x.estimado_bs, x.precio_lista_bs)));
  series.push({ type: 'line', label: 'Real = estimado', data: [{ x: 0, y: 0 }, { x: max, y: max }], borderColor: '#8a94a3',
    borderDash: [5, 5], borderWidth: 1, pointRadius: 0 });
  graficos.g2?.destroy();
  graficos.g2 = new Chart($('g2'), {
    type: 'scatter', data: { datasets: series },
    options: { maintainAspectRatio: false,
      scales: { x: { title: { display: true, text: 'Precio estimado (Bs)' }, min: 0 }, y: { title: { display: true, text: 'Precio de lista real (Bs)' }, min: 0 } },
      plugins: { tooltip: { filter: (c) => c.dataset.type !== 'line', callbacks: {
        label: (c) => `${c.raw.nombre}: real Bs ${fmt(c.raw.y, 2)}, estimado Bs ${fmt(c.raw.x, 2)}` } } } },
  });
}

function g3() {
  const s = Object.entries(D.modelo.shap_global);
  graficos.g3?.destroy();
  graficos.g3 = new Chart($('g3'), {
    type: 'bar', data: { labels: s.map((x) => x[0]), datasets: [{ label: '|SHAP| medio', data: s.map((x) => x[1]), backgroundColor: '#2a78d6', borderRadius: 3 }] },
    options: { indexAxis: 'y', maintainAspectRatio: false, plugins: { legend: { display: false } } },
  });
}

// ---------------------------------------------------------------- tablas y textos
function tablas(prod, pares) {
  const tp = $('tablaPares').querySelector('tbody');
  tp.innerHTML = pares.length ? [...pares].sort((a, b) => b.brecha_pct - a.brecha_pct).map((p) =>
    `<tr><td>${esc(p.nombre_farmacorp)}</td><td class="num">${fmt(p.precio_farmacorp, 2)}</td><td class="num">${fmt(p.precio_hipermaxi, 2)}</td>
     <td class="num ${p.brecha_pct >= 10 ? 'alta' : ''}">${p.brecha_pct >= 0 ? '+' : ''}${fmt(p.brecha_pct)} %</td></tr>`).join('')
    : '<tr><td colspan="4">No hay pares equivalentes para esta forma.</td></tr>';
  const top = prod.filter((x) => x.fuente === 'farmacorp').sort((a, b) => b.dif_estimado_pct - a.dif_estimado_pct).slice(0, 10);
  $('tablaPred').querySelector('tbody').innerHTML = top.length ? top.map((x) =>
    `<tr><td>${esc(x.nombre)}</td><td class="num">${fmt(x.precio_lista_bs, 2)}</td><td class="num">${fmt(x.estimado_bs, 2)}</td>
     <td class="num ${x.dif_estimado_pct >= 30 ? 'alta' : ''}">${x.dif_estimado_pct >= 0 ? '+' : ''}${fmt(x.dif_estimado_pct)} %</td></tr>`).join('')
    : '<tr><td colspan="4">Sin productos de Farmacorp para esta forma.</td></tr>';
}

function fijos() {
  const m = D.modelo.metricas;
  $('metricas').innerHTML = `
    <div><b>Bs ${fmt(m.mae_modelo_bs, 1)}</b>MAE del modelo (prueba)</div>
    <div><b>Bs ${fmt(m.mae_referencia_bs, 1)}</b>MAE de la referencia sencilla</div>
    <div><b>${fmt(m.mdape_modelo_pct, 1)} %</b>error % mediano del modelo</div>
    <div><b>${m.n_prueba}</b>productos de prueba no vistos</div>`;
  $('hallazgos').innerHTML = D.hallazgos.map((h) => `<li>${esc(h)}</li>`).join('');
  $('recomendaciones').innerHTML = D.recomendaciones.map((h) => `<li>${esc(h)}</li>`).join('');
  $('limitaciones').innerHTML = D.limitaciones.map((h) => `<li>${esc(h)}</li>`).join('');
  const fc = D.lote.fechas_captura;
  $('subtitulo').textContent = `Santa Cruz · precios publicados · captura Farmacorp ${fc.farmacorp} · Hipermaxi ${fc.hipermaxi}`;
  const commitCorto = (D.commit || '').slice(0, 7);
  const enlaceCommit = D.repositorio ? `<a href="https://github.com/${D.repositorio}/commit/${D.commit}">${commitCorto}</a>` : esc(commitCorto);
  $('fuentes').innerHTML = `
    <p><b>Fuentes:</b> <a href="${D.fuentes.farmacorp}">${D.fuentes.farmacorp}</a> · <a href="${D.fuentes.hipermaxi}">${D.fuentes.hipermaxi}</a> (extraídas con Apify).</p>
    <p><b>Periodo:</b> captura de Farmacorp del ${fc.farmacorp} e Hipermaxi del ${fc.hipermaxi}. <b>Unidades:</b> precios en ${D.unidades.precios}; precio por unidad en ${D.unidades.precio_unitario}; brecha en ${D.unidades.brecha}.</p>
    <p><b>Generado:</b> ${esc(D.generado_utc)} · <b>commit:</b> ${enlaceCommit} · <a href="data/productos_preparados.csv">datos preparados (CSV)</a> · <a href="data/dashboard.json">dashboard.json</a></p>`;
  $('pie').innerHTML += ` · Commit publicado: <b>${esc(commitCorto)}</b>`;
}

function monitoreo() {
  if (!M) { $('monitoreo').innerHTML = '<p class="error">No se pudo leer data/monitoreo.json.</p>'; return; }
  const cambios = M.columnas.filter((c) => c.cambio).map((c) => c.columna);
  const filas = Object.entries(M.cobertura).map(([f, c]) => `<tr><td>${NOMBRE[f]}</td><td class="num">${c.productos_referencia}</td>
    <td class="num">${c.productos_actual}</td><td class="num">${c.nuevos}</td><td class="num">${c.retirados}</td><td class="num">${c.precio_cambiado}</td></tr>`).join('');
  $('monitoreo').innerHTML = `
    <p class="nota">Referencia: Farmacorp ${M.fechas_referencia.farmacorp}, Hipermaxi ${M.fechas_referencia.hipermaxi} · Actual: Farmacorp ${M.fechas_actual.farmacorp}, Hipermaxi ${M.fechas_actual.hipermaxi}</p>
    <div class="tabla-scroll"><table><thead><tr><th>Tienda</th><th class="num">Ref.</th><th class="num">Actual</th><th class="num">Nuevos</th><th class="num">Retirados</th><th class="num">Precio cambiado</th></tr></thead><tbody>${filas}</tbody></table></div>
    <p class="nota" style="margin-top:8px">Columnas con cambio de distribución (${esc(M.regla)}): <b>${cambios.length ? esc(cambios.join(', ')) : 'ninguna'}</b>.
    Un cambio es una señal para investigar, no prueba que el modelo empeoró.</p>`;
}

// ---------------------------------------------------------------- arranque
function actualizar() {
  const forma = $('filtroForma').value;
  const prod = forma ? D.productos.filter((x) => x.forma === forma) : D.productos;
  const pares = forma ? D.pares.filter((x) => x.forma === forma) : D.pares;
  pintarKpis(calcularKpis(prod, pares), Boolean(forma));
  g1(prod, forma); g2(prod); tablas(prod, pares);
}

(async function iniciar() {
  try {
    D = await leer('data/dashboard.json');
    if (!Array.isArray(D.productos) || !D.productos.length) throw new Error('dashboard.json no tiene productos');
  } catch (e) { mostrarError(e.message); return; }
  try { M = await leer('data/monitoreo.json'); } catch (e) { M = null; }
  if (typeof Chart === 'undefined') { mostrarError('no se cargó la librería Chart.js'); return; }
  const formas = [...new Set(D.productos.map((x) => x.forma).filter(Boolean))].sort();
  $('filtroForma').innerHTML += formas.map((f) => `<option value="${f}">${f}</option>`).join('');
  $('filtroForma').disabled = false;
  $('filtroForma').addEventListener('change', actualizar);
  fijos(); g3(); monitoreo(); actualizar();
})();
