import { alertLinks, bookmarklet, GMAIL_FILTER_FROM } from './sources';

describe('alertLinks', () => {
  it('arma búsquedas por plataforma y lugar', () => {
    const links = alertLinks(['Analista de datos']);
    const linkedin = links.filter((l) => l.platform === 'LinkedIn');
    expect(linkedin.length).toBe(3);
    expect(linkedin[1].url).toContain('keywords=Analista%20de%20datos');
    expect(linkedin[1].url).toContain('f_WT=2');
    expect(links.find((l) => l.platform === 'Computrabajo')?.url).toBe(
      'https://co.computrabajo.com/trabajo-de-analista-de-datos',
    );
    expect(links.filter((l) => l.platform === 'Indeed').map((l) => l.url)).toEqual([
      'https://co.indeed.com/jobs?q=Analista%20de%20datos',
      'https://es.indeed.com/jobs?q=Analista%20de%20datos&l=remoto',
    ]);
  });
});

describe('bookmarklet', () => {
  it('abre la app con la oferta en el fragmento', () => {
    const code = decodeURIComponent(bookmarklet('http://localhost:8080').slice('javascript:'.length));
    expect(code).toContain("'http://localhost:8080/vacantes#importar='");
    expect(code).toContain('JobPosting');
    expect(() => new Function(code)).not.toThrow();
  });

  it('el filtro de Gmail incluye las tres plataformas', () => {
    for (const p of ['linkedin', 'indeed', 'computrabajo']) expect(GMAIL_FILTER_FROM).toContain(p);
  });
});
