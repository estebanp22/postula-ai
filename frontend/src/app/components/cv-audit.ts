import { DatePipe } from '@angular/common';
import { Component, computed, effect, inject, input, signal } from '@angular/core';
import { Api, errorMessage } from '../core/api';
import { CvAudit, ReviewedBullet } from '../core/models';

const ACTION_LABELS: Record<ReviewedBullet['action'], string> = {
  dejar: 'Dejar',
  quitar: 'Quitar',
  reescribir: 'Reescribir',
  agregar: 'Agregar',
};

@Component({
  selector: 'app-cv-audit',
  imports: [DatePipe],
  template: `
    <section class="card stack" aria-label="Calificación del CV">
      <div class="page-head">
        <div>
          <h2>Calificación del CV</h2>
          <p class="muted">
            Lectura ATS, palabras clave, logros medibles, verbos de acción, fórmula XYZ y banderas
            rojas.
          </p>
        </div>
        <button type="button" class="primary" (click)="run()" [disabled]="busy() || !resumeId()">
          {{ busy() ? 'Calificando… (la IA local puede tardar)' : 'Calificar mi CV' }}
        </button>
      </div>

      @if (!resumeId()) {
        <p class="muted">Sube tu CV en PDF en la página de Perfil para calificarlo.</p>
      }
      @if (error()) {
        <p class="error" role="alert">{{ error() }}</p>
      }

      @if (audit(); as a) {
        <div class="score-row">
          <div class="score" [class]="'score ' + band()" role="img" [attr.aria-label]="'Puntaje ' + a.score + ' de 100'">
            {{ a.score }}<span>/100</span>
          </div>
          <div class="criteria">
            @for (c of a.rules.criteria; track c.key) {
              <div class="criterion">
                <div class="row between small">
                  <strong>{{ c.label }}</strong>
                  <span>{{ c.score }}</span>
                </div>
                <div class="bar" aria-hidden="true"><span [style.width.%]="c.score"></span></div>
                <span class="muted small">{{ c.detail }}</span>
              </div>
            }
          </div>
        </div>
        <p class="muted small">Calificado el {{ a.created_at | date: 'd MMM y, HH:mm' }}{{ a.ai_model ? ' · IA: ' + a.ai_model : '' }}</p>

        @if (a.rules.missing_keywords.length) {
          <p><strong>Palabras clave que faltan:</strong> {{ a.rules.missing_keywords.join(', ') }}</p>
        }

        <h3>Banderas rojas</h3>
        @if (allFlags().length) {
          <ul class="flags">
            @for (f of allFlags(); track $index) {
              <li [class]="'flag ' + f.severity">
                <span class="tag">{{ f.severity }}</span>
                <strong>{{ f.message }}</strong>
                @if (f.fix) {
                  <span class="muted"> · {{ f.fix }}</span>
                }
                @if (f.excerpt) {
                  <div class="excerpt small">“{{ f.excerpt }}”</div>
                }
              </li>
            }
          </ul>
        } @else {
          <p class="muted">No se encontraron banderas rojas.</p>
        }

        @if (a.ai_error) {
          <p class="notice warn" role="status">{{ a.ai_error }}</p>
        }
        @if (a.ai_review; as r) {
          <h3>Revisión por viñeta</h3>
          <p>{{ r.summary }}</p>
          <ul class="bullets" aria-label="Revisión por viñeta">
            @for (b of r.bullets; track $index) {
              <li class="card">
                <span [class]="'tag action ' + b.action">{{ actionLabel(b.action) }}</span>
                @if (b.original) {
                  <p class="original">{{ b.original }}</p>
                }
                <p class="muted small">{{ b.reason }}</p>
                @if (b.suggestion) {
                  <p class="suggestion"><strong>Propuesta:</strong> {{ b.suggestion }}</p>
                  @if (b.suggestion.includes('[')) {
                    <p class="muted small">Completa los datos entre corchetes con tus cifras reales.</p>
                  }
                }
                @if (b.blocked.length) {
                  <p class="error small">
                    Propuesta bloqueada porque inventaba datos: {{ b.blocked.join('; ') }}
                  </p>
                }
              </li>
            }
          </ul>
        }
      }
    </section>
  `,
})
export class CvAuditPanel {
  private readonly api = inject(Api);

  readonly resumeId = input<number | null>(null);
  readonly audit = signal<CvAudit | null>(null);
  readonly busy = signal(false);
  readonly error = signal('');

  readonly band = computed(() => {
    const s = this.audit()?.score ?? 0;
    return s >= 80 ? 'good' : s >= 60 ? 'mid' : 'low';
  });

  readonly allFlags = computed(() => {
    const a = this.audit();
    if (!a) return [];
    const extra = (a.ai_review?.extra_red_flags ?? []).map((m) => ({
      severity: 'media' as const,
      message: m,
      fix: '',
      excerpt: '',
    }));
    return [...a.rules.red_flags, ...extra];
  });

  constructor() {
    effect(() => {
      const id = this.resumeId();
      if (id) this.api.latestAudit(id).subscribe({ next: (a) => this.audit.set(a) });
    });
  }

  actionLabel(a: ReviewedBullet['action']): string {
    return ACTION_LABELS[a];
  }

  run(): void {
    const id = this.resumeId();
    if (!id) return;
    this.busy.set(true);
    this.error.set('');
    this.api.auditResume(id).subscribe({
      next: (a) => {
        this.busy.set(false);
        this.audit.set(a);
      },
      error: (err) => {
        this.busy.set(false);
        this.error.set(errorMessage(err));
      },
    });
  }
}
