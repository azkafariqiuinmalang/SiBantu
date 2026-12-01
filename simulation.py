"""Contoh Malang Raya yang eksplisit fiktif dan idempoten.

Penilaian aktor tidak pernah diisi otomatis oleh seed-malang-simulation. Atas permintaan
pengguna (1 Desember 2026, ADR-029), perintah terpisah seed-demo-assessments dapat mengisi
penilaian CONTOH tiga aktor untuk kasus SIMULASI agar demo memiliki hasil, tanpa menimpa
penilaian yang sudah ada dan tanpa mengesahkan rekomendasi.
"""

import json
from datetime import datetime, timezone
from fractions import Fraction
from math import log
from pathlib import Path

import click

from dashboard import district_catalog
from database import insert_id
from decision_engine import PAIRS, SCALE, VERSION, ahp, borda, demo_snapshot, topsis
from fieldwork import FIELDS, read_observations, time_field
from rounds import open_round

SIMULATION_PATH = Path(__file__).resolve().parent / "examples" / "malang_raya_simulation.json"


def simulation_data():
    data = json.loads(SIMULATION_PATH.read_text(encoding="utf-8"))
    if data.get("is_simulation") is not True:
        raise ValueError("Contoh ini harus ditandai SIMULASI.")
    catalog = {item["code"]:item["name"] for item in district_catalog()}
    for district in data["districts"]:
        if catalog.get(district["code"]) != district["name"]:
            raise ValueError("Kode dan nama kecamatan tidak cocok dengan katalog peta.")
    demo_snapshot(data)
    return data


def seed_simulation(db):
    data = simulation_data()
    existing = db.execute("SELECT * FROM disaster_cases WHERE case_code=?", (data["case_code"],)).fetchone()
    if existing:
        if not existing["is_simulation"]:
            raise ValueError("Kode simulasi sudah digunakan oleh kejadian lain.")
        previous = db.execute("SELECT id,algorithm_version FROM decision_rounds WHERE case_id=? ORDER BY id DESC LIMIT 1",
                              (existing["id"],)).fetchone()
        if previous and previous["algorithm_version"] != VERSION:
            upgrade_distance_simulation(db,existing,data)
            return existing["id"],open_round(db,existing["id"])[0],True
        round_id = previous["id"] if previous else open_round(db,existing["id"])[0]
        return existing["id"],round_id,False
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    incident = time_field(data["incident_at"],"Waktu kejadian")
    case_id = insert_id(db,"""INSERT INTO disaster_cases(case_code,name,incident_at,province,regency,
                        information_source,is_simulation,created_at) VALUES (?,?,?,?,?,?,?,?)""",
                        (data["case_code"],data["name"],incident,data["province"],data["regency"],data["information_source"],1,now))

    def audit(action, entity, entity_id):
        db.execute("INSERT INTO fieldwork_audit(actor_id,action,entity_type,entity_id,created_at) VALUES (?,?,?,?,?)",
                   ("simulation",action,entity,entity_id,now))

    audit("SEED_SIMULATION","disaster_case",case_id)
    for item, derived in zip(data["districts"],demo_snapshot(data)["districts"]):
        district_id = insert_id(db,"""INSERT INTO districts(case_id,district_code,district_name,verification_status,proposed_by)
                                VALUES (?,?,?,'APPROVED','simulation')""",(case_id,item["code"],item["name"]))
        assignment_id = insert_id(db,"INSERT INTO assignments(district_id,officer_id,assigned_at) VALUES (?,'lapangan',?)",(district_id,now))
        audit("SEED_SIMULATION","district",district_id)
        audit("SEED_SIMULATION","assignment",assignment_id)
        raw = {key:str(item[key]) for key,*_ in FIELDS}
        raw.update(observed_at=data["observed_at"],source_note=data["information_source"])
        observations = read_observations(raw,incident,True)
        report_id = insert_id(db,"""INSERT INTO field_reports(assignment_id,district_id,version,revision,status,
                              observations,criterion_values,created_at,submitted_at,criteria_version) VALUES (?,?,1,1,'VERIFIED',?,?,?,?,?)""",
                              (assignment_id,district_id,json.dumps(observations),json.dumps(derived["values"]),now,now,VERSION))
        db.execute("INSERT INTO field_report_reviews(report_id,reviewer_id,outcome,note,reviewed_at) "
                   "VALUES (?,'simulation','VERIFIED',?,?)",
                   (report_id,"Verifikasi otomatis khusus data SIMULASI, bukan pemeriksaan lapangan nyata.",now))
        audit("SEED_SIMULATION","field_report",report_id)
    round_id,_ = open_round(db,case_id)
    audit("OPEN_ROUND","decision_round",round_id)
    return case_id,round_id,True


def upgrade_distance_simulation(db,case,data):
    """Hanya memperbarui C6 kasus contoh milik aplikasi, sebagai versi laporan baru."""
    now=datetime.now(timezone.utc).isoformat(timespec="seconds")
    for item in data["districts"]:
        latest=db.execute("""SELECT r.* FROM field_reports r JOIN districts d ON d.id=r.district_id
                          WHERE d.case_id=? AND d.district_code=? ORDER BY r.version DESC LIMIT 1""",
                          (case["id"],item["code"])).fetchone()
        if latest and latest["criteria_version"]==VERSION:
            continue
        if not latest or latest["status"] not in {"VERIFIED","REJECTED"}:
            raise ValueError("Selesaikan laporan aktif sebelum memperbarui C6 simulasi.")
        observations=json.loads(latest["observations"])
        observations.pop("hours_since_last_delivery",None)
        observations["distance_to_epicenter_km"]=item["distance_to_epicenter_km"]
        observations["source_note"]="SIMULASI: nilai C6 jarak fiktif untuk latihan. Angka jam versi sebelumnya tidak dikonversi."
        values=json.loads(latest["criterion_values"])
        values[-1]=item["distance_to_epicenter_km"]
        report_id=insert_id(db,"""INSERT INTO field_reports(assignment_id,district_id,version,revision,status,
                           observations,criterion_values,created_at,submitted_at,criteria_version)
                           VALUES (?,?,?,1,'VERIFIED',?,?,?,?,?)""",
                           (latest["assignment_id"],latest["district_id"],latest["version"]+1,
                            json.dumps(observations),json.dumps(values),now,now,VERSION))
        db.execute("INSERT INTO field_report_reviews VALUES (?,'simulation','VERIFIED',?,?)",
                   (report_id,"Verifikasi otomatis khusus pembaruan C6 SIMULASI.",now))
        db.execute("INSERT INTO fieldwork_audit(actor_id,action,entity_type,entity_id,created_at) VALUES ('simulation','UPGRADE_C6','field_report',?,?)",
                   (report_id,now))


# Persona SIMULASI untuk demo (bobot relatif C1..C6). Hanya dipakai untuk menyusun 15 jawaban
# skala Saaty; bobot akhir tetap dihitung AHP dari jawaban tersebut.
DEMO_PERSONAS = {
    "bpbd": ("Operasional: jumlah pengungsi", [30, 20, 15, 15, 10, 10]),
    "lapangan": ("Kondisi fisik lapangan: kerusakan hunian dan layanan dasar", [15, 30, 10, 25, 10, 10]),
    "sosial": ("Perlindungan kelompok rentan", [20, 10, 35, 10, 15, 10]),
}


def persona_choices(weights):
    """Nilai Saaty terdekat (skala log) dengan rasio bobot persona untuk 15 pasangan."""
    options = [Fraction(value) for value in SCALE]
    return [str(min(options, key=lambda value: (abs(log(float(value) * weights[j] / weights[i])), value)))
            for i, j in PAIRS]


def seed_demo_assessments(db):
    """Isi penilaian CONTOH tiga aktor pada ronde aktif kasus SIMULASI.

    Mengembalikan (round_id, dibuat). Ditolak bila kasus bukan simulasi, ronde arsip atau sudah
    disahkan, atau sudah ada draf/penilaian sebagian. Bila ketiga penilaian sudah lengkap, tidak
    mengubah apa pun.
    """
    from auth import ROLES
    data = simulation_data()
    case = db.execute("SELECT * FROM disaster_cases WHERE case_code=?", (data["case_code"],)).fetchone()
    if case is None:
        raise ValueError("Kasus simulasi belum ada. Jalankan seed-malang-simulation terlebih dahulu.")
    if not case["is_simulation"]:
        raise ValueError("Penilaian contoh hanya boleh untuk kejadian berlabel SIMULASI.")
    record = db.execute("SELECT * FROM decision_rounds WHERE case_id=? ORDER BY id DESC LIMIT 1", (case["id"],)).fetchone()
    if record is None or record["algorithm_version"] != VERSION:
        raise ValueError("Ronde aktif versi terbaru belum tersedia untuk kasus simulasi.")
    if record["finalized_at"]:
        raise ValueError("Ronde sudah disahkan; penilaian tidak diubah.")
    rows = db.execute("SELECT role,submitted_at FROM round_assessments WHERE round_id=?", (record["id"],)).fetchall()
    if len(rows) == len(ROLES) and all(row["submitted_at"] for row in rows):
        return record["id"], False
    if rows:
        raise ValueError("Sudah ada draf atau penilaian aktor pada ronde ini; penilaian contoh tidak menimpanya.")
    districts = json.loads(record["snapshot"])["districts"]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    results = []
    for role in ROLES:
        choices = persona_choices(DEMO_PERSONAS[role][1])
        preview = ahp(choices)
        if not preview["valid"]:
            raise ValueError(f"Persona {role} menghasilkan CR di atas 0,10.")
        result = dict(ahp=preview, topsis=topsis(districts, preview["weights"]))
        results.append(result)
        db.execute("INSERT INTO round_assessments(round_id,role,choices,revision,submitted_at,result) VALUES (?,?,?,?,?,?)",
                   (record["id"], role, json.dumps(choices), 1, now, json.dumps(result)))
    rankings = [[row["code"] for row in result["topsis"]["rows"]] for result in results]
    db.execute("UPDATE decision_rounds SET group_result=? WHERE id=?", (json.dumps(borda(districts, rankings)), record["id"]))
    db.execute("INSERT INTO fieldwork_audit(actor_id,action,entity_type,entity_id,created_at) VALUES ('simulation','SEED_DEMO_ASSESSMENTS','decision_round',?,?)",
               (record["id"], now))
    return record["id"], True


def register_simulation(app,connect):
    @app.cli.command("seed-malang-simulation")
    def seed_command():
        """Buat empat wilayah simulasi dan ronde baru, tanpa menimpa data/hasil lama."""
        with connect() as db, db:
            db.execute("BEGIN IMMEDIATE")
            case_id,round_id,created = seed_simulation(db)
        click.echo(f"Simulasi {'dibuat' if created else 'sudah tersedia'}: kejadian {case_id}, ronde {round_id}.")
        click.echo("Empat kecamatan siap dinilai. Penilaian ketiga aktor tidak diisi otomatis.")

    @app.cli.command("seed-demo-assessments")
    def seed_demo_command():
        """Isi penilaian CONTOH tiga aktor untuk kasus SIMULASI (demo); tidak menimpa dan tidak mengesahkan."""
        try:
            with connect() as db, db:
                db.execute("BEGIN IMMEDIATE")
                round_id, created = seed_demo_assessments(db)
        except ValueError as error:
            raise click.ClickException(str(error)) from None
        if created:
            click.echo(f"Penilaian contoh tiga aktor disimpan pada ronde {round_id}. Hasil Borda tersedia; pengesahan tetap oleh Kepala BPBD.")
        else:
            click.echo(f"Ronde {round_id} sudah berisi tiga penilaian; tidak ada yang diubah.")
