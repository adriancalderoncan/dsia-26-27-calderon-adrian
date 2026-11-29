// dashboard del detector, todo sale de la API con fetch

const CAMPOS = ["fecha", "banco_origen", "cuenta_origen", "banco_destino", "cuenta_destino",
  "importe_pagado", "moneda_pago", "importe_recibido", "moneda_recibida", "formato_pago"];

// transacciones que se ven en la tabla de la muestra y las que estan marcadas
let muestra = [];
const marcadas = new Set();
// el umbral sale de /metricas, hasta que llega se usa el del Proyecto II
let umbral = 0.19;

function el(etiqueta, texto, clase) {
  const nodo = document.createElement(etiqueta);
  if (texto !== undefined && texto !== null) nodo.textContent = texto;
  if (clase) nodo.className = clase;
  return nodo;
}

function numero(valor, decimales = 2) {
  if (valor === null || valor === undefined) return "-";
  return Number(valor).toLocaleString("es-ES", { maximumFractionDigits: decimales });
}

async function pedir(url, opciones) {
  const respuesta = await fetch(url, opciones);
  const datos = await respuesta.json();
  if (!respuesta.ok) {
    const error = datos.error || {};
    throw new Error(`${respuesta.status} ${error.codigo} ${error.mensaje} (request_id ${error.request_id})`);
  }
  return datos;
}

function celda(etiqueta, contenido) {
  if (contenido instanceof Node) {
    const c = el(etiqueta);
    c.appendChild(contenido);
    return c;
  }
  return el(etiqueta, contenido, typeof contenido === "number" ? "num" : "");
}

// filas es una lista de listas, o de objetos {celdas, clase} para marcar la fila
function tabla(id, cabecera, filas) {
  const t = document.getElementById(id);
  t.replaceChildren();
  const tr = el("tr");
  cabecera.forEach((c) => tr.appendChild(celda("th", c)));
  t.appendChild(tr);
  filas.forEach((f) => {
    const celdas = Array.isArray(f) ? f : f.celdas;
    const fila = el("tr", null, Array.isArray(f) ? "" : f.clase);
    celdas.forEach((c) => fila.appendChild(celda("td", c)));
    t.appendChild(fila);
  });
  if (!filas.length) {
    const vacia = el("tr");
    const td = el("td", "Todavía no hay nada", "vacia");
    td.colSpan = cabecera.length;
    vacia.appendChild(td);
    t.appendChild(vacia);
  }
}

function etiqueta(texto, clase) {
  return el("span", texto, `etiqueta ${clase}`);
}

function real(valor) {
  if (valor === undefined || valor === null) return etiqueta("sin dato", "gris");
  return valor ? etiqueta("blanqueo", "si") : etiqueta("normal", "no");
}

function prediccion(alerta) {
  return alerta ? etiqueta("alerta", "si") : etiqueta("sin alerta", "no");
}

// barra con la probabilidad y una raya donde esta el umbral
function barraProb(p) {
  const caja = el("div", null, "prob");
  const barra = el("div", null, "prob-barra");
  const relleno = el("div", null, p >= umbral ? "prob-relleno alta" : "prob-relleno");
  relleno.style.width = `${Math.max(p * 100, 1)}%`;
  const raya = el("div", null, "prob-umbral");
  raya.style.left = `${umbral * 100}%`;
  raya.title = `umbral ${numero(umbral, 2)}`;
  barra.append(relleno, raya);
  caja.append(barra, el("span", numero(p, 3), "prob-num"));
  return caja;
}

function explicacion(e) {
  return e ? e.texto : "-";
}

function chip(valor, texto, clase = "") {
  const c = el("div", null, `chip ${clase}`);
  c.append(el("b", valor), document.createTextNode(texto));
  return c;
}

// estado y metricas, se refresca cada 5 segundos

function kpi(nombre, valor, detalle, color = "") {
  const k = el("div", null, `kpi ${color}`);
  k.append(el("div", nombre, "nombre"), el("div", valor, "valor"), el("div", detalle, "detalle"));
  return k;
}

async function refrescar() {
  const estado = document.getElementById("estado");
  try {
    // /health da 503 si falta el modelo o la muestra, pero el json sirve igual
    const salud = await (await fetch("/health")).json();
    estado.textContent = salud.status === "ok" ? "servicio ok" : `servicio ${salud.status}`;
    estado.className = `estado ${salud.status}`;
    const checks = document.getElementById("checks");
    checks.replaceChildren();
    Object.entries(salud.checks).forEach(([nombre, valor]) => {
      const mal = valor.startsWith("falta") || valor.startsWith("fallando");
      checks.appendChild(el("span", `${nombre} ${valor}`, mal ? "check-item mal" : "check-item"));
    });

    const m = await pedir("/metricas");
    if (m.modelo) umbral = m.modelo.umbral;
    const errores = Object.entries(m.codigos_http)
      .filter(([codigo]) => Number(codigo) >= 400)
      .reduce((total, [, n]) => total + n, 0);
    const peticiones = Object.values(m.peticiones).reduce((a, b) => a + b, 0);
    const test = m.modelo && m.modelo.test;

    document.getElementById("kpis").replaceChildren(
      kpi("Transacciones analizadas", numero(m.transacciones_analizadas, 0), `desde que arrancó hace ${numero(m.uptime_s / 60, 0)} min`),
      kpi("Alertas", numero(m.alertas, 0),
        m.tasa_alertas === null ? "todavía no hay análisis" : `${numero(m.tasa_alertas * 100, 2)} % de lo analizado`, "rojo"),
      kpi("F1 del modelo en test", test ? numero(test.f1, 3) : "-",
        test ? `PR-AUC ${numero(test.pr_auc, 3)} · umbral ${numero(umbral, 2)}` : "sin métricas", "verde"),
      kpi("Latencia de la API", `${numero(m.latencia_api.media_ms, 0)} ms`,
        `p95 ${numero(m.latencia_api.p95_ms, 0)} ms · ${peticiones} peticiones`, "naranja"),
    );

    const tarjetas = [
      ["Peticiones", peticiones],
      ["Respuestas 4xx y 5xx", errores],
      ["Llamadas al LLM", m.ia.llamadas],
      ["Errores del LLM", Object.values(m.ia.errores).reduce((a, b) => a + b, 0)],
      ["Latencia LLM media", `${numero(m.ia.latencia.media_ms, 1)} ms`],
      ["Latencia LLM p95", `${numero(m.ia.latencia.p95_ms, 1)} ms`],
      ["Etiquetas confirmadas", m.etiquetas_confirmadas],
      ["Proveedor de IA", m.ia.proveedor],
    ];
    if (m.modelo) {
      tarjetas.push(["Cuentas en el historial", numero(m.modelo.cuentas_historial, 0)]);
      tarjetas.push(["Cuentas con blanqueo", numero(m.modelo.cuentas_con_blanqueo, 0)]);
    }
    const caja = document.getElementById("tarjetas");
    caja.replaceChildren();
    tarjetas.forEach(([nombre, valor]) => {
      const t = el("div", null, "tarjeta");
      t.append(el("div", valor, "valor"), el("div", nombre, "nombre"));
      caja.appendChild(t);
    });

    tabla("tabla-lotes", ["Hora", "Origen", "Transacciones", "Alertas", "F1", "ms"],
      m.lotes.map((l) => [l.hora.slice(11), l.origen, l.transacciones, l.alertas,
        l.f1 === null ? "-" : numero(l.f1, 3), numero(l.latencia_ms, 0)]));

    const a = await pedir("/alertas");
    tabla("tabla-alertas", ["Hora", "Origen", "Fecha", "Formato", "Importe", "Probabilidad", "Blanqueo previo", "Explicación", "Confirmar"],
      a.alertas.map((al) => [al.hora.slice(11), al.origen, al.fecha, al.formato_pago,
        `${numero(al.importe_pagado)} ${al.moneda_pago}`, barraProb(al.probabilidad),
        `${al.blanqueo_previo_origen} / ${al.blanqueo_previo_destino}`,
        celdaTexto(explicacion(al.explicacion)), al.confirmada ? etiqueta("confirmada", "gris") : botonesEtiqueta(al)]));

    const logs = await pedir("/logs?n=40");
    const pre = document.getElementById("logs");
    pre.textContent = logs.lineas.join("\n");
    pre.scrollTop = pre.scrollHeight;
  } catch (e) {
    estado.textContent = "sin conexión con la API";
    estado.className = "estado caido";
  }
}

function celdaTexto(texto) {
  const span = el("span", texto);
  span.className = "texto";
  return span;
}

// botones para que el analista confirme si era blanqueo o no

function botonesEtiqueta(transaccion) {
  const caja = el("span");
  [["Blanqueo", 1, "peligro"], ["Normal", 0, ""]].forEach(([texto, valor, clase]) => {
    const b = el("button", texto, `pequeno ${clase}`);
    b.onclick = async () => {
      b.disabled = true;
      const datos = {};
      CAMPOS.forEach((c) => (datos[c] = transaccion[c]));
      datos.es_blanqueo = valor;
      try {
        const r = await pedir("/etiquetas", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(datos),
        });
        caja.replaceChildren(etiqueta(`guardado, blanqueo previo ${r.blanqueo_previo_origen} / ${r.blanqueo_previo_destino}`, "gris"));
      } catch (e) {
        caja.replaceChildren(etiqueta(e.message.startsWith("409") ? "ya estaba etiquetada" : e.message, "gris"));
      }
    };
    caja.append(b, document.createTextNode(" "));
  });
  return caja;
}

// muestra con casillas para elegir varias

async function sacarMuestra() {
  const tipo = document.getElementById("tipo-muestra").value;
  if (tipo === "blanqueo") return (await pedir("/muestra?n=10&solo_blanqueo=1")).transacciones;
  if (tipo === "todas") return (await pedir("/muestra?n=10")).transacciones;
  // mezcla, 5 de blanqueo y 5 al azar, y se desordenan
  const [b, t] = await Promise.all([pedir("/muestra?n=5&solo_blanqueo=1"), pedir("/muestra?n=5")]);
  return b.transacciones.concat(t.transacciones).sort(() => Math.random() - 0.5);
}

function pintarMuestra() {
  const todas = el("input");
  todas.type = "checkbox";
  todas.title = "marcar todas";
  todas.checked = muestra.length > 0 && marcadas.size === muestra.length;
  todas.onchange = () => {
    marcadas.clear();
    if (todas.checked) muestra.forEach((_, i) => marcadas.add(i));
    pintarMuestra();
  };
  tabla("tabla-muestra", [todas, "Fecha", "Formato", "Pagado", "Recibido", "Bancos", "Etiqueta real", ""],
    muestra.map((t, i) => {
      const casilla = el("input");
      casilla.type = "checkbox";
      casilla.checked = marcadas.has(i);
      casilla.onchange = () => {
        if (casilla.checked) marcadas.add(i);
        else marcadas.delete(i);
        pintarMuestra();
      };
      const usar = el("button", "Editar", "pequeno");
      usar.onclick = () => rellenarFormulario(t);
      return {
        clase: marcadas.has(i) ? "marcada" : "",
        celdas: [casilla, t.fecha, t.formato_pago, `${numero(t.importe_pagado)} ${t.moneda_pago}`,
          `${numero(t.importe_recibido)} ${t.moneda_recibida}`, `${t.banco_origen} → ${t.banco_destino}`,
          real(t.es_blanqueo), usar],
      };
    }));
  const boton = document.getElementById("analizar-seleccion");
  boton.disabled = marcadas.size === 0;
  if (marcadas.size === 0) boton.textContent = "Analizar seleccionadas";
  else if (marcadas.size === 1) boton.textContent = "Analizar 1 seleccionada";
  else boton.textContent = `Analizar ${marcadas.size} seleccionadas`;
}

document.getElementById("cargar-muestra").onclick = async () => {
  try {
    muestra = await sacarMuestra();
    marcadas.clear();
    pintarMuestra();
  } catch (e) {
    tabla("tabla-muestra", ["Error"], [[e.message]]);
  }
};

document.getElementById("analizar-seleccion").onclick = async () => {
  const caja = document.getElementById("resultado-seleccion");
  const elegidas = [...marcadas].sort((a, b) => a - b).map((i) => muestra[i]);
  caja.replaceChildren(el("p", `Analizando ${elegidas.length} transacciones...`, "ayuda"));
  try {
    const r = await pedir("/analyze/varias", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transacciones: elegidas, explicar: Number(document.getElementById("explicar-seleccion").value) }),
    });
    const resumen = el("div", null, "resumen");
    resumen.append(
      chip(r.transacciones, " analizadas"),
      chip(r.alertas, " alertas", r.alertas ? "rojo" : ""),
    );
    if (r.evaluacion) {
      const ev = r.evaluacion;
      const aciertos = r.resultados.filter((x) => Number(x.alerta) === x.es_blanqueo).length;
      resumen.append(
        chip(`${aciertos}/${r.transacciones}`, " aciertos", "verde"),
        chip(`${ev.blanqueo_detectado}/${ev.blanqueo_real}`, " blanqueos detectados"),
      );
    }
    resumen.append(chip(`${numero(r.latencia_ms, 0)} ms`, ""));
    const t = el("table", null, "tabla");
    t.id = "tabla-seleccion";
    const scroll = el("div", null, "tabla-scroll");
    scroll.appendChild(t);
    caja.replaceChildren(resumen, scroll);
    if (r.error_ia) caja.appendChild(el("div", `El LLM ha fallado (${r.error_ia}), el análisis sigue sin explicaciones`, "caja error"));
    tabla("tabla-seleccion", ["Fecha", "Formato", "Importe", "Probabilidad", "Modelo", "Real", "Explicación", "Confirmar"],
      r.resultados.map((x) => ({
        clase: x.alerta ? "fila-alerta" : "",
        celdas: [x.fecha, x.formato_pago, `${numero(x.importe_pagado)} ${x.moneda_pago}`, barraProb(x.probabilidad),
          prediccion(x.alerta), real(x.es_blanqueo), celdaTexto(explicacion(x.explicacion)), botonesEtiqueta(x)],
      })));
  } catch (e) {
    caja.replaceChildren(el("div", e.message, "caja error"));
  }
  refrescar();
};

// una transaccion escrita a mano

function rellenarFormulario(transaccion) {
  const form = document.getElementById("form-transaccion");
  CAMPOS.forEach((c) => (form.elements[c].value = transaccion[c]));
  form.closest("details").open = true;
  form.scrollIntoView({ behavior: "smooth", block: "center" });
}

document.getElementById("form-transaccion").onsubmit = async (evento) => {
  evento.preventDefault();
  const form = evento.target;
  const datos = {};
  CAMPOS.forEach((c) => (datos[c] = form.elements[c].value));
  datos.importe_pagado = Number(datos.importe_pagado);
  datos.importe_recibido = Number(datos.importe_recibido);
  datos.explicar = form.elements.explicar.checked;
  const caja = document.getElementById("resultado");
  caja.replaceChildren(el("p", "Analizando...", "ayuda"));
  try {
    const r = await pedir("/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(datos),
    });
    const div = el("div", null, r.alerta ? "caja alerta" : "caja");
    div.appendChild(el("h3", r.alerta ? "Alerta, posible blanqueo" : "Sin alerta"));
    div.appendChild(barraProb(r.probabilidad));
    div.appendChild(el("p", `Transacciones previas de las cuentas ${r.previas_origen} / ${r.previas_destino} · blanqueo previo ${r.blanqueo_previo_origen} / ${r.blanqueo_previo_destino} · request_id ${r.request_id}`));
    if (r.explicacion) {
      div.appendChild(el("p", `Explicación (${r.explicacion.proveedor}, ${numero(r.explicacion.latencia_ms, 1)} ms)`));
      div.appendChild(el("p", r.explicacion.texto, "explicacion"));
    }
    div.appendChild(botonesEtiqueta(r));
    caja.replaceChildren(div);
  } catch (e) {
    caja.replaceChildren(el("div", e.message, "caja error"));
  }
  refrescar();
};

// lote

document.getElementById("form-lote").onsubmit = async (evento) => {
  evento.preventDefault();
  const caja = document.getElementById("resultado-lote");
  caja.replaceChildren(el("p", "Analizando el lote...", "ayuda"));
  try {
    const r = await pedir("/lote", { method: "POST", body: new FormData(evento.target) });
    const resumen = el("div", null, "resumen");
    resumen.append(
      chip(numero(r.transacciones, 0), ` transacciones de ${r.origen}`),
      chip(r.alertas, " alertas", "rojo"),
    );
    if (r.evaluacion) {
      const ev = r.evaluacion;
      resumen.append(
        chip(`${ev.blanqueo_detectado}/${ev.blanqueo_real}`, " blanqueos detectados", "verde"),
        chip(numero(ev.precision, 3), " precisión"),
        chip(numero(ev.recall, 3), " recall"),
        chip(numero(ev.f1, 3), " F1"),
      );
    }
    resumen.append(chip(`${numero(r.latencia_ms, 0)} ms`, ""));
    const t = el("table", null, "tabla");
    t.id = "tabla-lote";
    const scroll = el("div", null, "tabla-scroll");
    scroll.appendChild(t);
    caja.replaceChildren(resumen, el("h3", "Las 20 alertas con más probabilidad"), scroll);
    if (r.error_ia) caja.appendChild(el("div", `El LLM ha fallado (${r.error_ia}), el lote sigue sin explicaciones`, "caja error"));
    tabla("tabla-lote", ["Fecha", "Formato", "Importe", "Probabilidad", "Real", "Explicación"],
      r.alertas_top.map((a) => [a.fecha, a.formato_pago, `${numero(a.importe_pagado)} ${a.moneda_pago}`,
        barraProb(a.probabilidad), real(a.es_blanqueo), celdaTexto(explicacion(a.explicacion))]));
  } catch (e) {
    caja.replaceChildren(el("div", e.message, "caja error"));
  }
  refrescar();
};

pintarMuestra();
refrescar();
setInterval(refrescar, 5000);
