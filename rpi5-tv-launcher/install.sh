#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="${HOME}/.config/tv_launcher"
ICONS_DIR="${CONFIG_DIR}/icons"
SERVICE_SRC="${APP_DIR}/tv-launcher.service"
SERVICE_DST="/etc/systemd/system/tv-launcher.service"

echo "=== StreamLite — instalação otimizada ==="
echo "Diretório do app: ${APP_DIR}"

echo "=== Atualizando dependências (Raspberry Pi OS / Debian) ==="
sudo apt-get update
sudo apt-get install -y \
    python3-pyqt6 \
    python3-pyqt6.qtwebengine \
    python3-pygame \
    cec-utils

echo "=== Configurando permissões e diretórios ==="
chmod +x "${APP_DIR}/backend/prototype.py" "${APP_DIR}/start.sh" 2>/dev/null || true
mkdir -p "${CONFIG_DIR}" "${ICONS_DIR}"

if [ ! -f "${CONFIG_DIR}/apps.json" ] && [ -f "${APP_DIR}/apps.example.json" ]; then
    cp "${APP_DIR}/apps.example.json" "${CONFIG_DIR}/apps.json"
    echo "Arquivo inicial copiado para ${CONFIG_DIR}/apps.json"
fi

# Atualiza o serviço com o caminho real
if [ -f "${SERVICE_SRC}" ]; then
    echo "=== Instalando serviço systemd ==="
    TMP_SERVICE=$(mktemp)
    sed "s|%APP_DIR%|${APP_DIR}|g; s|%USER%|${USER}|g" "${SERVICE_SRC}" > "${TMP_SERVICE}"
    sudo cp "${TMP_SERVICE}" "${SERVICE_DST}"
    rm -f "${TMP_SERVICE}"
    sudo systemctl daemon-reload
    sudo systemctl enable tv-launcher.service
    echo "Serviço instalado. Para iniciar agora: sudo systemctl start tv-launcher"
fi

echo ""
echo "=== Pronto! ==="
echo "Modo híbrido (recomendado):"
echo "  ${APP_DIR}/start.sh"
echo ""
echo "Ícones locais: coloque arquivos em ${ICONS_DIR}"
echo "  Exemplo:  ${ICONS_DIR}/plutotv.png   ou   ${ICONS_DIR}/youtube.jpg"
echo "  O nome do arquivo (sem extensão) deve bater com o nome do app (espaços e símbolos são ignorados)."
echo ""
echo "Reordenar cards: aperte Select / Start ou a tecla O → mova com ← → → confirme com X/Enter para salvar."
