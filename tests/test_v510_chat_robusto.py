# tests/test_v510_chat_robusto.py — v5.10 · el chat del administrador nunca se queda en «Voy a consultarlo» y entiende mala ortografía.
# Caso real (captura de Render): la IA contestó «Voy a consultarlo.» SIN elegir una consulta, y el chat mostró esa frase sola, sin tabla.
import pytest

from app import chat_consultas, config, ia
from tests.test_comunicacion import ADM, ANA
from tests.test_v57_chat_datos import _moras, preguntar


@pytest.fixture()
def guion(monkeypatch):
    """IA simulada con tres papeles: el chat (1.ª llamada), el enrutador de respaldo y la redacción."""
    monkeypatch.setattr(config, "IA_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(config, "PROVEEDOR_IA", "gemini")
    g = {"chat": {"respuesta": "Voy a consultarlo.", "consulta": None},
         "enrutador": {"consulta": "residentes_en_mora", "parametros": None},
         "redaccion": {"respuesta": "Hay 2 residentes en mora y el saldo total es de $350.000.", "sugerencias": []},
         "llamadas": []}

    def generar(sistema, usuario, esquema=None, **_):
        g["llamadas"].append((sistema, usuario))
        if "<resultado>" in usuario:
            paso = g["redaccion"]
        elif sistema.startswith("Eres el clasificador"):
            paso = g["enrutador"]
        else:
            paso = g["chat"]
        if isinstance(paso, Exception):
            raise paso
        return paso
    monkeypatch.setattr(ia, "generar_json", generar)
    return g


def test_la_ia_promete_consultar_sin_elegir_y_el_servidor_trae_la_tabla(client, auth, db, guion):
    _moras(client, auth)
    r = preguntar(client, auth, "¿Qué residentes están en mora?")
    assert r["tabla"]["titulo"] == "Residentes en mora" and r["tabla"]["total"] == 2
    assert "Voy a consultarlo" not in r["respuesta"] and "$350.000" in r["respuesta"]


def test_mala_ortografia_y_dictado_por_voz_tambien_traen_la_tabla(client, auth, db, guion):
    _moras(client, auth)
    for texto in ["ke residentes estan en moroza", "kien debe plata", "los morozos", "residentes atrasados con el pago"]:
        r = preguntar(client, auth, texto)
        assert r["tabla"] and r["tabla"]["titulo"] == "Residentes en mora", texto


def test_si_el_servidor_no_reconoce_la_pregunta_la_ia_clasifica_en_una_segunda_llamada(client, auth, db, guion):
    _moras(client, auth)
    r = preguntar(client, auth, "dime cuanta guita nos falta recaudar este mes")      # nada del vocabulario: solo la IA puede entenderlo
    assert r["tabla"]["titulo"] == "Residentes en mora" and "Voy a consultarlo" not in r["respuesta"]
    assert any(s.startswith("Eres el clasificador") for s, _ in guion["llamadas"])


def test_si_nada_funciona_no_se_muestra_la_promesa_vacia(client, auth, db, guion):
    guion["enrutador"] = {"consulta": None, "parametros": None}
    r = preguntar(client, auth, "dime la verdad del universo")
    assert "Voy a consultarlo" not in r["respuesta"] and r["modo"] == "basico" and r.get("aviso_ia")


def test_una_consulta_invalida_de_la_ia_tambien_se_rescata(client, auth, db, guion):
    _moras(client, auth)
    guion["chat"] = {"respuesta": "Voy a consultarlo.", "consulta": "borrar_todo"}
    r = preguntar(client, auth, "¿Qué residentes están en mora?")
    assert r["tabla"]["titulo"] == "Residentes en mora"


def test_el_historial_no_reenvia_las_promesas_vacias(client, auth, db, guion):
    guion["chat"] = {"respuesta": "Claro, con gusto.", "consulta": None}
    historial = [{"rol": "usuario", "texto": "¿Qué tengo pendiente por gestionar?"}, {"rol": "asistente", "texto": "Voy a consultarlo."}]
    r = client.post("/asistente/chat", json={"mensaje": "hola, ¿qué puedes hacer?", "historial": historial}, headers=auth(ADM))
    assert r.status_code == 200
    primera = guion["llamadas"][0][1]
    assert "Voy a consultarlo" not in primera and "¿Qué tengo pendiente" in primera


def test_un_residente_nunca_recibe_las_consultas_de_la_administracion_ni_la_promesa_vacia(client, auth, db, guion):
    _moras(client, auth)
    guion["chat"] = {"respuesta": "Voy a consultarlo.", "consulta": "residentes_en_mora"}
    r = preguntar(client, auth, "¿Qué residentes están en mora?", quien=ANA)
    assert not r.get("tabla") and "300.000" not in str(r) and "Voy a consultarlo" not in r["respuesta"]


def test_correccion_ortografica_no_cambia_palabras_que_no_se_parecen():
    assert chat_consultas.corregir_ortografia("quiero ver la cartelera y la piscina") == "quiero ver la cartelera y la piscina"
    assert chat_consultas.corregir_ortografia("reserbas pendientez").startswith("reservas pendiente")
    assert chat_consultas.detectar("hola, ¿cómo estás?", "Administrador") is None
    assert chat_consultas.detectar("¿Cómo registro a un residente en mora?", "Administrador") is None
