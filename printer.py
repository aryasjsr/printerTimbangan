import serial

PORT = '/dev/ttyUSB0'
BAUDRATE = 9600

print(f"Memulai tes di port {PORT}...")
print("Silakan tekan tombol 'Transfer' di timbangan setelah berat stabil.")

try:
    ser = serial.Serial(PORT, BAUDRATE, timeout=10) # Timeout 10 detik

    while True:
        # Baca satu baris data dari port serial
        line = ser.readline()

        if line:
            # Jika ada data yang masuk, cetak dalam bentuk mentah (bytes) dan teks
            print("\n--- DATA DITERIMA! ---")
            print(f"Data Mentah (Bytes): {line}")
            try:
                print(f"Data Teks: '{line.decode('ascii').strip()}'")
            except UnicodeDecodeError:
                print("Gagal decode data sebagai ASCII.")
            print("----------------------\n")
        else:
            # Jika tidak ada data setelah timeout, cetak pesan ini
            print("Menunggu data... (Tidak ada data diterima dalam 10 detik terakhir)")

except serial.SerialException as e:
    print(f"\nERROR: Gagal membuka atau membaca dari port serial: {e}")
except KeyboardInterrupt:
    print("\nTes dihentikan.")
finally:
    if 'ser' in locals() and ser.is_open:
        ser.close()
        print("Port serial ditutup.")