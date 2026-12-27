"""Linea de producto: letreros LED tipo neon a partir de un texto."""
from dataclasses import fields
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field as PField
from sqlmodel import Field, Session, SQLModel, select

from ...nucleo.db import ARCHIVOS, engine, sesion
from ...nucleo.modelos import Fase, Partida
from ..base import DE_PIE, Colgador, Linea, Paso, PiezaVista, Uso
from . import colgador, generador, logo, peana
from .peana import REBAJE
from .generador import Perfil


class PerfilLed(SQLModel, table=True):
    """Medidas de construccion editables (cambian si cambia el proveedor de la tira)."""
    __tablename__ = "perfil_led"
    id: Optional[int] = Field(default=None, primary_key=True)
    nombre: str
    proveedor: str = ""
    ancho_tira: float = Field(default=10.0, gt=0)
    holgura_tira: float = Field(default=1.0, ge=0)
    alto_tunel: float = Field(default=13.0, gt=0)
    profundidad: float = Field(default=50.0, gt=0)
    base: float = Field(default=1.0, gt=0)
    fondo_canal: float = Field(default=30.0, gt=0)
    pared: float = Field(default=9.2, gt=0)
    escalon: float = Field(default=1.2, ge=0)
    tapa_pared: float = Field(default=0.9, gt=0)
    tapa_frente: float = Field(default=0.4, gt=0)
    tapa_holgura: float = Field(default=0.3, ge=0)
    holgura_union: float = Field(default=0.2, ge=0)
    pieza_max: float = Field(default=210.0, gt=20)
    colgador_diam: float = Field(default=9.0, gt=0)
    colgador_largo: float = Field(default=15.0, gt=0)
    cable_ancho: float = Field(default=10.0, gt=0)
    cable_largo: float = Field(default=8.0, gt=0)
    pinza_cable: float = Field(default=2.8, ge=0)
    pinza_alto: float = Field(default=6.0, gt=0)
    cola_largo: float = Field(default=5.0, ge=0)
    cola_cuello: float = Field(default=4.0, gt=0)
    cola_cabeza: float = Field(default=6.0, gt=0)
    cola_holgura: float = Field(default=0.15, ge=0)
    cola_alto: float = Field(default=25.0, gt=0)
    perf_agujero: float = Field(default=2.5, gt=0)
    perf_paso: float = Field(default=5.0, gt=0)
    perf_angulo: float = Field(default=45.0, ge=0, le=90)
    perf_pared: float = Field(default=1.6, gt=0)
    perf_frente: float = Field(default=1.6, gt=0)
    perf_tapa: float = Field(default=2.0, gt=0)
    perf_costados: float = Field(default=1.0, ge=0, le=1)
    retro_separacion: float = Field(default=20.0, gt=0)
    retro_poste: float = Field(default=10.0, gt=0)
    retro_perno: float = Field(default=4.0, gt=0)
    retro_cubierta: float = Field(default=1.2, gt=0)
    bola_diam: float = Field(default=10.0, gt=0)
    bola_holgura: float = Field(default=0.2, ge=0)
    bola_boca: float = Field(default=8.8, gt=0)
    bola_pared: float = Field(default=2.0, gt=0)
    bola_cuello: float = Field(default=6.0, gt=0)
    bola_base: float = Field(default=30.0, gt=0)
    peana_margen: float = Field(default=10.0, gt=0)
    peana_ranura: float = Field(default=8.0, gt=0)
    peana_pared: float = Field(default=2.4, gt=0)
    peana_hueco: float = Field(default=24.0, gt=0)
    peana_holgura: float = Field(default=0.3, ge=0)
    peana_interruptor: float = Field(default=12.0, gt=0)
    pila_wh: float = Field(default=22.0, gt=0)
    tira_w_m: float = Field(default=5.0, gt=0)

    def medidas(self) -> Perfil:
        return Perfil(**{f.name: getattr(self, f.name) for f in fields(Perfil)})


class PerfilLedDatos(SQLModel):
    """Lo que se puede mandar al crear o editar un perfil (todo opcional al editar)."""
    nombre: Optional[str] = None
    proveedor: Optional[str] = None
    ancho_tira: Optional[float] = PField(default=None, gt=0)
    holgura_tira: Optional[float] = PField(default=None, ge=0)
    alto_tunel: Optional[float] = PField(default=None, gt=0)
    profundidad: Optional[float] = PField(default=None, gt=0)
    base: Optional[float] = PField(default=None, gt=0)
    fondo_canal: Optional[float] = PField(default=None, gt=0)
    pared: Optional[float] = PField(default=None, gt=0)
    escalon: Optional[float] = PField(default=None, ge=0)
    tapa_pared: Optional[float] = PField(default=None, gt=0)
    tapa_frente: Optional[float] = PField(default=None, gt=0)
    tapa_holgura: Optional[float] = PField(default=None, ge=0)
    holgura_union: Optional[float] = PField(default=None, ge=0)
    pieza_max: Optional[float] = PField(default=None, gt=20)
    colgador_diam: Optional[float] = PField(default=None, gt=0)
    colgador_largo: Optional[float] = PField(default=None, gt=0)
    cable_ancho: Optional[float] = PField(default=None, gt=0)
    cable_largo: Optional[float] = PField(default=None, gt=0)
    pinza_cable: Optional[float] = PField(default=None, ge=0)
    pinza_alto: Optional[float] = PField(default=None, gt=0)
    cola_largo: Optional[float] = PField(default=None, ge=0)
    cola_cuello: Optional[float] = PField(default=None, gt=0)
    cola_cabeza: Optional[float] = PField(default=None, gt=0)
    cola_holgura: Optional[float] = PField(default=None, ge=0)
    cola_alto: Optional[float] = PField(default=None, gt=0)
    perf_agujero: Optional[float] = PField(default=None, gt=0)
    perf_paso: Optional[float] = PField(default=None, gt=0)
    perf_angulo: Optional[float] = PField(default=None, ge=0, le=90)
    perf_pared: Optional[float] = PField(default=None, gt=0)
    perf_frente: Optional[float] = PField(default=None, gt=0)
    perf_tapa: Optional[float] = PField(default=None, gt=0)
    perf_costados: Optional[float] = PField(default=None, ge=0, le=1)
    retro_separacion: Optional[float] = PField(default=None, gt=0)
    retro_poste: Optional[float] = PField(default=None, gt=0)
    retro_perno: Optional[float] = PField(default=None, gt=0)
    retro_cubierta: Optional[float] = PField(default=None, gt=0)
    bola_diam: Optional[float] = PField(default=None, gt=0)
    bola_holgura: Optional[float] = PField(default=None, ge=0)
    bola_boca: Optional[float] = PField(default=None, gt=0)
    bola_pared: Optional[float] = PField(default=None, gt=0)
    bola_cuello: Optional[float] = PField(default=None, gt=0)
    bola_base: Optional[float] = PField(default=None, gt=0)
    peana_margen: Optional[float] = PField(default=None, gt=0)
    peana_ranura: Optional[float] = PField(default=None, gt=0)
    peana_pared: Optional[float] = PField(default=None, gt=0)
    peana_hueco: Optional[float] = PField(default=None, gt=0)
    peana_holgura: Optional[float] = PField(default=None, ge=0)
    peana_interruptor: Optional[float] = PField(default=None, gt=0)
    pila_wh: Optional[float] = PField(default=None, gt=0)
    tira_w_m: Optional[float] = PField(default=None, gt=0)


TIRA_G_M = 25.0  # g por metro de tira LED con su cubierta de silicon (supuesto conservador)
CABLE_G = 30.0   # cable, conectores y fuente que cuelgan del letrero


class ConfigLetrero(BaseModel):
    texto: str = PField("SilVer", min_length=1, max_length=80)
    fuente: str = "Pacifico-Regular"
    altura: float = PField(120, gt=10, le=400)  # alto de las mayusculas, mm
    perfil_id: Optional[int] = None  # None = el primer perfil
    estilo: str = "relleno"  # relleno | neon | perforado | retro | doble
    logo: Optional[str] = None  # id de un logo SVG subido: si va, se usa en lugar del texto
    engrosar: float = PField(0, ge=0, le=6)  # mm por lado que se ensancha el logo (para que quepa la tira)
    base: str = "ninguna"  # ninguna | peana | pila (peana con pila recargable)

    def forma(self) -> str:
        return _forma(self.fuente, self.logo, self.engrosar)


def _forma(fuente: str, logo_id: Optional[str], engrosar: float = 0) -> str:
    if not logo_id:
        return fuente
    return f"logo:{logo_id}@{engrosar:g}" if engrosar else f"logo:{logo_id}"


def perfil_de(s: Session, perfil_id: Optional[int]) -> PerfilLed:
    p = s.get(PerfilLed, perfil_id) if perfil_id else s.exec(select(PerfilLed).order_by(PerfilLed.id)).first()
    if not p:
        p = PerfilLed(nombre="Tira 10 mm (base)")
        s.add(p)
        s.commit()
        s.refresh(p)
    return p


router = APIRouter(prefix="/api/lineas/letrero")


@router.get("/fuentes")
def lista_fuentes():
    return generador.fuentes()


@router.get("/fuentes/detalle")
def detalle_fuentes():
    return generador.fuentes_detalle()


@router.get("/estilos")
def lista_estilos():
    return [{"id": k, "nombre": v} for k, v in generador.ESTILOS.items()]


@router.get("/perfiles", response_model=list[PerfilLed])
def perfiles(s: Session = Depends(sesion)):
    perfil_de(s, None)  # garantiza que exista al menos uno
    return s.exec(select(PerfilLed).order_by(PerfilLed.id)).all()


@router.post("/perfiles", response_model=PerfilLed, status_code=201)
def crear_perfil(datos: PerfilLedDatos, s: Session = Depends(sesion)):
    valores = datos.model_dump(exclude_none=True)
    if not valores.get("nombre"):
        raise HTTPException(422, "El perfil necesita nombre")
    p = PerfilLed(**valores)
    s.add(p)
    s.commit()
    s.refresh(p)
    return p


@router.patch("/perfiles/{perfil_id}", response_model=PerfilLed)
def editar_perfil(perfil_id: int, datos: PerfilLedDatos, s: Session = Depends(sesion)):
    p = s.get(PerfilLed, perfil_id)
    if not p:
        raise HTTPException(404, "Perfil no encontrado")
    for k, v in datos.model_dump(exclude_none=True).items():
        setattr(p, k, v)
    s.add(p)
    s.commit()
    s.refresh(p)
    return p


@router.delete("/perfiles/{perfil_id}", status_code=204)
def borrar_perfil(perfil_id: int, s: Session = Depends(sesion)):
    p = s.get(PerfilLed, perfil_id)
    if not p:
        raise HTTPException(404, "Perfil no encontrado")
    if len(s.exec(select(PerfilLed)).all()) == 1:
        raise HTTPException(409, "Debe quedar al menos un perfil")
    s.delete(p)
    s.commit()


def _base_valida(base: str):
    if base not in peana.TIPOS:
        raise HTTPException(422, f"Base desconocida: {base}")


@router.get("/bases")
def lista_bases():
    return [{"id": k, "nombre": v} for k, v in peana.TIPOS.items()]


@router.get("/ensayo")
async def ensayo(texto: str = Query(..., min_length=1, max_length=80), fuente: str = "Pacifico-Regular",
                 altura: float = Query(120, gt=10, le=400), perfil_id: Optional[int] = None,
                 estilo: str = "relleno", logo: Optional[str] = None,
                 engrosar: float = Query(0, ge=0, le=6), base: str = "ninguna", s: Session = Depends(sesion)):
    """Vista previa rapida (solo 2D): sirve para probar texto, fuente y tamano antes de crear el pedido."""
    medidas = perfil_de(s, perfil_id).medidas()
    _base_valida(base)
    try:
        png = await run_in_threadpool(generador.ensayo_png, texto, _forma(fuente, logo, engrosar), altura, medidas,
                                     estilo, base)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return Response(png, media_type="image/png")


@router.get("/revision")
async def revision(texto: str = Query(..., min_length=1, max_length=80), fuente: str = "Pacifico-Regular",
                   altura: float = Query(120, gt=10, le=400), perfil_id: Optional[int] = None,
                   estilo: str = "relleno", logo: Optional[str] = None,
                 engrosar: float = Query(0, ge=0, le=6), base: str = "ninguna", s: Session = Depends(sesion)):
    """Medidas, piezas y avisos del diseno, para mostrarlos junto a la vista previa antes de generar."""
    medidas = perfil_de(s, perfil_id).medidas()
    _base_valida(base)
    try:
        return await run_in_threadpool(generador.revisar, texto, _forma(fuente, logo, engrosar), altura, medidas,
                                     estilo, base)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/logos", status_code=201)
async def subir_logo(archivo: UploadFile = File(...)):
    """Guarda el logo SVG del cliente; el id que devuelve va en la config del pedido (campo logo)."""
    datos = await archivo.read(logo.MAXIMO + 1)
    try:
        ident = await run_in_threadpool(logo.guardar, datos)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"id": ident, "nombre": archivo.filename or "logo.svg"}


@router.get("/logos/{ident}.svg")
def ver_logo(ident: str):
    try:
        return FileResponse(logo.ruta(ident), media_type="image/svg+xml")
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.get("/perfiles/{perfil_id}/prueba-union")
async def prueba_union(perfil_id: int, texto: str = Query("Pretty Cutters", min_length=1, max_length=80),
                       fuente: str = "Lobster-Regular", altura: float = Query(120, gt=10, le=400),
                       holguras: str = "0.15,0.2,0.3", corte: int = Query(1, ge=1),
                       s: Session = Depends(sesion)):
    """ZIP con solo la union entre dos piezas, un par por holgura, para calibrar la cola de milano."""
    p = s.get(PerfilLed, perfil_id)
    if not p:
        raise HTTPException(404, "Perfil no encontrado")
    try:
        lista = [float(h) for h in holguras.split(",") if h.strip()]
    except ValueError:
        raise HTTPException(422, "Las holguras van separadas por coma, por ejemplo 0.15,0.2,0.3")
    if not 1 <= len(lista) <= 5 or any(not 0 <= h <= 1 for h in lista):
        raise HTTPException(422, "Pon de 1 a 5 holguras, cada una entre 0 y 1 mm")
    try:
        datos = await run_in_threadpool(generador.prueba_union_zip, texto, fuente, altura, p.medidas(), lista, corte)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return Response(datos, media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="prueba-union.zip"'})


@router.get("/perfiles/{perfil_id}/colgador-bola")
async def colgador_bola(perfil_id: int, cantidad: int = Query(2, ge=1, le=12), s: Session = Depends(sesion)):
    """ZIP con la bola (pared) y el soquete (letrero) del colgador, con las medidas del perfil."""
    p = s.get(PerfilLed, perfil_id)
    if not p:
        raise HTTPException(404, "Perfil no encontrado")
    datos = await run_in_threadpool(colgador.zip_bytes, p.medidas(), cantidad)
    return Response(datos, media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="colgador-bola.zip"'})


def _partida_letrero(s: Session, partida_id: int) -> Partida:
    p = s.get(Partida, partida_id)
    if not p or p.linea != "letrero" or not p.generado:
        raise HTTPException(404, "Partida de letrero no generado")
    return p


@router.get("/partidas/{partida_id}/camas.png")
def imagen_camas(partida_id: int, s: Session = Depends(sesion)):
    """Las piezas acomodadas en la cama, una imagen por letrero generado."""
    ruta = ARCHIVOS / _partida_letrero(s, partida_id).carpeta / "camas.png"
    if not ruta.is_file():
        raise HTTPException(404, "Vuelve a generar el letrero para ver las camas")
    return FileResponse(ruta)


@router.get("/partidas/{partida_id}/piezas")
def lista_piezas(partida_id: int, s: Session = Depends(sesion)):
    """Las piezas como quedan armadas (carpeta montaje del ZIP), para la vista 3D."""
    import zipfile
    ruta = ARCHIVOS / _partida_letrero(s, partida_id).carpeta / "letrero.zip"
    with zipfile.ZipFile(ruta) as z:
        armadas = [n[len("montaje/"):] for n in z.namelist() if n.startswith("montaje/") and n.endswith(".stl")]
        # letreros generados antes de la carpeta montaje: las piezas sueltas
        return armadas or [n for n in z.namelist() if n.endswith(".stl") and "/" not in n]


@router.get("/partidas/{partida_id}/piezas/{nombre}")
def pieza_stl(partida_id: int, nombre: str, s: Session = Depends(sesion)):
    import zipfile
    ruta = ARCHIVOS / _partida_letrero(s, partida_id).carpeta / "letrero.zip"
    with zipfile.ZipFile(ruta) as z:
        if "/" in nombre or not nombre.endswith(".stl"):
            raise HTTPException(404, "Pieza no encontrada")
        for n in (f"montaje/{nombre}", nombre):
            if n in z.namelist():
                return Response(z.read(n), media_type="model/stl")
        raise HTTPException(404, "Pieza no encontrada")


class Letrero(Linea):
    id = "letrero"
    nombre = "Letreros LED"
    Config = ConfigLetrero
    productos = [
        {"id": "letrero-chico", "nombre": "Letrero LED chico (hasta 60 cm)", "precio": 1200,
         "config": {"altura": 90}},
        {"id": "letrero-mediano", "nombre": "Letrero LED mediano (hasta 1 m)", "precio": 1900,
         "config": {"altura": 120}},
    ]
    estaciones = ("impresion", "postproceso", "electrico", "calidad", "empaque")  # ruta en el taller (app/produccion)
    flujo = [
        Paso("nuevo", "Nuevo", Fase.nuevo),
        Paso("diseno_enviado", "Diseño enviado", Fase.diseno),
        Paso("aprobado", "Aprobado", Fase.aprobado),
        Paso("imprimiendo", "Imprimiendo", Fase.produccion),
        Paso("armando", "Armando y cableando", Fase.produccion),
        Paso("listo", "Listo para entregar", Fase.listo),
        Paso("entregado", "Entregado", Fase.entregado),
        Paso("cancelado", "Cancelado", Fase.cancelado),
    ]
    archivo = None
    descarga = "letrero.zip"
    router = router

    @staticmethod
    def _validar(c):
        if c["fuente"] not in generador.fuentes():
            raise HTTPException(422, f"Fuente desconocida: {c['fuente']}")
        if c.get("estilo", "relleno") not in generador.ESTILOS:
            raise HTTPException(422, f"Estilo desconocido: {c['estilo']}")
        if c.get("base", "ninguna") not in peana.TIPOS:
            raise HTTPException(422, f"Base desconocida: {c['base']}")
        if c.get("logo"):
            try:
                logo.ruta(c["logo"])
            except ValueError as e:
                raise HTTPException(422, str(e))
        return c

    def config_inicial(self, producto, extra):
        return self._validar(super().config_inicial(producto, extra))

    def actualizar_config(self, actual, cambios):
        return self._validar(super().actualizar_config(actual, cambios))

    def piezas_vista(self, partida: Partida, carpeta: Path, nombres: list[str]) -> list[PiezaVista]:
        # el montaje esta acostado, con la cara hacia +Z: el cliente lo ve de pie
        return [PiezaVista(p.nombre, DE_PIE) for p in super().piezas_vista(partida, carpeta, nombres)]

    def uso(self, partida: Partida, resumen: dict) -> Uso:
        """De pie en su peana, o colgado de 2 tornillos por los ojos de cerradura."""
        c = ConfigLetrero(**partida.config)
        with Session(engine) as s:
            p = perfil_de(s, c.perfil_id).medidas()
        tira = float(resumen.get("tira_m") or 0)
        peso = float(resumen.get("gramos") or 0) + TIRA_G_M * tira + CABLE_G
        supuestos = [f"Peso: piezas + tira LED ({TIRA_G_M:g} g/m) + {CABLE_G:g} g de cable y conectores"]
        if c.base in ("peana", "pila"):
            return Uso("mesa", peso, supuestos=tuple(supuestos))
        cabeza = p.colgador_diam - 1
        if c.base == "caja":
            ojo = Colgador("Ojos de la caja de la pila", 2, REBAJE, 5.0, 8.5)
        elif c.estilo in ("retro", "doble"):
            return Uso("pared", peso, supuestos=tuple(supuestos + [
                "Este estilo se fija con pernos o cinta en sus postes: no se revisa el colgado"]))
        else:
            grosor = p.perf_tapa if c.estilo == "perforado" else p.base
            ojo = Colgador("Ojos de cerradura", 2, grosor, p.colgador_diam / 2, cabeza)
        supuestos.append(f"Cuelga de 2 tornillos con cabeza de {ojo.cabeza:g} mm")
        return Uso("pared", peso, (ojo,), tuple(supuestos))

    def generar(self, pedido: Partida, carpeta: Path) -> dict:
        c = ConfigLetrero(**pedido.config)
        with Session(engine) as s:
            perfil = perfil_de(s, c.perfil_id)
            nombre = perfil.nombre
            medidas = perfil.medidas()
        try:
            r = generador.generar(c.texto, c.forma(), c.altura, medidas, carpeta, c.estilo, c.base)
        except ValueError as e:
            raise HTTPException(422, str(e))
        return {**r, "perfil_nombre": nombre}

