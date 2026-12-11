export interface Job {
  id: number;
  source: string;
  company_name: string;
  title: string;
  location: string;
  countries: string[];
  remote: boolean;
  salary: string;
  url: string;
  apply_url: string;
  published_at: string | null;
  fetched_at: string;
}

export interface JobDetail extends Job {
  description: string;
}

export interface JobPage {
  items: Job[];
  total: number;
  page: number;
  page_size: number;
}

export interface JobQuery {
  q?: string;
  countries?: string;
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
}

export interface Profile {
  full_name: string;
  headline: string;
  years_experience: number;
  skills: string[];
  languages: string[];
  search_keywords: string[];
  target_countries: string[];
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
  manual: 'Manual',
};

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
