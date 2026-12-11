# Postula AI

Asistente personal de búsqueda de empleo. Busca vacantes de desarrollo y análisis de datos en
fuentes con acceso abierto, te deja pegar las de LinkedIn o Computrabajo, y registra cada
postulación con su historial. Corre completo en tu computador y no cuesta nada.

> Estado: **fase 1** (búsqueda y seguimiento). La IA de compatibilidad, el CV adaptado y la
> postulación asistida llegan en las fases 2 y 3.

## Qué hace hoy

- Cuentas de usuario: cada persona tiene su perfil y sus postulaciones.
- Perfil con palabras clave, países objetivo, habilidades y carga del CV en PDF (se extrae el texto).
- Búsqueda de vacantes en 6 fuentes, sin duplicados entre ellas:

  | Fuente | Cómo se consulta |
  | --- | --- |
  | Greenhouse, Lever, Ashby, Workable | Por empresa: pegas la URL de su página de empleos en "Empresas" |
  | Remotive | Por tus palabras clave (como mucho cada 6 h, según sus términos) |
  | Get on Board | Por tus palabras clave |

- "Pegar vacante" para LinkedIn, Indeed, Computrabajo, elempleo o InfoJobs: la app **nunca**
  visita esos sitios porque sus términos prohíben automatizarlos.
- Filtros por texto, país, modalidad remota y fuente.
- Tablero de postulaciones con estados (por revisar, enviada, entrevista, oferta…) e historial.

## Instalar y usar (Windows, macOS o Linux)

Necesitas [Docker Desktop](https://www.docker.com/products/docker-desktop/) y
[Git](https://git-scm.com/downloads). Ambos son gratuitos.

```bash
git clone https://github.com/estebanp22/postula-ai.git
cd postula-ai
cp .env.example .env          # en Windows PowerShell: copy .env.example .env
```

Abre `.env` y pon un secreto largo en `POSTULA_JWT_SECRET`. Puedes generarlo con:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Luego:

```bash
docker compose up -d --build
```

Abre <http://localhost:8080>, crea tu cuenta y completa tu perfil. Para detenerla:
`docker compose down` (tus datos quedan guardados en el volumen `pgdata`).

### Primeros pasos en la app

1. **Perfil**: escribe palabras clave como `analista de datos, python, power bi`, marca los países
   y sube tu CV en PDF.
2. **Empresas**: pega la página de empleos de empresas que te interesen, por ejemplo
   `https://jobs.lever.co/empresa` o `https://boards.greenhouse.io/empresa`.
3. **Vacantes**: pulsa "Buscar vacantes nuevas", filtra y guarda las que te interesen.
4. **Postulaciones**: mueve cada una de estado a medida que avanzas.

## Desarrollo

Estructura:

```
backend/    FastAPI, SQLAlchemy 2, Alembic, conectores de fuentes
frontend/   Angular 22 (standalone, signals, zoneless)
e2e/        Pruebas de extremo a extremo con Playwright
```

Requisitos: Python 3.12 con [uv](https://docs.astral.sh/uv/), Node 22 y PostgreSQL 16 (o
`docker compose up -d db` exponiendo el puerto).

```bash
# Backend
cd backend
uv sync
export POSTULA_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/postula
uv run alembic upgrade head
uv run uvicorn app.main:app --reload          # http://localhost:8000/docs

# Frontend (con proxy a la API)
cd frontend
npm ci
npm start                                      # http://localhost:4200
```

Pruebas:

```bash
cd backend && uv run pytest                    # requiere la base postula_test
cd frontend && npm test
cd e2e && npm ci && npx playwright install chromium && npx playwright test
```

Nueva migración tras cambiar `app/models.py`:

```bash
uv run alembic revision --autogenerate -m "descripcion"
```

## Reglas del proyecto

- Costo cero: nada de servicios de pago. La IA será local con Ollama (fase 2).
- Nunca se automatizan sitios cuyos términos lo prohíben (LinkedIn, Indeed, Computrabajo…).
- Las vacantes de Remotive se muestran citando a Remotive y enlazando la oferta original.
- La IA nunca inventa datos del perfil.

## Hoja de ruta

1. **Base usable** (esta versión): búsqueda, perfil, CV, seguimiento.
2. **IA local**: requisitos, porcentaje de compatibilidad, CV adaptado y carta con Ollama.
3. **Postulación asistida**: cola de revisión y relleno de formularios con Playwright.
4. **Seguimiento**: búsqueda programada, avisos, métricas e instalación con un comando.
