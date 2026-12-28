import json
from pathlib import Path

from fastapi.testclient import TestClient

from src.main import app

I2 = Path(__file__).parents[2] / "docs/interfaces/description-track.md"
client = TestClient(app)


def test_sample_is_the_same_as_the_document():
    # 화면은 문서를 보고 만들어요. 문서와 응답이 달라지면 여기서 알 수 있어요.
    example = I2.read_text(encoding="utf-8").split("```json\n")[1].split("```")[0]
    response = client.get("/api/v1/videos/v_8f3k2m/description")
    assert response.status_code == 200
    assert response.json() == json.loads(example)


def test_video_without_description():
    response = client.get("/api/v1/videos/other/description")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "description_not_found"
