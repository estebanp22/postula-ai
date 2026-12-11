export interface Job {
  id: number;
  source: string;
  company_name: string;
  title: string;
  location: string;
  countries: string[];
  language: string;
  remote: boolean;
  salary: string;
  url: string;
  apply_url: string;
  published_at: string | null;
  fetched_at: string;
}

export interface JobFit {
  score: number;
  reasons: string[];
  missing: string[];
}

export interface JobListItem extends Job {
  fit: JobFit | null;
}

export interface JobDetail extends Job {
  description: string;
}

export interface JobPage {
  items: JobListItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface JobQuery {
  q?: string;
  countries?: string;
  eligible?: boolean;
  language?: string;
  fits?: boolean;
  sort?: string;
  remote?: boolean | null;
  source?: string;
  since_days?: number | null;
  page?: number;
  page_size?: number;
}

export interface SyncResult {
  source: string;
  fetched: number;
  created: number;
  updated: number;
  duplicates: number;
  errors: string[];
  skipped: string;
  companies_added?: number;
}

export interface SourceInfo {
  source: string;
  kind: 'empresa' | 'busqueda';
  last_run_at: string | null;
  last_error: string;
}

export interface Company {
  id: number;
  name: string;
  ats: string;
  slug: string;
  watch: boolean;
  auto?: boolean;
}

export interface Profile {
  full_name: string;
  headline: string;
  years_experience: number;
  skills: string[];
  languages: string[];
  search_keywords: string[];
  target_countries: string[];
  home_country: string;
  remote_only: boolean;
  min_salary_usd: number | null;
  match_threshold: number;
  daily_limit: number;
  updated_at?: string;
}

export interface Resume {
  id: number;
  name: string;
  file_name: string;
  is_base: boolean;
  created_at: string;
  raw_text: string;
}

export type ApplicationStatus =
  | 'por_revisar'
  | 'aprobada'
  | 'en_cola'
  | 'requiere_accion'
  | 'enviada'
  | 'entrevista'
  | 'oferta'
  | 'rechazada'
  | 'descartada';

export interface ApplicationEvent {
  id: number;
  status: ApplicationStatus;
  note: string;
  created_at: string;
}

export interface Application {
  id: number;
  status: ApplicationStatus;
  level: 'auto' | 'asistido' | 'manual';
  notes: string;
  applied_at: string | null;
  created_at: string;
  updated_at: string;
  job: Job;
}

export interface ApplicationDetail extends Application {
  events: ApplicationEvent[];
}

export const STATUS_LABELS: Record<ApplicationStatus, string> = {
  por_revisar: 'Por revisar',
  aprobada: 'Aprobada',
  en_cola: 'En cola de envío',
  requiere_accion: 'Requiere acción',
  enviada: 'Enviada',
  entrevista: 'Entrevista',
  oferta: 'Oferta',
  rechazada: 'Rechazada',
  descartada: 'Descartada',
};

export const STATUSES = Object.keys(STATUS_LABELS) as ApplicationStatus[];

export const SOURCE_LABELS: Record<string, string> = {
  greenhouse: 'Greenhouse',
  lever: 'Lever',
  ashby: 'Ashby',
  workable: 'Workable',
  remotive: 'Remotive',
  getonboard: 'Get on Board',
  jobicy: 'Jobicy',
  himalayas: 'Himalayas',
  jooble: 'Jooble',
  magneto: 'Magneto',
  correo: 'Alertas por correo',
  linkedin: 'LinkedIn (alerta)',
  indeed: 'Indeed (alerta)',
  computrabajo: 'Computrabajo (alerta)',
  manual: 'Manual',
};

/** Fuentes cuyos términos piden citarlas con un enlace a su sitio. */
export const SOURCE_CREDITS: Record<string, string> = {
  remotive: 'https://remotive.com',
  getonboard: 'https://www.getonbrd.com',
  jobicy: 'https://jobicy.com',
  himalayas: 'https://himalayas.app',
  jooble: 'https://jooble.org',
  magneto: 'https://www.magneto365.com',
};

export const LANGUAGE_LABELS: Record<string, string> = { es: 'Español', en: 'Inglés', pt: 'Portugués' };

export const COUNTRIES: { code: string; name: string }[] = [
  { code: 'CO', name: 'Colombia' },
  { code: 'ES', name: 'España' },
  { code: 'AR', name: 'Argentina' },
  { code: 'CL', name: 'Chile' },
  { code: 'PE', name: 'Perú' },
  { code: 'MX', name: 'México' },
  { code: 'UY', name: 'Uruguay' },
  { code: 'EC', name: 'Ecuador' },
];

export type CefrLevel = 'A1' | 'A2' | 'B1' | 'B2' | 'C1' | 'C2' | 'nativo';
export type SkillLevel = 'basico' | 'intermedio' | 'avanzado' | 'experto';

export interface FactSheet {
  languages: { language: string; level: CefrLevel }[];
  experiences: { company: string; title: string; start: string; end: string | null; location: string }[];
  education: { institution: string; degree: string; field: string; end_year: number | null }[];
  certifications: { name: string; issuer: string; year: number | null }[];
  skills: { name: string; years: number; level: SkillLevel }[];
  total_experience_years?: number;
  updated_at?: string | null;
}

export interface Criterion {
  key: string;
  label: string;
  weight: number;
  score: number;
  detail: string;
}

export interface RedFlag {
  severity: 'alta' | 'media' | 'baja';
  message: string;
  fix: string;
  excerpt: string;
}

export interface ReviewedBullet {
  original: string;
  action: 'dejar' | 'quitar' | 'reescribir' | 'agregar';
  reason: string;
  suggestion: string;
  blocked: string[];
}

export interface CvAudit {
  id: number;
  resume_id: number;
  score: number;
  rules: {
    score: number;
    criteria: Criterion[];
    red_flags: RedFlag[];
    bullets: string[];
    missing_keywords: string[];
    stats: Record<string, number>;
  };
  ai_review: { summary: string; bullets: ReviewedBullet[]; extra_red_flags: string[] } | null;
  ai_model: string;
  ai_error: string;
  created_at: string;
}

export interface AIStatus {
  provider: string;
  model: string;
  available: boolean;
  detail: string;
  can_pull?: boolean;
  pulling?: boolean;
}

export const CEFR_LEVELS: { value: CefrLevel; label: string }[] = [
  { value: 'A1', label: 'A1 · básico' },
  { value: 'A2', label: 'A2 · básico' },
  { value: 'B1', label: 'B1 · intermedio' },
  { value: 'B2', label: 'B2 · intermedio alto' },
  { value: 'C1', label: 'C1 · avanzado' },
  { value: 'C2', label: 'C2 · dominio' },
  { value: 'nativo', label: 'Nativo' },
];

export const SKILL_LEVELS: SkillLevel[] = ['basico', 'intermedio', 'avanzado', 'experto'];

export const emptyFactSheet = (): FactSheet => ({
  languages: [],
  experiences: [],
  education: [],
  certifications: [],
  skills: [],
});

export interface MatchRequirement {
  text: string;
  kind: 'obligatorio' | 'deseable';
  category: 'habilidad' | 'idioma' | 'experiencia' | 'educacion' | 'otro';
  status: 'cumple' | 'parcial' | 'no_cumple';
  evidence: string;
}

export interface JobAnalysis {
  id: number;
  job_id: number;
  match_pct: number;
  requirements: MatchRequirement[];
  strengths: string[];
  gaps: string[];
  language: 'es' | 'en';
  method: 'ia' | 'palabras_clave';
  ai_model: string;
  ai_error: string;
  created_at: string;
}

export interface TailoredCv {
  language: 'es' | 'en';
  headline: string;
  summary: string;
  skills: string[];
  experiences: { company: string; title: string; start: string; end: string | null; bullets: string[] }[];
  education: string[];
  certifications: string[];
  languages: string[];
  blocked: string[];
}

export interface CoverLetter {
  language: 'es' | 'en';
  greeting: string;
  paragraphs: string[];
  closing: string;
  blocked: string[];
}

export interface TailoredDocuments {
  job_id: number;
  cv: TailoredCv | null;
  letter: CoverLetter | null;
  cv_text: string;
  full_name: string;
  contact: string;
  created_at: string | null;
  ai_model: string;
}
