import { Component, input, output } from '@angular/core';

import { ConfigLetrero } from './letrero.service';

type Estilo = NonNullable<ConfigLetrero['estilo']>;

/** Corte de cada estilo: gris = pieza impresa, blanco = cubierta, amarillo = tira LED. */
export const ESTILOS_UI: { id: Estilo; titulo: string; detalle: string }[] = [
  { id: 'relleno', titulo: 'Relleno', detalle: 'Toda la letra se ilumina' },
  { id: 'neon', titulo: 'Neón', detalle: 'Tubo parejo que sigue el trazo' },
  { id: 'perforado', titulo: 'Perforado', detalle: 'Caja con agujeritos de luz' },
];

/** Tarjetas con un dibujo del corte de cada estilo, para elegir viendo y no leyendo. */
@Component({
  selector: 'app-estilos-galeria',
  template: `
    <div class="galeria" role="radiogroup" aria-label="Estilo del letrero">
      @for (e of estilos; track e.id) {
        <button type="button" role="radio" [attr.aria-checked]="valor() === e.id" [class.activo]="valor() === e.id"
          (click)="elegir.emit(e.id)">
          <svg viewBox="0 0 100 64" aria-hidden="true">
            @switch (e.id) {
              @case ('relleno') {
                <path class="pieza" d="M10 58 V20 H34 V54 H66 V20 H90 V58 Z" />
                <rect class="luz" x="38" y="50" width="24" height="4" rx="1" />
                <path class="cubierta" d="M32 20 V8 H68 V20 H64 V12 H36 V20 Z" />
                <path class="brillo" d="M36 12 H64 V20 H36 Z" />
              }
              @case ('neon') {
                <path class="pieza" d="M10 58 V20 H42 V54 H58 V20 H90 V58 Z" />
                <rect class="luz" x="44" y="50" width="12" height="4" rx="1" />
                <path class="cubierta" d="M40 20 V8 H60 V20 H57 V12 H43 V20 Z" />
                <path class="brillo" d="M43 12 H57 V20 H43 Z" />
              }
              @case ('perforado') {
                <path class="pieza" d="M14 8 H86 V50 H83 V11 H17 V50 H14 Z" />
                <path class="tapa" d="M10 50 H90 V56 H10 Z" />
                <rect class="luz" x="20" y="46" width="12" height="4" rx="1" />
                <rect class="luz" x="68" y="46" width="12" height="4" rx="1" />
                @for (x of agujeros; track x) { <rect class="hueco" [attr.x]="x" y="8" width="3" height="3" /> }
              }
            }
          </svg>
          <strong>{{ e.titulo }}</strong>
          <small>{{ e.detalle }}</small>
        </button>
      }
    </div>
  `,
  styles: `
    .galeria { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
    button { display: grid; gap: 2px; justify-items: center; padding: 8px 6px; background: var(--panel);
      color: var(--texto); border: 1px solid var(--borde); border-radius: 10px; text-align: center; font-weight: 400; }
    button:hover { background: var(--panel); border-color: var(--acento); }
    button.activo { border: 2px solid var(--acento); padding: 7px 5px; }
    svg { width: 100%; max-width: 120px; height: auto; }
    strong { font-size: .9rem; }
    small { font-size: .75rem; color: var(--suave); line-height: 1.2; }
    .pieza { fill: #4a4540; }
    .tapa { fill: #6d665e; }
    .cubierta { fill: #f4efe6; stroke: #cfc6b8; stroke-width: .6; }
    .brillo { fill: #ffe7b5; }
    .luz { fill: #f5b82e; }
    .hueco { fill: #ffd77a; }
  `,
})
export class EstilosGaleria {
  valor = input<Estilo>('relleno');
  elegir = output<Estilo>();
  estilos = ESTILOS_UI;
  agujeros = [22, 30, 38, 46, 54, 62, 70, 78];
}
