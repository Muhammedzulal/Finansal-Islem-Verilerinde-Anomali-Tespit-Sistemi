# Veri hattı (data pipeline) - Eray KIRŞAN (5 anomali senaryosuna göre güncellendi)
# banka_islemleri.csv dosyasını okur, temizler, zaman pencereli & konum/hız özniteliklerini ekler,
# kategorik alanları sayıya çevirir ve veriyi modele hazır eğitim/test dosyalarına ayırır.
#
# Çalıştırma (önce python main.py ile CSV üretilmiş olmalı):
#     python veri_hatti.py
# Çıktılar (veri/ klasörü):
#     egitim.csv, test.csv      -> OZNITELIKLER + is_anomaly + uretim_senaryosu
#     olcekleyici.joblib        -> eğitim verisine göre ayarlanmış StandardScaler (API'de de kullanılacak)
#
# Model tarafında kullanım:
#     from veri_hatti import OZNITELIKLER
#     X = egitim[OZNITELIKLER]; y = egitim["is_anomaly"]
#     uretim_senaryosu sütunu SADECE sonuçları senaryo bazında incelemek içindir, modele verilmez.
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

KLASOR = Path(__file__).resolve().parent
GIRDI_CSV = KLASOR / "banka_islemleri.csv"
CIKTI_KLASORU = KLASOR / "veri"

#!--------Ayarlar--------
TEST_ORANI = 0.20
RASTGELE_TOHUM = 42
ZAMAN_PENCERESI = "1h"  # son 1 saat
KISA_PENCERE = "5min"  # son 5 dakika (velocity / hızlı işlem silsilesi için)
GECE_BASLANGIC, GECE_BITIS = 0, 6  # 00:00 - 05:59
ESIK_TUTAR, ESIK_ALT_LIMIT = 100_000, 95_000  # limit altı parçalama aralığı
MIKRO_TUTAR_UST = 50  # kart testi deneme tutarı
EV_ULKESI = "Türkiye"
SUPHELI_ACIKLAMALAR = ["ACİL", "CRYPTO", "ÖNEMLİ ACİL BAKIYE", "TEST", "????", ""]
KATEGORIK_ALANLAR = ["islem_turu", "gonderen_hesap_turu", "cihaz_turu"]

# Modele verilmeyecek alanlar: kimlik bilgileri, rastgele/anlamsız alanlar ve etiketin kendisi
ATILACAK_ALANLAR = [
    "islem_id", "gonderen_ad_soyad", "gonderen_iban", "alici_ad_soyad", "alici_iban",
    "alici_banka_kodu", "para_birimi", "ip_adresi", "cihaz_id", "isletim_sistemi",
    "sehir", "enlem", "boylam",
]

# Ölçeklenecek sürekli sayısal öznitelikler
SAYISAL_OZNITELIKLER = [
    "log_miktar",
    "islem_saati",
    "sifre_degisiminden_gecen_dk",
    "son_1saat_islem_sayisi",
    "son_5dk_islem_sayisi",
    "son_1saat_toplam_tutar_log",
    "onceki_islemden_gecen_dk",
    "onceki_islem_tutar_orani_log",
    "onceki_islemden_mesafe_km",
    "seyahat_hizi_kmh_log",
]
# 0/1 bayraklar
BAYRAK_OZNITELIKLER = [
    "gece_islemi",
    "yurt_disi",
    "supheli_aciklama",
    "esik_alti_tutar",
    "mikro_tutar",
    "ip_degisti",
    "cihaz_degisti",
]


def _haversine_vektor(lat1, lon1, lat2, lon2):
    """Vektörel Haversine mesafesi (km)."""
    r = 6371.0
    phi1, phi2 = np.radians(lat1), np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlambda = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlambda / 2.0) ** 2
    return 2.0 * r * np.arctan2(np.sqrt(a), np.sqrt(1.0 - a))


#!--------1. Okuma ve temizleme--------
def veriyi_oku(yol=GIRDI_CSV):
    df = pd.read_csv(yol, encoding="utf-8-sig")
    df["islem_zamani"] = pd.to_datetime(df["islem_zamani"], format="mixed")
    df["gonderen_son_sifre_degisimi"] = pd.to_datetime(
        df["gonderen_son_sifre_degisimi"], format="mixed"
    )
    df["aciklama"] = df["aciklama"].fillna("")
    df = df.drop_duplicates(subset="islem_id")
    df = df[df["miktar"] >= 0]
    return df.sort_values(["gonderen_id", "islem_zamani"]).reset_index(drop=True)


#!--------2. Tek işleme bakan öznitelikler--------
def islem_oznitelikleri_ekle(df):
    df["log_miktar"] = np.log1p(df["miktar"])
    df["islem_saati"] = df["islem_zamani"].dt.hour
    df["gece_islemi"] = df["islem_saati"].between(GECE_BASLANGIC, GECE_BITIS - 1).astype(int)
    df["yurt_disi"] = (df["ulke"] != EV_ULKESI).astype(int)
    df["supheli_aciklama"] = (
        df["aciklama"].str.strip().str.upper().isin(SUPHELI_ACIKLAMALAR).astype(int)
    )
    df["esik_alti_tutar"] = df["miktar"].between(ESIK_ALT_LIMIT, ESIK_TUTAR - 1).astype(int)
    df["mikro_tutar"] = (df["miktar"] <= MIKRO_TUTAR_UST).astype(int)

    gecen = (df["islem_zamani"] - df["gonderen_son_sifre_degisimi"]).dt.total_seconds() / 60
    df["sifre_degisiminden_gecen_dk"] = gecen.clip(lower=0)
    return df


#!--------3. Zaman pencereli ve coğrafi hız öznitelikleri (aynı göndericinin geçmişi)--------
def zaman_pencereli_oznitelikler_ekle(df):
    # Son 1 saatteki işlem sayısı ve toplam tutar (bu işlem dahil)
    pencere_1h = (
        df.set_index("islem_zamani")
        .groupby("gonderen_id")["miktar"]
        .rolling(ZAMAN_PENCERESI)
        .agg(["count", "sum"])
        .reset_index(drop=True)
    )
    df["son_1saat_islem_sayisi"] = pencere_1h["count"].to_numpy()
    df["son_1saat_toplam_tutar_log"] = np.log1p(pencere_1h["sum"].to_numpy())

    # Son 5 dakikadaki işlem sayısı (velocity / hızlı işlem silsilesi tespiti)
    pencere_5m = (
        df.set_index("islem_zamani")
        .groupby("gonderen_id")["miktar"]
        .rolling(KISA_PENCERE)
        .count()
        .reset_index(drop=True)
    )
    df["son_5dk_islem_sayisi"] = pencere_5m.to_numpy()

    # Aynı göndericinin bir önceki işlemi: aradan geçen süre, tutar oranı, mesafe, hız ve IP/cihaz değişimi
    grup = df.groupby("gonderen_id")
    onceki_zaman = grup["islem_zamani"].shift(1)
    onceki_tutar = grup["miktar"].shift(1)
    onceki_enlem = grup["enlem"].shift(1)
    onceki_boylam = grup["boylam"].shift(1)
    onceki_ip = grup["ip_adresi"].shift(1)
    onceki_cihaz = grup["cihaz_id"].shift(1)

    gecen_dk = (df["islem_zamani"] - onceki_zaman).dt.total_seconds() / 60
    df["onceki_islemden_gecen_dk"] = gecen_dk.fillna(1440).clip(upper=1440)

    oran = (df["miktar"] + 1) / (onceki_tutar + 1)
    df["onceki_islem_tutar_orani_log"] = np.log(oran).fillna(0)

    # İki işlem arası mesafe (km) ve seyahat hızı (km/saat) - Impossible Travel tespiti
    mesafe_km = _haversine_vektor(
        onceki_enlem.fillna(df["enlem"]),
        onceki_boylam.fillna(df["boylam"]),
        df["enlem"],
        df["boylam"],
    )
    df["onceki_islemden_mesafe_km"] = np.where(onceki_enlem.isna(), 0.0, mesafe_km)

    gecen_saat = (df["onceki_islemden_gecen_dk"] / 60.0).clip(lower=1 / 60.0)
    hiz_kmh = df["onceki_islemden_mesafe_km"] / gecen_saat
    df["seyahat_hizi_kmh_log"] = np.log1p(hiz_kmh)

    df["ip_degisti"] = ((onceki_ip.notna()) & (df["ip_adresi"] != onceki_ip)).astype(int)
    df["cihaz_degisti"] = ((onceki_cihaz.notna()) & (df["cihaz_id"] != onceki_cihaz)).astype(int)
    return df


#!--------4. Kategorik alanların sayıya çevrilmesi (One-Hot)--------
def kategorik_kodla(df):
    return pd.get_dummies(df, columns=KATEGORIK_ALANLAR, prefix=KATEGORIK_ALANLAR, dtype=int)


def oznitelik_listesi(df):
    one_hot = [c for c in df.columns if any(c.startswith(k + "_") for k in KATEGORIK_ALANLAR)]
    return SAYISAL_OZNITELIKLER + BAYRAK_OZNITELIKLER + sorted(one_hot)


#!--------5. Eğitim/test ayrımı ve ölçekleme--------
def ayir_ve_olcekle(df, oznitelikler):
    tablo = df[oznitelikler + ["is_anomaly", "uretim_senaryosu"]]
    egitim, test = train_test_split(
        tablo,
        test_size=TEST_ORANI,
        stratify=tablo["uretim_senaryosu"],
        random_state=RASTGELE_TOHUM,
    )
    egitim, test = egitim.copy(), test.copy()

    # Ölçekleyici sadece eğitim verisinden öğrenir; test verisine aynısı uygulanır (veri sızıntısı olmasın)
    olcekleyici = StandardScaler()
    egitim[SAYISAL_OZNITELIKLER] = olcekleyici.fit_transform(egitim[SAYISAL_OZNITELIKLER])
    test[SAYISAL_OZNITELIKLER] = olcekleyici.transform(test[SAYISAL_OZNITELIKLER])
    return egitim, test, olcekleyici


#!--------Ana akış--------
def veri_hatti_calistir():
    df = veriyi_oku()
    df = islem_oznitelikleri_ekle(df)
    df = zaman_pencereli_oznitelikler_ekle(df)
    df = df.drop(
        columns=ATILACAK_ALANLAR
        + ["aciklama", "ulke", "miktar", "gonderen_son_sifre_degisimi", "islem_zamani", "gonderen_id"]
    )
    df = kategorik_kodla(df)

    oznitelikler = oznitelik_listesi(df)
    egitim, test, olcekleyici = ayir_ve_olcekle(df, oznitelikler)

    CIKTI_KLASORU.mkdir(exist_ok=True)
    egitim.to_csv(CIKTI_KLASORU / "egitim.csv", index=False, encoding="utf-8-sig")
    test.to_csv(CIKTI_KLASORU / "test.csv", index=False, encoding="utf-8-sig")
    joblib.dump(olcekleyici, CIKTI_KLASORU / "olcekleyici.joblib")
    return egitim, test, oznitelikler


def ozet_yazdir(egitim, test, oznitelikler):
    print(f"Öznitelik sayısı : {len(oznitelikler)}")
    for ad, tablo in (("Eğitim", egitim), ("Test", test)):
        print(f"{ad:<6}: {len(tablo):>6} işlem | anomali oranı %{tablo['is_anomaly'].mean() * 100:.2f}")
    print("\nTest kümesindeki senaryolar:")
    print(test["uretim_senaryosu"].value_counts().to_string())


# Diğer modüller import edebilsin diye öznitelik listesi burada da tutuluyor
OZNITELIKLER = None
if (CIKTI_KLASORU / "egitim.csv").exists():
    _sutunlar = pd.read_csv(CIKTI_KLASORU / "egitim.csv", nrows=0, encoding="utf-8-sig").columns
    OZNITELIKLER = [c for c in _sutunlar if c not in ("is_anomaly", "uretim_senaryosu")]


if __name__ == "__main__":
    egitim, test, oznitelikler = veri_hatti_calistir()
    ozet_yazdir(egitim, test, oznitelikler)
    print(f"\nKaydedildi: {CIKTI_KLASORU}")
