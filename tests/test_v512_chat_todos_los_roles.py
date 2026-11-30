# tests/test_v512_chat_todos_los_roles.py — v5.12 · el chat responde SIEMPRE y en TODOS los roles, con datos reales y sin depender de la IA.
# Reglas: (1) cada rol recibe SOLO sus datos (residente: los suyos; guardia: portería; administrador: el conjunto), (2) sin IA o con la IA caída igual
# responde, (3) si algo revienta por dentro la persona recibe una respuesta útil (nunca un error), (4) el inquilino respeta lo que su propietario delegó.
from datetime import datetime, timedelta

import pytest

from app import chat_consultas, config, ia
from app.models import Paquete, Reserva, Usuario, VehiculoVisitante
from tests.test_arrendamientos import ADM, ANA, CEL, MARTA, inquilino_activo
from tests.test_comunicacion import LUIS, id_de
from tests.test_delegaciones import delegar


@pytest.fixture()
def sin_ia(monkeypatch):
    monkeypatch.setattr(config, "IA_API_KEY", "")


@pytest.fixture()
def ia_caida(monkeypatch):
    monkeypatch.setattr(config, "IA_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(config, "PROVEEDOR_IA", "gemini")

    def falla(*a, **k):
        raise ia.IAError("caída del proveedor")
    monkeypatch.setattr(ia, "generar_json", falla)


def preguntar(client, auth, texto, quien):
    r = client.post("/asistente/chat", json={"mensaje": texto, "historial": []}, headers=auth(quien))
    assert r.status_code == 200, r.text
    return r.json()


def _usuario(db, email):
    return db.query(Usuario).filter(Usuario.email == email).one()


def _deuda(client, auth, email, valor):
    client.patch(f"/administracion/registrar-deuda/{id_de(client, auth, email)}?saldo_pendiente={valor}", headers=auth(ADM))


# ------------------------------------------------------------------ residente
def test_el_residente_sabe_cuanto_debe_sin_ia(client, auth, db, sin_ia):
    _deuda(client, auth, ANA, 300000)
    for texto in ["¿Cuánto debo de administración?", "cuanto devo de la administrasion", "estoy en mora?"]:
        r = preguntar(client, auth, texto, ANA)
        assert r["tabla"]["titulo"] == "Mis pagos recientes" and "$300.000" in r["respuesta"], texto
    assert "$300.000" not in str(preguntar(client, auth, "¿Cuánto debo de administración?", LUIS))      # cada quien ve SU cartera


def test_el_residente_solo_ve_sus_paquetes(client, auth, db, sin_ia):
    ana, luis, cel = _usuario(db, ANA), _usuario(db, LUIS), _usuario(db, CEL)
    db.add_all([Paquete(destinatario_id=ana.id, tipo="Paquete", remitente="Servientrega", recibido_por=cel.id),
                Paquete(destinatario_id=luis.id, tipo="Domicilio", remitente="Rappi", recibido_por=cel.id)])
    db.commit()
    r = preguntar(client, auth, "¿Tengo paquetes en portería?", ANA)
    assert r["tabla"]["total"] == 1 and r["tabla"]["filas"][0][1] == "Servientrega" and "Rappi" not in str(r)
    assert preguntar(client, auth, "tengo pakete?", ANA)["tabla"]["total"] == 1                    # mala ortografía
    assert preguntar(client, auth, "mis paquetes", LUIS)["tabla"]["total"] == 1                     # cada vecino ve solo los suyos


def test_el_residente_ve_sus_reservas_y_eventos(client, auth, db, sin_ia):
    ana = _usuario(db, ANA)
    db.add(Reserva(usuario_id=ana.id, zona_comun="Zona BBQ", fecha_reserva=datetime.now() + timedelta(days=3), estado="Pendiente"))
    db.commit()
    r = preguntar(client, auth, "¿Cuáles son mis reservas?", ANA)
    assert r["tabla"]["total"] == 1 and r["tabla"]["filas"][0][0] == "Zona BBQ"
    assert preguntar(client, auth, "¿Qué eventos hay próximamente?", ANA)["tabla"]["titulo"] == "Próximos eventos"


def test_el_residente_no_puede_ver_datos_de_la_administracion(client, auth, db, sin_ia):
    _deuda(client, auth, LUIS, 500000)
    for texto in ["¿Qué residentes están en mora?", "¿cuánto debe el apto 101?", "qué vehículos hay dentro"]:
        r = preguntar(client, auth, texto, ANA)
        assert not r.get("tabla") or r["tabla"]["titulo"] != "Residentes en mora", texto
        assert "500.000" not in str(r), texto


# ------------------------------------------------------------------ guardia
def test_la_guardia_ve_paquetes_vehiculos_y_reservas_de_hoy(client, auth, db, sin_ia):
    ana, cel = _usuario(db, ANA), _usuario(db, CEL)
    db.add_all([Paquete(destinatario_id=ana.id, tipo="Paquete", remitente="Coordinadora", recibido_por=cel.id),
                VehiculoVisitante(placa="ABC123", apartamento_destino="Torre 1 Apt 101", estado="Dentro"),
                Reserva(usuario_id=ana.id, zona_comun="Piscina", fecha_reserva=ia.ahora_bogota().replace(tzinfo=None, hour=15, minute=0, second=0, microsecond=0), estado="Aprobada")])
    db.commit()
    paq = preguntar(client, auth, "¿Cuántos paquetes hay en portería?", CEL)
    assert paq["tabla"]["total"] == 1 and "Ana" not in str(paq["tabla"]["filas"])                       # el guarda ve apartamento, no el nombre
    veh = preguntar(client, auth, "¿Qué vehículos hay dentro?", CEL)
    assert veh["tabla"]["filas"][0][0] == "ABC123" and veh["accion"]["enlace"] == "#/porteria"
    assert preguntar(client, auth, "que reservas hay hoy", CEL)["tabla"]["filas"][0][0] == "Piscina"


def test_la_guardia_no_recibe_cartera_ni_mora(client, auth, db, sin_ia):
    _deuda(client, auth, ANA, 300000)
    r = preguntar(client, auth, "¿Qué residentes están en mora?", CEL)
    assert not r.get("tabla") and "300.000" not in str(r)


# ------------------------------------------------------------------ administración
def test_el_administrador_pregunta_por_un_apartamento_y_por_el_resumen(client, auth, db, sin_ia):
    _deuda(client, auth, ANA, 300000)
    r = preguntar(client, auth, "¿cuánto debe el apto 101?", ADM)
    assert r["tabla"]["titulo"].startswith("Apartamento") and "$300.000" in r["respuesta"] and "Ana" not in r["respuesta"]
    res = preguntar(client, auth, "dame el resumen de la cartera", ADM)
    assert res["tabla"]["titulo"] == "Resumen de cartera" and "$300.000" in res["respuesta"]


# ------------------------------------------------------------------ inquilino
def test_el_inquilino_sin_delegacion_no_ve_la_cartera_y_con_delegacion_si(client, auth, db, sin_ia):
    cid, _ = inquilino_activo(client, auth, db)
    _deuda(client, auth, ANA, 300000)
    r = preguntar(client, auth, "¿Cuánto debo de administración?", MARTA)
    assert not r.get("tabla") and "300.000" not in str(r)
    assert delegar(client, auth, cid, pagar=True).status_code == 200
    r = preguntar(client, auth, "¿Cuánto debo de administración?", MARTA)
    assert r["tabla"]["titulo"] == "Mis pagos recientes" and "$300.000" in r["respuesta"] and "apartamento" in r["respuesta"].lower()


# ------------------------------------------------------------------ SIEMPRE responde
@pytest.mark.parametrize("quien", [ADM, ANA, CEL])
def test_con_la_ia_caida_todos_los_roles_reciben_respuesta(client, auth, db, ia_caida, quien):
    for texto in ["hola", "¿qué puedes hacer?", "asdf qwer zxcv", "¿Qué eventos hay próximamente?"]:
        r = preguntar(client, auth, texto, quien)
        assert len(r["respuesta"]) > 10 and "modo básico" not in r["respuesta"].lower(), (quien, texto)


def test_si_algo_revienta_por_dentro_el_chat_igual_responde(client, auth, db, sin_ia, monkeypatch):
    def revienta(*a, **k):
        raise RuntimeError("fallo inesperado")
    monkeypatch.setattr(chat_consultas, "detectar", revienta)
    for quien in (ADM, ANA, CEL):
        r = preguntar(client, auth, "hola, ¿qué puedes hacer?", quien)
        assert len(r["respuesta"]) > 10


def test_cada_rol_tiene_un_catalogo_propio():
    assert {c.id for c in chat_consultas.disponibles("Guardia")} >= {"paquetes_sin_recoger", "vehiculos_dentro", "reservas_de_hoy", "trasteos_aprobados"}
    assert "residentes_en_mora" not in {c.id for c in chat_consultas.disponibles("Guardia")}
    assert "residentes_en_mora" not in {c.id for c in chat_consultas.disponibles("Residente")}
    assert {"mi_saldo", "mis_paquetes", "mis_reservas"} <= {c.id for c in chat_consultas.disponibles("Residente")}
