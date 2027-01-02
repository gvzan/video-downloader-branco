// Only explicitly approved sites. Nothing is read until the local app asks.
const HOST = "com.videodownloaderbranco.brave";
const SITES = new Set(["youtube.com", "instagram.com", "reddit.com", "tiktok.com", "facebook.com"]);
let port = null;
let connection = "desconectado";

function allowedDomain(domain, site) {
  const value = String(domain || "").toLowerCase().replace(/^\./, "");
  return value === site || value.endsWith("." + site);
}

async function handleRequest(message, sourcePort) {
  if (sourcePort !== port || !message || !["session_request", "diagnostic_request"].includes(message.type) ||
      typeof message.id !== "string" || message.id.length > 64) return;
  const site = message.site;
  const diagnostic = message.type === "diagnostic_request";
  const reply = (data) => {
    if (sourcePort !== port) return;
    try { sourcePort.postMessage({type:diagnostic ? "diagnostic_result" : "session_result", id:message.id, ...data}); }
    catch (_) { /* connection closed; never log session data */ }
  };
  if (!SITES.has(site)) {
    reply(diagnostic ? {permission:"not_checked", session:"not_checked"} : {ok:false, error:"site_not_supported"});
    return;
  }
  const denied = diagnostic ? {permission:"required", session:"not_checked"} : {ok:false, error:"permission_required"};
  try {
    const {enabled} = await chrome.storage.local.get("enabled");
    const granted = await chrome.permissions.contains({origins:["https://*." + site + "/*"]});
    if (!enabled || !granted) { reply(denied); return; }
    // Default store of this regular browser profile. No incognito or partitioned cookies.
    const list = await chrome.cookies.getAll({domain:site});
    if (sourcePort !== port) return;
    // Check again in case the user revoked permission during the API call.
    if (!(await chrome.permissions.contains({origins:["https://*." + site + "/*"]}))) {
      reply(denied); return;
    }
    const stillEnabled = (await chrome.storage.local.get("enabled")).enabled;
    if (!stillEnabled) { reply(denied); return; }
    const eligible = list.filter(c => allowedDomain(c.domain, site) && !c.partitionKey &&
      (!c.expirationDate || c.expirationDate > Date.now() / 1000));
    if (diagnostic) {
      reply({permission:"granted", session:eligible.length ? "present" : "empty"});
      return;
    }
    const cookies = eligible.slice(0, 256).map(c => ({
        domain:c.domain, hostOnly:c.hostOnly, path:c.path, secure:c.secure,
        httpOnly:c.httpOnly, expirationDate:c.expirationDate || 0,
        name:c.name, value:c.value
      }));
    const result = {ok:true, cookies};
    if (new TextEncoder().encode(JSON.stringify(result)).length > 450000) {
      reply({ok:false, error:"session_too_large"}); return;
    }
    reply(result);
  } catch (_) {
    reply(diagnostic ? {permission:"unavailable", session:"unavailable"} : {ok:false, error:"session_unavailable"});
  }
}

function nativeError(message) {
  if (/not found/i.test(message)) return "host não encontrado no registro";
  if (/forbidden/i.test(message)) return "origem recusada pelo host";
  if (/failed to start/i.test(message)) return "falha ao iniciar o host";
  if (/has exited/i.test(message)) return "host encerrou";
  if (/communicating/i.test(message)) return "falha no protocolo do host";
  return "host indisponível";
}

async function connect() {
  if (port || !(await chrome.storage.local.get("enabled")).enabled) return;
  if (port) return;
  connection = "conectando";
  try {
    const current = chrome.runtime.connectNative(HOST);
    port = current;
    current.onMessage.addListener(message => {
      if (message?.type === "bridge_status") {
        connection = message.status === "connected" ? "conectado" : "aguardando programa";
      } else {
        void handleRequest(message, current);
      }
    });
    current.onDisconnect.addListener(() => {
      // Read lastError to prevent automatic console logging.
      const error = chrome.runtime.lastError;
      if (port === current) {
        port = null;
        connection = error ? nativeError(error.message) : "aguardando programa";
      }
    });
  } catch (_) {
    port = null;
    connection = "host indisponível";
  }
}

async function enable() {
  await chrome.storage.local.set({enabled:true});
  await chrome.alarms.create("local-reconnect", {periodInMinutes:0.5});
  await connect();
}

async function disable() {
  await chrome.storage.local.set({enabled:false});
  await chrome.alarms.clear("local-reconnect");
  if (port) {
    const current = port;
    port = null;
    current.disconnect();
  }
  connection = "desconectado";
}

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.id !== chrome.runtime.id || !message) return;
  if (!["start", "stop", "status"].includes(message.type)) return;
  (async () => {
    if (message.type === "start") await enable();
    if (message.type === "stop") await disable();
    if (message.type === "status" && connection === "desconectado") await connect();
    const {enabled} = await chrome.storage.local.get("enabled");
    reply({enabled:!!enabled, connection});
  })().catch(() => reply({enabled:false, connection:"erro de integração"}));
  return true;
});

async function restoreConnection() {
  if ((await chrome.storage.local.get("enabled")).enabled) await enable();
}

chrome.runtime.onStartup.addListener(restoreConnection);
chrome.runtime.onInstalled.addListener(restoreConnection);
chrome.alarms.onAlarm.addListener(alarm => {
  if (alarm.name === "local-reconnect") void connect();
});
