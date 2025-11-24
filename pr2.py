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

# ==============================================================================
# KONFIGURASI (DIAMBIL DARI FILE .env)
# ==============================================================================
PORT_TIMBANGAN = os.getenv('PORT_TIMBANGAN', '/dev/ttyUSB0')
BAUDRATE_TIMBANGAN = int(os.getenv('BAUDRATE_TIMBANGAN', 9600))
TIMEOUT_TIMBANGAN = int(os.getenv('TIMEOUT_TIMBANGAN', 5))
PORT_PRINTER = os.getenv('PORT_PRINTER', '/dev/usb/lp0')
API_URL_POST_BERAT = os.getenv('API_URL_POST_BERAT', 'http://localhost/api/submit')
STABLE_WEIGHT_THRESHOLD = float(os.getenv('STABLE_WEIGHT_THRESHOLD', 0.01))

# ==============================================================================
# FUNGSI-FUNGSI UTAMA
# ==============================================================================

def parse_toledo_continuous(line):
    """
    Mem-parsing satu baris data dari Toledo Continuous Mode.
    """
    try:
        clean_line = "".join(filter(lambda x: x.isdigit() or x == '\x02', line))
        
        if len(clean_line) < 16 or not clean_line.startswith('\x02'):
            return None

        stx_pos = clean_line.find('\x02')
        data_segment = clean_line[stx_pos:]

        weight_val_str = data_segment[4:10]
        tare_val_str = data_segment[10:16]

        sb2 = int(data_segment[2])
        is_net = (sb2 & 1) != 0
        is_stable = (sb2 & 4) == 0

        sb1 = int(data_segment[1])
        decimal_info = sb1 & 0b00000111
        
        decimal_map = {0: 2, 1: 1, 2: 0, 3: 3, 4: 2, 5: 3, 6: 4, 7: 5}
        decimal_places = decimal_map.get(decimal_info, 2)
        divisor = 10**decimal_places

        weight_val = float(weight_val_str) / divisor
        tare_val = float(tare_val_str) / divisor
        
        if is_net:
            net = weight_val
            gross = net + tare_val
        else:
            gross = weight_val
            net = gross - tare_val

        return {
            "gross": round(gross, decimal_places),
            "net": round(net, decimal_places),
            "tare": round(tare_val, decimal_places),
            "unit": "kg",
            "stable": is_stable,
            "timestamp": time.time()
        }
    except (ValueError, IndexError):
        return None

def kirim_data_berat_ke_api(weight_data):
    """Mengirim data berat lengkap ke endpoint API."""
    payload = {
        'gross': weight_data['gross'],
        'net': weight_data['net'],
        'tare': weight_data['tare'],
        'unit': weight_data['unit']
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
            printer.write(b'\x1B\x40')
            printer.write(b'\x1B\x61\x01')
            printer.write(b'-- HASIL TIMBANGAN --\n')
            printer.write(b'\x1B\x61\x00')
            tanggal = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            printer.write(f"Tanggal: {tanggal}\n".encode('cp437'))
            printer.write(b'------------------------\n')
            printer.write(f"GROSS : {weight_data['gross']:.2f} {weight_data['unit']}\n".encode('cp437'))
            printer.write(f"TARE  : {weight_data['tare']:.2f} {weight_data['unit']}\n".encode('cp437'))
            printer.write(b'\x1B\x45\x01')
            printer.write(f"NET   : {weight_data['net']:.2f} {weight_data['unit']}\n".encode('cp437'))
            printer.write(b'\x1B\x45\x00')
            printer.write(b'\n\n\n')
            printer.write(b'\x1D\x56\x01')
        print("[PRINT-JOB]  Sukses mengirim data ke printer.")
    except Exception as e:
        print(f"[PRINT-JOB]  GAGAL: Tidak dapat terhubung ke printer. Error: {e}")

def main_loop():
    """
    Loop utama yang mendengarkan timbangan dan memicu aksi saat berat stabil.
    """
    print("[MAIN] Loop utama dimulai.")
    
    was_stable = True # Anggap stabil di awal agar tidak langsung trigger
    
    while True:
        ser = None
        try:
            ser = serial.Serial(
                port=PORT_TIMBANGAN, baudrate=BAUDRATE_TIMBANGAN,
                bytesize=serial.SEVENBITS, parity=serial.PARITY_EVEN,
                stopbits=serial.STOPBITS_ONE, timeout=TIMEOUT_TIMBANGAN
            )
            print(f"[MAIN] Terhubung ke timbangan di {PORT_TIMBANGAN}. Menunggu data...")
            
            while True:
                line = ser.readline().decode('ascii', errors='ignore')
                if not line:
                    continue

                parsed_data = parse_toledo_continuous(line)
                if not parsed_data:
                    continue
                
                is_stable_now = parsed_data['stable']
                net_weight = parsed_data['net']
                
                # KONDISI TRIGGER:
                # 1. Timbangan SEKARANG stabil (is_stable_now is True)
                # 2. Timbangan SEBELUMNYA tidak stabil (was_stable is False)
                # 3. Berat bersih lebih besar dari ambang batas (untuk menghindari trigger saat kosong)
                if is_stable_now and not was_stable and net_weight > STABLE_WEIGHT_THRESHOLD:
                    print(f"\n[TRIGGER] Berat stabil terdeteksi: {net_weight} kg. Memproses...")
                    
                    data_to_process = parsed_data.copy()
                    
                    # Jalankan pengiriman API dan pencetakan di thread terpisah
                    threading.Thread(target=kirim_data_berat_ke_api, args=(data_to_process,)).start()
                    threading.Thread(target=kirim_ke_printer, args=(data_to_process,)).start()

                # Perbarui status stabilitas untuk iterasi berikutnya
                was_stable = is_stable_now

        except serial.SerialException as e:
            print(f"[MAIN] [Error] Gagal terhubung: {e}. Mencoba lagi dalam 5 detik...")
            time.sleep(5)
        except KeyboardInterrupt:
            print("\n[MAIN] Program dihentikan oleh pengguna.")
            break
        finally:
            if ser and ser.is_open:
                ser.close()

if __name__ == "__main__":
    print("=" * 50)
    print("Aplikasi Timbangan & Printer Client (Trigger Stabil Otomatis)")
    print("=" * 50)

    # Memulai thread utama
    main_thread = threading.Thread(target=main_loop)
    main_thread.start()
    main_thread.join()
