# AWS 연결 가이드 (인프라 담당)

GitHub Actions가 AWS에 배포할 수 있게 연결하는 방법이에요.
**AWS 액세스 키를 GitHub에 저장하지 않고** OIDC(임시 자격 증명)로 연결해요. 키가 유출될 일이 없어요.

> ⚠️ 이 레포는 **공개 레포**예요. AWS 키, `.env`, `.pem` 파일은 절대 커밋하지 마세요.
> GitHub이 비밀값이 들어간 push를 자동으로 막도록 켜 두었지만, 그래도 조심해요.

## 지금 준비된 것

- `.github/workflows/deploy.yml`: main에 합쳐지면 AWS 로그인 → 배포를 실행해요.
- GitHub 환경 `production`: **main 브랜치에서만** 쓸 수 있어요. 다른 브랜치에서는 AWS 권한을 받을 수 없어요.
- 레포 변수 `AWS_ROLE_ARN` 이 비어 있는 동안 배포 작업은 **건너뛰어요**(실패하지 않음).

## 해야 할 것

### 1. AWS에 GitHub OIDC 공급자 등록 (계정당 한 번)
IAM → **자격 증명 공급자** → **공급자 추가**
- 공급자 유형: OpenID Connect
- 공급자 URL: `https://token.actions.githubusercontent.com`
- 대상(Audience): `sts.amazonaws.com`

### 2. 배포용 IAM 역할 만들기
IAM → **역할** → **역할 생성** → **웹 자격 증명** → 위 공급자 선택.
신뢰 정책은 아래처럼 **이 레포의 production 환경만** 허용해요. (`<계정ID>` 를 바꾸세요)

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::<계정ID>:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
          "token.actions.githubusercontent.com:sub": "repo:stereokkh/jungle-final-project:environment:production"
        }
      }
    }
  ]
}
```

권한 정책은 **배포에 필요한 것만** 붙여요. (예: ECR push, ECS 서비스 업데이트, S3 업로드)
`AdministratorAccess` 는 붙이지 마세요.

### 3. 역할 ARN을 레포 변수에 등록
개인 레포라서 설정 화면은 레포 주인(@stereokkh)만 들어갈 수 있어요.
**만든 역할의 ARN과 리전을 @stereokkh 에게 전달**하면 아래 명령으로 등록해요.

```powershell
gh variable set AWS_ROLE_ARN --repo stereokkh/jungle-final-project --body "arn:aws:iam::<계정ID>:role/<역할이름>"
gh variable set AWS_REGION   --repo stereokkh/jungle-final-project --body "ap-northeast-2"
```

### 4. 연결 확인
GitHub → **Actions** → **AWS 배포** → **Run workflow** (branch: main)
`AWS 연결 확인` 단계에 계정 ID가 나오면 연결된 거예요.

### 5. 배포 명령 채우기
`.github/workflows/deploy.yml` 의 `배포` 단계에 실제 명령을 넣어요.
이 파일도 다른 코드처럼 **브랜치 → PR → dev → main** 순서로 올려요.

## 비용 주의
- 부하 테스트용 EC2는 **테스트할 때만 켜고 바로 꺼요.**
- 결제 알림(Billing alarm)을 먼저 설정해 두세요.
