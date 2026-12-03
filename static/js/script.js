
document.addEventListener("DOMContentLoaded", function () {
    const menuToggle = document.getElementById("menuToggle");
    const mainNav = document.getElementById("mainNav");

    if (menuToggle && mainNav) {
        menuToggle.addEventListener("click", function () {
            mainNav.classList.toggle("open");
        });
    }

    document.querySelectorAll(".flash").forEach(function (message) {
        const closeButton = message.querySelector("button");
        if (closeButton) {
            closeButton.addEventListener("click", function () {
                message.remove();
            });
        }
    });

    document.querySelectorAll("form").forEach(function (form) {
        form.addEventListener("submit", function () {
            const button = form.querySelector('button[type="submit"]');
            if (button && !button.disabled) {
                button.dataset.originalText = button.innerHTML;
                button.disabled = true;
                button.innerHTML = "Please wait...";
            }
        });
    });
});
