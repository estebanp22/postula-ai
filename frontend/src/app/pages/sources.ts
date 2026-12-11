import { DatePipe } from '@angular/common';
import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { DomSanitizer, SafeUrl } from '@angular/platform-browser';
import { Api, errorMessage } from '../core/api';
import { SOURCE_LABELS, SourceInfo } from '../core/models';

export interface AlertLink {
  platform: string;
  keyword: string;
  place: string;
  url: string;
}

const PLACES = [
  { name: 'Colombia', linkedin: 'Colombia', indeed: 'co', computrabajo: 'co', remote: false },
  { name: 'Remoto LATAM', linkedin: 'Latinoamérica', indeed: '', computrabajo: '', remote: true },
  { name: 'Remoto España', linkedin: 'España', indeed: 'es', computrabajo: '', remote: true },
];

/** Enlaces de búsqueda de cada plataforma, para abrirlos y pulsar "Crear alerta". */
export function alertLinks(keywords: string[]): AlertLink[] {
  const out: AlertLink[] = [];
  for (const keyword of keywords) {
    const q = encodeURIComponent(keyword);
    for (const place of PLACES) {
      const remote = place.remote ? '&f_WT=2' : '';
      out.push({
        platform: 'LinkedIn',
        keyword,
        place: place.name,
        url: `https://www.linkedin.com/jobs/search/?keywords=${q}&location=${encodeURIComponent(place.linkedin)}${remote}`,
      });
      if (place.indeed) {
        const l = place.remote ? 'remoto' : '';
        out.push({
          platform: 'Indeed',
          keyword,
          place: place.name,
          url: `https://${place.indeed}.indeed.com/jobs?q=${q}${l ? '&l=' + l : ''}`,
        });
      }
      if (place.computrabajo) {
        const slug = keyword
          .normalize('NFD')
          .replace(/[̀-ͯ]/g, '')
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, '-')
          .replace(/^-|-$/g, '');
        out.push({
          platform: 'Computrabajo',
          keyword,
          place: place.name,
          url: `https://${place.computrabajo}.computrabajo.com/trabajo-de-${slug}`,
        });
      }
    }
  }
  return out;
}

/**
 * Marcador del navegador: toma la oferta que tienes abierta (datos estructurados JobPosting si
 * la página los trae; si no, el título y el texto seleccionado) y abre Postula con el
 * formulario de "Pegar vacante" lleno. No envía nada a ningún servidor externo.
 */
export function bookmarklet(appOrigin: string): string {
  const code = `(()=>{let p=null;for(const s of document.querySelectorAll('script[type="application/ld+json"]')){try{let d=JSON.parse(s.textContent);for(const x of [].concat(d['@graph']||d)){if(x&&x['@type']==='JobPosting')p=x}}catch(e){}}
const t=s=>(s||'').toString().replace(/<[^>]+>/g,' ').replace(/\\s+/g,' ').trim();
const h=document.querySelector('h1');const sel=t(getSelection());
const loc=p&&p.jobLocation?[].concat(p.jobLocation).map(l=>l.address?[l.address.addressLocality,l.address.addressCountry].filter(Boolean).join(', '):'').join('; '):'';
const o=p?(p.hiringOrganization||{}):{};
const data={url:location.href.split('?')[0].split('#')[0],title:t(p&&p.title)||t(h&&h.innerText)||document.title,company:t(o.name||''),location:loc+(p&&p.jobLocationType==='TELECOMMUTE'?' (remoto)':''),description:(sel||t(p&&p.description)||t(document.body.innerText)).slice(0,8000)};
window.open('${appOrigin}/vacantes#importar='+encodeURIComponent(JSON.stringify(data)),'_blank');})();`;
  return 'javascript:' + encodeURIComponent(code.replace(/\n/g, ''));
}

export const GMAIL_FILTER_FROM =
  'from:(jobalerts-noreply@linkedin.com OR indeed.com OR indeedemail.com OR computrabajo.com OR magneto365.com)';
export const GMAIL_FILTER_SUBJECT =
  'subject:(empleo OR empleos OR vacante OR vacantes OR trabajo OR job OR jobs OR alerta)';

@Component({
  selector: 'app-sources',
  imports: [DatePipe],
  template: `
    <header class="page-head">
      <div>
        <h1>Fuentes</h1>
        <p class="muted">
          La app busca sola cada pocas horas. Aquí ves cada fuente y configuras las que necesitan
          un paso tuyo.
        </p>
      </div>
    </header>
    @if (error()) {
      <p class="error" role="alert">{{ error() }}</p>
    }
    @if (notice()) {
      <p class="notice" role="status">{{ notice() }}</p>
    }

    <section class="card stack" aria-label="Estado de las fuentes">
      <h2>Estado</h2>
      <table class="reqs">
        <thead><tr><th>Fuente</th><th>Última búsqueda</th><th>Resultado</th></tr></thead>
        <tbody>
          @for (s of sources(); track s.source) {
            <tr>
              <td>{{ label(s.source) }}</td>
              <td>{{ s.last_run_at ? (s.last_run_at | date: 'd MMM, HH:mm') : 'Aún no' }}</td>
              <td class="small">{{ s.last_error ? 'Con errores: ' + s.last_error.slice(0, 160) : s.last_run_at ? 'Bien' : '' }}</td>
            </tr>
          }
        </tbody>
      </table>
    </section>

    <section class="card stack" aria-label="Botón del navegador">
      <h2>Botón "Guardar en Postula"</h2>
      <p>
        Arrastra este botón a tu barra de marcadores. Cuando veas una oferta en LinkedIn, Indeed,
        Computrabajo o cualquier sitio, púlsalo: se abre Postula con los datos de la oferta para
        guardarla. Si seleccionas el texto de la oferta antes de pulsarlo, se usa ese texto.
      </p>
      <p><a class="button primary" [href]="bookmarkletUrl()" (click)="$event.preventDefault()">Guardar en Postula</a></p>
    </section>

    <section class="card stack" aria-label="Alertas por correo">
      <h2>Alertas por correo de LinkedIn, Indeed y Computrabajo</h2>
      <ol class="steps">
        <li>
          Abre cada enlace de la lista (con tu sesión iniciada) y pulsa
          <strong>"Crear alerta"</strong> o <strong>"Activar alerta de empleo"</strong>, con
          frecuencia diaria. Mejor muchas alertas concretas que pocas amplias: cada correo trae un
          número limitado de ofertas.
        </li>
        <li>
          En Gmail, crea un filtro (Configuración → Filtros → Crear filtro) con estos datos y
          marca <em>Omitir bandeja de entrada</em> y <em>Aplicar la etiqueta</em>
          <code>Postula/Alertas</code>:
          <div class="copy-row">
            <code>{{ filterFrom }}</code>
            <button type="button" (click)="copy(filterFrom)">Copiar remitentes</button>
          </div>
          <div class="copy-row">
            <code>{{ filterSubject }}</code>
            <button type="button" (click)="copy(filterSubject)">Copiar asunto</button>
          </div>
        </li>
        <li>
          Activa la verificación en dos pasos de Google y crea una
          <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noopener">contraseña de aplicación</a>.
          Ponla en el archivo <code>.env</code> como <code>POSTULA_IMAP_USER</code> y
          <code>POSTULA_IMAP_PASSWORD</code> y reinicia la app. Solo se lee esa etiqueta, sin
          marcar nada como leído.
        </li>
      </ol>
      @if (links().length) {
        <table class="reqs">
          <thead><tr><th>Plataforma</th><th>Búsqueda</th><th>Lugar</th><th></th></tr></thead>
          <tbody>
            @for (l of links(); track l.url) {
              <tr>
                <td>{{ l.platform }}</td>
                <td>{{ l.keyword }}</td>
                <td>{{ l.place }}</td>
                <td><a [href]="l.url" target="_blank" rel="noopener">Abrir y crear alerta</a></td>
              </tr>
            }
          </tbody>
        </table>
      } @else {
        <p class="muted">Escribe tus palabras clave en Perfil para ver aquí los enlaces de alertas.</p>
      }
    </section>

    <section class="card stack" aria-label="Jooble">
      <h2>Jooble (opcional)</h2>
      <p>
        Reúne ofertas de muchas bolsas de Colombia, España, Argentina, Chile y Perú. Pide gratis
        una clave por país en <a href="https://jooble.org/api/about" target="_blank" rel="noopener">jooble.org/api/about</a>
        (llega a tu correo) y ponla en <code>.env</code>, por ejemplo
        <code>POSTULA_JOOBLE_KEYS={{ '{' }}"co":"tu-clave","es":"otra-clave"{{ '}' }}</code>. Cada clave
        permite 100 consultas al día; la app usa como mucho 16.
      </p>
    </section>
  `,
})
export class SourcesPage implements OnInit {
  private readonly api = inject(Api);
  private readonly sanitizer = inject(DomSanitizer);

  readonly sources = signal<SourceInfo[]>([]);
  readonly keywords = signal<string[]>([]);
  readonly links = computed(() => alertLinks(this.keywords()));
  readonly error = signal('');
  readonly notice = signal('');
  readonly filterFrom = GMAIL_FILTER_FROM;
  readonly filterSubject = GMAIL_FILTER_SUBJECT;
  readonly bookmarkletUrl = computed<SafeUrl>(() =>
    this.sanitizer.bypassSecurityTrustUrl(bookmarklet(window.location.origin)),
  );

  ngOnInit(): void {
    this.api.sources().subscribe({
      next: (s) => this.sources.set(s),
      error: (err) => this.error.set(errorMessage(err)),
    });
    this.api.profile().subscribe({
      next: (p) => this.keywords.set(p.search_keywords),
      error: (err) => this.error.set(errorMessage(err)),
    });
  }

  label(source: string): string {
    return SOURCE_LABELS[source] ?? source;
  }

  copy(text: string): void {
    navigator.clipboard?.writeText(text).then(
      () => this.notice.set('Copiado.'),
      () => this.error.set('No se pudo copiar; selecciona el texto a mano.'),
    );
  }
}
