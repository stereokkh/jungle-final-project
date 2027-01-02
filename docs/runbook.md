# 장애 대응 문서 (1/4~1/6 서버 당번용)

**대시보드**
1. **디스코드 `서버-상태` 채널**을 열어요. 로그인 없이 보이고 1분마다 바뀌어요. 맨 아래 "전체" 카드에서 **서버 오류, 응답 시간, AWS 비용**과 "마지막 갱신"을 읽어요.
2. **<https://audivia.cloud/admin.html>** 은 더 자세해요. 아이디 `admin`과 관리자 비밀번호로 로그인하고, 왼쪽 메뉴에서 **서비스 현황**을 눌러 기간을 `1시간`으로 바꿔요. 30초마다 바뀌어요.
3. **초록이면 정상, 빨강이면 "확인할 것"을 읽어요.** "마지막 갱신"이 3분 넘게 멈췄으면 서버나 DB가 멈춘 거예요. 아래 "어느 상황인지 찾기"로 가요.

> - 읽는 사람: 강혜성 님이 없는 1/4~1/6의 서버 당번 김건호 님, 김준우 님
> - 상태: **초안** (2027-01-02). 상황 1~3의 상태를 **보는** 명령은 1/2에 다시 실행해 정상 결과를 확인했어요. 메인 서버를 껐다 켜면 안의 프로그램이 저절로 켜지는 것도 12/31에 확인했어요.
> - **아직 해 보지 않은 것:** 프로그램 다시 시작, 서버 다시 시작(reboot), DB 켜기와 다시 시작, GitHub의 **Run workflow**와 **Re-run**, 자막 끄기. 연습(#60)에서 확인해요.
> - CDN 캐시 적중률은 대시보드에 아직 없어요. AWS 비용은 오늘이 아니라 이번 달 금액이고, 하루에 한 번 바뀌어요.

## 시작하기 전에

- **문제를 안 시각을 적어요. 15분이 지나도 안 고쳐지면 고치기를 멈추고 "녹화 영상으로 안내"해요.** (녹화 영상 위치와 안내할 사람: 확인 필요)
- 한 사람은 명령을 치고, 한 사람은 시간을 보며 팀 채널에 상황을 알려요.
- 명령을 치는 곳은 세 군데예요. 상자 위에 어디인지 적어 뒀어요.

| 이름 | 여는 방법 |
| --- | --- |
| **내 컴퓨터** | PowerShell. Mac은 `curl.exe`를 `curl`로 바꿔요 |
| **CloudShell** | AWS 콘솔 로그인 → 위쪽 `>_` 아이콘 |
| **서버 안** | AWS 콘솔 → 지역 **서울** → EC2 → 인스턴스 → `audivia-server` → **연결** → **Session Manager** → **연결** |

**하지 말 것**
- `infra/`의 `create-*.sh`, `connect-db.sh`, `setup-*.sh`를 실행하지 않아요. `connect-db.sh`는 DB 비밀번호를 바꿔요.
- 서버(EC2)나 DB(RDS)를 **종료(terminate)하거나 삭제하지 않아요.** 다시 시작(reboot)만 해요.
- 비밀번호, 서버 IP, 로그를 저장소나 이슈에 붙이지 않아요. 공개 저장소예요.

## 어느 상황인지 찾기

| 보이는 것 | 갈 곳 |
| --- | --- |
| 디스코드에 `🔴 메인 서버 꺼짐` | 그 채널의 **[메인 서버 켜기]** 버튼을 누르고 3분 기다려요. 안 되면 상황 1 |
| 방송만 안 나옴 | [상황 4. 라이브 방송 안 나옴](#상황-4-라이브-방송-안-나옴) |
| 되기는 하는데 아주 느림 | [상황 5. 서버가 느림](#상황-5-서버가-느림) |
| 그 밖 | 아래 두 줄로 찾아요 |

**내 컴퓨터**에서 두 줄을 하나씩 실행하고, 첫 줄의 숫자를 봐요.

```powershell
curl.exe -i -m 15 "https://audivia.cloud/api/v1/health"
curl.exe -i -m 15 "https://audivia.cloud/api/v1/videos?size=1"
```

| health | videos | 갈 곳 |
| --- | --- | --- |
| `200`이 아니거나 답이 없음 | (상관없음) | [상황 1. 서버 응답 없음](#상황-1-서버-응답-없음) |
| `200` | `200`이 아니거나 답이 없음 | [상황 2. DB 연결 실패](#상황-2-db-연결-실패) |
| `200` | `200` | 영상만 안 나오면 [상황 3. 영상 재생 안 됨](#상황-3-영상-재생-안-됨) |

DB가 멈춰도 health는 `200`이에요. 그래서 꼭 두 줄 다 확인해요. DB에 연결되지 않으면 1~2분 안에 디스코드에 🔴가 와요.

---

## 상황 1. 서버 응답 없음

**이렇게 보여요:** 영상 목록과 검색이 안 되고, 현황에 "API가 응답하지 않습니다"가 나오거나 갱신이 멈춰요.

**1단계. 2분 기다려요.** 서버가 스스로 다시 켜져요. 디스코드에 `🟢 API 서버가 다시 응답해요.`가 오면(30초쯤 계속 응답한 뒤에 와요) "고쳐졌는지 확인"으로 가요.

**2단계. 서버 컴퓨터가 켜져 있는지 봐요.** (CloudShell)

```bash
aws ec2 describe-instances --region ap-northeast-2 --filters Name=tag:Name,Values=audivia-server \
  --query 'Reservations[].Instances[].[InstanceId,State.Name]' --output text
```

`running`이면 3단계로 가요. `stopped`면 디스코드의 **[메인 서버 켜기]** 버튼이나 아래 명령으로 켜고 3분 기다려요. 안의 프로그램은 저절로 켜져요.

```bash
ID=$(aws ec2 describe-instances --region ap-northeast-2 --filters Name=tag:Name,Values=audivia-server \
  Name=instance-state-name,Values=stopped --query 'Reservations[0].Instances[0].InstanceId' --output text)
aws ec2 start-instances --region ap-northeast-2 --instance-ids "$ID"
```

**3단계. 프로그램을 다시 켜요.** (서버 안)

```bash
sudo docker ps -a --format '{{.Names}} {{.Status}}'
sudo docker restart api https
sleep 20; curl -i -m 5 http://localhost/api/v1/health
```

첫 명령에 `api`가 없으면 4단계로 가요. **Session Manager가 연결되지 않으면** CloudShell에서 컴퓨터를 다시 시작하고 3분 기다려요.

```bash
ID=$(aws ec2 describe-instances --region ap-northeast-2 --filters Name=tag:Name,Values=audivia-server \
  Name=instance-state-name,Values=running --query 'Reservations[0].Instances[0].InstanceId' --output text)
aws ec2 reboot-instances --region ap-northeast-2 --instance-ids "$ID"
```

**4단계. 다시 배포해요.** 약 2분 걸려요. AWS 권한 없이 GitHub에서 할 수 있어요. 2단계에서 `running`이어야 돼요.

- 평소: GitHub → **Actions** → **AWS 배포** → **Run workflow** → Branch를 **`main`으로 바꾸고** 실행해요. (`dev`로 두면 실패해요)
- **방금 배포한 뒤부터 안 되면** 이전 버전으로 돌려요. **AWS 배포** 목록에서 문제가 생기기 전의 ✅ 실행을 열고 **Re-run all jobs**를 눌러요.

**5단계. 15분이 지났으면 멈추고 녹화 영상으로 안내해요.**

**고쳐졌는지 확인:** "어느 상황인지 찾기"의 두 줄이 모두 `200`이고, <https://audivia.cloud> 를 새로 고쳤을 때 검색이 돼요.

---

## 상황 2. DB 연결 실패

**이렇게 보여요:** health는 `200`인데 videos가 `500`이거나 답이 없어요. 화면에 "영상 목록을 불러오지 못했습니다"가 나와요. 디스코드 현황은 갱신이 멈추고, `/admin.html`은 로그인이 안 돼요. 현황도 DB를 쓰기 때문이에요.

**1단계. DB 상태를 봐요.** (CloudShell)

```bash
aws rds describe-db-instances --region ap-northeast-2 --db-instance-identifier audivia-db \
  --query 'DBInstances[0].DBInstanceStatus' --output text
```

| 결과 | 할 일 |
| --- | --- |
| `available` | 2단계로 가요 |
| `stopped` | 아래 명령으로 켜요. 오래 걸릴 수 있으니 녹화 영상을 미리 준비해요 |
| `starting`, `rebooting`, `backing-up`, `modifying`, `maintenance` | 기다리면서 1분마다 다시 봐요 |
| `storage-full`, `failed` 등 그 밖 | 고치지 말고 바로 5단계로 가요 |

```bash
aws rds start-db-instance --region ap-northeast-2 --db-instance-identifier audivia-db --query 'DBInstance.DBInstanceStatus'
```

**2단계. 서버가 남긴 까닭을 봐요.** (서버 안)

```bash
sudo docker logs --since 10m api 2>&1 | grep -E 'DB에 연결하지 못했어요|DATABASE_URL이 없어요' | tail -5
```

`DATABASE_URL이 없어요`나 `DB에 연결하지 못했어요`가 나오면 3단계로 가요. 아무것도 없으면 DB 연결 문제가 아니에요. 최근 배포가 원인일 수 있으니 상황 1의 4단계로 가요.

**3단계. 다시 배포해요.** 상황 1의 4단계 "평소"와 같아요. 배포하면서 DB 주소와 비밀번호를 새로 읽어요.

**4단계. DB를 다시 시작해요.** 상태가 `available`인데도 안 될 때만 해요. (CloudShell) 저장된 내용은 지워지지 않아요.

```bash
aws rds reboot-db-instance --region ap-northeast-2 --db-instance-identifier audivia-db --query 'DBInstance.DBInstanceStatus'
```

**5단계. 15분이 지났으면 멈추고 녹화 영상으로 안내해요.**

**고쳐졌는지 확인:** videos가 `200`이고, 2분 안에 디스코드 현황의 "마지막 갱신"이 다시 바뀌어요.

---

## 상황 3. 영상 재생 안 됨

**이렇게 보여요:** 목록은 나오는데 재생하면 "영상을 재생할 수 없습니다."가 나와요. 영상 파일은 서버가 아니라 CloudFront가 보내서, 서버를 다시 켜도 고쳐지지 않아요.

**1단계. 범위를 좁혀요.** 다른 영상, 다른 브라우저, 휴대폰 데이터로 한 번씩 재생해요.
- 한 영상만 안 되면 그 영상 문제예요. **다른 영상으로 진행해요.**
- 한 컴퓨터나 와이파이에서만 안 되면 그 인터넷 문제예요. 다른 기기나 휴대폰 핫스팟을 써요.

**2단계. 영상 주소가 열리는지 봐요.** (내 컴퓨터)

Windows (PowerShell):

```powershell
$v = (Invoke-RestMethod "https://audivia.cloud/api/v1/videos?size=1").items[0]
curl.exe -I -m 15 $v.playback_url
```

Mac (터미널):

```bash
curl -s -m 15 "https://audivia.cloud/api/v1/videos?size=1" | jq -r '.items[0].playback_url' | xargs curl -I -m 15
```

- `200`: 파일은 정상이에요. 방금 배포한 뒤부터 안 되면 상황 1의 4단계대로 이전 버전으로 돌리고, 아니면 5단계로 가요.
- `403`, `5xx`, 답 없음: 3단계로 가요.

**3단계. 이번 달 전송량을 봐요.** 디스코드 "전체" 카드의 **영상 전송량**이 무료 100GB의 100%에 가까우면 그것이 원인일 수 있어요. 무료 요금제는 넘어도 추가 요금은 없지만 느려질 수 있어요. 당번이 고칠 수 없으니 5단계로 가요.

**4단계. 영상 CloudFront가 켜져 있는지 봐요.** (CloudShell)

```bash
aws cloudfront get-distribution --id E2FTJKDOJ7K4EZ --query 'Distribution.[Status,DistributionConfig.Enabled]' --output text
```

`Deployed True`가 정상이에요. `InProgress`면 5분 기다려요. `False`면 누가 끈 거예요. 직접 바꾸지 말고 5단계로 가요.

**5단계. 15분이 지났거나 여기로 오라고 했으면 녹화 영상으로 안내해요.**

**고쳐졌는지 확인:** 2단계가 `200`이고, 서로 다른 영상 2개가 10초 넘게 끊기지 않고 재생돼요.

---

## 상황 4. 라이브 방송 안 나옴

**먼저 알 것:** OBS 방송은 **메인 서버**가 받아요. 라이브 서버(GPU)는 꺼져 있어도 방송이 나와요. 라이브 해설을 쓸 때만 켜면 돼요.

**1단계. 1분 기다려요.** OBS에서 방송을 시작하고 약 30초 뒤에 시청자에게 보여요.

**2단계. 서버가 정상인지 봐요.** "어느 상황인지 찾기"의 두 줄이 모두 `200`이 아니면 그 상황부터 고쳐요.

**3단계. OBS를 봐요.** 스튜디오 화면의 서버 주소와 스트림 키를 다시 복사해 넣고, 키프레임 간격을 `2초`로 맞춘 뒤 방송을 다시 시작해요. 체험 계정으로는 방송할 수 없어요. **스트림 키는 비밀번호예요.** 화면 공유나 채팅에 보이지 않게 해요.

**4단계. 방송 프로그램을 다시 켜요.** (서버 안) 하던 방송이 모두 끊겨요. 다른 방송이 잘 나오고 있으면 하지 않아요.

```bash
sudo docker ps -a --format '{{.Names}} {{.Status}}' | grep live
sudo docker restart live-in live-up
```

그다음 OBS에서 방송을 다시 시작해요.

**5단계. 15분이 지났으면 멈추고 녹화 영상으로 안내해요.**

**고쳐졌는지 확인:** 사이트의 라이브 목록에 방송이 나오고 10초 넘게 재생돼요.

### 라이브 서버(GPU) 켜고 끄기

- **켜기:** 디스코드 `서버-상태` 채널에서 **[라이브 서버 켜기]** 를 눌러요. 3~4분 뒤 "방송을 받을 준비가 됐습니다"가 와요.
- **10분이 지나도 `🔴 신호 없음`이면** [끄기]를 누르고, 꺼진 뒤 다시 켜요. "GPU 자리가 없어서"가 나오면 잠시 뒤 다시 눌러요.
- **3시간마다 계속 켤지 물어요.** 20분 안에 답하지 않으면 저절로 꺼져요. 시연 전에 꼭 확인해요.
- **다 쓰면 꺼요.** 1시간에 약 $0.66(약 천 원)이 나가요. **메인 서버의 [끄기]는 누르지 않아요.** 홈페이지가 멈춰요.

---

## 상황 5. 서버가 느림

**1단계. 메모리와 CPU를 봐요.** (서버 안)

```bash
free -h
sudo docker stats --no-stream
```

**2단계. 자막 만들기를 잠깐 꺼요.** `captions`가 CPU나 메모리를 가장 많이 쓸 때 해요. 이미 만든 자막은 그대로 나와요.

```bash
sudo docker stop captions
```

나중에 다시 켤 때는 `sudo docker start captions`예요.

**3단계. 그래도 느리면** 상황 1의 3단계로 가요.

---

## 배포하는 방법

`dev`에 합친 것은 사이트에 바로 나오지 않아요. `main`에 합쳐야 배포돼요. **급하지 않으면 1/7까지 기다려요.**

1. [main과 dev의 차이](https://github.com/stereokkh/jungle-final-project/compare/main...dev)를 열어요. **`schema.sql`이 바뀌었거나 합친 PR의 본문에 "배포하기 전에" 할 일이 적혀 있으면 배포하지 않아요.** DB나 서버를 먼저 바꿔야 해서, 순서가 틀리면 사이트가 고장 나요. 강혜성 님에게 물어봐요.
2. `dev`에서 `main`으로 가는 PR을 만들어요. 제목은 `release: `로 시작해요.
3. 검사가 통과하고 승인을 받으면 **Create a merge commit**으로 합쳐요. 배포는 저절로 시작되고 약 2분 걸려요.
4. **Actions → AWS 배포**가 ✅인지 보고, "어느 상황인지 찾기"의 두 줄이 `200`인지 확인해요. 안 되면 상황 1의 4단계대로 이전 버전으로 돌려요.

---

## 필요한 접속 권한

두 분의 AWS 계정에 필요한 권한이 모두 있는 것을 확인했어요(2026-12-31). **AWS에 로그인하지 못하면 할 수 있는 것은 다시 배포뿐이에요.** 연습 전에 두 분 모두 직접 로그인해 봐요.

| 하는 일 | 필요한 권한 | 지금 있나요 |
| --- | --- | --- |
| 주소 확인(`curl`) | 없음 | 있음 |
| 다시 배포, 이전 버전 | GitHub 저장소 쓰기 권한 | **있음.** 김건호 님, 김준우 님 둘 다 |
| 디스코드 현황, 알림, 켜기 버튼 | `서버-상태` 채널 초대 | 확인 필요. 두 분이 채널이 보이는지 봐 주세요 |
| `/admin.html` | 관리자 비밀번호 | 확인 필요. 강혜성 님이 개인 메시지로 미리 전달해요 |
| CloudShell | AWS 콘솔 로그인, `AWSCloudShellFullAccess` | **있음** |
| 서버 켜기, 다시 시작 | `ec2:DescribeInstances`, `ec2:StartInstances`, `ec2:RebootInstances` | **있음** |
| 서버 안 접속 | `ssm:StartSession`, `ssm:TerminateSession`, `ssm:DescribeSessions`, `ssm:GetConnectionStatus`, `ssm:DescribeInstanceInformation` | **있음** |
| DB 확인, 켜기, 다시 시작 | `rds:DescribeDBInstances`, `rds:StartDBInstance`, `rds:RebootDBInstance` | **있음** |
| 영상 CloudFront 확인 | `cloudfront:GetDistribution` | **있음** |

`infra/`가 만드는 AWS 역할은 서버용(`audivia-server`), 배포용(`audivia-deploy`), 변환용(`audivia-convert`)뿐이에요. 사람이 쓰는 계정을 만드는 코드는 없어요.

## 연습 (#60)

날짜는 #60에서 정해요. 강혜성 님이 함께 있을 때만 해요.

| 상황 | 연습 방법 |
| --- | --- |
| 1 | 서버 안에서 `sudo docker kill api`를 실행하고 시간을 재요. 1분 안에 health가 `200`이 되고 디스코드에 🔴, 🟢 알림이 와야 해요. 🟢는 다시 응답하고 30초쯤 지나서 와요. 그다음 2~3단계의 확인 명령만 실행해요 |
| 2 | DB는 끄지 않아요. 1~2단계의 확인 명령만 실행해요. `available`이 나오고 로그는 비어 있어야 정상이에요 |
| 3 | 2단계와 4단계를 실행해요. `200`과 `Deployed True`가 나와야 정상이에요 |

`@everyone` 맨션은 5분에 한 번만 와요(#279). 5분 안에 다시 연습하면 맨션 없이 글만 와요. 🟢가 오기 전에 또 끄면 글도 오지 않아요. API가 꺼진 동안의 실패는 API가 세지 못해서, 강제로 꺼도 대시보드의 "서버 오류"는 오르지 않을 수 있어요.
