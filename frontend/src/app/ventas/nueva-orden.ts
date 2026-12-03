import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { catchError, debounceTime, distinctUntilChanged, of, switchMap } from 'rxjs';

import { mensajeError } from '../partidas/partidas.service';
import { Cliente, OrdenNueva, VentasService } from './ventas.service';

export const CANALES = ['WhatsApp', 'Facebook', 'Instagram', 'Mercado Libre', 'Bazar', 'Otro'];

/**
 * Paso 1 de una cotización: quién la pide y para cuándo.
 * Al guardar se va directo a agregar el primer producto.
 */
@Component({
  selector: 'app-nueva-orden',
  imports: [ReactiveFormsModule, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <a routerLink="/ordenes">← Órdenes</a>
    <h1>Nueva cotización</h1>

    <form class="tarjeta campos" [formGroup]="form" (ngSubmit)="guardar()">
      <fieldset>
        <legend>Cliente</legend>
        @if (elegido(); as c) {
          <div class="elegido">
            <div>
              <strong>{{ c.nombre }}</strong>
              <small>{{ c.telefono || 'sin teléfono' }} · {{ c.canal }}@if (c.negocio) { · {{ c.negocio }} }</small>
            </div>
            <button type="button" class="secundario" (click)="elegido.set(null)">Cambiar</button>
          </div>
        } @else {
          <div>
            <label for="buscar">Buscar cliente existente</label>
            <input id="buscar" type="search" placeholder="Nombre, negocio o teléfono" autocomplete="off"
                   [value]="busqueda()" (input)="busqueda.set($any($event.target).value)" />
            @if (sugerencias().length) {
              <ul class="sugerencias">
                @for (c of sugerencias(); track c.id) {
                  <li><button type="button" class="secundario" (click)="elegir(c)">
                    <strong>{{ c.nombre }}</strong> <small>{{ c.telefono }}@if (c.negocio) { · {{ c.negocio }} }</small>
                  </button></li>
                }
              </ul>
            }
          </div>
          <p class="nota">…o captura uno nuevo:</p>
          <div class="doble" formGroupName="cliente">
            <div><label for="nombre">Nombre</label><input id="nombre" formControlName="nombre" placeholder="Nombre" /></div>
            <div><label for="tel">Teléfono / WhatsApp</label>
              <input id="tel" formControlName="telefono" inputmode="tel" placeholder="81 1234 5678" /></div>
            <div>
              <label for="canal">Canal</label>
              <select id="canal" formControlName="canal">
                @for (c of canales; track c) { <option>{{ c }}</option> }
              </select>
            </div>
            <div><label for="negocio">Negocio (opcional)</label><input id="negocio" formControlName="negocio" /></div>
          </div>
        }
      </fieldset>

      <div class="doble">
        <div><label for="entrega">Fecha compromiso de entrega</label>
          <input id="entrega" type="date" formControlName="fecha_compromiso" /></div>
        <div><label for="vigencia">Cotización válida hasta (opcional)</label>
          <input id="vigencia" type="date" formControlName="vigencia" /></div>
      </div>
      <div><label for="notas">Notas</label>
        <textarea id="notas" rows="2" formControlName="notas" placeholder="Evento, colores, cómo la quiere recibir…"></textarea></div>

      @if (error()) { <p class="error">{{ error() }}</p> }
      <button type="submit" [disabled]="!puedeGuardar() || guardando()">
        {{ guardando() ? 'Guardando…' : 'Guardar y agregar producto →' }}
      </button>
    </form>
  `,
  styles: `
    .campos { display: grid; gap: 14px; max-width: 720px; }
    fieldset { border: 1px solid var(--borde); border-radius: 10px; padding: 12px; display: grid; gap: 10px; margin: 0; }
    legend { font-weight: 600; padding: 0 6px; }
    .doble { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .elegido { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
    .elegido small, .sugerencias small { display: block; color: var(--suave); }
    .sugerencias { list-style: none; padding: 0; margin: 6px 0 0; display: grid; gap: 4px; }
    .sugerencias button { width: 100%; text-align: left; font-weight: 400; }
    .nota { color: var(--suave); font-size: .85rem; margin: 0; }
    @media (max-width: 600px) { .doble { grid-template-columns: 1fr; } }
  `,
})
export class NuevaOrden {
  private ventas = inject(VentasService);
  private router = inject(Router);
  private fb = inject(FormBuilder);

  canales = CANALES;
  elegido = signal<Cliente | null>(null);
  busqueda = signal('');
  guardando = signal(false);
  error = signal('');

  form = this.fb.nonNullable.group({
    cliente: this.fb.nonNullable.group({
      nombre: ['', [Validators.maxLength(120)]],
      telefono: ['', [Validators.maxLength(40)]],
      canal: ['WhatsApp'],
      negocio: ['', [Validators.maxLength(120)]],
    }),
    fecha_compromiso: [''],
    vigencia: [''],
    notas: [''],
  });

  sugerencias = toSignal(
    toObservable(this.busqueda).pipe(
      debounceTime(200),
      distinctUntilChanged(),
      switchMap((q) => (q.trim().length < 2 ? of([]) : this.ventas.buscarClientes(q).pipe(catchError(() => of([]))))),
    ),
    { initialValue: [] as Cliente[] },
  );

  private nombre = toSignal(this.form.controls.cliente.controls.nombre.valueChanges, { initialValue: '' });
  puedeGuardar = () => !!this.elegido() || this.nombre().trim().length > 0;

  elegir(c: Cliente) {
    this.elegido.set(c);
    this.busqueda.set('');
  }

  guardar() {
    if (!this.puedeGuardar()) return;
    const v = this.form.getRawValue();
    const c = this.elegido();
    const base = { fecha_compromiso: v.fecha_compromiso || null, vigencia: v.vigencia || null, notas: v.notas };
    const datos: OrdenNueva = c
      ? { ...base, cliente_id: c.id }
      : { ...base, cliente: { ...v.cliente, nombre: v.cliente.nombre.trim(), notas: '' } };
    this.guardando.set(true);
    this.error.set('');
    this.ventas.crear(datos).subscribe({
      next: (o) => this.router.navigate(['/ordenes', o.id, 'partidas', 'nueva']),
      error: (e) => {
        this.guardando.set(false);
        this.error.set(mensajeError(e, 'No se pudo crear la cotización.'));
      },
    });
  }
}
