"use strict";

const cloudbase = require("@cloudbase/js-sdk");

const serviceBase = (process.env.DIGEST_SERVICE_URL || "").replace(/\/+$/, "");
const jobToken = process.env.DIGEST_JOB_TOKEN || "";
const envId = process.env.CLOUDBASE_ENV_ID || "";
const storageKey = process.env.CLOUDBASE_STORAGE_KEY || "";
const bucketId = process.env.DIGEST_BUCKET || "zhihu-digest-data";
const JOB_TIMEOUT_MS = 14 * 60 * 1000;
const POLL_INTERVAL_MS = 5000;
const POLL_TIMEOUT_MS = 13 * 60 * 1000;

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function jsonBlob(value) {
  return new Blob([JSON.stringify(value)], { type: "application/json" });
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, options);
  const text = await response.text();
  let body = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch (error) {
    throw new Error(`响应不是 JSON（HTTP ${response.status}）：${text.slice(0, 200)}`);
  }
  if (!response.ok && response.status !== 202) {
    const message = body && body.error ? body.error : `HTTP ${response.status}`;
    throw new Error(message);
  }
  return { status: response.status, body };
}

async function waitForJob() {
  const resultUrl = `${serviceBase}/jobs/daily/result`;
  const startedAt = Date.now();
  while (Date.now() - startedAt < POLL_TIMEOUT_MS) {
    const result = await requestJson(resultUrl, {
      method: "GET",
      headers: { Authorization: `Bearer ${jobToken}` },
      signal: AbortSignal.timeout(JOB_TIMEOUT_MS),
    });
    if (result.status === 202) {
      await sleep(POLL_INTERVAL_MS);
      continue;
    }
    if (!result.body || result.body.ok !== true) {
      throw new Error((result.body && result.body.error) || "离线简报任务失败");
    }
    return result.body;
  }
  throw new Error("等待离线简报任务超时");
}

exports.main = async (event) => {
  if (!serviceBase || !jobToken || !envId || !storageKey) {
    throw new Error("缺少 DIGEST_SERVICE_URL / DIGEST_JOB_TOKEN / CLOUDBASE_ENV_ID / CLOUDBASE_STORAGE_KEY");
  }
  const manual = event && event.manual === true;

  const trigger = await requestJson(`${serviceBase}/jobs/daily`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${jobToken}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ manual }),
    signal: AbortSignal.timeout(30000),
  });
  if (trigger.body && trigger.body.ok !== true) {
    throw new Error((trigger.body && trigger.body.error) || "无法启动离线简报任务");
  }

  const job = await waitForJob();
  const brief = job.brief;
  const weekly = job.weekly;
  if (!brief || !brief.date || !Array.isArray(brief.items) || brief.items.length === 0) {
    throw new Error("离线任务未返回有效 brief");
  }

  const app = cloudbase.init({ env: envId, accessKey: storageKey });
  const bucket = app.storage.from(bucketId);
  const files = [
    [`digest/brief_${brief.date}.json`, brief],
    ["digest/current.json", brief],
  ];
  if (weekly && Array.isArray(weekly.dates)) {
    files.push(["digest/weekly_latest.json", weekly]);
  }
  // 配额状态（直答/搜索当日计数 + 账本快照）：容器重建后据此恢复计数，防止超额。
  const quota = job.quota;
  if (quota && typeof quota === "object" && (quota.counters || quota.ledger)) {
    files.push(["digest/quota_state.json", quota]);
  }

  const uploaded = [];
  for (const [key, value] of files) {
    const { data, error } = await bucket.upload(key, jsonBlob(value), {
      contentType: "application/json",
      upsert: true,
      cacheControl: "no-store",
    });
    if (error) throw new Error(`上传 ${key} 失败：${error.message || error}`);
    uploaded.push({ key, fileId: data && data.fileId });
  }

  const publicUrl = bucket.getPublicUrl(`digest/brief_${brief.date}.json`);
  return {
    ok: true,
    manual,
    date: brief.date,
    items: brief.items.length,
    uploaded,
    publicUrl: publicUrl && publicUrl.data ? publicUrl.data.publicUrl : "",
  };
};
