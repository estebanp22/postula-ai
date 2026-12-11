import { Component, inject, input, OnInit, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, errorMessage } from '../core/api';
import { CEFR_LEVELS, emptyFactSheet, FactSheet, SKILL_LEVELS } from '../core/models';

@Component({
  selector: 'app-facts-editor',
  imports: [FormsModule],
  template: `
    <section class="card stack" aria-label="Hechos fijos">
      <div class="page-head">
        <div>
          <h2>Hechos fijos</h2>
          <p class="muted">
            Lo que la IA nunca puede cambiar al adaptar tu CV: niveles de idioma, empleos y fechas,
            títulos, certificaciones y años por tecnología.
          </p>
        </div>
        @if (resumeId()) {
          <button type="button" (click)="extract()" [disabled]="busy()">
            {{ busy() ? 'Leyendo tu CV…' : 'Sugerir desde mi CV' }}
          </button>
        }
      </div>

      <h3>Idiomas</h3>
      @for (l of sheet().languages; track $index) {
        <div class="row fact-row">
          <input [(ngModel)]="l.language" [name]="'lang' + $index" placeholder="Inglés" aria-label="Idioma" />
          <select [(ngModel)]="l.level" [name]="'lvl' + $index" [attr.aria-label]="'Nivel de ' + l.language">
            @for (c of cefr; track c.value) {
              <option [value]="c.value">{{ c.label }}</option>
            }
          </select>
          <button type="button" class="ghost" (click)="remove('languages', $index)" aria-label="Quitar idioma">✕</button>
        </div>
      }
      <div><button type="button" (click)="addLanguage()">Agregar idioma</button></div>

      <h3>Experiencia</h3>
      @for (e of sheet().experiences; track $index) {
        <div class="row fact-row wrap">
          <input [(ngModel)]="e.title" [name]="'title' + $index" placeholder="Cargo" aria-label="Cargo" />
          <input [(ngModel)]="e.company" [name]="'company' + $index" placeholder="Empresa" aria-label="Empresa" />
          <input type="month" [(ngModel)]="e.start" [name]="'start' + $index" aria-label="Inicio" />
          <input type="month" [(ngModel)]="e.end" [name]="'end' + $index" aria-label="Fin (vacío si es el actual)" />
          <button type="button" class="ghost" (click)="remove('experiences', $index)" aria-label="Quitar empleo">✕</button>
        </div>
      }
      <div><button type="button" (click)="addExperience()">Agregar empleo</button></div>

      <h3>Habilidades</h3>
      @for (s of sheet().skills; track $index) {
        <div class="row fact-row">
          <input [(ngModel)]="s.name" [name]="'skill' + $index" placeholder="SQL" aria-label="Habilidad" />
          <label class="inline small">
            Años
            <input type="number" min="0" step="0.5" [(ngModel)]="s.years" [name]="'years' + $index" [attr.aria-label]="'Años de ' + s.name" />
          </label>
          <select [(ngModel)]="s.level" [name]="'slvl' + $index" [attr.aria-label]="'Nivel de ' + s.name">
            @for (lv of skillLevels; track lv) {
              <option [value]="lv">{{ lv }}</option>
            }
          </select>
          <button type="button" class="ghost" (click)="remove('skills', $index)" aria-label="Quitar habilidad">✕</button>
        </div>
      }
      <div><button type="button" (click)="addSkill()">Agregar habilidad</button></div>

      <h3>Educación</h3>
      @for (ed of sheet().education; track $index) {
        <div class="row fact-row wrap">
          <input [(ngModel)]="ed.degree" [name]="'degree' + $index" placeholder="Título" aria-label="Título" />
          <input [(ngModel)]="ed.institution" [name]="'inst' + $index" placeholder="Institución" aria-label="Institución" />
          <input type="number" [(ngModel)]="ed.end_year" [name]="'eyear' + $index" placeholder="Año" aria-label="Año de grado" />
          <button type="button" class="ghost" (click)="remove('education', $index)" aria-label="Quitar estudio">✕</button>
        </div>
      }
      <div><button type="button" (click)="addEducation()">Agregar estudio</button></div>

      <h3>Certificaciones</h3>
      @for (c of sheet().certifications; track $index) {
        <div class="row fact-row wrap">
          <input [(ngModel)]="c.name" [name]="'cert' + $index" placeholder="Certificación" aria-label="Certificación" />
          <input [(ngModel)]="c.issuer" [name]="'issuer' + $index" placeholder="Entidad" aria-label="Entidad" />
          <input type="number" [(ngModel)]="c.year" [name]="'cyear' + $index" placeholder="Año" aria-label="Año de certificación" />
          <button type="button" class="ghost" (click)="remove('certifications', $index)" aria-label="Quitar certificación">✕</button>
        </div>
      }
      <div><button type="button" (click)="addCertification()">Agregar certificación</button></div>

      @if (notice()) {
        <p class="notice" role="status">{{ notice() }}</p>
      }
      @if (error()) {
        <p class="error" role="alert">{{ error() }}</p>
      }
      <div class="row">
        <button type="button" class="primary" (click)="save()">Guardar hechos fijos</button>
        @if (sheet().total_experience_years) {
          <span class="muted small">Experiencia total: {{ sheet().total_experience_years }} años</span>
        }
      </div>
    </section>
  `,
})
export class FactsEditor implements OnInit {
  private readonly api = inject(Api);

  readonly resumeId = input<number | null>(null);
  readonly saved = output<FactSheet>();

  readonly cefr = CEFR_LEVELS;
  readonly skillLevels = SKILL_LEVELS;
  readonly sheet = signal<FactSheet>(emptyFactSheet());
  readonly busy = signal(false);
  readonly notice = signal('');
  readonly error = signal('');

  ngOnInit(): void {
    this.api.facts().subscribe({
      next: (s) => this.sheet.set(s),
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  private mutate(fn: (s: FactSheet) => void): void {
    const copy = structuredClone(this.sheet());
    fn(copy);
    this.sheet.set(copy);
  }

  addLanguage(): void {
    this.mutate((s) => s.languages.push({ language: '', level: 'B1' }));
  }
  addExperience(): void {
    this.mutate((s) => s.experiences.push({ company: '', title: '', start: '', end: null, location: '' }));
  }
  addSkill(): void {
    this.mutate((s) => s.skills.push({ name: '', years: 0, level: 'intermedio' }));
  }
  addEducation(): void {
    this.mutate((s) => s.education.push({ institution: '', degree: '', field: '', end_year: null }));
  }
  addCertification(): void {
    this.mutate((s) => s.certifications.push({ name: '', issuer: '', year: null }));
  }
  remove(key: 'languages' | 'experiences' | 'skills' | 'education' | 'certifications', i: number): void {
    this.mutate((s) => (s[key] as unknown[]).splice(i, 1));
  }

  extract(): void {
    const id = this.resumeId();
    if (!id) return;
    this.busy.set(true);
    this.error.set('');
    this.api.extractFacts(id).subscribe({
      next: (s) => {
        this.busy.set(false);
        this.sheet.set(s);
        this.notice.set('Sugerencia cargada desde tu CV. Revísala y corrige antes de guardar.');
      },
      error: (err) => {
        this.busy.set(false);
        this.error.set(errorMessage(err));
      },
    });
  }

  save(): void {
    this.error.set('');
    this.notice.set('');
    const s = structuredClone(this.sheet());
    s.experiences.forEach((e) => (e.end = e.end || null));
    s.education.forEach((e) => (e.end_year = e.end_year || null));
    s.certifications.forEach((c) => (c.year = c.year || null));
    this.api.saveFacts(s).subscribe({
      next: (res) => {
        this.sheet.set(res);
        this.notice.set('Hechos fijos guardados.');
        this.saved.emit(res);
      },
      error: (err) => this.error.set(errorMessage(err)),
    });
  }
}
