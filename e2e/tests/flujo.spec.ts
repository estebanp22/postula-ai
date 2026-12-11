import { expect, test } from '@playwright/test';

const unique = () => `${Date.now()}-${Math.floor(Math.random() * 1e6)}`;

test('registro, vacante pegada y seguimiento de la postulación', async ({ page }) => {
  const email = `ana-${unique()}@example.com`;

  await page.goto('/login');
  await page.getByRole('tab', { name: 'Crear cuenta' }).click();
  await page.getByLabel('Correo').fill(email);
  await page.getByLabel('Contraseña').fill('clave-segura-1');
  await page.getByRole('button', { name: 'Crear cuenta' }).click();

  // Tras registrarse llega al perfil.
  await expect(page.getByRole('heading', { name: 'Tu perfil' })).toBeVisible();
  await page.getByLabel('Titular').fill('Analista de datos');
  await page.getByLabel('Palabras clave de búsqueda (separadas por coma)').fill('analista de datos, python');
  await page.getByLabel('País desde donde aplicas').selectOption('CO');
  await page.getByRole('button', { name: 'Guardar perfil' }).click();
  await expect(page.getByRole('status')).toHaveText('Perfil guardado.');

  // Pega una vacante de LinkedIn a mano.
  await page.getByRole('link', { name: 'Vacantes' }).click();
  await page.getByRole('button', { name: 'Pegar vacante' }).click();
  const form = page.getByRole('form', { name: 'Pegar vacante' });
  await form.getByLabel('Enlace').fill(`https://www.linkedin.com/jobs/view/${unique()}`);
  await form.getByLabel('Cargo').fill('Analista de Datos Jr');
  await form.getByLabel('Empresa').fill('Empresa Demo');
  await form.getByLabel('Ubicación').fill('Medellín, Colombia');
  await form.getByLabel('Descripción').fill('SQL, Power BI y Python.');
  await form.getByRole('button', { name: 'Guardar vacante' }).click();
  await expect(page.getByRole('status')).toContainText('Analista de Datos Jr');

  // La encuentra entre las vacantes a las que puede aplicar desde Colombia.
  await page.getByLabel('Buscar').fill('Power BI');
  await page.getByLabel('Dónde').selectOption('true');
  await page.getByRole('button', { name: 'Filtrar' }).click();
  const results = page.getByRole('list', { name: 'Resultados' });
  await expect(results.getByRole('button', { name: /Analista de Datos Jr/ })).toBeVisible();

  // La guarda en postulaciones.
  await page.getByRole('button', { name: 'Guardar en postulaciones' }).click();
  await expect(page.getByRole('status')).toContainText('quedó en tus postulaciones');

  // En el tablero la marca como enviada y revisa el historial.
  await page.getByRole('link', { name: 'Postulaciones' }).click();
  await expect(page.getByRole('region', { name: 'Por revisar' })).toContainText('Analista de Datos Jr');
  await page.getByLabel('Estado de Analista de Datos Jr').selectOption('enviada');
  await expect(page.getByRole('region', { name: 'Enviadas' })).toContainText('Analista de Datos Jr');
  await page.getByRole('button', { name: 'Analista de Datos Jr' }).click();
  const history = page.getByRole('complementary', { name: 'Historial de la postulación' });
  await expect(history.getByRole('listitem')).toHaveCount(2);
  await expect(history).toContainText('Enviada');
});

test('agregar una empresa a vigilar desde su URL de empleos', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('tab', { name: 'Crear cuenta' }).click();
  await page.getByLabel('Correo').fill(`luis-${unique()}@example.com`);
  await page.getByLabel('Contraseña').fill('clave-segura-1');
  await page.getByRole('button', { name: 'Crear cuenta' }).click();
  await expect(page.getByRole('heading', { name: 'Tu perfil' })).toBeVisible();

  await page.getByRole('link', { name: 'Empresas' }).click();
  const slug = `demo${Date.now()}`;
  await page.getByLabel('URL de empleos').fill(`https://jobs.lever.co/${slug}`);
  await page.getByRole('button', { name: 'Agregar' }).click();
  const row = page.getByRole('row', { name: new RegExp(slug) });
  await expect(row).toContainText('Lever');

  await page.getByLabel('URL de empleos').fill('https://www.linkedin.com/company/demo');
  await page.getByRole('button', { name: 'Agregar' }).click();
  await expect(page.getByRole('alert')).toContainText('No reconozco esa URL');
});
