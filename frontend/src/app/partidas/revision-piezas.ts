import { ChangeDetectionStrategy, Component, computed, input, signal } from '@angular/core';

import { Partida } from './partidas.service';

interface Aviso {
  nivel: 'verde' | 'amarillo' | 'rojo' | 'info';
  tipo: string;
  texto: string;
}

interface PiezaRevisada {
  nombre: string;
  medidas_mm: number[];
  semaforo: 'verde' | 'amarillo' | 'rojo';
  avisos: Aviso[];
  imagen?: string;
}

interface RevisionUso {
  semaforo: 'verde' | 'amarillo' | 'rojo' | 'gris';
  apoyo?: 'mesa' | 'pared';
  avisos: Aviso[];
  supuestos?: string[];
  error?: string;
}

interface Revision {
  semaforo: 'verde' | 'amarillo' | 'rojo' | 'gris';
  piezas: PiezaRevisada[];
  uso?: RevisionUso;
  camas?: string[];
  error?: string;
}

const TITULOS: Record<Revision['semaforo'], string> = {
  verde: 'Sin riesgos encontrados',
  amarillo: 'Revisar antes de producir',
  rojo: 'Riesgo alto: corrige el diseño',
  gris: 'No se pudo revisar',
};

/** Semáforo de riesgo de impresión que el servidor calcula al generar (resumen.revision). */
@Component({
  selector: 'app-revision-piezas',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (revision(); as r) {
      <details class="revision {{ r.semaforo }}" [open]="r.semaforo === 'rojo'">
        <summary>
          <span class="foco"></span>
          <b>Revisión de resistencia:</b> {{ titulo() }}
          @if (conAvisos().length) { <span class="cuenta">· {{ conAvisos().length }} de {{ r.piezas.length }} piezas</span> }
        </summary>
        @if (r.error) { <p class="nota">{{ r.error }}</p> }
        @if (r.uso; as u) {
          <div class="pieza">
            <div class="cabeza">
              <span class="foco {{ u.semaforo }}"></span>
              <b>{{ u.apoyo === 'mesa' ? 'De pie en la mesa' : 'Colgado en la pared' }}</b>
            </div>
            <ul>
              @for (a of u.avisos; track a.texto) { <li class="{{ a.nivel }}">{{ a.texto }}</li> }
              @if (u.error) { <li class="info">{{ u.error }}</li> }
            </ul>
            @if (u.supuestos?.length) { <p class="nota">Supuestos: {{ u.supuestos!.join(' · ') }}</p> }
          </div>
        }
        @for (p of conAvisos(); track p.nombre) {
          <div class="pieza">
            <div class="cabeza">
              <span class="foco {{ p.semaforo }}"></span>
              <b>{{ corto(p.nombre) }}</b>
              <span class="nota">{{ p.medidas_mm.join(' × ') }} mm</span>
            </div>
            <ul>
              @for (a of p.avisos; track a.texto) { <li class="{{ a.nivel }}">{{ a.texto }}</li> }
            </ul>
            @if (p.imagen) {
              <img [src]="url(p.imagen)" alt="Zonas de riesgo de {{ corto(p.nombre) }}" loading="lazy"
                   [class.grande]="abierta() === p.nombre" (click)="alternar(p.nombre)" />
            }
          </div>
        }
        <p class="nota">
          Revisa el producto en uso: estabilidad si va de pie, labio de los ojos de cerradura con su peso si cuelga,
          paredes de al menos 2 líneas de boquilla, malla cerrada y que quepa en la cama{{ r.camas?.length ? ' (' + r.camas!.join(', ') + ')' : '' }}.
          En la imagen: amarillo o rojo = pared delgada o pedazo suelto; azul = lleva soportes al imprimir (no cuenta
          en el semáforo). Es un aviso, no una garantía: la pegada entre capas varía, las piezas clave conviene probarlas.
        </p>
      </details>
    }
  `,
  styles: `
    .revision { margin-top: 12px; border: 1px solid var(--borde); border-radius: 10px; padding: 8px 12px; }
    summary { cursor: pointer; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
    .foco { display: inline-block; width: 12px; height: 12px; border-radius: 50%; background: #999; flex: none; }
    .verde > summary .foco, .foco.verde { background: var(--ok); }
    .amarillo > summary .foco, .foco.amarillo { background: #e0a800; }
    .rojo > summary .foco, .foco.rojo { background: var(--mal); }
    .rojo { border-color: var(--mal); }
    .cuenta, .nota { color: var(--suave); font-size: .85rem; }
    .nota { margin: 8px 0 0; }
    .pieza { border-top: 1px solid var(--borde); padding-top: 8px; margin-top: 8px; }
    .cabeza { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    ul { margin: 6px 0; padding-left: 20px; font-size: .9rem; }
    li.rojo { color: var(--mal); }
    li.info { color: var(--suave); }
    img { width: 100%; max-width: 420px; border-radius: 8px; cursor: zoom-in; display: block; }
    img.grande { max-width: 100%; cursor: zoom-out; }
  `,
})
export class RevisionPiezas {
  partida = input.required<Partida>();
  version = input(0);
  abierta = signal('');

  revision = computed(() => (this.partida().resumen?.['revision'] as Revision | undefined) ?? null);
  titulo = computed(() => TITULOS[this.revision()?.semaforo ?? 'gris']);
  conAvisos = computed(() => (this.revision()?.piezas ?? []).filter((p) => p.avisos.length || p.imagen));

  url(imagen: string) {
    return `/api/partidas/${this.partida().id}/revision/${encodeURIComponent(imagen)}?v=${this.version()}`;
  }

  corto(nombre: string) {
    return nombre.replace(/^camas\//, '').replace(/\.stl$/i, '');
  }

  alternar(nombre: string) {
    this.abierta.update((a) => (a === nombre ? '' : nombre));
  }
}
