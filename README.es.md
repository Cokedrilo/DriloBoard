# DriloBoard - Image viewer and reviewer — manual en español

> El README público del proyecto está en inglés: [README.md](README.md).
> Este es el manual completo, que es como lo leo yo.

Tablero de imágenes para preparar material de clase: arrastras carpetas, ves
sus imágenes en miniatura, las clasificas en categorías propias, comparas dos
entre sí y las anotas encima.

**La interfaz del programa está en inglés**; estas instrucciones, en español.
Los nombres de botón van *en cursiva* tal y como aparecen en pantalla.

**Nada de esto toca tus archivos.** Ni las categorías, ni los recortes, ni los
dibujos: todo son instrucciones guardadas en `biblioteca.json` que se aplican
al vuelo. Una imagen puede estar en varias categorías a la vez, cualquier
edición se deshace meses después, y para obtener archivos ya editados está el
botón *Export*.

![DriloBoard: carpetas a la izquierda, miniaturas con sus notas en el centro, la vista previa con la barra de nota debajo y las categorías a la derecha](docs/screenshot.png)

## Arrancar

**Versión portable (lo normal).** Descomprime
`DriloBoard-3.6.0-portable-win64.zip` donde quieras —disco, USB, carpeta de
red— y ejecuta `DriloBoard.exe`. No instala nada ni escribe en el registro.
La biblioteca y la caché de miniaturas se crean **dentro de esa misma
carpeta**, así que copiándola te llevas también toda la clasificación.

La primera vez Windows puede avisar de que el origen es desconocido (el
ejecutable no está firmado): *Más información* → *Ejecutar de todas formas*.

**Versión portable para Mac.** Descomprime
`DriloBoard-3.6.0-portable-macos.zip`: sale una carpeta `DriloBoard` con
`DriloBoard.app` dentro. Es para Mac con Apple Silicon (M1 o posterior) y macOS
13 Ventura o posterior; en un Mac Intel, desde el código fuente. Igual que en
Windows, la biblioteca y la caché se crean **en esa carpeta, junto a la app**
(nunca dentro del `.app`), así que se puede llevar en un USB.

La app no está notarizada por Apple, así que la primera vez macOS no la abre:
doble clic, cierra el aviso, y en *Ajustes del Sistema* → *Privacidad y
seguridad* pulsa *Abrir igualmente*. O, una sola vez, en Terminal:

```
xattr -dr com.apple.quarantine /ruta/a/la/carpeta/DriloBoard
```

Si macOS la ejecuta desde una copia temporal de solo lectura (lo hace con las
apps recién descargadas que aún llevan la marca de cuarentena), DriloBoard
guarda la biblioteca en `~/Library/Application Support/DriloBoard` para no
perderla; el comando de arriba lo evita. *Help* → *About DriloBoard* dice qué
archivo está usando.

En Mac los atajos con `Ctrl` son con `⌘` (`⌘1` … `⌘9`, `⌘Z`, `⌘T`…), rehacer es
`⇧⌘Z`, y los botones **Light / Dark** y **? Help** están abajo a la derecha,
porque el menú va en la barra de arriba de la pantalla.

**Desde el código fuente.**

- Windows: doble clic en `DriloBoard.bat`.
- Linux y macOS: `./driloboard.sh` (la primera vez crea el entorno solo).

## Volver a empaquetar

```
.venv\Scripts\python.exe -m PyInstaller DriloBoard.spec --noconfirm
```

Hace falta tener instalado también `PySide6-Addons`, que es el que trae el
vídeo; si falta, `DriloBoard.exe --selftest` lo detecta y devuelve 1.
Deja `dist/DriloBoard/` lista para comprimir. Antes de comprimir, borra
`dist/DriloBoard/cache/` si existe: la crea cualquier ejecución de prueba y no
pinta nada en el paquete. El icono sale de `DriloBoard.png` (1024 × 1024):
la app lo dibuja desde ahí y `make_icns.py` genera de él el `.icns` de Mac.
`DriloBoard.ico` es el icono de Windows, así que si cambias `DriloBoard.png`,
regenera también el `.ico`.

En Mac, todo de una vez:

```
./build_macos.sh
```

Crea el entorno si hace falta, genera el icono `.icns` desde `DriloBoard.png` con `make_icns.py`,
empaqueta `dist/DriloBoard.app`, lo firma (ad hoc, o con tu certificado si
pones `CODESIGN_IDENTITY`), pasa el `--selftest` y deja
`dist/DriloBoard-<versión>-portable-macos.zip` con la carpeta portable y unas
instrucciones. Si el Python es universal2 (el de Apple o el de python.org) la
app sirve para Intel y Apple Silicon a la vez.

**Windows sin tener un PC con Windows.** Al publicar una release en GitHub,
el workflow `.github/workflows/windows.yml` la construye en una máquina
Windows de GitHub: pasa las pruebas, empaqueta, comprueba el `--selftest` y
sube `DriloBoard-<versión>-portable-win64.zip` a la release, con el LEEME de
`windows/LEEME.txt`. Para una release ya publicada, a mano:

```
gh workflow run windows.yml -f tag=v1.4.1
```

## Pasar las pruebas

```
.venv\Scripts\python.exe tests\correr_tests.py
```

Suites que corren sin abrir ninguna ventana y usan su propio archivo de
estado, así que no pueden tocar tu `biblioteca.json`. Cubren, entre otras cosas, el mapeo de
coordenadas de recortes y dibujos en 14 combinaciones de transformaciones (y 9
más con giro libre), los dos temas, el marco azul de la selección, los
vídeos con sus fotogramas clave y el bucle, los GIF animados, las notas y
comentarios y su exportación a PDF, CSV y Word, y
—dos veces, contrastando marca de tiempo y tamaño— que ni editar ni exportar
modifican el archivo original.

## Ayuda dentro del programa

El botón **? Help** de arriba a la derecha (o la tecla `F1`) abre una guía con
todo lo que viene a continuación, en inglés como el resto de la interfaz. Se
queda abierta mientras trabajas, así que puedes ir siguiéndola.

## Cómo se usa

**Columna izquierda — Carpetas**
- Arrastra carpetas desde el Explorador (o botón *Add…*). Si sueltas un
  archivo, se añade su carpeta.
- Detrás del nombre de cada carpeta, un icono pequeño y un número dicen cuántos
  archivos tiene de cada tipo: imágenes, vídeos, sonidos y archivos sin
  entregar. El tipo que no se está listando (su casilla quitada) sale apagado:
  así se ve que una carpeta tiene vídeos antes de marcar *Videos*. Al pasar el
  ratón por la carpeta se lee con palabras.
- Selecciona varias con Ctrl/Mayús para ver sus imágenes juntas. Sin nada
  seleccionado se ven todas las carpetas.
- *Include subfolders*: cada carpeta principal (en negrita) pasa a ser un
  desplegable con las subcarpetas dentro, a cualquier profundidad. Se abren
  solas al marcar la casilla y se recuerda cuáles dejas desplegadas. El número de
  la principal es el total contando lo que hay dentro; el de cada subcarpeta, lo
  suyo.
  - Solo salen las subcarpetas que tienen archivos; las ocultas y los archivos
    ocultos (`.*`, `._*` de macOS) se ignoran.
  - Al elegir una carpeta entran también sus subcarpetas. Elige una
    subcarpeta para ver únicamente ese tema.
  - *Remove* solo funciona sobre las carpetas principales.
- **Carpetas virtuales y colores**: clic derecho en el panel ▸ *New virtual
  folder…* (o *New virtual folder inside…*) crea carpetas solo dentro de
  DriloBoard para agrupar carpetas reales (por curso, asignatura o convocatoria)
  sin tocar el disco. Arrastra carpetas dentro o fuera (o usa *Move to virtual
  folder*); borrar una carpeta virtual mantiene intactas las carpetas reales de
  dentro. Clic derecho ▸ *Folder colour* tiñe cualquier carpeta real o virtual.
- **Carpetas renombradas**: si cambias el nombre de una carpeta en Finder o en
  el Explorador (la de un alumno, la de la clase o la que añadiste), DriloBoard
  la sigue solo al volver a él (o al pulsar *Refresh*) y conserva todas sus
  notas, comentarios, categorías, ediciones y rúbricas.
- **Reubicar una carpeta movida**: si una carpeta cambió de sitio en
  el disco (aparece *not found*), clic derecho ▸ *Relocate folder…* la reapunta
  junto con todas sus notas, comentarios, categorías, ediciones, anotaciones y
  rúbricas de un golpe.
- Las filas alternan de color para seguir bien una lista larga.
- Debajo de la lista, un contador dice cuánto llevas corregido de las carpetas
  seleccionadas (de todas si no hay ninguna): archivos con nota sobre el total,
  y alumnos terminados. Cada carpeta es un alumno, terminado cuando todos sus
  archivos tienen nota; en una carpeta de clase, sus subcarpetas son los alumnos.
- *Refresh* (o `F5`) relee el disco, por si añades imágenes con el visor
  abierto.
- **Sort**: *Manual* (arrastra las carpetas principales para colocarlas donde
  quieras), *A → Z* o *Z → A*. Arrastrar con un orden alfabético puesto vuelve
  solo a *Manual*. Las subcarpetas no se arrastran — su orden lo pone el
  disco — pero siguen el sentido elegido.
- El orden de esta columna manda en el de las miniaturas por defecto cuando
  tienes varias carpetas seleccionadas.

**Columna central — Miniaturas y vista previa**
- El deslizador *Size* va de 64 a 420 px. Las miniaturas crecen o menguan un
  poco para que las columnas llenen todo el ancho, también al cambiar el
  tamaño de la ventana o plegar un lateral.
- En la **esquina de arriba a la izquierda** de las miniaturas, tres casillas
  eligen qué se lista: *Images*, *Videos* y *Sounds*, cada una con su icono y
  cuántos hay. Marcada, cuenta los archivos que se ven; sin marcar, los que
  tienen las carpetas elegidas, para saber qué va a aparecer antes de marcarla.
  Al lado se dice cuántos archivos hay vacíos o quitados y si hay una búsqueda.
- **Filters**, en la esquina de arriba a la derecha de las miniaturas, es un
  desplegable con las demás casillas: filtros (*Uncategorised only*, *Show
  removed*, *Ungraded only*, *Graded only*, *Below 5*, *Edited only*, *With
  comments* y *Clear filters* para apagar todos de golpe), vista (*Preview
  below*, *Names*, *Grades*, *Blind*) y *Autoplay* y *Time*. Marcar una no lo
  cierra, y si algún filtro está quitando archivos el botón lo dice, por ejemplo
  *Filters (1)*.
- **Ordenar la rejilla**: junto a la barra de miniaturas puedes cambiar el orden
  entre *Folder & name* (por defecto), *Grade (high → low)*, *Grade (low →
  high)*, *Modified (newest)*, *File type* y *Random (shuffle)*. En orden
  aleatorio el botón *Shuffle* baraja de nuevo y el orden se mantiene estable
  mientras corriges (útil junto a *Blind* para evitar sesgos alfabéticos).
- **Previsualización al pasar el ratón (vídeos y GIF)**: pasa el cursor en
  horizontal sobre la miniatura de un vídeo o un GIF animado para recorrerlo
  directamente en la rejilla (una línea roja vertical sigue el puntero y abajo a
  la izquierda sale el tiempo o el fotograma); si dejas el ratón quieto un
  instante, se reproduce solo en silencio. Al salir vuelve a su miniatura normal
  y libera el archivo.
- *Preview below* (o la tecla `V`) parte la columna en dos: las
  miniaturas arriba y la imagen seleccionada, grande, debajo. La divisoria se
  arrastra para dar más sitio a una u otra, y se recuerda al cerrar.
  - Basta con moverse por las miniaturas con las flechas: la de abajo va
    siguiendo la selección.
  - La **cabecera del visor**, encima de la imagen, lleva el zoom a la
    izquierda: *Fit* (o la tecla `0`) la encuadra entera, *100%* la pone a su
    tamaño real, y **−** y **+** alejan y acercan a pasos, con el porcentaje en
    medio. La rueda (o el scroll suave y el pellizco del trackpad) hace zoom, y
    pinchar y arrastrar mueve la imagen. Al lado, el
    **bocadillo** muestra u oculta en todos los visores los comentarios y dibujos
    de los fotogramas de vídeo (tachado: ocultos; ocultar no borra nada, y
    anotando se ven siempre). El nombre del archivo va en medio.
  - Carga a **resolución completa**, así que puedes ampliar sobre un detalle
    sin que se emborrone. La decodificación va en segundo plano: mientras se
    abre una foto grande la ventana sigue respondiendo y el pie pone
    «opening…». Si pasas rápido de una imagen a otra, solo se carga la
    última.
  - Solo se reduce si la imagen pasa de 80 megapíxeles, para no agotar la
    memoria; en ese caso el pie lo avisa.
  - El botón de la derecha de la cabecera abre la misma imagen en la ventana
    grande.
- **Comparar dos imágenes**: elige una miniatura y pulsa *Mark A* (o la
  tecla `A`); elige otra y pulsa *Mark B* (tecla `B`). Al marcar la segunda
  la comparación arranca sola, con tres modos elegibles (en la vista previa y en
  el visor grande):
  - **Overlay**: se superponen con el deslizador de **opacidad** (a 0 % ves solo
    A, a 100 % solo B, y en medio la mezcla).
  - **Side by side**: una al lado de la otra con zoom y encuadre sincronizados.
  - **Split wipe**: cortinilla divisoria vertical controlable con el deslizador.
  - Las marcadas llevan una insignia **A** azul o **B** naranja en la
    esquina, así que siempre sabes cuáles son aunque estén lejos en la
    rejilla o en carpetas distintas.
  - Una imagen no puede ser A y B a la vez: marcar como B la que ya era A
    mueve la marca.
  - Las marcas **no se pierden** al navegar. Elegir otra miniatura cierra la
    vista de comparación, pero *Compare A/B* (tecla `C`) la relanza cuando
    quieras. *Clear the A/B marks* está en el clic derecho.
  - Atajo: si no hay marcas puestas y tienes exactamente dos seleccionadas,
    *Compare A/B* usa esas dos.
  - *Swap* cambia cuál va encima o a la izquierda. *Exit compare* vuelve a la imagen suelta.
  - Si son de distinto tamaño, B se encaja dentro de A centrada y sin
    deformarse.
  - *Open large* se lleva la pareja, el modo de comparación y la opacidad tal cual.

  ![Comparando dos láminas con el deslizador de opacidad](docs/compare.png)

- **Qué se lista**: tres casillas en la esquina de arriba a la izquierda de las
  miniaturas, *Images* (**puesta por defecto**, con los GIF), *Videos* y *Sounds*
  (**apagadas por defecto**). Cada una dice cuántos hay y se recuerda al cerrar. Una carpeta con
  archivos de un tipo que no se lista (con *Videos* quitada, por ejemplo) no se
  marca sola como corregida: a esos archivos aún les puede faltar la nota.
- **Sonidos** (casilla *Sounds*): al marcarla entran en la rejilla los mp3, wav,
  m4a, flac, ogg, aiff… con una nota musical y su duración. La barra de debajo de
  la vista previa y del visor grande muestra la **forma de onda (waveform)** del
  audio, reproduce y pausa (`Espacio`), mueve por el sonido, lo repite (`L`,
  apagado de entrada), lo silencia y regula el volumen; con **Autoplay** suena
  en cuanto lo pinchas. Se califican, comentan, clasifican y se exportan tal
  cual; no se editan ni se comparan.
- **Vídeos** (casilla *Videos*, **apagada por defecto**): al marcarla se buscan
  también mp4, mov, webm, mkv, avi… y entran en la rejilla con un distintivo
  ▶ y su duración. La casilla se recuerda al cerrar.
  - Con la casilla **Autoplay** puesta, el vídeo empieza a reproducirse en
    cuanto lo pinchas, en vez de abrir en pausa. También se recuerda.
  - En la vista previa y en el visor grande el vídeo **abre en pausa**, para
    que no suene nada al pasar por las miniaturas. Debajo, play/pausa, barra
    para moverse (también en pausa, se ve el fotograma), tiempo y volumen.
    `Espacio` reproduce y pausa, en la vista previa y en el visor grande
    (escribiendo en una caja de texto sigue siendo un espacio). También **un clic sobre el
    vídeo** lo reproduce o lo pausa, y en el visor grande deja esa ventana como
    la activa, así que `Espacio` funciona justo después de pinchar. Un clic en **cualquier punto
    de la barra de tiempo** (no solo en el círculo) salta ahí y reproduce desde ese
    punto.
  - Un vídeo **grabado con el móvil en vertical** se ve de pie y a todo el
    alto de la vista, también mientras arrastras la barra de tiempo.
  - **La barra de tiempo es una regla de fotogramas** (y dibuja detrás la **forma
    de onda** si el vídeo tiene audio). Al **arrastrar** por ella el vídeo te
    sigue fotograma a fotograma: siempre cae en un fotograma entero y, al
    soltar, te quedas en pausa en él (si estaba reproduciendo, sigue desde ahí).
    Con `Mayús` el arrastre es **fino**: un fotograma cada pocos píxeles, dure
    lo que dure el vídeo; y la **rueda** sobre la barra avanza o retrocede de
    uno en uno. A los pocos segundos de abrir un vídeo sus fotogramas están en
    memoria (la **línea verde** bajo la barra enseña hasta dónde, compartida
    entre la vista previa y el visor grande): desde ese momento arrastrar y
    pasar fotogramas es inmediato, hacia delante y hacia atrás.
  - **Velocidad**: el botón junto al tiempo (1×) reproduce a 0,25×, 0,5×,
    1,5× o 2×; `J` y `K` la bajan y la suben.
  - **Papel cebolla (onion skin)**, con `S` o el botón de los tres círculos:
    en pausa, los fotogramas de **antes** se transparentan en **rojo** y los
    de **después** en **verde**, solo donde algo se mueve, para leer el
    espaciado y los arcos. *Frames* dice cuántos a cada lado y *Ghost* con
    qué fuerza; lo dibujado en esos fotogramas también se ve, del mismo
    color. Vale también para los GIF.
  - Se clasifican en categorías igual que las imágenes, y *Export…* los copia
    tal cual. El editor y la comparación A/B son solo para imágenes: con un
    vídeo avisan en la barra de estado.
  - Quitar la casilla los esconde también de las categorías, pero no los
    desclasifica: al volver a marcarla siguen donde estaban.
  - **Fotograma a fotograma**: los botones a los lados de play, o `,` y `.`,
    retroceden o avanzan un fotograma (si estaba reproduciendo, pausa). Junto
    al tiempo sale el número de fotograma.
  - **Fotogramas clave**: `-` marca el fotograma actual, `Ctrl+,` y `Ctrl+.`
    saltan a la clave anterior o siguiente, y `Ctrl+-` borra la del fotograma
    en el que estás. Salen como rombos ámbar sobre la barra de tiempo, y un
    «◆ Keyframe» avisa cuando estás encima de una. Se guardan con la
    biblioteca (también al exportarla) y se deshacen con `Ctrl+Z`, sin que el
    vídeo vuelva al principio.
  - **Anotar, como en SyncSketch**: el botón **Annotate**, junto al volumen,
    abre la barra de anotar. Pausa en un fotograma, dibuja encima (lápiz,
    **puntero láser**, **arc tracker**, **motion path**, línea recta —con
    `Mayús`, en pasos de 45°—, flecha, rectángulo, elipse, texto; cinco colores
    y grosores) y escribe un comentario.
    - **Laser pointer**: trazos brillantes temporales que se desvanecen solos a
      los 2 segundos (no se guardan), pensados para señalar explicando en clase.
    - **Arc tracker**: pincha un punto en cada fotograma para trazar los arcos
      de movimiento y comprobar el espaciado (`Mayús`+clic empieza un arco nuevo
      y clic derecho borra el último punto).
    - **Motion path (curva Bézier)**: coloca puntos y pulsa `Intro` para crear
      una curva Bézier con tiradores (`Alt`+arrastrar rompe una tangente),
      subdivisiones de **Steps** (espaciado/timing), una figura seguidora
      animada (círculo, cubo o triángulo) y **`% Ease in` / `Ease out` en el
      fotograma seleccionado**: muévete por la barra de tiempo o haz clic
      directamente sobre cualquier marca de espaciado de la curva para elegir
      ese fotograma y regular su desaceleración al entrar o salir.
    - **Smooth** estabiliza el lápiz: con 0 sigue a la mano tal
      cual; al subirlo, la línea va detrás del puntero como tirada por un hilo
      y un pulso tembloroso sale limpio. Si hay sitio, herramientas y
      comentario van en una sola fila, para que el vídeo se quede con el alto.
  - **Aguantar una anotación (Hold)**: la barra *Hold* dice cuánto se queda
    en pantalla el dibujo y el comentario de un fotograma: solo ese fotograma
    (1), un número de fotogramas o, con el botón de la flecha de al lado,
    **hasta el siguiente fotograma dibujado** (o hasta el final del vídeo).
    También se ven mientras el vídeo se reproduce. Los dibujos nuevos nacen
    con lo que diga la barra. Encima de la barra de tiempo hay una **pista
    rosa** con cada anotación, tan larga como lo que dura: un clic va a su
    fotograma y arrastrando su borde derecho eliges cuántos fotogramas
    aguanta (llevarlo hasta la siguiente es «hasta la siguiente»). Un dibujo
    nuevo siempre corta al anterior. Se deshace con `Ctrl+Z`.
  - **Borrar fotogramas dibujados**: la papelera de la barra de anotar borra
    el del fotograma en que estás. Para borrar varios: botón derecho en la
    pista rosa (*Delete this drawn frame* o *Delete drawn frames…*) o, en el
    menú *Comments*, *Delete drawn frames…*: sale la lista de los fotogramas
    con dibujo o comentario, con el actual ya marcado; marca los que quieras
    (o *All*) y *Delete*. En la rejilla, botón derecho en uno o varios vídeos ▸
    *Delete all drawn frames* los borra todos. Siempre es un solo paso de
    `Ctrl+Z`. Por MCP: `delete_video_annotations`.
  - **Exportar el vídeo con las anotaciones**: el botón **Video** de la
    barra de anotar escribe una copia en MP4 con tus dibujos y comentarios
    encima, cada uno mientras aguanta, y con su sonido. Puedes elegir entre tres
    perfiles de calidad/tamaño: *High* (resolución original), *Compact* (hasta
    1080p) y *Light* (hasta 720p, archivo más ligero). El archivo original
    no se toca nunca. La marca de tiempo queda delante del comentario:
    `[0:03.3 · frame 50] Revisa el arco`. Un globito rosa en la barra de tiempo
    señala cada fotograma comentado y los botones ◀ ▶ saltan de uno a otro;
    al parar en uno, el dibujo y el comentario se ven sobre el vídeo, así que
    un alumno puede seguirlos sin anotar. `Intro` guarda el comentario
    (`Mayús+Intro` es otra línea) y cambiar de fotograma también lo guarda.
    `Espacio` sigue reproduciendo y pausando mientras anotas, en el visor
    grande y en la vista previa: mientras escribes un comentario es un
    espacio, y con `Intro` o un clic sobre el vídeo vuelve a ser del
    reproductor.
    Va todo en la biblioteca (se exporta e importa con ella) y se deshace con
    `Ctrl+Z`. **Export PDF** escribe una página por fotograma comentado: la
    captura de ese fotograma con tu dibujo encima, el nombre del vídeo y el
    comentario, con la marca de tiempo delante. Si el vídeo no tiene ninguna
    anotación, el PDF lleva su primer y su último fotograma.
  - **Bucle**: un vídeo **se repite por defecto**; el botón de bucle (o `L`)
    lo apaga para que pare al final, y lo que elijas se recuerda. Para repetir
    solo un **tramo**, ve a su primer fotograma y pulsa `I`, luego al último y
    pulsa `O`: el tramo se pinta en azul sobre la barra de tiempo y la
    reproducción da vueltas dentro de él. `Shift+L` quita el tramo, que es
    de cada vídeo y no se guarda.
  - La barra de tiempo va a todo el ancho y los botones, debajo.
  - Cada botón enseña su atajo en un bocadillo al dejar el ratón encima.
  - Desde el código fuente hace falta `pip install PySide6-Addons`; sin él la
    casilla sale desactivada y lo explica. La versión portable ya lo lleva.

  ![Un vídeo sobre un fotograma clave, con los fotogramas clave y un tramo en bucle sobre la barra de tiempo y su nota debajo, en el tema claro](docs/video.png)

- **GIF animados**: salen siempre (son imágenes, no hace falta casilla), con un
  distintivo **GIF** en la miniatura. En la vista previa y en el visor grande
  **se animan solos**; debajo, pausa/play, fotograma anterior y siguiente (o
  `,` y `.`, como en los vídeos), una barra para moverse por los fotogramas y
  el número del que ves. `Espacio` lo para y lo reanuda.
  - **Bucle**: un GIF se repite de entrada, como en un navegador. El botón de
    bucle de su barra (o `L`) lo apaga, y entonces se para en el último
    fotograma; play lo vuelve a empezar. Para repetir solo unos fotogramas,
    `I` en el primero y `O` en el último, como en los vídeos; `Shift+L` quita
    el tramo.
  - Las ediciones se aplican a todos los fotogramas; el editor y la
    comparación A/B trabajan sobre el primero.
  - *Export…* copia tal cual un GIF sin editar (sigue animado). Uno editado
    sale como PNG de su primer fotograma.
  - Un GIF de un solo fotograma se ve como cualquier imagen, sin barra.
- **Doble clic en una imagen abre el editor** (un vídeo o un GIF, el visor
  grande). El visor grande se abre con *Open large*, bajo la vista previa:
  `←`/`→` pasan imágenes, rueda hace zoom, arrastrar (o el botón central)
  mueve, `0` reencuadra,
  `F` o `F11` pantalla completa, `Esc` cierra.
- Clic derecho: abrir, abrir la carpeta contenedora, copiar ruta, asignar o
  quitar de categorías, poner nota o comentario, quitar de DriloBoard.
- **Quitar archivos de DriloBoard**: `Supr` (o clic derecho ▸ *Remove from
  DriloBoard*) quita los elegidos de la rejilla. **No se borran del disco**:
  siguen en su carpeta, solo dejan de verse (y no cuentan en las carpetas
  ni en los PDF). `Ctrl+Z` los trae, y en *Library ▸ Removed files…* ves
  los quitados y los recuperas cuando quieras.
- Las miniaturas seleccionadas llevan un **marco azul** bien visible.
- Los puntos de color en la esquina indican a qué categorías pertenece.
- *Uncategorised only* deja a la vista lo que aún no has clasificado.

**Columna derecha — Buscador y categorías**

Arriba hay un **buscador de archivos** (`Ctrl+F` lo enfoca): escribe parte del nombre
del archivo, de su carpeta (el alumno) o de un comentario escrito y la rejilla muestra
solo lo que coincide. Varias palabras valen en cualquier orden, sin mayúsculas ni
acentos. También admite filtros directos de evaluación como `<5`, `<=5`, `>7`, `>=8`,
`=10`, `ungraded`, `graded` y `edited`. La casilla *In all the folders* busca en todas
las carpetas añadidas; sin marcar, solo filtra lo que ya ves. `Intro` salta al primer
resultado. En modo ciego se apaga.

- *New* crea al primer nivel; *Subcategory* crea dentro de la que tengas
  seleccionada. *Rename* / *Delete* (borrar no toca ninguna imagen del
  disco; si la categoría tiene subcategorías, se van con ella y el aviso te
  dice cuántas).
- **Se anidan**: arrastra una categoría **encima** de otra para meterla
  dentro, o **entre dos** para colocarla a ese nivel. No se deja meter una
  categoría dentro de sí misma ni de una hija suya.
  - El número de una categoría con hijas es el total contando lo que hay
    dentro; el desglose está en el tooltip. Una imagen que esté en la madre y
    en la hija se cuenta una vez.
  - Los nombres no se repiten en todo el árbol: son la clave con la que se
    guardan las asignaciones.
- Para asignar: arrastra las miniaturas seleccionadas sobre la categoría, o
  usa el botón *Assign to selected category*, o `Ctrl+1` … `Ctrl+9`
  para las nueve primeras.
- *Show this category only* convierte el centro en el contenido de esa
  categoría **y el de sus subcategorías**, vengan las imágenes de la carpeta
  que vengan.
- **Sort**: igual que en las carpetas — *Manual* arrastrando, o *A → Z* /
  *Z → A*, que ordena dentro de cada nivel sin deshacer el anidamiento. Ojo:
  `Ctrl+1` … `Ctrl+9` siguen el orden que veas de arriba abajo, subcategorías
  incluidas, así que reordenar cambia también los atajos.

**Columna derecha, abajo — Nota y comentario** (*Grade & comment*)
- Es del archivo que tengas elegido en la rejilla (el del foco): una **nota de
  0 a 10**, con decimales, y un **comentario** libre. Vale igual para imágenes,
  GIF y vídeos.
- La caja del comentario tiene dos pestañas. **File** es el comentario del
  archivo elegido; **General** es el comentario general del alumno, no de un
  archivo: cada carpeta es un alumno (en una carpeta de clase, sus
  subcarpetas), y la pestaña dice de quién es. Pincha una pestaña para cambiar
  lo que enseña la caja; un punto marca la pestaña que tiene algo escrito. Si
  pinchas una carpeta sin elegir ningún archivo, se abre sola la pestaña
  General; al elegir un archivo vuelve a File. La pestaña que eliges a mano se
  queda puesta aunque pases de un archivo a otro. El banco de frases, ¶,
  *Translate*, *Rewrite* y *Clear* actúan sobre la pestaña que se ve (en
  General, *Clear* quita solo el comentario general). Sale igual en la ventana
  grande, se guarda en la biblioteca y se puede deshacer.
- Elige uno o varios archivos y pulsa un número del **1** al **9**: esa es su
  nota (un solo paso de deshacer).
- `N` (o clic derecho ▸ *Grade / comment…*) te lleva a la casilla de la nota;
  `Tab` pasa al comentario. Se guarda solo al dejar de escribir un momento o al
  cambiar de archivo. El icono de copiar, en la esquina de arriba a la
  derecha de la caja, copia al portapapeles el texto de la pestaña que se ve,
  para pegarlo donde haga falta.
- La caja del comentario se agranda o achica arrastrando el **tirador** de
  cuatro puntitos que tiene debajo; doble clic la deja como siempre. El alto
  se recuerda y vale para todas las cajas del mismo sitio.
- Los botones **A+ / A−** (o `Ctrl` + rueda del ratón sobre la caja) agrandan o
  achican la letra del comentario en todas las cajas a la vez, y se recuerda.
  **¶** añade un salto de línea donde esté el cursor. Al pasar el ratón por un
  párrafo aparecen **✕** y **+** al principio: **✕** lo borra (`Ctrl+Z` lo trae)
  y **+** lo guarda en *Phrases*. Los botones del
  comentario (*Phrases*, *Rubric*, *Translate to EN*, *Rewrite formally*, ¶,
  quitar la nota, A− y A+) van justo debajo de su caja.
- **Banco de frases** (como Feedback 3000): botón *Phrases* bajo el comentario,
  `Ctrl+Shift+F` o *View ▸ Comment bank*. Tus frases hechas en dos columnas de
  tarjetas de color, con título y categoría. **Un clic en una tarjeta** y su
  texto va al comentario, donde esté el cursor, seguido de un salto de línea
  para que la siguiente frase empiece debajo (con doble clic, una sola vez; el
  banco te dice abajo dónde la ha puesto, o por qué no); si la frase lleva `{}`, te pide
  el dato (un número de plano, una fecha) al usarla. *Paragraph* añade un
  salto de línea.
  - Cada columna se filtra por categoría o con el buscador. Las tarjetas se
    arrastran para ordenarlas o pasarlas a la otra columna; el lápiz la edita,
    la papelera la borra. Marcando varias, se les cambia el color, la
    categoría o la columna, o se borran, de una vez.
  - Puedes tener varios **bancos** (uno por idioma, por asignatura) y
    **importarlos / exportarlos** en .json: los `feedback3000_ESP.json` y
    `_ENG.json` de Feedback 3000 se abren tal cual, y lo que exportas lo abre
    Feedback 3000.
  - Se abre en su propia ventana (con *Keep on top* no se esconde detrás); en
    la ventana grande sale a la derecha de la imagen. Escribe en el comentario
    que tocaste el último (del archivo, general o la anotación del fotograma de
    un vídeo, con selector *File / Frame* abajo y botón *Phrases* en la barra de
    anotar). Las frases se guardan en `frases.json`, junto a `biblioteca.json`.
- **Traducir con DeepL** (opcional): botón *Translate* bajo el comentario.
  Envía el comentario (o solo el texto seleccionado) a
  [DeepL](https://www.deepl.com/pro-api) y lo sustituye por la traducción;
  `Ctrl+Z` devuelve el texto original. Admite tanto **DeepL API Free** (gratis,
  500.000 caracteres al mes; claves acabadas en `:fx`) como **DeepL API Pro**
  (se detecta automáticamente según la clave). Al configurar una clave Free avisa
  de que el plan Free no promete que DeepL no conserve el texto. Con clic derecho
  en el botón puedes elegir el **idioma destino** (*Target language*) y el
  **idioma origen** (*Source language*), además de cambiar u olvidar la clave.
  Es, junto con *Redactar* y con importar una rúbrica (abajo), lo único de DriloBoard
  que usa internet, y solo al pulsar el botón. La clave y los idiomas se guardan en
  `traduccion.json`, junto a `biblioteca.json`, nunca dentro de la biblioteca ni en
  git. Si cambias de archivo o editas mientras espera, la traducción se descarta
  para no pisarte.
- **Redactar en formal con Claude** (opcional): dicta el comentario tal como lo
  dirías (con el dictado de macOS, por ejemplo) y pulsa *Rewrite formally* bajo el
  comentario. Claude lo convierte en un comentario limpio para el alumno, escrito
  como las frases de tu banco, y lo pone en la caja; `Ctrl+Z` devuelve lo que dictaste. Si seleccionas
  un trozo, solo redacta ese trozo.
  - Usa **Claude Code** (el programa `claude`) con tu **suscripción de Claude**:
    instálalo desde [claude.com/product/claude-code](https://claude.com/product/claude-code),
    ejecuta `claude` una vez en una terminal e inicia sesión. DriloBoard no
    guarda ninguna clave ni necesita nada más.
  - El **banco de frases** elegido en *Phrases* va como tabla de comentarios del
    ejercicio: cuando un punto coincide con una frase, Claude la usa casi literal, y
    el resto lo escribe con el mismo estilo.
  - Clic derecho en el botón → *Instructions, style example and model…*: pega un
    comentario que hayas redactado tú en formal (el del primer alumno, por
    ejemplo) y Claude copia su tono y su extensión, nunca su contenido. Marca la
    casilla de perfil por banco para guardar instrucciones y ejemplo de estilo
    propios para cada banco de frases (por asignatura o idioma). Ahí cambias
    también las instrucciones (por defecto: conservar exactamente el contenido,
    sin añadir, suavizar ni quitar nada) y el modelo (Sonnet).
  - Solo sale texto (el comentario, tus instrucciones, el ejemplo y las frases),
    a Anthropic, y solo al pulsar el botón; las imágenes, dibujos y notas nunca.
    Corre en segundo plano sin congelar la ventana; si editas el comentario o
    cambias de archivo mientras tanto, la respuesta se descarta. Revisa cada
    resultado antes de exportar: una frase dictada puede ser ambigua.
  - **En lote para varios archivos o una carpeta**: clic derecho sobre varios
    archivos o sobre una carpeta ▸ *Rewrite comments with Claude…* o *Translate
    comments…* procesa todos los comentarios escritos en una ventana con vista
    **antes / después**, te deja marcar cuáles aplicar y mete todos los cambios
    en un solo paso de `Ctrl+Z`.
  - Las preferencias van en `redaccion.json`, junto a `biblioteca.json`. En
    Windows funciona igual si Claude Code está instalado y con la sesión iniciada.
  - Flujo típico: corriges el primer alumno y redactas tú su comentario en
    formal; lo pegas como ejemplo de estilo; con los siguientes, dictas, pulsas
    *Rewrite formally*, revisas y exportas el PDF como siempre.
- **Corregir con rúbricas**: una rúbrica es una tabla de **criterios**, cada uno con su
  peso y sus **niveles** (nombre, puntos y descriptor). Eliges un nivel por criterio y la
  nota de 0 a 10 sale sola: cada criterio aporta su peso por la fracción de sus puntos.
  - **Traer la rúbrica**: *Library ▸ Rubrics…* ▸ **Import from a file…** admite PDF, Word
    (.docx), Excel (.xlsx), imágenes o capturas de pantalla, texto, CSV y HTML;
    **Import pasted text…**, lo que copies del campus virtual. La lee **Claude** (con
    Claude Code y tu suscripción, igual que *Redactar*) y el resultado se abre en el
    editor: **repasa criterios, pesos y puntos contra el original** y corrige lo que haga
    falta antes de guardar. Solo sale el documento de la rúbrica, y solo al pulsar el
    botón; de tus alumnos, nada. Sin Claude: **New…** la crea a mano en el mismo editor
    y un `.json` exportado desde aquí entra tal cual. Un `.doc`, un Pages o un Google
    Doc: guárdalo como PDF.
  - **Asignarla**: botón **Rubric** bajo el comentario (`Ctrl+Shift+U`, o *View ▸
    Rubric…*). Arriba eliges la rúbrica y qué puntúa. Se pone en la carpeta de la clase
    y vale para todos sus alumnos. **Each file**: cada archivo tiene su nota. **Whole
    submission**: una sola nota para el alumno, tenga los archivos que tenga. Depende del
    ejercicio, así que cada carpeta lleva lo suyo (clic derecho en una carpeta ▸ *Rubric*
    para ponerla en cualquiera, también en la de un solo alumno). Si has añadido una
    carpeta y también otra de dentro (la clase y su *ENTREGA*), la rúbrica de la de fuera
    vale también para la de dentro.
  - **Puntuar**: un clic en un nivel de cada fila (otro clic lo quita). Con la ventana
    delante, `↑` `↓` eligen el criterio y `1`–`9` le dan ese nivel y pasan al siguiente.
    Con todos los criterios puntuados se pone la nota: en el archivo, como si la hubieras
    escrito, o en el alumno, donde sale junto al comentario general y como nota de su
    carpeta. Un alumno con nota de la entrega cuenta como corregido.
  - **Retocar y explicar**: la casilla *Grade* de la ventana cambia el resultado a mano
    (los niveles se quedan). **Add to the comment** escribe al final del comentario el
    nivel elegido en cada criterio con su descriptor (en el general, si es la entrega
    entera), listo para *Redactar* o para el PDF del alumno.
  - La ventana sigue al archivo en el que estás; en el visor grande la rúbrica se abre a
    la derecha de la imagen. Cada clic es un paso de `Ctrl+Z`. *Export grades and
    comments* añade el desglose por criterio (una columna en el CSV, unas líneas en el
    PDF y el Word) y una fila por cada entrega entera. Las rúbricas van en
    `rubricas.json`, junto a `biblioteca.json`; editar una rúbrica conserva lo ya
    puntuado, y la biblioteca exportada lleva sus rúbricas.
  - **En el PDF**: la rúbrica entra como una **tabla** (criterios en filas, niveles en
    columnas, el nivel elegido resaltado y la nota debajo), en su propia página apaisada justo
    después del archivo que puntúa, o tras la portada del alumno si puntúa la entrega entera.
    Sigue el ajuste *comentario* de la exportación.
- **Tiempo de corrección**: casilla **Time** arriba, junto a *Grades* (o
  *View ▸ Track marking time*). Viene apagado. Empieza a contar al hacer **clic o doble clic en un
  archivo**; si pasas a otro (con las flechas o en la ventana grande), el
  tiempo pasa a ese. **Tras 2 minutos sin tocar nada se para**, y cuenta solo
  hasta lo último que tocaste; al volver a tocar algo, sigue.
  - Abajo, el reloj: alumno (la carpeta), este archivo y el total del alumno.
    `⏸` lo pausa hasta el siguiente clic en un archivo. Un clic en `⏱` (o
    `Ctrl+Shift+T`, o *View ▸ Show the timer*) lo pliega en un icono para que
    no distraiga: sigue contando, con el punto rojo mientras cuenta.
  - *Library ▸ Marking time…*: el registro por alumno y por archivo, con el
    total, la media por alumno y lo de hoy. Puedes sumar o quitar minutos a
    un archivo (lo corregido en papel) y borrar tiempos. **Export…** lo guarda
    para analizarlo después, en cuatro formatos:
    - *Summary per student and file* (CSV): una fila por archivo y el total de
      cada alumno, con la nota y las horas en decimal.
    - *Every session* (CSV): una fila por sesión (día, hora de inicio y fin,
      minutos, cronometrada o a mano, nota). Lo mejor para tablas dinámicas.
    - *Report for Claude / Nexus* (Markdown): con propiedades de Obsidian
      (fechas DD-MM-AAAA) y tablas por alumno (media, mediana, mínimo y
      máximo), por día y por archivo, con las notas. Déjalo en la bóveda y
      pídele a Nexus o a Claude que lo analice.
    - *All the data* (JSON): todo, sesión a sesión.
  - Se guarda en `biblioteca.json`.
- **Nota media de la selección**: elige dos o más archivos y abajo, junto a
  los botones, sale la media y cuántos tienen nota (los que no, no cuentan);
  con el ratón encima, la más baja y la más alta.
- **Lo que no se entregó: archivos vacíos**. Si un alumno no entregó todo,
  botón derecho en su carpeta (o en uno de sus archivos) ▸ *Add empty file
  (not submitted)…* y ponle el nombre del trabajo que falta. Sale en su carpeta
  como una hoja *Not submitted*, lista para calificar: ponle un 0 (o lo que
  decidas) y la media de la carpeta lo cuenta, así que es la media real. No se
  escribe nada en el disco: el archivo vacío vive en la biblioteca, sale en los
  documentos de notas y en los PDF, y `Supr` (o *Delete empty file*) lo borra;
  `Ctrl+Z` lo trae de vuelta. Por MCP: `add_empty_file`.
- Sin nota se ve una raya: baja con la flecha por debajo de 0, o pulsa *Reset grade*
  (la flecha circular junto a la nota, bajo un visor) o la tecla `º`, que quitan la nota y dejan el
  comentario. *Clear* borra nota y comentario.
- La nota sale en la miniatura, abajo a la derecha: **roja** por debajo de 5,
  **ámbar** hasta el 7 y **verde** de ahí arriba. Un bocadillo indica que hay
  comentario; al dejar el ratón encima de la miniatura se lee entero. La vista
  previa y el visor grande ponen la nota y el principio del comentario en el pie.
- `Ctrl+Z` deshace notas y comentarios como todo lo demás (por pausas al
  escribir, no letra a letra), y viajan con *Export library…*. Al importar
  fundiendo, tu nota y tu comentario no se pisan: solo se rellena lo que falte.
- **Desde el reproductor**: con la vista previa, la nota y el comentario se
  escriben en la columna derecha. El visor grande lleva debajo de la imagen su
  barra de nota y comentario, que sigue al archivo que ves (también al pasar con
  `←` `→`). Su botón *Grade* la muestra u oculta, y se recuerda; `N` la abre y
  te lleva a la nota. Escribir en ella no pasa de imagen ni reproduce.
- **Estadísticas de clase**: *Library ▸ Class statistics…* muestra el resumen de
  las carpetas en vista: alumnos y archivos corregidos, media, mediana, mínima,
  máxima, aprobados y suspensos, un histograma visual de notas, el desglose por
  criterios de rúbrica y un botón para exportar un **CSV para campus virtual
  (LMS)** con una fila por alumno.
- **Detectar duplicados o imágenes parecidas**: *Library ▸ Find duplicate /
  similar files…* compara las imágenes de la vista actual por huella perceptual
  (`dHash`) con umbral ajustable, agrupa las copias idénticas o casi iguales y
  permite seleccionarlas o quitarlas de DriloBoard.
- **Exportar a un documento**: *Library* ▸ *Export grades and comments…* (o
  *Export to a document…* debajo del panel). Entran los archivos **que ves en la
  rejilla** y que tienen nota o comentario, en el mismo orden, además del
  comentario general del alumno, su nota de entrega entera y el desglose de
  rúbrica; elige el formato al guardar:
  - **PDF con miniaturas**: para leer o imprimir, con la media arriba.
  - **Hoja de cálculo (CSV)**: carpeta, archivo, nota, comentario y ruta, una
    fila por archivo. Con el sistema en español usa `;` y coma decimal, que es
    lo que espera Excel.
  - **Word (.docx)**: como el PDF, pero editable.
- **Ocultarlas**: quita la casilla *Grades* (junto a *Names*), o *View* ▸
  *Show grades and comments*, o `Ctrl+G`. Desaparecen de las miniaturas, los
  bocadillos, el pie de la vista previa, el visor grande y el panel; útil para
  proyectar en clase. No se borra nada: al volver a marcarla salen igual. Se
  recuerda al cerrar.
- **Corregir a ciegas**: marca la casilla *Blind* (junto a *Names*), o *View* ▸
  *Blind marking (hide file names)*, o `Ctrl+B`, y no se ve el nombre de ningún
  archivo en ninguna parte: ni bajo las miniaturas, ni en el pie de la vista
  previa y del visor grande, ni en el panel de nota, ni en el título del
  editor, ni en los bocadillos y avisos. Así el nombre del alumno no te
  condiciona al poner la nota. La pestaña *General* de la caja del comentario
  tampoco dice de quién es. No se renombra nada, y no cambian los nombres
  de las **carpetas** en la lista de carpetas ni lo que exportas (el PDF o el CSV de notas sí lleva los
  nombres, porque es para saber después de quién es cada nota). Se recuerda al
  cerrar: la próxima vez arranca en modo ciego hasta que lo quites.

![Poniendo nota a un GIF desde el visor grande, con un tramo en bucle sobre la barra de fotogramas](docs/grades.png)

## Ver en Ateneo cómo va cada corrección

Ateneo, el planificador de clases, dice en cada tarea de corregir cuántas
entregas llevas, para no llevar la cuenta en dos sitios. En DriloBoard no hay
nada que encender: deja las cifras de cada carpeta de clase (la que tiene una
subcarpeta por alumno) en `avance.json`, junto a la biblioteca. También puede
leerlo una hoja de cálculo u otro programa; en *Detalles* está lo que lleva.

1. **Añade la carpeta de la clase** a DriloBoard, como siempre, y corrige.
   - Una entrega está **empezada** en cuanto tiene una nota, un comentario, una
     edición o un dibujo, o un minuto de tiempo de corrección.
   - Está **hecha** cuando su carpeta tiene la marca, que se pone sola la primera
     vez que todos sus archivos tienen nota (o la pones tú).
   - Si marcas también la carpeta de la clase, la corrección entera cuenta como
     terminada.
2. **Enlázala en Ateneo**, una vez por ejercicio y grupo. La tarea de corregir, y
   también *Plan del curso → Ejercicios*, pregunta «¿Su carpeta de DriloBoard
   es…?»: **Sí, enlazarla**, **Otra…** o **No** (ese grupo no se corrige aquí).
   Para cambiarlo después, botón derecho → *DriloBoard*.
3. **Mira la tarea**: entregas empezadas y hechas, el tiempo que llevas y lo que
   llevará el resto. **Abrir** trae esa carpeta a DriloBoard, y la abre si estaba
   cerrada. Cuando está terminada, *Corregir ejercicios* pregunta «¿lo marcas?»:
   el check lo pones tú.

Para que salga todo:

- El **tiempo**, y con él el cálculo de lo que falta, necesita la casilla
  **Time** de arriba.
- **Abrir** entra por la misma puerta que un asistente de IA: deja marcada *Let AI
  assistants control DriloBoard on this computer* (*Help* → *Connect an AI
  (MCP)…*). Viene marcada.
- «⚠ Además, 2 sin nada que ver» son entregas en las que DriloBoard no encuentra
  nada que enseñar, casi siempre un `.zip` sin descomprimir. No cuentan entre las
  entregas hasta que las descomprimes.

## Sincronizar entre ordenadores

Corrige en uno y sigue en el otro, sin exportar ni importar nada. Menú
**Library** ▸ *Sync between computers…*, **en cada ordenador**:

1. Marca las **carpetas de la nube** donde están las entregas (OneDrive, Google
   Drive, Dropbox…). Salen solas las que encuentra; *Add a folder…* añade otra.
2. Deja puesta *Sync this computer* y pulsa **Apply**.

A partir de ahí va solo: lo tuyo se sube unos 15 segundos después de tu último
cambio y al cerrar, y lo del otro entra en cuanto la nube lo baja (si estás
escribiendo, espera a que pares). **Antes de cambiar de ordenador, deja que la
nube termine de subir.**

- **Qué viaja**: notas, comentarios (también el general), ediciones y dibujos,
  anotaciones de vídeo, rúbricas y lo puntuado, tiempo de corrección, carpetas,
  carpetas virtuales y sus colores, categorías, lo quitado, lo *Not submitted*,
  las carpetas corregidas y los bancos de frases. **Qué no**: el tema, el tamaño
  de la ventana, los atajos, la clave de DeepL y los ajustes de *Rewrite formally*.
- **Cómo**: en cada nube queda una carpeta `DriloBoard sync` con un archivo por
  ordenador. Cada uno escribe solo el suyo, así que no se pisan. **Lo de una nube
  no pasa a otra**; las frases, las rúbricas y los nombres de categorías y
  carpetas virtuales, que no son de ninguna, van en todas. Las entregas no se tocan.
- **Si cambias lo mismo en los dos** sin que se hayan visto, gana lo más reciente
  y la otra versión queda en *Replaced versions*, con **Put this one back**. La
  nota y el comentario van por separado, y cada fotograma anotado también. Un
  borrado nunca gana a un cambio que no había visto.
- **La primera vez** se juntan las dos bibliotecas, sin borrar nada.
- `Ctrl+Z` deshace lo tuyo, no lo que llegó del otro. Antes de que entre algo se
  guarda una copia, `backups/before-sync-…json`. Si restauras una copia vieja o
  la biblioteca se daña, lo que falte se recupera de la nube.
- Lo que esté **fuera** de las nubes marcadas se queda solo en ese ordenador; el
  diálogo te dice cuántos archivos son.

## Importar y exportar la biblioteca

Menú **Library** ▸ *Export library…* guarda en un archivo `.driloboard` **toda
la información que has ido creando**: carpetas, carpetas virtuales y colores de
carpeta, categorías con su anidamiento, qué imagen está en cada una, las
ediciones con sus dibujos, las notas y los comentarios (también el comentario
general de cada alumno), los archivos *Not submitted*, los quitados, las
carpetas marcadas como corregidas, los arcos y trayectorias de vídeo y el tiempo
de corrección. Las imágenes no van dentro — solo la clasificación.

**Las rutas se guardan relativas a una carpeta raíz común**, así que el archivo
sirve en otro ordenador o después de mover las imágenes de sitio. Al importar,
si esa carpeta no existe aquí, DriloBoard te pregunta dónde están ahora y
reapunta la clasificación entera de un golpe.

*Import library…* te deja elegir:

- **Replace** — sustituye lo que tengas por lo del archivo.
- **Merge** — funde ambos. Las categorías con el mismo nombre se juntan en vez
  de duplicarse, y **tus ediciones no se pisan**: si una imagen ya tenía la
  tuya, se conserva y el resumen te dice cuántas se saltaron. Tampoco se pisa tu
  comentario general de un alumno.

El tiempo de corrección y las carpetas corregidas se suman siempre, también con
*Replace*, e importar dos veces el mismo archivo no duplica el tiempo.

Si alguna imagen clasificada no aparece donde dice el archivo, se te avisa pero
**no se borra de su categoría**: quizá sea un disco externo que no está
enchufado ahora.

Todo esto se deshace con `Ctrl+Z` como cualquier otra cosa.

Para qué sirve en la práctica: llevarte la clasificación de casa al instituto,
tener una copia de seguridad de las horas de clasificar, o pasarle a un
compañero tu organización de un tema para que la use con sus propias copias de
las imágenes.

## Editar imágenes

**La edición es no destructiva: tus archivos originales nunca se tocan.** Lo
que se guarda en `biblioteca.json` es una receta por imagen (recorte, giro,
volteo, ajustes), que se aplica al vuelo a la miniatura y a la vista previa.
Cualquier edición se puede deshacer en cualquier momento, incluso semanas
después.

![El editor, con una lámina enderezada unos grados y anotada](docs/editor.png)

- **Editor** (botón *Edit…*, tecla `E`, o clic derecho ▸ *Edit*):
  - Rotar 90° a izquierda o derecha, voltear en horizontal y en vertical.
  - **Girar los grados que quieras** con *Angle*: deslizador, o el valor
    exacto en la casilla (positivo, en el sentido del reloj; `0 °` lo quita).
    Mientras giras aparece una **rejilla** para enderezar a ojo, y todo el
    giro cuenta como un solo paso de deshacer. Las esquinas que quedan al
    descubierto son transparentes (blancas al exportar a JPG); recorta
    después para quitarlas. Si ya había recorte, sigue centrado en el mismo
    punto de la imagen, y los dibujos giran con ella.
  - **Recortar**: elige *Crop* y arrastra un rectángulo sobre la imagen.
    Puedes volver a recortar sobre el resultado, y *Remove crop* devuelve
    el encuadre completo. El recorte se guarda en coordenadas del original,
    así que girar después no lo estropea. **Ampliar el encuadre**: arrastra
    el rectángulo más allá de los bordes de la imagen y el lienzo crece, con
    un margen transparente, blanco o negro (selector *Margin*).
  - **Ampliar el lienzo por un lado**: *Extend canvas* añade los píxeles que
    digas por la derecha, la izquierda, arriba, abajo o por los cuatro lados
    (el lado tal como lo ves, con el giro puesto), del color de *Margin*. Se
    puede dibujar en lo añadido, y *Remove crop* lo quita.
  - **Dibujar directamente en la vista previa**: con *Preview below* puesto,
    la imagen elegida se edita ahí mismo. Las herramientas de dibujo van a su
    izquierda, las capas a su derecha y los ajustes de imagen, el zoom y
    *Mirror* en la barra de abajo. **Clic derecho** en cualquiera de esas tres
    zonas abre una lista con casillas: marca lo que quieras en ella (se trae
    de donde estuviera) y desmarca lo que no uses; se recuerda. Lo hecho se
    guarda al pasar a otro archivo, como un paso de deshacer. `Ctrl+Z` deshace
    en el editor mientras trabajas en él, y en la biblioteca si estás en las
    miniaturas. Los vídeos, los GIF y la comparación se ven como antes. El
    doble clic, `E` o *Edit…* siguen abriendo el editor en su ventana.
  - **Tamaño, opacidad y dureza como en Krita**: barras con el valor dentro
    (arrastra, haz clic donde quieras o doble clic para teclear el número; la
    rueda sube de uno en uno). `[` y `]` cambian el tamaño y `{` y `}` la
    dureza. El pincel se ve como un aro sobre la imagen, con otro punteado
    dentro donde empieza la dureza. El **color** es un solo cuadro: al pulsarlo
    se abre la paleta, los últimos usados y *More colours...*.
  - **Smoothing**, la estabilización del trazo, para el lápiz, el rotulador
    y la goma: con 0 el trazo sigue a la mano tal cual; al subirlo, el pincel
    va detrás del puntero como tirado por un hilo (se ve el hilo mientras
    dibujas) y la línea sale limpia. Se recuerda.
  - En la vista previa, los controles de debajo del lienzo (girar, voltear,
    brillo, zoom, espejo…) van en una fila propia a todo el ancho, para que
    no quede ninguno fuera de la vista.
  - Brillo, contraste y blanco y negro.
  - **Dibujar encima**, estilo Recortes de Windows: *Pen*, *Highlighter*
    (grueso y transparente, deja ver lo de debajo), *Line*, *Arrow*,
    *Rectangle*, *Ellipse* y *Text* (pinchas y escribes).
    - **Diez colores** a un clic: los ocho del arcoíris (rojo, naranja,
      amarillo, verde, cian, azul, añil y violeta) más blanco y negro. El
      botón `…` abre el selector completo si necesitas otro. Al lado, el
      grosor.
    - El pincel llega a **200** de tamaño.
    - **Eraser** (la goma): borra lo dibujado en la **capa elegida**, con el
      tamaño y la dureza del pincel. La foto de debajo nunca se toca.
      **Remove stroke** quita el trazo entero sobre el que pinchas.
    - Con el **botón central** del ratón te mueves por la imagen, con
      cualquier herramienta. `Ctrl+Z` y rehacer no cambian el zoom.
    - Los dibujos se guardan en coordenadas del original, así que **siguen a
      la imagen**: si luego rotas o recortas, se rotan y se recortan con ella.
    - Van al final de la receta, por eso un rotulador rojo sigue rojo aunque
      pongas la imagen en blanco y negro.
    - `Ctrl+Z` deshace trazo a trazo. *Clear drawings* los quita todos (y
      también se deshace).
    - **Capas** (panel *LAYERS* a la derecha del editor): la de arriba de la
      lista queda encima. Lo que dibujas va a la **capa elegida**; sin
      ninguna elegida, el primer trazo crea una. **+** añade una capa vacía
      (`Ctrl+Shift+N`); doble clic la renombra. Con Cmd o Mayús eliges
      **varias**: el ojo (las ocultas no salen al exportar ni en los PDF),
      *Opacity*, *Hardness*, las flechas (`Ctrl+]` / `Ctrl+[`), **fundir**
      (`Ctrl+E`) y la papelera (o `Supr`) valen para todas; el botón del bote
      de pintura les pone el color elegido. Sobre una capa de color o una
      guía se dibuja en una capa nueva encima. Las correcciones de antes se
      abren con un dibujo por capa, igual que se veían.
    - **Opacity** y **Hardness**, junto a *Size*: la opacidad y la dureza
      del siguiente trazo. Con menos dureza el borde se difumina como un
      aerógrafo (el centro sigue sólido). En el panel de capas se cambian las
      dos para el dibujo elegido.
    - **Colour layer**: tapa la imagen con el color elegido, a medias
      transparente, como una capa más. Dibuja encima para que tus marcas
      resalten; su opacidad (o esconderla) va en el panel de capas.
    - **Composition**: añade una guía de composición sobre el encuadre final
      (después de recortar o girar), ajustada a su proporción: regla de los
      tercios, centro, diagonales, rejilla áurea (phi), simetría dinámica
      (diagonales y recíprocas), triángulos áureos y espiral áurea en sus
      cuatro orientaciones. Toma el color y el grosor elegidos y es una capa
      más: ocúltala, cámbiale el color o la opacidad, o bórrala. Mientras se
      vea, sale también al exportar y en el PDF, para que el alumno la vea.
    - *Select and move* (el puntero): pincha un dibujo para elegirlo y
      arrástralo. Con uno elegido, un clic en un color se lo cambia; doble
      clic en un texto para corregirlo.
  - *Move and zoom* es el modo normal: arrastrar y hacer zoom sin pintar nada.
  - **Tamaño de salida** en píxeles, con proporción bloqueada si quieres.
    Recortar recalcula el tamaño, porque el que hubiera era para el encuadre
    anterior.
  - *Reset all* deja la imagen como estaba.
  - **Zoom**: deslizador, botones `−` / `+`, rueda del ratón, o `Ctrl` `+` /
    `Ctrl` `−`. *Fit* (tecla `0`) encaja la imagen en la ventana; *100 %*
    pone un píxel de la imagen final en un píxel de pantalla. Mover el brillo
    o el contraste no te cambia el zoom; rotar o recortar sí reencuadra,
    porque cambia la imagen.
  - El editor **abre al instante con una copia reducida y carga el original
    entero por detrás**. Mientras tanto el pie pone «afinando…»; en cuanto
    llega, lo que ves pasa a ser nítido aunque amplíes al 800 %, y el zoom no
    da un salto al cambiarse. Con imágenes de más de 80 megapíxeles se
    trabaja sobre una versión reducida, para no agotar la memoria.
  - **`Ctrl+Z` deshace** paso a paso dentro del editor (`Ctrl+Y` o
    `Ctrl+Mayús+Z` rehace). Un arrastre completo de un deslizador cuenta como
    un solo paso, no como cien.
- **Ediciones rápidas sin abrir el editor**: clic derecho ▸ *Edit* ▸ rotar o
  voltear. Se aplican a **todas las imágenes seleccionadas** de golpe, útil
  para enderezar una tanda de fotos. En el mismo menú, **Copy edit** copia la
  receta de una imagen y **Paste edit** o **Paste adjustments only** la pega
  sobre una o varias imágenes seleccionadas en un solo paso de `Ctrl+Z`.
- Las imágenes editadas llevan un **marco verde** en la rejilla, para que
  sepas que lo que ves no es lo que hay en el archivo.
- **Exportar** (botón *Export…*): eliges una carpeta y se escriben ahí las
  copias ya editadas, a resolución completa, con el nombre original. Nunca se
  pisa un archivo que ya exista — se numera. Esto es lo que te llevas a la
  presentación. El editor tiene además *Export a copy…* para una sola.
  El botón **Export PDF** exporta en un clic, sin preguntar nada: **un PDF por
  alumno**, con el nombre `CarpetaDeClase_Alumno_feedback.pdf`, guardado en la
  carpeta de la clase. La flecha de al lado abre las otras salidas (*PDF, one
  image per page* e *Images with the edits applied*, que van a
  `CarpetaDeClase_edited`), y la **rueda** junto a cada opción cambia sus
  ajustes: nombre (`{folder}`, `{student}`), dónde guardar, si sustituye o
  numera, qué va debajo (nombre, nota, comentarios), la original junto a la
  editada y *Smaller file size*. Se recuerdan.
  Los **vídeos** también entran: una página por cada fotograma que hayas
  dibujado o comentado (con el dibujo encima y el comentario debajo) o, si el
  vídeo no tiene anotaciones, su **primer y último fotograma**.
- **Un PDF por alumno**: el botón **Export PDF** (también en el botón derecho y
  en *Library*). Elige la carpeta de la clase, con una subcarpeta por alumno.
  Si el alumno tiene nota de entrega entera,
  comentario general o desglose de rúbrica, se añaden en una **portada** al
  principio de su PDF. Una barra de progreso muestra el avance y permite
  cancelar a mitad. Lleva todo lo que tenga dentro (también lo que esté en
  carpetas más hondas, como `intento_1`). Si hay varios archivos seleccionados,
  solo van esos. Si el PDF ya existe, se sustituye (se cambia en la rueda).

## Plegar las columnas laterales y redimensionar

La tira fina en el borde de la columna de carpetas y de la de búsqueda y
categorías la pliega (otro clic la devuelve con el ancho que tenía); *View* y
`Ctrl+Shift+L` / `Ctrl+Shift+R` hacen lo mismo, y se recuerda. La ventana se puede
hacer mucho más pequeña: las casillas y los botones bajan de línea y las columnas
laterales llevan scroll si no caben.

## Tamaño de la interfaz

*View* ▸ *Interface size* escala la ventana, los menús y los diálogos del 75 %
al 200 %, para portátiles pequeños o monitores grandes. DriloBoard se reinicia
solo para aplicarlo (guarda antes la biblioteca) y recuerda el tamaño. La ventana
nunca se abre más grande que la pantalla.

## Tamaño de los botones de reproducción

Los botones de debajo de un vídeo, un GIF o un sonido (reproducir, pasar
fotogramas, fotogramas clave, bucle, papel cebolla, *Annotate*, volumen) tienen
su propio tamaño: el 120 % de entrada. Se cambia en *Settings* ▸ *Size* ▸
*Playback buttons* (del 100 % al 200 %), o arrastrando el **tirador** de cuatro
puntitos que hay encima de la barra del vídeo, sobre la barra de tiempo: hacia
arriba, más grandes; hacia abajo, más pequeños; doble clic, el tamaño de
siempre. Cambia al momento, sin reiniciar, en la vista previa y en la ventana
grande, y se recuerda en este ordenador (va en `interfaz.json`).

## iPad y Apple Pencil

Con el iPad como pantalla del Mac (Sidecar), arrastra a él la ventana de
DriloBoard, o solo el editor en su ventana propia. En *Settings* ▸ *iPad and
Apple Pencil* hay cuatro cosas, que valen al momento (sin reiniciar) y se
recuerdan en este ordenador (`interfaz.json`):

- **Touch-size controls** (mandos grandes): la ventana que está en el iPad pasa a
  tener botones, casillas, barras, barras de desplazamiento, filas y menús más
  grandes, para acertar con el dedo; al volver a la pantalla del Mac queda como
  siempre. *Always* los pone en todas partes (también si no reconoce el iPad) y
  *Never* los quita. En esas ventanas **un dedo mueve la imagen** y el
  **pellizco hace zoom** (vista previa, visor grande y editor), un toque en una
  barra lleva el mando ahí, y arrastrar un dedo sobre una barra o un desplegable
  desplaza la página en vez de cambiarle el valor. La rueda del ratón sigue
  siendo zoom.
- **Palm rejection** (la palma): mientras el Pencil toca la pantalla, está cerca
  de ella o se usó hace un segundo, lo demás que toque el iPad —la palma de la
  mano— no pulsa, no desplaza y no abre menús. Con *Only the Pencil taps*, en la
  pantalla donde usas el Pencil ni el dedo ni el ratón pulsan nunca (los dedos
  siguen desplazando y pellizcando) y la barra de abajo lo avisa si lo intentas.
  El ratón en las otras pantallas funciona siempre. Con una tableta de dibujo en
  una pantalla normal no se descarta nada.
- **Pencil pressure** (presión): el **Pen** del editor y el lápiz de anotar un
  vídeo pintan fino al apretar poco y gordo al apretar mucho; el tamaño elegido
  es el grosor al apretar a medias. Se guarda con el trazo (un valor por punto),
  así que sale igual al exportar, en los PDF y en los vídeos grabados. Los trazos
  hechos con el ratón, y los que ya tenías, siguen con grosor fijo.
- **Press and hold = right click**: el Pencil no tiene botón derecho; déjalo
  quieto un momento sobre una carpeta, una miniatura, una categoría o un botón y
  sale su menú. No mientras hay una herramienta de dibujo puesta (ahí, quedarse
  quieto es dibujar).

Con el dedo se puede tocar, desplazar y pellizcar; para **arrastrar** algo (una
miniatura a una categoría, una barra, un trazo) hace falta el Pencil, porque
macOS convierte el dedo que arrastra en desplazamiento.

## Tema oscuro o claro

El botón **Light / Dark** de arriba a la derecha, el menú *View* o `Ctrl+T`
cambian toda la aplicación, editor incluido. Se recuerda al cerrar; la
primera vez sigue al tema del sistema. El oscuro va al estilo de un programa de
montaje: grises neutros, los huecos entre paneles más oscuros, el visor casi
negro y controles planos y compactos.

## Ajustes

El botón **Settings** (junto a Light / Dark) o *View* ▸ *Settings* abre una
ventana donde cada cambio se ve al momento: el tema, el **color de acento**, el
**fondo de la vista previa y de las miniaturas** (negro, gris, blanco o el que
quieras), qué casillas, botones y partes de las columnas laterales **se ven**, lo
del **iPad y el Apple Pencil** y el tamaño de la interfaz. Esconder algo no borra nada, un filtro que escondes se
apaga y *Restore defaults* devuelve los colores originales y todo a la vista.

## Deshacer

`Ctrl+Z` deshace, `Ctrl+Y` (o `Ctrl+Mayús+Z`) rehace, y funciona en **toda la
ventana**, no solo al editar: ediciones, asignar y quitar imágenes de
categorías, crear, renombrar, borrar y anidar categorías, y añadir, quitar o
reordenar carpetas. Se guardan los últimos 40 pasos de la sesión.

- La barra de estado dice qué se ha deshecho («Undone: rotate right
  (12 images)»), para que no haya sorpresas.
- Borrar una categoría con subcategorías y deshacer las devuelve todas.
- La selección de imágenes se conserva al deshacer, para que puedas repetir
  sobre lo mismo.
- Las marcas A/B quedan fuera a propósito: deshacer una categoría no debería
  moverte la comparación que tenías montada.
- El historial es de la sesión: al cerrar el programa se pierde (lo hecho,
  no; eso está en `biblioteca.json`).

## Que la maneje una IA (MCP)

DriloBoard trae un servidor **MCP**: cualquier asistente que hable ese
protocolo (Claude Desktop, Claude Code, Cursor, VS Code, Codex, Gemini CLI…)
puede manejarla. *Help* → *Connect an AI (MCP)…* da las líneas ya hechas para
pegar en la configuración del asistente, con la ruta de **esa** copia de
DriloBoard:

```json
{
  "mcpServers": {
    "driloboard": {
      "command": "/ruta/a/DriloBoard.app/Contents/MacOS/DriloBoard",
      "args": ["--mcp"]
    }
  }
}
```

En Claude Code, de una vez:

```
claude mcp add driloboard -- /ruta/a/DriloBoard.app/Contents/MacOS/DriloBoard --mcp
```

(En Windows la orden es `DriloBoard.exe --mcp`; desde el código fuente,
`.venv/bin/python driloboard.py --mcp`.)

- **Trabaja sobre la ventana abierta**: ves las carpetas que elige, las notas
  que pone y lo que dibuja. Si DriloBoard estaba cerrada, se abre sola a la
  primera orden.
- **Qué puede hacer** (47 herramientas, con arranque instantáneo del puente
  `--mcp` sin cargar Qt ni NumPy): ver el estado y lo que hay en
  pantalla; listar carpetas, carpetas virtuales, archivos (con filtros por rango
  de nota, comentarios y estado de edición) y categorías; **mirar** una imagen con
  sus ediciones o los fotogramas de un vídeo (y una captura de la ventana);
  poner notas y comentarios a muchos archivos de una vez; el comentario
  general de un alumno; añadir archivos *Not submitted*; listar, crear, asignar
  y puntuar rúbricas; leer y añadir frases del banco; gestionar carpetas virtuales;
  marcar carpetas como corregidas; crear, renombrar,
  borrar y asignar categorías; quitar y recuperar archivos; girar, recortar,
  ajustar y copiar ediciones de imágenes; dibujar flechas, cajas, elipses, trazos
  y texto sobre una imagen o sobre un fotograma de un vídeo, con su comentario (y
  borrar fotogramas dibujados); fotogramas clave; comparar A/B en modo *Overlay*,
  *Side by side* o *Split wipe*; consultar las estadísticas de clase; exportar las
  notas (PDF, CSV, Word), un PDF de una selección o un PDF por alumno (también en
  modo compacto), la imagen editada, la revisión de un vídeo (PDF o MP4), el
  tiempo de corrección y la biblioteca `.driloboard`; deshacer y rehacer.
- **Todo se deshace**: cada cosa que hace es un paso de `Ctrl+Z`, como si la
  hubieras hecho tú. Tus archivos no se tocan, y al exportar nunca pisa un
  archivo que ya existe salvo que se lo digas; y el trabajo de un alumno, ni
  aunque se lo digas (el original, cualquier archivo de las carpetas de la
  biblioteca, lo que tenga notas o dibujos). Un vídeo se graba aparte y solo
  ocupa su nombre al terminar bien.
- **No abre nada a la red.** El asistente arranca `DriloBoard --mcp`, un
  puente sin ventana que habla con la app abierta por un socket local (una
  tubería con nombre en Windows) que solo puede usar tu usuario.
- **Interruptor**: en esa misma ventana, *Let AI assistants control
  DriloBoard on this computer*. Desmarcado, a todo contesta que está apagado.
- Con el **modo ciego** puesto, al asistente se le avisa de que no te diga
  nombres de archivos ni de alumnos (él sí los ve: son las rutas).
- **Desde otro ordenador**, por SSH: como el puente habla por la entrada y la
  salida estándar, un asistente que viva en otra máquina puede usar
  `ssh usuario@este-mac /ruta/a/DriloBoard.app/Contents/MacOS/DriloBoard --mcp`
  como orden del servidor MCP. Conviene darle una clave solo para eso y atarla
  a esa orden en `~/.ssh/authorized_keys`
  (`restrict,command="/ruta/a/…/DriloBoard --mcp" ssh-ed25519 AAAA…`): con esa
  clave no se puede abrir una terminal, solo hablar con DriloBoard. Hace falta
  «Sesión remota» activada y este Mac encendido y con tu sesión abierta.

## Detalles

- Se guarda solo: carpetas, categorías, ediciones, dibujos, tamaño de
  miniatura, tema y posición de la ventana. En `biblioteca.json`, junto al programa — cópialo y llevas contigo
  toda la clasificación.
- **Nada se pierde sin avisar.** Al primer guardado de cada sesión queda
  `biblioteca.json.bak`, la biblioteca tal como estaba al abrir, además de hasta
  5 copias históricas rotativas en `backups/`. Si `biblioteca.json` estuviera
  dañado, se aparta como `biblioteca.json.damaged-<fecha>` en vez de
  sobrescribirlo. Una carpeta que no está (el USB sin enchufar, OneDrive sin
  sincronizar) sale en gris como *not found* y conserva todo: al conectarla,
  *Refresh* (o *Relocate folder…* si cambió de ruta). En el editor, `Esc`,
  la X o *Cancel* preguntan antes de tirar lo dibujado.
- **`avance.json`: cómo va cada corrección, solo en cifras.** Junto a la
  biblioteca queda un archivo pequeño para que otros programas (Ateneo, una hoja
  de cálculo) digan cómo va una corrección sin abrir `biblioteca.json`, que
  lleva nombres, notas y comentarios. Tiene una entrada por cada carpeta
  principal con alumnos dentro: su ruta y su nombre, cuántas entregas hay
  (`submissions`), cuántas están empezadas (`started`: con cualquier marca tuya o
  un minuto de trabajo) y marcadas como hechas (`done`), si has marcado la
  carpeta entera (`finished`), los segundos que llevas, cuándo fue la última vez,
  el nombre de su rúbrica y `unseen`: las subcarpetas en las que DriloBoard no ve
  nada, como un `.zip` sin descomprimir, que no cuentan entre las entregas.
  **Nunca lleva el nombre de un alumno o de un archivo, una nota ni un
  comentario.** Se rehace al abrir DriloBoard y cada vez que cambia una cifra:
  se puede borrar sin miedo.
- Las miniaturas se cachean en la carpeta `cache\` del programa (en JPEG para
  fotos opacas y PNG cuando hay transparencia, vídeo o sonido). Se puede
  borrar sin miedo: se regenera sola.
- **Límites pensados para bibliotecas grandes** (constantes al principio de
  `driloboard.py`, por si quieres tocarlos):
  - `THUMB_RAM_MB = 256` — tope de miniaturas en memoria. Al pasarlo se van
    soltando las que hace más que no miras. Sin esto, recorrer 10.000
    imágenes a 420 px se comía más de 4 GB.
  - `THUMB_QUEUE_MAX = 400` — peticiones de miniatura en espera. Se atiende
    primero lo último pedido, que es lo que tienes delante, y se descartan las
    de lo que ya has dejado atrás. Sin esto, saltar al final de una carpeta
    grande te hacía esperar a que se generaran todas las de en medio.
  - `CACHE_MAX_MB = 500` — tope de la caché en disco. Se poda al arrancar, en
    segundo plano, empezando por lo más antiguo; si borra algo te lo dice en
    la barra de estado. Además, al cambiar una edición se borra al momento la
    miniatura de la versión anterior.
- Formatos: los que soporte Qt — jpg, png, gif, bmp, webp, tiff, svg…
- Respeta la orientación EXIF de las fotos.
