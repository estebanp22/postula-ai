import { DatePipe } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, errorMessage } from '../core/api';
import { COUNTRIES, Profile, Resume } from '../core/models';

const split = (text: string): string[] =>
  text
    .split(/[,\n]/)
    .map((s) => s.trim())
    .filter(Boolean);

@Component({
  selector: 'app-profile',
  imports: [FormsModule, DatePipe],
  template: `
    <header class="page-head">
      <div>
        <h1>Tu perfil</h1>
        <p class="muted">Define qué buscas. Las palabras clave guían la búsqueda en Remotive y Get on Board.</p>
      </div>
    </header>

    @if (profile(); as p) {
      <form class="card stack" (ngSubmit)="save()" aria-label="Perfil">
        <div class="grid-2">
          <label>Nombre <input name="full_name" [(ngModel)]="p.full_name" /></label>
          <label>Titular <input name="headline" [(ngModel)]="p.headline" placeholder="Analista de datos" /></label>
          <label>
            Años de experiencia
            <input name="years" type="number" min="0" max="60" [(ngModel)]="p.years_experience" />
          </label>
          <label>
            Salario mínimo (USD/mes)
            <input name="salary" type="number" min="0" [(ngModel)]="p.min_salary_usd" />
          </label>
        </div>
        <label>
          Palabras clave de búsqueda (separadas por coma)
          <input name="keywords" [(ngModel)]="keywords" placeholder="analista de datos, python, power bi" />
        </label>
        <label>
          Habilidades (separadas por coma)
          <textarea name="skills" rows="2" [(ngModel)]="skills"></textarea>
        </label>
        <label>Idiomas (separados por coma) <input name="langs" [(ngModel)]="languages" /></label>
        <fieldset>
          <legend>Países objetivo</legend>
          <div class="row wrap">
            @for (c of countries; track c.code) {
              <label class="check">
                <input type="checkbox" [checked]="p.target_countries.includes(c.code)" (change)="toggleCountry(c.code)" />
                {{ c.name }}
              </label>
            }
          </div>
        </fieldset>
        <label class="check"><input type="checkbox" name="remote_only" [(ngModel)]="p.remote_only" /> Solo remoto</label>
        <div class="grid-2">
          <label>
            Umbral de compatibilidad (%)
            <input name="threshold" type="number" min="0" max="100" [(ngModel)]="p.match_threshold" />
          </label>
          <label>
            Límite diario de envíos automáticos
            <input name="limit" type="number" min="0" max="200" [(ngModel)]="p.daily_limit" />
          </label>
        </div>
        @if (message()) {
          <p class="notice" role="status">{{ message() }}</p>
        }
        @if (error()) {
          <p class="error" role="alert">{{ error() }}</p>
        }
        <div class="row"><button class="primary" type="submit">Guardar perfil</button></div>
      </form>
    }

    <section class="card stack" aria-label="Hoja de vida">
      <h2>Hoja de vida</h2>
      <p class="muted">Sube tu CV en PDF con texto seleccionable. Será la base para adaptarlo a cada vacante.</p>
      <div class="row">
        <input type="file" accept="application/pdf" (change)="upload($event)" aria-label="Subir CV en PDF" />
      </div>
      @for (r of resumes(); track r.id) {
        <details>
          <summary>
            {{ r.name }} · {{ r.file_name }} · {{ r.created_at | date: 'd MMM y' }}
            @if (r.is_base) {
              <span class="tag ok">Base</span>
            }
          </summary>
          <pre class="description">{{ r.raw_text }}</pre>
          <button type="button" class="danger" (click)="removeResume(r)">Eliminar</button>
        </details>
      }
    </section>
  `,
})
export class ProfilePage implements OnInit {
  private readonly api = inject(Api);

  readonly countries = COUNTRIES;
  readonly profile = signal<Profile | null>(null);
  readonly resumes = signal<Resume[]>([]);
  readonly message = signal('');
  readonly error = signal('');
  keywords = '';
  skills = '';
  languages = '';

  ngOnInit(): void {
    this.api.profile().subscribe({
      next: (p) => {
        this.keywords = p.search_keywords.join(', ');
        this.skills = p.skills.join(', ');
        this.languages = p.languages.join(', ');
        this.profile.set(p);
      },
      error: (err) => this.error.set(errorMessage(err)),
    });
    this.loadResumes();
  }

  loadResumes(): void {
    this.api.resumes().subscribe({ next: (r) => this.resumes.set(r) });
  }

  toggleCountry(code: string): void {
    const p = this.profile();
    if (!p) return;
    const set = new Set(p.target_countries);
    if (set.has(code)) set.delete(code);
    else set.add(code);
    this.profile.set({ ...p, target_countries: [...set] });
  }

  save(): void {
    const p = this.profile();
    if (!p) return;
    this.message.set('');
    this.error.set('');
    const body: Profile = {
      ...p,
      search_keywords: split(this.keywords),
      skills: split(this.skills),
      languages: split(this.languages),
    };
    this.api.saveProfile(body).subscribe({
      next: (saved) => {
        this.profile.set(saved);
        this.message.set('Perfil guardado.');
      },
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  upload(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    this.error.set('');
    this.api.uploadResume(file, 'CV base').subscribe({
      next: () => {
        input.value = '';
        this.loadResumes();
      },
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  removeResume(r: Resume): void {
    this.api.deleteResume(r.id).subscribe({ next: () => this.loadResumes() });
  }
}
