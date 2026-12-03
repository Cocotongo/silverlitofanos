import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';

import { Fase } from '../partidas/partidas.service';

export type EstadoOrden = 'cotizacion' | 'aceptada' | 'entregada' | 'cancelada';

export const ESTADOS_ORDEN: { id: EstadoOrden; nombre: string }[] = [
  { id: 'cotizacion', nombre: 'Cotización' },
  { id: 'aceptada', nombre: 'Orden de venta' },
  { id: 'entregada', nombre: 'Entregada' },
  { id: 'cancelada', nombre: 'Cancelada' },
];

export interface ClienteDatos {
  nombre: string;
  telefono: string;
  canal: string;
  negocio: string;
  notas: string;
}

export interface Cliente extends ClienteDatos {
  id: number;
  creado: string;
}

export interface PartidaResumen {
  id: number;
  linea: string;
  linea_nombre: string;
  producto: string;
  producto_nombre: string;
  cantidad: number;
  precio: number;
  importe: number;
  estado: string;
  estado_nombre: string;
  fase: Fase;
  generado: boolean;
}

export interface Pago {
  id: number;
  orden_id: number;
  monto: number;
  metodo: string;
  fecha: string;
  referencia: string;
  creado: string;
}

export interface Orden {
  id: number;
  folio: string;
  estado: EstadoOrden;
  cliente: Cliente;
  vigencia: string | null;
  fecha_compromiso: string | null;
  notas: string;
  creado: string;
  aceptada_en: string | null;
  entregada_en: string | null;
  total: number;
  pagado: number;
  saldo: number;
  anticipo_minimo: number;
  anticipo_requerido: number;
  anticipo_cubierto: boolean;
  /** Por qué aún no puede entrar a producción (null = puede). */
  bloqueo_produccion: string | null;
  partidas: PartidaResumen[];
  pagos: Pago[];
}

export type OrdenNueva = {
  vigencia?: string | null;
  fecha_compromiso?: string | null;
  notas?: string;
} & ({ cliente_id: number } | { cliente: ClienteDatos });

export interface OrdenCambios {
  cliente_id?: number;
  vigencia?: string | null;
  fecha_compromiso?: string | null;
  notas?: string;
}

export interface PagoNuevo {
  monto: number;
  metodo: string;
  fecha?: string | null;
  referencia?: string;
}

/** Días que faltan para una fecha (negativo = ya pasó). */
export function diasPara(fecha: string | null, hoy = new Date()): number | null {
  if (!fecha) return null;
  const [a, m, d] = fecha.split('-').map(Number);
  const objetivo = Date.UTC(a, m - 1, d);
  const base = Date.UTC(hoy.getFullYear(), hoy.getMonth(), hoy.getDate());
  return Math.round((objetivo - base) / 86_400_000);
}

/** Urgente: orden abierta con entrega en 2 días o menos (o ya atrasada). */
export function esUrgente(o: Pick<Orden, 'estado' | 'fecha_compromiso'>): boolean {
  const dias = diasPara(o.fecha_compromiso);
  return (o.estado === 'cotizacion' || o.estado === 'aceptada') && dias !== null && dias <= 2;
}

/** Liga de WhatsApp a un teléfono de México (agrega 52 si son 10 dígitos). */
export function urlWhatsapp(telefono: string, texto: string): string | null {
  const tel = telefono.replace(/\D/g, '');
  if (!tel) return null;
  const numero = tel.length === 10 ? `52${tel}` : tel;
  return `https://wa.me/${numero}?text=${encodeURIComponent(texto)}`;
}

@Injectable({ providedIn: 'root' })
export class VentasService {
  private http = inject(HttpClient);
  private api = '/api';

  buscarClientes(q: string) {
    return this.http.get<Cliente[]>(`${this.api}/clientes`, { params: new HttpParams().set('q', q) });
  }

  actualizarCliente(id: number, cambios: Partial<ClienteDatos>) {
    return this.http.patch<Cliente>(`${this.api}/clientes/${id}`, cambios);
  }

  listar(filtros: { estado?: EstadoOrden | ''; q?: string } = {}) {
    let params = new HttpParams();
    if (filtros.estado) params = params.set('estado', filtros.estado);
    if (filtros.q?.trim()) params = params.set('q', filtros.q.trim());
    return this.http.get<Orden[]>(`${this.api}/ordenes`, { params });
  }

  ver(id: number) {
    return this.http.get<Orden>(`${this.api}/ordenes/${id}`);
  }

  crear(datos: OrdenNueva) {
    return this.http.post<Orden>(`${this.api}/ordenes`, datos);
  }

  actualizar(id: number, cambios: OrdenCambios) {
    return this.http.patch<Orden>(`${this.api}/ordenes/${id}`, cambios);
  }

  borrar(id: number) {
    return this.http.delete<void>(`${this.api}/ordenes/${id}`);
  }

  accion(id: number, accion: 'aceptar' | 'entregar' | 'cancelar') {
    return this.http.post<Orden>(`${this.api}/ordenes/${id}/${accion}`, {});
  }

  registrarPago(id: number, pago: PagoNuevo) {
    return this.http.post<Orden>(`${this.api}/ordenes/${id}/pagos`, pago);
  }

  borrarPago(id: number, pagoId: number) {
    return this.http.delete<Orden>(`${this.api}/ordenes/${id}/pagos/${pagoId}`);
  }
}
