import { DatePipe } from '@angular/common';
import { Component, inject, input, OnInit, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api, errorMessage } from '../core/api';
import { JobDetail, TailoredDocuments } from '../core/models';

type PrintTarget = '' | 'cv' | 'carta';

@Component({
  selector: 'app-documents',
  imports: [DatePipe, RouterLink],
  template: `
    <div class="documents" [attr.data-print]="printing()">
      <header class="page-head no-print">
        <div>
          <a routerLink="/vacantes" class="small">← Vacantes</a>
          <h1>CV y carta para {{ job()?.title || 'la vacante' }}</h1>
          <p class="muted">
            {{ job()?.company_name }} · Se arman desde tu CV base y tus hechos fijos. Lo que la IA
            invente se bloquea y no aparece.
          </p>
        </div>
        <button type="button" class="primary" (click)="generate()" [disabled]="busy()">
          {{ busy() ? 'Generando… (la IA local puede tardar unos minutos)' : docs()?.cv ? 'Generar de nuevo' : 'Generar CV y carta' }}
        </button>
      </header>

      @if (error()) {
        <p class="error no-print" role="alert">{{ error() }}</p>
      }
      @if (notice()) {
        <p class="notice no-print" role="status">{{ notice() }}</p>
      }

      @if (docs(); as d) {
        @if (d.cv; as cv) {
          <div class="row no-print">
            <button type="button" (click)="print('cv')">Descargar CV en PDF</button>
            <button type="button" (click)="print('carta')" [disabled]="!d.letter">Descargar carta en PDF</button>
            <button type="button" (click)="copy(d.cv_text)">Copiar CV como texto</button>
            <span class="muted small">Generado el {{ d.created_at | date: 'd MMM y, HH:mm' }} · IA: {{ d.ai_model }}</span>
          </div>
          @if (hasPlaceholders(d)) {
            <p class="notice warn no-print">
              Donde veas [¿cifra?] pon el dato real o borra la frase antes de enviar. La app no
              inventa cifras.
            </p>
          }
          @if (cv.blocked.length || d.letter?.blocked?.length) {
            <details class="card no-print blocked" open>
              <summary>Se bloquearon {{ cv.blocked.length + (d.letter?.blocked?.length ?? 0) }} frases sin respaldo en tus hechos</summary>
              <ul>
                @for (b of cv.blocked; track $index) {
                  <li>{{ b }}</li>
                }
                @for (b of d.letter?.blocked ?? []; track $index) {
                  <li>Carta: {{ b }}</li>
                }
              </ul>
            </details>
          }

          <article class="sheet sheet-cv" aria-label="CV adaptado">
            <h2 class="cv-name">{{ d.full_name }}</h2>
            <p class="cv-contact">{{ d.contact }}</p>
            @if (cv.headline) {
              <p class="cv-headline">{{ cv.headline }}</p>
            }
            @if (cv.summary) {
              <h3>{{ en(cv) ? 'Summary' : 'Perfil' }}</h3>
              <p>{{ cv.summary }}</p>
            }
            <h3>{{ en(cv) ? 'Experience' : 'Experiencia' }}</h3>
            @for (e of cv.experiences; track $index) {
              <div class="cv-job">
                <div class="row between">
                  <strong>{{ e.title }} · {{ e.company }}</strong>
                  <span>{{ e.start }} – {{ e.end }}</span>
                </div>
                <ul>
                  @for (b of e.bullets; track $index) {
                    <li>{{ b }}</li>
                  }
                </ul>
              </div>
            }
            @if (cv.skills.length) {
              <h3>{{ en(cv) ? 'Skills' : 'Habilidades' }}</h3>
              <p>{{ cv.skills.join(' · ') }}</p>
            }
            @if (cv.education.length) {
              <h3>{{ en(cv) ? 'Education' : 'Educación' }}</h3>
              @for (x of cv.education; track $index) {
                <p>{{ x }}</p>
              }
            }
            @if (cv.certifications.length) {
              <h3>{{ en(cv) ? 'Certifications' : 'Certificaciones' }}</h3>
              @for (x of cv.certifications; track $index) {
                <p>{{ x }}</p>
              }
            }
            @if (cv.languages.length) {
              <h3>{{ en(cv) ? 'Languages' : 'Idiomas' }}</h3>
              <p>{{ cv.languages.join(' · ') }}</p>
            }
          </article>
        }

        @if (d.letter; as letter) {
          <article class="sheet sheet-letter" aria-label="Carta de presentación">
            <p>{{ letter.greeting }}</p>
            @for (p of letter.paragraphs; track $index) {
              <p>{{ p }}</p>
            }
            <p class="closing">{{ letter.closing }}</p>
          </article>
        }

        @if (!d.cv && !busy()) {
          <p class="card muted no-print">
            Aún no hay documentos para esta vacante. Necesitas tu CV base (Perfil), tus empleos en
            Hechos fijos (Mi CV) y la IA activa.
          </p>
        }
      }
    </div>
  `,
})
export class DocumentsPage implements OnInit {
  private readonly api = inject(Api);

  /** Viene de la ruta /vacantes/:id/documentos. */
  readonly id = input.required<string>();
  readonly job = signal<JobDetail | null>(null);
  readonly docs = signal<TailoredDocuments | null>(null);
  readonly busy = signal(false);
  readonly error = signal('');
  readonly notice = signal('');
  readonly printing = signal<PrintTarget>('');

  ngOnInit(): void {
    const id = Number(this.id());
    this.api.getJob(id).subscribe({
      next: (j) => this.job.set(j),
      error: (err) => this.error.set(errorMessage(err)),
    });
    this.api.documents(id).subscribe({
      next: (d) => this.docs.set(d),
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  en(cv: { language: string }): boolean {
    return cv.language === 'en';
  }

  hasPlaceholders(d: TailoredDocuments): boolean {
    const text = d.cv_text + (d.letter?.paragraphs.join(' ') ?? '');
    return text.includes('[¿');
  }

  generate(): void {
    this.busy.set(true);
    this.error.set('');
    this.notice.set('');
    this.api.generateDocuments(Number(this.id())).subscribe({
      next: (d) => {
        this.busy.set(false);
        this.docs.set(d);
      },
      error: (err) => {
        this.busy.set(false);
        this.error.set(errorMessage(err));
      },
    });
  }

  /** Imprime solo un documento; en el diálogo del navegador se elige "Guardar como PDF". */
  print(target: PrintTarget): void {
    this.printing.set(target);
    setTimeout(() => {
      window.print();
      this.printing.set('');
    });
  }

  copy(text: string): void {
    navigator.clipboard?.writeText(text).then(
      () => this.notice.set('CV copiado. Pégalo en el formulario de la empresa.'),
      () => this.error.set('No se pudo copiar; selecciona el texto a mano.'),
    );
  }
}
