import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import {
  AIStatus,
  Application,
  CvAudit,
  FactSheet,
  ApplicationDetail,
  ApplicationStatus,
  Company,
  JobAnalysis,
  JobDetail,
  JobPage,
  JobQuery,
  Profile,
  Resume,
  SourceInfo,
  SyncResult,
  TailoredDocuments,
} from './models';

@Injectable({ providedIn: 'root' })
export class Api {
  private readonly http = inject(HttpClient);

  searchJobs(query: JobQuery): Observable<JobPage> {
    let params = new HttpParams();
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== '') {
        params = params.set(key, String(value));
      }
    }
    return this.http.get<JobPage>('/api/jobs', { params });
  }

  getJob(id: number): Observable<JobDetail> {
    return this.http.get<JobDetail>(`/api/jobs/${id}`);
  }

  addManualJob(body: {
    url: string;
    title: string;
    company_name: string;
    description: string;
    location: string;
    remote: boolean;
  }): Observable<JobDetail> {
    return this.http.post<JobDetail>('/api/jobs/manual', body);
  }

  sync(sources?: string[], force = false): Observable<SyncResult[]> {
    return this.http.post<SyncResult[]>('/api/jobs/sync', { sources: sources ?? null, force });
  }

  sources(): Observable<SourceInfo[]> {
    return this.http.get<SourceInfo[]>('/api/jobs/sources');
  }

  companies(): Observable<Company[]> {
    return this.http.get<Company[]>('/api/companies');
  }

  addCompany(url: string, name?: string): Observable<Company> {
    return this.http.post<Company>('/api/companies', { url, name: name || null });
  }

  updateCompany(id: number, patch: Partial<Pick<Company, 'watch' | 'name'>>): Observable<Company> {
    return this.http.patch<Company>(`/api/companies/${id}`, patch);
  }

  deleteCompany(id: number): Observable<void> {
    return this.http.delete<void>(`/api/companies/${id}`);
  }

  profile(): Observable<Profile> {
    return this.http.get<Profile>('/api/profile');
  }

  saveProfile(profile: Profile): Observable<Profile> {
    return this.http.put<Profile>('/api/profile', profile);
  }

  resumes(): Observable<Resume[]> {
    return this.http.get<Resume[]>('/api/resumes');
  }

  uploadResume(file: File, name: string): Observable<Resume> {
    const form = new FormData();
    form.append('file', file);
    form.append('name', name);
    form.append('is_base', 'true');
    return this.http.post<Resume>('/api/resumes', form);
  }

  deleteResume(id: number): Observable<void> {
    return this.http.delete<void>(`/api/resumes/${id}`);
  }

  facts(): Observable<FactSheet> {
    return this.http.get<FactSheet>('/api/facts');
  }

  saveFacts(sheet: FactSheet): Observable<FactSheet> {
    const { total_experience_years: _t, updated_at: _u, ...body } = sheet;
    return this.http.put<FactSheet>('/api/facts', body);
  }

  extractFacts(resumeId: number): Observable<FactSheet> {
    return this.http.post<FactSheet>(`/api/resumes/${resumeId}/extract-facts`, {});
  }

  auditResume(resumeId: number, useAi = true): Observable<CvAudit> {
    return this.http.post<CvAudit>(`/api/resumes/${resumeId}/audit`, {}, { params: { use_ai: useAi } });
  }

  latestAudit(resumeId: number): Observable<CvAudit | null> {
    return this.http.get<CvAudit | null>(`/api/resumes/${resumeId}/audits/latest`);
  }

  analyzeJob(jobId: number): Observable<JobAnalysis> {
    return this.http.post<JobAnalysis>(`/api/jobs/${jobId}/analysis`, {});
  }

  latestAnalysis(jobId: number): Observable<JobAnalysis | null> {
    return this.http.get<JobAnalysis | null>(`/api/jobs/${jobId}/analysis`);
  }

  generateDocuments(jobId: number): Observable<TailoredDocuments> {
    return this.http.post<TailoredDocuments>(`/api/jobs/${jobId}/documents`, {});
  }

  documents(jobId: number): Observable<TailoredDocuments> {
    return this.http.get<TailoredDocuments>(`/api/jobs/${jobId}/documents`);
  }

  aiStatus(): Observable<AIStatus> {
    return this.http.get<AIStatus>('/api/ai/status');
  }

  pullModel(): Observable<AIStatus> {
    return this.http.post<AIStatus>('/api/ai/pull', {});
  }

  applications(): Observable<Application[]> {
    return this.http.get<Application[]>('/api/applications');
  }

  application(id: number): Observable<ApplicationDetail> {
    return this.http.get<ApplicationDetail>(`/api/applications/${id}`);
  }

  createApplication(jobId: number): Observable<ApplicationDetail> {
    return this.http.post<ApplicationDetail>('/api/applications', { job_id: jobId });
  }

  updateApplication(
    id: number,
    patch: { status?: ApplicationStatus; notes?: string; event_note?: string },
  ): Observable<ApplicationDetail> {
    return this.http.patch<ApplicationDetail>(`/api/applications/${id}`, patch);
  }

  deleteApplication(id: number): Observable<void> {
    return this.http.delete<void>(`/api/applications/${id}`);
  }
}

/** Extrae un mensaje legible de un error HTTP de la API. */
export function errorMessage(err: unknown): string {
  const e = err as { status?: number; error?: { detail?: unknown } };
  const detail = e?.error?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0] as { msg?: string; loc?: unknown[] };
    return `${first.loc?.slice(-1)[0] ?? 'dato'}: ${first.msg ?? 'inválido'}`;
  }
  if (e?.status === 0) return 'No hay conexión con la API. ¿Está corriendo el backend?';
  return 'Ocurrió un error inesperado';
}
