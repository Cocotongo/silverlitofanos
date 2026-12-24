# SilVer · ERP de taller

Controla el negocio de punta a punta: cotización → orden de venta → producción → entrega, y genera los archivos de impresión (STL) de cada producto.

- **frontend/**: Angular 21 (órdenes, cotizaciones, cobros, detalle de cada producto con vista previa, descarga de STL y WhatsApp).
- **backend/**: Python + FastAPI + SQLModel. PostgreSQL en el servidor (docker-compose) y SQLite en tu PC si no defines `SILVER_DB_URL`. Archivos en `datos/`.

## Acceso (`backend/app/acceso/`)
- SilVer pide usuario y contraseña en cuanto existe la primera cuenta. Mientras no haya ninguna sigue abierto como antes, así que un despliegue no los deja fuera.
- La sesión dura 30 días en cada dispositivo y se renueva sola con el uso (la tablet del taller no vuelve a pedir contraseña si se usa seguido). **Salir** está arriba a la derecha.
- La liga de aprobación del cliente no pide sesión.
- Las cuentas se manejan desde la terminal del servidor, en la carpeta del proyecto:
  ```
  docker compose exec backend python -m app.acceso crear ruben --nombre "Rubén"
  docker compose exec backend python -m app.acceso clave ruben     # cambiar contraseña (cierra sus sesiones)
  docker compose exec backend python -m app.acceso cerrar ruben    # cerrar sus sesiones (p. ej. tablet perdida)
  docker compose exec backend python -m app.acceso quitar ruben    # desactivar la cuenta
  docker compose exec backend python -m app.acceso lista
  ```
- Contraseñas con scrypt; la sesión va en una cookie HttpOnly y en la base solo se guarda su hash. Tras 5 intentos fallidos desde un mismo equipo, el login espera 5 minutos.

## Órdenes, partidas y cobros (`backend/app/ventas/`)
- **Cliente**: se elige uno existente (búsqueda por nombre, negocio o teléfono) o se captura al crear la cotización.
- **Orden**: empieza como **cotización** (folio `COT-0012`) y al aceptarla pasa a **orden de venta** (`OV-0012`, mismo número). Lleva fecha compromiso, vigencia y notas.
- **Partidas**: cada producto de la orden (cualquier línea), con cantidad y precio unitario. Cada partida tiene sus archivos, su configuración y su paso de producción.
- **Pagos**: anticipos y liquidaciones; el saldo se calcula solo.
- **Candados** (`ventas/dominio.py`): una partida no entra a producción si la orden sigue como cotización o si no se ha pagado el anticipo mínimo (50 %, `SILVER_ANTICIPO_MINIMO`); una orden no se entrega con productos pendientes o con saldo. El backend responde 409 con el motivo y la pantalla lo muestra.

## Aprobación de diseño (`backend/app/diseno/`)
- En el producto, **Enviar al cliente como vN** congela lo generado (vista previa + archivo de producción) en `versiones/vN/` dentro de la carpeta del producto.
- La liga `/aprobar/<token>` es pública (sin menú, para celular): el cliente ve su diseño y pulsa **Apruebo** o **Quiero cambios** con un comentario. Solo ve su nombre, el producto y el folio; ni precios ni teléfono.
- Arriba de los botones hay pestañas **Diseño | 3D | Ángulos**. En 3D el cliente gira el modelo con un dedo y pellizca para acercar; en Ángulos ve 4 fotos (frente, ¾, lado y arriba). Al mandar cada versión se guarda en `versiones/vN/` una copia ligera del modelo (simplificada a ≤100 000 triángulos, en un formato propio, `modelo.bin.gz`) y las 4 fotos: **el STL de producción nunca sale por la liga**. Cada línea decide qué piezas se ven y cómo se arman en `Linea.piezas_vista` (el cubo y el stand salen armados; el letrero y el stand, de pie). Si algo falla al prepararla, la versión se manda igual con la foto de siempre; las versiones anteriores a esto solo tienen la foto.
- Si el cliente aprueba por WhatsApp o en persona, **Aprobó por WhatsApp** la marca desde el taller.
- Producción descarga la versión aprobada. Las líneas con paso de diseño (litofanos, cubos, letreros) no pasan a producción sin una versión aprobada. Si se cambia el diseño antes de producir, la aprobación se quita; ya en producción no se puede cambiar.
- La liga se publica en internet con **Tailscale Funnel**, pero solo la página de aprobación (ver abajo). El resto de SilVer sigue solo en tu red o por la VPN.

### Publicar la liga de aprobación (Tailscale Funnel)
El contenedor `frontend` tiene un segundo sitio en el puerto **8081** (solo escucha en el propio servidor) que únicamente deja pasar `/aprobar/...`, `/api/publico/...` y los archivos de la app. Órdenes, clientes, precios y taller responden 404 desde internet.

1. En el servidor, con Tailscale ya instalado: `tailscale funnel --bg 8081`. La primera vez te da una liga para activar HTTPS y Funnel en tu tailnet. Al final muestra tu dirección pública, algo como `https://servidor.tu-red.ts.net`.
2. En el archivo `.env` junto al `docker-compose.yml`: `SILVER_URL_PUBLICA=https://servidor.tu-red.ts.net`
3. `docker compose up -d`. Desde ahí, **Copiar liga** y **Mandar por WhatsApp** usan esa dirección aunque abras SilVer por la VPN.
4. Para apagarlo: `tailscale funnel --bg 8081 off` (o `tailscale funnel reset`).

Protecciones del sitio público:
- La liga vence 7 días después de que se responde (aprobar o pedir cambios) y 30 días después de enviarla si nadie responde; luego el cliente ve «Esta liga ya venció». Se cambian con `SILVER_LIGA_DIAS_RESPUESTA` y `SILVER_LIGA_DIAS_SIN_RESPUESTA`.
- nginx limita a 2 peticiones por segundo por IP y 6 respuestas (aprobar / cambios) por minuto; de más, responde 429.
## Taller (`backend/app/produccion/`)
- **Taller** (menú) es el tablero de piso: una columna por estación (Por iniciar, Impresión 3D, Postproceso, Ensamble eléctrico, Control de calidad, Empaque). Cada línea define su ruta; la luna, por ejemplo, va Impresión → Eléctrico → Calidad → Empaque.
- **Mandar a producción** (en el tablero o en el producto) revisa los candados (orden aceptada, 50% de anticipo, diseño aprobado), crea las tareas de la ruta y asigna la impresión a la impresora con menos horas en cola. Las líneas multicolor solo van a impresoras con AMS.
- Cada tarjeta tiene botones grandes para tablet: **Iniciar**, **Pausar** (con motivo), **Terminar** (en impresión se pueden anotar los gramos reales) y **Falló** (regresa a la cola y cuenta el intento). Al terminar la última estación el producto queda **Listo**.
- **Mi estación**: en la tablet elige tu estación arriba y solo verás esa columna; se recuerda en ese dispositivo. El tablero se actualiza solo cada 30 s.
- **Cola de impresión**: una columna por impresora con lo que imprime, lo que sigue (por fecha de entrega) y las horas de cama pendientes. Una impresora no puede tener dos impresiones en curso; el trabajo se puede pasar a otra impresora mientras no haya empezado.
- **Impresoras**: medidas de cama, multicolor y gramos por hora (con eso se estiman las horas). Vienen la Ender-3 V3 KE y la Bambu Lab P2S Combo; ajusta los g/h a tus perfiles reales.

## Redes (`backend/app/redes/`)
La misma sección de redes que CutterIA («Promocionar»), adaptada a Silver: menú **Redes**, con tres pestañas.

- **Publicar en FB/IG**: publica ya o programa un post en la página de Facebook «Silver 3D Print» y en Instagram @silverprints3d. Fotos (hasta 10, carrusel), un video (sale como reel), una imagen distinta por red (cuadrada → Instagram, vertical → Facebook) e historias. Facebook lo programa Meta (de 10 minutos a 29 días); Instagram y las historias no se pueden programar desde fuera, así que el backend las guarda y las manda a su hora (corre solo en el servidor).
  - **Sin ligas en el texto** (les bajan el alcance): si las trae sale en rojo y no deja publicar; «🧹 Quitar ligas» las limpia. La liga puede ir en un **comentario de la página** (por ejemplo tu WhatsApp `https://wa.me/52…`): Silver lo pone en cuanto sale el post y agrega «👇 Liga en el primer comentario».
  - **✨ Redactar con IA**: escribe la idea y elige la línea; Claude ve las fotos y deja el texto de Facebook y el de Instagram con la voz de la marca.
  - Desde un producto, **Publicar en redes** lleva su vista previa y las 4 fotos de ángulos de la versión aprobada. Si se ve la foto o el nombre del cliente, pídele permiso antes.
  - Abajo está el historial: estado de cada red, liga para verla, **Cancelar** (en Facebook la borra de Meta) y **Reintentar**.
- **Responder clientes**: pega el mensaje (y la foto) que te mandaron por WhatsApp, Messenger o Instagram y Claude redacta la respuesta con los productos y precios de cada línea y los «datos del taller» (entregas, tiempos, promociones) que editas ahí mismo. Avisa cuando conviene que contestes tú. No escribe en los chats.
- **Conexión con Meta**: la guía para conectar la página y el Instagram (una sola vez). Puedes reusar la app de Meta de CutterIA. El token de la página (no caduca) se guarda en `datos/redes/meta.json`; la clave secreta no se guarda.

La IA necesita `ANTHROPIC_API_KEY` (en el servidor, en el `.env` junto a `docker-compose.yml`; `SILVER_IA_MODELO` cambia el modelo, por omisión `claude-opus-5-6`). Sin ella, las dos pantallas arman el pedido para pegarlo en Claude. Todo lo de redes vive en `datos/redes/` y va detrás del inicio de sesión; la liga pública (Funnel) no lo deja pasar.

## Base de datos
- Migraciones con **Alembic** en `backend/migraciones/`; la app las corre sola al arrancar. Para un cambio de tablas: `cd backend && alembic revision --autogenerate -m "qué cambia"`.
- En el servidor, la primera vez que arranca con PostgreSQL vacío copia `datos/pedidos.db` (SQLite de antes) y la deja renombrada como respaldo. Los pedidos anteriores quedan como órdenes con una partida y el anticipo como pago.
- Respaldo diario: `tools/respaldar_bd.sh` (pg_dump en `datos/respaldos`, guarda 14).

## Líneas de producto
SilVer está separado en un **núcleo** común y **líneas de producto**:

- `backend/app/nucleo/`: lo que es igual para cualquier producto: la partida, sus archivos y las fases generales (nuevo, diseño, aprobado, producción, listo, entregado, cancelado).
- `backend/app/lineas/<linea>/`: lo propio de cada producto: qué datos pide (`config`), su catálogo, los pasos de su flujo (cada paso cae en una fase general) y cómo genera los archivos de producción. Hoy existe `litofano/` (el generador STL está en `lineas/litofano/generador.py`).
- `frontend/src/app/lineas/`: las piezas de pantalla de cada línea (en litofanos: encuadre de la foto, forma, material y medidas).

Para agregar una línea (por ejemplo letreros LED): crea `backend/app/lineas/letreros/` con una clase que herede de `Linea` (ver `lineas/base.py`), regístrala en `lineas/__init__.py`, y agrega sus textos en `frontend/src/app/lineas/registro.ts` y sus componentes en los `@switch` de `partidas/`.

### Letreros LED (`lineas/letrero/`)
Del texto, la fuente y el alto de letra salen las piezas listas para imprimir: carcasa (canal para la tira, pared, piso con colgador) y cubierta difusora por pieza. El letrero se corta solo en piezas que caben en la cama; donde el canal cruza el corte el LED pasa por ahí, y donde dos letras solo se tocan por la pared se abre un túnel en el piso.

Las piezas embonan con **colas de milano** en cada tramo de pared que cruza el corte (macho en una pieza, hembra en la otra, desde la parte de atrás hasta 25 mm, sin llegar al frente). Se arman deslizando una pieza sobre la otra desde atrás; el pegamento queda como refuerzo.

Todas las medidas (ancho de tira, holgura, alto del túnel, pared, cubierta, holgura entre piezas, tamaño máximo de pieza…) viven en **Perfiles LED** (menú superior), uno por tira o proveedor. El pedido elige su perfil y las medidas usadas quedan en `perfil.txt` dentro del ZIP. Las fuentes están en `backend/app/lineas/letrero/fuentes/` (Pacifico y Lobster, licencia OFL): para agregar otra, copia ahí su `.ttf`.

### Cubos de 4 fotos (`lineas/cubo/`)
El pedido lleva **4 fotos** (en orden: frente, derecha, atrás, izquierda); el núcleo ya acepta varios archivos por pedido (`archivos`, se ven con `/api/partidas/{id}/archivo?n=2`). Cada foto tiene su encuadre (acercar, mover a los lados y en altura) en el detalle del pedido.

Salen 6 piezas en el ZIP, con un `LEEME.txt` de impresión y armado:
- **cara1–cara4** (blanco): cara de afuera plana y relieve hacia adentro, marco sólido y **cantos laterales a 45°** para que las esquinas embonen sin que se vea la unión. Se imprimen de pie.
- **base** (PLA de color): ranura arriba donde entran las 4 caras, hueco para la tira LED, cámara hueca para ahorrar material y salida para el cable.
- **tapa** (PLA de color): la misma ranura por abajo; se imprime volteada.

Producto: cubo de 80 mm ($999), queda de 89 × 89 × 106 mm, ≈ 75 g de PLA blanco en caras y ≈ 93 g de PLA de color en base y tapa (sólido; con relleno del slicer pesa menos).

### Lámparas luna (`lineas/luna/`)
Esfera litofano con la superficie de la Luna; no lleva foto del cliente. El relieve sale de `luna.png`, una mezcla del albedo (LROC) y el relieve (LOLA) del [CGI Moon Kit de la NASA](https://svs.gsfc.nasa.gov/4720), de dominio público, así que las lámparas se pueden vender. Para regenerarlo: `python tools/preparar_luna.py`.

La esfera es hueca, con una **boca plana abajo** para la placa LED (diámetro editable en el pedido; mide la placa y deja 1–2 mm de holgura) y un anillo sólido de 6 mm alrededor para que sea rígida. La cara visible de la Luna queda hacia el frente del slicer. Se imprime con la boca sobre la cama, sin soportes, con brim. Productos: Ø150 ($699, ≈150 g PLA) y Ø100 ($499, ≈60 g).

### Lunas de pared (`lineas/luna_pared/`)
Es un cuadro redondo con el relieve de la cara visible de la Luna. Una tira LED en el aro ilumina el relieve de lado, desde la orilla, y así se marcan los cráteres. No lleva foto del cliente. El relieve sale de `relieve.png`, que es el modelo de alturas LOLA del CGI Moon Kit visto de frente. Para regenerarlo: `python tools/preparar_luna_pared.py`.

Cada pieza cabe en la cama de la KE:
- **Losetas** blancas con el relieve encima. Hasta Ø410 mm son 4 cuartos de círculo. Más grande, son 4 cuartos al centro y un anillo de 8 o 12 sectores alrededor.
- **Marco de atrás**: aros y rayos bajo todas las juntas de las losetas, unidos con colas de milano. Arriba lleva un ojo de cerradura para colgarla. Sus juntas quedan corridas respecto a las de las losetas.
- **Aro** negro en arcos: pestaña donde asienta el marco, pared para la tira LED y un labio a 45° que la tapa sin necesitar soportes.

El ZIP trae un `LEEME.txt` con la impresión y el armado. Productos:
- **Ø40 cm a $2,499**: 12 piezas, Ø407 × 37 mm, unos 130 cm de tira COB USB.
- **Ø60 cm a $4,999**: 44 piezas, Ø607 × 37 mm, unos 195 cm de tira.

## Cotizador de materia prima (`cotizador/`)
Buscador aparte que compara precios de un insumo en varias tiendas (Mercado Libre, Amazon, AliExpress, Steren, Shop3D y las que agregues). Corre en tu PC con `python cotizador.py`; instrucciones en [cotizador/LEEME.md](cotizador/LEEME.md).

## Requisitos (Windows)
- Python 3.11 o más nuevo
- Node.js 22.12 o más nuevo

## Arrancar

En una terminal, el backend:
```
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

En otra terminal, el frontend:
```
cd frontend
npm install
npm start
```

Abre http://localhost:4200

## Flujo de una orden
1. **+ Cotización**: cliente y fecha compromiso; luego **Agregar producto** (foto, producto, material, cantidad y precio). Una orden puede llevar varios productos de distintas líneas.
2. Cuando el cliente acepta: **✓ Cliente aceptó** y registra el anticipo en **Cobros**.

Para cada producto (litofano como ejemplo):
1. Abre el producto desde la orden.
2. **Encuadre**: en el detalle del producto, acerca y mueve la foto con las barras; el recuadro naranja marca lo que se imprime y la prueba rápida muestra cómo se verá. "Mejorar contraste" (activo por defecto) saca detalle en caras y sombras. Dale **Guardar encuadre**.
3. **Generar STL**: crea el archivo y la vista previa encendida (5–15 s).
4. **WhatsApp**: abre el chat con el cliente para mandarle la vista previa.
5. Cambia el estado: Vista previa enviada → Aprobado. Luego **Mandar a producción** y el avance se lleva en **Taller** hasta Listo. Para producir, la orden debe estar aceptada y con el anticipo pagado. La entrega se marca en la orden.
6. **Descargar STL** y ábrelo en Creality Print con el proceso "0.12mm Litofano PETG".

## Pruebas del backend
```
cd backend
pip install pytest httpx
python -m pytest
```

Catálogo y precios de litofanos: `productos` en `backend/app/lineas/litofano/__init__.py`.

## Automatización después de cada merge
- **Pruebas en GitHub** (`.github/workflows/pruebas.yml`): en cada PR y en cada push a `main` corren las pruebas del backend (`pytest`, Python 3.12) y el build del frontend (`npm run build`, Node 22). Si algo falla, el PR lo muestra en rojo antes de fusionarlo.
- **Despliegue solo en el servidor Docker** (`tools/actualizar_servidor.sh`): revisa si `main` tiene commits nuevos; si los tiene hace `git pull --ff-only`, reconstruye bajando la versión más nueva de las imágenes base (`docker compose build --pull`, con parches de seguridad de nginx, Python y Postgres) y levanta todo; si no, no hace nada. Ponlo en cron cada 5 minutos y cada merge queda desplegado a más tardar unos minutos después:
  ```
  */5 * * * * /ruta/a/silverlitofanos/tools/actualizar_servidor.sh >> $HOME/silver-actualizar.log 2>&1
  30 4 * * 0 SILVER_FORZAR=1 /ruta/a/silverlitofanos/tools/actualizar_servidor.sh >> $HOME/silver-actualizar.log 2>&1
  ```
  La segunda línea reconstruye cada domingo aunque no haya merges, para que los parches lleguen igual. Los pedidos y archivos están en `./datos` (volumen del compose) y no se tocan. La rama se cambia con `SILVER_RAMA`.
