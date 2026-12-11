import { expect, test } from '@playwright/test';

test('guardar una oferta desde el botón del navegador y filtrar por dónde aplicar', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('tab', { name: 'Crear cuenta' }).click();
  await page.getByLabel('Correo').fill(`busca-${Date.now()}@example.com`);
  await page.getByLabel('Contraseña').fill('clave-segura-1');
  await page.getByRole('button', { name: 'Crear cuenta' }).click();
  await expect(page.getByRole('heading', { name: 'Tu perfil' })).toBeVisible();
  await expect(page.getByLabel('País desde donde aplicas')).toHaveValue('CO');

  // Lo que deja el marcador "Guardar en Postula" al pulsarlo en una oferta de LinkedIn.
  const madrid = {
    url: 'https://www.linkedin.com/jobs/view/123456789/',
    title: 'Data Analyst presencial',
    company: 'Acme Madrid',
    location: 'Madrid, España',
    description: 'We are looking for an analyst with experience in SQL',
  };
  await page.goto(`/vacantes#importar=${encodeURIComponent(JSON.stringify(madrid))}`);
  const form = page.getByRole('form', { name: 'Pegar vacante' });
  await expect(form.getByLabel('Cargo')).toHaveValue('Data Analyst presencial');
  await expect(form.getByLabel('Empresa')).toHaveValue('Acme Madrid');
  await form.getByRole('button', { name: 'Guardar vacante' }).click();
  await expect(page.getByRole('status')).toContainText('guardada');

  const bogota = {
    ...madrid,
    url: 'https://co.computrabajo.com/ofertas-de-trabajo/x-1',
    title: 'Analista de datos',
    company: 'Acme',
    location: 'Bogotá, remoto',
    description: 'Buscamos analista con experiencia en SQL para el equipo',
  };
  // El marcador abre una pestaña nueva; aquí se simula cargando la página de nuevo.
  await page.goto('/fuentes');
  await page.goto(`/vacantes#importar=${encodeURIComponent(JSON.stringify(bogota))}`);
  await page.getByRole('form', { name: 'Pegar vacante' }).getByRole('button', { name: 'Guardar vacante' }).click();
  await expect(page.getByRole('status')).toContainText('guardada');

  const results = page.getByRole('list', { name: 'Resultados' });
  await expect(results.getByText('Analista de datos')).toBeVisible();
  await expect(results.getByText('Data Analyst presencial')).toHaveCount(0);

  await page.getByLabel('Mostrar').selectOption('false');
  await page.getByLabel('Dónde').selectOption('false');
  await page.getByRole('button', { name: 'Filtrar' }).click();
  await expect(results.getByText('Data Analyst presencial')).toBeVisible();
  // La vacante en inglés lleva su etiqueta y queda después de las que están en español.
  const english = results.getByRole('listitem').filter({ hasText: 'Data Analyst presencial' });
  await expect(english).toContainText('Inglés');
  const titles = await results.locator('.job-title').allInnerTexts();
  expect(titles.indexOf('Analista de datos')).toBeLessThan(titles.indexOf('Data Analyst presencial'));

  await page.getByRole('link', { name: 'Fuentes' }).click();
  await expect(page.getByRole('heading', { name: 'Fuentes' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Guardar en Postula' })).toHaveAttribute('href', /^javascript:/);
});

test('por defecto solo muestra las vacantes en las que encaja, con su porcentaje', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('tab', { name: 'Crear cuenta' }).click();
  await page.getByLabel('Correo').fill(`encaje-${Date.now()}@example.com`);
  await page.getByLabel('Contraseña').fill('clave-segura-1');
  await page.getByRole('button', { name: 'Crear cuenta' }).click();
  await page.getByLabel('Palabras clave de búsqueda (separadas por coma)').fill('analista de datos');
  await page.getByRole('button', { name: 'Guardar perfil' }).click();
  await expect(page.getByRole('status')).toHaveText('Perfil guardado.');

  const add = async (job: Record<string, string>) => {
    await page.goto('/perfil');
    await page.goto(`/vacantes#importar=${encodeURIComponent(JSON.stringify(job))}`);
    await page.getByRole('form', { name: 'Pegar vacante' }).getByRole('button', { name: 'Guardar vacante' }).click();
    await expect(page.getByRole('status')).toContainText('guardada');
  };
  const stamp = Date.now();
  await add({ url: `https://example.com/a${stamp}`, title: `Analista de datos junior ${stamp}`, company: 'Uno', location: 'Bogotá', description: 'Buscamos analista de datos junior para el equipo' });
  await add({ url: `https://example.com/b${stamp}`, title: `Mesero ${stamp}`, company: 'Dos', location: 'Bogotá', description: 'Atención de mesas en restaurante' });

  const results = page.getByRole('list', { name: 'Resultados' });
  await expect(results.getByText(`Analista de datos junior ${stamp}`)).toBeVisible();
  await expect(results.getByRole('button', { name: new RegExp(`Analista de datos junior ${stamp}`) }).getByLabel(/Encaje \d+%/)).toBeVisible();
  await expect(results.getByText(`Mesero ${stamp}`)).toHaveCount(0);

  await results.getByText(`Analista de datos junior ${stamp}`).click();
  await expect(page.getByLabel('Por qué encaja')).toContainText('El cargo coincide con "analista de datos"');
});
