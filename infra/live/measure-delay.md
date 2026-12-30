# 라이브 영상 지연(M2) 재는 방법

**지연 = 송출 화면의 시각과, 그 순간 시청 화면에 보이는 시각의 차이**예요. `measure_delay.py`가 시계를 그린 시험 방송(720p 30장, 4Mbps, 키프레임 2초)을 보내고, Edge로 10번 새로 틀어서 화면 속 시계를 읽고 평균을 내요. 매번 새로 트는 까닭은 언제 들어왔는지에 따라 지연이 달라지기 때문이에요. 1분 조금 넘게 걸려요.

- 한 컴퓨터에서 보내고 봐요. 그래서 두 시계를 맞출 필요가 없어요.
- 화면 맨 윗줄의 흑백 칸을 기계가 읽어요. 칸이 깨지면 틀린 값을 내지 않고 멈춰요.
- 우리 라이브 화면은 아직 예시 영상이라, 같은 hls.js(1.7.5)와 같은 설정으로 만든 작은 화면에서 봐요.
- 필요한 것: Docker, Python 3, Edge. 명령은 이 폴더의 Git Bash에서 실행해요.

## 리허설 (내 컴퓨터, AWS를 쓰지 않아요)

```bash
export MSYS_NO_PATHCONV=1   # Git Bash가 /rec 같은 경로를 바꾸지 않게 해요
export AWS_ACCESS_KEY_ID=x AWS_SECRET_ACCESS_KEY=x AWS_DEFAULT_REGION=ap-northeast-2   # 가짜 값
docker network create live-test
docker run -d --name live-s3 --network live-test -p 127.0.0.1:5005:5000 motoserver/moto   # 가짜 S3
aws --endpoint-url http://localhost:5005 s3api create-bucket --bucket rehearsal --acl public-read \
  --create-bucket-configuration LocationConstraint=ap-northeast-2
export LIVE_PASS=test
BUCKET=rehearsal DELAY=20 WAIT=0 NET="--network live-test" \
  S3_TEST="-e AWS_ENDPOINT_URL=http://live-s3:5000 -e AWS_ACCESS_KEY_ID=x -e AWS_SECRET_ACCESS_KEY=x" bash run.sh
python measure_delay.py http://localhost:5005/rehearsal/hls/live
docker rm -f live-in live-up live-s3; docker volume rm live-rec; docker network rm live-test   # 끄기
```

이 창은 끝나면 닫아요. 가짜 AWS 키가 남아 있으면 진짜 명령이 실패해요.

## 진짜 서버 (혜성 님 허락을 받고 해요)

1. 디스코드 현황 채널에서 [라이브 서버 켜기]를 누르고 준비 완료 DM을 기다려요. DM에 온 라이브 서버 주소를 적어 둬요. 처음 쓰는 인터넷이면 AWS CloudShell에서 `bash setup-live.sh <내 IP>`도 실행해요.
2. 내 컴퓨터에서 `LIVE_PASS=<송출 비밀번호> bash relay.sh <라이브 서버 주소> <메인 서버 주소>`. OBS로 방송할 때와 같은 길이에요.
3. `LIVE_PASS`를 넣지 않고 `python measure_delay.py https://<CDN 주소>/hls/live`. 인터넷이 흔들릴 수 있으니 3번 재요.
4. `docker rm -f live-relay`를 하고 디스코드에서 [끄기]를 눌러요.
5. 날짜, 조건(버퍼 길이, 인터넷), 평균, 잰 사람을 `docs/metrics.md`에 적어요. 리허설 값은 M2 기준선으로 쓰지 않아요.

## 눈으로 확인하기

스크립트가 끝에 알려 주는 그림에는 시청 화면과 그 순간의 "지금" 시각이 함께 있어요. 화면 속 시각과의 차이가 마지막 잰 값과 같은지 봐요.

OBS 방송을 손으로 잴 때는 ms 시계를 띄운 송출 화면과 시청 화면을 나란히 놓고, 한 번에 캡처해서 두 시각을 빼요. 10번 해서 평균을 내요.
