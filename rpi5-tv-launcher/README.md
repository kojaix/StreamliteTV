# StreamLite — RPi5 / PC Linux TV Launcher

Launcher híbrido: **PyQt6 é a casca** (`QWebEngineView`, gamepad, ações no sistema) e **HTML/CSS/JS é a interface**. Sem reescrita: as correções das Fases 1–6 foram aplicadas sobre a arquitetura original.

Backup da versão anterior (antes das correções estruturais): `../rpi5-tv-launcher-backup-20261219/` — o "botão de desfazer" se algo quebrar.

---

## As seis fases de correção

### Fase 1 — Estabilidade e desempenho

- **Áudio liberado:** removido `--mute-audio` (a TV não fica mais muda).
- **GPU habilitada:** `--disable-gpu-compositing` foi substituído por `--enable-gpu-rasterization` + `--enable-oop-rasterization`. Se o driver da sua placa der problema, rode com `STREAMLITE_NO_GPU=1 ./start.sh` (ou descomente a linha no `tv-launcher.service`) para voltar ao modo somente-CPU.
- **Partida sem bloqueio:** a abertura inicial carrega só os apps manuais (`apps.json`) e emite na hora; Flatpak/Waydroid são descobertos em segundo plano (~1,2 s depois). Recarregar (R) continua forçando a varredura completa.
- **Cache de disco limitado:** HTTP cache do WebEngine com teto de 256 MiB, para não crescer sem parar.
- **Ordenação persistente de verdade:** apps manuais vão para `apps.json`; Flatpak/Waydroid ganham sobreposição em `~/.config/tv_launcher/order-overrides.json` (chave `"tipo|comando"`), gravada de forma atômica (arquivo temporário + `os.replace`). JSON corrompido é copiado para `.json.bak-corrupt` e recriado com os padrões, em vez de zerar a lista.
- **Processos gerenciados:** fechar um app usa `terminate()` → espera até 2,5 s → `kill()` se precisar; o Waydroid só lança o app depois de confirmar `RUNNING`.

### Fase 2 — Joystick e navegação

- Foco dos cards **trava nas bordas** (não dá mais a volta pelo módulo) e o número de colunas é detectado da grade real via CSS, então a seta ↑/↓ continua certa mesmo se a grade mudar.
- **Hot-plug:** o controle é reencontrado sozinho ao reconectar; não é preciso reiniciar o launcher.
- **Repetição suave ao segurar:** primeira ação imediata, depois repetição a partir de 0,40 s, a cada 0,12 s (sem rajada nem martelar o botão).

### Fase 3 — Interface visual

- Tamanhos em `clamp()` com `vh`/`vw`: escala de Full HD até 4K sem cortes nem letras minúsculas; foco do card com anel duplo bem visível a ~3 m.
- Navegação normal usa só atualização do foco (sem redesenhar a tela inteira); re-render completo fica reservado a mudanças de dados/categoria/ordem.

### Fase 4 — Personalização e categorias

- **Favoritos** (tecla `V` sobre um card): estrela no card, sobrevivem em `settings.json` (`~/.config/tv_launcher/settings.json`, gravado atomicamente).
- **Categorias próprias:** abra o menu de configurações pelo botão de menu rápido do gamepad, crie/remova categorias. A categoria **Favoritos** aparece junto com as embutidas.

### Fase 5 — Aplicativos e serviços

- WebApps abertos ficam no **histórico** (menu de configurações → 🕘 Histórico de WebApps, mais recentes primeiro, até 20 entradas); reabrir usa casamento exato por `tipo|URL`.
- Ao voltar de um WebApp, a página é parada (`page().stop()`) antes do `about:blank`, liberando memória.
- ⚠️ **DRM — estado honesto:** não foi possível testar em Raspberry Pi real com TV. A qualidade alta de YouTube/Netflix depende de suporte Widevine no Qt WebEngine, que costuma ser limitado; o alvo seguro de teste é o **Pluto TV** (tier gratuito). Flatpak e Waydroid são tratados na descoberta e no fechamento, mas o comportamento final depende do ambiente instalado.

### Fase 6 — Otimização e versão estável

- `start.sh` e `tv-launcher.service` sincronizados com as flags de GPU do `prototype.py`; serviço já tem `Restart=on-failure` + `RestartSec=3`.
- Correção da mensagem do instalador (reordenar é **Select / □ / △ ou S/Tab** — a tecla O é voltar/cancelar).
- Testes executados neste ambiente (sem display/Pi): `py_compile` nos 4 arquivos Python, teste offscreen real do histórico da bridge, e testes de favoritos/categorias/JSON corrompido. **Falta validar na bancada:** GPU no Pi 5, DRM (YouTube/Netflix) e Waydroid em sessão longa.

---

## Web Apps incluídos

Já vêm no `apps.example.json` (entre outros: YouTube, Netflix, Disney+, Prime Video, Twitch):

| App              | URL                              |
|------------------|----------------------------------|
| Pluto TV         | https://pluto.tv                 |
| Tubi             | https://tubitv.com               |
| +SBT             | https://maissbt.com.br           |
| Soul TV          | https://soultv.com               |
| Mercado Play     | https://play.mercadolivre.com.br |
| Crackle          | https://www.crackle.com          |
| Plex             | https://app.plex.tv              |
| Runtime          | https://www.runtime.tv           |

> +SBT, Soul TV e Mercado Play são gratuitos e em português (BR). O Mercado Play exige login na conta do Mercado Livre. Alguns sites podem restringir conteúdo por região ou browser.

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
- Cria a pasta de ícones `~/.config/tv_launcher/icons/` e copia para lá os ícones da pasta `icons/` do projeto (sem sobrescrever os seus)
- Se o seu `apps.json` ainda tem Samsung TV Plus, LG Channels ou The Roku Channel, troca por +SBT, Soul TV e Mercado Play (com backup em `apps.json.bak`)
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
   | +SBT           | `sbt.png`  `maissbt.png`      |
   | Soul TV        | `soultv.png`                  |
   | Mercado Play   | `mercadoplay.png`             |

   Extensões suportadas: `.png` `.jpg` `.jpeg` `.webp` `.svg`

3. Reinicie o launcher ou pressione **R** para recarregar.

Você também pode continuar usando o campo `"icon"` no `apps.json` com caminho absoluto ou relativo.

---

## Reordenar os cards

1. Pressione **Select**, **□ (Square)** ou **△ (Triangle)** → entra no **MODO REORDENAR**
2. Use **← → ↑ ↓** (ou analógico) para mover o card selecionado
3. Pressione **X / Enter / Start** para **salvar** a nova ordem
4. **O (Circle) / Esc** cancela e descarta as mudanças

A ordem é gravada no `apps.json` (apps manuais) e em `order-overrides.json` (Flatpak/Waydroid).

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
| Favoritar               | —                          | V                |
| Recarregar apps         | —                          | R                |

---

## Estrutura de arquivos importante

```
~/.config/tv_launcher/
├── apps.json               ← seus apps + ordem (manuais)
├── order-overrides.json    ← ordem dos apps descobertos (Flatpak/Waydroid)
├── settings.json           ← favoritos e categorias próprias
└── icons/                  ← coloque as imagens aqui
    ├── plutotv.png
    ├── youtube.jpg
    └── ...
```

---

## Dicas de desempenho no Raspberry Pi 5

- Use o `start.sh` (já traz as flags otimizadas)
- Prefira ícones PNG/JPG de tamanho moderado (ex.: 400–600 px de largura)
- Se a interface ainda estiver pesada, experimente desligar a composição do desktop ou usar X11 em vez de Wayland
- A partida rápida + descoberta em segundo plano evita travadinhas ao ligar

Bom entretenimento!
