import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Api, errorMessage } from './api';

describe('Api', () => {
  let api: Api;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    api = TestBed.inject(Api);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('omite filtros vacíos al buscar', () => {
    api.searchJobs({ q: 'python', countries: '', remote: true, source: '', page: 2 }).subscribe();
    const req = http.expectOne((r) => r.url === '/api/jobs');
    expect(req.request.params.keys().sort()).toEqual(['page', 'q', 'remote']);
    expect(req.request.params.get('remote')).toBe('true');
    req.flush({ items: [], total: 0, page: 2, page_size: 20 });
  });

  it('crea una postulación con el id de la vacante', () => {
    api.createApplication(7).subscribe();
    const req = http.expectOne('/api/applications');
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({ job_id: 7 });
    req.flush({});
  });
});

describe('errorMessage', () => {
  it('usa el detalle de la API', () => {
    expect(errorMessage({ error: { detail: 'Ya existe' } })).toBe('Ya existe');
  });

  it('resume errores de validación', () => {
    const err = { error: { detail: [{ loc: ['body', 'password'], msg: 'muy corta' }] } };
    expect(errorMessage(err)).toBe('password: muy corta');
  });

  it('explica cuando no hay conexión', () => {
    expect(errorMessage({ status: 0 })).toContain('No hay conexión');
  });
});
