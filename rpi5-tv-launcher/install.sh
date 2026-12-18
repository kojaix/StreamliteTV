#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="${HOME}/.config/tv_launcher"
SERVICE_SRC="${APP_DIR}/tv-launcher.service"
SERVICE_DST="/etc/systemd/system/tv-launcher.service"

echo "=== Atualizando dependências (Raspberry Pi OS / Debian Trixie) ==="
sudo apt-get update
sudo apt-get install -y python3-pyqt6 python3-pygame cec-utils

echo "=== Configurando permissões e diretório de configuração ==="
chmod +x "${APP_DIR}/tv_launcher.py"
mkdir -p "${CONFIG_DIR}"

if [ ! -f "${CONFIG_DIR}/apps.json" ] && [ -f "${APP_DIR}/apps.example.json" ]; then
    cp "${APP_DIR}/apps.example.json" "${CONFIG_DIR}/apps.json"
    echo "Arquivo inicial copiado para ${CONFIG_DIR}/apps.json"
fi

if [ -f "${SERVICE_SRC}" ]; then
    echo "=== Instalando serviço systemd ==="
    sed -i "s|%h/Documentos/teste/rpi5-tv-launcher|${APP_DIR}|g" "${SERVICE_SRC}"
    sudo cp "${SERVICE_SRC}" "${SERVICE_DST}"
    sudo systemctl daemon-reload
    sudo systemctl enable tv-launcher.service
fi

echo "=== Pronto! Execute: python3 ${APP_DIR}/tv_launcher.py ==="
