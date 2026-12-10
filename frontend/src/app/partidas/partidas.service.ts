import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';

/** Fases generales, comunes a todas las líneas de producto. */
export type Fase = 'nuevo' | 'diseno' | 'aprobado' | 'produccion' | 'listo' | 'entregado' | 'cancelado';

export interface Paso {
  id: string;
  nombre: string;
  fase: Fase;
}

export interface Producto {
  id: string;
  nombre: string;
  precio: number;
  config: Record<string, unknown>;
}

export interface Linea {
  id: string;
  nombre: string;
  productos: Producto[];
  flujo: Paso[];
  archivo: { etiqueta: string; acepta: string; requerido: boolean; cantidad: number } | null;
}

/** Un producto de una orden, con lo que la pantalla necesita saber de su orden. */
export interface Partida<C = Record<string, any>> {
  id: number;
  orden_id: number;
  folio: string;
  orden_estado: 'cotizacion' | 'aceptada' | 'entregada' | 'cancelada';
  cliente: string;
  telefono: string;
  linea: string;
  producto: string;
  cantidad: number;
  precio: number;
  importe: number;
  estado: string;
  fase: Fase;
  /** Por qué aún no puede entrar a producción (null = puede). */
  bloqueo_produccion: string | null;
  notas: string;
  creado: string;
  archivo: string;
  archivos: string[];
  config: C;
  generado: boolean;
  /** Versión de diseño aprobada por el cliente (0 = aprobada antes de que hubiera versiones). */
  version_aprobada: number | null;
  resumen: Record<string, any>;
}

export interface PartidaCambios {
  cantidad?: number;
  precio?: number;
  estado?: string;
  notas?: string;
  config?: Record<string, unknown>;
}

/** Texto de error que manda el backend (409 con el motivo, 422 de validación) o uno por defecto. */
export function mensajeError(e: unknown, porDefecto: string): string {
  const detalle = (e as { error?: { detail?: unknown } })?.error?.detail;
  if (typeof detalle === 'string') return detalle;
  if (Array.isArray(detalle) && typeof detalle[0]?.msg === 'string') return detalle[0].msg;
  return porDefecto;
}

@Injectable({ providedIn: 'root' })
export class PartidasService {
  private http = inject(HttpClient);
  private api = '/api';

  /** Líneas de producto con su catálogo y su flujo de pasos. */
  lineas = toSignal(this.http.get<Linea[]>(`${this.api}/lineas`), { initialValue: [] });

  /** Todos los pasos de todas las líneas, sin repetir (para filtros). */
  pasos = computed(() => {
    const vistos = new Map<string, Paso>();
    for (const l of this.lineas()) for (const p of l.flujo) if (!vistos.has(p.id)) vistos.set(p.id, p);
    return [...vistos.values()];
  });

  linea(id: string) {
    return this.lineas().find((l) => l.id === id);
  }

  paso(p: Pick<Partida, 'linea' | 'estado'>) {
    return this.linea(p.linea)?.flujo.find((x) => x.id === p.estado);
  }

  textoEstado(p: Pick<Partida, 'linea' | 'estado'>) {
    return this.paso(p)?.nombre ?? p.estado;
  }

  ver(id: number) {
    return this.http.get<Partida>(`${this.api}/partidas/${id}`);
  }

  crear(ordenId: number, datos: FormData) {
    return this.http.post<Partida>(`${this.api}/ordenes/${ordenId}/partidas`, datos);
  }

  actualizar(id: number, cambios: PartidaCambios) {
    return this.http.patch<Partida>(`${this.api}/partidas/${id}`, cambios);
  }

  borrar(id: number) {
    return this.http.delete<void>(`${this.api}/partidas/${id}`);
  }

  /** Cambia el archivo del cliente (logo, fotos...) de una partida ya creada. */
  cambiarArchivos(id: number, archivos: File[]) {
    const datos = new FormData();
    for (const a of archivos) datos.append('archivos', a);
    return this.http.put<Partida>(`${this.api}/partidas/${id}/archivos`, datos);
  }

    generar(id: number) {
    return this.http.post<Partida>(`${this.api}/partidas/${id}/generar`, {});
  }

  urlArchivo(id: number) {
    return `${this.api}/partidas/${id}/archivo`;
  }

  urlPrevia(id: number, version = 0) {
    return `${this.api}/partidas/${id}/previa?v=${version}`;
  }

  urlDescarga(id: number) {
    return `${this.api}/partidas/${id}/descarga`;
  }
}
