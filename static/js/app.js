document.addEventListener("DOMContentLoaded", () => {
    // Toggle inline edit form
    document.querySelectorAll("[data-edit-toggle]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const id = btn.getAttribute("data-edit-toggle");
            const editRow = document.getElementById(`edit-row-${id}`);
            if (editRow) {
                editRow.hidden = !editRow.hidden;
            }
        });
    });

    document.querySelectorAll("[data-edit-cancel]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const id = btn.getAttribute("data-edit-cancel");
            const editRow = document.getElementById(`edit-row-${id}`);
            if (editRow) {
                editRow.hidden = true;
            }
        });
    });

    // Inline delete confirmation
    document.querySelectorAll("[data-delete-toggle]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const id = btn.getAttribute("data-delete-toggle");
            const actions = document.getElementById(`actions-row-${id}`);
            const confirmBox = document.getElementById(`delete-confirm-${id}`);
            if (actions && confirmBox) {
                actions.hidden = true;
                confirmBox.hidden = false;
            }
        });
    });

    document.querySelectorAll("[data-delete-cancel]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const id = btn.getAttribute("data-delete-cancel");
            const actions = document.getElementById(`actions-row-${id}`);
            const confirmBox = document.getElementById(`delete-confirm-${id}`);
            if (actions && confirmBox) {
                confirmBox.hidden = true;
                actions.hidden = false;
            }
        });
    });

    // Dismiss alerts
    document.querySelectorAll(".alert").forEach((alertEl) => {
        const closeBtn = alertEl.querySelector(".alert-close");
        if (closeBtn) {
            closeBtn.addEventListener("click", () => alertEl.remove());
        }
        if (alertEl.classList.contains("alert-success")) {
            setTimeout(() => {
                if (alertEl.parentElement) alertEl.remove();
            }, 4000);
        }
    });
});
