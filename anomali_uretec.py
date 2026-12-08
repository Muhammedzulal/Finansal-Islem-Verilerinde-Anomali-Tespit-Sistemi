# Gerçekçi finansal işlemler ve 5 farklı anomali senaryosu üreticisi
from faker import Faker
from aciklamalar import Desc
import math
import random
from transfer import Transfer
from location import Locs
from datetime import datetime, timedelta

fake = Faker("tr_TR")
dsc = Desc()

hesap_turu_list = ["Bireysel", "Kurumsal", "Ticari"]
islem_turu_list = ["EFT", "HAVALE", "FAST", "SWIFT"]
cihaz_turu_list = ["iOS", "Android", "Windows", "MacOs", "Linux", "ChromeOS"]
PARA_BIRIMLERI = ["TRY", "USD", "EUR"]
PARA_BIRIMI_AGIRLIKLARI = [85, 8, 7]


def haversine_km(lat1, lon1, lat2, lon2):
    """İki koordinat arasındaki mesafeyi kilometre cinsinden hesaplar."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


class AnomaliSimulator:

    def __init__(self, anomali_turu=None, musteri_havuzu_boyutu=1500):
        # Benzersizlik kontrolleri için hafıza kümeleri
        self.anomali_turu = anomali_turu
        self.uretilmis_ad_soyadlar = set()
        self.uretilmis_ibanlar = set()
        self.musteri_havuzu = []
        self._musteri_havuzu_boyutu = musteri_havuzu_boyutu

    def benzersiz_ad_soyad_uret(self):
        deneme = 0
        while True:
            ad_soyad = f"{fake.first_name()} {fake.last_name()}"

            if ad_soyad not in self.uretilmis_ad_soyadlar:
                self.uretilmis_ad_soyadlar.add(ad_soyad)
                return ad_soyad

            deneme += 1
            if deneme > 10:
                benzersiz_ek = random.randint(100, 999)
                yeni_ad_soyad = f"{ad_soyad}{benzersiz_ek}"
                if yeni_ad_soyad not in self.uretilmis_ad_soyadlar:
                    self.uretilmis_ad_soyadlar.add(yeni_ad_soyad)
                    return yeni_ad_soyad

    def benzersiz_iban_uret(self):
        while True:
            iban = fake.iban()
            if iban not in self.uretilmis_ibanlar:
                self.uretilmis_ibanlar.add(iban)
                return iban

    def _musteri_profili_olustur(self):
        """Sabit kimlik, cihaz, IP ve ev konumuna sahip gerçekçi bir müşteri profili üretir."""
        # Müşterilerin %70'i Türkiye'de, %30'u yurt dışında konumlu olsun
        if random.random() < 0.70:
            ev_konumu = random.choice(Locs.locations[:5])
        else:
            ev_konumu = random.choice(Locs.locations[5:])

        return {
            "gonderen_id": random.randint(100_000, 999_999),
            "gonderen_ad_soyad": self.benzersiz_ad_soyad_uret(),
            "gonderen_iban": self.benzersiz_iban_uret(),
            "hesap_turu": random.choices(hesap_turu_list, weights=[70, 20, 10], k=1)[0],
            "ip_adresi": fake.ipv4(),
            "cihaz_id": fake.uuid4(),
            "cihaz_turu": random.choice(cihaz_turu_list),
            "isletim_sistemi": random.randint(10, 18),
            "konum": ev_konumu,
        }

    def musteri_havuzu_hazirla(self, boyut=None):
        """ML modelinin tekil kullanıcı sayısı üzerinden ezber yapmasını önlemek için müşteri havuzu kurar."""
        hedef = boyut if boyut is not None else self._musteri_havuzu_boyutu
        while len(self.musteri_havuzu) < hedef:
            self.musteri_havuzu.append(self._musteri_profili_olustur())

    def _rastgele_musteri_sec(self):
        if not self.musteri_havuzu:
            return self._musteri_profili_olustur()
        return random.choice(self.musteri_havuzu)

    def _rastgele_islem_zamani_uret(self, gun_araligi=30):
        """Son 30 gün içine yayılmış, gündüz saatleri daha yoğun gerçekçi bir zaman damgası üretir."""
        simdi = datetime.now()
        gun_farki = random.randint(0, gun_araligi - 1)
        # İşlemlerin %85'i 08:00-23:00 arası, %15'i gece saatlerinde gerçekleşir
        if random.random() < 0.85:
            saat = random.randint(8, 23)
        else:
            saat = random.randint(0, 7)
        dakika = random.randint(0, 59)
        saniye = random.randint(0, 59)
        dt = (simdi - timedelta(days=gun_farki)).replace(
            hour=saat, minute=dakika, second=saniye, microsecond=0
        )
        if dt > simdi:
            dt = simdi - timedelta(minutes=random.randint(1, 60))
        return dt

    def _normal_miktar_uret(self):
        """Gerçek banka dağılımına yakın normal işlem tutarı üretir."""
        r = random.random()
        if r < 0.65:
            return random.randint(100, 15_000)
        elif r < 0.90:
            return random.randint(15_001, 55_000)
        elif r < 0.98:
            return random.randint(55_001, 92_000)
        else:
            return random.randint(105_000, 180_000)

    def _para_birimi_uret(self):
        return random.choices(PARA_BIRIMLERI, weights=PARA_BIRIMI_AGIRLIKLARI, k=1)[0]

    def sifre_degisim_tarihi_uret(self, referans_zamani=None):
        ref = referans_zamani if referans_zamani is not None else datetime.now()
        if self.anomali_turu == "sifre":
            return ref - timedelta(minutes=random.randint(1, 30))
        return ref - timedelta(
            days=random.randint(2, 180),
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59),
        )

    def _transfer_olustur(
        self,
        profil,
        islem_zamani,
        miktar,
        son_sifre_degisim,
        konum=None,
        ip_adresi=None,
        cihaz_id=None,
        cihaz_turu=None,
        isletim_sistemi=None,
        yazdir=True,
    ):
        loc = konum if konum is not None else profil["konum"]
        yeni_transfer = Transfer(
            islem_id=random.randint(1, 2_000_000_000),
            islem_zamani=islem_zamani,
            gonderen_id=profil["gonderen_id"],
            gonderen_ad_soyad=profil["gonderen_ad_soyad"],
            gonderen_iban=profil["gonderen_iban"],
            gonderen_hesap_turu=profil["hesap_turu"],
            gonderen_son_sifre_degisimi=son_sifre_degisim,
            alici_ad_soyad=self.benzersiz_ad_soyad_uret(),
            alici_iban=self.benzersiz_iban_uret(),
            alici_banka_kodu=f"BK_{random.randint(10, 99)}",
            miktar=miktar,
            para_birimi=self._para_birimi_uret(),
            islem_turu=random.choice(islem_turu_list),
            aciklama=random.choice(dsc.NORMAL_ACIKLAMALAR),
            ip_adresi=ip_adresi if ip_adresi is not None else profil["ip_adresi"],
            cihaz_id=cihaz_id if cihaz_id is not None else profil["cihaz_id"],
            cihaz_turu=cihaz_turu if cihaz_turu is not None else profil["cihaz_turu"],
            isletim_sistemi=(
                isletim_sistemi
                if isletim_sistemi is not None
                else profil["isletim_sistemi"]
            ),
            sehir=loc.city,
            ulke=loc.country,
            enlem=loc.lat,
            boylam=loc.lon,
        )
        if yazdir:
            yeni_transfer.yazdir()
        return yeni_transfer

    def fake_veriler_olustur(self, yazdir=True):
        if self.anomali_turu == "structuring":
            return self.structuring_anomalisi_uret(
                esik_tutar=100_000, alt_limit=95_000, yazdir=yazdir
            )

        if self.anomali_turu == "card_testing":
            return self.card_testing_anomalisi_uret(
                kucuk_alt=1,
                kucuk_ust=50,
                buyuk_alt=20_000,
                buyuk_ust=300_000,
                yazdir=yazdir,
            )

        if self.anomali_turu == "impossible_travel":
            return self.impossible_travel_anomalisi_uret(
                min_mesafe_km=2000, yazdir=yazdir
            )

        if self.anomali_turu == "velocity":
            return self.velocity_anomalisi_uret(yazdir=yazdir)

        profil = self._rastgele_musteri_sec()
        islem_zamani = self._rastgele_islem_zamani_uret()
        son_sifre_degisim = self.sifre_degisim_tarihi_uret(islem_zamani)

        if self.anomali_turu == "sifre":
            miktar = random.randint(20_000, 300_000)
        else:
            miktar = self._normal_miktar_uret()

        return self._transfer_olustur(
            profil=profil,
            islem_zamani=islem_zamani,
            miktar=miktar,
            son_sifre_degisim=son_sifre_degisim,
            yazdir=yazdir,
        )

    def structuring_anomalisi_uret(
        self, esik_tutar=100_000, alt_limit=95_000, islem_sayisi=None, yazdir=True
    ):
        """Eşik tutarın hemen altında (95.000 - 99.999 TL) ardışık parçalı çekim simülasyonu."""
        if islem_sayisi is None:
            islem_sayisi = random.randint(2, 4)

        profil = self._rastgele_musteri_sec()
        baslangic_zamani = self._rastgele_islem_zamani_uret()
        son_sifre_degisim = self.sifre_degisim_tarihi_uret(baslangic_zamani)

        islemler = []
        gecen_dakika = 0

        for _ in range(islem_sayisi):
            gecen_dakika += random.randint(1, 5)
            islem_zamani = baslangic_zamani + timedelta(minutes=gecen_dakika)
            miktar = random.randint(alt_limit, esik_tutar - 1)

            yeni_transfer = self._transfer_olustur(
                profil=profil,
                islem_zamani=islem_zamani,
                miktar=miktar,
                son_sifre_degisim=son_sifre_degisim,
                yazdir=yazdir,
            )
            islemler.append(yeni_transfer)

        return islemler

    def card_testing_anomalisi_uret(
        self,
        kucuk_alt=1,
        kucuk_ust=50,
        buyuk_alt=20_000,
        buyuk_ust=300_000,
        deneme_sayisi=1,
        yazdir=True,
    ):
        """Önce 1-50 TL arası mikro test çekimi, ardından yüksek tutarlı çekim simülasyonu."""
        if deneme_sayisi is None:
            deneme_sayisi = 1

        profil = self._rastgele_musteri_sec()
        baslangic_zamani = self._rastgele_islem_zamani_uret()
        son_sifre_degisim = self.sifre_degisim_tarihi_uret(baslangic_zamani)

        islemler = []
        gecen_dakika = 0

        tutarlar = [random.randint(kucuk_alt, kucuk_ust) for _ in range(deneme_sayisi)]
        tutarlar.append(random.randint(buyuk_alt, buyuk_ust))

        for miktar in tutarlar:
            gecen_dakika += random.randint(1, 5)
            islem_zamani = baslangic_zamani + timedelta(minutes=gecen_dakika)

            yeni_transfer = self._transfer_olustur(
                profil=profil,
                islem_zamani=islem_zamani,
                miktar=miktar,
                son_sifre_degisim=son_sifre_degisim,
                yazdir=yazdir,
            )
            islemler.append(yeni_transfer)

        return islemler

    def impossible_travel_anomalisi_uret(self, min_mesafe_km=2000, yazdir=True):
        """Aynı göndericinin kısa süre içinde uzak konumlar arası (fiziksel olarak imkânsız) iki işlem yapmasını simüle eder."""
        profil = self._rastgele_musteri_sec()
        konum1 = profil["konum"]
        uzak_konumlar = [
            loc
            for loc in Locs.locations
            if haversine_km(konum1.lat, konum1.lon, loc.lat, loc.lon) >= min_mesafe_km
        ]
        konum2 = random.choice(uzak_konumlar)

        baslangic_zamani = self._rastgele_islem_zamani_uret()
        son_sifre_degisim = self.sifre_degisim_tarihi_uret(baslangic_zamani)

        zamanlar = [
            baslangic_zamani,
            baslangic_zamani + timedelta(minutes=random.randint(5, 20)),
        ]

        islemler = []
        for idx, (konum, islem_zamani) in enumerate(zip([konum1, konum2], zamanlar)):
            miktar = random.randint(5_000, 250_000)
            # İkinci işlem uzak ülkeden yapıldığı için farklı IP ve cihaz üretiyoruz
            ip = profil["ip_adresi"] if idx == 0 else fake.ipv4()
            cid = profil["cihaz_id"] if idx == 0 else fake.uuid4()
            cturu = (
                profil["cihaz_turu"] if idx == 0 else random.choice(cihaz_turu_list)
            )
            os_ver = profil["isletim_sistemi"] if idx == 0 else random.randint(10, 18)

            yeni_transfer = self._transfer_olustur(
                profil=profil,
                islem_zamani=islem_zamani,
                miktar=miktar,
                son_sifre_degisim=son_sifre_degisim,
                konum=konum,
                ip_adresi=ip,
                cihaz_id=cid,
                cihaz_turu=cturu,
                isletim_sistemi=os_ver,
                yazdir=yazdir,
            )
            islemler.append(yeni_transfer)

        return islemler

    def velocity_anomalisi_uret(self, islem_sayisi=None, yazdir=True):
        """Aynı göndericinin saniyeler içinde ardışık çok sayıda işlem yapmasını (hızlı işlem silsilesi) simüle eder."""
        if islem_sayisi is None:
            islem_sayisi = random.randint(6, 10)

        profil = self._rastgele_musteri_sec()
        baslangic_zamani = self._rastgele_islem_zamani_uret()
        son_sifre_degisim = self.sifre_degisim_tarihi_uret(baslangic_zamani)

        islemler = []
        gecen_saniye = 0

        for _ in range(islem_sayisi):
            gecen_saniye += random.randint(5, 25)
            islem_zamani = baslangic_zamani + timedelta(seconds=gecen_saniye)
            miktar = random.randint(1_000, 50_000)

            yeni_transfer = self._transfer_olustur(
                profil=profil,
                islem_zamani=islem_zamani,
                miktar=miktar,
                son_sifre_degisim=son_sifre_degisim,
                yazdir=yazdir,
            )
            islemler.append(yeni_transfer)

        return islemler
