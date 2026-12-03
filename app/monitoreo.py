# app/monitoreo.py — v5.13 · avisos de errores inesperados con Sentry (opcional).
# Por qué existe: hoy un error en producción solo se conoce cuando una persona lo cuenta. Con esto te llega un aviso con el archivo y la línea.
# Es seguro por diseño: si no hay SENTRY_DSN no hace nada, y si Sentry fallara o no estuviera instalado, la app sigue funcionando igual.
import logging

from app import config

log = logging.getLogger("ciudadela.monitoreo")


def iniciar(dsn: str | None = None) -> bool:
    """Enciende Sentry solo si hay un DSN. Devuelve True si quedó activo (para poder probarlo)."""
    dsn = config.SENTRY_DSN if dsn is None else dsn
    if not dsn:
        return False
    try:
        import sentry_sdk
        sentry_sdk.init(
            dsn=dsn,
            environment=config.SENTRY_ENTORNO,
            release=f"ciudadela-digital@{config.APP_VERSION}",
            send_default_pii=False,            # sin IP, correo, cookies ni cabeceras de sesión
            max_request_body_size="never",     # nunca se envía lo que la persona escribió (claves, cédulas, direcciones…)
            include_local_variables=False,     # tampoco las variables internas de cada función
            traces_sample_rate=0.0,            # solo errores: no se mide ni se envía el tráfico normal
        )
        log.info("Monitoreo de errores activo (Sentry, entorno %s).", config.SENTRY_ENTORNO)
        return True
    except Exception:                          # nunca tumbar la app por culpa del monitoreo
        log.exception("No se pudo iniciar Sentry; la app sigue sin monitoreo.")
        return False
