const sites = [
  ["YouTube","youtube.com"], ["Instagram","instagram.com"], ["Reddit","reddit.com"],
  ["TikTok","tiktok.com"], ["Facebook","facebook.com"]
];
const status = document.getElementById("status");
const connect = document.getElementById("connect");
const controls = document.getElementById("sites");
let enabled = false;
async function refreshStatus() {
  try {
    const reply = await chrome.runtime.sendMessage({type:"status"});
    enabled = !!reply.enabled;
    status.textContent = reply.connection;
    connect.textContent = enabled ? "Desconectar" : "Conectar ao programa";
  } catch (_) { status.textContent = "Integração indisponível"; }
}
connect.addEventListener("click", async () => {
  try { await chrome.runtime.sendMessage({type:enabled?"stop":"start"}); }
  catch (_) { status.textContent = "Abra o programa pelo iniciar.bat"; }
  await refreshStatus();
});
for (const [name,site] of sites) {
  const row = document.createElement("div");
  row.className = "site";
  const label = document.createElement("span"); label.textContent = name;
  const button = document.createElement("button"); button.textContent = "Autorizar";
  let granted = false;
  const origins = ["https://*." + site + "/*"];
  async function refresh() {
    granted = await chrome.permissions.contains({origins});
    button.textContent = granted ? "Revogar" : "Autorizar";
    button.setAttribute("aria-pressed", String(granted));
  }
  button.addEventListener("click", async () => {
    try {
      if (granted) await chrome.permissions.remove({origins});
      else await chrome.permissions.request({origins});
      await refresh();
    } catch (_) { status.textContent = "Permissão não concedida"; }
  });
  row.append(label,button); controls.append(row); void refresh();
}
void refreshStatus();
setInterval(refreshStatus,1500);
