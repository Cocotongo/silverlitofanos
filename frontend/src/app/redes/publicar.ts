import { ChangeDetectionStrategy, Component, OnDestroy, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';

import { PartidasService, mensajeError } from '../partidas/partidas.service';
import {
  EstadoRedes,
  FotoPartida,
  InfoRed,
  NOMBRE_RED,
  Publicacion,
  Red,
  RedesService,
  TEXTO_ESTADO,
} from './redes.service';
import { MenuRedes } from './menu-redes';

const MAX_FOTOS = 10;
const ICONO: Record<string, string> = {
  publicada: '✅', programada: '🗓️', pendiente: '⏳', publicando: '📤', error: '⚠️', cancelada: '🚫', 'por mandar': '…',
};
const VIDEO = /\.(mp4|mov)$/i;
const HINT_COMENTARIO = '👇 Liga en el primer comentario';

interface Archivo {
  file: File;
  url: string;
  video: boolean;
}

/** «Publicar en FB/IG»: publica ya o programa en la página de Facebook y en Instagram (portado de CutterIA). */
@Component({
  selector: 'app-publicar-redes',
  imports: [FormsModule, RouterLink, MenuRedes],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h1>Redes</h1>
    <app-menu-redes />

    @if (estado(); as e) {
      @if (!e.conectado) {
        <div class="tarjeta aviso">
          <p>Todavía no está conectado con Meta. Es una sola vez: sigue la guía y pega los tres datos que te da.</p>
          <a class="boton" routerLink="/redes/conectar">Conectar con Meta</a>
        </div>
      } @else {
        <p class="cuenta">
          @if (e.error) { <span class="error">{{ e.error }}</span> · <a routerLink="/redes/conectar">volver a conectar</a> }
          @else {
            Conectado a <b>{{ e.pagina }}</b> en Facebook
            @if (e.con_instagram) { y <b>&#64;{{ e.instagram }}</b> en Instagram. } @else { . Instagram no está ligado. }
          }
        </p>
      }
    }
    @if (mensaje()) { <p class="ok" role="status">{{ mensaje() }}</p> }

    @if (estado()?.conectado) {
      <section class="tarjeta nueva">
        <h2>Nueva publicación</h2>
        @if (partidaId()) {
          <p class="nota">Fotos del producto <a [routerLink]="['/partidas', partidaId()]">#{{ partidaId() }}</a>.
            Si se ve la foto o el nombre del cliente, pídele permiso antes de publicar.</p>
        }

        <div class="fila redes">
          <label class="check"><input type="checkbox" [(ngModel)]="aFacebook" (ngModelChange)="revisarTodo()" /> Facebook</label>
          <label class="check" [class.apagado]="!estado()?.con_instagram">
            <input type="checkbox" [(ngModel)]="aInstagram" (ngModelChange)="revisarTodo()" [disabled]="!estado()?.con_instagram" /> Instagram</label>
          @if (redes().length === 2) {
            <label class="check"><input type="checkbox" [(ngModel)]="mismoTexto" (ngModelChange)="cambioMismo()" /> Mismo texto en las dos</label>
          }
        </div>

        <details class="ia" [open]="iaAbierta()" (toggle)="iaAbierta.set($any($event.target).open)">
          <summary>✨ Redactar con IA</summary>
          <div class="fila">
            <label class="crece">Idea de la publicación
              <input [(ngModel)]="idea" placeholder="p. ej. Lunas con foto para regalar en Navidad" /></label>
            <label>Línea
              <select [(ngModel)]="lineaIa">
                <option value="">(cualquiera)</option>
                @for (l of partidas.lineas(); track l.id) { <option [value]="l.id">{{ l.nombre }}</option> }
              </select></label>
          </div>
          <label>Indicaciones (opcional)
            <input [(ngModel)]="indicaciones" placeholder="p. ej. menciona que entregamos antes del 24" /></label>
          <p class="nota">Claude ve las fotos que agregues abajo (hasta 4) y escribe el texto de Facebook y el de Instagram, sin ligas.</p>
          <button type="button" (click)="redactar()" [disabled]="redactando()">{{ redactando() ? 'Redactando…' : '✨ Redactar' }}</button>
          @if (pedido()) {
            <p class="nota">Falta ANTHROPIC_API_KEY en el servidor, así que no puedo redactar aquí. Copia este pedido, pégalo en
              Claude (con las fotos) y pega los textos abajo.</p>
            <textarea class="pedido" readonly rows="8" [value]="pedido()"></textarea>
            <button type="button" class="secundario" (click)="copiar(pedido())">Copiar pedido</button>
          }
        </details>

        <div class="textos" [class.dos]="redes().length === 2 && !mismoTexto">
          @for (red of redesTexto(); track red) {
            <div>
              <label>{{ redesTexto().length === 2 ? 'Texto de ' + nombre(red) : 'Texto' }}
                <textarea rows="9" [ngModel]="red === 'instagram' ? textoIg() : textoFb()"
                  (ngModelChange)="cambiarTexto(red, $event)"
                  placeholder="Sin ligas: invita a mandar mensaje o WhatsApp."></textarea>
              </label>
              <small class="nota">{{ (red === 'instagram' ? textoIg() : textoFb()).length }} caracteres</small>
              @for (p of problemas()[red] ?? []; track p) { <p class="error">{{ p }}</p> }
              @if (sinLigas()[red] !== undefined) {
                <button type="button" class="secundario chico" (click)="quitarLigas(red)">🧹 Quitar ligas</button>
              }
            </div>
          }
        </div>

        @if (aFacebook) {
          <label class="check"><input type="checkbox" [(ngModel)]="conComentario" /> 💬 Comentario con liga en Facebook</label>
          @if (conComentario) {
            <textarea rows="2" [(ngModel)]="comentario" placeholder="Aquí cotizas por WhatsApp: https://wa.me/52…"></textarea>
            <small class="nota">En el texto no van ligas, pero sí en un comentario de la página. Silver lo pone en cuanto sale el post y
              al texto de Facebook le agrega «{{ hintComentario }}».</small>
          }
        }

        <h3>Fotos o video</h3>
        @if (fotosPartida().length) {
          <div class="miniaturas">
            @for (f of fotosPartida(); track f.nombre) {
              <label class="mini" [class.elegida]="elegidas().has(f.nombre)">
                <input type="checkbox" [checked]="elegidas().has(f.nombre)" (change)="alternar(f.nombre)" />
                <img [src]="redes_.urlFotoPartida(partidaId()!, f.nombre)" [alt]="f.etiqueta" />
                <small>{{ f.etiqueta }}</small>
              </label>
            }
          </div>
        }
        <label class="check"><input type="checkbox" [(ngModel)]="porFormato" /> Una imagen distinta para cada red</label>
        @if (!porFormato) {
          <input type="file" multiple accept="image/png,image/jpeg,image/webp,video/mp4,video/quicktime" (change)="agregar($event)" />
          <small class="nota">Hasta {{ maxFotos }} fotos (carrusel) o un video MP4/MOV, que sale como reel. Las fotos se rellenan con
            blanco si Instagram no acepta su forma (de 4:5 a 1.91:1).</small>
          @if (archivos().length) {
            <div class="miniaturas">
              @for (a of archivos(); track a.url; let i = $index) {
                <div class="mini">
                  @if (a.video) { <video [src]="a.url" muted></video> } @else { <img [src]="a.url" alt="" /> }
                  <button type="button" class="secundario chico" (click)="quitarArchivo(i)">✕</button>
                </div>
              }
            </div>
          }
        } @else {
          <div class="fila">
            <label>Cuadrada → Instagram<input type="file" accept="image/*" (change)="cuadrada = archivoDe($event)" /></label>
            <label>Vertical → Facebook<input type="file" accept="image/*" (change)="vertical = archivoDe($event)" /></label>
          </div>
          <small class="nota">Con una sola, se usa la misma en las dos redes.</small>
        }

        <details class="historia">
          <summary>📱 Historia (opcional)</summary>
          <p class="nota">Una foto o un video vertical (9:16). Las historias no llevan texto.</p>
          <input type="file" accept="image/*,video/mp4,video/quicktime" (change)="historia = archivoDe($event)" />
          <div class="fila redes">
            <label class="check" [class.apagado]="!estado()?.con_instagram">
              <input type="checkbox" [(ngModel)]="historiaIg" [disabled]="!estado()?.con_instagram" /> Historia de Instagram</label>
            <label class="check"><input type="checkbox" [(ngModel)]="historiaFb" /> Historia de Facebook</label>
          </div>
        </details>

        <h3>Cuándo</h3>
        <div class="fila redes">
          <label class="check"><input type="radio" name="cuando" [value]="false" [(ngModel)]="programar" /> Ahora</label>
          <label class="check"><input type="radio" name="cuando" [value]="true" [(ngModel)]="programar" /> Programar</label>
          @if (programar) {
            <input type="datetime-local" class="fecha" [(ngModel)]="fecha" [min]="minFecha" [max]="maxFecha" />
          }
        </div>
        @if (programar && (aInstagram || historia)) {
          <p class="nota">⏳ Facebook lo programa Meta. Instagram y las historias los manda Silver a esa hora (el servidor lo hace solo).</p>
        }

        @if (error()) { <p class="error" role="alert">{{ error() }}</p> }
        <button type="button" class="publicar" (click)="publicar()" [disabled]="mandando()">
          {{ mandando() ? 'Mandando a Meta…' : programar ? '🗓️ Programar' : '📤 Publicar ahora' }}
        </button>
      </section>

      <h2>Publicaciones</h2>
      @for (p of posts(); track p.id) {
        <article class="tarjeta post">
          <div class="cabeza">
            @if (miniatura(p); as m) { <img [src]="redes_.urlImagen(p.id, m)" alt="" /> }
            <div>
              <b>{{ p.cuando ? '🗓️ ' + fecha_(p.cuando) : '📤 ' + fecha_(p.creada) }}</b>
              @if (p.origen) { · <a [routerLink]="['/partidas', p.origen.partida_id]">{{ p.origen.folio }}</a> }
              <div class="resumen">{{ resumen(p) }}</div>
            </div>
          </div>
          @for (r of redesDe(p); track r.red) {
            <div class="red">
              <span>{{ icono(r.info.estado) }} {{ nombre(r.red) }}: {{ textoEstado(r.info.estado) }}
                @if (r.info.url && r.info.estado === 'publicada') { · <a [href]="r.info.url" target="_blank" rel="noopener">ver</a> }</span>
              @if (r.info.estado === 'pendiente' || r.info.estado === 'programada') {
                <button type="button" class="secundario chico" (click)="cancelar(p, r.red)">Cancelar</button>
              }
              @if (r.info.estado === 'error' || r.info.estado === 'publicando') {
                <button type="button" class="secundario chico" (click)="reintentar(p, r.red)"
                  title="Si dice «mandando…» y no termina, algo se cortó: revisa en la red que no haya salido antes.">Reintentar</button>
              }
            </div>
            @if (r.info.estado === 'error' && r.info.error) { <small class="error">⚠️ {{ r.info.error }}</small> }
            @if (r.info.comentario_estado && r.info.estado !== 'cancelada') {
              <small class="nota">💬 {{ r.info.comentario_estado === 'puesto' ? 'Comentario con liga puesto.'
                : r.info.comentario_estado === 'pendiente' ? 'El comentario con liga se pone en cuanto salga el post.'
                : 'No se pudo poner el comentario: ' + (r.info.comentario_error ?? '') + '. Ponlo a mano.' }}</small>
            }
          }
          @if (terminada(p)) {
            <button type="button" class="secundario chico quitar" (click)="quitar(p)"
              title="No la borra de Facebook ni de Instagram; solo de esta lista.">🗑️ Quitar del historial</button>
          }
        </article>
      } @empty {
        <p class="nota">Todavía no hay publicaciones hechas desde Silver.</p>
      }
    }
  `,
  styles: `
    h2 { font-size: 1.1rem; margin: 22px 0 10px; }
    h3 { font-size: .95rem; margin: 18px 0 8px; }
    .nueva h2 { margin-top: 0; }
    .cuenta { color: var(--suave); }
    .aviso { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
    .aviso p { margin: 0; }
    .ok { color: var(--ok); font-weight: 600; }
    .nota { color: var(--suave); font-size: .85rem; display: block; margin: 4px 0; }
    .fila { display: flex; gap: 12px; flex-wrap: wrap; align-items: end; margin: 8px 0; }
    .fila label { flex: 1 1 180px; }
    .crece { flex: 3 1 260px !important; }
    .redes { align-items: center; }
    .redes label { flex: 0 0 auto; }
    .check { display: flex; align-items: center; gap: 6px; color: var(--texto); font-size: .92rem; margin: 6px 0; }
    .check input { width: auto; margin: 0; }
    .apagado { opacity: .5; }
    .ia, .historia { border: 1px dashed var(--borde); border-radius: 10px; padding: 8px 12px; margin: 12px 0; }
    .ia summary, .historia summary { cursor: pointer; font-weight: 600; }
    .pedido { font-family: ui-monospace, monospace; font-size: .8rem; }
    .textos { display: grid; gap: 12px; margin: 12px 0; }
    .textos.dos { grid-template-columns: 1fr 1fr; }
    .textos label { color: var(--texto); }
    .textos textarea { margin-top: 4px; }
    .chico { padding: 4px 9px; font-size: .8rem; font-weight: 500; }
    .miniaturas { display: flex; gap: 8px; flex-wrap: wrap; margin: 8px 0; }
    .mini { width: 110px; display: flex; flex-direction: column; gap: 4px; align-items: center; position: relative;
      color: var(--texto); }
    .mini img, .mini video { width: 110px; height: 110px; object-fit: cover; border-radius: 8px; border: 2px solid var(--borde); }
    .mini.elegida img { border-color: var(--acento); }
    .mini input { position: absolute; top: 6px; left: 6px; width: auto; }
    .mini small { font-size: .72rem; text-align: center; }
    .fecha { width: auto; }
    .publicar { margin-top: 14px; }
    .post { margin-bottom: 10px; }
    .cabeza { display: flex; gap: 12px; align-items: center; margin-bottom: 6px; }
    .cabeza img { width: 56px; height: 56px; object-fit: cover; border-radius: 8px; }
    .resumen { color: var(--suave); font-size: .88rem; }
    .red { display: flex; gap: 10px; align-items: center; font-size: .92rem; margin: 4px 0; }
    .quitar { margin-top: 6px; }
    @media (max-width: 700px) { .textos.dos { grid-template-columns: 1fr; } }
  `,
})
export class PublicarRedes implements OnInit, OnDestroy {
  protected redes_ = inject(RedesService);
  protected partidas = inject(PartidasService);
  private ruta = inject(ActivatedRoute);

  protected maxFotos = MAX_FOTOS;
  protected hintComentario = HINT_COMENTARIO;
  estado = signal<EstadoRedes | null>(null);
  posts = signal<Publicacion[]>([]);
  mensaje = signal('');
  error = signal('');
  mandando = signal(false);

  // destino y textos
  aFacebook = true;
  aInstagram = true;
  mismoTexto = true;
  textoFb = signal('');
  textoIg = signal('');
  problemas = signal<Partial<Record<Red, string[]>>>({});
  sinLigas = signal<Partial<Record<Red, string>>>({});
  conComentario = false;
  comentario = '';

  // IA
  iaAbierta = signal(false);
  idea = '';
  lineaIa = '';
  indicaciones = '';
  redactando = signal(false);
  pedido = signal('');

  // fotos
  partidaId = signal<number | null>(null);
  fotosPartida = signal<FotoPartida[]>([]);
  elegidas = signal(new Set<string>());
  archivos = signal<Archivo[]>([]);
  porFormato = false;
  cuadrada: File | null = null;
  vertical: File | null = null;
  historia: File | null = null;
  historiaIg = true;
  historiaFb = true;

  // cuándo
  programar = false;
  fecha = '';
  minFecha = '';
  maxFecha = '';

  redes(): Red[] {
    return this.redesElegidas();
  }

  ngOnInit() {
    this.recargarEstado();
    this.recargar();
    const manana = new Date(Date.now() + 86_400_000);
    manana.setHours(10, 0, 0, 0);
    this.fecha = local(manana);
    this.minFecha = local(new Date(Date.now() + 11 * 60_000));
    this.maxFecha = local(new Date(Date.now() + 29 * 86_400_000));
    const pid = Number(this.ruta.snapshot.queryParamMap.get('partida'));
    if (pid) {
      this.partidaId.set(pid);
      this.redes_.fotosPartida(pid).subscribe({
        next: (f) => {
          this.fotosPartida.set(f);
          this.elegidas.set(new Set(f.slice(0, MAX_FOTOS).map((x) => x.nombre)));
        },
        error: (e) => this.error.set(mensajeError(e, 'No se pudieron leer las fotos del producto.')),
      });
      this.partidas.ver(pid).subscribe({ next: (p) => (this.lineaIa = p.linea), error: () => {} });
    }
  }

  ngOnDestroy() {
    for (const a of this.archivos()) URL.revokeObjectURL(a.url);
  }

  private redesElegidas(): Red[] {
    const r: Red[] = [];
    if (this.aFacebook) r.push('facebook');
    if (this.aInstagram && this.estado()?.con_instagram) r.push('instagram');
    return r;
  }

  /** Cuadros de texto que se muestran: uno con «mismo texto», o uno por red. */
  redesTexto(): Red[] {
    const r = this.redesElegidas();
    if (!r.length) return ['facebook'];
    return this.mismoTexto ? [r[0]] : r;
  }

  nombre(r: Red) {
    return NOMBRE_RED[r];
  }

  textoEstado(e: InfoRed['estado']) {
    return TEXTO_ESTADO[e] ?? e;
  }

  icono(e: string) {
    return ICONO[e] ?? '';
  }

  recargarEstado() {
    this.redes_.estado().subscribe({
      next: (e) => {
        this.estado.set(e);
        this.aInstagram = e.con_instagram;
        this.historiaIg = e.con_instagram;
      },
      error: (e) => this.error.set(mensajeError(e, 'No se pudo leer la conexión con Meta.')),
    });
  }

  recargar() {
    this.redes_.publicaciones().subscribe({ next: (p) => this.posts.set(p), error: () => {} });
  }

  cambioMismo() {
    if (!this.mismoTexto && !this.textoIg()) this.textoIg.set(this.textoFb());
    this.revisarTodo();
  }

  cambiarTexto(red: Red, texto: string) {
    if (red === 'instagram' && !this.mismoTexto) this.textoIg.set(texto);
    else this.textoFb.set(texto);
    this.revisarRed(red);
  }

  revisarTodo() {
    for (const r of this.redesTexto()) this.revisarRed(r);
  }

  private temporizadores: Partial<Record<Red, ReturnType<typeof setTimeout>>> = {};

  private revisarRed(red: Red) {
    clearTimeout(this.temporizadores[red]);
    this.temporizadores[red] = setTimeout(() => {
      const texto = red === 'instagram' && !this.mismoTexto ? this.textoIg() : this.textoFb();
      const redes = this.mismoTexto ? this.redesElegidas() : [red];
      this.redes_.revisar(texto, redes.length ? redes : ['facebook']).subscribe((r) => {
        this.problemas.update((p) => ({ ...p, [red]: r.problemas }));
        this.sinLigas.update((s) => {
          const n = { ...s };
          if (r.tiene_ligas) n[red] = r.sin_ligas;
          else delete n[red];
          return n;
        });
      });
    }, 350);
  }

  quitarLigas(red: Red) {
    const limpio = this.sinLigas()[red];
    if (limpio === undefined) return;
    this.cambiarTexto(red, limpio);
  }

  alternar(nombre: string) {
    this.elegidas.update((s) => {
      const n = new Set(s);
      if (n.has(nombre)) n.delete(nombre);
      else n.add(nombre);
      return n;
    });
  }

  agregar(ev: Event) {
    const input = ev.target as HTMLInputElement;
    const nuevos = [...(input.files ?? [])].map((file) => ({
      file, url: URL.createObjectURL(file), video: VIDEO.test(file.name),
    }));
    this.archivos.update((a) => [...a, ...nuevos]);
    input.value = '';
  }

  quitarArchivo(i: number) {
    this.archivos.update((a) => {
      URL.revokeObjectURL(a[i].url);
      return a.filter((_, j) => j !== i);
    });
  }

  archivoDe(ev: Event): File | null {
    return (ev.target as HTMLInputElement).files?.[0] ?? null;
  }

  /** Fotos que ve Claude al redactar: las subidas (no videos) y, si no hay, la primera del producto. */
  private async fotosParaIa(): Promise<Blob[]> {
    const subidas = this.archivos().filter((a) => !a.video).map((a) => a.file as Blob);
    if (this.porFormato) for (const f of [this.cuadrada, this.vertical]) if (f) subidas.push(f);
    const pid = this.partidaId();
    for (const nombre of [...this.elegidas()].slice(0, 2)) {
      if (subidas.length >= 4 || !pid) break;
      const r = await fetch(this.redes_.urlFotoPartida(pid, nombre));
      if (r.ok) subidas.push(await r.blob());
    }
    return subidas.slice(0, 4);
  }

  async redactar() {
    this.redactando.set(true);
    this.error.set('');
    this.pedido.set('');
    const datos = new FormData();
    datos.set('idea', this.idea);
    datos.set('linea', this.lineaIa);
    datos.set('indicaciones', this.indicaciones);
    for (const [i, f] of (await this.fotosParaIa()).entries()) datos.append('fotos', f, `foto${i + 1}.png`);
    this.redes_.textos(datos).subscribe({
      next: (t) => {
        this.redactando.set(false);
        if (t.pedido) {
          this.pedido.set(t.pedido);
          return;
        }
        this.textoFb.set(t.facebook ?? '');
        this.textoIg.set(t.instagram ?? '');
        this.mismoTexto = this.redesElegidas().length < 2 || t.facebook === t.instagram;
        this.revisarTodo();
      },
      error: (e) => {
        this.redactando.set(false);
        this.error.set(mensajeError(e, 'No se pudo redactar.'));
      },
    });
  }

  copiar(texto: string) {
    navigator.clipboard?.writeText(texto);
  }

  publicar() {
    this.error.set('');
    const redes = this.redesElegidas();
    const historias: Red[] = [];
    if (this.historia) {
      if (this.historiaIg && this.estado()?.con_instagram) historias.push('instagram_historia');
      if (this.historiaFb) historias.push('facebook_historia');
    }
    if (!redes.length && !historias.length) {
      this.error.set('Elige al menos una red.');
      return;
    }
    const datos = new FormData();
    datos.set('redes', redes.join(','));
    datos.set('historias', historias.join(','));
    datos.set('texto_facebook', this.textoFb());
    datos.set('texto_instagram', this.mismoTexto ? this.textoFb() : this.textoIg());
    if (this.programar) {
      const cuando = new Date(this.fecha);
      if (isNaN(cuando.getTime())) {
        this.error.set('Elige el día y la hora.');
        return;
      }
      datos.set('cuando', cuando.toISOString());
    }
    if (this.aFacebook && this.conComentario && this.comentario.trim()) datos.set('comentario', this.comentario);
    if (this.porFormato) {
      if (this.cuadrada) datos.set('cuadrada', this.cuadrada);
      if (this.vertical) datos.set('vertical', this.vertical);
    } else {
      for (const a of this.archivos()) datos.append('archivos', a.file);
      const pid = this.partidaId();
      if (pid && this.elegidas().size) {
        datos.set('partida_id', String(pid));
        datos.set('fotos_partida', this.fotosPartida().filter((f) => this.elegidas().has(f.nombre)).map((f) => f.nombre).join(','));
      }
    }
    if (this.historia) datos.set('historia', this.historia);
    this.mandando.set(true);
    this.redes_.publicar(datos).subscribe({
      next: (p) => {
        this.mandando.set(false);
        const fallas = Object.entries(p.redes).filter(([, i]) => i?.estado === 'error');
        if (fallas.length) {
          this.error.set(fallas.map(([r, i]) => `${NOMBRE_RED[r as Red]}: ${i?.error}`).join(' · '));
        } else {
          this.mensaje.set(
            Object.entries(p.redes)
              .map(([r, i]) => `${NOMBRE_RED[r as Red]}: ${i?.estado === 'pendiente' ? 'sale el ' + this.fecha_(p.cuando!) : TEXTO_ESTADO[i!.estado]}`)
              .join(' · '),
          );
          this.limpiar();
        }
        this.recargar();
      },
      error: (e) => {
        this.mandando.set(false);
        this.error.set(mensajeError(e, 'No se pudo publicar.'));
      },
    });
  }

  private limpiar() {
    this.textoFb.set('');
    this.textoIg.set('');
    this.mismoTexto = true;
    this.comentario = '';
    this.conComentario = false;
    for (const a of this.archivos()) URL.revokeObjectURL(a.url);
    this.archivos.set([]);
    this.cuadrada = this.vertical = this.historia = null;
    this.problemas.set({});
    this.sinLigas.set({});
    this.idea = '';
    this.indicaciones = '';
    this.pedido.set('');
  }

  cancelar(p: Publicacion, red: Red) {
    this.redes_.cancelar(p.id, red).subscribe({
      next: () => this.recargar(),
      error: (e) => this.error.set(mensajeError(e, 'No se pudo cancelar.')),
    });
  }

  reintentar(p: Publicacion, red: Red) {
    this.redes_.reintentar(p.id, red).subscribe({
      next: (n) => {
        const i = n.redes[red];
        if (i?.estado === 'error') this.error.set(`${NOMBRE_RED[red]}: ${i.error}`);
        this.recargar();
      },
      error: (e) => this.error.set(mensajeError(e, 'No se pudo reintentar.')),
    });
  }

  quitar(p: Publicacion) {
    this.redes_.quitar(p.id).subscribe({
      next: () => this.recargar(),
      error: (e) => this.error.set(mensajeError(e, 'No se pudo quitar.')),
    });
  }

  redesDe(p: Publicacion) {
    return (Object.entries(p.redes) as [Red, InfoRed][]).map(([red, info]) => ({ red, info }));
  }

  miniatura(p: Publicacion): string | null {
    if (p.imagenes.length) return p.imagenes[0];
    for (const i of Object.values(p.redes)) if (i?.imagenes?.length) return i.imagenes[0];
    return null;
  }

  resumen(p: Publicacion) {
    const texto = Object.values(p.redes).find((i) => i?.texto?.trim())?.texto ?? '';
    const medio = Object.values(p.redes).some((i) => i?.video)
      ? 'video'
      : `${p.imagenes.length || Math.max(0, ...Object.values(p.redes).map((i) => i?.imagenes?.length ?? 0))} foto(s)`;
    return `${medio} · ${texto.trim().split('\n')[0].slice(0, 90) || '(sin texto)'}`;
  }

  terminada(p: Publicacion) {
    return Object.values(p.redes).every((i) => ['publicada', 'cancelada', 'error'].includes(i!.estado));
  }

  fecha_(iso: string) {
    return new Date(iso).toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' });
  }
}

/** Fecha para <input type="datetime-local"> en la hora de este equipo. */
function local(d: Date): string {
  const z = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}T${z(d.getHours())}:${z(d.getMinutes())}`;
}
