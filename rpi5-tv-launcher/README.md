# StreamLite — RPi5 / PC Linux TV Launcher

Launcher híbrido: **PyQt6 é a casca** (`QWebEngineView`, gamepad, HDMI-CEC e ações no sistema) e **HTML/CSS/JS é a interface**. Mantém o launcher PyQt6 clássico como fallback.

## Instalação

```bash
cd ~/Documentos/Projeto\ Padrão/rpi5-tv-launcher
chmod +x install.sh
./install.sh
```

O script instala `python3-pyqt6`, `python3-pyqt6.qtwebengine`, `python3-pygame` e `cec-utils`, cria `~/.config/tv_launcher/apps.json` a partir de `apps.example.json` e instala o serviço systemd.

## Executar

```bash
# Modo híbrido (recomendado)
python3 ~/Documentos/Projeto\ Padrão/rpi5-tv-launcher/backend/prototype.py

# Atalho direto
~/Documentos/Projeto\ Padrão/rpi5-tv-launcher/start.sh
```

## Como funciona

- `backend/prototype.py` — janela PyQt6 com `QWebEngineView` e `QWebChannel`.
- `launcher/streamlite/backend/apps.py` — lê `apps.json`, Flatpak e Waydroid; executa apps.
- `launcher/streamlite/backend/bridge.py` — expõe `bridge.launchCommand(type, command, name)`, `reload()`, `closeLastApp()` ao JS.
- `launcher/streamlite/backend/joystick.py` — gamepad → comandos (`left`, `confirm`, `next_category`, `fullscreen`...).
- `launcher/streamlite/launcher/` — interface HTML/CSS/JS com cards grandes 16:9 estilo Google TV e categorias.

Fluxo: o Python envia os apps ao JS via `appsChanged`; o JS renderiza cards grandes estilo Google TV; `X/Enter` chama `bridge.launchCommand(type, command, name)` e o Python executa `flatpak run`, `xdg-open`, `waydroid app launch`, etc.

### Card com imagem própria

Edite `~/.config/tv_launcher/apps.json` e informe o campo `icon` no app desejado:

```json
{
  "name": "YouTube",
  "type": "web",
  "command": "https://youtube.com/tv",
  "category": "Favoritos",
  "icon": "/home/kjzn/Imagens/youtube.png"
}
```

Caminhos absolutos, relativos ao `apps.json`, `http(s)://`, `file://` e `data:` funcionam. Sem `icon`, o card usa um gradiente colorido e o emoji do tipo do app.

## Controles

- Analógico / D-pad: navegar em cards grandes 16:9 (cima/baixo = ±3 colunas)
- **X / A / Enter: abrir o app selecionado**
- **L1 / R1 (botões 4/5): trocar de categoria**
- **L2 / R2 (botões 6/7): alternar tela cheia**
- **O / B / Esc: fechar o app aberto e voltar ao launcher** (sem app aberto, volta de categoria)
- Select / Start (botões 8/9): configurações / menu rápido
- `R`: recarregar apps
- `F`: alternar tela cheia pelo teclado

## Categorias

`Favoritos`, `Flatpak`, `Web App`, `Android`, `Todos`, `Sistema`, `Streaming`, `Outros`.
