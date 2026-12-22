import numpy as np

from src.domain.niveles import swings, swings_cercanos


def test_un_swing_alto_supera_a_las_velas_de_ambos_lados():
    alto = np.array([1.0, 2.0, 5.0, 2.0, 1.0, 1.5])
    bajo = alto - 0.5
    altos, bajos = swings(alto, bajo, 2)
    assert altos.tolist() == [False, False, True, False, False, False]
    assert not bajos.any()


def test_un_swing_necesita_las_velas_de_los_dos_lados():
    alto = np.array([5.0, 1.0, 1.0])
    altos, _ = swings(alto, alto - 1, 2)
    assert not altos.any()


def test_un_empate_no_es_swing():
    alto = np.array([1.0, 2.0, 5.0, 5.0, 1.0, 1.0])
    altos, _ = swings(alto, alto - 1, 2)
    assert not altos.any()


def serie():
    # swing alto 1.20 en i=3, swing alto 1.30 en i=8, swing bajo 0.90 en i=5; las dos últimas velas aún no los confirman
    alto = np.array([1.00, 1.05, 1.10, 1.20, 1.10, 1.00, 1.05, 1.10, 1.30, 1.10, 1.05, 1.02])
    bajo = np.array([0.95, 1.00, 1.05, 1.10, 1.00, 0.90, 1.00, 1.05, 1.15, 1.00, 1.00, 0.99])
    return alto, bajo


def test_hacia_arriba_devuelve_los_swings_altos_del_mas_cercano_al_mas_lejano():
    alto, bajo = serie()
    assert swings_cercanos(alto, bajo, True, 1.0, 0.0, 2, 100, 6) == [1.20, 1.30]


def test_hacia_abajo_devuelve_los_swings_bajos_bajo_el_precio():
    alto, bajo = serie()
    assert swings_cercanos(alto, bajo, False, 1.0, 0.0, 2, 100, 6) == [0.90]


def test_la_banda_descarta_los_niveles_demasiado_cerca():
    alto, bajo = serie()
    assert swings_cercanos(alto, bajo, True, 1.0, 0.25, 2, 100, 6) == [1.30]


def test_la_ventana_limita_hasta_donde_se_mira_atras():
    alto, bajo = serie()
    assert swings_cercanos(alto, bajo, True, 1.0, 0.0, 2, 5, 6) == [1.30]


def test_el_maximo_de_candidatos_corta_la_lista():
    alto, bajo = serie()
    assert swings_cercanos(alto, bajo, True, 1.0, 0.0, 2, 100, 1) == [1.20]
