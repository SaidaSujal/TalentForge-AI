(function () {
    "use strict";

    var state = {
        kits: [],
        selectedKit: null,
        pendingSubmit: false,
        pendingAction: false,
        pendingPdf: false
    };

    function setDetailActionButtonsDisabled(disabled) {
        var approveBtn = byId("ik-approve-btn");
        var rejectBtn = byId("ik-reject-btn");
        var revBtn = byId("ik-revise-btn");
        if (disabled) {
            if (approveBtn) approveBtn.disabled = true;
            if (rejectBtn) rejectBtn.disabled = true;
            if (revBtn) revBtn.disabled = true;
            return;
        }
        var isPending = Boolean(state.selectedKit && state.selectedKit.approval_status === "pending");
        if (approveBtn) approveBtn.disabled = !isPending;
        if (rejectBtn) rejectBtn.disabled = !isPending;
        if (revBtn) revBtn.disabled = false;
    }

    function byId(id) {
        return document.getElementById(id);
    }

    function clearChildren(el) {
        if (el) {
            el.replaceChildren();
        }
    }

    function showBanner(id, msg, visible) {
        var el = byId(id);
        if (!el) return;
        if (!visible || !msg) {
            el.textContent = "";
            el.classList.add("hidden");
            return;
        }
        el.textContent = String(msg);
        el.classList.remove("hidden");
    }

    function clearBanners() {
        showBanner("ik-error-banner", "", false);
        showBanner("ik-success-banner", "", false);
    }

    function formatError(err) {
        if (!err) return "Unexpected request error.";
        if (err.status === 429) return "Rate limit reached. Please wait a moment and try again.";
        return err.message || "Request failed.";
    }

    function parsePanelMembers(rawText) {
        if (!rawText) return [];
        return rawText
            .split("\n")
            .map(function (line) { return line.trim(); })
            .filter(Boolean)
            .map(function (line) {
                var parts = line.split(":");
                var name = (parts[0] || "").trim();
                var role = (parts.slice(1).join(":") || "Interviewer").trim();
                return { name: name, role: role };
            })
            .filter(function (m) { return m.name.length > 0; });
    }

    function populateTemplateSelect() {
        var sel = byId("ik-template-id");
        if (!sel) return;
        clearChildren(sel);
        var noneOpt = document.createElement("option");
        noneOpt.value = "";
        noneOpt.textContent = "None (build new)";
        sel.appendChild(noneOpt);

        state.kits.forEach(function (kit) {
            if (kit.is_template && kit.approval_status === "approved") {
                var opt = document.createElement("option");
                opt.value = kit.id;
                opt.textContent = kit.job_role + " (" + kit.experience_level + ", v" + kit.version_number + ")";
                sel.appendChild(opt);
            }
        });
    }

    function selectKit(kit) {
        state.selectedKit = kit || null;
        var body = byId("ik-detail-body");
        var actions = byId("ik-detail-actions");
        var subtitle = byId("ik-detail-subtitle");
        if (!kit) {
            if (body) body.classList.add("hidden");
            if (actions) actions.classList.add("hidden");
            if (subtitle) subtitle.textContent = "Select an interview kit to inspect questions, structure, and approval controls.";
            return;
        }
        if (body) body.classList.remove("hidden");
        if (actions) actions.classList.remove("hidden");
        if (subtitle) {
            subtitle.textContent = kit.job_role + " (" + kit.department + ", " + kit.experience_level + ", v" + kit.version_number + ", " + kit.approval_status + ")";
        }

        var approveBtn = byId("ik-approve-btn");
        var rejectBtn = byId("ik-reject-btn");
        var pdfBtn = byId("ik-pdf-btn");
        var isPending = kit.approval_status === "pending";
        if (approveBtn) approveBtn.disabled = !isPending;
        if (rejectBtn) rejectBtn.disabled = !isPending;
        if (pdfBtn) pdfBtn.disabled = kit.approval_status === "rejected";

        var phasesUl = byId("ik-detail-phases");
        if (phasesUl) {
            clearChildren(phasesUl);
            var phases = (kit.interview_structure && kit.interview_structure.phases) || [];
            phases.forEach(function (p) {
                var li = document.createElement("li");
                li.textContent = p.phase + ": " + p.minutes + " min";
                phasesUl.appendChild(li);
            });
        }

        var panelPre = byId("ik-detail-panel");
        if (panelPre) {
            panelPre.textContent = kit.panel_guide || "No panel guide recorded.";
        }

        var qUl = byId("ik-detail-questions");
        if (qUl) {
            clearChildren(qUl);
            var qs = (kit.question_bank && kit.question_bank.questions) || [];
            qs.forEach(function (q, idx) {
                var li = document.createElement("li");
                li.className = "rounded-lg border border-slate-200 p-3 space-y-1";

                var title = document.createElement("div");
                title.className = "font-semibold text-slate-900";
                title.textContent = (idx + 1) + ". [" + (q.category || "general") + " / " + (q.difficulty || "n/a") + "] (" + (q.target_skill || "") + ") " + (q.question || "");
                li.appendChild(title);

                if (q.evaluation_rubric) {
                    var rub = document.createElement("div");
                    rub.className = "text-slate-600";
                    rub.textContent = "Rubric: " + q.evaluation_rubric;
                    li.appendChild(rub);
                }
                qUl.appendChild(li);
            });
        }
    }

    function renderKits() {
        var tbody = byId("ik-tbody");
        var countLabel = byId("ik-count-label");
        if (!tbody) return;
        clearChildren(tbody);
        if (countLabel) {
            countLabel.textContent = state.kits.length + " interview kit(s) shown";
        }
        if (state.kits.length === 0) {
            var emptyRow = document.createElement("tr");
            var emptyTd = document.createElement("td");
            emptyTd.colSpan = 6;
            emptyTd.className = "px-3 py-6 text-center text-slate-400";
            emptyTd.textContent = "No interview kits found.";
            emptyRow.appendChild(emptyTd);
            tbody.appendChild(emptyRow);
            return;
        }
        state.kits.forEach(function (kit) {
            var tr = document.createElement("tr");
            tr.className = "hover:bg-slate-50";

            var tdRole = document.createElement("td");
            tdRole.className = "px-3 py-2 font-medium text-slate-900";
            tdRole.textContent = kit.job_role + (kit.is_template ? " [Template]" : "");

            var tdLevel = document.createElement("td");
            tdLevel.className = "px-3 py-2 text-slate-700";
            tdLevel.textContent = kit.experience_level;

            var tdDur = document.createElement("td");
            tdDur.className = "px-3 py-2 text-slate-700";
            tdDur.textContent = kit.duration_minutes + " min";

            var tdStatus = document.createElement("td");
            tdStatus.className = "px-3 py-2 text-xs font-medium text-slate-700";
            tdStatus.textContent = kit.approval_status;

            var tdVer = document.createElement("td");
            tdVer.className = "px-3 py-2 text-slate-600";
            tdVer.textContent = "v" + kit.version_number;

            var tdAct = document.createElement("td");
            tdAct.className = "px-3 py-2 text-right";
            var btn = document.createElement("button");
            btn.type = "button";
            btn.className = "text-xs font-medium text-indigo-600 hover:text-indigo-800";
            btn.textContent = "Inspect";
            btn.addEventListener("click", function () {
                selectKit(kit);
            });
            tdAct.appendChild(btn);

            tr.appendChild(tdRole);
            tr.appendChild(tdLevel);
            tr.appendChild(tdDur);
            tr.appendChild(tdStatus);
            tr.appendChild(tdVer);
            tr.appendChild(tdAct);
            tbody.appendChild(tr);
        });
    }

    async function loadKits() {
        var tplFilter = byId("ik-filter-template");
        var appFilter = byId("ik-filter-approval");
        var qs = "?limit=50";
        if (tplFilter && tplFilter.value) {
            qs += "&is_template=" + encodeURIComponent(tplFilter.value);
        }
        if (appFilter && appFilter.value) {
            qs += "&approval_status=" + encodeURIComponent(appFilter.value);
        }
        try {
            var res = await window.TalentForgeAPI.get("/api/v1/interviews/kits" + qs);
            state.kits = (res && res.data && res.data.items) ? res.data.items : [];
            renderKits();
            populateTemplateSelect();
        } catch (err) {
            showBanner("ik-error-banner", "Failed to load interview kits: " + formatError(err), true);
        }
    }

    async function handleCreateKit(e) {
        e.preventDefault();
        if (state.pendingSubmit) return;
        clearBanners();

        var skills = byId("ik-skills").value
            .split(",")
            .map(function (s) { return s.trim(); })
            .filter(Boolean);
        var payload = {
            job_role: byId("ik-job-role").value.trim(),
            department: byId("ik-department").value.trim(),
            experience_level: byId("ik-level").value,
            duration_minutes: parseInt(byId("ik-duration").value, 10),
            key_skills: skills,
            panel_members: parsePanelMembers(byId("ik-panel").value),
            is_template: byId("ik-is-template").checked,
            generate_ai_questions: byId("ik-generate-ai").checked
        };
        var tplId = byId("ik-template-id").value;
        if (tplId) {
            payload.template_id = tplId;
        }

        state.pendingSubmit = true;
        var btn = byId("ik-submit-btn");
        if (btn) btn.disabled = true;
        try {
            var res = await window.TalentForgeAPI.postJson("/api/v1/interviews/kits", payload);
            showBanner("ik-success-banner", "Interview kit created (human review required).", true);
            await loadKits();
            if (res && res.data) {
                selectKit(res.data);
            }
        } catch (err) {
            showBanner("ik-error-banner", formatError(err), true);
        } finally {
            state.pendingSubmit = false;
            if (btn) btn.disabled = false;
        }
    }

    async function handleApproval(statusValue) {
        if (!state.selectedKit || state.pendingAction) return;
        clearBanners();
        state.pendingAction = true;
        setDetailActionButtonsDisabled(true);
        try {
            var res = await window.TalentForgeAPI.patchJson(
                "/api/v1/interviews/kits/" + encodeURIComponent(String(state.selectedKit.id)) + "/approval",
                { approval_status: statusValue }
            );
            showBanner("ik-success-banner", "Interview kit marked " + statusValue + ".", true);
            await loadKits();
            if (res && res.data) {
                selectKit(res.data);
            }
        } catch (err) {
            showBanner("ik-error-banner", formatError(err), true);
        } finally {
            state.pendingAction = false;
            setDetailActionButtonsDisabled(false);
        }
    }

    async function handleRevise() {
        if (!state.selectedKit || state.pendingAction) return;
        clearBanners();
        state.pendingAction = true;
        setDetailActionButtonsDisabled(true);
        try {
            var res = await window.TalentForgeAPI.postJson(
                "/api/v1/interviews/kits/" + encodeURIComponent(String(state.selectedKit.id)) + "/revise",
                {}
            );
            showBanner("ik-success-banner", "New pending revision created.", true);
            await loadKits();
            if (res && res.data) {
                selectKit(res.data);
            }
        } catch (err) {
            showBanner("ik-error-banner", formatError(err), true);
        } finally {
            state.pendingAction = false;
            setDetailActionButtonsDisabled(false);
        }
    }

    async function handlePdfDownload() {
        if (!state.selectedKit || state.pendingPdf) return;
        clearBanners();
        state.pendingPdf = true;
        var pdfBtn = byId("ik-pdf-btn");
        if (pdfBtn) pdfBtn.disabled = true;
        var url = "/api/v1/interviews/kits/" + encodeURIComponent(String(state.selectedKit.id)) + "/export/pdf";
        try {
            var res = await fetch(url, { credentials: "same-origin" });
            if (!res.ok) {
                var errMsg = "PDF export failed (HTTP " + String(res.status) + ").";
                var ct = res.headers.get("content-type") || "";
                if (ct.indexOf("application/json") !== -1) {
                    try {
                        var errJson = await res.json();
                        if (errJson && typeof errJson.error === "string" && errJson.error.trim()) {
                            errMsg = errJson.error;
                        } else if (errJson && typeof errJson.detail === "string" && errJson.detail.trim()) {
                            errMsg = errJson.detail;
                        }
                    } catch (_parseErr) {
                        /* retain safe fallback error message */
                    }
                }
                throw new Error(errMsg);
            }
            var blob = await res.blob();
            var objectUrl = URL.createObjectURL(blob);
            var a = document.createElement("a");
            a.href = objectUrl;
            a.download = "interview-kit-" + state.selectedKit.id + ".pdf";
            document.body.appendChild(a);
            a.click();
            a.remove();
            setTimeout(function () {
                URL.revokeObjectURL(objectUrl);
            }, 1000);
        } catch (err) {
            showBanner("ik-error-banner", formatError(err), true);
        } finally {
            state.pendingPdf = false;
            if (pdfBtn) {
                pdfBtn.disabled = Boolean(state.selectedKit && state.selectedKit.approval_status === "rejected");
            }
        }
    }

    function handleMarkdownDownload() {
        if (!state.selectedKit) return;
        var kit = state.selectedKit;
        var lines = [
            "# Interview Kit: " + kit.job_role,
            "",
            "- **Status:** " + kit.approval_status + " (Human Review Required)",
            "- **Department:** " + kit.department,
            "- **Experience Level:** " + kit.experience_level,
            "- **Duration:** " + kit.duration_minutes + " minutes",
            "",
            "## Questions",
        ];
        var qs = (kit.question_bank && kit.question_bank.questions) || [];
        qs.forEach(function (q, i) {
            lines.push((i + 1) + ". [" + (q.category || "general") + "] " + (q.question || ""));
            if (q.evaluation_rubric) {
                lines.push("   - Rubric: " + q.evaluation_rubric);
            }
        });
        var blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
        var url = URL.createObjectURL(blob);
        var a = document.createElement("a");
        a.href = url;
        a.download = "interview-kit-" + kit.id + ".md";
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        setTimeout(function () {
            URL.revokeObjectURL(url);
        }, 1000);
    }

    document.addEventListener("DOMContentLoaded", function () {
        var form = byId("interview-kit-form");
        if (form) form.addEventListener("submit", handleCreateKit);
        var filterBtn = byId("ik-filter-btn");
        if (filterBtn) filterBtn.addEventListener("click", loadKits);
        var tplFilter = byId("ik-filter-template");
        if (tplFilter) tplFilter.addEventListener("change", loadKits);
        var appFilter = byId("ik-filter-approval");
        if (appFilter) appFilter.addEventListener("change", loadKits);
        var appBtn = byId("ik-approve-btn");
        if (appBtn) appBtn.addEventListener("click", function () { handleApproval("approved"); });
        var rejBtn = byId("ik-reject-btn");
        if (rejBtn) rejBtn.addEventListener("click", function () { handleApproval("rejected"); });
        var revBtn = byId("ik-revise-btn");
        if (revBtn) revBtn.addEventListener("click", handleRevise);
        var pdfBtn = byId("ik-pdf-btn");
        if (pdfBtn) pdfBtn.addEventListener("click", handlePdfDownload);
        var mdBtn = byId("ik-md-btn");
        if (mdBtn) mdBtn.addEventListener("click", handleMarkdownDownload);

        loadKits();
    });
})();
