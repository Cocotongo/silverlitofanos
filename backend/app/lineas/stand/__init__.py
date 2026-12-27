"""Linea de producto: stands inteligentes con NFC (exhibidor de escritorio para negocios).

Placa con logo, nombre, redes sociales y QR + tarjeta bancaria + base con hueco para la etiqueta NFC.
El logo del cliente (JPG/PNG) es opcional: sin logo se ponen sus iniciales.
"""
import re
import zipfile
from enum import Enum
from pathlib import Path
from typing import Optional

import numpy as np
from fastapi import HTTPException
from PIL import Image
from pydantic import BaseModel, Field, field_validator

from ...nucleo.modelos import Fase, Partida
from ..base import DE_PIE, Archivo, Linea, Paso, PiezaVista, Uso
from . import generador as g


class Formato(str, Enum):
    cuadrado = "cuadrado"
    vertical = "vertical"
    horizontal = "horizontal"


class TipoRed(str, Enum):
    facebook = "facebook"
    instagram = "instagram"
    whatsapp = "whatsapp"
    tiktok = "tiktok"
    web = "web"
    nice = "nice"


class Red(BaseModel):
    tipo: TipoRed
    enlace: str = Field(min_length=1, max_length=300)


class Color(BaseModel):
    nombre: str = Field(min_length=1, max_length=30)  # el que va en las instrucciones (p. ej. "rosa")
    hex: str = "#f4a6c8"                              # el de la vista previa

    @field_validator("hex")
    @classmethod
    def _hex(cls, v: str) -> str:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("color en formato #rrggbb")
        return v.lower()

    def rgb(self) -> tuple[int, int, int]:
        return tuple(int(self.hex[i:i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


class ConfigStand(BaseModel):
    formato: Formato = Formato.cuadrado
    nombre: str = Field("MI NEGOCIO", max_length=40)
    subtitulo: str = Field("", max_length=40)
    logo_texto: str = Field("", max_length=6)  # sin logo: estas letras (por defecto las iniciales)
    logo_sobresale: bool = True   # logo como pieza aparte que asoma por arriba de la placa
    logo_medallon: bool = False   # logo relleno (circulo/escudo) con los detalles claros encima
    logo_tamano: float = Field(0, ge=0, le=80)  # alto del logo en mm (0 = automatico: 34, o 62 si es medallon)
    banco: str = Field("BBVA", max_length=20)
    tarjeta: str = Field("4152 3140 0000 0000", max_length=24)
    tarjeta_etiqueta: str = Field("Tarjeta", max_length=16)
    tarjeta2: str = Field("", max_length=24)            # segunda cuenta opcional (p. ej. CLABE)
    tarjeta2_etiqueta: str = Field("CLABE", max_length=16)
    titular: str = Field("", max_length=40)
    redes: list[Red] = Field(default_factory=lambda: [
        Red(tipo=TipoRed.facebook, enlace="https://facebook.com/"),
        Red(tipo=TipoRed.instagram, enlace="https://instagram.com/"),
        Red(tipo=TipoRed.whatsapp, enlace="https://wa.me/52")], max_length=4)
    qr: float = Field(24, ge=18, le=34)  # lado del sticker QR (mm)
    nfc: bool = True
    nfc_enlace: str = Field("", max_length=300)  # lo que se graba en la etiqueta (vacio = la primera red)
    leyenda_base: str = Field("ACERCA TU TELÉFONO", max_length=30)
    color_placa: Color = Color(nombre="blanco", hex="#f4f1ec")
    color_relieve: Color = Color(nombre="negro", hex="#191919")
    color_texto: Color = Color(nombre="rosa", hex="#fac8dc")


def alto_logo(c: ConfigStand) -> float:
    return c.logo_tamano or (62 if c.logo_medallon else 34)


def banner(c: ConfigStand, logo: Optional[str]) -> g.Banner:
    b = g.Banner(nombre=c.nombre, subtitulo=c.subtitulo, logo_png=logo, logo_texto=c.logo_texto,
                 banco=c.banco, tarjeta=c.tarjeta,
                 tarjeta_etiqueta=c.tarjeta_etiqueta, tarjeta2=c.tarjeta2, tarjeta2_etiqueta=c.tarjeta2_etiqueta, titular=c.titular or c.nombre,
                 redes=[g.Red(r.tipo.value, r.enlace) for r in c.redes], leyenda_base=c.leyenda_base if c.nfc else "",
                 nfc=c.nfc, formato=c.formato.value, logo_sobresale=c.logo_sobresale,
                 logo_medallon=c.logo_medallon, qr=c.qr,
                 logo_alto=alto_logo(c), logo_asoma=max(13, round(alto_logo(c) * 0.27, 1)),
                 color_placa=c.color_placa.rgb(), color_relieve=c.color_relieve.rgb(),
                 color_texto=c.color_texto.rgb(), nombre_placa=c.color_placa.nombre,
                 nombre_relieve=c.color_relieve.nombre, nombre_texto=c.color_texto.nombre)
    return g.aplicar_formato(b)


def previa_compuesta(frente: Path, piezas: Path, destino: Path) -> None:
    """Vista de frente y piezas 3D lado a lado, en una sola imagen (la que ve el cliente)."""
    a, b = Image.open(frente), Image.open(piezas)
    alto = max(a.height, b.height)
    a = a.resize((round(a.width * alto / a.height), alto))
    b = b.resize((round(b.width * alto / b.height), alto))
    out = Image.new("RGB", (a.width + b.width, alto), (245, 240, 236))
    out.paste(a, (0, 0))
    out.paste(b, (a.width, 0))
    out.save(destino)


# nombre de archivo, color de la pieza (para saber de que filamento arrancar)
COLOR_PIEZA = {"placa": "color_placa", "tarjeta_bancaria": "color_relieve", "base": "color_relieve",
               "logo": "color_relieve"}


class Stand(Linea):
    id = "stand"
    nombre = "Stands inteligentes con NFC"
    Config = ConfigStand
    productos = [
        {"id": "stand-cuadrado", "nombre": "Stand NFC cuadrado 15×15 cm", "precio": 450,
         "config": {"formato": "cuadrado"}},
        {"id": "stand-vertical", "nombre": "Stand NFC vertical 12×18 cm", "precio": 450,
         "config": {"formato": "vertical"}},
        {"id": "stand-horizontal", "nombre": "Stand NFC horizontal 19.5×13 cm", "precio": 520,
         "config": {"formato": "horizontal"}},
    ]
    flujo = [
        Paso("nuevo", "Nuevo", Fase.nuevo),
        Paso("diseno_enviado", "Diseño enviado", Fase.diseno),
        Paso("aprobado", "Aprobado", Fase.aprobado),
        Paso("imprimiendo", "Imprimiendo", Fase.produccion),
        Paso("armando", "Armando (QR, NFC, pegado)", Fase.produccion),
        Paso("listo", "Listo para entregar", Fase.listo),
        Paso("entregado", "Entregado", Fase.entregado),
        Paso("cancelado", "Cancelado", Fase.cancelado),
    ]
    archivo = Archivo("Logo del negocio (JPG o PNG, opcional)", "image/png,image/jpeg", requerido=False)
    descarga = "stand.zip"

    def acepta_archivo(self, nombre: str, tipo: str) -> bool:
        return tipo in ("image/png", "image/jpeg") or nombre.lower().endswith((".png", ".jpg", ".jpeg"))

    def piezas_vista(self, partida: Partida, carpeta: Path, nombres: list[str]) -> list[PiezaVista]:
        """El stand armado: la placa de pie en la ranura de la base, con la tarjeta y el logo pegados."""
        c = ConfigStand(**partida.config)
        logo = carpeta / partida.archivos[0] if partida.archivos else None
        b = banner(c, str(logo) if logo and logo.is_file() else None)
        zx, zy = g.disenar(b)["zona_tarjeta"].bounds[:2]
        placa, relieve, texto = c.color_placa.rgb(), c.color_relieve.rgb(), c.color_texto.rgb()
        _, _, _, _, _, y_ranura = g.base_2d(b)
        # placa acostada (cara en +Z) -> de pie con la cara hacia -Y, centrada en la ranura y metida en ella
        de_pie = np.eye(4)
        de_pie[:3, 3] = ((b.base_largo - b.ancho) / 2, y_ranura + b.grosor, b.base_alto - b.ranura_prof)
        de_pie = de_pie @ DE_PIE

        def pegada(dx, dy, dz):
            m = np.eye(4)
            m[:3, 3] = (dx, dy, dz)
            return de_pie @ m
        out = []
        for n in nombres:
            stem = n.rsplit("/", 1)[-1]
            if not stem.lower().endswith(".stl") or "/" in n:
                continue
            if "_placa_" in stem:
                out.append(PiezaVista(n, de_pie, placa, (b.grosor, relieve)))
            elif "_tarjeta_bancaria_" in stem:
                out.append(PiezaVista(n, pegada(zx, zy, b.grosor - 0.4), relieve, (b.tarjeta_grosor, texto)))
            elif "_logo_" in stem:
                out.append(PiezaVista(n, pegada(0, 0, b.grosor - 0.4), relieve, (b.logo_grosor, texto)))
            elif "_base_" in stem:
                out.append(PiezaVista(n, None, relieve, (b.base_alto, texto)))
        return out

    def uso(self, partida: Partida, resumen: dict) -> Uso:
        return Uso("mesa", float(resumen.get("gramos") or 0) or None)

    def generar(self, pedido: Partida, carpeta: Path) -> dict:
        c = ConfigStand(**pedido.config)
        logo = str(carpeta / pedido.archivos[0]) if pedido.archivos else None
        b = banner(c, logo)
        try:
            d, piezas, cambios = g.construir(b)
        except ValueError as e:  # no cabe: demasiadas redes, QR grande, etc.
            raise HTTPException(422, str(e))
        g.previa(b, d, carpeta / "frente.png")
        g.vista_3d(piezas, b, carpeta / "piezas_3d.png")
        previa_compuesta(carpeta / "frente.png", carpeta / "piezas_3d.png", carpeta / "previa.png")
        qr_pdf = carpeta / "qr_para_imprimir.pdf"
        if c.redes:
            g.qr_pdf(b, qr_pdf)
        resumen_piezas, total = {}, 0.0
        with zipfile.ZipFile(carpeta / self.descarga, "w", zipfile.ZIP_DEFLATED) as z:
            for nom, m in piezas.items():
                if m.status().name != "NoError":
                    raise HTTPException(500, f"La pieza {nom} salió dañada")
                color = getattr(c, COLOR_PIEZA[nom]).nombre.replace(" ", "-")
                z.writestr(f"pedido{pedido.id}_{nom}_{color}.stl", g.stl(m))
                bb = m.bounding_box()
                gr = g.gramos(m)
                total += gr
                resumen_piezas[nom] = {"medidas_mm": [round(bb[3] - bb[0], 1), round(bb[4] - bb[1], 1),
                                                      round(bb[5] - bb[2], 1)],
                                       "gramos": round(gr, 1), "pasos": cambios[nom]}
            if c.redes:
                z.write(qr_pdf, "qr_para_imprimir.pdf")
            z.write(carpeta / "frente.png", "vista_frente.png")
            z.writestr("LEEME.txt", leeme(c, resumen_piezas))
        finos = d["finos"]
        avisos = []
        if not finos.is_empty and finos.area > 1:
            avisos.append("El logo tiene trazos de menos de 0.8 mm (en rojo en la vista previa): "
                          "engrósalos o usa sticker con resina")
        return {"medidas": f"{b.ancho:g}×{b.alto:g} mm", "gramos": round(total), "piezas": len(piezas),
                "avisos": avisos, "detalle": resumen_piezas}


def leeme(c: ConfigStand, piezas: dict) -> str:
    renglones = [f"Stand {c.formato.value} — {c.nombre}", ""]
    for nom, p in piezas.items():
        x, y, z = p["medidas_mm"]
        renglones.append(f"{nom} ({x:g}×{y:g}×{z:g} mm, ≈ {p['gramos']:g} g)")
        renglones += [f"  - {paso}" for paso in p["pasos"]]
    renglones += ["", "Todas las piezas se imprimen acostadas, con la cara visible hacia arriba, capa 0.2 mm."]
    if c.redes:
        renglones += ["", f"QR: imprime qr_para_imprimir.pdf al 100 % en papel adhesivo, recorta cada cuadro "
                          f"({c.qr:g} mm), pégalo en su marco y cúbrelo con resina epóxica.",
                      *(f"  {r.tipo.value}: {r.enlace}" for r in c.redes)]
    if c.nfc:
        enlace = c.nfc_enlace or (c.redes[0].enlace if c.redes else "")
        renglones += ["", "NFC: etiqueta NTAG213 redonda de 25 mm en el hueco de abajo de la base, tapada con fieltro.",
                      f"  Grábala (app NFC Tools > Escribir > URL) con: {enlace or '(falta el enlace)'}"]
    return "\n".join(renglones) + "\n"

