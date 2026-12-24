(function () {
  "use strict";

  if (window.__clickstreamSdk) {
    return;
  }

  var DEFAULTS = {
    endpoint: "https://clickstream-attention-api.onrender.com/api/ingest",
    flushMs: 10000,
    respectDnt: true,
    sections: "hero,features,pricing,testimonials,faq,checkout",
  };
  var MAX_QUEUE = 2000;
  var MAX_BATCH = 150;
  var MIN_DWELL_MS = 250;
  var IDLE_MS = 5000;
  var VELOCITY_WINDOW_MS = 5000;
  var RAGE_CLICKS = 3;
  var RAGE_WINDOW_MS = 1000;
  var SCROLL_STEP = 10;
  var SNIPPET_CHARS = 60;
  var SNIPPET_TAGS = { a: 1, button: 1, h1: 1, h2: 1, h3: 1, label: 1, summary: 1 };
  var FIELD_TAGS = { input: 1, textarea: 1, select: 1 };
  var SENSITIVE_INPUT_TYPES = { password: 1, email: 1, tel: 1 };
  var SENSITIVE_NAME = /card|cvv|cvc|iban|expir|ssn|passw|secret|token/i;

  var inExtension = typeof chrome !== "undefined" && !!chrome.runtime && !!chrome.runtime.id;
  var script = document.currentScript;
  var settings = Object.assign({}, DEFAULTS, window.ClickstreamConfig || {}, readDataset(script));

  if (inExtension && chrome.storage && chrome.storage.sync) {
    chrome.storage.sync.get({ endpoint: settings.endpoint }, function (stored) {
      settings.endpoint = stored.endpoint;
      start();
    });
  } else {
    start();
  }

  function readDataset(tag) {
    var data = (tag && tag.dataset) || {};
    var out = {};
    if (data.endpoint) out.endpoint = data.endpoint;
    if (data.flushMs) out.flushMs = Math.max(2000, Number(data.flushMs) || DEFAULTS.flushMs);
    if (data.respectDnt) out.respectDnt = data.respectDnt !== "false";
    if (data.sections) out.sections = data.sections;
    return out;
  }

  function start() {
    var dntOn = navigator.doNotTrack === "1" || navigator.globalPrivacyControl === true;
    if (settings.respectDnt !== false && dntOn) {
      return;
    }

    var knownSections = {};
    String(settings.sections)
      .split(",")
      .forEach(function (name) {
        if (name.trim()) knownSections[name.trim().toLowerCase()] = true;
      });

    var queue = [];
    var enabled = true;
    var sid = readSessionId();

    var dwell = { section: null, since: 0 };
    var lastActivity = Date.now();
    var lastPoint = { x: 0, y: 0 };
    var motion = { distance: 0, movingMs: 0, lastX: null, lastY: null, lastTs: 0, windowStart: Date.now() };
    var scrollState = { max: 0, lastCheck: 0 };
    var clicks = { el: null, times: [], flagged: false };
    var focused = null;
    var touchedForms = new Set();
    var keyCount = 0;
    var keySection = null;
    var lastSelectionLength = 0;
    var selectionTimer = null;

    function readSessionId() {
      try {
        var stored = sessionStorage.getItem("cs_sid");
        if (stored) return stored;
      } catch (error) {
        stored = null;
      }
      var fresh = "s_" + (window.crypto && crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2) + Date.now().toString(36));
      try {
        sessionStorage.setItem("cs_sid", fresh);
      } catch (error) {
        return fresh;
      }
      return fresh;
    }

    function emit(type, fields) {
      if (!enabled) return;
      var event = { session_id: sid, event_type: type, timestamp_ms: (fields && fields.ts) || Date.now() };
      var keys = ["section", "tag", "css_selector", "text_snippet", "x", "y", "value", "is_conversion"];
      keys.forEach(function (key) {
        if (fields && fields[key] !== undefined && fields[key] !== null) event[key] = fields[key];
      });
      queue.push(event);
      if (queue.length > MAX_QUEUE) queue.splice(0, queue.length - MAX_QUEUE);
    }

    function cleanToken(value) {
      return String(value).replace(/[^\w-]/g, "").slice(0, 40);
    }

    function selectorFor(el) {
      var parts = [];
      var node = el;
      for (var depth = 0; node && node.nodeType === 1 && depth < 3; depth += 1) {
        var part = node.tagName.toLowerCase();
        if (node.id) {
          parts.unshift(part + "#" + cleanToken(node.id));
          break;
        }
        var classes = (node.getAttribute("class") || "").split(/\s+/).filter(Boolean).slice(0, 2).map(cleanToken);
        if (classes.length) part += "." + classes.join(".");
        parts.unshift(part);
        node = node.parentElement;
      }
      return parts.join(" > ").slice(0, 200);
    }

    function sectionOf(el) {
      var node = el;
      while (node && node.nodeType === 1) {
        var explicit = node.getAttribute("data-cs-section");
        if (explicit) return explicit.trim().toLowerCase().slice(0, 40);
        var id = node.id && node.id.toLowerCase();
        if (id && knownSections[id]) return id;
        node = node.parentElement;
      }
      return null;
    }

    function isIgnored(el) {
      return !!(el && el.closest && el.closest("[data-cs-ignore]"));
    }

    function isField(el) {
      return !!el && !!el.tagName && !!FIELD_TAGS[el.tagName.toLowerCase()];
    }

    function isSensitive(el) {
      if (!isField(el)) return false;
      var type = (el.getAttribute("type") || "").toLowerCase();
      var autocomplete = (el.getAttribute("autocomplete") || "").toLowerCase();
      var label = (el.getAttribute("name") || "") + " " + (el.id || "");
      return !!SENSITIVE_INPUT_TYPES[type] || autocomplete.indexOf("cc-") === 0 || SENSITIVE_NAME.test(label);
    }

    function snippetFor(el) {
      var tag = el.tagName.toLowerCase();
      var interactive = SNIPPET_TAGS[tag] || el.getAttribute("role") === "button";
      if (!interactive || isField(el) || isIgnored(el)) return null;
      var text = (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
      return text ? text.slice(0, SNIPPET_CHARS) : null;
    }

    function describe(el) {
      return {
        tag: el.tagName.toLowerCase(),
        css_selector: selectorFor(el),
        text_snippet: snippetFor(el),
        section: sectionOf(el),
      };
    }

    function withFields(base, extra) {
      return Object.assign({}, base, extra);
    }

    function closeDwell(endTs) {
      if (dwell.section && endTs - dwell.since >= MIN_DWELL_MS) {
        emit("hover_dwell", { section: dwell.section, tag: "section", value: endTs - dwell.since, ts: endTs });
      }
      dwell.section = null;
    }

    function enterSection(section, ts) {
      if (section === dwell.section) return;
      closeDwell(ts);
      if (section) {
        dwell.section = section;
        dwell.since = ts;
      }
    }

    function onPointerMove(event) {
      var ts = Date.now();
      lastActivity = ts;
      lastPoint = { x: event.clientX, y: event.clientY };
      enterSection(event.target && event.target.nodeType === 1 ? sectionOf(event.target) : null, ts);

      if (motion.lastX !== null) {
        motion.distance += Math.hypot(event.clientX - motion.lastX, event.clientY - motion.lastY);
        motion.movingMs += Math.min(ts - motion.lastTs, 100);
      }
      motion.lastX = event.clientX;
      motion.lastY = event.clientY;
      motion.lastTs = ts;
    }

    function flushMotion(ts) {
      if (motion.movingMs >= 200) {
        emit("mouse_velocity", {
          section: dwell.section,
          value: Math.round((motion.distance / (motion.movingMs / 1000)) * 10) / 10,
          ts: ts,
        });
      }
      motion.distance = 0;
      motion.movingMs = 0;
      motion.lastX = null;
      motion.windowStart = ts;
    }

    function scrollPercent() {
      var root = document.documentElement;
      var total = Math.max(root.scrollHeight, document.body ? document.body.scrollHeight : 0);
      if (!total) return 0;
      var seen = (window.pageYOffset || root.scrollTop || 0) + window.innerHeight;
      return Math.min(100, Math.round((seen / total) * 1000) / 10);
    }

    function onScroll() {
      var ts = Date.now();
      if (ts - scrollState.lastCheck < 200) return;
      scrollState.lastCheck = ts;
      lastActivity = ts;

      var under = document.elementFromPoint(lastPoint.x, lastPoint.y);
      if (under) enterSection(sectionOf(under), ts);

      var percent = scrollPercent();
      var reachedBottom = percent >= 100 && scrollState.max < 100;
      if (percent >= scrollState.max + SCROLL_STEP || reachedBottom) {
        scrollState.max = percent;
        emit("scroll_depth", { section: dwell.section, value: percent, ts: ts });
      }
    }

    function onClick(event) {
      var el = event.target;
      if (!el || el.nodeType !== 1 || isIgnored(el)) return;
      var ts = Date.now();
      var meta = describe(el);
      var conversion = !!el.closest("[data-cs-conversion]");
      emit("click", withFields(meta, { x: event.clientX, y: event.clientY, is_conversion: conversion, ts: ts }));
      detectRage(el, meta, ts);
    }

    function detectRage(el, meta, ts) {
      if (clicks.el !== el) {
        clicks.el = el;
        clicks.times = [];
        clicks.flagged = false;
      }
      clicks.times = clicks.times.filter(function (t) {
        return ts - t <= RAGE_WINDOW_MS;
      });
      clicks.times.push(ts);
      if (clicks.times.length < RAGE_CLICKS) {
        clicks.flagged = false;
        return;
      }
      if (!clicks.flagged) {
        clicks.flagged = true;
        emit("rage_click", withFields(meta, { value: clicks.times.length, ts: ts }));
      }
    }

    function onSimple(type) {
      return function (event) {
        var el = event.target;
        if (!el || el.nodeType !== 1 || isIgnored(el)) return;
        emit(type, withFields(describe(el), { x: event.clientX, y: event.clientY }));
      };
    }

    function onClipboard(value) {
      return function (event) {
        var el = event.target;
        if (!el || el.nodeType !== 1 || isIgnored(el) || isSensitive(el)) return;
        emit("copy_paste", { section: sectionOf(el), tag: el.tagName.toLowerCase(), value: value });
      };
    }

    function onSelectionChange() {
      clearTimeout(selectionTimer);
      selectionTimer = setTimeout(function () {
        var active = document.activeElement;
        var selection = window.getSelection && window.getSelection();
        if (!selection || isField(active)) return;
        var length = selection.toString().length;
        if (length > 0 && length !== lastSelectionLength) {
          var anchor = selection.anchorNode && (selection.anchorNode.nodeType === 1 ? selection.anchorNode : selection.anchorNode.parentElement);
          emit("text_select", { section: anchor ? sectionOf(anchor) : null, value: length });
        }
        lastSelectionLength = length;
      }, 400);
    }

    function onFocusIn(event) {
      var el = event.target;
      if (!isField(el) || isIgnored(el)) return;
      focused = { el: el, since: Date.now() };
      touchedForms.add(el.form || document);
    }

    function onFocusOut(event) {
      var el = event.target;
      if (!focused || focused.el !== el) return;
      var ts = Date.now();
      emit("form_focus", { section: sectionOf(el), tag: el.tagName.toLowerCase(), value: ts - focused.since, ts: ts });
      focused = null;
    }

    function onSubmit(event) {
      touchedForms.delete(event.target);
      touchedForms.delete(document);
    }

    function onKeyDown(event) {
      var el = event.target;
      if (!el || el.nodeType !== 1 || isIgnored(el) || isSensitive(el)) return;
      if (isField(el) || el.isContentEditable) {
        keyCount += 1;
        keySection = sectionOf(el);
      }
    }

    function emitKeys() {
      if (keyCount > 0) {
        emit("key_activity", { section: keySection, tag: "input", value: keyCount });
        keyCount = 0;
      }
    }

    function emitAbandons() {
      touchedForms.forEach(function (form) {
        var section = form === document ? dwell.section : sectionOf(form);
        emit("form_abandon", { section: section, tag: "form", value: 1 });
      });
      touchedForms.clear();
    }

    function onVisibility() {
      var ts = Date.now();
      var hidden = document.visibilityState === "hidden";
      emit("tab_visibility", { value: hidden ? 0 : 1, ts: ts });
      if (hidden) {
        closeDwell(Math.min(ts, lastActivity + IDLE_MS));
        flush(true);
      } else {
        lastActivity = ts;
      }
    }

    function onPageHide() {
      closeDwell(Math.min(Date.now(), lastActivity + IDLE_MS));
      emitAbandons();
      flush(true);
    }

    function tick() {
      var ts = Date.now();
      if (dwell.section && ts - lastActivity > IDLE_MS) {
        closeDwell(lastActivity + IDLE_MS);
      }
      if (ts - motion.windowStart >= VELOCITY_WINDOW_MS) {
        flushMotion(ts);
      }
    }

    function requeue(batch) {
      queue = batch.concat(queue).slice(-MAX_QUEUE);
    }

    function send(batch, useBeacon) {
      var body = JSON.stringify({ events: batch });

      if (inExtension) {
        try {
          chrome.runtime.sendMessage({ type: "clickstream:send", endpoint: settings.endpoint, body: body }, function (reply) {
            if (chrome.runtime.lastError || !reply || reply.retry) requeue(batch);
          });
        } catch (error) {
          requeue(batch);
        }
        return;
      }

      // text/plain is a CORS-safelisted type, so neither path triggers a preflight request.
      if (useBeacon && navigator.sendBeacon) {
        var queued = navigator.sendBeacon(settings.endpoint, new Blob([body], { type: "text/plain;charset=UTF-8" }));
        if (queued) return;
      }
      fetch(settings.endpoint, {
        method: "POST",
        headers: { "Content-Type": "text/plain;charset=UTF-8" },
        body: body,
        keepalive: body.length < 60000,
        credentials: "omit",
      })
        .then(function (response) {
          if (response.status >= 500) requeue(batch);
        })
        .catch(function () {
          requeue(batch);
        });
    }

    function flush(useBeacon) {
      emitKeys();
      while (queue.length) {
        send(queue.splice(0, MAX_BATCH), useBeacon);
      }
    }

    var listeners = [
      ["pointermove", onPointerMove, { passive: true, capture: true }],
      ["scroll", onScroll, { passive: true, capture: true }],
      ["click", onClick, true],
      ["dblclick", onSimple("dblclick"), true],
      ["contextmenu", onSimple("contextmenu"), true],
      ["copy", onClipboard(1), true],
      ["cut", onClipboard(1), true],
      ["paste", onClipboard(2), true],
      ["selectionchange", onSelectionChange, false],
      ["focusin", onFocusIn, true],
      ["focusout", onFocusOut, true],
      ["submit", onSubmit, true],
      ["keydown", onKeyDown, true],
      ["visibilitychange", onVisibility, false],
    ];
    listeners.forEach(function (entry) {
      document.addEventListener(entry[0], entry[1], entry[2]);
    });
    window.addEventListener("pagehide", onPageHide);

    var tickTimer = setInterval(tick, 1000);
    var flushTimer = setInterval(function () {
      flush(false);
    }, settings.flushMs);

    window.__clickstreamSdk = {
      sessionId: sid,
      flush: function () {
        flush(false);
      },
      stop: function () {
        enabled = false;
        clearInterval(tickTimer);
        clearInterval(flushTimer);
        listeners.forEach(function (entry) {
          document.removeEventListener(entry[0], entry[1], entry[2]);
        });
        window.removeEventListener("pagehide", onPageHide);
      },
    };
    window.Clickstream = window.__clickstreamSdk;

    onScroll();
  }
})();
