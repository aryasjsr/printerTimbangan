import requests
import serial
import threading
import time
import json
import os
import re
from datetime import datetime
from dotenv import load_dotenv

# Muat variabel dari file .env
load_dotenv()


# KONFIGURASI (DIAMBIL DARI FILE .env)
PORT_TIMBANGAN = 'COM8'
BAUDRATE_TIMBANGAN = 9600

PORT_PRINTER = '/dev/usb/lp0'
API_URL_POST_BERAT = os.getenv('API_URL_POST_BERAT')


# FUNGSI-FUNGSI UTAMA
def parse_print_output(lines):
    """
    Menerjemahkan beberapa baris data mentah dari mode 'Print' timbangan.
    Fungsi ini mencari nilai numerik untuk GROSS, NET, dan TARE.
    """
    weight_data = {"gross": 0.0, "net": 0.0, "tare": 0.0, "unit": "kg"}
    
    # Regex untuk mencari angka (termasuk desimal) dalam sebuah baris
    number_regex = re.compile(r"(\d+\.\d+|\d+)")

    for line in lines:
        line_upper = line.upper()
        match = number_regex.search(line_upper)
        if match:
            value = float(match.group(1))
            if "GROSS" in line_upper or "BRUTO" in line_upper:
                weight_data["gross"] = value
            elif "NET" in line_upper or "NETTO" in line_upper:
                weight_data["net"] = value
            elif "TARE" in line_upper:
                weight_data["tare"] = value
    
    # Logika fallback jika salah satu nilai tidak ditemukan
    if weight_data["gross"] == 0.0 and weight_data["net"] > 0.0:
        weight_data["gross"] = weight_data["net"] + weight_data["tare"]
        
    return weight_data

def kirim_data_berat_ke_api(weight_data):
    """Mengirim data berat lengkap ke endpoint API."""
    payload = {
        'status': True,
        'gross': weight_data['gross'],
        'net': weight_data['net'],
        'tare': weight_data['tare'],
    }
    print(f"[API POSTER] Mengirim data: {payload}")
    try:
        response = requests.post(API_URL_POST_BERAT, json=payload, timeout=10)
        if 200 <= response.status_code < 300:
            print(f"[API POSTER]  Sukses! Data terkirim. Server: {response.status_code}")
        else:
            print(f"[API POSTER]  Gagal! Server: {response.status_code}, Body: {response.text}")
    except requests.exceptions.RequestException as e:
        print(f"[API POSTER]  Gagal mengirim data karena error jaringan: {e}")

def kirim_ke_printer(weight_data):
    """Mencetak data Gross, Tare, dan Net ke printer."""
    print(f"[PRINT-JOB] Mencetak data: {weight_data}")
    try:
        with open(PORT_PRINTER, "wb") as printer:
            printer.write(b'\x1B\x40')  # Reset
            printer.write(b'\x1B\x61\x00') # Left Align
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

def main():
    """
    Loop utama yang mendengarkan trigger dari tombol 'Transfer' di timbangan.
    """
    print("=" * 50)
    print("Aplikasi Timbangan & Printer Client (Trigger Fisik)")
    print("=" * 50)
    print(f"Listen data dari timbangan di port {PORT_TIMBANGAN}...")
    print("Tekan tombol 'Transfer' di timbangan untuk memulai.")
    print("Tekan Ctrl+C untuk keluar.")
    
    ser = None
    while True:
        try:
            # Buka koneksi serial
            ser = serial.Serial(
                port=PORT_TIMBANGAN, baudrate=BAUDRATE_TIMBANGAN, parity= serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE, bytesize=serial.EIGHTBITS,
                timeout=None # Timeout None akan membuat ser.readline() menunggu selamanya
            )
            print(ser)
            # Loop untuk mendengarkan data (trigger)
            while True:
                # ser.readline() akan "mem-blokir" atau menjeda eksekusi
                # hingga sebuah baris data diterima dari timbangan.
                # Ini adalah trigger kita.
                line = ser.readline().decode('ascii', errors='ignore').strip()
                print(line)
                
                if line:
                    print("\n[TRIGGER DITERIMA] Data masuk dari timbangan. Memproses...")
                    # Timbangan mungkin mengirim beberapa baris untuk satu kali tekan
                    # Kita kumpulkan semua data dalam waktu singkat
                    lines = [line]
                    time.sleep(0.1) # Beri jeda singkat untuk data lain masuk
                    while ser.in_waiting > 0:
                        lines.append(ser.readline().decode('ascii', errors='ignore').strip())
                    
                    print(f"[DATA MENTAH] {lines}")
                    
                    # Terjemahkan data mentah menjadi data terstruktur
                    weight_data = parse_print_output(lines)
                    
                    if weight_data:
                        print(f"[DATA TERPROSES] {weight_data}")
                        # Jalankan pengiriman API dan pencetakan dalam thread
                        # agar tidak menghalangi loop utama
                        threading.Thread(target=kirim_data_berat_ke_api, args=(weight_data,)).start()
                        threading.Thread(target=kirim_ke_printer, args=(weight_data,)).start()
                    else:
                        print("[PROSES] Gagal menerjemahkan data dari timbangan.")

        except serial.SerialException as e:
            print(f"\n[ERROR SERIAL] Gagal terhubung ke timbangan: {e}")
            print("Mencoba menghubungkan kembali dalam 5 detik...")
            time.sleep(5)
        except KeyboardInterrupt:
            print("\n[MAIN] Program dihentikan ")
            break
        finally:
            if ser and ser.is_open:
                ser.close()

if __name__ == "__main__":
    main()

