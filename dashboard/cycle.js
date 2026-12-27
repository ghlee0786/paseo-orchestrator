// A segmented dial consumes each harness's ordered stages. No elapsed-time estimates.
function renderCycles(container, model, people, badge, offline) {
  const { stages, tracks } = model.cycle;
  const count = stages.length;
  const toPoint = (radius, angle) => {
    const radians = ((angle - 90) * Math.PI) / 180;
    return [90 + radius * Math.cos(radians), 90 + radius * Math.sin(radians)]
      .map((v) => v.toFixed(3))
      .join(" ");
  };
  const arc = (radius, a, b) =>
    "M" +
    toPoint(radius, a) +
    " A" +
    radius +
    " " +
    radius +
    " 0 " +
    (b - a > 180 ? 1 : 0) +
    " 1 " +
    toPoint(radius, b);
  const fraction = (idx) => (360 * idx) / count;

  function dial(accepted, state, moving) {
    let lines = "";
    for (let i = 0; i < count; i++) {
      const a = fraction(i) + 3,
        b = fraction(i + 1) - 3;
      const d = arc(70, a, b);
      const mode =
        i < accepted ? "is-done" : i === accepted ? "is-current" : "is-next";
      lines += '<path class="segment ' + mode + '" d="' + d + '"/>';
      if (i === accepted && state === "run") {
        lines += '<path class="spark" d="' + d + '" pathLength="100"/>';
      }
    }
    for (let i = 0; i < count * 4; i++) {
      const angle = fraction(i / 4);
      lines +=
        '<path class="tick" d="M' +
        toPoint(i % 4 === 0 ? 80 : 82, angle) +
        " L" +
        toPoint(85, angle) +
        '"/>';
    }
    if (accepted < count) {
      const angle = fraction(accepted + 0.5);
      const [x, y] = toPoint(54, angle).split(" ");
      lines +=
        '<circle class="pointer" cx="' + x + '" cy="' + y + '" r="3.3"/>';
      if (moving) {
        const a = fraction(accepted - 0.5);
        lines +=
          '<g class="handoff-orb" style="--start:' +
          a +
          "deg;--end:" +
          angle +
          'deg"><circle cx="90" cy="36" r="5"/></g>';
      }
    }
    const percent = Math.round((100 * accepted) / count);
    return (
      '<div class="dial" role="progressbar" aria-label="인수 완료 단계" aria-valuemin="0" aria-valuemax="' +
      count +
      '" aria-valuenow="' +
      accepted +
      '" aria-valuetext="' +
      count +
      "단계 중 " +
      accepted +
      '단계 인수">' +
      '<svg viewBox="0 0 180 180" aria-hidden="true">' +
      lines +
      "</svg>" +
      '<div class="dial-face"><strong>' +
      percent +
      "<small>%</small></strong><span>" +
      accepted +
      " / " +
      count +
      " 인수</span></div></div>"
    );
  }

  const previousFocus = container.contains(document.activeElement)
    ? document.activeElement.dataset?.track
    : undefined;
  container.innerHTML = tracks
    .map((track, i) => {
      const nodes = model.lanes[i][2];
      const prior = nodes.map(
        ([id, , forced]) => forced || people[id - 1].state,
      );
      // A disconnected worker keeps its last confirmed result. A missing signal is not completion.
      const known = nodes.map(
        ([id, , forced], j) =>
          forced ||
          (prior[j] === "off" ? people[id - 1].past.at(-2) : prior[j]),
      );
      const next = known.findIndex((s) => s !== "done");
      const finished = next < 0;
      const nodeIndex = finished ? nodes.length - 1 : next;
      const [id, title] = nodes[nodeIndex];
      const accepted = finished
        ? track.indices.at(-1) + 1
        : track.indices[nodeIndex];
      const complete = accepted === count;
      const state = complete ? "done" : finished ? "wait" : prior[nodeIndex];
      const moving =
        !offline &&
        state === "send" &&
        nodeIndex > 0 &&
        track.indices[nodeIndex - 1] !== accepted;
      const tone = state === "send" ? "run" : state;
      const short = (n) => String(n).padStart(2, "0");
      const label = complete
        ? "전체 인수 완료"
        : finished
          ? stages[accepted] + " 준비"
          : title;
      const stepLabels = stages
        .map(
          (stage, j) =>
            '<span class="' +
            (j < accepted
              ? "past-stage"
              : j === accepted
                ? "now-stage"
                : "future-stage") +
            '">' +
            (j < accepted ? "✓ " : "") +
            stage +
            "</span>",
        )
        .join('<i aria-hidden="true">›</i>');
      return (
        '<article class="cycle-item ' +
        tone +
        '" data-state="' +
        state +
        '">' +
        dial(accepted, state, moving) +
        '<div class="cycle-info"><div class="cycle-kicker">' +
        track.label +
        "</div>" +
        '<div class="cycle-title"><strong>' +
        label +
        "</strong>" +
        badge(state) +
        "</div>" +
        '<div class="stage-strip" aria-label="전체 순서">' +
        stepLabels +
        "</div>" +
        '<button type="button" data-track="' +
        i +
        '" data-open="' +
        id +
        '">' +
        short(id) +
        " " +
        people[id - 1].name +
        " ↗</button></div></article>"
      );
    })
    .join("");
  if (previousFocus !== undefined)
    container
      .querySelector('[data-track="' + previousFocus + '"]')
      ?.focus({ preventScroll: true });
}
