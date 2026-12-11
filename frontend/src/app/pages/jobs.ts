import { DatePipe } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, errorMessage } from '../core/api';
import { JobMatch } from '../components/job-match';
import { Job, JobDetail, JobListItem, LANGUAGE_LABELS, SOURCE_CREDITS, SOURCE_LABELS, SyncResult } from '../core/models';

@Component({
  selector: 'app-jobs',
  imports: [FormsModule, DatePipe, JobMatch],
  template: `
    <header class="page-head">
      <div>
        <h1>Vacantes</h1>
        <p class="muted">{{ total() }} vacantes encontradas</p>
      </div>
      <div class="row">
        <button type="button" (click)="showManual.set(!showManual())">Pegar vacante</button>
        <button type="button" class="primary" (click)="sync()" [disabled]="syncing()">
          {{ syncing() ? 'Buscando en las fuentes…' : 'Buscar vacantes nuevas' }}
        </button>
      </div>
    </header>

    @if (syncResults().length) {
      <section class="card sync-results" aria-label="Resultado de la búsqueda">
        <ul>
          @for (r of syncResults(); track r.source) {
            <li>
              <strong>{{ label(r.source) }}:</strong>
              @if (r.skipped) {
                <span class="muted">{{ r.skipped }}</span>
              } @else {
                {{ r.created }} nuevas, {{ r.updated }} actualizadas, {{ r.duplicates }} duplicadas
                @if (r.companies_added) {
                  · {{ r.companies_added }} empresas agregadas solas
                }
                @if (r.errors.length) {
                  <span class="error">· {{ r.errors.length }} con error</span>
                }
              }
            </li>
          }
        </ul>
      </section>
    }

    @if (showManual()) {
      <form class="card stack" (ngSubmit)="addManual()" aria-label="Pegar vacante">
        <p class="muted">
          Para LinkedIn, Indeed, Computrabajo y similares: copia los datos de la vacante. La app no
          visita esos sitios.
        </p>
        <div class="grid-2">
          <label>Enlace <input name="murl" type="url" [(ngModel)]="manual.url" required /></label>
          <label>Cargo <input name="mtitle" [(ngModel)]="manual.title" required /></label>
          <label>Empresa <input name="mcompany" [(ngModel)]="manual.company_name" required /></label>
          <label>Ubicación <input name="mloc" [(ngModel)]="manual.location" /></label>
        </div>
        <label>Descripción <textarea name="mdesc" rows="5" [(ngModel)]="manual.description"></textarea></label>
        <label class="check"><input type="checkbox" name="mremote" [(ngModel)]="manual.remote" /> Remoto</label>
        <div class="row"><button class="primary" type="submit">Guardar vacante</button></div>
      </form>
    }

    <form class="card filters" (ngSubmit)="search(1)" aria-label="Filtros">
      <input name="q" [(ngModel)]="q" placeholder="Cargo, tecnología o empresa" aria-label="Buscar" />
      <select name="fits" [(ngModel)]="fits" aria-label="Mostrar">
        <option value="true">Solo en las que encajo</option>
        <option value="false">Todas</option>
      </select>
      <select name="eligible" [(ngModel)]="eligible" aria-label="Dónde">
        <option value="true">A las que puedo aplicar</option>
        <option value="false">Todas, de cualquier país</option>
      </select>
      <select name="language" [(ngModel)]="language" aria-label="Idioma">
        <option value="">Español primero</option>
        <option value="es">Solo en español</option>
        <option value="en">Solo en inglés</option>
      </select>
      <select name="remote" [(ngModel)]="remote" aria-label="Modalidad">
        <option value="">Cualquier modalidad</option>
        <option value="true">Remoto</option>
        <option value="false">Presencial o híbrido</option>
      </select>
      <select name="source" [(ngModel)]="source" aria-label="Fuente">
        <option value="">Todas las fuentes</option>
        @for (s of sourceKeys; track s) {
          <option [value]="s">{{ label(s) }}</option>
        }
      </select>
      <button type="submit" class="primary">Filtrar</button>
    </form>

    @if (error()) {
      <p class="error" role="alert">{{ error() }}</p>
    }
    @if (notice()) {
      <p class="notice" role="status">{{ notice() }}</p>
    }

    <div class="split">
      <ul class="job-list" aria-label="Resultados">
        @for (job of jobs(); track job.id) {
          <li>
            <button type="button" class="job-item" [class.selected]="selected()?.id === job.id" (click)="open(job)">
              <span class="row between">
                <span class="job-title">{{ job.title }}</span>
                @if (job.fit) {
                  <span [class]="'fit ' + band(job.fit.score)" [attr.aria-label]="'Encaje ' + job.fit.score + '%'">{{ job.fit.score }}%</span>
                }
              </span>
              <span class="muted">{{ job.company_name }} · {{ job.location || 'Sin ubicación' }}</span>
              <span class="tags">
                @if (job.remote) {
                  <span class="tag ok">Remoto</span>
                }
                @if (job.language && job.language !== 'es') {
                  <span class="tag">{{ languages[job.language] ?? job.language }}</span>
                }
                <span class="tag">{{ label(job.source) }}</span>
                @if (job.published_at) {
                  <span class="tag">{{ job.published_at | date: 'd MMM' }}</span>
                }
              </span>
            </button>
          </li>
        } @empty {
          <li class="empty card">
            @if (fits === 'true') {
              Ninguna vacante pasa tu umbral de encaje. Revisa tus palabras clave y hechos fijos, baja
              el umbral en Perfil o elige "Todas".
            } @else {
              No hay vacantes con esos filtros. Pulsa "Buscar vacantes nuevas".
            }
          </li>
        }
      </ul>

      @if (selected(); as job) {
        <article class="card detail" aria-label="Detalle de la vacante">
          <h2>{{ job.title }}</h2>
          <p class="muted">{{ job.company_name }} · {{ job.location }}</p>
          @if (job.salary) {
            <p><strong>Salario:</strong> {{ job.salary }}</p>
          }
          <div class="row">
            <button type="button" class="primary" (click)="track(job)">Guardar en postulaciones</button>
            <a class="button" [href]="job.url" target="_blank" rel="noopener">Ver oferta original</a>
          </div>
          @if (credits[job.source]; as site) {
            <p class="muted small">Vacante vía <a [href]="site" target="_blank" rel="noopener">{{ label(job.source) }}</a>.</p>
          }
          @if (selectedFit(); as fit) {
            <div class="fit-box" aria-label="Por qué encaja">
              <strong>Encaje rápido: {{ fit.score }}%</strong>
              <ul class="small">
                @for (r of fit.reasons; track r) {
                  <li>{{ r }}</li>
                }
              </ul>
              @if (fit.missing.length) {
                <p class="small muted">Te falta: {{ fit.missing.join(', ') }}</p>
              }
            </div>
          }
          <app-job-match [jobId]="job.id" />
          <pre class="description">{{ job.description || 'Sin descripción' }}</pre>
        </article>
      }
    </div>

    @if (pages() > 1) {
      <nav class="pager" aria-label="Paginación">
        <button type="button" (click)="search(page() - 1)" [disabled]="page() <= 1">Anterior</button>
        <span>Página {{ page() }} de {{ pages() }}</span>
        <button type="button" (click)="search(page() + 1)" [disabled]="page() >= pages()">Siguiente</button>
      </nav>
    }
  `,
})
export class JobsPage implements OnInit {
  private readonly api = inject(Api);

  readonly languages = LANGUAGE_LABELS;
  readonly credits = SOURCE_CREDITS;
  readonly sourceKeys = Object.keys(SOURCE_LABELS);
  readonly jobs = signal<JobListItem[]>([]);
  readonly selectedFit = signal<JobListItem['fit']>(null);
  readonly total = signal(0);
  readonly page = signal(1);
  readonly pages = signal(1);
  readonly selected = signal<JobDetail | null>(null);
  readonly syncing = signal(false);
  readonly syncResults = signal<SyncResult[]>([]);
  readonly showManual = signal(false);
  readonly error = signal('');
  readonly notice = signal('');

  q = '';
  fits = 'true';
  eligible = 'true';
  language = '';
  remote = '';
  source = '';
  manual = { url: '', title: '', company_name: '', location: '', description: '', remote: false };

  ngOnInit(): void {
    this.importFromHash();
    this.search(1);
  }

  /** Datos que deja el botón "Guardar en Postula" del navegador en #importar=… */
  importFromHash(): void {
    const hash = window.location.hash;
    if (!hash.startsWith('#importar=')) return;
    try {
      const data = JSON.parse(decodeURIComponent(hash.slice('#importar='.length)));
      this.manual = {
        url: String(data.url ?? ''),
        title: String(data.title ?? '').slice(0, 300),
        company_name: String(data.company ?? '').slice(0, 200),
        location: String(data.location ?? '').slice(0, 300),
        description: String(data.description ?? ''),
        remote: /remot|remote/i.test(`${data.location ?? ''} ${data.title ?? ''}`),
      };
      this.showManual.set(true);
      this.notice.set('Revisa los datos de la oferta y pulsa "Guardar vacante".');
    } catch {
      this.error.set('No se pudieron leer los datos de la oferta.');
    }
    history.replaceState(null, '', window.location.pathname);
  }

  label(source: string): string {
    return SOURCE_LABELS[source] ?? source;
  }

  search(page: number): void {
    this.error.set('');
    const pageSize = 20;
    this.api
      .searchJobs({
        q: this.q,
        eligible: this.eligible === 'true',
        fits: this.fits === 'true',
        sort: 'encaje',
        language: this.language,
        remote: this.remote === '' ? null : this.remote === 'true',
        source: this.source,
        page,
        page_size: pageSize,
      })
      .subscribe({
        next: (res) => {
          this.jobs.set(res.items);
          this.total.set(res.total);
          this.page.set(res.page);
          this.pages.set(Math.max(1, Math.ceil(res.total / pageSize)));
        },
        error: (err) => this.error.set(errorMessage(err)),
      });
  }

  band(score: number): string {
    return score >= 70 ? 'good' : score >= 45 ? 'mid' : 'low';
  }

  open(job: Job): void {
    this.selectedFit.set((job as JobListItem).fit ?? null);
    this.api.getJob(job.id).subscribe({
      next: (detail) => this.selected.set(detail),
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  sync(): void {
    this.syncing.set(true);
    this.error.set('');
    this.api.sync().subscribe({
      next: (results) => {
        this.syncing.set(false);
        this.syncResults.set(results);
        this.search(1);
      },
      error: (err) => {
        this.syncing.set(false);
        this.error.set(errorMessage(err));
      },
    });
  }

  addManual(): void {
    this.error.set('');
    this.api.addManualJob(this.manual).subscribe({
      next: (job) => {
        this.showManual.set(false);
        this.manual = { url: '', title: '', company_name: '', location: '', description: '', remote: false };
        this.notice.set(`Vacante "${job.title}" guardada.`);
        this.selected.set(job);
        this.selectedFit.set(null);
        this.search(1);
      },
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  track(job: Job): void {
    this.notice.set('');
    this.error.set('');
    this.api.createApplication(job.id).subscribe({
      next: () => this.notice.set(`"${job.title}" quedó en tus postulaciones, en "Por revisar".`),
      error: (err) => this.error.set(errorMessage(err)),
    });
  }
}
