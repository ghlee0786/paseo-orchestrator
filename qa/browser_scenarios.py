"""Real browser, local synthetic fixtures only. Run python qa/browser_scenarios.py -v."""
import os
from pathlib import Path
import unittest

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1] / "dashboard"
VIDEO = ["제작 총괄", "원장관리", "의사결정", "영상 편집", "전용 편집", "품질 감사", "검수 지원",
         "출력 독립검수", "동물 채널 조사", "여성 소재 조사", "원본 선정", "일본어 콘티", "성과 분석"]
PILOT = ["개발 총괄", "검증 담당"]


class Dashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw = cls.enterClassContext(sync_playwright())
        cls.browser = pw.chromium.launch(headless=True, channel=os.getenv("PO_BROWSER") or None)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = p = self.browser.new_page(viewport={"width": 1024, "height": 1000})
        self.addCleanup(p.close)
        p.set_default_timeout(3500)
        self.errors = []
        p.on("pageerror", lambda exc: self.errors.append(str(exc)))
        p.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        p.on("request", lambda r: self.errors.append(r.url) if not r.url.startswith("file:") else None)
        p.route("http://**/*", lambda route: route.abort())
        p.route("https://**/*", lambda route: route.abort())
        self.loc = p.locator
        self.goto("index")

    def tearDown(self):
        self.assertEqual(self.errors, [], "page error or non-local request")

    def goto(self, name):
        self.page.goto((ROOT / (name + ".html")).as_uri())

    def select(self, module):
        self.loc("#po-module").select_option(module)

    def member(self, i):
        return self.loc(f'.member[data-open="{i}"]')

    def click(self, selector):
        self.loc(selector).click()

    def values(self):
        return [int(x) for x in self.loc(".stat b").all_text_contents()]

    def test_01_totals_and_workspaces(self):
        self.assertEqual(self.values(), [13, 3, 5, 2, 0])
        self.assertEqual(self.loc(".device > .head h3").all_text_contents(), ["This Computer", "Gram"])
        self.assertEqual([x.locator(".member").count() for x in self.loc(".device").all()], [8, 5])
        self.assertEqual(self.loc(".member b").all_text_contents(), VIDEO)
        self.assertEqual(self.loc(".stripes i").count(), 13 * 6)
        self.assertEqual(self.loc(".journal h3").inner_text(), "최근 이벤트")
        self.assertEqual(self.loc(".journal p").count(), 4)
        self.assertEqual(self.loc(".track").count(), 2)
        self.assertEqual(self.loc(".wire.transfer").count(), 0)

    def test_02_all_flow_nodes_and_notice_destinations(self):
        for module, refs in (("video", [1, 9, 11, 12, 4, 6, 8, 2]), ("pilot", [1, 1, 2])):
            self.select(module)
            self.assertEqual(self.loc(".node").count(), len(refs))
            for i, expected in enumerate(refs):
                self.loc(".node").nth(i).click()
                self.assertTrue(self.loc(".context h2").inner_text().startswith(f"{expected:02} "))
                self.click("#po-back")
            self.click(".note button")
            self.assertTrue(self.loc(".context h2").inner_text().startswith("09" if module == "video" else "01"))
            self.click("#po-back")

    def test_03_module_draft_isolation(self):
        self.member(2).click()
        self.loc("#po-message").fill("영상용 초안")
        self.select("pilot")
        self.assertEqual(self.values(), [2, 1, 1, 0, 0])
        self.assertEqual(self.loc(".member b").all_text_contents(), PILOT)
        self.assertEqual(self.loc(".journal").count(), 0)
        self.member(2).click()
        self.assertEqual(self.loc("#po-message").input_value(), "")
        self.loc("#po-message").fill("코드용 지시")
        self.click("#po-send")
        self.select("video")
        self.member(2).click()
        self.assertEqual(self.loc("#po-message").input_value(), "영상용 초안")
        self.click("#po-back")
        self.member(1).click()
        self.assertEqual(self.loc(".chat .me").count(), 0)

    def test_04_offline_gram_and_recovery(self):
        self.click("#po-link")
        self.assertEqual(self.values(), [13, 3, 3, 0, 5])
        self.assertEqual(self.loc(".member .off.state").count(), 5)
        self.assertEqual(self.loc(".member .off .eq").count(), 0)
        self.assertTrue(self.loc("#po-play").is_disabled())
        self.member(11).click()
        self.assertTrue(self.loc("#po-direct").is_disabled())
        self.assertIn("01", self.loc(".dest").inner_text())
        self.click("#po-back")
        self.click("#po-link")
        self.assertEqual(self.values(), [13, 3, 5, 2, 0])

    def test_05_input_guards_and_inert_markup(self):
        self.member(3).click()
        msg = self.loc("#po-message")
        msg.fill("    ")
        self.assertTrue(self.loc("#po-send").is_disabled())
        msg.fill("한글")
        for flags in ({"isComposing": True}, {"keyCode": 229}, {"repeat": True}):
            msg.dispatch_event("keydown", {"key": "Enter", **flags})
            self.assertEqual(msg.input_value(), "한글")
        msg.press("Shift+Enter")
        self.assertIn("\n", msg.input_value())
        text = "한글 테스트\n<img src=x onerror=alert(1)>"
        msg.fill(text)
        msg.press("Enter")
        msg.press("Enter")
        self.click(".receipt button")
        self.assertEqual(self.loc(".chat .me").count(), 1)
        self.assertIn(text, self.loc(".chat .me").inner_text())
        self.assertEqual(self.loc(".chat img").count(), 0)
        self.page.reload()
        self.member(1).click()
        self.assertEqual(self.loc(".chat .me").count(), 0)

    def test_06_confirmation_cancel_and_edit(self):
        self.member(6).click()
        self.click("#po-direct")
        msg = self.loc("#po-message")
        msg.fill("직접 보낼까요")
        msg.press("Enter")
        self.assertTrue(self.loc(".warnbox").is_visible())
        self.assertTrue(msg.evaluate("e=>e.readOnly"))
        self.assertIn("06", self.loc("#po-question").inner_text())
        self.click("#po-cancel")
        self.assertEqual(msg.input_value(), "직접 보낼까요")
        self.assertIn("01", self.loc(".dest").inner_text())
        self.assertEqual(self.loc(".chat .me").count(), 0)
        self.click("#po-send")
        self.click(".receipt button")
        self.assertEqual(self.loc(".chat .me").count(), 1)

    def test_07_simulated_handoffs_in_order(self):
        self.freeze()
        self.click("#po-play")
        self.assertTrue(self.loc("#po-play").is_disabled())
        self.page.clock.run_for(650)
        self.assertEqual(self.values(), [13, 4, 5, 1, 0])
        for sender, receiver in [(9, 11), (4, 6), (11, 12), (6, 8), (8, 2)]:
            self.page.clock.run_for(1750)
            self.assertEqual(self.loc(".wire.transfer").count(), 1)
            self.assertEqual(self.loc(".wire.transfer + .node").get_attribute("data-open"), str(receiver))
            self.assertEqual(self.member(sender).locator(".state.done").count(), 1)
            self.assertIn("인계 중", self.member(receiver).inner_text())
            self.assertIn(f"{sender:02} → {receiver:02}", self.loc(".journal p").first.inner_text())
            self.page.clock.run_for(1750)
            self.assertEqual(self.member(receiver).locator(".state.run").count(), 1)
            self.assertEqual(self.loc(".wire.transfer").count(), 0)
        self.page.clock.run_for(1750)
        self.assertIn("일곱 단계", self.loc(".note").inner_text())
        self.assertFalse(self.loc("#po-play").is_disabled())
        self.click("#po-play")
        self.assertEqual(self.values(), [13, 3, 5, 2, 0])

    def dials(self):
        return self.loc(".dial").evaluate_all("items=>items.map(e=>Number(e.getAttribute('aria-valuenow')))")

    def test_12_dials_and_linked_panes(self):
        self.assertEqual(self.dials(), [1, 4])
        self.assertEqual(self.loc(".cycle-item .segment").count(), 14)
        self.assertEqual(self.loc(".dial-face strong").all_text_contents(), ["14%", "57%"])
        self.assertEqual(self.loc(".cycle-item[data-state=hold] .spark").count(), 0)
        self.assertEqual(self.loc(".cycle-item[data-state=run] .spark").count(), 1)
        for index, role in enumerate(["09", "04"]):
            self.click(f'[data-track="{index}"]')
            self.assertTrue(self.loc(".context h2").inner_text().startswith(role))
            self.click("#po-back")
        self.select("pilot")
        self.assertEqual(self.dials(), [1])
        self.assertEqual(self.loc(".segment").count(), 3)

    def test_13_completion_does_not_double_count_reviewers(self):
        self.freeze()
        self.click("#po-play")
        self.page.clock.run_for(650)
        self.assertEqual(self.dials(), [1, 4])
        for phase, counts in enumerate([[2,4],[2,4],[2,5],[2,5],[3,5],[3,5],[3,5],[3,5],[3,6],[3,6],[3,7]], 2):
            self.page.clock.run_for(1750)
            self.assertEqual(self.dials(), counts)
            self.assertEqual(self.loc(".handoff-orb").count(), int(phase in (2,4,6,10)))
        self.assertEqual(self.loc(".dial-face strong").last.inner_text(), "100%")
        self.assertEqual(self.loc(".cycle-item").last.locator(".spark").count(), 0)
        self.page.clock.run_for(4000)
        self.assertEqual(self.dials(), [3,7])

    def test_14_reconnect_retains_accepted_does_not_replay(self):
        self.freeze()
        self.click("#po-play")
        self.page.clock.run_for(2400)
        self.assertEqual(self.dials(), [2,4])
        self.click("#po-link")
        self.assertEqual(self.dials(), [2,4])
        self.assertEqual(self.loc(".cycle-item").first.locator(".spark").count(), 0)
        self.assertEqual(self.loc(".cycle-item").last.locator(".spark").count(), 1)
        self.click("#po-link")
        self.assertEqual(self.loc(".wire.transfer,.handoff-orb").count(), 0)
        self.assertEqual(self.dials(), [2,4])
        self.assertIn("수신 확인 필요", self.loc(".note").inner_text())

    def test_15_pilot_review_stays_unaccepted(self):
        self.freeze()
        self.select("pilot")
        self.click("#po-play")
        self.page.clock.run_for(7000)
        self.assertEqual(self.dials(), [2])
        self.assertIn("67%", self.loc(".dial-face").inner_text())
        self.assertEqual(self.loc(".cycle-item[data-state=check]").count(), 1)
        self.assertEqual(self.loc(".dial .spark").count(), 0)

    def freeze(self):
        self.page.clock.install(time="2025-03-01T00:00:00Z")
        self.page.clock.pause_at("2025-03-01T00:00:02Z")

    def test_08_disconnect_in_transit_no_phantom_receipt(self):
        self.freeze()
        self.click("#po-play")
        self.page.clock.run_for(2400)
        self.assertTrue(self.loc(".wire.transfer").is_visible())
        self.click("#po-link")
        self.page.clock.run_for(15000)
        self.assertEqual(self.loc(".wire.transfer").count(), 0)
        self.assertEqual(self.member(11).locator(".state.off").count(), 1)
        self.assertIn("연결 끊김", self.loc(".journal p").first.inner_text())
        self.assertEqual(self.member(4).locator(".state.run").count(), 1)
        self.click("#po-link")
        self.assertNotIn("작업 중", self.member(11).inner_text())

    def test_09_switch_cancels_prior_timer(self):
        self.freeze()
        self.click("#po-play")
        self.page.clock.run_for(2500)
        self.select("pilot")
        self.page.clock.run_for(20000)
        self.assertEqual(self.values(), [2, 1, 1, 0, 0])
        self.click("#po-play")
        self.page.clock.run_for(2400)
        self.assertEqual(self.loc(".wire.transfer").count(), 1)
        self.page.clock.run_for(3600)
        self.assertEqual(self.values(), [2, 0, 0, 1, 0])
        self.assertIn("병합", self.loc(".note").inner_text())

    def test_10_motion_and_accessibility(self):
        self.page.emulate_media(reduced_motion="reduce", color_scheme="dark")
        self.assertEqual(self.loc(".eq i").first.evaluate("x=>getComputedStyle(x).animationName"), "none")
        self.assertEqual(self.loc(".node.run").first.evaluate(
            "x=>getComputedStyle(x,'::after').animationName"), "none")
        self.assertEqual(self.loc("button:visible").evaluate_all(
            "btns=>btns.filter(b=>!b.innerText.trim()&&!b.ariaLabel).length"), 0)
        self.member(3).focus()
        self.page.keyboard.press("Enter")
        self.assertTrue(self.loc("#po-message").evaluate("e=>e===document.activeElement"))
        self.click("#po-back")
        self.assertTrue(self.member(3).evaluate("e=>e===document.activeElement"))

    def test_11_all_inspector_roles_tabs_and_dependencies(self):
        self.goto("panes")
        self.assertEqual(self.loc(".pp-person").count(), 13)
        for i, name in enumerate(VIDEO, 1):
            self.click(f'.pp-person[data-person="{i}"]')
            self.assertEqual(self.loc(".pp-heading h3").inner_text(), name)
            self.click('[data-view="log"]')
            self.assertGreaterEqual(self.loc(".pp-event").count(), 2)
            self.click('[data-view="flow"]')
            self.assertTrue(self.loc(f'.pp-track [data-person="{i}"]').is_visible())
        self.click(".pp-call button")
        self.assertEqual(self.loc(".pp-avatar").inner_text(), "09")
        self.click('.pp-track [data-person="11"]')
        self.assertEqual(self.loc(".pp-avatar").inner_text(), "11")


def role_test(module, i, name):
    def test(self):
        self.select(module)
        self.member(i).click()
        self.assertEqual(self.loc(".context h2").inner_text(), f"{i:02} {name}")
        self.assertIn("Gram" if (module == "video" and i > 8 or module == "pilot" and i == 2)
                      else "This Computer", self.loc(".context .tiny").inner_text())
        self.assertIn("01", self.loc(".dest").inner_text())
        input_box = self.loc("#po-message")
        if i == 1:
            self.assertTrue(self.loc("#po-direct").is_hidden())
        else:
            self.click("#po-direct")
            input_box.fill("one-off")
            self.click("#po-send")
            self.assertEqual(self.loc(".chat .me").count(), 0)
            self.click("#po-confirm")
            self.assertEqual(self.loc(".chat .me").count(), 1)
            self.assertIn("01", self.loc(".dest").inner_text())
        input_box.fill(f"chief-only-{i}")
        self.click("#po-send")
        if i != 1:
            self.assertNotIn("chief-only", self.loc(".chat").inner_text())
            self.click(".receipt button")
        self.assertEqual(self.loc(".chat .me").count(), 1)
        self.assertIn(f"chief-only-{i}", self.loc(".chat .me").inner_text())
        self.assertNotIn("one-off", self.loc(".chat").inner_text())
    return test


def layout_test(width):
    def test(self):
        self.page.set_viewport_size({"width": width, "height": 860})
        for screen in ["video", "pilot", "panes"]:
            if screen == "panes":
                self.goto(screen)
            else:
                self.select(screen)
            def check():
                self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
                overflow = self.page.evaluate("""Array.from(document.querySelectorAll('button, .member, .task, .pp-detail, .context, .chat, .compose, .note, .area, .head, .bar, .device, .journal, .pp-main, .cycle-overview, .cycle-info, .cycle-item, .stage-strip')).filter(x=>x.clientWidth>0&&x.scrollWidth>x.clientWidth+2).map(x=>x.className)""")
                self.assertFalse(overflow, (width, screen, overflow))
            check()
            if screen != "panes":
                self.member(2).click()
                self.click("#po-direct")
                self.loc("#po-message").fill("문자" * 600)
                self.click("#po-send")
                check()
                self.click("#po-confirm")
                check()
                self.click("#po-back")
    return test


for module, names in [("video", VIDEO), ("pilot", PILOT)]:
    for i, name in enumerate(names, 1):
        setattr(Dashboard, f"test_route_{module}_{i:02}", role_test(module, i, name))
for w in (320, 360, 390, 590, 640, 641, 736, 810, 1024, 1440):
    setattr(Dashboard, f"test_width_{w}", layout_test(w))

if __name__ == "__main__":
    unittest.main()
