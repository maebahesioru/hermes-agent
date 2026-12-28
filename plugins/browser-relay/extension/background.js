// Hermes Browser Relay — MV3 service worker (prototype).
//
// Security model: nothing is shared until the user clicks the toolbar
// icon on a tab (that click registers exactly that tab). The relay is
// 127.0.0.1-only and every request carries the shared token.
// Set the token once in chrome.storage.local: {relayToken: "..."}
// (same value the relay was started with / its .relay-token file).

const RELAY = "http://127.0.0.1:17331";

async function token() {
  const { relayToken } = await chrome.storage.local.get("relayToken");
  return relayToken || "";
}

async function post(path, body) {
  const r = await fetch(RELAY + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Relay-Token": await token() },
    body: JSON.stringify(body || {}),
  });
  return r.json();
}

async function registeredIds() {
  const { tabIds } = await chrome.storage.local.get("tabIds");
  return tabIds || [];
}

async function syncRegistry() {
  const ids = await registeredIds();
  const tabs = [];
  for (const id of ids) {
    try {
      const t = await chrome.tabs.get(id);
      tabs.push({ id: t.id, title: t.title, url: t.url });
    } catch (e) { /* tab closed; drop it */
      await chrome.storage.local.set({ tabIds: ids.filter((x) => x !== id) });
    }
  }
  await post("/ext/register", { tabs });
  return tabs;
}

chrome.action.onClicked.addListener(async (tab) => {
  const ids = await registeredIds();
  if (!ids.includes(tab.id)) ids.push(tab.id);
  await chrome.storage.local.set({ tabIds: ids });
  await chrome.action.setBadgeText({ tabId: tab.id, text: "ON" });
  await syncRegistry();
});

chrome.tabs.onRemoved.addListener(async (tabId) => {
  const ids = (await registeredIds()).filter((x) => x !== tabId);
  await chrome.storage.local.set({ tabIds: ids });
  await syncRegistry();
});

async function handleCommand(cmd) {
  if (cmd.method === "list_tabs") {
    return { ok: true, result: await syncRegistry() };
  }
  if (cmd.method === "extract_text") {
    const ids = await registeredIds();
    if (!ids.includes(cmd.tabId)) {
      return { ok: false, error: "tab is not registered by the user" };
    }
    const [res] = await chrome.scripting.executeScript({
      target: { tabId: cmd.tabId },
      func: () => document.body ? document.body.innerText : "",
    });
    const text = (res && res.result) || "";
    return { ok: true, result: { tabId: cmd.tabId, text: text.slice(0, 20000) } };
  }
  return { ok: false, error: "unknown method: " + cmd.method };
}

let polling = false;
async function pollLoop() {
  if (polling) return;
  polling = true;
  try {
    for (;;) {
      const { command } = await post("/ext/poll", {});
      if (!command) continue;
      let out;
      try {
        out = await handleCommand(command);
      } catch (e) {
        out = { ok: false, error: String(e) };
      }
      await post("/ext/result", { id: command.id, ...out });
    }
  } catch (e) {
    // relay down or SW being suspended; an alarm restarts the loop
  } finally {
    polling = false;
  }
}

chrome.runtime.onStartup.addListener(pollLoop);
chrome.runtime.onInstalled.addListener(pollLoop);
chrome.alarms.create("hermes-relay-keepalive", { periodInMinutes: 1 });
chrome.alarms.onAlarm.addListener(pollLoop);
pollLoop();
