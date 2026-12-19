/* StreamLite — frontend híbrido.
 * Recebe os apps do Python via QWebChannel e devolve ações (launch/reload).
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

let bridge = null;
let apps = [];
let visibleApps = [];
let selected = 0;
let selectedCategory = 0;
let categoryHistory = [];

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
    titleEl.textContent = CATEGORIES[selectedCategory];
    renderCategories();
    applyFilter();
}

function renderCategories() {
    categoriesEl.innerHTML = "";
    CATEGORIES.forEach((name, index) => {
        const btn = document.createElement("button");
        btn.className = "category";
        if (index === selectedCategory) btn.classList.add("active");
        if (index === selectedCategory) btn.classList.add("focused");
        btn.textContent = name;
        btn.addEventListener("click", () => setSelectedCategory(index));
        categoriesEl.appendChild(btn);
    });
}

function renderCards() {
    cardsEl.innerHTML = "";

    if (!visibleApps.length) {
        const empty = document.createElement("div");
        empty.className = "empty";
        empty.textContent = "Nenhum app encontrado nesta categoria.";
        cardsEl.appendChild(empty);
        return;
    }

    visibleApps.forEach((app, index) => {
        const card = document.createElement("div");
        card.className = "card";
        card.dataset.index = String(index);
        card.dataset.type = app.type;
        card.tabIndex = 0;

        if (app.icon) {
            const image = document.createElement("img");
            image.className = "card-image";
            image.src = app.icon;
            image.alt = "";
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
        card.addEventListener("click", () => launchApp(index));
        cardsEl.appendChild(card);
    });

    updateFocus();
}

function applyFilter() {
    const category = CATEGORIES[selectedCategory];
    visibleApps = apps.filter((app) => matchesCategory(app, category));
    selected = 0;
    renderCards();
}

function updateFocus() {
    const cards = [...cardsEl.querySelectorAll(".card")];
    cards.forEach((card, index) => {
        card.classList.toggle("selected", index === selected);
    });

    const categories = [...categoriesEl.querySelectorAll(".category")];
    categories.forEach((cat, index) => {
        cat.classList.toggle("focused", index === selectedCategory);
    });

    if (cards[selected]) {
        cards[selected].scrollIntoView({ block: "nearest", inline: "nearest" });
    }
}

function moveCard(delta) {
    if (!visibleApps.length) return;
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
    selected = index;
    updateFocus();
    const app = visibleApps[index];
    if (!app) return;
    bridge.launchCommand(app.command, app.type, app.name);
}

function handleCommand(command) {
    switch (command) {
        case "right": moveCard(1); break;
        case "left": moveCard(-1); break;
        case "down": moveCard(COLS); break;
        case "up": moveCard(-COLS); break;
        case "previous_category": setSelectedCategory(selectedCategory - 1); break;
        case "next_category": setSelectedCategory(selectedCategory + 1); break;
        case "confirm": launchApp(selected); break;
        case "back":
            if (categoryHistory.length) {
                setSelectedCategory(categoryHistory.pop(), true);
            } else {
                setSelectedCategory(0, true);
            }
            break;
        case "settings": setStatus("Configurações (em breve)"); break;
        case "quickmenu": setStatus("Menu rápido (em breve)"); break;
        default: break;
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
    };

    const command = keys[event.key];
    if (!command) return;

    event.preventDefault();

    // Teclado: comandos de sistema passam pelo Python, para compartilhar
    // exatamente o mesmo tratamento do gamepad (back fecha o app, etc.).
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
