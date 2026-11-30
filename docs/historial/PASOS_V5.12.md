# Versión 5.12 · Chat que responde SIEMPRE en los 4 roles + login sin botón de idioma

**No hay migración nueva.** Es el zip completo (incluye todo lo de la v5.11).

## 1. Qué se cambió, dónde y por qué

| # | Qué cambió | Dónde (archivos) | Por qué |
|---|---|---|---|
| 1 | Se quitó el botón **Español / English** de la pantalla de login | `frontend/js/vistas/login.js`, `frontend/estilos.css` | Lo pediste. El cambio de idioma sigue estando en **Ajustes** |
| 2 | **El servidor entiende primero la pregunta** y trae los datos; la IA solo los redacta | `app/routers/asistente.py` (`_chat`) | Antes dependía de que la IA «eligiera» bien; si fallaba, el chat quedaba en modo básico y tonto |
| 3 | **Consultas de datos reales para los 4 roles** (antes solo las tenía el administrador) | `app/chat_consultas.py` | El residente, el inquilino y el guardia no podían preguntar por sus propios datos |
| 4 | Respuestas locales mucho mejores cuando no hay IA (o falla): ya no sale «modo básico», explica qué sabe hacer ese rol | `app/chat_datos.py` | Tu captura vergonzosa: respuestas vacías o genéricas |
| 5 | **El endpoint nunca falla**: si algo revienta por dentro, igual responde | `app/routers/asistente.py` (`chat`) | «Siempre responda» |
| 6 | La IA tiene un **límite de tiempo total** (25 s) en vez de esperar 45 s × cada modelo | `app/ia.py` | Antes podía quedarse más de 2 minutos «escribiendo» |
| 7 | Corrector de ortografía **de oído** (dictado y mala escritura): «devo», «pakete», «administrasion» | `app/chat_consultas.py` | Los usuarios mayores y el micrófono escriben así |
| 8 | Preguntas de arranque nuevas por rol, y el chat ya no muestra «Modo básico» | `app/chat_datos.py`, `frontend/js/chat.js`, `i18n-en.js` | Que el primer clic ya traiga datos |

## 2. Qué puede preguntar cada rol (con mala ortografía también)

| Rol | Ejemplos que ahora traen una tabla con datos reales |
|---|---|
| **Administrador** | «¿qué residentes están en mora?», «¿cuánto debe el apto 301?», «resumen de la cartera», «pagos recientes», «reservas pendientes / de hoy», «PQRS abiertas», «daños», «trasteos», «paquetes sin recoger», «vehículos dentro», «visitantes dentro», «qué tengo pendiente» |
| **Guardia** | «¿cuántos paquetes hay en portería?», «¿qué vehículos hay dentro?», «visitantes dentro», «trasteos aprobados», «reservas de hoy» |
| **Residente** | «¿cuánto debo?», «¿tengo paquetes?», «¿cuáles son mis reservas?», «mis visitantes autorizados», «¿hay votaciones abiertas?», «próximos eventos» |
| **Inquilino** | Igual que el residente; **pagos y votaciones solo si su propietario se lo delegó** (si no, se le explica por qué) |

**Seguridad (no cambió el principio):** la IA nunca toca la base de datos. Solo elige una consulta de un catálogo cerrado; el servidor la ejecuta de solo lectura **con el rol de la sesión** (un residente no puede pedir la mora de otros aunque lo escriba o la IA lo intente). A la IA nunca le viajan nombres de otras personas.

## 3. Cómo funciona ahora (flujo)
1. Emergencia → teléfonos (sin IA).
2. «Estado de mis solicitudes» → lo resuelve el servidor.
3. **Pregunta de datos** (cualquier rol) → el servidor la reconoce (corrigiendo ortografía), consulta la base y arma la tabla. Si hay IA y cupo, la IA redacta el análisis (1 mensaje del cupo); si no, usa el texto del servidor.
4. Pregunta abierta («cómo se hace…», zonas, eventos) → la IA responde con la guía; si falla, responde el motor local.
5. Si nada se entiende → el chat dice qué sabe hacer **ese rol** y sugiere preguntas.

## 4. Cómo dejarlo funcionando (en orden)
1. Descomprime el zip y copia su contenido **sobre tu carpeta**, sin borrar tu `.env`.
2. **Migración:** ninguna.
3. **Pruebas:** `python -m pytest -q` y `node --test tests/js/*.mjs`. Las nuevas están en `tests/test_v512_chat_todos_los_roles.py` (13).
4. **Local:** prueba la lista de la sección 5.
5. **GitHub:** `git add .` · `git commit -m "v5.12: chat para todos los roles y login sin boton de idioma"` · `git push`
6. **Render:** se despliega solo; espera «Live».
7. **Celular:** recarga **dos veces** (la primera baja la versión nueva, la segunda la activa).

## 5. Lista de prueba manual
- [ ] Login: ya no aparece el botón EN/ES; sigue el botón de tema.
- [ ] Ajustes: el selector de idioma sigue funcionando.
- [ ] Residente: «¿cuánto debo de administración?», «tengo pakete?», «mis reservas».
- [ ] Guardia: «¿qué vehículos hay dentro?», «paquetes en portería», «reservas de hoy».
- [ ] Administrador: «¿cuánto debe el apto 301?» (usa un apto que exista), «resumen de la cartera», «ke residentes estan en moroza».
- [ ] Inquilino sin delegación: «¿cuánto debo?» explica que lo maneja el propietario.
- [ ] Quita la clave de IA en local (`IA_API_KEY=`): todos los roles siguen respondiendo.

## 6. Lo que tienes que verificar tú (yo no veo tu Render ni tu clave)
- **No pude probar contra el Gemini real** (no tengo tu clave ni salida a internet). Lo probado es el servidor, el motor local y la IA simulada. Con tu clave: si la IA falla, abajo del mensaje del administrador aparece una «Nota técnica» con el motivo.
- Cupos: cada pregunta de datos ahora gasta **1** mensaje del chat (antes 2). Súbelos en Render para la presentación (por ejemplo `IA_LIMITE_CHAT_USUARIO=100`).
- «Cuánto debe el apto X» busca el número dentro del texto del apartamento (por ejemplo «Torre 1 Apt 101» se encuentra con «101»). Si hay varias torres con el mismo número, muestra todas.
