#!/usr/bin/env python3
"""
자막 변환·검증·WebVTT·빈 구간 계산 코드(subtitle_validator.py, agent_style_mapper.py) 단위 테스트.
"""

import re
import unittest

from agent_style_mapper import compile_subtitles, merge_stt_transcripts
from subtitle_validator import (
    export_i3_segments,
    export_webvtt,
    extract_dialogue_gaps,
    normalize_font_key,
    validate_subtitle_track,
)


class SubtitleCoreTests(unittest.TestCase):
    def test_font_key_normalization_and_aliases(self) -> None:
        self.assertEqual(normalize_font_key("CartoonB"), "hakgyo-dunggeunmiso")
        self.assertEqual(normalize_font_key("ComicB"), "bm-kkubulim")
        self.assertEqual(normalize_font_key("카툰·예능"), "hakgyo-dunggeunmiso")
        self.assertEqual(normalize_font_key("CodeR"), "d2coding")
        self.assertEqual(normalize_font_key("unknown-custom-font"), "pretendard")

    def test_yamnet_korean_mapping_and_no_english_leak(self) -> None:
        segs = [
            {"id": 1, "startMs": 0, "endMs": 3000, "cueType": "dialogue", "detail": "Speech", "confidence": 0.99},
            {"id": 2, "startMs": 3500, "endMs": 4800, "cueType": "sfx", "detail": "Shatter", "confidence": 0.32},
            {"id": 3, "startMs": 5000, "endMs": 6200, "cueType": "sfx", "detail": "Knock", "confidence": 0.46},
            {"id": 4, "startMs": 6500, "endMs": 7800, "cueType": "sfx", "detail": "UnlistedStrangeLabel", "confidence": 0.40},
            {"id": 5, "startMs": 8000, "endMs": 9200, "cueType": "sfx", "detail": "Shatter", "confidence": 0.12},
            {"id": 6, "startMs": 9500, "endMs": 12000, "cueType": "bgm", "detail": "Opera", "confidence": 0.35},
        ]
        track = compile_subtitles(segs, min_confidence=0.25)
        texts = [c["text"] for c in track["cues"]]
        self.assertEqual(texts[0], "[음성 대사 구간]")
        self.assertEqual(texts[1], "[유리가 와장창 깨짐]")
        self.assertEqual(texts[2], "[똑똑 노크 소리]")
        self.assertEqual(texts[3], "[효과음]")
        self.assertEqual(texts[4], "[알 수 없는 소리]")
        self.assertEqual(texts[5], "[♬ 성악·노래가 흐르는 음악]")
        for t in texts:
            self.assertIsNone(re.search(r"[A-Za-z]", t), f"영문 라벨 노출 감지: {t}")
        self.assertEqual(track["usedFonts"], ["pretendard", "hs-winter-snow", "gmarket-sans", "maruburi"])

    def test_stt_merge_and_webvtt_and_gaps(self) -> None:
        segs = [
            {"id": 1, "start_ms": 500, "end_ms": 3000, "kind": "dialogue", "detail": "Speech"},
            {"id": 2, "start_ms": 3200, "end_ms": 5000, "kind": "effect", "detail": "Alarm clock", "confidence": 0.5},
            {"id": 3, "start_ms": 6000, "end_ms": 9000, "kind": "dialogue", "detail": "Speech"},
        ]
        stt = [
            {"startMs": 600, "endMs": 2800, "speaker": "지연", "text": "여보세요?"},
            {"startMs": 6100, "endMs": 8900, "speaker": "민수", "text": "지금 당장 문 잠가!"},
        ]
        merged = merge_stt_transcripts(segs, stt)
        track = compile_subtitles(merged)

        vtt = export_webvtt(track)
        self.assertTrue(vtt.startswith("WEBVTT\n"))
        self.assertIn("00:00:00.500 --> 00:00:03.000\n(지연) 여보세요?", vtt)
        self.assertIn("[알람이 따르릉 울림]", vtt)
        self.assertNotIn("[[", vtt)

        snake = export_i3_segments(track, naming="snake")
        self.assertEqual(snake[1]["kind"], "effect")
        self.assertEqual(snake[0]["speaker"], "지연")

        gaps = extract_dialogue_gaps(track, total_duration_ms=10500, min_gap_ms=1000)
        self.assertEqual(gaps, [
            {"startMs": 3000, "endMs": 6000, "durationMs": 3000},
            {"startMs": 9000, "endMs": 10500, "durationMs": 1500},
        ])

    def test_validator_rejects_unsafe_values(self) -> None:
        bad_track = {
            "styles": {"default": {"fontKey": "pretendard", "fontScale": 0.5}},
            "cues": [
                {
                    "id": 1,
                    "startMs": 2000,
                    "endMs": 1000,
                    "cueType": "dialogue",
                    "text": "역전된 시간",
                },
                {
                    "id": 2,
                    "startMs": 1000,
                    "endMs": 2000,
                    "cueType": "sfx",
                    "text": "[번쩍임]",
                    "shake": {"hz": 4.0, "sec": 0.8},
                    "words": [{"text": "밖", "startMs": 500, "endMs": 1500}],
                    "motion": {
                        "keyframes": [
                            {"t": 0.0, "opacity": 1.0},
                            {"t": 0.15, "opacity": 0.0},
                            {"t": 0.30, "opacity": 1.0},
                            {"t": 0.45, "opacity": 0.0},
                            {"t": 0.60, "opacity": 1.0},
                            {"t": 0.75, "opacity": 0.0},
                            {"t": 0.90, "opacity": 1.0},
                        ]
                    },
                },
            ],
        }
        errs = validate_subtitle_track(bad_track)
        self.assertGreaterEqual(len(errs), 5)


if __name__ == "__main__":
    unittest.main()
