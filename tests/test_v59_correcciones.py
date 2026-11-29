# tests/test_v59_correcciones.py — v5.9 · IA con respaldo y motivo visible, «pqr» sin s, campana, idioma en Ajustes y Daños.
import json
import pathlib

import httpx
import pytest

from app import chat_consultas, config, ia
from tests.test_comunicacion import ADM

FRONT = pathlib.Path(__file__).resolve().parent.parent / "frontend"
OK = {"candidates": [{"content": {"parts": [{"text": json.dumps({"ok": True})}]}}]}


@pytest.fixture()
def gemini(monkeypatch):
    monkeypatch.setattr(config, "IA_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(config, "PROVEEDOR_IA", "gemini")
    monkeypatch.setattr(config, "IA_MODELO", "modelo-que-no-existe")
    monkeypatch.setattr(config, "IA_MODELOS_RESPALDO", ["modelo-bueno"])


def _cliente(manejador):
    return httpx.Client(transport=httpx.MockTransport(manejador))


def test_si_el_modelo_no_existe_se_usa_el_de_respaldo(gemini):
    vistos = []

    def manejador(req):
        vistos.append(req.url.path)
        return httpx.Response(404, json={"error": {"status": "NOT_FOUND"}}) if "modelo-que-no-existe" in req.url.path else httpx.Response(200, json=OK)

    assert ia.generar_json("s", "u", cliente=_cliente(manejador)) == {"ok": True}
    assert len(vistos) == 2 and "modelo-bueno" in vistos[1]


def test_si_el_esquema_es_rechazado_se_reintenta_sin_esquema(gemini, monkeypatch):
    monkeypatch.setattr(config, "IA_MODELOS_RESPALDO", [])
    cuerpos = []

    def manejador(req):
        c = json.loads(req.content)
        cuerpos.append("responseSchema" in c["generationConfig"])
        return httpx.Response(400, json={}) if "responseSchema" in c["generationConfig"] else httpx.Response(200, json=OK)

    assert ia.generar_json("s", "u", {"type": "OBJECT"}, cliente=_cliente(manejador)) == {"ok": True}
    assert cuerpos == [True, False]


def test_si_todos_los_modelos_fallan_se_avisa_el_motivo(gemini):
    with pytest.raises(ia.IAError) as e:
        ia.generar_json("s", "u", cliente=_cliente(lambda req: httpx.Response(429, json={})))
    assert "límite de uso" in e.value.mensaje


def test_el_chat_dice_por_que_no_uso_la_ia(client, auth, gemini, monkeypatch):
    def cae(*a, **k):
        raise ia.IAError("El asistente alcanzó su límite de uso por ahora.", 503)
    monkeypatch.setattr(ia, "generar_json", cae)
    r = client.post("/asistente/chat", json={"mensaje": "hola, ¿cómo estás?", "historial": []}, headers=auth(ADM)).json()
    assert r["modo"] == "basico" and "límite de uso" in r["aviso_ia"]


def test_pqr_sin_s_tambien_se_reconoce():
    assert chat_consultas.detectar("Cuántas pqr están sin resolver", "Administrador")[0] == "pqrs_abiertas"


def test_la_campana_define_abrirLista_despues_de_detenerCampana():
    js = (FRONT / "js/campana.js").read_text(encoding="utf8")
    cuerpo = js[js.index("export function crearCampana"):]
    assert cuerpo.index("detenerCampana();") < cuerpo.index("abrirLista = async")
    assert cuerpo.count("detenerCampana();") == 1


def test_el_idioma_esta_en_ajustes_y_ya_no_en_la_barra_superior():
    assert "botonIdioma(h), botonTema()" not in (FRONT / "js/app.js").read_text(encoding="utf8")
    assert "selectorIdioma()" in (FRONT / "js/vistas/configuracion.js").read_text(encoding="utf8")


def test_ui_ignora_null_en_replaceChildren_para_que_no_salga_el_texto_null():
    js = (FRONT / "js/ui.js").read_text(encoding="utf8")
    assert '["replaceChildren", "append", "prepend"]' in js and "x !== null" in js


def test_las_zonas_de_reserva_se_adaptan_al_ancho():
    css = (FRONT / "estilos.css").read_text(encoding="utf8")
    assert ".zonas { display: grid; grid-template-columns: repeat(auto-fill, minmax(8.5rem, 1fr))" in css


def test_calendario_y_chat_siguen_el_idioma():
    cal = (FRONT / "js/vistas/calendario.js").read_text(encoding="utf8")
    assert "toLocaleDateString(locale(), { month: \"long\" })" in cal and "MESES[" not in cal
    chat = (FRONT / "js/chat.js").read_text(encoding="utf8")
    assert "esIngles()" in chat and "TEMAS_EN" in chat


def test_traducciones_nuevas_y_sin_claves_duplicadas():
    import re
    en = (FRONT / "js/i18n-en.js").read_text(encoding="utf8")
    for pat in ("Hola, (.+)", "Propietario: (.+)", "Paso (\\d+) de (\\d+):", "Cerró (.+)", "Contrato del (.+) al (.+)"):
        assert pat in en
    assert len(re.findall(r'"Idioma":', en)) == 1
    ui = (FRONT / "js/ui.js").read_text(encoding="utf8")
    assert len(re.findall(r'\bPendiente:', ui)) == 1


def test_lista_de_arrendamientos_apila_sus_lineas():
    assert "cuerpo apilado" in (FRONT / "js/vistas/inquilinos.js").read_text(encoding="utf8")
    assert ".item .cuerpo.apilado > span { display: block; }" in (FRONT / "estilos.css").read_text(encoding="utf8")
