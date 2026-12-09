from datetime import datetime, timedelta
import os
import sqlite3
import pandas as pd
import streamlit as st

# 1. halaman dashboard utama
st.set_page_config(
    page_title="SPK Transaksi Saham",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# judul
st.markdown(
    "<h2 style='text-align: center; margin-bottom: 25px;'>Sistem Pendukung"
    " Keputusan Transaksi Saham</h2>",
    unsafe_allow_html=True,
)

# 2. pembacaan basis data lokal SQLite
def daftar_saham_tersedia():
  if not os.path.exists("saham.db"):
    return []
  conn = sqlite3.connect("saham.db")
  df_tbl = pd.read_sql(
      "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE"
      " 'sqlite_%' ORDER BY name",
      conn,
  )
  conn.close()
  return [nama.replace("_", ".") for nama in df_tbl["name"].tolist()]

def ambil_batas_tanggal(ticker):
  nama_tabel = ticker.replace(".", "_")
  conn = sqlite3.connect("saham.db")
  batas = pd.read_sql(
      f"SELECT MIN(Date) as min_d, MAX(Date) as max_d FROM {nama_tabel}", conn
  )
  conn.close()
  min_d = pd.to_datetime(batas["min_d"].iloc[0]).date()
  max_d = pd.to_datetime(batas["max_d"].iloc[0]).date()
  return min_d, max_d

def ambil_data_saham(ticker, start_date, end_date):
  nama_tabel = ticker.replace(".", "_")
  conn = sqlite3.connect("saham.db")
  str_start = start_date.strftime("%Y-%m-%d")
  str_end = (end_date + timedelta(days=1)).strftime("%Y-%m-%d")

  query_data = (
      f"SELECT * FROM {nama_tabel} "
      f"WHERE Date >= '{str_start}' AND Date < '{str_end}' "
      f"ORDER BY Date ASC"
  )
  df_hasil = pd.read_sql(
      query_data, conn, index_col="Date", parse_dates=["Date"]
  )
  conn.close()
  return df_hasil

# 3. perhitungan indikator teknikal
def hitung_indikator(df, periode_sma, periode_rsi):
  df["SMA"] = df["Close"].rolling(window=periode_sma).mean()

  perubahan_harga = df["Close"].diff()
  gain = perubahan_harga.where(perubahan_harga > 0, 0.0)
  loss = -perubahan_harga.where(perubahan_harga < 0, 0.0)

  avg_gain = gain.ewm(
      alpha=1 / periode_rsi, min_periods=periode_rsi, adjust=False
  ).mean()
  avg_loss = loss.ewm(
      alpha=1 / periode_rsi, min_periods=periode_rsi, adjust=False
  ).mean()

  rs = avg_gain / avg_loss
  df["RSI"] = 100 - (100 / (1 + rs))
  return df

# 4. mesin inferensi rule-based (8 aturan)
def evaluasi_rule_based(
    harga_terakhir,
    sma_terakhir,
    rsi_terakhir,
    rsi_sebelumnya,
    batas_bawah,
    batas_atas,
):
  # kelompok tren naik (Harga > SMA)
  if harga_terakhir > sma_terakhir:
    if rsi_terakhir <= batas_bawah and rsi_terakhir > rsi_sebelumnya:
      status = "Bullish Rebound (Oversold Recovery in Uptrend)"
      saran = (
          "Harga berada di atas rata-rata SMA pada area jenuh jual dan momentum"
          " RSI mulai berbalik menguat. Disarankan mempertimbangkan aksi"
          " Akumulasi Beli (Buy on Weakness)."
      )
      warna = "success"
    elif rsi_terakhir <= batas_bawah and rsi_terakhir <= rsi_sebelumnya:
      status = "Bullish Deep Correction (Falling Momentum in Uptrend)"
      saran = (
          "Harga berada di atas rata-rata SMA dan memasuki area jenuh jual,"
          " namun momentum RSI masih melemah. Disarankan menunggu konfirmasi"
          " pantulan naik (Wait and See) sebelum melakukan pembelian."
      )
      warna = "info"
    elif rsi_terakhir >= batas_atas:
      status = "Bullish Overextended (Overbought in Uptrend)"
      saran = (
          "Penguatan harga telah memasuki area jenuh beli di tengah tren naik."
          " Disarankan mempertimbangkan aksi Jual Bertahap untuk Realisasi"
          " Keuntungan (Take Profit)."
      )
      warna = "warning"
    elif rsi_terakhir >= 50:
      status = "Healthy Uptrend (Positive Momentum)"
      saran = (
          "Harga bergerak di atas rata-rata SMA dengan momentum RSI sehat di"
          " atas garis tengah 50. Tren menguat terjaga, belum terdapat sinyal"
          " beli diskon maupun sinyal jual (Wait and See)."
      )
      warna = "info"
    else:
      status = "Uptrend Weakening (Momentum Below 50)"
      saran = (
          "Harga masih berada di atas rata-rata SMA, namun momentum RSI"
          " melemah di bawah garis tengah 50. Disarankan menunggu konfirmasi"
          " penguatan kembali (Wait and See) serta mewaspadai potensi"
          " pembalikan tren."
      )
      warna = "info"

  # kelompok tren turun (Harga < SMA)
  elif harga_terakhir < sma_terakhir:
    if rsi_terakhir >= batas_atas:
      status = "Bearish Pullback (Overbought in Downtrend)"
      saran = (
          "Kenaikan harga tertahan di area jenuh beli saat tren utama turun."
          " Disarankan mempertimbangkan aksi Jual (Sell / Cut Loss) untuk"
          " membatasi risiko."
      )
      warna = "error"
    elif rsi_terakhir <= batas_bawah:
      status = "Strong Bearish (Oversold in Downtrend)"
      saran = (
          "Tekanan jual dominan di bawah rata-rata SMA pada area jenuh jual."
          " Disarankan menunggu konfirmasi pembalikan tren (Wait and See) dan"
          " belum melakukan aksi beli."
      )
      warna = "info"
    else:
      status = "Bearish Consolidation (Weak Momentum)"
      saran = (
          "Harga bertahan di bawah rata-rata SMA dengan momentum melemah di"
          " area tengah. Belum ada sinyal transaksi (Wait and See) hingga"
          " terbentuk pembalikan tren yang valid."
      )
      warna = "info"

  # kondisi harga yang sejajar sama garis tren (Harga == SMA)
  else:
    status = "Bearish / Neutral Consolidation"
    saran = (
        "Harga penutupan tepat sejajar dengan rata-rata SMA. Belum ada sinyal"
        " transaksi (Wait and See) hingga arah tren terbentuk secara jelas."
    )
    warna = "info"

  return status, saran, warna

# 5. antarmuka pengguna
daftar_saham = daftar_saham_tersedia()

if not daftar_saham:
  st.error(
      "Basis data saham.db tidak ditemukan atau masih kosong. Silakan jalankan"
      " modul Admin (admin_database.py) terlebih dahulu."
  )
else:
  pilihan_saham = st.selectbox(
      "Pilih saham:", options=daftar_saham, index=0, filter_mode=None
  )

  batas_tertua, batas_terbaru = ambil_batas_tanggal(pilihan_saham)
  default_mulai = min(
      batas_terbaru, max(batas_tertua, datetime(2023, 9, 1).date())
  )

  col_tgl1, col_tgl2 = st.columns(2)
  with col_tgl1:
    tgl_mulai = st.date_input(
        "Tanggal Mulai:",
        value=default_mulai,
        min_value=batas_tertua,
        max_value=batas_terbaru,
    )

  maks_tgl_selesai = min(batas_terbaru, tgl_mulai + timedelta(days=1095))
  default_selesai = min(maks_tgl_selesai, datetime(2026, 8, 31).date())
  if default_selesai < tgl_mulai:
    default_selesai = maks_tgl_selesai

  with col_tgl2:
    tgl_selesai = st.date_input(
        "Tanggal Selesai:",
        value=default_selesai,
        min_value=tgl_mulai,
        max_value=maks_tgl_selesai,
    )

  selisih_hari = (tgl_selesai - tgl_mulai).days
  if selisih_hari < 30:
    st.caption(
        "Peringatan: Rentang waktu minimal 30 hari kalender agar indikator"
        " dapat dihitung."
    )
  else:
    st.caption(f"Rentang waktu: {selisih_hari} hari (maksimal hanya 3 tahun)")

  st.markdown("<br>", unsafe_allow_html=True)

  # parameter indikator teknikal
  st.markdown("##### Parameter indikator teknikal")
  col_sma, col_rsi = st.columns(2)
  with col_sma:
    sma_periode = st.slider(
        "Periode SMA (Hari):", min_value=5, max_value=50, value=20, step=1
    )
  with col_rsi:
    rsi_periode = st.slider(
        "Periode RSI (Hari):", min_value=7, max_value=30, value=14, step=1
    )

  col_os, col_ob = st.columns(2)
  with col_os:
    rsi_oversold = st.slider(
        "Ambang batas jenuh jual (oversold):",
        min_value=10,
        max_value=40,
        value=30,
        step=1,
    )
  with col_ob:
    rsi_overbought = st.slider(
        "Ambang batas jenuh beli (overbought):",
        min_value=60,
        max_value=90,
        value=70,
        step=1,
    )

  st.markdown("<br>", unsafe_allow_html=True)

  tombol_analisis = st.button(
      "Mulai analisis", type="primary", use_container_width=True
  )

  # 6. hasil keputusan
  if tombol_analisis:
    if selisih_hari < 30:
      st.error(
          "Gagal memproses: Rentang tanggal tidak valid. Pastikan rentang"
          " waktu minimal 30 hari."
      )
    else:
      df_mentah = ambil_data_saham(pilihan_saham, tgl_mulai, tgl_selesai)

      if df_mentah.empty:
        st.error("Data perdagangan tidak ditemukan pada basis data lokal.")
      else:
        df_indikator = hitung_indikator(
            df_mentah.copy(), sma_periode, rsi_periode
        )
        df_valid = df_indikator.dropna().copy()

        if len(df_valid) < 2:
          st.warning(
              f"Data perdagangan yang tercatat hanya ada {len(df_mentah)} baris,"
              " sehingga tidak mencukupi untuk menghitung indikator periode"
              f" SMA-{sma_periode} dan perbandingan momentum antar-hari."
              " Perpanjang rentang tanggal observasi."
          )
        else:
          baris_terakhir = df_valid.iloc[-1]
          baris_sebelumnya = df_valid.iloc[-2]
          harga_close = float(baris_terakhir["Close"])
          nilai_sma = float(baris_terakhir["SMA"])
          nilai_rsi = float(baris_terakhir["RSI"])
          rsi_sebelumnya = float(baris_sebelumnya["RSI"])
          tgl_terakhir = df_valid.index[-1].strftime("%d-%m-%Y")

          status_pasar, saran_keputusan, tipe_warna = evaluasi_rule_based(
              harga_close,
              nilai_sma,
              nilai_rsi,
              rsi_sebelumnya,
              rsi_oversold,
              rsi_overbought,
          )

          st.markdown("---")

          col_m1, col_m2, col_m3, col_m4 = st.columns(4)
          col_m1.metric("Saham Terpilih", pilihan_saham.replace(".JK", ""))
          col_m2.metric(
              "Harga Penutupan (Close)",
              f"Rp {harga_close:,.0f}",
              f"Per {tgl_terakhir}",
          )

          status_posisi_sma = (
              "Di atas SMA"
              if harga_close > nilai_sma
              else ("Di bawah SMA" if harga_close < nilai_sma else "Sama dengan SMA")
          )
          col_m3.metric(
              f"Nilai SMA-{sma_periode}",
              f"Rp {nilai_sma:,.0f}",
              status_posisi_sma,
          )

          if nilai_rsi <= rsi_oversold:
            label_rsi = "Area Oversold"
          elif nilai_rsi >= rsi_overbought:
            label_rsi = "Area Overbought"
          elif nilai_rsi >= 50:
            label_rsi = "Momentum >= 50"
          else:
            label_rsi = "Momentum < 50"

          col_m4.metric(
              f"Nilai RSI-{rsi_periode}", f"{nilai_rsi:.2f}", label_rsi
          )

          st.markdown("<br>", unsafe_allow_html=True)

          st.markdown("##### Hasil rekomendasi:")
          pesan_rekomendasi = (
              f"**Status Kondisi Pasar:** {status_pasar}\n\n"
              f"**Saran Tindakan:** {saran_keputusan}"
          )

          if tipe_warna == "success":
            st.success(pesan_rekomendasi)
          elif tipe_warna == "warning":
            st.warning(pesan_rekomendasi)
          elif tipe_warna == "error":
            st.error(pesan_rekomendasi)
          else:
            st.info(pesan_rekomendasi)

          st.caption("Sumber Data: Basis Data Lokal SQLite (saham.db)")
          st.caption(
              "Hasil rekomendasi ini merupakan analisis pendukung keputusan"
              " berbasis data historis dan aturan logika teknikal (Rule-Based),"
              " bukan jaminan mutlak pergerakan pasar. Keputusan akhir"
              " transaksi tetap berada sepenuhnya pada pertimbangan mandiri"
              " investor."
          )
