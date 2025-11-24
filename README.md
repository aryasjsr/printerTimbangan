# Aplikasi Timbangan & Printer Client

Aplikasi ini dirancang untuk membaca data berat dari timbangan digital melalui koneksi serial (RS232), memproses data tersebut, mengirimkannya ke API server, dan mencetak struk berat menggunakan printer thermal.

## Fitur Utama

*   **Pembacaan Serial**: Mendengarkan data stream dari timbangan digital secara real-time.
*   **Parsing Data**: Mengekstrak nilai Gross, Tare, dan Net dari data mentah timbangan.
*   **Integrasi API**: Mengirim data berat yang telah diproses ke server backend.
*   **Pencetakan Struk**: Mencetak detail berat (Gross, Tare, Net) ke printer thermal yang terhubung.
*   **Trigger Fisik**: Proses dimulai ketika tombol 'Transfer' ditekan pada timbangan.

## Persyaratan Sistem

*   **Python**: Versi 3.x
*   **Hardware**:
    *   Timbangan Digital dengan output RS232.
    *   Printer Thermal (USB atau Serial).
    *   Kabel konektor yang sesuai (USB-to-Serial untuk timbangan, USB untuk printer).

## Instalasi

1.  **Clone atau Download** repositori ini ke komputer Anda.

2.  **Siapkan Virtual Environment** (Opsional tapi disarankan):
    ```bash
    python -m venv venv
    # Windows
    venv\Scripts\activate
    # Linux/Mac
    source venv/bin/activate
    ```

3.  **Install Dependencies**:
    Jalankan perintah berikut untuk menginstall library yang dibutuhkan:
    ```bash
    pip install -r requirements.txt
    ```

## Konfigurasi

Buat file `.env` di direktori root proyek dan sesuaikan konfigurasi berikut dengan sistem Anda:

```ini
# Konfigurasi Port Serial Timbangan
# Contoh Windows: COM1, COM8
# Contoh Linux: /dev/ttyUSB0
PORT_TIMBANGAN=COM8
BAUDRATE_TIMBANGAN=9600

# Konfigurasi Printer
# Contoh Windows (jika menggunakan driver generic text): LPT1 atau Share Name
# Contoh Linux (USB Printer): /dev/usb/lp0
# Catatan: Script saat ini menggunakan path Linux '/dev/usb/lp0' secara default di kode.
# Anda mungkin perlu menyesuaikan variabel PORT_PRINTER di dalam file .env atau kode python.
PORT_PRINTER=/dev/usb/lp0

# URL API Backend
API_URL_POST_BERAT=http://localhost:8000/api/berat
```

> **Catatan Penting**: Pastikan `PORT_TIMBANGAN` sesuai dengan port yang terdeteksi di Device Manager (Windows) atau `/dev/` (Linux).

## Cara Penggunaan

1.  Pastikan timbangan dan printer sudah terhubung dan menyala.
2.  Jalankan aplikasi dengan perintah:
    ```bash
    python printer_timbangan_ver4.py
    ```
3.  Aplikasi akan menunggu trigger.
4.  Lakukan penimbangan barang, lalu tekan tombol **Transfer** (atau tombol print) pada indikator timbangan.
5.  Aplikasi akan:
    *   Menerima data dari timbangan.
    *   Menampilkan data di layar console.
    *   Mengirim data ke API.
    *   Mencetak struk berat.

## Struktur Kode

*   `printer_timbangan_ver4.py`: Script utama aplikasi.
    *   `parse_print_output(lines)`: Memproses raw data text dari timbangan.
    *   `kirim_data_berat_ke_api(weight_data)`: Mengirim JSON ke API.
    *   `kirim_ke_printer(weight_data)`: Mengirim command ESC/POS ke printer.
    *   `main()`: Loop utama untuk koneksi serial.

## Riwayat Versi & Perbedaan

Berikut adalah perbedaan utama antar versi script yang tersedia:

### **Versi 2 (`printer_timbangan_ver2.py`)**
*   **Mode Operasi**: **Request/Response (SICS)**.
*   **Trigger**: **API**. Script menunggu sinyal trigger dari API (`API_URL_GET_SCALE`).
*   **Cara Kerja**: Setelah mendapat trigger dari API, script mengirim perintah `SI` (Send Immediate) ke timbangan. Timbangan membalas dengan berat saat itu.
*   **Kelebihan**: Kontrol penuh ada di software/API.
*   **Kekurangan**: Membutuhkan timbangan yang mendukung protokol SICS (seperti Mettler Toledo).

### **Versi 3 (`printer_timbangan_ver3.py`)**
*   **Mode Operasi**: **Continuous Stream**.
*   **Trigger**: **API**. Script menunggu sinyal trigger dari API.
*   **Cara Kerja**: Script memiliki thread background yang *selalu* mendengarkan data stream dari timbangan. Saat trigger API diterima, script mengambil data valid terakhir yang tersimpan di memori.
*   **Kelebihan**: Respons lebih cepat karena data sudah tersedia (tidak perlu request).
*   **Kekurangan**: Membutuhkan timbangan yang diset ke mode *continuous send*.

### **Versi 4 (`printer_timbangan_ver4.py`) - Versi Saat Ini**
*   **Mode Operasi**: **Physical Trigger (Tombol Timbangan)**.
*   **Trigger**: **Fisik**. Script menunggu operator menekan tombol 'Print' atau 'Transfer' di indikator timbangan.
*   **Cara Kerja**: Script pasif mendengarkan port serial. Proses kirim ke API dan cetak struk hanya terjadi jika ada data masuk dari timbangan (akibat tombol ditekan).
*   **Kelebihan**: Lebih intuitif untuk operator lapangan (workflow manual). Tidak bergantung pada polling API.
*   **Kekurangan**: Operator harus menekan tombol fisik.

## Troubleshooting

*   **Error Serial**: `serial.serialutil.SerialException: ... Access is denied`
    *   Pastikan tidak ada aplikasi lain yang menggunakan port COM yang sama (misal: aplikasi monitor serial lain).
    *   Cek koneksi kabel.
*   **Printer Tidak Mencetak**:
    *   Pastikan path printer benar. Di Windows, Anda mungkin perlu membagikan printer (Share) dan menggunakan path jaringan `\\localhost\NamaShare` atau menggunakan driver Generic / Text Only.
    *   Script ini menulis byte langsung ke file device (cocok untuk Linux/Unix). Untuk Windows, mungkin perlu penyesuaian menggunakan library `win32print` atau membuka port sebagai file raw jika driver mendukung.
*   **Data Tidak Terbaca**:
    *   Pastikan Baudrate di `.env` sama dengan settingan di indikator timbangan.
