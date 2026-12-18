const cards = [...document.querySelectorAll(".card")];
let selected = 0;

function updateFocus() {
    cards.forEach((card, index) => {
        card.classList.toggle("selected", index === selected);
    });
}

document.addEventListener("keydown", event => {
    if (event.key === "ArrowRight") {
        selected = (selected + 1) % cards.length;
    }

    if (event.key === "ArrowLeft") {
        selected = (selected - 1 + cards.length) % cards.length;
    }

    updateFocus();
});
