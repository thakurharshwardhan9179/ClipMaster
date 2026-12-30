import json
import os


REPO_URL = "https://github.com/thakurharshwardhan9179/ClipMaster.git"
BRANCH = "main"


def create_notebook():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    code_script = '''# @title 🚀 Click Play (▶) to Start ClipMaster 2.0 Cloud Engine
# @markdown Setup takes ~40 seconds. Keep this Colab tab open while you use ClipMaster.
facebook_access_token = "" # @param {type:"string"}
# @markdown *(Optional) Paste your Meta / Facebook User Access Token above to auto-connect your Facebook Page & Instagram accounts.*
custom_access_key = "" # @param {type:"string"}
# @markdown *(Optional) Set a custom remote login password/key (minimum 8 chars). Leave blank to auto-generate one.*
save_to_google_drive = True # @param {type:"boolean"}
# @markdown *(Recommended) Keep uploaded movies, Full-Movie part plans, rendered clips & social accounts saved in Google Drive across Colab restarts.*

import os
import time
import subprocess
import re
import urllib.request
import json as _json
from IPython.display import display, HTML, clear_output

REPO_URL = "__REPO_URL__"
BRANCH = "__BRANCH__"
app_dir = "/content/clipmaster"

print("⏳ [1/5] Setting up Node.js 22 & FFmpeg High-Speed Render Engine...")
if not os.path.exists("/usr/local/bin/node"):
    subprocess.run("curl -fsSL https://nodejs.org/dist/v22.15.1/node-v22.15.1-linux-x64.tar.xz | tar -xJ -C /usr/local --strip-components=1", shell=True, check=True)
subprocess.run("apt-get update -qq && apt-get install -y -qq ffmpeg fonts-indic fonts-noto-core fonts-freefont-ttf fonts-dejavu-core fonts-liberation fontconfig git > /dev/null 2>&1", shell=True, check=True)
subprocess.run("fc-cache -f > /dev/null 2>&1", shell=True)

print("⏳ [2/5] Installing Latest yt-dlp (with YouTube JS Solver) & Faster-Whisper...")
subprocess.run('pip install -q --upgrade "yt-dlp[default]" faster-whisper', shell=True, check=True)

print("⏳ [3/5] Setting up Cloudflare Secure Tunnel...")
if not os.path.exists("/usr/local/bin/cloudflared"):
    subprocess.run("curl -fsSL https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o /usr/local/bin/cloudflared && chmod +x /usr/local/bin/cloudflared", shell=True, check=True)

print("⏳ [4/5] Pulling Latest ClipMaster 2.0 from GitHub...")
if not os.path.isdir(f"{app_dir}/.git"):
    subprocess.run(f'rm -rf "{app_dir}" && git clone -b {BRANCH} --depth 1 "{REPO_URL}" "{app_dir}"', shell=True, check=True)
else:
    subprocess.run(f'git -C "{app_dir}" fetch origin {BRANCH} --depth 1 && git -C "{app_dir}" reset --hard origin/{BRANCH}', shell=True, check=True)

data_dir = f"{app_dir}/data"
storage_label = "Session Disk (Temporary — Google Drive disabled)"
if save_to_google_drive:
    try:
        if not os.path.isdir('/content/drive/MyDrive'):
            from google.colab import drive
            print("💾 Mounting Google Drive for permanent movie & clip storage...")
            drive.mount('/content/drive', force_remount=False)
        if os.path.isdir('/content/drive/MyDrive'):
            data_dir = "/content/drive/MyDrive/ClipMaster_Data"
            storage_label = "Google Drive (/content/drive/MyDrive/ClipMaster_Data)"
        else:
            storage_label = "Session Disk (MyDrive not found after mount)"
    except Exception as _drive_err:
        storage_label = f"Session Disk (Drive skipped: {str(_drive_err)[:80]})"
        print(f"⚠️ Google Drive mount skipped ({_drive_err}); using session disk.")

os.makedirs(f"{data_dir}/uploads", exist_ok=True)
os.makedirs(f"{data_dir}/exports/previews", exist_ok=True)
os.makedirs(f"{app_dir}/assets/bgm", exist_ok=True)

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

log_file = open(f"{app_dir}/server.log", "a", encoding="utf-8")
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
    key_file = f"{data_dir}/.access_key"
    if os.path.exists(key_file):
        with open(key_file, "r", encoding="utf-8") as kf:
            access_key = kf.read().strip()

tunnel_log_path = f"{app_dir}/tunnel.log"
tunnel_log = open(tunnel_log_path, "w", encoding="utf-8")
tunnel_cmd = ["cloudflared", "tunnel", "--no-autoupdate", "--protocol", "http2", "--url", "http://127.0.0.1:4173"]
tunnel_proc = subprocess.Popen(tunnel_cmd, stdout=tunnel_log, stderr=subprocess.STDOUT)

public_url = None
tunnel_registered = False
start_time = time.time()
while time.time() - start_time < 45:
    if os.path.exists(tunnel_log_path):
        with open(tunnel_log_path, "r", encoding="utf-8", errors="replace") as tf:
            t_text = tf.read()
        if not public_url:
            match = re.search(r'https://[a-zA-Z0-9-]+\\.trycloudflare\\.com', t_text)
            if match:
                public_url = match.group(0)
        if "Registered tunnel connection" in t_text or "connIndex=0" in t_text:
            tunnel_registered = True
        if public_url and tunnel_registered:
            break
    time.sleep(0.4)

tunnel_ready = False
if public_url:
    print(f"⏳ Verifying live Cloudflare DNS & tunnel routing for {public_url} ...")
    for _ in range(15):
        try:
            with urllib.request.urlopen(f"{public_url}/api/health", timeout=3) as r:
                if r.status == 200:
                    tunnel_ready = True
                    break
        except Exception:
            time.sleep(1)

clear_output()

if public_url and health and health.get("ok"):
    ff_ok = bool(health.get("ffmpeg") or health.get("mediaTools", {}).get("ffmpeg", False))
    tunnel_note = "" if tunnel_ready else '<p style="margin:6px 0;color:#fbbf24;font-size:12px;">⚠️ Tunnel DNS is still propagating globally — wait 5–10 seconds if the first open fails, or enable Cloudflare 1.1.1.1 Secure DNS in Chrome.</p>'
    display(HTML(f"""
    <div style="background: linear-gradient(135deg, #0d1117, #161b22); padding: 26px; border-radius: 16px; border: 2px solid #00ff88; box-shadow: 0 10px 30px rgba(0,255,136,0.18); font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 650px; margin: 10px 0;">
      <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 14px;">
        <span style="font-size: 34px;">🎬</span>
        <div>
          <h2 style="color: #00ff88; margin: 0; font-size: 22px; font-weight: 700;">ClipMaster 2.0 is LIVE!</h2>
          <p style="color: #8b949e; margin: 3px 0 0; font-size: 13px;">Google Cloud (Node 22 + FFmpeg {'Ready' if ff_ok else 'Missing'}) · Always Latest from GitHub ({BRANCH})</p>
        </div>
      </div>

      <div style="background: rgba(0, 255, 136, 0.08); border: 1px dashed #00ff88; border-radius: 12px; padding: 16px; margin: 16px 0; text-align: center;">
        <p style="color: #c9d1d9; margin: 0 0 12px; font-size: 14px; font-weight: 500;">Click below to open ClipMaster on your Phone or Browser:</p>
        <a href="{public_url}" target="_blank" style="display: inline-block; background: #00ff88; color: #000; font-weight: 700; font-size: 16px; padding: 13px 32px; border-radius: 8px; text-decoration: none; box-shadow: 0 4px 16px rgba(0, 255, 136, 0.4); text-transform: uppercase; letter-spacing: 0.5px;">
          🚀 OPEN CLIPMASTER STUDIO
        </a>
        {tunnel_note}
      </div>

      <div style="color: #c9d1d9; font-size: 13px; line-height: 1.7;">
        <p style="margin: 6px 0;">🔐 <b>Remote Access Key (Password for Tunnel Login):</b><br><code style="color:#00ff88;background:#0d1117;padding:4px 10px;border-radius:6px;font-size:15px;display:inline-block;margin-top:4px;user-select:all">{access_key or 'See /content/clipmaster/server.log'}</code></p>
        <p style="margin: 6px 0;">💾 <b>Storage Mode:</b> <code style="color:#8cb8ff;background:#0d1117;padding:2px 8px;border-radius:5px">{storage_label}</code></p>
        <p style="margin: 6px 0; color:#8b949e; font-size:12px;">📱 <b>Mobile Tip:</b> Open this link on Chrome/Safari and tap <b>'Add to Home Screen'</b>. Keep this Colab tab open while rendering. (If PC shows DNS_PROBE_FINISHED_NXDOMAIN, turn ON Chrome Settings → Security → Use secure DNS → Cloudflare 1.1.1.1)</p>
      </div>
    </div>
    """))
    print(f"\\nDIRECT URL: {public_url}")
    if access_key:
        print(f"ACCESS KEY: {access_key}\\n")
else:
    print("❌ Startup failed. Server logs:")
    if os.path.exists(f"{app_dir}/server.log"):
        with open(f"{app_dir}/server.log", "r", encoding="utf-8", errors="replace") as lf:
            print(lf.read()[-2000:])
    if os.path.exists(tunnel_log_path):
        print("\\n--- Tunnel logs ---")
        with open(tunnel_log_path, "r", encoding="utf-8", errors="replace") as tf:
            print(tf.read()[-1500:])
'''.replace("__REPO_URL__", REPO_URL).replace("__BRANCH__", BRANCH)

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
