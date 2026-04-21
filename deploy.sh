#!/usr/bin/env bash
# Deploy CCT on the existing DO droplet. Mirrors the ChannelView deploy pattern.
#
# Usage (on the server, in /root/cct):
#   chmod +x deploy.sh && ./deploy.sh

set -e

echo "==> Pulling latest code"
git pull origin main || true

echo "==> Building image"
docker compose build

echo "==> Restarting container"
docker compose up -d

echo "==> Status"
docker compose ps
echo
echo "==> Health check"
sleep 2
curl -sSf http://127.0.0.1:5080/health && echo
echo
echo "Deployed. Public URL: https://cct.mychannelview.com"
