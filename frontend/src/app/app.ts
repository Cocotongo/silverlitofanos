import { Component, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { toSignal } from '@angular/core/rxjs-interop';
import { filter, map } from 'rxjs';

import { AccesoService } from './acceso/acceso.service';

interface Version {
  version: number | null;
  commit: string | null;
  fecha: string | null;
  publicado: string | null;
}

const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

/** «2026-12-07 16:25» → «7 dic 2026, 16:25». */
export function fechaCorta(f: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})(?: (\d{2}:\d{2}))?/.exec(f);
  if (!m) return f;
  return `${Number(m[3])} ${MESES[Number(m[2]) - 1]} ${m[1]}${m[4] ? ', ' + m[4] : ''}`;
}

function sinMenu(url: string): boolean {
  return url.startsWith('/aprobar/') || url.startsWith('/entrar');
}

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App {
  /** «SilVer v34 · publicada 7 dic 2026, 16:25»: el número sube con cada PR fusionado. */
  protected version = signal('');
  /** Detalle al pasar el mouse: commit y su fecha. */
  protected detalleVersion = signal('Versión desplegada');
  private router = inject(Router);
  private acceso = inject(AccesoService);
  /** Páginas sin menú: la del cliente (aprobar diseño) y la de entrar. */
  protected publico = toSignal(
    this.router.events.pipe(
      filter((e): e is NavigationEnd => e instanceof NavigationEnd),
      map((e) => sinMenu(e.urlAfterRedirects)),
    ),
    { initialValue: sinMenu(location.pathname) },
  );
  /** Quién está dentro (null si SilVer todavía no tiene cuentas). */
  protected quien = computed(() => this.acceso.estado()?.usuario ?? null);

  protected salir() {
    this.acceso.salir().subscribe(() => this.router.navigate(['/entrar']));
  }

  constructor() {
    // el cliente que abre su liga no necesita (ni puede leer desde internet) la versión
    if (location.pathname.startsWith('/aprobar/')) return;
    inject(HttpClient)
      .get<Version>('/api/version')
      .subscribe({
        next: (v) => {
          if (!v.version) {
            this.version.set('SilVer versión desconocida');
            return;
          }
          const publicado = v.publicado ?? v.fecha;
          this.version.set(`SilVer v${v.version}${publicado ? ' · publicada ' + fechaCorta(publicado) : ''}`);
          this.detalleVersion.set(`Versión ${v.version} · commit ${v.commit} del ${v.fecha}`);
        },
        error: () => this.version.set(''),
      });
  }
}
