from src.application.alertas import AlertasLimitadas, Nivel


class Recogidas:
    def __init__(self):
        self.avisos = []

    def avisar(self, nivel, componente, mensaje):
        self.avisos.append((nivel, componente, mensaje))


class Reloj:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def limitadas(ventana_s=600.0):
    destino, reloj = Recogidas(), Reloj()
    return AlertasLimitadas(destino, ventana_s, reloj), destino, reloj


def test_la_primera_alerta_pasa_tal_cual():
    a, destino, _ = limitadas()
    a.avisar(Nivel.ERROR, "ciclo", "MT5 no responde")
    assert destino.avisos == [(Nivel.ERROR, "ciclo", "MT5 no responde")]


def test_la_misma_alerta_no_se_repite_dentro_de_la_ventana_y_se_cuenta_en_la_siguiente():
    a, destino, reloj = limitadas()
    for t in (0.0, 10.0, 599.0):
        reloj.t = t
        a.avisar(Nivel.AVISO, "ciclo", "lento")
    reloj.t = 600.0
    a.avisar(Nivel.AVISO, "ciclo", "lento")
    assert [m for _, _, m in destino.avisos] == ["lento", "lento (repetida 2 veces más)"]


def test_la_ventana_cuenta_desde_la_ultima_emitida():
    a, destino, reloj = limitadas()
    for t in (0.0, 600.0, 900.0, 1199.0, 1200.0):
        reloj.t = t
        a.avisar(Nivel.AVISO, "ciclo", "lento")
    assert [m for _, _, m in destino.avisos] == ["lento", "lento", "lento (repetida 2 veces más)"]


def test_otro_nivel_componente_o_mensaje_es_otra_alerta():
    a, destino, _ = limitadas()
    for nivel, componente, mensaje in [(Nivel.AVISO, "a", "x"), (Nivel.ERROR, "a", "x"), (Nivel.AVISO, "b", "x"),
                                       (Nivel.AVISO, "a", "y")]:
        a.avisar(nivel, componente, mensaje)
    assert len(destino.avisos) == 4


def test_una_critica_nunca_se_limita():
    a, destino, _ = limitadas()
    for _ in range(3):
        a.avisar(Nivel.CRITICO, "cierres", "cierre no guardado")
    assert len(destino.avisos) == 3
