#!/bin/sh
# Выкладка на VPS (запускать на сервере из каталога репозитория): межсетевой экран, сеть и образ песочниц, стек.
# Перед первым запуском: infra/docker/.env (см. .env.example). Порты 80/443 занимает Caddy тренажёра.
set -eu
cd "$(dirname "$0")/../.."
FREE_GB=$(df -BG --output=avail / | tail -1 | tr -dc 0-9)
NEED_GB=5  # первая сборка; повторные идут из кэша слоёв
docker image inspect trainer-sandbox:1 >/dev/null 2>&1 && NEED_GB=2
if [ "$FREE_GB" -lt "$NEED_GB" ]; then
    echo "свободно ${FREE_GB} ГБ — для сборки образов нужно ≥ ${NEED_GB} ГБ; освободите место или соберите вне сервера"
    exit 1
fi
# 1) экран — раньше песочниц; служба поднимает его при загрузке до Docker
cat > /etc/systemd/system/trainer-sandbox-firewall.service <<UNIT
[Unit]
Description=Trainer sandbox egress firewall
Before=docker.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh $(pwd)/infra/deploy/sandbox-firewall.sh
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now trainer-sandbox-firewall.service
sh infra/deploy/sandbox-firewall.sh
# 2) сеть песочниц: закреплённые мост и подсеть, без связи между контейнерами
docker network inspect trainer-sandbox >/dev/null 2>&1 || docker network create --subnet 172.31.250.0/24 \
    -o com.docker.network.bridge.name=trbr-sandbox -o com.docker.network.bridge.enable_icc=false trainer-sandbox
# 3) дом ученика на диске: по ext4-образу на дом (1–HOME_SLOTS, свой у каждого ученика во всех группах), размер — HOME_SIZE; запись сверх него
#    не проходит, и один ученик не заполнит диск сервера (образы разрежённые — место занимается по мере записи)
#    Docker сам loop-устройства не подключает (`o=loop` → «loop: invalid argument»): образ монтирует хост (fstab),
#    том Docker — bind на точку монтирования
HOME_SIZE=${HOME_SIZE:-500M}
HOME_SLOTS=${HOME_SLOTS:-10}  # домов — столько же, сколько HOME_SLOTS в classroom/groups.py и томов API в compose
mkdir -p /srv/trainer/homes
for seat in $(seq 1 "$HOME_SLOTS"); do
    img=/srv/trainer/homes/seat$seat.img mnt=/srv/trainer/homes/seat$seat vol=trainer-home-seat$seat
    if [ ! -f "$img" ]; then
        truncate -s "$HOME_SIZE" "$img"
        mkfs.ext4 -q -F "$img"
    fi
    mkdir -p "$mnt"
    grep -q " $mnt " /etc/fstab || echo "$img $mnt ext4 loop,nodev,nosuid 0 0" >> /etc/fstab
    mountpoint -q "$mnt" || mount "$mnt"
    [ "$(docker volume inspect "$vol" -f '{{.Options.type}}' 2>/dev/null)" = ext4 ] && docker volume rm "$vol" >/dev/null
    docker volume inspect "$vol" >/dev/null 2>&1 || docker volume create --driver local \
        --opt type=none --opt device="$mnt" --opt o=bind "$vol" >/dev/null
done
# 4) образ песочницы и стек
docker build -t trainer-sandbox:1 sandbox/image
docker compose -f infra/docker/docker-compose.yml --env-file infra/docker/.env up -d --build
# Caddyfile смонтирован файлом: git reset кладёт новый файл, а контейнер держит старый — перезапуск, если он менялся
sum=$(sha256sum infra/docker/Caddyfile | cut -d' ' -f1)
if [ "$(cat /srv/trainer/caddyfile.sha 2>/dev/null)" != "$sum" ]; then
    docker restart trainer-caddy >/dev/null && echo "$sum" > /srv/trainer/caddyfile.sha
fi
# 5) автовыкладка: раз в минуту новый коммит main с зелёным CI (infra/deploy/autodeploy.sh)
cat > /etc/systemd/system/trainer-autodeploy.service <<UNIT
[Unit]
Description=Trainer autodeploy from GitHub main
After=docker.service network-online.target
[Service]
Type=oneshot
TimeoutStartSec=30min
ExecStart=/bin/sh $(pwd)/infra/deploy/autodeploy.sh
UNIT
cat > /etc/systemd/system/trainer-autodeploy.timer <<UNIT
[Unit]
Description=Trainer autodeploy check every minute
[Timer]
OnBootSec=2min
OnUnitInactiveSec=1min
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now trainer-autodeploy.timer
docker compose -f infra/docker/docker-compose.yml --env-file infra/docker/.env ps
