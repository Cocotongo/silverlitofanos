import { ChangeDetectionStrategy, Component, computed, effect, inject, input, numberAttribute, signal } from '@angular/core';
import { CurrencyPipe } from '@angular/common';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { catchError, of, switchMap } from 'rxjs';

import { LetreroNuevo } from '../lineas/letrero/letrero';
import { LitofanoNuevo } from '../lineas/litofano/litofano';
import { LunaNuevo } from '../lineas/luna/luna';
import { LunaParedNuevo } from '../lineas/luna-pared/luna-pared';
import { StandNuevo } from '../lineas/stand/stand';
import { VentasService } from '../ventas/ventas.service';
import { PartidasService, mensajeError } from './partidas.service';

@Component({
  selector: 'app-nueva-partida',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [ReactiveFormsModule, CurrencyPipe, RouterLink, LitofanoNuevo, LetreroNuevo, LunaNuevo, LunaParedNuevo, StandNuevo],
  template: `
    <a [routerLink]="['/ordenes', id()]">← {{ orden()?.folio ?? 'Orden' }}@if (orden(); as o) { · {{ o.cliente.nombre }} }</a>
    <h1>Agregar producto</h1>
    <form class="tarjeta rejilla" [formGroup]="form" (ngSubmit)="guardar()">
      @if (linea()?.archivo; as a) {
        <div class="foto">
          <label>{{ a.etiqueta }}</label>
          <label class="zona" [class.con-foto]="archivos.length" [class.varias]="a.cantidad > 1">
            @for (v of vistas(); track $index) {
              <img [src]="v" alt="Archivo elegido" />
            } @empty {
              @if (archivos.length) {
                <span>{{ archivos[0].name }}</span>
              } @else {
                <span>{{ a.cantidad > 1 ? 'Toca para elegir las ' + a.cantidad + ' fotos (en orden: frente, derecha, atrás, izquierda)' : 'Toca para elegir el archivo' }}</span>
              }
            }
            <input type="file" [accept]="a.acepta" [multiple]="a.cantidad > 1" (change)="elegirArchivo($event)" hidden />
          </label>
          @if (a.cantidad > 1 && archivos.length && archivos.length !== a.cantidad) {
            <p class="error">Elegiste {{ archivos.length }} de {{ a.cantidad }} fotos.</p>
          }
        </div>
      } @else {
        @switch (linea()?.id) {
          @case ('letrero') { <app-letrero-nuevo [base]="$any(producto()?.config)" (config)="config.set($event)" /> }
          @case ('luna') { <app-luna-nuevo [base]="$any(producto()?.config)" (config)="config.set($event)" /> }
          @case ('luna_pared') { <app-luna-pared-nuevo [base]="$any(producto()?.config)" (config)="config.set($event)" /> }
        }
      }

      <div class="campos">
        <div>
          <label>Producto</label>
          <select formControlName="producto" (change)="cambiarProducto()">
            @for (l of servicio.lineas(); track l.id) {
              <optgroup [label]="l.nombre">
                @for (p of l.productos; track p.id) {
                  <option [value]="l.id + '/' + p.id">{{ p.nombre }} · {{ p.precio | currency: 'MXN' : 'symbol-narrow' : '1.0-0' }}</option>
                }
              </optgroup>
            }
          </select>
        </div>
        @switch (linea()?.id) {
          @case ('litofano') { <app-litofano-nuevo (config)="config.set($event)" /> }
          @case ('stand') { <app-stand-nuevo [base]="$any(producto()?.config)" (config)="config.set($event)" /> }
        }
        <div class="doble">
          <div><label for="cantidad">Cantidad</label><input id="cantidad" type="number" min="1" step="1" formControlName="cantidad" /></div>
          <div><label for="precio">Precio unitario</label><input id="precio" type="number" min="0" formControlName="precio" /></div>
        </div>
        <p class="importe">Importe: <strong>{{ importe() | currency: 'MXN' : 'symbol-narrow' }}</strong></p>
        <div><label for="notas">Notas del producto</label><textarea id="notas" rows="2" formControlName="notas" placeholder="Texto, fecha, base RGB…"></textarea></div>
        @if (error()) { <p class="error">{{ error() }}</p> }
        <button type="submit" [disabled]="form.invalid || faltaArchivo() || guardando()">
          {{ guardando() ? 'Guardando…' : 'Agregar a la orden' }}
        </button>
      </div>
    </form>
  `,
  styles: `
    .rejilla { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
    .campos { display: grid; gap: 12px; align-content: start; }
    .doble { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .importe { margin: 0; }
    .zona { display: grid; place-items: center; min-height: 260px; border: 2px dashed var(--borde);
      border-radius: 10px; cursor: pointer; color: var(--suave); overflow: hidden; margin: 0; }
    .zona.con-foto { border-style: solid; }
    .zona img { width: 100%; height: 100%; object-fit: contain; filter: grayscale(1); }
    .zona.varias.con-foto { grid-template-columns: 1fr 1fr; gap: 4px; padding: 4px; }
    .zona.varias img { aspect-ratio: 1; object-fit: cover; }
    @media (max-width: 700px) { .rejilla { grid-template-columns: 1fr; } }
  `,
})
export class NuevaPartida {
  servicio = inject(PartidasService);
  private ventas = inject(VentasService);
  private router = inject(Router);
  private fb = inject(FormBuilder);

  config = signal<Record<string, unknown>>({});
  vistas = signal<string[]>([]);
  guardando = signal(false);
  error = signal('');
  archivos: File[] = [];

  /** id de la orden (de la ruta /ordenes/:id/partidas/nueva). */
  id = input.required({ transform: numberAttribute });
  orden = toSignal(toObservable(this.id).pipe(switchMap((id) => this.ventas.ver(id).pipe(catchError(() => of(null))))));

  form = this.fb.nonNullable.group({
    producto: ['litofano/panel-150'],
    cantidad: [1, [Validators.required, Validators.min(1)]],
    precio: [0, [Validators.required, Validators.min(0)]],
    notas: [''],
  });

  // el valor del producto es "linea/producto"
  private eleccion = signal(this.form.controls.producto.value);
  linea = computed(() => this.servicio.linea(this.eleccion().split('/')[0]));
  producto = computed(() => this.linea()?.productos.find((p) => p.id === this.eleccion().split('/')[1]));
  private valores = toSignal(this.form.valueChanges, { initialValue: this.form.getRawValue() });
  importe = computed(() => (Number(this.valores().cantidad) || 0) * (Number(this.valores().precio) || 0));
  private elegidos = signal(0);
  faltaArchivo = computed(() => {
    const a = this.linea()?.archivo;
    return !!a?.requerido && this.elegidos() !== (a.cantidad || 1);
  });

  constructor() {
    // cuando llega el catalogo, pone el precio del producto elegido
    effect(() => {
      if (this.servicio.lineas().length) this.cambiarProducto();
    });
  }

  cambiarProducto() {
    const valor = this.form.controls.producto.value;
    const [linea, id] = valor.split('/');
    if (linea !== this.linea()?.id) {
      this.config.set({});
      this.quitarArchivo();
    }
    this.eleccion.set(valor);
    const p = this.servicio.linea(linea)?.productos.find((x) => x.id === id);
    if (p) this.form.controls.precio.setValue(p.precio);
  }

  elegirArchivo(ev: Event) {
    const cantidad = this.linea()?.archivo?.cantidad || 1;
    const elegidos = Array.from((ev.target as HTMLInputElement).files ?? []).slice(0, cantidad);
    if (!elegidos.length) return;
    this.quitarArchivo();
    this.archivos = elegidos;
    this.elegidos.set(elegidos.length);
    this.vistas.set(elegidos.filter((a) => a.type.startsWith('image/')).map((a) => URL.createObjectURL(a)));
  }

  private quitarArchivo() {
    for (const v of this.vistas()) URL.revokeObjectURL(v);
    this.vistas.set([]);
    this.archivos = [];
    this.elegidos.set(0);
  }

  guardar() {
    if (this.faltaArchivo()) return;
    const { producto, ...resto } = this.form.getRawValue();
    const [linea, id] = producto.split('/');
    const datos = new FormData();
    for (const [k, v] of Object.entries(resto)) {
      if (v !== '' && v !== null) datos.append(k, String(v));
    }
    datos.append('linea', linea);
    datos.append('producto', id);
    datos.append('config', JSON.stringify(this.config()));
    if (this.archivos.length === 1) datos.append('archivo', this.archivos[0]);
    else for (const a of this.archivos) datos.append('archivos', a);
    this.guardando.set(true);
    this.servicio.crear(this.id(), datos).subscribe({
      next: () => this.router.navigate(['/ordenes', this.id()]),
      error: (e) => {
        this.guardando.set(false);
        this.error.set(mensajeError(e, 'No se pudo agregar el producto.'));
      },
    });
  }
}
