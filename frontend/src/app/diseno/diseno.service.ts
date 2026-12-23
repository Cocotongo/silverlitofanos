import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';

import { Partida } from '../partidas/partidas.service';

export type EstadoVersion = 'enviada' | 'aprobada' | 'cambios' | 'reemplazada';

export const TEXTO_VERSION: Record<EstadoVersion, string> = {
  enviada: 'Esperando al cliente',
  aprobada: 'Aprobada',
  cambios: 'Pidió cambios',
  reemplazada: 'Reemplazada',
};

export interface Version {
  id: number;
  partida_id: number;
  numero: number;
  estado: EstadoVersion;
  token: string;
  archivo: string;
  comentario: string;
  respondida_por: '' | 'cliente' | 'taller';
  creado: string;
  respondida_en: string | null;
  config: Record<string, unknown>;
  resumen: Record<string, unknown>;
}

/** Lo que ve el cliente en la liga pública (sin precios ni teléfono). */
export interface DisenoPublico {
  cliente: string;
  folio: string;
  producto: string;
  numero: number;
  estado: EstadoVersion;
  comentario: string;
  respondida_en: string | null;
  ultima: boolean;
  /** Hay copia ligera del modelo para girarlo (versiones antiguas no la tienen). */
  modelo_3d: boolean;
  /** Fotos de ángulos disponibles, en orden: frente, tres_cuartos, lado, arriba. */
  angulos: string[];
}

@Injectable({ providedIn: 'root' })
export class DisenoService {
  private http = inject(HttpClient);
  private api = '/api';

  listar(partidaId: number) {
    return this.http.get<Version[]>(`${this.api}/partidas/${partidaId}/versiones`);
  }

  enviar(partidaId: number) {
    return this.http.post<Version>(`${this.api}/partidas/${partidaId}/versiones`, {});
  }

  aprobarEnTaller(partidaId: number, numero: number) {
    return this.http.post<Partida>(`${this.api}/partidas/${partidaId}/versiones/${numero}/aprobar`, {});
  }

  urlPrevia(partidaId: number, numero: number) {
    return `${this.api}/partidas/${partidaId}/versiones/${numero}/previa`;
  }

  urlDescarga(partidaId: number, numero: number) {
    return `${this.api}/partidas/${partidaId}/versiones/${numero}/descarga`;
  }

  /** Dirección pública configurada en el servidor (SILVER_URL_PUBLICA); null = la de este navegador. */
  private urlPublica = signal<string | null>(null);
  private urlPedida = false;

  /** Liga que se le manda al cliente para aprobar o pedir cambios. */
  ligaPublica(token: string) {
    if (!this.urlPedida) {
      // se pide la primera vez que el taller arma una liga (no en la página pública del cliente)
      this.urlPedida = true;
      this.http.get<{ url_publica: string | null }>(`${this.api}/diseno/publicacion`).subscribe({
        next: (r) => this.urlPublica.set(r.url_publica),
        error: () => {},
      });
    }
    return `${this.urlPublica() ?? location.origin}/aprobar/${token}`;
  }

  verPublico(token: string) {
    return this.http.get<DisenoPublico>(`${this.api}/publico/diseno/${token}`);
  }

  urlPreviaPublica(token: string) {
    return `${this.api}/publico/diseno/${token}/previa`;
  }

  urlModeloPublico(token: string) {
    return `${this.api}/publico/diseno/${token}/modelo`;
  }

  /** n empieza en 1, en el orden de DisenoPublico.angulos. */
  urlAnguloPublico(token: string, n: number) {
    return `${this.api}/publico/diseno/${token}/angulo/${n}`;
  }

  aprobarPublico(token: string) {
    return this.http.post<DisenoPublico>(`${this.api}/publico/diseno/${token}/aprobar`, {});
  }

  pedirCambios(token: string, comentario: string) {
    return this.http.post<DisenoPublico>(`${this.api}/publico/diseno/${token}/cambios`, { comentario });
  }
}
