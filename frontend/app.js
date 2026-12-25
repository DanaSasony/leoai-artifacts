"use strict";

const $ = id => document.getElementById(id);
const dialog = document.querySelector("dialog");
const users = {1: "Alice", 2: "Bob", 3: "Morgan"};
const types = new Set(["3D Model", "Drawing", "Calculation", "Simulation", "Report"]);
const actions = {create: "Created artifact", checkout: "Checked out", checkin: "Checked in",
                 cancel: "Canceled check-out", force_unlock: "Forced unlock"};
const pageSize = 12;
let offset = 0;
let selected = null;
let activity = false;
let requestId = 0;

function node(tag, text, className) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (className) el.className = className;
  return el;
}

function button(text, handler, style) {
  const el = node("button", text, style);
  el.type = "button";
  el.onclick = handler;
  return el;
}

function message(id, text = "") {
  $(id).textContent = text;
  $(id).hidden = !text;
}

async function api(path, method = "GET", body) {
  const response = await fetch("/items" + path, {
    method, body, headers: {"X-User-Id": $("user").value}
  });
  if (!response.ok) {
    const {detail} = await response.json().catch(() => ({}));
    const reason = detail?.locked_by ? "Checked out by " + users[detail.locked_by]
      : detail?.message || detail || "Request failed (" + response.status + ")";
    throw new Error(reason);
  }
  return response;
}

const read = async path => (await api(path)).json();
const date = value => new Date(value.replace(" ", "T") + "Z").toLocaleString();
const owner = item => item.locked_by === Number($("user").value);
function status(item) {
  if (!item.locked_by) return "Available";
  return "Checked out by " + (owner(item) ? "you" : users[item.locked_by]);
}

async function load(id = selected, notice = "") {
  const current = ++requestId;
  message("error", notice);
  $("detail").hidden = $("empty").hidden = true;
  try {
    const rows = await read("?limit=" + (pageSize + 1) + "&offset=" + offset);
    if (current !== requestId) return;
    const items = rows.slice(0, pageSize);
    selected = items.some(i => i.id === id) ? id : items[0]?.id;
    $("list").replaceChildren();
    $("pages").hidden = !offset && rows.length <= pageSize;
    $("prev").disabled = !offset;
    $("next").disabled = rows.length <= pageSize;
    $("page").textContent = "Page " + (offset / pageSize + 1);
    for (const item of items) {
      types.add(item.type);
      const row = button("", () => { activity = false; load(item.id); }, "row");
      row.setAttribute("aria-current", item.id === selected);
      const label = node("span");
      label.append(node("b", item.name), node("small", item.type + " · #" + item.id));
      const version = node("span", "v" + item.latest_version, "version");
      row.append(label, version);
      if (item.locked_by) row.append(node("small", status(item), "locked"));
      $("list").append(row);
    }
    if (!items.length) {
      $("list").append(node("p", "No artifacts yet"));
      $("empty").hidden = false;
      return;
    }
    const item = await read("/" + selected);
    const events = activity ? await read("/" + selected + "/history") : null;
    if (current !== requestId) return;
    render(item, events);
    $("detail").hidden = false;
  } catch (error) {
    if (current === requestId) message("error", error.message + ". Refresh to retry.");
  }
}

function render(item, events) {
  const summary = $("summary");
  const line = node("div", "", "line");
  line.append(node("small", item.type + "  ·  #" + item.id),
              node("span", status(item), "badge " + (item.locked_by ? "busy" : "")));
  summary.replaceChildren(line, node("h2", item.name),
    node("small", "Created by " + users[item.created_by] + " · " + date(item.created_at)
      + (item.revisionable ? " · Revisionable" : "")));
  const metadata = node("dl");
  for (const [key, value] of Object.entries(item.metadata)) {
    metadata.append(node("dt", key), node("dd", value));
  }
  if (metadata.children.length) summary.append(metadata);
  const controls = node("div", "", "controls");
  const base = "/" + item.id;
  if (!item.locked_by) {
    controls.append(button("Check out", () => change(base + "/checkout", "POST"), "primary"));
  } else if (owner(item)) {
    controls.append(button("Check in", () => openForm(item), "primary"),
      button("Cancel check-out", () => change(base + "/lock", "DELETE")));
  } else {
    controls.append(node("small", "Read only · Locked since " + date(item.locked_at)));
    if ($("user").value === "3") controls.append(button("Force unlock", () => {
      if (confirm("Remove " + users[item.locked_by] + "’s lock on " + item.name + "?"))
        change(base + "/lock", "DELETE");
    }, "danger"));
  }
  summary.append(controls);
  $("versions").textContent = "Versions (" + item.versions.length + ")";
  $("versions").setAttribute("aria-pressed", !events);
  $("history").setAttribute("aria-pressed", !!events);
  $("records").replaceChildren();
  if (events) {
    for (const event of events.reverse()) {
      const line = node("div", "", "event");
      line.append(node("b", actions[event.action] || event.action),
        node("small", users[event.user_id] + " · " + date(event.created_at)));
      $("records").append(line);
    }
  } else {
    for (const v of item.versions) $("records").append(versionCard(item.id, v));
  }
}

function versionCard(id, v) {
  const card = node("article");
  const info = node("div");
  const size = v.size < 1024 ? v.size + " B" : (v.size / 1024).toFixed(1) + " KB";
  info.append(node("b", v.filename), node("small", [users[v.created_by], date(v.created_at), size].join(" · ")));
  if (v.comment) info.append(node("p", v.comment));
  const context = node("details");
  context.append(node("summary", "Version details"));
  for (const [title, value] of [["Generation prompt", v.prompt], ["Parameters", v.parameters], ["SHA-256", v.sha256]]) {
    if (value != null) context.append(node("small", title),
      node("pre", typeof value === "string" ? value : JSON.stringify(value, null, 2)));
  }
  info.append(context);
  card.append(node("span", "v" + v.number, "version"), info,
    button("Download", () => download(id, v)));
  return card;
}

async function download(id, version) {
  try {
    const response = await api("/" + id + "/versions/" + version.number + "/file");
    const link = node("a");
    link.href = URL.createObjectURL(await response.blob());
    link.download = version.filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  } catch (error) { message("error", error.message); }
}

async function change(path, method, data) {
  const form = dialog.open;
  const item = selected;
  $("submit").disabled = $("close").disabled = $("user").disabled = true;
  $("summary").inert = true;
  try {
    const response = await api(path, method, data);
    const result = await response.json();
    if (form) dialog.close();
    offset = 0;
    activity = false;
    await load(result.id);
  } catch (error) {
    if (form) message("formError", error.message);
    await load(item, error.message);
  } finally {
    $("submit").disabled = $("close").disabled = $("user").disabled = false;
    $("summary").inert = false;
  }
}

function addField() {
  const pair = node("div", "", "pair");
  for (const title of ["Key", "Value"]) {
    const input = node("input");
    input.placeholder = title;
    input.setAttribute("aria-label", "Metadata " + title);
    pair.append(input);
  }
  pair.append(button("Remove", () => pair.remove()));
  $("fields").append(pair);
}

function openForm(item) {
  $("upload").reset();
  message("formError");
  $("creation").hidden = $("creation").disabled = !!item;
  $("keep").hidden = !item;
  $("fields").replaceChildren();
  if (!item) addField();
  $("types").replaceChildren(...Array.from(types, type => new Option(type, type)));
  $("title").textContent = item ? "Check in · " + item.name : "New artifact";
  $("submit").textContent = item ? "Check in" : "Create artifact";
  $("upload").onsubmit = event => {
    event.preventDefault();
    const data = new FormData(event.target);
    if (!item) {
      const fields = new Map();
      for (const row of $("fields").children) {
        const key = row.children[0].value.trim();
        const value = row.children[1].value;
        if (!key && !value) continue;
        if (!key || fields.has(key)) return message("formError", "Give each metadata field a unique key.");
        fields.set(key, value);
      }
      data.set("metadata", JSON.stringify(Object.fromEntries(fields)));
    }
    change(item ? "/" + item.id + "/versions" : "", "POST", data);
  };
  dialog.showModal();
}

$("new").onclick = $("first").onclick = () => openForm(null);
$("add").onclick = addField;
$("close").onclick = () => dialog.close();
dialog.oncancel = event => { if ($("submit").disabled) event.preventDefault(); };
$("user").onchange = $("refresh").onclick = () => load();
$("prev").onclick = () => { offset -= pageSize; load(); };
$("next").onclick = () => { offset += pageSize; load(); };
$("versions").onclick = () => { activity = false; load(); };
$("history").onclick = () => { activity = true; load(); };
load();
