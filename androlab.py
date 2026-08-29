#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AndroLab — Android Remote Lab
================================
Tool universal untuk mengelola perangkat Android jarak jauh:
emulator redroid di home server (via Tailscale) atau perangkat ADB apa pun.

Fitur:
  - Connect otomatis ke server opsly via Tailscale (atau perangkat ADB lain)
  - Buka viewer scrcpy (tanpa audio — redroid tidak punya audio)
  - Install / Uninstall APK (universal, untuk app Android apa pun)
  - Launch & restart app (package + activity bebas)
  - Screenshot
  - Logcat live & dump dengan filter + highlight error

Jalankan:  python androlab.py      (atau pakai AndroLab.exe hasil installer)
"""

import os
import re
import queue
import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog

# ---------------- Konfigurasi ----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCALAPPDATA = os.environ.get("LOCALAPPDATA", "")

SERVER_HOST = "opsly"     # hostname Tailscale server (ubah sesuai kebutuhan)
SERVER_PORT = 5555        # port adb redroid

def find_exe(name, candidates):
    """Cari executable: dari daftar path lalu dari PATH."""
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    for p in os.environ.get("PATH", "").split(os.pathsep):
        for cand in (os.path.join(p, name), os.path.join(p, name + ".exe")):
            if os.path.isfile(cand):
                return cand
    return None

ADB = find_exe("adb", [
    r"C:\Android\Sdk\platform-tools\adb.exe",
    os.path.join(LOCALAPPDATA, r"Android\Sdk\platform-tools\adb.exe"),
])

# path scrcpy hasil winget (versi bisa berubah) + PATH
_scr_dir = None
_scr_root = os.path.join(LOCALAPPDATA, r"Microsoft\WinGet\Packages")
if os.path.isdir(_scr_root):
    for d in os.listdir(_scr_root):
        if d.lower().startswith("genymobile.scrcpy"):
            _scr_dir = os.path.join(_scr_root, d)
            break
SCRCPY = None
if _scr_dir:
    for _root, _dirs, _files in os.walk(_scr_dir):
        if "scrcpy.exe" in _files:
            SCRCPY = os.path.join(_root, "scrcpy.exe")
            break
if not SCRCPY:
    SCRCPY = find_exe("scrcpy", [])

TAILSCALE = find_exe("tailscale", [r"C:\Program Files\Tailscale\tailscale.exe"])

# Warna log
C_ERROR = "#cc0000"
C_WARN  = "#b8860b"
C_OK    = "#1a7f37"
C_INFO  = "#0b5394"
C_DIM   = "#666666"

# ---------------- Utilitas ----------------
def run_cmd(cmd, timeout=120, cwd=None):
    """Jalankan perintah, kembalikan (returncode, stdout, stderr)."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=timeout, cwd=cwd, creationflags=flags)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 1, "", "TIMEOUT"
    except FileNotFoundError:
        return 127, "", "File tidak ditemukan: " + str(cmd[0])

def adb_base(serial):
    return [ADB, "-s", serial] if serial else [ADB]

# ---------------- Aplikasi ----------------
class AndroLabApp:
    def __init__(self, root):
        self.root = root
        root.title("AndroLab — Android Remote Lab")
        root.geometry("900x600")
        root.minsize(760, 480)

        self.serial = None
        self.logcat_proc = None
        self.logcat_on = False
        self.msg_queue = queue.Queue()

        self._build_ui()
        self._check_tools()
        self.root.after(100, self._drain_queue)
        self.bg(self.auto_connect)   # coba connect opsly di background

    # ---------- UI ----------
    def _build_ui(self):
        pad = {"padx": 6, "pady": 3}

        # Baris 1: perangkat
        r1 = ttk.Frame(self.root); r1.pack(fill="x", **pad)
        ttk.Label(r1, text="Perangkat:").pack(side="left")
        self.dev_combo = ttk.Combobox(r1, width=22, state="readonly")
        self.dev_combo.pack(side="left", padx=4)
        ttk.Button(r1, text="⟳", width=3, command=self.refresh_devices).pack(side="left")
        ttk.Button(r1, text="🔌 Connect opsly", command=self.connect_server).pack(side="left", padx=4)
        ttk.Button(r1, text="⏏ Disconnect", command=self.disconnect).pack(side="left")
        ttk.Label(r1, text="IP manual:").pack(side="left", padx=(12, 0))
        self.ip_entry = ttk.Entry(r1, width=16)
        self.ip_entry.pack(side="left", padx=4)
        ttk.Button(r1, text="Connect", command=self.connect_manual).pack(side="left")
        self.status_lbl = ttk.Label(r1, text="—", foreground=C_DIM)
        self.status_lbl.pack(side="right")

        # Baris 2: layar & screenshot
        r2 = ttk.Frame(self.root); r2.pack(fill="x", **pad)
        ttk.Button(r2, text="🖥 Buka Layar (scrcpy)", command=self.open_scrcpy).pack(side="left")
        ttk.Button(r2, text="📷 Screenshot", command=self.take_screenshot).pack(side="left", padx=6)

        # Baris 3: install & uninstall
        r3 = ttk.Frame(self.root); r3.pack(fill="x", **pad)
        ttk.Button(r3, text="📦 Install APK…", command=self.install_apk_dialog).pack(side="left")
        ttk.Label(r3, text="   Uninstall:").pack(side="left")
        self.pkg_combo = ttk.Combobox(r3, width=34, state="readonly")
        self.pkg_combo.pack(side="left", padx=4)
        ttk.Button(r3, text="🗑 Uninstall", command=self.uninstall_selected).pack(side="left")

        # Baris 4: launch app
        r4 = ttk.Frame(self.root); r4.pack(fill="x", **pad)
        ttk.Label(r4, text="Package:").pack(side="left")
        self.pkg_entry = ttk.Entry(r4, width=30)
        self.pkg_entry.pack(side="left", padx=4)
        ttk.Label(r4, text="Activity:").pack(side="left")
        self.act_entry = ttk.Entry(r4, width=30)
        self.act_entry.pack(side="left", padx=4)
        ttk.Button(r4, text="▶ Launch", command=self.launch).pack(side="left", padx=4)
        ttk.Button(r4, text="↻ Restart", command=self.restart).pack(side="left")

        # Baris 5: logcat
        r5 = ttk.Frame(self.root); r5.pack(fill="x", **pad)
        ttk.Label(r5, text="Logcat filter:").pack(side="left")
        self.filter_entry = ttk.Entry(r5, width=24)
        self.filter_entry.pack(side="left", padx=4)
        self.logcat_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(r5, text="● Live", variable=self.logcat_var,
                        command=self.toggle_logcat).pack(side="left")
        ttk.Button(r5, text="📄 Dump", command=lambda: self.bg(self.logcat_dump)).pack(side="left", padx=6)
        ttk.Button(r5, text="🧹 Bersihkan Log", command=self.clear_log).pack(side="left")

        # Log area
        lf = ttk.LabelFrame(self.root, text="Log / Error")
        lf.pack(fill="both", expand=True, padx=6, pady=6)
        self.log = tk.Text(lf, height=16, wrap="word", font=("Consolas", 9),
                           bg="#1e1e1e", fg="#d4d4d4", insertbackground="white")
        self.log.pack(fill="both", expand=True, padx=4, pady=4)
        for tag, color in (("err", C_ERROR), ("warn", C_WARN), ("ok", C_OK),
                           ("info", C_INFO), ("dim", C_DIM)):
            self.log.tag_configure(tag, foreground=color)
        sb = ttk.Scrollbar(self.log, command=self.log.yview)
        sb.pack(side="right", fill="y")
        self.log.config(yscrollcommand=sb.set)

        self._log("AndroLab siap. Klik 'Connect opsly' (atau isi IP manual).", "info")
        if not ADB:
            self._log("[!] adb tidak ditemukan. Install Android SDK platform-tools.", "err")
        if not SCRCPY:
            self._log("[!] scrcpy tidak ditemukan (winget install Genymobile.scrcpy).", "err")

    # ---------- Log ----------
    def _log(self, msg, tag=None):
        self.log.insert("end", msg + "\n", tag or ())
        self.log.see("end")

    def _drain_queue(self):
        try:
            while True:
                msg, tag = self.msg_queue.get_nowait()
                self._log(msg, tag)
        except queue.Empty:
            pass
        self.root.after(100, self._drain_queue)

    def _post(self, msg, tag=None):
        self.msg_queue.put((msg, tag))

    def bg(self, fn):
        def wrapper():
            try:
                fn()
            except Exception as e:
                self._post(f"[!] {type(e).__name__}: {e}", "err")
        threading.Thread(target=wrapper, daemon=True).start()

    # ---------- Device ----------
    def _check_tools(self):
        pass  # peringatan sudah ditampilkan di _build_ui

    def refresh_devices(self):
        code, out, err = run_cmd([ADB, "devices"]) if ADB else (1, "", "adb missing")
        devs = []
        for line in out.splitlines()[1:]:
            if line.strip() and "device" in line and "offline" not in line:
                devs.append(line.split()[0])
        self.dev_combo["values"] = devs
        if self.serial in devs:
            self.dev_combo.set(self.serial)
        elif devs:
            self.serial = devs[0]
            self.dev_combo.set(self.serial)
        self._update_status()
        return devs

    def _update_status(self):
        if not self.serial:
            self.status_lbl.config(text="— tidak terhubung —", foreground=C_DIM)
            return
        code, out, _ = run_cmd(adb_base(self.serial) + ["shell", "getprop", "ro.build.version.release"], timeout=15)
        ver = out.strip() if code == 0 else "?"
        model = ""
        code2, out2, _ = run_cmd(adb_base(self.serial) + ["shell", "getprop", "ro.product.model"], timeout=15)
        if code2 == 0:
            model = out2.strip()
        self.status_lbl.config(text=f"📱 {self.serial}  {model}  Android {ver}", foreground=C_OK)

    def get_server_ip(self):
        if TAILSCALE:
            code, out, _ = run_cmd([TAILSCALE, "status"], timeout=15)
            for line in out.splitlines():
                m = re.match(r"(\d+\.\d+\.\d+\.\d+)\s+(\S+)", line)
                if m and m.group(2) == SERVER_HOST:
                    return m.group(1)
        return None

    def auto_connect(self):
        ip = self.get_server_ip()
        if not ip:
            return  # tanpa opsly — user bisa pakai perangkat lain
        self._post(f"[i] Server '{SERVER_HOST}' ditemukan: {ip} — connect…", "info")
        self._connect(ip)

    def connect_server(self):
        self.bg(self.auto_connect)

    def connect_manual(self):
        ip = self.ip_entry.get().strip()
        if not ip:
            self._log("[!] Isi IP manual dulu (contoh: 192.168.1.50).", "err")
            return
        self.bg(lambda: self._connect(ip))

    def _connect(self, ip):
        serial = f"{ip}:{SERVER_PORT}"
        code, out, err = run_cmd([ADB, "connect", serial], timeout=30)
        msg = (out + err).strip()
        if "connected" in msg or code == 0:
            self._post(f"[OK] Terhubung ke {serial}", "ok")
            self.serial = serial
            self.dev_combo.set(serial)
            self._update_status()
            self._refresh_packages()
            self._post("[i] Buka layar: klik 'Buka Layar (scrcpy)'.", "info")
        else:
            self._post(f"[!] Gagal connect: {msg}", "err")

    def disconnect(self):
        if self.serial:
            run_cmd([ADB, "disconnect", self.serial])
            self._log(f"⏏ Disconnect {self.serial}", "warn")
            self.serial = None
            self.dev_combo.set("")
            self._update_status()

    def _need_device(self):
        if not self.serial:
            self._log("[!] Belum ada perangkat. Connect dulu.", "err")
            return False
        return True

    # ---------- Layar & screenshot ----------
    def open_scrcpy(self):
        if not self._need_device():
            return
        if not SCRCPY:
            self._log("[!] scrcpy tidak ditemukan.", "err")
            return
        self._log(f"🖥 Membuka scrcpy untuk {self.serial} … (jendela baru)", "info")
        cmd = [SCRCPY, "-s", self.serial,
               "--stay-awake", "--max-size", "1920",
               "--keyboard=sdk", "--no-audio"]
        try:
            subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_CONSOLE)
            self._log("[OK] scrcpy diluncurkan. Panah=DPad, Enter=OK, Esc=Back.", "ok")
        except Exception as e:
            self._log(f"[!] Gagal buka scrcpy: {e}", "err")

    def take_screenshot(self):
        if not self._need_device():
            return
        self.bg(self._screenshot)

    def _screenshot(self):
        out_dir = os.path.join(BASE_DIR, "screenshots")
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, time.strftime("shot-%Y%m%d-%H%M%S.png"))
        try:
            with open(path, "wb") as f:
                subprocess.run(adb_base(self.serial) + ["exec-out", "screencap", "-p"],
                               stdout=f, timeout=30,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            size = os.path.getsize(path)
            self._post(f"[OK] Screenshot: {path} ({size//1024} KB)", "ok")
        except Exception as e:
            self._post(f"[!] Screenshot gagal: {e}", "err")

    # ---------- Install / Uninstall ----------
    def install_apk_dialog(self):
        path = filedialog.askopenfilename(
            title="Pilih APK", filetypes=[("APK", "*.apk")])
        if path:
            self.bg(lambda: self._install(path))

    def _install(self, apk_path):
        if not self._need_device():
            return
        self._post(f"[i] Install {os.path.basename(apk_path)} → {self.serial} …", "info")
        code, out, err = run_cmd(adb_base(self.serial) + ["install", "-r", apk_path], timeout=300)
        msg = (out + err).strip()
        if code == 0 and "Success" in out:
            self._post(f"[OK] Install berhasil: {os.path.basename(apk_path)}", "ok")
            self._refresh_packages()
        else:
            self._post(f"[!] Install gagal:\n{msg[-1500:]}", "err")

    def _refresh_packages(self):
        if not self.serial:
            return
        code, out, _ = run_cmd(adb_base(self.serial) + ["shell", "pm", "list", "packages", "-3"], timeout=30)
        pkgs = []
        for line in out.splitlines():
            m = re.match(r"package:(.+)$", line.strip())
            if m:
                pkgs.append(m.group(1))
        pkgs.sort()
        self.pkg_combo["values"] = pkgs

    def uninstall_selected(self):
        pkg = self.pkg_combo.get().strip()
        if not pkg:
            self._log("[!] Pilih package dulu (daftar otomatis dari perangkat).", "err")
            return
        if not self._need_device():
            return
        self.bg(lambda: self._uninstall(pkg))

    def _uninstall(self, pkg):
        self._post(f"[i] Uninstall {pkg} …", "info")
        code, out, err = run_cmd(adb_base(self.serial) + ["uninstall", pkg], timeout=60)
        msg = (out + err).strip()
        if code == 0 and "Success" in msg:
            self._post(f"[OK] Uninstall berhasil: {pkg}", "ok")
            self._refresh_packages()
        else:
            self._post(f"[!] Uninstall gagal: {msg}", "err")

    # ---------- Launch ----------
    def launch(self):
        if not self._need_device():
            return
        pkg = self.pkg_entry.get().strip()
        act = self.act_entry.get().strip()
        if not pkg:
            self._log("[!] Isi Package dulu.", "err")
            return
        self.bg(lambda: self._launch(pkg, act))

    def _launch(self, pkg, act):
        if act:
            cmd = adb_base(self.serial) + ["shell", "am", "start", "-n", f"{pkg}/{act}"]
        else:
            # tanpa activity: pakai launcher intent (universal)
            cmd = adb_base(self.serial) + ["shell", "monkey", "-p", pkg,
                                           "-c", "android.intent.category.LAUNCHER", "1"]
        code, out, err = run_cmd(cmd, timeout=30)
        msg = (out + err).strip()
        if code != 0 or "Error" in msg or "No activities found" in msg:
            self._post(f"[!] Gagal launch {pkg}:\n{msg[-800:]}", "err")
        else:
            self._post(f"[OK] Launch {pkg}", "ok")

    def restart(self):
        if not self._need_device():
            return
        pkg = self.pkg_entry.get().strip()
        act = self.act_entry.get().strip()
        if not pkg:
            self._log("[!] Isi Package dulu.", "err")
            return
        self.bg(lambda: self._restart(pkg, act))

    def _restart(self, pkg, act):
        run_cmd(adb_base(self.serial) + ["shell", "am", "force-stop", pkg], timeout=30)
        time.sleep(1)
        self._launch(pkg, act)
        self._post(f"[i] {pkg} di-restart.", "info")

    # ---------- Logcat ----------
    def _logcat_filter(self, line):
        f = self.filter_entry.get().strip()
        if f:
            return f in line
        return bool(re.search(r"FATAL|AndroidRuntime|System\.err|E/|Exception", line))

    def toggle_logcat(self):
        if self.logcat_var.get():
            self.start_logcat()
        else:
            self.stop_logcat()

    def start_logcat(self):
        if not self._need_device():
            self.logcat_var.set(False)
            return
        if self.logcat_proc:
            return
        self._log("[i] Logcat live aktif.", "info")
        self.logcat_proc = subprocess.Popen(
            adb_base(self.serial) + ["logcat", "-v", "time"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._read_logcat, daemon=True).start()
        self.logcat_on = True

    def _read_logcat(self):
        try:
            for line in self.logcat_proc.stdout:
                if not self.logcat_on:
                    break
                if self._logcat_filter(line):
                    tag = "err" if re.search(r"FATAL|E/|AndroidRuntime|Exception", line) else "dim"
                    self._post(line.rstrip(), tag)
        except Exception:
            pass

    def stop_logcat(self):
        self.logcat_on = False
        if self.logcat_proc:
            try:
                self.logcat_proc.terminate()
            except Exception:
                pass
            self.logcat_proc = None
        self._log("[i] Logcat live dihentikan.", "dim")

    def logcat_dump(self):
        if not self._need_device():
            return
        code, out, err = run_cmd(adb_base(self.serial) + ["logcat", "-d", "-v", "time"], timeout=30)
        lines = (out + err).splitlines()
        filt = [l for l in lines if self._logcat_filter(l)]
        if not filt:
            self._post("[i] Tidak ada baris yang cocok dengan filter.", "dim")
            return
        self._post(f"[i] Logcat dump: {len(filt)} baris cocok (dari {len(lines)}).", "info")
        for l in filt[-400:]:
            tag = "err" if re.search(r"FATAL|E/|AndroidRuntime|Exception", l) else "dim"
            self._post(l.rstrip(), tag)

    def clear_log(self):
        self.log.delete("1.0", "end")

    # ---------- Tutup ----------
    def on_close(self):
        self.stop_logcat()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = AndroLabApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()
