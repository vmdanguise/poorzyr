"""Qué estado se muestra en cada momento. Sin Qt: lo usan la ventanita flotante y la consola."""

from __future__ import annotations

from dataclasses import dataclass

CIAN, VIOLETA, VERDE = "#35dcff", "#7c8cff", "#3dffb0"
ROJO, NARANJA, GRIS = "#ff4a55", "#ffa02e", "#7d95a8"
S_RESULTADO, S_IGNORADO, S_TEXTO = 4.4, 2.0, 12.0


@dataclass(frozen=True)
class Vista:
    """Lo que debe mostrar la interfaz en este instante."""

    titulo: str
    color: str
    ojos: str = "abiertos"  # abiertos, atentos, felices, apartados, cerrados
    cuenta_atras: float | None = None  # 1 = acaba de callar, 0 = frase cerrada
    trabajando: bool = False


def vista_actual(app, microfono, ahora: float) -> Vista:
    """Traduce el estado de la aplicación a lo que se enseña."""
    nombre = getattr(app, "nombre", "POORZYR")
    if not microfono.conectado:
        return Vista("SIN MICRÓFONO · REINTENTANDO", GRIS, ojos="cerrados")
    if microfono.silenciado:
        return Vista("MICRÓFONO SILENCIADO", ROJO, ojos="cerrados")
    if getattr(app, "en_llamada", False):
        return Vista("EN LLAMADA · NO ESCUCHO", GRIS, ojos="cerrados")
    if getattr(app, "bloqueado", False):
        return Vista(f"BLOQUEADO · DI «{nombre}, CLAVE …»", NARANJA, ojos="cerrados")
    if getattr(microfono, "pausado", False) or (getattr(app, "hablando", False) and not app.en_frase):
        return Vista("RESPONDIENDO EN VOZ ALTA", VERDE, ojos="felices")
    if app.en_frase:
        restante = app.segundos_para_cerrar / app.segundos_silencio_fin
        callado = restante < 1 - 0.4 / app.segundos_silencio_fin
        titulo = f"PAUSA · CIERRO EN {app.segundos_para_cerrar:.0f} S" if callado else "TE ESCUCHO"
        return Vista(titulo, VIOLETA, ojos="atentos", cuenta_atras=restante if callado else None)
    if getattr(app, "respondiendo", False):
        return Vista("MODO ACTIVO · PENSANDO", VIOLETA, trabajando=True)
    if app.ocupado:
        return Vista("PROCESANDO", VIOLETA, trabajando=True)

    ultimo = app.ultimo
    edad = ahora - ultimo.momento if ultimo else float("inf")
    if ultimo and ultimo.tipo in ("entregado", "prueba", "respondido") and edad < S_RESULTADO:
        titulo = {"entregado": f"ENTREGADO A {nombre}", "prueba": "PRUEBA · NO ENVIADO",
                  "respondido": "RESPONDIDO"}[ultimo.tipo]
        return Vista(titulo, VERDE, ojos="felices")
    if ultimo and ultimo.tipo == "bloqueado" and edad < S_TEXTO:
        return Vista("BLOQUEADO · POSIBLE INYECCIÓN", ROJO, ojos="apartados")
    if ultimo and ultimo.tipo == "confirmar" and edad < S_TEXTO:
        return Vista(f"¿CONFIRMAS? DI «{nombre}, CONFIRMO»", NARANJA, ojos="atentos")
    if ultimo and ultimo.tipo == "error" and edad < S_TEXTO:
        return Vista("NO SE PUDO ENTREGAR", NARANJA, ojos="apartados")
    if ultimo and ultimo.tipo == "ignorado" and edad < S_IGNORADO:
        return Vista(f"NO ERA PARA {nombre}", GRIS, ojos="apartados")
    if getattr(app, "en_modo_activo", False):
        return Vista("MODO ACTIVO · TE SIGO ESCUCHANDO", VIOLETA, ojos="atentos")
    if getattr(app, "exige_nombre", False):
        return Vista(f"MODO PASIVO · ESPERO «{nombre}»", CIAN)
    return Vista("ESCUCHANDO", CIAN)
