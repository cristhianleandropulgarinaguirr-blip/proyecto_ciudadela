# tests/test_v513_monitoreo_y_ci.py — Versión 5.13: monitoreo de errores (Sentry) y guardianes de la CI.
import sys
import types
from pathlib import Path

from app import config, monitoreo

RAIZ = Path(__file__).resolve().parent.parent


def test_sin_dsn_no_se_enciende_nada():
    assert monitoreo.iniciar("") is False


def test_con_dsn_se_enciende_y_sin_datos_personales(monkeypatch):
    recibido = {}
    falso = types.SimpleNamespace(init=lambda **kw: recibido.update(kw))
    monkeypatch.setitem(sys.modules, "sentry_sdk", falso)
    assert monitoreo.iniciar("https://clave@o1.ingest.sentry.io/1") is True
    assert recibido["send_default_pii"] is False            # sin IP, correo ni cookies
    assert recibido["max_request_body_size"] == "never"     # nunca lo que la persona escribió
    assert recibido["include_local_variables"] is False
    assert recibido["traces_sample_rate"] == 0.0            # solo errores
    assert recibido["release"].endswith(config.APP_VERSION)


def test_si_sentry_falla_la_app_sigue(monkeypatch):
    def explota(**kw):
        raise RuntimeError("Sentry caído")
    monkeypatch.setitem(sys.modules, "sentry_sdk", types.SimpleNamespace(init=explota))
    assert monitoreo.iniciar("https://clave@o1.ingest.sentry.io/1") is False


def test_la_version_de_la_api_es_la_de_config():
    from app.main import app
    assert app.version == config.APP_VERSION


def test_toda_prueba_js_esta_en_la_ci():
    """Si añades tests/js/algo.test.mjs y olvidas ponerlo en la CI, esta prueba falla (así no vuelve a pasar con i18n y voz)."""
    ci = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    faltan = [f.name for f in sorted((RAIZ / "tests" / "js").glob("*.test.mjs")) if f.name not in ci]
    assert not faltan, f"Estas pruebas de JavaScript no corren en la CI: {faltan}"


def test_el_dsn_no_esta_escrito_en_los_archivos_del_repositorio():
    for nombre in ("render.yaml", ".env.example"):
        texto = (RAIZ / nombre).read_text(encoding="utf-8")
        assert "ingest.sentry.io" not in texto.replace("# SENTRY_DSN=https://xxxxxxxx@oXXXX.ingest.sentry.io/XXXXXXX", ""), nombre
