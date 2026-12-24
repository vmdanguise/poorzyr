import pytest

from voz_poorzyr.texto import corregir, desde_nombre, es_invento, partir, unir_trozos


@pytest.mark.parametrize("trozos, esperado", [
    (["cuando", "el personaje hable."], "cuando el personaje hable."),
    (["y la primera es.", "el modelo en Maya."], "y la primera es el modelo en Maya."),
    (["y entonces...", "seguimos."], "y entonces seguimos."),
    (["Termina aquí.", "Empieza otra."], "Termina aquí. Empieza otra."),
    (["¿Vienes?", "si puedes, avisa."], "¿Vienes? si puedes, avisa."),
    (["", "  hola  ", "\n"], "hola"),
    ([], ""),
])
def test_unir_trozos(trozos, esperado):
    assert unir_trozos(trozos) == esperado


@pytest.mark.parametrize("texto", [
    "", " . ", "Subtítulos realizados por la comunidad de Amara.org", "¡Gracias por ver el video!",
])
def test_inventos_de_whisper(texto):
    assert es_invento(texto)


@pytest.mark.parametrize("texto", ["Gracias.", "Sí.", "Gracias por ver el video que te mandé ayer."])
def test_frases_reales_no_se_descartan(texto):
    assert not es_invento(texto)


def test_corregir_solo_palabras_completas():
    assert corregir("Hola purcir, purcirena.", {"Purcir": "POORZYR"}) == "Hola POORZYR, purcirena."


def test_partir_no_pierde_texto_y_respeta_oraciones():
    texto = " ".join(f"Oración número {n}." for n in range(200))
    partes = partir(texto, 500)
    assert all(len(p) <= 500 and p.endswith(".") for p in partes)
    assert " ".join(partes) == texto


def test_partir_texto_corto_o_sin_espacios():
    assert partir("hola", 500) == ["hola"]
    assert partir("a" * 12, 5) == ["aaaaa", "aaaaa", "aa"]


@pytest.mark.parametrize("texto, esperado", [
    ("POORZYR, abre Houdini.", "POORZYR, abre Houdini."),
    ("Poorcir, abre Houdini.", "POORZYR, abre Houdini."),
    ("Poor Sir, abre Houdini.", "POORZYR, abre Houdini."),
    ("Porcir abre Houdini.", "POORZYR abre Houdini."),
    ("Hola, POORZYR, ¿me escuchas?", "Hola, POORZYR, ¿me escuchas?"),
    ("¿POORZYR, me escuchas?", "¿POORZYR, me escuchas?"),
    ("Sí, dale, Poorsir, hazlo.", "Sí, dale, POORZYR, hazlo."),
    ("Mirá, ya funciona. Poorzyr, abre Maya. Y luego Blender.", "POORZYR, abre Maya. Y luego Blender."),
    ("POORZYR.", "POORZYR."),
])
def test_se_envia_desde_que_se_le_nombra(texto, esperado):
    assert desde_nombre(texto, "POORZYR") == esperado


@pytest.mark.parametrize("texto", [
    "Mirá, está funcionando con la placa más chiquita.",
    "Ayer le pedí a POORZYR que abriera Maya.",
    "Hola, ¿me escuchas?",
    "Vale, sí, vamos.",
    "Valía la pena. Por si acaso. Pura salsa. Porque sí. Pobre. Poder.",
    "",
])
def test_lo_que_no_empieza_por_su_nombre_no_se_envia(texto):
    assert desde_nombre(texto, "POORZYR") is None
