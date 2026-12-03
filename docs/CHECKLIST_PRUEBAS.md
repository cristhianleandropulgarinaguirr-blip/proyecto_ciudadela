# Lista de chequeo antes de presentar o entregar

Hazla **un día antes** y repite lo esencial **10 minutos antes** de la presentación. Márcala con una X; si algo falla, anótalo y arréglalo antes de seguir.

## A. El servidor (10 minutos antes)
- [ ] Abre la app real y la demo en el navegador. Render gratis se duerme a los 15 min y tarda ~1 min en despertar: así ya estará despierta.
- [ ] `https://TU-APP.onrender.com/salud` responde algo (no un error).
- [ ] En GitHub → Actions: el último «Pruebas» está en verde ✅.
- [ ] La variable `APP_URL` existe (Settings → Secrets and variables → Actions → Variables) para que `mantener-activo.yml` visite la app cada 10 min.
- [ ] `DOCS_ACTIVAS`: déjala en `1` solo si vas a mostrar Swagger al instructor; luego vuelve a `0`.

## B. Recorrido por los 4 roles (celular real y computador)
Haz cada fila en **modo claro y modo oscuro**, y una pasada completa en **inglés**.

| Rol | Qué probar |
|---|---|
| Administrador | Entrar · Indicadores · Cartera (botones alineados) · Usuarios · Daños (aprobar/devolver) · Notificaciones por gestionar · Asambleas · chat: «¿Quiénes están en mora?» |
| Residente | Entrar · Reservar una zona · Reportar un daño con foto · Mis pagos · Crear pase QR · Votar · chat |
| Inquilino | Entrar · Solo ve lo que su propietario le delegó · Reservar · Pase QR |
| Guardia | Entrar · Escanear QR/PIN · Registrar paquete con foto (que NO cierre sesión) · Trasteos · Teléfonos de emergencia · portería sin internet (modo avión → registrar → quitar modo avión → se sincroniza) |

- [ ] Botón «Atrás» del celular cierra modales sin salir de la app.
- [ ] Micrófono: dicta una frase y no se repite.
- [ ] Enlace de técnico: ábrelo en otra ventana, cambia el estado, sube evidencia y comprueba que el residente recibe el aviso.

## C. Accesibilidad (abuelos y campesinos)
- [ ] Chrome → F12 → pestaña **Lighthouse** → categoría *Accessibility* → «Analyze page load» en Inicio, Reservas y Cartera. Meta: 90 o más. Anota lo que marque en rojo (contraste y tamaño de botones táctiles).
- [ ] En el celular, subir el tamaño de letra del sistema un nivel: nada se corta ni se sale de las tarjetas.

## D. Datos y seguridad
- [ ] Hiciste un **respaldo** reciente (Actions → «Respaldo de la base de datos» → Run workflow) y lo descargaste.
- [ ] Guardaste `RESPALDO_CLAVE` en un lugar aparte (sin ella el respaldo no se abre).
- [ ] La app real tiene `PAGOS_SIMULADOS=0`; la demo tiene `1`.
- [ ] No hay claves en el repositorio (`.env` está en `.gitignore`).
- [ ] Revisa el panel de Sentry (si lo activaste): ¿errores nuevos sin resolver?

## E. El día de la presentación
- [ ] Datos de la demo cargados (30 apartamentos) y el QR del póster abre la demo.
- [ ] Un plan B: capturas o un video corto de la app por si falla el internet.
