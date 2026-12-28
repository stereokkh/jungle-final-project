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

## 나중에 도메인 달기
서버와 화면 코드는 고치지 않아요. 화면은 자기 주소의 `/api`로 요청해서 주소가 바뀌어도 그대로 동작해요.

1. AWS Certificate Manager에서 인증서를 만들어요. 리전은 꼭 **버지니아(us-east-1)**, 확인 방법은 DNS예요.
2. 화면에 나온 CNAME을 도메인 산 곳에 넣고 "발급됨"이 될 때까지 기다려요.
3. CloudFront 배포 `E30ZLUSHDV0KOB` → 설정 편집 → **대체 도메인 이름**에 도메인을 넣고 위 인증서를 골라요.
4. 도메인 산 곳에서 도메인을 `d37m1dgm6lpvrj.cloudfront.net`으로 연결해요. (`www` 같은 앞부분이 있으면 CNAME, 없으면 Route 53의 별칭)
5. `deploy.yml`의 `ALLOWED_ORIGINS`에 `,https://새도메인`을 더하고 `SITE_URL`을 새 주소로 바꿔요.

원래 주소도 계속 열려요.

**로그인 기능을 켜기 전에** CloudFront와 서버 사이도 HTTPS로 바꿔요. 지금은 HTTP라서 꺼 뒀어요. 바꾼 뒤 `deploy.yml`의 `LOGIN_ENABLED`를 `'true'`로 고쳐 배포하면 켜져요.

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

## 비용 주의
- 부하 테스트용 EC2는 **테스트할 때만 켜고 바로 꺼요.**
- 결제 알림(Billing alarm)을 먼저 설정해 두세요.
