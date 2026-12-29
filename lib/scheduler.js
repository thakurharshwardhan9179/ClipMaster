'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { atomicWriteJsonSync, isUuid } = require('./security');

function createScheduler({ dataDir, meta, pollIntervalMs = 30000 }) {
  const SCHEDULE_FILE = path.join(dataDir, 'schedule.json');
  let running = false;

  function loadAll() {
    try {
      if (!fs.existsSync(SCHEDULE_FILE)) return [];
      const raw = JSON.parse(fs.readFileSync(SCHEDULE_FILE, 'utf8'));
      return Array.isArray(raw) ? raw : [];
    } catch {
      return [];
    }
  }

  function saveAll(items) {
    atomicWriteJsonSync(SCHEDULE_FILE, items, 0o600);
  }

  function list() {
    return loadAll().sort((a, b) => new Date(a.runAt).getTime() - new Date(b.runAt).getTime());
  }

  function schedulePost(payload = {}) {
    const jobId = String(payload.jobId || '').trim();
    if (!isUuid(jobId)) {
      throw new Error('Valid clip jobId is required to schedule a post.');
    }
    const runAtDate = new Date(payload.runAt || '');
    if (!Number.isFinite(runAtDate.getTime())) {
      throw new Error('Please choose a valid future date and time.');
    }
    const formats = payload.formats && typeof payload.formats === 'object'
      ? payload.formats
      : { reel: true };
    const hasAnyFormat = Boolean(formats.reel || formats.instagramReel || formats.igReel || formats.imagePost || formats.story);
    if (!hasAnyFormat) {
      throw new Error('Select at least one publish format (Reel, Story, Quote, or IG Reel).');
    }

    const item = {
      id: crypto.randomUUID(),
      jobId,
      title: String(payload.title || `Clip ${jobId.slice(0, 6)}`).slice(0, 120),
      caption: String(payload.caption || '').slice(0, 2200),
      pageId: payload.pageId ? String(payload.pageId) : null,
      igUserId: payload.igUserId ? String(payload.igUserId) : null,
      formats: {
        reel: Boolean(formats.reel),
        instagramReel: Boolean(formats.instagramReel || formats.igReel),
        imagePost: Boolean(formats.imagePost),
        story: Boolean(formats.story)
      },
      runAt: runAtDate.toISOString(),
      status: 'scheduled',
      error: null,
      result: null,
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString()
    };

    const all = loadAll();
    all.push(item);
    saveAll(all);
    return item;
  }

  function cancel(id) {
    if (!isUuid(id)) return false;
    const all = loadAll();
    const idx = all.findIndex(x => x.id === id);
    if (idx < 0) return false;
    if (all[idx].status === 'publishing') return false;
    all.splice(idx, 1);
    saveAll(all);
    return true;
  }

  async function processDue() {
    if (running || !meta) return 0;
    running = true;
    let processed = 0;
    try {
      const now = Date.now();
      const all = loadAll();
      let dirty = false;

      for (const item of all) {
        if (item.status !== 'scheduled') continue;
        const dueMs = new Date(item.runAt).getTime();
        if (!Number.isFinite(dueMs) || dueMs > now) continue;

        item.status = 'publishing';
        item.updatedAt = new Date().toISOString();
        saveAll(all);
        dirty = true;

        try {
          const result = await meta.publishMultiFormat({
            jobId: item.jobId,
            title: item.title,
            caption: item.caption,
            pageId: item.pageId,
            igUserId: item.igUserId,
            formats: item.formats
          });
          item.status = 'complete';
          item.result = result;
          item.error = null;
        } catch (err) {
          item.status = 'failed';
          item.error = err.message || 'Scheduled publish failed.';
        }
        item.updatedAt = new Date().toISOString();
        processed++;
      }

      if (dirty) saveAll(all);
    } finally {
      running = false;
    }
    return processed;
  }

  const timer = setInterval(() => {
    processDue().catch(() => {});
  }, Math.max(5000, pollIntervalMs));
  timer.unref?.();

  return {
    list,
    schedulePost,
    cancel,
    processDue,
    stop: () => clearInterval(timer)
  };
}

module.exports = { createScheduler };
