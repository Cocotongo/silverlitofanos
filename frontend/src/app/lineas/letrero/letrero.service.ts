import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';

export interface ConfigLetrero {
  texto: string;
  fuente: string;
  altura: number;
  perfil_id: number | null;
  estilo?: 'relleno' | 'neon' | 'perforado' | 'retro' | 'doble';
  /** Id de un logo SVG subido: si va, el letrero es el logo y no el texto. */
  logo?: string | null;
  /** mm por lado que se ensancha el logo para que quepa la tira en trazos delgados. */
  engrosar?: number;
  /** Base para pararlo en un mueble: sin base (colgado), peana con cable o peana con pila recargable. */
  base?: 'ninguna' | 'peana' | 'pila' | 'caja';
}

/** Medidas, piezas y avisos del diseño antes de generar. */
export interface RevisionLetrero {
  medidas: string;
  piezas: number;
  medidas_piezas: string[];
  advertencias: string[];
  gramos?: number;
  filamento_m?: number;
  tira_m?: number;
  impresiones?: number;
  base?: string;
  base_medidas?: string;
  base_gramos?: number;
  autonomia_h?: number;
}

export const BASES_UI: { id: NonNullable<ConfigLetrero['base']>; texto: string }[] = [
  { id: 'ninguna', texto: 'Sin base (va colgado en la pared)' },
  { id: 'peana', texto: 'Peana con cable' },
  { id: 'pila', texto: 'Peana con pila recargable (USB-C)' },
  { id: 'caja', texto: 'Colgado, con caja de pila atrás (USB-C)' },
];

/** Medidas de construcción del letrero; cambian si cambia el proveedor de la tira. */
export interface PerfilLed {
  id: number;
  nombre: string;
  proveedor: string;
  ancho_tira: number;
  holgura_tira: number;
  alto_tunel: number;
  profundidad: number;
  base: number;
  fondo_canal: number;
  pared: number;
  escalon: number;
  tapa_pared: number;
  tapa_frente: number;
  tapa_holgura: number;
  holgura_union: number;
  pieza_max: number;
  colgador_diam: number;
  colgador_largo: number;
  cable_ancho: number;
  cable_largo: number;
  pinza_cable: number;
  pinza_alto: number;
  cola_largo: number;
  cola_cuello: number;
  cola_cabeza: number;
  cola_holgura: number;
  cola_alto: number;
  perf_agujero: number;
  perf_paso: number;
  perf_angulo: number;
  perf_pared: number;
  perf_frente: number;
  perf_tapa: number;
  perf_costados: number;
  retro_separacion: number;
  retro_poste: number;
  retro_perno: number;
  retro_cubierta: number;
  bola_diam: number;
  bola_holgura: number;
  bola_boca: number;
  bola_pared: number;
  bola_cuello: number;
  bola_base: number;
  peana_margen: number;
  peana_ranura: number;
  peana_pared: number;
  peana_hueco: number;
  peana_holgura: number;
  peana_interruptor: number;
  pila_wh: number;
  tira_w_m: number;
}

/** Lo que importa para que el colgador de bola trabe (lo mismo que calcula el servidor). */
export function datosColgador(p: PerfilLed) {
  const apriete = Math.round((p.bola_diam - p.bola_boca) * 100) / 100;
  const avisos: string[] = [];
  if (p.bola_boca >= p.bola_diam) avisos.push('La boca es igual o más grande que la bola: no va a trabar');
  else if (apriete < 0.6) avisos.push(`La boca aprieta solo ${apriete} mm: puede soltarse con el peso del letrero`);
  else if (apriete > 2) avisos.push(`La boca aprieta ${apriete} mm: va a costar meterla y puede romper el soquete`);
  if (p.bola_cuello >= p.bola_boca) avisos.push('El cuello es más grueso que la boca: la bola no entra hasta el fondo');
  if (p.bola_pared < 1.2) avisos.push('Pared del soquete menor a 1.2 mm: muy frágil');
  if (p.bola_base < p.bola_diam + 2 * p.bola_holgura + 2 * p.bola_pared + 4) avisos.push('La base es muy chica para la bola');
  return { apriete, avisos };
}

/** Campos del perfil agrupados para la pantalla de edición. */
export const CAMPOS_PERFIL: { grupo: string; campos: { id: keyof PerfilLed; texto: string; unidad?: string }[] }[] = [
  {
    grupo: 'Tira LED (depende del proveedor)',
    campos: [
      { id: 'ancho_tira', texto: 'Ancho de la tira' },
      { id: 'holgura_tira', texto: 'Holgura por lado de la tira' },
      { id: 'alto_tunel', texto: 'Alto del túnel entre letras' },
    ],
  },
  {
    grupo: 'Carcasa',
    campos: [
      { id: 'profundidad', texto: 'Profundidad total' },
      { id: 'base', texto: 'Piso (contra la pared)' },
      { id: 'fondo_canal', texto: 'Altura del canal (asiento de la cubierta)' },
      { id: 'pared', texto: 'Grosor del contorno' },
      { id: 'escalon', texto: 'Escalón para la cubierta, por lado' },
    ],
  },
  {
    grupo: 'Cubierta difusora',
    campos: [
      { id: 'tapa_pared', texto: 'Pared' },
      { id: 'tapa_frente', texto: 'Frente' },
      { id: 'tapa_holgura', texto: 'Holgura con la carcasa' },
    ],
  },
  {
    grupo: 'Piezas y montaje',
    campos: [
      { id: 'pieza_max', texto: 'Medida máxima de pieza (cama)' },
      { id: 'holgura_union', texto: 'Holgura entre piezas' },
      { id: 'colgador_diam', texto: 'Colgador: diámetro' },
      { id: 'colgador_largo', texto: 'Colgador: largo' },
      { id: 'cable_ancho', texto: 'Salida de cable: ancho' },
      { id: 'cable_largo', texto: 'Salida de cable: largo' },
      { id: 'pinza_cable', texto: 'Pinza del cable: hueco (un poco menos que el cable; 0 = sin pinza)' },
      { id: 'pinza_alto', texto: 'Pinza del cable: alto de las aletas' },
    ],
  },
  {
    grupo: 'Unión entre piezas (cola de milano)',
    campos: [
      { id: 'cola_largo', texto: 'Largo (0 = sin cola)' },
      { id: 'cola_cuello', texto: 'Ancho en el corte' },
      { id: 'cola_cabeza', texto: 'Ancho al fondo' },
      { id: 'cola_holgura', texto: 'Holgura por lado' },
      { id: 'cola_alto', texto: 'Alto desde atrás' },
    ],
  },
  {
    grupo: 'Estilo perforado (letra caja con agujeritos)',
    campos: [
      { id: 'perf_agujero', texto: 'Lado de cada agujero' },
      { id: 'perf_paso', texto: 'Distancia entre agujeros' },
      { id: 'perf_angulo', texto: 'Giro de la rejilla (45 = rombos)', unidad: '°' },
      { id: 'perf_pared', texto: 'Pared de la caja' },
      { id: 'perf_frente', texto: 'Grosor del frente' },
      { id: 'perf_tapa', texto: 'Grosor de la tapa trasera' },
      { id: 'perf_costados', texto: 'Agujeros en costados (1 = sí, 0 = no)', unidad: '' },
    ],
  },
  {
    grupo: 'Retroiluminado y LED doble (usan pared y frente de arriba)',
    campos: [
      { id: 'retro_separacion', texto: 'Separación de la pared (halo)' },
      { id: 'retro_poste', texto: 'Diámetro de postes y separadores' },
      { id: 'retro_perno', texto: 'Agujero del perno / espiga' },
      { id: 'retro_cubierta', texto: 'Grosor de la cubierta traslúcida (LED doble)' },
    ],
  },
  {
    grupo: 'Colgador de bola (bola en la pared, soquete atrás del letrero)',
    campos: [
      { id: 'bola_diam', texto: 'Diámetro de la bola' },
      { id: 'bola_boca', texto: 'Boca del soquete (menor que la bola)' },
      { id: 'bola_holgura', texto: 'Juego entre bola y cavidad' },
      { id: 'bola_pared', texto: 'Pared del soquete' },
      { id: 'bola_cuello', texto: 'Diámetro del cuello' },
      { id: 'bola_base', texto: 'Diámetro de las bases' },
    ],
  },
  {
    grupo: 'Peana (base para pararlo) y pila recargable',
    campos: [
      { id: 'peana_margen', texto: 'Lo que sobresale alrededor del letrero' },
      { id: 'peana_ranura', texto: 'Cuánto entra el letrero en la ranura' },
      { id: 'peana_pared', texto: 'Pared de la peana' },
      { id: 'peana_hueco', texto: 'Alto libre adentro (pilas y módulo)' },
      { id: 'peana_holgura', texto: 'Juego de la ranura y la tapa' },
      { id: 'peana_interruptor', texto: 'Agujero del interruptor' },
      { id: 'pila_wh', texto: 'Energía de las pilas (2 × 18650 = 22)', unidad: 'Wh' },
      { id: 'tira_w_m', texto: 'Consumo de la tira de 5 V', unidad: 'W/m' },
    ],
  },
];

@Injectable({ providedIn: 'root' })
export class LetreroService {
  private http = inject(HttpClient);
  private api = '/api/lineas/letrero';

  fuentes() {
    return this.http.get<string[]>(`${this.api}/fuentes`);
  }

  fuentesDetalle() {
    return this.http.get<{ id: string; nombre: string; tipo: string }[]>(`${this.api}/fuentes/detalle`);
  }

  estilos() {
    return this.http.get<{ id: NonNullable<ConfigLetrero['estilo']>; nombre: string }[]>(`${this.api}/estilos`);
  }

  revision(c: Partial<ConfigLetrero>) {
    return this.http.get<RevisionLetrero>(`${this.api}/revision`, { params: this.params(c) });
  }

  perfiles() {
    return this.http.get<PerfilLed[]>(`${this.api}/perfiles`);
  }

  crearPerfil(datos: Partial<PerfilLed>) {
    return this.http.post<PerfilLed>(`${this.api}/perfiles`, datos);
  }

  editarPerfil(id: number, datos: Partial<PerfilLed>) {
    return this.http.patch<PerfilLed>(`${this.api}/perfiles/${id}`, datos);
  }

  borrarPerfil(id: number) {
    return this.http.delete<void>(`${this.api}/perfiles/${id}`);
  }

  urlColgador(perfilId: number, cantidad: number) {
    return `${this.api}/perfiles/${perfilId}/colgador-bola?cantidad=${cantidad}`;
  }

  urlPruebaUnion(perfilId: number, holguras: string) {
    const q = new HttpParams().set('holguras', holguras);
    return `${this.api}/perfiles/${perfilId}/prueba-union?${q}`;
  }

  subirLogo(archivo: File) {
    const datos = new FormData();
    datos.append('archivo', archivo);
    return this.http.post<{ id: string; nombre: string }>(`${this.api}/logos`, datos);
  }

  urlLogo(id: string) {
    return `${this.api}/logos/${id}.svg`;
  }

  urlEnsayo(c: Partial<ConfigLetrero>) {
    return `${this.api}/ensayo?${this.params(c)}`;
  }

  private params(c: Partial<ConfigLetrero>) {
    let q = new HttpParams()
      .set('texto', c.texto || ' ')
      .set('fuente', c.fuente ?? '')
      .set('altura', c.altura ?? 120)
      .set('estilo', c.estilo ?? 'relleno');
    if (c.perfil_id) q = q.set('perfil_id', c.perfil_id);
    if (c.logo) q = q.set('logo', c.logo);
    if (c.logo && c.engrosar) q = q.set('engrosar', c.engrosar);
    if (c.base && c.base !== 'ninguna') q = q.set('base', c.base);
    return q;
  }
}
