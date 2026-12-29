'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { execFile } = require('node:child_process');
const { promisify } = require('node:util');
const { getFfmpegBin } = require('./ffmpeg');

const execFileAsync = promisify(execFile);

const PYTHON_PROBE_SCRIPT = `
import importlib.util, json
fw = bool(importlib.util.find_spec("faster_whisper"))
ow = bool(importlib.util.find_spec("whisper"))
print(json.dumps({"faster_whisper": fw, "whisper": ow}))
`.trim();

const PYTHON_TRANSCRIBE_SCRIPT = `
import sys, json, os

engine = sys.argv[1]
wav_path = sys.argv[2]
out_vtt = sys.argv[3]
out_words = sys.argv[4]
model_name = sys.argv[5]
lang = sys.argv[6]
lang_arg = None if lang in ("", "auto") else lang

def fmt_ts(sec):
    sec = max(0.0, float(sec))
    ms = int(round(sec * 1000))
    s, ms = divmod(ms, 1000)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"

cues = []
word_items = []
detected_lang = lang_arg or "en"

if engine == "faster_whisper":
    from faster_whisper import WhisperModel
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, info = model.transcribe(wav_path, language=lang_arg, vad_filter=True, word_timestamps=True)
    if getattr(info, "language", None):
        detected_lang = info.language
    for seg in segments:
        txt = (seg.text or "").strip()
        if txt:
            cues.append((seg.start, seg.end, txt))
        if getattr(seg, "words", None):
            for w in seg.words:
                wt = (w.word or "").strip()
                if wt:
                    word_items.append({"start": round(float(w.start), 3), "end": round(float(w.end), 3), "word": wt})
else:
    import whisper
    model = whisper.load_model(model_name)
    kwargs = {"fp16": False, "word_timestamps": True}
    if lang_arg:
        kwargs["language"] = lang_arg
    res = model.transcribe(wav_path, **kwargs)
    if res.get("language"):
        detected_lang = res["language"]
    for seg in res.get("segments", []):
        txt = (seg.text or "").strip()
        if txt:
            cues.append((seg.get("start", 0), seg.get("end", 0), txt))
        for w in seg.get("words", []) or []:
            wt = (w.get("word") or "").strip()
            if wt:
                word_items.append({"start": round(float(w.get("start", 0)), 3), "end": round(float(w.get("end", 0)), 3), "word": wt})

lines = ["WEBVTT", ""]
for start, end, txt in cues:
    lines.append(f"{fmt_ts(start)} --> {fmt_ts(end)}")
    lines.append(txt)
    lines.append("")

with open(out_vtt, "w", encoding="utf-8") as f:
    f.write("\\n".join(lines))

with open(out_words, "w", encoding="utf-8") as f:
    json.dump(word_items, f, ensure_ascii=False)

print(json.dumps({"ok": True, "count": len(cues), "wordCount": len(word_items), "language": detected_lang, "engine": engine}))
`.trim();

async function detectWhisperEngine(pySpec) {
  if (!pySpec) {
    return {
      available: false,
      engine: null,
      pythonFound: false,
      installHint: 'Install Python 3 first, then run: pip install faster-whisper'
    };
  }
  try {
    const { stdout } = await execFileAsync(
      pySpec.bin,
      [...pySpec.prefixArgs, '-c', PYTHON_PROBE_SCRIPT],
      { windowsHide: true, timeout: 10000, env: { ...process.env, PYTHONUTF8: '1' } }
    );
    const parsed = JSON.parse(String(stdout || '{}').trim());
    if (parsed.faster_whisper) {
      return { available: true, engine: 'faster_whisper', pythonFound: true, installHint: null };
    }
    if (parsed.whisper) {
      return { available: true, engine: 'whisper', pythonFound: true, installHint: null };
    }
    return {
      available: false,
      engine: null,
      pythonFound: true,
      installHint: 'Run in terminal: pip install faster-whisper'
    };
  } catch (err) {
    return {
      available: false,
      engine: null,
      pythonFound: true,
      installHint: `Could not check Whisper (${err.message}). Try: pip install faster-whisper`
    };
  }
}

function loadWordTimestamps(uploadsDir, projectId, startSec = 0, endSec = Infinity) {
  if (!fs.existsSync(uploadsDir) || !projectId) return [];
  const prefix = `${projectId}.`;
  const suffix = '.words.json';
  const match = fs.readdirSync(uploadsDir).find(f => f.startsWith(prefix) && f.endsWith(suffix));
  if (!match) return [];
  try {
    const raw = JSON.parse(fs.readFileSync(path.join(uploadsDir, match), 'utf8'));
    if (!Array.isArray(raw)) return [];
    return raw.filter(w => w && Number.isFinite(Number(w.start)) && Number.isFinite(Number(w.end)) && Number(w.end) > startSec && Number(w.start) < endSec);
  } catch {
    return [];
  }
}

async function transcribeVideoToVtt({
  pySpec,
  videoPath,
  uploadsDir,
  projectId,
  language = 'auto',
  model = 'base'
}) {
  const status = await detectWhisperEngine(pySpec);
  if (!status.available) {
    throw new Error(`Whisper is not installed yet. ${status.installHint}`);
  }
  if (!fs.existsSync(videoPath)) {
    throw new Error('Source video file not found.');
  }

  const safeModel = ['tiny', 'base', 'small', 'medium'].includes(model) ? model : 'base';
  const safeLang = ['auto', 'hi', 'en'].includes(language) ? language : 'auto';
  const stamp = Date.now();
  const tmpWav = path.join(uploadsDir, `tmp_tr_${projectId}_${stamp}.wav`);
  const tmpVtt = path.join(uploadsDir, `tmp_tr_${projectId}_${stamp}.vtt`);
  const tmpWords = path.join(uploadsDir, `tmp_tr_${projectId}_${stamp}.words.json`);

  try {
    // Extract clean 16kHz mono WAV for fast, accurate Whisper transcription
    await execFileAsync(getFfmpegBin(), [
      '-y',
      '-i', videoPath,
      '-vn',
      '-acodec', 'pcm_s16le',
      '-ar', '16000',
      '-ac', '1',
      tmpWav
    ], { windowsHide: true, timeout: 10 * 60 * 1000, maxBuffer: 4 * 1024 * 1024 });

    const { stdout } = await execFileAsync(
      pySpec.bin,
      [
        ...pySpec.prefixArgs,
        '-c',
        PYTHON_TRANSCRIBE_SCRIPT,
        status.engine,
        tmpWav,
        tmpVtt,
        tmpWords,
        safeModel,
        safeLang
      ],
      {
        windowsHide: true,
        timeout: 30 * 60 * 1000,
        maxBuffer: 8 * 1024 * 1024,
        env: { ...process.env, PYTHONUTF8: '1' }
      }
    );

    const lastLine = String(stdout || '').trim().split(/\r?\n/).filter(Boolean).pop() || '{}';
    const info = JSON.parse(lastLine);
    if (!fs.existsSync(tmpVtt) || !info.count) {
      throw new Error('Whisper completed but found no spoken dialogue in this video.');
    }

    const detected = String(info.language || safeLang).toLowerCase().startsWith('hi') ? 'hi' : 'en';
    const langTag = `${detected}-auto`;
    const finalVtt = path.join(uploadsDir, `${projectId}.${langTag}.vtt`);
    const finalWords = path.join(uploadsDir, `${projectId}.${langTag}.words.json`);
    fs.renameSync(tmpVtt, finalVtt);
    if (fs.existsSync(tmpWords)) {
      fs.renameSync(tmpWords, finalWords);
    }

    return {
      ok: true,
      cuesCount: info.count,
      wordCount: info.wordCount || 0,
      language: detected,
      langTag,
      engine: info.engine || status.engine,
      model: safeModel,
      vttPath: finalVtt,
      wordsPath: fs.existsSync(finalWords) ? finalWords : null
    };
  } finally {
    for (const f of [tmpWav, tmpVtt, tmpWords]) {
      try { if (fs.existsSync(f)) fs.unlinkSync(f); } catch {}
    }
  }
}

module.exports = {
  detectWhisperEngine,
  loadWordTimestamps,
  transcribeVideoToVtt
};
