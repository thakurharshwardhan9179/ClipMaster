import json
import base64
import os
import zipfile


APP_FILES = [
    'server.js',
    'index.html',
    'package.json',
    'README.md',
    'Dockerfile',
    '.env.example',
]
APP_DIRS = ['lib', 'assets']


def build_clean_zip(zip_filename='clipmaster-cloud.zip'):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    zip_path = os.path.join(root, zip_filename)
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel in APP_FILES:
            full = os.path.join(root, rel)
            if os.path.isfile(full):
                zf.write(full, arcname=rel)
        for d in APP_DIRS:
            d_full = os.path.join(root, d)
            if not os.path.isdir(d_full):
                continue
            for dirpath, _, filenames in os.walk(d_full):
                for fname in filenames:
                    if fname.endswith('.pyc') or '__pycache__' in dirpath:
                        continue
                    fpath = os.path.join(dirpath, fname)
                    relpath = os.path.relpath(fpath, root).replace('\\', '/')
                    zf.write(fpath, arcname=relpath)
    return zip_path


def create_notebook():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    zip_path = build_clean_zip()
    try:
        with open(zip_path, 'rb') as f:
            b64_data = base64.b64encode(f.read()).decode('utf-8')
    finally:
        if os.path.exists(zip_path):
            os.remove(zip_path)

    code_script = f'''# @title 🚀 Click Play (▶) to Start ClipMaster 2.0 Cloud Engine
# @markdown Setup takes ~40 seconds. Keep this Colab tab open while you use ClipMaster.
facebook_access_token = "" # @param {{type:"string"}}
# @markdown *(Optional) Paste your Meta / Facebook User Access Token above to auto-connect your Facebook Page & Instagram accounts.*
custom_access_key = "" # @param {{type:"string"}}
# @markdown *(Optional) Set a custom remote login password/key (minimum 8 chars). Leave blank to auto-generate one.*
save_to_google_drive = True # @param {{type:"boolean"}}
# @markdown *(Recommended) Keep uploaded movies, Full-Movie part plans, rendered clips & social accounts saved in Google Drive across Colab restarts.*

import os
import time
import base64
import zipfile
import subprocess
import re
import urllib.request
import json as _json
from IPython.display import display, HTML, clear_output

print("⏳ [1/5] Setting up Node.js 22 & FFmpeg High-Speed Render Engine...")
subprocess.run("curl -fsSL https://nodejs.org/dist/v22.15.1/node-v22.15.1-linux-x64.tar.xz | tar -xJ -C /usr/local --strip-components=1", shell=True, check=True)
subprocess.run("apt-get update -qq && apt-get install -y -qq ffmpeg fonts-indic fonts-noto-core fonts-freefont-ttf fonts-dejavu-core fonts-liberation fontconfig > /dev/null 2>&1", shell=True, check=True)
subprocess.run("fc-cache -f > /dev/null 2>&1", shell=True)

print("⏳ [2/5] Installing Latest yt-dlp (with YouTube JS Solver) & Faster-Whisper...")
subprocess.run('pip install -q --upgrade "yt-dlp[default]" faster-whisper', shell=True, check=True)

print("⏳ [3/5] Setting up Cloudflare Secure Tunnel...")
subprocess.run("curl -fsSL https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o /usr/local/bin/cloudflared && chmod +x /usr/local/bin/cloudflared", shell=True, check=True)

print("⏳ [4/5] Extracting Fresh ClipMaster 2.0 App Bundle...")
app_dir = "/content/clipmaster"
os.makedirs(app_dir, exist_ok=True)
zip_path = "/content/clipmaster_bundle.zip"

b64_bundle = """{b64_data}"""
with open(zip_path, "wb") as f:
    f.write(base64.b64decode(b64_bundle))

with zipfile.ZipFile(zip_path, "r") as zip_ref:
    zip_ref.extractall(app_dir)

data_dir = f"{{app_dir}}/data"
storage_label = "Session Disk (Temporary — lost if runtime resets)"
if save_to_google_drive:
    try:
        from google.colab import drive
        print("💾 Mounting Google Drive for permanent movie & clip storage...")
        drive.mount('/content/drive', force_remount=False)
        if os.path.isdir('/content/drive/MyDrive'):
            data_dir = "/content/drive/MyDrive/ClipMaster_Data"
            storage_label = "Google Drive (/content/drive/MyDrive/ClipMaster_Data)"
    except Exception as _drive_err:
        print(f"⚠️ Google Drive mount skipped ({{_drive_err}}); using session disk.")

os.makedirs(f"{{data_dir}}/uploads", exist_ok=True)
os.makedirs(f"{{data_dir}}/exports/previews", exist_ok=True)
os.makedirs(f"{{app_dir}}/assets/bgm", exist_ok=True)

print("⏳ [5/5] Launching Server & Creating Mobile Link...")
subprocess.run("pkill -f 'node server.js' || true", shell=True)
subprocess.run("pkill -f 'cloudflared' || true", shell=True)
time.sleep(1)

node_env = os.environ.copy()
node_env["PATH"] = "/usr/local/bin:" + node_env.get("PATH", "")
node_env["PORT"] = "4173"
node_env["CLIPMASTER_DATA_DIR"] = data_dir
if facebook_access_token and facebook_access_token.strip():
    node_env["FB_ACCESS_TOKEN"] = facebook_access_token.strip()
if custom_access_key and len(custom_access_key.strip()) >= 8:
    node_env["CLIPMASTER_ACCESS_KEY"] = custom_access_key.strip()

log_file = open(f"{{app_dir}}/server.log", "a", encoding="utf-8")
server_proc = subprocess.Popen(["node", "server.js"], cwd=app_dir, env=node_env, stdout=log_file, stderr=subprocess.STDOUT)

health = None
for _ in range(25):
    try:
        with urllib.request.urlopen("http://127.0.0.1:4173/api/health", timeout=2) as resp:
            health = _json.loads(resp.read().decode("utf-8"))
            if health.get("ok"):
                break
    except Exception:
        time.sleep(0.5)

access_key = custom_access_key.strip() if (custom_access_key and len(custom_access_key.strip()) >= 8) else ""
if not access_key:
    key_file = f"{{data_dir}}/.access_key"
    if os.path.exists(key_file):
        with open(key_file, "r", encoding="utf-8") as kf:
            access_key = kf.read().strip()

tunnel_cmd = ["cloudflared", "tunnel", "--url", "http://127.0.0.1:4173"]
tunnel_proc = subprocess.Popen(tunnel_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

public_url = None
start_time = time.time()
while time.time() - start_time < 40:
    line = tunnel_proc.stderr.readline()
    if not line:
        time.sleep(0.2)
        continue
    match = re.search(r'https://[a-zA-Z0-9-]+\\.trycloudflare\\.com', line)
    if match:
        public_url = match.group(0)
        break

clear_output()

if public_url and health and health.get("ok"):
    ff_ok = health.get("mediaTools", {{}}).get("ffmpeg", False)
    display(HTML(f"""
    <div style="background: linear-gradient(135deg, #0d1117, #161b22); padding: 26px; border-radius: 16px; border: 2px solid #00ff88; box-shadow: 0 10px 30px rgba(0,255,136,0.18); font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 650px; margin: 10px 0;">
      <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 14px;">
        <span style="font-size: 34px;">🎬</span>
        <div>
          <h2 style="color: #00ff88; margin: 0; font-size: 22px; font-weight: 700;">ClipMaster 2.0 is LIVE!</h2>
          <p style="color: #8b949e; margin: 3px 0 0; font-size: 13px;">Google Cloud (Node 22 + FFmpeg {{'Ready' if ff_ok else 'Missing'}}) · Custom Caption Studio</p>
        </div>
      </div>

      <div style="background: rgba(0, 255, 136, 0.08); border: 1px dashed #00ff88; border-radius: 12px; padding: 16px; margin: 16px 0; text-align: center;">
        <p style="color: #c9d1d9; margin: 0 0 12px; font-size: 14px; font-weight: 500;">Click below to open ClipMaster on your Phone or Browser:</p>
        <a href="{{public_url}}" target="_blank" style="display: inline-block; background: #00ff88; color: #000; font-weight: 700; font-size: 16px; padding: 13px 32px; border-radius: 8px; text-decoration: none; box-shadow: 0 4px 16px rgba(0, 255, 136, 0.4); text-transform: uppercase; letter-spacing: 0.5px;">
          🚀 OPEN CLIPMASTER STUDIO
        </a>
      </div>

      <div style="color: #c9d1d9; font-size: 13px; line-height: 1.7;">
        <p style="margin: 6px 0;">🔐 <b>Remote Access Key (Password for Tunnel Login):</b><br><code style="color:#00ff88;background:#0d1117;padding:4px 10px;border-radius:6px;font-size:15px;display:inline-block;margin-top:4px;user-select:all">{{access_key or 'See /content/clipmaster/server.log'}}</code></p>
        <p style="margin: 6px 0;">💾 <b>Storage Mode:</b> <code style="color:#8cb8ff;background:#0d1117;padding:2px 8px;border-radius:5px">{{storage_label}}</code></p>
        <p style="margin: 6px 0; color:#8b949e; font-size:12px;">📱 <b>Mobile Tip:</b> Open this link on Chrome/Safari and tap <b>'Add to Home Screen'</b>. Keep this Colab tab open while rendering.</p>
      </div>
    </div>
    """))
    print(f"\\nDIRECT URL: {{public_url}}")
    if access_key:
        print(f"ACCESS KEY: {{access_key}}\\n")
else:
    print("❌ Startup failed. Server logs:")
    if os.path.exists(f"{{app_dir}}/server.log"):
        with open(f"{{app_dir}}/server.log", "r", encoding="utf-8", errors="replace") as lf:
            print(lf.read()[-2000:])
'''

    notebook = {
        "nbformat": 4,
        "nbformat_minor": 0,
        "metadata": {
            "colab": {
                "name": "ClipMaster_Cloud.ipynb",
                "provenance": [],
                "collapsed_sections": []
            },
            "kernelspec": {
                "name": "python3",
                "display_name": "Python 3"
            },
            "language_info": {
                "name": "python"
            }
        },
        "cells": [
            {
                "cell_type": "markdown",
                "metadata": {
                    "id": "header_cell"
                },
                "source": [
                    "# 🎬 ClipMaster 2.0 · Free Google Cloud Engine\n",
                    "\n",
                    "Run **ClipMaster 2.0** on Google Cloud with **12 GB RAM + High-Speed FFmpeg & yt-dlp + Cloudflare Tunnel**.\n",
                    "\n",
                    "### 📱 Instructions:\n",
                    "1. Click the **Play button (▶)** on the code cell below.\n",
                    "2. Wait ~40 seconds for setup.\n",
                    "3. Copy the **Remote Access Key** shown and click **OPEN CLIPMASTER STUDIO**!\n"
                ]
            },
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {
                    "id": "run_cell",
                    "cellView": "form"
                },
                "outputs": [],
                "source": [code_script]
            }
        ]
    }

    out_nb = os.path.join(root, "ClipMaster_Cloud.ipynb")
    with open(out_nb, "w", encoding="utf-8") as f:
        json.dump(notebook, f, indent=2)

    print(f"Successfully regenerated {out_nb} ({os.path.getsize(out_nb)} bytes)!")


if __name__ == '__main__':
    create_notebook()
