# Versión 5.10 · Chat que entiende de verdad y dictado por voz sin repeticiones

**No hay migración nueva.** Es el zip completo (incluye todo lo de la v5.9.2).

## 1. Qué se cambió, dónde y por qué

### 1.1 Chat: «Voy a consultarlo.» y nada más (tu captura de Render)
**Qué pasaba:** al preguntar «¿Qué residentes están en mora?», la IA contestaba «Voy a consultarlo.» pero **no elegía ninguna consulta** (el campo `consulta` llegaba vacío). El servidor, al no recibir consulta, mostraba esa frase tal cual. Peor: el chat reenvía las últimas respuestas como historial, así que la IA veía su propio «Voy a consultarlo.» y lo **repetía** en la pregunta siguiente («¿Qué tengo pendiente por gestionar?»). Por eso las dos respuestas de la captura eran iguales.

**Qué se hizo (archivos `app/routers/asistente.py` y `app/chat_consultas.py`):**
| Capa | Qué hace | Por qué |
|---|---|---|
| 1. Prompt | La IA debe decidir la consulta **antes** de redactar (`propertyOrdering`), y la regla clave dice: si prometes consultar, `consulta` debe traer el id. Se añadieron ejemplos con mala ortografía | Ataca la causa: que la IA no prometa sin elegir |
| 2. Servidor reconoce la pregunta | Si la IA no eligió consulta (o eligió una inválida), `detectar()` revisa el texto con expresiones regulares | No depende de que la IA acierte |
| 3. Corrector ortográfico | `corregir_ortografia()` compara cada palabra rara con el vocabulario del catálogo (parecido ≥ 80 %): «ke residentes estan en moroza», «kien debe plata», «reserbas pendientez», «morozos» funcionan. Una palabra que no se parece (cartelera, piscina) no se toca | Tu exigencia: que entienda aunque escriban mal o dicten por voz |
| 4. IA clasificadora de respaldo | Si lo anterior no reconoce la pregunta pero la IA prometió consultar, se hace **una segunda llamada corta** solo para clasificar (`_enrutar`) | Cubre frases que el servidor no conoce («cuánta plata nos falta recaudar») |
| 5. Nunca la promesa vacía | Si nada funciona, no se muestra «Voy a consultarlo»: responde el modo básico con el motivo | Evita el momento vergonzoso frente al instructor |
| 6. Historial limpio | Las promesas vacías ya no se reenvían a la IA | Corta el bucle de la captura |

**Importante:** el catálogo sigue siendo cerrado y de solo lectura (8 consultas); la IA no toca la base de datos. Lo que **no** cubre: preguntas de datos que no estén en el catálogo (por ejemplo «¿cuánto debe el apto 301?»). Si el instructor pregunta algo así, la respuesta será honesta («no logré identificar…»). Si quieres, en otra versión se añade una consulta por apartamento.

### 1.2 Dictado por voz: «se se se fundió se fundió una se fundió una…»
**Causa:** en Chrome de Android cada hipótesis parcial llega marcada como «final» y **acumulada** («se», «se fundió», «se fundió una»…). `voz.js` sumaba cada una al texto (`finales += trozo`) y por eso se repetía. Pasaba igual en todas las secciones porque todas usan el mismo módulo.

**Arreglo (`frontend/js/voz.js`):**
- Nueva función `unirTrozos()`: si un trozo empieza con el anterior lo **reemplaza** (es la versión más completa), si es repetido lo ignora, y si es una frase distinta la agrega al final.
- `onresult` ahora **reconstruye todo** el dictado desde `e.results` en cada evento, en vez de acumular sobre lo anterior, así nada se duplica aunque el navegador repita.
- 3 pruebas nuevas en `tests/js/voz.test.mjs`, una con el caso exacto de tu captura.

El service worker usa una huella de los archivos como versión, así que el celular bajará el `voz.js` nuevo solo.

## 2. Cómo dejarlo funcionando (en orden)
1. Descomprime el zip y copia su contenido **sobre tu carpeta**, sin borrar tu `.env`.
2. **Migración:** ninguna nueva.
3. **Pruebas:** `python -m pytest -q` (esperado: **779**) y `node --test tests/js/*.mjs` (esperado: **22**). Las pruebas nuevas están en `tests/test_v510_chat_robusto.py` (8).
4. **Local:** prueba la lista de abajo.
5. **GitHub:** `git add .` · `git commit -m "v5.10: chat robusto con mala ortografia y dictado sin repeticiones"` · `git push`
6. **Render:** se despliega solo; espera «Live».
7. **Producción:** en el celular recarga **dos veces** (la primera baja la versión nueva y la segunda la activa).

## 3. Lista de prueba manual
- [ ] Admin → Ciudabot: «¿Qué residentes están en mora?» trae la **tabla** (no «Voy a consultarlo»).
- [ ] Escribe mal a propósito: «ke residentes estan en moroza», «reserbas pendientez», «kien debe plata»: todas traen su tabla.
- [ ] «¿Qué tengo pendiente por gestionar?» trae sus avisos.
- [ ] «¿Cómo apruebo una reserva?» sigue respondiendo con la guía (no con una tabla).
- [ ] Celular, cualquier sección con micrófono: di «se fundió una bombilla en el pasillo»; el texto sale **una sola vez**. Prueba también en el chat y en el asistente de borradores.
- [ ] Haz una pausa a mitad del dictado y sigue hablando: se agrega sin repetir lo anterior.

## 4. Cupos de la IA (por si te vuelve a salir «Te quedan 1 consultas hoy»)
Tus capturas muestran los topes por persona: borradores = 10 al día (`IA_LIMITE_DIARIO_USUARIO`) y chat = 30 (`IA_LIMITE_CHAT_USUARIO`). Las pruebas repetidas los gastan. Para el día de la presentación súbelos en **Render → Environment** (por ejemplo 40 y 100) y guarda; Render reinicia solo. Ojo: cada pregunta de datos del administrador gasta 2 del chat (elegir + redactar), y 3 si hace falta el respaldo clasificador.

## 5. Lo que tienes que verificar tú (yo no veo tu Render ni tu clave)
- Que `IA_API_KEY` siga activa y con cupo en Google AI Studio. Si el chat cae a modo básico, debajo de la respuesta aparece el **motivo** exacto.
- Que el celular tenga permiso de micrófono para el sitio.
