# Versión 5.9 · Correcciones: Daños, campana, idioma en Ajustes y chat con IA

**No hay migración nueva.** Es el zip completo (incluye todo lo de la v5.8).

## 1. Qué se cambió, dónde y por qué

### 1.1 Notificaciones: la campana no abría
- **Causa:** en `frontend/js/campana.js`, la función `crearCampana` definía `abrirLista` y *después* llamaba a `detenerCampana()`, que la volvía a poner en `null`. Al tocar la campana se intentaba ejecutar `null` y no pasaba nada (el error quedaba solo en la consola). Lo mismo les pasaba a la tarjeta «Por gestionar» de Inicio y a las alertas.
- **Arreglo:** `detenerCampana()` ahora se llama **al inicio** de `crearCampana`. Una prueba automática vigila que el orden no vuelva a cambiar.

### 1.2 Daños (`frontend/js/vistas/mantenimiento.js` y `frontend/estilos.css`)
| Error que se veía | Causa | Arreglo |
|---|---|---|
| «Solucionado» y «Aprobado» se montaban uno sobre otro; «En reparación» se partía | 4 textos en columnas de ~60 px | Los pasos son ahora puntos con la línea; debajo se escribe grande **«Paso 2 de 4: En reparación»**. Los textos de cada paso quedan para lectores de pantalla |
| Con la ventana mediana, las tarjetas quedaban como tres columnas de ~100 px | El CSS fijaba 3 columnas aunque el formulario ya ocupara la mitad | La rejilla usa `auto-fill` con mínimo de 280 px: pone solo las columnas que caben |
| Cajas grises vacías con ícono de imagen | Se dibujaba la caja de foto aunque el reporte no tuviera foto | Si no hay foto, no se dibuja la caja |
| Celular: «Cuéntanos los detalles» se montaba sobre el texto | Al escribir mucho, el texto sube por debajo de la etiqueta flotante | Una franja del color del campo tapa esa zona (`.field:has(> textarea)::before`). Sirve para **todos** los textarea de la app |
| La insignia decía «En revisión» pero los pasos marcaban «Reportado» | Estado heredado del flujo viejo | «En revisión» se muestra y se cuenta como **«En reparación»** (insignia, pasos y filtro «En proceso» coinciden) |

### 1.3 Botón de idioma → Ajustes
- Se quitó de la barra superior. Ahora está en **Ajustes → Apariencia → Idioma** (Español / English). Sigue en la pantalla de ingreso, porque ahí aún no hay Ajustes.
- Archivos: `js/vistas/configuracion.js`, `js/app.js`, `js/i18n-en.js`.

### 1.4 Chat con IA
**Qué pasaba:** en tu captura el chat decía «Con IA», pero respondió con el saludo de «modo básico». Eso solo ocurre cuando la llamada a la IA **falla** y el servidor responde sin ella. Antes el fallo era **silencioso**: nadie sabía por qué. Además, «pqr» (sin la s) no lo reconocía ni el modo básico.

**Qué se hizo:**
1. **Motivo visible:** si la IA está activa pero no responde, debajo de la respuesta aparece «Esta vez respondí sin IA. Motivo: …» (límite de uso, clave mal configurada, tardó demasiado…). Así lo ves tú y lo ve el instructor, en vez de pensar que el chat es básico (`app/routers/asistente.py`, `chat.js`).
2. **Respaldo automático (`app/ia.py`):** si el modelo no existe (404), está saturado (429/5xx) o tarda demasiado, prueba otros modelos de `IA_MODELOS_RESPALDO` (por defecto `gemini-flash-latest,gemini-2.5-flash`). Si Google rechaza el esquema (400), reintenta el mismo modelo sin esquema.
3. **«pqr» sin s** ya se reconoce (`app/chat_consultas.py`).

**Límite honesto:** yo no puedo ver tu servidor de Render ni tu clave. Estos cambios arreglan fallos frecuentes y, si aún falla, **te dicen la causa exacta**. Si el motivo es «límite de uso», es la cuota gratuita de Google (las pruebas repetidas la gastan): espera un rato o usa otra clave. Si es «no está configurado correctamente», revisa `IA_API_KEY` en Render.

## 2. Cómo dejarlo funcionando (en orden)
1. Descomprime el zip y copia su contenido **sobre tu carpeta**, sin borrar tu `.env`.
2. **Migración:** no hay nueva. Si no corriste la 0027, `alembic upgrade head`.
3. **Pruebas:** `python -m pytest -q` (esperado: **766**) y `node --test tests/js/*.mjs` (**19**).
4. **Local:** prueba la lista de abajo.
5. **GitHub:** `git add .` · `git commit -m "v5.9: campana, danios, idioma en ajustes y respaldo de IA"` · `git push`
6. **Render:** se despliega solo; espera «Live». (Opcional: en Environment agrega `IA_MODELOS_RESPALDO` si quieres otros modelos.)
7. **Producción:** abre en el celular y recarga **dos veces** (la primera baja la versión nueva y la segunda la activa).
8. Para el chat: en producción pregunta «¿Qué residentes están en mora?». Debe llegar la tabla y el texto sin el aviso de «sin IA».

## 3. Lista de prueba manual
- [ ] Toca la campana (escritorio y celular): abre la lista; abrir un aviso te lleva a su sección.
- [ ] Daños: cada tarjeta muestra «Paso X de 4» sin textos montados; sin foto no hay caja vacía.
- [ ] Achica la ventana a ~1200 px: las tarjetas siguen legibles (2 o 3 columnas, no 100 px).
- [ ] Celular: escribe un texto largo en «Cuéntanos los detalles»: la etiqueta ya no se monta.
- [ ] Ajustes → Idioma: cambia a English y vuelve. La barra superior ya no tiene el botón.
- [ ] Chat: «Cuántas pqr están sin resolver» trae la tabla; si no usa IA, se ve el motivo.

## 4. Pendiente (no se tocó)
Otras pantallas con rejilla de columnas fijas (por ejemplo Cartelera) pueden tener el mismo problema de tarjetas angostas en ventana mediana. Si lo ves, avísame y se corrige igual.

---
## 5. Ajuste v5.9.1 (segunda tanda de errores)
| Error | Causa | Arreglo |
|---|---|---|
| Palabra «null» bajo Cargar datos (y también podía salir en Votaciones) | `replaceChildren(..., null)` del navegador escribe el texto «null» cuando recibe `null` | `frontend/js/ui.js`: `replaceChildren`, `append` y `prepend` ahora ignoran `null`, `undefined` y `false` en toda la app |
| En inglés, «Community Hall» y «Swimming pool» se salían de la tarjeta de Reservas | Columnas fijas (3) en un panel angosto | `frontend/estilos.css`: `.zonas` usa `auto-fill` con mínimo de 136 px y las palabras largas se parten si hace falta |

Proceso: no hay migración. Corre `python -m pytest -q` (esperado 768) y `node --test tests/js/*.mjs` (19), prueba Reservas en inglés y Cargar datos, y luego `git add .`, `git commit -m "v5.9.1: null en pantallas y zonas en ingles"`, `git push`; espera «Live» en Render y recarga la app dos veces.
