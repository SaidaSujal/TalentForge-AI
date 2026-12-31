(function () {
    "use strict";

    var state = {
        employees: [],
        employeesTotal: 0,
        currentEmployeeId: null,
        currentPlan: null,
        pendingEmployee: false,
        pendingGenerate: false,
        pendingTaskMutation: false,
        pendingDelete: false,
        pendingPdf: false,
        confirmDeleteEmployeeId: null,
        deletePlanTriggerEl: null
    };

    function byId(id) {
        return document.getElementById(id);
    }

    function clearChildren(el) {
        if (el) {
            el.replaceChildren();
        }
    }

    function showBanner(targetId, message, isVisible) {
        var el = byId(targetId);
        if (!el) {
            return;
        }
        if (!isVisible || !message) {
            el.textContent = "";
            el.classList.add("hidden");
            return;
        }
        el.textContent = String(message);
        el.classList.remove("hidden");
    }

    function formatError(err) {
        if (!err) {
            return "Unexpected request error.";
        }
        if (err.status === 429) {
            return "Rate limit reached. Please wait a moment and try again.";
        }
        return err.message || "Request failed.";
    }

    function renderStringList(ulId, items) {
        var ul = byId(ulId);
        if (!ul) {
            return;
        }
        clearChildren(ul);
        var list = Array.isArray(items) ? items : [];
        if (list.length === 0) {
            var emptyLi = document.createElement("li");
            emptyLi.className = "text-slate-400";
            emptyLi.textContent = "None listed";
            ul.appendChild(emptyLi);
            return;
        }
        list.forEach(function (item) {
            var li = document.createElement("li");
            li.textContent = String(item);
            ul.appendChild(li);
        });
    }

    function populateEmployeeSelect(employees) {
        var sel = byId("ob-employee-id");
        if (!sel) {
            return;
        }
        var prev = sel.value || state.currentEmployeeId;
        clearChildren(sel);
        var placeholder = document.createElement("option");
        placeholder.value = "";
        placeholder.textContent = "Choose an employee...";
        sel.appendChild(placeholder);

        employees.forEach(function (emp) {
            var opt = document.createElement("option");
            opt.value = emp.id;
            opt.textContent = emp.first_name + " " + emp.last_name + " (" + emp.role + ")";
            sel.appendChild(opt);
        });
        if (prev) {
            sel.value = prev;
        }
    }

    function renderEmployeesTable(items, total) {
        var tbody = byId("employee-table-body");
        var countLabel = byId("emp-count-label");
        if (countLabel) {
            countLabel.textContent = "Showing " + items.length + " of " + total + " active employees";
        }
        if (!tbody) {
            return;
        }
        clearChildren(tbody);
        if (!items || items.length === 0) {
            var tr = document.createElement("tr");
            var td = document.createElement("td");
            td.colSpan = 4;
            td.className = "px-4 py-6 text-center text-xs text-slate-500";
            td.textContent = "No matching employees found.";
            tr.appendChild(td);
            tbody.appendChild(tr);
            return;
        }

        items.forEach(function (emp) {
            var tr = document.createElement("tr");
            tr.className = "hover:bg-slate-50";

            var tdName = document.createElement("td");
            tdName.className = "px-3 py-2.5";
            var nameDiv = document.createElement("div");
            nameDiv.className = "font-medium text-slate-900";
            nameDiv.textContent = emp.first_name + " " + emp.last_name;
            var emailDiv = document.createElement("div");
            emailDiv.className = "text-xs text-slate-500";
            emailDiv.textContent = emp.email;
            tdName.appendChild(nameDiv);
            tdName.appendChild(emailDiv);

            var tdRole = document.createElement("td");
            tdRole.className = "px-3 py-2.5";
            var roleDiv = document.createElement("div");
            roleDiv.className = "text-slate-800";
            roleDiv.textContent = emp.role;
            var deptDiv = document.createElement("div");
            deptDiv.className = "text-xs text-slate-500";
            deptDiv.textContent = emp.department;
            tdRole.appendChild(roleDiv);
            tdRole.appendChild(deptDiv);

            var tdStatus = document.createElement("td");
            tdStatus.className = "px-3 py-2.5";
            var badge = document.createElement("span");
            badge.className = "inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-800";
            badge.textContent = emp.status + (emp.work_mode ? " / " + emp.work_mode : "");
            tdStatus.appendChild(badge);

            var tdActions = document.createElement("td");
            tdActions.className = "px-3 py-2.5 text-right space-x-2 whitespace-nowrap";

            var selectBtn = document.createElement("button");
            selectBtn.type = "button";
            selectBtn.className = "text-xs font-medium text-indigo-600 hover:underline";
            selectBtn.textContent = "Onboarding";
            selectBtn.addEventListener("click", function () {
                selectEmployeeForOnboarding(emp);
            });

            var editBtn = document.createElement("button");
            editBtn.type = "button";
            editBtn.className = "text-xs font-medium text-slate-600 hover:underline";
            editBtn.textContent = "Edit";
            editBtn.addEventListener("click", function () {
                startEditEmployee(emp);
            });

            tdActions.appendChild(selectBtn);
            tdActions.appendChild(editBtn);

            if (state.confirmDeleteEmployeeId === emp.id) {
                var confirmBtn = document.createElement("button");
                confirmBtn.type = "button";
                confirmBtn.className = "text-xs font-semibold text-rose-700 hover:underline";
                confirmBtn.textContent = "Confirm";
                confirmBtn.addEventListener("click", function () {
                    deleteEmployee(emp.id);
                });

                var cancelBtn = document.createElement("button");
                cancelBtn.type = "button";
                cancelBtn.className = "text-xs text-slate-500 hover:underline";
                cancelBtn.textContent = "Cancel";
                cancelBtn.addEventListener("click", function () {
                    state.confirmDeleteEmployeeId = null;
                    renderEmployeesTable(state.employees, state.employeesTotal);
                });
                tdActions.appendChild(confirmBtn);
                tdActions.appendChild(cancelBtn);
            } else {
                var delBtn = document.createElement("button");
                delBtn.type = "button";
                delBtn.className = "text-xs font-medium text-rose-600 hover:underline";
                delBtn.textContent = "Delete";
                delBtn.addEventListener("click", function () {
                    state.confirmDeleteEmployeeId = emp.id;
                    renderEmployeesTable(state.employees, state.employeesTotal);
                });
                tdActions.appendChild(delBtn);
            }

            tr.appendChild(tdName);
            tr.appendChild(tdRole);
            tr.appendChild(tdStatus);
            tr.appendChild(tdActions);
            tbody.appendChild(tr);
        });
    }

    async function loadEmployees() {
        var searchVal = (byId("emp-search") && byId("emp-search").value.trim()) || "";
        var statusVal = (byId("emp-filter-status") && byId("emp-filter-status").value) || "";
        var params = new URLSearchParams({ limit: "100", skip: "0" });
        if (searchVal) {
            params.set("search", searchVal);
        }
        if (statusVal) {
            params.set("status", statusVal);
        }
        try {
            var res = await window.TalentForgeAPI.get("/api/v1/employees?" + params.toString());
            var data = res.data || { items: [], total: 0 };
            state.employees = data.items || [];
            state.employeesTotal = data.total || 0;
            renderEmployeesTable(state.employees, state.employeesTotal);
            populateEmployeeSelect(state.employees);
        } catch (err) {
            showBanner("emp-error-banner", formatError(err), true);
        }
    }

    function startEditEmployee(emp) {
        byId("emp-edit-id").value = emp.id;
        byId("emp-first-name").value = emp.first_name || "";
        byId("emp-last-name").value = emp.last_name || "";
        byId("emp-email").value = emp.email || "";
        byId("emp-department").value = emp.department || "";
        byId("emp-role").value = emp.role || "";
        byId("emp-work-mode").value = emp.work_mode || "hybrid";
        byId("emp-exp-level").value = emp.experience_level || "mid";
        byId("emp-status").value = emp.status || "onboarding";
        byId("emp-hire-date").value = emp.hire_date || "";
        byId("emp-phone").value = emp.phone || "";
        byId("emp-skills").value = Array.isArray(emp.current_skills) ? emp.current_skills.join(", ") : "";
        byId("emp-form-heading").textContent = "Edit Employee";
        byId("emp-reset-btn").classList.remove("hidden");
    }

    function resetEmployeeForm() {
        byId("employee-form").reset();
        byId("emp-edit-id").value = "";
        byId("emp-form-heading").textContent = "Add Employee";
        byId("emp-reset-btn").classList.add("hidden");
    }

    async function handleEmployeeSubmit(event) {
        event.preventDefault();
        if (state.pendingEmployee) {
            return;
        }
        state.pendingEmployee = true;
        var submitBtn = byId("emp-submit-btn");
        if (submitBtn) {
            submitBtn.disabled = true;
        }
        showBanner("emp-error-banner", "", false);
        showBanner("emp-success-banner", "", false);

        var skillsRaw = byId("emp-skills").value || "";
        var skills = skillsRaw
            .split(",")
            .map(function (s) { return s.trim(); })
            .filter(Boolean);

        var payload = {
            first_name: byId("emp-first-name").value.trim(),
            last_name: byId("emp-last-name").value.trim(),
            email: byId("emp-email").value.trim(),
            department: byId("emp-department").value.trim(),
            role: byId("emp-role").value.trim(),
            work_mode: byId("emp-work-mode").value || null,
            experience_level: byId("emp-exp-level").value || null,
            status: byId("emp-status").value || "onboarding",
            hire_date: byId("emp-hire-date").value || null,
            phone: byId("emp-phone").value.trim() || null,
            current_skills: skills
        };

        var editId = byId("emp-edit-id").value;
        var createdEmployee = null;
        try {
            if (editId) {
                await window.TalentForgeAPI.patchJson("/api/v1/employees/" + encodeURIComponent(String(editId)), payload);
                showBanner("emp-success-banner", "Employee updated.", true);
            } else {
                var created = await window.TalentForgeAPI.postJson("/api/v1/employees", payload);
                showBanner("emp-success-banner", "Employee created.", true);
                if (created && created.data) {
                    createdEmployee = created.data;
                }
            }
            resetEmployeeForm();
            await loadEmployees();
            if (createdEmployee) {
                selectEmployeeForOnboarding(createdEmployee);
            }
        } catch (err) {
            showBanner("emp-error-banner", formatError(err), true);
        } finally {
            state.pendingEmployee = false;
            if (submitBtn) {
                submitBtn.disabled = false;
            }
        }
    }

    async function deleteEmployee(employeeId) {
        if (state.pendingDelete) {
            return;
        }
        state.pendingDelete = true;
        showBanner("emp-error-banner", "", false);
        try {
            await window.TalentForgeAPI.del("/api/v1/employees/" + encodeURIComponent(String(employeeId)));
            state.confirmDeleteEmployeeId = null;
            if (state.currentPlan && state.currentPlan.employee_id === employeeId) {
                state.currentPlan = null;
                renderOnboardingPlan(null);
            }
            showBanner("emp-success-banner", "Employee and any active onboarding plan soft-deleted.", true);
            await loadEmployees();
        } catch (err) {
            showBanner("emp-error-banner", formatError(err), true);
        } finally {
            state.pendingDelete = false;
        }
    }

    function selectEmployeeForOnboarding(emp) {
        state.currentEmployeeId = emp.id;
        byId("ob-employee-id").value = emp.id;
        byId("ob-role").value = emp.role || "";
        byId("ob-department").value = emp.department || "";
        byId("ob-start-date").value = emp.hire_date || "";
        byId("ob-work-mode").value = emp.work_mode || "hybrid";
        byId("ob-experience-level").value = emp.experience_level || "mid";
        loadOnboardingPlanForEmployee(emp.id);
    }

    async function loadOnboardingPlanForEmployee(employeeId) {
        if (!employeeId) {
            renderOnboardingPlan(null);
            return;
        }
        showBanner("ob-error-banner", "", false);
        try {
            var res = await window.TalentForgeAPI.get("/api/v1/onboarding?employee_id=" + encodeURIComponent(employeeId));
            var items = (res.data && res.data.items) || [];
            renderOnboardingPlan(items.length > 0 ? items[0] : null);
        } catch (err) {
            showBanner("ob-error-banner", formatError(err), true);
        }
    }

    function renderGoalsCards(planData) {
        var container = byId("ob-goals-container");
        if (!container) {
            return;
        }
        clearChildren(container);
        var groups = [
            { title: "30-Day Goals", items: planData.checklist_30_days || [] },
            { title: "60-Day Goals", items: planData.checklist_60_days || [] },
            { title: "90-Day Goals", items: planData.checklist_90_days || [] },
            { title: "Documents Checklist", items: planData.document_checklist || [] },
            { title: "Tools & Access", items: planData.tools_access_checklist || [] },
            { title: "People & Manager Guidance", items: [].concat(planData.people_to_meet || [], planData.manager_guidance || []) }
        ];

        groups.forEach(function (group) {
            var card = document.createElement("div");
            card.className = "rounded-lg border border-slate-200 p-3 space-y-2";
            var h4 = document.createElement("h4");
            h4.className = "font-semibold text-slate-900";
            h4.textContent = group.title;
            var ul = document.createElement("ul");
            ul.className = "space-y-1 text-slate-700 list-disc list-inside";
            (group.items || []).forEach(function (entry) {
                var li = document.createElement("li");
                li.textContent = String(entry);
                ul.appendChild(li);
            });
            card.appendChild(h4);
            card.appendChild(ul);
            container.appendChild(card);
        });
    }

    function renderTaskList(tasks) {
        var ul = byId("ob-task-list");
        if (!ul) {
            return;
        }
        clearChildren(ul);
        if (!tasks || tasks.length === 0) {
            var emptyLi = document.createElement("li");
            emptyLi.className = "px-4 py-4 text-xs text-slate-500 text-center";
            emptyLi.textContent = "No tasks yet. Add a checklist task above.";
            ul.appendChild(emptyLi);
            return;
        }

        tasks.forEach(function (task) {
            var li = document.createElement("li");
            li.className = "px-3 py-2.5 flex items-center justify-between gap-3";

            var left = document.createElement("div");
            left.className = "flex items-start gap-2.5 min-w-0";

            var checkbox = document.createElement("input");
            checkbox.type = "checkbox";
            checkbox.checked = task.status === "completed";
            checkbox.className = "mt-0.5 rounded border-slate-300 text-indigo-600";
            checkbox.addEventListener("change", function () {
                toggleTaskStatus(task, checkbox);
            });

            var textWrap = document.createElement("div");
            textWrap.className = "min-w-0";
            var titleEl = document.createElement("p");
            titleEl.className = task.status === "completed" ? "text-xs font-medium text-slate-400 line-through" : "text-xs font-medium text-slate-800";
            titleEl.textContent = task.title;
            var metaEl = document.createElement("p");
            metaEl.className = "text-[11px] text-slate-500";
            metaEl.textContent = task.category + " • " + task.status + (task.due_date ? " • Due " + task.due_date : "");
            textWrap.appendChild(titleEl);
            textWrap.appendChild(metaEl);

            left.appendChild(checkbox);
            left.appendChild(textWrap);

            var delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "text-xs text-rose-600 hover:underline flex-shrink-0";
            delBtn.textContent = "Remove";
            delBtn.addEventListener("click", function () {
                deleteTask(task.id, delBtn);
            });

            li.appendChild(left);
            li.appendChild(delBtn);
            ul.appendChild(li);
        });
    }

    function renderOnboardingPlan(plan) {
        state.currentPlan = plan;
        var emptyState = byId("ob-empty-state");
        var card = byId("onboarding-preview-card");
        var confirmBox = byId("ob-delete-confirm-box");
        if (confirmBox) {
            confirmBox.classList.add("hidden");
        }
        if (!plan) {
            if (emptyState) { emptyState.classList.remove("hidden"); }
            if (card) { card.classList.add("hidden"); }
            return;
        }
        if (emptyState) { emptyState.classList.add("hidden"); }
        if (card) { card.classList.remove("hidden"); }

        byId("ob-plan-title").textContent = (plan.employee_name || "Employee") + " — Onboarding Plan";
        byId("ob-status-badge").textContent = plan.status;
        byId("ob-mode-badge").textContent = plan.execution_mode || "AI";
        byId("ob-status-select").value = plan.status;

        var pct = Number(plan.progress_percent || 0);
        byId("ob-progress-label").textContent = pct.toFixed(2) + "%";
        byId("ob-progress-bar").style.width = Math.max(0, Math.min(100, pct)) + "%";

        var data = plan.plan_data_json || {};
        renderStringList("ob-day1-list", data.day_1_schedule || []);
        renderStringList("ob-week1-list", data.week_1_tasks || []);
        renderStringList("ob-month1-list", data.month_1_roadmap || []);
        renderGoalsCards(data);

        byId("ob-welcome-email-text").textContent = plan.welcome_email_text || "";
        byId("ob-team-announcement-text").textContent = plan.team_announcement_text || "";
        renderTaskList(plan.tasks || []);
    }

    async function handleGeneratePlan(event) {
        event.preventDefault();
        if (state.pendingGenerate) {
            return;
        }
        var employeeId = byId("ob-employee-id").value;
        if (!employeeId) {
            showBanner("ob-error-banner", "Please select an employee first.", true);
            return;
        }
        state.pendingGenerate = true;
        var btn = byId("ob-generate-btn");
        if (btn) { btn.disabled = true; }
        showBanner("ob-error-banner", "", false);
        showBanner("ob-success-banner", "", false);

        var payload = {
            employee_id: employeeId,
            role: byId("ob-role").value.trim() || null,
            department: byId("ob-department").value.trim() || null,
            manager: byId("ob-manager").value.trim() || null,
            start_date: byId("ob-start-date").value || null,
            work_mode: byId("ob-work-mode").value || null,
            experience_level: byId("ob-experience-level").value || null,
            replace_existing: Boolean(byId("ob-replace-existing").checked),
            force_regenerate: Boolean(byId("ob-force-regenerate").checked)
        };

        try {
            var res = await window.TalentForgeAPI.postJson("/api/v1/onboarding/generate", payload);
            renderOnboardingPlan(res.data);
            showBanner("ob-success-banner", "Onboarding plan generated.", true);
        } catch (err) {
            showBanner("ob-error-banner", formatError(err), true);
        } finally {
            state.pendingGenerate = false;
            if (btn) { btn.disabled = false; }
        }
    }

    async function handleAddTask(event) {
        event.preventDefault();
        if (!state.currentPlan || state.pendingTaskMutation) {
            return;
        }
        var titleInput = byId("ob-task-title");
        var title = titleInput ? titleInput.value.trim() : "";
        if (!title) {
            showBanner("ob-error-banner", "Task title is required.", true);
            return;
        }
        state.pendingTaskMutation = true;
        var btn = byId("ob-task-add-btn");
        if (btn) { btn.disabled = true; }
        showBanner("ob-error-banner", "", false);

        var payload = {
            title: title,
            category: byId("ob-task-category").value || "task",
            due_date: byId("ob-task-due").value || null
        };
        try {
            var planEnc = encodeURIComponent(String(state.currentPlan.id));
            await window.TalentForgeAPI.postJson("/api/v1/onboarding/" + planEnc + "/tasks", payload);
            byId("ob-task-title").value = "";
            byId("ob-task-due").value = "";
            byId("ob-task-category").value = "task";
            var refreshed = await window.TalentForgeAPI.get("/api/v1/onboarding/" + planEnc);
            renderOnboardingPlan(refreshed.data);
        } catch (err) {
            showBanner("ob-error-banner", formatError(err), true);
        } finally {
            state.pendingTaskMutation = false;
            if (btn) { btn.disabled = false; }
        }
    }

    async function toggleTaskStatus(task, checkboxEl) {
        if (!state.currentPlan || state.pendingTaskMutation) {
            if (checkboxEl) {
                checkboxEl.checked = task.status === "completed";
            }
            return;
        }
        state.pendingTaskMutation = true;
        if (checkboxEl) {
            checkboxEl.disabled = true;
        }
        showBanner("ob-error-banner", "", false);
        var nextStatus = task.status === "completed" ? "pending" : "completed";
        var planEnc = encodeURIComponent(String(state.currentPlan.id));
        try {
            await window.TalentForgeAPI.patchJson(
                "/api/v1/onboarding/" + planEnc + "/tasks/" + encodeURIComponent(String(task.id)),
                { status: nextStatus }
            );
            var refreshed = await window.TalentForgeAPI.get("/api/v1/onboarding/" + planEnc);
            renderOnboardingPlan(refreshed.data);
        } catch (err) {
            showBanner("ob-error-banner", formatError(err), true);
        } finally {
            state.pendingTaskMutation = false;
            if (checkboxEl) {
                checkboxEl.disabled = false;
            }
        }
    }

    async function deleteTask(taskId, btnEl) {
        if (!state.currentPlan || state.pendingTaskMutation) {
            return;
        }
        state.pendingTaskMutation = true;
        if (btnEl) {
            btnEl.disabled = true;
        }
        showBanner("ob-error-banner", "", false);
        try {
            var res = await window.TalentForgeAPI.del(
                "/api/v1/onboarding/" + encodeURIComponent(String(state.currentPlan.id)) + "/tasks/" + encodeURIComponent(String(taskId))
            );
            renderOnboardingPlan(res.data);
        } catch (err) {
            showBanner("ob-error-banner", formatError(err), true);
        } finally {
            state.pendingTaskMutation = false;
            if (btnEl) {
                btnEl.disabled = false;
            }
        }
    }

    async function handleManualStatusChange() {
        if (!state.currentPlan || state.pendingTaskMutation) {
            return;
        }
        var sel = byId("ob-status-select");
        var nextStatus = sel.value;
        state.pendingTaskMutation = true;
        if (sel) {
            sel.disabled = true;
        }
        showBanner("ob-error-banner", "", false);
        try {
            var res = await window.TalentForgeAPI.patchJson(
                "/api/v1/onboarding/" + encodeURIComponent(String(state.currentPlan.id)) + "/status",
                { status: nextStatus }
            );
            renderOnboardingPlan(res.data);
        } catch (err) {
            showBanner("ob-error-banner", formatError(err), true);
            if (sel) {
                sel.value = state.currentPlan.status;
            }
        } finally {
            state.pendingTaskMutation = false;
            if (sel) {
                sel.disabled = false;
            }
        }
    }

    async function handleDeletePlan() {
        if (!state.currentPlan || state.pendingDelete) {
            return;
        }
        state.pendingDelete = true;
        var yesBtn = byId("ob-delete-confirm-yes");
        if (yesBtn) {
            yesBtn.disabled = true;
        }
        showBanner("ob-error-banner", "", false);
        try {
            await window.TalentForgeAPI.del("/api/v1/onboarding/" + encodeURIComponent(String(state.currentPlan.id)));
            renderOnboardingPlan(null);
            showBanner("ob-success-banner", "Onboarding plan soft-deleted.", true);
        } catch (err) {
            showBanner("ob-error-banner", formatError(err), true);
        } finally {
            state.pendingDelete = false;
            if (yesBtn) {
                yesBtn.disabled = false;
            }
        }
    }

    function fallbackCopyDraftText(text) {
        var ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.left = "-9999px";
        document.body.appendChild(ta);
        ta.select();
        var copied = false;
        try {
            copied = Boolean(document.execCommand("copy"));
        } catch (_err) {
            copied = false;
        }
        document.body.removeChild(ta);
        return copied;
    }

    async function copyDraftText(elementId, buttonEl) {
        var el = byId(elementId);
        if (!el) {
            return;
        }
        var text = el.textContent || "";
        var copied = false;
        if (navigator.clipboard && navigator.clipboard.writeText) {
            try {
                await navigator.clipboard.writeText(text);
                copied = true;
            } catch (_err) {
                copied = fallbackCopyDraftText(text);
            }
        } else {
            copied = fallbackCopyDraftText(text);
        }
        if (copied) {
            if (buttonEl) {
                var original = buttonEl.textContent;
                buttonEl.textContent = "Copied!";
                setTimeout(function () {
                    buttonEl.textContent = original;
                }, 1500);
            }
        } else {
            showBanner("ob-error-banner", "Unable to copy to clipboard.", true);
        }
    }

    async function downloadPlanPdf() {
        if (!state.currentPlan || state.pendingPdf) {
            return;
        }
        state.pendingPdf = true;
        var pdfBtn = byId("ob-export-pdf-btn");
        if (pdfBtn) {
            pdfBtn.disabled = true;
        }
        showBanner("ob-error-banner", "", false);
        var url = "/api/v1/onboarding/" + encodeURIComponent(String(state.currentPlan.id)) + "/export-pdf";
        try {
            var res = await fetch(url, { credentials: "same-origin" });
            if (!res.ok) {
                var errMsg = "PDF export failed with status " + res.status;
                try {
                    var errJson = await res.json();
                    errMsg =
                        (errJson && errJson.error && errJson.error.message) ||
                        (errJson && errJson.detail) ||
                        errMsg;
                } catch (_) {}
                throw new Error(errMsg);
            }
            var blob = await res.blob();
            var objectUrl = URL.createObjectURL(blob);
            var link = document.createElement("a");
            link.href = objectUrl;
            link.download = "onboarding-plan-" + state.currentPlan.id + ".pdf";
            document.body.appendChild(link);
            link.click();
            link.remove();
            setTimeout(function () {
                URL.revokeObjectURL(objectUrl);
            }, 1000);
        } catch (err) {
            showBanner("ob-error-banner", formatError(err), true);
        } finally {
            state.pendingPdf = false;
            if (pdfBtn) {
                pdfBtn.disabled = false;
            }
        }
    }

    function openDeletePlanConfirm() {
        var box = byId("ob-delete-confirm-box");
        var noBtn = byId("ob-delete-confirm-no");
        if (!box) {
            return;
        }
        state.deletePlanTriggerEl = document.activeElement;
        box.classList.remove("hidden");
        if (noBtn) {
            noBtn.focus();
        }
    }

    function closeDeletePlanConfirm(restoreFocus) {
        var box = byId("ob-delete-confirm-box");
        var triggerEl = state.deletePlanTriggerEl;
        state.deletePlanTriggerEl = null;
        if (box) {
            box.classList.add("hidden");
        }
        if (
            restoreFocus !== false &&
            triggerEl &&
            typeof triggerEl.focus === "function" &&
            document.contains(triggerEl)
        ) {
            triggerEl.focus();
        }
    }

    function init() {
        var empForm = byId("employee-form");
        if (empForm) { empForm.addEventListener("submit", handleEmployeeSubmit); }
        var empReset = byId("emp-reset-btn");
        if (empReset) { empReset.addEventListener("click", resetEmployeeForm); }
        var empSearchBtn = byId("emp-search-btn");
        if (empSearchBtn) { empSearchBtn.addEventListener("click", loadEmployees); }
        var empFilterStatus = byId("emp-filter-status");
        if (empFilterStatus) { empFilterStatus.addEventListener("change", loadEmployees); }

        var obEmpSelect = byId("ob-employee-id");
        if (obEmpSelect) {
            obEmpSelect.addEventListener("change", function () {
                var selected = state.employees.find(function (e) { return e.id === obEmpSelect.value; });
                if (selected) {
                    selectEmployeeForOnboarding(selected);
                } else {
                    renderOnboardingPlan(null);
                }
            });
        }

        var obForm = byId("onboarding-form");
        if (obForm) { obForm.addEventListener("submit", handleGeneratePlan); }
        var obTaskForm = byId("ob-task-form");
        if (obTaskForm) { obTaskForm.addEventListener("submit", handleAddTask); }
        var obStatusSel = byId("ob-status-select");
        if (obStatusSel) { obStatusSel.addEventListener("change", handleManualStatusChange); }
        var obPdfBtn = byId("ob-export-pdf-btn");
        if (obPdfBtn) { obPdfBtn.addEventListener("click", downloadPlanPdf); }

        var obDelBtn = byId("ob-delete-plan-btn");
        if (obDelBtn) {
            obDelBtn.addEventListener("click", openDeletePlanConfirm);
        }
        var obDelNo = byId("ob-delete-confirm-no");
        if (obDelNo) {
            obDelNo.addEventListener("click", function () {
                closeDeletePlanConfirm(true);
            });
        }
        var obDelBox = byId("ob-delete-confirm-box");
        if (obDelBox) {
            obDelBox.addEventListener("keydown", function (event) {
                if (event.key === "Escape") {
                    event.preventDefault();
                    closeDeletePlanConfirm(true);
                }
            });
        }
        var obDelYes = byId("ob-delete-confirm-yes");
        if (obDelYes) { obDelYes.addEventListener("click", handleDeletePlan); }

        var copyWelcome = byId("ob-copy-welcome-btn");
        if (copyWelcome) {
            copyWelcome.addEventListener("click", function () {
                copyDraftText("ob-welcome-email-text", copyWelcome);
            });
        }
        var copyAnnounce = byId("ob-copy-announce-btn");
        if (copyAnnounce) {
            copyAnnounce.addEventListener("click", function () {
                copyDraftText("ob-team-announcement-text", copyAnnounce);
            });
        }

        loadEmployees();
    }

    document.addEventListener("DOMContentLoaded", init);
})();
