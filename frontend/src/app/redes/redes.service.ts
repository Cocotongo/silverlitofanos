import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';

export type Red = 'facebook' | 'instagram' | 'facebook_historia' | 'instagram_historia';
export type EstadoRed = 'por mandar' | 'pendiente' | 'programada' | 'publicando' | 'publicada' | 'error' | 'cancelada';

export interface EstadoRedes {
  conectado: boolean;
  pagina: string;
  instagram: string;
  con_instagram: boolean;
  error: string;
  /** Hay ANTHROPIC_API_KEY: los textos se redactan aquí mismo. */
  ia: boolean;
}

export interface PaginaMeta {
  id: string;
  nombre: string;
  instagram: string;
}

export interface InfoRed {
  texto: string;
  estado: EstadoRed;
  error?: string;
  url?: string;
  imagenes?: string[];
  video?: string;
  comentario?: string;
  comentario_estado?: 'pendiente' | 'puesto' | 'error';
  comentario_error?: string;
}

export interface Publicacion {
  id: string;
  creada: string;
  cuando: string | null;
  imagenes: string[];
  redes: Partial<Record<Red, InfoRed>>;
  origen?: { partida_id: number; folio: string };
}

export interface FotoPartida {
  nombre: string;
  etiqueta: string;
}

export interface Revision {
  problemas: string[];
  tiene_ligas: boolean;
  sin_ligas: string;
}

export interface Textos {
  facebook?: string;
  instagram?: string;
  /** Sin ANTHROPIC_API_KEY: pedido para pegar en Claude. */
  pedido?: string;
}

export interface RespuestaCliente {
  respuesta?: string;
  productos?: string[];
  pasar_a_humano?: boolean;
  motivo?: string;
  nota?: string;
  pedido?: string;
}

export const NOMBRE_RED: Record<Red, string> = {
  facebook: 'Facebook',
  instagram: 'Instagram',
  facebook_historia: 'Historia de Facebook',
  instagram_historia: 'Historia de Instagram',
};

export const TEXTO_ESTADO: Record<EstadoRed, string> = {
  'por mandar': 'sin mandar',
  pendiente: 'programada (la manda Silver)',
  programada: 'programada en Facebook',
  publicando: 'mandando…',
  publicada: 'publicada',
  error: 'con error',
  cancelada: 'cancelada',
};

@Injectable({ providedIn: 'root' })
export class RedesService {
  private http = inject(HttpClient);
  private api = '/api/redes';

  estado() {
    return this.http.get<EstadoRedes>(`${this.api}/estado`);
  }

  conectar(app_id: string, app_secret: string, token: string) {
    return this.http.post<PaginaMeta[]>(`${this.api}/conectar`, { app_id, app_secret, token });
  }

  guardarConexion(page_id: string) {
    return this.http.post<EstadoRedes>(`${this.api}/conectar/guardar`, { page_id });
  }

  desconectar() {
    return this.http.delete<void>(`${this.api}/conexion`);
  }

  revisar(texto: string, redes: string[]) {
    return this.http.post<Revision>(`${this.api}/revisar`, { texto, redes });
  }

  publicaciones() {
    return this.http.get<Publicacion[]>(`${this.api}/publicaciones`);
  }

  publicar(datos: FormData) {
    return this.http.post<Publicacion>(`${this.api}/publicaciones`, datos);
  }

  cancelar(id: string, red: Red) {
    return this.http.post<Publicacion>(`${this.api}/publicaciones/${id}/${red}/cancelar`, {});
  }

  reintentar(id: string, red: Red) {
    return this.http.post<Publicacion>(`${this.api}/publicaciones/${id}/${red}/reintentar`, {});
  }

  quitar(id: string) {
    return this.http.delete<void>(`${this.api}/publicaciones/${id}`);
  }

  urlImagen(id: string, nombre: string) {
    return `${this.api}/publicaciones/${id}/imagen/${nombre}`;
  }

  fotosPartida(partidaId: number) {
    return this.http.get<FotoPartida[]>(`${this.api}/partidas/${partidaId}/fotos`);
  }

  urlFotoPartida(partidaId: number, nombre: string) {
    return `${this.api}/partidas/${partidaId}/fotos/${nombre}`;
  }

  textos(datos: FormData) {
    return this.http.post<Textos>(`${this.api}/textos`, datos);
  }

  datosAsistente() {
    return this.http.get<{ datos: string }>(`${this.api}/asistente`);
  }

  guardarDatosAsistente(datos: string) {
    return this.http.put<{ datos: string }>(`${this.api}/asistente`, { datos });
  }

  responder(datos: FormData) {
    return this.http.post<RespuestaCliente>(`${this.api}/asistente/responder`, datos);
  }
}
