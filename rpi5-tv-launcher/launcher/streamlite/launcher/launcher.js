const cards = [...document.querySelectorAll(".card")];
const categories = [...document.querySelectorAll(".category")];

let selected = 0;
let selectedCategory = 0;

function updateFocus() {
    cards.forEach((card, index) => {
        card.classList.toggle("selected", index === selected);
    });

    categories.forEach((category, index) => {
        category.classList.toggle("focused", index === selectedCategory);
    });
}

function moveCard(direction) {
    if (!cards.length) return;

    selected = (selected + direction + cards.length) % cards.length;
    updateFocus();
}

function moveCategory(direction) {
    if (!categories.length) return;

    selectedCategory =
        (selectedCategory + direction + categories.length) % categories.length;

    updateFocus();
}

function handleCommand(command) {
    switch (command) {
        case "right":
            moveCard(1);
            break;

        case "left":
            moveCard(-1);
            break;

        case "down":
            moveCard(1);
            break;

        case "up":
            moveCategory(-1);
            break;

        case "previous_category":
            moveCategory(-1);
            break;

        case "next_category":
            moveCategory(1);
            break;

        case "confirm":
            if (cards[selected]) cards[selected].click();
            break;

        case "back":
            selectedCategory = 0;
            updateFocus();
            break;

        case "settings":
            console.log("Abrir configurações");
            break;

        case "quickmenu":
            console.log("Abrir menu rápido");
            break;
    }
}

window.streamLiteCommand = handleCommand;

document.addEventListener("keydown", event => {
    const keys = {
        ArrowRight: "right",
        ArrowLeft: "left",
        ArrowUp: "up",
        ArrowDown: "down",
        Enter: "confirm",
        Escape: "back"
    };

    if (keys[event.key]) {
        event.preventDefault();
        handleCommand(keys[event.key]);
    }
});

updateFocus();
