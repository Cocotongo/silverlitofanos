import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, of } from 'rxjs';

export type EstadoTarea = 'pendiente' | 'en_curso' | 'pausada' | 'hecha';

export interface Tarea {
  id: number;
  estacion: string;
  estacion_nombre: string;
  secuencia: number;
  estado: EstadoTarea;
  impresora_id: number | null;
  impresora: string | null;
  minutos_estimados: number | null;
  minutos_reales: number;
  gramos_reales: number | null;
  intentos: number;
  problema: string;
  notas: string;
  inicio: string | null;
  fin: string | null;
}

/** Una partida en el taller (sin precios). */
export interface Tarjeta {
  partida_id: number;
  orden_id: number;
  folio: string;
  cliente: string;
  linea: string;
  linea_nombre: string;
  producto: string;
  cantidad: number;
  notas: string;
  fecha_compromiso: string | null;
  /** 'por_iniciar' o el id de la estación donde va. */
  columna: string;
  bloqueo: string | null;
  miniatura: string | null;
  gramos: number;
  tarea: Tarea | null;
  ruta: Tarea[];
}

export interface Estacion {
  id: string;
  nombre: string;
}

export interface Tablero {
  estaciones: Estacion[];
  tarjetas: Tarjeta[];
}

export interface Impresora {
  id: number;
  nombre: string;
  cama_x: number;
  cama_y: number;
  cama_z: number;
  multicolor: boolean;
  gramos_hora: number;
  activa: boolean;
}

export interface ColaImpresora {
  impresora: Impresora | null;
  minutos: number;
  tareas: Tarjeta[];
}

/** Lo que se pide desde una tarjeta del taller. */
export type AccionTarea =
  | { tipo: 'producir'; tarjeta: Tarjeta }
  | { tipo: 'iniciar' | 'pausar' | 'terminar' | 'fallo'; tarjeta: Tarjeta; texto?: string; gramos?: number | null }
  | { tipo: 'asignar'; tarjeta: Tarjeta; impresora: number | null };

/** «2 h 15 min» */
export function duracion(min: number | null | undefined): string {
  if (!min) return '–';
  const h = Math.floor(min / 60);
  const m = Math.round(min % 60);
  return h ? `${h} h${m ? ` ${m} min` : ''}` : `${m} min`;
}

@Injectable({ providedIn: 'root' })
export class TallerService {
  private http = inject(HttpClient);
  private api = '/api';

  tablero() {
    return this.http.get<Tablero>(`${this.api}/taller/tablero`);
  }

  cola() {
    return this.http.get<ColaImpresora[]>(`${this.api}/taller/cola`);
  }

  producir(partidaId: number) {
    return this.http.post<Tarjeta>(`${this.api}/partidas/${partidaId}/producir`, {});
  }

  iniciar(tareaId: number) {
    return this.http.post<Tarjeta>(`${this.api}/tareas/${tareaId}/iniciar`, {});
  }

  pausar(tareaId: number, motivo = '') {
    return this.http.post<Tarjeta>(`${this.api}/tareas/${tareaId}/pausar`, { motivo });
  }

  terminar(tareaId: number, gramos?: number | null) {
    return this.http.post<Tarjeta>(`${this.api}/tareas/${tareaId}/terminar`, gramos ? { gramos } : {});
  }

  fallo(tareaId: number, motivo: string) {
    return this.http.post<Tarjeta>(`${this.api}/tareas/${tareaId}/fallo`, { motivo });
  }

  asignar(tareaId: number, impresoraId: number | null) {
    return this.http.patch<Tarjeta>(`${this.api}/tareas/${tareaId}`, { impresora_id: impresoraId });
  }

  impresoras() {
    return this.http.get<Impresora[]>(`${this.api}/impresoras`);
  }

  crearImpresora(datos: Omit<Impresora, 'id'>) {
    return this.http.post<Impresora>(`${this.api}/impresoras`, datos);
  }

  cambiarImpresora(id: number, cambios: Partial<Omit<Impresora, 'id'>>) {
    return this.http.patch<Impresora>(`${this.api}/impresoras/${id}`, cambios);
  }

  /** Traduce una acción de tarjeta a su llamada al API. */
  ejecutar(a: AccionTarea): Observable<Tarjeta | null> {
    const tarea = a.tarjeta.tarea;
    if (a.tipo === 'producir') return this.producir(a.tarjeta.partida_id);
    if (!tarea) return of(null);
    switch (a.tipo) {
      case 'asignar':
        return this.asignar(tarea.id, a.impresora);
      case 'iniciar':
        return this.iniciar(tarea.id);
      case 'pausar':
        return this.pausar(tarea.id, a.texto);
      case 'fallo':
        return this.fallo(tarea.id, a.texto ?? '');
      case 'terminar':
        return this.terminar(tarea.id, a.gramos);
    }
  }
}
