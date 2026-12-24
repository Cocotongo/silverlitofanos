import { HttpClient } from '@angular/common/http';
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  OnDestroy,
  effect,
  inject,
  input,
  output,
  signal,
  viewChild,
} from '@angular/core';
import { firstValueFrom } from 'rxjs';

type Three = typeof import('three');

/** Un grupo de la copia ligera: color de la pieza, vertices (mm) e indices de triangulos. */
export interface GrupoModelo {
  color: [number, number, number];
  vertices: Float32Array;
  indices: Uint32Array;
}

/**
 * Lee el formato ligero que arma el backend (app/diseno/vista3d.py):
 * cabecera "SV3D", u16 version, u16 grupos, f32 minimo[3], f32 tamano[3];
 * por grupo u8 rgb + relleno, u32 vertices, u32 triangulos, u16 xyz cuantizados (relleno a 4) y u32 indices.
 */
export function leerModelo(datos: ArrayBuffer): GrupoModelo[] {
  const v = new DataView(datos);
  const magia = String.fromCharCode(v.getUint8(0), v.getUint8(1), v.getUint8(2), v.getUint8(3));
  if (magia !== 'SV3D') throw new Error('Formato desconocido');
  const grupos = v.getUint16(6, true);
  const min = [0, 1, 2].map((i) => v.getFloat32(8 + 4 * i, true));
  const tam = [0, 1, 2].map((i) => v.getFloat32(20 + 4 * i, true));
  let pos = 32;
  const salida: GrupoModelo[] = [];
  for (let g = 0; g < grupos; g++) {
    const color: [number, number, number] = [v.getUint8(pos), v.getUint8(pos + 1), v.getUint8(pos + 2)];
    const nv = v.getUint32(pos + 4, true);
    const nf = v.getUint32(pos + 8, true);
    pos += 12;
    const q = new Uint16Array(datos.slice(pos, pos + nv * 6));
    pos += nv * 6 + ((4 - ((nv * 6) % 4)) % 4);
    const indices = new Uint32Array(datos.slice(pos, pos + nf * 12));
    pos += nf * 12;
    const vertices = new Float32Array(nv * 3);
    for (let i = 0; i < nv * 3; i++) vertices[i] = min[i % 3] + (q[i] / 65535) * tam[i % 3];
    salida.push({ color, vertices, indices });
  }
  return salida;
}

/**
 * Visor 3D para el cliente: gira con un dedo (o el mouse) y pellizca para acercar. Recibe la copia ligera
 * del modelo, nunca el archivo de producción. three.js se descarga solo cuando se abre esta pestaña.
 * Si el teléfono no tiene WebGL avisa con `fallo` para que la página muestre las fotos de ángulos.
 */
@Component({
  selector: 'app-visor-modelo',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div #lienzo class="lienzo">
      @if (estado()) { <p class="estado">{{ estado() }}</p> }
      @if (!estado()) {
        <button type="button" class="centrar" (click)="encuadrar()" aria-label="Volver a centrar">⟲ Centrar</button>
      }
    </div>
    <p class="nota">Gira con un dedo · pellizca para acercar</p>
  `,
  styles: `
    :host { display: grid; gap: 6px; }
    .lienzo { position: relative; width: 100%; aspect-ratio: 4 / 3; border-radius: 12px; overflow: hidden;
      background: #1f1f24; touch-action: none; }
    .lienzo canvas { display: block; width: 100% !important; height: 100% !important; }
    .estado { position: absolute; inset: 0; display: grid; place-items: center; color: #ccc; margin: 0;
      font-size: .95rem; padding: 16px; text-align: center; }
    .centrar { position: absolute; right: 8px; bottom: 8px; padding: 6px 10px; font-size: .8rem;
      background: rgba(0, 0, 0, .45); color: #fff; border: 1px solid rgba(255, 255, 255, .25); }
    .nota { color: var(--suave); font-size: .8rem; margin: 0; text-align: center; }
  `,
})
export class VisorModelo implements OnDestroy {
  private http = inject(HttpClient);
  url = input.required<string>();
  fallo = output<void>();
  estado = signal('Cargando 3D…');
  lienzo = viewChild.required<ElementRef<HTMLDivElement>>('lienzo');

  private T?: Three;
  private render?: () => void;
  private limpiar?: () => void;
  private grupo?: import('three').Group;
  private camara?: import('three').PerspectiveCamera;
  private controles?: import('three/examples/jsm/controls/OrbitControls.js').OrbitControls;

  constructor() {
    effect(() => {
      void this.cargar(this.url());
    });
  }

  ngOnDestroy() {
    this.limpiar?.();
  }

  private async cargar(url: string) {
    this.limpiar?.();
    this.estado.set('Cargando 3D…');
    let datos: ArrayBuffer;
    try {
      datos = await firstValueFrom(this.http.get(url, { responseType: 'arraybuffer' }));
    } catch {
      this.estado.set('No se pudo descargar el modelo. Revisa tu conexión y vuelve a abrir esta pestaña.');
      return;
    }
    try {
      const [T, { OrbitControls }] = await Promise.all([
        import('three'),
        import('three/examples/jsm/controls/OrbitControls.js'),
      ]);
      this.T = T;
      const grupos = leerModelo(datos);
      const div = this.lienzo().nativeElement;
      const r = new T.WebGLRenderer({ antialias: true });
      r.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      r.setSize(div.clientWidth, div.clientHeight);
      div.appendChild(r.domElement);
      const escena = new T.Scene();
      escena.background = new T.Color('#1f1f24');
      escena.add(new T.HemisphereLight(0xffffff, 0x444444, 1.6));
      const luz = new T.DirectionalLight(0xffffff, 1.6);
      luz.position.set(-1, -2, 1.5);
      escena.add(luz);
      const contra = new T.DirectionalLight(0xffffff, 0.5);
      contra.position.set(1.5, 2, 1);
      escena.add(contra);
      const camara = new T.PerspectiveCamera(30, div.clientWidth / div.clientHeight, 1, 20000);
      camara.up.set(0, 0, 1);
      const controles = new OrbitControls(camara, r.domElement);
      controles.enablePan = false;
      controles.rotateSpeed = 0.8;
      this.render = () => r.render(escena, camara);
      controles.addEventListener('change', this.render);
      const grupo = new T.Group();
      for (const g of grupos) {
        const geo = new T.BufferGeometry();
        geo.setAttribute('position', new T.BufferAttribute(g.vertices, 3));
        geo.setIndex(new T.BufferAttribute(g.indices, 1));
        geo.computeVertexNormals();
        const color = new T.Color(`rgb(${g.color.join(',')})`);
        grupo.add(new T.Mesh(geo, new T.MeshStandardMaterial({ color, roughness: 0.75, metalness: 0.02, flatShading: true })));
      }
      escena.add(grupo);
      this.grupo = grupo;
      this.camara = camara;
      this.controles = controles;
      const ajustar = new ResizeObserver(() => {
        if (!div.clientWidth || !div.clientHeight) return;
        r.setSize(div.clientWidth, div.clientHeight);
        camara.aspect = div.clientWidth / div.clientHeight;
        camara.updateProjectionMatrix();
        this.render?.();
      });
      ajustar.observe(div);
      this.limpiar = () => {
        ajustar.disconnect();
        controles.dispose();
        grupo.traverse((o) => {
          const m = o as import('three').Mesh;
          m.geometry?.dispose();
          (m.material as import('three').Material | undefined)?.dispose?.();
        });
        r.dispose();
        r.domElement.remove();
        this.render = undefined;
      };
      this.estado.set('');
      this.encuadrar();
    } catch {
      // sin WebGL (o un modelo dañado): la pagina cambia a las fotos de angulos
      this.estado.set('Tu teléfono no pudo mostrar el 3D. Mira las fotos de ángulos.');
      this.fallo.emit();
    }
  }

  /** Vista de tres cuartos, de frente y un poco desde arriba, con todo el modelo dentro del cuadro. */
  encuadrar() {
    const T = this.T;
    if (!T || !this.grupo || !this.camara || !this.controles) return;
    const caja = new T.Box3().setFromObject(this.grupo);
    const centro = caja.getCenter(new T.Vector3());
    const radio = caja.getSize(new T.Vector3()).length() / 2;
    const c = this.camara;
    const vertical = (c.fov * Math.PI) / 180;
    const horizontal = 2 * Math.atan(Math.tan(vertical / 2) * c.aspect);
    const dist = (radio / Math.sin(Math.min(vertical, horizontal) / 2)) * 1.0;
    c.position.copy(centro).add(new T.Vector3(-0.35, -0.85, 0.35).normalize().multiplyScalar(dist));
    c.near = Math.max(dist / 100, 0.1);
    c.far = dist * 10;
    c.updateProjectionMatrix();
    this.controles.target.copy(centro);
    this.controles.minDistance = radio * 0.6;
    this.controles.maxDistance = dist * 3;
    this.controles.update();
    this.render?.();
  }
}
