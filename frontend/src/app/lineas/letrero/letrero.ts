import { Component, computed, effect, inject, input, output, signal } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { catchError, debounceTime, map, of, switchMap } from 'rxjs';

import { Pedido } from '../../pedidos/pedidos.service';
import { LineaUI } from '../lineas';
import { ESTILOS_UI, EstilosGaleria } from './estilos-galeria';
import { Letrero3D } from './vista-3d';
import { ConfigLetrero, LetreroService, RevisionLetrero } from './letrero.service';

type PedidoLetrero = Pedido<ConfigLetrero>;

export const LETRERO_UI: LineaUI = {
  subtitulo: (p) =>
    `«${p.config['texto']}» · ${String(p.config['fuente']).replace(/-(Regular|Bold)$/, '')}` +
    (p.config['estilo'] && p.config['estilo'] !== 'relleno'
      ? ' · ' + (ESTILOS_UI.find((e) => e.id === p.config['estilo'])?.titulo ?? '').toLowerCase()
      : ''),
  resumen: (p) =>
    `${p.resumen['medidas']} · ${p.resumen['piezas']} piezas · ≈ ${p.resumen['gramos']} g · perfil ${p.resumen['perfil_nombre']}`,
  generar: 'Generar piezas',
  generando: 'Generando piezas…',
  descargar: 'Descargar STL',
  mensaje: (p) => `Hola ${p.cliente}, te comparto el diseño de tu letrero (pedido #${p.id}).`,
};

/** Texto, fuente, altura y perfil: en "nuevo pedido" y en el detalle. */
@Component({
  selector: 'app-letrero-campos',
  imports: [FormsModule, EstilosGaleria],
  template: `
    <div><label>Texto del letrero</label>
      <input [ngModel]="valor().texto" (change)="poner('texto', $any($event.target).value)" maxlength="80" /></div>
    <div class="doble">
      <div>
        <label>Fuente</label>
        <select [ngModel]="valor().fuente" (ngModelChange)="poner('fuente', $event)">
          @for (f of fuentes(); track f.id) { <option [value]="f.id">{{ f.nombre }} · {{ f.tipo }}</option> }
        </select>
      </div>
      <div><label>Alto de letra (mm)</label>
        <input type="number" min="10" max="400" [ngModel]="valor().altura"
          (change)="poner('altura', +$any($event.target).value)" /></div>
    </div>
    <div>
      <label>Estilo</label>
      <app-estilos-galeria [valor]="valor().estilo ?? 'relleno'" (elegir)="poner('estilo', $event)" />
    </div>
    <div>
      <label>Perfil de tira / proveedor</label>
      <select [ngModel]="valor().perfil_id ?? perfiles()[0]?.id" (ngModelChange)="poner('perfil_id', +$event)">
        @for (p of perfiles(); track p.id) {
          <option [value]="p.id">{{ p.nombre }} · tira {{ p.ancho_tira }} mm</option>
        }
      </select>
    </div>
  `,
  styles: `
    :host { display: grid; gap: 12px; }
    .doble { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  `,
})
export class LetreroCampos {
  private servicio = inject(LetreroService);
  valor = input.required<ConfigLetrero>();
  cambio = output<Partial<ConfigLetrero>>();

  fuentes = toSignal(this.servicio.fuentesDetalle(), { initialValue: [] });
  perfiles = toSignal(this.servicio.perfiles(), { initialValue: [] });

  poner<K extends keyof ConfigLetrero>(campo: K, v: ConfigLetrero[K]) {
    if (v === this.valor()[campo]) return;
    this.cambio.emit({ [campo]: v } as Partial<ConfigLetrero>);
  }
}

/** Medidas, piezas y avisos del diseño (se recalcula al cambiar texto, fuente, alto, estilo o perfil). */
@Component({
  selector: 'app-letrero-revision',
  template: `
    @if (revision(); as r) {
      @if (r.error) {
        <p class="aviso">⚠ {{ r.error }}</p>
      } @else {
        <div class="datos">
          <span><b>{{ r.medidas }}</b>medidas</span>
          <span><b>{{ r.piezas }}</b>piezas</span>
          @if (r.gramos != null) {
            <span><b>≈ {{ r.gramos }} g</b>{{ r.filamento_m }} m de filamento</span>
            <span><b>{{ r.tira_m }} m</b>de tira LED</span>
            <span><b>{{ r.impresiones }}</b>{{ r.impresiones === 1 ? 'impresión' : 'impresiones' }} de cama</span>
          }
        </div>
        <p class="nota">Piezas: {{ r.medidas_piezas.join(' · ') }} mm</p>
        @if (r.advertencias.length) {
          @for (a of r.advertencias; track a) { <p class="aviso">⚠ {{ a }}</p> }
        } @else {
          <p class="ok">✓ Sin avisos: la tira cabe en todo el letrero</p>
        }
      }
    }
  `,
  styles: `
    .nota { color: var(--suave); font-size: .85rem; margin: 4px 0 0; }
    .aviso { color: #8a5a10; background: #fdf1dc; border-radius: 8px; padding: 6px 10px; font-size: .85rem; margin: 6px 0 0; }
    .ok { color: var(--ok); background: color-mix(in srgb, var(--ok) 12%, transparent); border-radius: 8px;
      padding: 6px 10px; font-size: .85rem; margin: 6px 0 0; }
    .datos { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 6px; margin-top: 6px; }
    .datos span { display: grid; background: var(--fondo); border: 1px solid var(--borde); border-radius: 8px;
      padding: 6px 8px; font-size: .75rem; color: var(--suave); }
    .datos b { color: var(--texto); font-size: .9rem; }
  `,
})
export class LetreroRevision {
  private servicio = inject(LetreroService);
  config = input.required<Partial<ConfigLetrero>>();
  revision = toSignal(
    toObservable(this.config).pipe(
      debounceTime(300),
      switchMap((c) =>
        this.servicio.revision(c).pipe(
          map((r): RevisionLetrero & { error?: string } => r),
          catchError((e) =>
            of<RevisionLetrero & { error?: string }>({ medidas: '', piezas: 0, medidas_piezas: [], advertencias: [],
                 error: typeof e.error?.detail === 'string' ? e.error.detail : 'No se pudo revisar el diseño' }),
          ),
        ),
      ),
    ),
  );
}

/** Columna izquierda de "nuevo pedido": campos y vista previa en vivo. */
@Component({
  selector: 'app-letrero-nuevo',
  imports: [LetreroCampos, LetreroRevision],
  template: `
    <app-letrero-campos [valor]="valor()" (cambio)="cambiar($event)" />
    <figure>
      <img [src]="ensayo()" alt="Vista previa del letrero" (error)="sinVista.set(true)" (load)="sinVista.set(false)" />
      <figcaption>{{ sinVista() ? 'No se pudo dibujar: revisa el texto o la fuente' : leyenda }}</figcaption>
    </figure>
    <app-letrero-revision [config]="valor()" />
  `,
  styles: `
    :host { display: grid; gap: 12px; align-content: start; }
    figure { margin: 0; }
    img { width: 100%; border-radius: 8px; background: #16161a; min-height: 80px; }
    figcaption { font-size: .8rem; color: var(--suave); margin-top: 4px; text-align: center; }
  `,
})
export class LetreroNuevo {
  private servicio = inject(LetreroService);
  /** Valores iniciales del producto elegido (alto de letra). */
  base = input<Partial<ConfigLetrero>>({});
  config = output<Partial<ConfigLetrero>>();

  private cambios = signal<Partial<ConfigLetrero>>({ texto: 'SilVer', fuente: 'Pacifico-Regular' });
  valor = computed(
    () => ({ altura: 120, perfil_id: null, estilo: 'relleno', ...this.base(), ...this.cambios() }) as ConfigLetrero,
  );
  ensayo = computed(() => this.servicio.urlEnsayo(this.valor()));
  sinVista = signal(false);
  leyenda = LEYENDA;

  constructor() {
    effect(() => this.config.emit(this.valor()));
  }

  cambiar(c: Partial<ConfigLetrero>) {
    this.cambios.update((v) => ({ ...v, ...c }));
  }
}

const LEYENDA = 'Azul = cortes y colas de milano · rojo = trazos donde no cabe la tira';

/** Detalle: vista previa, vista 3D con montaje y acomodo en la cama, con avisos y datos para cotizar. */
@Component({
  selector: 'app-letrero-vista',
  imports: [LetreroRevision, Letrero3D],
  template: `
    @let p = pedido();
    @if (p.generado) {
      <div class="pestanas" role="tablist">
        @for (t of pestanas; track t.id) {
          <button type="button" role="tab" [attr.aria-selected]="vista() === t.id" [class.secundario]="vista() !== t.id"
            (click)="vista.set(t.id)">{{ t.texto }}</button>
        }
      </div>
    }
    @switch (p.generado ? vista() : 'previa') {
      @case ('3d') {
        <app-letrero-3d [pedidoId]="p.id" [version]="version()" [estilo]="p.config.estilo ?? 'relleno'"
          [profundidad]="p.resumen['perfil']?.profundidad ?? 50" />
      }
      @case ('camas') {
        <figure>
          <img [src]="'/api/lineas/letrero/pedidos/' + p.id + '/camas.png?v=' + version()" alt="Piezas acomodadas en la cama" />
          <figcaption>Cada recuadro es una impresión. En el ZIP, la carpeta «camas» trae un STL por impresión, ya acomodado.</figcaption>
        </figure>
        @for (c of p.resumen['camas'] ?? []; track c.archivo) {
          <p class="nota">{{ c.archivo }}: {{ c.parte }} de las piezas {{ c.piezas.join(', ') }}</p>
        }
      }
      @default {
        <figure>
          <img [src]="p.generado ? '/api/pedidos/' + p.id + '/previa?v=' + version() : ensayo()" alt="Vista previa del letrero" />
          <figcaption>{{ p.generado ? 'Piezas generadas. ' + leyenda : 'Vista previa rápida, todavía sin piezas. ' + leyenda }}</figcaption>
        </figure>
      }
    }
    @if (p.generado) {
      <div class="datos">
        <span><b>≈ {{ p.resumen['gramos'] }} g</b>{{ p.resumen['filamento_m'] ?? '–' }} m de filamento</span>
        <span><b>{{ p.resumen['tira_m'] ?? '–' }} m</b>de tira LED</span>
        <span><b>{{ p.resumen['impresiones'] ?? '–' }}</b>impresiones de carcasa</span>
      </div>
      <p class="nota">Piezas: {{ p.resumen['medidas_piezas']?.join(' · ') }} mm</p>
      @for (a of p.resumen['advertencias'] ?? []; track a) { <p class="aviso">⚠ {{ a }}</p> }
    } @else {
      <app-letrero-revision [config]="p.config" />
    }
  `,
  styles: `
    figure { margin: 0; }
    img { width: 100%; border-radius: 8px; background: #16161a; }
    figcaption { font-size: .8rem; color: var(--suave); margin-top: 4px; text-align: center; }
    .nota { color: var(--suave); font-size: .85rem; margin: 8px 0 0; }
    .aviso { color: #8a5a10; background: #fdf1dc; border-radius: 8px; padding: 6px 10px; font-size: .85rem; margin: 6px 0 0; }
    .pestanas { display: flex; gap: 6px; margin-bottom: 8px; }
    .pestanas button { padding: 5px 12px; font-size: .85rem; }
    .datos { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 6px; margin-top: 8px; }
    .datos span { display: grid; background: var(--fondo); border: 1px solid var(--borde); border-radius: 8px;
      padding: 6px 8px; font-size: .75rem; color: var(--suave); }
    .datos b { color: var(--texto); font-size: .9rem; }
  `,
})
export class LetreroVista {
  private servicio = inject(LetreroService);
  pedido = input.required<PedidoLetrero>();
  version = input(0);
  leyenda = LEYENDA;
  pestanas = [
    { id: 'previa', texto: 'De frente' },
    { id: '3d', texto: '3D y montaje' },
    { id: 'camas', texto: 'Camas' },
  ] as const;
  vista = signal<'previa' | '3d' | 'camas'>('previa');
  ensayo = computed(() => this.servicio.urlEnsayo(this.pedido().config) + `&v=${this.version()}`);
}
