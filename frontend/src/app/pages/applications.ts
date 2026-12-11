import { DatePipe } from '@angular/common';
import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, errorMessage } from '../core/api';
import {
  Application,
  ApplicationDetail,
  ApplicationStatus,
  SOURCE_LABELS,
  STATUS_LABELS,
  STATUSES,
} from '../core/models';

/** Columnas visibles del tablero; los estados finales se agrupan al final. */
const COLUMNS: ApplicationStatus[][] = [
  ['por_revisar', 'aprobada'],
  ['en_cola', 'requiere_accion'],
  ['enviada'],
  ['entrevista', 'oferta'],
  ['rechazada', 'descartada'],
];
const COLUMN_TITLES = ['Por revisar', 'En proceso de envío', 'Enviadas', 'Entrevistas y ofertas', 'Cerradas'];

@Component({
  selector: 'app-applications',
  imports: [FormsModule, DatePipe],
  template: `
    <header class="page-head">
      <div>
        <h1>Postulaciones</h1>
        <p class="muted">{{ items().length }} en seguimiento</p>
      </div>
    </header>
    @if (error()) {
      <p class="error" role="alert">{{ error() }}</p>
    }

    <div class="board">
      @for (col of board(); track col.title) {
        <section class="column" [attr.aria-label]="col.title">
          <h2>{{ col.title }} <span class="count">{{ col.items.length }}</span></h2>
          @for (a of col.items; track a.id) {
            <article class="card app-card" [class.selected]="detail()?.id === a.id">
              <button type="button" class="link" (click)="open(a)">{{ a.job.title }}</button>
              <p class="muted small">{{ a.job.company_name }} · {{ sourceLabel(a.job.source) }}</p>
              <label class="small">
                Estado
                <select [ngModel]="a.status" (ngModelChange)="move(a, $event)" [attr.aria-label]="'Estado de ' + a.job.title">
                  @for (s of statuses; track s) {
                    <option [value]="s">{{ statusLabel(s) }}</option>
                  }
                </select>
              </label>
            </article>
          } @empty {
            <p class="muted small">Vacío</p>
          }
        </section>
      }
    </div>

    @if (detail(); as d) {
      <aside class="card detail" aria-label="Historial de la postulación">
        <div class="page-head">
          <div>
            <h2>{{ d.job.title }}</h2>
            <p class="muted">{{ d.job.company_name }}</p>
          </div>
          <button type="button" (click)="detail.set(null)" aria-label="Cerrar">Cerrar</button>
        </div>
        <p>
          <a [href]="d.job.url" target="_blank" rel="noopener">Ver oferta original</a>
          @if (d.applied_at) {
            · Enviada el {{ d.applied_at | date: 'd MMM y' }}
          }
        </p>
        <label>
          Notas
          <textarea rows="3" [(ngModel)]="notes" name="notes"></textarea>
        </label>
        <div class="row">
          <button type="button" class="primary" (click)="saveNotes(d)">Guardar notas</button>
          <button type="button" class="danger" (click)="remove(d)">Quitar del registro</button>
        </div>
        <h3>Historial</h3>
        <ol class="timeline">
          @for (e of d.events; track e.id) {
            <li>
              <strong>{{ statusLabel(e.status) }}</strong>
              <span class="muted small">{{ e.created_at | date: 'd MMM y, HH:mm' }}</span>
              @if (e.note) {
                <span> · {{ e.note }}</span>
              }
            </li>
          }
        </ol>
      </aside>
    }
  `,
})
export class ApplicationsPage implements OnInit {
  private readonly api = inject(Api);

  readonly statuses = STATUSES;
  readonly items = signal<Application[]>([]);
  readonly detail = signal<ApplicationDetail | null>(null);
  readonly error = signal('');
  notes = '';

  readonly board = computed(() =>
    COLUMNS.map((statuses, i) => ({
      title: COLUMN_TITLES[i],
      items: this.items().filter((a) => statuses.includes(a.status)),
    })),
  );

  ngOnInit(): void {
    this.load();
  }

  statusLabel(s: ApplicationStatus): string {
    return STATUS_LABELS[s];
  }

  sourceLabel(s: string): string {
    return SOURCE_LABELS[s] ?? s;
  }

  load(): void {
    this.api.applications().subscribe({
      next: (items) => this.items.set(items),
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  open(a: Application): void {
    this.api.application(a.id).subscribe({
      next: (d) => {
        this.notes = d.notes;
        this.detail.set(d);
      },
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  move(a: Application, status: ApplicationStatus): void {
    this.api.updateApplication(a.id, { status }).subscribe({
      next: (d) => {
        this.items.update((list) => list.map((x) => (x.id === d.id ? d : x)));
        if (this.detail()?.id === d.id) this.detail.set(d);
      },
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  saveNotes(d: ApplicationDetail): void {
    this.api.updateApplication(d.id, { notes: this.notes }).subscribe({
      next: (updated) => this.detail.set(updated),
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  remove(d: ApplicationDetail): void {
    this.api.deleteApplication(d.id).subscribe({
      next: () => {
        this.detail.set(null);
        this.items.update((list) => list.filter((x) => x.id !== d.id));
      },
      error: (err) => this.error.set(errorMessage(err)),
    });
  }
}
