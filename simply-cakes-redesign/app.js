(function () {
  "use strict";

  var STORE = "https://www.simplythecupcake.com";
  var products = window.PRODUCTS || [];

  /* ---------- Product tabs ---------- */
  var CATEGORIES = [
    { id: "holiday",  label: "Christmas",       collection: "christmas-dessert-collection", note: "Limited holiday collection: cupcake boxes, festive cakes and cookie decorating kits." },
    { id: "cupcakes", label: "Cupcakes",        collection: "individual-cupcake-flavors",   note: "Our signature flavours, sold individually. Mix and match your own box." },
    { id: "mini",     label: "Mini cupcakes",   collection: "mini-cupcakes",                note: "Bite-sized and perfect for parties. Please order 48 hours ahead." },
    { id: "cakes",    label: "Cakes",           collection: "quick-order-signature-cakes",  note: "Ready-to-order cakes. Notice time is shown on each cake, from 1 hour to 48 hours." },
    { id: "jars",     label: "Cake jars",       collection: "jars-by-simply-cakes",         note: "Layered cake in a jar, $5.95 each. Easy to share and gift." },
    { id: "macarons", label: "French macarons", collection: "french-macarons",              note: "New this season: raspberry, pistachio, chocolate and sea salt caramel." },
    { id: "nutfree",  label: "Nut-free",        collection: "school-approved-products",     note: "School-approved, nut-free treats for classrooms and events." }
  ];

  var tabsEl = document.getElementById("tabs");
  var gridEl = document.getElementById("grid");
  var noteEl = document.getElementById("tab-note");
  var collectionLink = document.getElementById("collection-link");

  function money(n) {
    return "$" + n.toFixed(2);
  }

  function imageUrl(path, width) {
    return STORE + "/cdn/shop/" + path + "?width=" + width;
  }

  function cardHtml(p) {
    var price = (p.from ? "<small>From </small>" : "") + money(p.price);
    var desc = p.desc ? '<p class="desc">' + escapeHtml(p.desc) + "</p>" : '<p class="desc"></p>';
    return (
      '<a class="card" href="' + STORE + "/products/" + p.handle + '">' +
        '<div class="card-img"><img loading="lazy" decoding="async" width="400" height="400"' +
          ' src="' + imageUrl(p.img, 400) + '"' +
          ' srcset="' + imageUrl(p.img, 300) + " 300w, " + imageUrl(p.img, 400) + " 400w, " + imageUrl(p.img, 600) + ' 600w"' +
          ' sizes="(max-width: 780px) 46vw, 260px"' +
          ' alt="' + escapeHtml(p.title) + '"></div>' +
        '<div class="card-body">' +
          "<h3>" + escapeHtml(p.title) + "</h3>" +
          desc +
          '<div class="row"><span class="price">' + price + '</span><span class="go" aria-hidden="true">Order →</span></div>' +
        "</div>" +
      "</a>"
    );
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function select(id, focus) {
    var cat = CATEGORIES.filter(function (c) { return c.id === id; })[0] || CATEGORIES[0];
    Array.prototype.forEach.call(tabsEl.children, function (btn) {
      var on = btn.dataset.id === cat.id;
      btn.setAttribute("aria-selected", on ? "true" : "false");
      btn.tabIndex = on ? 0 : -1;
      if (on && focus) btn.focus();
    });
    gridEl.setAttribute("aria-labelledby", "tab-" + cat.id);
    noteEl.textContent = cat.note;
    gridEl.innerHTML = products.filter(function (p) { return p.cat === cat.id; }).map(cardHtml).join("");
    collectionLink.href = STORE + "/collections/" + cat.collection;
    collectionLink.textContent = "Shop all " + cat.label;
  }

  CATEGORIES.forEach(function (c) {
    var b = document.createElement("button");
    b.className = "tab";
    b.type = "button";
    b.id = "tab-" + c.id;
    b.dataset.id = c.id;
    b.setAttribute("role", "tab");
    b.setAttribute("aria-controls", "grid");
    b.textContent = c.label;
    b.addEventListener("click", function () { select(c.id); });
    tabsEl.appendChild(b);
  });

  // Arrow keys move between tabs, as screen-reader users expect.
  tabsEl.addEventListener("keydown", function (e) {
    var tabs = Array.prototype.slice.call(tabsEl.children);
    var i = tabs.indexOf(document.activeElement);
    if (i < 0) return;
    var next = null;
    if (e.key === "ArrowRight") next = tabs[(i + 1) % tabs.length];
    if (e.key === "ArrowLeft") next = tabs[(i - 1 + tabs.length) % tabs.length];
    if (e.key === "Home") next = tabs[0];
    if (e.key === "End") next = tabs[tabs.length - 1];
    if (next) { e.preventDefault(); select(next.dataset.id, true); }
  });

  // Show the Christmas collection in Nov–Dec, signature cupcakes otherwise.
  var month = new Date().getMonth();
  select(month >= 10 ? "holiday" : "cupcakes");

  /* ---------- Opening hours, in bakery (Pacific) time ---------- */
  var HOURS = { 0: [10, 17], 1: [9, 17], 2: [7, 17], 3: [7, 17], 4: [7, 17], 5: [7, 17], 6: [7, 17] };
  var DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

  function bakeryNow() {
    var parts = new Intl.DateTimeFormat("en-US", {
      timeZone: "America/Los_Angeles", weekday: "short", hour: "numeric", minute: "numeric", hour12: false
    }).formatToParts(new Date());
    var get = function (t) { return parts.filter(function (p) { return p.type === t; })[0].value; };
    var day = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].indexOf(get("weekday"));
    return { day: day, mins: (parseInt(get("hour"), 10) % 24) * 60 + parseInt(get("minute"), 10) };
  }

  function fmt(h) {
    var suffix = h >= 12 ? "pm" : "am";
    return (h % 12 || 12) + suffix;
  }

  function updateHours() {
    var now = bakeryNow();
    var today = HOURS[now.day];
    var open = now.mins >= today[0] * 60 && now.mins < today[1] * 60;
    var msg;
    if (open) {
      msg = "Open now · until " + fmt(today[1]);
    } else if (now.mins < today[0] * 60) {
      msg = "Closed · opens today at " + fmt(today[0]);
    } else {
      var t = (now.day + 1) % 7;
      msg = "Closed · opens " + DAYS[t] + " at " + fmt(HOURS[t][0]);
    }

    var badge = document.getElementById("open-badge");
    badge.textContent = open ? "Open now" : "Closed";
    badge.classList.toggle("closed", !open);

    var status = document.getElementById("hero-status");
    status.innerHTML = '<span class="dot' + (open ? "" : " closed") + '" aria-hidden="true"></span>' + msg;

    document.querySelectorAll("#hours tr").forEach(function (tr) {
      tr.classList.toggle("today", tr.dataset.days.split(",").indexOf(String(now.day)) !== -1);
    });
  }
  updateHours();
  setInterval(updateHours, 60 * 1000);

  /* ---------- Delivery area ---------- */
  var AREA = ["Costa Mesa", "Dana Point", "Irvine", "Ladera Ranch", "Laguna Beach", "Laguna Hills", "Laguna Niguel",
              "Lake Forest", "Mission Viejo", "Newport Beach", "San Clemente", "San Juan Capistrano"];
  document.getElementById("area").innerHTML = AREA.map(function (city) {
    var slug = city.toLowerCase().replace(/\s+/g, "-");
    return '<li><a href="' + STORE + "/pages/" + slug + '-bakery">' + city + "</a></li>";
  }).join("");

  /* ---------- Mobile menu ---------- */
  var toggle = document.querySelector(".menu-toggle");
  var nav = document.getElementById("site-nav");
  toggle.addEventListener("click", function () {
    var open = nav.classList.toggle("open");
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
  });
  nav.addEventListener("click", function (e) {
    if (e.target.closest("a") && nav.classList.contains("open")) {
      nav.classList.remove("open");
      toggle.setAttribute("aria-expanded", "false");
    }
  });
})();
