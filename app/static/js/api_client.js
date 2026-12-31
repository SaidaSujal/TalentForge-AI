(function (global) {
    "use strict";

    async function parseResponsePayload(response) {
        var contentType = response.headers.get("content-type") || "";
        if (contentType.indexOf("application/json") !== -1) {
            try {
                return await response.json();
            } catch (_err) {
                return null;
            }
        }
        return null;
    }

    function extractErrorMessage(response, payload) {
        if (response.status === 429) {
            if (payload && typeof payload.error === "string" && payload.error.trim()) {
                return payload.error;
            }
            return "Rate limit exceeded. Please wait a moment and try again.";
        }
        if (payload && typeof payload.error === "string" && payload.error.trim()) {
            return payload.error;
        }
        if (payload && typeof payload.detail === "string" && payload.detail.trim()) {
            return payload.detail;
        }
        if (payload && typeof payload.message === "string" && payload.message.trim()) {
            return payload.message;
        }
        return "Request failed (HTTP " + String(response.status) + ").";
    }

    async function request(url, options) {
        var fetchOptions = Object.assign(
            {
                credentials: "same-origin",
                headers: {},
            },
            options || {}
        );

        var response = await fetch(url, fetchOptions);
        var payload = await parseResponsePayload(response);

        if (!response.ok) {
            var err = new Error(extractErrorMessage(response, payload));
            err.status = response.status;
            err.payload = payload;
            throw err;
        }

        if (payload && payload.success === false) {
            var domainErr = new Error(extractErrorMessage(response, payload));
            domainErr.status = response.status;
            domainErr.payload = payload;
            throw domainErr;
        }

        return payload;
    }

    function get(url) {
        return request(url, {
            method: "GET",
            headers: {
                Accept: "application/json",
            },
        });
    }

    function postJson(url, body) {
        return request(url, {
            method: "POST",
            headers: {
                Accept: "application/json",
                "Content-Type": "application/json",
            },
            body: JSON.stringify(body),
        });
    }

    function postForm(url, formData) {
        return request(url, {
            method: "POST",
            headers: {
                Accept: "application/json",
            },
            body: formData,
        });
    }

    function patchJson(url, body) {
        return request(url, {
            method: "PATCH",
            headers: {
                Accept: "application/json",
                "Content-Type": "application/json",
            },
            body: JSON.stringify(body),
        });
    }

    function del(url) {
        return request(url, {
            method: "DELETE",
            headers: {
                Accept: "application/json",
            },
        });
    }

    global.TalentForgeAPI = {
        get: get,
        postJson: postJson,
        postForm: postForm,
        patchJson: patchJson,
        del: del,
    };
})(window);
