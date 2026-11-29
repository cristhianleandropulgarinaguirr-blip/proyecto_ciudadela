// Política de tratamiento de datos (Ley 1581 de 2012). Se muestra una vez, al primer ingreso, y no se puede cerrar sin responder.
// Endpoint: POST /auth/aceptar-politica-datos
import { api } from "../api.js";
import { h, modal, toast, conCarga } from "../ui.js";

// IMPORTANTE: es un texto base. Antes de operar con residentes reales, el conjunto debe validarlo con su asesor jurídico y configurar los datos
// del Responsable (CONJUNTO_RAZON_SOCIAL, CONJUNTO_NIT, CONJUNTO_DIRECCION, CONJUNTO_CORREO_DATOS, POLITICA_DATOS_URL en el servidor).
import { marca } from "../marca.js";

// Los datos del responsable llegan del servidor (marca.responsable). Solo se muestran los que están configurados; nunca se inventa uno.
function lineasResponsable() {
  const r = marca.responsable ?? {};
  const l = [];
  l.push(`${r.razon_social || marca.conjunto}${r.nit ? ` · NIT ${r.nit}` : ""}`);
  if (r.direccion) l.push(`Dirección: ${r.direccion}`);
  if (r.correo || r.telefono) l.push(`Contacto para datos personales: ${[r.correo, r.telefono].filter(Boolean).join(" · ")}`);
  return l;
}

function puntos() {
  const r = marca.responsable ?? {};
  const contacto = r.correo ? `escribiendo a ${r.correo}` : "escribiendo a la administración";
  return [
    ["¿Quién es el responsable de tus datos?", h("div", {}, ...lineasResponsable().map((t) => h("p", {}, t)),
      h("p", { class: "small muted" }, "El conjunto es el Responsable del tratamiento. La plataforma que aloja esta aplicación actúa como Encargada: trata los datos solo por cuenta del conjunto."))],
    ["¿Qué datos guardamos?", "Tu nombre, correo, cédula (si la administración la registra), apartamento, saldo de administración, reservas, reportes, paquetes y, si autorizas visitantes, su nombre y documento."],
    ["¿Para qué?", "Solo para administrar el conjunto: reservas, cartera, portería, paquetes, asambleas y comunicación con los residentes."],
    ["¿Quién los ve?", "La administración y la portería, y solo lo necesario para su trabajo. Otros residentes no ven tu saldo ni tus datos personales."],
    ["Tus datos sensibles son opcionales", "Nadie está obligado a autorizar el tratamiento de datos sensibles (por ejemplo, fotografías de identificación o datos biométricos). La app no te los exige; si en algún momento se te piden, entregarlos es voluntario."],
    ["Tus derechos", `Puedes conocer, actualizar y corregir tus datos, pedir que se supriman, revocar tu autorización y presentar consultas o reclamos ${contacto}. Si no quedas conforme, puedes acudir a la Superintendencia de Industria y Comercio (SIC).`],
    ["Política completa", r.politica_url
      ? h("p", {}, "Lee la Política de Tratamiento de Información completa: ", h("a", { href: r.politica_url, target: "_blank", rel: "noopener noreferrer" }, "abrir el documento"), ".")
      : "La Política de Tratamiento de Información completa está disponible para consulta en la administración del conjunto."],
    ["Asistente de IA", "Si usas el asistente para redactar una solicitud o un aviso, el texto que escribes se envía a un servicio de IA externo solo para preparar el borrador (ocultamos correos y números largos antes). No escribas cédulas, teléfonos ni contraseñas. El asistente nunca envía nada por ti y puedes no usarlo: los formularios de siempre siguen disponibles."],
    ["Si autorizas a otra persona", "Cuando registras a un visitante, la portería le muestra un aviso de privacidad antes de pedirle sus datos. Aun así, avísale que registraste su nombre y documento."],
  ];
}

export function modalPolitica({ alAceptar } = {}) {
  const acepto = h("input", { id: "pol-acepto", type: "checkbox" });
  const boton = h("button", { class: "btn", type: "button", disabled: true }, "Aceptar y continuar");
  acepto.addEventListener("change", () => { boton.disabled = !acepto.checked; });
  const m = modal("Tus datos y tu privacidad", h("div", { class: "politica" },
    h("p", { class: "muted", style: "margin-bottom:1rem" }, "Antes de empezar, cuéntanos si estás de acuerdo con cómo cuidamos tu información."),
    ...puntos().map(([t, x]) => h("div", { class: "pol-punto" }, h("b", {}, t), typeof x === "string" ? h("p", {}, x) : x)),
    h("label", { class: "pol-check", for: "pol-acepto" }, acepto, h("span", {}, "He leído y acepto el tratamiento de mis datos personales."))),
  { pie: [boton] });
  boton.onclick = async () => {
    try { await conCarga(boton, () => api("/auth/aceptar-politica-datos", { metodo: "POST" })); m.cerrar(); alAceptar?.(); }
    catch (e) { toast(e.message, "error"); }
  };
  const d = document.getElementById("modal");
  d.classList.add("modal-fijo");
  d.addEventListener("cancel", (ev) => ev.preventDefault());
  d.onclick = null;
  d.addEventListener("close", () => d.classList.remove("modal-fijo"), { once: true });
  return m;
}
