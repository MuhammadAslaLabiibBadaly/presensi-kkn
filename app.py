import streamlit as st
import gspread
import hashlib
import time
from datetime import datetime
import pytz
from oauth2client.service_account import ServiceAccountCredentials

# ================== CONFIG ==================
KOORDINATOR_NPM = "2213020065"
KOORDINATOR_PIN = "KKN2026"
SPREADSHEET_NAME = "Presensi KKN"
TIMEZONE = "Asia/Jakarta"

# ================== GOOGLE AUTH ==================
# Menggunakan secrets.toml yang sudah kamu upload
scope = [
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive"
]

try:
    # Membaca credentials dari secrets.toml
    creds = ServiceAccountCredentials.from_json_keyfile_dict(
        st.secrets["gcp_service_account"], scope
    )
    client = gspread.authorize(creds)
    sheet = client.open(SPREADSHEET_NAME).sheet1
except Exception as e:
    st.error(f"Gagal koneksi ke Google Sheet: {e}")
    st.stop()

# ================== TIME ==================
def now_time():
    return datetime.now(pytz.timezone(TIMEZONE))

def is_presensi_open():
    now = now_time().time()
    # Atur jam sesuai kebutuhan, contoh 06:00 - 18:00 untuk testing
    return datetime.strptime("06:00", "%H:%M").time() <= now <= \
           datetime.strptime("18:00", "%H:%M").time()

# ================== TOKEN ==================
def generate_daily_token():
    today = now_time().strftime("%Y-%m-%d")
    raw = f"KKN-{today}-SECRET"
    return hashlib.sha256(raw.encode()).hexdigest()

# ================== SHEET HELPERS ==================
def get_headers_safe():
    # Memaksa refresh data headers
    return sheet.row_values(1)

def ensure_today_column():
    today = now_time().strftime("%Y-%m-%d")
    headers = get_headers_safe()
    
    if today in headers:
        # Jika sudah ada, kembalikan posisi kolomnya (index + 1)
        return today, headers.index(today) + 1
    else:
        # Jika belum ada, tambah kolom baru
        try:
            # Tambah kolom di sheet
            sheet.add_cols(1)
            # Hitung posisi kolom baru (total header lama + 1)
            new_col_idx = len(headers) + 1
            # Tulis tanggal di header baru
            sheet.update_cell(1, new_col_idx, today)
            return today, new_col_idx
        except Exception as e:
            st.error(f"Error membuat kolom tanggal: {e}")
            return None, None

def find_row_by_npm(npm):
    try:
        # Mencari NPM sebagai string untuk akurasi
        cell = sheet.find(str(npm))
        return cell.row
    except Exception as e:
        # Jika error lain, tetap return None agar tidak crash, tapi catat errornya
        print(f"Error mencari NPM: {e}") 
        return None

def already_present(row, col):
    val = sheet.cell(row, col).value
    return val is not None and val != ""

# ================== UI ==================
st.set_page_config(page_title="Presensi KKN", page_icon="📋")
st.title("📋 Presensi KKN Kelompok 43")

# Cek koneksi sheet di awal
try:
    test_conn = sheet.title
except:
    st.error("Koneksi ke Sheet terputus. Refresh halaman.")
    st.stop()

mode = st.selectbox("Pilih Akses", ["Mahasiswa", "Koordinator"])

# ================== KOORDINATOR ==================
if mode == "Koordinator":
    st.subheader("🔐 Login Koordinator")

    npm_input = st.text_input("NPM Koordinator")
    pin_input = st.text_input("PIN", type="password")

    if st.button("Login"):
        if npm_input == KOORDINATOR_NPM and pin_input == KOORDINATOR_PIN:
            st.session_state['is_koor'] = True
            st.success("Login Berhasil")
        else:
            st.error("NPM atau PIN salah")

    if st.session_state.get('is_koor'):
        st.divider()
        st.write(f"Logged in as: {KOORDINATOR_NPM}")
        
        # Tampilkan Token
        st.subheader("📌 Token Hari Ini")
        st.code(generate_daily_token())

        st.divider()
        if st.button("Presensi Koordinator Hari Ini"):
            with st.spinner("Memproses presensi..."):
                today_str, col_idx = ensure_today_column()
                row_idx = find_row_by_npm(KOORDINATOR_NPM)

                if row_idx and col_idx:
                    if already_present(row_idx, col_idx):
                        st.warning(f"Koordinator sudah presensi pada {today_str}")
                    else:
                        sheet.update_cell(row_idx, col_idx, "Hadir")
                        st.success(f"Presensi berhasil dicatat di kolom {today_str} 🎉")
                else:
                    st.error("Gagal menemukan baris NPM atau kolom Tanggal.")

# ================== MAHASISWA ==================
else:
    st.subheader("🧑‍🎓 Presensi Mahasiswa")

    if not is_presensi_open():
        st.warning("Presensi belum dibuka atau sudah ditutup.")
        st.stop()

    npm_mhs = st.text_input("NPM Mahasiswa")
    token_input = st.text_input("Token Hari Ini", type="password")

    if st.button("Kirim Presensi"):
        if not npm_mhs or not token_input:
            st.warning("Mohon isi NPM dan Token.")
            st.stop()

        with st.spinner("Mengirim data..."):
            # Validasi Token Dulu
            real_token = generate_daily_token()
            
            if token_input != real_token:
                st.error("Token salah! Minta token ke Koordinator.")
                st.stop()

            # Proses Sheet
            today_str, col_idx = ensure_today_column()
            row_idx = find_row_by_npm(npm_mhs)

            if not row_idx:
                st.error(f"NPM {npm_mhs} tidak ditemukan.")
                st.stop()
            
            if not col_idx:
                st.error("Gagal memuat kolom tanggal.")
                st.stop()

            # --- BAGIAN BARU: AMBIL NAMA & PRODI ---
            # Mengambil data dari baris yang ditemukan
            # Kolom 3 = Nama, Kolom 4 = Prodi
            nama_mhs = sheet.cell(row_idx, 3).value
            prodi_mhs = sheet.cell(row_idx, 4).value
            # ---------------------------------------

            # Cek duplikasi
            if already_present(row_idx, col_idx):
                st.info(f"Halo {nama_mhs}, Anda sudah melakukan presensi hari ini.")
            else:
                try:
                    sheet.update_cell(row_idx, col_idx, "Hadir")
                    # Update pesan sukses dengan Nama dan Prodi
                    st.success(f"Halo {nama_mhs} ({prodi_mhs}), Presensi Berhasil! ✅")
                    st.balloons()
                except Exception as e:
                    st.error(f"Gagal menulis ke sheet: {e}")