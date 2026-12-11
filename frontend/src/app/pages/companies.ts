import { DatePipe } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, errorMessage } from '../core/api';
import { Company, SOURCE_LABELS, SourceInfo } from '../core/models';

@Component({
  selector: 'app-companies',
  imports: [FormsModule, DatePipe],
  template: `
    <header class="page-head">
      <div>
        <h1>Empresas y fuentes</h1>
        <p class="muted">
          Las empresas se agregan solas cuando la búsqueda encuentra una vacante suya publicada en
          Greenhouse, Lever, Ashby o Workable; desde ahí se revisan todas sus vacantes. Si quieres
          vigilar una en particular, también puedes pegar la URL de su página de empleos.
        </p>
      </div>
    </header>

    <form class="card filters" (ngSubmit)="add()" aria-label="Agregar empresa">
      <input name="url" [(ngModel)]="url" placeholder="https://jobs.lever.co/empresa" aria-label="URL de empleos" required />
      <input name="name" [(ngModel)]="name" placeholder="Nombre (opcional)" aria-label="Nombre" />
      <button class="primary" type="submit">Agregar</button>
    </form>
    @if (error()) {
      <p class="error" role="alert">{{ error() }}</p>
    }

    <table class="card table">
      <thead>
        <tr><th>Empresa</th><th>ATS</th><th>Identificador</th><th>Vigilar</th><th></th></tr>
      </thead>
      <tbody>
        @for (c of companies(); track c.id) {
          <tr>
            <td>
              {{ c.name }}
              @if (c.auto) {
                <span class="tag">Agregada sola</span>
              }
            </td>
            <td>{{ label(c.ats) }}</td>
            <td><code>{{ c.slug }}</code></td>
            <td><input type="checkbox" [checked]="c.watch" (change)="toggle(c)" [attr.aria-label]="'Vigilar ' + c.name" /></td>
            <td><button type="button" class="danger" (click)="remove(c)">Quitar</button></td>
          </tr>
        } @empty {
          <tr><td colspan="5" class="muted">Aún no vigilas ninguna empresa.</td></tr>
        }
      </tbody>
    </table>

    <h2>Fuentes</h2>
    <table class="card table">
      <thead><tr><th>Fuente</th><th>Tipo</th><th>Última consulta</th><th>Último error</th></tr></thead>
      <tbody>
        @for (s of sources(); track s.source) {
          <tr>
            <td>{{ label(s.source) }}</td>
            <td>{{ s.kind === 'empresa' ? 'Por empresa' : 'Por palabras clave' }}</td>
            <td>{{ s.last_run_at ? (s.last_run_at | date: 'd MMM, HH:mm') : 'Nunca' }}</td>
            <td class="small">{{ s.last_error || '—' }}</td>
          </tr>
        }
      </tbody>
    </table>
    <p class="muted small">
      LinkedIn, Indeed, Computrabajo, elempleo e InfoJobs no se consultan: sus términos prohíben la
      automatización. Usa "Pegar vacante" en la página de vacantes.
    </p>
  `,
})
export class CompaniesPage implements OnInit {
  private readonly api = inject(Api);

  readonly companies = signal<Company[]>([]);
  readonly sources = signal<SourceInfo[]>([]);
  readonly error = signal('');
  url = '';
  name = '';

  ngOnInit(): void {
    this.load();
  }

  label(s: string): string {
    return SOURCE_LABELS[s] ?? s;
  }

  load(): void {
    this.api.companies().subscribe({
      next: (c) => this.companies.set(c),
      error: (err) => this.error.set(errorMessage(err)),
    });
    this.api.sources().subscribe({ next: (s) => this.sources.set(s) });
  }

  add(): void {
    this.error.set('');
    this.api.addCompany(this.url, this.name).subscribe({
      next: () => {
        this.url = '';
        this.name = '';
        this.load();
      },
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  toggle(c: Company): void {
    this.api.updateCompany(c.id, { watch: !c.watch }).subscribe({
      next: (updated) => this.companies.update((l) => l.map((x) => (x.id === c.id ? updated : x))),
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  remove(c: Company): void {
    this.api.deleteCompany(c.id).subscribe({
      next: () => this.companies.update((l) => l.filter((x) => x.id !== c.id)),
      error: (err) => this.error.set(errorMessage(err)),
    });
  }
}
