import { ChangeDetectionStrategy, Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { mensajeError } from '../partidas/partidas.service';
import { TarjetaTaller } from './tarjeta-taller';
import { AccionTarea, Impresora, TallerService, Tablero } from './taller.service';

const CLAVE_ESTACION = 'silver.taller.estacion';
const REFRESCO_MS = 30_000;

function leerEstacion(): string {
  try {
    return localStorage.getItem(CLAVE_ESTACION) ?? '';
  } catch {
    return '';
  }
}

function guardarEstacion(valor: string) {
  try {
    if (valor) localStorage.setItem(CLAVE_ESTACION, valor);
    else localStorage.removeItem(CLAVE_ESTACION);
  } catch {
    /* sin almacenamiento: el filtro vive solo en esta sesión */
  }
}

/**
 * Tablero del taller: una columna por estación. En tablet se elige «Mi estación»
 * y se ve una sola columna con botones grandes. Se refresca solo cada 30 s.
 */
@Component({
  selector: 'app-tablero',
  imports: [RouterLink, TarjetaTaller],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="encabezado">
      <h1>Taller</h1>
      <nav class="sub">
        <a class="boton secundario" routerLink="/taller/cola">Cola de impresión</a>
        <a class="boton secundario" routerLink="/taller/impresoras">Impresoras</a>
      </nav>
    </div>

    <div class="herramientas">
      <div class="filtros" role="tablist" aria-label="Mi estación">
        <button role="tab" [class.secundario]="estacion() !== ''" [attr.aria-selected]="estacion() === ''"
                (click)="elegir('')">Todas</button>
        @for (c of columnas(); track c.id) {
          <button role="tab" [class.secundario]="estacion() !== c.id" [attr.aria-selected]="estacion() === c.id"
                  (click)="elegir(c.id)">{{ c.nombre }} <span class="cuenta">{{ c.tarjetas.length }}</span></button>
        }
      </div>
      <button class="secundario" (click)="cargar()" [disabled]="cargando()" aria-label="Actualizar">↻</button>
    </div>

    @if (error()) { <p class="error" role="alert">{{ error() }}</p> }

    @if (tablero(); as tb) {
      <div class="columnas" [class.una]="estacion() !== ''" [class.cargando]="cargando()">
        @for (c of visibles(); track c.id) {
          <section class="columna" [attr.aria-label]="c.nombre">
            <h2>{{ c.nombre }} <span class="cuenta">{{ c.tarjetas.length }}</span></h2>
            @for (t of c.tarjetas; track t.partida_id) {
              <app-tarjeta-taller [tarjeta]="t" [impresoras]="impresoras()" [ocupado]="ocupado() === t.partida_id"
                                  (accion)="ejecutar($event)" />
            } @empty {
              <p class="vacio">Nada aquí.</p>
            }
          </section>
        }
      </div>
    } @else if (cargando()) {
      <p class="vacio">Cargando el taller…</p>
    }
  `,
  styles: `
    /* el tablero usa todo el ancho de la pantalla, no la columna de 1000 px del resto de la app */
    :host { display: block; width: min(calc(100vw - 32px), 1800px); position: relative; left: 50%;
      transform: translateX(-50%); }
    .encabezado { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
    .encabezado h1 { margin: 0; }
    .sub { display: flex; gap: 8px; }
    .herramientas { display: flex; gap: 8px; align-items: flex-start; margin: 16px 0; }
    .filtros { display: flex; gap: 6px; flex-wrap: wrap; flex: 1; }
    .filtros button { min-height: 44px; }
    .cuenta { font-size: .8em; opacity: .7; margin-left: 2px; }
    .columnas { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(250px, 1fr); gap: 12px;
      overflow-x: auto; padding-bottom: 8px; align-items: start; }
    .columnas.una { grid-auto-flow: row; grid-auto-columns: auto; max-width: 640px; margin: 0 auto; }
    .columnas.cargando { opacity: .7; }
    .columna { background: color-mix(in srgb, var(--borde) 45%, transparent); border-radius: 12px; padding: 10px;
      grid-template-columns: minmax(0, 1fr);
      display: grid; gap: 10px; align-content: start; }
    .columna h2 { font-size: 1rem; margin: 2px 4px; }
    .vacio { color: var(--suave); margin: 4px; }
    @media (max-width: 700px) { .encabezado .sub { width: 100%; } .sub a { flex: 1; text-align: center; } }
  `,
})
export class TableroTaller implements OnInit {
  private taller = inject(TallerService);
  private destroyRef = inject(DestroyRef);

  tablero = signal<Tablero | null>(null);
  impresoras = signal<Impresora[]>([]);
  cargando = signal(false);
  error = signal('');
  /** partida_id con una acción en vuelo */
  ocupado = signal<number | null>(null);
  estacion = signal(leerEstacion());

  columnas = computed(() => {
    const tb = this.tablero();
    if (!tb) return [];
    // el API ya manda «Por iniciar» como primera columna
    return tb.estaciones.map((c) => ({ ...c, tarjetas: tb.tarjetas.filter((t) => t.columna === c.id) }));
  });

  visibles = computed(() => {
    const e = this.estacion();
    const cols = this.columnas();
    // una estación sin tarjetas puede desaparecer del tablero; si era la elegida, no dejamos la vista vacía
    return e && cols.some((c) => c.id === e) ? cols.filter((c) => c.id === e) : cols;
  });

  ngOnInit() {
    this.cargar();
    this.taller.impresoras().subscribe({ next: (l) => this.impresoras.set(l.filter((i) => i.activa)), error: () => {} });
    const reloj = setInterval(() => {
      if (!this.ocupado() && document.visibilityState === 'visible') this.cargar(true);
    }, REFRESCO_MS);
    this.destroyRef.onDestroy(() => clearInterval(reloj));
  }

  elegir(id: string) {
    this.estacion.set(id);
    guardarEstacion(id);
  }

  cargar(silencioso = false) {
    if (!silencioso) this.cargando.set(true);
    this.taller.tablero().subscribe({
      next: (tb) => {
        this.tablero.set(tb);
        this.error.set('');
        this.cargando.set(false);
      },
      error: (e) => {
        this.error.set(mensajeError(e, 'No se pudo cargar el taller. Revisa la conexión.'));
        this.cargando.set(false);
      },
    });
  }

  ejecutar(a: AccionTarea) {
    this.ocupado.set(a.tarjeta.partida_id);
    this.error.set('');
    this.taller.ejecutar(a).subscribe({
      next: () => {
        this.ocupado.set(null);
        this.cargar(true);
      },
      error: (e) => {
        this.ocupado.set(null);
        this.error.set(mensajeError(e, 'No se pudo guardar el cambio.'));
        this.cargar(true);
      },
    });
  }
}
