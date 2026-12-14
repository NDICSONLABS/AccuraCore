/* Accura finance workspace — progressive enhancement only.
   No bundler, no dependencies. Every behaviour is opt-in via data attributes.
   The server remains authoritative for every amount and every permission.

   Money is handled as BigInt scaled integers at the storage scale (4 decimal
   places, matching NUMERIC(13,4)). Binary floating point is never used. */

(function () {
  "use strict";

  var STORAGE_SCALE = 4;
  var SCALE_FACTOR = 10000n;
  var AMOUNT_PATTERN = /^([+-]?)(\d+)(?:\.(\d*))?$/;

  /* ---------- exact decimal helpers ---------- */

  function parseScaled(raw) {
    if (typeof raw !== "string") {
      return null;
    }
    var text = raw.trim();
    if (text === "") {
      return null;
    }
    var match = AMOUNT_PATTERN.exec(text);
    if (!match) {
      return null;
    }
    var fraction = match[3] || "";
    if (fraction.length > STORAGE_SCALE) {
      /* Refuse rather than silently truncate precision-bearing input. */
      return null;
    }
    var sign = match[1] === "-" ? -1n : 1n;
    var whole = BigInt(match[2]);
    var padded = (fraction + "0000").slice(0, STORAGE_SCALE);
    return sign * (whole * SCALE_FACTOR + BigInt(padded));
  }

  function formatScaled(value, displayScale) {
    var negative = value < 0n;
    var magnitude = negative ? -value : value;
    var divisor = 1n;
    for (var i = STORAGE_SCALE - displayScale; i > 0; i -= 1) {
      divisor *= 10n;
    }
    var reduced = magnitude / divisor;
    if ((magnitude % divisor) * 2n >= divisor) {
      reduced += 1n;
    }
    var text = reduced.toString();
    if (displayScale > 0) {
      while (text.length <= displayScale) {
        text = "0" + text;
      }
      var cut = text.length - displayScale;
      text = text.slice(0, cut) + "." + text.slice(cut);
    }
    return (negative && reduced !== 0n ? "-" : "") + text;
  }

  function displayScaleOf(element) {
    var raw = parseInt(element.getAttribute("data-display-scale") || "2", 10);
    if (isNaN(raw) || raw < 0 || raw > STORAGE_SCALE) {
      return 2;
    }
    return raw;
  }

  /* ---------- live subtotal (preview only; server recomputes) ---------- */

  function bindTotals(group) {
    var output = group.querySelector("[data-total-output]");
    if (!output) {
      return;
    }
    var scale = displayScaleOf(group);

    function recompute() {
      var inputs = group.querySelectorAll("[data-line-amount]");
      var total = 0n;
      for (var i = 0; i < inputs.length; i += 1) {
        var value = parseScaled(inputs[i].value);
        if (value === null) {
          /* An unparseable line makes the subtotal unknown, not wrong. */
          output.textContent = "—";
          output.setAttribute("data-total-state", "incomplete");
          return;
        }
        total += value;
      }
      output.textContent = formatScaled(total, scale);
      output.setAttribute("data-total-state", "complete");
    }

    group.addEventListener("input", function (event) {
      if (event.target && event.target.hasAttribute("data-line-amount")) {
        recompute();
      }
    });
    recompute();
  }

  /* ---------- unsaved-changes guard ---------- */

  var dirtyForms = new Set();

  function bindGuard(form) {
    form.addEventListener("input", function () {
      dirtyForms.add(form);
    });
    form.addEventListener("change", function () {
      dirtyForms.add(form);
    });
    form.addEventListener("submit", function () {
      dirtyForms.delete(form);
    });
  }

  function hasUnsavedWork() {
    return dirtyForms.size > 0;
  }

  /* ---------- context switching ---------- */

  function bindContextSwitch(element) {
    element.addEventListener("click", function (event) {
      if (!hasUnsavedWork()) {
        return;
      }
      var message =
        element.getAttribute("data-confirm-dirty") ||
        "This page has unsaved changes. Switching context will discard them. Continue?";
      if (!window.confirm(message)) {
        event.preventDefault();
      }
    });
  }

  /* ---------- irreversible-action confirmation ---------- */

  function bindConfirm(element) {
    element.addEventListener("click", function (event) {
      var message = element.getAttribute("data-confirm");
      if (message && !window.confirm(message)) {
        event.preventDefault();
        event.stopPropagation();
      }
    });
  }

  /* ---------- row navigation (convenience only) ---------- */

  function bindRow(row) {
    row.addEventListener("click", function (event) {
      var target = event.target;
      if (target.closest("a, button, input, select, textarea, label")) {
        return;
      }
      var selection = window.getSelection();
      if (selection && selection.toString().length > 0) {
        return;
      }
      var href = row.getAttribute("data-href");
      if (href) {
        window.location.assign(href);
      }
    });
  }

  /* ---------- boot ---------- */

  function init() {
    document.querySelectorAll("[data-total-group]").forEach(bindTotals);
    document.querySelectorAll("form[data-guard-unsaved]").forEach(bindGuard);
    document.querySelectorAll("[data-context-switch]").forEach(bindContextSwitch);
    document.querySelectorAll("[data-confirm]").forEach(bindConfirm);
    document.querySelectorAll("tr[data-href]").forEach(bindRow);

    window.addEventListener("beforeunload", function (event) {
      if (hasUnsavedWork()) {
        event.preventDefault();
        event.returnValue = "";
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();