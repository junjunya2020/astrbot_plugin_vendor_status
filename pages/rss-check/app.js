const bridge = window.AstrBotPluginPage;
const output = document.getElementById("output");
const meta = document.getElementById("meta");
const testButton = document.getElementById("testBtn");
const previewButton = document.getElementById("previewBtn");
const pushButton = document.getElementById("pushBtn");

function setBusy(busy) {
  testButton.disabled = busy;
  previewButton.disabled = busy;
  pushButton.disabled = busy;
}

function renderRssTest(data) {
  meta.textContent = `代理: ${data.proxy_url || "未设置"} | TLS 校验: ${data.verify_ssl ? "开启" : "关闭"}`;
  const lines = [];
  for (const item of data.results || []) {
    const mark = item.ok ? "[OK]" : "[FAIL]";
    lines.push(`${mark} ${item.label}`);
    lines.push(`  URL: ${item.url}`);
    lines.push(`  HTTP: ${item.status_code ?? "-"}`);
    lines.push(`  详情: ${item.detail || "-"}`);
    lines.push("");
  }
  output.textContent = lines.join("\n").trim() || "没有可测试的源。";
}

function renderPushTargets(data) {
  meta.textContent = `推送策略: ${data.push_policy} | 已启用源: ${(data.enabled_sources || []).join(", ") || "-"}`;
  const lines = [];
  lines.push(`规则: ${data.rule}`);
  lines.push(`主动推送已开启源: ${(data.active_push_sources || []).join(", ") || "无"}`);
  lines.push("");
  for (const item of data.groups || []) {
    const mark = item.eligible ? "[可推送]" : "[不可推送]";
    lines.push(`${mark} 群号: ${item.group_id}`);
    lines.push(`  已记录 origin: ${item.has_origin ? "是" : "否"}`);
    if (item.origin) lines.push(`  origin: ${item.origin}`);
    lines.push("");
  }
  output.textContent = lines.join("\n").trim() || "白名单为空。";
}

function renderManualPush(data) {
  meta.textContent = `策略: ${data.policy || "-"} | 测试源: ${data.source_id || "-"}`;
  const lines = [];
  lines.push(data.message || "");
  lines.push("");
  if (data.sent?.length) {
    lines.push("发送成功:");
    for (const item of data.sent) {
      lines.push(`- 群号 ${item.group_id} <- ${item.source_id}`);
    }
    lines.push("");
  }
  if (data.failed?.length) {
    lines.push("发送失败:");
    for (const item of data.failed) {
      lines.push(`- 群号 ${item.group_id}: ${item.error}`);
    }
    lines.push("");
  }
  output.textContent = lines.join("\n").trim() || "没有结果。";
}

async function runApi(handler, request) {
  setBusy(true);
  output.textContent = "处理中…";
  try {
    const result = await request();
    handler(result);
  } catch (error) {
    meta.textContent = "";
    output.textContent = `操作失败: ${error?.message || String(error)}`;
  } finally {
    setBusy(false);
  }
}

await bridge.ready();
testButton.addEventListener("click", () => runApi(renderRssTest, () => bridge.apiGet("test-rss")));
previewButton.addEventListener("click", () => runApi(renderPushTargets, () => bridge.apiGet("push-targets")));
pushButton.addEventListener("click", () => runApi(renderManualPush, () => bridge.apiPost("manual-push", {})));
