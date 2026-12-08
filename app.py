"""Finansal İşlem Anomali Tespit Sistemi — Web Arayüzü (Streamlit)

Çalıştırma:
    pip install -r requirements.txt
    streamlit run app.py

Arayüz mevcut scriptleri (main.py, model_egit.py) değiştirmeden, ayrı bir süreç
olarak çalıştırır ve ürettikleri dosyaları (CSV, XLSX, SQLite, model, grafik) gösterir.
"""

import os
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import joblib
import pandas as pd
import streamlit as st

KLASOR = Path(__file__).resolve().parent
CSV_DOSYASI = KLASOR / "banka_islemleri.csv"
EXCEL_DOSYASI = KLASOR / "banka_islemleri.xlsx"
DB_DOSYASI = KLASOR / "banka_islemleri.db"
MODEL_DOSYASI = KLASOR / "modeller" / "en_iyi_anomali_modeli.joblib"
GRAFIK_DOSYASI = KLASOR / "raporlar" / "model_performans.png"
TEST_DOSYASI = KLASOR / "veri" / "test.csv"
LOG_KLASORU = KLASOR / "raporlar"

ANSI = re.compile(r"\x1b\[[0-9;]*m")

st.set_page_config(page_title="Anomali Tespit Sistemi", page_icon="🏦", layout="wide")


# ----------------------------------------------------------------------------
# Yardımcılar
# ----------------------------------------------------------------------------
def dosya_bilgisi(yol: Path) -> str:
    if not yol.exists():
        return "❌ Yok"
    boyut = yol.stat().st_size / 1024
    zaman = datetime.fromtimestamp(yol.stat().st_mtime).strftime("%d.%m.%Y %H:%M")
    birim = f"{boyut / 1024:.1f} MB" if boyut > 1024 else f"{boyut:.0f} KB"
    return f"✅ {birim} · {zaman}"


def script_calistir(script: str, baslik: str) -> bool:
    """Scripti ayrı süreçte çalıştırır, çıktısını canlı gösterir ve log dosyasına yazar."""
    ortam = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    satirlar = []
    with st.status(f"{baslik} çalışıyor...", expanded=True) as durum:
        kutu = st.empty()
        baslangic = time.perf_counter()
        surec = subprocess.Popen(
            [sys.executable, script],
            cwd=KLASOR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=ortam,
        )
        son_guncelleme = 0.0
        for satir in surec.stdout:
            satirlar.append(ANSI.sub("", satir.rstrip()))
            # 10.000 satırlık akışta arayüzü boğmamak için ~4 kez/sn güncelle
            if time.perf_counter() - son_guncelleme > 0.25:
                kutu.code("\n".join(satirlar[-25:]), language=None)
                son_guncelleme = time.perf_counter()
        surec.wait()
        kutu.code("\n".join(satirlar[-25:]), language=None)
        sure = time.perf_counter() - baslangic

        LOG_KLASORU.mkdir(exist_ok=True)
        (LOG_KLASORU / f"son_{Path(script).stem}_log.txt").write_text(
            "\n".join(satirlar), encoding="utf-8"
        )

        if surec.returncode == 0:
            durum.update(label=f"{baslik} tamamlandı ({sure:.1f} sn)", state="complete", expanded=False)
            return True
        durum.update(label=f"{baslik} hata verdi (kod {surec.returncode})", state="error")
        return False


@st.cache_data(show_spinner=False)
def csv_oku(yol: str, degisim: float) -> pd.DataFrame:
    df = pd.read_csv(yol, encoding="utf-8-sig")
    df["islem_zamani"] = pd.to_datetime(df["islem_zamani"], format="mixed")
    df["aciklama"] = df["aciklama"].fillna("")
    return df


@st.cache_data(show_spinner=False)
def excel_oku(yol: str, degisim: float) -> dict:
    return pd.read_excel(yol, sheet_name=None)


@st.cache_resource(show_spinner=False)
def model_yukle(yol: str, degisim: float):
    return joblib.load(yol)


def indir_butonu(yol: Path, etiket: str, mime: str):
    if yol.exists():
        st.download_button(etiket, yol.read_bytes(), file_name=yol.name, mime=mime, width="stretch")


# ----------------------------------------------------------------------------
# Kenar çubuğu: işlemler ve dosya durumu
# ----------------------------------------------------------------------------
with st.sidebar:
    st.title("🏦 Kontrol Paneli")

    st.subheader("1 · Veri üretimi")
    st.caption("`main.py` — 10.000 işlem üretir, CSV / XLSX / SQLite olarak kaydeder.")
    veri_btn = st.button("▶ Veri Üret", type="primary", width="stretch")

    st.subheader("2 · Model eğitimi")
    st.caption("`model_egit.py` — veri hattı + RF / HistGB / Isolation Forest.")
    egit_btn = st.button("▶ Modeli Eğit", type="primary", width="stretch", disabled=not CSV_DOSYASI.exists())

    st.subheader("Tümü")
    hepsi_btn = st.button("⏩ Üret + Eğit", width="stretch")

    st.divider()
    st.subheader("📁 Dosyalar")
    for ad, yol in [
        ("CSV", CSV_DOSYASI),
        ("Excel", EXCEL_DOSYASI),
        ("SQLite", DB_DOSYASI),
        ("Model", MODEL_DOSYASI),
        ("Grafik", GRAFIK_DOSYASI),
    ]:
        st.markdown(f"**{ad}:** {dosya_bilgisi(yol)}")

st.title("Finansal İşlem Verilerinde Anomali Tespit Sistemi")

# Buton aksiyonları ana alanda çalışsın ki çıktı geniş görünsün
if veri_btn or hepsi_btn:
    ok = script_calistir("main.py", "Veri üretimi")
    if ok and hepsi_btn:
        ok = script_calistir("model_egit.py", "Model eğitimi")
    if ok:
        st.cache_data.clear()
        st.cache_resource.clear()
        st.toast("İşlem tamamlandı, sayfa güncelleniyor", icon="✅")
        time.sleep(1)
        st.rerun()

if egit_btn:
    if script_calistir("model_egit.py", "Model eğitimi"):
        st.cache_resource.clear()
        st.toast("Model eğitildi", icon="🤖")
        time.sleep(1)
        st.rerun()

if not CSV_DOSYASI.exists():
    st.info("Henüz veri yok. Soldan **Veri Üret** butonuna basın.")
    st.stop()

df = csv_oku(str(CSV_DOSYASI), CSV_DOSYASI.stat().st_mtime)

sekme_ozet, sekme_veri, sekme_excel, sekme_db, sekme_model, sekme_log = st.tabs(
    ["📊 Özet", "🔎 İşlemler", "📗 Excel", "🗄️ SQLite", "🤖 Model", "📜 Loglar"]
)

# ----------------------------------------------------------------------------
# Özet
# ----------------------------------------------------------------------------
with sekme_ozet:
    toplam = len(df)
    anomali = int(df["is_anomaly"].sum())
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Toplam işlem", f"{toplam:,}")
    k2.metric("Anomali", f"{anomali:,}", f"%{anomali / toplam * 100:.2f}", delta_color="off")
    k3.metric("Tekil gönderen", f"{df['gonderen_id'].nunique():,}")
    k4.metric("Toplam hacim (TRY)", f"{df.loc[df.para_birimi == 'TRY', 'miktar'].sum() / 1e6:,.1f} M")

    s1, s2 = st.columns(2)
    with s1:
        st.markdown("**Anomali senaryolarının dağılımı**")
        dagilim = df.loc[df.is_anomaly == 1, "uretim_senaryosu"].value_counts()
        st.bar_chart(dagilim, horizontal=True)
    with s2:
        st.markdown("**Saate göre işlem sayısı**")
        saatlik = (
            df.assign(saat=df.islem_zamani.dt.hour, tur=df.is_anomaly.map({0: "Normal", 1: "Anomali"}))
            .groupby(["saat", "tur"]).size().unstack(fill_value=0)
        )
        st.bar_chart(saatlik)

    s3, s4 = st.columns(2)
    with s3:
        st.markdown("**Günlük işlem sayısı**")
        st.line_chart(df.set_index("islem_zamani").resample("D").size().rename("İşlem"))
    with s4:
        st.markdown("**İşlem türü ve hesap türü**")
        st.dataframe(
            pd.crosstab(df.islem_turu, df.gonderen_hesap_turu, margins=True, margins_name="Toplam"),
            width="stretch",
        )

    st.markdown("**İşlem konumları** (kırmızı: anomali)")
    harita = df.rename(columns={"enlem": "lat", "boylam": "lon"})[["lat", "lon", "is_anomaly"]].copy()
    harita["renk"] = harita.is_anomaly.map({0: "#1f77b4", 1: "#e3342f"})
    harita["boyut"] = harita.is_anomaly.map({0: 20_000, 1: 80_000})
    st.map(harita, latitude="lat", longitude="lon", color="renk", size="boyut")

# ----------------------------------------------------------------------------
# İşlemler (filtrelenebilir tablo)
# ----------------------------------------------------------------------------
with sekme_veri:
    f1, f2, f3, f4 = st.columns([2, 2, 2, 3])
    senaryolar = f1.multiselect("Senaryo", sorted(df.uretim_senaryosu.unique()))
    ulkeler = f2.multiselect("Ülke", sorted(df.ulke.unique()))
    turler = f3.multiselect("İşlem türü", sorted(df.islem_turu.unique()))
    arama = f4.text_input("Ara (isim, IBAN, şehir, gönderen ID)")
    tutar = st.slider(
        "Tutar aralığı", 0, int(df.miktar.max()), (0, int(df.miktar.max())), step=1000
    )
    sadece_anomali = st.toggle("Sadece anomaliler")

    g = df
    if senaryolar:
        g = g[g.uretim_senaryosu.isin(senaryolar)]
    if ulkeler:
        g = g[g.ulke.isin(ulkeler)]
    if turler:
        g = g[g.islem_turu.isin(turler)]
    if sadece_anomali:
        g = g[g.is_anomaly == 1]
    g = g[g.miktar.between(*tutar)]
    if arama:
        maske = pd.Series(False, index=g.index)
        for kol in ["gonderen_ad_soyad", "alici_ad_soyad", "gonderen_iban", "alici_iban", "sehir", "gonderen_id"]:
            maske |= g[kol].astype(str).str.contains(arama, case=False, na=False)
        g = g[maske]

    st.caption(f"{len(g):,} işlem gösteriliyor")
    st.dataframe(
        g.sort_values("islem_zamani", ascending=False),
        width="stretch",
        height=520,
        hide_index=True,
        column_config={
            "miktar": st.column_config.NumberColumn("Miktar", format="%d"),
            "is_anomaly": st.column_config.CheckboxColumn("Anomali"),
            "islem_zamani": st.column_config.DatetimeColumn("Zaman", format="DD.MM.YYYY HH:mm:ss"),
        },
    )
    st.download_button(
        "⬇ Filtrelenmiş veriyi CSV indir",
        g.to_csv(index=False).encode("utf-8-sig"),
        file_name="filtrelenmis_islemler.csv",
        mime="text/csv",
    )

    st.markdown("#### Gönderen geçmişi")
    gonderen = st.selectbox(
        "Bir gönderen seçin (anomalisi olanlar önce)",
        df.sort_values("is_anomaly", ascending=False).gonderen_id.drop_duplicates().tolist(),
        format_func=lambda i: f"{i} — {df.loc[df.gonderen_id == i, 'gonderen_ad_soyad'].iloc[0]}",
    )
    gecmis = df[df.gonderen_id == gonderen].sort_values("islem_zamani")
    st.dataframe(
        gecmis[["islem_zamani", "miktar", "para_birimi", "islem_turu", "sehir", "ulke", "ip_adresi", "uretim_senaryosu"]],
        width="stretch",
        hide_index=True,
    )

# ----------------------------------------------------------------------------
# Excel dosyası
# ----------------------------------------------------------------------------
with sekme_excel:
    if not EXCEL_DOSYASI.exists():
        st.info("Excel dosyası henüz oluşturulmadı.")
    else:
        st.caption(f"`{EXCEL_DOSYASI.name}` · {dosya_bilgisi(EXCEL_DOSYASI)}")
        sayfalar = excel_oku(str(EXCEL_DOSYASI), EXCEL_DOSYASI.stat().st_mtime)
        for sayfa_tab, (ad, tablo) in zip(st.tabs(list(sayfalar)), sayfalar.items()):
            with sayfa_tab:
                if "is_anomaly" in tablo.columns:
                    st.dataframe(
                        tablo.style.apply(
                            lambda r: ["background-color: #FCE4D6" if r.is_anomaly == 1 else "" for _ in r],
                            axis=1,
                        ) if len(tablo) <= 20_000 else tablo,
                        width="stretch",
                        height=520,
                        hide_index=True,
                    )
                else:
                    st.dataframe(tablo, width="stretch", hide_index=True)
        indir_butonu(
            EXCEL_DOSYASI,
            "⬇ Excel dosyasını indir",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

# ----------------------------------------------------------------------------
# SQLite
# ----------------------------------------------------------------------------
with sekme_db:
    if not DB_DOSYASI.exists():
        st.info("Veritabanı henüz oluşturulmadı.")
    else:
        sorgu = st.text_area(
            "SQL sorgusu (salt okunur)",
            "SELECT uretim_senaryosu, COUNT(*) AS adet, ROUND(AVG(miktar)) AS ort_tutar\n"
            "FROM islemler GROUP BY uretim_senaryosu ORDER BY adet DESC",
            height=110,
        )
        if st.button("Sorguyu çalıştır"):
            try:
                with sqlite3.connect(f"file:{DB_DOSYASI}?mode=ro", uri=True) as conn:
                    st.dataframe(pd.read_sql_query(sorgu, conn), width="stretch", hide_index=True)
            except Exception as hata:
                st.error(f"Sorgu hatası: {hata}")
        indir_butonu(DB_DOSYASI, "⬇ SQLite dosyasını indir", "application/x-sqlite3")

# ----------------------------------------------------------------------------
# Model
# ----------------------------------------------------------------------------
with sekme_model:
    if not MODEL_DOSYASI.exists():
        st.info("Model henüz eğitilmedi. Soldan **Modeli Eğit** butonuna basın.")
    else:
        paket = model_yukle(str(MODEL_DOSYASI), MODEL_DOSYASI.stat().st_mtime)
        st.markdown(f"**Seçilen model:** {paket['model_adi']} · {dosya_bilgisi(MODEL_DOSYASI)}")

        if GRAFIK_DOSYASI.exists():
            st.image(str(GRAFIK_DOSYASI), width="stretch")

        if TEST_DOSYASI.exists():
            st.markdown("#### Test kümesi tahminleri")
            test = pd.read_csv(TEST_DOSYASI, encoding="utf-8-sig")
            eksik = [c for c in paket["oznitelikler"] if c not in test.columns]
            if eksik:
                st.warning("Test verisi bu modelle uyumsuz; modeli yeniden eğitin.")
            else:
                model = paket["model"]
                X = test[paket["oznitelikler"]]
                if hasattr(model, "predict_proba"):
                    skor = model.predict_proba(X)[:, 1]
                else:
                    skor = -model.decision_function(X)
                esik = st.slider("Alarm eşiği", 0.0, 1.0, 0.5, 0.05)
                tahmin = (skor >= esik).astype(int)

                y = test["is_anomaly"].to_numpy()
                tp = int(((tahmin == 1) & (y == 1)).sum())
                fp = int(((tahmin == 1) & (y == 0)).sum())
                fn = int(((tahmin == 0) & (y == 1)).sum())
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Yakalanan anomali (TP)", tp)
                m2.metric("Kaçırılan (FN)", fn)
                m3.metric("Yanlış alarm (FP)", fp)
                m4.metric("Recall", f"%{tp / max(tp + fn, 1) * 100:.1f}")

                sonuc = pd.DataFrame(
                    {
                        "senaryo": test["uretim_senaryosu"],
                        "gercek": y,
                        "tahmin": tahmin,
                        "anomali_skoru": skor,
                    }
                )
                st.markdown("**Senaryo bazında yakalama**")
                st.dataframe(
                    sonuc.groupby("senaryo")
                    .agg(toplam=("gercek", "size"), alarm=("tahmin", "sum"))
                    .assign(oran=lambda t: (t.alarm / t.toplam * 100).round(1)),
                    width="stretch",
                )
                st.markdown("**Hatalı tahminler**")
                st.dataframe(
                    sonuc[sonuc.gercek != sonuc.tahmin].sort_values("anomali_skoru", ascending=False),
                    width="stretch",
                    hide_index=True,
                    column_config={
                        "anomali_skoru": st.column_config.ProgressColumn("Skor", min_value=0.0, max_value=1.0, format="%.2f")
                    },
                )
        indir_butonu(MODEL_DOSYASI, "⬇ Modeli indir (.joblib)", "application/octet-stream")

# ----------------------------------------------------------------------------
# Loglar
# ----------------------------------------------------------------------------
with sekme_log:
    for script in ["main", "model_egit"]:
        yol = LOG_KLASORU / f"son_{script}_log.txt"
        st.markdown(f"**{script}.py — son çalıştırma**")
        if yol.exists():
            satirlar = yol.read_text(encoding="utf-8").splitlines()
            if len(satirlar) > 300:
                st.caption(f"{len(satirlar):,} satır; ilk 20 ve son 120 satır gösteriliyor.")
                satirlar = satirlar[:20] + ["…"] + satirlar[-120:]
            st.code("\n".join(satirlar), language=None)
        else:
            st.caption("Henüz arayüzden çalıştırılmadı.")
