# Postula AI

Asistente personal de búsqueda de empleo. Busca vacantes de desarrollo y análisis de datos en
fuentes con acceso abierto, te deja pegar las de LinkedIn o Computrabajo, y registra cada
postulación con su historial. Corre completo en tu computador y no cuesta nada.

> Estado: **fase 2 completa** (calificación del CV, compatibilidad por vacante, CV adaptado y carta
> con IA local). La postulación asistida llega en la fase 3.

## Qué hace hoy

- Cuentas de usuario: cada persona tiene su perfil y sus postulaciones.
- Perfil con palabras clave, país desde donde aplicas, habilidades y carga del CV en PDF.
- **Búsqueda automática**: cada 6 h (configurable) la app busca sola con tus palabras clave, sin
  que tengas que agregar empresas, y no repite vacantes entre fuentes:

  | Fuente | Cómo se consulta |
  | --- | --- |
  | Get on Board, Remotive, Jobicy, Himalayas | API pública por palabras clave, sin registro |
  | Jooble (opcional) | API gratuita con una clave por país (Colombia, España, Argentina…) |
  | Magneto | Su sitemap de vacantes; se abren solo las que coinciden, como mucho 40 cada 12 h |
  | Greenhouse, Lever, Ashby, Workable | Por empresa. Las empresas **se agregan solas** cuando una vacante encontrada lleva a su tablero; también puedes pegar una a mano |
  | LinkedIn, Indeed, Computrabajo | **Alertas por correo**: la app lee la etiqueta de Gmail donde tu filtro guarda las alertas |

- La app **nunca** entra a LinkedIn, Indeed, Computrabajo, elempleo ni InfoJobs: sus términos
  prohíben automatizarlos y bloquean la cuenta. Sus vacantes llegan por tus alertas de correo o
  con el botón **"Guardar en Postula"** (un marcador del navegador que guarda en un clic la
  oferta que tienes abierta). La página **Fuentes** trae los enlaces para crear las alertas, el
  filtro de Gmail listo para copiar y el botón.
- Sin filtro por países: por defecto ves las vacantes **a las que puedes aplicar** desde tu país
  (las de tu país y las remotas abiertas a LATAM o a todo el mundo), estén donde estén. Las
  remotas que piden vivir en otro país (p. ej. "Remote - USA") se ocultan.
- Cada vacante lleva su idioma y **las que están en español salen primero**.
- **Solo ves en las que encajas**: cada vacante nueva se califica sola, sin IA, contra tu CV,
  tus hechos fijos y tus palabras clave: cargo (con sinónimos, p. ej. "BI Analyst" para
  "analista de datos"), tecnologías que tienes y te faltan, seniority y años que piden, e inglés.
  Un "Senior 8+ años" o un inglés muy por encima del tuyo quedan con puntaje bajo. Por defecto se
  muestran las que pasan tu umbral (Perfil, 60 %), ordenadas por encaje y con los motivos; luego
  puedes pedir el análisis con IA de cada una.
- **IA local o en la nube**: si el modelo local no está descargado, en "Mi CV" hay un botón para
  descargarlo. Con `POSTULA_GROQ_API_KEY` puesta, la app usa Groq cuando la IA local no está
  lista; con `POSTULA_AI_PROVIDER=groq` usa siempre Groq.
- Filtros por texto, dónde aplicar, idioma, modalidad remota y fuente.
- Tablero de postulaciones con estados (por revisar, enviada, entrevista, oferta…) e historial.
- **Mi CV**:
  - *Hechos fijos*: idiomas con nivel MCER, empleos con fechas, estudios, certificaciones y años
    por tecnología. La IA puede sugerirlos desde tu CV, pero solo se guardan cuando los revisas.
  - *Calificación*: puntaje de 0 a 100 por lectura ATS, palabras clave, logros medibles, verbos de
    acción, fórmula XYZ, extensión y banderas rojas (datos personales, frases genéricas, funciones
    en vez de logros, huecos laborales…).
  - *Revisión por viñeta con IA*: dejar, quitar, reescribir o agregar, con la propuesta reescrita.
  - *Validador de límites*: toda propuesta se compara con tus hechos fijos y tu CV. Se bloquea si
    sube tu nivel de idioma, suma años, agrega tecnologías que no tienes o inventa cifras. Donde
    falta una cifra, la IA deja `[¿cifra?]` para que pongas el dato real.
- **Por cada vacante**:
  - *Compatibilidad en %*: lista de requisitos (obligatorios y deseables) con cumple, parcial o no
    cumple, y la evidencia de tu CV. Idiomas y años se comprueban siempre contra tus hechos fijos,
    diga lo que diga la IA. Sin IA se usa una comparación por palabras clave.
  - *CV adaptado*: parte de tu CV base y de tus hechos fijos. Empresas, cargos, fechas, estudios,
    certificaciones e idiomas salen tal cual de la ficha; la IA solo elige qué destacar, ordena y
    redacta con las palabras de la vacante. Lo que no pase el validador se bloquea y se lista.
  - *Carta de presentación* en el idioma de la vacante, con las mismas reglas.
  - Descarga en PDF (botón "Descargar CV en PDF", y en el diálogo de impresión eliges "Guardar
    como PDF") o copia del CV en texto para formularios.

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

La primera vez se descarga el modelo de IA (unos 5 GB); puedes ver el avance con
`docker compose logs -f ollama-init`. Abre <http://localhost:8080>, crea tu cuenta y completa tu
perfil. Para detenerla:
`docker compose down` (tus datos quedan guardados en el volumen `pgdata`).

### IA local

| Equipo | Configuración en `.env` |
| --- | --- |
| 32 GB de RAM sin GPU | `POSTULA_OLLAMA_MODEL=qwen3:8b` (predeterminado) |
| 16 GB de RAM | `POSTULA_OLLAMA_MODEL=qwen3:4b` |
| GPU NVIDIA (por ejemplo RTX 3050) | además: `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d` (requiere el soporte de GPU de Docker Desktop) |
| Sin IA local | `POSTULA_AI_PROVIDER=groq` y una clave gratuita en `POSTULA_GROQ_API_KEY`; tu CV sale a los servidores de Groq |

Sin IA, la calificación por reglas sigue funcionando.

### Primeros pasos en la app

1. **Perfil**: escribe palabras clave como `analista de datos, python, power bi`, elige el país
   desde donde aplicas y sube tu CV en PDF.
2. **Empresas** (opcional): se agregan solas; pega una a mano solo si quieres vigilarla.
3. **Fuentes**: crea las alertas de LinkedIn, Indeed y Computrabajo, el filtro de Gmail y
   arrastra el botón "Guardar en Postula" a tu barra de marcadores. Si quieres Jooble, pide sus
   claves. Configura el correo y Jooble en `.env` (ver `.env.example`).
4. **Vacantes**: la búsqueda corre sola; "Buscar vacantes nuevas" la lanza en el momento.
5. **Mi CV**: registra tus hechos fijos y pulsa "Calificar mi CV".
6. **Vacante**: ábrela, pulsa "Analizar compatibilidad" y luego "CV y carta para esta vacante".
7. **Postulaciones**: mueve cada una de estado a medida que avanzas.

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

- Costo cero: nada de servicios de pago. La IA es local con Ollama; Groq gratis es opcional.
- Nunca se automatizan sitios cuyos términos lo prohíben (LinkedIn, Indeed, Computrabajo…).
- Las vacantes de Remotive se muestran citando a Remotive y enlazando la oferta original.
- La IA nunca inventa datos del perfil.

## Hoja de ruta

1. **Base usable**: búsqueda, perfil, CV, seguimiento.
2. **IA local** (esta versión): calificación del CV, compatibilidad, CV adaptado y carta.
3. **Postulación asistida**: cola de revisión y relleno de formularios con Playwright.
4. **Seguimiento**: búsqueda programada, avisos, métricas e instalación con un comando.
