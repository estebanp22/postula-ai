import { Component, computed, effect, inject, input, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api, errorMessage } from '../core/api';
import { JobAnalysis, MatchRequirement } from '../core/models';

export const STATUS_LABELS: Record<MatchRequirement['status'], string> = {
  cumple: 'Cumple',
  parcial: 'Parcial',
  no_cumple: 'No cumple',
};

/** Banda de color para un porcentaje: verde desde 70, amarillo desde 45. */
export function band(pct: number): 'good' | 'mid' | 'low' {
  return pct >= 70 ? 'good' : pct >= 45 ? 'mid' : 'low';
}

@Component({
  selector: 'app-job-match',
  imports: [RouterLink],
  template: `
    <section class="match stack" aria-label="Compatibilidad">
      <div class="row between">
        <h3>Compatibilidad</h3>
        <div class="row">
          <button type="button" (click)="run()" [disabled]="busy()">
            {{ busy() ? 'Analizando…' : analysis() ? 'Volver a analizar' : 'Analizar compatibilidad' }}
          </button>
          <a class="button primary" [routerLink]="['/vacantes', jobId(), 'documentos']">CV y carta para esta vacante</a>
        </div>
      </div>
      @if (error()) {
        <p class="error" role="alert">{{ error() }}</p>
      }
      @if (analysis(); as a) {
        <div class="row">
          <div [class]="'score small-score ' + color()" role="img" [attr.aria-label]="'Compatibilidad ' + a.match_pct + '%'">
            {{ a.match_pct }}<span>%</span>
          </div>
          <p class="muted small">
            {{ a.method === 'ia' ? 'Análisis con IA (' + a.ai_model + ')' : 'Comparación por palabras clave' }}.
            Idiomas y años se comprueban siempre contra tus hechos fijos.
          </p>
        </div>
        @if (a.ai_error) {
          <p class="notice warn small">{{ a.ai_error }}</p>
        }
        <table class="reqs">
          <thead>
            <tr><th>Requisito</th><th>Tipo</th><th>Estado</th></tr>
          </thead>
          <tbody>
            @for (r of a.requirements; track $index) {
              <tr>
                <td>
                  {{ r.text }}
                  @if (r.evidence) {
                    <div class="muted small">{{ r.evidence }}</div>
                  }
                </td>
                <td class="small">{{ r.kind }}</td>
                <td><span [class]="'tag status ' + r.status">{{ labels[r.status] }}</span></td>
              </tr>
            } @empty {
              <tr><td colspan="3" class="muted">No se detectaron requisitos en la descripción.</td></tr>
            }
          </tbody>
        </table>
        @if (a.gaps.length) {
          <p class="small"><strong>Brechas:</strong> {{ a.gaps.join(', ') }}</p>
        }
      }
    </section>
  `,
})
export class JobMatch {
  private readonly api = inject(Api);

  readonly jobId = input.required<number>();
  readonly analysis = signal<JobAnalysis | null>(null);
  readonly busy = signal(false);
  readonly error = signal('');
  readonly labels = STATUS_LABELS;
  readonly color = computed(() => band(this.analysis()?.match_pct ?? 0));

  constructor() {
    effect(() => {
      const id = this.jobId();
      this.analysis.set(null);
      this.error.set('');
      this.api.latestAnalysis(id).subscribe({
        next: (a) => this.analysis.set(a),
        error: (err) => this.error.set(errorMessage(err)),
      });
    });
  }

  run(): void {
    this.busy.set(true);
    this.error.set('');
    this.api.analyzeJob(this.jobId()).subscribe({
      next: (a) => {
        this.busy.set(false);
        this.analysis.set(a);
      },
      error: (err) => {
        this.busy.set(false);
        this.error.set(errorMessage(err));
      },
    });
  }
}
