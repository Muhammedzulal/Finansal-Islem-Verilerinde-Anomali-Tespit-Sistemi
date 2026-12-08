"""Finansal İşlem Anomali Tespit Modeli Eğitimi ve Performans Raporlaması.

veri_hatti.py ile hazırlanan eğitim/test verilerini kullanarak 3 farklı modeli
(Random Forest, HistGradientBoosting, Isolation Forest) eğitir, karşılaştırır,
en iyi modeli kaydeder ve senaryo bazlı yakalama istatistikleri ile grafik raporu üretir.

Çalıştırma:
    python model_egit.py
"""

import os
import sys
from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    IsolationForest,
    RandomForestClassifier,
)
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from veri_hatti import CIKTI_KLASORU, veri_hatti_calistir

KLASOR = Path(__file__).resolve().parent
MODEL_KLASORU = KLASOR / "modeller"
RAPOR_KLASORU = KLASOR / "raporlar"

RESET = "\033[0m"
BOLD = "\033[1m"
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"


def _terminal_hazirla():
    os.system("")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def verileri_hazirla():
    """Eğitim ve test veri setlerini veri_hatti üzerinden tazeleyerek yükler."""
    egitim, test, oznitelikler = veri_hatti_calistir()
    X_egitim = egitim[oznitelikler]
    y_egitim = egitim["is_anomaly"].to_numpy()
    X_test = test[oznitelikler]
    y_test = test["is_anomaly"].to_numpy()
    senaryo_test = test["uretim_senaryosu"].to_numpy()
    return X_egitim, y_egitim, X_test, y_test, senaryo_test, oznitelikler


def modelleri_egit_ve_degerlendir(X_egitim, y_egitim, X_test, y_test):
    """Denetimli (RF, HistGB) ve Denetimsiz (Isolation Forest) modelleri eğitir ve ölçer."""
    sonuclar = []

    # 1) Random Forest (Dengeli sınıf ağırlıklı)
    rf = RandomForestClassifier(
        n_estimators=300,
        max_depth=16,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    rf.fit(X_egitim, y_egitim)
    rf_olasilik = rf.predict_proba(X_test)[:, 1]
    rf_tahmin = (rf_olasilik >= 0.5).astype(int)
    sonuclar.append(_metrik_paketle("Random Forest (Denetimli)", rf, y_test, rf_tahmin, rf_olasilik))

    # 2) HistGradientBoosting (Dengeli sınıf ağırlıklı)
    hgb = HistGradientBoostingClassifier(
        max_iter=250,
        learning_rate=0.06,
        max_depth=8,
        class_weight="balanced",
        random_state=42,
    )
    hgb.fit(X_egitim, y_egitim)
    hgb_olasilik = hgb.predict_proba(X_test)[:, 1]
    hgb_tahmin = (hgb_olasilik >= 0.5).astype(int)
    sonuclar.append(
        _metrik_paketle("HistGradientBoosting (Denetimli)", hgb, y_test, hgb_tahmin, hgb_olasilik)
    )

    # 3) Isolation Forest (Denetimsiz - sadece özellik dağılımından anomali bulur)
    anomali_orani = float(np.mean(y_egitim))
    iso = IsolationForest(
        n_estimators=200,
        contamination=max(0.01, min(0.10, anomali_orani)),
        random_state=42,
        n_jobs=-1,
    )
    iso.fit(X_egitim)
    iso_skor = -iso.decision_function(X_test)  # Yüksek skor = daha anormal
    iso_tahmin = (iso.predict(X_test) == -1).astype(int)
    sonuclar.append(
        _metrik_paketle("Isolation Forest (Denetimsiz)", iso, y_test, iso_tahmin, iso_skor)
    )

    return sonuclar


def _metrik_paketle(ad, model, y_gercek, y_tahmin, skorlar):
    tn, fp, fn, tp = confusion_matrix(y_gercek, y_tahmin).ravel()
    return {
        "ad": ad,
        "model": model,
        "tahmin": y_tahmin,
        "skor": skorlar,
        "accuracy": accuracy_score(y_gercek, y_tahmin),
        "precision": precision_score(y_gercek, y_tahmin, zero_division=0),
        "recall": recall_score(y_gercek, y_tahmin, zero_division=0),
        "f1": f1_score(y_gercek, y_tahmin, zero_division=0),
        "roc_auc": roc_auc_score(y_gercek, skorlar),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
    }


def senaryo_bazli_analiz(y_test, y_tahmin, senaryo_test):
    """Her bir anomali türü ve NORMAL sınıfı için yakalama/kaçırma tablosu üretir."""
    df_analiz = pd.DataFrame(
        {"senaryo": senaryo_test, "gercek": y_test, "tahmin": y_tahmin}
    )
    satirlar = []
    for senaryo, grup in df_analiz.groupby("senaryo"):
        toplam = len(grup)
        if senaryo == "NORMAL":
            dogru = int((grup["tahmin"] == 0).sum())
            hatali = int((grup["tahmin"] == 1).sum())
            basari = (dogru / toplam) * 100
            satirlar.append((senaryo, toplam, dogru, hatali, basari))
        else:
            yakalanan = int((grup["tahmin"] == 1).sum())
            kacirilan = int((grup["tahmin"] == 0).sum())
            basari = (yakalanan / toplam) * 100
            satirlar.append((senaryo, toplam, yakalanan, kacirilan, basari))
    return sorted(satirlar, key=lambda x: (x[0] == "NORMAL", x[0]))


def grafik_raporu_olustur(en_iyi, senaryo_tablosu, oznitelikler, cikti_yolu):
    """Hocaya sunumda gösterilebilecek 3 panelli profesyonel performans grafiği çizer."""
    fig, axes = plt.subplots(1, 3, figsize=(18, 5.5))
    fig.suptitle(
        f"Anomali Tespit Modeli Performans Raporu — {en_iyi['ad']}",
        fontsize=14,
        fontweight="bold",
    )

    # 1) Confusion Matrix
    cm = np.array([[en_iyi["tn"], en_iyi["fp"]], [en_iyi["fn"], en_iyi["tp"]]])
    ax0 = axes[0]
    im = ax0.imshow(cm, cmap="Blues")
    ax0.set_title("Karmaşıklık Matrisi (Confusion Matrix)", fontweight="bold")
    ax0.set_xticks([0, 1])
    ax0.set_yticks([0, 1])
    ax0.set_xticklabels(["Tahmin: Normal", "Tahmin: Anomali"])
    ax0.set_yticklabels(["Gerçek: Normal", "Gerçek: Anomali"])
    etiketler = [["Doğru Normal\n(TN)", "Yanlış Alarm\n(FP)"], ["Kaçırılan Anomali\n(FN)", "Yakalanan Anomali\n(TP)"]]
    for i in range(2):
        for j in range(2):
            renk = "white" if cm[i, j] > cm.max() / 2 else "black"
            ax0.text(j, i, f"{etiketler[i][j]}\n{cm[i, j]}", ha="center", va="center", color=renk, fontweight="bold")

    # 2) Senaryo Bazlı Yakalama Oranı (%)
    ax1 = axes[1]
    anomali_satirlari = [s for s in senaryo_tablosu if s[0] != "NORMAL"]
    adlar = [s[0] for s in anomali_satirlari]
    oranlar = [s[4] for s in anomali_satirlari]
    renkler = ["#2ecc71" if o >= 80 else "#f39c12" if o >= 50 else "#e74c3c" for o in oranlar]
    barlar = ax1.barh(adlar, oranlar, color=renkler)
    ax1.set_xlim(0, 112)
    ax1.set_title("Anomali Türüne Göre Yakalama Oranı (%)", fontweight="bold")
    ax1.set_xlabel("Yakalama Başarısı (%)")
    for bar, oran, satir in zip(barlar, oranlar, anomali_satirlari):
        ax1.text(
            bar.get_width() + 1.5,
            bar.get_y() + bar.get_height() / 2,
            f"%{oran:.1f} ({satir[2]}/{satir[1]})",
            va="center",
            fontsize=9,
            fontweight="bold",
        )

    # 3) En Önemli 10 Öznitelik (Feature Importance)
    ax2 = axes[2]
    model = en_iyi["model"]
    if hasattr(model, "feature_importances_"):
        onemler = model.feature_importances_
        sirali_idx = np.argsort(onemler)[-10:]
        ax2.barh([oznitelikler[i] for i in sirali_idx], onemler[sirali_idx], color="#3498db")
        ax2.set_title("Modelin En Çok Kullandığı 10 Öznitelik", fontweight="bold")
        ax2.set_xlabel("Önem Skoru")
    else:
        ax2.text(0.5, 0.5, "Bu modelde doğrudan\nfeature_importances_ yok.", ha="center", va="center")
        ax2.set_title("Öznitelik Önemi")

    plt.tight_layout()
    cikti_yolu.parent.mkdir(exist_ok=True)
    plt.savefig(cikti_yolu, dpi=150)
    plt.close(fig)


def raporu_yazdir(sonuclar, en_iyi, senaryo_tablosu, oznitelikler, model_yolu, grafik_yolu):
    print(f"\n{CYAN}{BOLD}{'=' * 84}")
    print("  🤖 FİNANSAL ANOMALİ TESPİT MODELİ — KARŞILAŞTIRMA VE PERFORMANS RAPORU")
    print(f"{'=' * 84}{RESET}\n")

    print(
        f"{BOLD}{'MODEL ADI':<34} | {'ACC':>7} | {'PREC':>7} | {'RECALL':>7} | "
        f"{'F1':>7} | {'AUC':>7} | {'TP/FN/FP'}{RESET}"
    )
    print("-" * 84)
    for s in sonuclar:
        secili = " ★" if s["ad"] == en_iyi["ad"] else "  "
        renk = GREEN if s["ad"] == en_iyi["ad"] else RESET
        print(
            f"{renk}{s['ad']:<32}{secili} | "
            f"%{s['accuracy']*100:>5.2f} | %{s['precision']*100:>5.2f} | "
            f"%{s['recall']*100:>5.2f} | %{s['f1']*100:>5.2f} | "
            f"%{s['roc_auc']*100:>5.2f} | "
            f"{s['tp']}/{s['fn']}/{s['fp']}{RESET}"
        )

    toplam_anomali = en_iyi["tp"] + en_iyi["fn"]
    toplam_normal = en_iyi["tn"] + en_iyi["fp"]

    print(f"\n{CYAN}{BOLD}▶ SEÇİLEN EN İYİ MODEL: {en_iyi['ad']}{RESET}")
    print(f"  • Test Setindeki Toplam İşlem   : {toplam_anomali + toplam_normal:,}")
    print(f"  • {GREEN}Doğru Yakalanan Anomali (TP){RESET}  : {en_iyi['tp']} / {toplam_anomali} (%{en_iyi['recall']*100:.2f})")
    print(f"  • {RED}Kaçırılan Anomali (FN){RESET}        : {en_iyi['fn']} / {toplam_anomali}")
    print(f"  • {YELLOW}Yanlış Alarm / Normal->Anomali (FP){RESET}: {en_iyi['fp']} / {toplam_normal}")
    print(f"  • {GREEN}Doğru Normal Tahmini (TN){RESET}     : {en_iyi['tn']} / {toplam_normal}")

    print(f"\n{BOLD}▶ SENARYO BAZLI YAKALAMA İSTATİSTİKLERİ (TEST KÜMESİ):{RESET}")
    print(f"  {'SENARYO':<20} | {'TOPLAM':>6} | {'YAKALANAN / DOĞRU':>17} | {'KAÇIRILAN / HATA':>16} | {'BAŞARI'}")
    print("  " + "-" * 78)
    for senaryo, toplam, dogru, hatali, basari in senaryo_tablosu:
        renk = GREEN if basari >= 80 else YELLOW if basari >= 50 else RED
        print(
            f"  {senaryo:<20} | {toplam:>6} | {dogru:>17} | {hatali:>16} | "
            f"{renk}%{basari:>6.2f}{RESET}"
        )

    if hasattr(en_iyi["model"], "feature_importances_"):
        onemler = en_iyi["model"].feature_importances_
        sirali = np.argsort(onemler)[::-1][:8]
        print(f"\n{BOLD}▶ MODELİN KARAR VERİRKEN EN ÇOK KULLANDIĞI ÖZNİTELİKLER:{RESET}")
        for idx in sirali:
            print(f"    - {oznitelikler[idx]:<32}: %{onemler[idx]*100:>5.2f}")

    print(f"\n{BOLD}▶ KAYDEDİLEN ÇIKTILAR:{RESET}")
    print(f"    🧠 Eğitilmiş Model   : {model_yolu}")
    print(f"    📈 Performans Grafiği: {grafik_yolu}")
    print(f"    📂 Eğitim/Test Verisi: {CIKTI_KLASORU}")
    print(f"{CYAN}{BOLD}{'=' * 84}{RESET}\n")


def main():
    _terminal_hazirla()
    print(f"{YELLOW}⏳ Veri hattı çalıştırılıyor (öznitelik mühendisliği + ölçekleme)...{RESET}")
    X_egitim, y_egitim, X_test, y_test, senaryo_test, oznitelikler = verileri_hazirla()

    print(f"{YELLOW}⏳ 3 farklı makine öğrenimi modeli eğitiliyor ve test ediliyor...{RESET}")
    sonuclar = modelleri_egit_ve_degerlendir(X_egitim, y_egitim, X_test, y_test)

    # En yüksek F1-Score değerine sahip modeli seç (eşitlikte ROC-AUC)
    en_iyi = max(sonuclar, key=lambda s: (s["f1"], s["roc_auc"]))
    senaryo_tablosu = senaryo_bazli_analiz(y_test, en_iyi["tahmin"], senaryo_test)

    MODEL_KLASORU.mkdir(exist_ok=True)
    model_yolu = MODEL_KLASORU / "en_iyi_anomali_modeli.joblib"
    joblib.dump(
        {"model": en_iyi["model"], "oznitelikler": oznitelikler, "model_adi": en_iyi["ad"]},
        model_yolu,
    )

    grafik_yolu = RAPOR_KLASORU / "model_performans.png"
    grafik_raporu_olustur(en_iyi, senaryo_tablosu, oznitelikler, grafik_yolu)

    raporu_yazdir(sonuclar, en_iyi, senaryo_tablosu, oznitelikler, model_yolu, grafik_yolu)


if __name__ == "__main__":
    main()
