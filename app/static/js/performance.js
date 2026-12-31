(function () {
    "use strict";

    var state = {
        employees: [],
        reviews: [],
        currentReview: null,
        selectSeq: 0,
        pendingGenerate: false,
        pendingAction: false,
        deleteTriggerEl: null
    };

    function setActionButtonsDisabled(disabled) {
        ["perf-approve-btn", "perf-reject-btn", "perf-revise-btn", "perf-delete-confirm-yes"].forEach(function (id) {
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

    async function loadEmployees() {
        var sel = byId("perf-employee-id");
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
            showBanner("perf-error-banner", formatError(err), true);
        }
    }

    function renderReviewsTable(items, total) {
        var tbody = byId("perf-table-body");
        var countLabel = byId("perf-count-label");
        if (countLabel) {
            countLabel.textContent = "Showing " + items.length + " of " + total + " active reviews";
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
            td.textContent = "No matching performance reviews found.";
            tr.appendChild(td);
            tbody.appendChild(tr);
            return;
        }

        items.forEach(function (rev) {
            var tr = document.createElement("tr");
            tr.className = "hover:bg-slate-50";

            var tdEmp = document.createElement("td");
            tdEmp.className = "px-3 py-2.5";
            var empEl = document.createElement("div");
            empEl.className = "font-medium text-slate-900";
            empEl.textContent = rev.employee_name || rev.employee_id;
            var perEl = document.createElement("div");
            perEl.className = "text-xs text-slate-500";
            perEl.textContent = rev.review_period;
            tdEmp.appendChild(empEl);
            tdEmp.appendChild(perEl);

            var tdKpi = document.createElement("td");
            tdKpi.className = "px-3 py-2.5 text-xs text-slate-700";
            tdKpi.textContent = rev.goal_completion_ratio + "% (" + rev.goals_achieved + "/" + rev.total_goals + ") • v" + rev.version_number;

            var tdStatus = document.createElement("td");
            tdStatus.className = "px-3 py-2.5 text-xs text-slate-700";
            tdStatus.textContent = rev.status + " / " + rev.approval_status;

            var tdAct = document.createElement("td");
            tdAct.className = "px-3 py-2.5 text-right";
            var viewBtn = document.createElement("button");
            viewBtn.type = "button";
            viewBtn.className = "text-xs font-medium text-indigo-600 hover:underline";
            viewBtn.textContent = "Inspect";
            viewBtn.addEventListener("click", function () {
                selectReview(rev.id);
            });
            tdAct.appendChild(viewBtn);

            tr.appendChild(tdEmp);
            tr.appendChild(tdKpi);
            tr.appendChild(tdStatus);
            tr.appendChild(tdAct);
            tbody.appendChild(tr);
        });
    }

    async function loadReviews() {
        var periodVal = (byId("perf-search-period") && byId("perf-search-period").value.trim()) || "";
        var statusVal = (byId("perf-filter-status") && byId("perf-filter-status").value) || "";
        var params = new URLSearchParams({ limit: "20", skip: "0" });
        if (periodVal) {
            params.set("review_period", periodVal);
        }
        if (statusVal) {
            params.set("status", statusVal);
        }
        try {
            var res = await window.TalentForgeAPI.get("/api/v1/performance?" + params.toString());
            var data = res.data || { items: [], total: 0 };
            state.reviews = data.items || [];
            renderReviewsTable(state.reviews, data.total || 0);
        } catch (err) {
            showBanner("perf-error-banner", formatError(err), true);
        }
    }

    function renderVersionHistory(versions) {
        var ul = byId("perf-versions-list");
        if (!ul) {
            return;
        }
        clearChildren(ul);
        (versions || []).forEach(function (v) {
            var li = document.createElement("li");
            li.className = "px-3 py-2 flex items-center justify-between gap-2";
            var left = document.createElement("span");
            left.textContent = "v" + v.version_number + " • " + v.status + " (" + v.approval_status + ") • Goals: " + v.goals_achieved + "/" + v.total_goals;
            var btn = document.createElement("button");
            btn.type = "button";
            btn.className = "text-indigo-600 hover:underline font-medium";
            btn.textContent = "Open";
            btn.addEventListener("click", function () {
                selectReview(v.id);
            });
            li.appendChild(left);
            li.appendChild(btn);
            ul.appendChild(li);
        });
    }

    function renderReviewDetail(rev, versions) {
        state.currentReview = rev;
        var emptyState = byId("perf-empty-state");
        var card = byId("perf-detail-card");
        var confirmBox = byId("perf-delete-confirm-box");
        if (confirmBox) {
            confirmBox.classList.add("hidden");
        }
        if (!rev) {
            if (emptyState) { emptyState.classList.remove("hidden"); }
            if (card) { card.classList.add("hidden"); }
            return;
        }
        if (emptyState) { emptyState.classList.add("hidden"); }
        if (card) { card.classList.remove("hidden"); }

        byId("perf-detail-title").textContent = (rev.employee_name || "Employee") + " — " + rev.review_period;
        byId("perf-detail-version").textContent = "v" + rev.version_number + " (" + rev.status + ")";
        byId("perf-detail-approval").textContent = rev.approval_status;
        byId("perf-detail-mode").textContent = rev.execution_mode || "AI";
        byId("perf-kpi-ratio").textContent = Number(rev.goal_completion_ratio || 0).toFixed(2) + "%";
        byId("perf-kpi-attendance").textContent = rev.attendance_tier || "Not Recorded";
        byId("perf-kpi-rating").textContent = rev.rating_suggestion || "-";
        byId("perf-detail-summary").textContent = rev.review_summary || "";
        byId("perf-detail-bias").textContent = rev.bias_check_notes || "";

        renderStringList("perf-achievements-list", rev.key_achievements || []);
        renderStringList("perf-dev-list", [].concat(rev.development_areas || [], rev.smart_goals || []));
        renderVersionHistory(versions || [rev]);
    }

    async function selectReview(reviewId) {
        var reqSeq = (state.selectSeq += 1);
        var encId = encodeURIComponent(String(reviewId));
        showBanner("perf-error-banner", "", false);
        try {
            var revRes = await window.TalentForgeAPI.get("/api/v1/performance/" + encId);
            var verRes = await window.TalentForgeAPI.get("/api/v1/performance/" + encId + "/versions");
            if (reqSeq !== state.selectSeq) {
                return;
            }
            renderReviewDetail(revRes.data, verRes.data || []);
        } catch (err) {
            if (reqSeq === state.selectSeq) {
                showBanner("perf-error-banner", formatError(err), true);
            }
        }
    }

    async function handleGenerate(event) {
        event.preventDefault();
        if (state.pendingGenerate) {
            return;
        }
        var empId = byId("perf-employee-id").value;
        if (!empId) {
            showBanner("perf-error-banner", "Please select an employee first.", true);
            return;
        }
        var goalsAchieved = Number(byId("perf-goals-achieved").value);
        var totalGoals = Number(byId("perf-total-goals").value);
        if (goalsAchieved > totalGoals) {
            showBanner("perf-error-banner", "Goals achieved cannot exceed total goals.", true);
            return;
        }
        state.pendingGenerate = true;
        var btn = byId("perf-generate-btn");
        if (btn) { btn.disabled = true; }
        showBanner("perf-error-banner", "", false);
        showBanner("perf-success-banner", "", false);

        var attendanceRaw = byId("perf-attendance").value.trim();
        var payload = {
            employee_id: empId,
            review_period: byId("perf-period").value.trim(),
            goals_achieved: goalsAchieved,
            total_goals: totalGoals,
            attendance_percent: attendanceRaw === "" ? null : Number(attendanceRaw),
            manager_observations: byId("perf-observations").value.trim() || null,
            peer_feedback: byId("perf-peer-feedback").value.trim() || null,
            promotion_readiness: Boolean(byId("perf-promotion-readiness").checked),
            force_regenerate: Boolean(byId("perf-force-regenerate").checked)
        };

        try {
            var res = await window.TalentForgeAPI.postJson("/api/v1/performance/generate", payload);
            showBanner("perf-success-banner", "Advisory performance review generated.", true);
            await loadReviews();
            if (res && res.data) {
                await selectReview(res.data.id);
            }
        } catch (err) {
            showBanner("perf-error-banner", formatError(err), true);
        } finally {
            state.pendingGenerate = false;
            if (btn) { btn.disabled = false; }
        }
    }

    async function handleCreateRevision() {
        if (!state.currentReview || state.pendingAction) {
            return;
        }
        state.pendingAction = true;
        setActionButtonsDisabled(true);
        showBanner("perf-error-banner", "", false);
        try {
            var res = await window.TalentForgeAPI.postJson(
                "/api/v1/performance/" + encodeURIComponent(String(state.currentReview.id)) + "/revisions",
                { archive_previous: true }
            );
            showBanner("perf-success-banner", "New revision created.", true);
            await loadReviews();
            if (res && res.data) {
                await selectReview(res.data.id);
            }
        } catch (err) {
            showBanner("perf-error-banner", formatError(err), true);
        } finally {
            state.pendingAction = false;
            setActionButtonsDisabled(false);
        }
    }

    async function handleApproval(decision, signOff) {
        if (!state.currentReview || state.pendingAction) {
            return;
        }
        state.pendingAction = true;
        setActionButtonsDisabled(true);
        showBanner("perf-error-banner", "", false);
        try {
            var encId = encodeURIComponent(String(state.currentReview.id));
            await window.TalentForgeAPI.patchJson(
                "/api/v1/performance/" + encId + "/approval",
                { approval_status: decision, sign_off: signOff }
            );
            showBanner("perf-success-banner", "Review approval status updated.", true);
            await loadReviews();
            await selectReview(state.currentReview.id);
        } catch (err) {
            showBanner("perf-error-banner", formatError(err), true);
        } finally {
            state.pendingAction = false;
            setActionButtonsDisabled(false);
        }
    }

    async function handleDelete() {
        if (!state.currentReview || state.pendingAction) {
            return;
        }
        state.pendingAction = true;
        setActionButtonsDisabled(true);
        showBanner("perf-error-banner", "", false);
        try {
            await window.TalentForgeAPI.del("/api/v1/performance/" + encodeURIComponent(String(state.currentReview.id)));
            renderReviewDetail(null, []);
            showBanner("perf-success-banner", "Performance review soft-deleted.", true);
            await loadReviews();
        } catch (err) {
            showBanner("perf-error-banner", formatError(err), true);
        } finally {
            state.pendingAction = false;
            setActionButtonsDisabled(false);
        }
    }

    function openDeleteConfirm() {
        var box = byId("perf-delete-confirm-box");
        var noBtn = byId("perf-delete-confirm-no");
        if (!box) {
            return;
        }
        state.deleteTriggerEl = document.activeElement;
        box.classList.remove("hidden");
        if (noBtn) {
            noBtn.focus();
        }
    }

    function closeDeleteConfirm(restoreFocus) {
        var box = byId("perf-delete-confirm-box");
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

    function init() {
        var form = byId("performance-form");
        if (form) { form.addEventListener("submit", handleGenerate); }
        var filterBtn = byId("perf-filter-btn");
        if (filterBtn) { filterBtn.addEventListener("click", loadReviews); }
        var filterStatus = byId("perf-filter-status");
        if (filterStatus) { filterStatus.addEventListener("change", loadReviews); }
        var searchPeriod = byId("perf-search-period");
        if (searchPeriod) {
            searchPeriod.addEventListener("search", loadReviews);
            searchPeriod.addEventListener("keydown", function (event) {
                if (event.key === "Enter") {
                    event.preventDefault();
                    loadReviews();
                }
            });
        }

        var approveBtn = byId("perf-approve-btn");
        if (approveBtn) {
            approveBtn.addEventListener("click", function () {
                handleApproval("approved", true);
            });
        }
        var rejectBtn = byId("perf-reject-btn");
        if (rejectBtn) {
            rejectBtn.addEventListener("click", function () {
                handleApproval("rejected", false);
            });
        }
        var reviseBtn = byId("perf-revise-btn");
        if (reviseBtn) { reviseBtn.addEventListener("click", handleCreateRevision); }

        var delBtn = byId("perf-delete-btn");
        if (delBtn) {
            delBtn.addEventListener("click", openDeleteConfirm);
        }
        var delNo = byId("perf-delete-confirm-no");
        if (delNo) {
            delNo.addEventListener("click", function () {
                closeDeleteConfirm(true);
            });
        }
        var delBox = byId("perf-delete-confirm-box");
        if (delBox) {
            delBox.addEventListener("keydown", function (event) {
                if (event.key === "Escape") {
                    event.preventDefault();
                    closeDeleteConfirm(true);
                }
            });
        }
        var delYes = byId("perf-delete-confirm-yes");
        if (delYes) { delYes.addEventListener("click", handleDelete); }

        loadEmployees();
        loadReviews();
    }

    document.addEventListener("DOMContentLoaded", init);
})();
