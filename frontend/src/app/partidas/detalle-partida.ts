import { ChangeDetectionStrategy, Component, computed, inject, input, numberAttribute, signal } from '@angular/core';
import { CurrencyPipe, DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';

import { CuboCampos, CuboVista } from '../lineas/cubo/cubo';
import { LetreroCampos, LetreroVista } from '../lineas/letrero/letrero';
import { LitofanoCampos, LitofanoVista } from '../lineas/litofano/litofano';
import { LunaCampos } from '../lineas/luna/luna';
import { LunaParedCampos } from '../lineas/luna-pared/luna-pared';
import { PanelVersiones } from '../diseno/panel-versiones';
import { lineaUI } from '../lineas/registro';
import { StandCampos } from '../lineas/stand/stand';
import { urlWhatsapp } from '../ventas/ventas.service';
import { TallerService } from '../taller/taller.service';
import { Partida, PartidaCambios, PartidasService, mensajeError } from './partidas.service';
import { RevisionPiezas } from './revision-piezas';

@Component({
  selector: 'app-detalle-partida',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [CurrencyPipe, DatePipe, FormsModule, RouterLink, LitofanoVista, LitofanoCampos, LetreroVista, LetreroCampos, LunaCampos, LunaParedCampos, CuboCampos, CuboVista, PanelVersiones, RevisionPiezas, StandCampos],
  template: `
    @if (pedido(); as p) {
      <a [routerLink]="['/ordenes', p.orden_id]">← {{ p.folio }} · {{ p.cliente }}</a>
      <div class="titulo">
        <h1>{{ nombreProducto() }}</h1>
        <span class="fase {{ p.fase }}">{{ servicio.textoEstado(p) }}</span>
      </div>

      <div class="rejilla">
        <div class="tarjeta">
          @switch (p.linea) {
            @case ('litofano') {
              <app-litofano-vista [pedido]="$any(p)" [version]="version()" (cambio)="cambiarConfig($event)" />
            }
            @case ('letrero') {
              <app-letrero-vista [pedido]="$any(p)" [version]="version()" />
            }
            @case ('cubo') {
              <app-cubo-vista [pedido]="$any(p)" [version]="version()" (cambio)="cambiarConfig($event)" />
            }
            @default {
              @if (p.generado) {
                <img class="previa" [src]="servicio.urlPrevia(p.id, version())" alt="Vista previa" />
              }
            }
          }

          <div class="acciones">
            <button (click)="generar()" [disabled]="generando()">
              {{ generando() ? ui().generando : p.generado ? 'Volver a generar' : ui().generar }}
            </button>
            @if (p.version_aprobada) {
              <a class="boton" [href]="urlAprobada(p)">{{ ui().descargar }} · v{{ p.version_aprobada }} aprobada</a>
            } @else if (p.generado) {
              <a class="boton" [class.secundario]="conDiseno()" [href]="servicio.urlDescarga(p.id)">
                {{ ui().descargar }}{{ conDiseno() && p.version_aprobada === null ? ' (sin aprobar)' : '' }}</a>
            }
            <!-- con paso de diseño, el WhatsApp con la liga de aprobación está en el panel de versiones -->
            @if (!conDiseno() && whatsapp(); as w) {
              <a class="boton verde" [href]="w" target="_blank" rel="noopener">WhatsApp</a>
            }
            @if (p.generado) {
              <a class="boton secundario" routerLink="/redes" [queryParams]="{ partida: p.id }"
                title="Lleva la vista previa y las fotos de ángulos a Redes para publicarlas">Publicar en redes</a>
            }
          </div>
          @if (p.generado && ui().resumen(p); as r) {
            <p class="nota">{{ r }}</p>
          }
          @if (p.generado) { <app-revision-piezas [partida]="p" [version]="version()" /> }
          @if (error()) { <p class="error">{{ error() }}</p> }
          @if (conDiseno()) { <app-panel-versiones [partida]="p" (cambio)="recargar($event)" /> }
        </div>

        <div class="tarjeta datos">
          <div>
            <label>Estado</label>
            <select [ngModel]="p.estado" (ngModelChange)="cambiar({ estado: $event })">
              @for (e of servicio.linea(p.linea)?.flujo; track e.id) { <option [value]="e.id">{{ e.nombre }}</option> }
            </select>
            @if (p.bloqueo_produccion && !enTaller()) {
              <p class="candado">🔒 Para pasar a producción: {{ p.bloqueo_produccion }}</p>
            } @else if (!enTaller() && p.fase !== 'cancelado') {
              <button class="producir" (click)="producir()" [disabled]="mandando()">
                {{ mandando() ? 'Mandando…' : 'Mandar a producción' }}</button>
            } @else if (p.fase === 'produccion') {
              <p class="nota">En el taller · <a routerLink="/taller">ver tablero</a></p>
            }
          </div>
          @switch (p.linea) {
            @case ('litofano') { <app-litofano-campos [pedido]="$any(p)" (cambio)="cambiarConfig($event)" /> }
            @case ('letrero') { <app-letrero-campos [valor]="$any(p.config)" (cambio)="cambiarConfig($event)" /> }
            @case ('luna') { <app-luna-campos [valor]="$any(p.config)" (cambio)="cambiarConfig($event)" /> }
            @case ('luna_pared') { <app-luna-pared-campos [valor]="$any(p.config)" (cambio)="cambiarConfig($event)" /> }
            @case ('cubo') { <app-cubo-campos [valor]="$any(p.config)" (cambio)="cambiarConfig($event)" /> }
            @case ('stand') { <app-stand-campos [valor]="$any(p.config)" (cambio)="cambiarConfig($event)" /> }
          }
          <div class="doble">
            <div><label>Cantidad</label>
              <input type="number" min="1" step="1" [ngModel]="p.cantidad" (change)="cambiarNumero('cantidad', $event)" /></div>
            <div><label>Precio unitario</label>
              <input type="number" min="0" [ngModel]="p.precio" (change)="cambiarNumero('precio', $event)" /></div>
          </div>
          <p>Importe: <strong>{{ p.importe | currency: 'MXN' : 'symbol-narrow' }}</strong> 
            <small class="nota">· cobros en la <a [routerLink]="['/ordenes', p.orden_id]">orden {{ p.folio }}</a></small></p>
          <div><label>Notas</label>
            <textarea rows="3" [ngModel]="p.notas" (change)="cambiarTexto('notas', $event)"></textarea></div>
          @if (servicio.linea(p.linea)?.archivo; as a) {
            <div>
              <label>{{ a.etiqueta }}</label>
              <label class="boton secundario cambiar">
                {{ subiendo() ? 'Subiendo…' : p.archivos.length ? (a.cantidad > 1 ? 'Cambiar archivos' : 'Cambiar archivo') : 'Subir archivo' }}
                <input type="file" [accept]="a.acepta" [multiple]="a.cantidad > 1" (change)="cambiarArchivos($event)" hidden />
              </label>
              @if (p.archivos.length) { <a class="nota" [href]="servicio.urlArchivo(p.id)" target="_blank">ver el actual</a> }
            </div>
          }
          <p class="nota">Agregado {{ p.creado | date: 'd MMM y, HH:mm' }}</p>
          <button class="peligro" (click)="borrar()">Quitar de la orden</button>
        </div>
      </div>
    } @else if (error()) {
      <p class="error">{{ error() }}</p>
    }
  `,
  styles: `
    .titulo { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin: 12px 0; }
    .titulo h1 { margin: 0; }
    .rejilla { display: grid; grid-template-columns: 3fr 2fr; gap: 16px; align-items: start; }
    .previa { width: 100%; aspect-ratio: 3 / 2; object-fit: contain; border-radius: 8px; background: #111; }
    .acciones { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 14px; }
    .verde { background: #25a35a; }
    .datos { display: grid; gap: 12px; }
    .doble { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .nota { color: var(--suave); font-size: .85rem; margin: 8px 0 0; }
    .cambiar { display: inline-block; cursor: pointer; margin-right: 8px; }
    .producir { margin-top: 8px; width: 100%; min-height: 44px; }
    .candado { background: var(--borde); padding: 8px 10px; border-radius: 8px; font-size: .88rem; margin: 8px 0 0; }
    p { margin: 0; }
    @media (max-width: 760px) { .rejilla { grid-template-columns: 1fr; } }
  `,
})
export class DetallePartida {
  servicio = inject(PartidasService);
  private router = inject(Router);

  id = input.required({ transform: numberAttribute });
  pedido = signal<Partida | null>(null);
  ui = computed(() => lineaUI(this.pedido()?.linea ?? ''));
  generando = signal(false);
  subiendo = signal(false);
  error = signal('');
  version = signal(0);

  nombreProducto = computed(() => {
    const p = this.pedido();
    return p ? (this.servicio.linea(p.linea)?.productos.find((x) => x.id === p.producto)?.nombre ?? p.producto) : '';
  });
  /** La línea tiene paso de diseño: el cliente debe aprobar una versión antes de producir. */
  conDiseno = computed(() => !!this.servicio.linea(this.pedido()?.linea ?? '')?.flujo.some((x) => x.fase === 'diseno'));
  private taller = inject(TallerService);
  mandando = signal(false);
  enTaller = computed(() => ['produccion', 'listo', 'entregado'].includes(this.pedido()?.fase ?? ''));

  whatsapp = computed(() => {
    const p = this.pedido();
    return p ? urlWhatsapp(p.telefono, this.ui().mensaje(p)) : null;
  });

  ngOnInit() {
    this.servicio.ver(this.id()).subscribe({
      next: (p) => this.pedido.set(p),
      error: () => this.error.set('No se encontró el producto.'),
    });
  }

  /** Liga de la versión aprobada; 0 = aprobada antes de que hubiera versiones (se baja lo generado). */
  urlAprobada(p: Partida) {
    return p.version_aprobada
      ? `/api/partidas/${p.id}/versiones/${p.version_aprobada}/descarga`
      : this.servicio.urlDescarga(p.id);
  }

  recargar(p: Partida | null) {
    if (p) this.pedido.set(p);
    else this.servicio.ver(this.id()).subscribe((x) => this.pedido.set(x));
  }

  /** Crea su ruta de estaciones (y asigna impresora) y la pasa a producción. */
  producir() {
    this.mandando.set(true);
    this.error.set('');
    this.taller.producir(this.id()).subscribe({
      next: () => {
        this.mandando.set(false);
        this.recargar(null);
      },
      error: (e) => {
        this.mandando.set(false);
        this.error.set(mensajeError(e, 'No se pudo mandar a producción.'));
      },
    });
  }

  cambiarConfig(config: Record<string, unknown>) {
    this.cambiar({ config });
  }

  cambiar(cambios: PartidaCambios) {
    this.error.set('');
    this.servicio.actualizar(this.id(), cambios).subscribe({
      next: (p) => {
        this.pedido.set(p);
        this.version.update((v) => v + 1); // datos nuevos: refresca las vistas previas
      },
      error: (e) => {
        this.error.set(mensajeError(e, 'No se pudo guardar el cambio.'));
        // regresa los campos a lo que tiene el servidor (p. ej. el estado que el candado no dejo cambiar)
        const actual = this.pedido();
        this.pedido.set(null);
        this.servicio.ver(this.id()).subscribe((p) => this.pedido.set(p ?? actual));
      },
    });
  }

  cambiarNumero(campo: 'precio' | 'cantidad', ev: Event) {
    const valor = Number((ev.target as HTMLInputElement).value);
    if (!Number.isNaN(valor)) this.cambiar({ [campo]: valor });
  }

  cambiarTexto(campo: 'notas', ev: Event) {
    this.cambiar({ [campo]: (ev.target as HTMLInputElement).value });
  }

  /** Cambia el logo/fotos del cliente; luego hay que volver a generar. */
  cambiarArchivos(ev: Event) {
    const entrada = ev.target as HTMLInputElement;
    const archivos = Array.from(entrada.files ?? []);
    entrada.value = '';
    if (!archivos.length) return;
    this.subiendo.set(true);
    this.error.set('');
    this.servicio.cambiarArchivos(this.id(), archivos).subscribe({
      next: (p) => {
        this.pedido.set(p);
        this.version.update((v) => v + 1);
        this.subiendo.set(false);
      },
      error: (e) => {
        this.subiendo.set(false);
        this.error.set(mensajeError(e, 'No se pudo cambiar el archivo.'));
      },
    });
  }

    generar() {
    this.generando.set(true);
    this.error.set('');
    this.servicio.generar(this.id()).subscribe({
      next: (p) => {
        this.pedido.set(p);
        this.version.update((v) => v + 1);
        this.generando.set(false);
      },
      error: (e) => {
        this.generando.set(false);
        this.error.set(mensajeError(e, 'No se pudieron generar los archivos.'));
      },
    });
  }

  borrar() {
    const p = this.pedido();
    if (!p || !confirm('¿Quitar este producto de la orden y borrar sus archivos?')) return;
    this.servicio.borrar(this.id()).subscribe({
      next: () => this.router.navigate(['/ordenes', p.orden_id]),
      error: (e) => this.error.set(mensajeError(e, 'No se pudo quitar el producto.')),
    });
  }
}
