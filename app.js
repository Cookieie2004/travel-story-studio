"use strict";

const $ = (id) => document.getElementById(id);
const labels = { motion: "运镜", subject: "主体", visual: "画面与构图", style: "色调与风格",
  reference: "参考素材", purpose: "镜头意图" };
const art = { bridge: "/assets/bridge.jpg", lane: "/assets/lane.jpg", river: "/assets/river.jpg" };
const state = { versions: [], view: 0, shot: "S03", elapsed: 0, playing: false, draft: null,
  busy: false, config: {}, requestId: 0 };
const storage = "travel-story-studio-v1";
let noticeTimer, frame, lastTime;
const current = () => state.versions[state.view];
const editable = () => state.view === state.versions.length - 1;
const selectedShot = () => current().shots.find((shot) => shot.id === state.shot);
const icons = () => window.lucide?.createIcons();

function node(tag, text, className) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (className) item.className = className;
  return item;
}

function icon(name) {
  const item = node("i");
  item.dataset.lucide = name;
  return item;
}

function notify(message) {
  clearTimeout(noticeTimer);
  $("notice").textContent = message;
  $("notice").hidden = false;
  noticeTimer = setTimeout(() => { $("notice").hidden = true; }, 4800);
}

async function api(path, data, binary = false) {
  const response = await fetch(path, data === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  });
  if (!response.ok) {
    const message = await response.json().catch(() => null);
    throw new Error(message?.error || "请求失败，请重试。");
  }
  return binary ? response.blob() : response.json();
}

function save() {
  try { localStorage.setItem(storage, JSON.stringify(state.versions)); }
  catch { notify("当前浏览器无法保存历史，请导出交付包。"); }
}

function timeLabel(seconds) {
  return Math.floor(seconds / 60) + ":" + String(Math.floor(seconds % 60)).padStart(2, "0");
}

function shotStart(id) {
  let sum = 0;
  for (const shot of current().shots) {
    if (shot.id === id) return sum;
    sum += shot.seconds;
  }
  return 0;
}

function shotAt(seconds) {
  let cursor = 0;
  for (const shot of current().shots) {
    cursor += shot.seconds;
    if (seconds < cursor) return shot.id;
  }
  return current().shots.at(-1).id;
}

function transport() {
  const length = current().total_seconds;
  $("time").textContent = timeLabel(state.elapsed) + " / " + timeLabel(length);
  $("progress").style.width = (state.elapsed / length * 100) + "%";
  const button = $("play");
  if (button.dataset.playing === String(state.playing)) return;
  button.dataset.playing = String(state.playing);
  button.replaceChildren(icon(state.playing ? "pause" : "play"));
  const name = state.playing ? "暂停分镜" : "播放分镜";
  button.setAttribute("aria-label", name);
  button.title = name;
  icons();
}

function pause() {
  state.playing = false;
  cancelAnimationFrame(frame);
  lastTime = undefined;
}

function tick(now) {
  if (!state.playing) return;
  if (lastTime !== undefined) state.elapsed += (now - lastTime) / 1000;
  lastTime = now;
  if (state.elapsed >= current().total_seconds) {
    state.elapsed = current().total_seconds;
    pause();
  }
  const active = shotAt(state.elapsed);
  if (active !== state.shot) {
    state.shot = active;
    state.draft = null;
    drawSelection();
  }
  transport();
  if (state.playing) frame = requestAnimationFrame(tick);
}

function selectShot(id) {
  pause();
  state.shot = id;
  state.elapsed = shotStart(id);
  state.draft = null;
  drawSelection();
}

function step(offset) {
  const shots = current().shots;
  const index = shots.findIndex((shot) => shot.id === state.shot);
  const next = Math.max(0, Math.min(shots.length - 1, index + offset));
  selectShot(shots[next].id);
}

function lockFor(shot, field) {
  const locks = shot.locked_fields || [];
  return locks.includes("*") || locks.includes(field);
}

function drawSelection() {
  const shot = selectedShot();
  const source = art[shot.preview];
  const image = $("preview-image");
  image.hidden = !source;
  $("preview-placeholder").hidden = !!source;
  if (source) image.src = source;
  image.alt = shot.subject;
  image.classList.toggle("portrait", current().format === "9:16");
  $("preview-label").textContent = shot.id + " · " + shot.seconds + " 秒";
  $("preview-caption").textContent = shot.caption || "";
  $("preview-state").textContent = source ? "参考照片 · 分镜预演" : "分镜预演";
  $("picked").textContent = shot.id + " / " + current().format;
  $("previous").disabled = current().shots[0].id === shot.id;
  $("next").disabled = current().shots.at(-1).id === shot.id;
  for (const item of $("shots").children) item.setAttribute("aria-pressed", String(item.dataset.id === shot.id));

  $("fields").replaceChildren();
  for (const [key, label] of Object.entries(labels)) {
    const group = node("div", undefined, "field");
    const heading = node("label", label);
    const locked = lockFor(shot, key);
    if (locked) {
      const lock = node("span", undefined, "lock");
      lock.append(icon("lock"), document.createTextNode(" 已锁定"));
      heading.append(lock);
    }
    const lockButton = node("button", undefined, "icon field-lock");
    lockButton.type = "button";
    lockButton.title = (locked ? "解锁" : "锁定") + label;
    lockButton.setAttribute("aria-label", lockButton.title);
    lockButton.append(icon(locked ? "lock-open" : "lock"));
    lockButton.hidden = !editable() || shot.locked_fields?.includes("*");
    lockButton.addEventListener("click", () => safe(async () => {
      if (state.busy || !editable()) return;
      if (state.draft) throw new Error("请先应用或取消当前修改。");
      const story = current();
      state.busy = true;
      lockButton.disabled = true;
      try {
        const revised = await api("/api/lock", {story, shot_id: shot.id, field: key, locked: !locked});
        if (current() !== story) return;
        state.versions.push(revised);
        state.view++;
        save();
        draw();
      } finally {
        state.busy = false;
        lockButton.disabled = false;
        $("propose").disabled = !editable();
      }
    }));
    const fieldHeader = node("div", undefined, "field-header");
    fieldHeader.append(heading, lockButton);
    if (locked || !editable()) {
      group.append(fieldHeader, node("p", shot[key] || "未指定", "field-value"));
    } else {
      const input = node("textarea");
      input.id = "field-" + key;
      input.rows = key === "motion" ? 2 : 1;
      input.maxLength = 1200;
      input.value = shot[key];
      heading.htmlFor = input.id;
      input.addEventListener("input", () => {
        const changes = manualChanges();
        state.draft = Object.keys(changes).length ? {shot_id: shot.id, changes, method: "手动修改"} : null;
        drawDiff();
      });
      group.append(fieldHeader, input);
    }
    $("fields").append(group);
  }
  $("request").disabled = !editable();
  $("propose").disabled = !editable() || state.busy;
  $("render-output").replaceChildren();
  drawDiff();
  transport();
  icons();
}

function manualChanges() {
  const changes = {};
  const shot = selectedShot();
  for (const key of Object.keys(labels)) {
    const field = $("field-" + key);
    if (field && field.value.trim() !== shot[key]) changes[key] = field.value.trim();
  }
  return changes;
}

function drawDiff() {
  const panel = $("diff");
  panel.hidden = !state.draft;
  panel.replaceChildren();
  if (!state.draft) return;
  const { shot_id, changes, method } = state.draft;
  const original = current().shots.find((shot) => shot.id === shot_id);
  panel.append(node("h3", shot_id + " · " + method));
  for (const [key, value] of Object.entries(changes)) {
    const grid = node("div", undefined, "diff-grid");
    for (const [label, body] of [[(labels[key] || key) + " · 修改前", original[key]],
                                [(labels[key] || key) + " · 修改后", value]]) {
      const pane = node("p");
      pane.append(node("strong", label), document.createTextNode(body || "未指定"));
      grid.append(pane);
    }
    panel.append(grid);
  }
  const actions = node("div", undefined, "diff-actions");
  const cancel = node("button", "取消");
  cancel.addEventListener("click", () => { state.draft = null; drawSelection(); });
  const apply = node("button", "应用并保存版本", "primary");
  apply.disabled = state.busy;
  apply.addEventListener("click", () => safe(async () => {
    if (state.busy || !editable()) return;
    state.busy = true;
    drawDiff();
    const story = current();
    try {
      const revised = await api("/api/apply", {story, edit: {shot_id, changes}});
      if (current() !== story) return;
      state.versions.push(revised);
      state.view++;
      state.shot = shot_id;
      state.elapsed = shotStart(shot_id);
      state.draft = null;
      save();
      draw();
      notify("已保存 v" + revised.revision + " · " + shot_id + " 已更新");
    } finally {
      state.busy = false;
      $("propose").disabled = !editable();
      drawDiff();
    }
  }));
  actions.append(cancel, apply);
  panel.append(actions);
}

function draw() {
  const story = current();
  $("project-title").textContent = story.project;
  $("project-meta").textContent = [story.audience, story.channel, story.format, story.total_seconds + " 秒"].join(" · ");
  $("timeline-count").textContent = story.shots.length + " 镜 · " + story.total_seconds + " 秒";
  $("mode").textContent = state.config.model ? "模型已配置" : "离线演示";
  $("versions").replaceChildren(...state.versions.map((entry, index) => {
    const item = node("option", "v" + entry.revision);
    item.value = index;
    return item;
  }));
  $("versions").value = state.view;
  $("shots").replaceChildren(...story.shots.map((shot) => {
    const button = node("button", undefined, "shot");
    button.dataset.id = shot.id;
    button.addEventListener("click", () => selectShot(shot.id));
    if (art[shot.preview]) {
      const image = node("img");
      image.src = art[shot.preview];
      image.alt = "";
      button.append(image);
    } else {
      const blank = node("div", undefined, "no-image");
      blank.append(icon("image"));
      button.append(blank);
    }
    const body = node("div", undefined, "shot-body");
    const title = node("div");
    title.append(node("div", shot.id, "shot-id"), node("strong", shot.subject, "shot-text"));
    const tag = node("span", undefined, "shot-tag");
    if (shot.locked_fields?.length) tag.append(icon("lock"));
    tag.append(document.createTextNode(shot.seconds + "s"));
    body.append(title, tag);
    button.append(body);
    return button;
  }));
  $("render-actions").hidden = !state.config.comfy;
  drawSelection();
}

async function safe(run) {
  try { await run(); }
  catch (err) { notify(err.message); }
}

function loadProject(story) {
  pause();
  state.versions = [story];
  state.view = 0;
  state.draft = null;
  state.shot = story.shots[0].id;
  state.elapsed = 0;
  save();
  draw();
}

$("play").addEventListener("click", () => {
  if (!current()) return;
  if (state.playing) pause();
  else {
    if (state.elapsed >= current().total_seconds) selectShot(current().shots[0].id);
    state.playing = true;
    frame = requestAnimationFrame(tick);
  }
  transport();
});
$("previous").addEventListener("click", () => current() && step(-1));
$("next").addEventListener("click", () => current() && step(1));
$("versions").addEventListener("change", (event) => {
  state.view = Number(event.target.value);
  selectShot(current().shots[0].id);
  draw();
});
$("request-form").addEventListener("submit", (event) => {
  event.preventDefault();
  safe(async () => {
    if (state.busy || !editable()) return;
    pause();
    transport();
    const story = current();
    const shot = state.shot;
    state.busy = true;
    $("propose").disabled = true;
    try {
      const result = await api("/api/propose", {story, selected: shot, request: $("request").value});
      if (current() !== story || state.shot !== shot) return;
      if (result.edit.shot_id !== shot) selectShot(result.edit.shot_id);
      state.draft = { ...result.edit, method: result.method };
    } finally {
      state.busy = false;
      $("propose").disabled = !editable();
      drawDiff();
    }
  });
});
$("import").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", (event) => safe(async () => {
  const [file] = event.target.files;
  event.target.value = "";
  if (!file) return;
  if (file.size > 490000) throw new Error("分镜文件超过 490 KB。");
  const story = JSON.parse((await file.text()).replace(/^\uFEFF/, ""));
  await api("/api/validate", {story});
  if (state.versions.length > 1 && !confirm("导入会替换当前浏览器中的项目和版本。继续吗？")) return;
  loadProject(story);
  notify("已导入分镜");
}));
$("new-project").addEventListener("click", () => {
  if (!state.config.model) { notify("当前为离线演示。可导入分镜 JSON，或按项目说明配置模型。"); return; }
  $("project-dialog").showModal();
});
$("cancel-brief").addEventListener("click", () => $("project-dialog").close());
$("brief-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = event.submitter;
  if (button.disabled) return;
  safe(async () => {
    button.disabled = true;
    try {
      const story = await api("/api/plan", {brief: $("brief").value});
      if (state.versions.length > 1 && !confirm("新建会替换当前浏览器中的项目和版本。继续吗？")) return;
      loadProject(story);
      $("project-dialog").close();
    } finally { button.disabled = false; }
  });
});
$("export").addEventListener("click", () => safe(async () => {
  const story = current();
  if (!story) return;
  const file = await api("/api/export", {story}, true);
  const url = URL.createObjectURL(file);
  const link = node("a");
  link.href = url;
  link.download = "storyboard-v" + story.revision + ".zip";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 3000);
}));
$("render").addEventListener("click", () => safe(async () => {
  const button = $("render");
  if (button.disabled) return;
  const shot = state.shot, story = current(), request = ++state.requestId;
  const show = () => request === state.requestId && current() === story && state.shot === shot;
  const panel = $("render-output");
  button.disabled = true;
  panel.textContent = "正在提交 " + shot + "…";
  try {
    const {id} = await api("/api/render", {story, shot_id: shot});
    if (show()) panel.textContent = shot + " 已排队";
    for (let attempt = 0; attempt < 80; attempt++) {
      await new Promise((resolve) => setTimeout(resolve, 1500));
      const result = await api("/api/render/" + encodeURIComponent(id));
      if (result.state === "pending") continue;
      if (result.state === "error") throw new Error("ComfyUI 任务失败，请查看生成服务。");
      if (show()) {
        panel.textContent = result.media.length ? shot + " 生成完成" : shot + " 完成，工作流未返回可预览输出";
        for (const item of result.media) {
          const link = node("a", item.name);
          link.href = item.url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          panel.append(link);
        }
      }
      return;
    }
    if (show()) panel.textContent = "任务仍在运行，可在 ComfyUI 队列查看。";
  } finally { button.disabled = false; }
}));

safe(async () => {
  const [config, sample] = await Promise.all([api("/api/config"), api("/api/sample")]);
  state.config = config;
  try {
    const stored = JSON.parse(localStorage.getItem(storage));
    if (Array.isArray(stored) && stored.length) {
      await api("/api/validate", {story: stored.at(-1)});
      state.versions = stored;
    }
  } catch { /* The built-in sample is always available. */ }
  if (!state.versions.length) state.versions = [sample];
  state.view = state.versions.length - 1;
  if (!selectedShot()) state.shot = current().shots[0].id;
  state.elapsed = shotStart(state.shot);
  $("request").value = "第三镜的建筑和色调别动，保留关键帧，只把推进速度放慢一点。";
  draw();
});
