"""macOS Chrome의 열린 내 지도 편집 탭에서 아이콘만 대조한다. --apply 지정 시에만 변경한다."""
import argparse
import base64
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

from pausanias_map_check import MAP_ID
from pausanias_mymaps import ICONS, icon_url, read_layers

# 사용자가 열어 둔 해당 지도만 대상으로 한다. 탭 이동, 로그인, 파일 가져오기는 하지 않는다.
CHROME = """
on run args
tell application "Google Chrome"
    set matches to {}
    repeat with w in windows
        repeat with t in tabs of w
            if URL of t starts with "https://www.google.com/maps/d/" and URL of t contains (item 1 of args) then set end of matches to contents of t
        end repeat
    end repeat
    if (count matches) is not 1 then error "파우사니아스 지도 편집 탭을 하나만 열어 주세요."
    set targetPage to item 1 of matches
    return execute targetPage javascript (item 2 of args)
end tell
end run
"""

SNAPSHOT = """
const codes = new Map();
const layers = [...document.querySelectorAll('[aria-label="레이어 옵션"]')].map(menu => {
    const pins = [...menu.parentElement.parentElement.querySelectorAll('[fl_id]')].map(row => {
        const code = row.querySelector('[iconcode]').getAttribute('iconcode');
        if (!codes.has(code)) codes.set(code, codes.size);
        return [row.innerText || row.textContent, row.getAttribute('fl_id'), codes.get(code)];
    });
    return [menu.parentElement.textContent, pins];
});
return [layers, [...codes.keys()]];
"""


def editor(script):
    js = r"""(() => {
        if (!/^\/maps\/d\/(?:u\/\d+\/)?edit$/.test(location.pathname)
            || new URLSearchParams(location.search).get('mid') !== '%s') return null;
        return JSON.stringify((() => {%s})());
    })()""" % (MAP_ID, script)
    output = subprocess.check_output(["osascript", "-e", CHROME, "edit?mid=" + MAP_ID, js], text=True)
    return json.loads(output)


def plan(layers, snapshot):
    observed, codes = snapshot
    if [name for name, _ in observed] != list(layers):
        raise ValueError("편집 탭의 권 이름 또는 순서 불일치")
    palette = {}
    for code in codes:
        if code.startswith("iVBOR"):
            digest = hashlib.sha256(base64.b64decode(code, validate=True)).hexdigest()
            for status, (_, expected) in ICONS.items():
                if digest == expected:
                    palette[status] = code
    changes = []
    seen = set()
    for volume, markers in observed:
        pins = layers[volume]
        if len(markers) != len(pins):
            raise ValueError(f"{volume} 핀 개수 불일치")
        for (title, uid, index), (name, p) in zip(markers, pins.items()):
            if title.split() != name.split() or uid in seen or not re.fullmatch(r"[a-zA-Z0-9_-]+", uid):
                raise ValueError(f"{volume} 핀 확인 필요 {name}")
            seen.add(uid)
            if codes[index] != palette.get(p["status"]):
                changes.append([uid, title, index, p["status"]])
    return changes, codes, palette


def repair(changes, codes, palette):
    missing = {entry[3] for entry in changes} - palette.keys()
    if missing:
        instructions = [f"{status}  {icon_url(status)}" for status in sorted(missing)]
        raise ValueError("다음 맞춤 아이콘을 각각 한 곳에 먼저 적용하세요.\n" + "\n".join(instructions))
    action = Path(__file__).with_name("pausanias_map_repair.js").read_text(encoding="utf-8")
    for start in range(0, len(changes), 80):
        batch = changes[start:start + 80]
        args = json.dumps([batch, codes, palette], ensure_ascii=False)
        if editor(f"return ({action})(...{args})") != "started":
            raise RuntimeError("편집 화면 확인 필요")
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            time.sleep(0.6)
            status = editor("return document.documentElement.dataset.pausaniasColors;")
            if status == "done":
                print(f"{start + len(batch)}/{len(changes)}")
                break
            if status != "running":
                raise RuntimeError(status)
        else:
            raise TimeoutError("편집 탭 저장 상태 확인 필요")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="이름과 순서 확인 후 다른 색의 핀만 수정")
    args = parser.parse_args()
    layers = read_layers()
    changes, codes, palette = plan(layers, editor(SNAPSHOT))
    print(f"편집 화면의 색상 불일치 {len(changes)}건")
    for _, title, _, status in changes[:10]:
        print(title, "→", status, icon_url(status))
    if changes and args.apply:
        repair(changes, codes, palette)
        if plan(layers, editor(SNAPSHOT))[0]:
            raise RuntimeError("수정 후에도 색상이 다른 핀이 있습니다.")
