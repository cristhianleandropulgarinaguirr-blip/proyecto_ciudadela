// Aviso de privacidad de la portería (Ley 1581 de 2012): tarjeta con el PDF para imprimir y, para el administrador, qué datos del responsable faltan.
// Endpoints: GET /legal/aviso-privacidad.pdf (Administrador y Guardia) · GET /legal/estado (Administrador)
import { api } from "../api.js";
import { h, icono } from "../ui.js";
import { descargar } from "../descargas.js";

export function tarjetaAvisoPrivacidad(rol) {
  const estado = h("p", { class: "small muted" });
  const boton = h("button", { class: "btn suave sm", onclick: (e) => descargar(e.currentTarget, "/legal/aviso-privacidad.pdf", "aviso-privacidad-porteria.pdf") }, icono("descarga", 16), "Aviso de privacidad (PDF)");
  if (rol === "Administrador") {
    api("/legal/estado").then((r) => {
      estado.className = `small ${r.completo ? "muted" : "texto-error"}`;
      estado.textContent = r.completo ? "Los datos del responsable están completos."
        : `Faltan datos del responsable: ${r.faltan.join(", ")}. Configúralos en el servidor (variables CONJUNTO_RAZON_SOCIAL, CONJUNTO_NIT, CONJUNTO_DIRECCION y CONJUNTO_CORREO_DATOS) para que la política y el aviso queden completos.`;
    }).catch(() => {});
  }
  return h("section", { class: "card" },
    h("div", { class: "card-titulo" }, h("h2", {}, "Aviso de privacidad de la portería")),
    h("p", { class: "small muted", style: "margin-bottom:.6rem" }, "La ley exige que el visitante vea este aviso ANTES de que el guarda le pida o digite sus datos. Imprímelo y déjalo visible en la portería."),
    estado, h("div", { class: "barra-mini" }, boton));
}
