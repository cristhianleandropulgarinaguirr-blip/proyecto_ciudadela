# v5.13 · Mejoras de calidad y operación (sin migración)

Esta versión **no cambia lo que ven los usuarios**: no toca pantallas, base de datos ni reglas del negocio. Mejora cómo se cuida y se vigila la app.

## 1. Qué se cambió, dónde y por qué
| Qué | Dónde | Por qué |
|---|---|---|
| Versión de la API corregida (decía 5.9.2) | `app/main.py` (ahora lee `APP_VERSION`) y `app/config.py` | Swagger mostraba una versión vieja. Ahora hay un solo lugar para cambiarla. |
| Dos pruebas de JS que no corrían en la CI | `.github/workflows/ci.yml` (`i18n.test.mjs`, `voz.test.mjs`) | Un cambio podía romper el idioma o el micrófono sin que GitHub avisara. |
| Guardián de la CI | `tests/test_v513_monitoreo_y_ci.py` | Si agregas una prueba JS y olvidas ponerla en la CI, esa prueba falla. |
| Monitoreo de errores (Sentry), opcional | `app/monitoreo.py`, `app/config.py`, `requirements.txt`, `render.yaml`, `.env.example` | Hoy un error en producción solo se sabe si alguien lo cuenta. Con Sentry te llega el aviso con archivo y línea. |
| Dependabot | `.github/dependabot.yml` | Cada semana revisa librerías y abre un Pull Request si hay una versión nueva o una falla de seguridad conocida. |
| Respaldo cifrado de la base de datos | `.github/workflows/respaldo-bd.yml` | No había un respaldo de producción documentado. |
| Lista de chequeo | `docs/CHECKLIST_PRUEBAS.md` | Los errores visuales solo se ven probando a mano; así no se te olvida nada. |
| Ideas para después | `IDEAS_FUTURAS.md` | Para anotar ideas sin programarlas antes de entregar. |

## 2. Cómo funciona cada cosa
**Sentry.** Si `SENTRY_DSN` no existe, no pasa nada (la app es idéntica). Si existe, los errores inesperados (los «500») se envían a tu panel de Sentry. Por la Ley 1581 se configuró para **no** enviar correos, cookies, contraseñas, lo que la persona escribió ni variables internas; solo el rastro técnico. Si Sentry fallara, la app sigue funcionando.

**Respaldo.** Cada domingo (o cuando lo ejecutes a mano) GitHub se conecta a tu base de Supabase, hace una copia con `pg_dump`, la **cifra** con tu frase `RESPALDO_CLAVE` y la deja 14 días como «artifact». Va cifrada porque contiene datos personales y cualquiera con acceso de lectura al repo podría descargar un artifact. **No incluye las fotos ni PDF** (viven en Supabase Storage).

**Dependabot.** No cambia nada solo: abre Pull Requests; la CI corre las pruebas y tú decides si los unes.

## 3. Lo que revisé y NO necesitó cambios
- **Consultas repetidas (N+1):** corrí `scripts/medir_rendimiento.py` con 200 residentes, 3.000 reservas y 20.000 accesos. Todas las pantallas usan entre 1 y 13 consultas SQL y tardan menos de 60 ms. No hay problema.
- **Un detalle:** `/reservas/listar` sin filtros devuelve 670 KB. El frontend siempre manda filtros, por eso no afecta hoy. Quedó anotado en `IDEAS_FUTURAS.md`.

## 4. Lo que NO pude hacer por ti
- **Lighthouse (accesibilidad):** necesita un navegador real. Está en la lista de chequeo (sección C).
- **Probar el workflow de respaldo:** no tengo acceso a tu GitHub ni a tu Supabase. Está validado en sintaxis, pero la primera ejecución real la debes hacer tú y revisar que termine en verde.
- **Revisión legal:** la debe hacer un abogado.

## 5. Qué hacer ahora (en orden)
1. Descomprime el zip y reemplaza tu carpeta del proyecto (o copia los archivos nuevos y modificados que aparecen arriba).
2. **Migración:** ninguna. No corras `alembic`.
3. Instala la dependencia nueva: `pip install -r requirements.txt` (agrega `sentry-sdk`).
4. Pruebas: `python -m pytest -q` y `node --test tests/js/*.mjs`.
5. Local: `iniciar.bat` y comprueba que la app arranca igual que siempre.
6. GitHub: `git add -A`, `git commit -m "v5.13: monitoreo, respaldo, CI y dependabot"`, `git push`. Mira Actions: «Pruebas» debe quedar en verde.
7. **Respaldo (haz esto antes del 15):** GitHub → Settings → Secrets and variables → Actions → *Secrets* → crea `DATABASE_URL` (la de Render/Supabase, si no existe ya) y `RESPALDO_CLAVE` (una frase larga que inventes; guárdala aparte). Luego Actions → «Respaldo de la base de datos» → Run workflow. Cuando termine, descarga el archivo desde *Artifacts*.
8. **Sentry (opcional, recomendado):** crea cuenta gratis en sentry.io → proyecto FastAPI → copia el DSN → Render → Environment → agrega `SENTRY_DSN` → guarda (Render reinicia solo).
9. Render: espera el despliegue y abre `/salud`.
10. Haz la lista de `docs/CHECKLIST_PRUEBAS.md`.
