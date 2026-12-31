(function () {
    "use strict";

    var MAX_FILE_BYTES = 10 * 1024 * 1024;
    var ALLOWED_EXTENSIONS = [".pdf", ".docx"];
    var MAX_CHAT_EXCHANGES = 20;

    var DOC_STATUS_CLASSES = {
        indexed: "bg-emerald-50 text-emerald-700 border border-emerald-200",
        uploaded: "bg-amber-50 text-amber-800 border border-amber-200",
        failed: "bg-rose-50 text-rose-700 border border-rose-200",
        archived: "bg-slate-100 text-slate-600 border border-slate-200",
    };

    var state = {
        documents: [],
        totalDocuments: 0,
        selectedDocumentId: null,
        pendingDeleteId: null,
        deleteTriggerEl: null,
        pendingUpload: false,
        pendingChat: false,
        pendingDelete: false,
        pendingDetail: false,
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
        } else if (tone === "warning") {
            el.classList.add("border-amber-200", "bg-amber-50", "text-amber-800");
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

    function formatBytes(bytes) {
        if (bytes === null || bytes === undefined || Number.isNaN(Number(bytes))) {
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

    function formatConfidence(score) {
        if (score === null || score === undefined || Number.isNaN(Number(score))) {
            return null;
        }
        return Math.round(Number(score) * 100) + "%";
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

    function createBadge(text, extraClass) {
        var span = document.createElement("span");
        span.className =
            "inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold " +
            (extraClass || "bg-slate-100 text-slate-700 border border-slate-200");
        span.textContent = text;
        return span;
    }

    function createStatusPill(statusValue) {
        var normalized = String(statusValue || "uploaded").toLowerCase();
        var cls = DOC_STATUS_CLASSES[normalized] || DOC_STATUS_CLASSES.uploaded;
        return createBadge(normalized, "capitalize " + cls);
    }

    function validateUploadFileClientSide(file) {
        if (!file) {
            return "Please choose a PDF or DOCX policy file.";
        }
        var nameLower = String(file.name || "").toLowerCase();
        var validExt = ALLOWED_EXTENSIONS.some(function (ext) {
            return nameLower.endsWith(ext);
        });
        if (!validExt) {
            return "Only .pdf and .docx files are supported.";
        }
        if (file.size === 0) {
            return "The selected file is empty.";
        }
        if (file.size > MAX_FILE_BYTES) {
            return "File exceeds the 10 MB maximum upload limit.";
        }
        return null;
    }

    function populateChatDocumentFilter(items) {
        var selectEl = byId("chat-document-filter");
        if (!selectEl) {
            return;
        }
        var previousValue = selectEl.value || "";
        var options = [];

        var allOpt = document.createElement("option");
        allOpt.value = "";
        allOpt.textContent = "All Indexed Documents";
        options.push(allOpt);

        for (var i = 0; i < items.length; i += 1) {
            var doc = items[i];
            if (String(doc.status || "").toLowerCase() !== "indexed") {
                continue;
            }
            var opt = document.createElement("option");
            opt.value = String(doc.id);
            opt.textContent = String(doc.name || doc.file_name || doc.id);
            options.push(opt);
        }

        selectEl.replaceChildren.apply(selectEl, options);
        if (previousValue) {
            selectEl.value = previousValue;
        }
    }

    function renderDocumentsTable(items, total) {
        var tbody = byId("policy-docs-tbody");
        var tableWrap = byId("policy-docs-table-wrapper");
        var emptyEl = byId("docs-empty");
        var totalBadge = byId("docs-total-badge");

        if (totalBadge) {
            totalBadge.textContent = String(total);
        }
        if (!tbody || !tableWrap || !emptyEl) {
            return;
        }

        if (!items || items.length === 0) {
            tbody.replaceChildren();
            tableWrap.classList.add("hidden");
            emptyEl.classList.remove("hidden");
            return;
        }

        emptyEl.classList.add("hidden");
        tableWrap.classList.remove("hidden");

        var rows = [];
        for (var i = 0; i < items.length; i += 1) {
            var doc = items[i];
            var tr = document.createElement("tr");
            tr.className = "hover:bg-slate-50/75";

            // Name + filename
            var tdName = document.createElement("td");
            tdName.className = "px-4 py-3";
            var nameTitle = document.createElement("p");
            nameTitle.className = "font-medium text-slate-900";
            nameTitle.textContent = String(doc.name || doc.file_name || "Untitled Policy");
            var fileMeta = document.createElement("p");
            fileMeta.className = "text-xs text-slate-500";
            fileMeta.textContent = String(doc.file_name || "");
            tdName.appendChild(nameTitle);
            tdName.appendChild(fileMeta);
            tr.appendChild(tdName);

            // Category
            var tdCat = document.createElement("td");
            tdCat.className = "px-4 py-3 text-xs text-slate-700";
            tdCat.textContent = doc.category ? String(doc.category) : "General";
            tr.appendChild(tdCat);

            // Status
            var tdStatus = document.createElement("td");
            tdStatus.className = "px-4 py-3";
            tdStatus.appendChild(createStatusPill(doc.status));
            tr.appendChild(tdStatus);

            // Chunks
            var tdChunks = document.createElement("td");
            tdChunks.className = "px-4 py-3 text-xs text-slate-700 font-medium";
            tdChunks.textContent = String(doc.chunk_count ?? 0);
            tr.appendChild(tdChunks);

            // Size
            var tdSize = document.createElement("td");
            tdSize.className = "px-4 py-3 text-xs text-slate-600";
            tdSize.textContent = formatBytes(doc.file_size);
            tr.appendChild(tdSize);

            // Updated
            var tdUpdated = document.createElement("td");
            tdUpdated.className = "px-4 py-3 text-xs text-slate-500";
            tdUpdated.textContent = formatTimestamp(doc.updated_at);
            tr.appendChild(tdUpdated);

            // Actions
            var tdActions = document.createElement("td");
            tdActions.className = "px-4 py-3 text-right whitespace-nowrap space-x-2";

            var viewBtn = document.createElement("button");
            viewBtn.type = "button";
            viewBtn.className =
                "rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50";
            viewBtn.textContent = "View Chunks";
            viewBtn.addEventListener(
                "click",
                (function (docId) {
                    return function () {
                        handleViewDocument(docId);
                    };
                })(doc.id)
            );

            var delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className =
                "rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-100";
            delBtn.textContent = "Delete";
            delBtn.addEventListener(
                "click",
                (function (targetDoc) {
                    return function () {
                        openDeleteConfirm(targetDoc);
                    };
                })(doc)
            );

            tdActions.appendChild(viewBtn);
            tdActions.appendChild(delBtn);
            tr.appendChild(tdActions);

            rows.push(tr);
        }

        tbody.replaceChildren.apply(tbody, rows);
    }

    async function loadDocuments() {
        var loadingEl = byId("docs-loading");
        var feedbackEl = byId("docs-feedback");
        var catSelect = byId("doc-filter-category");
        var statusSelect = byId("doc-filter-status");

        hideBanner(feedbackEl);
        if (loadingEl) {
            loadingEl.classList.remove("hidden");
        }

        var params = new URLSearchParams({ skip: "0", limit: "20" });
        if (catSelect && catSelect.value) {
            params.set("category", catSelect.value);
        }
        if (statusSelect && statusSelect.value) {
            params.set("status", statusSelect.value);
        }

        try {
            var payload = await window.TalentForgeAPI.get(
                "/api/v1/policies?" + params.toString()
            );
            var data = (payload && payload.data) || {};
            var items = Array.isArray(data.items) ? data.items : [];
            var total = typeof data.total === "number" ? data.total : items.length;
            state.documents = items;
            state.totalDocuments = total;
            renderDocumentsTable(items, total);
            populateChatDocumentFilter(items);
        } catch (err) {
            setBanner(
                feedbackEl,
                err && err.message ? err.message : "Failed to load policy documents.",
                "error"
            );
        } finally {
            if (loadingEl) {
                loadingEl.classList.add("hidden");
            }
        }
    }

    function renderDocumentDetail(doc) {
        var panel = byId("doc-detail-panel");
        var titleEl = byId("doc-detail-title");
        var metaEl = byId("doc-detail-meta");
        var chunksEl = byId("doc-detail-chunks");
        if (!panel || !titleEl || !metaEl || !chunksEl) {
            return;
        }

        state.selectedDocumentId = doc.id;
        titleEl.textContent = String(doc.name || doc.file_name || "Policy Document");
        metaEl.textContent =
            "Category: " +
            (doc.category || "General") +
            " · Status: " +
            String(doc.status || "") +
            " · Chunks: " +
            String(doc.chunk_count ?? 0);

        var chunks = Array.isArray(doc.chunks) ? doc.chunks : [];
        if (chunks.length === 0) {
            var emptyP = document.createElement("p");
            emptyP.className = "text-xs text-slate-500";
            emptyP.textContent = "No indexed chunks available for this document.";
            chunksEl.replaceChildren(emptyP);
        } else {
            var nodes = [];
            for (var i = 0; i < chunks.length; i += 1) {
                var chunk = chunks[i];
                var card = document.createElement("div");
                card.className = "rounded-lg border border-slate-200 bg-white p-3 text-xs";

                var header = document.createElement("div");
                header.className = "flex flex-wrap items-center justify-between gap-2 mb-1.5 text-slate-500";

                var leftMeta = document.createElement("span");
                leftMeta.className = "font-semibold text-slate-700";
                var label = "Chunk #" + String(chunk.chunk_index);
                if (chunk.page_number !== null && chunk.page_number !== undefined) {
                    label += " · Page " + String(chunk.page_number);
                }
                if (chunk.section_title) {
                    label += " · " + String(chunk.section_title);
                }
                leftMeta.textContent = label;

                var rightMeta = document.createElement("span");
                rightMeta.textContent =
                    chunk.token_count !== null && chunk.token_count !== undefined
                        ? String(chunk.token_count) + " est. tokens"
                        : "";

                header.appendChild(leftMeta);
                header.appendChild(rightMeta);

                var body = document.createElement("p");
                body.className = "text-slate-700 whitespace-pre-wrap leading-relaxed";
                body.textContent = String(chunk.content || "");

                card.appendChild(header);
                card.appendChild(body);
                nodes.push(card);
            }
            chunksEl.replaceChildren.apply(chunksEl, nodes);
        }

        panel.classList.remove("hidden");
    }

    async function handleViewDocument(documentId) {
        if (state.pendingDetail) {
            return;
        }
        var feedbackEl = byId("docs-feedback");
        hideBanner(feedbackEl);
        state.pendingDetail = true;

        try {
            var payload = await window.TalentForgeAPI.get(
                "/api/v1/policies/" + encodeURIComponent(String(documentId))
            );
            if (payload && payload.data) {
                renderDocumentDetail(payload.data);
            }
        } catch (err) {
            setBanner(
                feedbackEl,
                err && err.message ? err.message : "Unable to load policy document details.",
                "error"
            );
        } finally {
            state.pendingDetail = false;
        }
    }

    function openDeleteConfirm(doc) {
        var panel = byId("delete-confirm-panel");
        var nameEl = byId("delete-confirm-name");
        var cancelBtn = byId("delete-cancel-btn");
        if (!panel || !nameEl) {
            return;
        }
        state.deleteTriggerEl = document.activeElement;
        state.pendingDeleteId = doc.id;
        nameEl.textContent = String(doc.name || doc.file_name || doc.id);
        panel.classList.remove("hidden");
        if (cancelBtn) {
            cancelBtn.focus();
        }
    }

    function closeDeleteConfirm(restoreFocus) {
        var panel = byId("delete-confirm-panel");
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

    async function confirmDeleteDocument() {
        if (!state.pendingDeleteId || state.pendingDelete) {
            return;
        }
        var targetId = state.pendingDeleteId;
        var confirmBtn = byId("delete-confirm-btn");
        var feedbackEl = byId("docs-feedback");

        state.pendingDelete = true;
        if (confirmBtn) {
            confirmBtn.disabled = true;
        }

        try {
            await window.TalentForgeAPI.del(
                "/api/v1/policies/" + encodeURIComponent(String(targetId))
            );
            closeDeleteConfirm(false);
            if (state.selectedDocumentId === targetId) {
                var detailPanel = byId("doc-detail-panel");
                if (detailPanel) {
                    detailPanel.classList.add("hidden");
                }
                state.selectedDocumentId = null;
            }
            await loadDocuments();
            setBanner(feedbackEl, "Policy document soft-deleted successfully.", "success");
        } catch (err) {
            closeDeleteConfirm(true);
            setBanner(
                feedbackEl,
                err && err.message ? err.message : "Failed to delete policy document.",
                "error"
            );
        } finally {
            state.pendingDelete = false;
            if (confirmBtn) {
                confirmBtn.disabled = false;
            }
        }
    }

    async function handleUploadSubmit(event) {
        event.preventDefault();
        if (state.pendingUpload) {
            return;
        }

        var fileInput = byId("policy-file-input");
        var catInput = byId("policy-category-input");
        var descInput = byId("policy-description-input");
        var submitBtn = byId("policy-upload-btn");
        var progressEl = byId("policy-upload-progress");
        var feedbackEl = byId("policy-upload-feedback");

        hideBanner(feedbackEl);

        var file = fileInput && fileInput.files ? fileInput.files[0] : null;
        var validationError = validateUploadFileClientSide(file);
        if (validationError) {
            setBanner(feedbackEl, validationError, "error");
            return;
        }

        var formData = new FormData();
        formData.append("file", file);
        if (catInput && catInput.value.trim()) {
            formData.append("category", catInput.value.trim());
        }
        if (descInput && descInput.value.trim()) {
            formData.append("description", descInput.value.trim());
        }

        state.pendingUpload = true;
        if (submitBtn) {
            submitBtn.disabled = true;
        }
        if (progressEl) {
            progressEl.classList.remove("hidden");
        }

        try {
            var payload = await window.TalentForgeAPI.postForm(
                "/api/v1/policies/upload",
                formData
            );
            var doc = payload && payload.data ? payload.data : {};
            var chunkText =
                doc.chunk_count !== undefined
                    ? " (" + String(doc.chunk_count) + " chunks indexed)"
                    : "";
            setBanner(
                feedbackEl,
                "Uploaded '" +
                    String(doc.name || file.name) +
                    "' — Status: " +
                    String(doc.status || "indexed") +
                    chunkText +
                    ".",
                "success"
            );
            var form = byId("policy-upload-form");
            if (form) {
                form.reset();
            }
            await loadDocuments();
        } catch (err) {
            setBanner(
                feedbackEl,
                err && err.message ? err.message : "Policy upload failed.",
                "error"
            );
        } finally {
            state.pendingUpload = false;
            if (submitBtn) {
                submitBtn.disabled = false;
            }
            if (progressEl) {
                progressEl.classList.add("hidden");
            }
        }
    }

    function createCitationCard(citation) {
        var li = document.createElement("li");
        li.className = "rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs";

        var topRow = document.createElement("div");
        topRow.className = "flex flex-wrap items-center justify-between gap-2 mb-1";

        var title = document.createElement("span");
        title.className = "font-semibold text-slate-800";
        title.textContent = String(
            citation.citation_reference ||
                "[" +
                    String(citation.citation_index || 1) +
                    "] " +
                    String(citation.document_name || "Policy Document")
        );

        var simLabel = formatConfidence(citation.similarity_score);
        if (simLabel !== null) {
            var simBadge = createBadge(
                "Match " + simLabel,
                "bg-indigo-50 text-indigo-700 border border-indigo-200"
            );
            topRow.appendChild(title);
            topRow.appendChild(simBadge);
        } else {
            topRow.appendChild(title);
        }

        var meta = document.createElement("p");
        meta.className = "text-[11px] text-slate-500 mb-1.5";
        var parts = [];
        if (citation.document_category) {
            parts.push("Category: " + String(citation.document_category));
        }
        if (citation.page_number !== null && citation.page_number !== undefined) {
            parts.push("Page " + String(citation.page_number));
        }
        if (citation.section_title) {
            parts.push("Section: " + String(citation.section_title));
        }
        if (citation.chunk_index !== null && citation.chunk_index !== undefined) {
            parts.push("Chunk #" + String(citation.chunk_index));
        }
        meta.textContent = parts.join(" · ");

        li.appendChild(topRow);
        if (parts.length > 0) {
            li.appendChild(meta);
        }

        if (citation.content_preview) {
            var preview = document.createElement("p");
            preview.className = "text-slate-700 leading-relaxed whitespace-pre-wrap";
            preview.textContent = String(citation.content_preview);
            li.appendChild(preview);
        }

        return li;
    }

    function renderChatExchange(data) {
        var thread = byId("chat-thread");
        var emptyEl = byId("chat-empty");
        if (!thread) {
            return;
        }
        if (emptyEl) {
            emptyEl.classList.add("hidden");
        }

        var card = document.createElement("article");
        card.className = "rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3";

        // Question header
        var qBox = document.createElement("div");
        qBox.className = "rounded-lg bg-slate-50 border border-slate-200 px-3 py-2";
        var qLabel = document.createElement("p");
        qLabel.className = "text-[11px] font-semibold uppercase tracking-wider text-slate-500";
        qLabel.textContent = "Question";
        var qText = document.createElement("p");
        qText.className = "text-sm font-medium text-slate-900 mt-0.5";
        qText.textContent = String(data.query || "");
        qBox.appendChild(qLabel);
        qBox.appendChild(qText);
        card.appendChild(qBox);

        // Badges row: confidence, execution mode, cache, human review
        var badgeRow = document.createElement("div");
        badgeRow.className = "flex flex-wrap items-center gap-2";

        var confText = formatConfidence(data.confidence_score);
        if (confText !== null) {
            var confClass =
                Number(data.confidence_score) >= 0.75
                    ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                    : "bg-amber-50 text-amber-800 border border-amber-200";
            badgeRow.appendChild(createBadge("Confidence: " + confText, confClass));
        }

        if (data.execution_mode) {
            badgeRow.appendChild(
                createBadge(
                    String(data.execution_mode),
                    "bg-slate-100 text-slate-700 border border-slate-200"
                )
            );
        }

        if (data.cached === true) {
            badgeRow.appendChild(
                createBadge("Cache Hit", "bg-sky-50 text-sky-700 border border-sky-200")
            );
        }

        if (data.needs_hr_review === true) {
            badgeRow.appendChild(
                createBadge(
                    "Human review required",
                    "bg-amber-50 text-amber-800 border border-amber-300"
                )
            );
        }

        if (data.unanswered === true) {
            badgeRow.appendChild(
                createBadge(
                    "Safe Refusal" +
                        (data.refusal_reason ? " · " + String(data.refusal_reason) : ""),
                    "bg-rose-50 text-rose-700 border border-rose-200"
                )
            );
        }

        card.appendChild(badgeRow);

        // Answer body
        var answerBox = document.createElement("div");
        if (data.unanswered === true) {
            answerBox.className =
                "rounded-lg border border-amber-200 bg-amber-50/70 px-3.5 py-3 text-sm text-amber-950 leading-relaxed whitespace-pre-wrap";
        } else {
            answerBox.className = "text-sm text-slate-800 leading-relaxed whitespace-pre-wrap";
        }
        answerBox.textContent = String(data.answer || "");
        card.appendChild(answerBox);

        // Citations
        var citations = Array.isArray(data.citations) ? data.citations : [];
        if (citations.length > 0) {
            var citWrap = document.createElement("div");
            citWrap.className = "pt-2 border-t border-slate-100";
            var citTitle = document.createElement("p");
            citTitle.className = "text-xs font-semibold text-slate-700 mb-2";
            citTitle.textContent = "Verified Citations (" + String(citations.length) + ")";
            var citList = document.createElement("ul");
            citList.className = "space-y-2";
            for (var i = 0; i < citations.length; i += 1) {
                citList.appendChild(createCitationCard(citations[i]));
            }
            citWrap.appendChild(citTitle);
            citWrap.appendChild(citList);
            card.appendChild(citWrap);
        }

        // Advisory footer
        var footer = document.createElement("p");
        footer.className = "text-[11px] text-slate-400 pt-1 border-t border-slate-100";
        footer.textContent =
            "Advisory response only — human review required before applying policy decisions.";
        card.appendChild(footer);

        // Prepend newest exchange and bound DOM length
        thread.insertBefore(card, thread.firstChild);
        while (thread.children.length > MAX_CHAT_EXCHANGES) {
            thread.removeChild(thread.lastChild);
        }
    }

    async function handleChatSubmit(event) {
        event.preventDefault();
        if (state.pendingChat) {
            return;
        }

        var queryInput = byId("chat-query-input");
        var catFilter = byId("chat-category-filter");
        var docFilter = byId("chat-document-filter");
        var bypassInput = byId("chat-bypass-cache");
        var submitBtn = byId("chat-submit-btn");
        var loadingEl = byId("chat-loading");
        var feedbackEl = byId("chat-feedback");

        hideBanner(feedbackEl);

        var queryText = queryInput ? queryInput.value.trim() : "";
        if (!queryText) {
            setBanner(feedbackEl, "Please enter a policy question.", "error");
            return;
        }
        if (queryText.length > 1000) {
            setBanner(feedbackEl, "Question must be 1000 characters or fewer.", "error");
            return;
        }

        var body = {
            query: queryText,
            bypass_cache: Boolean(bypassInput && bypassInput.checked),
        };
        if (catFilter && catFilter.value) {
            body.category = catFilter.value;
        }
        if (docFilter && docFilter.value) {
            body.document_id = docFilter.value;
        }

        state.pendingChat = true;
        if (submitBtn) {
            submitBtn.disabled = true;
        }
        if (loadingEl) {
            loadingEl.classList.remove("hidden");
        }

        try {
            var payload = await window.TalentForgeAPI.postJson("/api/v1/policies/chat", body);
            if (payload && payload.data) {
                renderChatExchange(payload.data);
                if (queryInput) {
                    queryInput.value = "";
                    updateCharCounter();
                }
                if (payload.data.unanswered === true) {
                    await loadUnansweredQuestions();
                }
            }
        } catch (err) {
            setBanner(
                feedbackEl,
                err && err.message ? err.message : "Failed to process policy question.",
                "error"
            );
        } finally {
            state.pendingChat = false;
            if (submitBtn) {
                submitBtn.disabled = false;
            }
            if (loadingEl) {
                loadingEl.classList.add("hidden");
            }
        }
    }

    function renderUnansweredList(items, total) {
        var listEl = byId("unanswered-list");
        var emptyEl = byId("unanswered-empty");
        var badgeEl = byId("unanswered-total-badge");

        if (badgeEl) {
            badgeEl.textContent = String(total);
        }
        if (!listEl || !emptyEl) {
            return;
        }

        if (!items || items.length === 0) {
            listEl.replaceChildren();
            emptyEl.classList.remove("hidden");
            return;
        }

        emptyEl.classList.add("hidden");
        var nodes = [];
        for (var i = 0; i < items.length; i += 1) {
            var item = items[i];
            var li = document.createElement("li");
            li.className = "py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2";

            var left = document.createElement("div");
            var qP = document.createElement("p");
            qP.className = "text-sm font-medium text-slate-900";
            qP.textContent = String(item.query || "");
            var timeP = document.createElement("p");
            timeP.className = "text-xs text-slate-500 mt-0.5";
            timeP.textContent = "Logged: " + formatTimestamp(item.created_at);
            left.appendChild(qP);
            left.appendChild(timeP);

            li.appendChild(left);
            if (item.refusal_reason) {
                li.appendChild(
                    createBadge(
                        String(item.refusal_reason),
                        "bg-amber-50 text-amber-800 border border-amber-200 self-start sm:self-center"
                    )
                );
            }
            nodes.push(li);
        }
        listEl.replaceChildren.apply(listEl, nodes);
    }

    async function loadUnansweredQuestions() {
        var loadingEl = byId("unanswered-loading");
        var feedbackEl = byId("unanswered-feedback");
        hideBanner(feedbackEl);
        if (loadingEl) {
            loadingEl.classList.remove("hidden");
        }

        try {
            var payload = await window.TalentForgeAPI.get(
                "/api/v1/policies/unanswered?skip=0&limit=20"
            );
            var data = (payload && payload.data) || {};
            var items = Array.isArray(data.items) ? data.items : [];
            var total = typeof data.total === "number" ? data.total : items.length;
            renderUnansweredList(items, total);
        } catch (err) {
            setBanner(
                feedbackEl,
                err && err.message ? err.message : "Failed to load unanswered questions.",
                "error"
            );
        } finally {
            if (loadingEl) {
                loadingEl.classList.add("hidden");
            }
        }
    }

    function updateCharCounter() {
        var input = byId("chat-query-input");
        var counter = byId("chat-char-count");
        if (input && counter) {
            counter.textContent = String(input.value.length) + " / 1000";
        }
    }

    function bindEvents() {
        var uploadForm = byId("policy-upload-form");
        if (uploadForm) {
            uploadForm.addEventListener("submit", handleUploadSubmit);
        }

        var chatForm = byId("policy-chat-form");
        if (chatForm) {
            chatForm.addEventListener("submit", handleChatSubmit);
        }

        var queryInput = byId("chat-query-input");
        if (queryInput) {
            queryInput.addEventListener("input", updateCharCounter);
        }

        var catFilter = byId("doc-filter-category");
        if (catFilter) {
            catFilter.addEventListener("change", loadDocuments);
        }

        var statusFilter = byId("doc-filter-status");
        if (statusFilter) {
            statusFilter.addEventListener("change", loadDocuments);
        }

        var refreshDocsBtn = byId("refresh-docs-btn");
        if (refreshDocsBtn) {
            refreshDocsBtn.addEventListener("click", loadDocuments);
        }

        var refreshUnansweredBtn = byId("refresh-unanswered-btn");
        if (refreshUnansweredBtn) {
            refreshUnansweredBtn.addEventListener("click", loadUnansweredQuestions);
        }

        var detailCloseBtn = byId("doc-detail-close-btn");
        if (detailCloseBtn) {
            detailCloseBtn.addEventListener("click", function () {
                var panel = byId("doc-detail-panel");
                if (panel) {
                    panel.classList.add("hidden");
                }
                state.selectedDocumentId = null;
            });
        }

        var deleteCancelBtn = byId("delete-cancel-btn");
        if (deleteCancelBtn) {
            deleteCancelBtn.addEventListener("click", function () {
                closeDeleteConfirm(true);
            });
        }

        var deletePanel = byId("delete-confirm-panel");
        if (deletePanel) {
            deletePanel.addEventListener("keydown", function (event) {
                if (event.key === "Escape") {
                    event.preventDefault();
                    closeDeleteConfirm(true);
                }
            });
        }

        var deleteConfirmBtn = byId("delete-confirm-btn");
        if (deleteConfirmBtn) {
            deleteConfirmBtn.addEventListener("click", confirmDeleteDocument);
        }
    }

    function init() {
        bindEvents();
        updateCharCounter();
        Promise.all([loadDocuments(), loadUnansweredQuestions()]);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
