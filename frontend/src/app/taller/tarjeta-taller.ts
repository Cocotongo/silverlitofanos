import { ChangeDetectionStrategy, Component, computed, input, output, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ChipEntrega } from '../ui/chip-entrega';
import { esUrgente } from '../ventas/ventas.service';
import { AccionTarea, Impresora, Tarjeta, duracion } from './taller.service';

/** Tarjeta de una partida en el taller, con botones grandes para tablet. Solo emite acciones. */
@Component({
  selector: 'app-tarjeta-taller',
  imports: [RouterLink, ChipEntrega],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @let t = tarjeta();
    <article class="tarjeta-t" [class]="'tono-' + tono()">
      <header>
        @if (t.miniatura) { <img [src]="t.miniatura" alt="" loading="lazy" /> }
        <div class="titulo">
          <a [routerLink]="['/partidas', t.partida_id]"><strong>{{ t.cantidad > 1 ? t.cantidad + ' × ' : '' }}{{ t.producto }}</strong></a>
          <small>{{ t.folio }} · {{ t.cliente }}</small>
          <app-chip-entrega [fecha]="t.fecha_compromiso" estado="aceptada" />
        </div>
      </header>

      @if (t.tarea; as ta) {
        <p class="estado-t">
          <span class="punto"></span><span>{{ textoEstado() }}@if (ta.estacion === 'impresion') {
            · {{ ta.impresora ?? 'sin impresora' }} · {{ duracion(ta.minutos_estimados) }} est.@if (ta.intentos > 1) { · intento {{ ta.intentos }}}}</span>
        </p>
        @if (ta.problema) { <p class="problema">⚠ {{ ta.problema }}</p> }
        @if (t.notas) { <p class="notas">{{ t.notas }}</p> }
        <ol class="ruta" aria-label="Ruta">
          @for (r of t.ruta; track r.id) {
            <li [class.hecha]="r.estado === 'hecha'" [class.actual]="r.id === ta.id" [title]="r.estacion_nombre">{{ r.estacion_nombre }}</li>
          }
        </ol>

        @if (ta.estacion === 'impresion' && ta.estado !== 'en_curso' && impresoras().length) {
          <label class="sel">Impresora
            <select (change)="asignar($any($event.target).value)" [disabled]="ocupado()">
              <option value="" [selected]="!ta.impresora_id">Sin asignar</option>
              @for (i of impresoras(); track i.id) { <option [value]="i.id" [selected]="i.id === ta.impresora_id">{{ i.nombre }}{{ i.multicolor ? ' (AMS)' : '' }}</option> }
            </select>
          </label>
        }

        @if (motivo() !== null) {
          <div class="motivo">
            <input [value]="motivo()" (input)="motivo.set($any($event.target).value)"
                   [placeholder]="pidiendo() === 'fallo' ? '¿Qué falló? (se despegó, se atoró…)' : '¿Qué pasa?'" aria-label="Motivo" />
            <div class="botones">
              <button class="secundario" (click)="motivo.set(null)">Cancelar</button>
              <button (click)="confirmarMotivo()" [disabled]="ocupado()">{{ pidiendo() === 'fallo' ? 'Reimprimir' : 'Pausar' }}</button>
            </div>
          </div>
        } @else {
          <div class="botones">
            @switch (ta.estado) {
              @case ('en_curso') {
                @if (ta.estacion === 'impresion') {
                  <input class="gramos" type="number" min="0" inputmode="decimal" placeholder="gramos"
                         [value]="gramos() ?? ''" (input)="gramos.set($any($event.target).valueAsNumber || null)" aria-label="Gramos reales" />
                }
                <button class="ok" (click)="emitir('terminar')" [disabled]="ocupado()">✓ Terminar</button>
                <button class="secundario" (click)="pedir('pausar')" [disabled]="ocupado()">Pausar</button>
                @if (ta.estacion === 'impresion') {
                  <button class="secundario peligro-t" (click)="pedir('fallo')" [disabled]="ocupado()">Falló</button>
                }
              }
              @default {
                <button (click)="emitir('iniciar')" [disabled]="ocupado() || (ta.estacion === 'impresion' && !ta.impresora_id)">
                  ▶ {{ ta.estado === 'pausada' ? 'Reanudar' : 'Iniciar' }}
                </button>
              }
            }
          </div>
        }
      } @else {
        @if (t.bloqueo) {
          <p class="bloqueo">🔒 {{ t.bloqueo }}</p>
        } @else {
          <div class="botones"><button (click)="accion.emit({ tipo: 'producir', tarjeta: t })" [disabled]="ocupado()">Mandar a producción</button></div>
        }
      }
    </article>
  `,
  styles: `
    :host { display: block; min-width: 0; }
    .tarjeta-t { grid-template-columns: minmax(0, 1fr); background: var(--panel); border: 1px solid var(--borde); border-left: 5px solid var(--borde);
      border-radius: 10px; padding: 10px; display: grid; gap: 8px; }
    .tono-urgente { border-left-color: var(--mal); }
    .tono-curso { border-left-color: #1f5fbf; }
    .tono-pausa { border-left-color: #d98a2b; }
    .tono-bloqueo { opacity: .75; }
    header { display: flex; gap: 10px; align-items: flex-start; }
    img { width: 64px; height: 48px; object-fit: cover; border-radius: 6px; background: #111; flex: none; }
    .titulo { display: grid; gap: 2px; min-width: 0; }
    .titulo a { color: inherit; text-decoration: none; }
    .titulo small { color: var(--suave); }
    p { margin: 0; font-size: .88rem; }
    .estado-t { display: flex; align-items: baseline; gap: 6px; color: var(--suave); }
    .punto { flex: none; width: 10px; height: 10px; border-radius: 50%; background: var(--borde); }
    .tono-curso .punto { background: #1f5fbf; }
    .tono-pausa .punto { background: #d98a2b; }
    .problema { color: #9a5b0b; }
    .notas { color: var(--suave); font-style: italic; }
    .bloqueo { background: var(--borde); padding: 6px 8px; border-radius: 6px; }
    .ruta { list-style: none; display: flex; gap: 3px; padding: 0; margin: 0; }
    .ruta li { flex: 1; height: 6px; border-radius: 3px; background: var(--borde); font-size: 0; }
    .ruta li.hecha { background: var(--ok); }
    .ruta li.actual { background: #1f5fbf; }
    .sel { display: grid; gap: 4px; margin: 0; }
    .botones { display: flex; gap: 6px; flex-wrap: wrap; }
    .botones button { flex: 1 1 auto; min-height: 48px; white-space: nowrap; padding-inline: 10px; }
    .ok { background: var(--ok); }
    .ok:hover { background: #256f3d; }
    .peligro-t { color: var(--mal); border-color: var(--mal); }
    .gramos { width: 84px; flex: none; }
    .estado-t span:last-child { min-width: 0; overflow-wrap: anywhere; }
    .motivo { display: grid; gap: 6px; }
  `,
})
export class TarjetaTaller {
  tarjeta = input.required<Tarjeta>();
  impresoras = input<Impresora[]>([]);
  ocupado = input(false);
  accion = output<AccionTarea>();

  duracion = duracion;
  gramos = signal<number | null>(null);
  motivo = signal<string | null>(null);
  pidiendo = signal<'pausar' | 'fallo'>('pausar');

  tono = computed(() => {
    const t = this.tarjeta();
    if (!t.tarea) return t.bloqueo ? 'bloqueo' : 'espera';
    if (t.tarea.estado === 'en_curso') return 'curso';
    if (t.tarea.estado === 'pausada' || t.tarea.problema) return 'pausa';
    return esUrgente({ estado: 'aceptada', fecha_compromiso: t.fecha_compromiso }) ? 'urgente' : 'espera';
  });

  textoEstado = computed(() => {
    const ta = this.tarjeta().tarea;
    if (!ta) return '';
    const txt = { pendiente: 'En espera', en_curso: 'En curso', pausada: 'Pausada', hecha: 'Hecha' }[ta.estado];
    return `${ta.estacion_nombre}: ${txt}`;
  });

  emitir(tipo: 'iniciar' | 'terminar') {
    this.accion.emit({ tipo, tarjeta: this.tarjeta(), gramos: tipo === 'terminar' ? this.gramos() : undefined });
    this.gramos.set(null);
  }

  pedir(tipo: 'pausar' | 'fallo') {
    this.pidiendo.set(tipo);
    this.motivo.set('');
  }

  confirmarMotivo() {
    this.accion.emit({ tipo: this.pidiendo(), tarjeta: this.tarjeta(), texto: this.motivo() ?? '' });
    this.motivo.set(null);
  }

  asignar(valor: string) {
    this.accion.emit({ tipo: 'asignar', tarjeta: this.tarjeta(), impresora: valor ? Number(valor) : null });
  }
}
