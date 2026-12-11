import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { CvAuditPanel } from '../components/cv-audit';
import { FactsEditor } from '../components/facts-editor';
import { Api } from '../core/api';
import { AIStatus, Resume } from '../core/models';

@Component({
  selector: 'app-cv',
  imports: [FactsEditor, CvAuditPanel, RouterLink],
  template: `
    <header class="page-head">
      <div>
        <h1>Mi CV</h1>
        <p class="muted">
          Primero registra tus hechos fijos; luego califica tu CV. La IA reescribe y sugiere, pero no
          puede inventar datos.
        </p>
      </div>
    </header>

    @if (ai(); as s) {
      <p [class]="s.available ? 'notice' : 'notice warn'" role="status">
        IA {{ s.provider }}{{ s.model ? ' (' + s.model + ')' : '' }}: {{ s.detail }}
      </p>
    }
    @if (!baseResume()) {
      <p class="notice warn">
        Aún no subes tu CV. Hazlo en <a routerLink="/perfil">Perfil</a>.
      </p>
    }

    <app-facts-editor [resumeId]="baseResume()?.id ?? null" />
    <app-cv-audit [resumeId]="baseResume()?.id ?? null" />
  `,
})
export class CvPage implements OnInit {
  private readonly api = inject(Api);
  readonly resumes = signal<Resume[]>([]);
  readonly ai = signal<AIStatus | null>(null);
  readonly baseResume = computed(() => this.resumes().find((r) => r.is_base) ?? this.resumes()[0] ?? null);

  ngOnInit(): void {
    this.api.resumes().subscribe({ next: (r) => this.resumes.set(r) });
    this.api.aiStatus().subscribe({ next: (s) => this.ai.set(s) });
  }
}
