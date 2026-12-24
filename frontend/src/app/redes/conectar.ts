import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { mensajeError } from '../partidas/partidas.service';
import { MenuRedes } from './menu-redes';
import { EstadoRedes, PaginaMeta, RedesService } from './redes.service';

/** Conectar Silver con la página de Facebook y la cuenta de Instagram (una sola vez). */
@Component({
  selector: 'app-conectar-meta',
  imports: [FormsModule, RouterLink, MenuRedes],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h1>Redes</h1>
    <app-menu-redes />

    @if (estado(); as e) {
      @if (e.conectado) {
        <div class="tarjeta estado">
          @if (e.error) { <p class="error">{{ e.error }}</p> }
          @else {
            <p>Conectado a <b>{{ e.pagina }}</b> en Facebook
              @if (e.con_instagram) { y <b>&#64;{{ e.instagram }}</b> en Instagram. } @else { . Instagram no está ligado. }</p>
          }
          <button type="button" class="peligro" (click)="desconectar()">Desconectar</button>
        </div>
      }
    }

    <section class="tarjeta">
      <h2>{{ estado()?.conectado ? 'Volver a conectar' : 'Conectar Facebook e Instagram' }}</h2>
      <p class="nota">Necesitas ser administrador de la página. La app de Meta se queda en «modo desarrollo»: no hay que mandarla a
        revisión porque solo la usas tú en tu propia página.</p>
      <ol class="guia">
        <li><b>Instagram profesional ligado a la página.</b> En la app de Instagram: Configuración › Tipo de cuenta y herramientas ›
          Cambiar a cuenta profesional › Empresa. Luego en Facebook, en la página Silver 3D Print: Configuración › Cuentas vinculadas ›
          Instagram › Conectar (&#64;silverprints3d).</li>
        <li>Entra a <b>developers.facebook.com</b> › Mis apps. <b>Si ya tienes la app de CutterIA puedes usar la misma</b> y saltar al
          paso 5; si no, presiona <b>Crear app</b>.</li>
        <li>Nombre: «Silver». En Casos de uso elige <b>Otro</b> y en tipo de app <b>Negocio</b>. Si pregunta por un portafolio
          comercial, elige «No conectar por ahora».</li>
        <li>En <b>Configuración de la app › Básica</b> copia el <b>Identificador de la app</b> y, con «Mostrar», la <b>Clave secreta</b>.</li>
        <li>Abre el <b>Explorador de la Graph API</b> (developers.facebook.com/tools/explorer). En «App de Meta» elige tu app; en
          «Usuario o página», «Token de usuario».</li>
        <li>En <b>Permisos</b> agrega: <code>pages_show_list</code>, <code>pages_read_engagement</code>, <code>pages_manage_posts</code>,
          <code>pages_manage_engagement</code>, <code>business_management</code>, <code>instagram_basic</code> e
          <code>instagram_content_publish</code>.</li>
        <li>Presiona <b>Generate Access Token</b>. En la ventana de Facebook elige la página <b>Silver 3D Print</b> y la cuenta
          <b>&#64;silverprints3d</b> (si usas la app de CutterIA, deja marcadas también las de Pretty Cutters) y acepta todo.</li>
        <li>Pega aquí los tres datos y presiona <b>Conectar</b>.</li>
      </ol>

      <div class="campos">
        <label>Identificador de la app (App ID)<input [(ngModel)]="appId" autocomplete="off" /></label>
        <label>Clave secreta de la app (App secret)<input type="password" [(ngModel)]="secreto" autocomplete="off" /></label>
        <label>Token de acceso del Explorador<textarea rows="3" [(ngModel)]="token"></textarea></label>
      </div>
      <button type="button" (click)="conectar()" [disabled]="!appId || !secreto || !token || trabajando()">
        {{ trabajando() ? 'Pidiendo el token a Meta…' : '🔗 Conectar' }}</button>

      @if (paginas().length) {
        <div class="elegir">
          <label>Página
            <select [(ngModel)]="paginaId">
              @for (p of paginas(); track p.id) {
                <option [value]="p.id">{{ p.nombre }}{{ p.instagram ? ' · @' + p.instagram : ' · sin Instagram' }}</option>
              }
            </select>
          </label>
          @if (!instagramDe(paginaId)) {
            <p class="aviso">Sin Instagram ligado solo se podrá publicar en Facebook. Revisa el paso 1.</p>
          }
          <button type="button" (click)="guardar()" [disabled]="trabajando()">💾 Guardar</button>
        </div>
      }
      @if (error()) { <p class="error" role="alert">{{ error() }}</p> }
      @if (listo()) { <p class="ok">{{ listo() }} <a routerLink="/redes">Ir a publicar</a></p> }
      <p class="nota">Silver cambia el token del Explorador (dura una hora) por el de la página, que no caduca, y lo guarda en el
        servidor (carpeta datos/redes). La clave secreta no se guarda. Si un día sale «El token de Meta ya no sirve» (por ejemplo,
        después de cambiar tu contraseña de Facebook), repite los pasos 5 a 8.</p>
    </section>
  `,
  styles: `
    h2 { font-size: 1.1rem; margin: 0 0 8px; }
    .estado { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 14px; flex-wrap: wrap; }
    .estado p { margin: 0; }
    .nota { color: var(--suave); font-size: .85rem; }
    .guia { line-height: 1.5; padding-left: 20px; }
    .guia li { margin-bottom: 6px; }
    code { font-size: .8rem; background: var(--fondo); padding: 1px 4px; border-radius: 4px; }
    .campos { display: grid; gap: 10px; margin: 12px 0; max-width: 560px; }
    .elegir { margin-top: 14px; max-width: 560px; display: grid; gap: 8px; }
    .aviso { color: #9a5b0b; margin: 0; }
    .ok { color: var(--ok); font-weight: 600; }
  `,
})
export class ConectarMeta implements OnInit {
  private redes = inject(RedesService);

  estado = signal<EstadoRedes | null>(null);
  paginas = signal<PaginaMeta[]>([]);
  trabajando = signal(false);
  error = signal('');
  listo = signal('');
  appId = '';
  secreto = '';
  token = '';
  paginaId = '';

  ngOnInit() {
    this.redes.estado().subscribe({ next: (e) => this.estado.set(e), error: () => {} });
  }

  instagramDe(id: string) {
    return this.paginas().find((p) => p.id === id)?.instagram ?? '';
  }

  conectar() {
    this.trabajando.set(true);
    this.error.set('');
    this.listo.set('');
    this.redes.conectar(this.appId, this.secreto, this.token).subscribe({
      next: (p) => {
        this.trabajando.set(false);
        this.paginas.set(p);
        this.paginaId = p[0]?.id ?? '';
      },
      error: (e) => {
        this.trabajando.set(false);
        this.error.set(mensajeError(e, 'No se pudo conectar con Meta.'));
      },
    });
  }

  guardar() {
    this.trabajando.set(true);
    this.error.set('');
    this.redes.guardarConexion(this.paginaId).subscribe({
      next: (e) => {
        this.trabajando.set(false);
        this.estado.set(e);
        this.paginas.set([]);
        this.secreto = this.token = '';
        this.listo.set(`Conectado a ${e.pagina || 'la página'}.`);
      },
      error: (e) => {
        this.trabajando.set(false);
        this.error.set(mensajeError(e, 'No se pudo guardar.'));
      },
    });
  }

  desconectar() {
    if (!confirm('¿Desconectar Silver de Facebook e Instagram? Lo programado en Instagram ya no saldrá.')) return;
    this.redes.desconectar().subscribe({
      next: () => this.estado.set({ ...this.estado()!, conectado: false, pagina: '', instagram: '', error: '' }),
      error: (e) => this.error.set(mensajeError(e, 'No se pudo desconectar.')),
    });
  }
}
