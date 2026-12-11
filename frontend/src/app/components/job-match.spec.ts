import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { JobAnalysis } from '../core/models';
import { band, JobMatch } from './job-match';

const ANALYSIS: JobAnalysis = {
  id: 1,
  job_id: 5,
  match_pct: 60,
  requirements: [
    { text: 'SQL', kind: 'obligatorio', category: 'habilidad', status: 'cumple', evidence: '' },
    { text: 'Inglés B2', kind: 'obligatorio', category: 'idioma', status: 'parcial', evidence: 'Tu nivel: B1' },
  ],
  strengths: ['SQL'],
  gaps: ['Inglés B2'],
  language: 'es',
  method: 'palabras_clave',
  ai_model: '',
  ai_error: 'La IA no está disponible',
  created_at: '2026-12-11T10:00:00Z',
};

describe('band', () => {
  it('clasifica el porcentaje por color', () => {
    expect(band(80)).toBe('good');
    expect(band(50)).toBe('mid');
    expect(band(10)).toBe('low');
  });
});

describe('JobMatch', () => {
  it('carga el último análisis y lanza uno nuevo', async () => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    const http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(JobMatch);
    fixture.componentRef.setInput('jobId', 5);
    fixture.detectChanges();
    await fixture.whenStable();
    http.expectOne('/api/jobs/5/analysis').flush(null);
    fixture.detectChanges();
    const el: HTMLElement = fixture.nativeElement;
    expect(el.textContent).toContain('Analizar compatibilidad');

    fixture.componentInstance.run();
    const req = http.expectOne((r) => r.method === 'POST' && r.url === '/api/jobs/5/analysis');
    req.flush(ANALYSIS);
    fixture.detectChanges();
    expect(el.textContent).toContain('60');
    expect(el.textContent).toContain('Parcial');
    expect(el.textContent).toContain('Tu nivel: B1');
    expect(el.textContent).toContain('palabras clave');
    http.verify();
  });
});
