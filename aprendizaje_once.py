"""
Módulo de IA de ONCE Estadística: aprende sorteo a sorteo y propone un número
Autor: Luis Tranche Casado

Cómo funciona
  Para cada una de las 5 posiciones del número, varias "estrategias" dan una probabilidad
  a cada cifra (0-9) usando solo los sorteos anteriores:
    frecuencia histórica   la cifra que más ha salido desde el principio
    frecuencia reciente    la que más ha salido en los últimos 52 sorteos
    atrasada               la que lleva más tiempo sin salir
    transición             la que más ha salido después de la cifra del sorteo anterior
    repetición             la misma cifra que en el sorteo anterior
    azar                   todas iguales (10 % cada una)
  La IA las combina con pesos que aprende sola (algoritmo de "expertos" con pesos
  exponenciales, equivalente a un promedio bayesiano de modelos con olvido): después de
  cada sorteo, la estrategia que dio más probabilidad a la cifra que salió gana peso, y
  las que fallaron lo pierden. El número propuesto es la cifra más probable en cada posición.

Cómo se evalúa (con honestidad)
  - Recorre todo el histórico como si lo viviera: predice cada sorteo solo con los
    anteriores y anota lo que acierta. Así se mide su acierto real frente al azar.
  - Guarda cada número que propone antes del sorteo y lo comprueba cuando sale.
  - En el cupón se cobra por acertar las últimas cifras: se cuentan las terminaciones
    acertadas (1 cifra: azar 10 %; 2: 1 %; 3: 0,1 %...).
  En un sorteo limpio todas las cifras tienen la misma probabilidad y ninguna estrategia
  puede superar al azar: si la IA "no aprende nada", esa es la conclusión correcta.

No usa Qt: se puede probar aparte.
"""

import json
import math
from datetime import date
from pathlib import Path

RECENT = 52          # sorteos de la ventana "reciente"
FORGET = 0.995       # olvido de los pesos (≈ se fija más en los últimos ~200 sorteos)
SMOOTH = 1.0         # suavizado de las frecuencias (evita probabilidades 0)
NAMES = ["frecuencia histórica", "frecuencia reciente", "atrasada", "transición",
         "repetición", "azar"]
E = len(NAMES)
LOG10 = math.log(10)


def _norm(v):
    s = sum(v)
    return [x / s for x in v]


def _soft(scores, temp):
    m = max(scores)
    return _norm([math.exp((x - m) / temp) for x in scores])


class Learner:
    """Estado de aprendizaje de una posición: frecuencias, recencia, transiciones y pesos."""

    def __init__(self):
        self.count = [0] * 10
        self.recent = []                       # últimas cifras (ventana)
        self.last_seen = [None] * 10           # índice del último sorteo con esa cifra
        self.trans = [[0] * 10 for _ in range(10)]
        self.prev = None
        self.n = 0
        self.logw = [0.0] * E                  # pesos en escala logarítmica

    def experts(self):
        n = self.n
        hist = _norm([c + SMOOTH for c in self.count])
        rc = [0] * 10
        for d in self.recent:
            rc[d] += 1
        recent = _norm([c + SMOOTH for c in rc])
        gaps = [(n - s) if s is not None else n + 10 for s in self.last_seen]
        overdue = _soft([g / 10 for g in gaps], 1.0)
        if self.prev is None:
            trans = [0.1] * 10
            rep = [0.1] * 10
        else:
            trans = _norm([c + SMOOTH for c in self.trans[self.prev]])
            rep = [0.5 if d == self.prev else 0.5 / 9 for d in range(10)]
        return [hist, recent, overdue, trans, rep, [0.1] * 10]

    def weights(self):
        m = max(self.logw)
        w = [math.exp(x - m) for x in self.logw]
        return _norm(w)

    def mix(self, ex=None):
        ex = ex or self.experts()
        w = self.weights()
        return [sum(w[e] * ex[e][d] for e in range(E)) for d in range(10)], w

    def update(self, d, ex=None):
        ex = ex or self.experts()
        # aprende: cada estrategia gana peso según la probabilidad que dio a la cifra salida
        self.logw = [FORGET * lw + math.log(ex[e][d]) for e, lw in enumerate(self.logw)]
        self.count[d] += 1
        self.recent.append(d)
        if len(self.recent) > RECENT:
            self.recent.pop(0)
        self.last_seen[d] = self.n
        if self.prev is not None:
            self.trans[self.prev][d] += 1
        self.prev = d
        self.n += 1


def tail_matches(a, b):
    """Cifras acertadas desde el final (lo que cuenta en el cupón)."""
    k = 0
    for x, y in zip(reversed(a), reversed(b)):
        if x != y:
            break
        k += 1
    return k


def wilson(hits, n, z=1.96):
    """Intervalo de confianza del 95 % para una proporción."""
    if not n:
        return 0.0, 1.0
    p = hits / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


def run(draws):
    """Recorre el histórico aprendiendo y midiendo. draws: [(fecha o None, 'NNNNN')] en orden.
    Devuelve la propuesta para el próximo sorteo y las estadísticas de acierto."""
    pos = [Learner() for _ in range(5)]
    n_eval = 0
    loss = 0.0                       # pérdida logarítmica media por cifra (azar = ln 10)
    pos_hits = 0                     # cifras acertadas en su posición
    tail = [0] * 6                   # tail[k] = sorteos con al menos k cifras finales acertadas
    for _, num in draws:
        digits = [int(c) for c in num]
        if pos[0].n >= 20:           # evalúa antes de ver el resultado
            pred = []
            for p, d in enumerate(digits):
                ex = pos[p].experts()
                mix, _ = pos[p].mix(ex)
                pred.append(max(range(10), key=lambda k: (mix[k], -k)))
                loss += -math.log(mix[d])
            n_eval += 1
            pos_hits += sum(1 for a, b in zip(pred, digits) if a == b)
            k = tail_matches(pred, digits)
            for j in range(1, k + 1):
                tail[j] += 1
        for p, d in enumerate(digits):
            pos[p].update(d)

    # propuesta para el próximo sorteo
    number, conf, weights = [], [], []
    for lp in pos:
        mix, w = lp.mix()
        best = max(range(10), key=lambda k: (mix[k], -k))
        number.append(best)
        conf.append(mix[best])
        weights.append(w)
    avg_w = [sum(w[e] for w in weights) / 5 for e in range(E)]
    ll = loss / (5 * n_eval) if n_eval else None
    return {
        "number": "".join(map(str, number)), "conf": conf, "weights": weights, "avg_w": avg_w,
        "n_draws": len(draws), "n_eval": n_eval,
        "logloss": ll,                                         # azar: ln 10 = 2,3026
        "info_gain": (LOG10 - ll) / LOG10 if ll is not None else None,
        "pos_hit": pos_hits / (5 * n_eval) if n_eval else None,  # azar: 10 %
        "tail": tail,                                          # tail[1]/n_eval → azar 10 %
    }


# ─────────────────────────── REGISTRO DE PREDICCIONES REALES ───────────────────────────

class Journal:
    """Guarda cada número propuesto antes del sorteo y lo comprueba cuando sale."""

    def __init__(self, data_dir, game):
        self.file = Path(data_dir) / f"ia_{game}.json"
        try:
            self.items = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.items = []

    def save(self):
        self.file.write_text(json.dumps(self.items, ensure_ascii=False), encoding="utf-8")

    def record(self, last_date, number):
        """Apunta la propuesta para el sorteo que sigue a last_date (una por sorteo)."""
        if not last_date or any(x["after"] == last_date for x in self.items):
            return False
        self.items.append({"after": last_date, "pred": number, "made": date.today().isoformat(),
                           "draw": None, "actual": None, "tail": None, "pos": None})
        self.save()
        return True

    def check(self, draws):
        """Comprueba las propuestas pendientes con los sorteos ya descargados."""
        dated = sorted((d, n) for d, n in draws if d)
        changed = False
        for x in self.items:
            if x["actual"] is not None:
                continue
            nxt = next(((d, n) for d, n in dated if d > x["after"]), None)
            if nxt:
                x["draw"], x["actual"] = nxt
                x["tail"] = tail_matches(x["pred"], x["actual"])
                x["pos"] = sum(1 for a, b in zip(x["pred"], x["actual"]) if a == b)
                changed = True
        if changed:
            self.save()

    def summary(self):
        done = [x for x in self.items if x["actual"] is not None]
        pending = [x for x in self.items if x["actual"] is None]
        n = len(done)
        return {
            "n": n, "pending": pending[-1] if pending else None,
            "t1": sum(1 for x in done if x["tail"] >= 1), "t2": sum(1 for x in done if x["tail"] >= 2),
            "pos": sum(x["pos"] for x in done), "last": done[-6:][::-1],
        }
