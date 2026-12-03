"""텔레그램 수집: 글 읽기·번호 빠짐 처리·날짜별 글 문서 합치기·PDF 판별(가짜 응답, 네트워크 없음)."""
import io
import json
import os
from datetime import datetime, timezone

from seed import telegram as tg

PAGE = """
<div class="tgme_widget_message_wrap js-widget_message_wrap">
 <div class="tgme_widget_message text_not_supported_wrap js-widget_message" data-post="chan/101">
  <div class="tgme_widget_message_text js-message_text" dir="auto">첫 줄<br/>둘째 줄 <a href="https://example.org/a.pdf">보고서</a>
   <a href="?q=%23tag">#tag</a></div>
  <div class="tgme_widget_message_footer"><a class="tgme_widget_message_date" href="https://t.me/chan/101">
   <time datetime="2026-10-25T14:18:30+00:00" class="time">23:18</time></a></div>
 </div>
</div>
<div class="tgme_widget_message_wrap js-widget_message_wrap">
 <div class="tgme_widget_message js-widget_message" data-post="chan/103">
  <a class="tgme_widget_message_photo_wrap" href="https://t.me/chan/103" style="width:800px;background-image:url('https://cdn.example.org/p1.jpg')"></a>
  <div class="tgme_widget_message_footer"><a class="tgme_widget_message_date" href="https://t.me/chan/103">
   <time datetime="2026-10-26T01:00:00+00:00" class="time">10:00</time></a></div>
 </div>
</div>
"""


def test_parse_text_links_time_photo():
    msgs = {m["id"]: m for m in tg.parse_messages(PAGE)}
    assert sorted(msgs) == [101, 103]
    a = msgs[101]
    assert a["text"].startswith("첫 줄\n둘째 줄 보고서")
    assert a["links"] == ["https://example.org/a.pdf"]          # 해시태그 같은 상대 주소는 뺀다
    assert a["when"] == datetime(2026, 10, 25, 14, 18, 30, tzinfo=timezone.utc)
    assert a["when"].astimezone(tg.KST).strftime("%m-%d %H:%M") == "10-25 23:18"
    b = msgs[103]
    assert b["text"] == "" and b["photos"] == ["https://cdn.example.org/p1.jpg"]


def test_not_found_detection():
    assert tg.is_not_found('<div class="tgme_widget_message_error">Post not found</div>')
    assert not tg.is_not_found(PAGE)


def test_merge_day_is_idempotent_and_ordered():
    kst = datetime(2026, 10, 25, 23, 18, tzinfo=tg.KST)
    p1 = {"id": 5, "text": "다섯", "links": [], "forward": ""}
    p2 = {"id": 3, "text": "셋", "links": ["https://x.y/z"], "forward": "채널A"}
    b = {5: tg.render("c", p1, kst, [], []), 3: tg.render("c", p2, kst, ["PDF: 3_a.pdf"], [])}
    once = tg.merge_day(None, b)
    assert once.index("=== 3 |") < once.index("=== 5 |")
    twice = tg.merge_day(once, b)
    assert twice == once                                          # 같은 글을 다시 넣어도 그대로
    more = tg.merge_day(once, {4: tg.render("c", {"id": 4, "text": "넷", "links": [], "forward": ""}, None, [], [])})
    assert set(tg.split_blocks(more)) == {3, 4, 5}
    assert "올라온 시각 확인 못 함" in more and "전달: 채널A" in more and "PDF: 3_a.pdf" in more


def test_clean_name_and_ext():
    assert tg.clean_name('a/b:c*"d?.pdf') == "a_b_c_d_.pdf"
    assert tg.ext_of("image/png", "https://x/y") == ".png"
    assert tg.ext_of(None, "https://x/y.webp") == ".webp"
    assert tg.ext_of(None, "https://x/y") == ".jpg"


def test_is_public_blocks_internal():
    assert not tg.is_public("http://127.0.0.1/x")
    assert not tg.is_public("http://169.254.169.254/latest")
    assert not tg.is_public("file:///etc/passwd")


class FakeResp(io.BytesIO):
    def __init__(self, data, headers=None, url="https://h.example/f"):
        super().__init__(data)
        self.headers, self._url = headers or {}, url

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_pdf_detected_by_magic_not_by_type(tmp_path, monkeypatch):
    monkeypatch.setattr(tg, "is_public", lambda u: True)
    hdr = {"Content-Disposition": 'attachment; filename="r.pdf"'}
    monkeypatch.setattr(tg, "open_url", lambda url, **k: FakeResp(b"%PDF-1.7 body", hdr))
    name = tg.save_pdf_if_pdf("https://h.example/x", 7, 1, str(tmp_path))
    assert name == "7_r.pdf" and (tmp_path / name).read_bytes().startswith(b"%PDF-")
    monkeypatch.setattr(tg, "open_url", lambda url, **k: FakeResp(b"<html>news</html>"))
    assert tg.save_pdf_if_pdf("https://h.example/y", 8, 1, str(tmp_path)) is None


def post(i, when="2026-10-25T14:00:00+00:00", **kw):
    d = {"id": i, "text": f"글{i}", "links": [], "raw_time": when,
         "when": datetime.fromisoformat(when), "photos": [], "forward": "", "docs": [], "video": False}
    d.update(kw)
    return d


def run_channel(monkeypatch, tmp_path, pages, singles, state, first_pages=3):
    monkeypatch.setattr(tg.time, "sleep", lambda s: None)
    monkeypatch.setattr(tg, "rclone_cat", lambda r: None)
    monkeypatch.setattr(tg, "save_photo", lambda u, base: os.path.basename(base) + ".jpg")
    monkeypatch.setattr(tg, "save_pdf_if_pdf", lambda *a, **k: None)
    calls = []

    def get_page(ch, before=None):
        calls.append(before)
        return pages.get(before, [])
    monkeypatch.setattr(tg, "get_page", get_page)
    monkeypatch.setattr(tg, "get_post", lambda ch, pid: singles.get(pid, (None, "failed")))
    cfg = {"name": "c", "label": "라벨", "first_pages": first_pages}
    stat = tg.collect_channel(cfg, state, str(tmp_path), "seed:x")
    return stat, calls


def test_first_run_goes_back_first_pages_and_handles_gaps(tmp_path, monkeypatch):
    pages = {None: [post(i) for i in range(21, 41) if i != 30],
             21: [post(i) for i in range(1, 21)]}
    singles = {30: (None, "deleted")}
    state = {}
    stat, calls = run_channel(monkeypatch, tmp_path, pages, singles, state, first_pages=2)
    assert calls == [None, 21]                                     # 2쪽까지만
    assert state["last_id"] == 40 and state["deleted"] == [30] and stat["삭제"] == 1 and stat["글"] == 39
    txt = (tmp_path / "13_텔레그램" / "라벨" / "2026-10-25" / "2026-10-25_글.txt").read_text(encoding="utf-8")
    assert "=== 1 |" in txt and "=== 40 |" in txt and "=== 30 |" not in txt


def test_next_run_reads_only_until_last_id_and_retries_failed(tmp_path, monkeypatch):
    pages = {None: [post(i) for i in range(43, 63)], 43: [post(i) for i in range(41, 43)] + []}
    state = {"last_id": 40, "deleted": [], "pending": {}}
    singles = {}
    stat, calls = run_channel(monkeypatch, tmp_path, pages, singles, state)
    assert calls == [None, 43]                                     # 40 까지 닿으면 멈춤
    assert state["last_id"] == 62 and stat["글"] == 22 and stat["못받음"] == 0
    # 한 글을 못 열면 pending 에 남고 마지막 번호는 그대로 앞으로 감
    pages = {None: [post(i) for i in range(63, 83) if i != 70]}
    stat, _ = run_channel(monkeypatch, tmp_path, pages, {}, state)
    assert state["last_id"] == 82 and state["pending"] == {"70": 1} and stat["못받음"] == 1
    # 다음 실행에서 열리면 받고 pending 에서 빠짐
    pages = {None: [post(i) for i in range(83, 85)]}
    stat, _ = run_channel(monkeypatch, tmp_path, pages, {70: (post(70), None)}, state)
    assert state["pending"] == {} and stat["글"] == 3


def test_empty_page_is_failure(tmp_path, monkeypatch):
    import pytest
    with pytest.raises(RuntimeError):
        run_channel(monkeypatch, tmp_path, {None: []}, {}, {})


def test_main_fail_count_and_state_file(tmp_path, monkeypatch):
    monkeypatch.setattr(tg, "rclone_cat", lambda r: None)
    monkeypatch.setattr(tg, "get_page", lambda ch, before=None: [])
    out = str(tmp_path / "o")
    assert tg.main(["collect", "--out", out]) == 0                 # 1·2번째 실패는 알림 없음
    # 이후 실행은 드라이브에 올라간 진행 기록을 읽어 이어 센다
    monkeypatch.setattr(tg, "rclone_cat",
                        lambda r: open(os.path.join(out, tg.PROG), encoding="utf-8").read() if r.endswith(tg.PROG) else None)
    assert tg.main(["collect", "--out", out]) == 0
    assert tg.main(["collect", "--out", out]) == 1                 # 3번째에서 한 번 알림
    assert json.load(open(os.path.join(out, tg.PROG), encoding="utf-8"))["meritz_research"]["fail"] == 3
