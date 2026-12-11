/* The browse page: search, facets, sorting and paging, all in the browser. */
(function () {
  "use strict";

  var meta = JSON.parse(document.getElementById("ott-meta").textContent);
  var S = meta.strings, LABELS = meta.labels;
  var L = meta.lang === "ta" ? 0 : 1;          // which of a record's two language forms this page shows
  var NONE = "-";                              // facet value for "not stated"
  var PAGE = 40, TOP = 8;
  var FACETS = [
    { key: "subject", field: "j" },
    { key: "date" },
    { key: "institution", field: "n" },
    { key: "degree", field: "d" },
    { key: "language", field: "l" },
    { key: "source", field: "r" }
  ];
  var LISTS = FACETS.filter(function (f) { return f.field; });
  var DEFAULT_SORT = "title_az";
  var collator = new Intl.Collator(meta.lang, { sensitivity: "base", numeric: true, ignorePunctuation: true });

  var rows = [], yearMin = 0, yearMax = 0, totals = {};
  var state = { q: "", sort: DEFAULT_SORT, from: null, to: null, noyear: false, shown: PAGE };
  var sortBeforeSearch = DEFAULT_SORT;
  var expanded = {}, finds = {};
  LISTS.forEach(function (f) { state[f.key] = new Set(); });

  var el = function (id) { return document.getElementById(id); };
  var $q = el("q"), $count = el("count"), $results = el("results"), $facets = el("facets"), $chips = el("chips"),
      $more = el("more"), $sort = el("sort"), $filters = el("filters"), $open = el("filters-open"),
      $apply = el("filters-apply"), $switch = el("language-switch");

  function t(key, values) {
    var text = S[key];
    for (var name in values || {}) text = text.split("{" + name + "}").join(values[name]);
    return text;
  }
  function escapeHtml(text) {
    return String(text).replace(/[&<>"]/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch];
    });
  }
  /* Lower case, and Latin letters without their diacritics, so "Canka" finds "Caṅka". */
  function fold(text) {
    return String(text || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").normalize("NFC");
  }
  function label(facet, value) {
    return value === NONE ? S.not_stated : (LABELS[facet][value] || value);
  }
  function isTamil(text) { return /[஀-௿]/.test(text); }

  /* ---------- data ---------- */

  function prepare(data) {
    rows = data;
    rows.forEach(function (r) {
      r.v = {};
      LISTS.forEach(function (f) {
        var value = r[f.field];
        var list = Array.isArray(value) ? value : (value ? [value] : []);
        r.v[f.key] = list.length ? list : [NONE];
      });
      r.ft = fold(r.t[0] + " \n " + r.t[1]);
      r.fa = fold(r.a[0] + " \n " + r.a[1]);
      r.fr = fold([(r.s || []).join(" "), (r.m || []).join(" "), r.k || "",
        r.v.subject.map(function (v) { return label("subject", v); }).join(" "),
        r.v.institution.map(function (v) { return label("institution", v); }).join(" "), r.y || ""].join(" "));
      if (r.y) { yearMin = yearMin ? Math.min(yearMin, r.y) : r.y; yearMax = Math.max(yearMax, r.y); }
    });
    LISTS.forEach(function (f) { totals[f.key] = countValues(rows, f.key); });
  }
  function countValues(list, key) {
    var counts = {};
    list.forEach(function (r) { r.v[key].forEach(function (v) { counts[v] = (counts[v] || 0) + 1; }); });
    return counts;
  }

  /* ---------- matching ---------- */

  function tokens() { return fold(state.q).split(/\s+/).filter(Boolean); }

  /* The descriptions and tables of contents are long, so they are kept in a
     file of their own and fetched the first time someone searches. Until it
     arrives the search covers the other fields; then the list is drawn again. */
  var full = "none";                           // "none", "loading", "ready" or "failed"
  function loadFulltext() {
    if (full !== "none" || !meta.fulltext) return;
    full = "loading";
    fetch(meta.fulltext).then(function (response) {
      if (!response.ok) throw new Error(response.status);
      return response.json();
    }).then(function (texts) {
      rows.forEach(function (r) { if (texts[r.i]) r.fx = fold(texts[r.i]); });
      full = "ready";
    }).catch(function () {
      full = "failed";
    }).then(function () {
      if (state.q) draw(true);
    });
  }

  /* 0 when the record does not contain every search word; otherwise higher is
     better: a word in the title counts most, then the researcher, then the
     other short fields, then the description and table of contents. */
  function score(r, words, phrase) {
    var total = 0;
    r.deep = false;
    for (var i = 0; i < words.length; i++) {
      var w = words[i];
      if (r.ft.indexOf(w) >= 0) total += 10;
      else if (r.fa.indexOf(w) >= 0) total += 6;
      else if (r.fr.indexOf(w) >= 0) total += 2;
      else if (r.fx && r.fx.indexOf(w) >= 0) { total += 1; r.deep = true; }
      else return 0;
    }
    if (words.length > 1 && r.ft.indexOf(phrase) >= 0) total += 15;
    if (r.ft.indexOf(phrase) === 0 || r.ft.indexOf("\n " + phrase) >= 0) total += 5;
    return total;
  }
  function passesDate(r) {
    if (state.noyear) return !r.y;
    if (state.from === null && state.to === null) return true;
    return !!r.y && (state.from === null || r.y >= state.from) && (state.to === null || r.y <= state.to);
  }
  function passesList(r, key) {
    var chosen = state[key];
    if (!chosen.size) return true;
    return r.v[key].some(function (v) { return chosen.has(v); });
  }
  /* Records matching the search and every facet except `skip` (so a facet's own
     counts show what choosing another of its values would give). */
  function matching(skip, ignoreSearch) {
    var words = ignoreSearch ? [] : tokens(), phrase = words.join(" ");
    return rows.filter(function (r) {
      if (words.length) { r.score = score(r, words, phrase); if (!r.score) return false; }
      if (skip !== "date" && !passesDate(r)) return false;
      for (var i = 0; i < LISTS.length; i++) {
        if (LISTS[i].key !== skip && !passesList(r, LISTS[i].key)) return false;
      }
      return true;
    });
  }
  function sortRows(list) {
    var by = state.sort;
    var title = function (a, b) { return collator.compare(a.t[L], b.t[L]); };
    if (by === "relevance") list.sort(function (a, b) { return b.score - a.score || title(a, b); });
    else if (by === "title_za") list.sort(function (a, b) { return title(b, a); });
    else if (by === "date_new" || by === "date_old") {
      var sign = by === "date_new" ? -1 : 1;
      list.sort(function (a, b) {
        if (!a.y || !b.y) return (a.y ? 0 : 1) - (b.y ? 0 : 1) || title(a, b);   // no year: always last
        return sign * (a.y - b.y) || title(a, b);
      });
    } else list.sort(title);
    return list;
  }

  /* ---------- address ---------- */

  function readAddress() {
    var p = new URLSearchParams(location.search);
    state.q = p.get("q") || "";
    LISTS.forEach(function (f) {
      state[f.key] = new Set((p.get(f.key) || "").split(",").filter(Boolean));
    });
    var from = parseInt(p.get("from"), 10), to = parseInt(p.get("to"), 10);
    state.from = isNaN(from) ? null : from;
    state.to = isNaN(to) ? null : to;
    state.noyear = p.get("noyear") === "1";
    var sort = p.get("sort");
    state.sort = sort && S["sort_" + sort] ? sort : (state.q ? "relevance" : DEFAULT_SORT);
    if (state.sort === "relevance" && !state.q) state.sort = DEFAULT_SORT;
  }
  function writeAddress() {
    var p = new URLSearchParams();
    if (state.q) p.set("q", state.q);
    LISTS.forEach(function (f) { if (state[f.key].size) p.set(f.key, Array.from(state[f.key]).join(",")); });
    if (state.from !== null) p.set("from", state.from);
    if (state.to !== null) p.set("to", state.to);
    if (state.noyear) p.set("noyear", "1");
    if (state.sort !== (state.q ? "relevance" : DEFAULT_SORT)) p.set("sort", state.sort);
    var query = p.toString();
    history.replaceState(null, "", location.pathname + (query ? "?" + query : ""));
    $switch.href = $switch.href.split("?")[0] + (query ? "?" + query : "");
  }

  /* ---------- drawing ---------- */

  function highlight(text, words) {
    var safe = escapeHtml(text);
    if (!words.length) return safe;
    var pattern = words.map(function (w) { return w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }).join("|");
    try { return safe.replace(new RegExp("(" + pattern + ")", "gi"), "<mark>$1</mark>"); } catch (e) { return safe; }
  }
  function drawSort() {
    var options = (state.q ? ["relevance"] : []).concat(["title_az", "title_za", "date_new", "date_old"]);
    $sort.innerHTML = options.map(function (o) {
      return '<option value="' + o + '"' + (o === state.sort ? " selected" : "") + ">" + escapeHtml(S["sort_" + o]) + "</option>";
    }).join("");
  }
  function drawResults(list) {
    var words = tokens();
    var html = list.slice(0, state.shown).map(function (r) {
      var title = r.t[L], second = r.t[1 - L];
      var bits = [];
      bits.push(r.a[L] ? '<span lang="' + (isTamil(r.a[L]) ? "ta" : "en") + '">' + highlight(r.a[L], words) + "</span>"
        : '<span class="absent">' + escapeHtml(S.no_author) + "</span>");
      if (r.n && r.n.length) bits.push(escapeHtml(r.n.map(function (v) { return label("institution", v); }).join(", ")));
      if (r.y) bits.push('<span class="year">' + r.y + "</span>");
      if (r.j && r.j.length) {
        bits.push('<span class="subjects">' + r.j.map(function (v) { return highlight(label("subject", v), words); }).join(", ") + "</span>");
      }
      return '<li class="result"><h2><a href="work/' + r.i + '.html" lang="' + (isTamil(title) ? "ta" : "en") + '">' +
        highlight(title, words) + "</a></h2>" +
        (second && second !== title ? '<p class="result-second" lang="' + (isTamil(second) ? "ta" : "en") + '">' + highlight(second, words) + "</p>" : "") +
        '<p class="result-meta">' + bits.join('<span class="sep" aria-hidden="true"> · </span>') + "</p>" +
        (words.length && r.deep ? '<p class="result-found">' + escapeHtml(S.found_in_fulltext) + "</p>" : "") + "</li>";
    }).join("");
    $results.innerHTML = html;
    var left = list.length - state.shown;
    $more.innerHTML = left > 0
      ? '<p class="showing">' + escapeHtml(t("showing", { shown: state.shown, total: list.length })) + "</p>" +
        '<button type="button" class="primary" id="show-more">' + escapeHtml(t("show_more", { n: Math.min(PAGE, left) })) + "</button>"
      : "";
  }
  function activeFilters() {
    var list = [];
    LISTS.forEach(function (f) {
      state[f.key].forEach(function (v) {
        list.push({ name: label(f.key, v), facet: S["facet_" + f.key], remove: function () { state[f.key].delete(v); } });
      });
    });
    if (state.noyear) list.push({ name: S.year_only_unstated, facet: S.facet_date, remove: function () { state.noyear = false; } });
    else if (state.from !== null || state.to !== null) {
      list.push({
        name: t("year_range", { from: state.from === null ? yearMin : state.from, to: state.to === null ? yearMax : state.to }),
        facet: S.facet_date, remove: function () { state.from = state.to = null; }
      });
    }
    return list;
  }
  function drawChips(filters) {
    $chips.innerHTML = filters.map(function (f, i) {
      return '<button type="button" class="chip" data-chip="' + i + '" aria-label="' + escapeHtml(t("remove_filter", { name: f.name })) + '">' +
        '<span class="chip-facet">' + escapeHtml(f.facet) + "</span> " + escapeHtml(f.name) +
        '<svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true"><path d="M2 2l8 8M10 2l-8 8" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg></button>';
    }).join("") + (filters.length > 1 || (filters.length && state.q)
      ? '<button type="button" class="plain" id="clear-all">' + escapeHtml(S.clear_all) + "</button>" : "");
    $chips.hidden = !filters.length;
  }
  function drawEmpty(filters) {
    var options = [];
    if (state.q) options.push({ text: t("empty_drop_search", { n: matching(null, true).length }), remove: function () { state.q = ""; $q.value = ""; } });
    filters.forEach(function (f) {
      f.remove();                                   // count without this one filter, then put the state back
      var n = matching(null).length;
      readAddress();
      if (n) options.push({ text: t("empty_drop", { name: f.name, n: n }), remove: f.remove });
    });
    empties = options;
    $results.innerHTML = '<li class="empty"><h2>' + escapeHtml(S.empty_title) + "</h2>" +
      (state.q ? "<p>" + escapeHtml(t("empty_search", { q: state.q })) + "</p>" : "") +
      (options.length ? "<p>" + escapeHtml(S.empty_hint) + "</p><ul>" + options.map(function (o, i) {
        return '<li><button type="button" class="plain" data-empty="' + i + '">' + escapeHtml(o.text) + "</button></li>";
      }).join("") + "</ul>" : "") + "</li>";
    $more.innerHTML = "";
  }
  var empties = [], chipFilters = [];

  function drawFacets() {
    var focusId = document.activeElement && $facets.contains(document.activeElement) ? document.activeElement.id : null;
    var caret = focusId && document.activeElement.selectionStart;
    var html = FACETS.map(function (f) {
      return f.key === "date" ? dateFacet() : listFacet(f);
    }).join("");
    $facets.innerHTML = html;
    if (focusId && el(focusId)) {
      el(focusId).focus();
      if (typeof caret === "number" && el(focusId).setSelectionRange) {
        try { el(focusId).setSelectionRange(caret, caret); } catch (e) { /* not a text field */ }
      }
    }
  }
  function listFacet(f) {
    var key = f.key, name = S["facet_" + key];
    var counts = countValues(matching(key), key), chosen = state[key];
    var values = Object.keys(totals[key]).filter(function (v) { return counts[v] || chosen.has(v); });
    values.sort(function (a, b) {
      return (a === NONE) - (b === NONE) || (counts[b] || 0) - (counts[a] || 0) || collator.compare(label(key, a), label(key, b));
    });
    var long = Object.keys(totals[key]).length > 12;
    var find = fold(finds[key] || "");
    if (find) values = values.filter(function (v) { return fold(label(key, v)).indexOf(find) >= 0; });
    var showAll = expanded[key] || find || values.length <= TOP + 2;
    var visible = showAll ? values : values.filter(function (v, i) { return i < TOP || chosen.has(v); });
    var hidden = values.length - visible.length;
    var items = visible.map(function (v) {
      var id = "f-" + key + "-" + v;
      return '<li><label for="' + id + '"><input type="checkbox" id="' + id + '" data-facet="' + key + '" value="' + escapeHtml(v) + '"' +
        (chosen.has(v) ? " checked" : "") + '><span class="value' + (v === NONE ? " absent" : "") + '">' + escapeHtml(label(key, v)) +
        '</span><span class="n">' + (counts[v] || 0) + "</span></label></li>";
    }).join("");
    return '<fieldset class="facet"><legend>' + escapeHtml(name) + "</legend>" +
      (long ? '<input type="search" class="find" id="find-' + key + '" data-find="' + key + '" value="' + escapeHtml(finds[key] || "") +
        '" placeholder="' + escapeHtml(t("facet_find", { name: name })) + '" aria-label="' + escapeHtml(t("facet_find", { name: name })) + '">' : "") +
      "<ul>" + items + "</ul>" +
      (hidden > 0 ? '<button type="button" class="plain" id="more-' + key + '" data-expand="' + key + '" aria-expanded="false">' + escapeHtml(t("facet_more", { n: hidden })) + "</button>"
        : (expanded[key] && values.length > TOP + 2 ? '<button type="button" class="plain" id="more-' + key + '" data-expand="' + key + '" aria-expanded="true">' + escapeHtml(S.facet_less) + "</button>" : "")) +
      "</fieldset>";
  }
  function dateFacet() {
    var pool = matching("date"), perYear = {}, unstated = 0, peak = 1;
    pool.forEach(function (r) { if (r.y) { perYear[r.y] = (perYear[r.y] || 0) + 1; } else unstated++; });
    for (var y = yearMin; y <= yearMax; y++) peak = Math.max(peak, perYear[y] || 0);
    var from = state.from === null ? yearMin : state.from, to = state.to === null ? yearMax : state.to;
    var bars = "";
    for (y = yearMin; y <= yearMax; y++) {
      var n = perYear[y] || 0, inside = !state.noyear && y >= from && y <= to;
      bars += '<span class="bar' + (inside ? " in" : "") + '" data-year="' + y + '" title="' + y + ": " + n +
        '" style="--h:' + (n ? Math.max(4, Math.round(100 * n / peak)) : 0) + '%"></span>';
    }
    var ranged = state.from !== null || state.to !== null;
    return '<fieldset class="facet date"><legend>' + escapeHtml(S.facet_date) + "</legend>" +
      '<div class="chart" aria-hidden="true">' + bars + "</div>" +
      '<div class="chart-ends" aria-hidden="true"><span>' + yearMin + "</span><span>" + yearMax + "</span></div>" +
      '<div class="range"><label for="year-from">' + escapeHtml(S.year_from) + ' <input type="number" inputmode="numeric" id="year-from" min="' + yearMin + '" max="' + yearMax +
      '" value="' + (state.from === null ? "" : state.from) + '" placeholder="' + yearMin + '"></label>' +
      '<label for="year-to">' + escapeHtml(S.year_to) + ' <input type="number" inputmode="numeric" id="year-to" min="' + yearMin + '" max="' + yearMax +
      '" value="' + (state.to === null ? "" : state.to) + '" placeholder="' + yearMax + '"></label></div>' +
      (ranged ? '<button type="button" class="plain" id="year-reset">' + escapeHtml(S.year_reset) + "</button>" : "") +
      '<ul><li><label for="year-none"><input type="checkbox" id="year-none"' + (state.noyear ? " checked" : "") + '><span class="value absent">' +
      escapeHtml(S.year_only_unstated) + '</span><span class="n">' + unstated + "</span></label></li></ul></fieldset>";
  }

  function draw(keepShown) {
    if (!keepShown) state.shown = PAGE;
    if (state.q) loadFulltext();
    var list = sortRows(matching(null));
    var filters = activeFilters();
    chipFilters = filters;
    $count.textContent = list.length === rows.length ? t("count_all", { n: rows.length })
      : (list.length === 1 ? S.count_one + " / " + rows.length : t("count_filtered", { n: list.length, total: rows.length }));
    if (state.q && full === "loading") $count.textContent += " · " + S.fulltext_loading;
    $apply.textContent = t("filters_apply", { n: list.length });
    writeAddress();          // first: the empty state reads the address back to restore the state
    drawSort();
    drawChips(filters);
    drawFacets();
    if (list.length) drawResults(list); else drawEmpty(filters);
    try { sessionStorage.setItem("ott-shown:" + location.search, String(state.shown)); } catch (e) { /* ignore */ }
  }

  /* ---------- events ---------- */

  var timer = null;
  $q.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(function () {
      var had = !!state.q;
      state.q = $q.value.trim();
      if (state.q && !had) { sortBeforeSearch = state.sort; state.sort = "relevance"; }   // relevance only while searching
      if (!state.q && had) state.sort = state.sort === "relevance" ? sortBeforeSearch : state.sort;
      draw();
    }, 140);
  });
  el("search-form").addEventListener("submit", function (event) { event.preventDefault(); $results.focus(); });
  $sort.addEventListener("change", function () { state.sort = $sort.value; draw(); });

  $facets.addEventListener("change", function (event) {
    var target = event.target;
    if (target.dataset.facet) {
      var chosen = state[target.dataset.facet];
      if (target.checked) chosen.add(target.value); else chosen.delete(target.value);
    } else if (target.id === "year-none") {
      state.noyear = target.checked;
      if (state.noyear) state.from = state.to = null;
    } else if (target.id === "year-from" || target.id === "year-to") {
      var value = parseInt(target.value, 10);
      state[target.id === "year-from" ? "from" : "to"] = isNaN(value) ? null : Math.min(yearMax, Math.max(yearMin, value));
      if (state.from !== null && state.to !== null && state.from > state.to) {
        var swap = state.from; state.from = state.to; state.to = swap;
      }
      state.noyear = false;
    } else return;
    draw();
  });
  $facets.addEventListener("input", function (event) {
    if (event.target.dataset.find) { finds[event.target.dataset.find] = event.target.value; drawFacets(); }
  });
  $facets.addEventListener("click", function (event) {
    var target = event.target;
    if (target.dataset.expand) { expanded[target.dataset.expand] = !expanded[target.dataset.expand]; drawFacets(); }
    else if (target.id === "year-reset") { state.from = state.to = null; draw(); }
    else if (target.dataset.year) {          // a bar of the chart: that one year
      state.from = state.to = parseInt(target.dataset.year, 10); state.noyear = false; draw();
    }
  });
  $chips.addEventListener("click", function (event) {
    var chip = event.target.closest("[data-chip]");
    if (chip) { chipFilters[+chip.dataset.chip].remove(); draw(); }
    else if (event.target.id === "clear-all") {
      LISTS.forEach(function (f) { state[f.key].clear(); });
      state.from = state.to = null; state.noyear = false; draw();
    }
  });
  $results.addEventListener("click", function (event) {
    var index = event.target.dataset.empty;
    if (index !== undefined) { empties[+index].remove(); if (!state.q && state.sort === "relevance") state.sort = sortBeforeSearch; draw(); }
  });
  $more.addEventListener("click", function (event) {
    if (event.target.id !== "show-more") return;
    var first = state.shown;
    state.shown += PAGE;
    draw(true);
    var next = $results.children[first];
    if (next) next.querySelector("a").focus();     // keep the keyboard reader where they were
  });

  function setPanel(open) {
    $filters.classList.toggle("open", open);
    document.body.classList.toggle("panel-open", open);
    $open.setAttribute("aria-expanded", String(open));
    (open ? el("filters-close") : $open).focus();
  }
  $open.addEventListener("click", function () { setPanel(true); });
  el("filters-close").addEventListener("click", function () { setPanel(false); });
  $apply.addEventListener("click", function () { setPanel(false); });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && $filters.classList.contains("open")) setPanel(false);
  });
  window.addEventListener("pagehide", function () {
    try { sessionStorage.setItem("ott-scroll:" + location.search, String(window.scrollY)); } catch (e) { /* ignore */ }
  });

  /* ---------- start ---------- */

  $results.tabIndex = -1;
  fetch(meta.data).then(function (response) {
    if (!response.ok) throw new Error(response.status);
    return response.json();
  }).then(function (data) {
    prepare(data);
    readAddress();
    $q.value = state.q;
    var shown = 0, scroll = 0;
    try {
      shown = parseInt(sessionStorage.getItem("ott-shown:" + location.search), 10) || 0;
      scroll = parseInt(sessionStorage.getItem("ott-scroll:" + location.search), 10) || 0;
    } catch (e) { /* ignore */ }
    if (shown > PAGE) state.shown = shown;
    draw(true);
    if (scroll && performance.getEntriesByType("navigation")[0] &&
        performance.getEntriesByType("navigation")[0].type === "back_forward") window.scrollTo(0, scroll);
  }).catch(function () {
    $count.textContent = S.load_error;
  });
})();
