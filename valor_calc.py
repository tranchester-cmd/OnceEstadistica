"""Valor esperado del cupón (sin Qt). Ver valor.py del escritorio."""

# (clave, descripción). La comprobación de cada clave está en matches().
CATS = [
    ("5s", "Cinco cifras y serie"),
    ("5", "Cinco cifras (otra serie)"),
    ("4p", "Cuatro primeras cifras"),
    ("4u", "Cuatro últimas cifras"),
    ("3p", "Tres primeras cifras"),
    ("3u", "Tres últimas cifras"),
    ("2p", "Dos primeras cifras"),
    ("2u", "Dos últimas cifras"),
    ("1p", "Primera cifra (reintegro)"),
    ("1u", "Última cifra (reintegro)"),
]

# Valores orientativos (comprobar con las bases vigentes). Cuponazo: según la ONCE, 6 millones
# al número y serie, 40.000 € al número en las otras series, 500 € a cuatro primeras/últimas,
# 50 € a tres, 6 € a dos y reintegro de 3 € a la primera y a la última cifra.
PRESETS = {
    "cuponazo": {"price": 3.0, "series": 135,
                 "prizes": {"5s": 6_000_000, "5": 40_000, "4p": 500, "4u": 500, "3p": 50, "3u": 50,
                            "2p": 6, "2u": 6, "1p": 3, "1u": 3}},
    # Sueldazo: primer premio 5.000 €/mes durante 20 años + 300.000 € (= 1.500.000 €).
    # El resto de categorías hay que rellenarlas con la tabla de premios vigente.
    "finde": {"price": 2.0, "series": 55,
              "prizes": {"5s": 1_500_000, "5": 0, "4p": 0, "4u": 0, "3p": 0, "3u": 0,
                         "2p": 0, "2u": 0, "1p": 0, "1u": 0}},
}


def matches(n, w="00000"):
    """Categorías (sin contar la serie) que cumple el número n frente al premiado w."""
    out = set()
    if n == w:
        out.add("5")
    for k in (4, 3, 2, 1):
        if n[:k] == w[:k]:
            out.add(f"{k}p")
        if n[-k:] == w[-k:]:
            out.add(f"{k}u")
    return out


def expected_value(prizes, series, accumulate):
    """Devuelve (premio medio por cupón, probabilidad de cobrar algo, detalle por categoría)."""
    total, any_prize = 0.0, 0.0
    detail = {k: 0.0 for k, _ in CATS}
    # Todos los números son simétricos: basta con compararlos con 00000
    for i in range(100_000):
        n = f"{i:05d}"
        m = matches(n)
        if not m:
            continue
        for with_serie in ((True, False) if "5" in m else (None,)):
            weight = 1.0
            cats = set(m)
            if with_serie is True:
                weight = 1 / series
                cats.discard("5")
                cats.add("5s")
            elif with_serie is False:
                weight = (series - 1) / series
            won = [(prizes.get(c, 0) or 0, c) for c in cats]
            won = [w for w in won if w[0] > 0]
            if not won:
                continue
            if accumulate:
                pay = sum(v for v, _ in won)
                for v, c in won:
                    detail[c] += v * weight / 100_000
            else:
                pay, c = max(won)
                detail[c] += pay * weight / 100_000
            total += pay * weight / 100_000
            any_prize += weight / 100_000
    return total, any_prize, detail
