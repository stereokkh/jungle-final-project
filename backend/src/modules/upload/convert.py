"""올린 영상을 MediaConvert로 변환해요. 5초마다 처리 중인 영상을 확인해요.

uploading → (올리기 끝) → processing → (변환 끝) → review → (공개) → published
"""

import logging
import secrets
import threading
import time

import boto3
import psycopg
from botocore.exceptions import ClientError

from src.config import settings
from src.db import connect
from src.modules.jobs.queue import VERSIONS, request
from src.modules.stats.aws import CDN

logger = logging.getLogger("uvicorn.error")
REGION = "ap-northeast-2"
MAX_MS = 30 * 60_000  # 영상 1개의 길이
# 하루에 변환하는 길이. 체험 계정은 누구나 쓸 수 있어서 전체 비용도 막아요.
MAX_DAY_MS = 200 * 60_000


class Rejected(Exception):
    """다시 해도 안 되는 영상. 글은 올린 사람에게 그대로 보여 줘요."""


def aws(name: str):
    # 주소에 지역을 넣어야 브라우저에서 바로 올릴 때 다른 주소로 넘어가지 않아요.
    endpoint = f"https://s3.{REGION}.amazonaws.com" if name == "s3" else None
    return boto3.client(name, region_name=REGION, endpoint_url=endpoint)


def read_info(probe: dict) -> dict:
    """Probe 결과에서 길이, 소리, 화면 크기를 꺼내요."""
    container = (probe.get("ProbeResults") or [{}])[0].get("Container") or {}
    tracks = container.get("Tracks") or []
    video = next((t for t in tracks if t.get("TrackType") == "video"), None)
    seconds = container.get("Duration") or (video or {}).get("Duration")
    if video is None or not seconds:
        raise Rejected("영상 파일이 아니거나 읽을 수 없는 형식입니다.")
    duration_ms = round(seconds * 1000)
    if duration_ms > MAX_MS:
        raise Rejected("30분보다 긴 영상은 올릴 수 없습니다.")
    shape = video.get("VideoProperties") or {}
    rate = shape.get("FrameRate") or {}
    return {
        "duration_ms": max(duration_ms, 1),
        "has_audio": any(t.get("TrackType") == "audio" for t in tracks),
        "height": min(shape.get("Height") or 720, shape.get("Width") or 720),
        "fps": rate.get("Numerator", 30) / (rate.get("Denominator") or 1),
    }


def job_settings(video_id: str, source: str, info: dict) -> dict:
    """360p, 720p, 1080p와 소리, 썸네일을 만들어요. 원본보다 크게는 안 만들어요.

    소리를 나눠 두면 해설을 합친 소리(I2)를 나중에 더할 수 있어요."""
    folder = f"s3://{settings.media_bucket}/hls/{video_id}"

    def picture(name: str, height: int, bitrate: int) -> dict:
        h264 = {
            "RateControlMode": "QVBR",
            "MaxBitrate": bitrate,
            "QualityTuningLevel": "SINGLE_PASS",
            "GopSize": 2,
            "GopSizeUnits": "SECONDS",
        }
        if info["fps"] > 30:  # 30장을 넘으면 요금이 올라요
            h264 |= {
                "FramerateControl": "SPECIFIED",
                "FramerateNumerator": 30,
                "FramerateDenominator": 1,
            }
        output = {
            "NameModifier": f"_{name}",
            "ContainerSettings": {"Container": "M3U8"},
            "VideoDescription": {
                "Height": height // 2 * 2,
                "CodecSettings": {"Codec": "H_264", "H264Settings": h264},
            },
        }
        if info["has_audio"]:
            hls = {"AudioRenditionSets": "audio"}
            output["OutputSettings"] = {"HlsSettings": hls}
        return output

    outputs = [picture("360p", min(360, info["height"]), 800_000)]
    if info["height"] > 360:
        outputs.append(picture("720p", min(720, info["height"]), 3_000_000))
    if info["height"] > 720:
        outputs.append(picture("1080p", min(1080, info["height"]), 5_000_000))
    source_input = {
        "FileInput": source,
        "TimecodeSource": "ZEROBASED",
        "VideoSelector": {"Rotate": "AUTO"},  # 세로로 찍은 휴대폰 영상
    }
    if info["has_audio"]:
        source_input["AudioSelectors"] = {
            "Audio Selector 1": {"DefaultSelection": "DEFAULT"}
        }
        aac = {
            "Bitrate": 128_000,
            "CodingMode": "CODING_MODE_2_0",
            "SampleRate": 48_000,
        }
        sound = {
            "AudioSourceName": "Audio Selector 1",
            "StreamName": "original",
            # shortcut: 한국어로 적어요. 파일에 적힌 언어는 한국어 영상도 영어일 때가
            # 많아요. 외국어 영상을 받게 되면 올릴 때 언어를 고르게 해요.
            "LanguageCode": "KOR",
            "LanguageCodeControl": "USE_CONFIGURED",
            "CodecSettings": {"Codec": "AAC", "AacSettings": aac},
        }
        hls = {
            "AudioGroupId": "audio",
            "AudioTrackType": "ALTERNATE_AUDIO_AUTO_SELECT_DEFAULT",
        }
        outputs.append(
            {
                "NameModifier": "_original",
                "ContainerSettings": {"Container": "M3U8"},
                "AudioDescriptions": [sound],
                "OutputSettings": {"HlsSettings": hls},
            }
        )
    # 첫 장면은 검은 화면일 때가 많아서, 30% 지점에서 한 장을 더 찍어요.
    capture = {
        "FramerateNumerator": 1,
        "FramerateDenominator": max(1, info["duration_ms"] * 3 // 10_000),
        "MaxCaptures": 2,
        "Quality": 80,
    }
    thumbnail = {
        "ContainerSettings": {"Container": "RAW"},
        "VideoDescription": {
            "Width": 640,
            "CodecSettings": {
                "Codec": "FRAME_CAPTURE",
                "FrameCaptureSettings": capture,
            },
        },
    }
    hls_group = {
        "Type": "HLS_GROUP_SETTINGS",
        "HlsGroupSettings": {
            "Destination": f"{folder}/index",
            "SegmentLength": 6,
            "MinSegmentLength": 0,
        },
    }
    file_group = {
        "Type": "FILE_GROUP_SETTINGS",
        "FileGroupSettings": {"Destination": f"{folder}/thumb"},
    }
    return {
        "Inputs": [source_input],
        "OutputGroups": [
            {"Name": "hls", "OutputGroupSettings": hls_group, "Outputs": outputs},
            {
                "Name": "thumb",
                "OutputGroupSettings": file_group,
                "Outputs": [thumbnail],
            },
        ],
    }


def start(conn: psycopg.Connection, video: dict) -> None:
    source = f"s3://{settings.media_bucket}/{video['raw_key']}"
    client = aws("mediaconvert")
    try:
        info = read_info(client.probe(InputFiles=[{"FileUrl": source}]))
    except ClientError as error:
        if error.response["Error"]["Code"] != "BadRequestException":
            raise
        raise Rejected("영상 파일이 아니거나 읽을 수 없는 형식입니다.") from None
    used = conn.execute(
        """SELECT coalesce(sum(duration_ms), 0) AS ms FROM (
               SELECT duration_ms, coalesce(retried_at, created_at) AS converted_at
               FROM videos WHERE convert_job IS NOT NULL
               UNION ALL SELECT duration_ms, converted_at FROM deleted_videos
           ) all_videos WHERE converted_at > now() - interval '1 day'"""
    ).fetchone()["ms"]
    if used + info["duration_ms"] > MAX_DAY_MS:
        raise Rejected("오늘 변환할 수 있는 양을 다 썼습니다. 내일 다시 올려 주세요.")
    # 1분 안에 같은 토큰으로 다시 부르면 새로 만들지 않고 처음 작업을 돌려줘요.
    job = client.create_job(
        Role=settings.convert_role,
        ClientRequestToken=video["video_id"],
        Settings=job_settings(video["video_id"], source, info),
        Tags={"Project": "audivia"},
    )["Job"]
    conn.execute(
        """UPDATE videos SET convert_job = %s, duration_ms = %s, has_audio = %s
           WHERE video_id = %s""",
        [job["Id"], info["duration_ms"], info["has_audio"], video["video_id"]],
    )


def finish(conn: psycopg.Connection, video: dict) -> None:
    job = aws("mediaconvert").get_job(Id=video["convert_job"])["Job"]
    if job["Status"] in ("ERROR", "CANCELED"):
        logger.error("변환 실패 %s: %s", video["video_id"], job.get("ErrorMessage"))
        raise Rejected("영상을 변환하지 못했습니다. 다른 파일로 다시 올려 주세요.")
    if job["Status"] != "COMPLETE":
        return
    prefix = f"hls/{video['video_id']}/"
    found = aws("s3").list_objects_v2(
        Bucket=settings.media_bucket, Prefix=f"{prefix}thumb"
    )
    thumbnail = max(item["Key"] for item in found["Contents"])
    conn.execute(
        """UPDATE videos SET status = 'review', playback_url = %s, thumbnail_url = %s
           WHERE video_id = %s""",
        [
            f"{settings.media_url}/{prefix}index.m3u8",
            f"{settings.media_url}/{thumbnail}",
            video["video_id"],
        ],
    )
    for type in VERSIONS:
        request(conn, video["video_id"], type)


def live_folder(video_id: str) -> str:
    """다시보기로 옮기기 전의 방송 조각이 있는 곳. 번호는 replay.py가 정해요."""
    return f"hls/live/l{video_id.removeprefix('v')}/"


def delete_files(video_ids: list[str], live: bool = False) -> None:
    """원본과 변환한 파일을 모두 지워요. live면 방송 조각까지 지워요."""
    if not video_ids:
        return
    client = aws("s3")
    for video_id in video_ids:
        keys = [f"raw/upload/{video_id}"]
        for folder in [f"hls/{video_id}/"] + [live_folder(video_id)] * live:
            pages = client.get_paginator("list_objects_v2").paginate(
                Bucket=settings.media_bucket, Prefix=folder
            )
            keys += [item["Key"] for page in pages for item in page.get("Contents", [])]
        for i in range(0, len(keys), 1000):  # 한 번에 1,000개까지 지울 수 있어요
            objects = [{"Key": key} for key in keys[i : i + 1000]]
            done = client.delete_objects(
                Bucket=settings.media_bucket, Delete={"Objects": objects, "Quiet": True}
            )
            if done.get("Errors"):
                raise RuntimeError(f"파일을 지우지 못했어요: {done['Errors'][0]}")


def clear_cdn(video_id: str, live: bool) -> None:
    """CloudFront에 남은 사본을 지워요. 파일을 지운 뒤에 불러야 다시 생기지 않아요."""
    folders = [f"hls/{video_id}/"] + [live_folder(video_id)] * live
    paths = [f"/{folder}*" for folder in folders]
    aws("cloudfront").create_invalidation(
        DistributionId=CDN["video"],
        InvalidationBatch={
            "Paths": {"Quantity": len(paths), "Items": paths},
            "CallerReference": secrets.token_hex(8),
        },
    )


def reject(conn: psycopg.Connection, video_id: str, reason: str) -> None:
    conn.execute(
        "UPDATE videos SET status = 'failed', fail_reason = %s WHERE video_id = %s",
        [reason, video_id],
    )


def check() -> None:
    """처리 중인 영상을 한 단계씩 진행해요. 한 영상의 오류가 다른 영상을 막지 않아요."""
    with connect() as conn:
        conn.execute(
            """UPDATE videos SET status = 'failed', fail_reason = CASE status
                   WHEN 'uploading' THEN '파일 올리기가 끝나지 않았습니다.'
                   ELSE '변환이 너무 오래 걸려서 멈췄습니다.' END
               WHERE origin = 'upload' AND status IN ('uploading', 'processing')
                 AND coalesce(retried_at, created_at) < now() - interval '3 hours'"""
        )
        videos = conn.execute(
            """SELECT video_id, raw_key, convert_job FROM videos
               WHERE origin = 'upload' AND status = 'processing' ORDER BY created_at"""
        ).fetchall()
    for video in videos:
        try:
            with connect() as conn:
                (finish if video["convert_job"] else start)(conn, video)
        except Rejected as error:
            with connect() as conn:
                reject(conn, video["video_id"], str(error))
        except Exception:
            logger.exception("변환을 확인하지 못했어요: %s", video["video_id"])


def keep_checking() -> None:
    while True:
        try:
            check()
        except Exception:
            logger.exception("변환할 영상을 읽지 못했어요")
        time.sleep(5)


def run_in_background() -> None:
    threading.Thread(target=keep_checking, daemon=True).start()
