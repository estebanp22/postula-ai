import { expect, test } from '@playwright/test';

/** PDF mínimo válido con una línea de texto por cada elemento de `lines`. */
function makePdf(lines: string[]): Buffer {
  const ops = lines.map((l, i) => `BT /F1 10 Tf 20 ${780 - i * 14} Td (${l}) Tj ET`).join('\n');
  const objects = [
    '<</Type/Catalog/Pages 2 0 R>>',
    '<</Type/Pages/Kids[3 0 R]/Count 1>>',
    '<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>',
    `<</Length ${ops.length}>>stream\n${ops}\nendstream`,
    '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>',
  ];
  let out = '%PDF-1.4\n';
  const offsets: number[] = [];
  objects.forEach((o, i) => {
    offsets.push(out.length);
    out += `${i + 1} 0 obj\n${o}\nendobj\n`;
  });
  const xref = out.length;
  out += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  out += offsets.map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('');
  out += `trailer<</Size ${objects.length + 1}/Root 1 0 R>>\nstartxref\n${xref}\n%%EOF`;
  return Buffer.from(out, 'latin1');
}

test('hechos fijos y calificación del CV sin IA', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('tab', { name: 'Crear cuenta' }).click();
  await page.getByLabel('Correo').fill(`cv-${Date.now()}@example.com`);
  await page.getByLabel('Contraseña').fill('clave-segura-1');
  await page.getByRole('button', { name: 'Crear cuenta' }).click();
  await expect(page.getByRole('heading', { name: 'Tu perfil' })).toBeVisible();

  await page.getByLabel('Palabras clave de búsqueda (separadas por coma)').fill('SQL, Power BI');
  await page.getByRole('button', { name: 'Guardar perfil' }).click();
  await expect(page.getByRole('status')).toHaveText('Perfil guardado.');

  await page.getByLabel('Subir CV en PDF').setInputFiles({
    name: 'cv.pdf',
    mimeType: 'application/pdf',
    buffer: makePdf([
      'Juan Perez - juanito_1234@mail.com',
      'Estado civil: soltero',
      'Perfil: persona proactiva con trabajo en equipo',
      'EXPERIENCIA',
      '- Responsable de hacer reportes en Excel para ventas',
      '- Apoyo en tareas administrativas del area comercial',
    ]),
  });
  await expect(page.getByText('CV base · cv.pdf')).toBeVisible();

  await page.getByRole('link', { name: 'Mi CV' }).click();
  await expect(page.getByRole('heading', { name: 'Mi CV' })).toBeVisible();
  await expect(page.getByRole('status').first()).toContainText('IA off');

  const facts = page.getByRole('region', { name: 'Hechos fijos' });
  await facts.getByRole('button', { name: 'Agregar idioma' }).click();
  await facts.getByLabel('Idioma', { exact: true }).fill('Inglés');
  await facts.getByLabel('Nivel de Inglés').selectOption('B1');
  await facts.getByRole('button', { name: 'Guardar hechos fijos' }).click();
  await expect(facts.getByRole('status')).toHaveText('Hechos fijos guardados.');

  const audit = page.getByRole('region', { name: 'Calificación del CV' });
  await audit.getByRole('button', { name: 'Calificar mi CV' }).click();
  await expect(audit.getByRole('img', { name: /Puntaje \d+ de 100/ })).toBeVisible();
  await expect(audit).toContainText('Describe funciones en vez de logros');
  await expect(audit).toContainText('datos personales innecesarios');
  await expect(audit).toContainText('Palabras clave que faltan: SQL, Power BI');
  await expect(audit).toContainText('se muestran solo las reglas');

  // Al recargar se conserva la última calificación y los hechos.
  await page.reload();
  await expect(audit.getByRole('img', { name: /Puntaje/ })).toBeVisible();
  await expect(facts.getByLabel('Nivel de Inglés')).toHaveValue('B1');
});
