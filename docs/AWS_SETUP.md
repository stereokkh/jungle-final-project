# AWS 연결 가이드 (인프라 담당)

GitHub Actions가 AWS에 배포할 수 있게 연결하는 방법이에요.
**AWS 액세스 키를 GitHub에 저장하지 않고** OIDC(임시 자격 증명)로 연결해요. 키가 유출될 일이 없어요.

> ⚠️ 이 레포는 **공개 레포**예요. AWS 키, `.env`, `.pem` 파일은 절대 커밋하지 마세요.
> GitHub이 비밀값이 들어간 push를 자동으로 막도록 켜 두었지만, 그래도 조심해요.

## 지금 준비된 것

- **주소:** https://d37m1dgm6lpvrj.cloudfront.net (화면은 `/`, 서버는 `/api/*`)
- **서버:** 서울 EC2 `t4g.medium`(ARM, 메모리 4GB) 1대. Docker로 `api`를 돌려요. CloudFront에서만 들어올 수 있고 SSH는 닫혀 있어요.
- **만든 방법:** `infra/create-server.sh` (2026-12-22에 한 번 실행했어요. 다시 실행하지 않아요)
- **배포:** main에 합쳐지면 `.github/workflows/deploy.yml`이 `infra/deploy.sh`를 실행해요. 새 서버가 응답하지 않으면 이전 버전으로 되돌려요.
- GitHub 환경 `production`: **main 브랜치에서만** 쓸 수 있어요. 다른 브랜치에서는 AWS 권한을 받을 수 없어요.

## 해야 할 것

### 1. 배포 역할을 저장소 비밀값으로 등록 (한 번)
저장소와 실행 기록이 공개라서 계정 ID가 들어 있는 역할 ARN은 변수가 아니라 **비밀값**으로 넣어요.
역할 이름은 `audivia-deploy`이고, 명령을 실행하면 값을 물어봐요.

```powershell
gh secret set AWS_ROLE_ARN --repo stereokkh/jungle-final-project
```

### 2. 연결 확인
GitHub → **Actions** → **AWS 배포** → **Run workflow** (branch: main). 마지막 단계에 `{"status":"ok"}`가 나오면 돼요.

로그인이 거부되면 신뢰 정책의 `sub` 값을 확인해요. 이 저장소는 이름 뒤에 번호가 붙는 형식을 써요.

```powershell
gh api repos/stereokkh/jungle-final-project/actions/oidc/customization/sub
```

## 도메인과 HTTPS
`audivia.cloud`와 `www.audivia.cloud`는 Route 53에서 CloudFront `E30ZLUSHDV0KOB`로 연결돼요(2026-12-28). 원래 CloudFront 주소도 계속 열려요.

CloudFront와 서버 사이는 `infra/setup-https.sh`로 HTTPS로 바꿨어요(2026-12-28). 서버를 새로 만들면 AWS CloudShell에서 다시 순서대로 실행해요.

1. `server`: `origin.audivia.cloud` 인증서를 받고 서버의 443번을 켜요. 지금 서비스는 바뀌지 않아요.
2. `switch`: CloudFront가 443번을 쓰게 바꿔요. 응답이 없으면 스스로 되돌려요.
3. `close`: 80번 문을 닫아요.

인증서는 서버가 매일 확인해서 끝나 가면 새로 받아요. 확인: 서버에서 `systemctl list-timers audivia-cert.timer`, `docker logs https`.

## 서버 CPU는 ARM이에요
Windows PC는 보통 x86이라서, PC에서 되던 것이 서버에서 안 될 수 있어요.

- **파이썬 패키지:** PR을 올리면 CI(`backend`)가 ARM에서 설치하고 시험해요. 여기서 통과하면 돼요.
- **실행 파일이나 Docker 이미지**(FFmpeg 등): `linux/arm64`용이 있는지 확인하고 넣어요.
- **서버에 직접 올릴 이미지를 PC에서 만들 때:** `docker build --platform linux/arm64`를 써요.
- **x86 PC에서 ARM 이미지를 시험할 때:** `-e OPENBLAS_CORETYPE=NEOVERSEN1`을 붙여요. 없으면 numpy가 CPU를 잘못 알아봐서 검색 벡터가 `NaN`이 돼요(2026-12-28 확인).

## 회사 로그인 키 넣기
키를 넣은 회사의 버튼만 화면에 나와요. 키는 저장소에 적지 않아요.

1. 카카오 디벨로퍼스, 네이버 개발자 센터, Google Cloud에 앱을 등록해요. 돌아올 주소는 `https://audivia.cloud/api/v1/login/회사/callback`이에요(회사: `kakao`, `naver`, `google`).
2. AWS 콘솔 → Parameter Store → `/audivia/login-keys`를 **SecureString**으로 만들고 이 모양으로 넣어요. 쓰지 않는 회사는 빼요.
   `{"kakao": {"id": "...", "secret": "..."}, "naver": {"id": "...", "secret": "..."}, "google": {"id": "...", "secret": "..."}}`
3. 배포(Run workflow)를 한 번 하면 켜져요. 모양이 틀리면 새 서버가 켜지지 않고 이전 버전으로 돌아가요.

## 로그 보기와 서버 접속
AWS 콘솔 → EC2 → `audivia-server` → **연결** → **Session Manager**. 서버 로그는 `sudo docker logs api`로 봐요.

## 현황 보기 (디스코드, `/admin.html`)
API 호출, 오류, 응답 시간, AI 비용, AWS 비용, 메인 서버와 라이브 서버의 상태를 봐요.

- **디스코드:** 현황 채널을 열면 돼요. 라이브 서버, 메인 서버, 전체 카드가 있고 1분마다 바뀌어요. "마지막 갱신"이 3분 넘게 멈췄으면 메인 서버를 확인해요.
- **웹(`/admin.html`):** 기간과 서버를 골라 더 자세히 봐요. 로그인(`LOGIN_ENABLED`)을 켜야 열려요. 비밀번호는 CloudShell에서 `aws ssm get-parameter --name /audivia/admin-password --with-decryption --query Parameter.Value --output text`로 봐요.

**처음 한 번 준비하기** (CloudShell, 저장소 폴더에서)
1. `bash infra/connect-db.sh`로 표를 만들고 배포해요(Actions → Run workflow). API 호출은 이때부터 세요.
2. 디스코드에서 현황만 띄울 채널을 만들고 **채널 편집 → 연동 → 웹후크**에서 주소를 복사해요. `bash infra/status/setup-status.sh discord`를 실행하고 붙여 넣어요. 주소는 비밀값이라 저장소나 채팅에 올리지 않아요.
3. `bash infra/status/setup-status.sh install`: 서버에 상태 기록기를 켜요. 1분 안에 디스코드에 현황이 나타나요. 라이브 서버는 `live-server.sh on`이 알아서 켜요.

API 호출과 서버 상태는 90일 동안 보관해요. 디스코드 메시지는 상태 기록기가 보내서 API가 죽어도 바뀌어요. 문제가 있으면 서버에서 `sudo docker logs status`를 봐요.

- **AWS 비용 켜기:** 서버에 읽기 권한을 줘요. 하루에 한 번만 물어봐서 한 달에 약 $0.3이에요(Cost Explorer 한 번에 $0.01).

```bash
aws iam put-role-policy --role-name audivia-server --policy-name usage-read --policy-document \
  '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":["ce:GetCostAndUsage","cloudwatch:GetMetricData"],"Resource":"*"}]}'
```

## 자동 재시작과 알림
서버 안에서 `audivia-watch`가 5초마다 API를 확인해요. 꺼지면 도커가 바로 다시 켜고, 켜져 있는데 3번 연달아 응답이 없으면 `audivia-watch`가 다시 켜요. 두 경우 모두 디스코드로 알려요(5분에 한 번만).

- **설치:** CloudShell에서 `bash infra/setup-watch.sh install`. 지우기는 `remove`예요.
- **디스코드 연결:** `bash infra/setup-watch.sh discord`를 실행하고 웹후크 주소를 붙여 넣어요. 주소는 비밀값이라 저장소나 채팅에 올리지 않아요.
- **기록 보기:** 서버에서 `sudo journalctl -u audivia-watch`
- **일부러 API를 꺼 둘 때:** 먼저 `sudo systemctl stop audivia-watch`를 해요. 안 그러면 다시 켜져요.
- **DB 연결:** 약 30초마다 API와 같은 방법으로 DB에 연결해 봐요. 3번 연달아 안 되면(1~2분) 🔴, 다시 되면 🟢를 한 번씩 보내요. 다시 끊겨도 5분 안에는 또 알리지 않아요. DB 때문에 API를 다시 켜지는 않아요.
- **DB를 일부러 끌 때:** 서버에서 `sudo systemctl stop audivia-watch`, 끝나면 `start`. 그동안은 API 자동 재시작과 알림도 멈춰요.

### 서버 컴퓨터가 꺼졌을 때
서버 안에서는 알 수 없어서 AWS의 CloudWatch 알람이 밖에서 봐요. 서버가 꺼지거나 멈추면 Lambda(`infra/down_alarm.py`)가 같은 웹후크로 🔴, 돌아오면 🟢를 한 번씩 보내요. 멈추면 약 3~4분, 완전히 꺼지면 약 5~7분 걸릴 것으로 봐요(재 보지 않았어요). 한 달에 $0.10 이하예요.

컴퓨터가 꺼졌거나 멈췄는지만 봐요. 컴퓨터는 켜져 있는데 도커나 `audivia-watch`가 멈춘 것은 알리지 않아요.

**적용 순서** (CloudShell, 최신 `main`을 받은 저장소 폴더에서)
1. main에 합쳐 배포해요. DB가 답하지 않을 때도 health가 바로 답하게 하는 코드가 들어 있어요.
2. `bash infra/setup-watch.sh install`: DB 알람이 켜져요. 마지막 줄에 `active`가 나와야 해요.
3. `bash infra/setup-down.sh install`: 서버 컴퓨터 알람이 켜져요. 몇 분 안에 🟢가 한 번 와요. 서버를 새로 만들면 다시 실행해요.
4. `bash infra/setup-down.sh test`: 서버는 그대로 두고 알람만 울려 봐요. 🔴와 🟢가 한 번씩 와야 해요.

**끄기**
- 서버를 일부러 끌 때: `aws cloudwatch disable-alarm-actions --region ap-northeast-2 --alarm-names audivia-server-down`. 끝나면 `enable-alarm-actions`로 켜요.
- 완전히 지우기: `bash infra/setup-down.sh remove`

## 비용 주의
- 부하 테스트용 EC2는 **테스트할 때만 켜고 바로 꺼요.**
- 결제 알림(Billing alarm)을 먼저 설정해 두세요.
