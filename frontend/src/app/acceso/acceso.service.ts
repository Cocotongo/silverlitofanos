import { HttpClient, HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { Observable, catchError, firstValueFrom, of, tap, throwError } from 'rxjs';

export interface Quien {
  usuario: string;
  nombre: string;
}

export interface EstadoSesion {
  /** Ya hay cuentas: hace falta entrar. */
  requiere: boolean;
  usuario: Quien | null;
}

@Injectable({ providedIn: 'root' })
export class AccesoService {
  private http = inject(HttpClient);
  /** null = todavía no se pregunta al servidor. */
  readonly estado = signal<EstadoSesion | null>(null);

  cargar(): Observable<EstadoSesion> {
    return this.http.get<EstadoSesion>('/api/auth/sesion').pipe(tap((e) => this.estado.set(e)));
  }

  entrar(usuario: string, clave: string) {
    return this.http
      .post<Quien>('/api/auth/entrar', { usuario, clave })
      .pipe(tap((u) => this.estado.set({ requiere: true, usuario: u })));
  }

  salir() {
    return this.http.post<void>('/api/auth/salir', {}).pipe(
      catchError(() => of(undefined)), // aunque falle, se olvida aquí
      tap(() => this.estado.set({ requiere: true, usuario: null })),
    );
  }

  /** La sesión venció en el servidor (otra pestaña salió, se cerró desde la terminal…). */
  perdida() {
    const e = this.estado();
    this.estado.set({ requiere: true, usuario: null });
    return e;
  }
}

/** Rutas internas: sin sesión (y si ya hay cuentas) mandan a /entrar y regresan después. */
export const conSesion: CanActivateFn = async (_ruta, estado) => {
  const acceso = inject(AccesoService);
  const router = inject(Router);
  let e = acceso.estado();
  if (!e) {
    // sin conexión no se bloquea la app: cada pantalla muestra su propio error
    e = await firstValueFrom(acceso.cargar().pipe(catchError(() => of({ requiere: false, usuario: null }))));
  }
  return !e.requiere || e.usuario ? true : router.createUrlTree(['/entrar'], { queryParams: { volver: estado.url } });
};

/** Si la API responde 401 a media sesión, manda a /entrar sin perder la pantalla en la que estaba. */
export const interceptorSesion: HttpInterceptorFn = (req, next) => {
  const acceso = inject(AccesoService);
  const router = inject(Router);
  return next(req).pipe(
    catchError((err: unknown) => {
      if (err instanceof HttpErrorResponse && err.status === 401 && !req.url.startsWith('/api/auth/')) {
        acceso.perdida();
        const actual = router.url;
        if (!actual.startsWith('/entrar') && !actual.startsWith('/aprobar/')) {
          router.navigate(['/entrar'], { queryParams: { volver: actual } });
        }
      }
      return throwError(() => err);
    }),
  );
};

/** Solo rutas internas como destino al volver (nada de ligas a otros sitios). */
export function destinoSeguro(volver: string | null | undefined): string {
  return volver && volver.startsWith('/') && !volver.startsWith('//') && !volver.startsWith('/entrar')
    ? volver
    : '/ordenes';
}

