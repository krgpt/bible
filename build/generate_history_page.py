"""Generate a standalone accordion page from 0-bible.xlsx."""
from __future__ import annotations

import html
import os
import re
from datetime import datetime

import openpyxl

ROOT = r"C:\ZZ-Nathan Work\AI\AI-Ring\Bible\bible-webapp"
XLSX = os.path.join(ROOT, "0-bible.xlsx")
OUT = os.path.join(ROOT, "history.html")
GENEALOGY_JSON = os.path.join(ROOT, "build", "genealogy_data.json")

SH_TIMELINE = "역사 시간 정리"
SH_KINGS = "남유다-북이스라엘"
SH_PROPHETS = "유다_이스라엘_선지자 도표"
SH_GENTILES = "이방 나라들 통치자들"
SH_RETURNS = "1,2,3차 포로귀환 역사"

NUM_RE = re.compile(r"(?<!\d)(\d{3,4})(?!\d)")


def esc(value) -> str:
    if value is None:
        return ""
    return html.escape(str(value), quote=False)


def br(value) -> str:
    return esc(value).replace("\n", "<br>")


def cell_text(value) -> str:
    if value is None:
        return ""
    return str(value).replace("\u00a0", " ").strip()


def nums(text: str) -> list[int]:
    return [int(n) for n in NUM_RE.findall(cell_text(text))]


def year_range(text: str) -> tuple[int | None, int | None]:
    ns = nums(text)
    if not ns:
        return None, None
    if len(ns) == 1:
        return ns[0], ns[0]
    return ns[0], ns[1]


def range_label(start: int | None, end: int | None) -> str:
    if start is None:
        return ""
    if end is None or start == end:
        return f"BC {start}"
    return f"BC {start}~{end}"


def overlaps(a: tuple[int | None, int | None], b: tuple[int | None, int | None]) -> bool:
    if None in a or None in b:
        return False
    a0, a1 = min(a), max(a)
    b0, b1 = min(b), max(b)
    return max(a0, b0) <= min(a1, b1)


def build_expanded(ws):
    """Return a grid with merged top-left values copied across each merged range."""
    grid = [[cell_text(c.value) for c in row] for row in ws.iter_rows()]
    for rng in ws.merged_cells.ranges:
        r0, r1 = rng.min_row - 1, rng.max_row - 1
        c0, c1 = rng.min_col - 1, rng.max_col - 1
        top = grid[r0][c0]
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                grid[r][c] = top
    return grid


def table(headers: list[str], rows: list[list[str]], cls: str = "") -> str:
    if not rows:
        return '<p class="empty">자료가 없습니다.</p>'
    out = [f'<div class="table-scroll {cls}"><table><thead><tr>']
    out.extend(f"<th>{esc(h)}</th>" for h in headers)
    out.append("</tr></thead><tbody>")
    for row in rows:
        out.append("<tr>")
        out.extend(f"<td>{cell}</td>" for cell in row)
        out.append("</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def section_card(sec_id: str, title: str, subtitle: str, body: str) -> str:
    return f"""<section class="acc-panel" id="{sec_id}" hidden aria-labelledby="{sec_id}-btn">
  <div class="panel-head">
    <div>
      <h2>{esc(title)}</h2>
      <p class="panel-sub">{esc(subtitle)}</p>
    </div>
    <button class="panel-close" type="button" data-close aria-label="섹션 닫기">닫기</button>
  </div>
  <div class="panel-body">
{body}
  </div>
</section>"""


# ---------------------------------------------------------------------------
# Kings and prophets
# ---------------------------------------------------------------------------

def parse_kings(ws):
    grid = build_expanded(ws)
    raw = [[cell_text(c.value) for c in row] for row in ws.iter_rows()]
    south, north = [], []
    for r in range(3, ws.max_row):  # 0-based; skip header rows 1-3
        row = grid[r]
        raw_row = raw[r]

        # Only the first row of a merged cell group carries the reign years.
        # Reading years from the expanded grid would duplicate that king.
        s_years = raw_row[2]
        if s_years and NUM_RE.search(s_years):
            start, end = year_range(s_years)
            south.append(
                {
                    "order": row[0],
                    "name": row[1],
                    "years": s_years,
                    "start": start,
                    "end": end,
                    "reign": row[3],
                    "note": row[4],
                    "range": (start, end),
                }
            )

        n_years = raw_row[7]
        if n_years and NUM_RE.search(n_years):
            start, end = year_range(n_years)
            north.append(
                {
                    "order": row[5],
                    "name": row[6],
                    "years": n_years,
                    "start": start,
                    "end": end,
                    "reign": row[8],
                    "note": row[9],
                    "range": (start, end),
                }
            )
    return south, north


NORTH_PROPHETS = ["엘리야", "미가야", "엘리사", "요나", "호세아", "아모스"]
SOUTH_PROPHETS = [
    "하나니", "여호야다", "요엘", "오뎃", "미가", "이사야",
    "나훔", "스바냐", "예레미야", "하박국", "다니엘", "에스겔",
    "학개", "스가랴", "말라기",
]
EVENT_WORDS = ["제국", "망함", "반란", "분단", "건축", "살해", "개혁", "지배", "잡혀감", "포로"]


def classify(line: str) -> tuple[str, str]:
    text = cell_text(line)
    if "에돔" in text:
        return "에돔", "other"
    if "북&" in text or "(북" in text or "북아" in text:
        return "북이스라엘", "north"
    if "(남" in text or "남유다" in text:
        return "남유다", "south"
    for name in NORTH_PROPHETS:
        if name in text:
            return "북이스라엘", "north"
    # '미가' is a substring of '미가야'; only match it when not part of '미가야'.
    if "미가" in text and "미가야" not in text:
        return "남유다", "south"
    for name in SOUTH_PROPHETS:
        if name in text and name != "미가":
            return "남유다", "south"
    if any(word in text for word in EVENT_WORDS):
        if "이스라엘" in text and "유다" not in text:
            return "북이스라엘 사건", "north"
        if "유다" in text:
            return "남유다 사건", "south"
        return "사건/기타", "other"
    return "구분 미표기", "other"


def is_prophet_line(line: str) -> bool:
    text = cell_text(line)
    if any(word in text for word in ["제국", "망함", "분단", "산당 건축", "살해", "지배 시작"]):
        return False
    if any(name in text for name in NORTH_PROPHETS + SOUTH_PROPHETS):
        return True
    if "선지자" in text or "예언" in text or "개혁 (남" in text:
        return True
    return False


def contemporaneous(kings: list[dict], point: tuple[int, int]) -> list[str]:
    hits = [k for k in kings if overlaps(k["range"], point)]
    hits.sort(key=lambda k: (k["start"] or 0), reverse=True)
    return [f"{cell_text(k['name'])} ({range_label(k['start'], k['end'])})" for k in hits]


def parse_prophet_chart(ws, south_kings, north_kings):
    grid = build_expanded(ws)
    records = []
    for r in range(1, ws.max_row):  # 0-based; skip header row
        raw = ws.cell(row=r + 1, column=4).value
        if raw is None:
            continue
        lines = [x.strip() for x in cell_text(raw).split("\n") if x.strip()]
        # Some cells combine two prophets, e.g. "오바댜 (에돔,835?),요엘 (835-796)".
        # Split only when the comma follows a closing parenthesis, so 목록 like
        # "엘리야, 미가야 (북)" stays together.
        split_lines = []
        for line in lines:
            normalized = re.sub(r"(\?\)|\)),\s*(?=[가-힣])", r"\1\n", line)
            split_lines.extend(x.strip() for x in normalized.split("\n") if x.strip())
        lines = split_lines
        point_year = nums(grid[r][0])
        fallback = (point_year[0], point_year[0]) if point_year else (None, None)
        for line in lines:
            label, kind = classify(line)
            years = nums(line)
            if len(years) >= 2:
                point = (years[0], years[1])
                activity = range_label(years[0], years[1])
            elif len(years) == 1:
                point = (years[0], years[0])
                activity = f"BC {years[0]}"
            else:
                point = fallback
                activity = range_label(*fallback) if fallback[0] else "연대 미표기"
            south_now = contemporaneous(south_kings, point)
            north_now = contemporaneous(north_kings, point)
            records.append(
                {
                    "line": line,
                    "label": label,
                    "kind": kind,
                    "activity": activity,
                    "point": point,
                    "south": south_now,
                    "north": north_now,
                    "decade": grid[r][0],
                    "south_col": grid[r][1],
                    "north_col": grid[r][2],
                    "prophet": is_prophet_line(line),
                }
            )
    return records


def render_kings_section(south, north, records):
    south_rows = [
        [
            br(k["order"]),
            f'<strong>{br(k["name"])}</strong>',
            br(k["years"]),
            br(k["reign"]),
            br(k["note"]),
        ]
        for k in south
    ]
    north_rows = [
        [
            br(k["order"]),
            f'<strong>{br(k["name"])}</strong>',
            br(k["years"]),
            br(k["reign"]),
            br(k["note"]),
        ]
        for k in north
    ]

    badge = {"north": "b-north", "south": "b-south", "other": "b-other"}
    chart_rows = []
    for rec in records:
        chart_rows.append(
            [
                br(rec["decade"]),
                f'<span class="badge {badge[rec["kind"]]}">{esc(rec["label"])}</span>',
                br(rec["line"]),
                br(rec["activity"]),
                br(rec["south_col"]),
                br(rec["north_col"]),
            ]
        )

    prophet_rows = []
    for rec in records:
        if not rec["prophet"]:
            continue
        prophet_rows.append(
            [
                f'<span class="badge {badge[rec["kind"]]}">{esc(rec["label"])}</span>',
                br(rec["line"]),
                br(rec["activity"]),
                "<br>".join(esc(x) for x in rec["south"]) or "—",
                "<br>".join(esc(x) for x in rec["north"]) or "—",
            ]
        )

    body = f"""<div class="note">
  기호: <strong>★</strong> 선행왕 · <strong>☆</strong> 비교선행왕 · <strong>♥</strong> 살해된 왕.
  연대는 워크북 표기(주전 기준)를 그대로 유지했습니다. 군주 간 공동 통치/섭정 기간은 겹칠 수 있습니다.
</div>
<h3>남유다 왕들의 역사</h3>
{table(["대", "왕이름", "주전 연대", "통치 기간", "주요 정책"], south_rows, "kings-table")}
<h3>북이스라엘 왕들의 역사</h3>
{table(["대", "왕이름", "주전 연대", "통치 기간", "주요 정책"], north_rows, "kings-table")}
<h3>선지자 활동 요약 — 활동 시점과 당시 왕</h3>
<p class="hint">『유다_이스라엘_선지자 도표』의 활동 연대를 기준으로, 위 왕들의 재위 연대와 겹치는 왕을 함께 표시했습니다.</p>
{table(["구분", "선지자/사건", "활동 연대", "당시 남유다 왕", "당시 북이스라엘 왕"], prophet_rows, "prophet-table")}
<h3>연대별 원표 (선지자 도표)</h3>
{table(["연대(BC)", "구분", "사건/선지자", "활동 연대", "남유다(도표)", "북이스라엘(도표)"], chart_rows, "chart-table")}
"""
    return body


# ---------------------------------------------------------------------------
# Gentile rulers
# ---------------------------------------------------------------------------

def parse_gentiles(ws):
    raw = [[cell_text(c.value) for c in row] for row in ws.iter_rows()]
    groups = []
    current = None
    for row in raw:
        joined = " ".join(row)
        if joined.startswith("〈") or "〈" in joined:
            heading = next((x for x in row if x.startswith("〈")), joined.strip())
            current = {"title": heading.strip("〈〉 "), "rulers": []}
            groups.append(current)
            continue
        if current is None:
            continue
        if not any(row):
            continue
        if "왕이름" in row and "통치연대" in " ".join(row):
            continue
        a, b, c, d = (row + ["", "", "", ""])[:4]
        if a and not b and a.startswith("(") and current["rulers"]:
            # Alternate name / extra reference for the previous ruler (e.g. 크세르크세스 1세).
            last = current["rulers"][-1]
            last["name"] = (last["name"] + " " + a).strip()
            if c:
                last["ref"] = (last["ref"] + "\n" + c).strip("\n")
            continue
        if a:
            name, years = a, b
            if not years:
                m = NUM_RE.search(a)
                if m:
                    name = a[: m.start()].strip()
                    years = a[m.start() :].strip()
            current["rulers"].append({"name": name, "years": years, "ref": c, "note": d})
        elif c or d:
            if current["rulers"]:
                last = current["rulers"][-1]
                if c:
                    last["ref"] = (last["ref"] + "\n" + c).strip("\n")
                if d:
                    last["note"] = (last["note"] + "\n" + d).strip("\n")
            elif b:
                current["rulers"].append({"name": "", "years": b, "ref": c, "note": d})
    return groups


def render_gentiles_section(groups):
    parts = [
        '<div class="note">성경에 언급된 이방 나라들의 통치자를 워크북 순서대로 정리했습니다. 참조 구절과 비고는 원표의 표기를 따릅니다.</div>'
    ]
    for group in groups:
        rows = [
            [
                br(r["name"]),
                br(r["years"]),
                br(r["ref"]),
                br(r["note"]),
            ]
            for r in group["rulers"]
        ]
        parts.append(f"<h3>{esc(group['title'])}</h3>")
        parts.append(table(["왕이름", "통치연대(B.C.)", "참조구절", "비고"], rows, "rulers-table"))
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Return from exile
# ---------------------------------------------------------------------------

def parse_returns(ws):
    raw = [[cell_text(c.value) for c in row] for row in ws.iter_rows()]
    groups = []
    current = None
    last_year = ""
    for r in range(1, ws.max_row):  # 0-based; skip header row
        a, b, c, d = (raw[r] + ["", "", "", ""])[:4]
        if "차포로귀환" in a:
            current = {"title": a, "rows": []}
            groups.append(current)
            last_year = ""
            continue
        if current is None:
            continue
        if a:
            last_year = a
        if b:
            current["rows"].append({"year": last_year, "event": b, "ref": c, "note": d})
        elif c or d:
            # Continuation of the previous row's reference/note (e.g. 느 7:5-69).
            if current["rows"]:
                last = current["rows"][-1]
                if c:
                    last["ref"] = (last["ref"] + "\n" + c).strip("\n")
                if d:
                    last["note"] = (last["note"] + "\n" + d).strip("\n")
            else:
                current["rows"].append({"year": last_year, "event": "", "ref": c, "note": d})
    return groups


def render_returns_section(groups):
    parts = ['<div class="note">연대는 워크북 표기(주전 기준)를 따르며, 물음표는 원표에서 연대가 확실하지 않은 항목입니다.</div>']
    for group in groups:
        rows = [
            [br(r["year"]), br(r["event"]), br(r["ref"]), br(r["note"])]
            for r in group["rows"]
        ]
        parts.append(f"<h3>{esc(group['title'])}</h3>")
        parts.append(table(["연대", "사건내역", "성 구", "비 고"], rows, "returns-table"))
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Genealogy
# ---------------------------------------------------------------------------

def render_genealogy_section():
    if not os.path.exists(GENEALOGY_JSON):
        return '<p class="empty">계보 분석 자료를 불러오지 못했습니다.</p>'
    import json

    with open(GENEALOGY_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)
    parts = [data.get("intro", "")]
    for block in data.get("blocks", []):
        parts.append(f"<h3>{esc(block['title'])}</h3>")
        if block.get("text"):
            parts.append(f"<p>{br(block['text'])}</p>")
        for tbl in block.get("tables", []):
            if tbl.get("caption"):
                parts.append(f"<p class=\"table-caption\">{esc(tbl['caption'])}</p>")
            rows = [[br(c) for c in row] for row in tbl["rows"]]
            parts.append(table(tbl["headers"], rows, "genealogy-table"))
        if block.get("notes"):
            parts.append('<ul class="notes">')
            parts.extend(f"<li>{br(n)}</li>" for n in block["notes"])
            parts.append("</ul>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Images / Paul
# ---------------------------------------------------------------------------

def image_card(src: str, title: str, caption: str, wide: bool = True) -> str:
    cls = "img-card wide" if wide else "img-card narrow"
    return f"""<figure class="{cls}">
  <button class="img-button" type="button" data-zoom-src="{esc(src)}" data-zoom-title="{esc(title)}" aria-label="{esc(title)} 확대 보기">
    <img src="{esc(src)}" alt="{esc(title)}" loading="lazy">
    <span class="zoom-hint">클릭하여 확대</span>
  </button>
  <figcaption><strong>{esc(title)}</strong><br>{br(caption)}</figcaption>
</figure>"""


def render_timeline_section() -> str:
    return f"""<div class="note">원본 이미지를 카드 형태로 정리했습니다. 이미지를 클릭하면 확대/축소 창이 열립니다.</div>
<div class="image-grid">
{image_card("assets/images/old-testament-timeline.jpg", "구약성경 연대기", "족장 → 노예시대 → 사사시대 → 통일왕국 → 남·북왕국 → 포로 → 귀환까지 한눈에 보는 구약 연대표", True)}
{image_card("assets/images/new-testament-timeline.jpg", "신약성경 연대기", "복음서·사도행전·바울 서신·일반 서신·묵시문학의 기록 시기와 배경", False)}
</div>"""


def render_paul_section() -> str:
    rows = [
        ["바울의 회심", "AD 46 이전 표기", "다메섹 → 예루살렘", "행 9:1-31; 갈 1:15-17"],
        ["제1차 전도여행", "AD 46", "안디옥(수리아) → 구브로 → 안디옥(비시디아) → 루스드라 → 더베", "행 13:1–14:28"],
        ["제2차 전도여행", "AD 50", "안디옥 → 마게도냐 → 고린도 → 에베소 → 예루살렘", "행 15:36–18:22"],
        ["제3차 전도여행", "AD 53", "에베소 → 마게도냐 → 고린도 → 예루살렘", "행 18:23–21:17"],
        ["바울의 로마행", "AD 59–62", "예루살렘 → 가이사랴 → 로마(2년 구금)", "행 21:1–28:31"],
    ]
    return f"""<div class="note">원본 지도는 워크북의 『바울선교여행』 시트에 있는 이미지입니다. 아래 표는 지도에 표시된 연대와 사도행전의 여정 구간을 정리한 것입니다.</div>
{image_card("assets/images/paul-mission-map.jpg", "바울의 선교여행 지도", "1·2·3차 전도여행과 로마행 경로", True)}
<h3>여정 요약</h3>
{table(["구분", "연대(지도 표기)", "주요 지점", "성경 구절"], rows, "paul-table")}"""


# ---------------------------------------------------------------------------
# Page shell
# ---------------------------------------------------------------------------

CSS = """
:root {
  --bg: #f5f3ee;
  --panel: #ffffff;
  --ink: #1f2933;
  --muted: #64748b;
  --line: #e2e8f0;
  --accent: #1d4ed8;
  --accent-soft: #e8f0ff;
  --north: #1e40af;
  --south: #166534;
  --other: #475569;
  --shadow: 0 10px 30px rgba(15, 23, 42, .08);
  --radius: 14px;
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  background: var(--bg);
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Malgun Gothic", "Apple SD Gothic Neo", sans-serif;
  line-height: 1.6;
  font-size: 16px;
  overflow-x: clip;
}
.wrap { width: min(1180px, calc(100% - 32px)); margin: 0 auto; padding: 28px 0 80px; }
header.page-head { margin-bottom: 22px; padding-right: 56px; }
header.page-head h1 { margin: 0 0 6px; font-size: clamp(1.6rem, 4vw, 2.4rem); letter-spacing: -.02em; }
.win-close {
  position: fixed; top: 14px; right: 14px; z-index: 30;
  width: 42px; height: 42px; border-radius: 50%;
  display: grid; place-items: center;
  border: 1px solid var(--line); background: var(--panel); color: var(--ink);
  font-size: 1.3rem; line-height: 1; cursor: pointer; box-shadow: var(--shadow);
}
.win-close:hover { background: var(--accent-soft); color: var(--accent); border-color: var(--accent); }
.win-close:focus-visible { outline: 3px solid #93c5fd; outline-offset: 2px; }
header.page-head p { margin: 0; color: var(--muted); }
.acc-list { display: grid; gap: 12px; }
.acc-btn {
  width: 100%;
  display: flex; align-items: center; gap: 14px;
  padding: 18px 20px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--panel);
  color: var(--ink);
  font: inherit; font-weight: 700; font-size: 1.05rem;
  text-align: left;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(15,23,42,.04);
  transition: border-color .18s, box-shadow .18s, transform .18s;
}
.acc-btn:hover { border-color: #b9c7dc; box-shadow: var(--shadow); transform: translateY(-1px); }
.acc-btn:focus-visible { outline: 3px solid #93c5fd; outline-offset: 2px; }
.acc-btn .num {
  flex: 0 0 auto; width: 34px; height: 34px; border-radius: 10px;
  display: grid; place-items: center; background: var(--accent-soft); color: var(--accent);
  font-size: .9rem;
}
.acc-btn .label { flex: 1 1 auto; }
.acc-btn .chev { flex: 0 0 auto; color: var(--muted); transition: transform .2s; }
.acc-btn[aria-expanded="true"] { border-color: var(--accent); }
.acc-btn[aria-expanded="true"] .chev { transform: rotate(180deg); }
.acc-panel {
  margin-top: 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--panel);
  box-shadow: var(--shadow);
  animation: fade .2s ease-out;
}
@keyframes fade { from { opacity: 0; transform: translateY(-4px); } to { opacity: 1; transform: none; } }
.panel-head {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 16px;
  padding: 22px 24px 14px; border-bottom: 1px solid var(--line);
}
.panel-head h2 { margin: 0; font-size: 1.35rem; }
.panel-sub { margin: 4px 0 0; color: var(--muted); font-size: .92rem; }
.panel-close {
  flex: 0 0 auto; border: 1px solid var(--line); background: #f8fafc; color: var(--muted);
  border-radius: 8px; padding: 6px 12px; font: inherit; font-size: .85rem; cursor: pointer;
}
.panel-close:hover { color: var(--ink); background: #eef2f7; }
.panel-body { padding: 20px 24px 28px; }
.panel-body h3 { margin: 26px 0 10px; font-size: 1.08rem; }
.panel-body h3:first-child { margin-top: 4px; }
.note, .hint {
  background: #f8fafc; border: 1px solid var(--line); border-left: 4px solid var(--accent);
  border-radius: 8px; padding: 12px 14px; color: #475569; font-size: .92rem; margin: 0 0 16px;
}
.hint { border-left-color: #94a3b8; margin-top: 6px; }
.table-caption { margin: 14px 0 6px; font-weight: 600; color: #334155; }
.table-scroll { width: 100%; overflow-x: auto; -webkit-overflow-scrolling: touch; margin: 10px 0 18px; border: 1px solid var(--line); border-radius: 10px; }
.table-scroll table { width: 100%; min-width: 620px; border-collapse: collapse; font-size: .9rem; }
.table-scroll th, .table-scroll td { padding: 10px 12px; border-bottom: 1px solid var(--line); vertical-align: top; text-align: left; }
.table-scroll thead th { background: #f1f5f9; position: sticky; top: 0; font-weight: 700; white-space: nowrap; }
.table-scroll tbody tr:last-child td { border-bottom: 0; }
.table-scroll tbody tr:hover { background: #fafcff; }
.kings-table td:nth-child(5) { min-width: 420px; }
.rulers-table td:nth-child(4) { min-width: 320px; }
.returns-table td:nth-child(2) { min-width: 260px; }
.prophet-table td:nth-child(2) { min-width: 240px; }
.genealogy-table table { min-width: 560px; }
.badge {
  display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: .78rem;
  font-weight: 700; white-space: nowrap;
}
.b-north { color: var(--north); background: #e8efff; }
.b-south { color: var(--south); background: #e7f6ec; }
.b-other { color: var(--other); background: #eef2f7; }
.image-grid { display: grid; gap: 20px; align-items: start; }
.img-card { margin: 0; }
.img-card.wide { max-width: 1100px; }
.img-card.narrow { max-width: 760px; }
.img-button {
  display: block; width: 100%; padding: 0; border: 1px solid var(--line); border-radius: 12px;
  background: #fff; overflow: hidden; cursor: zoom-in; position: relative; box-shadow: 0 4px 16px rgba(15,23,42,.06);
}
.img-button img { display: block; width: 100%; height: auto; }
.zoom-hint {
  position: absolute; right: 12px; bottom: 12px; background: rgba(15,23,42,.78); color: #fff;
  font-size: .78rem; padding: 5px 10px; border-radius: 999px; opacity: 0; transition: opacity .18s;
}
.img-button:hover .zoom-hint, .img-button:focus-visible .zoom-hint { opacity: 1; }
.img-card figcaption { margin-top: 10px; color: var(--muted); font-size: .9rem; }
.notes { margin: 10px 0 18px; padding-left: 22px; color: #475569; }
.notes li { margin: 6px 0; }
.empty { color: var(--muted); font-style: italic; }
.lightbox[hidden] { display: none; }
.lightbox {
  position: fixed; inset: 0; z-index: 50; background: rgba(9, 14, 24, .9);
  display: flex; flex-direction: column; padding: 16px;
}
.lb-bar { display: flex; align-items: center; justify-content: space-between; gap: 12px; color: #e2e8f0; margin-bottom: 10px; }
.lb-title { font-weight: 700; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lb-tools { display: flex; align-items: center; gap: 6px; flex: 0 0 auto; }
.lb-tools button {
  border: 1px solid #475569; background: #1e293b; color: #e2e8f0; border-radius: 8px;
  min-width: 38px; height: 34px; padding: 0 10px; font: inherit; cursor: pointer;
}
.lb-tools button:hover { background: #334155; }
.lb-stage { flex: 1 1 auto; display: grid; place-items: center; min-height: 0; overflow: hidden; }
.lb-stage img { max-width: 100%; max-height: 100%; object-fit: contain; transform: scale(var(--zoom, 1)); transition: transform .12s; }
.lb-zoom { font-variant-numeric: tabular-nums; min-width: 52px; text-align: center; font-size: .9rem; }
footer.page-foot { margin-top: 34px; text-align: center; color: var(--muted); font-size: .85rem; }
@media (max-width: 640px) {
  .wrap { width: min(100% - 20px, 1180px); padding-top: 18px; }
  header.page-head { padding-right: 48px; }
  .win-close { top: 10px; right: 10px; width: 38px; height: 38px; }
  .acc-btn { padding: 14px 14px; font-size: 1rem; }
  .acc-btn .num { width: 30px; height: 30px; }
  .panel-head { padding: 16px 16px 12px; }
  .panel-body { padding: 16px 14px 22px; }
  .panel-head h2 { font-size: 1.15rem; }
  .table-scroll table { min-width: 560px; font-size: .86rem; }
  .lightbox { padding: 10px; }
  .lb-bar { flex-wrap: wrap; }
  .lb-title { width: 100%; }
}
"""

JS = """
(function () {
  const buttons = Array.from(document.querySelectorAll('.acc-btn'));
  const panels = Array.from(document.querySelectorAll('.acc-panel'));

  function closeAll() {
    panels.forEach(p => { p.hidden = true; });
    buttons.forEach(b => b.setAttribute('aria-expanded', 'false'));
  }

  function openPanel(btn) {
    const panel = document.getElementById(btn.dataset.target);
    if (!panel) return;
    const wasOpen = !panel.hidden;
    closeAll();
    if (!wasOpen) {
      panel.hidden = false;
      btn.setAttribute('aria-expanded', 'true');
      if (location.hash !== '#' + panel.id) history.replaceState(null, '', '#' + panel.id);
    } else {
      history.replaceState(null, '', location.pathname + location.search);
    }
  }

  buttons.forEach(btn => btn.addEventListener('click', () => openPanel(btn)));
  document.querySelectorAll('[data-close]').forEach(btn => btn.addEventListener('click', closeAll));

  const initial = location.hash && document.getElementById(location.hash.slice(1));
  if (initial && initial.classList.contains('acc-panel')) {
    initial.hidden = false;
    const btn = document.querySelector('.acc-btn[data-target="' + initial.id + '"]');
    if (btn) btn.setAttribute('aria-expanded', 'true');
  }

  // Image lightbox with zoom
  const box = document.getElementById('lightbox');
  const img = document.getElementById('lbImg');
  const title = document.getElementById('lbTitle');
  const zoomLabel = document.getElementById('lbZoom');
  let zoom = 1;
  function setZoom(next) {
    zoom = Math.min(3, Math.max(0.5, Math.round(next * 10) / 10));
    img.style.setProperty('--zoom', zoom);
    zoomLabel.textContent = Math.round(zoom * 100) + '%';
  }
  function closeBox() { box.hidden = true; img.removeAttribute('src'); }
  document.addEventListener('click', e => {
    const trigger = e.target.closest('[data-zoom-src]');
    if (!trigger) return;
    title.textContent = trigger.dataset.zoomTitle || '';
    img.src = trigger.dataset.zoomSrc;
    img.alt = trigger.dataset.zoomTitle || '';
    setZoom(1);
    box.hidden = false;
  });
  document.getElementById('lbClose').addEventListener('click', closeBox);
  box.addEventListener('click', e => { if (e.target === box || e.target.classList.contains('lb-stage')) closeBox(); });
  document.getElementById('lbIn').addEventListener('click', () => setZoom(zoom + 0.2));
  document.getElementById('lbOut').addEventListener('click', () => setZoom(zoom - 0.2));
  document.getElementById('lbReset').addEventListener('click', () => setZoom(1));
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !box.hidden) closeBox();
  });

  // 새 창으로 열린 경우 X 버튼으로 창을 닫고, 직접 열린 경우 성경 읽기 페이지로 돌아감
  const winClose = document.getElementById('winClose');
  if (winClose) {
    winClose.addEventListener('click', () => {
      if (window.opener && !window.opener.closed) {
        try { window.opener.focus(); } catch (e) {}
        window.close();
        setTimeout(() => {
          if (!window.closed) location.href = 'index.html';
        }, 250);
      } else {
        location.href = 'index.html';
      }
    });
  }
})();
"""


def build_html() -> str:
    wb = openpyxl.load_workbook(XLSX, data_only=True)
    kings_ws = wb[SH_KINGS]
    south_kings, north_kings = parse_kings(kings_ws)
    prophet_records = parse_prophet_chart(wb[SH_PROPHETS], south_kings, north_kings)
    gentile_groups = parse_gentiles(wb[SH_GENTILES])
    return_groups = parse_returns(wb[SH_RETURNS])

    sections = [
        ("sec-timeline", "역사 시간 정리", "구약·신약 성경 연대기 원본 이미지를 읽기 쉽게 정리했습니다.", render_timeline_section()),
        ("sec-kings", "남유다-북이스라엘의 역사", "왕들의 통치와 선지자 활동 시점을 연대별로 연결했습니다.", render_kings_section(south_kings, north_kings, prophet_records)),
        ("sec-gentiles", "이방 나라들의 통치자들", "앗수르·아람·애굽·바벨론·바사의 통치자와 성경 구절", render_gentiles_section(gentile_groups)),
        ("sec-returns", "1-2-3차 포로귀환 역사", "귀환, 성전 재건, 개혁, 성벽 재건의 연대표", render_returns_section(return_groups)),
        ("sec-paul", "바울선교여행", "1·2·3차 전도여행과 로마행 지도 및 요약", render_paul_section()),
        ("sec-genealogy", "아담의 계보", "겹치는 수명으로 본 하나님의 세계 관리 — 아담에서 아브라함까지", render_genealogy_section()),
    ]

    buttons = []
    panels = []
    for i, (sec_id, title, subtitle, body) in enumerate(sections, 1):
        buttons.append(
            f"""<button class="acc-btn" id="{sec_id}-btn" type="button" data-target="{sec_id}" aria-expanded="false" aria-controls="{sec_id}">
    <span class="num">{i}</span>
    <span class="label">{esc(title)}</span>
    <span class="chev" aria-hidden="true">⌄</span>
  </button>"""
        )
        panels.append(section_card(sec_id, title, subtitle, body))

    stamp = datetime.now().strftime("%Y-%m-%d")
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>성경 역사 · 연대 자료 모음</title>
<style>{CSS}</style>
</head>
<body>
<button class="win-close" id="winClose" type="button" title="창 닫기" aria-label="창 닫기">✕</button>
<div class="wrap">
  <header class="page-head">
    <h1>성경 역사 · 연대 자료 모음</h1>
    <p>0-bible.xlsx의 다섯 시트와 성경 연대 자료를 한 페이지로 정리했습니다. 버튼을 눌러 원하는 주제만 펼쳐 보세요.</p>
  </header>

  <nav class="acc-list" aria-label="주제 선택">
    {''.join(buttons)}
  </nav>

  {''.join(panels)}

  <footer class="page-foot">자료 원본: 0-bible.xlsx · 생성 {stamp}</footer>
</div>

<div class="lightbox" id="lightbox" hidden role="dialog" aria-modal="true" aria-label="이미지 확대 보기">
  <div class="lb-bar">
    <div class="lb-title" id="lbTitle"></div>
    <div class="lb-tools">
      <button type="button" id="lbOut" aria-label="축소">−</button>
      <span class="lb-zoom" id="lbZoom">100%</span>
      <button type="button" id="lbIn" aria-label="확대">+</button>
      <button type="button" id="lbReset">원본</button>
      <button type="button" id="lbClose" aria-label="닫기">닫기</button>
    </div>
  </div>
  <div class="lb-stage"><img id="lbImg" alt=""></div>
</div>

<script>{JS}</script>
</body>
</html>
"""


if __name__ == "__main__":
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(build_html())
    print(f"Wrote {OUT}")
