#!/bin/bash
# Paste into "User data" when launching an EC2 server (Amazon Linux 2023, x86, t3.small, 20 GB disk, ports 80 and 443 open).
# About ten minutes later the site answers at https://<public-ip-with-dashes>.sslip.io, with Redis for the counts.
# Your password for /api/people and the site address are in /opt/snipleaf/.env on the server.
set -euxo pipefail
dnf install -y git docker
systemctl enable --now docker
mkdir -p /usr/local/lib/docker/cli-plugins
curl -fsSL "https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$(uname -m)" -o /usr/local/lib/docker/cli-plugins/docker-compose
curl -fsSL "https://github.com/docker/buildx/releases/download/v0.19.3/buildx-v0.19.3.linux-amd64" -o /usr/local/lib/docker/cli-plugins/docker-buildx
chmod +x /usr/local/lib/docker/cli-plugins/*
fallocate -l 2G /swap && chmod 600 /swap && mkswap /swap && swapon /swap && echo '/swap none swap sw 0 0' >> /etc/fstab   # the build needs more than 2 GB

git clone --depth 1 https://github.com/commitBhoot/Snipleaf.git /opt/snipleaf
cd /opt/snipleaf
token=$(curl -fsS -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')
ip=$(curl -fsS -H "X-aws-ec2-metadata-token: $token" http://169.254.169.254/latest/meta-data/public-ipv4)
set +x
(umask 077; printf 'SITE=%s.sslip.io\nOWNER_KEY=%s\n' "${ip//./-}" "$(openssl rand -hex 16)" > .env)
set -x
docker compose -f docker-compose.yml -f docker-compose.aws.yml up -d --build
