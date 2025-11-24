
DEVICE_FILE = '/dev/usb/lp0'

print(f"Mencoba menulis ke perangkat printer: {DEVICE_FILE}")

try:
    with open(DEVICE_FILE, "wb") as printer:
        # Kirim perintah ESC/POS sebagai bytes
        printer.write(b'\x1B\x40')  # Inisialisasi printer
        printer.write(f"Tanggal : \n".encode('cp437'))
        printer.write(f"Berat   :  kg\n".encode('cp437'))
        printer.write(b'\x1D\x56\x01') # Cut paper
        printer.write(b'\x1D\x56\x01') # Potong kertas

    print("Data berhasil dikirim ke printer.")

except FileNotFoundError:
    print(f"ERROR: File {DEVICE_FILE}not found.")
except PermissionError:
    print(f"ERROR: NOt authorized {DEVICE_FILE}.")