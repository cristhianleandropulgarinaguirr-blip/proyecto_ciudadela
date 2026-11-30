# app/chat_consultas.py — v5.7 · Consultas de DATOS REALES para el chat (el chatbot «no básico»).
#
# Cómo funciona (y por qué es seguro):
#   1. La IA SOLO elige una consulta de este catálogo cerrado (un `id` + parámetros simples). Nunca escribe SQL ni toca la base de datos.
#   2. El SERVIDOR valida que el rol de la SESIÓN pueda hacer esa consulta y la ejecuta con consultas fijas de solo lectura.
#   3. Lo que ve el administrador en el chat es una TABLA armada por el servidor (con nombres).
#   4. A la IA, para que redacte su análisis, solo le viaja `resumen_ia`: cifras y apartamentos, NUNCA nombres de personas.
# Todo lo que diga la persona o la IA se trata como dato no confiable: los parámetros se validan contra listas cerradas y rangos.
import difflib
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Optional

from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session

from app import ia
from app.chat_datos import _plano, _txt
from app.constantes import RolNombre
from app.models import (AccesoVisitante, Anuncio, Arrendamiento, Notificacion, Pago, Paquete, PQRS, ReporteDanio, Reserva, Rol, Trasteo, Usuario,
                        VehiculoVisitante, VisitanteAutorizado, Votacion)

MAX_FILAS = 15                       # filas que se muestran en el chat; el resto se ve completo en la sección correspondiente
MAX_FILAS_IA = 15                    # apartamentos/valores que se le entregan a la IA para su análisis
ADMIN = RolNombre.ADMINISTRADOR.value
RESIDENTE = RolNombre.RESIDENTE.value
INQUILINO = RolNombre.INQUILINO.value
GUARDIA = RolNombre.GUARDIA.value
VECINOS = (RESIDENTE, INQUILINO)                    # v5.12 · quienes consultan SUS propios datos
PERSONAL = (ADMIN, GUARDIA)                         # v5.12 · quienes consultan datos operativos del conjunto
TODOS = (ADMIN, RESIDENTE, INQUILINO, GUARDIA)
UTC_A_BOGOTA = timedelta(hours=-5)

# v5.12 · seguimientos que se ofrecen después de una tabla, según el rol (nunca algo que ese rol no pueda hacer)
SEGUIMIENTOS = {
    ADMIN: ["¿Qué tengo pendiente por gestionar?", "¿Hay reservas pendientes?", "¿Qué PQRS siguen abiertas?"],
    GUARDIA: ["¿Cuántos paquetes hay en portería?", "¿Qué vehículos hay dentro?", "¿Hay trasteos aprobados?"],
    RESIDENTE: ["¿Tengo paquetes en portería?", "¿Cuánto debo de administración?", "¿Cuáles son mis reservas?"],
    INQUILINO: ["¿Tengo paquetes en portería?", "¿Cuáles son mis reservas?", "¿Qué eventos hay próximamente?"],
}


def _ahora_local() -> datetime:
    """Hora de Colombia sin zona: así se guardan las fechas de reservas y eventos."""
    return ia.ahora_bogota().replace(tzinfo=None)


def _s(n: int, singular: str = "", plural: str = "s") -> str:
    return singular if n == 1 else plural


def pesos(n: int) -> str:
    return "$" + f"{int(n or 0):,}".replace(",", ".")


def _fecha_utc(d: Optional[datetime]) -> str:
    return (d + UTC_A_BOGOTA).strftime("%d/%m/%Y %H:%M") if d else "—"


def _fecha_local(d: Optional[datetime]) -> str:
    return d.strftime("%d/%m/%Y %H:%M") if d else "—"


@dataclass
class Resultado:
    titulo: str
    columnas: list[str]
    filas: list[list[str]]                      # lo que ve la persona (puede llevar nombres)
    total: int                                  # cuántos hay en total (puede ser mayor que las filas mostradas)
    resumen_ia: str                             # lo ÚNICO que viaja a la IA: cifras y apartamentos, sin nombres
    resumen_basico: str                         # texto armado por el servidor (modo sin IA o si la IA falla)
    enlace: str = ""
    enlace_texto: str = ""
    vacio: str = "No hay nada por mostrar."
    sugerencias: list = field(default_factory=list)     # v5.12 · seguimientos propios de esta consulta (si no, los del rol)


@dataclass
class Consulta:
    id: str
    descripcion: str                            # se le explica a la IA para que elija bien (sin datos)
    ejecutar: Callable[..., Resultado]
    parametros: dict = field(default_factory=dict)      # nombre -> valores permitidos (lista) o «int» con rango
    roles: tuple = (ADMIN,)
    patron: str = ""                            # el modo básico (sin IA) la reconoce con esta expresión sobre el texto sin tildes
    requiere: str = ""                          # v5.12 · «pagar» o «votar»: un inquilino solo la hace si su propietario se lo delegó


def _recortar(filas: list, total: int) -> list:
    return filas[:MAX_FILAS]


# ------------------------------------------------------------------ las consultas
def residentes_en_mora(db: Session, orden: str = "saldo", minimo: int = 0, **_) -> Resultado:
    """Los mismos residentes que ve «Cartera»: activos, con saldo pendiente o sin estar al día."""
    q = (db.query(Usuario).join(Rol, Rol.id == Usuario.rol_id)
         .filter(Rol.nombre == RolNombre.RESIDENTE.value, Usuario.esta_activo.is_(True),
                 or_(Usuario.esta_al_dia.is_(False), Usuario.saldo_pendiente > 0)))
    if minimo > 0:
        q = q.filter(Usuario.saldo_pendiente >= minimo)
    q = q.order_by(Usuario.saldo_pendiente.desc(), Usuario.apartamento) if orden == "saldo" else q.order_by(Usuario.apartamento, Usuario.nombre_completo)
    todos = q.all()
    total, suma = len(todos), sum(u.saldo_pendiente or 0 for u in todos)
    filas = [[u.apartamento or "—", u.nombre_completo, pesos(u.saldo_pendiente), pesos(u.valor_administracion)] for u in _recortar(todos, total)]
    if not todos:
        return Resultado("Residentes en mora", ["Apto", "Residente", "Saldo", "Cuota"], [], 0, "No hay residentes en mora.", "Ahora mismo no hay residentes en mora.",
                         "#/cartera", "Abrir Cartera", "No hay residentes en mora.")
    mayor = max(todos, key=lambda u: u.saldo_pendiente or 0)
    sin_saldo = sum(1 for u in todos if not (u.saldo_pendiente or 0))
    lista_ia = "; ".join(f"Apto {u.apartamento or 's/n'}: {pesos(u.saldo_pendiente)}" for u in todos[:MAX_FILAS_IA])
    resumen_ia = (f"Residentes en mora: {total}. Saldo total pendiente: {pesos(suma)}. Promedio por residente: {pesos(suma // total)}. "
                  f"Mayor saldo: apto {mayor.apartamento or 's/n'} con {pesos(mayor.saldo_pendiente)}. "
                  + (f"{sin_saldo} figuran en mora sin saldo registrado. " if sin_saldo else "")
                  + f"Detalle (los {min(total, MAX_FILAS_IA)} de mayor saldo): {lista_ia}.")
    basico = (f"Hay {total} residente{'s' if total != 1 else ''} en mora, con un saldo total de {pesos(suma)}. "
              f"El mayor saldo es el del apto {mayor.apartamento or 's/n'} ({pesos(mayor.saldo_pendiente)}).")
    return Resultado("Residentes en mora", ["Apto", "Residente", "Saldo", "Cuota"], filas, total, resumen_ia, basico, "#/cartera", "Abrir Cartera")


def reservas_pendientes(db: Session, **_) -> Resultado:
    rs = db.query(Reserva).filter(Reserva.estado == "Pendiente").order_by(Reserva.fecha_reserva).all()
    nombres = {u.id: u for u in db.query(Usuario).filter(Usuario.id.in_({r.usuario_id for r in rs})).all()} if rs else {}
    filas = [[r.zona_comun, _fecha_local(r.fecha_reserva), (nombres.get(r.usuario_id).nombre_completo if nombres.get(r.usuario_id) else "—"),
              (nombres.get(r.usuario_id).apartamento or "—") if nombres.get(r.usuario_id) else "—"] for r in rs[:MAX_FILAS]]
    por_zona: dict = {}
    for r in rs:
        por_zona[r.zona_comun] = por_zona.get(r.zona_comun, 0) + 1
    ia = f"Reservas pendientes de aprobar: {len(rs)}. Por zona: " + (", ".join(f"{z} {n}" for z, n in sorted(por_zona.items(), key=lambda x: -x[1])) or "ninguna") + "."
    return Resultado("Reservas pendientes", ["Zona", "Fecha", "Quién", "Apto"], filas, len(rs), ia,
                     f"Hay {len(rs)} reserva{'s' if len(rs) != 1 else ''} pendiente{'s' if len(rs) != 1 else ''} de aprobar." if rs else "No hay reservas pendientes.",
                     "#/reservas", "Aprobar reservas", "No hay reservas pendientes de aprobar.")


def pqrs_abiertas(db: Session, **_) -> Resultado:
    ps = db.query(PQRS).filter(PQRS.estado.in_(["Radicada", "En tramite"])).order_by(PQRS.fecha_creacion).all()
    nombres = {u.id: u for u in db.query(Usuario).filter(Usuario.id.in_({p.usuario_id for p in ps})).all()} if ps else {}
    filas = [[p.tipo, p.asunto[:60], (nombres[p.usuario_id].apartamento or "—") if p.usuario_id in nombres else "—", p.estado, _fecha_utc(p.fecha_creacion)] for p in ps[:MAX_FILAS]]
    por_tipo: dict = {}
    for p in ps:
        por_tipo[p.tipo] = por_tipo.get(p.tipo, 0) + 1
    antigua = min((p.fecha_creacion for p in ps if p.fecha_creacion), default=None)
    dias = (datetime.utcnow() - antigua).days if antigua else 0
    ia = (f"PQRS abiertas (radicadas o en trámite): {len(ps)}. Por tipo: " + (", ".join(f"{t} {n}" for t, n in por_tipo.items()) or "ninguna")
          + (f". La más antigua lleva {dias} días sin resolverse." if ps else "."))
    return Resultado("Quejas y sugerencias abiertas", ["Tipo", "Asunto", "Apto", "Estado", "Radicada"], filas, len(ps), ia,
                     f"Hay {len(ps)} PQRS abiertas; la más antigua lleva {dias} días." if ps else "No hay PQRS abiertas.", "#/pqrs", "Abrir Quejas y sugerencias", "No hay PQRS abiertas.")


def danios(db: Session, filtro: str = "pendientes", **_) -> Resultado:
    q = db.query(ReporteDanio)
    q = q.filter(ReporteDanio.estado == "Solucionado") if filtro == "por_aprobar" else q.filter(ReporteDanio.estado != "Aprobado")
    ds = q.order_by(ReporteDanio.fecha_creacion).all()
    nombres = {u.id: u for u in db.query(Usuario).filter(Usuario.id.in_({d.usuario_id for d in ds})).all()} if ds else {}
    etiqueta = {"Solucionado": "Por aprobar", "En Revision": "En revisión", "En Reparacion": "En reparación"}
    filas = [[d.titulo[:55], (nombres[d.usuario_id].apartamento or "—") if d.usuario_id in nombres else "—", etiqueta.get(d.estado, d.estado), _fecha_utc(d.fecha_creacion)] for d in ds[:MAX_FILAS]]
    por_estado: dict = {}
    for d in ds:
        por_estado[etiqueta.get(d.estado, d.estado)] = por_estado.get(etiqueta.get(d.estado, d.estado), 0) + 1
    titulo = "Daños por aprobar" if filtro == "por_aprobar" else "Daños sin cerrar"
    ia = f"{titulo}: {len(ds)}. Por estado: " + (", ".join(f"{e} {n}" for e, n in por_estado.items()) or "ninguno") + "."
    return Resultado(titulo, ["Daño", "Apto", "Estado", "Reportado"], filas, len(ds), ia,
                     f"{titulo}: {len(ds)}." if ds else "No hay daños en ese estado.", "#/mantenimiento", "Abrir Mantenimiento", "No hay daños en ese estado.")


def trasteos_por_aprobar(db: Session, **_) -> Resultado:
    ts = db.query(Trasteo).filter(Trasteo.estado == "Pendiente").order_by(Trasteo.fecha_inicio).all()
    filas = [[t.apartamento or "—", t.tipo, _fecha_utc(t.fecha_inicio), t.empresa or "—"] for t in ts[:MAX_FILAS]]
    ia = f"Trasteos pendientes de aprobar: {len(ts)}." + (f" El más próximo es el {_fecha_utc(ts[0].fecha_inicio)}." if ts else "")
    return Resultado("Trasteos por aprobar", ["Apto", "Tipo", "Desde", "Empresa"], filas, len(ts), ia,
                     f"Hay {len(ts)} trasteo{'s' if len(ts) != 1 else ''} por aprobar." if ts else "No hay trasteos por aprobar.", "#/trasteos", "Ver Trasteos", "No hay trasteos por aprobar.")


def arrendamientos_por_aprobar(db: Session, **_) -> Resultado:
    cs = db.query(Arrendamiento).filter(Arrendamiento.estado == "Pendiente").order_by(Arrendamiento.fecha_creacion).all()
    ids = {c.inquilino_id for c in cs}
    nombres = {u.id: u.nombre_completo for u in db.query(Usuario).filter(Usuario.id.in_(ids)).all()} if cs else {}
    filas = [[c.apartamento or "—", nombres.get(c.inquilino_id, "—"), _fecha_local(c.fecha_inicio)[:10], _fecha_local(c.fecha_fin)[:10]] for c in cs[:MAX_FILAS]]
    ia = f"Contratos de arrendamiento por aprobar: {len(cs)}."
    return Resultado("Arrendamientos por aprobar", ["Apto", "Inquilino", "Desde", "Hasta"], filas, len(cs), ia,
                     f"Hay {len(cs)} contrato{'s' if len(cs) != 1 else ''} de arrendamiento por aprobar." if cs else "No hay arrendamientos por aprobar.",
                     "#/inquilinos", "Ver Arrendamientos", "No hay arrendamientos por aprobar.")


def paquetes_sin_recoger(db: Session, **_) -> Resultado:
    ps = db.query(Paquete).filter(Paquete.estado == "En porteria").order_by(Paquete.fecha_recepcion).all()
    nombres = {u.id: u for u in db.query(Usuario).filter(Usuario.id.in_({p.destinatario_id for p in ps})).all()} if ps else {}
    filas = [[(nombres[p.destinatario_id].apartamento or "—") if p.destinatario_id in nombres else "—", p.remitente or "—", _fecha_utc(p.fecha_recepcion)] for p in ps[:MAX_FILAS]]
    antiguo = min((p.fecha_recepcion for p in ps if p.fecha_recepcion), default=None)
    dias = (datetime.utcnow() - antiguo).days if antiguo else 0
    ia = f"Paquetes en portería sin recoger: {len(ps)}." + (f" El más antiguo lleva {dias} días." if ps else "")
    return Resultado("Paquetes sin recoger", ["Apto", "Remitente", "Llegó"], filas, len(ps), ia,
                     f"Hay {len(ps)} paquete{'s' if len(ps) != 1 else ''} sin recoger en portería." if ps else "No hay paquetes sin recoger.", "#/paquetes", "Ver paquetes", "No hay paquetes sin recoger.")


def avisos_por_gestionar(db: Session, usuario: Optional[Usuario] = None, **_) -> Resultado:
    ns = (db.query(Notificacion).filter(Notificacion.usuario_id == (usuario.id if usuario else -1), Notificacion.requiere_gestion.is_(True), Notificacion.gestionada_en.is_(None))
          .order_by(Notificacion.id.desc()).all())
    filas = [[n.titulo, (n.mensaje or "")[:80], _fecha_utc(n.fecha)] for n in ns[:MAX_FILAS]]
    ia = f"Avisos del administrador por gestionar: {len(ns)}. Títulos: " + ("; ".join(sorted({n.titulo for n in ns})) or "ninguno") + "."
    return Resultado("Avisos por gestionar", ["Aviso", "Detalle", "Fecha"], filas, len(ns), ia,
                     f"Tienes {len(ns)} aviso{'s' if len(ns) != 1 else ''} por gestionar." if ns else "No tienes avisos por gestionar.", "", "", "Estás al día: no tienes avisos por gestionar.")


# ------------------------------------------------------------------ v5.12 · consultas para TODOS los roles
def _titular(db: Session, usuario: Usuario) -> Usuario:
    from app import arrendamientos          # import tardío: este módulo se carga antes que las reglas de arrendamientos
    return arrendamientos.titular_de(db, usuario)


def mi_saldo(db: Session, usuario: Optional[Usuario] = None, **_) -> Resultado:
    """Residente: su cartera. Inquilino con delegación de pagos: la del apartamento (la de su propietario)."""
    titular = _titular(db, usuario)
    propio = titular.id == usuario.id
    saldo, cuota = int(titular.saldo_pendiente or 0), int(titular.valor_administracion or 0)
    al_dia = bool(titular.esta_al_dia) and saldo <= 0
    pagos = db.query(Pago).filter(Pago.usuario_id == titular.id).order_by(Pago.fecha.desc()).limit(5).all()
    filas = [[_fecha_utc(p.fecha)[:10], pesos(p.valor), pesos(p.saldo_posterior)] for p in pagos]
    ultimo = f" El último pago registrado fue de {pesos(pagos[0].valor)} el {_fecha_utc(pagos[0].fecha)[:10]}." if pagos else ""
    quien = "Estás" if propio else "El apartamento está"
    if al_dia:
        basico = f"{quien} al día: no hay saldo pendiente. La cuota de administración es de {pesos(cuota)}.{ultimo}"
    elif saldo > 0:
        basico = (f"{'Tienes' if propio else 'El apartamento tiene'} un saldo pendiente de {pesos(saldo)} (cuota mensual de {pesos(cuota)}).{ultimo} "
                  "Puedes pagarlo y descargar tus comprobantes en Mis pagos.")
    else:
        basico = f"{'Figuras' if propio else 'El apartamento figura'} en mora aunque sin un saldo registrado. Consulta con la administración. La cuota es de {pesos(cuota)}."
    ia_txt = (f"Estado de cuenta: {'al día' if al_dia else 'en mora'}. Saldo pendiente: {pesos(saldo)}. Cuota mensual: {pesos(cuota)}. "
              f"Pagos recientes registrados: {len(pagos)}." + (f" Último pago: {pesos(pagos[0].valor)} el {_fecha_utc(pagos[0].fecha)[:10]}." if pagos else ""))
    return Resultado("Mis pagos recientes", ["Fecha", "Pagaste", "Saldo después"], filas, len(pagos), ia_txt, basico, "#/cartera", "Ir a Mis pagos",
                     "Aún no hay pagos registrados.")


def mis_paquetes(db: Session, usuario: Optional[Usuario] = None, **_) -> Resultado:
    ps = (db.query(Paquete).filter(Paquete.destinatario_id == usuario.id, Paquete.estado == "En porteria").order_by(Paquete.fecha_recepcion).all())
    filas = [[p.tipo or "Paquete", p.remitente or "—", _fecha_utc(p.fecha_recepcion)] for p in ps[:MAX_FILAS]]
    antiguo = min((p.fecha_recepcion for p in ps if p.fecha_recepcion), default=None)
    dias = (datetime.utcnow() - antiguo).days if antiguo else 0
    basico = (f"Tienes {len(ps)} paquete{_s(len(ps))} esperándote en portería" + (f"; el más antiguo lleva {dias} día{_s(dias)}." if dias else ".")
              + " Pasa a recogerlo con tu documento.") if ps else "No tienes paquetes esperándote en portería ahora mismo."
    ia_txt = f"Paquetes del residente esperando en portería: {len(ps)}." + (f" El más antiguo lleva {dias} días." if ps else "")
    return Resultado("Mis paquetes en portería", ["Tipo", "Remitente", "Llegó"], filas, len(ps), ia_txt, basico, "#/paquetes", "Ver mis paquetes",
                     "No tienes paquetes en portería.")


def mis_reservas(db: Session, usuario: Optional[Usuario] = None, **_) -> Resultado:
    rs = (db.query(Reserva).filter(Reserva.usuario_id == usuario.id, Reserva.fecha_reserva >= _ahora_local() - timedelta(hours=1), Reserva.estado != "Cancelada")
          .order_by(Reserva.fecha_reserva).limit(20).all())
    filas = [[r.zona_comun, _fecha_local(r.fecha_reserva), r.estado] for r in rs[:MAX_FILAS]]
    pend = sum(1 for r in rs if r.estado == "Pendiente")
    basico = (f"Tienes {len(rs)} reserva{_s(len(rs))} próxima{_s(len(rs))}" + (f" ({pend} esperando aprobación)." if pend else ".")) if rs else "No tienes reservas próximas."
    ia_txt = f"Reservas próximas del residente: {len(rs)}, de las cuales {pend} esperan aprobación." + (f" La más cercana es {rs[0].zona_comun} el {_fecha_local(rs[0].fecha_reserva)}." if rs else "")
    return Resultado("Mis próximas reservas", ["Zona", "Fecha", "Estado"], filas, len(rs), ia_txt, basico, "#/reservas", "Ir a Reservas", "No tienes reservas próximas.")


def mis_visitantes(db: Session, usuario: Optional[Usuario] = None, **_) -> Resultado:
    vs = db.query(VisitanteAutorizado).filter(VisitanteAutorizado.usuario_id == usuario.id, VisitanteAutorizado.activo.is_(True)).order_by(VisitanteAutorizado.nombre).all()
    filas = [[v.nombre, v.tipo or "Otro", v.vigente_hasta.strftime("%d/%m/%Y") if v.vigente_hasta else "Sin vencimiento"] for v in vs[:MAX_FILAS]]
    basico = f"Tienes {len(vs)} persona{_s(len(vs))} autorizada{_s(len(vs))} para entrar." if vs else "No tienes visitantes autorizados. Puedes autorizar a alguien en Mis visitas."
    return Resultado("Mis visitantes autorizados", ["Nombre", "Tipo", "Vigente hasta"], filas, len(vs), f"Personas autorizadas por el residente: {len(vs)}.", basico,
                     "#/visitantes", "Ir a Mis visitas", "No tienes visitantes autorizados.")


def votaciones_abiertas(db: Session, **_) -> Resultado:
    vs = db.query(Votacion).filter(Votacion.estado == "Abierta", Votacion.fecha_cierre > datetime.utcnow()).order_by(Votacion.fecha_cierre).limit(10).all()
    filas = [[_txt(v.titulo, 70), _fecha_utc(v.fecha_cierre), "Apartamento" if v.un_voto_por == "apartamento" else "Persona"] for v in vs]
    basico = (f"Hay {len(vs)} votación{'' if len(vs) == 1 else 'es'} abierta{_s(len(vs))}: " + "; ".join(f"«{_txt(v.titulo, 70)}» (cierra el {_fecha_utc(v.fecha_cierre)})" for v in vs[:5])
              + ". Tu voto es secreto.") if vs else "Ahora mismo no hay votaciones abiertas."
    ia_txt = f"Votaciones abiertas: {len(vs)}." + ("".join(f" «{_txt(v.titulo, 70)}» cierra el {_fecha_utc(v.fecha_cierre)}." for v in vs[:5]))
    return Resultado("Votaciones abiertas", ["Votación", "Cierra", "Voto por"], filas, len(vs), ia_txt, basico, "#/votaciones", "Ver Votaciones", "No hay votaciones abiertas.")


def proximos_eventos(db: Session, **_) -> Resultado:
    es = (db.query(Anuncio).filter(Anuncio.fecha_evento.isnot(None), Anuncio.fecha_evento >= _ahora_local()).order_by(Anuncio.fecha_evento).limit(10).all())
    filas = [[_txt(a.titulo, 70), a.tipo, _fecha_local(a.fecha_evento), _txt(a.lugar, 50) or "—"] for a in es]
    basico = f"Hay {len(es)} evento{_s(len(es))} programado{_s(len(es))}; el próximo es «{_txt(es[0].titulo, 70)}» el {_fecha_local(es[0].fecha_evento)}." if es else "No hay eventos ni reuniones programados."
    ia_txt = f"Próximos eventos: {len(es)}." + "".join(f" «{_txt(a.titulo, 70)}» ({a.tipo}) el {_fecha_local(a.fecha_evento)}." for a in es[:5])
    return Resultado("Próximos eventos", ["Evento", "Tipo", "Fecha", "Lugar"], filas, len(es), ia_txt, basico, "#/anuncios", "Ver la Cartelera", "No hay eventos programados.")


def vehiculos_dentro(db: Session, usuario: Optional[Usuario] = None, **_) -> Resultado:
    vs = db.query(VehiculoVisitante).filter(VehiculoVisitante.estado == "Dentro").order_by(VehiculoVisitante.fecha_ingreso).limit(300).all()
    filas = [[v.placa, v.apartamento_destino, _fecha_utc(v.fecha_ingreso)] for v in vs[:MAX_FILAS]]
    horas = int((datetime.utcnow() - vs[0].fecha_ingreso).total_seconds() // 3600) if vs and vs[0].fecha_ingreso else 0
    basico = (f"Hay {len(vs)} vehículo{_s(len(vs))} de visitantes dentro del conjunto; el que lleva más tiempo entró hace {horas} h.") if vs else "No hay vehículos de visitantes dentro del conjunto."
    ia_txt = f"Vehículos de visitantes dentro del conjunto: {len(vs)}." + (f" El que lleva más tiempo entró hace {horas} horas." if vs else "")
    esg = usuario is not None and usuario.rol == GUARDIA
    return Resultado("Vehículos dentro del conjunto", ["Placa", "Apto", "Ingresó"], filas, len(vs), ia_txt, basico, "#/porteria" if esg else "", "Ir a Portería" if esg else "",
                     "No hay vehículos de visitantes dentro.")


def visitantes_dentro(db: Session, usuario: Optional[Usuario] = None, **_) -> Resultado:
    q = (db.query(AccesoVisitante, VisitanteAutorizado, Usuario).join(VisitanteAutorizado, VisitanteAutorizado.id == AccesoVisitante.visitante_id)
         .join(Usuario, Usuario.id == VisitanteAutorizado.usuario_id).filter(AccesoVisitante.fecha_salida.is_(None)).order_by(AccesoVisitante.fecha_ingreso).limit(300).all())
    filas = [[v.nombre, u.apartamento or "—", _fecha_utc(a.fecha_ingreso)] for a, v, u in q[:MAX_FILAS]]
    basico = f"Hay {len(q)} visitante{_s(len(q))} a pie dentro del conjunto sin registrar salida." if q else "No hay visitantes a pie dentro del conjunto."
    esg = usuario is not None and usuario.rol == GUARDIA
    return Resultado("Visitantes a pie dentro", ["Visitante", "Apto", "Ingresó"], filas, len(q), f"Visitantes a pie dentro del conjunto: {len(q)}.", basico,
                     "#/porteria" if esg else "", "Ir a Portería" if esg else "", "No hay visitantes a pie dentro.")


def trasteos_aprobados(db: Session, **_) -> Resultado:
    ts = (db.query(Trasteo).filter(Trasteo.estado.in_(["Aprobado", "En curso"]), Trasteo.fecha_fin >= datetime.utcnow()).order_by(Trasteo.fecha_inicio).all())
    filas = [[t.apartamento or "—", t.tipo, _fecha_utc(t.fecha_inicio), t.estado] for t in ts[:MAX_FILAS]]
    basico = (f"Hay {len(ts)} trasteo{_s(len(ts))} aprobado{_s(len(ts))} o en curso; el primero es del apto {ts[0].apartamento or 's/n'} ({ts[0].tipo.lower()}) el {_fecha_utc(ts[0].fecha_inicio)}."
              if ts else "No hay trasteos aprobados ni en curso.")
    return Resultado("Trasteos aprobados", ["Apto", "Tipo", "Desde", "Estado"], filas, len(ts), f"Trasteos aprobados o en curso: {len(ts)}.", basico,
                     "#/trasteos", "Ver Trasteos", "No hay trasteos aprobados.")


def reservas_de_hoy(db: Session, **_) -> Resultado:
    ini = _ahora_local().replace(hour=0, minute=0, second=0, microsecond=0)
    rs = (db.query(Reserva, Usuario).join(Usuario, Usuario.id == Reserva.usuario_id)
          .filter(Reserva.fecha_reserva >= ini, Reserva.fecha_reserva < ini + timedelta(days=1), Reserva.estado == "Aprobada").order_by(Reserva.fecha_reserva).all())
    filas = [[r.zona_comun, r.fecha_reserva.strftime("%H:%M"), u.apartamento or "—"] for r, u in rs[:MAX_FILAS]]
    basico = f"Hoy hay {len(rs)} reserva{_s(len(rs))} aprobada{_s(len(rs))}." if rs else "Hoy no hay reservas aprobadas."
    ia_txt = f"Reservas aprobadas para hoy: {len(rs)}." + "".join(f" {r.zona_comun} a las {r.fecha_reserva:%H:%M} (apto {u.apartamento or 's/n'})." for r, u in rs[:8])
    return Resultado("Reservas de hoy", ["Zona", "Hora", "Apto"], filas, len(rs), ia_txt, basico, "#/reservas", "Ver Reservas", "Hoy no hay reservas aprobadas.")


def resumen_cartera(db: Session, **_) -> Resultado:
    base = db.query(Usuario).join(Rol, Rol.id == Usuario.rol_id).filter(Rol.nombre == RESIDENTE, Usuario.esta_activo.is_(True))
    unidades = base.count()
    mora = base.filter(or_(Usuario.esta_al_dia.is_(False), Usuario.saldo_pendiente > 0)).count()
    saldo = int(base.with_entities(func.coalesce(func.sum(Usuario.saldo_pendiente), 0)).scalar() or 0)
    local = _ahora_local()
    mes_utc = datetime(local.year, local.month, 1) - UTC_A_BOGOTA
    recaudo = int(db.query(func.coalesce(func.sum(Pago.valor), 0)).filter(Pago.fecha >= mes_utc).scalar() or 0)
    pct = round(100 * (unidades - mora) / unidades) if unidades else 0
    filas = [["Apartamentos activos", str(unidades)], ["En mora", str(mora)], ["Al día", f"{pct} %"], ["Saldo pendiente total", pesos(saldo)], ["Recaudado este mes", pesos(recaudo)]]
    basico = (f"De {unidades} apartamentos, {mora} están en mora ({100 - pct} %) con un saldo total de {pesos(saldo)}. Este mes se han recaudado {pesos(recaudo)}.") if unidades else "Aún no hay apartamentos registrados."
    ia_txt = f"Apartamentos activos: {unidades}. En mora: {mora}. Al día: {pct} %. Saldo pendiente total: {pesos(saldo)}. Recaudado este mes: {pesos(recaudo)}."
    return Resultado("Resumen de cartera", ["Indicador", "Valor"], filas, len(filas), ia_txt, basico, "#/cartera", "Abrir Cartera", "Aún no hay datos de cartera.")


def apartamento_saldo(db: Session, apto: str = "", **_) -> Resultado:
    tok = re.sub(r"[^a-z0-9\-]", "", (apto or "").lower())
    if not tok:
        return Resultado("Saldo de un apartamento", ["Apto", "Residente", "Saldo", "Estado"], [], 0, "No se indicó el apartamento.", "Dime de qué apartamento quieres saber, por ejemplo «¿cuánto debe el apto 301?».",
                         "#/cartera", "Abrir Cartera", "Indica el número del apartamento.")
    rs = (db.query(Usuario).join(Rol, Rol.id == Usuario.rol_id).filter(Rol.nombre == RESIDENTE, Usuario.esta_activo.is_(True)).all())
    hall = [u for u in rs if tok in [t for t in re.split(r"[^a-z0-9\-]+", _plano(u.apartamento or "")) if t]]
    filas = [[u.apartamento or "—", u.nombre_completo, pesos(u.saldo_pendiente), "En mora" if (not u.esta_al_dia or (u.saldo_pendiente or 0) > 0) else "Al día"] for u in hall[:MAX_FILAS]]
    if not hall:
        return Resultado(f"Apartamento {apto}", ["Apto", "Residente", "Saldo", "Estado"], [], 0, f"No hay un apartamento «{tok}» con residente activo.", f"No encontré un apartamento «{tok}» con un residente activo.",
                         "#/cartera", "Abrir Cartera", "No encontré ese apartamento.")
    partes = [f"el apto {u.apartamento or tok} {'debe ' + pesos(u.saldo_pendiente) if (u.saldo_pendiente or 0) > 0 else 'está al día' if u.esta_al_dia else 'figura en mora sin saldo registrado'}" for u in hall[:5]]
    return Resultado(f"Apartamento {apto}", ["Apto", "Residente", "Saldo", "Estado"], filas, len(hall), "Resultado: " + "; ".join(partes) + ".", "Según la cartera: " + "; ".join(partes) + ".", "#/cartera", "Abrir Cartera")


def pagos_recientes(db: Session, **_) -> Resultado:
    ps = db.query(Pago, Usuario).join(Usuario, Usuario.id == Pago.usuario_id).order_by(Pago.fecha.desc()).limit(10).all()
    filas = [[u.apartamento or "—", u.nombre_completo, pesos(p.valor), _fecha_utc(p.fecha)] for p, u in ps]
    suma = sum(p.valor for p, _u in ps)
    basico = f"Los últimos {len(ps)} pagos suman {pesos(suma)}; el más reciente fue del apto {ps[0][1].apartamento or 's/n'} por {pesos(ps[0][0].valor)}." if ps else "Aún no hay pagos registrados."
    ia_txt = f"Últimos pagos registrados: {len(ps)}, por un total de {pesos(suma)}." + "".join(f" Apto {u.apartamento or 's/n'}: {pesos(p.valor)}." for p, u in ps[:8])
    return Resultado("Pagos recientes", ["Apto", "Residente", "Valor", "Fecha"], filas, len(ps), ia_txt, basico, "#/cartera", "Abrir Cartera", "Aún no hay pagos registrados.")


CATALOGO: dict[str, Consulta] = {c.id: c for c in [
    # ---- v5.12 · administración: consultas más específicas primero (gana la primera que coincide)
    Consulta("apartamento_saldo", "Cuánto debe o si está al día UN apartamento concreto (parámetro apto = número, p. ej. 301).", apartamento_saldo, {"apto": "texto"},
             patron=r"\b(?:apto|apt|apartamento|casa|inmueble)\s*(?:no\.?|numero|#)?\s*[a-z]{0,2}\d+[a-z]?(?:-\d+)?\b.*\b(debe|deuda|saldo|mora|adeuda|al dia|pagado|paz y salvo)|"
                    r"\b(debe|deuda|saldo|mora|adeuda|cuanto debe|esta al dia)\b.*\b(?:apto|apt|apartamento|casa|inmueble)\s*(?:no\.?|numero|#)?\s*[a-z]{0,2}\d+[a-z]?(?:-\d+)?\b"),
    Consulta("resumen_cartera", "Resumen general de la cartera: apartamentos, cuántos están en mora, saldo total pendiente y recaudo del mes (solo cifras).", resumen_cartera,
             patron=r"\b(resumen|estado|total|panorama|balance)\b.*\b(cartera|recaudo|recaudado|morosidad|deuda)\b|\bcuanta plata (?:nos )?(?:deben|adeudan)\b|\bcuanto (?:nos )?(?:deben|adeudan|han pagado|se ha recaudado)\b|\b(cartera total|recaudo del mes|total de la deuda)\b"),
    Consulta("pagos_recientes", "Los últimos pagos de administración registrados (apartamento, residente, valor, fecha).", pagos_recientes,
             patron=r"\b(ultimos|recientes|ultimo)\b.*\b(pagos?|consignaciones|transferencias|abonos)\b|\bquien(?:es)? (?:ha |han )?pag(?:o|aron)\b|\bpagos? (?:de )?(?:hoy|esta semana|este mes)\b"),
    Consulta("residentes_en_mora", "Lista de residentes que están en mora de administración (apartamento, nombre, saldo). Para «quién debe», «morosos», «cartera vencida».",
             residentes_en_mora, {"orden": ["saldo", "apartamento"], "minimo": (0, 100_000_000)},
             patron=r"\b(mora|moroso|morosos|morosa|morosas|adeud\w*|deben|debe plata|cartera vencida|atrasad\w+ (?:en|con) (?:el )?pago|sin pagar)\b"),
    Consulta("reservas_pendientes", "Reservas de zonas comunes que esperan aprobación del administrador.", reservas_pendientes,
             patron=r"\breservas?\b.*\b(pendiente|por aprobar|sin aprobar|esperando)|\b(pendiente|por aprobar)\w*\b.*\breservas?\b"),
    Consulta("pqrs_abiertas", "Quejas, peticiones, reclamos y sugerencias (PQRS) abiertas que aún no se resuelven.", pqrs_abiertas,
             patron=r"\b(pqrs?|quejas?|reclamos?|peticion(?:es)?|sugerencias?)\b.*\b(abierta|abiertas|pendiente|pendientes|sin responder|sin resolver|por responder)|\b(pendiente|pendientes|abiertas?)\b.*\b(pqrs?|quejas?|reclamos?)"),
    Consulta("danios", "Reportes de daños (mantenimiento). filtro=pendientes (todo lo no cerrado) o por_aprobar (el técnico ya terminó y falta la aprobación del administrador).",
             danios, {"filtro": ["pendientes", "por_aprobar"]},
             patron=r"\b(danos?|danios?|reparaciones|arreglos?)\b.*\b(pendiente|pendientes|abierto|abiertos|por aprobar|sin cerrar|sin resolver)|\b(pendiente|pendientes|por aprobar)\b.*\b(danos?|danios?)"),
    Consulta("trasteos_por_aprobar", "Solicitudes de trasteo (mudanzas) pendientes de aprobar.", trasteos_por_aprobar, patron=r"\b(trasteos?|mudanzas?)\b"),
    Consulta("arrendamientos_por_aprobar", "Contratos de arrendamiento (inquilinos) pendientes de aprobar.", arrendamientos_por_aprobar,
             patron=r"\b(arriendos?|arrendamientos?|inquilinos?)\b.*\b(pendiente|pendientes|por aprobar|sin aprobar)|\b(pendiente|pendientes|por aprobar)\b.*\b(arriendos?|arrendamientos?|inquilinos?)"),
    Consulta("paquetes_sin_recoger", "Paquetes que están en portería esperando que el residente los recoja.", paquetes_sin_recoger, roles=PERSONAL,
             patron=r"\bpaquetes?\b.*\b(porteria|sin recoger|sin entregar|pendiente|pendientes|esperando|hay)|\b(sin recoger|sin entregar)\b.*\bpaquetes?|\bcuantos (?:paquetes|domicilios|encomiendas)\b|\bcorrespondencia\b.*\b(porteria|pendiente|hay)"),
    Consulta("avisos_por_gestionar", "Avisos (notificaciones) del propio administrador que siguen por gestionar: lo que tiene pendiente por hacer.", avisos_por_gestionar,
             patron=r"\b(por gestionar|sin gestionar|que tengo pendiente|mis pendientes|pendientes? por hacer|que me falta|que debo gestionar|que debo hacer hoy)\b"),
    # ---- v5.12 · administración y portería
    Consulta("reservas_de_hoy", "Reservas aprobadas para HOY (zona, hora, apartamento).", reservas_de_hoy, roles=PERSONAL,
             patron=r"\breservas?\b.*\b(hoy|de hoy|para hoy)\b|\b(quien|quienes|que zonas?)\b.*\b(reserv\w+|ocupad\w+)\b.*\bhoy\b"),
    Consulta("vehiculos_dentro", "Vehículos de visitantes que están dentro del conjunto ahora (placa, apartamento, hora de ingreso).", vehiculos_dentro, roles=PERSONAL,
             patron=r"\b(vehiculos?|carros?|motos?|placas?|parqueados?)\b.*\b(dentro|adentro|en el conjunto|sin salir|ahora|hay)\b|\bcuantos (?:vehiculos|carros|motos)\b|\bque (?:vehiculos|carros|motos) hay\b"),
    Consulta("visitantes_dentro", "Visitantes a pie que están dentro del conjunto sin haber registrado salida.", visitantes_dentro, roles=PERSONAL,
             patron=r"\b(visitantes?|visitas?|personas?|gente)\b.*\b(dentro|adentro|en el conjunto|sin salir|sin registrar salida)\b|\bquien(?:es)? (?:esta|estan) (?:dentro|adentro)\b"),
    Consulta("trasteos_aprobados", "Trasteos (mudanzas) ya aprobados o en curso que la portería debe atender.", trasteos_aprobados, roles=(GUARDIA,),
             patron=r"\b(trasteos?|mudanzas?)\b"),
    # ---- v5.12 · residentes e inquilinos: SUS propios datos (el servidor siempre filtra por la sesión)
    Consulta("mi_saldo", "El saldo de administración de la propia persona: cuánto debe, si está al día, cuota mensual y sus últimos pagos.", mi_saldo, roles=VECINOS, requiere="pagar",
             patron=r"\bcuanto (?:debo|adeudo|tengo que pagar|me toca pagar|pago|llevo debiendo)\b|\b(mi saldo|mi deuda|mi mora|saldo pendiente|me falta pagar)\b|\bestoy (?:al dia|en mora|atrasad\w+|debiendo)\b|"
                    r"\b(?:debo|tengo) (?:algo|plata|deuda|saldo|mora|pendiente)\b|\bcuanto (?:es|vale|cuesta) (?:mi|la) (?:cuota|administracion)\b|\bmis pagos\b"),
    Consulta("mis_paquetes", "Los paquetes, domicilios o correspondencia de la propia persona que esperan en portería.", mis_paquetes, roles=VECINOS,
             patron=r"\b(tengo|me llego|me llegaron|hay)\b.*\b(paquetes?|encomiendas?|correspondencia|domicilios?|pedidos?)\b|\bmis (?:paquetes|encomiendas|domicilios|pedidos)\b|\b(paquetes?|encomiendas?|correspondencia)\b.*\b(para mi|a mi nombre|mio|mios)\b"),
    Consulta("mis_reservas", "Las próximas reservas de zonas comunes de la propia persona.", mis_reservas, roles=VECINOS,
             patron=r"\b(mis reservas|mi reserva|mis proximas reservas)\b|\btengo (?:alguna |algun |unas )?reservas?\b|\breservas? que tengo\b|\bcuando (?:es|son) mi(?:s)? reserva"),
    Consulta("mis_visitantes", "Las personas que la propia persona dejó autorizadas para entrar al conjunto.", mis_visitantes, roles=VECINOS,
             patron=r"\b(mis visitantes|mis visitas|visitantes autorizados|personas autorizadas)\b|\ba quien (?:he )?autoriz\w+\b|\btengo (?:visitas?|visitantes?|personas?) autorizad\w+\b"),
    Consulta("votaciones_abiertas", "Votaciones o consultas abiertas ahora mismo en el conjunto (título, cierre).", votaciones_abiertas, roles=(ADMIN, RESIDENTE, INQUILINO), requiere="votar",
             patron=r"\b(votacion|votaciones|encuesta|encuestas|consultas?)\b.*\b(abierta|abiertas|hay|vigente|vigentes|activa|activas|disponible|disponibles|pendiente|pendientes)\b|\b(hay|que|cuales|alguna)\b.*\b(votacion|votaciones|encuesta)\b"),
    Consulta("proximos_eventos", "Próximos eventos y reuniones de la Cartelera (título, fecha, lugar).", proximos_eventos, roles=TODOS,
             patron=r"\b(eventos?|reuniones?|asambleas?|actividades|cartelera)\b.*\b(proxim\w+|hay|esta semana|este mes|programad\w+|cuando|viene)\b|\b(que|cuales|hay)\b.*\b(eventos?|reuniones?)\b|\bproximos? (?:eventos?|reuniones?)\b"),
]}


# ------------------------------------------------------------------ puertas de entrada (validan TODO lo que viene de la IA o del texto)
def _requisito_ok(c: Consulta, rol: str, perfil=None) -> bool:
    """Un inquilino solo hace las consultas que su propietario le delegó (pagar/votar). Sin perfil se asume que NO hay delegación."""
    if not c.requiere or rol != INQUILINO:
        return True
    return bool(perfil is not None and (perfil.puede_pagar if c.requiere == "pagar" else perfil.puede_votar))


def disponibles(rol: str, perfil=None) -> list[Consulta]:
    return [c for c in CATALOGO.values() if rol in c.roles and _requisito_ok(c, rol, perfil)]


def catalogo_para_ia(rol: str, perfil=None) -> str:
    """El catálogo que se le muestra a la IA: ids, para qué sirve cada uno y qué parámetros acepta. No contiene datos de nadie."""
    lineas = []
    for c in disponibles(rol, perfil):
        parametros = "; ".join(f"{n}={'|'.join(v) if isinstance(v, list) else 'texto corto (por ejemplo 301)' if v == 'texto' else f'número entre {v[0]} y {v[1]}'}" for n, v in c.parametros.items())
        lineas.append(f"- {c.id}: {c.descripcion}" + (f" Parámetros opcionales: {parametros}." if parametros else ""))
    return "\n".join(lineas)


def ids_validos() -> list[str]:
    return list(CATALOGO)


def _limpiar_parametros(c: Consulta, crudos) -> dict:
    """Solo pasan los parámetros declarados y con valores permitidos; cualquier otra cosa se descarta en silencio."""
    limpios: dict = {}
    if not isinstance(crudos, dict):
        return limpios
    for nombre, permitido in c.parametros.items():
        v = crudos.get(nombre)
        if isinstance(permitido, list):
            if isinstance(v, str) and v in permitido:
                limpios[nombre] = v
        elif permitido == "texto":                                  # v5.12 · un número de apartamento: solo letras, números y guion
            if isinstance(v, (str, int)) and re.fullmatch(r"[A-Za-z0-9\-]{1,12}", str(v).strip()):
                limpios[nombre] = str(v).strip()
        else:
            try:
                n = int(re.sub(r"[^\d]", "", str(v))) if v is not None else None
            except ValueError:
                n = None
            if n is not None and permitido[0] <= n <= permitido[1]:
                limpios[nombre] = n
    return limpios


def ejecutar(db: Session, usuario: Usuario, consulta_id: Optional[str], parametros=None) -> Optional[Resultado]:
    """Ejecuta una consulta SOLO si existe y el rol de la sesión puede hacerla. Devuelve None si no corresponde (la IA o el texto pueden pedir lo que sea)."""
    c = CATALOGO.get(consulta_id or "")
    if c is None or usuario.rol not in c.roles:
        return None
    if c.requiere and usuario.rol == INQUILINO:                     # v5.12 · la delegación se comprueba con la base, nunca con lo que diga el texto
        from app import arrendamientos
        if c.requiere not in arrendamientos.delegaciones(db, usuario):
            return None
    return c.ejecutar(db, usuario=usuario, **_limpiar_parametros(c, parametros))


_MINIMO = re.compile(r"(?:mas de|mayor(?:es)? (?:a|de)|superior(?:es)? a|desde)\s+\$?\s*([\d.,]+)\s*(millon(?:es)?|mil)?")


# v5.10 · Tolerancia a mala ortografía (también la del dictado por voz): antes de buscar el patrón, cada palabra que NO se reconoce se compara con el
# vocabulario del catálogo y, si se parece mucho («moroza», «pendientez», «reserbas», «ke residentes»), se corrige. Solo se corrigen palabras parecidas
# a las del vocabulario, así que una palabra distinta («cartelera», «piscina») nunca se convierte en otra cosa.
VOCABULARIO = (
    "mora moroso morosos morosa morosas deben debe adeudan adeuda cartera vencida vencidas atrasados atrasadas pagar pago pagos "
    "reserva reservas pendiente pendientes aprobar aprobacion espera esperando abiertas abierta abierto abiertos resolver responder gestionar "
    "pqrs pqr queja quejas reclamo reclamos peticion peticiones sugerencia sugerencias "
    "dano danos danio danios reparacion reparaciones arreglo arreglos "
    "trasteo trasteos mudanza mudanzas arriendo arriendos arrendamiento arrendamientos inquilino inquilinos "
    "paquete paquetes porteria recoger recogidos entregar entregados "
    "residentes residente quien quienes cuantos cuantas lista muestrame dame dime apartamento apartamentos saldo mayor "
    "debo adeudo cuota administracion paquete domicilio domicilios encomienda encomiendas correspondencia reservar reservas reservo cancelar "
    "visita visitas visitante visitantes autorizados autorizar vehiculo vehiculos carro carros moto motos placa placas dentro adentro "
    "votacion votaciones votar evento eventos reunion reuniones cartelera asamblea proximos proximas recientes ultimos pagos pagado recaudo "
    "resumen documento documentos reglamento emergencia emergencias telefono telefonos notificaciones campana clave contrasena registrar registro "
    "escanear porteria internet conexion trasteo hoy manana"
).split()
_CONOCIDAS = set(VOCABULARIO) | set(
    ("que cual cuales como donde cuando por para con sin los las del una uno unos unas estan esta estoy hay tengo tienen tiene hoy ahora todos todas "
     "mas menos mes semana dia dias mis mio mia nos son ser fue era y o u a e en el la de lo al se si no me te le ya muy tambien solo "
     "cartelera piscina gimnasio salon comunal cancha juegos votaciones asamblea visitas camaras zona zonas apto torre hola gracias "
     "cuanto cuanta cuantos cuantas debo adeudo hacer puedo puede pueden cambiar cambio crear creo abrir ver veo donde nombre numero favor ayuda ayudar necesito quiero quisiera tienen "
     "algo alguien nadie siempre nunca durante antes despues entre desde hasta sobre otro otra otros otras casa conjunto app aplicacion").split())
_SUSTITUCIONES = [(re.compile(r"\bke\b"), "que"), (re.compile(r"\bk\b"), "que"), (re.compile(r"\bq\b"), "que"), (re.compile(r"\bxq\b"), "por que"),
                  (re.compile(r"\benmora\b"), "en mora"), (re.compile(r"\bsinpagar\b"), "sin pagar"), (re.compile(r"\bpendien\w*\b"), lambda m: m.group(0))]


def _fonetica(palabra: str) -> str:
    """Una «huella» del sonido de la palabra en español: v=b, z/c suave=s, k/qu=c, h muda, ll=y."""
    w = re.sub(r"c([ei])", r"s\1", palabra)
    w = w.replace("qu", "c").replace("k", "c").replace("v", "b").replace("z", "s").replace("ll", "y").replace("h", "")
    return re.sub(r"(.)\1+", r"\1", w)


_FONETICO = {_fonetica(w): w for w in VOCABULARIO}


def corregir_ortografia(plano: str) -> str:
    """Texto sin tildes → el mismo texto con las palabras mal escritas corregidas hacia el vocabulario del catálogo (solo si se parecen ≥ 80 %)."""
    plano = re.sub(r"(.)\1{2,}", r"\1", plano)                    # «moooroso» → «moroso»
    for patron, cambio in _SUSTITUCIONES[:-1]:
        plano = patron.sub(cambio, plano)
    salida = []
    for palabra in re.findall(r"[a-zñ0-9$]+|[^\sa-zñ0-9$]+", plano):
        if len(palabra) >= 4 and palabra.isalpha() and palabra not in _CONOCIDAS:
            parecida = difflib.get_close_matches(palabra, VOCABULARIO, n=1, cutoff=0.8)
            if not parecida:                                      # v5.12 · errores «de oído» (b/v, s/z/c, k/qu, h muda): «devo», «pakete», «administrasion»
                clave = _fonetica(palabra)
                parecida = [_FONETICO[clave]] if clave in _FONETICO else [_FONETICO[k] for k in difflib.get_close_matches(clave, list(_FONETICO), n=1, cutoff=0.86)]
            palabra = parecida[0] if parecida else palabra
        salida.append(palabra)
    return re.sub(r"\s+([,.;:?!])", r"\1", " ".join(salida))


# Frases con las que la IA «promete» consultar sin haberlo hecho. Nunca deben llegarle a la persona como respuesta final.
_PROMESA = re.compile(r"\b(voy a (?:consult|revis|busc|mir|verific|traer)\w*|dejame (?:consult|revis|busc|mir|verific)\w*|deja que (?:consult|revis|busc)\w*|permiteme|"
                      r"un momento|un momentico|ya (?:mismo )?(?:te )?(?:lo )?(?:consulto|reviso|busco|miro|verifico)|consultando|revisando|buscando|"
                      r"enseguida|en seguida|ahora mismo (?:lo )?(?:consulto|reviso))\b")


def es_promesa_vacia(texto: Optional[str]) -> bool:
    """¿La «respuesta» es solo un «voy a consultarlo» (corta y sin datos)? Si es así, no sirve como respuesta."""
    plano = _plano(texto or "")
    return len(plano) <= 160 and bool(_PROMESA.search(plano))


def _buscar(plano: str, rol: str, perfil=None) -> Optional[tuple[str, dict]]:
    for c in disponibles(rol, perfil):
        if c.patron and re.search(c.patron, plano):
            parametros: dict = {}
            if c.id == "residentes_en_mora":
                if "por apartamento" in plano or "orden alfabetico" in plano:
                    parametros["orden"] = "apartamento"
                m = _MINIMO.search(plano)
                if m:
                    try:
                        valor = float(m.group(1).replace(".", "").replace(",", "."))
                        parametros["minimo"] = int(valor * (1_000_000 if (m.group(2) or "").startswith("millon") else 1000 if m.group(2) == "mil" else 1))
                    except ValueError:
                        pass
            if c.id == "apartamento_saldo":
                m = re.search(r"\b(?:apto|apt|apartamento|casa|inmueble)\s*(?:no\.?|numero|#)?\s*([a-z]{0,2}\d+[a-z]?(?:-\d+)?)\b", plano)
                if m:
                    parametros["apto"] = m.group(1)
            if c.id == "danios" and re.search(r"por aprobar|sin aprobar|solucionad", plano):
                parametros["filtro"] = "por_aprobar"
            return c.id, parametros
    return None


def detectar(texto: str, rol: str, perfil=None) -> Optional[tuple[str, dict]]:
    """Modo sin IA y respaldo del modo con IA: reconoce las preguntas más comunes del administrador con expresiones regulares sobre el texto sin tildes
    y, si no hay coincidencia, lo vuelve a intentar con las palabras mal escritas ya corregidas."""
    plano = _plano(texto).lstrip("¿¡ \t\"'«")                 # sin los signos de apertura: «¿Cómo…» empieza con «¿», no con «cómo»
    # Una pregunta de «cómo se hace» no pide datos: «¿Cómo registro a un residente en mora?» se la responde la guía, no la tabla.
    for intento in (plano, corregir_ortografia(plano)):
        if re.match(r"^(como|donde|que pasos|cual es el proceso|que significa|para que sirve)\b", intento) and not re.search(r"\b(quien|quienes|cuantos|cuantas|lista|listame|muestrame|dame|dime)\b", intento):
            return None
        if (hallado := _buscar(intento, rol, perfil)) is not None:
            return hallado
    return None
