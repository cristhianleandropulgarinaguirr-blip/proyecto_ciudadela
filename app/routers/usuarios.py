# app/routers/usuarios.py
import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app import arrendamientos, coeficientes, sesiones
from app.auditoria import auditar
from app.constantes import RolNombre
from app.database import get_db
from app.dependencies import get_current_user, reauth_admin, requiere_roles
from app.models import Rol, Usuario
from app.schemas.negocio import MensajeResponse
from app.schemas.usuarios import CargoUpdate, CoeficienteUpdate, CoeficientesResumen, ParqueaderoUpdate, PasswordTemporalResponse, UsuarioCreateAdmin, UsuarioResponse
from app.security import encriptar_password

router = APIRouter(prefix="/usuarios", tags=["Usuarios (Administración)"])

solo_admin = requiere_roles(RolNombre.ADMINISTRADOR)


@router.get("/me", response_model=UsuarioResponse, summary="Ver mi perfil",
            description="Devuelve los datos del usuario dueño del token. Cualquier rol.")
def mi_perfil(db: Session = Depends(get_db), usuario: Usuario = Depends(get_current_user)):
    perfil = UsuarioResponse.model_validate(usuario)
    perfil.delegaciones = arrendamientos.delegaciones(db, usuario)     # el menú del inquilino se arma con esto
    return perfil


@router.get("/", response_model=list[UsuarioResponse], summary="Listar todos los usuarios",
            description="Solo **Administrador**.")
def listar_usuarios(db: Session = Depends(get_db), _: Usuario = Depends(solo_admin)):
    return db.query(Usuario).order_by(Usuario.id).all()


@router.post("/", response_model=UsuarioResponse, status_code=status.HTTP_201_CREATED,
             summary="Crear un usuario con cualquier rol",
             description="Solo **Administrador**. Sirve para crear celadores (Guardia) u otros administradores.",
             responses={400: {"description": "El correo ya está registrado"}})
def crear_usuario(datos: UsuarioCreateAdmin, db: Session = Depends(get_db), admin: Usuario = Depends(reauth_admin)):
    if db.query(Usuario).filter(Usuario.email == datos.email).first():
        raise HTTPException(status_code=400, detail="El correo electrónico ya se encuentra registrado.")
    if datos.rol == RolNombre.INQUILINO:
        raise HTTPException(status_code=400, detail="Los inquilinos se registran desde «Inquilinos» (un contrato con su propietario); sin contrato no pueden ingresar.")
    rol = db.query(Rol).filter(Rol.nombre == datos.rol.value).first()
    if rol is None:
        raise HTTPException(status_code=500, detail="Roles sin configurar. Ejecuta: alembic upgrade head")

    nuevo = Usuario(
        nombre_completo=datos.nombre_completo,
        email=datos.email,
        password_encriptada=encriptar_password(datos.password),
        rol_id=rol.id,
        apartamento=datos.apartamento,
    )
    db.add(nuevo)
    db.flush()
    auditar(db, admin, "Creó usuario", "Usuario", nuevo.id, f"{nuevo.nombre_completo} ({datos.rol.value})")
    db.commit()
    db.refresh(nuevo)
    return nuevo


@router.patch("/{usuario_id}/parqueadero", response_model=UsuarioResponse, summary="Asignar parqueadero",
              description="Solo **Administrador**.", responses={404: {"description": "Usuario no encontrado"}})
def asignar_parqueadero(usuario_id: int, datos: ParqueaderoUpdate, db: Session = Depends(get_db),
                        admin: Usuario = Depends(solo_admin)):
    usuario = db.get(Usuario, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    auditar(db, admin, "Asignó parqueadero", "Usuario", usuario.id, f"{usuario.nombre_completo}: {datos.parqueadero_asignado}")
    usuario.parqueadero_asignado = datos.parqueadero_asignado
    db.commit()
    db.refresh(usuario)
    return usuario


@router.patch("/{usuario_id}/cargo", response_model=UsuarioResponse, summary="Registrar la cédula y el cargo en la copropiedad",
              description="Solo **Administrador** (confirma su contraseña). Guarda la cédula y, si aplica, el cargo («Consejero» o «Revisor fiscal»). "
                          "Quien tiene ese cargo —igual que el administrador y el personal— **no puede recibir poderes** de otros propietarios en una asamblea, "
                          "ni siquiera si el poder se registra escribiendo solo su cédula. `null` quita el dato.",
              responses={404: {"description": "Usuario no encontrado"}})
def asignar_cargo(usuario_id: int, datos: CargoUpdate, db: Session = Depends(get_db), admin: Usuario = Depends(reauth_admin)):
    usuario = db.get(Usuario, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    antes = f"cédula {'sí' if usuario.documento else 'no'}, cargo {usuario.cargo_ph or '—'}"
    usuario.documento, usuario.cargo_ph = datos.documento, datos.cargo_ph
    # La cédula es dato personal: la bitácora guarda QUE se cambió, no el número.
    auditar(db, admin, "Actualizó cédula y cargo", "Usuario", usuario.id, f"{usuario.nombre_completo}: {antes} → cédula {'sí' if usuario.documento else 'no'}, cargo {usuario.cargo_ph or '—'}")
    db.commit()
    db.refresh(usuario)
    return usuario


@router.get("/coeficientes/resumen", response_model=CoeficientesResumen, summary="Estado del coeficiente de copropiedad del conjunto",
            description="Solo **Administrador**. Cuántos apartamentos ya tienen coeficiente, cuáles faltan y cuánto suman (deben sumar 100). Se necesita completo para votar por coeficiente.")
def resumen_coeficientes(db: Session = Depends(get_db), _: Usuario = Depends(solo_admin)):
    r = coeficientes.resumen(db)
    return CoeficientesResumen(total=r.total, apartamentos=r.apartamentos, con_coeficiente=r.con_coeficiente, sin_coeficiente=r.sin_coeficiente, completo=r.completo)


@router.patch("/{usuario_id}/coeficiente", response_model=UsuarioResponse, summary="Asignar el coeficiente de copropiedad",
              description="Solo **Administrador**. Porcentaje del apartamento (Ley 675), de 0,0001 a 100. Solo para propietarios (rol Residente). "
                          "La suma de todos los apartamentos no puede pasar de 100. Enviar `null` lo quita.",
              responses={404: {"description": "Usuario no encontrado"}, 400: {"description": "No es residente o la suma pasaría de 100"}})
def asignar_coeficiente(usuario_id: int, datos: CoeficienteUpdate, db: Session = Depends(get_db), admin: Usuario = Depends(reauth_admin)):
    usuario = db.get(Usuario, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    if usuario.rol != RolNombre.RESIDENTE.value:
        raise HTTPException(status_code=400, detail="El coeficiente se asigna al propietario del apartamento (rol Residente).")
    if not coeficientes.norm_apto(usuario.apartamento):
        raise HTTPException(status_code=400, detail="Primero asígnale un apartamento a este residente: el coeficiente es del apartamento.")
    nuevo = None if datos.coeficiente is None else round(datos.coeficiente, coeficientes.DECIMALES)
    total = sum(v or 0 for v in coeficientes.por_apartamento(coeficientes.residentes_activos(db), sustituir=(usuario.id, nuevo)).values())
    if total > coeficientes.TOTAL_MAXIMO + coeficientes.TOLERANCIA:
        raise HTTPException(status_code=400, detail=f"Con ese valor los coeficientes sumarían {total:.4f} %: no pueden pasar de 100 %. Revisa los demás apartamentos.")
    auditar(db, admin, "Asignó coeficiente", "Usuario", usuario.id, f"{usuario.nombre_completo} ({usuario.apartamento}): {usuario.coeficiente} → {nuevo}")
    usuario.coeficiente = nuevo
    db.commit()
    db.refresh(usuario)
    return usuario


@router.patch("/{usuario_id}/activo", response_model=UsuarioResponse, summary="Activar o desactivar un usuario",
              description="Solo **Administrador**. Un usuario desactivado no puede iniciar sesión y su token deja de funcionar. "
              "Un administrador no puede desactivarse a sí mismo.",
              responses={404: {"description": "Usuario no encontrado"}, 400: {"description": "Acción no permitida"}})
def cambiar_activo(usuario_id: int, esta_activo: bool, db: Session = Depends(get_db),
                   admin: Usuario = Depends(reauth_admin)):
    usuario = db.get(Usuario, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    if usuario.id == admin.id and not esta_activo:
        raise HTTPException(status_code=400, detail="No puedes desactivar tu propia cuenta.")
    usuario.esta_activo = esta_activo
    if not esta_activo:
        sesiones.revocar_todas(db, usuario.id)
    auditar(db, admin, "Activó usuario" if esta_activo else "Desactivó usuario", "Usuario", usuario.id, usuario.nombre_completo)
    db.commit()
    db.refresh(usuario)
    return usuario


@router.post("/{usuario_id}/restablecer-password", response_model=PasswordTemporalResponse,
             summary="Restablecer la contraseña de un usuario",
             description="Solo **Administrador**. Genera una contraseña temporal que se muestra **una sola vez**; la persona deberá "
                         "cambiarla al ingresar. Úsalo cuando alguien olvide su clave. No se puede usar sobre tu propia cuenta "
                         "(para eso está `POST /auth/cambiar-password`).",
             responses={404: {"description": "Usuario no encontrado"}, 400: {"description": "Es tu propia cuenta"}})
def restablecer_password(usuario_id: int, db: Session = Depends(get_db), admin: Usuario = Depends(reauth_admin)):
    usuario = db.get(Usuario, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    if usuario.id == admin.id:
        raise HTTPException(status_code=400, detail="Para cambiar tu propia contraseña usa «Cambiar contraseña» en Configuración.")
    temporal = secrets.token_urlsafe(9)   # 12 caracteres al azar
    usuario.password_encriptada = encriptar_password(temporal)
    usuario.debe_cambiar_password = True
    sesiones.revocar_todas(db, usuario.id)       # la clave anterior ya no vale, tampoco las sesiones abiertas con ella
    auditar(db, admin, "Restableció contraseña", "Seguridad", usuario.id, usuario.nombre_completo)
    db.commit()
    return {"password_temporal": temporal, "mensaje": f"Entrégale esta clave a {usuario.nombre_completo}. Deberá cambiarla al ingresar."}


@router.delete("/{usuario_id}/2fa", response_model=MensajeResponse, summary="Quitar la verificación en dos pasos de otro administrador",
               description="Solo **Administrador** (confirma su contraseña). Sirve cuando otro administrador perdió su celular y sus códigos de recuperación. "
                           "Cierra todas las sesiones de esa cuenta; deberá activarla de nuevo. No se puede usar sobre tu propia cuenta (para eso está `POST /auth/2fa/desactivar`).",
               responses={404: {"description": "Usuario no encontrado"}, 400: {"description": "Es tu propia cuenta"}})
def quitar_dos_pasos(usuario_id: int, db: Session = Depends(get_db), admin: Usuario = Depends(reauth_admin)):
    if usuario_id == admin.id:
        raise HTTPException(status_code=400, detail="Para tu propia cuenta usa «Desactivar» en Configuración.")
    usuario = db.get(Usuario, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    usuario.totp_activo, usuario.totp_secreto, usuario.totp_ultimo_paso, usuario.codigos_recuperacion = False, None, None, None
    cerradas = sesiones.revocar_todas(db, usuario.id)
    auditar(db, admin, "Quitó la verificación en dos pasos de otra cuenta", "Seguridad", usuario.id, f"{usuario.email}; cerró {cerradas} sesión(es)")
    db.commit()
    return {"mensaje": f"Se quitó la verificación en dos pasos de {usuario.nombre_completo}. Deberá activarla de nuevo."}
