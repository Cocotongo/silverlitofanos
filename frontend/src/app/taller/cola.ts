import { ChangeDetectionStrategy, Component, DestroyRef, OnInit, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { mensajeError } from '../partidas/partidas.service';
import { TarjetaTaller } from './tarjeta-taller';
import { AccionTarea, ColaImpresora, Impresora, TallerService, duracion } from './taller.service';

/**
 * Cola de impresión: una columna por impresora (KE, P2S…) con lo que está imprimiendo y lo que sigue,
 * ordenado por fecha de entrega. Muestra las horas de cama que le quedan a cada una.
 */
@Component({
  selector: 'app-cola-impresion',
  imports: [RouterLink, TarjetaTaller],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="encabezado">
      <h1>Cola de impresión</h1>
      <nav class="sub">
        <a class="boton secundario" routerLink="/taller">← Tablero</a>
        <a class="boton secundario" routerLink="/taller/impresoras">Impresoras</a>
        <button class="secundario" (click)="cargar()" [disabled]="cargando()" aria-label="Actualizar">↻</button>
      </nav>
    </div>

    @if (error()) { <p class="error" role="alert">{{ error() }}</p> }

    @if (colas(); as cs) {
      <div class="colas" [class.cargando]="cargando()">
        @for (c of cs; track c.impresora?.id ?? 0) {
          <section class="cola" [attr.aria-label]="c.impresora?.nombre ?? 'Sin asignar'">
            <header>
              <h2>{{ c.impresora?.nombre ?? 'Sin impresora asignada' }}</h2>
              @if (c.impresora; as i) {
                <small>{{ i.cama_x }}×{{ i.cama_y }}×{{ i.cama_z }} mm{{ i.multicolor ? ' · multicolor (AMS)' : '' }}</small>
              }
              <p class="carga"><strong>{{ duracion(c.minutos) }}</strong> de cama · {{ c.tareas.length }}
                {{ c.tareas.length === 1 ? 'trabajo' : 'trabajos' }}</p>
            </header>
            @for (t of c.tareas; track t.partida_id) {
              <app-tarjeta-taller [tarjeta]="t" [impresoras]="impresoras()" [ocupado]="ocupado() === t.partida_id"
                                  (accion)="ejecutar($event)" />
            } @empty {
              <p class="vacio">Libre. Nada en cola.</p>
            }
          </section>
        } @empty {
          <p class="vacio">No hay impresoras activas. <a routerLink="/taller/impresoras">Agrega una</a>.</p>
        }
      </div>
    } @else if (cargando()) {
      <p class="vacio">Cargando la cola…</p>
    }
  `,
  styles: `
    .encabezado { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap;
      margin-bottom: 16px; }
    .encabezado h1 { margin: 0; }
    .sub { display: flex; gap: 8px; }
    .colas { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; align-items: start; }
    .colas.cargando { opacity: .7; }
    .cola { background: color-mix(in srgb, var(--borde) 45%, transparent); border-radius: 12px; padding: 12px;
      grid-template-columns: minmax(0, 1fr);
      display: grid; gap: 10px; }
    .cola header { display: grid; gap: 2px; }
    .cola h2 { font-size: 1.1rem; margin: 0; }
    .cola small, .carga { color: var(--suave); margin: 0; }
    .carga strong { color: var(--texto); font-size: 1.2rem; }
    .vacio { color: var(--suave); margin: 4px; }
  `,
})
export class ColaImpresion implements OnInit {
  private taller = inject(TallerService);
  private destroyRef = inject(DestroyRef);

  duracion = duracion;
  colas = signal<ColaImpresora[] | null>(null);
  impresoras = signal<Impresora[]>([]);
  cargando = signal(false);
  error = signal('');
  ocupado = signal<number | null>(null);

  ngOnInit() {
    this.cargar();
    this.taller.impresoras().subscribe({ next: (l) => this.impresoras.set(l.filter((i) => i.activa)), error: () => {} });
    const reloj = setInterval(() => {
      if (!this.ocupado() && document.visibilityState === 'visible') this.cargar(true);
    }, 30_000);
    this.destroyRef.onDestroy(() => clearInterval(reloj));
  }

  cargar(silencioso = false) {
    if (!silencioso) this.cargando.set(true);
    this.taller.cola().subscribe({
      next: (c) => {
        this.colas.set(c);
        this.error.set('');
        this.cargando.set(false);
      },
      error: (e) => {
        this.error.set(mensajeError(e, 'No se pudo cargar la cola de impresión.'));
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
