# StreamLite — RPi5 / PC Linux TV Launcher (versão otimizada)

Launcher híbrido: **PyQt6 é a casca** (`QWebEngineView`, gamepad, ações no sistema) e **HTML/CSS/JS é a interface**.

Foco desta versão: **velocidade e desempenho**, novos apps de streaming gratuitos, **reordenação de cards** e **ícones locais extremamente fáceis**.

---

## O que mudou (melhorias de desempenho)

- Cache de 90s na listagem de Flatpak e Waydroid (não fica rodando `subprocess` toda hora)
- Sleep adaptativo no joystick (menos CPU quando o stick está parado)
- Flags Chromium otimizadas para RPi5 (`--disable-gpu-compositing`, etc.)
- Renderização JS com `DocumentFragment` + `content-visibility` + `contain`
- Cache de disco do WebEngine ativado
- Ordenação por campo numérico `order` (rápida e estável)

---

## Novos Web Apps de streaming (gratuitos / FAST)

Já vêm no `apps.example.json`:

| App              | URL                              |
|------------------|----------------------------------|
| Pluto TV         | https://pluto.tv                 |
| Tubi             | https://tubitv.com               |
| Samsung TV Plus  | https://www.samsungtvplus.com    |
| LG Channels      | https://www.lgchannels.com       |
| The Roku Channel | https://therokuchannel.roku.com  |
| Crackle          | https://www.crackle.com          |
| Plex             | https://app.plex.tv              |
| Runtime          | https://www.runtime.tv           |

Mais YouTube, Netflix, Disney+, Prime Video e Twitch.

> Observação: alguns sites (Samsung TV Plus / LG Channels) podem restringir o conteúdo conforme região ou browser. No RPi5 o Chromium embutido costuma funcionar bem.

---

## Instalação

```bash
cd /caminho/para/rpi5-tv-launcher
chmod +x install.sh start.sh
./install.sh
```

O script:
- Instala PyQt6 + QtWebEngine + pygame + cec-utils
- Cria `~/.config/tv_launcher/apps.json`
- Cria a pasta de ícones `~/.config/tv_launcher/icons/`
- Instala o serviço systemd com o caminho correto

## Executar

```bash
./start.sh
# ou
python3 backend/prototype.py
```

---

## Ícones locais (super fácil)

1. Coloque a imagem em:
   ```
   ~/.config/tv_launcher/icons/
   ```

2. Nomeie o arquivo de forma que bata com o nome do app (espaços e símbolos são ignorados):

   | App            | Arquivos aceitos              |
   |----------------|-------------------------------|
   | Pluto TV       | `plutotv.png`  `pluto.png`    |
   | YouTube        | `youtube.png`  `youtube.jpg`  |
   | Samsung TV Plus| `samsungtvplus.png`           |
   | LG Channels    | `lgchannels.png`              |

   Extensões suportadas: `.png` `.jpg` `.jpeg` `.webp` `.svg`

3. Reinicie o launcher ou pressione **R** para recarregar.

Você também pode continuar usando o campo `"icon"` no `apps.json` com caminho absoluto ou relativo.

---

## Reordenar os cards

1. Pressione **Select**, **□ (Square)** ou **△ (Triangle)** → entra no **MODO REORDENAR**
2. Use **← →** (ou analógico) para mover o card selecionado
3. Pressione **X / Enter / Start** para **salvar** a nova ordem
4. **O (Circle) / Esc** cancela e descarta as mudanças

A ordem é gravada no `~/.config/tv_launcher/apps.json` (campo `order`).

---

## Controles

| Ação                    | Gamepad                    | Teclado          |
|-------------------------|----------------------------|------------------|
| Navegar                 | Analógico / D-pad          | Setas            |
| Abrir app               | **X** (Cross)              | Enter / Espaço   |
| Voltar / fechar app     | **O** (Circle)             | Esc              |
| **Reordenar cards**     | **Select / □ / △**         | S / Tab          |
| Salvar ordem            | **Start** (no modo reorder)| Enter            |
| Trocar categoria        | L1 / R1                    | —                |
| Fullscreen              | L2 / R2                    | F                |
| Recarregar apps         | —                          | R                |

---

## Estrutura de arquivos importante

```
~/.config/tv_launcher/
├── apps.json          ← seus apps + ordem
└── icons/             ← coloque as imagens aqui
    ├── plutotv.png
    ├── youtube.jpg
    └── ...
```

---

## Dicas de desempenho no Raspberry Pi 5

- Use o `start.sh` (já traz as flags otimizadas)
- Prefira ícones PNG/JPG de tamanho moderado (ex.: 400–600 px de largura)
- Se a interface ainda estiver pesada, experimente desligar a composição do desktop ou usar X11 em vez de Wayland
- O cache de Flatpak/Waydroid evita travadinhas a cada reload

Bom entretenimento!
