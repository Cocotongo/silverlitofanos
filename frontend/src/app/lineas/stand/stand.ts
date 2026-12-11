import { Component, computed, effect, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { LineaUI } from '../lineas';

export type TipoRed = 'facebook' | 'instagram' | 'whatsapp' | 'tiktok' | 'web' | 'nice';

export interface Red {
  tipo: TipoRed;
  enlace: string;
}

export interface Color {
  nombre: string;
  hex: string;
}

export interface ConfigStand {
  formato: 'cuadrado' | 'vertical' | 'horizontal';
  nombre: string;
  subtitulo: string;
  logo_texto: string;
  logo_sobresale: boolean;
  logo_medallon: boolean;
  logo_tamano: number;
  banco: string;
  tarjeta: string;
  tarjeta_etiqueta: string;
  tarjeta2: string;
  tarjeta2_etiqueta: string;
  titular: string;
  redes: Red[];
  qr: number;
  nfc: boolean;
  nfc_enlace: string;
  leyenda_base: string;
  color_placa: Color;
  color_relieve: Color;
  color_texto: Color;
}

const INICIAL: ConfigStand = {
  formato: 'cuadrado',
  nombre: 'MI NEGOCIO',
  subtitulo: '',
  logo_texto: '',
  logo_sobresale: true,
  logo_medallon: false,
  logo_tamano: 0,
  banco: 'BBVA',
  tarjeta: '4152 3140 0000 0000',
  tarjeta_etiqueta: 'Tarjeta',
  tarjeta2: '',
  tarjeta2_etiqueta: 'CLABE',
  titular: '',
  redes: [
    { tipo: 'facebook', enlace: 'https://facebook.com/' },
    { tipo: 'instagram', enlace: 'https://instagram.com/' },
    { tipo: 'whatsapp', enlace: 'https://wa.me/52' },
  ],
  qr: 24,
  nfc: true,
  nfc_enlace: '',
  leyenda_base: 'ACERCA TU TELÉFONO',
  color_placa: { nombre: 'blanco', hex: '#f4f1ec' },
  color_relieve: { nombre: 'negro', hex: '#191919' },
  color_texto: { nombre: 'rosa', hex: '#fac8dc' },
};

const FORMATOS: Record<string, string> = { cuadrado: '15×15 cm', vertical: '12×18 cm', horizontal: '19.5×13 cm' };

export const STAND_UI: LineaUI = {
  subtitulo: (p) => `Stand ${p.config['formato']} ${FORMATOS[String(p.config['formato'])] ?? ''} · ${p.config['nombre']}`,
  resumen: (p) =>
    `${p.resumen['medidas']} · ${p.resumen['piezas']} piezas · ≈ ${p.resumen['gramos']} g de PLA` +
    ((p.resumen['avisos'] as string[] | undefined)?.length ? ` · ⚠ ${(p.resumen['avisos'] as string[]).join(' · ')}` : ''),
  generar: 'Generar STL',
  generando: 'Generando STL…',
  descargar: 'Descargar STL + QR (ZIP)',
  mensaje: (p) => `Hola ${p.cliente}, te comparto el diseño de tu stand (${p.folio}). ¿Lo apruebas o le cambiamos algo?`,
};

const REDES: { id: TipoRed; nombre: string }[] = [
  { id: 'facebook', nombre: 'Facebook' },
  { id: 'instagram', nombre: 'Instagram' },
  { id: 'whatsapp', nombre: 'WhatsApp' },
  { id: 'tiktok', nombre: 'TikTok' },
  { id: 'web', nombre: 'Página web' },
  { id: 'nice', nombre: 'Nice' },
];

const COLORES: { campo: 'color_placa' | 'color_relieve' | 'color_texto'; texto: string }[] = [
  { campo: 'color_placa', texto: 'Placa' },
  { campo: 'color_relieve', texto: 'Relieve, tarjeta y base' },
  { campo: 'color_texto', texto: 'Letras de la tarjeta' },
];

/** Datos del negocio, redes con QR, NFC y colores. */
@Component({
  selector: 'app-stand-campos',
  imports: [FormsModule],
  template: `
    @let c = valor();
    <div class="doble">
      <div>
        <label>Formato</label>
        <select [ngModel]="c.formato" (ngModelChange)="cambio.emit({ formato: $event })">
          <option value="cuadrado">Cuadrado 15×15 cm</option>
          <option value="vertical">Vertical 12×18 cm</option>
          <option value="horizontal">Horizontal 19.5×13 cm</option>
        </select>
      </div>
      <div><label>Nombre del negocio</label>
        <input maxlength="40" [ngModel]="c.nombre" (change)="texto('nombre', $event)" /></div>
    </div>
    <div class="doble">
      <div><label>Subtítulo (opcional)</label>
        <input maxlength="40" [ngModel]="c.subtitulo" (change)="texto('subtitulo', $event)" /></div>
      <div><label>Letras si no hay logo</label>
        <input maxlength="6" placeholder="iniciales" [ngModel]="c.logo_texto" (change)="texto('logo_texto', $event)" /></div>
    </div>
    <label class="check">
      <input type="checkbox" [ngModel]="c.logo_sobresale" (ngModelChange)="cambio.emit({ logo_sobresale: $event })" />
      Logo como pieza aparte que asoma por arriba
    </label>
    @if (c.logo_sobresale) {
      <label class="check">
        <input type="checkbox" [ngModel]="c.logo_medallon" (ngModelChange)="cambio.emit({ logo_medallon: $event })" />
        Logo tipo medallón (círculo relleno con detalles claros encima)
      </label>
    }
    <div class="doble">
      <div><label>Tamaño del logo (alto en mm, 0 = automático)</label>
        <input type="number" min="0" max="80" step="2" [ngModel]="c.logo_tamano" (change)="numero('logo_tamano', $event)" /></div>
    </div>

    <fieldset>
      <legend>Tarjeta bancaria</legend>
      <div class="triple">
        <div><label>Banco</label><input maxlength="20" [ngModel]="c.banco" (change)="texto('banco', $event)" /></div>
        <div><label>Número</label><input maxlength="24" [ngModel]="c.tarjeta" (change)="texto('tarjeta', $event)" /></div>
        <div><label>Titular</label>
          <input maxlength="40" [placeholder]="c.nombre" [ngModel]="c.titular" (change)="texto('titular', $event)" /></div>
      </div>
      <div class="doble">
        <div><label>Etiqueta del número</label>
          <input maxlength="16" [ngModel]="c.tarjeta_etiqueta" (change)="texto('tarjeta_etiqueta', $event)" /></div>
        <div></div>
      </div>
      <div class="doble">
        <div><label>Segunda cuenta (opcional)</label>
          <input maxlength="24" placeholder="p. ej. la CLABE" [ngModel]="c.tarjeta2" (change)="texto('tarjeta2', $event)" /></div>
        <div><label>Etiqueta</label>
          <input maxlength="16" [ngModel]="c.tarjeta2_etiqueta" (change)="texto('tarjeta2_etiqueta', $event)" /></div>
      </div>
    </fieldset>

    <fieldset>
      <legend>Redes con QR</legend>
      @for (r of c.redes; track $index; let i = $index) {
        <div class="red">
          <select [ngModel]="r.tipo" (ngModelChange)="red(i, { tipo: $event })">
            @for (t of redes; track t.id) { <option [value]="t.id">{{ t.nombre }}</option> }
          </select>
          <input placeholder="https://…" [ngModel]="r.enlace" (change)="red(i, { enlace: valorDe($event) })" />
          <button type="button" class="secundario" (click)="quitarRed(i)" aria-label="Quitar red">✕</button>
        </div>
      }
      @if (c.redes.length < 4) {
        <button type="button" class="secundario" (click)="agregarRed()">+ Agregar red</button>
      }
      <div><label>Lado del QR (mm)</label>
        <input type="number" min="18" max="34" [ngModel]="c.qr" (change)="numero('qr', $event)" />
        <small>Sticker impreso en papel y cubierto con resina. Menos de 24 mm cuesta leerlo.</small></div>
    </fieldset>

    <fieldset>
      <legend>NFC</legend>
      <label class="check">
        <input type="checkbox" [ngModel]="c.nfc" (ngModelChange)="cambio.emit({ nfc: $event })" />
        Base con hueco para etiqueta NFC (NTAG213, 25 mm)
      </label>
      @if (c.nfc) {
        <div class="doble">
          <div><label>Enlace que se graba</label>
            <input placeholder="la primera red" [ngModel]="c.nfc_enlace" (change)="texto('nfc_enlace', $event)" /></div>
          <div><label>Leyenda en la base</label>
            <input maxlength="30" [ngModel]="c.leyenda_base" (change)="texto('leyenda_base', $event)" /></div>
        </div>
      }
    </fieldset>

    <fieldset>
      <legend>Colores de filamento</legend>
      @for (k of colores; track k.campo) {
        <div class="color">
          <input type="color" [ngModel]="c[k.campo].hex" (change)="color(k.campo, { hex: valorDe($event) })" [attr.aria-label]="k.texto" />
          <span>{{ k.texto }}</span>
          <input maxlength="30" [ngModel]="c[k.campo].nombre" (change)="color(k.campo, { nombre: valorDe($event) })" />
        </div>
      }
    </fieldset>
  `,
  styles: `
    :host { display: grid; gap: 12px; }
    .doble { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .triple { display: grid; grid-template-columns: 1fr 1.4fr 1.4fr; gap: 8px; }
    .check { display: flex; gap: 8px; align-items: center; margin: 0; }
    .check input { width: auto; margin: 0; }
    fieldset { border: 1px solid var(--borde); border-radius: 8px; padding: 10px; display: grid; gap: 8px; margin: 0; }
    legend { font-size: .85rem; color: var(--suave); padding: 0 4px; }
    .red { display: grid; grid-template-columns: 8.5em 1fr auto; gap: 6px; align-items: center; }
    .color { display: grid; grid-template-columns: 2.6em 1fr 7em; gap: 8px; align-items: center; font-size: .9rem; }
    .color input[type=color] { width: 2.6em; height: 2em; padding: 0; }
    small { color: var(--suave); font-size: .8rem; }
    @media (max-width: 760px) { .triple { grid-template-columns: 1fr; } }
  `,
})
export class StandCampos {
  valor = input.required<ConfigStand>();
  cambio = output<Partial<ConfigStand>>();
  redes = REDES;
  colores = COLORES;

  valorDe(ev: Event) {
    return (ev.target as HTMLInputElement).value;
  }

  texto(campo: keyof ConfigStand, ev: Event) {
    this.cambio.emit({ [campo]: this.valorDe(ev).trim() });
  }

  numero(campo: 'qr' | 'logo_tamano', ev: Event) {
    const v = Number(this.valorDe(ev));
    if (!Number.isNaN(v)) this.cambio.emit({ [campo]: v });
  }

  red(i: number, c: Partial<Red>) {
    this.cambio.emit({ redes: this.valor().redes.map((r, j) => (j === i ? { ...r, ...c } : r)) });
  }

  agregarRed() {
    this.cambio.emit({ redes: [...this.valor().redes, { tipo: 'web', enlace: 'https://' }] });
  }

  quitarRed(i: number) {
    this.cambio.emit({ redes: this.valor().redes.filter((_, j) => j !== i) });
  }

  color(campo: 'color_placa' | 'color_relieve' | 'color_texto', c: Partial<Color>) {
    this.cambio.emit({ [campo]: { ...this.valor()[campo], ...c } });
  }
}

/** Columna de datos en "agregar producto": el logo se elige arriba (es opcional). */
@Component({
  selector: 'app-stand-nuevo',
  imports: [StandCampos],
  template: `<app-stand-campos [valor]="valor()" (cambio)="cambiar($event)" />`,
})
export class StandNuevo {
  /** Valores iniciales del producto elegido (formato). */
  base = input<Partial<ConfigStand>>({});
  config = output<Partial<ConfigStand>>();

  private cambios = signal<Partial<ConfigStand>>({});
  valor = computed(() => ({ ...INICIAL, ...this.base(), ...this.cambios() }) as ConfigStand);

  constructor() {
    effect(() => this.config.emit(this.valor()));
  }

  cambiar(c: Partial<ConfigStand>) {
    this.cambios.update((v) => ({ ...v, ...c }));
  }
}
