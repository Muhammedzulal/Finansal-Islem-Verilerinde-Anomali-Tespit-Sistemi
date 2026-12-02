from anomali_uretec import AnomaliSimulator
from csv_olustur import veri_uret, csv_kaydet


def main():
    islemler = veri_uret()
    csv_kaydet(islemler)
    print(f"CSV oluşturuldu: {len(islemler)} işlem kaydedildi.")
    sim = AnomaliSimulator("sifre")
    for i in range(0, 10):
        sim.fake_veriler_olustur()
    sim = AnomaliSimulator(anomali_turu="structuring")
    sim.fake_veriler_olustur()
    sim = AnomaliSimulator(anomali_turu="card_testing")
    sim.fake_veriler_olustur()


if __name__ == "__main__":
    main()
