import { HttpClient } from '@angular/common/http';
import { Component, ElementRef, OnDestroy, effect, inject, input, signal, viewChild } from '@angular/core';
import { firstValueFrom } from 'rxjs';

type Three = typeof import('three');

/**
 * Vista 3D del letrero generado, con un control de «montaje» que separa las cubiertas (o los frentes)
 * de las carcasas para ver como se arma. three.js se carga solo cuando se abre esta vista.
 */
@Component({
  selector: 'app-letrero-3d',
  template: `
    <div class="barra">
      <label>Montaje <input type="range" min="0" max="120" [value]="montaje()" (input)="montaje.set(+$any($event.target).value)" />
        <span>{{ montaje() }} mm</span></label>
      <button type="button" class="secundario" (click)="encuadrar()">Centrar</button>
    </div>
    <div #lienzo class="lienzo">
      @if (estado()) { <p class="estado">{{ estado() }}</p> }
    </div>
    <p class="nota">Arrastra para girar, rueda para acercar. Gris = carcasa o frente, crema = cubierta o tapa.</p>
  `,
  styles: `
    :host { display: grid; gap: 6px; }
    .barra { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; font-size: .85rem; }
    .barra label { display: flex; gap: 8px; align-items: center; }
    .barra button { padding: 4px 10px; font-size: .8rem; }
    .lienzo { position: relative; width: 100%; aspect-ratio: 16 / 10; border-radius: 8px; overflow: hidden; background: #1f1f24; }
    .lienzo canvas { display: block; width: 100% !important; height: 100% !important; }
    .estado { position: absolute; inset: 0; display: grid; place-items: center; color: #ccc; margin: 0; font-size: .9rem; }
    .nota { color: var(--suave); font-size: .75rem; margin: 0; }
  `,
})
export class Letrero3D implements OnDestroy {
  private http = inject(HttpClient);
  pedidoId = input.required<number>();
  profundidad = input(50);
  estilo = input<string>('relleno');
  version = input(0);
  montaje = signal(40);
  estado = signal('Cargando piezas…');
  lienzo = viewChild.required<ElementRef<HTMLDivElement>>('lienzo');

  private T?: Three;
  private render?: () => void;
  private limpiar?: () => void;
  private encima: import('three').Object3D[] = [];
  private grupo?: import('three').Group;
  private camara?: import('three').PerspectiveCamera;
  private controles?: import('three/examples/jsm/controls/OrbitControls.js').OrbitControls;

  constructor() {
    effect(() => {
      const id = this.pedidoId();
      this.version();
      this.cargar(id);
    });
    effect(() => {
      const m = this.montaje();
      for (const o of this.encima) o.position.z = (o.userData['zBase'] as number) + m;
      this.render?.();
    });
  }

  ngOnDestroy() {
    this.limpiar?.();
  }

  private async cargar(id: number) {
    this.limpiar?.();
    this.estado.set('Cargando piezas…');
    try {
      const [T, { STLLoader }, { OrbitControls }] = await Promise.all([
        import('three'),
        import('three/examples/jsm/loaders/STLLoader.js'),
        import('three/examples/jsm/controls/OrbitControls.js'),
      ]);
      this.T = T;
      const base = `/api/lineas/letrero/pedidos/${id}/piezas`;
      const nombres = await firstValueFrom(this.http.get<string[]>(base));
      const div = this.lienzo().nativeElement;
      const r = new T.WebGLRenderer({ antialias: true });
      r.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      r.setSize(div.clientWidth, div.clientHeight);
      div.appendChild(r.domElement);
      const escena = new T.Scene();
      escena.background = new T.Color('#1f1f24');
      escena.add(new T.HemisphereLight(0xffffff, 0x333333, 1.4));
      const luz = new T.DirectionalLight(0xffffff, 1.8);
      luz.position.set(1, -1.5, 2);
      escena.add(luz);
      const camara = new T.PerspectiveCamera(30, div.clientWidth / div.clientHeight, 1, 20000);
      camara.up.set(0, 0, 1);
      const controles = new OrbitControls(camara, r.domElement);
      this.render = () => r.render(escena, camara);
      controles.addEventListener('change', this.render);
      const grupo = new T.Group();
      escena.add(grupo);
      this.encima = [];
      const cargador = new STLLoader();
      const perforado = this.estilo() === 'perforado';
      const D = this.profundidad();
      await Promise.all(
        nombres.map(async (n) => {
          const datos = await firstValueFrom(this.http.get(`${base}/${encodeURIComponent(n)}`, { responseType: 'arraybuffer' }));
          const geo = cargador.parse(datos);
          geo.computeVertexNormals();
          const arriba = /cubierta|frente/.test(n);
          const crema = /cubierta|tapa/.test(n);
          const malla = new T.Mesh(
            geo,
            new T.MeshStandardMaterial({ color: crema ? '#f3e7cf' : '#55524d', roughness: 0.7, metalness: 0.05 }),
          );
          if (perforado && n.includes('frente')) {
            // el frente viene boca abajo para imprimir: se voltea a como queda puesto
            malla.rotation.x = Math.PI;
            malla.userData['zBase'] = D;
          } else {
            malla.userData['zBase'] = 0;
          }
          malla.position.z = malla.userData['zBase'] as number;
          if (arriba) this.encima.push(malla);
          grupo.add(malla);
        }),
      );
      for (const o of this.encima) o.position.z = (o.userData['zBase'] as number) + this.montaje();
      this.grupo = grupo;
      this.camara = camara;
      this.controles = controles;
      this.encuadrar();
      this.estado.set('');
      const ajustar = new ResizeObserver(() => {
        r.setSize(div.clientWidth, div.clientHeight);
        camara.aspect = div.clientWidth / div.clientHeight;
        camara.updateProjectionMatrix();
        this.render?.();
      });
      ajustar.observe(div);
      this.limpiar = () => {
        ajustar.disconnect();
        controles.dispose();
        r.dispose();
        r.domElement.remove();
        grupo.traverse((o) => {
          const m = o as import('three').Mesh;
          m.geometry?.dispose();
          (m.material as import('three').Material | undefined)?.dispose?.();
        });
      };
    } catch {
      this.estado.set('No se pudo cargar la vista 3D. Vuelve a generar el pedido.');
    }
  }

  encuadrar() {
    const T = this.T;
    if (!T || !this.grupo || !this.camara || !this.controles) return;
    const caja = new T.Box3().setFromObject(this.grupo);
    const centro = caja.getCenter(new T.Vector3());
    const tam = caja.getSize(new T.Vector3()).length();
    this.camara.position.set(centro.x + tam * 0.15, centro.y - tam * 0.75, centro.z + tam * 0.55);
    this.controles.target.copy(centro);
    this.controles.update();
    this.render?.();
  }
}
