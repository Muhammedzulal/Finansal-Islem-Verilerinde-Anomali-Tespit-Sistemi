"""Normal ve anomali transferlerini %98 normal / %2 anomali oranıyla üretir;
SQLite veritabanına, Excel (.xlsx) dosyasına ve CSV dosyasına kaydeder.
"""

import csv
import random
import sqlite3
from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from anomali_uretec import AnomaliSimulator

TOPLAM_ISLEM = 10_000
HEDEF_ANOMALI_ORANI = 0.02  # %2 anomali, %98 normal

PROJE_DIZINI = Path(__file__).resolve().parent
CSV_DOSYASI = PROJE_DIZINI / "banka_islemleri.csv"
EXCEL_DOSYASI = PROJE_DIZINI / "banka_islemleri.xlsx"
DB_DOSYASI = PROJE_DIZINI / "banka_islemleri.db"

ANOMALI_TURLERI = [
    "sifre",
    "structuring",
    "card_testing",
    "impossible_travel",
    "velocity",
]

ALANLAR = [
    "islem_id",
    "islem_zamani",
    "gonderen_id",
    "gonderen_ad_soyad",
    "gonderen_iban",
    "gonderen_hesap_turu",
    "gonderen_son_sifre_degisimi",
    "alici_ad_soyad",
    "alici_iban",
    "alici_banka_kodu",
    "miktar",
    "para_birimi",
    "islem_turu",
    "aciklama",
    "ip_adresi",
    "cihaz_id",
    "cihaz_turu",
    "isletim_sistemi",
    "sehir",
    "ulke",
    "enlem",
    "boylam",
]
CSV_ALANLARI = ALANLAR + ["is_anomaly", "uretim_senaryosu"]


def veri_uret(toplam_islem=TOPLAM_ISLEM, anomali_orani=HEDEF_ANOMALI_ORANI):
    """Toplam `toplam_islem` adet gerçekçi işlem üretir (~%98 normal, ~%2 anomali).

    5 anomali türü arasında dengeli dağılım sağlar ve işlemleri kronolojik sıraya dizer.
    """
    sim = AnomaliSimulator(musteri_havuzu_boyutu=1500)
    sim.musteri_havuzu_hazirla()

    hedef_anomali = max(len(ANOMALI_TURLERI), int(round(toplam_islem * anomali_orani)))
    tur_basi_hedef = max(1, hedef_anomali // len(ANOMALI_TURLERI))

    anomali_islemleri = []

    # 1) Her bir anomali türünden dengeli sayıda işlem üretiyoruz
    for anomali_turu in ANOMALI_TURLERI:
        sim.anomali_turu = anomali_turu
        tur_sayaci = 0

        while tur_sayaci < tur_basi_hedef:
            sonuc = sim.fake_veriler_olustur(yazdir=False)
            if isinstance(sonuc, list):
                for transfer in sonuc:
                    anomali_islemleri.append((transfer, 1, anomali_turu.upper()))
                    tur_sayaci += 1
            else:
                anomali_islemleri.append((sonuc, 1, anomali_turu.upper()))
                tur_sayaci += 1

    # 2) Kalan tüm işlemleri normal işlem olarak üretiyoruz (toplam tam 10.000 işlem)
    normal_hedef = max(0, toplam_islem - len(anomali_islemleri))
    normal_islemleri = []
    sim.anomali_turu = None

    for _ in range(normal_hedef):
        transfer = sim.fake_veriler_olustur(yazdir=False)
        normal_islemleri.append((transfer, 0, "NORMAL"))

    islemler = anomali_islemleri + normal_islemleri

    # 3) Benzersiz işlem ID garantisi
    kullanilan_idler = set()
    for transfer, _, _ in islemler:
        if transfer.islem_id in kullanilan_idler:
            yeni_id = random.randint(1, 2_147_483_647)
            while yeni_id in kullanilan_idler:
                yeni_id = random.randint(1, 2_147_483_647)
            transfer.islem_id = yeni_id
        kullanilan_idler.add(transfer.islem_id)

    # 4) Gerçekçi banka akışı ve zaman serisi ML eğitimi için kronolojik sırala
    islemler.sort(key=lambda x: x[0].islem_zamani)

    return islemler


def _satir_sozlugu(transfer, etiket, senaryo):
    satir = {}
    for alan in ALANLAR:
        deger = getattr(transfer, alan)
        if hasattr(deger, "strftime"):
            deger = deger.strftime("%Y-%m-%d %H:%M:%S")
        satir[alan] = deger
    satir["is_anomaly"] = etiket
    satir["uretim_senaryosu"] = senaryo
    return satir


def csv_kaydet(islemler, dosya_yolu=CSV_DOSYASI):
    """Üretilen işlemleri CSV dosyasına kaydeder."""
    with Path(dosya_yolu).open("w", newline="", encoding="utf-8-sig") as dosya:
        yazici = csv.DictWriter(dosya, fieldnames=CSV_ALANLARI)
        yazici.writeheader()
        for transfer, etiket, senaryo in islemler:
            yazici.writerow(_satir_sozlugu(transfer, etiket, senaryo))
    return Path(dosya_yolu)


def sqlite_kaydet(islemler, db_yolu=DB_DOSYASI):
    """Üretilen işlemleri SQLite veritabanına (islemler tablosuna) etiketli olarak kaydeder."""
    db_path = Path(db_yolu)
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        cur.execute("DROP TABLE IF EXISTS islemler")
        cur.execute(
            """
            CREATE TABLE islemler (
                islem_id INTEGER PRIMARY KEY,
                islem_zamani TEXT NOT NULL,
                gonderen_id INTEGER NOT NULL,
                gonderen_ad_soyad TEXT NOT NULL,
                gonderen_iban TEXT NOT NULL,
                gonderen_hesap_turu TEXT NOT NULL,
                gonderen_son_sifre_degisimi TEXT NOT NULL,
                alici_ad_soyad TEXT NOT NULL,
                alici_iban TEXT NOT NULL,
                alici_banka_kodu TEXT NOT NULL,
                miktar REAL NOT NULL,
                para_birimi TEXT NOT NULL,
                islem_turu TEXT NOT NULL,
                aciklama TEXT,
                ip_adresi TEXT NOT NULL,
                cihaz_id TEXT NOT NULL,
                cihaz_turu TEXT NOT NULL,
                isletim_sistemi INTEGER NOT NULL,
                sehir TEXT NOT NULL,
                ulke TEXT NOT NULL,
                enlem REAL NOT NULL,
                boylam REAL NOT NULL,
                is_anomaly INTEGER NOT NULL,
                uretim_senaryosu TEXT NOT NULL
            )
            """
        )

        sutunlar = ", ".join(CSV_ALANLARI)
        yer_tutucular = ", ".join(["?"] * len(CSV_ALANLARI))
        kayitlar = [
            tuple(_satir_sozlugu(t, e, s)[alan] for alan in CSV_ALANLARI)
            for t, e, s in islemler
        ]
        cur.executemany(
            f"INSERT INTO islemler ({sutunlar}) VALUES ({yer_tutucular})",
            kayitlar,
        )

        # ML sorguları ve hızlı analiz için indeksler
        cur.execute("CREATE INDEX idx_islemler_gonderen ON islemler(gonderen_id, islem_zamani)")
        cur.execute("CREATE INDEX idx_islemler_anomali ON islemler(is_anomaly, uretim_senaryosu)")
        conn.commit()

    return db_path


def excel_kaydet(islemler, excel_yolu=EXCEL_DOSYASI):
    """Üretilen işlemleri formatlı Excel (.xlsx) dosyasına (Islemler + Ozet sayfaları) kaydeder."""
    wb = Workbook()

    # --- 1. Sayfa: Islemler ---
    ws = wb.active
    ws.title = "Islemler"
    ws.append(CSV_ALANLARI)

    baslik_dolgu = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    baslik_yazi = Font(color="FFFFFF", bold=True)
    anomali_dolgu = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")

    for col_idx in range(1, len(CSV_ALANLARI) + 1):
        hucre = ws.cell(row=1, column=col_idx)
        hucre.fill = baslik_dolgu
        hucre.font = baslik_yazi
        hucre.alignment = Alignment(horizontal="center")

    for row_idx, (transfer, etiket, senaryo) in enumerate(islemler, start=2):
        satir = _satir_sozlugu(transfer, etiket, senaryo)
        ws.append([satir[alan] for alan in CSV_ALANLARI])
        if etiket == 1:
            ws.cell(row=row_idx, column=len(CSV_ALANLARI) - 1).fill = anomali_dolgu
            ws.cell(row=row_idx, column=len(CSV_ALANLARI)).fill = anomali_dolgu

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    # --- 2. Sayfa: Ozet ---
    ws_ozet = wb.create_sheet(title="Ozet")
    ws_ozet.append(["Senaryo", "İşlem Adedi", "Oran (%)", "Etiket"])
    for col_idx in range(1, 5):
        hucre = ws_ozet.cell(row=1, column=col_idx)
        hucre.fill = baslik_dolgu
        hucre.font = baslik_yazi

    toplam = len(islemler)
    dagilim = Counter(senaryo for _, _, senaryo in islemler)
    for senaryo, adet in sorted(dagilim.items()):
        oran = round((adet / toplam) * 100, 2) if toplam else 0
        etiket_str = "Normal (0)" if senaryo == "NORMAL" else "Anomali (1)"
        ws_ozet.append([senaryo, adet, oran, etiket_str])

    ws_ozet.append(["TOPLAM", toplam, 100.0, "-"])
    for col_idx in range(1, 5):
        ws_ozet.cell(row=ws_ozet.max_row, column=col_idx).font = Font(bold=True)

    excel_path = Path(excel_yolu)
    wb.save(excel_path)
    return excel_path
