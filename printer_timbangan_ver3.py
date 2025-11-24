import requests
import serial
import threading
import time
import json
import os
from datetime import datetime
from dotenv import load_dotenv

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

# Variabel global untuk menyimpan data berat terakhir dari timbangan
latest_weight_data = {
    "gross": 0.0,
    "net": 0.0,
    "tare": 0.0,
    "unit": "kg",
    "stable": False,
    "timestamp": None
}

def parse_toledo_continuous(line):
    """
    parsing STX, SB1, SB2, SB3, DF1 (NET/GORSS), DF2 (Tare), CR, CHK.
    """
    try:
        if len(line) < 16:
            return None # Data tidak lengkap

        # DF1 DAN DF2
        gross_str = line[4:10]
        tare_str = line[10:16]

        # SB2 (STABIL , NET/GROSS)
        sb2 = int(line[2])
        is_net = (sb2 & 1) != 0
        is_stable = (sb2 & 4) == 0 

        # SB1 (TEMPAT DECIMAL )
        sb1 = int(line[1])
        decimal_places = sb1 & 0b00000111
        divisor = 10**decimal_places

        gross = float(gross_str) / divisor
        tare = float(tare_str) / divisor
        
        if is_net:
            net = gross
            gross = net + tare
        else:
            net = gross - tare

        return {
            "gross": round(gross, decimal_places),
            "net": round(net, decimal_places),
            "tare": round(tare, decimal_places),
            "unit": "kg", 
            "stable": is_stable,
            "timestamp": time.time()
        }
    except (ValueError, IndexError):
        return None

def scale_listener_thread():
    """
    THREAD 1: Terus menerus mendengarkan data dari timbangan
    dan memperbarui variabel global `latest_weight_data`.
    """
    global latest_weight_data
    print("[SCALE LISTENER] Thread pendengar timbangan dimulai.")
    while True:
        ser = None
        try:
            ser = serial.Serial(
                port=PORT_TIMBANGAN, baudrate=BAUDRATE_TIMBANGAN,parity= serial.PARITY_EVEN,
                stopbits=serial.STOPBITS_ONE, bytesize=serial.SEVENBITS, timeout=TIMEOUT_TIMBANGAN
            )
            print(f"[SCALE LISTENER] Terhubung ke timbangan di {PORT_TIMBANGAN}.")
            while True:
                line = ser.readline().decode('ascii', errors='ignore').strip()
                if line:
                    parsed_data = parse_toledo_continuous(line)
                    if parsed_data:
                        # Update data berat global jika data valid diterima
                        latest_weight_data.update(parsed_data)
                        print(f"[SCALE LISTENER] Data diterima: {latest_weight_data}")
        except serial.SerialException as e:
            print(f"[SCALE LISTENER] [Error] Gagal terhubung: {e}. Mencoba lagi dalam 5 detik...")
            time.sleep(5)
        finally:
            if ser and ser.is_open:
                ser.close()

def cek_trigger_api():
    """Mengecek API untuk sinyal trigger pembacaan timbangan."""
    try:
        response = requests.get(API_URL_GET_SCALE, timeout=10)
        if response.status_code == 200 and response.text:
            data = response.json()
            if data.get('status') is True:
                print("[API TRIGGER] Sinyal trigger diterima.")
                return True
        return False
    except (requests.exceptions.RequestException, json.JSONDecodeError):
        return False


def kirim_data_berat_ke_api(weight_data):
    """Mengirim data berat lengkap ke endpoint API."""
    payload = {
        'status': True,
        'gross': weight_data['gross'],
        'net': weight_data['net'],
        'tare': weight_data['tare'],
    }
    try:
        response = requests.post(API_URL_POST_BERAT, json=payload, timeout=10)
        if 200 <= response.status_code < 300:
            print(f"[API POSTER]  Sukses! Data terkirim. Server: {response.status_code}")
        else:
            print(f"[API POSTER]  Gagal! Server: {response.status_code}, Body: {response.text}")
    except requests.exceptions.RequestException as e:
        print(f"[API POSTER]  Gagal mengirim data: {e}")


def kirim_ke_printer(weight_data):
    """Mencetak data Gross, Tare, dan Net ke printer."""
    print(f"[PRINT-JOB] Mencetak data: {weight_data}")
    try:
        with open(PORT_PRINTER, "wb") as printer:
            printer.write(b'\x1B\x40')  # Reset
            printer.write(b'\x1B\x61\x01') # Center
            printer.write(b'\x1B\x61\x00') # Left Align
            # Mencetak ketiga nilai
            printer.write(f"GROSS : {weight_data['gross']:.2f} {weight_data['unit']}\n".encode('cp437'))
            printer.write(f"TARE  : {weight_data['tare']:.2f} {weight_data['unit']}\n".encode('cp437'))
            printer.write(b'\x1B\x45\x01') # Bold on
            printer.write(f"NET   : {weight_data['net']:.2f} {weight_data['unit']}\n".encode('cp437'))
            printer.write(b'\x1B\x45\x00') # Bold off
            printer.write(b'\n\n\n')
            printer.write(b'\x1D\x56\x01') # Cut
        print("[PRINT-JOB]  Sukses mengirim data ke printer.")
    except (FileNotFoundError, PermissionError) as e:
        print(f"[PRINT-JOB]  Gagal membuka port printer: {e}")


def main_processing_thread():
    """
    THREAD 2: Cek API, jika ada trigger, ambil data berat terakhir yang
    stabil, lalu kirim ke API dan printer.
    """
    print("[PROCESSOR] Thread pemroses utama dimulai.")
    while True:
        if cek_trigger_api():
            # Cek apakah data terakhir valid dan timbangan dalam keadaan stabil
            if latest_weight_data and latest_weight_data['stable']:
                print(f"[PROCESSOR] Trigger aktif. Memproses data stabil terakhir: {latest_weight_data}")
                
                # Buat salinan data untuk menghindari race condition
                data_to_process = latest_weight_data.copy()

                # Kirim ke API dan Printer dalam thread terpisah
                threading.Thread(target=kirim_data_berat_ke_api, args=(data_to_process,)).start()
                threading.Thread(target=kirim_ke_printer, args=(data_to_process,)).start()
            else:
                print("[PROCESSOR] Trigger aktif, tapi data timbangan belum stabil. Menunggu...")

        time.sleep(INTERVAL_POLLING_TRIGGER)


if __name__ == "__main__":
    print("=" * 50)
    print("Aplikasi Timbangan & Printer Client (Mode CONT IN)")
    print("=" * 50)

    # Memulai thread untuk mendengarkan timbangan
    listener = threading.Thread(target=scale_listener_thread, daemon=True)
    listener.start()

    # Memulai thread untuk memproses trigger API
    processor = threading.Thread(target=main_processing_thread, daemon=True)
    processor.start()

    print("[MAIN] Semua thread latar belakang telah dimulai.")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[MAIN] Program dihentikan .")

