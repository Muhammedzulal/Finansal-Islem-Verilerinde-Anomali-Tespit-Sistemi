"""10.000 adet gerçekçi normal (%98) ve anomalili (%2) finansal transfer üretir,
canlı akış olarak terminale yansıtır ve SQLite veritabanı, Excel (.xlsx) ile CSV'ye kaydeder.
"""

import os
import sys
import time
from collections import Counter

from csv_olustur import (
    HEDEF_ANOMALI_ORANI,
    TOPLAM_ISLEM,
    csv_kaydet,
    excel_kaydet,
    sqlite_kaydet,
    veri_uret,
)

# ANSI terminal renk kodları
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"


def _terminal_hazirla():
    """Windows terminalinde UTF-8 ve ANSI renk kodlarının sorunsuz çalışmasını sağlar."""
    os.system("")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _islemleri_terminale_bas(islemler):
    """Üretilen işlemleri kaydetmeden önce canlı akış formatında terminale bastırır."""
    toplam = len(islemler)
    print(f"\n{CYAN}{BOLD}▶ CANLI İŞLEM AKIŞI BAŞLATILIYOR ({toplam:,} işlem)...{RESET}\n")
    print(
        f"{BOLD}{'SIRA':<12} {'ZAMAN':<19} | {'DURUM':<21} | {'GÖNDEREN':<20} | "
        f"{'TUTAR':>14} | {'TÜR':<6} | {'KONUM'}{RESET}"
    )
    print("-" * 112)

    for idx, (t, etiket, senaryo) in enumerate(islemler, start=1):
        zaman_str = t.islem_zamani.strftime("%Y-%m-%d %H:%M:%S")
        tutar_str = f"{t.miktar:>10,} {t.para_birimi:<3}"
        gonderen_str = t.gonderen_ad_soyad[:20]
        konum_str = f"{t.sehir}/{t.ulke}"

        if etiket == 1:
            durum = f"{RED}{BOLD}🚨 {senaryo:<18}{RESET}"
            satir = (
                f"{YELLOW}[{idx:05d}/{toplam:05d}]{RESET} "
                f"{zaman_str} | {durum} | {gonderen_str:<20} | "
                f"{RED}{tutar_str}{RESET} | {t.islem_turu:<6} | {konum_str}"
            )
        else:
            durum = f"{GREEN}✔  {'NORMAL':<18}{RESET}"
            satir = (
                f"{DIM}[{idx:05d}/{toplam:05d}]{RESET} "
                f"{zaman_str} | {durum} | {gonderen_str:<20} | "
                f"{tutar_str} | {t.islem_turu:<6} | {konum_str}"
            )

        print(satir)


def _ozet_rapor_yazdir(islemler, db_yolu, excel_yolu, csv_yolu, gecen_sure):
    toplam = len(islemler)
    anomali_sayisi = sum(1 for _, e, _ in islemler if e == 1)
    normal_sayisi = toplam - anomali_sayisi
    anomali_orani = (anomali_sayisi / toplam) * 100 if toplam else 0
    normal_orani = (normal_sayisi / toplam) * 100 if toplam else 0
    dagilim = Counter(senaryo for _, _, senaryo in islemler)

    print(f"\n{CYAN}{BOLD}{'=' * 72}")
    print("  📊 SİMÜLASYON VE VERİ SETİ ÖZET RAPORU")
    print(f"{'=' * 72}{RESET}")
    print(f"  Toplam Üretilen İşlem : {BOLD}{toplam:,}{RESET}")
    print(f"  Normal İşlem (0)      : {GREEN}{normal_sayisi:,} (%{normal_orani:.2f}){RESET}")
    print(f"  Anomali İşlem (1)     : {RED}{anomali_sayisi:,} (%{anomali_orani:.2f}){RESET}")
    print(f"  Toplam Süre           : {gecen_sure:.2f} saniye")
    print(f"\n  {BOLD}Senaryo Dağılımı:{RESET}")
    for senaryo, adet in sorted(dagilim.items()):
        oran = (adet / toplam) * 100 if toplam else 0
        renk = GREEN if senaryo == "NORMAL" else RED
        print(f"    - {renk}{senaryo:<20}{RESET}: {adet:>5} adet (%{oran:.2f})")

    print(f"\n  {BOLD}Kaydedilen Çıktı Dosyaları:{RESET}")
    print(f"    🗄️  SQLite Veritabanı : {db_yolu}")
    print(f"    📗 Excel Dosyası     : {excel_yolu}")
    print(f"    📄 CSV Dosyası       : {csv_yolu}")
    print(f"{CYAN}{BOLD}{'=' * 72}{RESET}\n")


def main():
    _terminal_hazirla()
    baslangic = time.perf_counter()

    print(f"{CYAN}{BOLD}{'=' * 72}")
    print("  🏦 FİNANSAL İŞLEM VE ANOMALİ SİMÜLASYON MOTORU")
    print(f"  Hedef: {TOPLAM_ISLEM:,} İşlem | ~%{(1 - HEDEF_ANOMALI_ORANI) * 100:.0f} Normal / ~%{HEDEF_ANOMALI_ORANI * 100:.0f} Anomali")
    print(f"{'=' * 72}{RESET}")

    print(f"\n{YELLOW}⏳ Müşteri havuzu kuruluyor ve işlemler simüle ediliyor...{RESET}")
    islemler = veri_uret(toplam_islem=TOPLAM_ISLEM, anomali_orani=HEDEF_ANOMALI_ORANI)

    # Kaydetmeden önce oluşan verileri canlı akışla terminale bas
    _islemleri_terminale_bas(islemler)

    # SQLite veritabanına, Excel'e ve CSV'ye kaydet
    print(f"\n{YELLOW}💾 Veriler SQLite veritabanına kaydediliyor...{RESET}")
    db_yolu = sqlite_kaydet(islemler)

    print(f"{YELLOW}📗 Veriler Excel (.xlsx) dosyasına aktarılıyor...{RESET}")
    excel_yolu = excel_kaydet(islemler)

    print(f"{YELLOW}📄 Veriler CSV dosyasına kaydediliyor...{RESET}")
    csv_yolu = csv_kaydet(islemler)

    gecen_sure = time.perf_counter() - baslangic
    _ozet_rapor_yazdir(islemler, db_yolu, excel_yolu, csv_yolu, gecen_sure)


if __name__ == "__main__":
    main()
