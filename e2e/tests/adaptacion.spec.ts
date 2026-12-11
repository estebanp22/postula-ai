import { expect, test } from '@playwright/test';

test('compatibilidad por vacante sin IA y página de documentos', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('tab', { name: 'Crear cuenta' }).click();
  await page.getByLabel('Correo').fill(`match-${Date.now()}@example.com`);
  await page.getByLabel('Contraseña').fill('clave-segura-1');
  await page.getByRole('button', { name: 'Crear cuenta' }).click();
  await expect(page.getByRole('heading', { name: 'Tu perfil' })).toBeVisible();

  await page.getByRole('link', { name: 'Vacantes' }).click();
  await page.getByRole('button', { name: 'Pegar vacante' }).click();
  const form = page.getByRole('form', { name: 'Pegar vacante' });
  await form.getByLabel('Enlace').fill('https://www.linkedin.com/jobs/view/987');
  await form.getByLabel('Cargo').fill('Analista de datos');
  await form.getByLabel('Empresa').fill('Acme');
  await form.getByLabel('Descripción').fill('Buscamos analista con SQL y Power BI. Inglés B2.');
  await form.getByRole('button', { name: 'Guardar vacante' }).click();

  const match = page.getByRole('region', { name: 'Compatibilidad' });
  await match.getByRole('button', { name: 'Analizar compatibilidad' }).click();
  await expect(match.getByRole('img', { name: /Compatibilidad \d+%/ })).toBeVisible();
  await expect(match).toContainText('Comparación por palabras clave');
  await expect(match).toContainText('power bi');
  await expect(match).toContainText('No tienes este idioma registrado');

  await match.getByRole('link', { name: 'CV y carta para esta vacante' }).click();
  await expect(page.getByRole('heading', { name: 'CV y carta para Analista de datos' })).toBeVisible();
  await expect(page.getByText('Aún no hay documentos para esta vacante')).toBeVisible();
  await page.getByRole('button', { name: 'Generar CV y carta' }).click();
  await expect(page.getByRole('alert')).toHaveText('Primero sube tu CV base en tu perfil');
});
