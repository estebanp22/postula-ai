import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { FactsEditor } from './facts-editor';
import { emptyFactSheet } from '../core/models';

describe('FactsEditor', () => {
  it('envía fin vacío como null y no manda campos calculados', async () => {
    TestBed.configureTestingModule({
      imports: [FactsEditor],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    const http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(FactsEditor);
    fixture.detectChanges();
    http.expectOne('/api/facts').flush({ ...emptyFactSheet(), total_experience_years: 0, updated_at: null });

    const editor = fixture.componentInstance;
    editor.addExperience();
    const sheet = editor.sheet();
    sheet.experiences[0] = { company: 'Acme', title: 'Analista', start: '2022-01', end: '', location: '' };
    editor.save();

    const req = http.expectOne('/api/facts');
    expect(req.request.method).toBe('PUT');
    expect(req.request.body.experiences[0].end).toBeNull();
    expect('total_experience_years' in req.request.body).toBe(false);
    req.flush({ ...req.request.body, total_experience_years: 4 });
    expect(editor.notice()).toBe('Hechos fijos guardados.');
    http.verify();
  });
});
