const $ = (s) => document.querySelector(s);
let state = null;
let dragging = false;
let showAllBt = false;

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (t.hidden = true), 4000);
}

async function api(path, body, btn) {
  if (btn) btn.disabled = true;
  try {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || res.statusText);
    if (data.state) render(data.state);
    return data;
  } catch (e) {
    toast(e.message);
  } finally {
    if (btn) btn.disabled = false;
  }
}

function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  n.append(...kids);
  return n;
}

function volumeControl(value, onChange, label) {
  const out = el("output", {}, value ?? "–");
  const input = el("input", { type: "range", min: 0, max: 100, "aria-label": label });
  input.value = value ?? 50;
  input.addEventListener("input", () => { dragging = true; out.textContent = input.value; });
  input.addEventListener("change", async () => { dragging = false; await onChange(+input.value); });
  return el("label", { class: "vol" }, "Volume", input, out);
}

function renderSpeakers(all) {
  const ul = $("#speakers");
  // Hide nearby Bluetooth devices we don't care about unless asked: show only configured/connected speakers.
  const speakers = showAllBt ? all : all.filter((s) => s.target || s.connected);
  const hidden = all.length - all.filter((s) => s.target || s.connected).length;
  const toggle = $("#toggle-all-bt");
  toggle.hidden = hidden === 0 && !showAllBt;
  toggle.textContent = showAllBt ? "Hide other devices" : `Show all Bluetooth devices (${hidden})`;
  ul.replaceChildren(
    ...speakers.map((s) => {
      const status = s.connected ? "Connected" : s.paired ? "Paired, not connected" : s.mac ? "Not paired" : "Not found yet";
      const btn = s.mac
        ? el("button", {
            class: s.connected ? "ghost" : "",
            onclick: (e) => api(s.connected ? "/api/speakers/disconnect" : "/api/speakers/connect", { mac: s.mac }, e.target),
          }, s.connected ? "Disconnect" : "Connect")
        : el("span", { class: "muted small" }, "Scan first");
      const li = el("li", { class: "speaker" },
        el("div", {}, el("div", { class: "name" }, s.name), el("div", { class: "status" + (s.connected ? " on" : "") }, status)),
        btn);
      if (s.connected) {
        li.append(volumeControl(s.volume, (v) => api(`/api/speakers/${encodeURIComponent(s.mac)}/volume`, { percent: v }), `${s.name} volume`));
      }
      return li;
    })
  );
}

function renderSpotify(sp, playlists, christmas) {
  const ready = sp.configured && sp.logged_in;
  $("#spotify-login").hidden = ready;
  $("#spotify-player").hidden = !ready;
  if (!sp.configured) {
    $("#spotify-login-msg").textContent = "Spotify isn't set up. Add SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET to .env and restart.";
    $("#spotify-login-btn").hidden = true;
    return;
  }
  if (!ready && sp.pair_only) {
    $("#spotify-login-msg").textContent = `Pair once: in the Spotify app on this wifi, open the devices list and pick "${sp.device_name}". After that this page controls it on its own.`;
    $("#spotify-login-btn").hidden = true;
    return;
  }
  if (!ready) {
    $("#spotify-login-msg").textContent = "Connect your Spotify Premium account.";
    $("#spotify-login-btn").hidden = false;
    return;
  }
  $("#track").textContent = sp.track || "Nothing playing";
  $("#artist").textContent = sp.artist || "";
  $("#device").textContent = sp.device ? `on ${sp.device}` : "";
  const art = $("#art");
  art.hidden = !sp.album_art;
  if (sp.album_art) art.src = sp.album_art;
  const pp = $("#play-pause");
  pp.textContent = sp.is_playing ? "⏸" : "▶";
  pp.setAttribute("aria-label", sp.is_playing ? "Pause" : "Play");
  const sh = $("#shuffle");
  const shuffleOn = sp.shuffle !== false;
  sh.setAttribute("aria-pressed", String(shuffleOn));
  sh.classList.toggle("ghost", !shuffleOn);
  sh.textContent = shuffleOn ? "🔀 Shuffle on" : "🔀 Shuffle off";
  const err = $("#spotify-error");
  err.hidden = !sp.error;
  err.textContent = sp.error || "";

  const lists = [...(christmas ? [{ name: "Christmas", uri: christmas }] : []), ...playlists];
  const box = $("#playlists");
  if (box.dataset.count !== String(lists.length)) {
    box.dataset.count = lists.length;
    box.replaceChildren(...lists.map((p) => el("button", { class: "ghost", onclick: (e) => api("/api/spotify/play", { uri: p.uri }, e.target) }, p.name)));
  }
}

function renderLog(log) {
  $("#log").replaceChildren(...log.map((l) => el("li", { class: l.level }, el("time", {}, l.t), l.msg)));
}

function render(s) {
  state = s;
  $("#mock").hidden = !s.mock;
  if (!dragging) {
    renderSpeakers(s.speakers);
    $("#master-vol").value = s.volume ?? 50;
    $("#master-vol-out").textContent = s.volume ?? "–";
  }
  const n = s.speakers.filter((x) => x.connected).length;
  $("#route").textContent = s.combined ? `Audio going to ${n} speaker${n === 1 ? "" : "s"}` : "No speakers routed yet";
  renderSpotify(s.spotify, s.playlists, s.christmas_playlist);
  renderLog(s.log);
}

async function refresh() {
  try {
    const res = await fetch("/api/state");
    if (res.ok) render(await res.json());
  } catch { /* offline; try again next tick */ }
}

$("#start-show").addEventListener("click", (e) => api("/api/show/start", {}, e.target));
$("#reroute").addEventListener("click", (e) => api("/api/speakers/reroute", {}, e.target));
$("#toggle-all-bt").addEventListener("click", () => { showAllBt = !showAllBt; if (state) renderSpeakers(state.speakers); });
$("#scan").addEventListener("click", (e) => api("/api/speakers/scan", {}, e.target));
$("#connect-all").addEventListener("click", (e) => api("/api/speakers/connect-all", {}, e.target));
$("#play-pause").addEventListener("click", (e) =>
  api(state?.spotify?.is_playing ? "/api/spotify/pause" : "/api/spotify/play", {}, e.target));
$("#shuffle").addEventListener("click", (e) =>
  api("/api/spotify/shuffle", { enabled: state?.spotify?.shuffle === false }, e.target));
document.querySelectorAll("[data-sp]").forEach((b) =>
  b.addEventListener("click", (e) => api(`/api/spotify/${b.dataset.sp}`, {}, e.target)));
const mv = $("#master-vol");
mv.addEventListener("input", () => { dragging = true; $("#master-vol-out").textContent = mv.value; });
mv.addEventListener("change", async () => { dragging = false; await api("/api/volume", { percent: +mv.value }); });

refresh();
setInterval(refresh, 2000);
