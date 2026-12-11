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
