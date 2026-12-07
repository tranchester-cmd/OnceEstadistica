"""
Núcleo de ONCE Estadística para Android: lectura de resultados, descarga del histórico de
juegosonce.es y estadística por posición. Sacado tal cual del programa de escritorio (sin Qt).
Autor: Luis Tranche Casado
"""

import html as htmlmod
import http.cookiejar
import json
import math
import ssl
import time
import urllib.parse
import urllib.request
import re
from datetime import date
from pathlib import Path

# https con los certificados de certifi: en Android Python no encuentra los del sistema
try:
    import certifi
    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except Exception:
    SSL_CTX = ssl.create_default_context()

GAMES = [("cuponazo", "Cuponazo (viernes)"), ("finde", "Sueldazo Fin de Semana")]
PRODUCT_GAME = {"VIE": "cuponazo", "DOM": "finde"}
HIST_URL = "https://www.juegosonce.es/historico-resultados-cupones-once"
FIRST_YEAR = 1996
REQUEST_PAUSE_S = 0.3

DATE_RE = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})\b|\b(\d{4})-(\d{2})-(\d{2})\b")
NUM_RE = re.compile(r"(?<![\d.,])\d{5}(?![\d.,])")
MONTHS = {m: i + 1 for i, m in enumerate(
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())}
TEXT_DATE_RE = re.compile(r"\b(\d{1,2})\s+de\s+(" + "|".join(MONTHS) + r")\s+(?:de\s+)?(\d{4})\b", re.I)


# ─────────────────────────── DATOS ───────────────────────────

def parse_results(text):
    """Devuelve [(fecha ISO o None, 'NNNNN')]. Toma el primer número de 5 cifras que
    aparece después de la fecha en la misma línea (así se evitan importes y series)."""
    out = []
    for line in text.splitlines():
        d, pos = None, 0
        m = DATE_RE.search(line)
        mt = TEXT_DATE_RE.search(line)
        try:
            if m and (not mt or m.start() <= mt.start()):
                if m.group(4):
                    y, mo, da = int(m.group(4)), int(m.group(5)), int(m.group(6))
                else:
                    da, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
                    y += 2000 if y < 100 else 0
                d, pos = date(y, mo, da).isoformat(), m.end()
            elif mt:
                d = date(int(mt.group(3)), MONTHS[mt.group(2).lower()], int(mt.group(1))).isoformat()
                pos = mt.end()
        except ValueError:
            d, pos = None, 0
        n = NUM_RE.search(line, pos)
        if n:
            out.append((d, n.group()))
    return out


class Store:
    def __init__(self, data_dir, game):
        Path(data_dir).mkdir(parents=True, exist_ok=True)
        self.file = Path(data_dir) / f"{game}.json"
        try:
            self.draws = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.draws = []

    def add(self, results, save=True):
        """Añade sin duplicar. Con fecha: una por fecha. Sin fecha: se añaden tal cual."""
        dated = {d for d, _ in self.draws if d}
        added = 0
        for d, n in results:
            if d and d in dated:
                continue
            self.draws.append([d, n])
            if d:
                dated.add(d)
            added += 1
        if save:
            self.save()
        return added

    def save(self):
        self.draws.sort(key=lambda x: x[0] or "")
        self.file.write_text(json.dumps(self.draws), encoding="utf-8")

    def clear(self):
        self.draws = []
        self.file.write_text("[]", encoding="utf-8")


# ─────────────────────────── DESCARGA AUTOMÁTICA ───────────────────────────

BLOCK_RE = re.compile(r'<div class="(VIE|DOM)">(.*?)class="num">\s*(\d{5})\s*<', re.S)
DAY_RE = re.compile(r"(?:lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo)\s+(\d{1,2})\s+de\s+([a-záéíóú]+)", re.I)
CSRF_RE = re.compile(r'name="csrf-param"\s+value="([^"]+)"')


class OnceClient:
    """Lee el histórico mensual de juegosonce.es. La web exige una cookie de sesión y un
    código csrf que cambia en cada respuesta, así que se va encadenando."""

    def __init__(self):
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            urllib.request.HTTPSHandler(context=SSL_CTX))
        self.opener.addheaders = [
            ("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                           "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"),
            ("Accept-Language", "es-ES,es;q=0.9")]
        self.csrf = None

    def _open(self, data=None):
        with self.opener.open(HIST_URL, data=data, timeout=30) as r:  # noqa
            page = r.read().decode("utf-8", errors="replace")
        m = CSRF_RE.search(page)
        self.csrf = m.group(1) if m else None
        return page

    def month(self, month, year):
        """[(juego, fecha ISO, número)] del mes pedido."""
        for attempt in range(2):
            if not self.csrf:
                self._open()
            data = urllib.parse.urlencode({"mes": f"{month:02d}", "anio": str(year),
                                           "csrf-param": self.csrf or ""}).encode()
            page = self._open(data)
            out = []
            for prod, block, num in BLOCK_RE.findall(page):
                d = DAY_RE.search(htmlmod.unescape(block))
                if not d or d.group(2).lower() not in MONTHS:
                    continue
                try:
                    iso = date(year, MONTHS[d.group(2).lower()], int(d.group(1))).isoformat()
                except ValueError:
                    continue
                out.append((PRODUCT_GAME[prod], iso, num))
            if out or "Mostrar resultados" in page:
                return out
            self.csrf = None  # sesión caducada: se pide de nuevo
        return []


def download(data_dir, progress=None):
    """Descarga los meses que faltan. Devuelve (sorteos nuevos, texto de error o "")."""
    data_dir = Path(data_dir)
    done_file = data_dir / "meses_descargados.json"
    added, error = 0, ""
    try:
        done = set(json.loads(done_file.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        done = set()
    stores = {k: Store(data_dir, k) for k, _ in GAMES}
    today = date.today()
    months = [(y, m) for y in range(FIRST_YEAR, today.year + 1) for m in range(1, 13)
              if (y, m) <= (today.year, today.month) and f"{y}-{m:02d}" not in done]
    client = OnceClient()
    try:
        for i, (y, m) in enumerate(months, 1):
            if progress:
                progress(f"Descargando histórico… {m:02d}/{y} ({i} de {len(months)})")
            rows = client.month(m, y)
            for game, store in stores.items():
                added += store.add([(d, n) for g, d, n in rows if g == game], save=False)
            if (y, m) < (today.year, today.month) and (rows or y < today.year - 1):
                done.add(f"{y}-{m:02d}")
            if i % 12 == 0:
                for store in stores.values():
                    store.save()
                done_file.write_text(json.dumps(sorted(done)), encoding="utf-8")
            time.sleep(REQUEST_PAUSE_S)
    except Exception as e:
        error = f"No se pudo descargar de juegosonce.es ({e}). Puedes pegar los resultados a mano."
    for store in stores.values():
        store.save()
    done_file.write_text(json.dumps(sorted(done)), encoding="utf-8")
    return added, error


# ─────────────────────────── ESTADÍSTICA ───────────────────────────

def chi2_pvalue(x, k):
    """P(chi² con k grados de libertad >= x), con la función gamma incompleta."""
    s, a = x / 2, k / 2
    if x <= 0:
        return 1.0
    if s < a + 1:  # serie
        term = total = 1 / a
        n = a
        for _ in range(500):
            n += 1
            term *= s / n
            total += term
        p_lower = total * math.exp(-s + a * math.log(s) - math.lgamma(a))
        return max(0.0, 1 - p_lower)
    # fracción continua (Lentz)
    b, c, d = s + 1 - a, 1e300, 1 / (s + 1 - a)
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d
        h *= d * c
    return min(1.0, math.exp(-s + a * math.log(s) - math.lgamma(a)) * h)


def analyze(draws):
    nums = [n for _, n in draws]
    total = len(nums)
    counts = [[0] * 10 for _ in range(5)]
    last_seen = [[None] * 10 for _ in range(5)]  # cuántos sorteos hace que salió
    for idx, n in enumerate(nums):
        for p, ch in enumerate(n):
            counts[p][int(ch)] += 1
            last_seen[p][int(ch)] = idx
    pos = []
    for p in range(5):
        c = counts[p]
        exp = total / 10
        chi = sum((x - exp) ** 2 / exp for x in c) if total else 0
        hot = max(range(10), key=lambda d: (c[d], -d))
        cold = min(range(10), key=lambda d: (c[d], d))
        ago = [None if last_seen[p][d] is None else total - 1 - last_seen[p][d] for d in range(10)]
        pos.append({"counts": c, "hot": hot, "cold": cold, "chi": chi,
                    "p": chi2_pvalue(chi, 9) if total else None, "ago": ago})
    return total, pos


