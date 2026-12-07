import { Component, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { toSignal } from '@angular/core/rxjs-interop';
import { filter, map } from 'rxjs';

interface Version {
  version: number | null;
  commit: string | null;
  fecha: string | null;
}

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App {
  /** «SilVer v12 · abc1234 · 2026-11-20 18:00»: sube con cada PR fusionado. */
  protected version = signal('');
  /** Página pública para el cliente (aprobar diseño): sin menú ni versión. */
  protected publico = toSignal(
    inject(Router).events.pipe(
      filter((e): e is NavigationEnd => e instanceof NavigationEnd),
      map((e) => e.urlAfterRedirects.startsWith('/aprobar/')),
    ),
    { initialValue: location.pathname.startsWith('/aprobar/') },
  );

  constructor() {
    // el cliente que abre su liga no necesita (ni puede leer desde internet) la versión
    if (location.pathname.startsWith('/aprobar/')) return;
    inject(HttpClient)
      .get<Version>('/api/version')
      .subscribe({
        next: (v) =>
          this.version.set(
            v.version ? `SilVer v${v.version} · ${v.commit} · ${v.fecha}` : 'SilVer versión desconocida',
          ),
        error: () => this.version.set(''),
      });
  }
}
