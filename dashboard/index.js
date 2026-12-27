(() => {
  const app = document.getElementById("po-console");
  const q = (s) => app.querySelector(s);
  const $ = (name) => q("#po-" + name);
  const hosts = ["This Computer", "Gram"];
  const labels = {
    run: "작업 중",
    wait: "선행 대기",
    hold: "권한 대기",
    check: "검토 대기",
    done: "인수 완료",
    idle: "유휴",
    off: "연결 끊김",
    send: "인계 중",
  };
  const icons = {
    wait: "◷",
    hold: "Ⅱ",
    check: "◇",
    done: "✓",
    idle: "–",
    off: "×",
    send: "→",
  };
  const signals =
    '<span class="eq" aria-hidden="true"><i></i><i></i><i></i></span>';
  const status = (k) =>
    '<span class="state ' +
    (k === "send" ? "run" : k) +
    '">' +
    (k === "run" ? signals : '<i aria-hidden="true">' + icons[k] + "</i>") +
    labels[k] +
    "</span>";
  for (const [value, item] of Object.entries(library))
    $("module").add(new Option(item.name, value));
  const firstModule = Object.keys(library)[0];
  let mod = firstModule,
    phase = 0,
    offline = false,
    timer = null,
    playing = false,
    pane = 0,
    direct = false,
    confirming = false;
  const data = () => library[mod],
    id = (n) => String(n).padStart(2, "0");
  const stash = {},
    drafts = {};
  const historyKeys = {
    i: "idle",
    h: "hold",
    r: "run",
    w: "wait",
    c: "check",
    d: "done",
    o: "off",
    s: "send",
  };
  function people() {
    const ps = data().people.map((p, i) => ({
      host: p[0],
      name: p[1],
      unit: p[2],
      state: p[3],
      task: p[4],
      past: p[5].split("").map((c) => historyKeys[c]),
      n: i + 1,
    }));
    for (let j = 1; j <= phase; j++)
      for (const [ix, change] of Object.entries(data().phases[j][3])) {
        const r = ps[Number(ix) - 1];
        r.state = change[0];
        r.task = change[1];
        r.past = r.past.slice(1).concat(r.state);
      }
    if (!playing && phase > 0) {
      for (const p of ps)
        if (p.state === "send") {
          p.state = "wait";
          p.task = "인계 중단 · 수신 확인 필요";
          p.past[p.past.length - 1] = "wait";
        }
    }
    if (offline)
      for (const p of ps)
        if (p.host === 1) {
          p.state = "off";
          p.past = p.past.slice(1).concat("off");
          p.task = "마지막 기록 · " + p.task;
        } else if (p.state === "send") {
          p.state = "wait";
          p.task = "수신 확인 대기";
        }
    return ps;
  }
  function logView() {
    const history = [...data().history],
      updates = data().updates;
    history.push(...updates.slice(0, phase));
    if (offline) history.push(["off", "Gram", "연결 끊김 · 상태 갱신 중단"]);
    return (
      '<div class="journal"><div class="line"><h3>최근 이벤트</h3><span class="tiny">두 기기 통합 · 최신순</span></div>' +
      history
        .slice(-4)
        .reverse()
        .map(
          ([s, n, t], i) =>
            '<p class="' +
            (i === 0 ? "blink" : "") +
            '"><i class="dot ' +
            (s === "send" ? "run" : s) +
            '"></i><span class="num">' +
            n +
            "</span><span>" +
            t +
            "</span></p>",
        )
        .join("") +
      "</div>"
    );
  }
  function paint(eventReceived = false) {
    const rows = people(),
      ph = data().phases[phase],
      old = q(".stats").querySelectorAll("b");
    renderCycles(
      q(".cycle-overview"),
      data(),
      rows,
      status,
      offline || !eventReceived,
    );
    const counts = [
      ["등록 패널", rows.length],
      ["작업 중", rows.filter((p) => p.state === "run").length],
      ["선행 대기", rows.filter((p) => p.state === "wait").length],
      [
        "확인 필요",
        rows.filter((p) => ["hold", "check"].includes(p.state)).length,
      ],
      ["연결 끊김", rows.filter((p) => p.state === "off").length],
    ];
    q(".stats").innerHTML = counts
      .map(
        ([t, n], i) =>
          '<div class="stat"><b class="' +
          (old[i] && old[i].textContent !== String(n) ? "blink" : "") +
          '" style="color:' +
          (i === 1
            ? "var(--green)"
            : (i === 3 || i === 4) && n
              ? "var(--orange)"
              : "var(--text)") +
          '">' +
          n +
          "</b><small>" +
          t +
          "</small></div>",
      )
      .join("");
    $("cases").textContent =
      data().lanes.length +
      "건 · " +
      new Set(rows.map((p) => p.unit)).size +
      "개 부서";
    $("link").textContent = offline ? "Gram 재연결" : "Gram 끊김 시험";
    $("link").setAttribute("aria-pressed", offline);
    $("play").disabled = offline || playing;
    $("play").textContent = playing
      ? "인계 재생 중"
      : phase > 0
        ? "↻ 다시 재생"
        : "▶ 인계 재생";
    q(".canvas").innerHTML = data()
      .lanes.map(([name, caseId, nodes], li) => {
        let markup = "";
        nodes.forEach(([ix, title, force], i) => {
          const p = rows[ix - 1],
            st = p.state === "off" ? "off" : force || p.state;
          if (i > 0) {
            const prev = nodes[i - 1],
              prevRow = rows[prev[0] - 1],
              prevSt =
                prevRow.state === "off" ? "off" : prev[2] || prevRow.state;
            const transfer =
              eventReceived &&
              !offline &&
              ph[4] &&
              ph[4][0] === li &&
              ph[4][1] === i - 1;
            markup +=
              '<div class="wire ' +
              (transfer
                ? "transfer"
                : prevSt === "done" && st !== "off"
                  ? "past"
                  : "") +
              '" aria-hidden="true"><i></i></div>';
          }
          markup +=
            '<button type="button" data-open="' +
            ix +
            '" class="node ' +
            st +
            '" aria-label="' +
            title +
            " · " +
            labels[st] +
            " · " +
            p.name +
            ' 대화로 이동"><span class="tiny">' +
            id(ix) +
            " · " +
            (p.host ? "Gram" : "PC") +
            " <span>↗</span></span><b>" +
            title +
            "</b>" +
            status(st) +
            "</button>";
        });
        return (
          '<div class="track"><div class="lane"><b>' +
          name +
          "</b><span>" +
          caseId +
          '</span></div><div class="lineup">' +
          markup +
          "</div></div>"
        );
      })
      .join("");
    q(".note").innerHTML = offline
      ? '<b class="hold">연결 확인</b><span>Gram 상태를 확인할 수 없습니다. 마지막 기록을 보존하고 새 인계를 중지했습니다.</span>'
      : '<b class="' +
        (ph[0] === "send" ? "run" : ph[0]) +
        '">' +
        labels[ph[0]] +
        "</b><span>" +
        ph[1] +
        '</span><button type="button" data-open="' +
        ph[2] +
        '">' +
        id(ph[2]) +
        " 이동 ↗</button>";
    if (!offline && !playing && ph[0] === "send") {
      q(".note").innerHTML =
        '<b class="hold">수신 확인 필요</b><span>연결이 복구됐습니다. 전송 결과가 확인될 때까지 새 인계를 보류합니다.</span>';
    }
    q(".devices").innerHTML = hosts
      .map((h, k) => {
        const list = rows.filter((p) => p.host === k),
          count = list.filter((p) => p.state === "run").length;
        return (
          '<section class="device"><div class="head"><div class="line"><i class="light ' +
          (offline && k ? "lost" : "") +
          '"></i><h3>' +
          h +
          '</h3></div><span class="tiny">등록 ' +
          list.length +
          " · " +
          (offline && k ? "연결 끊김" : "작업 중 " + count) +
          "</span></div>" +
          list
            .map(
              (p) =>
                '<button class="member" type="button" data-open="' +
                p.n +
                '" aria-label="' +
                id(p.n) +
                " " +
                p.name +
                " " +
                labels[p.state] +
                " " +
                p.task +
                ' 대화 이동"><small>' +
                id(p.n) +
                "</small><span><b>" +
                p.name +
                '</b><span class="task">' +
                p.task +
                '</span></span><span class="tail">' +
                status(p.state) +
                '<span class="stripes" aria-hidden="true">' +
                p.past.map((s) => '<i class="' + s + '"></i>').join("") +
                '</span></span><span class="chev">↗</span></button>',
            )
            .join("") +
          (k === hosts.length - 1 && data().history ? logView() : "") +
          "</section>"
        );
      })
      .join("");
    if (pane) {
      updateContext();
      destination();
    }
  }
  function updateContext() {
    const r = people()[pane - 1];
    if (!r) return;
    q(".context").innerHTML =
      '<div class="line"><h2>' +
      id(pane) +
      " " +
      r.name +
      "</h2>" +
      status(r.state) +
      '</div><div class="tiny">' +
      hosts[r.host] +
      "　/　" +
      r.unit +
      '</div><p style="margin-top:6px">' +
      r.task +
      "</p>";
  }
  function stop() {
    clearTimeout(timer);
    playing = false;
  }
  function play() {
    stop();
    phase = 0;
    playing = true;
    paint();
    const step = () => {
      phase++;
      if (phase === data().phases.length - 1) playing = false;
      paint(true);
      if (playing) timer = setTimeout(step, 1750);
    };
    timer = setTimeout(step, 650);
  }
  const key = () => mod + "-" + pane;
  function setModule(v) {
    $("message").value = "";
    q(".chat").replaceChildren();
    q(".receipt").replaceChildren();
    q(".warnbox").hidden = true;
    stop();
    mod = Object.hasOwn(library, v) ? v : firstModule;
    $("module").value = mod;
    phase = 0;
    offline = false;
    pane = 0;
    $("chat").hidden = true;
    $("home").hidden = false;
    paint();
  }
  function destination() {
    const r = people()[pane - 1],
      lead = data().lead,
      n = direct ? pane : lead;
    q(".dest").textContent =
      "받는 사람　" +
      id(n) +
      " " +
      people()[n - 1].name +
      (direct ? " · 이번 한 번" : " · 기본");
    q(".dest").classList.toggle("direct", direct);
    $("direct").hidden = pane === lead;
    $("direct").textContent = direct ? "총괄로 변경" : "이 담당자에게 직접";
    $("direct").disabled = confirming || r.state === "off";
    $("send").textContent = direct ? "수신자 확인" : "총괄에게 보내기";
    $("send").disabled =
      confirming ||
      !$("message").value.trim() ||
      people()[n - 1].state === "off";
    $("message").readOnly = confirming;
    q(".warnbox").hidden = !confirming;
    $("question").textContent = id(pane) + " " + r.name + "에게만 보낼까요?";
  }
  function appendMessage(t, from) {
    const article = document.createElement("article"),
      label = document.createElement("small");
    article.className = "me";
    label.textContent = "모의 수신 · " + from;
    article.append(label, document.createTextNode(t));
    q(".chat").appendChild(article);
  }
  function open(n) {
    pane = n;
    direct = false;
    confirming = false;
    $("home").hidden = true;
    $("chat").hidden = false;
    updateContext();
    q(".receipt").replaceChildren();
    q(".chat").innerHTML =
      "<article><small>대화 이동 미리보기</small>" +
      (n === data().lead
        ? "이 대화에서 전체 업무를 지시합니다."
        : "여기서 작성해도 기본 수신자는 총괄입니다. 담당자에게만 보내려면 직접 전송을 선택하세요.") +
      "</article>";
    for (const m of stash[key()] || []) appendMessage(m.text, m.from);
    $("message").value = drafts[key()] || "";
    destination();
    $("message").focus({ preventScroll: true });
    $("chat").scrollIntoView({ block: "nearest" });
  }
  function send(approved = false) {
    if (confirming && !approved) return;
    const text = $("message").value.trim();
    if (
      !text ||
      !pane ||
      people()[(direct ? pane : data().lead) - 1].state === "off"
    )
      return;
    if (direct && !confirming) {
      confirming = true;
      destination();
      $("cancel").focus({ preventScroll: true });
      return;
    }
    const to = direct ? pane : data().lead;
    const from = id(pane) + " " + people()[pane - 1].name + "에서 작성";
    const k = mod + "-" + to;
    (stash[k] ??= []).push({ text, from });
    if (to === pane) appendMessage(text, from);
    q(".receipt").textContent =
      "모의 전송 완료 · " +
      id(to) +
      " " +
      people()[to - 1].name +
      " 한 곳으로만 전달했습니다. ";
    if (to !== pane) {
      const b = document.createElement("button");
      b.type = "button";
      b.dataset.open = to;
      b.textContent = "총괄에서 확인 ↗";
      q(".receipt").appendChild(b);
    }
    $("message").value = "";
    drafts[key()] = "";
    confirming = false;
    direct = false;
    destination();
  }
  app.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-open]");
    if (btn) open(Number(btn.dataset.open));
  });
  $("module").onchange = () => {
    setModule($("module").value);
  };
  $("play").onclick = play;
  $("link").onclick = () => {
    stop();
    offline = !offline;
    // A connection loss cannot undo evidence already accepted in this attempt.
    // Pending handoffs remain unconfirmed until replay is explicitly restarted.
    paint();
  };
  $("back").onclick = () => {
    const id = pane;
    pane = 0;
    $("chat").hidden = true;
    $("home").hidden = false;
    q('.member[data-open="' + id + '"]')?.focus({ preventScroll: true });
  };
  $("direct").onclick = () => {
    direct = !direct;
    destination();
  };
  $("message").oninput = () => {
    drafts[key()] = $("message").value;
    destination();
  };
  $("message").onkeydown = (e) => {
    if (e.key !== "Enter" || e.shiftKey || e.isComposing || e.keyCode === 229)
      return;
    e.preventDefault();
    if (!e.repeat && !confirming) send();
  };
  $("send").onclick = () => send();
  $("confirm").onclick = () => {
    if (confirming && direct) send(true);
  };
  $("cancel").onclick = () => {
    direct = false;
    confirming = false;
    destination();
    $("message").focus();
  };
  setModule(firstModule);
})();
