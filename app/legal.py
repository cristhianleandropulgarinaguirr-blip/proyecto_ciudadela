# app/legal.py
# Datos del RESPONSABLE del tratamiento de datos personales (Ley 1581 de 2012 y Decreto 1377 de 2013, hoy compilado en el Decreto 1074 de 2015)
# y el aviso de privacidad que debe estar visible en la portería.
#
# Quién es quién: el conjunto (la copropiedad) es el RESPONSABLE; quien presta el software es, a lo sumo, ENCARGADO y debe tener con cada conjunto
# un contrato de transmisión de datos. Este módulo solo muestra los datos del responsable; no reemplaza la asesoría de un abogado.
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app import config

ETIQUETAS = {"razon_social": "razón social", "nit": "NIT", "direccion": "dirección", "correo": "correo para datos personales"}


def responsable() -> dict:
    """Los datos del responsable tal como están configurados (vacío = sin configurar)."""
    return {
        "razon_social": config.CONJUNTO_RAZON_SOCIAL, "nit": config.CONJUNTO_NIT, "direccion": config.CONJUNTO_DIRECCION,
        "correo": config.CONJUNTO_CORREO_DATOS, "telefono": config.CONJUNTO_TELEFONO, "politica_url": config.POLITICA_DATOS_URL,
    }


def faltantes() -> list[str]:
    """Qué datos obligatorios del responsable aún no se han configurado (para avisarle al administrador)."""
    r = responsable()
    return [ETIQUETAS[k] for k in ETIQUETAS if not r.get(k)]


def aviso_privacidad_pdf() -> bytes:
    """Aviso de privacidad para IMPRIMIR y pegar en la portería, visible ANTES de que el guarda pida o digite datos del visitante."""
    r = responsable()
    est = getSampleStyleSheet()
    normal = ParagraphStyle("n", parent=est["Normal"], fontSize=13, leading=18)
    titulo = ParagraphStyle("t", parent=est["Title"], fontSize=24, leading=28, spaceAfter=6)
    sub = ParagraphStyle("s", parent=est["Heading3"], fontSize=15, spaceBefore=14, spaceAfter=4)
    pequeno = ParagraphStyle("p", parent=normal, fontSize=9, leading=12, textColor=colors.HexColor("#555555"))
    vacio = "<i>(pendiente de registrar por la administración)</i>"
    dato = lambda v: escape(v) if v else vacio   # noqa: E731
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2 * cm, bottomMargin=2 * cm, title="Aviso de privacidad · Portería")
    partes = [
        Paragraph("AVISO DE PRIVACIDAD", titulo),
        Paragraph("Control de acceso y portería", ParagraphStyle("st", parent=normal, alignment=1, fontSize=15)),
        Spacer(1, 10),
        Paragraph("Quién trata sus datos", sub),
        Paragraph(f"<b>{dato(r['razon_social'] or config.CONJUNTO_NOMBRE)}</b> · NIT {dato(r['nit'])}<br/>Dirección: {dato(r['direccion'])}<br/>"
                  f"Correo: {dato(r['correo'])}" + (f" · Teléfono: {escape(r['telefono'])}" if r["telefono"] else ""), normal),
        Paragraph("Qué datos pedimos y para qué", sub),
        Paragraph("Para dejarlo entrar y cuidar la seguridad de los residentes registramos su <b>nombre, número de documento, placa del vehículo</b> (si trae uno), "
                  "el apartamento que visita y la hora de entrada y salida. Usamos esos datos solo para el control de acceso, la seguridad del conjunto y, si es necesario, "
                  "atender una emergencia o una solicitud de autoridad competente.", normal),
        Paragraph("Sus datos sensibles son opcionales", sub),
        Paragraph("<b>Usted no está obligado a entregar datos sensibles</b>, como fotografías de su rostro, huellas u otros datos biométricos, ni a responder preguntas sobre ellos. "
                  "Si se le solicita alguno, su entrega es voluntaria y requiere su autorización expresa. Pedir el documento para identificarlo en la portería no es un dato biométrico.", normal),
        Paragraph("Sus derechos", sub),
        Paragraph("Usted puede <b>conocer, actualizar, rectificar y pedir que se supriman</b> sus datos, revocar su autorización y presentar consultas o reclamos "
                  f"escribiendo a {dato(r['correo'])}. Si no queda conforme, puede acudir a la Superintendencia de Industria y Comercio (SIC).", normal),
        Paragraph("Política completa", sub),
        Paragraph(("Puede consultar la Política de Tratamiento de Información completa en: " + escape(r["politica_url"])) if r["politica_url"]
                  else "La Política de Tratamiento de Información completa está disponible para consulta en la administración del conjunto.", normal),
        Spacer(1, 18),
        Paragraph("Este aviso se informa conforme a la Ley 1581 de 2012 y al Decreto 1377 de 2013 (compilado en el Decreto 1074 de 2015). "
                  "Es un texto base: el conjunto debe validarlo con su asesor jurídico y mantenerlo visible en la portería.", pequeno),
    ]
    doc.build(partes)
    return buf.getvalue()
