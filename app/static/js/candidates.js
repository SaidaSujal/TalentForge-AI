(function () {
    "use strict";

    var STATUS_BADGE_CLASSES = {
        applied: "bg-slate-100 text-slate-700 border border-slate-200",
        screened: "bg-indigo-50 text-indigo-700 border border-indigo-200",
        shortlisted: "bg-emerald-50 text-emerald-700 border border-emerald-200",
        interviewing: "bg-sky-50 text-sky-700 border border-sky-200",
        offered: "bg-violet-50 text-violet-700 border border-violet-200",
        hired: "bg-green-100 text-green-800 border border-green-300",
        rejected: "bg-rose-50 text-rose-700 border border-rose-200",
    };

    var state = {
        candidates: [],
        totalCandidates: 0,
        selectedCandidateId: null,
        pendingUpload: false,
        pendingScreen: false,
        pendingStatus: false,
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

    function formatCandidateName(candidate) {
        var first = candidate.first_name ? String(candidate.first_name).trim() : "";
        var last = candidate.last_name ? String(candidate.last_name).trim() : "";
        var full = (first + " " + last).trim();
        if (full) {
            return full;
        }
        if (candidate.email) {
            return String(candidate.email);
        }
        return "Candidate " + String(candidate.id).slice(0, 8);
    }

    function formatScore(value) {
        if (value === null || value === undefined || Number.isNaN(Number(value))) {
            return "—";
        }
        return Number(value).toFixed(1) + "%";
    }

    function formatBytes(bytes) {
        if (bytes === null || bytes === undefined) {
            return "—";
        }
        var num = Number(bytes);
        if (num < 1024) {
            return String(num) + " B";
        }
        if (num < 1024 * 1024) {
            return (num / 1024).toFixed(1) + " KB";
        }
        return (num / (1024 * 1024)).toFixed(2) + " MB";
    }

    function createStatusPill(statusValue) {
        var pill = document.createElement("span");
        var normalized = String(statusValue || "applied").toLowerCase();
        var cls = STATUS_BADGE_CLASSES[normalized] || STATUS_BADGE_CLASSES.applied;
        pill.className = "inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold capitalize " + cls;
        pill.textContent = normalized;
        return pill;
    }

    function renderSkillChips(container, skills, chipClass, emptyText) {
        if (!container) {
            return;
        }
        var list = Array.isArray(skills) ? skills : [];
        if (list.length === 0) {
            var emptySpan = document.createElement("span");
            emptySpan.className = "text-xs text-slate-400";
            emptySpan.textContent = emptyText || "None";
            container.replaceChildren(emptySpan);
            return;
        }
        var nodes = [];
        for (var i = 0; i < list.length; i += 1) {
            var chip = document.createElement("span");
            chip.className = chipClass;
            chip.textContent = String(list[i]);
            nodes.push(chip);
        }
        container.replaceChildren.apply(container, nodes);
    }

    function renderTextList(container, items, emptyText) {
        if (!container) {
            return;
        }
        var list = Array.isArray(items) ? items : [];
        if (list.length === 0) {
            var liEmpty = document.createElement("li");
            liEmpty.className = "text-slate-400 list-none";
            liEmpty.textContent = emptyText || "None noted.";
            container.replaceChildren(liEmpty);
            return;
        }
        var nodes = [];
        for (var i = 0; i < list.length; i += 1) {
            var li = document.createElement("li");
            li.textContent = String(list[i]);
            nodes.push(li);
        }
        container.replaceChildren.apply(container, nodes);
    }

    function populateCandidateSelect(candidates) {
        var selectEl = byId("screen-candidate-select");
        if (!selectEl) {
            return;
        }
        var currentVal = selectEl.value || state.selectedCandidateId || "";
        var options = [];

        var defaultOpt = document.createElement("option");
        defaultOpt.value = "";
        defaultOpt.textContent = "Choose from pipeline...";
        options.push(defaultOpt);

        for (var i = 0; i < candidates.length; i += 1) {
            var cand = candidates[i];
            var opt = document.createElement("option");
            opt.value = String(cand.id);
            var label = formatCandidateName(cand);
            if (cand.current_role) {
                label += " — " + String(cand.current_role);
            }
            opt.textContent = label;
            options.push(opt);
        }

        selectEl.replaceChildren.apply(selectEl, options);
        if (currentVal) {
            selectEl.value = currentVal;
        }
    }

    function syncScreenCandidateId(candidateId) {
        var inputEl = byId("screen-candidate-id");
        var selectEl = byId("screen-candidate-select");
        if (inputEl) {
            inputEl.value = candidateId || "";
        }
        if (selectEl && candidateId) {
            selectEl.value = candidateId;
        }
    }

    function renderCandidateTable(candidates, total) {
        var tbody = byId("candidates-tbody");
        var tableWrap = byId("candidates-table-wrapper");
        var emptyEl = byId("pipeline-empty");
        var totalBadge = byId("candidates-total-badge");

        if (totalBadge) {
            totalBadge.textContent = String(total) + (total === 1 ? " candidate" : " candidates");
        }

        populateCandidateSelect(candidates);

        if (!tbody || !tableWrap || !emptyEl) {
            return;
        }

        if (!candidates || candidates.length === 0) {
            tbody.replaceChildren();
            tableWrap.classList.add("hidden");
            emptyEl.classList.remove("hidden");
            return;
        }

        emptyEl.classList.add("hidden");
        tableWrap.classList.remove("hidden");

        var rows = [];
        for (var i = 0; i < candidates.length; i += 1) {
            var cand = candidates[i];
            var tr = document.createElement("tr");
            tr.className = "hover:bg-slate-50 transition-colors";
            if (state.selectedCandidateId && String(cand.id) === String(state.selectedCandidateId)) {
                tr.classList.add("bg-indigo-50/40");
            }

            // Column 1: Candidate Name + Email
            var tdName = document.createElement("td");
            tdName.className = "px-5 py-3.5 align-top";
            var nameDiv = document.createElement("div");
            nameDiv.className = "font-semibold text-slate-900";
            nameDiv.textContent = formatCandidateName(cand);
            var subDiv = document.createElement("div");
            subDiv.className = "text-xs text-slate-500 mt-0.5";
            subDiv.textContent = cand.email ? String(cand.email) : String(cand.id).slice(0, 13) + "...";
            tdName.appendChild(nameDiv);
            tdName.appendChild(subDiv);
            tr.appendChild(tdName);

            // Column 2: Current Role & Experience
            var tdRole = document.createElement("td");
            tdRole.className = "px-5 py-3.5 align-top";
            var roleDiv = document.createElement("div");
            roleDiv.className = "text-slate-800 font-medium";
            roleDiv.textContent = cand.current_role ? String(cand.current_role) : "Role not detected";
            var expDiv = document.createElement("div");
            expDiv.className = "text-xs text-slate-500 mt-0.5";
            expDiv.textContent =
                cand.experience_years !== null && cand.experience_years !== undefined
                    ? String(cand.experience_years) + " yrs experience"
                    : "Experience N/A";
            tdRole.appendChild(roleDiv);
            tdRole.appendChild(expDiv);
            tr.appendChild(tdRole);

            // Column 3: Top Skills
            var tdSkills = document.createElement("td");
            tdSkills.className = "px-5 py-3.5 align-top";
            var skillsWrap = document.createElement("div");
            skillsWrap.className = "flex flex-wrap gap-1 max-w-xs";
            var topSkills = Array.isArray(cand.skills) ? cand.skills.slice(0, 4) : [];
            renderSkillChips(
                skillsWrap,
                topSkills,
                "px-2 py-0.5 rounded bg-slate-100 text-slate-700 text-xs font-medium",
                "No skills extracted"
            );
            if (Array.isArray(cand.skills) && cand.skills.length > 4) {
                var moreSpan = document.createElement("span");
                moreSpan.className = "px-1.5 py-0.5 text-xs text-slate-500";
                moreSpan.textContent = "+" + String(cand.skills.length - 4);
                skillsWrap.appendChild(moreSpan);
            }
            tdSkills.appendChild(skillsWrap);
            tr.appendChild(tdSkills);

            // Column 4: Match Score
            var tdScore = document.createElement("td");
            tdScore.className = "px-5 py-3.5 align-top whitespace-nowrap";
            var scoreSpan = document.createElement("span");
            scoreSpan.className = "font-semibold text-slate-900";
            scoreSpan.textContent = formatScore(cand.match_score);
            tdScore.appendChild(scoreSpan);
            tr.appendChild(tdScore);

            // Column 5: Status
            var tdStatus = document.createElement("td");
            tdStatus.className = "px-5 py-3.5 align-top whitespace-nowrap";
            tdStatus.appendChild(createStatusPill(cand.status));
            tr.appendChild(tdStatus);

            // Column 6: Actions
            var tdActions = document.createElement("td");
            tdActions.className = "px-5 py-3.5 align-top text-right whitespace-nowrap space-x-2";

            var viewBtn = document.createElement("button");
            viewBtn.type = "button";
            viewBtn.className =
                "rounded-md bg-indigo-50 px-2.5 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 transition-colors";
            viewBtn.textContent = "View / Screen";
            viewBtn.dataset.action = "view-candidate";
            viewBtn.dataset.candidateId = String(cand.id);

            var replaceBtn = document.createElement("button");
            replaceBtn.type = "button";
            replaceBtn.className =
                "rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors";
            replaceBtn.textContent = "Replace Resume";
            replaceBtn.dataset.action = "replace-resume";
            replaceBtn.dataset.candidateId = String(cand.id);

            tdActions.appendChild(viewBtn);
            tdActions.appendChild(replaceBtn);
            tr.appendChild(tdActions);

            rows.push(tr);
        }

        tbody.replaceChildren.apply(tbody, rows);
    }

    function renderCandidateDetail(detail) {
        if (!detail) {
            return;
        }
        state.selectedCandidateId = String(detail.id);
        syncScreenCandidateId(String(detail.id));

        var emptyState = byId("detail-empty-state");
        var loadingEl = byId("detail-loading");
        var errorEl = byId("detail-error");
        var contentEl = byId("detail-content");

        if (emptyState) {
            emptyState.classList.add("hidden");
        }
        if (loadingEl) {
            loadingEl.classList.add("hidden");
        }
        hideBanner(errorEl);
        if (contentEl) {
            contentEl.classList.remove("hidden");
        }

        var advisoryTextEl = byId("detail-advisory-text");
        if (advisoryTextEl) {
            var notice =
                detail.scorecard && detail.scorecard.advisory_notice
                    ? detail.scorecard.advisory_notice
                    : "Human review required — AI outputs are advisory only.";
            advisoryTextEl.textContent = String(notice);
        }

        byId("detail-name").textContent = formatCandidateName(detail);
        byId("detail-role").textContent = detail.current_role || "Role not detected";
        byId("detail-id").textContent = String(detail.id);
        byId("detail-email").textContent = detail.email || "Not provided";
        byId("detail-phone").textContent = detail.phone || "Not provided";
        byId("detail-experience").textContent =
            detail.experience_years !== null && detail.experience_years !== undefined
                ? String(detail.experience_years) + " years"
                : "Not detected";
        byId("detail-education").textContent = detail.education || "Not detected";

        var statusPillWrap = byId("detail-status-pill");
        if (statusPillWrap) {
            var pill = createStatusPill(detail.status);
            statusPillWrap.className = "";
            statusPillWrap.replaceChildren(pill);
        }

        var statusSelect = byId("detail-status-select");
        if (statusSelect && detail.status) {
            statusSelect.value = String(detail.status).toLowerCase();
        }
        hideBanner(byId("status-update-feedback"));

        renderSkillChips(
            byId("detail-skills-list"),
            detail.skills,
            "px-2.5 py-0.5 rounded-md bg-slate-100 text-slate-800 text-xs font-medium",
            "No extracted skills"
        );

        // Scorecard rendering
        var unscreenedEl = byId("scorecard-unscreened");
        var metricsWrap = byId("scorecard-metrics-wrapper");
        var jobTitleEl = byId("scorecard-job-title");

        if (detail.scorecard && detail.scorecard.match_score !== null && detail.scorecard.match_score !== undefined) {
            var sc = detail.scorecard;
            if (unscreenedEl) {
                unscreenedEl.classList.add("hidden");
            }
            if (metricsWrap) {
                metricsWrap.classList.remove("hidden");
            }
            if (jobTitleEl) {
                jobTitleEl.textContent = sc.job_title ? "Target Role: " + String(sc.job_title) : "";
            }

            byId("scorecard-match-score").textContent = formatScore(sc.match_score);
            byId("scorecard-deterministic").textContent = formatScore(sc.deterministic_score);
            byId("scorecard-similarity").textContent =
                sc.skill_similarity !== null && sc.skill_similarity !== undefined
                    ? (Number(sc.skill_similarity) * 100).toFixed(0) + "%"
                    : "—";
            byId("scorecard-exp-bonus").textContent =
                sc.experience_bonus !== null && sc.experience_bonus !== undefined
                    ? "+" + Number(sc.experience_bonus).toFixed(1)
                    : "—";
            byId("scorecard-recommendation").textContent = sc.recommendation || "review";
            byId("scorecard-execution-mode").textContent = sc.execution_mode || "LOCAL";
            byId("scorecard-model-used").textContent = sc.model_used || "local_rules_engine";
            byId("scorecard-reason-code").textContent = sc.reason_code || "LOCAL_SCORING";
            byId("scorecard-screened-at").textContent = sc.screened_at
                ? new Date(sc.screened_at).toLocaleString()
                : "—";

            renderSkillChips(
                byId("scorecard-matched-skills"),
                sc.matched_skills,
                "px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 text-xs font-medium",
                "None matched"
            );
            renderSkillChips(
                byId("scorecard-missing-skills"),
                sc.missing_skills,
                "px-2 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 text-xs font-medium",
                "No missing required skills"
            );
            renderTextList(byId("scorecard-strengths"), sc.strengths, "No advisory strengths listed.");
            renderTextList(byId("scorecard-red-flags"), sc.red_flags, "No advisory gaps flagged.");
        } else {
            if (jobTitleEl) {
                jobTitleEl.textContent = "";
            }
            if (unscreenedEl) {
                unscreenedEl.classList.remove("hidden");
            }
            if (metricsWrap) {
                metricsWrap.classList.add("hidden");
            }
        }

        // Resume metadata rendering
        var resumeEmpty = byId("detail-resume-empty");
        var resumeMeta = byId("detail-resume-meta");
        if (detail.resume) {
            if (resumeEmpty) {
                resumeEmpty.classList.add("hidden");
            }
            if (resumeMeta) {
                resumeMeta.classList.remove("hidden");
            }
            byId("resume-file-name").textContent = detail.resume.file_name || "resume";
            byId("resume-file-size").textContent = formatBytes(detail.resume.file_size);
            byId("resume-mime-type").textContent = detail.resume.mime_type || "—";
            byId("resume-hash").textContent = detail.resume.resume_hash
                ? String(detail.resume.resume_hash).slice(0, 16) + "..."
                : "—";
            byId("detail-resume-preview").textContent =
                detail.resume.raw_resume_text_preview || "No text preview available.";
        } else {
            if (resumeEmpty) {
                resumeEmpty.classList.remove("hidden");
            }
            if (resumeMeta) {
                resumeMeta.classList.add("hidden");
            }
        }
    }

    async function loadCandidates() {
        var loadingEl = byId("pipeline-loading");
        var errorEl = byId("pipeline-error");
        var statusFilter = byId("filter-status") ? byId("filter-status").value : "";
        var sortBy = byId("sort-by") ? byId("sort-by").value : "match_score";
        var descending = byId("sort-direction") ? byId("sort-direction").value : "true";

        if (loadingEl) {
            loadingEl.classList.remove("hidden");
        }
        hideBanner(errorEl);

        var params = new URLSearchParams();
        params.set("limit", "50");
        params.set("skip", "0");
        params.set("sort_by", sortBy);
        params.set("descending", descending);
        if (statusFilter) {
            params.set("status", statusFilter);
        }

        try {
            var res = await window.TalentForgeAPI.get("/api/v1/candidates?" + params.toString());
            var data = res && res.data ? res.data : { items: [], total: 0 };
            state.candidates = Array.isArray(data.items) ? data.items : [];
            state.totalCandidates = typeof data.total === "number" ? data.total : state.candidates.length;
            renderCandidateTable(state.candidates, state.totalCandidates);
        } catch (err) {
            setBanner(errorEl, err.message || "Failed to load ATS candidates.", "error");
        } finally {
            if (loadingEl) {
                loadingEl.classList.add("hidden");
            }
        }
    }

    async function loadCandidateDetail(candidateId) {
        if (!candidateId) {
            return;
        }
        var emptyState = byId("detail-empty-state");
        var loadingEl = byId("detail-loading");
        var errorEl = byId("detail-error");
        var contentEl = byId("detail-content");

        if (emptyState) {
            emptyState.classList.add("hidden");
        }
        if (contentEl) {
            contentEl.classList.add("hidden");
        }
        hideBanner(errorEl);
        if (loadingEl) {
            loadingEl.classList.remove("hidden");
        }

        try {
            var res = await window.TalentForgeAPI.get(
                "/api/v1/candidates/" + encodeURIComponent(String(candidateId))
            );
            renderCandidateDetail(res.data);
            renderCandidateTable(state.candidates, state.totalCandidates);
        } catch (err) {
            if (loadingEl) {
                loadingEl.classList.add("hidden");
            }
            setBanner(errorEl, err.message || "Failed to fetch candidate details.", "error");
        }
    }

    function parseSkillsInput(rawText) {
        if (!rawText) {
            return [];
        }
        var parts = String(rawText).split(",");
        var cleaned = [];
        for (var i = 0; i < parts.length; i += 1) {
            var item = parts[i].trim();
            if (item) {
                cleaned.push(item);
            }
        }
        return cleaned;
    }

    async function handleUploadSubmit(event) {
        event.preventDefault();
        if (state.pendingUpload) {
            return;
        }
        var fileInput = byId("resume-file-input");
        var candIdInput = byId("upload-candidate-id");
        var submitBtn = byId("upload-submit-btn");
        var feedbackEl = byId("upload-feedback");

        hideBanner(feedbackEl);

        if (!fileInput || !fileInput.files || fileInput.files.length === 0) {
            setBanner(feedbackEl, "Please select a PDF or DOCX resume file.", "error");
            return;
        }

        var formData = new FormData();
        formData.append("file", fileInput.files[0]);
        var existingCandId = candIdInput ? candIdInput.value.trim() : "";
        if (existingCandId) {
            formData.append("candidate_id", existingCandId);
        }

        state.pendingUpload = true;
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.textContent = "Uploading & Parsing...";
        }

        try {
            var res = await window.TalentForgeAPI.postForm("/api/v1/candidates/upload-resume", formData);
            var detail = res.data;
            setBanner(
                feedbackEl,
                res.message || "Resume uploaded and parsed successfully.",
                "success"
            );
            fileInput.value = "";
            if (candIdInput) {
                candIdInput.value = "";
            }
            await loadCandidates();
            if (detail && detail.id) {
                renderCandidateDetail(detail);
            }
        } catch (err) {
            setBanner(feedbackEl, err.message || "Resume upload failed.", "error");
        } finally {
            state.pendingUpload = false;
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.textContent = "Upload & Parse Resume";
            }
        }
    }

    async function handleScreenSubmit(event) {
        event.preventDefault();
        if (state.pendingScreen) {
            return;
        }
        var candIdInput = byId("screen-candidate-id");
        var jobTitleInput = byId("screen-job-title");
        var jdTextInput = byId("screen-jd-text");
        var reqSkillsInput = byId("screen-required-skills");
        var prefSkillsInput = byId("screen-preferred-skills");
        var expInput = byId("screen-experience-years");
        var useAiInput = byId("screen-use-ai");
        var submitBtn = byId("screen-submit-btn");
        var feedbackEl = byId("screen-feedback");

        hideBanner(feedbackEl);

        var candidateId = candIdInput ? candIdInput.value.trim() : "";
        if (!candidateId) {
            setBanner(feedbackEl, "Select or enter a candidate ID to screen.", "error");
            return;
        }

        var jobTitle = jobTitleInput ? jobTitleInput.value.trim() : "";
        var jdText = jdTextInput ? jdTextInput.value.trim() : "";
        var reqSkills = parseSkillsInput(reqSkillsInput ? reqSkillsInput.value : "");
        var prefSkills = parseSkillsInput(prefSkillsInput ? prefSkillsInput.value : "");

        if (!jobTitle && !jdText && reqSkills.length === 0) {
            setBanner(
                feedbackEl,
                "Provide a target role title, job description summary, or at least one required skill.",
                "error"
            );
            return;
        }

        var expVal = expInput && expInput.value.trim() !== "" ? Number(expInput.value.trim()) : null;

        var payload = {
            candidate_id: candidateId,
            job_title: jobTitle || null,
            job_description_text: jdText || null,
            required_skills: reqSkills,
            preferred_skills: prefSkills,
            experience_required_years: expVal !== null && !Number.isNaN(expVal) ? expVal : null,
            use_ai_reasoning: useAiInput ? Boolean(useAiInput.checked) : true,
        };

        state.pendingScreen = true;
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.textContent = "Screening...";
        }

        try {
            var res = await window.TalentForgeAPI.postJson("/api/v1/candidates/screen", payload);
            var detail = res.data;
            setBanner(
                feedbackEl,
                res.message || "Candidate screened successfully (Human review required).",
                "success"
            );
            await loadCandidates();
            if (detail) {
                renderCandidateDetail(detail);
            }
        } catch (err) {
            setBanner(feedbackEl, err.message || "Screening request failed.", "error");
        } finally {
            state.pendingScreen = false;
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.textContent = "Run Screening";
            }
        }
    }

    async function handleStatusUpdateSubmit(event) {
        event.preventDefault();
        if (state.pendingStatus) {
            return;
        }
        var statusSelect = byId("detail-status-select");
        var submitBtn = byId("status-update-btn");
        var feedbackEl = byId("status-update-feedback");

        hideBanner(feedbackEl);

        if (!state.selectedCandidateId) {
            setBanner(feedbackEl, "No candidate selected.", "error");
            return;
        }

        var nextStatus = statusSelect ? statusSelect.value : "";
        if (!nextStatus) {
            setBanner(feedbackEl, "Select a valid ATS status.", "error");
            return;
        }

        state.pendingStatus = true;
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.textContent = "Updating...";
        }

        try {
            var url =
                "/api/v1/candidates/" +
                encodeURIComponent(String(state.selectedCandidateId)) +
                "/status";
            var res = await window.TalentForgeAPI.patchJson(url, { status: nextStatus });
            await loadCandidates();
            if (res.data) {
                renderCandidateDetail(res.data);
            }
            setBanner(feedbackEl, res.message || "Candidate status updated.", "success");
        } catch (err) {
            setBanner(feedbackEl, err.message || "Status update failed.", "error");
        } finally {
            state.pendingStatus = false;
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.textContent = "Update Status";
            }
        }
    }

    function bindEvents() {
        var uploadForm = byId("upload-resume-form");
        if (uploadForm) {
            uploadForm.addEventListener("submit", handleUploadSubmit);
        }

        var screenForm = byId("screen-candidate-form");
        if (screenForm) {
            screenForm.addEventListener("submit", handleScreenSubmit);
        }

        var statusForm = byId("status-update-form");
        if (statusForm) {
            statusForm.addEventListener("submit", handleStatusUpdateSubmit);
        }

        var screenSelect = byId("screen-candidate-select");
        if (screenSelect) {
            screenSelect.addEventListener("change", function () {
                if (screenSelect.value) {
                    syncScreenCandidateId(screenSelect.value);
                }
            });
        }

        var clearUploadCandBtn = byId("clear-upload-candidate-btn");
        if (clearUploadCandBtn) {
            clearUploadCandBtn.addEventListener("click", function () {
                var inputEl = byId("upload-candidate-id");
                if (inputEl) {
                    inputEl.value = "";
                }
            });
        }

        var filterStatus = byId("filter-status");
        var sortBy = byId("sort-by");
        var sortDir = byId("sort-direction");
        var refreshBtn = byId("refresh-candidates-btn");

        if (filterStatus) {
            filterStatus.addEventListener("change", loadCandidates);
        }
        if (sortBy) {
            sortBy.addEventListener("change", loadCandidates);
        }
        if (sortDir) {
            sortDir.addEventListener("change", loadCandidates);
        }
        if (refreshBtn) {
            refreshBtn.addEventListener("click", loadCandidates);
        }

        var tbody = byId("candidates-tbody");
        if (tbody) {
            tbody.addEventListener("click", function (event) {
                var target = event.target;
                if (!target || !target.closest) {
                    return;
                }
                var btn = target.closest("button[data-action]");
                if (!btn) {
                    return;
                }
                var action = btn.dataset.action;
                var candId = btn.dataset.candidateId;
                if (!candId) {
                    return;
                }

                if (action === "view-candidate") {
                    syncScreenCandidateId(candId);
                    loadCandidateDetail(candId);
                } else if (action === "replace-resume") {
                    var uploadCandInput = byId("upload-candidate-id");
                    if (uploadCandInput) {
                        uploadCandInput.value = candId;
                    }
                    var fileInput = byId("resume-file-input");
                    if (fileInput) {
                        fileInput.focus();
                    }
                }
            });
        }

        var prefillScreenBtn = byId("detail-prefill-screen-btn");
        if (prefillScreenBtn) {
            prefillScreenBtn.addEventListener("click", function () {
                if (state.selectedCandidateId) {
                    syncScreenCandidateId(state.selectedCandidateId);
                    var jobTitleInput = byId("screen-job-title");
                    if (jobTitleInput) {
                        jobTitleInput.focus();
                    }
                }
            });
        }

        var prefillReplaceBtn = byId("detail-prefill-replace-btn");
        if (prefillReplaceBtn) {
            prefillReplaceBtn.addEventListener("click", function () {
                if (state.selectedCandidateId) {
                    var uploadCandInput = byId("upload-candidate-id");
                    if (uploadCandInput) {
                        uploadCandInput.value = state.selectedCandidateId;
                    }
                    var fileInput = byId("resume-file-input");
                    if (fileInput) {
                        fileInput.focus();
                    }
                }
            });
        }
    }

    document.addEventListener("DOMContentLoaded", function () {
        bindEvents();
        loadCandidates();
    });
})();
