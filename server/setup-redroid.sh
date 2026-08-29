#!/usr/bin/env bash
# ======================================================
#  Setup Android (redroid) di HOME SERVER (Linux).
#  JALANKAN DI SERVER, bukan di PC.
#
#  Tidak butuh KVM — redroid pakai binder kernel module.
#  Hasil: Android 14 headless di Docker, port adb 5555.
#  Akses dari PC: adb connect <IP-server>:5555
# ======================================================
set -e

CONTAINER="androlab-android"   # nama container
DATA_DIR="/srv/androlab/data"  # data persist
ADB_PORT=5555
WIDTH=1920
HEIGHT=1080
DENSITY=240

echo "[1/4] Load binder kernel module..."
sudo modprobe binder_linux
lsmod | grep -q binder || { echo "[!] binder gagal diload — kernel tidak mendukung."; exit 1; }
echo "     OK"

echo "[2/4] Siapkan folder data..."
sudo mkdir -p "$DATA_DIR"

echo "[3/4] Pull image redroid (Android 14, pertama kali agak lama)..."
sudo docker rm -f "$CONTAINER" 2>/dev/null || true
sudo docker run -d --name "$CONTAINER" --privileged \
  -p "$ADB_PORT:5555" \
  -e ro.sf.lcd_width=$WIDTH \
  -e ro.sf.lcd_height=$HEIGHT \
  -e ro.sf.lcd_density=$DENSITY \
  -v "$DATA_DIR:/data" \
  --restart unless-stopped \
  redroid/redroid:14.0.0-latest

echo "[4/4] Menunggu Android boot (1-3 menit)..."
for i in $(seq 1 90); do
  if timeout 2 bash -c "echo > /dev/tcp/127.0.0.1/$ADB_PORT" 2>/dev/null; then
    sleep 20
    echo ""
    echo "[OK] Android siap di server!"
    echo "     Dari PC: adb connect <IP-server>:$ADB_PORT"
    echo "     Log: sudo docker logs -f $CONTAINER"
    exit 0
  fi
  sleep 2
done
echo "[!] Port $ADB_PORT belum terbuka setelah 3 menit."
echo "    Cek: sudo docker logs $CONTAINER"
