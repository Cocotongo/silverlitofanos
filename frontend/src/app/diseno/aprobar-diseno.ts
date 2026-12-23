import { ChangeDetectionStrategy, Component, computed, inject, input, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';

import { mensajeError } from '../partidas/partidas.service';
import { DisenoPublico, DisenoService } from './diseno.service';
import { VisorModelo } from './visor-modelo';

type Pestana = 'diseno' | '3d' | 'angulos';

const NOMBRE_ANGULO: Record<string, string> = { frente: 'Frente', tres_cuartos: '¾', lado: 'Lado', arriba: 'Arriba' };

/**
 * Página pública que abre el cliente desde WhatsApp: ve su diseño y lo aprueba o pide cambios.
 * Sin menú, pensada para celular, sin precios ni datos de otros pedidos.
 */
@Component({
  selector: 'app-aprobar-diseno',
  imports: [DatePipe, FormsModule, VisorModelo],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="pagina">
      <p class="marca">Sil<span>Ver</span></p>
      @if (diseno(); as d) {
        <h1>Hola {{ d.cliente }} 👋</h1>
        <p class="sub">Este es el diseño de tu <strong>{{ d.producto }}</strong> (pedido {{ d.folio }}, versión {{ d.numero }}).</p>
        @if (pestanas().length > 1) {
          <div class="pestanas" role="tablist" aria-label="Cómo ver tu diseño">
            @for (p of pestanas(); track p.id) {
              <button type="button" role="tab" [class.activa]="pestana() === p.id" [attr.aria-selected]="pestana() === p.id"
                      (click)="pestana.set(p.id)">{{ p.nombre }}</button>
            }
          </div>
        }
        @switch (pestana()) {
          @case ('3d') {
            <app-visor-modelo [url]="servicio.urlModeloPublico(token())" (fallo)="sin3d()" />
          }
          @case ('angulos') {
            <img class="previa clara" [src]="servicio.urlAnguloPublico(token(), angulo() + 1)"
                 [alt]="'Tu diseño visto desde: ' + nombreAngulo(d.angulos[angulo()])" />
            <div class="miniaturas">
              @for (a of d.angulos; track a; let i = $index) {
                <button type="button" class="mini" [class.activa]="angulo() === i" (click)="angulo.set(i)"
                        [attr.aria-label]="'Ver ' + nombreAngulo(a)">
                  <img [src]="servicio.urlAnguloPublico(token(), i + 1)" alt="" loading="lazy" />
                  <span>{{ nombreAngulo(a) }}</span>
                </button>
              }
            </div>
          }
          @default {
            <img class="previa" [src]="servicio.urlPreviaPublica(token())" alt="Vista previa de tu diseño" />
          }
        }

        @switch (d.estado) {
          @case ('enviada') {
            @if (pidiendo()) {
              <label for="cambio">¿Qué te gustaría cambiar?</label>
              <textarea id="cambio" rows="4" maxlength="1000" [(ngModel)]="comentario"
                        placeholder="Por ejemplo: más claro, acercar la foto, cambiar el texto…"></textarea>
              <div class="botones">
                <button class="secundario" (click)="pidiendo.set(false)" [disabled]="enviando()">Regresar</button>
                <button (click)="cambios()" [disabled]="enviando() || !comentario.trim()">Enviar cambios</button>
              </div>
            } @else {
              <div class="botones">
                <button class="aprobar" (click)="aprobar()" [disabled]="enviando()">✓ Me gusta, apruebo el diseño</button>
                <button class="secundario" (click)="pidiendo.set(true)" [disabled]="enviando()">Quiero cambios</button>
              </div>
              <p class="nota">Al aprobarlo empezamos a fabricarlo tal como se ve aquí.</p>
            }
          }
          @case ('aprobada') {
            <p class="listo ok">✓ Aprobaste este diseño el {{ d.respondida_en | date: "d 'de' MMMM, HH:mm" }}. ¡Gracias! Ya lo estamos preparando.</p>
          }
          @case ('cambios') {
            <p class="listo">Recibimos tus cambios: <q>{{ d.comentario }}</q>. Te mandaremos una versión nueva pronto.</p>
          }
          @case ('reemplazada') {
            <p class="listo">Esta versión ya fue reemplazada por una más nueva. Revisa la última liga que te mandamos.</p>
          }
        }
        @if (error()) { <p class="error" role="alert">{{ error() }}</p> }
      } @else if (error()) {
        <p class="error" role="alert">{{ error() }}</p>
      } @else {
        <p class="sub">Cargando tu diseño…</p>
      }
    </div>
  `,
  styles: `
    .pagina { max-width: 560px; margin: 0 auto; display: grid; gap: 14px; }
    .marca { font-weight: 700; font-size: 1.3rem; margin: 0; }
    .marca span { color: var(--acento); }
    h1 { margin: 0; }
    .sub { margin: 0; color: var(--suave); }
    .previa { width: 100%; border-radius: 12px; background: #111; aspect-ratio: 4 / 3; object-fit: contain; }
    .previa.clara { background: #f5f0ec; }
    .pestanas { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 4px; padding: 4px;
      background: var(--panel); border: 1px solid var(--borde); border-radius: 12px; }
    .pestanas button { background: transparent; color: var(--texto); min-height: 42px; font-size: 1rem; }
    .pestanas button.activa { background: var(--acento); color: #fff; }
    .miniaturas { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
    .mini { background: var(--panel); color: var(--texto); border: 2px solid var(--borde); padding: 4px;
      display: grid; gap: 2px; font-size: .8rem; font-weight: 500; border-radius: 10px; }
    .mini:hover { background: var(--panel); }
    .mini.activa { border-color: var(--acento); }
    .mini img { width: 100%; aspect-ratio: 4 / 3; object-fit: contain; background: #f5f0ec; border-radius: 6px; }
    .botones { display: grid; gap: 10px; }
    .botones button { min-height: 52px; font-size: 1.05rem; }
    .aprobar { background: var(--ok); }
    .aprobar:hover { background: #256f3d; }
    .nota { color: var(--suave); font-size: .85rem; margin: 0; text-align: center; }
    .listo { background: var(--panel); border: 1px solid var(--borde); border-radius: 12px; padding: 14px; margin: 0; }
    .listo.ok { border-color: var(--ok); }
    label { font-size: .95rem; }
  `,
})
export class AprobarDiseno {
  servicio = inject(DisenoService);

  token = input.required<string>();
  diseno = signal<DisenoPublico | null>(null);
  pidiendo = signal(false);
  enviando = signal(false);
  error = signal('');
  comentario = '';
  pestana = signal<Pestana>('diseno');
  angulo = signal(0);
  private webglFallo = signal(false);

  /** Diseño siempre; 3D y Ángulos solo si la versión los trae (las antiguas no). */
  pestanas = computed(() => {
    const d = this.diseno();
    const lista: { id: Pestana; nombre: string }[] = [{ id: 'diseno', nombre: 'Diseño' }];
    if (d?.modelo_3d && !this.webglFallo()) lista.push({ id: '3d', nombre: '3D' });
    if (d?.angulos.length) lista.push({ id: 'angulos', nombre: 'Ángulos' });
    return lista;
  });

  nombreAngulo(a: string | undefined) {
    return (a && NOMBRE_ANGULO[a]) || a || '';
  }

  /** El teléfono no pudo con el 3D: se quita la pestaña y se muestran las fotos de ángulos. */
  sin3d() {
    this.webglFallo.set(true);
    this.pestana.set(this.diseno()?.angulos.length ? 'angulos' : 'diseno');
  }

  ngOnInit() {
    this.servicio.verPublico(this.token()).subscribe({
      next: (d) => this.diseno.set(d),
      error: (e) => this.error.set(mensajeError(e, 'No pudimos abrir tu diseño. Pídenos la liga de nuevo.')),
    });
  }

  aprobar() {
    this.responder(this.servicio.aprobarPublico(this.token()));
  }

  cambios() {
    this.responder(this.servicio.pedirCambios(this.token(), this.comentario.trim()));
  }

  private responder(peticion: ReturnType<DisenoService['aprobarPublico']>) {
    this.enviando.set(true);
    this.error.set('');
    peticion.subscribe({
      next: (d) => {
        this.diseno.set(d);
        this.enviando.set(false);
        this.pidiendo.set(false);
      },
      error: (e) => {
        this.enviando.set(false);
        this.error.set(mensajeError(e, 'No se pudo enviar tu respuesta. Intenta de nuevo.'));
      },
    });
  }
}
