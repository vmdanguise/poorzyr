"""Saca de la malla de la mascota de Orca lo que dibuja el holograma y lo guarda en voz_valzyr/mascota.npz.

Solo hace falta si cambia el modelo: el programa lee el .npz ya hecho y no necesita Blender. Para repetirlo:
    uv venv --python 3.13 %TEMP%\\bpy
    uv pip install --python %TEMP%\\bpy\\Scripts\\python.exe bpy==5.3.1 numpy scipy
    %TEMP%\\bpy\\Scripts\\python.exe herramientas\\extraer_mascota.py ruta\\MODEL.fbx voz_valzyr\\mascota.npz

El modelo mira hacia -Y con la Z hacia arriba. Se «fotografía» la cabeza de frente y de lado (900 x 900 píxeles); sobre
esas fotos están marcados a mano unos pocos puntos de cada línea, y el trazo entre ellos sigue solo el relieve.
"""

import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import ConvexHull, cKDTree

PUNTOS = 2600
PIXELES, ENCUADRE = 900, 0.60  # tamaño de cada foto, en píxeles y en unidades del modelo
CENTRO = np.array([0.0, -0.012, 0.866])  # punto de la cabeza sobre el que gira el holograma
ESCALA = 0.205  # unidades del modelo que pasan a ser 1 en el holograma
FRENTE, LADO = 0.0, np.pi / 2
SALIENTE, HENDIDURA = 1, -1
# Giros para los que se calcula de antemano qué queda tapado; el programa interpola entre ellos.
GUINADAS, CABECEOS = np.linspace(-0.66, 0.66, 9), np.linspace(-0.32, 0.32, 5)

# Borde inferior de la cabeza visto de lado (píxeles): lo que queda por debajo es cuello y cuerpo.
CORTE = np.array([(0, 800), (212, 796), (240, 778), (345, 755), (595, 676), (900, 676)], float)

# nombre: (foto, relieve que sigue, puntos de paso). Las de frente se marcan en la mitad izquierda; todas se reflejan.
LINEAS = {
    "cristal": (FRENTE, HENDIDURA, [
        (450, 397), (410, 397), (385, 419), (337, 417), (315, 395), (205, 490), (220, 595), (270, 640), (335, 672),
        (390, 662), (450, 664)]),
    "visera": (FRENTE, SALIENTE, [(302, 360), (225, 395), (162, 495), (195, 620)]),
    "frente": (FRENTE, SALIENTE, [(450, 349), (400, 352), (370, 391), (337, 392), (310, 372)]),
    "menton": (FRENTE, SALIENTE, [(450, 715), (380, 700), (335, 710), (285, 700), (250, 660), (205, 617)]),
    "barbilla": (FRENTE, SALIENTE, [(450, 780), (380, 760), (337, 712)]),
    "emblema": (FRENTE, SALIENTE, [(450, 315), (415, 277), (342, 297)]),
    "mejilla": (FRENTE, SALIENTE, [(175, 635), (240, 685), (252, 717)]),
    "costura": (LADO, SALIENTE, [(95, 365), (200, 238), (410, 162), (622, 213)]),
    "sien": (LADO, SALIENTE, [(460, 368), (400, 362), (345, 400), (335, 450), (350, 510)]),
    "nuca": (LADO, SALIENTE, [(535, 395), (640, 388), (715, 480), (680, 570), (620, 590), (530, 575)]),
    "espalda": (LADO, HENDIDURA, [(605, 232), (520, 265), (470, 340), (468, 372)]),
}
# Cuernos y asa trasera, vistos de lado: de aquí hacia atrás y hacia arriba. Los cuernos se dibujan en vivo.
CUERNOS = (605, 325)
# Círculos vistos de lado: centro y radio en píxeles.
DISCO, PERNO = (447, 481), (374, 640)
CIRCULOS = [(DISCO, 83), (DISCO, 45), (DISCO, 29), (PERNO, 42), (PERNO, 28)]
LLANTA = [(-0.236, 97), (-0.212, 97)]  # cantos del disco: posición en X y radio en píxeles


def leer(ruta):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=ruta)
    objeto = next(o for o in bpy.data.objects if o.type == "MESH")
    malla = objeto.data
    malla.transform(objeto.matrix_world)
    malla.calc_loop_triangles()

    def columna(coleccion, campo, tipo):
        datos = np.empty(len(coleccion) * 3, tipo)
        coleccion.foreach_get(campo, datos)
        return datos.reshape(-1, 3)

    vertices = columna(malla.vertices, "co", np.float32).astype(float)
    normales = columna(malla.vertices, "normal", np.float32).astype(float)
    caras = columna(malla.loop_triangles, "vertices", np.int32)
    caras = caras[vertices[caras][:, :, 2].max(1) > 0.60]
    usados, caras = np.unique(caras, return_inverse=True)
    return vertices[usados], normales[usados], caras.reshape(-1, 3)


def a_pixeles(plano_x, z):
    return (plano_x / ENCUADRE + 0.5) * PIXELES, ((0.87 - z) / ENCUADRE + 0.5) * PIXELES


def foto(arbol, vertices, normales, caras, angulo):
    """Posición, normal y relieve (+ saliente, - hendidura) de la superficie visible en cada píxel."""
    derecha = np.array([np.cos(angulo), np.sin(angulo), 0])
    fondo = np.array([-np.sin(angulo), np.cos(angulo), 0])
    posicion = np.zeros((PIXELES, PIXELES, 3))
    cara = np.full((PIXELES, PIXELES), -1)
    rejilla = ((np.arange(PIXELES) + 0.5) / PIXELES - 0.5) * ENCUADRE
    for i, baja in enumerate(rejilla):
        for j, aparta in enumerate(rejilla):
            punto, _, indice, _ = arbol.ray_cast(derecha * aparta + [0, 0, 0.87 - baja] - fondo, fondo, 2.0)
            if punto is not None:
                posicion[i, j], cara[i, j] = punto, indice
    hay = cara >= 0
    normal = np.zeros_like(posicion)
    normal[hay] = interpolar(vertices, normales, caras[cara[hay]], posicion[hay])
    horizontal, vertical = gaussian_filter(normal @ derecha, 1.6), gaussian_filter(-normal[..., 2], 1.6)
    relieve = (np.gradient(horizontal, axis=1) + np.gradient(vertical, axis=0)) * hay
    suave = np.stack([gaussian_filter(normal[..., e], 6) for e in range(3)], -1)
    return posicion, suave, relieve, hay


def interpolar(vertices, normales, caras, puntos):
    a, b, c = (vertices[caras[:, e]] for e in range(3))
    area = lambda p, q, r: np.linalg.norm(np.cross(q - p, r - p), axis=1)  # noqa: E731
    pesos = np.stack([area(puntos, b, c), area(puntos, c, a), area(puntos, a, b)], 1) + 1e-15
    return unitarios((normales[caras] * pesos[:, :, None]).sum(1))


def unitarios(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


def seguir_relieve(relieve, paso):
    """Camino de píxeles que une los puntos de paso por donde el relieve es más marcado."""
    coste = 1 / (0.03 + (relieve * 9).clip(0, 1))
    camino = []
    for desde, hasta in zip(paso, paso[1:]):
        x0, y0 = np.minimum(desde, hasta) - 30
        x1, y1 = np.maximum(desde, hasta) + 30
        zona = coste[y0:y1, x0:x1]
        alto, ancho = zona.shape
        numero = np.arange(alto * ancho).reshape(alto, ancho)
        tramos = []
        for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
            a = numero[: alto - dy, max(0, -dx) : ancho - max(0, dx)].ravel()
            b = a + dy * ancho + dx
            tramos.append((a, b, (zona.ravel()[a] + zona.ravel()[b]) * np.hypot(dx, dy)))
        a, b, peso = map(np.concatenate, zip(*tramos))
        grafo = coo_matrix((peso, (a, b)), shape=(alto * ancho,) * 2).tocsr()
        inicio, fin = ((p[1] - y0) * ancho + p[0] - x0 for p in (desde, hasta))
        _, previo = dijkstra(grafo, directed=False, indices=inicio, return_predecessors=True)
        tramo = [fin]
        while tramo[-1] != inicio:
            tramo.append(previo[tramo[-1]])
        camino += [(n % ancho + x0, n // ancho + y0) for n in reversed(tramo)]
    return suavizar(np.array(camino, float))


def suavizar(camino, sigma=3.0, separacion=13.0):
    """Quita el escalón de los píxeles y reparte los puntos, sin mover los extremos."""
    liso = gaussian_filter1d(np.r_[2 * camino[:1] - camino[20:0:-1], camino, 2 * camino[-1:] - camino[-2:-22:-1]], sigma, axis=0)
    liso = liso[20:-20]
    recorrido = np.r_[0, np.hypot(*np.diff(liso, axis=0).T).cumsum()]
    paso = np.linspace(0, recorrido[-1], max(3, round(recorrido[-1] / separacion)))
    return np.column_stack([np.interp(paso, recorrido, liso[:, e]) for e in (0, 1)])


def levantar(imagen, camino):
    """De píxeles de la foto a puntos y normales sobre la malla."""
    posicion, normal, _, hay = imagen
    lejos = np.argwhere(hay)
    _, cual = cKDTree(lejos).query(camino[:, ::-1])  # si el píxel cae fuera de la silueta, el más próximo
    fila_columna = np.where(
        map_coordinates(hay.astype(float), camino[:, ::-1].T, order=1)[:, None] > 0.99, camino[:, ::-1], lejos[cual])
    muestrear = lambda mapa: np.column_stack(  # noqa: E731
        [map_coordinates(mapa[..., e], fila_columna.T, order=1) for e in range(3)])
    return muestrear(posicion), unitarios(muestrear(normal))


def circulo(centro, radio, n=30):
    t = np.linspace(0, 2 * np.pi, n + 1)
    return np.column_stack([centro[0] + radio * np.cos(t), centro[1] + radio * np.sin(t)])


def aplanar(puntos):
    """X de cada punto sobre el plano del aro, sin contar los que caen en un hueco o en un radio del disco."""
    yz1 = np.column_stack([puntos[:, 1:], np.ones(len(puntos))])
    fiables = np.ones(len(puntos), bool)
    for _ in range(4):
        plano, *_ = np.linalg.lstsq(yz1[fiables], puntos[fiables, 0])
        error = np.abs(yz1 @ plano - puntos[:, 0])
        fiables = error <= np.median(error) * 2 + 1e-5
    return yz1 @ plano


def a_holograma(puntos):
    p = (puntos - CENTRO) / ESCALA
    return np.column_stack([p[:, 0], p[:, 2], -p[:, 1]])


def girar_ejes(normales):
    return np.column_stack([normales[:, 0], normales[:, 2], -normales[:, 1]])


def sembrar(arbol, vertices, normales, caras, cristal):
    """Partículas repartidas sin amontonarse, más juntas donde hay relieve, solo en lo que se ve desde fuera."""
    azar = np.random.default_rng(11)
    aristas = np.concatenate([caras[:, [0, 1]], caras[:, [1, 2]], caras[:, [2, 0]]])
    salto, giro = vertices[aristas[:, 0]] - vertices[aristas[:, 1]], normales[aristas[:, 0]] - normales[aristas[:, 1]]
    curva = (salto * giro).sum(1) / ((salto**2).sum(1) + 1e-12)
    relieve = np.zeros(len(vertices))
    cuantas = np.bincount(aristas.ravel(), minlength=len(vertices))
    for i in range(7):
        suma = np.zeros(len(vertices))
        valor = [curva, curva] if i == 0 else [relieve[aristas[:, 1]], relieve[aristas[:, 0]]]
        for extremo in (0, 1):
            suma += np.bincount(aristas[:, extremo], valor[extremo], minlength=len(vertices))
        relieve = suma / cuantas
    relieve = (np.abs(relieve) / 160).clip(0, 1)

    a, b, c = (vertices[caras[:, e]] for e in range(3))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    elegidas = caras[azar.choice(len(caras), 260_000, p=area / area.sum())]
    u = np.sort(azar.random((len(elegidas), 2)), axis=1)
    pesos = np.column_stack([u[:, 0], u[:, 1] - u[:, 0], 1 - u[:, 1]])[:, :, None]
    puntos = (vertices[elegidas] * pesos).sum(1)
    normal = unitarios((normales[elegidas] * pesos).sum(1))
    marca = (relieve[elegidas] * pesos[:, :, 0]).sum(1)

    x_lado, abajo = a_pixeles(puntos[:, 1], puntos[:, 2])
    en_cabeza = abajo < np.interp(x_lado, *CORTE.T)
    x_frente, _ = a_pixeles(puntos[:, 0], puntos[:, 2])
    en_cristal = (puntos[:, 1] < -0.08) & dentro(np.column_stack([x_frente, abajo]), cristal)
    en_cuerno = (x_lado > CUERNOS[0]) & (abajo < CUERNOS[1])
    puntos, normal, marca = (v[en_cabeza & ~en_cristal & ~en_cuerno] for v in (puntos, normal, marca))

    rayos = unitarios(azar.normal(size=(14, 3)))
    visible = np.zeros(len(puntos))
    for i, (p, n) in enumerate(zip(puntos, normal)):
        for rayo in rayos:
            rayo = rayo if rayo @ n > 0 else -rayo
            visible[i] += arbol.ray_cast(p + n * 0.0015, rayo, 1.0)[0] is None
    fuera = visible >= 6
    puntos, normal, marca = puntos[fuera], normal[fuera], marca[fuera]

    cerca, lejos = 0.0005, 0.03
    while True:
        radio = (cerca + lejos) / 2
        elegidos = separar(puntos, radio * (1 - 0.62 * marca))
        if PUNTOS <= len(elegidos) < PUNTOS * 1.01:
            elegidos = azar.permutation(elegidos)[:PUNTOS]
            return puntos[elegidos], normal[elegidos], marca[elegidos]
        cerca, lejos = (radio, lejos) if len(elegidos) > PUNTOS else (cerca, radio)


def visibilidad(arbol, puntos, normales, holgura):
    """Para cada punto (coordenadas del modelo) y cada giro, si se ve o lo tapa otra parte de la cabeza."""
    ve = np.zeros((len(GUINADAS) * len(CABECEOS), len(puntos)), bool)
    salida = puntos + normales * holgura
    for k, (guinada, cabeceo) in enumerate((g, c) for g in GUINADAS for c in CABECEOS):
        # Dirección hacia quien mira: el eje Z del holograma, deshaciendo el giro.
        z = np.array([-np.sin(guinada) * np.cos(cabeceo), np.sin(cabeceo), np.cos(guinada) * np.cos(cabeceo)])
        ojo = np.array([z[0], -z[2], z[1]])
        for i in np.flatnonzero(normales @ ojo > -0.15):
            ve[k, i] = arbol.ray_cast(salida[i] + ojo * holgura, ojo, 2.0)[0] is None
    return np.packbits(ve, axis=1)


def envolventes(vertices):
    """Puntos de la envolvente convexa del casco, del disco y del perno: su contorno se dibuja en vivo."""
    x, abajo = a_pixeles(vertices[:, 1], vertices[:, 2])
    en_cabeza = abajo < np.interp(x, *CORTE.T)
    al_disco, al_perno = (np.hypot(x - c[0], abajo - c[1]) for c in (DISCO, PERNO))
    casco = en_cabeza & (al_disco > 125) & (al_perno > 68) & ~((x > CUERNOS[0]) & (abajo < CUERNOS[1]))
    a_un_lado = en_cabeza & (vertices[:, 0] > 0.16)
    piezas = []
    for cuales, separacion in ((casco, 0.018), (a_un_lado & (al_disco < 102), 0.012), (a_un_lado & (al_perno < 60), 0.01)):
        esquinas = vertices[cuales][ConvexHull(vertices[cuales]).vertices]
        piezas.append(a_holograma(esquinas[separar(esquinas, np.full(len(esquinas), separacion))]).astype(np.float32))
    return piezas


def separar(puntos, radios):
    """Recorre los candidatos en orden y descarta los que caen demasiado cerca de uno ya elegido."""
    arbol = cKDTree(puntos)
    libre = np.ones(len(puntos), bool)
    elegidos = []
    for i in range(len(puntos)):
        if libre[i]:
            elegidos.append(i)
            libre[arbol.query_ball_point(puntos[i], radios[i])] = False
    return np.array(elegidos)


def dentro(puntos, poligono):
    """Regla par-impar."""
    x, y = puntos.T
    cruces = np.zeros(len(puntos), int)
    for (x0, y0), (x1, y1) in zip(poligono, np.roll(poligono, -1, axis=0)):
        if y0 != y1:
            cruces += ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
    return cruces % 2 == 1


def main(origen, destino):
    vertices, normales, caras = leer(origen)
    arbol = BVHTree.FromPolygons(vertices.tolist(), caras.tolist(), all_triangles=True)
    fotos = {angulo: foto(arbol, vertices, normales, caras, angulo) for angulo in (FRENTE, LADO)}

    caminos, lineas = {}, {}
    for nombre, (angulo, signo, paso) in LINEAS.items():
        caminos[nombre] = seguir_relieve(signo * fotos[angulo][2], np.array(paso))
        lineas[nombre] = levantar(fotos[angulo], caminos[nombre])
    for i, (centro, radio) in enumerate(CIRCULOS):
        puntos, normal = levantar(fotos[LADO], circulo(centro, radio))
        puntos[:, 0] = aplanar(puntos)
        lineas[f"circulo{i}"] = puntos, np.tile([1.0, 0, 0], (len(puntos), 1))
    for k in range(5):  # radios del disco
        angulo = np.pi / 2 + k * 2 * np.pi / 5
        extremos = np.array(DISCO) + np.outer(np.linspace(48, 80, 4), [np.cos(angulo), np.sin(angulo)])
        lineas[f"radio{k}"] = levantar(fotos[LADO], extremos)[0], np.tile([1.0, 0, 0], (4, 1))
    for i, (x, radio) in enumerate(LLANTA):
        t = np.linspace(0, 2 * np.pi, 31)
        y0, z0 = ((DISCO[0] / PIXELES - 0.5) * ENCUADRE, 0.87 - (DISCO[1] / PIXELES - 0.5) * ENCUADRE)
        r = radio * ENCUADRE / PIXELES
        puntos = np.column_stack([np.full(31, -x), y0 + r * np.cos(t), z0 + r * np.sin(t)])
        lineas[f"llanta{i}"] = puntos, unitarios(np.column_stack([np.full(31, 0.8), np.cos(t), np.sin(t)]))

    # Une cada mitad con su reflejo: las que tocan el eje quedan de una pieza y las demás, por duplicado.
    trazos = {}
    for nombre, (puntos, normal) in lineas.items():
        puntos, normal = a_holograma(puntos), girar_ejes(normal)
        espejo = np.array([-1, 1, 1])
        if abs(puntos[0, 0]) < 0.02:
            puntos[0, 0] = 0
            trazos[nombre] = np.r_[(puntos * espejo)[:0:-1], puntos], np.r_[(normal * espejo)[:0:-1], normal]
        else:
            trazos[nombre], trazos[nombre + "_reflejo"] = (puntos, normal), (puntos * espejo, normal * espejo)

    # El cristal, como superficie lisa z(x, y): sobre ella van los ojos y la boca.
    media = caminos["cristal"]
    contorno = np.r_[media, np.column_stack([PIXELES - media[::-1, 0], media[::-1, 1]])]
    filas, columnas = np.mgrid[0:PIXELES:4, 0:PIXELES:4]
    en_cristal = dentro(np.column_stack([columnas.ravel(), filas.ravel()]), contorno)
    superficie = a_holograma(fotos[FRENTE][0][filas.ravel()[en_cristal], columnas.ravel()[en_cristal]])
    x, y, z = superficie.T
    curva, *_ = np.linalg.lstsq(np.column_stack([np.ones_like(x), x**2, y, y**2, x**2 * y, x**4]), z)
    print("cristal: error medio", np.abs(np.column_stack([np.ones_like(x), x**2, y, y**2, x**2 * y, x**4]) @ curva - z).mean())

    puntos, normal, marca = sembrar(arbol, vertices, normales, caras, contorno)
    semilla = a_holograma(puntos)
    casco, disco, perno = envolventes(vertices)
    nombres = list(trazos)
    del_modelo = lambda v: np.column_stack([v[:, 0], -v[:, 2], v[:, 1]])  # noqa: E731
    linea, linea_normal = (np.concatenate([trazos[n][k] for n in nombres]) for k in (0, 1))
    np.savez_compressed(
        destino,
        puntos=semilla.astype(np.float32),
        normales=(girar_ejes(normal) * 127).round().astype(np.int8),
        relieve=(marca * 255).round().astype(np.uint8),
        nombres=np.array(nombres),
        largos=np.array([len(trazos[n][0]) for n in nombres], np.int32),
        trazos=linea.astype(np.float32),
        trazos_normales=(linea_normal * 127).round().astype(np.int8),
        guinadas=GUINADAS.astype(np.float32),
        cabeceos=CABECEOS.astype(np.float32),
        puntos_a_la_vista=visibilidad(arbol, puntos, normal, 0.0012),
        trazos_a_la_vista=visibilidad(arbol, del_modelo(linea) * ESCALA + CENTRO, del_modelo(linea_normal), 0.004),
        curva_cristal=curva.astype(np.float32),
        casco=casco,
        disco=disco,
        perno=perno,
    )
    print(len(semilla), "partículas;", len(nombres), "trazos; envolventes:", len(casco), len(disco), len(perno))


if __name__ == "__main__":
    main(*sys.argv[1:3])
