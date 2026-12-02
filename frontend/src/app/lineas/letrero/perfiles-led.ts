import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { CortePerfil } from './corte-perfil';
import { CAMPOS_PERFIL, LetreroService, PerfilLed, datosColgador } from './letrero.service';

/** Pantalla para ver y editar los perfiles de construcción de letreros (uno por tira/proveedor). */
@Component({
  selector: 'app-perfiles-led',
  imports: [FormsModule, CortePerfil],
  template: `
    <h1>Perfiles de letreros LED</h1>
    <p class="nota">Cada perfil guarda las medidas para una tira o proveedor. Al generar un letrero se usan las del perfil
      elegido, y quedan anotadas en el pedido.</p>

    <div class="pestanas">
      @for (p of perfiles(); track p.id) {
        <button [class.secundario]="p.id !== actual()?.id" (click)="elegir(p)">{{ p.nombre }}</button>
      }
      <button class="secundario" (click)="nuevo()">+ Nuevo perfil</button>
      <label class="boton cargar secundario">Cargar .json
        <input type="file" accept=".json,application/json" (change)="cargarJson($event)" hidden /></label>
    </div>

    @if (actual(); as p) {
      <div class="dos">
      <form class="tarjeta" (ngSubmit)="guardar()">
        <div class="doble">
          <div><label>Nombre</label><input name="nombre" [(ngModel)]="p.nombre" required /></div>
          <div><label>Proveedor</label><input name="proveedor" [(ngModel)]="p.proveedor" /></div>
        </div>
        @for (g of grupos; track g.grupo) {
          <h3>{{ g.grupo }}</h3>
          <div class="rejilla">
            @for (c of g.campos; track c.id) {
              <div>
                <label>{{ c.texto }}{{ c.unidad === '' ? '' : ' (' + (c.unidad ?? 'mm') + ')' }}</label>
                <input type="number" step="0.1" min="0" [name]="c.id" [ngModel]="$any(p)[c.id]"
                  (ngModelChange)="cambiar(c.id, $event)" required />
              </div>
            }
          </div>
        }
        @if (p.id) {
          <div class="prueba">
            <div>
              <label>Pieza de prueba: holguras de cola a probar (mm, separadas por coma)</label>
              <input name="holguras" [(ngModel)]="holguras" />
            </div>
            <a class="boton" [href]="urlPrueba(p.id)" download>Descargar unión de prueba</a>
          </div>
          <p class="nota">Recorta solo la unión entre las dos primeras piezas de «Pretty Cutters» (Lobster, 120 mm), un par
            por holgura. Atrás llevan 1, 2, 3… puntos para saber cuál es cuál. La que entre justa a mano va en «Holgura por lado».</p>
          @let c = colgador(p);
          <div class="prueba">
            <div>
              <label>Colgador de bola: juegos a imprimir</label>
              <input type="number" name="juegos" min="1" max="12" [(ngModel)]="juegos" />
            </div>
            <a class="boton" [href]="urlColgador(p.id)" download>Descargar colgador de bola</a>
          </div>
          <p class="nota">La bola aprieta {{ c.apriete }} mm al entrar. Se descarga con las medidas guardadas: guarda antes
            si cambiaste algo. Imprímelo en PETG si puedes, flexiona mejor.</p>
          @for (a of c.avisos; track a) { <p class="error nota">⚠ {{ a }}</p> }
        }
        @if (mensaje()) { <p [class.error]="esError()" class="nota">{{ mensaje() }}</p> }
        <div class="acciones">
          <button type="submit">{{ p.id ? 'Guardar cambios' : 'Crear perfil' }}</button>
          @if (p.id && perfiles().length > 1) {
            <button type="button" class="peligro" (click)="borrar(p)">Borrar perfil</button>
          }
          <button type="button" class="secundario" (click)="descargarJson(p)">Guardar .json</button>
        </div>
      </form>
      <aside class="tarjeta corte"><app-corte-perfil [perfil]="p" /></aside>
      </div>
    }
  `,
  styles: `
    .nota { color: var(--suave); font-size: .9rem; }
    .pestanas { display: flex; gap: 6px; flex-wrap: wrap; margin: 14px 0; }
    .pestanas button { padding: 6px 10px; font-size: .85rem; }
    form { display: grid; gap: 12px; }
    h3 { margin: 8px 0 0; font-size: 1rem; }
    .rejilla { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 10px; }
    .doble { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .acciones { display: flex; gap: 8px; flex-wrap: wrap; }
    .dos { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 14px; align-items: start; }
    .corte { position: sticky; top: 12px; }
    .cargar { padding: 6px 10px; font-size: .85rem; cursor: pointer; background: transparent; color: var(--texto);
      border: 1px solid var(--borde); }
    @media (max-width: 900px) { .dos { grid-template-columns: 1fr; } .corte { position: static; } }
    .prueba { display: flex; gap: 10px; align-items: end; flex-wrap: wrap; }
    .prueba > div { flex: 1; min-width: 220px; }
    @media (max-width: 560px) { .doble { grid-template-columns: 1fr; } }
  `,
})
export class PerfilesLed {
  private servicio = inject(LetreroService);
  grupos = CAMPOS_PERFIL;
  perfiles = signal<PerfilLed[]>([]);
  actual = signal<PerfilLed | null>(null);
  mensaje = signal('');
  esError = signal(false);
  holguras = '0.15,0.2,0.3';

  constructor() {
    this.cargar();
  }

  private cargar(elegir?: number, aviso = '') {
    this.servicio.perfiles().subscribe((l) => {
      this.perfiles.set(l);
      const p = l.find((x) => x.id === elegir) ?? l[0];
      if (p) this.elegir(p);
      if (aviso) this.avisar(aviso, false);
    });
  }

  /** Cambia una medida y redibuja el corte al momento. */
  cambiar(campo: string, valor: number) {
    const p = this.actual();
    if (p) this.actual.set({ ...p, [campo]: valor });
  }

  /** Descarga el perfil como .json para respaldarlo o pasarlo a otra computadora. */
  descargarJson(p: PerfilLed) {
    const { id, ...datos } = p;
    const url = URL.createObjectURL(new Blob([JSON.stringify(datos, null, 2)], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `perfil-${p.nombre.replace(/[^\w-]+/g, '-').toLowerCase()}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  /** Carga un .json como perfil nuevo (sin guardar todavía): se revisa y se le da «Crear perfil». */
  cargarJson(ev: Event) {
    const archivo = (ev.target as HTMLInputElement).files?.[0];
    if (!archivo) return;
    archivo.text().then((texto) => {
      try {
        const datos = JSON.parse(texto);
        const base = this.perfiles()[0];
        const limpio = Object.fromEntries(
          Object.entries(datos).filter(([k, v]) => k in base && k !== 'id' && (typeof v === 'number' || typeof v === 'string')),
        );
        this.actual.set({ ...base, ...limpio, id: 0, nombre: String(datos.nombre ?? 'Perfil cargado') + ' (cargado)' });
        this.avisar('Perfil cargado del archivo. Revisa las medidas y dale «Crear perfil» para guardarlo.', false);
      } catch {
        this.avisar('Ese archivo no es un perfil .json válido.', true);
      }
    });
    (ev.target as HTMLInputElement).value = '';
  }

  elegir(p: PerfilLed) {
    this.actual.set({ ...p });
    this.mensaje.set('');
  }

  nuevo() {
    const base = this.perfiles()[0];
    this.actual.set({ ...base, id: 0, nombre: 'Nuevo perfil', proveedor: '' });
    this.mensaje.set('Se copiaron las medidas del primer perfil; cámbialas y crea el perfil.');
    this.esError.set(false);
  }

  guardar() {
    const p = this.actual();
    if (!p) return;
    const { id, ...datos } = p;
    const peticion = id ? this.servicio.editarPerfil(id, datos) : this.servicio.crearPerfil(datos);
    peticion.subscribe({
      next: (r) => this.cargar(r.id, 'Guardado.'),
      error: (e) => this.avisar(typeof e.error?.detail === 'string' ? e.error.detail : 'Revisa las medidas: hay valores no válidos.', true),
    });
  }

  borrar(p: PerfilLed) {
    if (!confirm(`¿Borrar el perfil «${p.nombre}»?`)) return;
    this.servicio.borrarPerfil(p.id).subscribe(() => this.cargar());
  }

  urlPrueba(id: number) {
    return this.servicio.urlPruebaUnion(id, this.holguras);
  }

  juegos = 2;
  colgador = datosColgador;

  urlColgador(id: number) {
    return this.servicio.urlColgador(id, Math.min(12, Math.max(1, Math.round(this.juegos) || 1)));
  }

  private avisar(texto: string, error: boolean) {
    this.mensaje.set(texto);
    this.esError.set(error);
  }
}
