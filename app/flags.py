# app/flags.py
# Interruptores de módulos (v5.11). Un módulo apagado no se ve en el menú y su API responde 404, como si no existiera.
from fastapi import HTTPException

from app import config


def modulos() -> dict[str, bool]:
    """Estado de cada módulo, tal como lo lee el navegador (marca.modulos)."""
    return {"asambleas": config.MODULO_ASAMBLEAS, "votaciones": config.MODULO_VOTACIONES, "comercio": config.MODULO_COMERCIO,
            "chat": config.MODULO_CHAT, "voz": config.MODULO_VOZ, "idioma": config.MODULO_IDIOMA}


def exige_modulo(nombre: str):
    """Dependencia para `include_router(..., dependencies=[Depends(exige_modulo("comercio"))])`. Se lee en cada petición, así que el cambio de variable aplica al reiniciar."""
    def _comprobar() -> None:
        if not modulos().get(nombre, True):
            raise HTTPException(status_code=404, detail="Este módulo no está activo en este conjunto.")
    return _comprobar
