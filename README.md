# AndroLab — Android Remote Lab

Tool desktop (Windows) untuk menjalankan & mengelola **perangkat Android jarak jauh**
— emulator [redroid](https://github.com/remote-android/redroid-doc) di home server
(akses via Tailscale) atau perangkat ADB apa pun (emulator lokal / Android TV / STB).

Dibuat untuk testing aplikasi Android TV dari jarak jauh: install APK, launch app,
lihat layar + kendali D-pad (via scrcpy), dan baca log error (logcat).

## Fitur

- 🔌 **Connect otomatis** ke server `opsly` via Tailscale (atau IP manual / perangkat ADB lain)
- 🖥 **Buka Layar** — streaming layar + input via scrcpy (panah = D-pad, Enter = OK, Esc = Back)
- 📦 **Install APK** — pilih file APK apa pun (universal)
- 🗑 **Uninstall** — daftar app terinstall otomatis, pilih lalu hapus
- ▶ **Launch / Restart** — package + activity bebas (tanpa activity → launcher intent)
- 📷 **Screenshot** — simpan ke folder `screenshots/`
- 📄 **Logcat** — live / dump, filter per package, error otomatis highlight merah

## Cara pakai (tanpa installer)

```bat
python androlab.py        :: atau double-klik AndroLab-dev.bat
```

Klik **Connect opsly** → tunggu status `📱 … Android 14` → **Buka Layar** → **Install APK…** → isi Package → **Launch**.

## Setup server (sekali saja, di server Linux)

```bash
scp server/setup-redroid.sh <user>@<server>:~/
ssh <user>@<server>
bash setup-redroid.sh     # masukkan password sudo, tunggu pull image
```

Server butuh: Docker + kernel dengan modul `binder_linux` (Ubuntu 22.04+ sudah punya).
Tidak butuh KVM. Hasil: Android 14 headless di port 5555.

## Persyaratan PC

- [ADB platform-tools](https://developer.android.com/tools/releases/platform-tools)
  (otomatis terdeteksi dari `C:\Android\Sdk\platform-tools` atau PATH)
- [scrcpy](https://github.com/Genymobile/scrcpy) — `winget install Genymobile.scrcpy`
- [Tailscale](https://tailscale.com/download) — untuk koneksi ke server (opsional,
  bisa juga pakai IP manual)
- Python 3.10+ (hanya untuk mode dev; installer sudah menyertakan .exe)

## Catatan teknis

- redroid = AOSP **tanpa Google Play Services** (cocok untuk app custom; app yang
  butuh GMS tidak akan jalan).
- redroid tidak punya audio → scrcpy dijalankan dengan `--no-audio`; keyboard pakai
  mode `sdk` (UHID ditolak redroid).
- Resolusi Android diatur via `wm size 1920x1080` (persist di /data).
