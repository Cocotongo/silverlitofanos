import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { mensajeError } from '../partidas/partidas.service';
import { MenuRedes } from './menu-redes';
import { RedesService, RespuestaCliente } from './redes.service';

/** Asistente para contestar a clientes de WhatsApp, Messenger o Instagram (portado de CutterIA). */
@Component({
  selector: 'app-responder-clientes',
  imports: [FormsModule, MenuRedes],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h1>Redes</h1>
    <app-menu-redes />
    <p class="nota">Pega lo que te escribió el cliente (y su foto, si mandó una). Claude te deja la respuesta lista para copiar, con
      los productos y precios de Silver y los datos del taller; nunca inventa precios. Silver no escribe en los chats: tú la mandas.</p>

    <details class="tarjeta datos">
      <summary>📚 Lo que sabe el asistente</summary>
      <p class="nota">Los productos y precios salen del catálogo de cada línea. Los datos de abajo los escribes tú: entregas,
        tiempos, promociones, personalizados… Lo que no esté aquí, el asistente no lo promete.</p>
      <textarea rows="14" [(ngModel)]="datos"></textarea>
      <button type="button" (click)="guardarDatos()" [disabled]="guardando()">{{ guardando() ? 'Guardando…' : 'Guardar datos' }}</button>
      @if (guardado()) { <span class="ok">Guardado.</span> }
    </details>

    <div class="tarjeta pedido">
      <div class="columnas">
        <div>
          <label>Mensaje del cliente
            <textarea rows="8" [(ngModel)]="conversacion"
              placeholder="Pega aquí el último mensaje o toda la conversación, p. ej.:&#10;Cliente: hola, ¿cuánto cuesta la lámpara de luna con foto?"></textarea>
          </label>
          <label>Indicaciones (opcional)
            <input [(ngModel)]="indicaciones" placeholder="p. ej. ofrécele el letrero con su logo" /></label>
        </div>
        <div>
          <label>Foto del cliente (opcional)
            <input type="file" accept="image/*" multiple (change)="elegirFotos($event)" /></label>
          <div class="fotos">
            @for (f of urls(); track f) { <img [src]="f" alt="" /> }
          </div>
        </div>
      </div>
      <button type="button" (click)="redactar()" [disabled]="redactando()">{{ redactando() ? 'Redactando…' : '✍️ Redactar respuesta' }}</button>
      @if (error()) { <p class="error" role="alert">{{ error() }}</p> }
    </div>

    @if (resp(); as r) {
      @if (r.pedido) {
        <div class="tarjeta">
          <p class="nota">Falta ANTHROPIC_API_KEY en el servidor, así que no puedo redactar aquí. Copia este pedido, pégalo en Claude
            y adjunta la foto del cliente si mandó una.</p>
          <textarea class="mono" readonly rows="10" [value]="r.pedido"></textarea>
          <button type="button" class="secundario" (click)="copiar(r.pedido)">Copiar pedido</button>
        </div>
      } @else {
        <div class="tarjeta">
          @if (r.pasar_a_humano) { <p class="aviso">🙋 Mejor contéstale tú{{ r.motivo ? ': ' + r.motivo : '.' }}</p> }
          <label>Respuesta para el cliente</label>
          <textarea rows="5" [value]="r.respuesta ?? ''" readonly></textarea>
          <button type="button" class="secundario" (click)="copiar(r.respuesta ?? '')">{{ copiado() ? '¡Copiada!' : 'Copiar respuesta' }}</button>
          @if (r.nota) { <p class="nota">📝 {{ r.nota }}</p> }
          @if (r.productos?.length) { <p class="nota">Productos mencionados: {{ r.productos!.join(' · ') }}</p> }
          <p class="nota">Vuelve a presionar «Redactar respuesta» para otra versión, o agrega indicaciones.</p>
        </div>
      }
    }
  `,
  styles: `
    .nota { color: var(--suave); font-size: .85rem; }
    .tarjeta { margin-bottom: 14px; }
    .datos summary { cursor: pointer; font-weight: 600; }
    .datos textarea { margin: 8px 0; font-family: ui-monospace, monospace; font-size: .85rem; }
    .columnas { display: grid; grid-template-columns: 3fr 2fr; gap: 14px; margin-bottom: 10px; }
    .columnas label { margin-bottom: 10px; }
    .columnas textarea, .columnas input { margin-top: 4px; }
    .fotos { display: flex; gap: 8px; flex-wrap: wrap; }
    .fotos img { width: 120px; height: 120px; object-fit: cover; border-radius: 8px; }
    .aviso { color: #9a5b0b; font-weight: 600; }
    .ok { color: var(--ok); margin-left: 8px; }
    .mono { font-family: ui-monospace, monospace; font-size: .8rem; }
    textarea[readonly] { margin-bottom: 8px; }
    @media (max-width: 700px) { .columnas { grid-template-columns: 1fr; } }
  `,
})
export class ResponderClientes implements OnInit {
  private redes = inject(RedesService);

  datos = '';
  conversacion = '';
  indicaciones = '';
  fotos: File[] = [];
  urls = signal<string[]>([]);
  resp = signal<RespuestaCliente | null>(null);
  redactando = signal(false);
  guardando = signal(false);
  guardado = signal(false);
  copiado = signal(false);
  error = signal('');

  ngOnInit() {
    this.redes.datosAsistente().subscribe({ next: (d) => (this.datos = d.datos), error: () => {} });
  }

  elegirFotos(ev: Event) {
    for (const u of this.urls()) URL.revokeObjectURL(u);
    this.fotos = [...((ev.target as HTMLInputElement).files ?? [])].slice(0, 4);
    this.urls.set(this.fotos.map((f) => URL.createObjectURL(f)));
  }

  guardarDatos() {
    this.guardando.set(true);
    this.guardado.set(false);
    this.redes.guardarDatosAsistente(this.datos).subscribe({
      next: (d) => {
        this.datos = d.datos;
        this.guardando.set(false);
        this.guardado.set(true);
      },
      error: (e) => {
        this.guardando.set(false);
        this.error.set(mensajeError(e, 'No se pudieron guardar los datos.'));
      },
    });
  }

  redactar() {
    this.redactando.set(true);
    this.error.set('');
    this.copiado.set(false);
    const datos = new FormData();
    datos.set('conversacion', this.conversacion);
    datos.set('indicaciones', this.indicaciones);
    for (const f of this.fotos) datos.append('fotos', f);
    this.redes.responder(datos).subscribe({
      next: (r) => {
        this.redactando.set(false);
        this.resp.set(r);
      },
      error: (e) => {
        this.redactando.set(false);
        this.resp.set(null);
        this.error.set(mensajeError(e, 'No se pudo redactar la respuesta.'));
      },
    });
  }

  copiar(texto: string) {
    navigator.clipboard?.writeText(texto).then(() => this.copiado.set(true));
  }
}
