"""Verify a running playlist dashboard without sending prompts or changing the ledger."""
import argparse
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "live"))
from serve import existing


def native_title():
    cmd = ("[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);"
           "Get-Process -Name Paseo | Where-Object {$_.MainWindowHandle -ne 0} | "
           "Select-Object -ExpandProperty MainWindowTitle")
    return subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive",
                                    "-Command", cmd], encoding="utf8",
                                   creationflags=subprocess.CREATE_NO_WINDOW).strip()


def inspect_ui(p, navigate, verify):
    url = existing()
    assert url, "Launch the local dashboard first"
    errors = []
    p.on("pageerror", lambda e: errors.append(e))
    p.on("console", lambda m: errors.append(m.type) if m.type == "error" else None)
    # The browser check must never send a prompt.
    p.route("**/send", lambda r: (errors.append("send attempted"), r.abort())[1])
    p.goto(url)
    p.wait_for_function("""document.querySelector('#total').textContent==='13'
      && document.querySelector('#sync').classList.contains('ready')""", timeout=45000)
    assert p.locator("#desk .member").count() == 8
    assert p.locator("#gram .member").count() == 5
    roles = [f"{i:02}" for i in range(1,14)]
    for n in roles:
        p.click("#pane"+n)
        assert p.locator("#selected").inner_text().startswith(n+" ")
        assert p.input_value("#mode") == "chief"
        assert p.locator("#native").is_enabled()
    p.fill("#msg","검사 중 · 전송하지 않음")
    p.select_option("#mode","direct")
    p.click("#send")
    p.click("#cancel")
    assert p.input_value("#msg")
    p.select_option("#mode","assign")
    p.locator('#checks input[value="03"]').check()
    assert p.locator("#checks input:checked").count() == 2
    for width in (320,390,650,768,910,1024,1440):
        p.set_viewport_size(dict(width=width,height=960))
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"),width
    p.fill("#msg","")
    p.click("#pane01")
    for oid in verify:
        p.select_option("#order", oid)
        assert p.inner_text("#ratio") == "6/6"
        assert "인수 완료" in p.inner_text("#phase")
        assert "[근거 등록]" in p.inner_text("#proof")
    print("PASS 13 role selections, chief default, cancel direct, two departments, seven widths;",
          len(verify),"accepted orders")
    if navigate:
        initial = native_title()[:2]
        assert initial in roles, "One playlist chat must already be visible"
        assert p.inner_text("#running") == "0", "Navigation deferred during work"
        def jump(n):
            p.click("#pane"+n)
            with p.expect_response("**/open",timeout=40000) as res:
                p.click("#native")
            assert res.value.json()["status"]=="opened"
            for _ in range(14):
                time.sleep(.35)
                if native_title().startswith(n+" "):
                    print("PASS native",n,flush=True)
                    return
            raise AssertionError("Native window did not show " + n)
        try:
            for n in roles:
                if n != initial:
                    jump(n)
        finally:
            jump(initial)
    assert not errors, errors


if __name__ == "__main__":
    opts = argparse.ArgumentParser()
    opts.add_argument("--navigate",action="store_true")
    opts.add_argument("--accepted",nargs="*",default=[])
    args = opts.parse_args()
    if not __debug__:
        raise RuntimeError("Assertions required")
    with sync_playwright() as w:
        browser = w.chromium.launch(channel="chrome",headless=True)
        try:
            inspect_ui(browser.new_page(),args.navigate,args.accepted)
        finally:
            browser.close()
