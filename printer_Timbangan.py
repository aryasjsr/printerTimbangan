import requests
import serial
import threading
import time
import json

#  KONFIGURASI UTAMA (SESUAIKAN DI SINI) 

#  Konfigurasi Timbangan Mettler Toledo 
PORT_TIMBANGAN = '/dev/ttyUSB0'  
BAUDRATE_TIMBANGAN = 9600
TIMEOUT_TIMBANGAN = 2 

#  Konfigurasi Printer Epson TM-U220 
PORT_PRINTER = '/dev/usb/lp0'

#  Konfigurasi API 
API_URL_GET_SCALE = 'https://api.contoh.com/ambil-data-timbangan'
API_URL_POST_BERAT = 'https://api.contoh.com/terima-data-timbangan'
API_URL_GET_JOBS = 'https://api.contoh.com/ambil-job-cetak'

#  Konfigurasi Interval 
INTERVAL_BACA_TIMBANGAN = 5  # Jeda waktu antar pembacaan data (detik)
INTERVAL_AMBIL_JOBS = 5      # Jeda waktu antar pengambilan job dari API (detik)


def cek_trigger_api():
    """Mengecek API untuk sinyal trigger pembacaan timbangan."""
    try:
        response = requests.get(API_URL_GET_SCALE, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data.get('trigger') is True:
                print("[API TRIGGER] Sinyal trigger diterima dari API.")
                return True
        return False  
    except requests.exceptions.RequestException:
        return False
    except json.JSONDecodeError:
        print(f"[API TRIGGER] Gagal mem-parsing JSON dari API trigger.")
        return False
    
def parse_sics_response(response_bytes):
    """Mem-parsing respons SICS untuk mengekstrak nilai berat numerik."""
    try:
        respons_str = response_bytes.decode('ascii').strip()
        parts = respons_str.split()
        if len(parts) >= 3:
            nilai_str = parts[2]
            return float(nilai_str)
        print(f"[PARSER] [Warning] Format respons tidak dikenali: {respons_str}")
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
        perintah = b'SI\r\n'
        ser.write(perintah)
        respons_bytes = ser.readline()
        if not respons_bytes:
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
    payload = {'berat': nilai_berat, 'unit': 'kg'}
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
    """Mencetak data JSON ke printer via file perangkat"""
    print(f"[PRINT-JOB] Memulai pencetakan untuk data: {data_json}")
    try:
        with open(PORT_PRINTER, "wb") as printer:
            printer.write(b'\x1B\x40')
            data_timbangan = data_json.get('data timbangan', 'N/A')
            tanggal = data_json.get('date', 'N/A')
            printer.write(b'\x1B\x61\x01') # Center align
            printer.write(b'\x1B\x45\x01') # Bold on
            printer.write(b'-- TIMBANGAN --\n')
            printer.write(b'\x1B\x45\x00') # Bold off
            printer.write(b'--------------------\n')
            printer.write(b'\x1B\x61\x00') # Left align
            printer.write(f"Tanggal : {tanggal}\n".encode('cp437'))
            printer.write(f"Berat   : {data_timbangan} kg\n\n\n".encode('cp437'))
            printer.write(b'\x1D\x56\x01') # Cut paper
        print(f"[PRINT-JOB]  Sukses mengirim data ke printer.")
    except (FileNotFoundError, PermissionError) as e:
        print(f"[PRINT-JOB]  Gagal membuka file perangkat printer: {e}")

#  FUNGSI UNTUK THREADS 

def scale_reader_and_poster_thread():
    """THREAD 1: Terus menerus membaca timbangan dan mengirim data ke API."""
    print("[SCALE READER] Thread pembaca timbangan dan pengirim API dimulai.")
    while True:
        if cek_trigger_api():
            print("[TRIGGER API] ON")
            berat_aktual = get_weight_from_tolledo()
            if berat_aktual is not None:
                print(f"[SCALE READER] Berat Diterima: {berat_aktual} kg. Mengirim ke API...")
                kirim_data_berat_ke_api(berat_aktual)
            else:
                print(f"[SCALE READER] Tidak ada data dari timbangan.")
            time.sleep(INTERVAL_BACA_TIMBANGAN)

def print_job_fetcher_thread():
    """THREAD 2: Terus menerus mengambil job cetak dari API."""
    print("[PRINT FETCHER] Thread pengambil job cetak dari API dimulai.")
    while True:
        try:
            response = requests.get(API_URL_GET_JOBS, timeout=10)
            if response.status_code == 200:
                jobs = response.json()
                if jobs and isinstance(jobs, list):
                    print(f"[PRINT FETCHER] Diterima {len(jobs)} job cetak baru dari API.")
                    for job in jobs:
                        print(f"[PRINT FETCHER] Menjalankan job cetak: {job}")
                        print_thread = threading.Thread(target=kirim_ke_printer, args=(job,))
                        print_thread.start()
                        time.sleep(1)
            elif response.text != '[]':
                print(f"[PRINT FETCHER] Menerima status tidak sukses dari API: {response.status_code}")
        except requests.exceptions.RequestException as e:
            print(f"[PRINT FETCHER] Gagal mengambil job dari API: {e}")
        time.sleep(INTERVAL_AMBIL_JOBS)

#  PROGRAM UTAMA 
if __name__ == "__main__":
    print("=" * 50)
    print("Aplikasi Timbangan & Printer Client (Linux)")
    print("=" * 50)
    
    # Thread baca tolldo dan kirim
    scale_thread = threading.Thread(target=scale_reader_and_poster_thread, daemon=True)
    
    # Thread print dari API
    printer_thread = threading.Thread(target=print_job_fetcher_thread, daemon=True)
    
    # Memulai kedua thread
    scale_thread.start()
    printer_thread.start()
    
    print("[MAIN] Semua thread latar belakang telah dimulai.")
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[MAIN] Program dihentikan oleh pengguna. Selamat tinggal!")
