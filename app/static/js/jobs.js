(function () {
    "use strict";

    var state = {
        jobs: [],
        activeJob: null,
        pendingGenerate: false,
        pendingDeleteId: null,
        deleteTriggerEl: null,
        pendingDelete: false,
    };

    function byId(id) {
        return document.getElementById(id);
    }

    function setBanner(el, message, tone) {
        if (!el) {
            return;
        }
        el.className = "rounded-lg border px-3.5 py-2.5 text-sm";
        if (tone === "error") {
            el.classList.add("border-rose-200", "bg-rose-50", "text-rose-800");
        } else if (tone === "success") {
            el.classList.add("border-emerald-200", "bg-emerald-50", "text-emerald-800");
        } else {
            el.classList.add("border-slate-200", "bg-slate-50", "text-slate-700");
        }
        el.textContent = message;
        el.classList.remove("hidden");
    }

    function hideBanner(el) {
        if (!el) {
            return;
        }
        el.textContent = "";
        el.classList.add("hidden");
    }

    function parseCommaList(raw) {
        if (!raw) {
            return [];
        }
        return String(raw)
            .split(",")
            .map(function (s) {
                return s.trim();
            })
            .filter(function (s) {
                return s.length > 0;
            });
    }

    function createBadge(text, extraClass) {
        var span = document.createElement("span");
        span.className =
            "inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold " +
            (extraClass || "bg-slate-100 text-slate-700 border border-slate-200");
        span.textContent = text;
        return span;
    }

    function formatTimestamp(isoString) {
        if (!isoString) {
            return "—";
        }
        var d = new Date(isoString);
        if (Number.isNaN(d.getTime())) {
            return String(isoString);
        }
        return d.toLocaleString();
    }

    function renderPreview(job) {
        var emptyEl = byId("jd-preview-empty");
        var panelEl = byId("jd-preview-panel");
        var badgesEl = byId("jd-preview-badges");
        var keywordsEl = byId("jd-preview-keywords");
        var markdownEl = byId("jd-preview-markdown");
        var variantsEl = byId("jd-preview-variants");
        var copyStatus = byId("jd-copy-status");

        if (!panelEl || !emptyEl) {
            return;
        }

        state.activeJob = job;
        if (copyStatus) {
            copyStatus.textContent = "";
        }
        emptyEl.classList.add("hidden");
        panelEl.classList.remove("hidden");

        if (badgesEl) {
            var badges = [];
            badges.push(
                createBadge(
                    "Human review required",
                    "bg-amber-50 text-amber-800 border border-amber-300"
                )
            );
            if (job.execution_mode) {
                badges.push(
                    createBadge(
                        String(job.execution_mode),
                        "bg-slate-100 text-slate-700 border border-slate-200"
                    )
                );
            }
            if (job.reused_from_cache === true) {
                badges.push(
                    createBadge(
                        "Reused (0 AI calls)",
                        "bg-sky-50 text-sky-700 border border-sky-200"
                    )
                );
            }
            badgesEl.replaceChildren.apply(badgesEl, badges);
        }

        if (keywordsEl) {
            var kw = Array.isArray(job.ats_keywords) ? job.ats_keywords : [];
            var kwNodes = kw.map(function (item) {
                return createBadge(
                    String(item),
                    "bg-indigo-50 text-indigo-700 border border-indigo-200"
                );
            });
            keywordsEl.replaceChildren.apply(keywordsEl, kwNodes);
        }

        if (markdownEl) {
            markdownEl.textContent = String(job.job_description_text || "");
        }

        if (variantsEl) {
            var variants = job.variants || {};
            var defs = [
                { key: "linkedin_post", label: "LinkedIn Post" },
                { key: "naukri_summary", label: "Job Board Summary" },
                { key: "internal_note", label: "Internal Hiring Note" },
            ];
            var cards = [];
            for (var i = 0; i < defs.length; i += 1) {
                var d = defs[i];
                var card = document.createElement("div");
                card.className = "rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs";
                var title = document.createElement("p");
                title.className = "font-semibold text-slate-800 mb-1";
                title.textContent = d.label;
                var body = document.createElement("p");
                body.className = "text-slate-600 whitespace-pre-wrap leading-relaxed";
                body.textContent = String(variants[d.key] || "—");
                card.appendChild(title);
                card.appendChild(body);
                cards.push(card);
            }
            variantsEl.replaceChildren.apply(variantsEl, cards);
        }
    }

    function fallbackCopyText(text) {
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

    async function copyText(text, label) {
        var statusEl = byId("jd-copy-status");
        if (!text) {
            return;
        }
        var copied = false;
        if (navigator.clipboard && navigator.clipboard.writeText) {
            try {
                await navigator.clipboard.writeText(text);
                copied = true;
            } catch (_err) {
                copied = fallbackCopyText(text);
            }
        } else {
            copied = fallbackCopyText(text);
        }
        if (statusEl) {
            if (copied) {
                statusEl.className = "text-xs text-emerald-700 font-medium";
                statusEl.textContent = label + " copied.";
            } else {
                statusEl.className = "text-xs text-rose-700 font-medium";
                statusEl.textContent = "Unable to copy to clipboard.";
            }
        }
    }

    function downloadActiveMarkdown() {
        if (!state.activeJob || !state.activeJob.job_description_text) {
            return;
        }
        var safeName = String(state.activeJob.title || "job-description")
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, "-")
            .replace(/^-+|-+$/g, "");
        var filename = (safeName || "job-description") + ".md";
        var blob = new Blob([String(state.activeJob.job_description_text)], {
            type: "text/markdown;charset=utf-8",
        });
        var url = URL.createObjectURL(blob);
        var a = document.createElement("a");
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        setTimeout(function () {
            URL.revokeObjectURL(url);
        }, 1000);
    }

    function renderJobsTable(items, total) {
        var tbody = byId("jds-tbody");
        var wrap = byId("jds-table-wrapper");
        var emptyEl = byId("jds-empty");
        var badgeEl = byId("jds-total-badge");

        if (badgeEl) {
            badgeEl.textContent = String(total);
        }
        if (!tbody || !wrap || !emptyEl) {
            return;
        }

        if (!items || items.length === 0) {
            tbody.replaceChildren();
            wrap.classList.add("hidden");
            emptyEl.classList.remove("hidden");
            return;
        }

        emptyEl.classList.add("hidden");
        wrap.classList.remove("hidden");

        var rows = [];
        for (var i = 0; i < items.length; i += 1) {
            var job = items[i];
            var tr = document.createElement("tr");
            tr.className = "hover:bg-slate-50/75";

            var tdTitle = document.createElement("td");
            tdTitle.className = "px-4 py-3 font-medium text-slate-900";
            tdTitle.textContent = String(job.title || "");
            tr.appendChild(tdTitle);

            var tdDept = document.createElement("td");
            tdDept.className = "px-4 py-3 text-xs text-slate-700";
            tdDept.textContent = String(job.department || "");
            tr.appendChild(tdDept);

            var tdLevel = document.createElement("td");
            tdLevel.className = "px-4 py-3 text-xs capitalize text-slate-700";
            tdLevel.textContent = String(job.experience_level || "");
            tr.appendChild(tdLevel);

            var tdLoc = document.createElement("td");
            tdLoc.className = "px-4 py-3 text-xs text-slate-600";
            tdLoc.textContent = job.location ? String(job.location) : "—";
            tr.appendChild(tdLoc);

            var tdUpd = document.createElement("td");
            tdUpd.className = "px-4 py-3 text-xs text-slate-500";
            tdUpd.textContent = formatTimestamp(job.updated_at);
            tr.appendChild(tdUpd);

            var tdAct = document.createElement("td");
            tdAct.className = "px-4 py-3 text-right whitespace-nowrap space-x-2";

            var viewBtn = document.createElement("button");
            viewBtn.type = "button";
            viewBtn.className =
                "rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50";
            viewBtn.textContent = "View";
            viewBtn.addEventListener(
                "click",
                (function (jobId) {
                    return function () {
                        handleViewJob(jobId);
                    };
                })(job.id)
            );

            var delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className =
                "rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-100";
            delBtn.textContent = "Delete";
            delBtn.addEventListener(
                "click",
                (function (targetJob) {
                    return function () {
                        openDeleteConfirm(targetJob);
                    };
                })(job)
            );

            tdAct.appendChild(viewBtn);
            tdAct.appendChild(delBtn);
            tr.appendChild(tdAct);
            rows.push(tr);
        }

        tbody.replaceChildren.apply(tbody, rows);
    }

    async function loadJobs() {
        var loadingEl = byId("jds-loading");
        var feedbackEl = byId("jds-feedback");
        var searchEl = byId("jd-search-input");
        var levelEl = byId("jd-filter-level");

        hideBanner(feedbackEl);
        if (loadingEl) {
            loadingEl.classList.remove("hidden");
        }

        var params = new URLSearchParams({ skip: "0", limit: "20" });
        if (searchEl && searchEl.value.trim()) {
            params.set("search", searchEl.value.trim());
        }
        if (levelEl && levelEl.value) {
            params.set("experience_level", levelEl.value);
        }

        try {
            var payload = await window.TalentForgeAPI.get(
                "/api/v1/jobs?" + params.toString()
            );
            var data = (payload && payload.data) || {};
            var items = Array.isArray(data.items) ? data.items : [];
            var total = typeof data.total === "number" ? data.total : items.length;
            state.jobs = items;
            renderJobsTable(items, total);
        } catch (err) {
            setBanner(
                feedbackEl,
                err && err.message ? err.message : "Failed to load job descriptions.",
                "error"
            );
        } finally {
            if (loadingEl) {
                loadingEl.classList.add("hidden");
            }
        }
    }

    async function handleViewJob(jobId) {
        var feedbackEl = byId("jds-feedback");
        hideBanner(feedbackEl);
        try {
            var payload = await window.TalentForgeAPI.get(
                "/api/v1/jobs/" + encodeURIComponent(String(jobId))
            );
            if (payload && payload.data) {
                renderPreview(payload.data);
            }
        } catch (err) {
            setBanner(
                feedbackEl,
                err && err.message ? err.message : "Unable to load job description.",
                "error"
            );
        }
    }

    function openDeleteConfirm(job) {
        var panel = byId("jds-delete-confirm-panel");
        var nameEl = byId("jds-delete-name");
        var cancelBtn = byId("jds-delete-cancel-btn");
        if (!panel || !nameEl) {
            return;
        }
        state.deleteTriggerEl = document.activeElement;
        state.pendingDeleteId = job.id;
        nameEl.textContent = String(job.title || job.id);
        panel.classList.remove("hidden");
        if (cancelBtn) {
            cancelBtn.focus();
        }
    }

    function closeDeleteConfirm(restoreFocus) {
        var panel = byId("jds-delete-confirm-panel");
        var triggerEl = state.deleteTriggerEl;
        state.pendingDeleteId = null;
        state.deleteTriggerEl = null;
        if (panel) {
            panel.classList.add("hidden");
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

    async function confirmDeleteJob() {
        if (!state.pendingDeleteId || state.pendingDelete) {
            return;
        }
        var targetId = state.pendingDeleteId;
        var confirmBtn = byId("jds-delete-confirm-btn");
        var feedbackEl = byId("jds-feedback");

        state.pendingDelete = true;
        if (confirmBtn) {
            confirmBtn.disabled = true;
        }

        try {
            await window.TalentForgeAPI.del(
                "/api/v1/jobs/" + encodeURIComponent(String(targetId))
            );
            closeDeleteConfirm(false);
            if (state.activeJob && state.activeJob.id === targetId) {
                state.activeJob = null;
                var panelEl = byId("jd-preview-panel");
                var emptyEl = byId("jd-preview-empty");
                if (panelEl) {
                    panelEl.classList.add("hidden");
                }
                if (emptyEl) {
                    emptyEl.classList.remove("hidden");
                }
            }
            await loadJobs();
            setBanner(feedbackEl, "Job description soft-deleted.", "success");
        } catch (err) {
            closeDeleteConfirm(true);
            setBanner(
                feedbackEl,
                err && err.message ? err.message : "Failed to delete job description.",
                "error"
            );
        } finally {
            state.pendingDelete = false;
            if (confirmBtn) {
                confirmBtn.disabled = false;
            }
        }
    }

    async function handleGenerateSubmit(event) {
        event.preventDefault();
        if (state.pendingGenerate) {
            return;
        }

        var feedbackEl = byId("jd-feedback");
        var loadingEl = byId("jd-loading");
        var submitBtn = byId("jd-generate-btn");

        hideBanner(feedbackEl);

        var title = (byId("jd-title")?.value || "").trim();
        var department = (byId("jd-department")?.value || "").trim();
        var reqSkills = parseCommaList(byId("jd-required-skills")?.value || "");
        if (!title || !department || reqSkills.length === 0) {
            setBanner(
                feedbackEl,
                "Job title, department, and at least one required skill are mandatory.",
                "error"
            );
            return;
        }

        var body = {
            title: title,
            department: department,
            experience_level: byId("jd-experience-level")?.value || "senior",
            employment_type: byId("jd-employment-type")?.value || "full_time",
            tone: byId("jd-tone")?.value || "professional",
            required_skills: reqSkills,
            preferred_skills: parseCommaList(byId("jd-preferred-skills")?.value || ""),
            benefits: parseCommaList(byId("jd-benefits")?.value || ""),
            force_regenerate: Boolean(byId("jd-force-regenerate")?.checked),
        };

        var locationVal = (byId("jd-location")?.value || "").trim();
        if (locationVal) {
            body.location = locationVal;
        }
        var salaryVal = (byId("jd-salary-range")?.value || "").trim();
        if (salaryVal) {
            body.salary_range = salaryVal;
        }
        var summaryVal = (byId("jd-company-summary")?.value || "").trim();
        if (summaryVal) {
            body.company_summary = summaryVal;
        }

        state.pendingGenerate = true;
        if (submitBtn) {
            submitBtn.disabled = true;
        }
        if (loadingEl) {
            loadingEl.classList.remove("hidden");
        }

        try {
            var payload = await window.TalentForgeAPI.postJson(
                "/api/v1/jobs/generate",
                body
            );
            if (payload && payload.data) {
                renderPreview(payload.data);
                setBanner(
                    feedbackEl,
                    payload.data.reused_from_cache
                        ? "Reused matching job description from tenant cache."
                        : "Job description generated and saved.",
                    "success"
                );
                await loadJobs();
            }
        } catch (err) {
            setBanner(
                feedbackEl,
                err && err.message ? err.message : "Failed to generate job description.",
                "error"
            );
        } finally {
            state.pendingGenerate = false;
            if (submitBtn) {
                submitBtn.disabled = false;
            }
            if (loadingEl) {
                loadingEl.classList.add("hidden");
            }
        }
    }

    function bindEvents() {
        var form = byId("jd-generate-form");
        if (form) {
            form.addEventListener("submit", handleGenerateSubmit);
        }

        var copyMdBtn = byId("jd-copy-markdown-btn");
        if (copyMdBtn) {
            copyMdBtn.addEventListener("click", function () {
                copyText(
                    state.activeJob ? state.activeJob.job_description_text : "",
                    "Markdown"
                );
            });
        }

        var downloadMdBtn = byId("jd-download-md-btn");
        if (downloadMdBtn) {
            downloadMdBtn.addEventListener("click", downloadActiveMarkdown);
        }

        var copyLiBtn = byId("jd-copy-linkedin-btn");
        if (copyLiBtn) {
            copyLiBtn.addEventListener("click", function () {
                copyText(
                    state.activeJob && state.activeJob.variants
                        ? state.activeJob.variants.linkedin_post
                        : "",
                    "LinkedIn post"
                );
            });
        }

        var copyNaukriBtn = byId("jd-copy-naukri-btn");
        if (copyNaukriBtn) {
            copyNaukriBtn.addEventListener("click", function () {
                copyText(
                    state.activeJob && state.activeJob.variants
                        ? state.activeJob.variants.naukri_summary
                        : "",
                    "Board summary"
                );
            });
        }

        var copyInternalBtn = byId("jd-copy-internal-btn");
        if (copyInternalBtn) {
            copyInternalBtn.addEventListener("click", function () {
                copyText(
                    state.activeJob && state.activeJob.variants
                        ? state.activeJob.variants.internal_note
                        : "",
                    "Internal note"
                );
            });
        }

        var refreshBtn = byId("refresh-jds-btn");
        if (refreshBtn) {
            refreshBtn.addEventListener("click", loadJobs);
        }

        var levelFilter = byId("jd-filter-level");
        if (levelFilter) {
            levelFilter.addEventListener("change", loadJobs);
        }

        var searchInput = byId("jd-search-input");
        if (searchInput) {
            searchInput.addEventListener("change", loadJobs);
        }

        var cancelDel = byId("jds-delete-cancel-btn");
        if (cancelDel) {
            cancelDel.addEventListener("click", function () {
                closeDeleteConfirm(true);
            });
        }

        var delPanel = byId("jds-delete-confirm-panel");
        if (delPanel) {
            delPanel.addEventListener("keydown", function (event) {
                if (event.key === "Escape") {
                    event.preventDefault();
                    closeDeleteConfirm(true);
                }
            });
        }

        var confirmDel = byId("jds-delete-confirm-btn");
        if (confirmDel) {
            confirmDel.addEventListener("click", confirmDeleteJob);
        }
    }

    function init() {
        bindEvents();
        loadJobs();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
