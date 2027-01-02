# setup-https.sh가 서버 안에서 실행하는 부분이에요. NAME(인증서 주소)이 필요해요.
# 443번으로 들어온 요청을 풀어서 api(80번)에 넘겨요. 배포(run-on-server.sh)는 그대로 80번만 쓰면 돼요.
set -euo pipefail
export HOME=/root
DIR=/opt/audivia-https
mkdir -p $DIR/letsencrypt

cat >$DIR/Caddyfile <<EOF
{
	auto_https off
	admin 127.0.0.1:2019
	# 오류 기록에 접속한 사람의 주소와 요청 머리글을 남기지 않아요.
	log {
		format filter {
			wrap json
			fields {
				request>remote_ip delete
				request>remote_port delete
				request>client_ip delete
				request>headers delete
			}
		}
	}
}
https://$NAME {
	tls /etc/letsencrypt/live/$NAME/fullchain.pem /etc/letsencrypt/live/$NAME/privkey.pem
	# 접속한 사람의 주소. 요청을 너무 많이 하는 사람을 막을 때 써요(backend/src/limits.py).
	reverse_proxy 127.0.0.1:80 {
		header_up X-Viewer-Ip {http.request.header.X-Forwarded-For}
	}
}
EOF

# 인증서는 90일짜리예요. 매일 새벽에 확인해서 끝나 가면 새로 받아요. 이메일은 등록하지 않아요.
cat >$DIR/cert.sh <<EOF
#!/bin/bash
set -euo pipefail
docker run --rm --network host -v $DIR/letsencrypt:/etc/letsencrypt certbot/dns-route53:v5.12.1 certonly --dns-route53 \\
  -n -q --agree-tos --register-unsafely-without-email --keep-until-expiring -d $NAME
if docker inspect https >/dev/null 2>&1; then docker exec https caddy reload --force --config /etc/caddy/Caddyfile; fi
EOF
cat >/etc/systemd/system/audivia-cert.service <<EOF
[Service]
Type=oneshot
ExecStart=/bin/bash $DIR/cert.sh
EOF
cat >/etc/systemd/system/audivia-cert.timer <<EOF
[Timer]
OnCalendar=*-*-* 19:30:00 UTC
Persistent=true
[Install]
WantedBy=timers.target
EOF

bash $DIR/cert.sh
docker rm -f https >/dev/null 2>&1 || true
docker run -d --name https --restart unless-stopped --network host --log-opt max-size=10m --log-opt max-file=3 \
  -v $DIR/Caddyfile:/etc/caddy/Caddyfile:ro -v $DIR/letsencrypt:/etc/letsencrypt:ro caddy:2.11.9 >/dev/null
systemctl daemon-reload
systemctl enable --now audivia-cert.timer >/dev/null 2>&1

# 인증서까지 확인해요(-k를 쓰지 않아요).
for _ in $(seq 15); do
  if curl -fsS -m 3 --resolve "$NAME:443:127.0.0.1" "https://$NAME/api/v1/health" 2>/dev/null; then
    echo " 443번이 응답해요."
    exit 0
  fi
  sleep 1
done
echo "443번이 응답하지 않아요. 서버에서 docker logs https 로 봐요."
exit 1
