import { ChangeDetectionStrategy, Component, computed, inject, input, numberAttribute, signal } from '@angular/core';
import { CurrencyPipe, DatePipe, PercentPipe } from '@angular/common';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { Observable } from 'rxjs';

import { PartidasService, mensajeError } from '../partidas/partidas.service';
import { ChipEntrega } from '../ui/chip-entrega';
import { ChipOrden } from '../ui/chip-orden';
import { Orden, OrdenCambios, PartidaResumen, VentasService, urlWhatsapp } from './ventas.service';

export const METODOS_PAGO = ['Efectivo', 'Transferencia', 'Tarjeta', 'Mercado Pago', 'Otro'];

/**
 * Una orden de principio a fin: qué productos lleva, cuánto se ha cobrado y qué falta para
 * que pase a producción o se entregue. Las reglas (candados) las decide el backend; aquí se muestran.
 */
@Component({
  selector: 'app-detalle-orden',
  imports: [CurrencyPipe, DatePipe, PercentPipe, ReactiveFormsModule, RouterLink, ChipOrden, ChipEntrega],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <a routerLink="/ordenes">← Órdenes</a>
    @if (orden(); as o) {
      <header class="cabecera tarjeta">
        <div class="titulo">
          <h1>{{ o.folio }}</h1>
          <app-chip-orden [estado]="o.estado" />
          <app-chip-entrega [fecha]="o.fecha_compromiso" [estado]="o.estado" />
        </div>
        <div class="cliente">
          <strong>{{ o.cliente.nombre }}</strong>
          <small>{{ o.cliente.telefono || 'sin teléfono' }} · {{ o.cliente.canal }}@if (o.cliente.negocio) { · {{ o.cliente.negocio }} }</small>
        </div>
        <dl class="cifras">
          <div><dt>Total</dt><dd>{{ o.total | currency: 'MXN' : 'symbol-narrow' }}</dd></div>
          <div><dt>Pagado</dt><dd>{{ o.pagado | currency: 'MXN' : 'symbol-narrow' }}</dd></div>
          <div><dt>Saldo</dt><dd [class.falta]="o.saldo > 0">{{ o.saldo | currency: 'MXN' : 'symbol-narrow' }}</dd></div>
        </dl>
        <div class="acciones">
          @if (o.estado === 'cotizacion') {
            <button (click)="accion('aceptar')" [disabled]="ocupado() || !activas().length">✓ Cliente aceptó</button>
          }
          @if (o.estado === 'aceptada') {
            <button (click)="accion('entregar')" [disabled]="ocupado()">Marcar entregada</button>
          }
          @if (whatsapp(); as w) {
            <a class="boton verde" [href]="w" target="_blank" rel="noopener">WhatsApp</a>
          }
        </div>
      </header>

      @if (error()) { <p class="error aviso" role="alert">{{ error() }}</p> }
      @if (o.bloqueo_produccion && o.estado !== 'cancelada' && activas().length) {
        <p class="candado" role="status">🔒 No puede entrar a producción: {{ o.bloqueo_produccion }}</p>
      }

      <div class="rejilla">
        <section class="tarjeta">
          <div class="seccion">
            <h2>Productos</h2>
            @if (editable()) {
              <a class="boton" [routerLink]="['/ordenes', o.id, 'partidas', 'nueva']">+ Agregar producto</a>
            }
          </div>
          <ul class="partidas">
            @for (p of o.partidas; track p.id) {
              <li>
                <a class="partida" [routerLink]="['/partidas', p.id]" [class.cancelada]="p.fase === 'cancelado'">
                  @if (miniatura(p); as m) { <img [src]="m" alt="" loading="lazy" /> } @else { <span class="sin-img">{{ p.linea_nombre[0] }}</span> }
                  <div class="info">
                    <strong>{{ p.producto_nombre }}</strong>
                    <small>{{ p.linea_nombre }} · {{ p.cantidad }} × {{ p.precio | currency: 'MXN' : 'symbol-narrow' : '1.0-0' }}</small>
                  </div>
                  <div class="derecha">
                    <span class="fase {{ p.fase }}">{{ p.estado_nombre }}</span>
                    <strong>{{ p.importe | currency: 'MXN' : 'symbol-narrow' : '1.0-0' }}</strong>
                  </div>
                </a>
              </li>
            } @empty {
              <li class="vacio">Aún no hay productos.
                @if (editable()) { <a [routerLink]="['/ordenes', o.id, 'partidas', 'nueva']">Agrega el primero</a>. }
              </li>
            }
          </ul>
        </section>

        <aside class="lado">
          <section class="tarjeta">
            <h2>Cobros</h2>
            <p class="anticipo" [class.ok]="o.anticipo_cubierto">
              Anticipo mínimo {{ o.anticipo_minimo | percent }}: {{ o.anticipo_requerido | currency: 'MXN' : 'symbol-narrow' }}
              {{ o.anticipo_cubierto ? '✓ cubierto' : '· pendiente' }}
            </p>
            <ul class="pagos">
              @for (pg of o.pagos; track pg.id) {
                <li>
                  <span>{{ pg.fecha | date: 'd MMM' }} · {{ pg.metodo }}@if (pg.referencia) { <small> · {{ pg.referencia }}</small> }</span>
                  <strong>{{ pg.monto | currency: 'MXN' : 'symbol-narrow' }}</strong>
                  @if (o.estado !== 'entregada') {
                    <button class="quitar" type="button" (click)="quitarPago(pg.id)" [disabled]="ocupado()"
                            [attr.aria-label]="'Quitar pago de ' + pg.monto">✕</button>
                  }
                </li>
              } @empty {
                <li class="vacio">Sin pagos registrados.</li>
              }
            </ul>
            @if (o.estado !== 'cancelada' && o.saldo > 0) {
              <form class="pago" [formGroup]="pago" (ngSubmit)="registrarPago()">
                <div><label for="monto">Monto</label>
                  <input id="monto" type="number" inputmode="decimal" min="0" step="0.01" formControlName="monto" /></div>
                <div><label for="metodo">Método</label>
                  <select id="metodo" formControlName="metodo">
                    @for (m of metodos; track m) { <option>{{ m }}</option> }
                  </select></div>
                <div class="ancho"><label for="ref">Referencia (opcional)</label>
                  <input id="ref" formControlName="referencia" placeholder="Folio de transferencia…" /></div>
                <div class="atajos ancho">
                  @if (!o.anticipo_cubierto) {
                    <button type="button" class="secundario" (click)="sugerir(o.anticipo_requerido - o.pagado)">Anticipo</button>
                  }
                  <button type="button" class="secundario" (click)="sugerir(o.saldo)">Todo el saldo</button>
                  <button type="submit" [disabled]="pago.invalid || ocupado()">Registrar pago</button>
                </div>
              </form>
            }
          </section>

          <section class="tarjeta datos">
            <h2>Datos</h2>
            <div><label for="fc">Fecha compromiso</label>
              <input id="fc" type="date" [value]="o.fecha_compromiso ?? ''" [disabled]="!abierta()"
                     (change)="cambiar({ fecha_compromiso: $any($event.target).value || null })" /></div>
            @if (o.estado === 'cotizacion') {
              <div><label for="vig">Cotización válida hasta</label>
                <input id="vig" type="date" [value]="o.vigencia ?? ''"
                       (change)="cambiar({ vigencia: $any($event.target).value || null })" /></div>
            }
            <div><label for="notas">Notas</label>
              <textarea id="notas" rows="3" [value]="o.notas" (change)="cambiar({ notas: $any($event.target).value })"></textarea></div>
            <p class="nota">Creada {{ o.creado | date: 'd MMM y, HH:mm' }}
              @if (o.aceptada_en) { · aceptada {{ o.aceptada_en | date: 'd MMM' }} }
              @if (o.entregada_en) { · entregada {{ o.entregada_en | date: 'd MMM' }} }
            </p>
            <div class="peligros">
              @if (abierta()) { <button class="peligro" (click)="accion('cancelar', '¿Cancelar esta orden?')" [disabled]="ocupado()">Cancelar orden</button> }
              @if (o.estado === 'cotizacion' || o.estado === 'cancelada') {
                <button class="peligro" (click)="borrar()" [disabled]="ocupado()">Borrar</button>
              }
            </div>
          </section>
        </aside>
      </div>
    } @else if (error()) {
      <p class="error">{{ error() }}</p>
    } @else {
      <p class="nota">Cargando…</p>
    }
  `,
  styles: `
    .cabecera { display: grid; grid-template-columns: 1fr auto; gap: 10px 16px; margin: 12px 0; position: sticky; top: 58px; z-index: 1; }
    .titulo { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
    .titulo h1 { margin: 0; }
    .cliente small { display: block; color: var(--suave); }
    .cifras { display: flex; gap: 18px; margin: 0; grid-row: span 2; align-self: center; }
    .cifras dt { font-size: .8rem; color: var(--suave); }
    .cifras dd { margin: 0; font-weight: 700; font-size: 1.15rem; }
    .cifras .falta { color: var(--mal); }
    .acciones { display: flex; gap: 8px; flex-wrap: wrap; }
    .verde { background: #25a35a; }
    .aviso { background: #fbe4e1; padding: 10px 12px; border-radius: 8px; }
    .candado { background: var(--borde); padding: 10px 12px; border-radius: 8px; margin: 0 0 12px; }
    .rejilla { display: grid; grid-template-columns: 3fr 2fr; gap: 16px; align-items: start; }
    .lado { display: grid; gap: 16px; }
    h2 { font-size: 1.05rem; margin: 0 0 10px; }
    .seccion { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
    .seccion h2 { margin: 0; }
    ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
    .partida { display: flex; gap: 12px; align-items: center; padding: 8px; border: 1px solid var(--borde);
      border-radius: 10px; color: inherit; text-decoration: none; min-height: 64px; }
    .partida:hover { border-color: var(--acento); }
    .partida.cancelada { opacity: .55; }
    .partida img, .sin-img { width: 64px; height: 48px; object-fit: cover; border-radius: 6px; background: #111; flex: none; }
    .sin-img { display: grid; place-items: center; color: #fff; font-weight: 700; }
    .info { flex: 1; display: grid; gap: 2px; min-width: 0; }
    .info small { color: var(--suave); }
    .derecha { display: grid; justify-items: end; gap: 4px; }
    .vacio { color: var(--suave); }
    .anticipo { font-size: .88rem; color: var(--mal); margin: 0 0 10px; }
    .anticipo.ok { color: var(--ok); }
    .pagos li { display: flex; align-items: center; gap: 8px; }
    .pagos li span { flex: 1; }
    .pagos small { color: var(--suave); }
    .quitar { background: transparent; color: var(--suave); padding: 2px 8px; border: 1px solid var(--borde); }
    .pago { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 12px; }
    .ancho { grid-column: 1 / -1; }
    .atajos { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
    .datos { display: grid; gap: 10px; }
    .nota { color: var(--suave); font-size: .85rem; margin: 0; }
    .peligros { display: flex; gap: 8px; flex-wrap: wrap; }
    @media (max-width: 860px) {
      .rejilla, .cabecera { grid-template-columns: 1fr; }
      .cabecera { position: static; }
      .cifras { grid-row: auto; }
    }
  `,
})
export class DetalleOrden {
  private ventas = inject(VentasService);
  private partidas = inject(PartidasService);
  private router = inject(Router);
  private fb = inject(FormBuilder);

  id = input.required({ transform: numberAttribute });
  orden = signal<Orden | null>(null);
  ocupado = signal(false);
  error = signal('');
  metodos = METODOS_PAGO;

  pago = this.fb.nonNullable.group({
    monto: [0, [Validators.required, Validators.min(0.01)]],
    metodo: ['Efectivo'],
    referencia: [''],
  });

  activas = computed(() => this.orden()?.partidas.filter((p) => p.fase !== 'cancelado') ?? []);
  abierta = computed(() => ['cotizacion', 'aceptada'].includes(this.orden()?.estado ?? ''));
  editable = this.abierta;

  whatsapp = computed(() => {
    const o = this.orden();
    if (!o) return null;
    const total = o.total.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' });
    const saldo = o.saldo.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' });
    const texto =
      o.estado === 'cotizacion'
        ? `Hola ${o.cliente.nombre}, te comparto tu cotización ${o.folio}: ${total}.`
        : o.saldo > 0
          ? `Hola ${o.cliente.nombre}, tu orden ${o.folio} lleva un saldo de ${saldo}.`
          : `Hola ${o.cliente.nombre}, sobre tu orden ${o.folio}…`;
    return urlWhatsapp(o.cliente.telefono, texto);
  });

  ngOnInit() {
    this.ventas.ver(this.id()).subscribe({
      next: (o) => this.poner(o),
      error: () => this.error.set('No se encontró la orden.'),
    });
  }

  miniatura(p: PartidaResumen): string | null {
    if (p.generado) return this.partidas.urlPrevia(p.id);
    return this.partidas.linea(p.linea)?.archivo?.acepta === 'image/*' ? this.partidas.urlArchivo(p.id) : null;
  }

  sugerir(monto: number) {
    this.pago.controls.monto.setValue(Math.max(0, Math.round(monto * 100) / 100));
  }

  accion(a: 'aceptar' | 'entregar' | 'cancelar', confirmar?: string) {
    if (confirmar && !confirm(confirmar)) return;
    this.ejecutar(this.ventas.accion(this.id(), a), 'No se pudo cambiar la orden.');
  }

  cambiar(cambios: OrdenCambios) {
    this.ejecutar(this.ventas.actualizar(this.id(), cambios), 'No se pudo guardar el cambio.');
  }

  registrarPago() {
    if (this.pago.invalid) return;
    const v = this.pago.getRawValue();
    this.ejecutar(this.ventas.registrarPago(this.id(), v), 'No se pudo registrar el pago.', () =>
      this.pago.reset({ monto: 0, metodo: v.metodo, referencia: '' }),
    );
  }

  quitarPago(pagoId: number) {
    if (!confirm('¿Quitar este pago?')) return;
    this.ejecutar(this.ventas.borrarPago(this.id(), pagoId), 'No se pudo quitar el pago.');
  }

  borrar() {
    if (!confirm('¿Borrar esta orden con sus productos y archivos?')) return;
    this.ocupado.set(true);
    this.ventas.borrar(this.id()).subscribe({
      next: () => this.router.navigate(['/ordenes']),
      error: (e) => {
        this.ocupado.set(false);
        this.error.set(mensajeError(e, 'No se pudo borrar la orden.'));
      },
    });
  }

  private ejecutar(peticion: Observable<Orden>, porDefecto: string, despues?: () => void) {
    this.ocupado.set(true);
    this.error.set('');
    peticion.subscribe({
      next: (o) => {
        this.poner(o);
        this.ocupado.set(false);
        despues?.();
      },
      error: (e) => {
        this.ocupado.set(false);
        this.error.set(mensajeError(e, porDefecto));
      },
    });
  }

  private poner(o: Orden) {
    this.orden.set(o);
    if (!this.pago.controls.monto.value || this.pago.controls.monto.value > o.saldo) {
      this.sugerir(o.anticipo_cubierto ? o.saldo : o.anticipo_requerido - o.pagado);
    }
  }
}
