import { defineConfig, devices } from '@playwright/test';

// Base de datos exclusiva para e2e; se recrea con las migraciones en cada corrida.
const databaseUrl =
  process.env.POSTULA_DATABASE_URL ??
  'postgresql+psycopg://postgres:postgres@localhost:5432/postula_e2e';

export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: 'http://localhost:4200',
    trace: 'retain-on-failure',
    locale: 'es-CO',
  },
  projects: [
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        // Localmente se puede usar el Chrome instalado: PW_CHANNEL=chrome
        channel: process.env.PW_CHANNEL || undefined,
      },
    },
  ],
  webServer: [
    {
      command:
        'uv run alembic downgrade base && uv run alembic upgrade head && uv run uvicorn app.main:app --port 8000',
      cwd: '../backend',
      url: 'http://localhost:8000/api/health',
      env: {
        POSTULA_DATABASE_URL: databaseUrl,
        POSTULA_JWT_SECRET: 'e2e-secreto-de-al-menos-32-bytes!!',
        POSTULA_AI_PROVIDER: 'off',
        POSTULA_AUTO_SYNC_HOURS: '0',
      },
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: 'npm start -- --port 4200',
      cwd: '../frontend',
      url: 'http://localhost:4200',
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
    },
  ],
});
