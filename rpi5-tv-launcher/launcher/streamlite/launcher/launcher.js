/* StreamLite frontend — otimizado + reordenação de cards + ícones locais.
 *
 * Performance:
 * - DocumentFragment na renderização
 * - Menos reflows (updateFocus só mexe nas classes necessárias)
 * - CSS containment / will-change já no style.css
 */

// Colunas detectadas do grid real (não hardcoded): muda com o CSS
// de resolução e o JS navega igual à tela que você está vendo.
let COLS = 3;
function detectCols() {
    try {
        const computed = getComputedStyle(cardsEl).gridTemplateColumns;
        const count = computed ? computed.split(/\s+/).filter(Boolean).length : 0;
        if (count > 0) COLS = count;
    } catch (_) { /* mantém o último valor */ }
}
window.addEventListener("resize", () => {
    detectCols();
    updateFocus();
});

const BUILTIN_CATEGORIES = [
    "Favoritos",
    "Flatpak",
    "Web App",
    "Android",
    "Todos",
    "Sistema",
    "Streaming",
    "Outros",
];

const ICONS = {
    flatpak: "📦",
    waydroid: "🤖",
    appimage: "📀",
    web: "🌐",
    command: "⚙",
};

const cardsEl = document.getElementById("cards");
const categoriesEl = document.getElementById("categories");
const titleEl = document.getElementById("section-title");
const statusEl = document.getElementById("status");
const reorderBadge = document.getElementById("reorder-badge");

// Categorias efetivas = embutidas + as criadas pelo usuário (settings.json).
// Favoritos são chaves estáveis "type|command" persistidas no backend.
let categories = [...BUILTIN_CATEGORIES];
let favorites = new Set();
let customCategories = [];
let settingsOpen = false;
let overlaySelected = 0;
let overlayInputMode = false;

let bridge = null;
let apps = [];
let visibleApps = [];
let selected = 0;
let selectedCategory = 0;
let categoryHistory = [];
let reorderMode = false;

function appKey(app) {
    return (app.type || "") + "|" + (app.command || "");
}

function normalizeCategory(name) {
    return String(name || "Outros").trim();
}

function matchesCategory(app, category) {
    if (category === "Todos") return true;
    if (category === "Favoritos") return favorites.has(appKey(app));
    if (category === "Web App") return app.type === "web";
    if (category === "Android") return app.type === "waydroid";
    if (category === "Flatpak") return app.type === "flatpak";
    return normalizeCategory(app.category) === category;
}

function setSelectedCategory(index, fromHistory = false) {
    index = (index + categories.length) % categories.length;
    if (!fromHistory && index !== selectedCategory) {
        categoryHistory.push(selectedCategory);
    }
    selectedCategory = index;
    titleEl.textContent = categories[selectedCategory] + (reorderMode ? "  •  MODO REORDENAR" : "");
    renderCategories();
    applyFilter();
}

function renderCategories() {
    const frag = document.createDocumentFragment();
    categories.forEach((name, index) => {
        const btn = document.createElement("button");
        btn.className = "category" + (index === selectedCategory ? " active focused" : "");
        btn.textContent = name;
        btn.addEventListener("click", () => setSelectedCategory(index));
        frag.appendChild(btn);
    });
    categoriesEl.innerHTML = "";
    categoriesEl.appendChild(frag);
}

function renderCards() {
    detectCols();
    const frag = document.createDocumentFragment();

    if (!visibleApps.length) {
        const empty = document.createElement("div");
        empty.className = "empty";
        empty.textContent = "Nenhum app encontrado nesta categoria.";
        frag.appendChild(empty);
        cardsEl.innerHTML = "";
        cardsEl.appendChild(frag);
        return;
    }

    visibleApps.forEach((app, index) => {
        const card = document.createElement("div");
        card.className = "card" + (index === selected ? " selected" : "");
        card.dataset.index = String(index);
        card.dataset.type = app.type;
        card.tabIndex = 0;

        if (app.icon) {
            const image = document.createElement("img");
            image.className = "card-image";
            image.src = app.icon;
            image.alt = "";
            image.loading = "lazy";
            image.decoding = "async";
            card.appendChild(image);
        } else {
            const art = document.createElement("div");
            art.className = "card-art";
            art.textContent = ICONS[app.type] || "◈";
            card.appendChild(art);
        }

        const overlay = document.createElement("div");
        overlay.className = "card-overlay";

        const title = document.createElement("h2");
        title.textContent = app.name;

        const meta = document.createElement("p");
        meta.textContent = app.type.toUpperCase() + " · " + app.category;

        overlay.append(title, meta);
        card.appendChild(overlay);

        if (favorites.has(appKey(app))) {
            const star = document.createElement("div");
            star.className = "fav-badge";
            star.textContent = "★";
            star.setAttribute("aria-label", "Favorito");
            card.appendChild(star);
        }

        if (reorderMode) {
            const badge = document.createElement("div");
            badge.className = "order-badge";
            badge.textContent = String(index + 1);
            card.appendChild(badge);
        }

        card.addEventListener("click", () => {
            if (reorderMode) {
                selected = index;
                updateFocus();
            } else {
                launchApp(index);
            }
        });
        frag.appendChild(card);
    });

    cardsEl.innerHTML = "";
    cardsEl.appendChild(frag);
    updateFocus();
}

function applyFilter() {
    const category = categories[selectedCategory];
    visibleApps = apps.filter((app) => matchesCategory(app, category));
    // Mantém a ordem já vinda do backend (campo order)
    selected = Math.min(selected, Math.max(0, visibleApps.length - 1));
    renderCards();
}

function updateFocus() {
    const cards = cardsEl.querySelectorAll(".card");
    cards.forEach((card, index) => {
        const should = index === selected;
        if (card.classList.contains("selected") !== should) {
            card.classList.toggle("selected", should);
        }
    });

    const categories = categoriesEl.querySelectorAll(".category");
    categories.forEach((cat, index) => {
        const should = index === selectedCategory;
        if (cat.classList.contains("focused") !== should) {
            cat.classList.toggle("focused", should);
        }
    });

    if (cards[selected]) {
        cards[selected].scrollIntoView({ block: "nearest", inline: "nearest", behavior: "smooth" });
    }
}

function moveCard(delta) {
    if (!visibleApps.length) return;
    detectCols();

    // Para nas bordas em vez de dar a volta: foco previsível, sem
    // "pular" para o outro lado da tela.
    const to = selected + delta;
    if (to < 0 || to >= visibleApps.length) return;

    if (reorderMode) {
        // Troca de posição com o vizinho
        const tmp = visibleApps[selected];
        visibleApps[selected] = visibleApps[to];
        visibleApps[to] = tmp;
        selected = to;
        renderCards();
        return;
    }

    selected = to;
    updateFocus();
}

function setStatus(message) {
    statusEl.textContent = message || "";
}

function launchApp(index) {
    if (!bridge) {
        setStatus("Ponte Python ainda não conectada.");
        return;
    }
    if (reorderMode) return;

    selected = index;
    updateFocus();
    const app = visibleApps[index];
    if (!app) return;
    bridge.launchCommand(app.command, app.type, app.name);
}

function toggleReorderMode() {
    reorderMode = !reorderMode;
    if (reorderBadge) {
        reorderBadge.style.display = reorderMode ? "inline-block" : "none";
    }
    titleEl.textContent = categories[selectedCategory] + (reorderMode ? "  •  MODO REORDENAR" : "");
    renderCards();
    setStatus(reorderMode
        ? "MODO REORDENAR: ← → move o card  •  Start/Select salva e sai"
        : "Ordem salva / modo normal");
}

function saveCurrentOrder() {
    if (!bridge || !reorderMode) return;

    // O backend numera pela posição na lista recebida. Se enviássemos só
    // os visíveis, o restante seria jogado para o fim e a ordem global
    // se destruiria. Mescla: percorre `apps` e, nos slots de apps visíveis,
    // emite os itens já reordenados — preserva o entrelaçamento original.
    const visibleKeys = new Set(visibleApps.map(appKey));
    let cursor = 0;
    const merged = [];
    for (const app of apps) {
        if (visibleKeys.has(appKey(app))) {
            merged.push(visibleApps[cursor++]);
        } else {
            merged.push(app);
        }
    }
    // Segurança: visíveis não casados por chave entram no fim.
    while (cursor < visibleApps.length) merged.push(visibleApps[cursor++]);

    const ordered = merged.map((a, i) => ({
        name: a.name,
        type: a.type,
        command: a.command,
        category: a.category,
        order: (i + 1) * 10,
        icon: a.icon || "",
    }));

    bridge.saveOrder(ordered);
    reorderMode = false;
    if (reorderBadge) reorderBadge.style.display = "none";
    titleEl.textContent = categories[selectedCategory];
    setStatus("Ordem salva!");
}

// Histórico de WebApps (Fase 5): espelho do bridge.web_history, mais
// recentes no fim. Atualizado pelo sinal historyChanged.
let webHistory = [];

// ---- Overlay de configurações (Fase 4) ----
const settingsOverlayEl = document.getElementById("settings-overlay");
const settingsListEl = document.getElementById("settings-list");
const settingsInputRowEl = document.getElementById("settings-input-row");
const settingsInputEl = document.getElementById("settings-input");

function applySettings(settings) {
    if (!settings || typeof settings !== "object") return;
    const nextFavs = Array.isArray(settings.favorites) ? settings.favorites : [];
    const nextCats = Array.isArray(settings.customCategories) ? settings.customCategories : [];
    const favChanged = nextFavs.length !== favorites.size
        || nextFavs.some((k) => !favorites.has(k));
    const catChanged = JSON.stringify(nextCats) !== JSON.stringify(customCategories);
    favorites = new Set(nextFavs.map(String));
    customCategories = nextCats.map(String).filter(Boolean);
    if (catChanged) {
        const currentName = categories[selectedCategory];
        categories = [...BUILTIN_CATEGORIES, ...customCategories];
        const idx = categories.indexOf(currentName);
        selectedCategory = idx >= 0 ? idx : Math.min(selectedCategory, categories.length - 1);
        if (settingsOpen) buildSettingsList();
        renderCategories();
        applyFilter();
    } else if (favChanged && !settingsOpen) {
        // Só favoritos mudaram (ex.: tecla V): atualiza as estrelas.
        renderCards();
    }
}

function settingsRows() {
    const rows = [{ kind: "favorite", label: "⭐ Favoritar/desfavoritar app selecionado" },
                  { kind: "new-category", label: "✎ Nova categoria…" }];
    customCategories.forEach((name) => rows.push({ kind: "remove-category", name, label: `🗑 Remover categoria "${name}"` }));
    if (webHistory.length) {
        rows.push({ kind: "history-header", label: "🕘 Histórico de WebApps" });
        webHistory.slice().reverse().forEach((entry, revIdx) => {
            const idx = webHistory.length - 1 - revIdx;
            rows.push({ kind: "history", index: idx, label: `↩ ${entry.name}` });
        });
    }
    return rows;
}

function buildSettingsList() {
    const frag = document.createDocumentFragment();
    settingsRows().forEach((row, index) => {
        const item = document.createElement("div");
        item.className = "settings-row" + (index === overlaySelected ? " focused" : "");
        item.textContent = row.label;
        item.addEventListener("click", () => { overlaySelected = index; activateSettingsRow(); });
        frag.appendChild(item);
    });
    settingsListEl.innerHTML = "";
    settingsListEl.appendChild(frag);
}

function openSettings() {
    if (!bridge || settingsOpen) return;
    settingsOpen = true;
    overlaySelected = 0;
    settingsOverlayEl.hidden = false;
    buildSettingsList();
    setStatus("Configurações: ↑ ↓ navega • Confirmar ativa • Voltar fecha");
}

function closeSettings() {
    settingsOpen = false;
    overlayInputMode = false;
    if (settingsInputRowEl) settingsInputRowEl.hidden = true;
    if (settingsInputEl) { settingsInputEl.value = ""; settingsInputEl.blur(); }
    settingsOverlayEl.hidden = true;
}

function activateSettingsRow() {
    const row = settingsRows()[overlaySelected];
    if (!row || !bridge) return;
    if (row.kind === "favorite") {
        const app = visibleApps[selected];
        if (app) bridge.toggleFavorite(app.command, app.type);
        else setStatus("Nenhum app selecionado.");
    } else if (row.kind === "new-category") {
        overlayInputMode = true;
        settingsInputRowEl.hidden = false;
        settingsInputEl.value = "";
        settingsInputEl.focus();
    } else if (row.kind === "remove-category") {
        bridge.removeCategory(row.name);
    } else if (row.kind === "history") {
        closeSettings();
        bridge.reopenHistory(row.index);
    } else if (row.kind === "history-header") {
        setStatus("Use ↑ ↓ para escolher um app do histórico e Confirmar.");
    }
}

function handleSettingsCommand(command) {
    const rows = settingsRows();
    if (overlayInputMode) {
        // Teclado do input cuida de Enter/Escape; joystick só cancela.
        if (command === "back") closeSettings();
        return;
    }
    if (command === "down" || command === "right") {
        overlaySelected = Math.min(overlaySelected + 1, rows.length - 1);
        buildSettingsList();
    } else if (command === "up" || command === "left") {
        overlaySelected = Math.max(overlaySelected - 1, 0);
        buildSettingsList();
    } else if (command === "confirm") {
        activateSettingsRow();
    } else if (command === "back") {
        closeSettings();
    }
}

// Entrada de nova categoria: Enter confirma, Escape cancela.
if (settingsInputEl) {
    settingsInputEl.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
            const name = settingsInputEl.value.trim();
            overlayInputMode = false;
            settingsInputRowEl.hidden = true;
            settingsInputEl.blur();
            if (name && bridge) bridge.addCategory(name);
        } else if (event.key === "Escape") {
            closeSettings();
        }
        event.stopPropagation();
    });
}

function handleCommand(command) {
    if (settingsOpen && !["fullscreen", "reload"].includes(command)) {
        if (command !== "quickmenu") handleSettingsCommand(command);
        return;
    }
    switch (command) {
        case "right": moveCard(1); break;
        case "left": moveCard(-1); break;
        case "down": moveCard(COLS); break;
        case "up": moveCard(-COLS); break;
        case "previous_category":
            if (!reorderMode) setSelectedCategory(selectedCategory - 1);
            break;
        case "next_category":
            if (!reorderMode) setSelectedCategory(selectedCategory + 1);
            break;
        case "confirm":
            if (reorderMode) {
                saveCurrentOrder();
            } else {
                launchApp(selected);
            }
            break;
        case "back":
            if (reorderMode) {
                reorderMode = false;
                if (reorderBadge) reorderBadge.style.display = "none";
                titleEl.textContent = categories[selectedCategory];
                applyFilter(); // descarta mudanças não salvas
                setStatus("Reordenação cancelada");
            } else if (categoryHistory.length) {
                setSelectedCategory(categoryHistory.pop(), true);
            } else {
                setSelectedCategory(0, true);
            }
            break;
        case "reorder":
        case "settings":
            toggleReorderMode();
            break;
        case "quickmenu":
            if (reorderMode) {
                saveCurrentOrder();
            } else {
                openSettings();
            }
            break;
        case "favorite":
            if (!reorderMode) {
                const app = visibleApps[selected];
                if (app && bridge) bridge.toggleFavorite(app.command, app.type);
            }
            break;
        default:
            break;
    }
}

window.streamLiteCommand = handleCommand;

document.addEventListener("keydown", (event) => {
    // Digitando o nome de uma categoria: deixa o input receber as teclas.
    if (overlayInputMode && event.target === settingsInputEl) return;

    const keys = {
        ArrowRight: "right",
        ArrowLeft: "left",
        ArrowUp: "up",
        ArrowDown: "down",
        Enter: "confirm",
        " ": "confirm",
        Escape: "back",
        f: "fullscreen",
        F: "fullscreen",
        r: "reload",
        R: "reload",
        // Reordenar no teclado: tecla S (Select) ou Tab
        s: "reorder",
        S: "reorder",
        Tab: "reorder",
        v: "favorite",
        V: "favorite",
    };

    const command = keys[event.key];
    if (!command) return;

    event.preventDefault();

    if (bridge && ["back", "fullscreen", "reload"].includes(command)) {
        bridge.webCommand(command);
        return;
    }
    handleCommand(command);
});

function connectBridge(transport) {
    const channelTransport = transport || (window.qt && window.qt.webChannelTransport);
    if (!channelTransport) {
        setStatus("Aguardando QWebChannel…");
        return false;
    }

    new QWebChannel(channelTransport, (channel) => {
        bridge = channel.objects.bridge;
        if (!bridge) {
            setStatus("QWebChannel conectado, mas 'bridge' não foi exposto.");
            return;
        }
        bridge.appsChanged.connect((received) => {
            apps = received || [];
            applyFilter();
        });
        bridge.statusChanged.connect(setStatus);
        if (bridge.settingsChanged) {
            bridge.settingsChanged.connect(applySettings);
        }
        if (bridge.historyChanged) {
            bridge.historyChanged.connect((received) => {
                webHistory = Array.isArray(received) ? received : [];
                if (settingsOpen) buildSettingsList();
            });
        }
        bridge.categoryChanged.connect((name) => {
            const index = categories.indexOf(name);
            if (index >= 0) setSelectedCategory(index);
        });
        bridge.ready();
        setStatus("Ponte conectada.");
    });
    return true;
}

window.connectStreamLiteBridge = connectBridge;

renderCategories();
renderCards();
if (!connectBridge()) {
    document.addEventListener("DOMContentLoaded", () => connectBridge(), { once: true });
}
