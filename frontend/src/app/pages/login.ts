import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { errorMessage } from '../core/api';
import { Auth } from '../core/auth';

@Component({
  selector: 'app-login',
  imports: [FormsModule],
  template: `
    <section class="auth-card card">
      <h1>Postula AI</h1>
      <p class="muted">Tu asistente para buscar empleo y seguir tus postulaciones.</p>

      <div class="tabs" role="tablist">
        <button type="button" role="tab" [class.active]="mode() === 'login'" (click)="mode.set('login')">
          Iniciar sesión
        </button>
        <button type="button" role="tab" [class.active]="mode() === 'register'" (click)="mode.set('register')">
          Crear cuenta
        </button>
      </div>

      <form (ngSubmit)="submit()" class="stack">
        <label>
          Correo
          <input name="email" type="email" [(ngModel)]="email" required autocomplete="email" />
        </label>
        <label>
          Contraseña
          <input
            name="password"
            type="password"
            [(ngModel)]="password"
            required
            minlength="8"
            [attr.autocomplete]="mode() === 'login' ? 'current-password' : 'new-password'"
          />
        </label>
        @if (error()) {
          <p class="error" role="alert">{{ error() }}</p>
        }
        <button class="primary" type="submit" [disabled]="busy()">
          {{ mode() === 'login' ? 'Entrar' : 'Crear cuenta' }}
        </button>
      </form>
    </section>
  `,
})
export class LoginPage {
  private readonly auth = inject(Auth);
  private readonly router = inject(Router);

  readonly mode = signal<'login' | 'register'>('login');
  readonly busy = signal(false);
  readonly error = signal('');
  email = '';
  password = '';

  submit(): void {
    this.error.set('');
    if (this.password.length < 8) {
      this.error.set('La contraseña debe tener al menos 8 caracteres');
      return;
    }
    this.busy.set(true);
    const call =
      this.mode() === 'login'
        ? this.auth.login(this.email, this.password)
        : this.auth.register(this.email, this.password);
    call.subscribe({
      next: () => {
        this.busy.set(false);
        void this.router.navigate([this.mode() === 'register' ? '/perfil' : '/vacantes']);
      },
      error: (err) => {
        this.busy.set(false);
        this.error.set(errorMessage(err));
      },
    });
  }
}
