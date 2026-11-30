# v5.12.1 · Barra gris del chat y limpieza (sin migración)

## 1. Qué pasaba con la barrita gris
El campo «Escribe tu pregunta…» del chat es un `<textarea>` de una línea. Su alto mínimo (44 px) era 1–2 px menor que lo que ocupan
el texto y el relleno, así que el navegador creía que sobraba contenido y dibujaba SIEMPRE una barra de desplazamiento:
- En el celular: una barrita gris sin utilidad (no había nada que desplazar).
- En el ordenador: la barra sí servía al escribir mucho, pero se pintaba pegada al borde y sobresalía de las esquinas redondeadas.

## 2. Qué se cambió y dónde
| Archivo | Cambio |
|---|---|
| `frontend/estilos.css` (junto a `.chat-campo`) | Por defecto `overflow-y: hidden` y sin barra. Nueva clase `.con-scroll`: solo en ese caso aparece una barra **fina**, con el carril recortado (`margin: 12px 0`) para que quede dentro del óvalo, sin flechas y con relleno derecho extra. En pantallas táctiles (`pointer: coarse`) la barra queda oculta siempre; se sigue pudiendo deslizar con el dedo. |
| `frontend/js/chat.js` (`ajustarCampo`) | Al escribir, si el texto supera los 112 px de alto máximo se agrega `.con-scroll`; si no, se quita. También se aplica al dictado por voz porque este dispara el evento `input`. |

## 3. Limpieza
- `app/chat_consultas.py`: import `case` que no se usaba.
- `tests/test_v57_notificaciones_gestion.py`: import `Notificacion` que no se usaba.
- Las guías `PASOS_V5.6` … `PASOS_V5.12` salieron de la raíz y están en `docs/historial/` junto a las anteriores. Se actualizaron los enlaces del `README.md` y un comentario de `tests/js/voz.test.mjs`.
- Revisado y conservado a propósito: imágenes (todas se usan: `logo.png` está en la lista de marca blanca y los fondos en el CSS), `alembic/env.py` (importa `app.models` para registrar las tablas) y los `cls` de los validadores (no son basura).

## 4. Qué hacer ahora (en orden)
1. Descomprime el zip y reemplaza tu carpeta del proyecto (o copia solo `frontend/estilos.css`, `frontend/js/chat.js`, `app/chat_consultas.py`).
2. **Migración:** ninguna. No corras `alembic`.
3. Pruebas: `python -m pytest -q` y `node --test tests/js/*.mjs`.
4. Local: `iniciar.bat`, recarga con Ctrl + F5 (el service worker guarda estilos viejos) y abre el chat.
5. GitHub: `git add -A`, `git commit -m "v5.12.1: barra del chat y limpieza"`, `git push`.
6. Render: espera el despliegue automático. En el celular cierra y vuelve a abrir la app (o borra los datos del sitio) para que cargue el CSS nuevo.
7. Verifica: (a) celular, chat vacío y con una línea: sin barra gris; (b) celular, texto de 5+ líneas: se desliza con el dedo; (c) ordenador, texto largo: barra fina dentro del óvalo; (d) modo claro y oscuro, y el micrófono sigue funcionando.
