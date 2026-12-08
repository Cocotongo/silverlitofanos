import { ChangeDetectionStrategy, Component, computed, effect, inject, input, output, signal } from '@angular/core';
import { DatePipe } from '@angular/common';

import { Partida, mensajeError } from '../partidas/partidas.service';
import { urlWhatsapp } from '../ventas/ventas.service';
import { DisenoService, TEXTO_VERSION, Version } from './diseno.service';

/**
 * Versiones de diseño de un producto: lo que se le mandó al cliente, congelado, y su respuesta.
 * Producción imprime la versión aprobada; cambiar el diseño quita la aprobación.
 */
@Component({
  selector: 'app-panel-versiones',
  imports: [DatePipe],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <section class="versiones">
      <div class="cabeza">
        <h2>Diseño para el cliente</h2>
        @if (puedeEnviar()) {
          <button (click)="enviar()" [disabled]="ocupado()">Enviar al cliente como v{{ siguiente() }}</button>
        }
      </div>
      @if (aviso(); as a) { <p class="nota">{{ a }}</p> }
      @if (error()) { <p class="error" role="alert">{{ error() }}</p> }

      @if (nueva(); as v) {
        <div class="liga">
          <p>Manda esta liga al cliente para que apruebe <strong>v{{ v.numero }}</strong> o pida cambios:</p>
          <input readonly [value]="servicio.ligaPublica(v.token)" (focus)="$any($event.target).select()" aria-label="Liga de aprobación" />
          <div class="botones">
            <button type="button" class="secundario" (click)="copiar(v)">{{ copiada() ? '✓ Copiada' : 'Copiar liga' }}</button>
            @if (whatsapp(v); as w) { <a class="boton verde" [href]="w" target="_blank" rel="noopener">Mandar por WhatsApp</a> }
          </div>
        </div>
      }

      <ol class="lista">
        @for (v of versiones(); track v.id) {
          <li [class.aprobada]="v.estado === 'aprobada'">
            <a [href]="servicio.urlPrevia(partida().id, v.numero)" target="_blank" rel="noopener" class="mini">
              <img [src]="servicio.urlPrevia(partida().id, v.numero)" alt="Vista previa v{{ v.numero }}" loading="lazy" />
            </a>
            <div class="info">
              <strong>v{{ v.numero }} <span class="version {{ v.estado }}">{{ texto[v.estado] }}</span></strong>
              <small>Enviada {{ v.creado | date: 'd MMM, HH:mm' }}
                @if (v.respondida_en) { · respondió {{ v.respondida_en | date: 'd MMM, HH:mm' }}
                  {{ v.respondida_por === 'taller' ? '(marcada en el taller)' : '(desde la liga)' }} }
              </small>
              @if (v.comentario) { <q>{{ v.comentario }}</q> }
            </div>
            <div class="acciones">
              @if (v.estado === 'enviada') {
                <button type="button" class="secundario" (click)="aprobar(v)" [disabled]="ocupado()"
                        title="El cliente la aprobó por WhatsApp o en persona">Aprobó por WhatsApp</button>
                <button type="button" class="secundario" (click)="mostrar(v)">Liga</button>
              }
              @if (v.archivo) {
                <a class="boton" [class.secundario]="v.estado !== 'aprobada'"
                   [href]="servicio.urlDescarga(partida().id, v.numero)">Descargar</a>
              }
            </div>
          </li>
        } @empty {
          <li class="vacio">Aún no se ha mandado ningún diseño. Genera los archivos y envíalo al cliente.</li>
        }
      </ol>
    </section>
  `,
  styles: `
    .versiones { display: grid; gap: 10px; margin-top: 16px; border-top: 1px solid var(--borde); padding-top: 14px; }
    .cabeza { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
    h2 { font-size: 1.05rem; margin: 0; }
    .nota { color: var(--suave); font-size: .85rem; margin: 0; }
    .liga { background: var(--fondo); border: 1px dashed var(--acento); border-radius: 10px; padding: 10px; display: grid; gap: 8px; }
    .liga p { margin: 0; }
    .botones { display: flex; gap: 8px; flex-wrap: wrap; }
    .verde { background: #25a35a; }
    .lista { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
    .lista li { display: flex; gap: 10px; align-items: center; border: 1px solid var(--borde); border-radius: 10px; padding: 8px; }
    .lista li.aprobada { border-color: var(--ok); border-width: 2px; }
    .mini img { width: 72px; height: 54px; object-fit: cover; border-radius: 6px; background: #111; display: block; }
    .info { flex: 1; display: grid; gap: 2px; min-width: 0; }
    .info small { color: var(--suave); }
    q { font-style: italic; }
    .acciones { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
    .acciones button, .acciones .boton { padding: 6px 10px; font-size: .85rem; }
    .vacio { color: var(--suave); border-style: dashed !important; }
    .version { font-size: .75rem; font-weight: 600; padding: 2px 8px; border-radius: 99px; margin-left: 4px; white-space: nowrap; }
    .version.enviada { background: #fdf0dc; color: #9a5b0b; }
    .version.aprobada { background: #e6f4ea; color: #2f8a4c; }
    .version.cambios { background: #fbe4e1; color: #c0392b; }
    .version.reemplazada { background: var(--borde); color: var(--suave); }
    @media (max-width: 560px) { .lista li { flex-wrap: wrap; } .acciones { width: 100%; justify-content: flex-start; } }
  `,
})
export class PanelVersiones {
  servicio = inject(DisenoService);

  partida = input.required<Partida>();
  /** La partida cambió (pasó a diseño o quedó aprobada): el detalle la vuelve a pintar. */
  cambio = output<Partida | null>();

  texto = TEXTO_VERSION;
  versiones = signal<Version[]>([]);
  nueva = signal<Version | null>(null);
  ocupado = signal(false);
  copiada = signal(false);
  error = signal('');

  private ultima = computed(() => this.versiones().at(-1) ?? null);
  siguiente = computed(() => (this.ultima()?.numero ?? 0) + 1);
  private enTaller = computed(() => ['produccion', 'listo', 'entregado'].includes(this.partida().fase));
  /** La versión más nueva ya es exactamente lo que está generado ahora. */
  private yaEnviada = computed(() => {
    const u = this.ultima();
    return !!u && u.estado !== 'reemplazada' && JSON.stringify(u.config) === JSON.stringify(this.partida().config);
  });
  puedeEnviar = computed(() => this.partida().generado && !this.enTaller() && !this.yaEnviada());
  aviso = computed(() => {
    const p = this.partida();
    if (this.enTaller()) return p.version_aprobada ? `En producción con la versión aprobada v${p.version_aprobada}.` : '';
    if (!p.generado) return 'Genera los archivos para poder mandarle el diseño al cliente.';
    if (p.version_aprobada) return `El cliente aprobó la v${p.version_aprobada}; es la que se imprime. Si cambias el diseño, la aprobación se quita.`;
    if (this.yaEnviada()) return `Lo generado ya se mandó como v${this.ultima()!.numero}. Cambia el diseño y vuelve a generar para mandar otra versión.`;
    return '';
  });

  constructor() {
    effect(() => this.cargar(this.partida().id));
  }

  cargar(id: number) {
    this.servicio.listar(id).subscribe({
      next: (l) => {
        this.versiones.set(l);
        // si hay una versión esperando al cliente, deja a la mano su liga y el botón de WhatsApp
        const pendiente = l.at(-1);
        if (!this.nueva() && pendiente?.estado === 'enviada') this.nueva.set(pendiente);
      },
      error: () => this.error.set('No se pudieron cargar las versiones.'),
    });
  }

  enviar() {
    this.ejecutar(() =>
      this.servicio.enviar(this.partida().id).subscribe({
        next: (v) => {
          this.nueva.set(v);
          this.listo();
          this.cambio.emit(null);
        },
        error: (e) => this.falla(e, 'No se pudo crear la versión.'),
      }),
    );
  }

  aprobar(v: Version) {
    if (!confirm(`¿El cliente aprobó la v${v.numero}?`)) return;
    this.ejecutar(() =>
      this.servicio.aprobarEnTaller(this.partida().id, v.numero).subscribe({
        next: (p) => {
          this.nueva.set(null);
          this.listo();
          this.cambio.emit(p);
        },
        error: (e) => this.falla(e, 'No se pudo marcar como aprobada.'),
      }),
    );
  }

  mostrar(v: Version) {
    this.copiada.set(false);
    this.nueva.set(v);
  }

  async copiar(v: Version) {
    try {
      await navigator.clipboard.writeText(this.servicio.ligaPublica(v.token));
      this.copiada.set(true);
    } catch {
      this.error.set('No se pudo copiar; selecciona la liga y cópiala a mano.');
    }
  }

  whatsapp(v: Version) {
    const p = this.partida();
    const texto = `Hola ${p.cliente}, aquí puedes ver el diseño de tu pedido ${p.folio} (versión ${v.numero}) y aprobarlo o pedir cambios: ${this.servicio.ligaPublica(v.token)}`;
    return urlWhatsapp(p.telefono, texto);
  }

  private ejecutar(fn: () => void) {
    this.ocupado.set(true);
    this.error.set('');
    fn();
  }

  private listo() {
    this.ocupado.set(false);
    this.copiada.set(false);
    this.cargar(this.partida().id);
  }

  private falla(e: unknown, porDefecto: string) {
    this.ocupado.set(false);
    this.error.set(mensajeError(e, porDefecto));
  }
}
