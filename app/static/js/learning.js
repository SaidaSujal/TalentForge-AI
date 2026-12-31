(function () {
    "use strict";

    var state = {
        employees: [],
        plans: [],
        records: [],
        selectedPlanId: null,
        pendingCreatePlan: false,
        pendingCreateRecord: false,
        pendingAction: false,
        pendingRecordIds: {}
    };

    function byId(id) {
        return document.getElementById(id);
    }

    function clearChildren(el) {
        if (el) {
            el.replaceChildren();
        }
    }

    function showBanner(id, message, visible) {
        var el = byId(id);
        if (!el) {
            return;
        }
        if (!visible || !message) {
            el.textContent = "";
            el.classList.add("hidden");
            return;
        }
        el.textContent = String(message);
        el.classList.remove("hidden");
    }

    function clearBanners() {
        showBanner("learn-error-banner", "", false);
        showBanner("learn-success-banner", "", false);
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

    function isSafeHttpUrl(url) {
        if (!url) {
            return false;
        }
        try {
            var parsed = new URL(String(url));
            return parsed.protocol === "http:" || parsed.protocol === "https:";
        } catch (e) {
            return false;
        }
    }

    function renderStringList(ulId, items, emptyText) {
        var ul = byId(ulId);
        if (!ul) {
            return;
        }
        clearChildren(ul);
        var list = Array.isArray(items) ? items : [];
        if (list.length === 0) {
            var emptyLi = document.createElement("li");
            emptyLi.className = "text-slate-400";
            emptyLi.textContent = emptyText || "None";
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
        var planSel = byId("learn-employee-id");
        var recSel = byId("rec-employee-id");
        try {
            var res = await window.TalentForgeAPI.get("/api/v1/employees?limit=100");
            var items = (res && res.data && res.data.items) ? res.data.items : [];
            state.employees = items;
            [planSel, recSel].forEach(function (sel) {
                if (!sel) {
                    return;
                }
                clearChildren(sel);
                var defaultOpt = document.createElement("option");
                defaultOpt.value = "";
                defaultOpt.textContent = sel.id === "rec-employee-id" ? "Employee *" : "Choose an employee...";
                sel.appendChild(defaultOpt);
                items.forEach(function (emp) {
                    var opt = document.createElement("option");
                    opt.value = emp.id;
                    opt.textContent = emp.first_name + " " + emp.last_name + " (" + emp.role + ")";
                    sel.appendChild(opt);
                });
            });
        } catch (err) {
            showBanner("learn-error-banner", "Failed to load employees: " + formatError(err), true);
        }
    }

    function selectPlan(plan) {
        state.selectedPlanId = plan ? plan.id : null;
        var detailBody = byId("learn-detail-body");
        var actions = byId("learn-approval-actions");
        var subtitle = byId("learn-detail-subtitle");
        if (!plan) {
            if (detailBody) detailBody.classList.add("hidden");
            if (actions) actions.classList.add("hidden");
            if (subtitle) subtitle.textContent = "Select a learning plan to inspect gaps and approve.";
            return;
        }
        if (detailBody) detailBody.classList.remove("hidden");
        if (actions) actions.classList.remove("hidden");
        if (subtitle) {
            subtitle.textContent = (plan.employee_name || plan.employee_id) + " -> " + plan.target_role + " (v" + plan.version_number + ")";
        }
        var readinessEl = byId("detail-readiness");
        var statusEl = byId("detail-assessment-status");
        if (readinessEl) {
            readinessEl.textContent = plan.readiness_assessable ? (plan.readiness_score + "%") : "Not Assessable";
        }
        if (statusEl) {
            statusEl.textContent = plan.assessment_status;
        }
        var analysis = plan.skill_gap_analysis || {};
        var path = plan.learning_path_json || {};
        renderStringList("detail-missing-skills", analysis.missing_skills || [], "No missing skills");
        renderStringList("detail-courses", path.suggested_courses || [], "No courses listed");
    }

    function renderPlans() {
        var tbody = byId("learn-plans-tbody");
        var countLabel = byId("learn-plans-count");
        if (!tbody) {
            return;
        }
        clearChildren(tbody);
        if (countLabel) {
            countLabel.textContent = state.plans.length + " learning plan(s) shown";
        }
        if (state.plans.length === 0) {
            var emptyRow = document.createElement("tr");
            var emptyTd = document.createElement("td");
            emptyTd.colSpan = 6;
            emptyTd.className = "px-3 py-6 text-center text-slate-400";
            emptyTd.textContent = "No learning plans found.";
            emptyRow.appendChild(emptyTd);
            tbody.appendChild(emptyRow);
            return;
        }
        state.plans.forEach(function (plan) {
            var tr = document.createElement("tr");
            tr.className = "hover:bg-slate-50";

            var tdEmp = document.createElement("td");
            tdEmp.className = "px-3 py-2 font-medium text-slate-900";
            tdEmp.textContent = plan.employee_name || plan.employee_id;

            var tdRole = document.createElement("td");
            tdRole.className = "px-3 py-2 text-slate-700";
            tdRole.textContent = plan.target_role;

            var tdReady = document.createElement("td");
            tdReady.className = "px-3 py-2 text-slate-700";
            tdReady.textContent = plan.readiness_assessable ? (plan.readiness_score + "%") : "N/A";

            var tdStatus = document.createElement("td");
            tdStatus.className = "px-3 py-2 text-xs font-medium text-slate-700";
            tdStatus.textContent = plan.approval_status;

            var tdVer = document.createElement("td");
            tdVer.className = "px-3 py-2 text-slate-600";
            tdVer.textContent = "v" + plan.version_number;

            var tdAct = document.createElement("td");
            tdAct.className = "px-3 py-2 text-right space-x-2";
            var viewBtn = document.createElement("button");
            viewBtn.type = "button";
            viewBtn.className = "text-xs font-medium text-indigo-600 hover:text-indigo-800";
            viewBtn.textContent = "Inspect";
            viewBtn.addEventListener("click", function () {
                selectPlan(plan);
            });
            tdAct.appendChild(viewBtn);

            tr.appendChild(tdEmp);
            tr.appendChild(tdRole);
            tr.appendChild(tdReady);
            tr.appendChild(tdStatus);
            tr.appendChild(tdVer);
            tr.appendChild(tdAct);
            tbody.appendChild(tr);
        });
    }

    function renderRecords() {
        var tbody = byId("learn-records-tbody");
        var countLabel = byId("learn-records-count");
        if (!tbody) {
            return;
        }
        clearChildren(tbody);
        if (countLabel) {
            countLabel.textContent = state.records.length + " training record(s) shown";
        }
        if (state.records.length === 0) {
            var emptyRow = document.createElement("tr");
            var emptyTd = document.createElement("td");
            emptyTd.colSpan = 5;
            emptyTd.className = "px-2.5 py-5 text-center text-slate-400";
            emptyTd.textContent = "No training records found.";
            emptyRow.appendChild(emptyTd);
            tbody.appendChild(emptyRow);
            return;
        }
        state.records.forEach(function (rec) {
            var tr = document.createElement("tr");
            tr.className = "hover:bg-slate-50";

            var tdCourse = document.createElement("td");
            tdCourse.className = "px-2.5 py-2 font-medium text-slate-900";
            tdCourse.textContent = rec.course_name;
            if (isSafeHttpUrl(rec.certificate_url)) {
                var sep = document.createTextNode(" ");
                var link = document.createElement("a");
                link.href = rec.certificate_url;
                link.target = "_blank";
                link.rel = "noopener noreferrer";
                link.className = "text-indigo-600 underline";
                link.textContent = "[Cert]";
                tdCourse.appendChild(sep);
                tdCourse.appendChild(link);
            }

            var tdSkill = document.createElement("td");
            tdSkill.className = "px-2.5 py-2 text-slate-700";
            tdSkill.textContent = rec.skill_targeted;

            var tdProg = document.createElement("td");
            tdProg.className = "px-2.5 py-2 text-slate-700";
            tdProg.textContent = rec.progress_percent + "%";

            var tdStatus = document.createElement("td");
            tdStatus.className = "px-2.5 py-2 text-slate-700";
            tdStatus.textContent = rec.status;

            var tdAct = document.createElement("td");
            tdAct.className = "px-2.5 py-2 text-right";
            if (rec.status !== "completed" && rec.status !== "expired") {
                var doneBtn = document.createElement("button");
                doneBtn.type = "button";
                doneBtn.className = "text-xs font-medium text-emerald-600 hover:text-emerald-800";
                doneBtn.textContent = "Complete";
                doneBtn.addEventListener("click", function () {
                    completeRecord(rec.id, doneBtn);
                });
                tdAct.appendChild(doneBtn);
            }

            tr.appendChild(tdCourse);
            tr.appendChild(tdSkill);
            tr.appendChild(tdProg);
            tr.appendChild(tdStatus);
            tr.appendChild(tdAct);
            tbody.appendChild(tr);
        });
    }

    async function loadPlans() {
        var filterApproval = byId("learn-filter-approval");
        var qs = "?limit=50";
        if (filterApproval && filterApproval.value) {
            qs += "&approval_status=" + encodeURIComponent(filterApproval.value);
        }
        try {
            var res = await window.TalentForgeAPI.get("/api/v1/training/plans" + qs);
            state.plans = (res && res.data && res.data.items) ? res.data.items : [];
            renderPlans();
        } catch (err) {
            showBanner("learn-error-banner", "Failed to load learning plans: " + formatError(err), true);
        }
    }

    async function loadRecords() {
        try {
            var res = await window.TalentForgeAPI.get("/api/v1/training/records?limit=50");
            state.records = (res && res.data && res.data.items) ? res.data.items : [];
            renderRecords();
        } catch (err) {
            showBanner("learn-error-banner", "Failed to load training records: " + formatError(err), true);
        }
    }

    async function handleCreatePlan(e) {
        e.preventDefault();
        if (state.pendingCreatePlan) return;
        clearBanners();
        var empId = byId("learn-employee-id").value;
        var targetRole = byId("learn-target-role").value.trim();
        var rawSkills = byId("learn-required-skills").value.split(",").map(function (s) { return s.trim(); }).filter(Boolean);
        var includeTags = byId("learn-include-review-tags").checked;
        var generateAi = byId("learn-generate-ai").checked;

        state.pendingCreatePlan = true;
        var btn = byId("learn-submit-btn");
        if (btn) btn.disabled = true;
        try {
            var payload = {
                employee_id: empId,
                required_skills: rawSkills,
                include_review_skill_tags: includeTags,
                generate_ai_path: generateAi
            };
            if (targetRole) {
                payload.target_role = targetRole;
            }
            var res = await window.TalentForgeAPI.postJson("/api/v1/training/plans", payload);
            showBanner("learn-success-banner", "Learning plan created.", true);
            await loadPlans();
            if (res && res.data) {
                selectPlan(res.data);
            }
        } catch (err) {
            showBanner("learn-error-banner", formatError(err), true);
        } finally {
            state.pendingCreatePlan = false;
            if (btn) btn.disabled = false;
        }
    }

    async function handleApproval(statusValue) {
        if (!state.selectedPlanId || state.pendingAction) return;
        clearBanners();
        state.pendingAction = true;
        var appBtn = byId("learn-approve-btn");
        var rejBtn = byId("learn-reject-btn");
        if (appBtn) appBtn.disabled = true;
        if (rejBtn) rejBtn.disabled = true;
        try {
            var res = await window.TalentForgeAPI.patchJson(
                "/api/v1/training/plans/" + encodeURIComponent(String(state.selectedPlanId)) + "/approval",
                { approval_status: statusValue }
            );
            showBanner("learn-success-banner", "Plan marked " + statusValue + ".", true);
            await loadPlans();
            if (res && res.data) {
                selectPlan(res.data);
            }
        } catch (err) {
            showBanner("learn-error-banner", formatError(err), true);
        } finally {
            state.pendingAction = false;
            if (appBtn) appBtn.disabled = false;
            if (rejBtn) rejBtn.disabled = false;
        }
    }

    async function handleCreateRecord(e) {
        e.preventDefault();
        if (state.pendingCreateRecord) return;
        clearBanners();
        var payload = {
            employee_id: byId("rec-employee-id").value,
            course_name: byId("rec-course-name").value.trim(),
            skill_targeted: byId("rec-skill-targeted").value.trim(),
            provider: byId("rec-provider").value.trim() || null,
            certificate_url: byId("rec-certificate-url").value.trim() || null
        };
        if (state.selectedPlanId) {
            payload.plan_id = state.selectedPlanId;
        }
        state.pendingCreateRecord = true;
        var recBtn = byId("rec-submit-btn");
        if (recBtn) recBtn.disabled = true;
        try {
            await window.TalentForgeAPI.postJson("/api/v1/training/records", payload);
            showBanner("learn-success-banner", "Training record enrolled.", true);
            byId("training-record-form").reset();
            await loadRecords();
        } catch (err) {
            showBanner("learn-error-banner", formatError(err), true);
        } finally {
            state.pendingCreateRecord = false;
            if (recBtn) recBtn.disabled = false;
        }
    }

    async function completeRecord(recordId, btnEl) {
        if (!recordId || state.pendingRecordIds[recordId]) return;
        clearBanners();
        state.pendingRecordIds[recordId] = true;
        if (btnEl) btnEl.disabled = true;
        try {
            await window.TalentForgeAPI.patchJson(
                "/api/v1/training/records/" + encodeURIComponent(String(recordId)),
                { status: "completed", progress_percent: 100 }
            );
            showBanner("learn-success-banner", "Training record marked completed.", true);
            await loadRecords();
        } catch (err) {
            showBanner("learn-error-banner", formatError(err), true);
        } finally {
            delete state.pendingRecordIds[recordId];
            if (btnEl) btnEl.disabled = false;
        }
    }

    document.addEventListener("DOMContentLoaded", function () {
        var planForm = byId("learning-plan-form");
        if (planForm) planForm.addEventListener("submit", handleCreatePlan);
        var recForm = byId("training-record-form");
        if (recForm) recForm.addEventListener("submit", handleCreateRecord);
        var filterBtn = byId("learn-filter-btn");
        if (filterBtn) filterBtn.addEventListener("click", loadPlans);
        var filterApproval = byId("learn-filter-approval");
        if (filterApproval) filterApproval.addEventListener("change", loadPlans);
        var approveBtn = byId("learn-approve-btn");
        if (approveBtn) approveBtn.addEventListener("click", function () { handleApproval("approved"); });
        var rejectBtn = byId("learn-reject-btn");
        if (rejectBtn) rejectBtn.addEventListener("click", function () { handleApproval("rejected"); });

        loadEmployees();
        loadPlans();
        loadRecords();
    });
})();
