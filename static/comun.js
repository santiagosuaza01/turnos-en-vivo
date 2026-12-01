// Utilidades compartidas por las tres pantallas. JavaScript simple, sin frameworks.
"use strict";

const Turnos = (() => {
  /** Llama a la API REST y devuelve el JSON; lanza Error con el mensaje del servidor si falla. */
  async function api(metodo, ruta, cuerpo) {
    const opciones = { method: metodo, headers: { "Content-Type": "application/json" } };
    if (cuerpo !== undefined) opciones.body = JSON.stringify(cuerpo);
    const respuesta = await fetch(ruta, opciones);
    const datos = await respuesta.json().catch(() => ({}));
    if (!respuesta.ok) {
      const detalle = Array.isArray(datos.detail) ? datos.detail.map((d) => d.msg).join(". ") : datos.detail;
      throw new Error(detalle || `Error ${respuesta.status}`);
    }
    return datos;
  }

  /**
   * Abre el WebSocket /ws y se reconecta solo si se cae (espera creciente hasta 8 s).
   * Cada mensaje trae { evento, turno, cola } con la cola completa ya actualizada.
   */
  function conectar({ alMensaje, alCambiarConexion = () => {} }) {
    const protocolo = location.protocol === "https:" ? "wss" : "ws";
    let espera = 500;
    function abrir() {
      const ws = new WebSocket(`${protocolo}://${location.host}/ws`);
      ws.addEventListener("open", () => { espera = 500; alCambiarConexion(true); });
      ws.addEventListener("message", (e) => alMensaje(JSON.parse(e.data)));
      ws.addEventListener("close", () => {
        alCambiarConexion(false);
        setTimeout(abrir, espera);
        espera = Math.min(espera * 2, 8000);
      });
    }
    abrir();
  }

  /** Crea un elemento. Los textos se insertan como nodos de texto (nunca innerHTML). */
  function el(etiqueta, atributos = {}, ...hijos) {
    const nodo = document.createElement(etiqueta);
    for (const [clave, valor] of Object.entries(atributos)) {
      if (clave.startsWith("on")) nodo.addEventListener(clave.slice(2), valor);
      else if (clave === "dataset") Object.assign(nodo.dataset, valor);
      else nodo.setAttribute(clave, valor);
    }
    nodo.append(...hijos.flat().filter((h) => h !== null && h !== undefined && h !== false));
    return nodo;
  }

  /** Devuelve una función que pinta el indicador "En vivo / Reconectando…". */
  function indicadorConexion(nodo) {
    return (conectado) => {
      nodo.classList.toggle("ok", conectado);
      nodo.textContent = conectado ? "En vivo" : "Reconectando…";
    };
  }

  /** Muestra un aviso flotante unos segundos. */
  function avisar(texto, esError = false) {
    const aviso = el("div", { class: esError ? "aviso error" : "aviso", role: "status" }, texto);
    document.body.append(aviso);
    setTimeout(() => aviso.remove(), 3500);
  }

  const hora = (iso) => (iso ? iso.slice(11, 16) : "");

  return { api, conectar, el, indicadorConexion, avisar, hora };
})();
