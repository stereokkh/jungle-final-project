"""대시보드 시험: ..\\yolo-world\\.venv\\Scripts\\python -m unittest test_dashboard

API 설정, 녹화, 마무리, 목록과 삭제, 탭마다 주는 자료. 모두 임시 폴더에서 한다. Gemini는 부르지 않는다.
"""

import io
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import api
import finish
import record
import shelf
import view
from jobs import Refused
from test_server import Base as ServerBase, wait

KEY = "fake-key-0123456789"
DONE = 'import json; print(json.dumps({"step": "원본 영상 저장"})); print(json.dumps({"step": "", "trouble": ""}))'


def put(file, what):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(what, ensure_ascii=False), encoding="utf-8")


def bundle(n, start, end, **more):
    return {"n": n, "start": start, "end": end, "asked": True, "slots": [{"start": start + 1, "end": end}], "sent": end, "late": 0, **more}


class Folder(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.root = Path(box.name)
        self.out, self.videos, self.parts = (self.root / x for x in ("out", "videos", "parts"))

    def add(self, name, video=None, state=None, buffers=(bundle(1, 0, 15),)):
        put(self.out / name / "index.json", {"video": str(video or ""), "duration": 15, "buffers": list(buffers)})
        (self.out / name / "001").mkdir()
        (self.out / name / "001" / "0000.000.jpg").write_bytes(b"jpg")
        if state:
            put(self.out / name / "state.json", state)
        return self.out / name

    def shelf(self, code=DONE):
        one = shelf.Shelf(self.out, self.videos, self.parts, command=[sys.executable, "-X", "utf8", "-c", code])
        self.addCleanup(one.stop)
        return one


class ApiTest(unittest.TestCase):
    def test_off_never_calls_even_when_the_pc_has_a_key(self):
        with patch.dict("os.environ", {"VLM": "gemini", "GEMINI_API_KEY": "pc"}):
            env = api.check({"on": False, "key": KEY}).env()
        self.assertFalse({"VLM", *api.KEYS} & set(env))

    def test_typed_key_goes_only_to_the_program(self):
        with patch.dict("os.environ", {"GOOGLE_API_KEY": "pc"}):
            one = api.check({"on": True, "key": f" {KEY} ", "model": "gemini-3.5-flash-lite"})
            env = one.env()
        self.assertEqual((env["GEMINI_API_KEY"], env["VLM"], env["VLM_MODEL"]), (KEY, "gemini", "gemini-3.5-flash-lite"))
        self.assertNotIn("GOOGLE_API_KEY", env)
        for text in (repr(one), json.dumps(one.note()), one.hide(f"오류 {KEY}!")):
            self.assertNotIn(KEY, text)

    def test_strange_settings_are_refused(self):
        with patch.object(api.vlm, "has_key", lambda: False):
            for ask in ([], {}, {"on": 1}, {"on": True}, {"on": True, "key": "a\nb"}, {"on": True, "key": 3}, {"on": True, "key": KEY, "model": "../x"},
                        {"on": True, "key": KEY, "voice": "x"}):
                with self.subTest(ask), self.assertRaises(Refused):
                    api.check(ask)


class ModelTest(unittest.TestCase):
    GOT = {"gemini-3.5-flash-lite": ["generateContent"], "gemini-new": ["generateContent"], "gemini-vec": ["embedContent"],
           "gemini-3.8-flash-tts": ["generateContent"], "gemini-3.1-flash-image": ["generateContent"], "gemini-2.5-flash-preview-tts": ["generateContent"]}

    def setUp(self):
        api.seen.clear()
        self.addCleanup(api.seen.clear)

    def test_wrong_models_are_told_apart(self):
        good = [("model", "gemini-3.5-flash-lite"), ("model", "gemini-new"), ("tts", "gemini-3.8-flash-tts")]
        bad = [("model", "gemini-3.5-flash-lit"), ("model", "gemini-vec"), ("model", "gemini-3.8-flash-tts"), ("model", "gemini-3.1-flash-image"),
               ("tts", "gemini-3.5-flash-lite"), ("tts", "gemini-3.8-flash-lite-tts"), ("tts", "gemini-2.5-flash-preview-tts"), ("model", "GEMINI-3"), ("model", "../x")]
        for one in good:
            self.assertEqual(api.wrong(*one, self.GOT), "", one)
        for one in bad:
            self.assertTrue(api.wrong(*one, self.GOT), one)
        self.assertEqual(api.wrong("model", "gemini-3.5-flash-lite", None), "")  # 구글의 목록만 안 될 때는 아는 모델을 막지 않는다
        self.assertIn("확인하지 못했습니다", api.wrong("model", "gemini-new", None))

    def test_start_is_refused_before_any_paid_call(self):
        with patch.object(api, "fetch", lambda key: self.GOT):
            api.ready(api.check({"on": True, "key": KEY, "model": "gemini-3.5-flash-lite", "voice": "gemini", "tts": "gemini-3.8-flash-tts"}))
            for more in ({"model": "gemini-nope"}, {"voice": "gemini", "tts": "gemini-nope-tts"}):
                with self.subTest(more), self.assertRaisesRegex(Refused, "없는 모델"):
                    api.ready(api.check({"on": True, "key": KEY, "model": "gemini-3.5-flash-lite"} | more))
            api.ready(api.check({"on": False}))

    def test_bad_key_and_no_network(self):
        class Bad(Exception):
            code = 400
        with patch.object(api, "fetch", side_effect=Bad(f"key {KEY}")), self.assertRaises(Refused) as got:
            api.look({"key": KEY})
        self.assertNotIn(KEY, str(got.exception))
        with patch.object(api, "fetch", side_effect=OSError):
            self.assertFalse(api.look({"key": KEY})["sure"])

    def test_list_is_remembered_without_the_key(self):
        with patch.object(api, "fetch", return_value=self.GOT) as asked:
            for _ in range(3):
                told = api.look({"key": KEY, "model": "gemini-nope", "tts": ""})
            api.look({"key": KEY + "2"})
        self.assertEqual(asked.call_count, 2)
        self.assertTrue(told["model"]["gemini-nope"] and not told["model"]["gemini-3.5-flash-lite"])
        self.assertNotIn(KEY, repr(api.seen))

    def test_voice_model_goes_to_the_program(self):
        one = api.check({"on": True, "key": KEY, "voice": "gemini", "tts": "gemini-3.8-flash-lite-tts"})
        self.assertEqual((one.env()["TTS_MODEL"], one.note()["tts"]), ("gemini-3.8-flash-lite-tts",) * 2)
        self.assertEqual(api.check({"on": True, "key": KEY, "tts": "gemini-3.8-flash-tts"}).tts, "")  # 윈도우 목소리면 쓰지 않는다

    def test_thinking_fits_every_listed_model(self):
        import vlm
        self.assertLessEqual(vlm.QUICK, set(api.KNOWN["model"]))
        self.assertFalse({"gemini-3.8-flash", "gemini-4-carbon", "gemini-4-neon", "gemini-4-hydrogen"} & vlm.QUICK)


class RefusedTest(unittest.TestCase):
    """모델이 맞지 않아 400이 되풀이되면 그만 보낸다. 묶음 하나만 거절됐으면 계속 보낸다."""

    def ask(self, answers):
        import vlm
        with tempfile.TemporaryDirectory() as root:
            called, bundler = [], type("B", (), {"answer": lambda *a: None, "failed": lambda *a: None})()

            def call(folder, emit):
                called.append(folder.name)
                if answers[len(called) - 1]:
                    return "글", "메모"
                raise vlm.Failed("400", bad=True)

            one = vlm.Teller(Path(root), call)
            for n in range(1, len(answers) + 1):
                (Path(root) / f"{n:03d}").mkdir()
                one.ask({"asked": True, "n": n})
                one.take(bundler, 5)
            one.close()
            return len(called)

    def test_stop_only_when_nothing_ever_worked(self):
        self.assertEqual(self.ask([0, 0, 0, 0, 0]), 3)
        self.assertEqual(self.ask([0, 1, 0, 0, 0, 0]), 6)

    def test_voice_stops_too(self):
        import vlm
        said = []

        def speak(text):
            said.append(text)
            raise vlm.Failed("400", bad=True)

        call = finish.patient(speak, 0, wait=0)
        for text in "abcde":
            with self.assertRaises(vlm.Failed):
                call(text)
        self.assertEqual(said, ["a", "b", "c"])


class FilmTest(Folder):
    def test_recording_keeps_time_and_size_and_gains_sound(self):
        """창 크기가 바뀌고 그림이 뜸하게 와도 영상의 시각은 분석의 시각과 같다."""
        import av

        folder = self.out / "a"
        folder.mkdir(parents=True)

        def jpeg(w, h, light):
            import cv2
            return cv2.imencode(".jpg", np.full((h, w, 3), light, np.uint8))[1].tobytes()

        shots = [(0.0, jpeg(320, 180, 0)), (0.4, b""), (1.0, jpeg(320, 180, 255)), (3.5, jpeg(180, 180, 255)), (4.0, b"")]
        record.write((("J", t, body) for t, body in shots), folder / "video.mkv")
        (folder / "sound.pcm").write_bytes((np.sin(np.arange(16000 * 4) / 8) * 9000).astype(np.int16).tobytes())
        finish.film(folder)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["video.mp4"])
        with av.open(str(folder / "video.mp4")) as box:
            got = [(f.time, f.to_ndarray(format="gray")) for f in box.decode(video=0)]
            self.assertAlmostEqual(float(box.streams.audio[0].duration * box.streams.audio[0].time_base), 4, delta=0.1)
        self.assertEqual([round(t, 2) for t, _ in got], [t for t, _ in shots])
        self.assertTrue(got[1][1].mean() < 10 and got[2][1].mean() > 240)
        self.assertEqual(got[3][1].shape, (180, 320))
        self.assertTrue(got[3][1][:, :60].mean() < 20 < 200 < got[3][1][:, 100:220].mean())

    def test_slow_recorder_does_not_hold_the_analysis(self):
        gate = threading.Event()

        class Slow(io.RawIOBase):
            def write(self, _):
                gate.wait(5)

        run = type("Run", (), {"stdin": Slow()})()
        film = record.Film(run)
        for i in range(record.WAITING + 20):
            film.show(i / 10, b"x")
        self.assertGreater(film.lost, 10)
        gate.set()
        film.close()


class NarrateTest(Folder):
    def narrate(self, says, buffers, seconds=2.0, speak=True):
        import voice

        folder = self.out / "a"
        for b, say in zip(buffers, says):
            put(folder / f"{b['n']:03d}" / "answer.json", say if isinstance(say, dict) else {"say": say, "memo": "", "took": 1.0})
        self.spoken = []

        def talk(text):
            self.spoken.append(text)
            if text == "고장":
                raise voice.Failed("목소리를 만들지 못했습니다.")
            return np.full(int(voice.RATE * (20 if text == "길다" else seconds)), 0.1, np.float32)

        with patch.object(finish, "tell"):
            return finish.narrate(folder, buffers, talk if speak else None, fit=lambda clip, room: clip if len(clip) / voice.RATE <= room else None)

    def test_every_answer_has_a_reason_and_voices_do_not_overlap(self):
        buffers = [bundle(n, n * 15 - 15, n * 15) for n in range(1, 6)]
        rows = self.narrate(["하나", "", "길다", "고장", {"error": "한도를 넘었습니다."}], buffers)
        self.assertEqual([r["state"] for r in rows], ["placed", "empty", "long", "voiceless", "failed"])
        self.assertEqual((rows[0]["start"], rows[0]["end"]), (1.0, 3.0))
        self.assertTrue(all(r["why"] for r in rows[2:]))
        self.assertEqual(finish.read(self.out / "a" / "narration.json"), rows)

    def test_same_slot_twice(self):
        both = [bundle(1, 0, 15, slots=[{"start": 5, "end": 8}]), bundle(2, 1, 15, slots=[{"start": 5, "end": 8}])]
        rows = self.narrate(["하나", "둘"], both)
        self.assertEqual([r["state"] for r in rows], ["placed", "overlap"])

    def test_doing_it_again_does_not_pay_twice(self):
        buffers = [bundle(1, 0, 15)]
        first = self.narrate(["하나"], buffers)
        self.assertEqual((self.spoken, self.narrate(["하나"], buffers), self.spoken), (["하나"], first, []))
        self.assertEqual(self.narrate(["둘"], buffers)[0]["text"], "둘")
        self.assertEqual(self.spoken, ["둘"])

    def test_stopping_twice_does_not_pay_again(self):
        buffers = [bundle(n, n * 15 - 15, n * 15) for n in range(1, 4)]
        self.narrate(["하나", "둘", "셋"], buffers)
        real = finish.save

        def cut(file, what):
            real(file, what)
            raise KeyboardInterrupt

        with patch.object(finish, "save", cut), self.assertRaises(KeyboardInterrupt):
            self.narrate(["하나", "둘", "셋"], buffers)
        self.narrate(["하나", "둘", "셋"], buffers)
        self.assertEqual(self.spoken, [])

    def test_paid_voice_waits_its_turn_and_tries_again(self):
        from vlm import Failed
        calls, now = [], [0.0]

        def talk(text):
            calls.append((text, now[0]))
            if text == "키":
                raise Failed("키가 틀렸습니다.", True)
            if text == "바쁨" and len(calls) < 3:
                raise Failed("한도를 넘었습니다.")
            return text

        with patch.object(finish.time, "monotonic", lambda: now[0]), patch.object(finish.time, "sleep", lambda s: now.__setitem__(0, now[0] + s)):
            call = finish.patient(talk, 6)
            self.assertEqual([call("하나"), call("바쁨")], ["하나", "바쁨"])
            for _ in range(2):
                with self.assertRaises(Failed):
                    call("키")
        self.assertEqual([t for t, _ in calls], ["하나", "바쁨", "바쁨", "키"])
        self.assertTrue(all(b - a >= 6 for (_, a), (_, b) in zip(calls, calls[1:])))

    def test_bundle_without_an_answer_is_told(self):
        put(self.out / "a" / "asked.json", {"model": "m"})
        [row] = self.narrate([], [bundle(1, 0, 15)])
        self.assertEqual((row["state"], bool(row["why"])), ("failed", True))

    def test_without_voice_the_text_remains(self):
        self.assertEqual([(r["state"], r["text"]) for r in self.narrate(["하나"], [bundle(1, 0, 15)], speak=False)], [("voiceless", "하나")])


class TextTest(Folder):
    def test_boxes_follow_a_resized_window(self):
        folder = self.out / "a"
        folder.mkdir(parents=True)
        line = {"text": "승리했습니다", "score": 0.9, "box": [0, 0, 90, 90]}
        logs = [{"t": 1.0, "size": [180, 180], "lines": [line]}, {"t": 1.5, "size": [180, 180], "lines": [line]}, {"t": 2.0, "size": [180, 180], "lines": []}]
        (folder / "ocr.jsonl").write_text("\n".join(map(json.dumps, logs)) + '\n{"t": 2.5, "li', encoding="utf-8")
        with patch.object(finish, "size_of", lambda _: (320, 180)):
            got = finish.texts(folder, "x")
        [row] = got["rows"]
        self.assertEqual((row["text"], row["start"], got["boxes"]), ("승리했습니다", 1.0, True))
        self.assertEqual(row["box"], [round(70 / 320, 4), 0.0, round(160 / 320, 4), 0.5])


class ViewTest(Folder):
    def test_nothing_logged_falls_back_to_the_bundles(self):
        folder = self.add("a")
        (folder / "ocr.jsonl").write_text("", encoding="utf-8")
        self.assertIsNone(finish.texts(folder, None))
        put(folder / "001" / "bundle.json", {"texts": {"칸": [{"start": 1, "end": 2, "text": "글", "area": "킬로그", "order": 0}]}})
        put(folder / "ocr.json", {"boxes": True, "rows": []})
        got = view.ocr(folder, finish.read(folder / "index.json"))
        self.assertEqual(([r["text"] for r in got["rows"]], got["boxes"]), (["글"], False))

    def test_voice_that_became_words_later_is_not_told_twice(self):
        folder = self.add("a", buffers=[bundle(1, 0, 15), bundle(2, 15, 30)])
        put(folder / "001" / "bundle.json", {"voices": [{"start": 5, "end": 7}, {"start": 13.6, "end": 15}]})
        put(folder / "002" / "bundle.json", {"speech": [{"start": 13.6, "end": 16.7, "text": "긴장해라"}]})
        rows = view.audio(folder, finish.read(folder / "index.json"))["rows"]
        self.assertEqual([(r["kind"], r["start"]) for r in rows], [("other", 5), ("speech", 13.6)])

    def test_every_changed_area_and_resent_frame_keeps_its_reason(self):
        folder = self.add("a", buffers=[bundle(1, 0, 15), bundle(2, 15, 30)])
        why = [{"kind": k, "what": k, "frame_t": 14, "detail": {"name": a}} for k, a in (("object", "차"), ("pixel", "체력"), ("pixel", "지도"))]
        put(folder / "001" / "bundle.json", {"frames": [{"t": 14, "file": "0014.000.jpg", "base": False, "why": why}, {"t": 12, "file": "0012.000.jpg", "base": True, "why": why[1:2]}]})
        put(folder / "002" / "bundle.json", {"before": {"t": 14, "file": "0014.000.jpg"}})
        put(folder / "asked.json", {})
        put(folder / "002" / "answer.json", {"error": "보내지 않음", "unsent": True})
        a, b = view.frames(folder, finish.read(folder / "index.json"))["batches"]
        self.assertEqual([(f["kind"], f["areas"]) for f in a["frames"]], [("base", ["체력"]), ("roi", ["체력", "지도"])])
        self.assertEqual((b["frames"][0]["kind"], b["frames"][0]["came"], b["state"]), ("roi", "again", "unsent"))

    def test_frames_are_what_was_really_sent(self):
        folder = self.add("a", buffers=[bundle(1, 0, 15), bundle(2, 15, 30), bundle(3, 30, 45, asked=False, skip="말만 있음")])
        first = {"t": 0.0, "file": "0000.000.jpg"}
        pixel = {"t": 3.1, "file": "0003.100.jpg", "base": False, "why": [{"kind": "pixel", "what": "체력 칸이 40% 바뀜", "frame_t": 3.1, "detail": {"name": "체력"}}]}
        put(folder / "001" / "bundle.json", {"frames": [first, pixel], "carried": None, "before": None})
        put(folder / "001" / "answer.json", {"say": "", "memo": ""})
        put(folder / "002" / "bundle.json", {"frames": [{"t": 16.0, "file": "0016.000.jpg"}], "carried": {"frames": [{"t": 14.0, "file": "0014.000.jpg"}]},
                                             "before": {"t": 12.0, "file": "0012.000.jpg"}})
        put(folder / "003" / "bundle.json", {"frames": []})
        put(folder / "asked.json", {"model": "m"})
        a, b, c = view.frames(folder, finish.read(folder / "index.json"))["batches"]
        self.assertEqual([(f["t"], f["kind"], f["areas"]) for f in a["frames"]], [(0.0, "base", []), (3.1, "roi", ["체력"])])
        self.assertEqual([(f["t"], f["came"]) for f in b["frames"]], [(12.0, "again"), (14.0, "passed"), (16.0, "")])
        self.assertEqual(([x["state"] for x in (a, b, c)], c["why"], b["start"], b["own"]), (["given", "lost", "skip"], "말만 있음", 12.0, 15))
        (folder / "asked.json").unlink()
        (folder / "001" / "answer.json").unlink()
        self.assertEqual([x["state"] for x in view.frames(folder, finish.read(folder / "index.json"))["batches"]], ["off", "off", "skip"])

    def test_sounds_cut_by_bundles_are_joined_and_overlaps_stay(self):
        folder = self.add("a", buffers=[bundle(1, 0, 15), bundle(2, 15, 30)])
        put(folder / "001" / "bundle.json", {"speech": [{"start": 2, "end": 4, "text": "안녕", "who": "화자1"}],
                                             "sounds": [{"start": 1, "end": 15, "text": "음악", "group": "음악"}, {"start": 3, "end": 5, "text": "총소리", "group": "총소리", "score": 0.7}]})
        put(folder / "002" / "bundle.json", {"sounds": [{"start": 15, "end": 20, "text": "음악", "group": "음악"}], "voices": [{"start": 21, "end": 22}]})
        rows = view.audio(folder, finish.read(folder / "index.json"))["rows"]
        self.assertEqual([(r["kind"], r["start"], r["end"], r["in"]) for r in rows], [("music", 1, 20, [1, 2]), ("speech", 2, 4, [1]), ("effect", 3, 5, [1]), ("other", 21, 22, [2])])


class ShelfTest(Folder):
    def states(self, one):
        return {r["name"]: r["state"] for r in one.list()}

    def test_from_start_to_done_and_key_is_forgotten(self):
        one = self.shelf()
        one.begin("a", api.Api(True, "gemini-x", "windows", KEY))
        self.assertEqual(self.states(one), {"a": "run"})
        self.files("a")
        one.ended("a")
        wait(lambda: self.states(one) == {"a": "done"})
        self.assertFalse(one.keys)
        self.assertFalse([f for f in self.root.rglob("*") if f.is_file() and KEY.encode() in f.read_bytes()])

    def files(self, name):
        put(self.out / name / "index.json", {"video": "", "duration": 15, "buffers": [bundle(1, 0, 15)]})

    def test_failure_keeps_what_was_made(self):
        one = self.shelf()
        for name in "ab":
            one.begin(name, api.Api(True, "gemini-x", "windows", KEY))
        self.files("a")
        one.ended("a", f"멈췄습니다 {KEY}")
        one.ended("b", "켜지지 않았습니다.")
        wait(lambda: self.states(one) == {"a": "fail", "b": "fail"})
        rows = {r["name"]: r for r in one.list()}
        self.assertEqual((rows["a"]["open"], rows["b"]["open"], rows["a"]["error"]), (True, False, "멈췄습니다 (API 키)"))

    def test_restart_finishes_what_was_cut(self):
        self.add("a", state={"state": "run", "error": "", "made": 1, "api": {}})
        self.add("b", state={"state": "finish", "error": "", "made": 2, "api": {"on": True, "model": "m", "voice": "windows"}})
        put(self.out / "c" / "state.json", {"state": "run", "error": "", "made": 3, "api": {}})
        self.add("d")
        one = self.shelf()
        wait(lambda: self.states(one) == {"a": "fail", "b": "done", "c": "fail", "d": "done"})
        self.assertEqual({r["name"]: r["error"] for r in one.list()}["a"], shelf.CUT)

    def test_broken_finish_is_told(self):
        self.add("a", state={"state": "finish", "error": "", "made": 1, "api": {}})
        one = self.shelf("import sys; sys.exit('디스크가 가득 찼습니다.')")
        wait(lambda: self.states(one) == {"a": "fail"})
        self.assertEqual(one.list()[0]["error"], "디스크가 가득 찼습니다.")

    def test_delete_removes_everything_of_one_test_only(self):
        self.videos.mkdir()
        shared, own = self.videos / "a.mp4", self.videos / "b.mp4"
        for v in (shared, own):
            v.write_bytes(b"v")
        for name, video in (("a", shared), ("a (글자)", shared), ("b", own)):
            self.add(name, video)
            put(self.parts / name / "texts.json", {})
        one = self.shelf()
        one.delete("b")
        self.assertEqual(sorted(p.name for d in (self.out, self.videos, self.parts) for p in d.iterdir()), ["a", "a", "a (글자)", "a (글자)", "a.mp4"])
        one.delete("a")  # 다른 테스트가 같은 영상을 쓴다
        self.assertTrue(shared.is_file() and (self.out / "a (글자)" / "index.json").is_file())
        self.assertFalse(list(one.bin.iterdir()))

    def test_last_user_of_a_shared_video_takes_it_away(self):
        self.videos.mkdir()
        video, far = self.videos / "a.mp4", self.root / "내 영상.mp4"
        video.write_bytes(b"v")
        far.write_bytes(b"v")
        for name, v in (("a", video), ("a (글자)", video), ("b", far)):
            self.add(name, v)
        one = self.shelf()
        for name in ("a", "a (글자)", "b"):
            one.delete(name)
        self.assertEqual((list(self.videos.iterdir()), far.is_file()), ([], True))

    def test_delete_and_upload_do_not_wait_for_each_other(self):
        from jobs import Jobs
        jobs = Jobs(self.videos, self.out, [sys.executable, "-c", ""])
        one = self.shelf()
        one.jobs, jobs.shelf = jobs, one
        self.add("a")
        real, inside = shelf.Shelf.move, threading.Event()

        def slow(what, to):
            inside.set()
            threading.Event().wait(0.5)
            real(what, to)

        with patch.object(one, "move", slow):
            both = [threading.Thread(target=one.delete, args=("a",), daemon=True),
                    threading.Thread(target=lambda: inside.wait() and jobs.save("b.mp4", io.BytesIO(b"v"), 1, api=api.Api()), daemon=True)]
            for t in both:
                t.start()
            for t in both:
                t.join(8)
        self.assertFalse(any(t.is_alive() for t in both))
        wait(lambda: self.states(one) == {"b": "fail"})

    def test_full_disk_does_not_stop_the_next_one(self):
        one = self.shelf()
        for name in "ab":
            one.begin(name, api.Api())
            self.files(name)
        with patch.object(shelf, "save", side_effect=OSError(28, "No space left")):
            one.ended("a")
            wait(lambda: self.states(one)["a"] == "done")
        one.ended("b")
        wait(lambda: self.states(one) == {"a": "done", "b": "done"})

    def test_one_broken_result_does_not_hide_the_others(self):
        self.add("a")
        self.add("b", buffers=[{}])
        self.add("c", state={"state": "done", "made": "x"})
        one = self.shelf()
        self.assertEqual(self.states(one), {"a": "done", "b": "fail", "c": "done"})
        one.delete("b")
        self.assertEqual(set(self.states(one)), {"a", "c"})

    def test_delete_refuses_working_and_strange_names(self):
        self.add("a", state={"state": "done", "error": "", "made": 1, "api": {}})
        one = self.shelf()
        one.write("a", state="run")
        for name, code in (("a", 409), ("", 404), ("..", 404), ("없음", 404), ("a/001", 404), ("..\\out", 404)):
            with self.subTest(name), self.assertRaises(Refused) as why:
                one.delete(name)
            self.assertEqual(why.exception.status, code)

    def test_delete_that_cannot_finish_changes_nothing(self):
        self.videos.mkdir()
        own = self.videos / "a.mp4"
        own.write_bytes(b"v")
        self.add("a", own)
        one, real = self.shelf(), shelf.Shelf.move

        def move(what, to):
            if what.name == "a":
                raise PermissionError
            real(what, to)

        with patch.object(one, "move", move), self.assertRaises(Refused):
            one.delete("a")
        self.assertTrue(own.is_file() and (self.out / "a" / "index.json").is_file())


    def test_video_moved_from_another_computer(self):
        self.videos.mkdir(parents=True)
        for name, wrote in (("a", "/data/videos/a.mp4"), ("b", "C:\\\\x\\\\videos\\\\b.mp4")):
            (self.videos / f"{name}.mp4").write_bytes(b"v")
            self.add(name, video=wrote.replace("\\\\", "\\"), state={"state": "done", "error": "", "made": 1})
        one = self.shelf()
        self.assertEqual([one.video(n).name for n in "ab"], ["a.mp4", "b.mp4"])
        one.delete("a")
        self.assertEqual([f.name for f in self.videos.iterdir()], ["b.mp4"])


class PageTest(ServerBase):
    def send(self, path, body=b"", **headers):
        import http.client
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        line.request("POST", path, body, {"Origin": f"http://127.0.0.1:{self.port}", **headers})
        got = line.getresponse()
        body = json.loads(got.read())
        line.close()
        return got.status, body

    def test_tabs_and_pages(self):
        from urllib.parse import quote
        self.assertEqual([r["name"] for r in json.loads(self.get("/tests.json")[1])["tests"]], ["실시간 처리 성능_게임"])
        name = quote("실시간 처리 성능_게임")
        put(self.out / "실시간 처리 성능_게임" / "index.json", {"video": "", "duration": 15, "buffers": [bundle(1, 0, 15)]})
        for tab in ("meta", "frames", "audio", "ocr", "voice"):
            self.assertEqual(self.code(f"/test/{tab}.json?name={name}"), 200, tab)
        for path in (f"/test/x.json?name={name}", "/test/meta.json?name=..", "/thumb?name=..", "/web/..%2fserver.py", "/web/index.html"):
            self.assertIn(self.code(path), (400, 404), path)
        for file in (Path(__file__).parent / "web").glob("*.js"):
            answer, body = self.get(f"/web/{file.name}")
            self.assertEqual((answer.status, body), (200, file.read_bytes()))

    def test_key_is_never_answered(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": KEY}):
            body = self.get("/api.json")[1]
        self.assertTrue(json.loads(body)["key"] is True)
        self.assertNotIn(KEY.encode(), body)

    def test_host_photo_is_handed_to_one_analysis(self):
        self.assertEqual(self.send("/host", b"GIF89a")[0], 400)
        mark = self.send("/host", b"\xff\xd8\xff photo")[1]["id"]
        seen = []
        plan = json.dumps({"every": 2, "custom": None, "delay": 20, "host": {"id": mark, "name": "새봄"},
                           "api": {"on": True, "key": KEY, "model": "gemini-3.5-flash-lite", "voice": "none"}}).encode()
        with patch("api.models", return_value=None), patch("share.Share.start", lambda _, every, custom, which, delay: seen.append(which) or "공유"):
            self.assertEqual(self.send("/live/start?every=2", plan)[0], 200)
            self.assertEqual(self.send("/live/start?every=2", plan)[0], 400)  # 한 번 쓴 사진은 남아 있지 않다
        self.assertEqual((seen[0].host.name, seen[0].host.picture), ("새봄", b"\xff\xd8\xff photo"))
        self.assertNotIn("photo", repr(seen[0]))

    def test_models_page(self):
        with patch.object(api, "models", lambda key: {"gemini-3.5-flash-lite": ["generateContent"]}):
            code, told = self.send("/models", json.dumps({"key": KEY, "model": "gemini-x"}).encode())
            bad = [self.send("/models", b)[0] for b in (b"[", b"[]", json.dumps({"key": 3}).encode(), json.dumps({"key": KEY, "tts": []}).encode() + b" " * 9)]
            far = self.send("/models", b"{}", Origin="http://evil.example")[0]
        self.assertEqual((code, bad[0], bad[2], far), (200, 400, 400, 403))
        self.assertNotIn(KEY, json.dumps(told))
        self.assertTrue(told["model"]["gemini-x"])
        with patch.object(api, "fetch", lambda key: {}):
            setup = json.dumps({"custom": None, "api": {"on": True, "key": KEY, "model": "gemini-x"}}).encode()
            self.assertEqual(self.send("/live/start?every=2", setup)[0], 400)

    def test_delete_by_this_page_only(self):
        from urllib.parse import quote
        path = "/test/delete?name=" + quote("실시간 처리 성능_게임")
        self.assertEqual(self.send(path, Origin="http://evil.example")[0], 403)
        self.assertTrue((self.out / "실시간 처리 성능_게임").is_dir())
        self.assertEqual(self.send(path)[0], 200)
        self.assertFalse((self.out / "실시간 처리 성능_게임").exists())
        self.assertTrue(self.video.is_file())  # videos/ 밖의 영상은 이 프로그램의 것이 아니다
        self.assertEqual(self.send(path)[0], 404)


del ServerBase
if __name__ == "__main__":
    unittest.main()
