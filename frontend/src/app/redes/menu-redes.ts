import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';

/** Pestañas de la sección Redes (las mismas de «Promocionar» en CutterIA, sin lo que depende de Shopify). */
@Component({
  selector: 'app-menu-redes',
  imports: [RouterLink, RouterLinkActive],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <nav class="pestanas" aria-label="Redes">
      <a routerLink="/redes" routerLinkActive="activa" [routerLinkActiveOptions]="soloRuta">Publicar en FB/IG</a>
      <a routerLink="/redes/responder" routerLinkActive="activa">Responder clientes</a>
      <a routerLink="/redes/conectar" routerLinkActive="activa">Conexión con Meta</a>
    </nav>
  `,
  styles: `
    .pestanas { display: flex; gap: 4px; border-bottom: 1px solid var(--borde); margin-bottom: 16px; flex-wrap: wrap; }
    .pestanas a { padding: 8px 12px; color: var(--suave); text-decoration: none; border-bottom: 2px solid transparent;
      margin-bottom: -1px; font-size: .92rem; }
    .pestanas a:hover { color: var(--texto); }
    .pestanas a.activa { color: var(--texto); border-color: var(--acento); font-weight: 600; }
  `,
})
export class MenuRedes {
  /** «Publicar» sigue marcada cuando trae ?partida=… */
  protected soloRuta = { paths: 'exact', queryParams: 'ignored', matrixParams: 'ignored', fragment: 'ignored' } as const;
}
