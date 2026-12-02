import { Component, computed, input, signal } from '@angular/core';

import { PerfilLed } from './letrero.service';

interface Rect { x: number; y: number; w: number; h: number; c: string }
interface Cota { x1: number; y1: number; x2: number; y2: number; t: string; lado: 'izq' | 'der' | 'abajo' }

/**
 * Corte transversal en vivo de un trazo del letrero con las medidas del perfil, a escala.
 * Se redibuja en cuanto cambia cualquier medida, para ver que mueve cada una.
 */
@Component({
  selector: 'app-corte-perfil',
  template: `
    <div class="cabeza">
      <strong>Corte en vivo</strong>
      <div class="opciones">
        <button type="button" [class.secundario]="vista() !== 'canal'" (click)="vista.set('canal')">Relleno / Neón</button>
        <button type="button" [class.secundario]="vista() !== 'perforado'" (click)="vista.set('perforado')">Perforado</button>
      </div>
    </div>
    @let d = dibujo();
    <svg [attr.viewBox]="d.caja" role="img" [attr.aria-label]="'Corte del perfil, ' + vista()">
      @for (r of d.rects; track $index) {
        <rect [attr.x]="r.x" [attr.y]="r.y" [attr.width]="r.w" [attr.height]="r.h" [attr.class]="r.c" />
      }
      @for (c of d.cotas; track $index) {
        <line [attr.x1]="c.x1" [attr.y1]="c.y1" [attr.x2]="c.x2" [attr.y2]="c.y2" class="cota" />
        <text [attr.x]="c.lado === 'izq' ? c.x1 - 1.5 : c.lado === 'der' ? c.x1 + 1.5 : (c.x1 + c.x2) / 2"
          [attr.y]="c.lado === 'abajo' ? c.y1 + 4.5 : (c.y1 + c.y2) / 2 + 1.2"
          [attr.text-anchor]="c.lado === 'izq' ? 'end' : c.lado === 'der' ? 'start' : 'middle'">{{ c.t }}</text>
      }
    </svg>
    <p class="leyenda"><i class="pieza"></i>pieza impresa <i class="cubierta"></i>cubierta <i class="luz"></i>tira LED</p>
  `,
  styles: `
    :host { display: grid; gap: 6px; }
    .cabeza { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
    .opciones { display: flex; gap: 6px; }
    .opciones button { padding: 4px 10px; font-size: .8rem; }
    svg { width: 100%; max-height: 260px; background: var(--fondo); border-radius: 8px; }
    text { font-size: 3px; fill: var(--suave); }
    .cota { stroke: var(--suave); stroke-width: .25; }
    .pieza { fill: #4a4540; }
    .tapa { fill: #6d665e; }
    .cubierta { fill: #f4efe6; stroke: #cfc6b8; stroke-width: .3; }
    .luz { fill: #f5b82e; }
    .hueco { fill: var(--fondo); }
    .leyenda { font-size: .75rem; color: var(--suave); margin: 0; display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
    .leyenda i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 4px; vertical-align: -1px; }
    .leyenda .cubierta { stroke: none; background: #f4efe6; border: 1px solid #cfc6b8; }
    .leyenda .pieza { background: #4a4540; }
    .leyenda .luz { background: #f5b82e; }
  `,
})
export class CortePerfil {
  perfil = input.required<PerfilLed>();
  vista = signal<'canal' | 'perforado'>('canal');

  dibujo = computed(() => (this.vista() === 'canal' ? this.canal(this.perfil()) : this.perforado(this.perfil())));

  /** Carcasa con canal (relleno y neón): el canal mide lo minimo que pide la tira con su holgura. */
  private canal(p: PerfilLed) {
    const canal = p.ancho_tira + 2 * p.holgura_tira;
    const W = canal + 2 * p.pared;
    const D = p.profundidad;
    const y = (z: number) => D - z; // el frente arriba
    const rects: Rect[] = [
      { x: 0, y: y(D), w: p.pared - p.escalon, h: D, c: 'pieza' },
      { x: W - p.pared + p.escalon, y: y(D), w: p.pared - p.escalon, h: D, c: 'pieza' },
      { x: p.pared - p.escalon, y: y(p.fondo_canal), w: p.escalon, h: p.fondo_canal, c: 'pieza' },
      { x: W - p.pared, y: y(p.fondo_canal), w: p.escalon, h: p.fondo_canal, c: 'pieza' },
      { x: 0, y: y(p.base), w: W, h: p.base, c: 'pieza' },
      { x: p.pared + p.holgura_tira, y: y(p.base + 1), w: p.ancho_tira, h: 1, c: 'luz' },
    ];
    const ext = canal / 2 + p.escalon - p.tapa_holgura;
    const cx = W / 2;
    rects.push(
      { x: cx - ext, y: y(D), w: 2 * ext, h: p.tapa_frente, c: 'cubierta' },
      { x: cx - ext, y: y(D), w: p.tapa_pared, h: D - p.fondo_canal, c: 'cubierta' },
      { x: cx + ext - p.tapa_pared, y: y(D), w: p.tapa_pared, h: D - p.fondo_canal, c: 'cubierta' },
    );
    const cotas: Cota[] = [
      { x1: -3, y1: y(D), x2: -3, y2: y(0), t: `${D} mm`, lado: 'izq' },
      { x1: W + 3, y1: y(p.fondo_canal), x2: W + 3, y2: y(0), t: `canal ${p.fondo_canal}`, lado: 'der' },
      { x1: p.pared, y1: D + 3, x2: W - p.pared, y2: D + 3, t: `${canal} mm`, lado: 'abajo' },
      { x1: 0, y1: D + 9, x2: p.pared, y2: D + 9, t: `pared ${p.pared}`, lado: 'abajo' },
    ];
    return { rects, cotas, caja: `-22 -4 ${W + 50} ${D + 18}` };
  }

  /** Caja perforada sobre su tapa: frente con agujeros, paredes delgadas y tira pegada en la tapa. */
  private perforado(p: PerfilLed) {
    const W = Math.max(30, p.ancho_tira * 2 + 2 * p.perf_pared + 10);
    const D = p.profundidad;
    const y = (z: number) => D - z;
    const rects: Rect[] = [
      { x: 0, y: y(p.perf_tapa), w: W, h: p.perf_tapa, c: 'tapa' },
      { x: p.perf_pared + p.tapa_holgura, y: y(p.perf_tapa + 3), w: 1.2, h: 3, c: 'tapa' },
      { x: W - p.perf_pared - p.tapa_holgura - 1.2, y: y(p.perf_tapa + 3), w: 1.2, h: 3, c: 'tapa' },
      { x: 0, y: y(D), w: p.perf_pared, h: D - p.perf_tapa, c: 'pieza' },
      { x: W - p.perf_pared, y: y(D), w: p.perf_pared, h: D - p.perf_tapa, c: 'pieza' },
      { x: 0, y: y(D), w: W, h: p.perf_frente, c: 'pieza' },
      { x: p.perf_pared + 3, y: y(p.perf_tapa + 1), w: p.ancho_tira, h: 1, c: 'luz' },
      { x: W - p.perf_pared - 3 - p.ancho_tira, y: y(p.perf_tapa + 1), w: p.ancho_tira, h: 1, c: 'luz' },
    ];
    // agujeros del frente a escala (y de los costados si van)
    const paso = Math.max(p.perf_paso, p.perf_agujero + 0.5);
    for (let x = p.perf_pared + 1; x + p.perf_agujero <= W - p.perf_pared - 1; x += paso) {
      rects.push({ x, y: y(D), w: p.perf_agujero, h: p.perf_frente, c: 'hueco' });
    }
    if (p.perf_costados > 0) {
      for (let z = p.perf_tapa + 4; z + p.perf_agujero <= D - p.perf_frente - 2; z += paso) {
        rects.push({ x: 0, y: y(z + p.perf_agujero), w: p.perf_pared, h: p.perf_agujero, c: 'hueco' });
        rects.push({ x: W - p.perf_pared, y: y(z + p.perf_agujero), w: p.perf_pared, h: p.perf_agujero, c: 'hueco' });
      }
    }
    const cotas: Cota[] = [
      { x1: -3, y1: y(D), x2: -3, y2: y(0), t: `${D} mm`, lado: 'izq' },
      { x1: W + 3, y1: y(p.perf_tapa), x2: W + 3, y2: y(0), t: `tapa ${p.perf_tapa}`, lado: 'der' },
      { x1: W + 3, y1: y(D), x2: W + 3, y2: y(D - p.perf_frente), t: `frente ${p.perf_frente}`, lado: 'der' },
      { x1: 0, y1: D + 3, x2: p.perf_pared, y2: D + 3, t: `pared ${p.perf_pared}`, lado: 'abajo' },
    ];
    return { rects, cotas, caja: `-22 -4 ${W + 50} ${D + 12}` };
  }
}
