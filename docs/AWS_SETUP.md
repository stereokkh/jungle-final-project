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
- **웹(`/admin.html`의 서비스 현황):** 기간과 서버를 골라 더 자세히 봐요. 로그인(`LOGIN_ENABLED`)을 켜야 열려요. 아이디는 `admin`이고 비밀번호는 CloudShell에서 `aws ssm get-parameter --name /audivia/admin-password --with-decryption --query Parameter.Value --output text`로 봐요.

**처음 한 번 준비하기** (CloudShell, 저장소 폴더에서)
1. `bash infra/connect-db.sh`로 표를 만들고 배포해요(Actions → Run workflow). API 호출은 이때부터 세요.
2. 디스코드에서 현황만 띄울 채널을 만들고 **채널 편집 → 연동 → 웹후크**에서 주소를 복사해요. `bash infra/status/setup-status.sh discord`를 실행하고 붙여 넣어요. 주소는 비밀값이라 저장소나 채팅에 올리지 않아요.
3. `bash infra/status/setup-status.sh install`: 서버에 상태 기록기를 켜요. 1분 안에 디스코드에 현황이 나타나요. 라이브 서버는 버튼으로 켤 때 저절로 켜져요.

API 호출과 서버 상태는 90일 동안 보관해요. 디스코드 메시지는 상태 기록기가 보내서 API가 죽어도 바뀌어요. 문제가 있으면 서버에서 `sudo docker logs status`를 봐요.

- **AWS 비용 켜기:** 서버에 읽기 권한을 줘요. 비용은 하루에 한 번만 물어봐서 한 달에 약 $0.3이에요(Cost Explorer 한 번에 $0.01). 영상 전송량은 1시간마다 물어보고 한 달에 약 $0.03이에요.

```bash
aws iam put-role-policy --role-name audivia-server --policy-name usage-read --policy-document \
  '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":["ce:GetCostAndUsage","cloudwatch:GetMetricData"],"Resource":"*"}]}'
```

## 자동 재시작과 알림
서버 안에서 `audivia-watch`가 5초마다 API를 확인해요. 꺼지면 도커가 바로 다시 켜고, 켜져 있는데 3번 연달아 응답이 없으면 `audivia-watch`가 다시 켜요. 두 경우 모두 디스코드로 알려요. `@everyone` 맨션은 5분에 한 번만 해요. 30초쯤 계속 응답해야 회복으로 보고 🟢를 보내요. 그 5분 동안 회복하지 못하면 글도 보내지 않고, 회복했다가 또 죽으면 맨션 없이 글만 보내요.

- **설치:** CloudShell에서 `bash infra/setup-watch.sh install`. 지우기는 `remove`예요.
- **디스코드 연결:** 따로 하지 않으면 현황 채널로 알려요. 다른 채널로 받으려면 `bash infra/setup-watch.sh discord`를 실행하고 웹후크 주소를 붙여 넣어요. 주소는 비밀값이라 저장소나 채팅에 올리지 않아요.
- **기록 보기:** 서버에서 `sudo journalctl -u audivia-watch`
- **DB 연결:** 약 30초마다 API와 같은 방법으로 DB에 연결해 봐요. 3번 연달아 안 되면(1~2분) 🔴, 다시 되면 🟢를 한 번씩 보내요. 다시 끊겨도 5분 안에는 또 알리지 않아요. DB 때문에 API를 다시 켜지는 않아요.
- **DB 알림 켜기:** `main`에 합쳐 배포한 뒤 `bash infra/setup-watch.sh install`을 다시 실행해요. 마지막 줄에 `active`가 나와야 해요. 배포가 먼저예요. DB가 답하지 않을 때도 health가 바로 답하게 하는 코드가 들어 있어요.
- **DB를 일부러 끌 때:** 서버에서 `sudo systemctl stop audivia-watch`, 끝나면 `start`. 그동안은 API 자동 재시작과 알림도 멈춰요.
- **일부러 API를 꺼 둘 때:** 먼저 `sudo systemctl stop audivia-watch`를 해요. 안 그러면 다시 켜져요.

서버가 통째로 꺼지면 서버 안의 프로그램은 알릴 수 없어요. 그래서 서버 밖의 Lambda `audivia-outside`가 1분마다 `https://audivia.cloud/api/v1/health`를 확인하고, 3번 연달아 응답이 없으면 `@everyone`으로 한 번 알려요. 다시 응답하면 그것도 알려요. 무료 사용량 안이에요.

- **설치:** CloudShell에서 `bash infra/outside/setup-outside.sh install`. 지우기는 `remove`예요.
- **시험 알림:** `bash infra/outside/setup-outside.sh test`. 팀 모두에게 맨션이 가요.
- **일부러 서버를 꺼 둘 때:** 먼저 `aws events disable-rule --name audivia-outside`, 켠 뒤에는 `enable-rule`을 해요.

## 디스코드에서 라이브 서버 켜고 끄기
디스코드 현황 메시지 아래의 버튼을 눌러요. 메인 서버와 라이브 서버(GPU가 있는 g4dn.xlarge)가 한 줄씩이고, 같은 상태가 메시지 맨 위에도 나와요. 이미 켜져 있으면 누른 사람에게 DM으로 알려요. 서버 주소, 요금, 물어볼 시각은 켠 사람에게만 DM으로 가고, 누가 껐는지도 DM으로 알려요. DM을 막아 두면 받지 못해요. 켠 뒤 약 4분이 지나야 방송을 받을 수 있고, 준비되면 켠 사람에게 DM이 한 번 더 가요. 그때까지 메시지에는 "준비 중"으로 나와요.

- **메인 서버:** 홈페이지가 도는 서버라 평소에는 항상 켜 둬요. [끄기]를 누르면 한 번 더 묻고, 지우지 않고 멈추기만 해서 데이터와 주소는 남아요. 멈추면 홈페이지가 안 열리고 몇 분 뒤 `@everyone` 장애 알림이 가요. [켜기]를 누르면 몇 분 뒤 다시 열려요.
- **라이브 서버는 한 대를 껐다 켜면서 계속 써요:** 처음 켤 때 만들고, 그다음부터는 같은 서버를 다시 켜요. 서버에 저장한 파일은 남아요. 꺼 둬도 디스크 요금이 한 달에 약 $7 나가요. 완전히 지우려면 버튼으로 끈 뒤 `bash infra/live/button/setup-button.sh delete-live`를 실행해요(저장한 파일도 지워져요). 그 구역에 GPU 자리가 없으면 자리가 날 때까지 켤 수 없어요. 그동안은 메인 서버 혼자 방송을 받아요.
- **라이브 서버를 켜지 않아도 방송할 수 있어요:** 메인 서버가 대신 받아요.
- **라이브 서버는 계속 켜 둘지 물어요:** 켠 지 3시간마다 켠 사람을 맨션해서 물어요. 누구나 답할 수 있어요. 20분 동안 답이 없으면 꺼요. Lambda가 고장 나도 서버가 5분 뒤 스스로 꺼져요.
- **방송 중에 [끄기]를 누르면:** 누른 사람에게만 정말 끌지 한 번 더 물어요. 방송 수는 현황 카드에서 읽어서, 방송을 시작한 지 1분이 안 됐으면 묻지 않을 수 있어요.
- **방송 중에 꺼지면:** 메인 서버가 방송을 이어서 받아요. GPU로 하던 일은 멈춰요.
- **누를 수 있는 사람:** 그 채널을 볼 수 있는 사람은 모두예요. 요금이 나가니 팀원만 있는 채널에 띄워요.
- **요금:** 버튼은 무료이고, 켜 둔 동안만 1시간에 약 $0.66이에요. 메시지 맨 위에 켠 뒤로 든 총액이 나와요. 서버, 디스크, IP 주소, 방송 중의 S3 요금(방송 1개에 1시간 약 $0.04)을 더한 예상값이에요. 데이터 전송은 $0이에요: S3로 보내는 것은 전용 통로라 무료이고, 시청자에게 보내는 것은 CloudFront 정액 요금제에 들어 있어요.
- **방송할 컴퓨터가 바뀌면:** 전에 `setup-live.sh`로 등록한 IP에서만 방송을 보낼 수 있어요. 새 IP는 CloudShell에서 `bash infra/live/setup-live.sh <IP>`로 등록해요. 방송 중에는 하지 않아요.

**처음 한 번 준비하기**
1. <https://discord.com/developers/applications>에서 **New Application**을 만들고, **Bot → Reset Token**에서 토큰을 복사해요. 토큰은 비밀값이라 저장소나 채팅에 올리지 않아요.
2. `https://discord.com/oauth2/authorize?client_id=<Application ID>&scope=bot&permissions=536955904`를 열어 봇을 우리 서버에 초대해요(글 쓰기, 읽기, 웹후크 관리). 비공개 채널이면 채널 권한에도 봇을 더해요.
3. 디스코드 **설정 → 고급 → 개발자 모드**를 켜고, 현황 채널을 오른쪽 클릭해서 채널 ID를 복사해요.
4. CloudShell에서 `bash infra/live/button/setup-button.sh install`을 실행하고 토큰과 채널 ID를 넣어요. 봇이 만든 웹후크로 새 현황 메시지가 떠요. 버튼이 없는 옛 메시지는 지워요. 지우기는 `remove`예요.

`setup-status.sh discord`로 웹후크를 바꾸면 버튼이 사라져요. 그때도 `install`을 다시 실행해요. `infra/live`나 `infra/status`를 고쳤으면 라이브 서버를 끈 뒤 `install`을 다시 실행해야 다음에 켤 때 들어가요. 봇의 기록은 CloudWatch Logs의 `/aws/lambda/audivia-live-button`에 있어요.

## 라이브 해설 워커 켜기 (GPU 라이브 서버)
방송을 보고 AI 해설을 만드는 프로그램이에요. 디스코드 버튼으로 켠 라이브 서버(g4dn.xlarge) 안에서 방송을 받는 프로그램과 함께 돌아요. AWS CloudShell(서울)에서 저장소를 받은 뒤 실행해요.

1. 처음 한 번 `bash infra/narration/narration.sh key`로 구글 키를 넣어요. 방송 화면과 말이 구글로 가니 결제를 연결한 키를 써요. 키는 SSM `/audivia/live-gemini-key`에만 있어요. AI 자막이 구글을 쓸 때의 `/audivia/gemini-key`와는 다른 키예요. 자막은 이제 AWS만 써요.
2. 디스코드에서 라이브 서버를 켜고 준비됐다는 DM을 기다려요.
3. `bash infra/narration/narration.sh on 채널번호`로 켜요. 적은 채널의 방송에만 해설이 들어가요. 처음에는 모델까지 받느라 오래 걸리고, 다음부터는 바뀐 코드만 받아요.
4. `status`로 램과 그래픽카드, 최근 기록을 보고 `off`로 꺼요. 워커가 꺼져도 방송은 그대로 나가고 해설만 없어요.

- **서버를 껐다 켜면** 워커도 저절로 다시 켜져요. 코드를 고쳤으면 깃허브에 올린 뒤 `on`을 다시 실행해요.
- **요금:** 서버 요금은 그대로이고 구글 요금이 더 들어요. 하루에 해설을 만드는 시간은 3시간까지예요. `HOURS=1 bash infra/narration/narration.sh on 채널번호`처럼 바꿔요.
- **한 번에 방송 하나만** 맡아요. 같은 때 다른 채널이 방송하면 앞 방송이 끝난 뒤에 맡아요.
- **아직 재지 않은 것:** g4dn.xlarge에서 해설이 시간 안에 나오는지는 실제로 켜서 확인해야 해요. 개발 PC에서 CPU를 3.5개로 묶었을 때는 모두 올라갔지만, 가장 급할 때 0.26초밖에 남지 않았어요. `status`에 `"result": "올림"`이 이어지면 잘 되고 있는 거예요.
- **모델의 사용 조건:** 목록은 `infra/narration/models.txt`예요. 물건을 찾는 YOLOE는 AGPL-3.0이라 이 저장소처럼 코드를 공개해 두어야 해요.

## 비용 주의
- 부하 테스트용 EC2는 **테스트할 때만 켜고 바로 꺼요.**
- 결제 알림(Billing alarm)을 먼저 설정해 두세요.
