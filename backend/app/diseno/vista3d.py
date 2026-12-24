"""Vista previa 3D para el cliente: una copia ligera del modelo y cuatro fotos de angulos.

Nunca se publica el STL de produccion. Del ZIP se toman las piezas que la linea indica (ya armadas),
se simplifican por agrupamiento de vertices hasta unas decenas de miles de triangulos y se guardan
cuantizadas en un formato propio (``modelo.bin.gz``) que solo sabe leer la pagina de aprobacion.
Las fotos de angulos se dibujan aqui mismo (proyeccion ortogonal, sombreado de Lambert), sin OpenGL.

Convencion de ejes: Z hacia arriba y el frente de la pieza mirando hacia -Y.

Formato ``modelo.bin`` (little endian):
  cabecera  b"SV3D", u16 version=1, u16 grupos, f32 minimo[3], f32 tamano[3]
  por grupo u8 r, g, b, 0, u32 vertices, u32 triangulos,
            u16 xyz[vertices*3] (0..65535 sobre la caja), relleno a 4 bytes, u32 indices[triangulos*3]
"""
from __future__ import annotations

import gzip
import io
import logging
import re
import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw

from ..lineas.base import PiezaVista

log = logging.getLogger(__name__)

MODELO = "modelo.bin.gz"
ANGULOS = (("frente", 0, 0), ("tres_cuartos", -35, 22), ("lado", 60, 10), ("arriba", 0, 70))  # nombre, azimut, elevacion
TRIANGULOS_MAX = 100_000
FONDO = (245, 240, 236)
TAM_FOTO = (800, 600)

STL_BIN = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])


@dataclass
class Pieza:
    nombre: str
    tri: np.ndarray          # (T, 3, 3) float32, sopa de triangulos ya armada
    color: tuple[int, int, int]


def leer_stl(datos: bytes) -> np.ndarray:
    """Triangulos (T, 3, 3) de un STL binario o ASCII."""
    if len(datos) >= 84:
        n = struct.unpack_from("<I", datos, 80)[0]
        if 84 + 50 * n == len(datos):
            return np.frombuffer(datos, STL_BIN, count=n, offset=84)["v"].astype(np.float32)
    nums = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", datos)
    if not nums:
        raise ValueError("STL vacio o ilegible")
    return np.array(nums, dtype=np.float32).reshape(-1, 3, 3)


def color_de(nombre: str) -> tuple[int, int, int]:
    """Color aproximado por el nombre de la pieza (p. ej. cara1_blanco, base_negro, pieza01_cubierta)."""
    n = nombre.lower()
    if "negro" in n:
        return (52, 52, 58)
    if any(k in n for k in ("blanco", "cubierta", "cara", "panel", "petg", "pla")):
        return (238, 232, 218)
    if "color" in n or "carcasa" in n:
        return (196, 120, 92)
    return (170, 174, 182)


def transformar(tri: np.ndarray, matriz: Optional[np.ndarray]) -> np.ndarray:
    if matriz is None:
        return tri
    m = np.asarray(matriz, dtype=np.float64)
    return (tri.astype(np.float64) @ m[:3, :3].T + m[:3, 3]).astype(np.float32)


def piezas_del_zip(ruta_zip: Path, seleccion: list[PiezaVista]) -> list[Pieza]:
    piezas = []
    with zipfile.ZipFile(ruta_zip) as z:
        for pv in seleccion:
            tri = leer_stl(z.read(pv.nombre))
            color = pv.color or color_de(pv.nombre)
            partes = [(tri, color)]
            if pv.arriba:
                z_cambio, color_arriba = pv.arriba
                sobre = tri[:, :, 2].mean(1) > z_cambio + 1e-4
                partes = [(tri[~sobre], color), (tri[sobre], color_arriba)]
            for t, c in partes:
                if len(t):
                    piezas.append(Pieza(pv.nombre, transformar(t, pv.matriz), c))
    return piezas


def _agrupar(tri: np.ndarray, lado: float, origen: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Agrupamiento de vertices en una rejilla de `lado` mm: devuelve vertices promedio e indices."""
    v = tri.reshape(-1, 3).astype(np.float64)
    q = np.floor((v - origen) / lado).astype(np.int64)
    q -= q.min(0)
    dims = q.max(0) + 1
    clave = (q[:, 0] * dims[1] + q[:, 1]) * dims[2] + q[:, 2]
    unicos, inv = np.unique(clave, return_inverse=True)
    cuenta = np.bincount(inv).astype(np.float64)
    vert = np.stack([np.bincount(inv, v[:, k]) / cuenta for k in range(3)], 1)
    f = inv.reshape(-1, 3)
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
    # triangulos repetidos (mismos tres vertices, en cualquier orden) se quedan una vez
    _, primero = np.unique(np.sort(f, 1), axis=0, return_index=True)
    f = f[np.sort(primero)]
    usados, f = np.unique(f, return_inverse=True)
    return vert[usados].astype(np.float32), f.reshape(-1, 3).astype(np.uint32)


def simplificar(piezas: list[Pieza], maximo: int = TRIANGULOS_MAX) -> list[tuple[Pieza, np.ndarray, np.ndarray]]:
    """Reduce todas las piezas con una misma rejilla hasta que el total quepa en `maximo` triangulos."""
    total = sum(len(p.tri) for p in piezas)
    if total <= maximo:
        lado = 1e-4  # solo une vertices repetidos
    else:
        area = sum(float(np.linalg.norm(np.cross(p.tri[:, 1] - p.tri[:, 0], p.tri[:, 2] - p.tri[:, 0]), axis=1).sum()) / 2
                   for p in piezas)
        lado = max(np.sqrt(2.2 * area / maximo), 1e-3)
    origen = np.min([p.tri.reshape(-1, 3).min(0) for p in piezas], 0).astype(np.float64)
    for _ in range(12):
        res = [(p, *_agrupar(p.tri, lado, origen)) for p in piezas]
        if sum(len(f) for _, _, f in res) <= maximo:
            return res
        lado *= 1.25
    return res


def codificar(res: list[tuple[Pieza, np.ndarray, np.ndarray]]) -> bytes:
    todos = np.concatenate([v for _, v, _ in res])
    mn = todos.min(0)
    tam = np.maximum(todos.max(0) - mn, 1e-6)
    out = io.BytesIO()
    out.write(b"SV3D" + struct.pack("<HH", 1, len(res)) + struct.pack("<3f", *mn) + struct.pack("<3f", *tam))
    for p, v, f in res:
        out.write(struct.pack("<BBBBII", *p.color, 0, len(v), len(f)))
        q = np.round((v - mn) / tam * 65535).clip(0, 65535).astype("<u2")
        out.write(q.tobytes())
        if q.nbytes % 4:
            out.write(b"\0" * (4 - q.nbytes % 4))
        out.write(f.astype("<u4").tobytes())
    return out.getvalue()


def decodificar(datos: bytes) -> list[tuple[tuple[int, int, int], np.ndarray, np.ndarray]]:
    """Inverso de codificar (para pruebas y para dibujar los angulos)."""
    if datos[:4] != b"SV3D":
        raise ValueError("formato desconocido")
    _, n = struct.unpack_from("<HH", datos, 4)
    mn = np.array(struct.unpack_from("<3f", datos, 8), np.float32)
    tam = np.array(struct.unpack_from("<3f", datos, 20), np.float32)
    pos, grupos = 32, []
    for _ in range(n):
        r, g, b, _, nv, nf = struct.unpack_from("<BBBBII", datos, pos)
        pos += 12
        q = np.frombuffer(datos, "<u2", nv * 3, pos).reshape(-1, 3)
        pos += q.nbytes + (-q.nbytes) % 4
        f = np.frombuffer(datos, "<u4", nf * 3, pos).reshape(-1, 3)
        pos += f.nbytes
        grupos.append(((r, g, b), mn + q.astype(np.float32) / 65535 * tam, f))
    return grupos


def foto(grupos, azimut: float, elevacion: float, tam: tuple[int, int] = TAM_FOTO, super_muestreo: int = 2) -> Image.Image:
    """Dibuja el modelo desde un angulo (grados; azimut 0 = de frente, desde -Y) con el algoritmo del pintor."""
    a, e = np.radians(azimut), np.radians(elevacion)
    d = np.array([np.cos(e) * np.sin(a), -np.cos(e) * np.cos(a), np.sin(e)])  # hacia la camara
    derecha = np.cross(-d, [0.0, 0.0, 1.0])
    derecha /= np.linalg.norm(derecha)
    arriba = np.cross(derecha, -d)
    luz = 0.75 * d + 0.45 * arriba - 0.3 * derecha  # desde la camara, un poco arriba a la izquierda
    luz /= np.linalg.norm(luz)

    W, H = tam[0] * super_muestreo, tam[1] * super_muestreo
    proy, colores = [], []
    for color, v, f in grupos:
        tri = v[f].astype(np.float64)
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        vis = n @ d > 0
        tri, n = tri[vis], n[vis]
        k = 0.32 + 0.68 * np.clip(n @ luz, 0, 1)
        proy.append(np.stack([tri @ derecha, tri @ arriba, tri @ d], -1))  # x, y en pantalla y profundidad
        colores.append(np.clip(np.array(color) * k[:, None], 0, 255).astype(np.uint8))
    proy, colores = np.concatenate(proy), np.concatenate(colores)
    img = Image.new("RGB", (W, H), FONDO)
    if not len(proy):
        return img.resize(tam)
    mn, mx = proy[..., :2].reshape(-1, 2).min(0), proy[..., :2].reshape(-1, 2).max(0)
    esc = 0.86 * min(W / max(mx[0] - mn[0], 1e-6), H / max(mx[1] - mn[1], 1e-6))
    centro = (mn + mx) / 2
    px = proy.copy()
    px[..., 0] = (proy[..., 0] - centro[0]) * esc + W / 2
    px[..., 1] = H / 2 - (proy[..., 1] - centro[1]) * esc
    px, colores = _partir(px, colores, 20.0 * super_muestreo)
    dib = ImageDraw.Draw(img)
    for i in np.argsort(px[..., 2].mean(1)):
        c = tuple(int(x) for x in colores[i])
        dib.polygon([(p[0], p[1]) for p in px[i]], fill=c, outline=c)
    return img.resize(tam, Image.LANCZOS)


def _partir(px: np.ndarray, colores: np.ndarray, lado_max: float) -> tuple[np.ndarray, np.ndarray]:
    """Parte por su lado mas largo los triangulos grandes en pantalla: con triangulos chicos el pintor casi no se
    equivoca al ordenar por profundidad."""
    listos_p, listos_c = [], []
    for _ in range(24):
        lados = np.linalg.norm(px[:, [1, 2, 0], :2] - px[:, :, :2], axis=2)  # ab, bc, ca
        grande = lados.max(1) > lado_max
        listos_p.append(px[~grande])
        listos_c.append(colores[~grande])
        px, colores, lados = px[grande], colores[grande], lados[grande]
        if not len(px):
            break
        k = lados.argmax(1)  # rota para que el lado mas largo sea a-b
        idx = (np.arange(3)[None, :] + k[:, None]) % 3
        px = np.take_along_axis(px, idx[:, :, None], 1)
        a, b, c = px[:, 0], px[:, 1], px[:, 2]
        m = (a + b) / 2
        px = np.concatenate([np.stack((a, m, c), 1), np.stack((m, b, c), 1)])
        colores = np.tile(colores, (2, 1))
    listos_p.append(px)
    listos_c.append(colores)
    return np.concatenate(listos_p), np.concatenate(listos_c)


def generar(ruta_zip: Path, seleccion: list[PiezaVista], destino: Path) -> bool:
    """Escribe modelo.bin.gz y angulo1..4.png en `destino`. Devuelve False si no hubo piezas."""
    piezas = piezas_del_zip(ruta_zip, seleccion)
    if not piezas:
        return False
    datos = codificar(simplificar(piezas))
    (destino / MODELO).write_bytes(gzip.compress(datos, 6))
    grupos = decodificar(datos)
    for i, (_, az, el) in enumerate(ANGULOS, 1):
        foto(grupos, az, el).save(destino / f"angulo{i}.png")
    return True


def intentar(ruta_zip: Path, seleccion, destino: Path) -> bool:
    """Como generar(), pero un fallo solo se anota: mandar la version al cliente no depende de esto."""
    try:
        return generar(ruta_zip, seleccion, destino)
    except Exception:  # noqa: BLE001 - la vista 3D es un extra
        log.exception("No se pudo preparar la vista 3D de %s", ruta_zip)
        for f in [destino / MODELO, *(destino / f"angulo{i}.png" for i in range(1, len(ANGULOS) + 1))]:
            f.unlink(missing_ok=True)
        return False


def angulos_de(carpeta: Path) -> list[str]:
    """Nombres de los angulos disponibles en la carpeta de una version (vacio en versiones antiguas)."""
    return [n for i, (n, _, _) in enumerate(ANGULOS, 1) if (carpeta / f"angulo{i}.png").is_file()]
