(() => {
  const el = document.getElementById("paseo-pane-brief");
  const q = (s) => el.querySelector(s);
  const rows = [
    [
      "대표이사실",
      "제작 총괄",
      "work",
      "제작 우선순위 조정",
      "두 편의 납기와 검수 일정을 대조하고 있습니다.",
      "응답 중",
      "14:31",
      "선행 조건이 없는 편집 건부터 배정",
      "일정 초안 저장",
      [1, 2, 3],
    ],
    [
      "대표이사실",
      "원장관리",
      "wait",
      "인수 기록 정리",
      "의사결정 담당자가 대안을 비교하고 있습니다.",
      "유휴",
      "14:26",
      "03의 판단 근거가 제출되면 원장에 반영",
      "선행 대기 기록 저장",
      [1, 3, 2],
    ],
    [
      "대표이사실",
      "의사결정",
      "work",
      "소재 대안 비교",
      "사용 가능한 대안 2건의 제작 난도를 비교 중입니다.",
      "도구 실행 중",
      "14:31",
      "추천안과 보류 사유를 총괄에게 제출",
      "후보 두 건 비교 시작",
      [1, 3, 2],
    ],
    [
      "영상제작부",
      "영상 편집",
      "work",
      "승인본 컷 편집",
      "별도 제작 건의 편집 프로젝트에서 타임라인을 확인했습니다.",
      "도구 실행 중",
      "14:30",
      "초안 내보내기 후 독립 검수 요청",
      "원본 타임라인 배치 확인",
      [4, 6, 8],
    ],
    [
      "영상제작부",
      "전용 편집",
      "idle",
      "추가 배정 없음",
      "전용 편집 건이 들어오면 작업을 시작합니다.",
      "유휴",
      "14:12",
      "현재 조치 없음",
      "이전 편집 건 인수 완료",
      [5],
    ],
    [
      "품질감사실",
      "품질 감사",
      "wait",
      "편집본 사전 점검",
      "04에서 초안을 내보내기 전입니다.",
      "유휴",
      "14:24",
      "초안 인수 후 프레임과 자막 확인",
      "초안 대기 등록",
      [4, 6, 8],
    ],
    [
      "품질감사실",
      "검수 지원",
      "done",
      "자막 대조표 정리",
      "이전 편의 자막 검토 근거가 인수됐습니다.",
      "유휴",
      "14:17",
      "추가 조치 없음",
      "검토 근거 인수 완료",
      [7],
    ],
    [
      "품질감사실",
      "출력 독립검수",
      "wait",
      "최종본 싱크 확인",
      "사전 점검이 완료되어야 출력 파일을 검사할 수 있습니다.",
      "유휴",
      "14:24",
      "06의 사전 점검 결과 확인",
      "사전 점검 대기 등록",
      [4, 6, 8],
    ],
    [
      "시장조사부",
      "동물 채널 조사",
      "action",
      "원본 후보 3건의 출처 확인",
      "세 번째 원본을 열려면 그램에서 접근 권한을 확인해야 합니다.",
      "권한 응답 대기",
      "14:20",
      "그램에서 접근 권한 확인 후 3번 후보부터 재개",
      "권한 요청 감지 · 진행 보류",
      [9, 11, 12],
    ],
    [
      "시장조사부",
      "여성 소재 조사",
      "done",
      "레퍼런스 목록 검증",
      "제출된 참고 자료 5건을 인수했습니다.",
      "유휴",
      "14:27",
      "추가 조치 없음",
      "조사 근거 인수 완료",
      [10],
    ],
    [
      "소재편성부",
      "원본 선정",
      "wait",
      "원본 중복 대조",
      "09가 조사 중인 세 번째 원본의 출처가 필요합니다.",
      "유휴",
      "14:21",
      "출처가 검증되면 원본 촬영본 대조",
      "09의 출처 근거 대기",
      [9, 11, 12],
    ],
    [
      "콘텐츠기획부",
      "일본어 콘티",
      "wait",
      "장면별 콘티 작성",
      "11에서 원본 확정 후 콘티 작업이 가능합니다.",
      "유휴",
      "14:22",
      "원본 선정 결과 인수 후 장면 구성",
      "11의 원본 선정 대기",
      [9, 11, 12],
    ],
    [
      "성과분석부",
      "성과 분석",
      "review",
      "지난주 시청 지속 시간 분석",
      "보고서 제출이 끝났습니다. 총괄의 인수는 아직입니다.",
      "유휴",
      "14:29",
      "01에서 집계 기간과 근거 확인",
      "성과 보고서 제출",
      [13, 1],
    ],
  ];
  const groups = {
    work: ["●", "진행 중"],
    action: ["!", "사용자 확인"],
    wait: ["◷", "선행 대기"],
    review: ["◇", "검토 대기"],
    done: ["✓", "완료"],
    idle: ["–", "유휴"],
  };
  let pos = 9,
    view = "flow";
  const pref = { density: "기본" };
  const num = (i) => String(i).padStart(2, "0");
  const badge = (k) =>
    '<span class="pp-state pp-' +
    k +
    '"><i>' +
    groups[k][0] +
    "</i>" +
    groups[k][1] +
    "</span>";
  const host = (i) => (i <= 8 ? "This Computer" : "Gram");
  q(".pp-counts").innerHTML = Object.keys(groups)
    .map(
      (k) =>
        "<span>" +
        badge(k) +
        " <b>" +
        rows.filter((x) => x[2] === k).length +
        "</b></span>",
    )
    .join("");
  let side = "";
  rows.forEach((r, index) => {
    const i = index + 1;
    if (i === 1 || i === 9)
      side +=
        (i === 9 ? "</div>" : "") +
        '<div class="pp-section"><div class="pp-host"><svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.55" aria-hidden="true"><rect x="2" y="3" width="16" height="11" rx="2"/><path d="' +
        (i === 1 ? "M10 14v3M6 17h8" : "M1 16h18") +
        '"/></svg>' +
        host(i) +
        '<span class="pp-faint">' +
        (i === 1 ? "8" : "5") +
        "개 · 연결됨</span></div>";
    if (!index || rows[index - 1][0] !== r[0])
      side += '<div class="pp-unit">' + r[0] + "</div>";
    side +=
      '<button type="button" data-person="' +
      i +
      '" class="pp-person"><span class="pp-num">' +
      num(i) +
      "</span><span>" +
      r[1] +
      "</span>" +
      badge(r[2]) +
      "</button>";
  });
  q(".pp-side").innerHTML = side + "</div>";
  function render() {
    el.style.setProperty(
      "--size",
      pref.density === "여유롭게" ? "42px" : "32px",
    );
    const r = rows[pos - 1];
    el.querySelectorAll(".pp-person").forEach((b) =>
      b.setAttribute("aria-pressed", Number(b.dataset.person) === pos),
    );
    el.querySelectorAll("[data-view]").forEach((b) =>
      b.setAttribute("aria-pressed", b.dataset.view === view),
    );
    q(".pp-detail").innerHTML =
      '<div class="pp-focus"><div class="pp-avatar">' +
      num(pos) +
      '</div><div class="pp-heading"><h3>' +
      r[1] +
      '</h3><div class="pp-faint">' +
      host(pos) +
      " · " +
      r[0] +
      "</div></div>" +
      badge(r[2]) +
      '</div><div class="pp-block"><div class="pp-job">' +
      r[3] +
      "</div><div>" +
      r[4] +
      '</div><div class="pp-info"><span>에이전트</span><span>' +
      r[5] +
      "</span><span>최근 기록</span><span>" +
      r[6] +
      "　" +
      r[8] +
      "</span><span>다음 행동</span><span>" +
      r[7] +
      "</span></div></div>";
    const seq = r[9];
    if (view === "flow") {
      q(".pp-bottom").innerHTML =
        '<div class="pp-track">' +
        seq
          .map(
            (i, k) =>
              '<button type="button" aria-pressed="' +
              (i === pos) +
              '" data-person="' +
              i +
              '"><small>' +
              num(i) +
              "　" +
              (k === 0 ? "시작" : k === seq.length - 1 ? "후속" : "연결") +
              "</small><b>" +
              rows[i - 1][1] +
              "</b>" +
              badge(rows[i - 1][2]) +
              "</button>",
          )
          .join('<span class="pp-arrow">→</span>') +
        "</div>";
    } else {
      const events =
        pos === 9
          ? [
              ["14:20", r[8]],
              ["14:19", "후보 2건의 원게시 출처 대조 완료"],
              ["14:14", "시장조사부에서 업무 접수"],
            ]
          : [
              [r[6], r[8]],
              ["14:05", "업무 원장과 담당자 연결 확인"],
            ];
      q(".pp-bottom").innerHTML =
        '<div class="pp-events">' +
        events
          .map(
            (e) =>
              '<div class="pp-event"><time>' +
              e[0] +
              "</time><span>" +
              e[1] +
              "</span></div>",
          )
          .join("") +
        "</div>";
    }
  }
  render();
  el.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const track = b.closest(".pp-track");
    if (b.dataset.person) {
      pos = Number(b.dataset.person);
      view = "flow";
    }
    if (b.dataset.view) view = b.dataset.view;
    render();
    if (track)
      q(".pp-track button[aria-pressed=true]")?.focus({ preventScroll: true });
    if (b.closest(".pp-side") && el.clientWidth <= 590)
      q(".pp-detail").scrollIntoView({ block: "nearest" });
  });
})();
