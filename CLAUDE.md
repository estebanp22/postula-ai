# Postula AI: notas para agentes

- Idioma del producto y de la documentación: español. Código e identificadores en inglés, salvo
  los estados de postulación (`por_revisar`, `enviada`…), que son valores en español.
- Costo cero y uso local: no agregues servicios de pago ni dependencias de nube obligatorias.
- Nunca automatices LinkedIn, Indeed, Computrabajo, elempleo ni InfoJobs (ver
  `backend/app/connectors/__init__.py`, `MANUAL_ONLY_HOSTS`).
- TDD: cada cambio de backend lleva prueba en `backend/tests`; los flujos de usuario, en `e2e/`.
- Los conectores se prueban con respuestas simuladas (`respx`), nunca contra la red real.
- Las pruebas del backend usan PostgreSQL real (`postula_test`); no hay SQLite.
- Tras cambiar `backend/app/models.py`, genera una migración de Alembic; la CI corre `alembic check`.
- Comandos: `uv run pytest`, `uv run ruff check . && uv run ruff format .` (backend);
  `npm test`, `npx ng build` (frontend); `npx playwright test` (e2e).
- IA: todo pasa por `app/ai` (`generate` + `Provider`). En pruebas usa `FakeProvider` o
  `app.dependency_overrides[get_ai]`; nunca llames a Ollama ni a Groq de verdad.
- Todo texto generado para el CV pasa por `app/cv/validator.validate` contra los hechos fijos y el
  CV original (nunca contra la vacante). Lo que no pase se bloquea, no se muestra.
- CV adaptado por vacante (`app/cv/tailor.py`): los datos fijos (empresas, cargos, fechas,
  estudios, idiomas) salen de la ficha, nunca del texto de la IA; `enforce_facts` corrige idiomas
  y años del análisis de compatibilidad aunque la IA diga otra cosa.
- Fuentes de LinkedIn, Indeed y Computrabajo: solo por correos de alerta del usuario
  (`connectors/mail_alerts.py`, IMAP de solo lectura) o el marcador "Guardar en Postula"; nunca
  peticiones a esos sitios. Magneto se lee por su sitemap respetando robots.txt (sin `?`).
- La búsqueda automática (`services/scheduler.py`) se apaga en pruebas con
  `POSTULA_AUTO_SYNC_HOURS=0`.
- Encaje rápido sin IA (`app/cv/fit.py`, guardado en `job_fits` y recalculado cuando cambia
  `Person.basis()`): decide qué vacantes se muestran por defecto. Las conexiones a fuentes usan
  `polite_get` (respeta 429 y Retry-After).
