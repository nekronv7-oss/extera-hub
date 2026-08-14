(function () {
    var html = document.documentElement;
    var stored = null;
    try { stored = localStorage.getItem("theme"); } catch (e) {}
    if (stored === "dark" || stored === "light") {
        if (html.getAttribute("data-theme") !== stored) {
            html.setAttribute("data-theme", stored);
        }
        document.cookie = "theme=" + encodeURIComponent(stored) + "; path=/; max-age=31536000; SameSite=Lax";
    }

    var toggle = document.getElementById("theme-toggle");
    if (toggle) {
        toggle.addEventListener("click", function () {
            var next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
            html.setAttribute("data-theme", next);
            try { localStorage.setItem("theme", next); } catch (e) {}
            document.cookie = "theme=" + encodeURIComponent(next) + "; path=/; max-age=31536000; SameSite=Lax";
        });
    }

    document.querySelectorAll("select.form-select").forEach(function (sel) {
        if (sel.dataset.cselect) return;
        sel.dataset.cselect = "1";

        var wrap = document.createElement("div");
        wrap.className = "cselect";

        var trig = document.createElement("button");
        trig.type = "button";
        trig.className = "cselect__trigger";
        trig.setAttribute("aria-haspopup", "listbox");
        trig.setAttribute("aria-expanded", "false");
        trig.textContent = sel.options[sel.selectedIndex] ? sel.options[sel.selectedIndex].text : "";

        var list = document.createElement("div");
        list.className = "cselect__list";
        list.setAttribute("role", "listbox");

        Array.prototype.forEach.call(sel.options, function (opt) {
            var item = document.createElement("div");
            item.className = "cselect__item" + (opt.selected ? " cselect__item--selected" : "") + (opt.value === "" ? " cselect__item--empty" : "");
            item.textContent = opt.text;
            item.setAttribute("role", "option");
            item.addEventListener("click", function () {
                sel.value = opt.value;
                sel.dispatchEvent(new Event("change", { bubbles: true }));
                trig.textContent = opt.text;
                Array.prototype.forEach.call(list.children, function (el) {
                    el.classList.remove("cselect__item--selected");
                });
                item.classList.add("cselect__item--selected");
                close();
            });
            list.appendChild(item);
        });

        function open() {
            wrap.classList.add("cselect--open");
            trig.setAttribute("aria-expanded", "true");
        }
        function close() {
            wrap.classList.remove("cselect--open");
            trig.setAttribute("aria-expanded", "false");
        }

        trig.addEventListener("click", function (e) {
            e.stopPropagation();
            wrap.classList.contains("cselect--open") ? close() : open();
        });
        trig.addEventListener("keydown", function (e) {
            if (e.key === "Escape") close();
        });
        document.addEventListener("click", function (e) {
            if (!wrap.contains(e.target)) close();
        });

        sel.style.display = "none";
        sel.parentNode.insertBefore(wrap, sel);
        wrap.appendChild(trig);
        wrap.appendChild(list);
    });

    var cModal = document.getElementById("confirm-modal");
    if (cModal) {
        var cForm = null;
        var cText = document.getElementById("confirm-modal-text");

        function cOpen() { cModal.classList.add("modal--open"); cModal.setAttribute("aria-hidden", "false"); }
        function cClose() {
            cModal.classList.remove("modal--open");
            cModal.setAttribute("aria-hidden", "true");
            cForm = null;
        }

        document.querySelectorAll("[data-confirm-title]").forEach(function (btn) {
            btn.addEventListener("click", function (e) {
                e.preventDefault();
                cForm = btn.closest("form");
                if (cText) cText.textContent = btn.getAttribute("data-confirm-title");
                cOpen();
            });
        });

        var okBtn = cModal.querySelector("[data-confirm-ok]");
        if (okBtn) okBtn.addEventListener("click", function () {
            if (cForm) cForm.submit();
        });

        cModal.querySelectorAll("[data-confirm-close]").forEach(function (el) {
            el.addEventListener("click", cClose);
        });
        document.addEventListener("keydown", function (e) {
            if (e.key === "Escape") cClose();
        });
    }
})();
