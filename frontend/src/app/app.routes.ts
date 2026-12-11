import { Routes } from '@angular/router';
import { authGuard } from './core/auth';

export const routes: Routes = [
  { path: 'login', loadComponent: () => import('./pages/login').then((m) => m.LoginPage) },
  {
    path: '',
    canActivate: [authGuard],
    children: [
      { path: 'vacantes', loadComponent: () => import('./pages/jobs').then((m) => m.JobsPage) },
      {
        path: 'vacantes/:id/documentos',
        loadComponent: () => import('./pages/documents').then((m) => m.DocumentsPage),
      },
      {
        path: 'postulaciones',
        loadComponent: () => import('./pages/applications').then((m) => m.ApplicationsPage),
      },
      {
        path: 'empresas',
        loadComponent: () => import('./pages/companies').then((m) => m.CompaniesPage),
      },
      { path: 'fuentes', loadComponent: () => import('./pages/sources').then((m) => m.SourcesPage) },
      { path: 'cv', loadComponent: () => import('./pages/cv').then((m) => m.CvPage) },
      { path: 'perfil', loadComponent: () => import('./pages/profile').then((m) => m.ProfilePage) },
      { path: '', pathMatch: 'full', redirectTo: 'vacantes' },
    ],
  },
  { path: '**', redirectTo: '' },
];
