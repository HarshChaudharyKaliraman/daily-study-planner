document.addEventListener("DOMContentLoaded", () => {
    const sidebar = document.getElementById("sidebar");
    const sidebarBackdrop = document.getElementById("sidebar-backdrop");
    const sidebarToggle = document.getElementById("sidebar-toggle");
    const sidebarClose = document.getElementById("sidebar-close");

    const taskModal = document.getElementById("task-modal");
    const taskForm = document.getElementById("task-form");
    const taskModalTitle = document.getElementById("task-modal-title");
    const taskModalSubtitle = document.getElementById("task-modal-subtitle");
    const taskSubmitBtn = document.getElementById("task-submit-btn");

    const titleInput = document.getElementById("task-title-input");
    const descriptionInput = document.getElementById("task-description-input");
    const categoryInput = document.getElementById("task-category-input");
    const priorityInput = document.getElementById("task-priority-input");
    const dueDateInput = document.getElementById("task-due-date-input");
    const statusInput = document.getElementById("task-status-input");

    const titleError = document.getElementById("task-title-error");
    const descriptionError = document.getElementById("task-description-error");
    const dueDateError = document.getElementById("task-due-date-error");
    const charCounter = document.getElementById("description-char-count");

    const detailModal = document.getElementById("detail-modal");
    const detailBadges = document.getElementById("detail-badges");
    const detailTitle = document.getElementById("detail-modal-title");
    const detailDescription = document.getElementById("detail-description");
    const detailDueDate = document.getElementById("detail-due-date");
    const detailCategory = document.getElementById("detail-category");
    const detailCreated = document.getElementById("detail-created");
    const detailUpdated = document.getElementById("detail-updated");
    const detailToggleForm = document.getElementById("detail-toggle-form");
    const detailToggleBtn = document.getElementById("detail-toggle-btn");
    const detailEditBtn = document.getElementById("detail-edit-btn");
    const detailDeleteBtn = document.getElementById("detail-delete-btn");

    const deleteModal = document.getElementById("delete-modal");
    const deleteForm = document.getElementById("delete-form");
    const deleteTaskName = document.getElementById("delete-task-name");

    const filterForm = document.getElementById("filter-form");
    const searchInput = document.getElementById("search-input");
    const cardsView = document.getElementById("tasks-cards-view");
    const tableView = document.getElementById("tasks-table-view");
    const viewCardsBtn = document.getElementById("view-cards-btn");
    const viewTableBtn = document.getElementById("view-table-btn");

    let activeDetailTask = null;

    // Sidebar Mobile Drawer
    function openSidebar() {
        if (!sidebar || !sidebarBackdrop) return;
        sidebar.classList.add("is-open");
        sidebarBackdrop.classList.add("is-open");
        document.body.style.overflow = "hidden";
    }

    function closeSidebar() {
        if (!sidebar || !sidebarBackdrop) return;
        sidebar.classList.remove("is-open");
        sidebarBackdrop.classList.remove("is-open");
        document.body.style.overflow = "";
    }

    if (sidebarToggle) sidebarToggle.addEventListener("click", openSidebar);
    if (sidebarClose) sidebarClose.addEventListener("click", closeSidebar);
    if (sidebarBackdrop) sidebarBackdrop.addEventListener("click", closeSidebar);

    // Modal Utilities
    function openModal(modal) {
        if (!modal) return;
        modal.hidden = false;
        document.body.style.overflow = "hidden";
    }

    function closeModal(modal) {
        if (!modal) return;
        modal.hidden = true;
        if (!document.querySelector(".modal-backdrop:not([hidden])")) {
            document.body.style.overflow = "";
        }
    }

    function closeAllModals() {
        document.querySelectorAll(".modal-backdrop").forEach((m) => {
            m.hidden = true;
        });
        document.body.style.overflow = "";
    }

    document.querySelectorAll("[data-close-modal]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const target = document.getElementById(btn.getAttribute("data-close-modal"));
            closeModal(target);
        });
    });

    document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
        backdrop.addEventListener("click", (event) => {
            if (event.target === backdrop) {
                closeModal(backdrop);
            }
        });
    });

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            closeAllModals();
            closeSidebar();
        }
    });

    // Helper to read embedded task JSON safely
    function getTaskById(taskId) {
        const scriptEl = document.getElementById(`task-json-${taskId}`);
        if (!scriptEl) return null;
        try {
            return JSON.parse(scriptEl.textContent);
        } catch (err) {
            return null;
        }
    }

    // Form Validation & Character Counter
    function updateCharCount() {
        if (!descriptionInput || !charCounter) return;
        const len = descriptionInput.value.length;
        charCounter.textContent = `${len} / 2000`;
    }

    function setFieldError(inputEl, errorEl, message) {
        if (!inputEl || !errorEl) return;
        if (message) {
            inputEl.classList.add("is-invalid");
            errorEl.textContent = message;
            errorEl.hidden = false;
        } else {
            inputEl.classList.remove("is-invalid");
            errorEl.textContent = "";
            errorEl.hidden = true;
        }
    }

    function clearFormErrors() {
        setFieldError(titleInput, titleError, "");
        setFieldError(descriptionInput, descriptionError, "");
        setFieldError(dueDateInput, dueDateError, "");
    }

    function validateTaskForm() {
        let valid = true;
        const title = titleInput.value.trim();
        const description = descriptionInput.value.trim();
        const dueDate = dueDateInput.value.trim();

        if (!title) {
            setFieldError(titleInput, titleError, "Task title is required and cannot be blank.");
            valid = false;
        } else if (title.length > 200) {
            setFieldError(titleInput, titleError, "Task title must be 200 characters or fewer.");
            valid = false;
        } else {
            setFieldError(titleInput, titleError, "");
        }

        if (description.length > 2000) {
            setFieldError(descriptionInput, descriptionError, "Description must be 2000 characters or fewer.");
            valid = false;
        } else {
            setFieldError(descriptionInput, descriptionError, "");
        }

        if (dueDate && !/^\d{4}-\d{2}-\d{2}$/.test(dueDate)) {
            setFieldError(dueDateInput, dueDateError, "Please enter a valid due date.");
            valid = false;
        } else {
            setFieldError(dueDateInput, dueDateError, "");
        }

        return valid;
    }

    if (titleInput) {
        titleInput.addEventListener("input", () => {
            if (titleInput.value.trim()) {
                setFieldError(titleInput, titleError, "");
            }
        });
    }

    if (descriptionInput) {
        descriptionInput.addEventListener("input", () => {
            updateCharCount();
            if (descriptionInput.value.trim().length <= 2000) {
                setFieldError(descriptionInput, descriptionError, "");
            }
        });
    }

    if (dueDateInput) {
        dueDateInput.addEventListener("change", () => {
            setFieldError(dueDateInput, dueDateError, "");
        });
    }

    if (taskForm) {
        taskForm.addEventListener("submit", (event) => {
            if (!validateTaskForm()) {
                event.preventDefault();
                if (titleInput.classList.contains("is-invalid")) {
                    titleInput.focus();
                }
            }
        });
    }

    // Create / Edit Modal Openers
    function openCreateModal() {
        closeSidebar();
        taskForm.action = "/add";
        taskModalTitle.textContent = "Add New Task";
        taskModalSubtitle.textContent = "Fill in the details below to organize your work.";
        taskSubmitBtn.textContent = "Create Task";

        titleInput.value = "";
        descriptionInput.value = "";
        categoryInput.value = "Work";
        priorityInput.value = "Medium";
        dueDateInput.value = "";
        statusInput.value = "Pending";

        clearFormErrors();
        updateCharCount();
        openModal(taskModal);
        setTimeout(() => titleInput.focus(), 50);
    }

    function openEditModal(task) {
        if (!task) return;
        taskForm.action = `/edit/${task.id}`;
        taskModalTitle.textContent = "Edit Task";
        taskModalSubtitle.textContent = "Update task details, priority, category, or deadline.";
        taskSubmitBtn.textContent = "Save Changes";

        titleInput.value = task.task || "";
        descriptionInput.value = task.description || "";
        categoryInput.value = task.category || "Other";
        priorityInput.value = task.priority || "Medium";
        dueDateInput.value = task.due_date || "";
        statusInput.value = task.status || "Pending";

        clearFormErrors();
        updateCharCount();
        openModal(taskModal);
        setTimeout(() => titleInput.focus(), 50);
    }

    function createBadge(text, className) {
        const span = document.createElement("span");
        span.className = `badge ${className}`;
        span.textContent = text;
        return span;
    }

    function openDetailModal(task) {
        if (!task) return;
        activeDetailTask = task;

        detailBadges.innerHTML = "";
        const prioClass = `badge-priority-${(task.priority || "medium").toLowerCase()}`;
        detailBadges.appendChild(createBadge(task.priority || "Medium", prioClass));
        detailBadges.appendChild(createBadge(task.category || "Other", "badge-category"));

        if (task.is_completed) {
            detailBadges.appendChild(createBadge("Completed", "badge-status-completed"));
        } else if (task.is_overdue) {
            const label = task.overdue_days > 0 ? `Overdue (${task.overdue_days}d)` : "Overdue";
            detailBadges.appendChild(createBadge(label, "badge-status-overdue"));
        } else if (task.is_due_today) {
            detailBadges.appendChild(createBadge("Due Today", "badge-status-today"));
        } else {
            detailBadges.appendChild(createBadge("Pending", "badge-status-pending"));
        }

        detailTitle.textContent = task.task || "";
        if (task.description && task.description.trim()) {
            detailDescription.textContent = task.description;
            detailDescription.classList.remove("task-description-empty");
        } else {
            detailDescription.textContent = "No description provided for this task.";
            detailDescription.classList.add("task-description-empty");
        }

        if (task.due_date_display) {
            detailDueDate.textContent = task.is_overdue
                ? `${task.due_date_display} (Overdue)`
                : task.is_due_today
                    ? `${task.due_date_display} (Today)`
                    : task.due_date_display;
            detailDueDate.className = "detail-meta-value" +
                (task.is_overdue ? " text-overdue" : task.is_due_today ? " text-today" : "");
        } else {
            detailDueDate.textContent = "No due date";
            detailDueDate.className = "detail-meta-value";
        }

        detailCategory.textContent = task.category || "Other";
        detailCreated.textContent = task.created_at_display || "—";
        detailUpdated.textContent = task.updated_at_display || "—";

        detailToggleForm.action = `/toggle/${task.id}`;
        detailToggleBtn.textContent = task.is_completed ? "Mark as Pending" : "Mark as Completed";

        openModal(detailModal);
    }

    function openDeleteModal(task) {
        if (!task) return;
        deleteForm.action = `/delete/${task.id}`;
        deleteTaskName.textContent = `"${task.task}"`;
        openModal(deleteModal);
    }

    if (detailEditBtn) {
        detailEditBtn.addEventListener("click", () => {
            const task = activeDetailTask;
            closeModal(detailModal);
            openEditModal(task);
        });
    }

    if (detailDeleteBtn) {
        detailDeleteBtn.addEventListener("click", () => {
            const task = activeDetailTask;
            closeModal(detailModal);
            openDeleteModal(task);
        });
    }

    // Global Action Event Delegation
    document.addEventListener("click", (event) => {
        const trigger = event.target.closest("[data-action]");
        if (!trigger) return;

        const action = trigger.getAttribute("data-action");
        if (action === "open-create") {
            openCreateModal();
            return;
        }

        const taskId = trigger.getAttribute("data-task-id");
        const task = getTaskById(taskId);
        if (!task) return;

        if (action === "view") {
            openDetailModal(task);
        } else if (action === "edit") {
            openEditModal(task);
        } else if (action === "delete") {
            openDeleteModal(task);
        }
    });

    // Auto-submit filter dropdowns and search clear
    if (filterForm) {
        filterForm.querySelectorAll("select").forEach((selectEl) => {
            selectEl.addEventListener("change", () => {
                filterForm.submit();
            });
        });
    }

    if (searchInput && filterForm) {
        let hadInitialSearch = Boolean(searchInput.value.trim());
        searchInput.addEventListener("search", () => {
            if (hadInitialSearch && !searchInput.value.trim()) {
                filterForm.submit();
            }
        });
    }

    // Cards / Table View Toggle with localStorage persistence
    function applyViewMode(mode) {
        if (!cardsView || !tableView || !viewCardsBtn || !viewTableBtn) return;
        const isTable = mode === "table";
        cardsView.hidden = isTable;
        tableView.hidden = !isTable;

        viewCardsBtn.classList.toggle("active", !isTable);
        viewCardsBtn.setAttribute("aria-pressed", String(!isTable));

        viewTableBtn.classList.toggle("active", isTable);
        viewTableBtn.setAttribute("aria-pressed", String(isTable));

        try {
            localStorage.setItem("taskflow_view_mode", isTable ? "table" : "cards");
        } catch (err) {
            // Ignore storage errors in restricted browser contexts
        }
    }

    if (cardsView && tableView) {
        let savedMode = "cards";
        try {
            savedMode = localStorage.getItem("taskflow_view_mode") || "cards";
        } catch (err) {
            savedMode = "cards";
        }
        applyViewMode(savedMode);

        if (viewCardsBtn) {
            viewCardsBtn.addEventListener("click", () => applyViewMode("cards"));
        }
        if (viewTableBtn) {
            viewTableBtn.addEventListener("click", () => applyViewMode("table"));
        }
    }

    // Flash Alerts Dismissal
    document.querySelectorAll(".flash-alert").forEach((alertEl) => {
        const closeBtn = alertEl.querySelector(".flash-close");
        if (closeBtn) {
            closeBtn.addEventListener("click", () => alertEl.remove());
        }
        if (alertEl.classList.contains("flash-success")) {
            setTimeout(() => {
                if (alertEl.parentElement) {
                    alertEl.remove();
                }
            }, 4500);
        }
    });
});
