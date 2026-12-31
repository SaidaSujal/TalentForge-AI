(function () {
    "use strict";

    var state = {
        employees: [],
        assessments: [],
        currentAssessment: null,
        selectSeq: 0,
        pendingAssess: false,
        pendingAction: false,
        deleteTriggerEl: null
    };

    function setActionButtonsDisabled(disabled) {
        [
            "attr-approve-btn",
            "attr-reject-btn",
            "attr-draft-strategy-btn",
            "attr-strat-approve-btn",
            "attr-strat-reject-btn",
            "attr-strat-implement-btn",
            "attr-delete-confirm-btn"
        ].forEach(function (id) {
            var el = byId(id);
            if (el) {
                el.disabled = Boolean(disabled);
            }
        });
    }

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

    function clearBanners() {
        showBanner("attr-error-banner", "", false);
        showBanner("attr-success-banner", "", false);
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

    function employeeLabel(employeeId) {
        for (var i = 0; i < state.employees.length; i += 1) {
            var emp = state.employees[i];
            if (emp.id === employeeId) {
                return emp.first_name + " " + emp.last_name + " (" + emp.role + ")";
            }
        }
        return employeeId;
    }

    function riskBadgeClass(riskLevel) {
        if (riskLevel === "critical") {
            return "bg-rose-100 text-rose-800";
        }
        if (riskLevel === "high") {
            return "bg-orange-100 text-orange-800";
        }
        if (riskLevel === "medium") {
            return "bg-amber-100 text-amber-800";
        }
        return "bg-emerald-100 text-emerald-800";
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

    async function loadEmployees() {
        var sel = byId("attr-employee-id");
        if (!sel) {
            return;
        }
        try {
            var res = await window.TalentForgeAPI.get("/api/v1/employees?limit=100");
            state.employees = (res.data && res.data.items) || [];
            clearChildren(sel);
            var placeholder = document.createElement("option");
            placeholder.value = "";
            placeholder.textContent = "Choose an employee...";
            sel.appendChild(placeholder);
            state.employees.forEach(function (emp) {
                var opt = document.createElement("option");
                opt.value = emp.id;
                opt.textContent = emp.first_name + " " + emp.last_name + " (" + emp.role + ")";
                sel.appendChild(opt);
            });
        } catch (err) {
            showBanner("attr-error-banner", formatError(err), true);
        }
    }

    function renderAssessmentsTable(items, total) {
        var tbody = byId("attr-table-body");
        var countLabel = byId("attr-count-label");
        if (countLabel) {
            countLabel.textContent = "Showing " + items.length + " of " + total + " active assessments";
        }
        if (!tbody) {
            return;
        }
        clearChildren(tbody);
        if (items.length === 0) {
            var emptyRow = document.createElement("tr");
            var emptyCell = document.createElement("td");
            emptyCell.colSpan = 6;
            emptyCell.className = "px-3 py-6 text-center text-xs text-slate-400";
            emptyCell.textContent = "No active attrition assessments found.";
            emptyRow.appendChild(emptyCell);
            tbody.appendChild(emptyRow);
            return;
        }

        items.forEach(function (item) {
            var tr = document.createElement("tr");
            tr.className = "hover:bg-slate-50";

            var tdEmp = document.createElement("td");
            tdEmp.className = "px-3 py-2.5 text-xs font-medium text-slate-900";
            tdEmp.textContent = employeeLabel(item.employee_id);
            tr.appendChild(tdEmp);

            var tdScore = document.createElement("td");
            tdScore.className = "px-3 py-2.5 text-xs text-slate-700 font-semibold";
            tdScore.textContent = String(item.risk_score) + "/100";
            tr.appendChild(tdScore);

            var tdRisk = document.createElement("td");
            tdRisk.className = "px-3 py-2.5 text-xs";
            var riskBadge = document.createElement("span");
            riskBadge.className = "inline-flex items-center px-2 py-0.5 rounded font-medium uppercase " + riskBadgeClass(item.risk_level);
            riskBadge.textContent = item.risk_level;
            tdRisk.appendChild(riskBadge);
            tr.appendChild(tdRisk);

            var tdApp = document.createElement("td");
            tdApp.className = "px-3 py-2.5 text-xs text-slate-600 uppercase";
            tdApp.textContent = item.approval_status;
            tr.appendChild(tdApp);

            var tdStrat = document.createElement("td");
            tdStrat.className = "px-3 py-2.5 text-xs text-slate-600";
            tdStrat.textContent = item.retention_strategy ? item.retention_strategy.status : "none";
            tr.appendChild(tdStrat);

            var tdAct = document.createElement("td");
            tdAct.className = "px-3 py-2.5 text-right";
            var viewBtn = document.createElement("button");
            viewBtn.type = "button";
            viewBtn.className = "rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100";
            viewBtn.textContent = "Inspect";
            viewBtn.addEventListener("click", function () {
                selectAssessment(item.id);
            });
            tdAct.appendChild(viewBtn);
            tr.appendChild(tdAct);

            tbody.appendChild(tr);
        });
    }

    function renderDetail(item) {
        var panel = byId("attr-detail-panel");
        var delBox = byId("attr-delete-confirm");
        if (delBox) {
            delBox.classList.add("hidden");
        }
        if (!panel) {
            return;
        }
        if (!item) {
            panel.classList.add("hidden");
            return;
        }
        state.currentAssessment = item;
        panel.classList.remove("hidden");

        var title = byId("attr-detail-title");
        if (title) {
            title.textContent = employeeLabel(item.employee_id) + " — Advisory Score " + item.risk_score + "/100 (" + item.risk_level.toUpperCase() + ")";
        }
        var meta = byId("attr-detail-meta");
        if (meta) {
            meta.textContent = "Approval: " + item.approval_status + " | Human review required: " + (item.human_review_required ? "Yes" : "Reviewed") + " | Execution mode: " + item.ai_execution_mode;
        }

        var rf = item.risk_factors || {};
        var notice = byId("attr-limitation-notice");
        if (notice) {
            notice.textContent = rf.limitation_notice || "Advisory retention indicator only — human review required.";
        }
        var factorsList = byId("attr-factors-list");
        if (factorsList) {
            clearChildren(factorsList);
            var factors = Array.isArray(rf.factors) ? rf.factors : [];
            factors.forEach(function (f) {
                var li = document.createElement("li");
                li.className = "flex items-center justify-between border-b border-slate-200 pb-1";
                var left = document.createElement("span");
                left.textContent = String(f.detail || f.factor || "");
                var right = document.createElement("span");
                right.className = "font-semibold text-slate-800 ml-2";
                right.textContent = "+" + String(f.contribution || 0);
                li.appendChild(left);
                li.appendChild(right);
                factorsList.appendChild(li);
            });
        }

        var strat = item.retention_strategy;
        var emptyEl = byId("attr-strategy-empty");
        var contentEl = byId("attr-strategy-content");
        var badgeEl = byId("attr-strategy-status-badge");
        if (!strat) {
            if (emptyEl) {
                emptyEl.classList.remove("hidden");
            }
            if (contentEl) {
                contentEl.classList.add("hidden");
            }
            if (badgeEl) {
                badgeEl.textContent = "None";
            }
            return;
        }
        if (emptyEl) {
            emptyEl.classList.add("hidden");
        }
        if (contentEl) {
            contentEl.classList.remove("hidden");
        }
        if (badgeEl) {
            badgeEl.textContent = "v" + (strat.version_number || 1) + " · " + strat.status + " (" + strat.approval_status + ")";
        }
        var recs = strat.recommendations || {};
        renderStringList("attr-strategy-drivers", recs.key_drivers || []);
        renderStringList("attr-strategy-actions", recs.retention_actions || []);
    }

    async function loadAssessments() {
        var risk = byId("attr-filter-risk") ? byId("attr-filter-risk").value : "";
        var approval = byId("attr-filter-approval") ? byId("attr-filter-approval").value : "";
        var qs = new URLSearchParams({ limit: "50" });
        if (risk) {
            qs.set("risk_level", risk);
        }
        if (approval) {
            qs.set("approval_status", approval);
        }
        try {
            var res = await window.TalentForgeAPI.get("/api/v1/attrition/assessments?" + qs.toString());
            var data = res.data || {};
            state.assessments = data.items || [];
            renderAssessmentsTable(state.assessments, data.total || 0);
        } catch (err) {
            showBanner("attr-error-banner", formatError(err), true);
        }
    }

    async function selectAssessment(assessmentId) {
        var reqSeq = (state.selectSeq += 1);
        clearBanners();
        try {
            var res = await window.TalentForgeAPI.get("/api/v1/attrition/assessments/" + encodeURIComponent(String(assessmentId)));
            if (reqSeq !== state.selectSeq) {
                return;
            }
            renderDetail(res.data);
        } catch (err) {
            if (reqSeq === state.selectSeq) {
                showBanner("attr-error-banner", formatError(err), true);
            }
        }
    }

    async function handleAssessSubmit(event) {
        event.preventDefault();
        if (state.pendingAssess) {
            return;
        }
        clearBanners();
        var empId = byId("attr-employee-id").value;
        if (!empId) {
            showBanner("attr-error-banner", "Please select an employee.", true);
            return;
        }
        var satRaw = byId("attr-satisfaction").value;
        var otRaw = byId("attr-overtime").value;
        var notesRaw = byId("attr-notes").value;
        var payload = {
            employee_id: empId,
            manager_satisfaction_score: satRaw !== "" ? Number(satRaw) : null,
            overtime_hours: otRaw !== "" ? Number(otRaw) : null,
            notes: notesRaw.trim() !== "" ? notesRaw.trim() : null,
            generate_strategy: Boolean(byId("attr-generate-strategy").checked),
            force_regenerate: Boolean(byId("attr-force-regenerate").checked)
        };

        var btn = byId("attr-submit-btn");
        state.pendingAssess = true;
        if (btn) {
            btn.disabled = true;
            btn.textContent = "Assessing...";
        }
        try {
            var res = await window.TalentForgeAPI.postJson("/api/v1/attrition/assessments", payload);
            showBanner("attr-success-banner", "Advisory attrition assessment recorded.", true);
            await loadAssessments();
            renderDetail(res.data);
        } catch (err) {
            showBanner("attr-error-banner", formatError(err), true);
        } finally {
            state.pendingAssess = false;
            if (btn) {
                btn.disabled = false;
                btn.textContent = "Run Advisory Assessment";
            }
        }
    }

    async function handleAssessmentApproval(statusValue) {
        if (!state.currentAssessment || state.pendingAction) {
            return;
        }
        clearBanners();
        state.pendingAction = true;
        setActionButtonsDisabled(true);
        try {
            var res = await window.TalentForgeAPI.patchJson(
                "/api/v1/attrition/assessments/" + encodeURIComponent(String(state.currentAssessment.id)) + "/approval",
                { approval_status: statusValue }
            );
            showBanner("attr-success-banner", "Assessment marked " + statusValue + ".", true);
            await loadAssessments();
            renderDetail(res.data);
        } catch (err) {
            showBanner("attr-error-banner", formatError(err), true);
        } finally {
            state.pendingAction = false;
            setActionButtonsDisabled(false);
        }
    }

    async function handleDraftStrategy() {
        if (!state.currentAssessment || state.pendingAction) {
            return;
        }
        clearBanners();
        state.pendingAction = true;
        setActionButtonsDisabled(true);
        var btn = byId("attr-draft-strategy-btn");
        if (btn) {
            btn.disabled = true;
            btn.textContent = "Drafting...";
        }
        try {
            var notesRaw = byId("attr-notes") ? byId("attr-notes").value : "";
            var forceRegen = byId("attr-force-regenerate") ? Boolean(byId("attr-force-regenerate").checked) : false;
            await window.TalentForgeAPI.postJson(
                "/api/v1/attrition/assessments/" + encodeURIComponent(String(state.currentAssessment.id)) + "/retention-strategy",
                {
                    notes: notesRaw.trim() !== "" ? notesRaw.trim() : null,
                    force_regenerate: forceRegen
                }
            );
            showBanner("attr-success-banner", "Retention strategy draft updated.", true);
            await loadAssessments();
            await selectAssessment(state.currentAssessment.id);
        } catch (err) {
            showBanner("attr-error-banner", formatError(err), true);
        } finally {
            state.pendingAction = false;
            setActionButtonsDisabled(false);
            if (btn) {
                btn.disabled = false;
                btn.textContent = "Generate / Refresh Strategy";
            }
        }
    }

    async function handleStrategyUpdate(payload) {
        if (!state.currentAssessment || !state.currentAssessment.retention_strategy || state.pendingAction) {
            return;
        }
        clearBanners();
        state.pendingAction = true;
        setActionButtonsDisabled(true);
        try {
            await window.TalentForgeAPI.patchJson(
                "/api/v1/attrition/strategies/" + encodeURIComponent(String(state.currentAssessment.retention_strategy.id)),
                payload
            );
            showBanner("attr-success-banner", "Retention strategy status updated.", true);
            await loadAssessments();
            await selectAssessment(state.currentAssessment.id);
        } catch (err) {
            showBanner("attr-error-banner", formatError(err), true);
        } finally {
            state.pendingAction = false;
            setActionButtonsDisabled(false);
        }
    }

    async function handleDeleteConfirm() {
        if (!state.currentAssessment || state.pendingAction) {
            return;
        }
        clearBanners();
        state.pendingAction = true;
        setActionButtonsDisabled(true);
        try {
            await window.TalentForgeAPI.del(
                "/api/v1/attrition/assessments/" + encodeURIComponent(String(state.currentAssessment.id))
            );
            showBanner("attr-success-banner", "Assessment soft-deleted.", true);
            renderDetail(null);
            await loadAssessments();
        } catch (err) {
            showBanner("attr-error-banner", formatError(err), true);
        } finally {
            state.pendingAction = false;
            setActionButtonsDisabled(false);
        }
    }

    function openDeleteConfirm() {
        var box = byId("attr-delete-confirm");
        var cancelBtn = byId("attr-delete-cancel-btn");
        if (!box) {
            return;
        }
        state.deleteTriggerEl = document.activeElement;
        box.classList.remove("hidden");
        if (cancelBtn) {
            cancelBtn.focus();
        }
    }

    function closeDeleteConfirm(restoreFocus) {
        var box = byId("attr-delete-confirm");
        var triggerEl = state.deleteTriggerEl;
        state.deleteTriggerEl = null;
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

    function bindEvents() {
        var form = byId("attrition-form");
        if (form) {
            form.addEventListener("submit", handleAssessSubmit);
        }
        var filterBtn = byId("attr-filter-btn");
        if (filterBtn) {
            filterBtn.addEventListener("click", loadAssessments);
        }
        var filterRisk = byId("attr-filter-risk");
        if (filterRisk) {
            filterRisk.addEventListener("change", loadAssessments);
        }
        var filterApproval = byId("attr-filter-approval");
        if (filterApproval) {
            filterApproval.addEventListener("change", loadAssessments);
        }
        var appBtn = byId("attr-approve-btn");
        if (appBtn) {
            appBtn.addEventListener("click", function () {
                handleAssessmentApproval("approved");
            });
        }
        var rejBtn = byId("attr-reject-btn");
        if (rejBtn) {
            rejBtn.addEventListener("click", function () {
                handleAssessmentApproval("rejected");
            });
        }
        var draftBtn = byId("attr-draft-strategy-btn");
        if (draftBtn) {
            draftBtn.addEventListener("click", handleDraftStrategy);
        }
        var stratAppBtn = byId("attr-strat-approve-btn");
        if (stratAppBtn) {
            stratAppBtn.addEventListener("click", function () {
                handleStrategyUpdate({ status: "approved", approval_status: "approved" });
            });
        }
        var stratRejBtn = byId("attr-strat-reject-btn");
        if (stratRejBtn) {
            stratRejBtn.addEventListener("click", function () {
                handleStrategyUpdate({ status: "rejected", approval_status: "rejected" });
            });
        }
        var stratImplBtn = byId("attr-strat-implement-btn");
        if (stratImplBtn) {
            stratImplBtn.addEventListener("click", function () {
                handleStrategyUpdate({ status: "implemented" });
            });
        }
        var delInit = byId("attr-delete-init-btn");
        if (delInit) {
            delInit.addEventListener("click", openDeleteConfirm);
        }
        var delCancel = byId("attr-delete-cancel-btn");
        if (delCancel) {
            delCancel.addEventListener("click", function () {
                closeDeleteConfirm(true);
            });
        }
        var delBox = byId("attr-delete-confirm");
        if (delBox) {
            delBox.addEventListener("keydown", function (event) {
                if (event.key === "Escape") {
                    event.preventDefault();
                    closeDeleteConfirm(true);
                }
            });
        }
        var delConfirm = byId("attr-delete-confirm-btn");
        if (delConfirm) {
            delConfirm.addEventListener("click", handleDeleteConfirm);
        }
    }

    document.addEventListener("DOMContentLoaded", function () {
        bindEvents();
        loadEmployees();
        loadAssessments();
    });
})();
