"use strict";

const $ = id => document.getElementById(id);
const dialog = document.querySelector("dialog");
const users = {1: "Alice", 2: "Bob", 3: "Morgan"};
const categories = ["3D Model", "Drawing", "Calculation", "Simulation", "Report"];
for (const select of [$("category"), $("filterCategory")]) {
  for (const category of categories) select.add(new Option(category, category));
  select.add(new Option("Custom…", "__custom__"));
}

function toggleCustom(select, input) {
  input.hidden = input.disabled = select.value !== "__custom__";
}
$("category").onchange = () => toggleCustom($("category"), $("custom"));
const actions = {edit: "Edited details", release: "Released revision", create: "Created artifact", checkout: "Checked out", checkin: "Checked in",
                 cancel: "Canceled check-out", force_unlock: "Forced unlock"};
const pageSize = 12;
let filters = new URLSearchParams();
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
  const headers = {"X-User-Id": $("user").value};
  if (method === "PATCH") headers["Content-Type"] = "application/json";
  const response = await fetch("/items" + path, {method, body, headers});
  if (!response.ok) {
    const {detail} = await response.json().catch(() => ({}));
    const reason = detail?.message || detail || "Request failed (" + response.status + ")";
    const ownerInfo = detail?.locked_by ? " · Checked out by " + users[detail.locked_by] : "";
    throw new Error(reason + ownerInfo);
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
  $("detail").hidden = $("empty").hidden = $("noMatches").hidden = true;
  try {
    const query = new URLSearchParams(filters);
    query.set("limit", pageSize + 1);
    query.set("offset", offset);
    const rows = await read("?" + query);
    if (current !== requestId) return;
    if (!rows.length && offset) {
      offset = 0;
      return load(id, notice);
    }
    const items = rows.slice(0, pageSize);
    selected = items.some(i => i.id === id) ? id : items[0]?.id;
    $("list").replaceChildren();
    $("pages").hidden = !offset && rows.length <= pageSize;
    $("prev").disabled = !offset;
    $("next").disabled = rows.length <= pageSize;
    $("page").textContent = "Page " + (offset / pageSize + 1);
    for (const item of items) {
      const row = button("", () => { activity = false; load(item.id); }, "row");
      row.setAttribute("aria-current", item.id === selected);
      const label = node("span");
      label.append(node("b", item.name), node("small", item.type + " · #" + item.id));
      const version = node("span", "v" + item.latest_version, "version");
      if (item.matching_versions.length) {
        version.textContent = "Latest v" + item.latest_version;
        const matches = item.matching_versions.map(n => "v" + n).join(", ");
        label.append(node("small", "Matched " + matches, "match"));
      }
      row.append(label, version);
      if (item.locked_by) row.append(node("small", status(item), "locked"));
      $("list").append(row);
    }
    const searching = !!filters.toString();
    $("resultCount").textContent = searching
      ? (items.length ? "Showing " + (offset + 1) + "–" + (offset + items.length) : "0 matches")
      : "Recent activity";
    if (!items.length) {
      $("list").append(node("p", searching ? "No results" : "No artifacts yet"));
      $(searching ? "noMatches" : "empty").hidden = false;
      return;
    }
    const item = await read("/" + selected);
    const events = activity ? await read("/" + selected + "/history") : null;
    if (current !== requestId) return;
    render(item, events, items.find(row => row.id === item.id).matching_versions);
    $("detail").hidden = false;
  } catch (error) {
    if (current === requestId) message("error", error.message + ". Refresh to retry.");
  }
}

function render(item, events, matches) {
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
      button("Edit details", () => openForm(item, true)),
      button("Cancel check-out", () => change(base + "/lock", "DELETE")));
  } else {
    controls.append(node("small", "Read only · Locked since " + date(item.locked_at)));
    if ($("user").value === "3") controls.append(button("Force unlock", () => {
      if (confirm("Remove " + users[item.locked_by] + "’s lock on " + item.name + "?"))
        change(base + "/lock", "DELETE");
    }, "danger"));
  }
  summary.append(controls);
  if (owner(item)) {
    const latest = item.versions[0];
    const guide = node("div", "", "checkoutGuide");
    guide.append(button("Download v" + latest.number, () => download(item.id, latest)),
      node("span", "Edit the file locally, then choose Check in to upload a new version. Cancel check-out only releases the lock."));
    summary.append(guide);
  }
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
    if (item.revisionable && item.versions.some(v => !v.revision)) {
      const hint = item.locked_by && !owner(item)
        ? "Only " + users[item.locked_by] + " can release a revision while this artifact is checked out."
        : "Check-in creates an unreleased version. Select Release revision to assign the next letter.";
      $("records").append(node("small", hint, "releaseHint"));
    }
    for (const v of item.versions) $("records").append(versionCard(item, v, matches.includes(v.number)));
  }
}

function versionCard(item, v, matched) {
  const card = node("article");
  const info = node("div");
  const size = v.size < 1024 ? v.size + " B" : (v.size / 1024).toFixed(1) + " KB";
  info.append(node("b", v.filename), node("small", [users[v.created_by], date(v.created_at), size].join(" · ")));
  if (v.comment) info.append(node("p", v.comment));
  const context = node("details");
  context.open = matched;
  if (matched) info.append(node("small", "Search match", "match"));
  context.append(node("summary", "Version details"));
  // Keep the original JSON spelling of numbers that exceed JS precision.
  const parameters = typeof v.parameters === "string" ? v.parameters : v.parameters_json;
  for (const [title, value] of [["Generation prompt", v.prompt], ["Parameters", parameters], ["SHA-256", v.sha256]]) {
    if (value != null) context.append(node("small", title),
      node("pre", value));
  }
  info.append(context);
  const buttons = node("div", "", "versionActions");
  buttons.append(button("Download", () => download(item.id, v)));
  if (v.revision) {
    info.prepend(node("span", "Rev " + v.revision, "badge revision"));
  } else if (item.revisionable) {
    info.prepend(node("span", "Unreleased", "badge busy revision"));
    const release = button("Release revision", () => {
      if (confirm("Release version " + v.number + " of " + item.name + "? This label is permanent."))
        change("/" + item.id + "/versions/" + v.number + "/release", "POST");
    });
    release.disabled = !!item.locked_by && !owner(item);
    buttons.append(release);
  }
  card.append(node("span", "v" + v.number, "version"), info, buttons);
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
  $("detail").inert = true;
  try {
    const response = await api(path, method, data);
    const result = await response.json();
    if (form) dialog.close();
    if (!path) clearFilters();
    offset = 0;
    activity = false;
    await load(result.id);
  } catch (error) {
    if (form) message("formError", error.message);
    await load(item, error.message);
  } finally {
    $("submit").disabled = $("close").disabled = $("user").disabled = false;
    $("detail").inert = false;
  }
}

function addField(key = "", value = "", container = $("fields")) {
  const pair = node("div", "", "pair");
  for (const title of ["Key", "Value"]) {
    const input = node("input");
    input.value = title === "Key" ? key : value;
    input.placeholder = title;
    input.setAttribute("aria-label", "Metadata " + title);
    pair.append(input);
  }
  pair.append(button("Remove", () => {
    pair.remove();
    if (container === $("metadataFilters")) applySearch();
  }));
  container.append(pair);
}

function openForm(item, editing = false) {
  const checkingIn = !!item && !editing;
  $("upload").reset();
  toggleCustom($("category"), $("custom"));
  message("formError");
  $("creation").hidden = $("creation").disabled = checkingIn;
  $("versionFields").hidden = $("versionFields").disabled = editing;
  $("typeField").hidden = $("upload").elements.namedItem("type").disabled = editing;
  $("categoryHelp").hidden = $("revisionField").hidden = editing;
  $("keep").hidden = !checkingIn;
  $("uploadHint").hidden = !checkingIn;
  if (checkingIn) {
    $("uploadHint").textContent = "Select your updated file. Earlier versions will remain available. Check-in releases the lock unless you keep it below.";
  }
  $("fields").replaceChildren();
  if (editing) {
    $("upload").elements.namedItem("name").value = item.name;
    for (const [key, value] of Object.entries(item.metadata)) addField(key, value);
  }
  if (!checkingIn && !$("fields").children.length) addField();
  $("title").textContent = editing ? "Edit details" : item ? "Check in · " + item.name : "New artifact";
  $("submit").textContent = editing ? "Save changes" : item ? "Check in" : "Create artifact";
  $("upload").onsubmit = event => {
    event.preventDefault();
    const data = new FormData(event.target);
    if (!checkingIn) {
      const fields = new Map();
      for (const row of $("fields").children) {
        const key = row.children[0].value.trim();
        const value = row.children[1].value;
        if (!key && !value) continue;
        if (!key || fields.has(key)) return message("formError", "Give each metadata field a unique key.");
        fields.set(key, value);
      }
      const metadata = Object.fromEntries(fields);
      if (editing) {
        const patch = {name: data.get("name"), metadata};
        return change("/" + item.id, "PATCH", JSON.stringify(patch));
      }
      if (!$("custom").disabled) data.set("type", $("custom").value.trim());
      data.set("metadata", JSON.stringify(metadata));
    }
    change(item ? "/" + item.id + "/versions" : "", "POST", data);
  };
  dialog.showModal();
}

let searchTimer;
function clearFilters() {
  clearTimeout(searchTimer);
  $("search").reset();
  toggleCustom($("filterCategory"), $("filterCustom"));
  $("metadataFilters").replaceChildren();
  setFilters(new URLSearchParams());
  $("filters").textContent = "Filters";
  offset = 0;
  activity = false;
}

for (const select of $("search").querySelectorAll("select:not(#filterCategory)")) {
  for (const [id, name] of Object.entries(users)) select.add(new Option(name, id));
}
$("filters").onclick = () => {
  const panel = $("filterPanel");
  panel.hidden = !panel.hidden;
  $("filters").setAttribute("aria-expanded", !panel.hidden);
};
$("addFilter").onclick = () => addField("", "", $("metadataFilters"));
$("clear").onclick = $("resetSearch").onclick = () => {
  clearFilters();
  load(null);
};
$("search").onsubmit = event => {
  event.preventDefault();
  applySearch();
};
$("search").oninput = event => {
  if (event.target.tagName === "SELECT") return;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(applySearch, 250);
};
$("search").onchange = event => {
  if (event.target.tagName !== "SELECT") return;
  toggleCustom($("filterCategory"), $("filterCustom"));
  applySearch();
};

function setFilters(query) {
  filters = query;
  const url = new URL(location.href);
  if (query.has("q")) url.searchParams.set("q", query.get("q"));
  else url.searchParams.delete("q");
  window.history.replaceState(null, "", url);
}

function applySearch() {
  clearTimeout(searchTimer);
  const query = new URLSearchParams();
  const data = new FormData($("search"));
  if (!$("filterCustom").disabled) data.set("type", $("filterCustom").value);
  for (const [key, value] of data) {
    if (value.trim()) query.set(key, value.trim());
  }
  for (const pair of $("metadataFilters").children) {
    const key = pair.children[0].value.trim();
    const value = pair.children[1].value;
    if (!key && !value) continue;
    if (!key || query.has("meta." + key)) return message("error", "Use a unique key for each metadata filter.");
    query.set("meta." + key, value);
  }
  setFilters(query);
  const count = Array.from(filters.keys()).length - Number(filters.has("q"));
  $("filters").textContent = count ? "Filters (" + count + ")" : "Filters";
  offset = 0;
  activity = false;
  load(null);
}

$("new").onclick = $("first").onclick = () => openForm(null);
$("add").onclick = () => addField();
$("close").onclick = () => dialog.close();
dialog.oncancel = event => { if ($("submit").disabled) event.preventDefault(); };
$("user").onchange = $("refresh").onclick = () => load();
$("prev").onclick = () => { offset -= pageSize; load(); };
$("next").onclick = () => { offset += pageSize; load(); };
$("versions").onclick = () => { activity = false; load(); };
$("history").onclick = () => { activity = true; load(); };
$("search").elements.q.value = new URLSearchParams(location.search).get("q") || "";
applySearch();
