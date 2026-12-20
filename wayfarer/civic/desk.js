"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const panel = $("panel"), join = $("join"), token = $("token");
  const voyage = $("voyage");
  const changeForm = $("change-form"), forms = $("forms");
  let invitation = "", view = null, page = "Room", pending = null, timer;
  // Keep unfinished fields in this tab only, until travel or disconnect.
  const drafts = new Map();

  function add(parent, tag, text = "", cls = "") {
    const el = document.createElement(tag);
    el.className = cls;
    el.textContent = text;
    parent.append(el);
    return el;
  }
  function icon(name) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const use = document.createElementNS(svg.namespaceURI, "use");
    use.setAttribute("href", "#" + name);
    svg.setAttribute("class", "icon");
    svg.setAttribute("aria-hidden", "true");
    svg.append(use);
    return svg;
  }
  function button(parent, text, fn, cls = "quiet") {
    const b = add(parent, "button", text, cls);
    b.type = "button";
    b.onclick = fn;
    return b;
  }
  function action(parent, text, command, cls = "") {
    return button(parent, text, () => update(command), cls);
  }
  function tell(message, error = false) {
    clearTimeout(timer);
    $("notice").textContent = message;
    $("notice").className = error ? "error" : "";
    timer = setTimeout(() => { $("notice").textContent = ""; }, error ? 9000 : 3500);
  }
  function disconnect() {
    const present = view?.room || view?.chair;
    pending?.abort();
    pending = view = null;
    invitation = token.value = "";
    page = "Room";
    drafts.clear();
    appearance();
    panel.replaceChildren();
    voyage.replaceChildren();
    voyage.hidden = true;
    $("tabs").replaceChildren();
    for (const id of ["alias", "role", "where"]) $(id).textContent = "";
    $("welcome").prepend($("landscape"));
    $("desk").hidden = $("disconnect").hidden = true;
    $("private").hidden = $("welcome").hidden = false;
    $("desk").inert = join.inert = false;
    token.focus();
    tell(present ? "Disconnected. Your room or ADMIN seat stays as you left it." : "Disconnected.");
  }

  async function request(command, signal) {
    const headers = { Authorization: "Bearer " + invitation };
    const options = { headers, signal, cache: "no-store", redirect: "error", credentials: "omit" };
    if (command) {
      headers["Content-Type"] = "application/json";
      options.method = "POST";
      options.body = JSON.stringify({ rev: view.rev, key: crypto.randomUUID(), command });
    }
    const res = await fetch(command ? "/api/act" : "/api/view", options);
    const data = await res.json();
    if (!res.ok) throw Object.assign(new Error(data.error), { status: res.status });
    return data;
  }

  async function update(command, formKey) {
    if (pending) return;
    const ctrl = pending = new AbortController();
    const timeout = setTimeout(() => ctrl.abort(), 15000);
    const entering = !view;
    $("desk").inert = join.inert = true;
    tell(entering ? "Checking your invitation…" : "Updating…");
    try {
      let next, stale = false;
      try {
        next = await request(command, ctrl.signal);
      } catch (error) {
        if (error.status !== 409 || !command) throw error;
        stale = true;
        next = await request(null, ctrl.signal);
      }
      if (pending !== ctrl) return;
      if (!stale) drafts.delete(formKey);
      const moved = next.room !== view?.room || next.voyage?.consent !== view?.voyage?.consent
        || next.voyage?.status !== view?.voyage?.status;
      if (moved) {
        drafts.clear();
        forms.hidden = true;
        page = "Room";
      }
      view = next;
      draw(stale ? null : command?.op);
      tell(stale ? "The Commons changed. Refreshed without submitting. Check the new state and choose again."
        : entering ? "" : command ? "Action recorded." : "Up to date.", stale);
      if (entering || moved) window.scrollTo(0, 0);
    } catch (error) {
      if (pending !== ctrl) return;
      if (error.status === 401 || entering) disconnect();
      tell(error.status ? error.message : command
        ? "Couldn’t confirm this action. Refresh and check before trying again."
        : "Couldn’t reach the local pilot. Check the connection and try again.", true);
    } finally {
      clearTimeout(timeout);
      if (pending === ctrl) {
        pending = null;
        $("desk").inert = join.inert = false;
        if (entering) (view ? $("alias") : token).focus();
        else if (!forms.hidden && ["shift", "favorite", "hide-form"].includes(command?.op))
          forms.querySelector("input:checked").focus({ preventScroll: true });
      }
    }
  }

  // The command IDs come from the server view and retain their original types.
  function form(parent, key, command, fields, submit) {
    const root = add(parent, "form");
    root.autocomplete = "off";
    const inputs = {};
    for (const [name, label, options] of fields) {
      const select = Array.isArray(options);
      const wrap = add(root, "label", label);
      const el = inputs[name] = add(wrap, select ? "select" : options > 240 ? "textarea" : "input");
      el.required = true;
      el.name = name;
      if (select) {
        for (const {id, title} of options) el.add(new Option(audience(id) + " · " + title, id));
      } else {
        el.maxLength = options;
      }
      const draft = drafts.get(key)?.[name];
      if (draft !== undefined) el.value = draft;
    }
    const values = (trim = false) => Object.fromEntries(
      Object.entries(inputs).map(([name, el]) => [name, trim ? el.value.trim() : el.value]));
    root.oninput = () => drafts.set(key, values());
    const buttons = add(root, "div", "", "actions");
    const choices = typeof submit === "string" ? [[submit, {}]] : submit;
    for (const [title, extra] of choices) {
      const b = add(buttons, "button", title);
      b.type = "submit";
      b.extra = extra;
    }
    root.onsubmit = event => {
      event.preventDefault();
      const data = values(true);
      if (Object.values(data).some(v => !v)) return tell("Fill in each field first.", true);
      update({ ...command, ...data, ...event.submitter?.extra }, key);
    };
  }

  function card(parent, title, label = "") {
    const box = add(parent, "section", "", "sheet");
    if (label) add(box, "p", label, "eyebrow");
    add(box, "h2", title);
    return box;
  }
  function portrait(name) {
    const svg = icon("form-" + name.replaceAll(" ", "-"));
    svg.setAttribute("class", "portrait");
    return svg;
  }
  function appearance(avatar, op) {
    // A preview stays in this tab. Only an explicit action changes the host's record.
    const preview = forms.querySelector("input:checked")?.value;
    forms.replaceChildren();
    changeForm.replaceChildren();
    changeForm.hidden = !avatar;
    if (!avatar) forms.hidden = true;
    changeForm.setAttribute("aria-expanded", String(!forms.hidden));
    if (!avatar) return;
    const { current, main, visible, choices } = avatar;
    const admin = view.role === "operator";
    const away = view.voyage?.retreat?.private;
    changeForm.append(portrait(current));
    const name = add(changeForm, "span");
    add(name, "strong", current);
    add(name, "span", !visible ? "Hidden" : away ? "On return" : "Sharing on", "meta");
    add(changeForm, "span", forms.hidden ? "Change form" : "Close forms", "toggle");
    if (forms.hidden) return;

    const head = add(forms, "div", "", "actions");
    const summary = add(head, "div");
    add(summary, "h2", "Your form");
    add(summary, "p", "Current · " + current + " / Main · " + main, "meta");
    if (visible) action(head, "Hide my form", { op: "hide-form" }, "quiet");
    const verb = admin ? "Use " : "Show ";
    if (current !== main)
      action(head, verb + "favorite · " + main, { op: "shift", form: main }, "quiet");
    const sharing = admin ? "Only you see your form at the ADMIN desk."
      : "Choose Show to share your form and alias in your room" +
        (view.voyage ? " (at N3, only in your zone)" : "") + ". Sharing stays on until you hide the form, even after disconnecting.";
    add(forms, "p", sharing + " Your alias, home and role stay the same.", "hint");
    const grid = add(forms, "div", "", "shapes");
    grid.setAttribute("role", "radiogroup");
    grid.setAttribute("aria-label", "Preview a form");
    const controls = add(forms, "div", "", "actions");
    const use = button(controls, "", null, "");
    const favorite = button(controls, "Set as favorite", null);
    button(controls, "Done", () => changeForm.click(), "quiet done");
    function select(form) {
      use.textContent = verb + form;
      use.disabled = form === current && (visible || admin);
      use.onclick = () => update({ op: "shift", form });
      favorite.disabled = form === main;
      favorite.onclick = () => update({ op: "favorite", form });
    }
    const selected = op === "shift" || !choices.includes(preview) ? current : preview;
    for (const form of choices) {
      const label = add(grid, "label");
      const radio = add(label, "input");
      radio.type = "radio";
      radio.name = "appearance";
      radio.value = form;
      radio.checked = form === selected;
      radio.onchange = () => select(form);
      label.append(portrait(form));
      add(label, "span", form);
      if (form === main) add(label, "span", "★", "star").setAttribute("aria-hidden", "true");
    }
    select(selected);
    add(forms, "p", "Your favorite is your main form. Saving it leaves your current appearance and visibility unchanged.", "hint");
  }
  changeForm.onclick = () => {
    forms.hidden = !forms.hidden;
    appearance(view.avatar);
    if (forms.hidden) changeForm.focus();
    else forms.querySelector("input:checked").focus();
  };
  forms.onkeydown = event => {
    if (event.key === "Escape") changeForm.click();
  };

  // Only the server knows the edition clock. A refresh reads it without taking a turn.
  function voyageDesk(v) {
    const utc = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "medium", timeZone: "UTC" });
    const schedule = add(voyage, "div", "", "schedule");
    add(schedule, "p", "Archipelago · 72 hours", "eyebrow");
    const windowState = { waiting: "Waiting", open: "Open", closed: "Closed" };
    add(schedule, "strong", (v.mode === "rehearsal" ? "Rehearsal" : "Live edition") + " · " + windowState[v.status]);
    add(schedule, "p", utc.formatRange(v.start * 1000, v.end * 1000) + " UTC", "meta");
    const checks = add(voyage, "div", "", "checks");
    const gaps = v.gaps + (v.gaps === 1 ? " gap" : " gaps");
    add(checks, "strong", `5-min checks · ${v.observed} of 864 · ${gaps}`);
    const bar = add(checks, "progress");
    bar.max = 864;
    bar.value = v.observed;
    bar.setAttribute("aria-label", "Observed intervals");
    add(checks, "p", v.last == null ? "No observation yet" : "Last observed " + utc.format(v.last * 1000) + " UTC", "meta");

    if (v.status === "open" && view.role === "operator") return true;
    const consequence = "Withdrawing ends your participation for this edition. Earlier actions stay on record.";
    if (v.status === "open" && v.consent === "joined") {
      const leave = add(voyage, "details", "", "withdraw");
      add(leave, "summary", "Withdraw");
      add(leave, "p", "Use Exit room if you want to return later. " + consequence);
      action(leave, "Withdraw permanently", { op: "withdraw" }, "quiet");
      return true;
    }
    $("exit").hidden = true;
    $("where").textContent = v.consent === "withdrawn" ? "Withdrawn" : "Archipelago";
    if (v.status === "open" && v.consent === "pending") {
      const box = card(panel, "Choose whether to join", "Your invitation");
      add(box, "p", "Visit any room, explore the simulated ocean at N3 or sit out. Exit room lets you return later. Disconnect closes this tab’s connection.");
      add(box, "p", "Other visitors can read what you share. The host keeps actions and votes under your alias for replay. Leave out personal details.");
      add(box, "p", consequence);
      const controls = add(box, "div", "", "actions");
      action(controls, "Join the voyage", { op: "join" });
      action(controls, "Withdraw permanently", { op: "withdraw" }, "quiet");
    } else {
      const withdrawn = v.consent === "withdrawn";
      const waiting = v.status === "waiting";
      const title = withdrawn ? "You’ve withdrawn" : waiting ? "The voyage hasn’t started" : "The voyage has ended";
      const box = card(panel, title, "Read only");
      add(box, "p", withdrawn ? "Your invitation is closed for this edition. Earlier actions stay on record."
        : waiting ? "Refresh at the opening time to check again." : "The clock above shows the last recorded observations.");
    }
    return false;
  }
  function directory(parent) {
    if (view.role !== "operator") {
      const byAddress = add(parent, "div", "", "by-address");
      form(byAddress, "address", { op: "visit" },
        [["room", "Room ID or full address, including older addresses", 256]], "Go to room");
    }
    const list = add(parent, "div", "", "directory lobby");
    for (const room of view.rooms) {
      const current = room.id === view.room;
      const row = current || view.role === "operator" ? add(list, "div", "", "destination")
        : action(list, "", { op: "visit", room: room.id }, "destination");
      row.append(icon("pin"));
      const label = add(row, "span");
      add(label, "strong", room.title + (current ? " · Here" : ""));
      add(label, "span", room.address, "address");
      if (current) row.setAttribute("aria-current", "location");
      if (row.tagName === "BUTTON") row.append(icon("arrow"));
    }
  }
  function lobby() {
    const box = card(panel, "Choose a room");
    add(box, "p", `Start in ${view.rooms[0].title} or visit another room directly. ` +
      (view.role === "resident" ? "Once inside, you can also propose names, vote and contribute to shared work."
        : "Guests can talk and play. Voting and the workbench are for residents."));
    directory(box);
  }
  function retreat(parent, route) {
    const box = add(parent, "div", "", "route");
    const sign = add(box, "div");
    sign.append(icon("lock"));
    const address = add(sign, "div");
    add(address, "strong", route.title);
    add(address, "p", route.address);
    add(address, "p", route.id, "address");
    const note = route.private
      ? "Room chat and shared forms pause here. If sharing is on, your form shows again when you return."
      : "Only you have this path. Your host keeps each step for replay.";
    add(box, "p", note, "hint");
    const paths = add(box, "div", "", "actions");
    for (const path of route.paths)
      action(paths, "Walk to " + path.title, { op: "walk", to: path.id }).append(icon("arrow"));
  }
  function island(play, v, menu) {
    const report = add(play, "div", "", "soundings");
    add(report, "p", "Simulated ocean", "eyebrow");
    add(report, "p", v.ocean || "No reading yet.");
    add(play, "p", "You move independently of other visitors. Use Travel to visit another room. Each return starts at the lagoon.", "hint");
    const actions = add(play, "div", "", "actions");
    const writing = [];
    for (const choice of menu) {
      if (choice === "Plant a spore beacon" || choice === "Leave a field note")
        writing.push([choice, { choice }]);
      else
        action(actions, choice, { op: "participate", choice, text: "" }, "quiet");
    }
    if (writing.length) form(play, "island", { op: "participate" },
      [["text", "Beacon or field note · 1–240 characters", 240]], writing);
  }
  function room() {
    const { place } = view;
    const route = view.voyage?.retreat;
    if (route?.private) {
      const visit = card(panel, route.label, "Private path · N3");
      add(visit, "p", place.caption);
      retreat(visit, route);
      return;
    }
    const columns = add(panel, "div", "", "split");
    const play = card(columns, view.rooms.find(r => r.id === view.room).title, "Your room");
    add(play, "p", place.caption);
    if (place.lines.length) {
      const poem = add(play, "ol", "", "lines");
      for (const line of place.lines) add(poem, "li", line);
    }
    if (view.room === view.voyage?.island) {
      if (route) retreat(play, route);
      island(play, view.voyage, place.menu);
    } else if (view.room.endsWith("0000")) {
      button(play, "Explore rooms", () => switchTo("Travel"));
    } else if (!place.menu.length) {
      add(play, "p", "No move available. On a relay, wait for another person to play, then refresh.", "hint");
    } else if (view.room.endsWith("0001")) {
      form(play, "poetry", { op: "participate" }, [["text", "Poetry line · up to 16 words", 240]],
        place.menu.map(choice => [choice, { choice }]));
    } else {
      const options = add(play, "div", "", "actions");
      for (const choice of place.menu)
        action(options, choice, { op: "participate", choice, text: "" }, "quiet");
    }

    const talk = card(columns, "Room conversation");
    if (place.forms?.length) {
      const nearby = add(talk, "div");
      add(nearby, "p", "Forms shared here", "eyebrow");
      const list = add(nearby, "ul", "", "nearby");
      for (const { alias, form } of place.forms) {
        const item = add(list, "li");
        item.append(portrait(form));
        add(item, "span", alias + " · " + form);
      }
    }
    if (place.chat.length) {
      const chat = add(talk, "ol", "", "messages");
      for (const entry of place.chat) {
        const item = add(chat, "li");
        add(item, "strong", entry.alias);
        add(item, "span", entry.text);
      }
      chat.scrollTop = chat.scrollHeight;
    } else add(talk, "p", "No messages yet.", "hint");
    form(talk, "chat", { op: "say" }, [["text", "Message to the room", 1000]], "Send");
    add(talk, "p", "Recorded for replay. Refresh to see new replies.", "hint");
  }

  function badge(parent, status) {
    add(parent, "span", status, "status " + status);
  }
  function nameOf(items, id) {
    return items.find(item => item.id === id)?.title || id;
  }
  function audience(id) {
    return (id === "OW_001" ? "All residents" : "Home council") + " · " + id;
  }
  function votes() {
    const columns = add(panel, "div", "", "split narrow");
    const propose = card(columns, "Propose a name");
    add(propose, "p", "Everyone eligible must vote yes, including the proposer. One no or abstention closes the vote. A place’s new name appears to all visitors.");
    form(propose, "proposal", { op: "propose" },
      [["target", "Place", view.targets], ["title", "Proposed name", 72]], "Propose name");
    add(propose, "p", "Use English letters and digits with single spaces or hyphens between words.", "hint");
    const list = card(columns, "Naming votes");
    if (!view.proposals.length) add(list, "p", "No proposals yet.", "hint");
    for (const p of [...view.proposals].reverse()) {
      const item = add(list, "div", "", "item");
      add(item, "p", audience(p.target) + " · " + nameOf(view.targets, p.target), "meta");
      add(item, "h3", p.title);
      const count = add(item, "p", p.yes + " of " + p.total + " in favor · ");
      badge(count, p.status);
      if (p.can_vote) {
        const actions = add(item, "div", "", "actions");
        for (const vote of ["Yes", "No", "Abstain"])
          action(actions, vote, { op: "vote", proposal: p.id, vote: vote.toLowerCase() }, "quiet");
      }
    }
  }
  function fold(parent, label, key) {
    const details = add(parent, "details");
    details.open = drafts.has(key);
    add(details, "summary", label);
    return details;
  }
  function contribution(parent, brick, open) {
    const row = add(parent, "div", "", "brick");
    const byline = add(row, "p", brick.author + " · ", "meta");
    badge(byline, brick.status);
    add(row, "h4", brick.title);
    add(row, "p", brick.evidence);
    if (brick.reason) add(row, "p", "Review · " + brick.reason, "hint");
    if (open && brick.status === "pending" && brick.author !== view.alias) {
      const key = "review" + brick.id;
      form(fold(row, "Review brick", key), key, { op: "review", brick: brick.id },
        [["reason", "Reason for your decision", 500]],
        [["Accept", { verdict: "accept" }], ["Request revision", { verdict: "revise" }]]);
    }
  }
  function work() {
    const columns = add(panel, "div", "", "split narrow");
    const start = card(columns, "Start a cycle");
    add(start, "p", "Divide a project into blocks of work. Add a brick with evidence for each contribution. A different resident reviews it.");
    form(start, "cycle", { op: "cycle" },
      [["scope", "Scope", view.scopes], ["title", "Cycle title", 72]], "Start cycle");
    add(start, "p", "Reviews are final. Submit a new brick for a revision. Close a cycle once it has at least one brick and every brick has a review.", "hint");
    const list = add(columns, "div", "", "stack");
    if (!view.cycles.length) card(list, "No cycles yet");
    for (const cycle of [...view.cycles].reverse()) {
      const open = cycle.status === "open";
      const box = card(list, cycle.title, audience(cycle.scope) + " · " + nameOf(view.scopes, cycle.scope) + " · " + cycle.status);
      for (const block of cycle.blocks) {
        const part = add(box, "section", "", "item");
        add(part, "h3", block.title);
        for (const brick of block.bricks) contribution(part, brick, open);
        if (open) {
          const key = "brick" + block.id;
          form(fold(part, "Add brick", key), key, { op: "brick", block: block.id },
            [["title", "Brick title", 72], ["evidence", "Evidence", 1000]], "Submit brick");
        }
      }
      if (open) {
        form(box, "block" + cycle.id, { op: "block", cycle: cycle.id },
          [["title", "Block title", 72]], "Add block");
        const bricks = cycle.blocks.flatMap(block => block.bricks);
        if (bricks.length && bricks.every(b => b.status !== "pending"))
          action(box, "Close cycle", { op: "close", cycle: cycle.id }, "quiet");
      }
    }
  }
  function operator() {
    const box = card(panel, "ADMIN console", view.chair ? "On duty" : "Off duty");
    add(box, "p", view.place.caption);
    const controls = add(box, "div", "", "actions");
    if (view.chair) {
      action(controls, "Stand down", { op: "stand" }, "quiet");
      if (!view.rooms.some(room => room.id === "OW_001_01_0007"))
        action(controls, "Open carillon room", { op: "found" });
    } else action(controls, "Take the chair", { op: "take" });
    add(box, "p", "Stand down before disconnecting to release the chair. Use a separate invitation to visit as a participant.", "hint");
    const link = add(box, "a", "Preview the approved baseline directory (local JSON)");
    link.href = "/public.json";
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    directory(card(panel, "Current room addresses"));
  }
  function switchTo(name) {
    page = name;
    draw();
    const heading = panel.querySelector("h2");
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
  }
  function draw(op) {
    $("welcome").hidden = $("private").hidden = true;
    $("desk").hidden = $("disconnect").hidden = false;
    $("banner").prepend($("landscape"));
    $("role").textContent = view.role + " · Revision " + view.rev;
    $("alias").textContent = view.alias;
    $("where").textContent = view.role === "operator" ? "Private pilot" :
      view.room ? nameOf(view.rooms, view.room) : "Outside the rooms";
    if (view.voyage?.zone && view.room === view.voyage.island)
      $("where").textContent += " · " + (view.voyage.retreat?.label || view.voyage.zone.replaceAll("_", " "));
    $("exit").hidden = !view.room || view.role === "operator";
    $("tabs").replaceChildren();
    panel.replaceChildren();
    voyage.replaceChildren();
    voyage.hidden = !view.voyage;
    appearance(view.avatar, op);
    if (view.voyage && !voyageDesk(view.voyage)) return;
    if (view.role === "operator") return operator();
    if (!view.room) return lobby();

    const tabs = { Room: ["chat", room], Travel: ["travel", () => directory(card(panel, "Visit another room"))] };
    if (view.role === "resident") {
      tabs.Votes = ["ballot", votes];
      tabs.Workbench = ["build", work];
    }
    for (const [name, [symbol]] of Object.entries(tabs)) {
      const tab = button($("tabs"), name, () => switchTo(name));
      tab.prepend(icon(symbol));
      if (name === page) tab.setAttribute("aria-current", "page");
    }
    tabs[page][1]();
  }

  $("refresh").onclick = () => update();
  $("exit").onclick = () => update({ op: "exit" });
  $("disconnect").onclick = disconnect;
  window.addEventListener("pagehide", disconnect);
  join.onsubmit = event => {
    event.preventDefault();
    if (pending) return;
    invitation = token.value.trim();
    token.value = "";
    if (!invitation) return tell("Enter the invitation from your host.", true);
    update();
  };
  join.querySelector("button").disabled = false;
})();
