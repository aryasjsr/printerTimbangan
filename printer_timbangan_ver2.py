import requests
import serial
import threading
import time
import json
from datetime import datetime
from dotenv import load_dotenv
import os

# Muat variabel dari file .env
load_dotenv()

# KONFIGURASI UTAMA (SESUAIKAN DI SINI)

# Konfigurasi Timbangan Mettler Toledo
PORT_TIMBANGAN = '/dev/ttyUSB0'
BAUDRATE_TIMBANGAN = 9600
TIMEOUT_TIMBANGAN = 2

# Konfigurasi Printer Epson TM-U220
PORT_PRINTER = '/dev/usb/lp0'

# Konfigurasi API
API_URL_GET_SCALE = os.getenv('API_URL_GET_SCALE')
API_URL_POST_BERAT = os.getenv('API_URL_POST_BERAT')

# Konfigurasi Interval
# Jeda waktu antar polling trigger untuk membaca timbangan (detik)
INTERVAL_POLLING_TRIGGER = 1


def cek_trigger_api():
    """Mengecek API untuk sinyal trigger pembacaan timbangan."""
    try:
        response = requests.get(API_URL_GET_SCALE, timeout=10)
        # Pastikan respons sukses DAN body tidak kosong sebelum parsing JSON
        if response.status_code == 200 and response.text:
            data = response.json()
            # Asumsi: API akan mengembalikan JSON {'trigger': true} untuk memulai.
            if data.get('status') is True:
                print("[API TRIGGER] Sinyal trigger diterima dari API.")
                return True
        return False
    except requests.exceptions.RequestException:
        # Tidak menampilkan error agar log tidak penuh saat polling
        return False
    except json.JSONDecodeError:
        # Ini terjadi jika response.text ada tapi bukan JSON valid.
        print(f"[API TRIGGER] Gagal mem-parsing JSON dari API. Respons diterima: {response.text}")
        return False


def parse_sics_response(response_bytes):
    """Mem-parsing respons SICS untuk mengekstrak nilai berat numerik."""
    try:
        respons_str = response_bytes.decode('ascii').strip()
        parts = respons_str.split()
        # Memastikan respons stabil (S S) sebelum mengambil nilai
        if len(parts) >= 3 and parts[1] == 'S':
            nilai_str = parts[2]
            return float(nilai_str)
        print(f"[PARSER] [Warning] Format respons tidak dikenali atau timbangan tidak stabil: {respons_str}")
        return None
    except (UnicodeDecodeError, ValueError, IndexError) as e:
        print(f"[PARSER] [Error] Gagal mem-parsing respons: {e}")
        return None


def get_weight_from_tolledo():
    """Menghubungkan ke Mettler, meminta data berat, dan mengembalikan nilainya."""
    ser = None
    try:
        ser = serial.Serial(
            port=PORT_TIMBANGAN, baudrate=BAUDRATE_TIMBANGAN,
            bytesize=serial.EIGHTBITS, parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE, timeout=TIMEOUT_TIMBANGAN
        )
        perintah = b'SI\r\n'  # Send Immediate Weight
        ser.write(perintah)
        respons_bytes = ser.readline()
        if not respons_bytes:
            print("[SCALE READER] [Warning] Tidak ada respons dari timbangan (timeout).")
            return None
        return parse_sics_response(respons_bytes)
    except serial.SerialException as e:
        print(f"[SCALE READER] [Error] Gagal terhubung ke Timbangan di port {PORT_TIMBANGAN}: {e}")
        return None
    finally:
        if ser and ser.is_open:
            ser.close()


def kirim_data_berat_ke_api(nilai_berat):
    """Mengirim data berat ke endpoint API dalam format JSON."""
    payload = {'status': True,'berat': nilai_berat}
    headers = {'Content-Type': 'application/json'}
    try:
        response = requests.post(API_URL_POST_BERAT, headers=headers, json=payload, timeout=10)
        if 200 <= response.status_code < 300:
            print(f"[API POSTER]  Sukses! Data {nilai_berat}kg terkirim. Server merespons: {response.status_code}")
        else:
            print(f"[API POSTER]  Gagal! Server merespons: {response.status_code}, Body: {response.text}")
    except requests.exceptions.RequestException as e:
        print(f"[API POSTER]  Gagal mengirim data karena error jaringan: {e}")


def kirim_ke_printer(data_json):
    """Mencetak data JSON ke printer via file perangkat."""
    print(f"[PRINT-JOB] Memulai pencetakan untuk data: {data_json}")
    try:
        with open(PORT_PRINTER, "wb") as printer:
            printer.write(b'\x1B\x40')  # Reset printer
            
            # Mengambil data dari dictionary
            data_timbangan = data_json.get('data timbangan', 'N/A')
            tanggal = data_json.get('date', 'N/A')

            # Memformat dan mengirim perintah cetak
            printer.write(b'\x1B\x61\x01')  # Center align
            printer.write(b'\x1B\x45\x01')  # Bold on
            printer.write(b'-- TIMBANGAN --\n')
            printer.write(b'\x1B\x45\x00')  # Bold off
            printer.write(b'--------------------\n')
            printer.write(b'\x1B\x61\x00')  # Left align
            printer.write(f"Tanggal : {tanggal}\n".encode('cp437'))
            printer.write(f"Berat   : {data_timbangan} kg\n\n\n".encode('cp437'))
            printer.write(b'\x1D\x56\x01')  # Cut paper
        print(f"[PRINT-JOB]  Sukses mengirim data ke printer.")
    except (FileNotFoundError, PermissionError) as e:
        print(f"[PRINT-JOB]  Gagal membuka file perangkat printer: {e}")

# FUNGSI UNTUK THREADS

def scale_trigger_and_process_thread():
    """THREAD UTAMA: Cek API, jika ada trigger, baca timbangan, kirim ke API, DAN CETAK LANGSUNG."""
    print("[SCALE PROCESS] Thread utama pemroses data timbangan dimulai.")
    while True:
        # Langkah 1: Cek apakah ada trigger dari API
        if cek_trigger_api():
            print("[SCALE PROCESS] Trigger aktif, mencoba membaca berat...")
            berat_aktual = get_weight_from_tolledo()

            if berat_aktual is not None:
                print(f"[SCALE PROCESS] Berat Diterima: {berat_aktual} kg. Memproses...")

                # Langkah 2: Kirim data berat ke API
                
                api_thread = threading.Thread(target=kirim_data_berat_ke_api, args=(berat_aktual,))
                api_thread.start()

                # Langkah 3: Siapkan data dan CETAK LANGSUNG ke printer
             
                sekarang = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                data_untuk_dicetak = {
                    'data timbangan': berat_aktual,
                    'date': sekarang
                }
                print_thread = threading.Thread(target=kirim_ke_printer, args=(data_untuk_dicetak,))
                print_thread.start()
                
            else:
                print(f"[SCALE PROCESS] Trigger diterima, namun gagal membaca data dari timbangan.")
        
        # Selalu tunggu sebelum polling berikutnya untuk menghindari spam API
        time.sleep(INTERVAL_POLLING_TRIGGER)


# PROGRAM UTAMA
if __name__ == "__main__":
    print("=" * 50)
    print("Aplikasi Timbangan & Printer MODE SICS")
    print("=" * 50)

    # Thread untuk mengecek trigger, membaca timbangan, mengirim & mencetak
    scale_thread = threading.Thread(target=scale_trigger_and_process_thread, daemon=True)
    scale_thread.start()

    print("[MAIN] Thread latar belakang telah dimulai.")
    print("[MAIN] Tekan Ctrl+C untuk menghentikan program.")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[MAIN] Program dihentikan oleh pengguna. Selamat tinggal!")

