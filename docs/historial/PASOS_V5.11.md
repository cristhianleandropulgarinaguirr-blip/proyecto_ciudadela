# Versión 5.11 · Lo legal y lo operativo que salió de la auditoría

**Hay UNA migración nueva: la `0028`.** Solo agrega dos columnas vacías a `usuarios` (`documento` y `cargo_ph`) y un índice. No borra ni cambia nada existente y se puede devolver (`alembic downgrade 0027`). Es el zip completo (incluye todo lo de la v5.10).

> Esta versión sale de la auditoría que hiciste con Gemini. Primero verifiqué cada afirmación contra tu código y contra fuentes; lo que era cierto se corrigió, lo que ya estaba resuelto o era dudoso **no se tocó** (ver sección 3).
> **No soy abogado.** Los textos legales de la app son una base seria, pero antes de operar con un conjunto real debe revisarlos un asesor de propiedad horizontal (ver sección 6).

## 1. Resumen en una tabla

| # | Qué cambió | Dónde (archivos) | Por qué | Migración |
|---|---|---|---|---|
| 1 | Con **exactamente 50 %** de quórum ya no dice «Faltan 0 %»: explica que se necesita *más* de la mitad | `app/asambleas.py`, `frontend/js/vistas/asambleas.js` | Era contradictorio: «No hay quórum» y «faltan 0 %» | No |
| 2 | La segunda convocatoria cuenta **propietarios distintos**, no unidades | `app/asambleas.py` (`propietarios_distintos`), `app/asamblea_votos.py`, `app/routers/asambleas.py` (`instalar`) | La ley pide «número plural de propietarios»: un dueño con 3 apartamentos no es pluralidad | Sí (0028) |
| 3 | Aviso si la **fecha de 2.ª convocatoria escrita a mano** no es la legal (tercer día hábil, 8 p. m.) | `app/routers/asambleas.py` (`_aviso_segunda`), `app/schemas/asambleas.py`, `asambleas.js` | Una fecha mal puesta vicia la segunda convocatoria | No |
| 4 | **Poderes**: no los reciben el administrador, el personal, el **Consejo** ni el **revisor fiscal**, y se cruza por **cuenta y por cédula** | `app/asambleas.py` (`impedimento_apoderado`), `app/routers/asambleas.py`, `app/routers/usuarios.py`, `app/schemas/usuarios.py`, `residentes.js` | Antes se evadía escribiendo solo nombre y cédula; el Consejo no estaba bloqueado | Sí (0028) |
| 5 | **Datos del Responsable** (razón social, NIT, dirección, correo, enlace a la política) en la política que ve cada usuario | `app/config.py`, `app/legal.py`, `app/marca.py`, `frontend/js/vistas/politica.js`, `marca.js` | La Ley 1581 exige identificar al Responsable y dar acceso a la política completa; los datos sensibles son opcionales | No |
| 6 | **Aviso de privacidad de la portería** en PDF para imprimir + botón en Portería y Configuración | `app/routers/legal.py`, `app/legal.py`, `frontend/js/vistas/legal.js`, `porteria.js`, `configuracion.js` | El visitante debe ver el aviso *antes* de que el guarda le pida datos | No |
| 7 | **Trasteos con deuda**: la mora ya no bloquea; advierte y deja constancia (configurable) | `app/routers/trasteos.py`, `app/schemas/trasteos.py`, `app/config.py`, `trasteos.js` | El conjunto cobra la deuda por la vía ejecutiva, pero no puede retener los bienes de quien se muda (hay tutelas) | No |
| 8 | **Interruptores de módulos** (asambleas, votaciones, comercio, chat, voz, idioma). Todo viene encendido | `app/config.py`, `app/flags.py`, `app/main.py`, `app/marca.py`, `frontend/js/app.js` | Vender por planes sin borrar código | No |
| 9 | `DOCS_ACTIVAS` en **«0»** en el servicio real de Render | `render.yaml` | No exponer `/docs` en producción | No |

## 2. Qué se cambió, dónde y por qué (en detalle)

### 2.1 Quórum al 50 % exacto
`quorum()` calculaba `faltan_para_quorum = max(0, 50 − porcentaje)`. Con 50 % daba 0, pero `hay_quorum` era falso (la ley exige *más* de la mitad). Ahora devuelve el mínimo visible (0,0001) y un texto nuevo `mensaje_quorum`: «Hay exactamente 50 % presente: todavía NO hay quórum… Falta acreditar una unidad más». La pantalla del administrador y la pantalla grande usan ese texto.

### 2.2 Segunda convocatoria: propietarios distintos
La regla estaba en **dos sitios** (al abrir cada pregunta y al instalar la asamblea) y los dos contaban unidades. Ahora el quórum trae `propietarios_presentes`:
- Si el residente de la unidad tiene **cédula** registrada, cuenta una vez por cédula (un dueño con 2 apartamentos = 1).
- Si no hay cédula, cuenta una vez por cuenta; si la unidad no tiene cuenta, por unidad.
**Importante:** para que un mismo dueño con varios apartamentos se reconozca, el administrador debe registrar su cédula en *Usuarios → Cédula / cargo* (ver 2.4). Sin cédula el sistema no puede saber que son la misma persona.

### 2.3 Aviso de la fecha de segunda convocatoria
El sistema ya calculaba la fecha legal al crear la asamblea. Si el administrador la escribía a mano distinta, no se avisaba. Ahora, mientras la asamblea es borrador o está convocada, el administrador ve en rojo un aviso con la fecha que saldría de la ley. **Es solo un aviso, no un bloqueo**: tu reglamento podría decir otra cosa.

### 2.4 Poderes, Consejo, revisor fiscal y cédula
- **Migración 0028:** `usuarios.documento` (cédula normalizada, sin puntos) y `usuarios.cargo_ph` («Consejero» o «Revisor fiscal»).
- **Pantalla:** *Usuarios* tiene la columna **Cédula / cargo** con un botón por persona (solo administrador, pide tu contraseña como las demás acciones sensibles).
- **Regla:** `impedimento_apoderado()` busca a la persona por cuenta **y** por cédula. Bloquea a Administrador y Guardia (como antes) y ahora también a quien tenga cargo de Consejero o Revisor fiscal. Se comprueba al **subir** el poder, al **aprobarlo** y al **acreditar**.
- **Interruptor:** `ASAMBLEA_BLOQUEA_PODER_CONSEJO` (por defecto «1»). Existe porque la prohibición para el Consejo no pude confirmarla en la ley y puede depender del reglamento de cada conjunto; es una regla *prudente* de conflicto de interés.
- La bitácora de auditoría guarda **que** se cambió la cédula, **no** el número.
- El PDF de la convocatoria ahora lista también al Consejo y al revisor fiscal entre quienes no pueden recibir poderes.

### 2.5 Política de datos con el Responsable
El conjunto (no tú) es el **Responsable** de los datos; la plataforma actúa como **Encargada**. La política ahora muestra: razón social, NIT, dirección, correo/teléfono de contacto, enlace a la política completa, que los datos sensibles son opcionales, los derechos del titular y la SIC. Solo se muestran los datos que estén configurados (nunca se inventa uno). Se configuran con variables de entorno (sección 4).

### 2.6 Aviso de privacidad de la portería
`GET /legal/aviso-privacidad.pdf` (Administrador y Guardia) genera un PDF grande para imprimir y pegar en la portería. `GET /legal/estado` (Administrador) dice qué datos del Responsable faltan; se ve en **Configuración** (tarjeta «Aviso de privacidad de la portería»). El botón de descarga también está en **Portería**.

### 2.7 Trasteos con deuda
**Antes:** una salida de muebles se rechazaba si había saldo pendiente y la portería no dejaba iniciarla sin paz y salvo.
**Ahora (por defecto):**
1. El residente **puede solicitar** la salida aunque deba.
2. El administrador ve «Con saldo pendiente» y, al aprobar, debe **reconocer la deuda** (confirmación). Queda en **Auditoría** con el valor adeudado y la frase «salida autorizada sin retener bienes; el cobro sigue por la vía ejecutiva».
3. La portería ve el aviso, pero **puede iniciar** el trasteo.
**Si tu abogado prefiere la regla estricta:** `TRASTEO_BLOQUEA_POR_MORA=1` y vuelve exactamente al comportamiento anterior. Las pruebas antiguas de trasteos se conservaron y ahora prueban ese modo.
> Si tu informe, manual o póster dicen que «sin paz y salvo no sale el trasteo» como regla legal, hay que ajustarlo.

### 2.8 Interruptores de módulos
Variables `MODULO_ASAMBLEAS`, `MODULO_VOTACIONES`, `MODULO_COMERCIO`, `MODULO_CHAT`, `MODULO_VOZ`, `MODULO_IDIOMA`. **Todas encendidas por defecto**: si no tocas nada, la app es idéntica. Apagado = el menú no lo muestra, el navegador no descarga su código y la API responde 404 «Este módulo no está activo en este conjunto». No se borra nada. Sirve para un plan básico (portería, paquetes, cartera, reservas, PQRS) y para encender Asambleas en temporada.

### 2.9 `DOCS_ACTIVAS`
En `render.yaml` pasó de «1» a «0»: el Swagger (`/docs`) ya no queda público en el servicio real. **Para mostrárselo al instructor:** Render → tu servicio → *Environment* → `DOCS_ACTIVAS=1` → *Save* (reinicia solo). Cuando termines, devuélvelo a «0». Ojo: si haces *Sync* del Blueprint, `render.yaml` vuelve a poner «0».

## 3. Lo que dijo Gemini y NO se aplicó (y por qué)
- **Apagar asambleas, chat, voz e idioma por defecto:** tu instructor pidió esas funciones. Se construyó el mecanismo, pero **encendido**.
- **Cambiar los valores por defecto de `PAGOS_SIMULADOS` y `LANDING_ACTIVA` en `config.py`:** `render.yaml` ya los tiene en «0» para producción; cambiar el código solo rompería tu demo local.
- **Revisar el acreditar a morosos:** ya estaba bien (acredita, suma al quórum y solo quita el voto si el reglamento lo dice).
- **«No hay validación de la 2.ª convocatoria»:** sí existía el cálculo; faltaba el aviso (ya agregado).
- **Husos horarios UTC/Colombia:** no confirmé el problema que describió; tocarlo ahora es arriesgado. Queda anotado para después de la entrega.
- **Pasarela real, WhatsApp Business, DIAN/Siigo, multi-tenant:** son hoja de ruta comercial, no de esta entrega.
- **Citas de sentencias:** varias de Gemini no coinciden con lo que dicen (p. ej. la T-630/97 trata de servicios, no de votos). No las copies a tu informe sin revisarlas.

## 4. Variables de entorno nuevas (Render → Environment)
| Variable | Para qué | Valor |
|---|---|---|
| `CONJUNTO_RAZON_SOCIAL` | Nombre legal de la copropiedad (Responsable de los datos) | texto |
| `CONJUNTO_NIT` | NIT de la copropiedad | texto |
| `CONJUNTO_DIRECCION` | (ya existía) dirección | texto |
| `CONJUNTO_CORREO_DATOS` | Correo para consultas y reclamos de datos | correo |
| `CONJUNTO_TELEFONO` | Teléfono de contacto (opcional) | texto |
| `POLITICA_DATOS_URL` | Enlace al PDF de la política completa | URL |
| `TRASTEO_BLOQUEA_POR_MORA` | «0» advierte (recomendado) · «1» bloquea | 0 |
| `ASAMBLEA_BLOQUEA_PODER_CONSEJO` | Consejo y revisor fiscal no reciben poderes | 1 |
| `MODULO_*` (6) | Interruptores de módulos | 1 |
`render.yaml` ya las declara; las de datos del Responsable salen con `sync: false`, así que **las escribes tú en el panel** (no en el archivo).

## 5. Cómo dejar todo funcionando (en este orden)
1. **Descomprime** el zip y entra a la carpeta `proyecto_ciudadela-main`.
2. **Dependencias:** no hay nuevas (`pip install -r requirements.txt` solo si cambiaste de equipo).
3. **Migración local:** `alembic upgrade head`. Debe terminar diciendo `Running upgrade 0027 -> 0028`. (Si usas `iniciar.bat`, la corre sola.)
4. **Pruebas automáticas:** `python -m pytest -q`. Deben pasar todas (las 779 de antes + las nuevas de `tests/test_v511_legal_y_ajustes.py`).
5. **Prueba manual rápida en local** (`iniciar.bat`):
   - *Usuarios → Cédula / cargo:* registra la cédula de dos residentes y pon a uno como Consejero.
   - *Asambleas:* intenta subir un poder con la cédula del Consejero → debe rechazarlo.
   - *Configuración (administrador):* la tarjeta «Aviso de privacidad» dice qué datos faltan; descarga el PDF.
   - *Portería:* abre la pestaña y baja el aviso en PDF.
   - *Trasteos:* con un residente en mora, solicita una **Salida** → se crea con aviso; como administrador, aprueba (te pide reconocer la deuda).
6. **GitHub:** `git add .` → `git commit -m "v5.11: poderes, datos personales, trasteos y módulos"` → `git push`.
7. **Render:** el despliegue arranca solo y corre `alembic upgrade head` (aplica la **0028**). Espera «Live». Luego, en *Environment*, escribe `CONJUNTO_RAZON_SOCIAL`, `CONJUNTO_NIT`, `CONJUNTO_CORREO_DATOS` (y `POLITICA_DATOS_URL` si ya tienes el PDF) y guarda.
8. **Prueba en producción:** abre la app en el celular, entra como administrador, repite el paso 5 y verifica que la política (al primer ingreso de un usuario nuevo) muestre los datos del conjunto.
9. **Antes del 15 de diciembre:** pon `DOCS_ACTIVAS=1` solo si vas a mostrar el Swagger.

## 6. Pendientes legales ANTES de operar con un conjunto real (no son código)
1. Que un **abogado de propiedad horizontal** revise: aviso de privacidad, política, bloqueo del Consejo/revisor fiscal y el tratamiento de trasteos con deuda.
2. **Contrato de transmisión de datos** firmado con cada conjunto (tú eres Encargado; el conjunto, Responsable).
3. Redactar y publicar la **Política de Tratamiento de Información** completa y poner su enlace en `POLITICA_DATOS_URL`.
4. Anotar para un abogado: el bloqueo del 70 % en segunda convocatoria es **más estricto** que el texto de la ley (que admite la excepción si se obtiene la mayoría exigida); está así a propósito y se puede apagar con `ASAMBLEA_BLOQUEA_70_SEGUNDA=0`.

## 7. Si algo falla
- **La migración falla:** cópiame el error completo; la 0028 es reversible (`alembic downgrade 0027`).
- **Un módulo «desapareció»:** revisa que no tengas `MODULO_X=0` en Render.
- **La política no muestra el NIT:** falta escribir `CONJUNTO_NIT` en Render (y reiniciar).
- **El Swagger da 404:** `DOCS_ACTIVAS` está en «0» (ver 2.9).
