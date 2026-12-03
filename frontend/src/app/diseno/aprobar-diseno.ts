import { ChangeDetectionStrategy, Component, inject, input, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';

import { mensajeError } from '../partidas/partidas.service';
import { DisenoPublico, DisenoService } from './diseno.service';

/**
 * Página pública que abre el cliente desde WhatsApp: ve su diseño y lo aprueba o pide cambios.
 * Sin menú, pensada para celular, sin precios ni datos de otros pedidos.
 */
@Component({
  selector: 'app-aprobar-diseno',
  imports: [DatePipe, FormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="pagina">
      <p class="marca">Sil<span>Ver</span></p>
      @if (diseno(); as d) {
        <h1>Hola {{ d.cliente }} 👋</h1>
        <p class="sub">Este es el diseño de tu <strong>{{ d.producto }}</strong> (pedido {{ d.folio }}, versión {{ d.numero }}).</p>
        <img class="previa" [src]="servicio.urlPreviaPublica(token())" alt="Vista previa de tu diseño" />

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
