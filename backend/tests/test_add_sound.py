import pytest

from src.modules.description.add_sound import add_line

# #88의 변환 설정(AudioGroupId, StreamName, LanguageCode)으로 나오는 목록의 모양이에요.
MASTER = """#EXTM3U
#EXT-X-VERSION:4
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",NAME="original",LANGUAGE="kor",DEFAULT=YES,AUTOSELECT=YES,URI="index_original.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=1000000,CODECS="avc1.4d401e,mp4a.40.2",AUDIO="audio"
index_360p.m3u8
"""
SOUND2 = (
    '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",NAME="description",LANGUAGE="kor",'
    'DEFAULT=NO,AUTOSELECT=NO,URI="description/2/index.m3u8",'
    'CHARACTERISTICS="public.accessibility.describes-video"'
)


def test_second_sound_is_added_once():
    twice = add_line(add_line(MASTER, 1), 2)  # 해설을 고쳐서 다시 만든 경우
    lines = twice.splitlines()
    assert lines.pop(3) == SOUND2
    assert lines == MASTER.splitlines()  # 소리1과 화질은 그대로예요


def test_sound_not_separated():
    with pytest.raises(ValueError, match="먼저 나눠야"):
        add_line("#EXTM3U\n#EXTINF:6.0,\n0000.ts\n", 1)
