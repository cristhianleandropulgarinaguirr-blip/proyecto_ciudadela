# app/routers/legal.py
# Lo legal que la app debe poder mostrar: el aviso de privacidad de la portería y qué datos del responsable faltan por configurar.
from fastapi import APIRouter, Depends, Response

from app import legal
from app.constantes import RolNombre
from app.dependencies import requiere_roles
from app.models import Usuario

router = APIRouter(prefix="/legal", tags=["Legal (datos personales)"])


@router.get("/aviso-privacidad.pdf", summary="Aviso de privacidad de la portería (PDF para imprimir)",
            description="**Administrador** o **Guardia**. Documento para pegar visible en la portería: dice quién es el responsable de los datos, qué se pide al visitante, "
                        "que los datos sensibles son opcionales y cómo ejercer sus derechos (Ley 1581 de 2012). Toma los datos de las variables `CONJUNTO_*`.",
            response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def aviso_privacidad(_: Usuario = Depends(requiere_roles(RolNombre.ADMINISTRADOR, RolNombre.GUARDIA))):
    return Response(content=legal.aviso_privacidad_pdf(), media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="aviso-privacidad-porteria.pdf"'})


@router.get("/estado", summary="¿Están configurados los datos del responsable?",
            description="Solo **Administrador**. Lista lo que falta configurar (razón social, NIT, dirección, correo) para que la política de datos y el aviso de la portería estén completos.")
def estado(_: Usuario = Depends(requiere_roles(RolNombre.ADMINISTRADOR))):
    faltan = legal.faltantes()
    return {"completo": not faltan, "faltan": faltan}
