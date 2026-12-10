"""Perhitungan deterministik untuk satu ronde penilaian."""

import json
from fractions import Fraction
from math import isfinite, log, sqrt

CR_LIMIT = 0.10
TOLERANCE = 1e-12
VERSION = "2.0"
SUPPORTED_VERSIONS = ("1.0", VERSION)
CRITERIA = (
    ("C1", "Jumlah pengungsi", "orang", "benefit"),
    ("C2", "Kerusakan hunian", "skor 1–5", "benefit"),
    ("C3", "Pengungsi kelompok rentan", "%", "benefit"),
    ("C4", "Gangguan layanan dasar", "skor 1–5", "benefit"),
    ("C5", "Kecukupan logistik lokal", "%", "cost"),
    ("C6", "Jarak posko induk ke titik gempa", "km", "benefit"),
)
LEGACY_CRITERIA = CRITERIA[:5] + (("C6", "Waktu sejak bantuan terakhir", "jam", "benefit"),)


def criteria_for_version(version):
    return CRITERIA if version == VERSION else LEGACY_CRITERIA
PAIRS = [(i, j) for i in range(6) for j in range(i + 1, 6)]
SCALE = [str(Fraction(1, n)) for n in range(9, 1, -1)] + [str(n) for n in range(1, 10)]


def ahp(comparisons):
    if len(comparisons) != len(PAIRS) or any(value not in SCALE for value in comparisons):
        raise ValueError("Lengkapi 15 perbandingan menggunakan skala Saaty.")
    n = len(CRITERIA)
    matrix = [[1.0] * n for _ in range(n)]
    for (i, j), choice in zip(PAIRS, comparisons):
        matrix[i][j] = float(Fraction(choice))
        matrix[j][i] = 1 / matrix[i][j]

    def multiply(weights):
        return [sum(value * weight for value, weight in zip(row, weights)) for row in matrix]

    weights = [1 / n] * n
    for _ in range(1000):
        product = multiply(weights)
        updated = [value / sum(product) for value in product]
        delta = max(abs(a - b) for a, b in zip(updated, weights))
        weights = updated
        if delta < TOLERANCE:
            break
    else:
        raise ValueError("Perhitungan AHP belum konvergen. Periksa kembali perbandingan.")
    lambda_max = sum(value / weight for value, weight in zip(multiply(weights), weights)) / n
    ci = max(0.0, (lambda_max - n) / (n - 1))
    cr = ci / 1.24
    return dict(matrix=matrix, weights=weights, lambda_max=lambda_max, ci=ci,
                cr=cr, valid=cr <= CR_LIMIT + TOLERANCE)


def inconsistency_hints(comparisons, limit=3):
    """Pasangan yang paling menaikkan CR beserta nilai Saaty yang lebih konsisten.

    Hanya saran tampilan: jawaban DM tidak diubah. Untuk setiap pasangan, nilai yang
    disarankan adalah skala Saaty terdekat (skala log) dengan rasio bobot saat ini
    w_i / w_j. Pasangan diurutkan menurut penurunan CR bila hanya pasangan itu yang
    diganti, lalu indeks pasangan agar hasil deterministik.
    """
    current = ahp(comparisons)
    if current["valid"]:
        return []
    weights = current["weights"]
    options = [(value, float(Fraction(value))) for value in SCALE]
    hints = []
    for index, (i, j) in enumerate(PAIRS):
        implied = weights[i] / weights[j]
        suggested = min(options, key=lambda item: (abs(log(item[1] / implied)), item[1]))[0]
        if suggested == comparisons[index]:
            continue
        trial = list(comparisons)
        trial[index] = suggested
        cr_after = ahp(trial)["cr"]
        if cr_after < current["cr"] - TOLERANCE:
            hints.append(dict(index=index, left=i, right=j, chosen=comparisons[index],
                              suggested=suggested, cr_after=cr_after))
    hints.sort(key=lambda item: (item["cr_after"], item["index"]))
    return hints[:limit]


def field_criterion_values(total, vulnerable, housing, services, stock, required, distance):
    return [total, housing, vulnerable / total * 100 if total else 0,
            services, 100 if stock >= required else stock / required * 100, distance]


def demo_snapshot(seed):
    if not seed.get("districts"):
        raise ValueError("Ronde memerlukan minimal dua kecamatan.")
    version = seed.get("criteria_version", VERSION if "distance_to_epicenter_km" in seed["districts"][0] else "1.0")
    districts = []
    for item in seed["districts"]:
        total = item["evacuees"]
        vulnerable = item["vulnerable_people"]
        housing = item["housing_damage_score"]
        services = item["essential_services_disruption_score"]
        stock = item["available_package_equivalents"]
        required = item["required_package_equivalents"]
        distance = item["distance_to_epicenter_km"] if version == VERSION else item["hours_since_last_delivery"]
        if not (isinstance(total, int) and isinstance(vulnerable, int) and 0 <= vulnerable <= total
                and housing in range(1, 6) and services in range(1, 6)
                and all(isfinite(value) for value in (stock, required, distance))
                and stock >= 0 and required > 0 and distance >= 0):
            raise ValueError(f"Data simulasi {item['code']} tidak valid.")
        values = field_criterion_values(total, vulnerable, housing, services, stock, required, distance)
        districts.append(dict(code=item["code"], name=item["name"], values=values))
    if len(districts) < 2 or len({item["code"] for item in districts}) != len(districts):
        raise ValueError("Ronde memerlukan minimal dua kode kecamatan unik.")
    return dict(name=seed["name"], source=seed["information_source"],criteria_version=version,
                criteria=list(criteria_for_version(version)),
                incident_at=seed["incident_at"], districts=districts)


def topsis(districts, weights):
    columns = list(zip(*(item["values"] for item in districts)))
    norms = [sqrt(sum(value ** 2 for value in column)) for column in columns]
    normalized = [[value / norm if norm else 0.0 for value, norm in zip(item["values"], norms)]
                  for item in districts]
    weighted = [[value * weight for value, weight in zip(row, weights)] for row in normalized]
    best, worst = [], []
    for criterion, column in zip(CRITERIA, zip(*weighted)):
        low, high = min(column), max(column)
        if criterion[3] == "cost":
            best.append(low)
            worst.append(high)
        else:
            best.append(high)
            worst.append(low)
    rows = []
    for item, row, normal in zip(districts, weighted, normalized):
        positive = sqrt(sum((a - b) ** 2 for a, b in zip(row, best)))
        negative = sqrt(sum((a - b) ** 2 for a, b in zip(row, worst)))
        score = negative / (positive + negative) if positive + negative else 0.5
        rows.append(dict(code=item["code"], name=item["name"], positive=positive,
                         negative=negative, score=score, normalized=normal, weighted=row))
    rows.sort(key=lambda row: -row["score"])
    ordered = []
    while rows:
        end = 1
        while end < len(rows) and rows[0]["score"] - rows[end]["score"] <= TOLERANCE:
            end += 1
        for row in sorted(rows[:end], key=lambda row: row["code"]):
            ordered.append(dict(row, tied=end > 1, rank=len(ordered) + 1))
        rows = rows[end:]
    return dict(rows=ordered, best=best, worst=worst, norms=norms,
                zero_columns=[criterion[0] for criterion, norm in zip(CRITERIA, norms) if not norm],
                identical=best == worst)


BORDA_METHOD = "borda-terbobot"
POINT_TOLERANCE = 1e-9


def weighted_borda(districts, topsis_results):
    """Borda terbobot nilai preferensi (revisi dosen, 10 Desember 2026, ADR-032).

    Kecamatan pada peringkat k dari N menerima (N - k + 1) x V, dengan V nilai preferensi
    TOPSIS milik pengambil keputusan tersebut. Sel "Ranking k" menjumlahkan poin dari semua DM
    yang menaruh kecamatan itu di peringkat k. Poin Borda = jumlah sel; Nilai Borda = poin dibagi
    total poin seluruh kecamatan. topsis_results berurutan Kepala BPBD, Koordinator Lapangan,
    Dinas Sosial; peringkat Kepala BPBD hanya memecah poin yang seri.
    """
    codes = [item["code"] for item in districts]
    size = len(codes)
    positions = []
    for result in topsis_results:
        rows = {row["code"]: row for row in result["rows"]}
        if set(rows) != set(codes) or sorted(row["rank"] for row in rows.values()) != list(range(1, size + 1)):
            positions = []
            break
        positions.append(rows)
    if len(topsis_results) != 3 or len(positions) != 3 or len(set(codes)) != size:
        raise ValueError("Borda membutuhkan tiga ranking TOPSIS lengkap dari ronde yang sama.")
    rows = []
    for item in districts:
        cells = [0.0] * size
        contributions = []
        for position in positions:
            source = position[item["code"]]
            factor = size - source["rank"] + 1
            points = factor * source["score"]
            cells[source["rank"] - 1] += points
            contributions.append(dict(rank=source["rank"], factor=factor, score=source["score"], points=points))
        rows.append(dict(code=item["code"], name=item["name"], cells=cells, contributions=contributions,
                         points=sum(cells), head_rank=positions[0][item["code"]]["rank"]))
    total = sum(row["points"] for row in rows)
    if not total > 0:
        raise ValueError("Total poin Borda bernilai nol; periksa nilai preferensi TOPSIS.")
    for row in rows:
        row["value"] = row["points"] / total
        row["tied"] = any(other is not row and abs(other["points"] - row["points"]) <= POINT_TOLERANCE
                          for other in rows)
    ordered = sorted(rows, key=lambda row: (-round(row["points"], 9), row["head_rank"]))
    for rank, row in enumerate(ordered, 1):
        row["rank"] = rank
    return dict(method=BORDA_METHOD, factors=list(range(size, 0, -1)), rows=rows,
                ranking=[row["code"] for row in ordered],
                column_totals=[sum(row["cells"][index] for row in rows) for index in range(size)],
                total=total)


def read_group_result(raw):
    """Hasil kelompok tersimpan. Format lama (daftar poin bulat N..1) ditandai legacy=True."""
    if not raw:
        return None
    data = json.loads(raw)
    if isinstance(data, list):
        return dict(method="borda-poin", legacy=True, rows=data, ranking=[row["code"] for row in data])
    return data
