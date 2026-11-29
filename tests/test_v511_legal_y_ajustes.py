# tests/test_v511_legal_y_ajustes.py — Versión 5.11: lo que salió de la auditoría técnica y legal.
# Cubre: quórum exacto al 50 %, pluralidad en segunda convocatoria, poderes (Consejo, revisor fiscal, cédula), aviso de segunda convocatoria,
# datos del responsable y aviso de privacidad (Ley 1581), trasteos con deuda, interruptores de módulos y la migración 0028.
import os
import sqlite3
import tempfile
from datetime import timedelta

from alembic import command
from alembic.config import Config

from app import config, marca
from app.models import Asamblea, Auditoria, ahora_utc
from tests.test_arrendamientos import ADM, ANA, CEL
from tests.test_delegaciones import id_de
from tests.test_v36_paz_kpis import poner_saldo
from tests.test_v38_trasteos import pedir
from tests.test_v46_asambleas import (ADMIN, LUIS, RAIZ, acercar, acreditar, base, crear, lista_para_sesion, quorum, subir_poder)


def poner_cargo(client, auth, db, email, documento=None, cargo=None):
    return client.patch(f"/usuarios/{id_de(db, email)}/cargo", json={"documento": documento, "cargo_ph": cargo}, headers=auth(ADMIN))


# ================================================================ quórum exactamente al 50 %
def test_con_exactamente_50_no_hay_quorum_y_el_mensaje_lo_explica(client, auth, db):
    ids = base(client, auth, db, ana=25.0, luis=25.0, manual=50.0)
    aid = lista_para_sesion(client, auth, db)
    acreditar(client, auth, aid, ids["Torre 1 Apt 101"])
    acreditar(client, auth, aid, ids["Torre 2 Apt 202"])
    q = quorum(client, auth, aid)
    assert q["porcentaje"] == 50.0 and q["hay_quorum"] is False
    assert q["faltan_para_quorum"] > 0                                      # antes decía «faltan 0 %»
    assert "exactamente 50 %" in q["mensaje_quorum"]
    acreditar(client, auth, aid, ids["Torre 3 Apt 303"], nombre="Marta")     # 100 %
    q = quorum(client, auth, aid)
    assert q["hay_quorum"] is True and q["faltan_para_quorum"] == 0.0


# ================================================================ segunda convocatoria: propietarios distintos
def test_en_segunda_convocatoria_un_mismo_dueno_con_dos_apartamentos_no_es_pluralidad(client, auth, db):
    ids = base(client, auth, db, ana=20.0, luis=20.0, manual=60.0)
    for email in (ANA, LUIS):                                               # la misma persona figura como titular de los dos apartamentos
        r = poner_cargo(client, auth, db, email, documento="1.032.456.789")
        assert r.status_code == 200 and r.json()["documento"] == "1032456789"
    aid = lista_para_sesion(client, auth, db)
    acreditar(client, auth, aid, ids["Torre 1 Apt 101"])
    acreditar(client, auth, aid, ids["Torre 2 Apt 202"])
    acercar(db, aid, minutos=-5)
    assert client.post(f"/asambleas/{aid}/sin-quorum", headers=auth(ADMIN)).status_code == 200
    f = db.query(Asamblea).filter(Asamblea.id == aid).one()
    f.fecha_segunda = ahora_utc()
    db.commit()
    acreditar(client, auth, aid, ids["Torre 1 Apt 101"])
    acreditar(client, auth, aid, ids["Torre 2 Apt 202"])
    q = quorum(client, auth, aid)
    assert q["unidades_presentes"] == 2 and q["propietarios_presentes"] == 1
    r = client.post(f"/asambleas/{aid}/instalar", headers=auth(ADMIN))
    assert r.status_code == 409 and "propietarios distintos" in r.json()["detail"]
    acreditar(client, auth, aid, ids["Torre 3 Apt 303"], nombre="Marta")     # un tercer propietario distinto: ahora sí hay pluralidad
    assert client.post(f"/asambleas/{aid}/instalar", headers=auth(ADMIN)).status_code == 200


def test_sin_cedulas_cada_cuenta_cuenta_como_un_propietario(client, auth, db):
    ids = base(client, auth, db, ana=20.0, luis=20.0, manual=60.0)
    aid = lista_para_sesion(client, auth, db)
    acreditar(client, auth, aid, ids["Torre 1 Apt 101"])
    acreditar(client, auth, aid, ids["Torre 2 Apt 202"])
    assert quorum(client, auth, aid)["propietarios_presentes"] == 2


# ================================================================ poderes
def test_el_consejo_y_el_revisor_fiscal_no_reciben_poderes_ni_por_cedula(client, auth, db, monkeypatch):
    base(client, auth, db)
    aid = lista_para_sesion(client, auth, db)
    assert poner_cargo(client, auth, db, LUIS, documento="99.887.766", cargo="Consejero").status_code == 200
    r = subir_poder(client, auth, aid, doc="99.887.766")                    # se intenta evadir escribiendo solo nombre y cédula
    assert r.status_code == 400 and "Consejero" in r.json()["detail"]
    poner_cargo(client, auth, db, "celador@conjunto.com", documento="55.443.322")   # personal: sin cargo, pero es Guardia
    r = subir_poder(client, auth, aid, doc="55443322")
    assert r.status_code == 400 and "personal" in r.json()["detail"]
    monkeypatch.setattr(config, "ASAMBLEA_BLOQUEA_PODER_CONSEJO", False)     # si el abogado lo indica, se puede apagar
    pid = subir_poder(client, auth, aid, doc="99.887.766").json()["id"]
    monkeypatch.setattr(config, "ASAMBLEA_BLOQUEA_PODER_CONSEJO", True)
    r = client.post(f"/asambleas/{aid}/poderes/{pid}/aprobar", json={}, headers=auth(ADMIN))
    assert r.status_code == 400 and "Consejero" in r.json()["detail"]        # y al aprobar se vuelve a comprobar


def test_un_apoderado_normal_sigue_pudiendo_recibir_poderes(client, auth, db):
    base(client, auth, db)
    aid = lista_para_sesion(client, auth, db)
    poner_cargo(client, auth, db, LUIS, documento="99887766")                # tiene cédula registrada pero ningún cargo
    assert subir_poder(client, auth, aid, doc="99.887.766").status_code == 201


def test_cedula_y_cargo_solo_los_registra_el_administrador_y_se_validan(client, auth, db):
    r = client.patch(f"/usuarios/{id_de(db, LUIS)}/cargo", json={"cargo_ph": "Presidente"}, headers=auth(ADMIN))
    assert r.status_code == 422
    r = client.patch(f"/usuarios/{id_de(db, LUIS)}/cargo", json={"documento": "12"}, headers=auth(ADMIN))
    assert r.status_code == 422
    assert client.patch(f"/usuarios/{id_de(db, LUIS)}/cargo", json={"cargo_ph": "Consejero"}, headers=auth(ANA)).status_code == 403
    assert poner_cargo(client, auth, db, LUIS, documento="123456789", cargo="Revisor fiscal").json()["cargo_ph"] == "Revisor fiscal"
    assert poner_cargo(client, auth, db, LUIS).json()["documento"] is None                # null quita los datos
    d = db.query(Auditoria).filter(Auditoria.accion == "Actualizó cédula y cargo").first().detalle
    assert "123456789" not in d                                                           # la bitácora no guarda el número de cédula


# ================================================================ aviso de la segunda convocatoria
def test_aviso_si_la_segunda_convocatoria_escrita_a_mano_no_es_la_legal(client, auth, db):
    a = crear(client, auth)
    assert client.get(f"/asambleas/{a['id']}", headers=auth(ADMIN)).json()["aviso_segunda"] is None      # la sugerida por el sistema es la legal
    fila = db.query(Asamblea).filter(Asamblea.id == a["id"]).one()
    fila.fecha_segunda = fila.fecha_sesion + timedelta(days=1)
    db.commit()
    aviso = client.get(f"/asambleas/{a['id']}", headers=auth(ADMIN)).json()["aviso_segunda"]
    assert aviso and "tercer día hábil" in aviso
    assert client.get(f"/asambleas/{a['id']}", headers=auth(ADMIN)).status_code == 200


# ================================================================ datos personales (Ley 1581)
def test_estado_del_responsable_y_aviso_de_privacidad(client, auth, monkeypatch):
    estado = client.get("/legal/estado", headers=auth(ADMIN)).json()
    assert estado["completo"] is False and "NIT" in estado["faltan"]
    for clave, valor in {"CONJUNTO_RAZON_SOCIAL": "Conjunto Prueba P.H.", "CONJUNTO_NIT": "901.234.567-8", "CONJUNTO_DIRECCION": "Calle 1 # 2-3", "CONJUNTO_CORREO_DATOS": "datos@prueba.co"}.items():
        monkeypatch.setattr(config, clave, valor)
    assert client.get("/legal/estado", headers=auth(ADMIN)).json() == {"completo": True, "faltan": []}
    r = client.get("/legal/aviso-privacidad.pdf", headers=auth(CEL))                       # el guardia lo imprime
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and r.headers["content-type"] == "application/pdf"
    assert client.get("/legal/aviso-privacidad.pdf", headers=auth(ADMIN)).status_code == 200
    assert client.get("/legal/aviso-privacidad.pdf", headers=auth(ANA)).status_code == 403
    assert client.get("/legal/estado", headers=auth(CEL)).status_code == 403
    assert client.get("/legal/aviso-privacidad.pdf").status_code == 401


def test_el_aviso_sin_datos_configurados_se_genera_igual_y_marca_lo_pendiente(client, auth):
    assert client.get("/legal/aviso-privacidad.pdf", headers=auth(ADMIN)).content[:4] == b"%PDF"


def test_la_marca_publica_lleva_los_datos_del_responsable_y_los_modulos(monkeypatch):
    monkeypatch.setattr(config, "CONJUNTO_NIT", "901.234.567-8")
    datos = marca.datos_publicos()
    assert datos["responsable"]["nit"] == "901.234.567-8" and set(datos["responsable"]) >= {"razon_social", "direccion", "correo", "politica_url"}
    assert datos["modulos"] == {"asambleas": True, "votaciones": True, "comercio": True, "chat": True, "voz": True, "idioma": True}


# ================================================================ trasteos con deuda (v5.11)
def test_una_salida_con_deuda_se_puede_pedir_y_se_aprueba_dejando_constancia(client, auth, db, monkeypatch):
    monkeypatch.setattr(config, "TRASTEO_BLOQUEA_POR_MORA", False)
    poner_saldo(db, ANA, 250000)
    r = pedir(client, auth, desde=0.5, hasta=4)
    assert r.status_code == 201 and r.json()["con_deuda"] is True and r.json()["paz_salvo_folio"] is None
    tid = r.json()["id"]
    r = client.post(f"/trasteos/{tid}/aprobar", headers=auth(ADM))                          # sin reconocer la deuda no se aprueba
    assert r.status_code == 409 and "saldo pendiente" in r.json()["detail"]
    assert client.post(f"/trasteos/{tid}/aprobar", json={"reconocer_deuda": True}, headers=auth(ADM)).status_code == 200
    detalle = db.query(Auditoria).filter(Auditoria.accion == "Aprobó un trasteo").one().detalle
    assert "SALDO PENDIENTE" in detalle and "250.000" in detalle and "sin retener bienes" in detalle
    v = client.get("/trasteos", headers=auth(CEL)).json()[0]
    assert v["con_deuda"] is True and v["puede_iniciar"] is True                              # la portería NO retiene los muebles
    assert client.post(f"/trasteos/{tid}/iniciar", headers=auth(CEL)).status_code == 200


def test_una_salida_al_dia_sigue_generando_su_paz_y_salvo_en_el_modo_normal(client, auth, db, monkeypatch):
    monkeypatch.setattr(config, "TRASTEO_BLOQUEA_POR_MORA", False)
    r = pedir(client, auth)
    assert r.status_code == 201 and r.json()["con_deuda"] is False and r.json()["paz_salvo_folio"].startswith("PS-")


def test_con_la_regla_estricta_la_deuda_sigue_bloqueando(client, auth, db, monkeypatch):
    monkeypatch.setattr(config, "TRASTEO_BLOQUEA_POR_MORA", True)
    poner_saldo(db, ANA, 250000)
    assert pedir(client, auth).status_code == 400


# ================================================================ interruptores de módulos
def test_un_modulo_apagado_responde_404_y_los_demas_siguen(client, auth, monkeypatch):
    assert client.get("/comercio/planes", headers=auth(ANA)).status_code == 200
    assert client.get("/asambleas/", headers=auth(ADMIN)).status_code == 200
    monkeypatch.setattr(config, "MODULO_COMERCIO", False)
    monkeypatch.setattr(config, "MODULO_ASAMBLEAS", False)
    assert client.get("/comercio/planes", headers=auth(ANA)).status_code == 404
    assert client.get("/asambleas/", headers=auth(ADMIN)).status_code == 404
    assert client.get("/unidades/", headers=auth(ADMIN)).status_code == 404
    assert client.get("/votaciones/", headers=auth(ADMIN)).status_code == 200                # otro módulo: sigue encendido
    assert marca.datos_publicos()["modulos"]["comercio"] is False and marca.datos_publicos()["modulos"]["votaciones"] is True


def test_el_chat_apagado_responde_404(client, auth, monkeypatch):
    monkeypatch.setattr(config, "MODULO_CHAT", False)
    assert client.get("/asistente/estado", headers=auth(ANA)).status_code == 404


# ================================================================ migración 0028
def _cfg(url: str) -> Config:
    cfg = Config(os.path.join(RAIZ, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(RAIZ, "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_migracion_0028_solo_agrega_cedula_y_cargo_y_se_puede_devolver():
    ruta = os.path.join(tempfile.mkdtemp(), "nueva.db")
    cfg = _cfg(f"sqlite:///{ruta}")
    command.upgrade(cfg, "0027")
    con = sqlite3.connect(ruta)
    antes = [c[1] for c in con.execute("PRAGMA table_info(usuarios)")]
    rol_id = con.execute("SELECT id FROM roles WHERE nombre = 'Residente'").fetchone()[0]
    con.execute("INSERT INTO usuarios (nombre_completo, email, password_encriptada, rol_id, esta_activo, esta_al_dia) VALUES ('Ana', 'ana@x.com', 'x', ?, 1, 1)", (rol_id,))
    con.commit(); con.close()
    command.upgrade(cfg, "0028")
    command.upgrade(cfg, "0028")                                  # correrla de nuevo no rompe nada
    con = sqlite3.connect(ruta)
    despues = [c[1] for c in con.execute("PRAGMA table_info(usuarios)")]
    assert despues[:len(antes)] == antes and set(despues) - set(antes) == {"documento", "cargo_ph"}
    assert con.execute("SELECT nombre_completo, documento, cargo_ph FROM usuarios").fetchone() == ("Ana", None, None)
    assert "ix_usuarios_documento" in {i[1] for i in con.execute("PRAGMA index_list(usuarios)")}
    con.close()
    command.downgrade(cfg, "0027")
    con = sqlite3.connect(ruta)
    assert [c[1] for c in con.execute("PRAGMA table_info(usuarios)")] == antes
    assert con.execute("SELECT nombre_completo FROM usuarios").fetchone() == ("Ana",)
    con.close()
