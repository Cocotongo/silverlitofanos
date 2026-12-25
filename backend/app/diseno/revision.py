"""Revision de riesgo de impresion: un semaforo por pieza al generar los archivos.

Revisa cada STL del ZIP de produccion tal como se va a imprimir (Z hacia arriba, la cara de abajo en la cama):

1. Tamano: que quepa en la cama de alguna impresora activa (girandola en la cama si hace falta).
2. Malla: que este cerrada, sin pedazos diminutos sueltos y sin piezas flotando sobre la cama.
3. Paredes: cortes horizontales cada milimetro; donde una pared mide menos de dos lineas de boquilla el slicer
   la imprime mal o la borra.
4. Voladizos y puentes: caras que miran hacia abajo a mas de 45 grados y que no estan en la cama. Se agrupan en
   zonas y solo cuentan las zonas anchas (los detalles chicos del relieve salen bien).

Rojo = casi seguro sale mal. Amarillo = puede salir mal: revisarlo en el slicer o imprimir una prueba.
Verde = no se encontro nada. Ningun calculo garantiza que la pieza aguante: la pegada entre capas depende de la
temperatura, la humedad del filamento y el slicer.

Las piezas con avisos llevan una imagen (revision/<pieza>.png) con las zonas pintadas, vista desde arriba y desde
abajo.
"""
from __future__ import annotations

import logging
import re
import shutil
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import shapely
from manifold3d import Error, JoinType, Manifold, Mesh
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from shapely.geometry import MultiLineString, Polygon
from shapely.ops import unary_union

from .vista3d import Pieza, foto, leer_stl, simplificar

log = logging.getLogger(__name__)

CARPETA = "revision"
NIVELES = ("verde", "amarillo", "rojo")
CAMA_DEFECTO = ("Ender-3 V3 KE", 220.0, 220.0, 240.0)

GRIS, AMARILLO, ROJO = (205, 205, 205), (245, 175, 0), (220, 40, 40)


@dataclass(frozen=True)
class Limites:
    boquilla: float = 0.4
    pared_minima: float = 0.75      # < 2 lineas de 0.4 (con margen para el redondeo de la malla): amarillo
    pared_roja: float = 0.4         # < 1 linea: el slicer la borra
    angulo: float = 45.0            # grados desde la vertical (se cuenta desde 47: un chaflan de 45 sale bien)
    puente_max: float = 30.0        # mm de claro de un techo plano apoyado en sus orillas
    salida_plana: float = 5.0       # mm que puede salir un techo plano con orillas sueltas (repisas chicas salen)
    voladizo_ancho: float = 5.0     # mm: zonas inclinadas mas angostas salen bien
    voladizo_area: float = 100.0    # mm2
    pedazo_min: float = 10.0        # mm3: cuerpos mas chicos son basura de la malla
    apoyo: float = 0.3              # mm sobre la cama que todavia cuentan como apoyados
    paso_corte: float = 1.0         # mm entre cortes horizontales
    zona_min: float = 0.3           # mm2: zonas delgadas mas chicas son redondeo de esquinas
    largo_pared: float = 3.0        # mm: una zona delgada mas corta es la punta de una cuna, no una pared
    cortes_pared: int = 3           # cortes seguidos (~3 mm de alto) para contar como pared y no como cresta de relieve


LIMITES = Limites()


def _nivel(avisos: list[dict]) -> str:
    return max((a["nivel"] for a in avisos if a["nivel"] in NIVELES), key=NIVELES.index, default="verde")


def _aviso(nivel: str, tipo: str, texto: str) -> dict:
    return {"nivel": nivel, "tipo": tipo, "texto": texto}


def a_manifold(tri: np.ndarray) -> tuple[Manifold, np.ndarray, np.ndarray]:
    """Une los vertices repetidos de la sopa de triangulos. Devuelve el solido, los vertices y las caras."""
    v = np.ascontiguousarray(tri.reshape(-1, 3), dtype=np.float32)
    _, idx, inv = np.unique(v.view(np.dtype((np.void, 12))).ravel(), return_index=True, return_inverse=True)
    vert, caras = v[idx], inv.reshape(-1, 3).astype(np.uint32)
    return Manifold(Mesh(vert_properties=vert, tri_verts=caras)), vert, caras


# --- 1. tamano -------------------------------------------------------------------------------------------------

def cabe(medidas: np.ndarray, cama: tuple) -> bool:
    """La pieza (x, y, z) cabe en la cama (nombre, x, y, z), girandola sobre la cama si hace falta."""
    a, b = sorted(medidas[:2])
    ca, cb = sorted(cama[1:3])
    return a <= ca + 1e-6 and b <= cb + 1e-6 and medidas[2] <= cama[3] + 1e-6


def revisar_tamano(medidas: np.ndarray, camas: list[tuple]) -> list[dict]:
    caben = [c[0] for c in camas if cabe(medidas, c)]
    texto = " × ".join(f"{m:.0f}" for m in medidas)
    if not caben:
        grande = max(camas, key=lambda c: c[1] * c[2])
        return [_aviso("rojo", "tamano", f"Mide {texto} mm y no cabe en ninguna impresora "
                                          f"(la cama más grande es {grande[1]:g} × {grande[2]:g} × {grande[3]:g})")]
    if len(caben) < len(camas):
        return [_aviso("info", "tamano", f"Mide {texto} mm: solo cabe en {', '.join(caben)}")]
    return []


# --- 2. malla --------------------------------------------------------------------------------------------------

def revisar_malla(m: Manifold, lim: Limites) -> tuple[list[dict], list[np.ndarray]]:
    """Avisos de la malla y los triangulos de los cuerpos sueltos o flotando (para pintarlos)."""
    if m.status() != Error.NoError or m.is_empty():
        return [_aviso("rojo", "malla", "La malla no está cerrada o tiene errores: el slicer puede rellenarla mal")], []
    partes = m.decompose()
    z0 = m.bounding_box()[2]
    avisos, marcas = [], []
    # una caja cerrada por dentro sale como un cuerpo de volumen negativo (el hueco): no es un pedazo
    chicos = [p for p in partes if 0 < p.volume() < lim.pedazo_min]
    flotan = [p for p in partes if p.volume() >= lim.pedazo_min and p.bounding_box()[2] > z0 + lim.apoyo]
    if chicos:
        avisos.append(_aviso("amarillo", "pedazos", f"{len(chicos)} pedazo{'s' if len(chicos) > 1 else ''} suelto"
                             f"{'s' if len(chicos) > 1 else ''} de menos de {lim.pedazo_min:g} mm³: se pueden caer "
                             "o despegar"))
    if flotan:
        alto = max(p.bounding_box()[2] - z0 for p in flotan)
        avisos.append(_aviso("rojo", "flotando", f"{len(flotan)} parte{'s' if len(flotan) > 1 else ''} no toca"
                             f"{'n' if len(flotan) > 1 else ''} la cama (empieza{'n' if len(flotan) > 1 else ''} a "
                             f"{alto:.1f} mm): se imprimiría en el aire"))
    for p in chicos + flotan:
        mesh = p.to_mesh()
        marcas.append(np.asarray(mesh.vert_properties)[:, :3][np.asarray(mesh.tri_verts)])
    return avisos, marcas


# --- 3. paredes delgadas ---------------------------------------------------------------------------------------

def paredes_delgadas(m: Manifold, lim: Limites) -> list[tuple[float, float, object]]:
    """Zonas de pared mas delgadas que pared_minima: (z, grosor, poligono shapely).

    En cada corte horizontal se quita lo que no aguanta un circulo de pared_minima (apertura); lo que se pierde es
    pared delgada. Para no alarmar de mas solo cuenta si:
    - es larga (largo >= largo_pared): las puntas en cuna de un corte o de una esquina salen bien aunque adelgacen;
    - sigue al menos `cortes_pared` cortes seguidos: una pared de verdad sube varias capas, mientras que las crestas del
      relieve (litofanos, lunas) se ven delgadas en uno o dos cortes.
    """
    lo, hi = m.bounding_box()[2], m.bounding_box()[5]
    r = lim.pared_minima / 2
    por_corte = []
    for z in np.arange(lo + lim.paso_corte / 2, hi, lim.paso_corte):
        # simplificar (0.01 mm) acelera mucho los relieves densos y no cambia el grosor que importa
        corte = m.slice(float(z)).simplify(0.01)
        zonas = []
        if not corte.is_empty():
            delgado = corte - corte.offset(-r, JoinType.Round).offset(r, JoinType.Round)
            for parte in ([] if delgado.is_empty() else delgado.decompose()):
                if parte.area() <= lim.zona_min:
                    continue
                poly = unary_union([Polygon(c).buffer(0) for c in parte.to_polygons() if len(c) >= 3])
                grosor = _ancho(poly, 0.02)
                if grosor > 0 and poly.area / grosor >= lim.largo_pared:
                    zonas.append((float(z), grosor, poly))
        por_corte.append(zonas)
    # cuantos cortes seguidos lleva cada zona, contando hacia abajo y hacia arriba
    toca = lambda a, b: a[2].distance(b[2]) <= lim.boquilla  # noqa: E731
    abajo = [[1] * len(z) for z in por_corte]
    for i in range(1, len(por_corte)):
        for j, zona in enumerate(por_corte[i]):
            abajo[i][j] += max((abajo[i - 1][k] for k, o in enumerate(por_corte[i - 1]) if toca(zona, o)), default=0)
    arriba = [[1] * len(z) for z in por_corte]
    for i in range(len(por_corte) - 2, -1, -1):
        for j, zona in enumerate(por_corte[i]):
            arriba[i][j] += max((arriba[i + 1][k] for k, o in enumerate(por_corte[i + 1]) if toca(zona, o)), default=0)
    return [zona for i, zonas in enumerate(por_corte) for j, zona in enumerate(zonas)
            if abajo[i][j] + arriba[i][j] - 1 >= lim.cortes_pared]


def revisar_paredes(zonas: list, lim: Limites) -> list[dict]:
    if not zonas:
        return []
    rojas = [z for z in zonas if z[1] < lim.pared_roja]
    alturas = sorted({round(z[0]) for z in zonas})
    donde = f"entre {alturas[0]} y {alturas[-1]} mm de altura" if len(alturas) > 1 else f"a {alturas[0]} mm de altura"
    if rojas:
        return [_aviso("rojo", "pared", f"Hay paredes de menos de {lim.pared_roja:g} mm (una línea de boquilla) "
                                        f"{donde}: el slicer las borra o salen rotas")]
    return [_aviso("amarillo", "pared", f"Hay paredes de menos de {lim.pared_minima:g} mm (dos líneas de boquilla) "
                                        f"{donde}: salen frágiles o con huecos")]


# --- 4. voladizos y puentes ------------------------------------------------------------------------------------

def _ancho(poly, tolerancia: float = 0.1) -> float:
    """Ancho de una zona: el diametro del circulo mas grande que cabe dentro."""
    if poly.is_empty:
        return 0.0
    return 2 * float(shapely.maximum_inscribed_circle(poly, tolerance=tolerancia).length)


def _ancho_raster(tri2d: np.ndarray, paso: float = 0.25) -> float:
    """Ancho (diametro del circulo mas grande que cabe) de la sombra de unos triangulos, en una rejilla de `paso` mm.
    Mucho mas rapido que unir miles de triangulos con shapely (zonas grandes de relieve)."""
    lo = tri2d.reshape(-1, 2).min(0) - 2 * paso
    tam = np.ceil((tri2d.reshape(-1, 2).max(0) - lo) / paso).astype(int) + 3
    img = Image.new("1", (int(tam[0]), int(tam[1])), 0)
    dib = ImageDraw.Draw(img)
    for t in (tri2d - lo) / paso:
        dib.polygon([tuple(p) for p in t], fill=1, outline=1)
    dentro = np.array(img, dtype=bool)
    return 2 * float(distance_transform_edt(dentro).max()) * paso


def _vecinos(caras: np.ndarray) -> np.ndarray:
    """vecino[f, k] = cara del otro lado de la arista k (vertices k, k+1) de la cara f; -1 si no hay."""
    nv = np.int64(caras.max()) + 1
    a, b = caras.astype(np.int64), np.roll(caras, -1, axis=1).astype(np.int64)
    clave = (np.minimum(a, b) * nv + np.maximum(a, b)).ravel()
    orden = np.argsort(clave, kind="stable")
    vecino = np.full(clave.size, -1, dtype=np.int64)
    par = clave[orden[:-1]] == clave[orden[1:]]
    i, j = orden[:-1][par], orden[1:][par]
    vecino[i], vecino[j] = j // 3, i // 3
    return vecino.reshape(-1, 3)


def _apoyos(tri: np.ndarray, caras: np.ndarray, vecino: np.ndarray, idx: np.ndarray):
    """Orillas de una zona colgada: (lineas apoyadas en una pared que baja, largo de orilla suelta en mm)."""
    en_zona = np.zeros(len(caras), bool)
    en_zona[idx] = True
    apoyadas, suelta = [], 0.0
    for k in range(3):
        g = vecino[idx, k]
        borde = (g < 0) | ~en_zona[np.maximum(g, 0)]
        if not borde.any():
            continue
        f, g = idx[borde], g[borde]
        p, q = tri[f, k], tri[f, (k + 1) % 3]
        largo = np.linalg.norm((q - p)[:, :2], axis=1)
        # la pared de junto baja (su tercer vertice queda abajo de la arista): ahi la zona esta apoyada
        tercero = np.where(g >= 0, tri[np.maximum(g, 0)][:, :, 2].min(1), np.inf)
        baja = tercero < np.minimum(p[:, 2], q[:, 2]) - 1e-3
        apoyadas += [((float(a[0]), float(a[1])), (float(b[0]), float(b[1])))
                     for a, b, ok, l in zip(p, q, baja, largo) if ok and l > 1e-6]
        suelta += float(largo[~baja].sum())
    return apoyadas, suelta


def voladizos(tri: np.ndarray, caras: np.ndarray, lim: Limites) -> list[dict]:
    """Zonas que cuelgan y que importan: [{tipo: puente|plano|voladizo, area, ancho, z, caras}].

    - puente: techo plano apoyado por todas sus orillas; el riesgo es el claro (ancho de la zona).
    - plano: techo plano con orillas sueltas (como el sombrero de un hongo); el riesgo es cuanto sale del apoyo.
    - voladizo: zona inclinada a mas de `angulo` grados, ancha y grande.
    """
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]).astype(np.float64)
    area = np.linalg.norm(n, axis=1) / 2
    nz = n[:, 2] / np.maximum(2 * area, 1e-12)
    z0 = float(tri[:, :, 2].min())
    sel = np.where((nz < -np.sin(np.radians(lim.angulo + 2)))
                   & (tri[:, :, 2].min(1) > z0 + lim.apoyo) & (area > 0))[0]
    if not len(sel):
        return []
    k = len(sel)
    nv = int(caras.max()) + 1
    g = coo_matrix((np.ones(3 * k), (np.repeat(np.arange(k), 3), caras[sel].ravel() + k)), shape=(k + nv, k + nv))
    _, etiqueta = connected_components(g, directed=False)
    etiqueta = etiqueta[:k]
    vecino = None
    zonas = []
    for e in np.unique(etiqueta):
        idx = sel[etiqueta == e]
        a = float(area[idx].sum())
        if a < lim.zona_min * 10:
            continue
        plano = float(np.average(nz[idx], weights=area[idx])) < -0.95
        if not plano and a < lim.voladizo_area:
            continue
        z = float(tri[idx][:, :, 2].mean())
        zona = {"area": a, "z": z, "caras": idx}
        if plano:
            poly = unary_union(shapely.polygons(tri[idx][:, :, :2].astype(np.float64)).tolist()).buffer(0.01)
            if vecino is None:
                vecino = _vecinos(caras)
            apoyadas, suelta = _apoyos(tri, caras, vecino, idx)
            if suelta > lim.boquilla * 2 and apoyadas:
                apoyo = shapely.line_merge(unary_union(MultiLineString(apoyadas)))
                salida = float(shapely.hausdorff_distance(poly.boundary, apoyo, densify=0.25))
                if shapely.get_num_geometries(apoyo) >= 2:
                    # apoyada en dos o mas lados (el techo de una ventana o de un tunel): es un puente
                    if 2 * salida > lim.puente_max:
                        zonas.append({**zona, "tipo": "puente", "ancho": 2 * salida})
                elif salida > lim.salida_plana:
                    zonas.append({**zona, "tipo": "plano", "ancho": salida})
                continue
            ancho = _ancho(poly)
            if ancho > lim.puente_max:
                zonas.append({**zona, "tipo": "puente", "ancho": ancho})
        else:
            ancho = _ancho_raster(tri[idx][:, :, :2])
            if ancho >= lim.voladizo_ancho:
                zonas.append({**zona, "tipo": "voladizo", "ancho": ancho})
    return zonas


def revisar_voladizos(zonas: list[dict], lim: Limites) -> list[dict]:
    avisos = []
    puentes = [z for z in zonas if z["tipo"] == "puente"]
    incl = [z for z in zonas if z["tipo"] == "voladizo"]
    if puentes:
        p = max(puentes, key=lambda z: z["ancho"])
        avisos.append(_aviso("amarillo", "puente", f"Techo plano sin apoyo de {p['ancho']:.0f} mm de claro a "
                             f"{p['z']:.0f} mm de altura (más de {lim.puente_max:g} mm se puede caer): ponle soportes "
                             "o imprime una prueba"))
    planos = [z for z in zonas if z["tipo"] == "plano"]
    if planos:
        p = max(planos, key=lambda z: z["ancho"])
        avisos.append(_aviso("amarillo", "plano", f"Techo plano que sale {p['ancho']:.0f} mm en el aire a "
                             f"{p['z']:.0f} mm de altura (más de {lim.salida_plana:g} mm se cae): necesita soportes "
                             "o imprimirla en otra posición"))
    if incl:
        area = sum(z["area"] for z in incl)
        avisos.append(_aviso("amarillo", "voladizo", f"{len(incl)} zona{'s' if len(incl) > 1 else ''} cuelga"
                             f"{'n' if len(incl) > 1 else ''} a más de {lim.angulo:g}° ({area / 100:.1f} cm²): "
                             "puede salir con rebabas; revisa si necesita soportes"))
    return avisos


# --- pieza completa --------------------------------------------------------------------------------------------

def _caras_cerca(tri: np.ndarray, zonas_pared: list, holgura: float) -> np.ndarray:
    """Indices de las caras que tocan las zonas de pared delgada (para pintarlas)."""
    if not zonas_pared:
        return np.zeros(0, dtype=np.int64)
    c = tri.mean(1)
    zs = np.array([z for z, _, _ in zonas_pared])
    marca = np.zeros(len(tri), bool)
    for z in np.unique(zs):
        cerca = np.where(np.abs(c[:, 2] - z) <= holgura + 0.5)[0]
        if not len(cerca):
            continue
        poly = unary_union([p for zz, _, p in zonas_pared if zz == z]).buffer(holgura)
        marca[cerca[shapely.contains_xy(poly, c[cerca, 0], c[cerca, 1])]] = True
    return np.where(marca)[0]


def _imagen(nombre: str, tri: np.ndarray, rojas: np.ndarray, amarillas: np.ndarray, sueltos: list[np.ndarray],
            destino: Path, abrir: bool = False) -> None:
    """Dos vistas con las caras de riesgo pintadas: desde arriba y desde abajo. Con abrir, la de abajo va sin la cara
    que toca la cama, para que se vean los techos de adentro."""
    amarillas = np.setdiff1d(amarillas, rojas)
    usadas = np.zeros(len(tri), bool)
    usadas[rojas] = usadas[amarillas] = True
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    en_cama = (tri[:, :, 2].max(1) <= tri[:, :, 2].min() + 1e-3) & (n[:, 2] < 0) & abrir
    color = []
    roja = [tri[rojas], *sueltos]
    if sum(len(t) for t in roja):
        color.append(Pieza(nombre, np.concatenate(roja).astype(np.float32), ROJO))
    if len(amarillas):
        color.append(Pieza(nombre, tri[amarillas], AMARILLO))
    lienzo = Image.new("RGB", (1280, 480))
    for i, (gris, elevacion) in enumerate(((~usadas, 30), (~usadas & ~en_cama, -35))):
        datos = [(p.color, v, f) for p, v, f in simplificar([Pieza(nombre, tri[gris], GRIS), *color], maximo=60_000)
                 if len(f)]
        lienzo.paste(foto(datos, -35, elevacion, (640, 480), 1), (640 * i, 0))
    destino.parent.mkdir(parents=True, exist_ok=True)
    lienzo.save(destino)


def revisar_pieza(nombre: str, tri: np.ndarray, camas: list[tuple], lim: Limites = LIMITES,
                  imagen: Optional[Path] = None) -> dict:
    if not len(tri):
        return {"nombre": nombre, "medidas_mm": [0, 0, 0], "semaforo": "rojo",
                "avisos": [_aviso("rojo", "malla", "El archivo no tiene triángulos")]}
    v = tri.reshape(-1, 3)
    medidas = v.max(0) - v.min(0)
    avisos = revisar_tamano(medidas, camas)
    m, _, caras = a_manifold(tri)
    av_malla, sueltos = revisar_malla(m, lim)
    avisos += av_malla
    zonas_pared, zonas_vol = [], []
    if not any(a["tipo"] == "malla" for a in av_malla):
        zonas_pared = paredes_delgadas(m, lim)
        avisos += revisar_paredes(zonas_pared, lim)
        zonas_vol = voladizos(tri, caras, lim)
        av_vol = revisar_voladizos(zonas_vol, lim)
        if av_vol:
            # de cabeza (girada 180 grados en X) tal vez no cuelga: lo decimos en vez de alarmar
            if not voladizos(tri * np.array([1, -1, -1], dtype=tri.dtype), caras, lim):
                av_vol = [_aviso("info", "orientacion", "Imprímela volteada (de cabeza): así no tiene voladizos ni "
                                                        "puentes largos")]
                zonas_vol = []
        avisos += av_vol
    r = {"nombre": nombre, "medidas_mm": [round(float(x), 1) for x in medidas], "avisos": avisos,
         "semaforo": _nivel(avisos)}
    if imagen is not None and (zonas_pared or zonas_vol or sueltos):
        rojas = _caras_cerca(tri, [z for z in zonas_pared if z[1] < lim.pared_roja], lim.paso_corte / 2)
        amarillas = np.concatenate([_caras_cerca(tri, [z for z in zonas_pared if z[1] >= lim.pared_roja],
                                                 lim.paso_corte / 2), *[z["caras"] for z in zonas_vol]])
        try:
            _imagen(nombre, tri, rojas, amarillas.astype(np.int64), sueltos, imagen, abrir=bool(zonas_vol))
            r["imagen"] = imagen.name
        except Exception:  # noqa: BLE001 - la imagen es un extra
            log.exception("No se pudo dibujar la revision de %s", nombre)
    return r


# --- ZIP completo ----------------------------------------------------------------------------------------------

def que_revisar(nombres: list[str]) -> list[str]:
    """Los STL que se mandan a imprimir: si hay camas/ (piezas acomodadas por cama) solo esas; nunca montaje/."""
    stl = [n for n in nombres if n.lower().endswith(".stl") and not n.startswith("montaje/")]
    camas = [n for n in stl if n.startswith("camas/")]
    return camas or stl


def _archivo_imagen(nombre: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", nombre.rsplit(".", 1)[0]) + ".png"


def revisar_zip(ruta_zip: Path, camas: Optional[list[tuple]] = None, carpeta: Optional[Path] = None,
                lim: Limites = LIMITES) -> dict:
    """Revisa todas las piezas del ZIP. Con carpeta, deja ahi revision/<pieza>.png de las piezas con avisos."""
    camas = camas or [CAMA_DEFECTO]
    destino = carpeta / CARPETA if carpeta else None
    if destino and destino.exists():
        shutil.rmtree(destino)
    piezas = []
    with zipfile.ZipFile(ruta_zip) as z:
        for nombre in que_revisar(z.namelist()):
            tri = leer_stl(z.read(nombre))
            piezas.append(revisar_pieza(nombre, tri, camas, lim, destino / _archivo_imagen(nombre) if destino else None))
    return {"semaforo": _nivel([{"nivel": p["semaforo"]} for p in piezas]), "piezas": piezas,
            "camas": [c[0] for c in camas], "limites": asdict(lim)}


def intentar(ruta_zip: Path, camas: Optional[list[tuple]] = None, carpeta: Optional[Path] = None) -> dict:
    """Como revisar_zip, pero un fallo no detiene la generacion: el semaforo queda gris."""
    try:
        return revisar_zip(ruta_zip, camas, carpeta)
    except Exception as e:  # noqa: BLE001
        log.exception("No se pudo revisar %s", ruta_zip)
        return {"semaforo": "gris", "piezas": [], "error": f"No se pudo revisar: {e}"}
