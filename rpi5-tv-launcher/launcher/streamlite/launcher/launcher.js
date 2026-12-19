/* StreamLite frontend — otimizado + reordenação de cards + ícones locais.
 *
 * Performance:
 * - DocumentFragment na renderização
 * - Menos reflows (updateFocus só mexe nas classes necessárias)
 * - CSS containment / will-change já no style.css
 */

const COLS = 3;
const CATEGORIES = [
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

let bridge = null;
let apps = [];
let visibleApps = [];
let selected = 0;
let selectedCategory = 0;
let categoryHistory = [];
let reorderMode = false;

function normalizeCategory(name) {
    return String(name || "Outros").trim();
}

function matchesCategory(app, category) {
    if (category === "Todos") return true;
    if (category === "Web App") return app.type === "web";
    if (category === "Android") return app.type === "waydroid";
    if (category === "Flatpak") return app.type === "flatpak";
    return normalizeCategory(app.category) === category;
}

function setSelectedCategory(index, fromHistory = false) {
    index = (index + CATEGORIES.length) % CATEGORIES.length;
    if (!fromHistory && index !== selectedCategory) {
        categoryHistory.push(selectedCategory);
    }
    selectedCategory = index;
    titleEl.textContent = CATEGORIES[selectedCategory] + (reorderMode ? "  •  MODO REORDENAR" : "");
    renderCategories();
    applyFilter();
}

function renderCategories() {
    const frag = document.createDocumentFragment();
    CATEGORIES.forEach((name, index) => {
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
    const category = CATEGORIES[selectedCategory];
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

    if (reorderMode) {
        // Troca de posição com o vizinho
        const from = selected;
        const to = (selected + delta + visibleApps.length) % visibleApps.length;
        if (from === to) return;

        const tmp = visibleApps[from];
        visibleApps[from] = visibleApps[to];
        visibleApps[to] = tmp;
        selected = to;
        renderCards();
        return;
    }

    selected = (selected + delta + visibleApps.length) % visibleApps.length;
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
    titleEl.textContent = CATEGORIES[selectedCategory] + (reorderMode ? "  •  MODO REORDENAR" : "");
    renderCards();
    setStatus(reorderMode
        ? "MODO REORDENAR: ← → move o card  •  Start/Select salva e sai"
        : "Ordem salva / modo normal");
}

function saveCurrentOrder() {
    if (!bridge || !reorderMode) return;

    // Envia a ordem atual da categoria "Todos" ou a lista filtrada?
    // Melhor: reconstrói a lista completa priorizando a ordem visível
    // e mantém o restante.
    const ordered = visibleApps.map((a, i) => ({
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
    titleEl.textContent = CATEGORIES[selectedCategory];
    setStatus("Ordem salva!");
}

function handleCommand(command) {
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
                titleEl.textContent = CATEGORIES[selectedCategory];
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
                setStatus("Menu rápido (em breve)");
            }
            break;
        default:
            break;
    }
}

window.streamLiteCommand = handleCommand;

document.addEventListener("keydown", (event) => {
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
        bridge.categoryChanged.connect((name) => {
            const index = CATEGORIES.indexOf(name);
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
