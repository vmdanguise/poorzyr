import pytest

from voz_valzyr.texto import corregir, desde_nombre, es_invento, partir, unir_trozos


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
    assert corregir("Hola valsir, valsirena.", {"Valsir": "VALZYR"}) == "Hola VALZYR, valsirena."


def test_partir_no_pierde_texto_y_respeta_oraciones():
    texto = " ".join(f"Oración número {n}." for n in range(200))
    partes = partir(texto, 500)
    assert all(len(p) <= 500 and p.endswith(".") for p in partes)
    assert " ".join(partes) == texto


def test_partir_texto_corto_o_sin_espacios():
    assert partir("hola", 500) == ["hola"]
    assert partir("a" * 12, 5) == ["aaaaa", "aaaaa", "aa"]


@pytest.mark.parametrize("texto, esperado", [
    ("VALZYR, abre Houdini.", "VALZYR, abre Houdini."),
    ("Balcir, abre Houdini.", "VALZYR, abre Houdini."),
    ("Val Sir, abre Houdini.", "VALZYR, abre Houdini."),
    ("Valser abre Houdini.", "VALZYR abre Houdini."),
    ("Hola, VALZYR, ¿me escuchas?", "Hola, VALZYR, ¿me escuchas?"),
    ("¿VALZYR, me escuchas?", "¿VALZYR, me escuchas?"),
    ("Sí, dale, Valsir, hazlo.", "Sí, dale, VALZYR, hazlo."),
    ("Mirá, ya funciona. Valzyr, abre Maya. Y luego Blender.", "VALZYR, abre Maya. Y luego Blender."),
    ("VALZYR.", "VALZYR."),
])
def test_se_envia_desde_que_se_le_nombra(texto, esperado):
    assert desde_nombre(texto, "VALZYR") == esperado


@pytest.mark.parametrize("texto", [
    "Mirá, está funcionando con la placa más chiquita.",
    "Ayer le pedí a VALZYR que abriera Maya.",
    "Hola, ¿me escuchas?",
    "Vale, sí, vamos.",
    "Valía la pena. Baila salsa. Va a salir bien. Bolsa. Valor. Vas a ir.",
    "",
])
def test_lo_que_no_empieza_por_su_nombre_no_se_envia(texto):
    assert desde_nombre(texto, "VALZYR") is None
