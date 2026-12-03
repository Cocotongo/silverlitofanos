import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { CurrencyPipe } from '@angular/common';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { catchError, debounceTime, distinctUntilChanged, map, of, startWith, switchMap } from 'rxjs';

import { ChipEntrega } from '../ui/chip-entrega';
import { ChipOrden } from '../ui/chip-orden';
import { ESTADOS_ORDEN, EstadoOrden, Orden, VentasService, esUrgente } from './ventas.service';

type Filtro = 'abiertas' | 'todas' | EstadoOrden;

interface Carga {
  cargando: boolean;
  error: string;
  ordenes: Orden[];
}

@Component({
  selector: 'app-lista-ordenes',
  imports: [RouterLink, CurrencyPipe, ChipOrden, ChipEntrega],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="encabezado">
      <h1>Órdenes</h1>
      <a class="boton" routerLink="/ordenes/nueva">+ Nueva cotización</a>
    </div>

    <div class="resumen">
      <button class="tarjeta kpi" (click)="filtro.set('cotizacion')">
        <small>Cotizaciones abiertas</small><strong>{{ cotizaciones() }}</strong>
      </button>
      <button class="tarjeta kpi" [class.alerta]="urgentes() > 0" (click)="filtro.set('abiertas')">
        <small>Urgentes (≤ 2 días)</small><strong>{{ urgentes() }}</strong>
      </button>
      <button class="tarjeta kpi" (click)="filtro.set('aceptada')">
        <small>Por cobrar</small><strong>{{ porCobrar() | currency: 'MXN' : 'symbol-narrow' : '1.0-0' }}</strong>
      </button>
    </div>

    <div class="herramientas">
      <input type="search" placeholder="Buscar por cliente, teléfono o folio (OV-0012)" [value]="busqueda()"
             (input)="busqueda.set($any($event.target).value)" aria-label="Buscar órdenes" />
      <div class="filtros" role="tablist">
        @for (f of filtros; track f.id) {
          <button role="tab" [attr.aria-selected]="filtro() === f.id" [class.secundario]="filtro() !== f.id"
                  (click)="filtro.set(f.id)">{{ f.nombre }} <span class="cuenta">{{ cuenta(f.id) }}</span></button>
        }
      </div>
    </div>

    @if (carga().error) { <p class="error">{{ carga().error }}</p> }

    <div class="lista" [class.cargando]="carga().cargando">
      @for (o of visibles(); track o.id) {
        <a class="tarjeta fila" [class.urgente]="urgente(o)" [routerLink]="['/ordenes', o.id]">
          <div class="folio">
            <strong>{{ o.folio }}</strong>
            <app-chip-orden [estado]="o.estado" />
          </div>
          <div class="info">
            <strong>{{ o.cliente.nombre }}@if (o.cliente.negocio) { <small> · {{ o.cliente.negocio }}</small> }</strong>
            <small class="productos">{{ productos(o) }}</small>
            <app-chip-entrega [fecha]="o.fecha_compromiso" [estado]="o.estado" />
          </div>
          <div class="dinero">
            <strong>{{ o.total | currency: 'MXN' : 'symbol-narrow' : '1.0-0' }}</strong>
            @if (o.estado !== 'cancelada' && o.total > 0) {
              @if (o.saldo > 0) {
                <small [class.falta]="o.estado === 'aceptada' && !o.anticipo_cubierto">
                  Saldo {{ o.saldo | currency: 'MXN' : 'symbol-narrow' : '1.0-0' }}
                </small>
              } @else {
                <small class="pagado">Pagada</small>
              }
            }
          </div>
        </a>
      } @empty {
        @if (!carga().cargando) {
          <div class="tarjeta vacio">
            @if (busqueda() || filtro() !== 'abiertas') {
              No hay órdenes con este filtro.
            } @else {
              No hay órdenes abiertas. <a routerLink="/ordenes/nueva">Crea una cotización</a>.
            }
          </div>
        }
      }
      @if (carga().cargando && !carga().ordenes.length) { <div class="tarjeta vacio">Cargando…</div> }
    </div>
  `,
  styles: `
    .encabezado { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 16px; }
    .encabezado h1 { margin: 0; }
    .resumen { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 16px; }
    .kpi { text-align: left; color: var(--texto); font-weight: 400; }
    .kpi:hover { background: var(--panel); border-color: var(--acento); }
    .kpi small { display: block; color: var(--suave); }
    .kpi strong { font-size: 1.3rem; }
    .kpi.alerta strong { color: var(--mal); }
    .herramientas { display: grid; gap: 10px; margin-bottom: 14px; }
    .filtros { display: flex; gap: 6px; flex-wrap: wrap; }
    .filtros button { padding: 6px 10px; font-size: .85rem; }
    .cuenta { opacity: .7; font-weight: 400; }
    .lista { display: grid; gap: 8px; }
    .lista.cargando { opacity: .6; }
    .fila { display: grid; grid-template-columns: 150px 1fr auto; gap: 14px; align-items: center;
      color: inherit; text-decoration: none; padding: 12px 14px; border-left: 4px solid transparent; }
    .fila:hover { border-color: var(--acento); }
    .fila.urgente { border-left-color: var(--mal); }
    .folio { display: grid; gap: 4px; justify-items: start; }
    .info { display: grid; gap: 2px; min-width: 0; }
    .info small { color: var(--suave); }
    .productos { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .dinero { display: grid; justify-items: end; gap: 2px; }
    .dinero small { color: var(--suave); }
    .dinero .falta { color: var(--mal); }
    .dinero .pagado { color: var(--ok); }
    .vacio { text-align: center; color: var(--suave); }
    @media (max-width: 640px) {
      .resumen strong { font-size: 1rem; }
      .fila { grid-template-columns: 1fr auto; }
      .folio { grid-column: 1 / -1; grid-auto-flow: column; justify-content: start; align-items: center; gap: 8px; }
    }
  `,
})
export class ListaOrdenes {
  private ventas = inject(VentasService);

  filtros: { id: Filtro; nombre: string }[] = [
    { id: 'abiertas', nombre: 'Abiertas' },
    ...ESTADOS_ORDEN,
    { id: 'todas', nombre: 'Todas' },
  ];
  filtro = signal<Filtro>('abiertas');
  busqueda = signal('');

  /** Una consulta al servidor por búsqueda (con pausa al teclear); el filtro por estado es local. */
  carga = toSignal(
    toObservable(this.busqueda).pipe(
      debounceTime(250),
      distinctUntilChanged(),
      switchMap((q) =>
        this.ventas.listar({ q }).pipe(
          map((ordenes): Carga => ({ cargando: false, error: '', ordenes })),
          startWith<Carga>({ cargando: true, error: '', ordenes: [] }),
          catchError(() =>
            of<Carga>({ cargando: false, error: 'No se pudo conectar con el servidor. ¿Está corriendo el backend?', ordenes: [] }),
          ),
        ),
      ),
    ),
    { initialValue: { cargando: true, error: '', ordenes: [] } as Carga },
  );

  private todas = computed(() => this.carga().ordenes);
  visibles = computed(() => this.todas().filter((o) => this.pasa(o, this.filtro())));

  cotizaciones = computed(() => this.todas().filter((o) => o.estado === 'cotizacion').length);
  urgentes = computed(() => this.todas().filter((o) => esUrgente(o)).length);
  porCobrar = computed(() =>
    this.todas().filter((o) => o.estado === 'aceptada').reduce((s, o) => s + Math.max(o.saldo, 0), 0),
  );

  urgente = esUrgente;

  cuenta(f: Filtro) {
    return this.todas().filter((o) => this.pasa(o, f)).length;
  }

  productos(o: Orden) {
    if (!o.partidas.length) return 'Sin productos todavía';
    return o.partidas.map((p) => (p.cantidad > 1 ? `${p.cantidad} × ` : '') + p.producto_nombre).join(' · ');
  }

  private pasa(o: Orden, f: Filtro) {
    if (f === 'todas') return true;
    if (f === 'abiertas') return o.estado === 'cotizacion' || o.estado === 'aceptada';
    return o.estado === f;
  }
}
