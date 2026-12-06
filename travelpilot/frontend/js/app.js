/**
 * TravelPilot Web UI Controller — Auth Gate + Two-Step AI Tourist Guide
 */
(function () {
  const API = window.TravelPilotAPI;

  const CURRENCY_SYMBOLS = {
    USD: "$",
    INR: "₹",
    EUR: "€",
    GBP: "£",
    JPY: "¥",
    AED: "AED ",
    AUD: "A$",
    CAD: "C$",
    SGD: "S$",
    THB: "฿",
    CHF: "CHF ",
    KRW: "₩",
  };

  const state = {
    user: null,
    gender: "neutral",
    currency: localStorage.getItem("tp_currency") || "USD",
    fxRatesFromUsd: { USD: 1.0, INR: 84.5, EUR: 0.92, GBP: 0.79, JPY: 152.0, AED: 3.6725, AUD: 1.54, CAD: 1.4, SGD: 1.34, THB: 34.5, CHF: 0.88, KRW: 1395.0 },
    fxSource: "loading",
    activePage: "guide",
    guideStep: "place", // 'place' | 'details' | 'workspace'
    placeQuery: "",
    selectedGeo: null,
    activeGuide: null,
    displayCurrency: "USD",
    trips: [],
    chatHistory: [],
  };

  const $ = (id) => document.getElementById(id);

  function escapeHtml(val) {
    if (val === null || val === undefined) return "";
    return String(val)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function formatGuideMarkdown(text) {
    const escaped = escapeHtml(text || "");
    return escaped
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\n/g, "<br>");
  }

  function showToast(message, isError = false) {
    const toast = $("toast");
    if (!toast) return;
    toast.textContent = message;
    toast.className = `toast is-visible ${isError ? "is-error" : "is-ok"}`;
    window.clearTimeout(showToast._timer);
    showToast._timer = window.setTimeout(() => {
      toast.classList.remove("is-visible");
    }, 3800);
  }

  function mapsLink(lat, lon, query) {
    if (lat !== null && lat !== undefined && lon !== null && lon !== undefined) {
      return `https://www.google.com/maps/search/?api=1&query=${lat},${lon}`;
    }
    return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query || "")}`;
  }

  function autoResizeTextarea(el) {
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }

  /* ==================== AUTHENTICATION FLOW ==================== */
  function showAuthScreen() {
    state.user = null;
    $("auth-screen").style.display = "flex";
    $("main-app").style.display = "none";
    $("main-app").classList.remove("is-ready");
  }

  function getFirstName() {
    const raw = state.user?.name || "";
    const first = raw.trim().split(/\s+/)[0];
    return first ? ` ${first}` : "";
  }

  function convertCurrency(amount, fromCode, toCode) {
    const val = Number(amount || 0);
    const src = (fromCode || "USD").toUpperCase();
    const dst = (toCode || "USD").toUpperCase();
    if (src === dst) return val;
    const rates = state.fxRatesFromUsd || { USD: 1.0 };
    const rSrc = src === "USD" ? 1.0 : Number(rates[src] || 1.0);
    const rDst = dst === "USD" ? 1.0 : Number(rates[dst] || 1.0);
    return (val / (rSrc || 1.0)) * rDst;
  }

  function formatMoney(amount, code) {
    const c = (code || "USD").toUpperCase();
    const sym = CURRENCY_SYMBOLS[c] || `${c} `;
    const num = Number(amount || 0);
    const decimals = c === "JPY" || c === "KRW" || c === "INR" || num >= 100 ? 0 : 2;
    return `${sym}${num.toLocaleString(undefined, { maximumFractionDigits: decimals, minimumFractionDigits: decimals })}`;
  }

  async function loadLiveFxRates() {
    try {
      const res = await API.getCurrencyRates("USD");
      if (res && res.rates) {
        state.fxRatesFromUsd = res.rates;
        state.fxSource = res.source || "live";
        updateFxPreview();
      }
    } catch (_err) {
      state.fxSource = "fallback";
      updateFxPreview();
    }
  }

  function updateFxPreview() {
    const el = $("live-fx-preview");
    if (!el) return;
    const amount = Number($("plan-budget")?.value || 0);
    const curr = ($("plan-currency")?.value || "USD").toUpperCase();
    state.currency = curr;
    localStorage.setItem("tp_currency", curr);
    if (!amount || amount <= 0) {
      el.textContent = "Enter a budget to see live multi-currency equivalents.";
      return;
    }
    const samples = ["USD", "INR", "EUR", "GBP", "AED", "JPY"].filter((c) => c !== curr).slice(0, 4);
    const converted = samples.map((c) => `${formatMoney(convertCurrency(amount, curr, c), c)} ${c}`).join(" · ");
    const tag = state.fxSource && state.fxSource !== "fallback" ? "Live FX" : "FX";
    el.textContent = `${tag}: ≈ ${converted}`;
  }

  function getLocalGreeting(placeText, gender) {
    const clean = (placeText || "").trim();
    const shortCity = clean.split(",")[0].trim() || "your destination";
    const lower = clean.toLowerCase();
    const g = gender === "male" || gender === "female" ? gender : "neutral";

    const rules = [
      [["chennai", "madras", "tamil nadu", "pondicherry", "puducherry", "madurai", "ooty", "kodaikanal", "coimbatore"], {
        male: `Vanakkam machi! 🙏 Have a great time in ${shortCity} — Marina breeze & filter kaapi await!`,
        female: `Vanakkam! 🙏 Have a great time in ${shortCity} — coastal vibes & filter kaapi await!`,
        neutral: `Vanakkam! 🙏 Have a great time in ${shortCity}!`,
      }],
      [["mumbai", "bombay", "pune", "lonavala", "maharashtra"], {
        male: `Kya bhidu! 🌊 Aamchi ${shortCity} calling — full bole toh mazaa aayega!`,
        female: `Welcome to ${shortCity}! 🌊 Full bole toh mazaa aayega — Marine Drive vibes await!`,
        neutral: `Kya bhidu! 🌊 Welcome to ${shortCity} — iconic vibes await!`,
      }],
      [["bangalore", "bengaluru"], {
        male: `Namaskara macha! ☕ Namma Bengaluru vibes — epic weather & filter coffee await!`,
        female: `Namaskara! ☕ Welcome to Namma Bengaluru — dreamy weather & cozy cafes await!`,
        neutral: `Namaskara macha! ☕ Welcome to Namma Bengaluru!`,
      }],
      [["mysore", "mysuru", "coorg", "nandi hills", "hampi", "mangalore", "karnataka"], {
        male: `Namaskara macha! 👑 Royal ${shortCity} vibes await!`,
        female: `Namaskara! 👑 Royal ${shortCity} awaits — timeless memories ahead!`,
        neutral: `Namaskara! 👑 Welcome to royal ${shortCity}!`,
      }],
      [["goa", "panaji", "calangute", "anjuna", "palolem"], {
        male: `Susegad vibes only, bro! 🌴 Mog asundi — welcome to ${shortCity}!`,
        female: `Susegad vibes only! 🌴 Mog asundi — golden beaches await in ${shortCity}!`,
        neutral: `Susegad vibes only! 🌴 Mog asundi — welcome to ${shortCity}!`,
      }],
      [["hyderabad", "telangana"], {
        male: `Adaab miya! 🍛 Charminar, Irani chai & biryani await in ${shortCity}!`,
        female: `Adaab! 🍛 Royal ${shortCity} & legendary flavors await!`,
        neutral: `Adaab! 🍛 Welcome to ${shortCity}!`,
      }],
      [["kolkata", "calcutta", "darjeeling"], {
        male: `Nomoshkar bondhu! 🚋 City of Joy magic awaits in ${shortCity}!`,
        female: `Nomoshkar! 🚋 Soulful charm & sweet moments await in ${shortCity}!`,
        neutral: `Nomoshkar bondhu! 🚋 Welcome to ${shortCity}!`,
      }],
      [["delhi", "new delhi", "gurgaon", "noida"], {
        male: `Oye bhai, kya haal hai! 🔥 Dilli vibes & legendary street food await in ${shortCity}!`,
        female: `Heyy! 🔥 Heritage, markets & amazing food await in ${shortCity}!`,
        neutral: `Namaste! 🔥 Welcome to ${shortCity}!`,
      }],
      [["jaipur", "udaipur", "jodhpur", "jaisalmer", "rajasthan"], {
        male: `Khamma Ghani! 🏰 Padharo mhare des — royal forts await in ${shortCity}!`,
        female: `Khamma Ghani! 🏰 Padharo mhare des — dreamy palaces await in ${shortCity}!`,
        neutral: `Khamma Ghani! 🏰 Padharo mhare des — welcome to ${shortCity}!`,
      }],
      [["kerala", "munnar", "kochi", "alleppey", "wayanad"], {
        male: `Namaskaram chetta! 🌿 Welcome to God's Own Country — ${shortCity}!`,
        female: `Namaskaram! 🌿 Serene hills & backwaters await in ${shortCity}!`,
        neutral: `Namaskaram! 🌿 Welcome to ${shortCity}!`,
      }],
      [["paris", "france"], {
        male: `Bonjour mon ami! 🥐 C'est magnifique — welcome to ${shortCity}!`,
        female: `Bonjour ma belle! 🥐 C'est magnifique — welcome to ${shortCity}!`,
        neutral: `Bonjour! 🥐 Welcome to ${shortCity}!`,
      }],
      [["tokyo", "kyoto", "osaka", "japan"], {
        male: `Konnichiwa! 🗼 Sugoi adventure ahead in ${shortCity}!`,
        female: `Konnichiwa! 🌸 Magical streets & cafes await in ${shortCity}!`,
        neutral: `Konnichiwa! 🗼 Welcome to ${shortCity}!`,
      }],
      [["dubai", "uae"], {
        male: `Marhaba habibi! ✨ Yalla — ${shortCity} awaits!`,
        female: `Marhaba! ✨ Yalla — dazzling skylines await in ${shortCity}!`,
        neutral: `Marhaba! ✨ Welcome to ${shortCity}!`,
      }],
      [["london", "uk"], {
        male: `Cheers mate! 🎡 Have a brilliant time in ${shortCity}!`,
        female: `Hello lovely! 🎡 Have a brilliant time in ${shortCity}!`,
        neutral: `Cheers! 🎡 Welcome to ${shortCity}!`,
      }],
    ];

    for (const [kws, map] of rules) {
      if (kws.some((k) => lower.includes(k))) return map[g];
    }
    return `Have an amazing time exploring ${shortCity}! ✨`;
  }

  function refreshPersonaGreetings() {
    const g = state.gender || "neutral";
    const first = getFirstName();

    const step1 = $("step1-guide-greeting");
    if (step1) {
      if (g === "male") {
        step1.innerHTML = `Yoo man${escapeHtml(first)}! 🔥 Ready for an adventure? Where do you want to go — <strong>let's discuss it!</strong>`;
      } else if (g === "female") {
        step1.innerHTML = `Heyy beauty${escapeHtml(first)}! ✨ Where do you want to go next? Tell me your dream place and <strong>let's discuss it together!</strong>`;
      } else {
        step1.innerHTML = `Hey${escapeHtml(first)}! 🌟 Where do you want to go next? Tell me your dream spot and <strong>let's discuss it together!</strong>`;
      }
    }

    const step2 = $("step2-guide-greeting");
    if (step2) {
      const placeShort = state.selectedGeo?.short_name || (
        state.placeQuery
          ? (state.placeQuery.length > 50 ? `${state.placeQuery.slice(0, 50)}…` : state.placeQuery)
          : "that spot"
      );
      const localWish = getLocalGreeting(state.selectedGeo?.display_name || state.placeQuery, g);
      if (g === "male") {
        step2.innerHTML = `<strong>${escapeHtml(localWish)}</strong><br>Oh, <strong>${escapeHtml(placeShort)}</strong>?! Better choice${escapeHtml(first)} — you seriously have elite taste! 🔥 Drop your <strong>travel dates</strong> and <strong>budget</strong> below!`;
      } else if (g === "female") {
        step2.innerHTML = `<strong>${escapeHtml(localWish)}</strong><br>Omg <strong>${escapeHtml(placeShort)}</strong>!! Heyy beauty${escapeHtml(first)}, better choice — you have amazing taste! 💖 Tell me your <strong>travel dates</strong> and <strong>budget</strong> below!`;
      } else {
        step2.innerHTML = `<strong>${escapeHtml(localWish)}</strong><br>Oh, <strong>${escapeHtml(placeShort)}</strong>?! Better choice${escapeHtml(first)} — you have great taste! ✨ Share your <strong>travel dates</strong> and <strong>budget</strong> below!`;
      }
    }
  }

  function enterAuthenticatedApp(user) {
    state.user = user;
    state.gender = user.gender || localStorage.getItem("tp_guide_gender") || "neutral";
    $("auth-screen").style.display = "none";
    const app = $("main-app");
    app.style.display = "block";
    window.requestAnimationFrame(() => app.classList.add("is-ready"));

    const displayName = user.name || user.email || user.user_id || "Traveler";
    $("user-name-badge").textContent = displayName;
    if ($("plan-currency")) $("plan-currency").value = state.currency;

    refreshPersonaGreetings();
    refreshHealth();
    loadLiveFxRates();
    setPage("guide");
    setGuideStep("place");
    loadPreferencesIntoForm();
  }

  function setAuthMode(mode) {
    const isSignin = mode === "signin";
    $("tab-signin").classList.toggle("is-active", isSignin);
    $("tab-signup").classList.toggle("is-active", !isSignin);
    $("signin-form").style.display = isSignin ? "flex" : "none";
    $("signup-form").style.display = isSignin ? "none" : "flex";
    setAuthError("");
  }

  function setAuthError(msg) {
    const box = $("auth-error-box");
    if (!box) return;
    if (!msg) {
      box.textContent = "";
      box.classList.remove("is-visible");
    } else {
      box.textContent = msg;
      box.classList.add("is-visible");
    }
  }

  async function bootstrapAuth() {
    const token = API.getToken();
    if (!token) {
      showAuthScreen();
      return;
    }
    try {
      const res = await API.me();
      if (res && res.user) {
        enterAuthenticatedApp(res.user);
      } else {
        API.setToken("");
        showAuthScreen();
      }
    } catch (_err) {
      API.setToken("");
      showAuthScreen();
    }
  }

  /* ==================== NAVIGATION & STEPS ==================== */
  function setPage(pageName) {
    state.activePage = pageName;
    document.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.page === pageName);
    });
    document.querySelectorAll(".page-section").forEach((sec) => {
      sec.classList.toggle("is-active", sec.id === `page-${pageName}`);
    });

    if (pageName === "trips") {
      loadTrips();
    } else if (pageName === "history") {
      loadHistory("hotels");
    }
  }

  function setGuideStep(step) {
    state.guideStep = step;
    $("guide-step-place")?.classList.toggle("is-active", step === "place");
    $("guide-step-details")?.classList.toggle("is-active", step === "details");
    $("guide-workspace")?.classList.toggle("is-active", step === "workspace");

    if (step === "place") {
      refreshPersonaGreetings();
      window.setTimeout(() => $("place-blank-input")?.focus(), 80);
    } else if (step === "details") {
      const preview = state.selectedGeo?.display_name || (
        state.placeQuery.length > 120
          ? `${state.placeQuery.slice(0, 120)}…`
          : state.placeQuery
      );
      $("chosen-place-preview").textContent = preview || "Your Destination";
      refreshPersonaGreetings();
      updateFxPreview();
      window.setTimeout(() => $("plan-start-date")?.focus(), 80);
    }
  }

  async function refreshHealth() {
    const badge = $("db-health-pill");
    try {
      const h = await API.health();
      if (badge) {
        const connected = h.database === "connected";
        badge.textContent = connected ? "Atlas Live" : "Atlas Offline";
        badge.className = `status-pill ${connected ? "is-online" : "is-warn"}`;
      }
    } catch (_err) {
      if (badge) {
        badge.textContent = "API Offline";
        badge.className = "status-pill is-warn";
      }
    }
  }

  /* ==================== RENDERING AI TOURIST GUIDE ==================== */
  function renderBudgetStrip(breakdown) {
    const el = $("guide-budget-strip");
    if (!el || !breakdown) return;
    const baseCurr = (breakdown.currency || "USD").toUpperCase();
    const dispCurr = (state.displayCurrency || baseCurr).toUpperCase();

    const tot = convertCurrency(breakdown.total_budget, baseCurr, dispCurr);
    const stay = convertCurrency(breakdown.nightly_stay_budget, baseCurr, dispCurr);
    const food = convertCurrency(breakdown.daily_food_budget, baseCurr, dispCurr);
    const act = convertCurrency(breakdown.daily_activity_budget, baseCurr, dispCurr);

    el.innerHTML = `
      <div class="budget-pill"><span>Total Budget (${escapeHtml(dispCurr)})</span><strong>${escapeHtml(formatMoney(tot, dispCurr))}</strong></div>
      <div class="budget-pill"><span>Duration</span><strong>${breakdown.days} Days</strong></div>
      <div class="budget-pill"><span>Stay Target</span><strong>${escapeHtml(formatMoney(stay, dispCurr))}/night</strong></div>
      <div class="budget-pill"><span>Food Target</span><strong>${escapeHtml(formatMoney(food, dispCurr))}/day</strong></div>
      <div class="budget-pill"><span>Sights & Local</span><strong>${escapeHtml(formatMoney(act, dispCurr))}/day</strong></div>
    `;
  }

  function renderWeatherStrip(forecast, advice) {
    const strip = $("guide-weather-strip");
    if (!strip) return;
    const days = forecast?.days || [];
    const hasCurrent = forecast?.current_temp_c !== null && forecast?.current_temp_c !== undefined;

    const currentHtml = hasCurrent
      ? `
      <div class="wx-live-now">
        <div class="wx-now-badge">LIVE RIGHT NOW</div>
        <div class="wx-now-temp">${Number(forecast.current_temp_c).toFixed(1)}°C</div>
        <div class="wx-now-meta">
          <strong>${escapeHtml(forecast.current_summary || "Live conditions")}</strong> ·
          Feels like ${forecast.current_apparent_c ?? "--"}°C ·
          Humidity ${forecast.current_humidity ?? "--"}% ·
          Wind ${forecast.current_wind_kmh ?? "--"} km/h
        </div>
      </div>`
      : "";

    if (days.length === 0 && !hasCurrent) {
      strip.innerHTML = `
        <div class="weather-strip-head">
          <strong>Weather & Packing Guide</strong>
          <span class="provider-chip">Open-Meteo</span>
        </div>
        <div class="muted-note">${escapeHtml(advice || "Pack comfortable layers for your trip.")}</div>
      `;
      return;
    }

    const cards = days
      .slice(0, 6)
      .map(
        (d) => `
        <div class="weather-mini-card">
          <div class="wx-date">${escapeHtml(d.date)}</div>
          <div class="wx-cond">${escapeHtml(d.weather_summary)}</div>
          <div class="wx-temp">
            <span class="wx-max">${d.temp_max_c ?? "--"}°</span> /
            <span class="wx-min">${d.temp_min_c ?? "--"}°C</span>
          </div>
          <div class="wx-rain">Rain: ${d.precipitation_probability_max ?? 0}%${d.uv_index_max ? ` · UV ${Number(d.uv_index_max).toFixed(0)}` : ""}</div>
          ${d.sunrise ? `<div class="wx-sun">☀ ${escapeHtml(d.sunrise)} · ☾ ${escapeHtml(d.sunset || "")}</div>` : ""}
        </div>`
      )
      .join("");

    strip.innerHTML = `
      <div class="weather-strip-head">
        <strong>Precise Live Weather · ${escapeHtml(forecast.location || "")}</strong>
        <span class="provider-chip">${escapeHtml(forecast.timezone || "open_meteo")}</span>
      </div>
      ${currentHtml}
      <div class="weather-mini-grid">${cards}</div>
      ${advice ? `<div class="wx-advice-note">${escapeHtml(advice)}</div>` : ""}
      ${forecast.note ? `<div class="muted-note">${escapeHtml(forecast.note)}</div>` : ""}
    `;
  }

  function renderDaysGuide(daysGuide, fallbackDest) {
    const container = $("guide-days-container");
    if (!container) return;
    if (!daysGuide || daysGuide.length === 0) {
      container.innerHTML = `<div class="empty-card">No day-by-day stops generated yet. Ask your AI Tourist Guide on the right to suggest places!</div>`;
      return;
    }

    container.innerHTML = daysGuide
      .map((day) => {
        const stopsHtml = (day.stops || [])
          .map((s) => {
            const slotLabel = escapeHtml((s.time_slot || "flexible").toUpperCase());
            const typeLabel = escapeHtml((s.item_type || "place").toUpperCase());
            const mapUrl = mapsLink(s.latitude, s.longitude, `${s.title} ${s.address || fallbackDest}`);
            return `
            <div class="guide-stop-card">
              <div class="guide-stop-slot">
                <span class="slot-pill">${slotLabel}</span>
                <span class="type-badge-sm">${typeLabel}</span>
              </div>
              <div class="guide-stop-body">
                <h4>${escapeHtml(s.title)}</h4>
                <p class="guide-tip-text">${escapeHtml(s.guide_tip)}</p>
                ${s.address ? `<p class="card-address">${escapeHtml(s.address)}</p>` : ""}
                <div class="guide-stop-links">
                  <a class="btn-outline-sm" href="${mapUrl}" target="_blank" rel="noopener">Directions ↗</a>
                  ${s.wikipedia_url ? `<a class="btn-outline-sm" href="${escapeHtml(s.wikipedia_url)}" target="_blank" rel="noopener">Wikipedia</a>` : ""}
                </div>
              </div>
            </div>`;
          })
          .join("");

        return `
        <div class="day-guide-card">
          <div class="day-guide-head">
            <div>
              <h3>${escapeHtml(day.headline || `Day ${day.day_number}`)}</h3>
              <span class="day-date-sub">${escapeHtml(day.date || "")}</span>
            </div>
            <span class="day-wx-badge">${escapeHtml(day.weather_summary || "")}</span>
          </div>
          <div class="day-stops-stack">${stopsHtml}</div>
        </div>`;
      })
      .join("");
  }

  function renderGuideHotels(hotels, dest) {
    const grid = $("guide-hotels-grid");
    if (!grid) return;
    if (!hotels || hotels.length === 0) {
      grid.innerHTML = `<div class="empty-card">No live stays returned for this query — ask the AI Guide for alternative stay options!</div>`;
      return;
    }
    grid.innerHTML = hotels
      .slice(0, 6)
      .map((h) => {
        const ratingBadge = h.rating
          ? `<span class="rating-pill">★ ${Number(h.rating).toFixed(1)}</span>`
          : `<span class="rating-pill is-neutral">Live Venue</span>`;
        const dispCurr = (state.displayCurrency || "USD").toUpperCase();
        let priceHtml = `<div class="price-tag is-unpriced">Check rates via map</div>`;
        if (h.price_per_night) {
          const converted = convertCurrency(h.price_per_night, h.currency || "USD", dispCurr);
          priceHtml = `<div class="price-tag">${escapeHtml(formatMoney(converted, dispCurr))}<span>/night</span></div>`;
        }
        const amenities = (h.amenities || [])
          .slice(0, 3)
          .map((a) => `<span class="amenity-chip">${escapeHtml(a)}</span>`)
          .join("");
        return `
        <article class="listing-card">
          <div class="card-banner card-banner-hotel">
            <span class="type-badge">${escapeHtml((h.hotel_type || "stay").toUpperCase())}</span>
            ${ratingBadge}
          </div>
          <div class="card-body">
            <h3>${escapeHtml(h.name)}</h3>
            <p class="card-address">${escapeHtml(h.address || h.location || dest)}</p>
            <div class="chip-row">${amenities || `<span class="amenity-chip">${escapeHtml(h.source || "live")}</span>`}</div>
            <div class="card-footer">
              ${priceHtml}
              <a class="btn-orange-sm" href="${mapsLink(h.latitude, h.longitude, `${h.name} ${dest}`)}" target="_blank" rel="noopener">View on Map</a>
            </div>
          </div>
        </article>`;
      })
      .join("");
  }

  function appendChatMessage(role, text, cards) {
    state.chatHistory.push({ role, text, cards });
    renderChatMessages();
  }

  function renderChatMessages() {
    const box = $("chat-messages");
    if (!box) return;
    box.innerHTML = state.chatHistory
      .map((m) => {
        const isUser = m.role === "user";
        let extraHtml = "";
        if (!isUser && m.cards) {
          const allLinks = [
            ...(m.cards.places || []).slice(0, 3).map((p) => ({
              label: `📍 ${p.name}`,
              url: mapsLink(p.latitude, p.longitude, `${p.name} ${p.location}`),
            })),
            ...(m.cards.restaurants || []).slice(0, 3).map((r) => ({
              label: `🍽 ${r.name}`,
              url: mapsLink(r.latitude, r.longitude, `${r.name} ${r.location}`),
            })),
            ...(m.cards.hotels || []).slice(0, 2).map((h) => ({
              label: `🏨 ${h.name}`,
              url: mapsLink(h.latitude, h.longitude, `${h.name} ${h.location}`),
            })),
          ];
          if (allLinks.length > 0) {
            extraHtml = `<div class="chat-venue-chips">${allLinks
              .map(
                (lk) =>
                  `<a class="chat-venue-chip" href="${lk.url}" target="_blank" rel="noopener">${escapeHtml(lk.label)}</a>`
              )
              .join("")}</div>`;
          }
        }
        return `
        <div class="chat-bubble ${isUser ? "is-user" : "is-guide"}">
          <div class="chat-role">${isUser ? "You" : "TravelPilot AI Guide"}</div>
          <div class="chat-text">${formatGuideMarkdown(m.text)}</div>
          ${extraHtml}
        </div>`;
      })
      .join("");
    box.scrollTop = box.scrollHeight;
  }

  function renderSuggestions(prompts) {
    const box = $("chat-suggestions");
    if (!box) return;
    box.innerHTML = (prompts || [])
      .map(
        (p) =>
          `<button class="suggestion-chip" type="button" data-prompt="${escapeHtml(p)}">${escapeHtml(p)}</button>`
      )
      .join("");
  }

  function applyGuidePayload(res, resetChat = true) {
    state.activeGuide = res;
    if (res.exchange_rates) {
      state.fxRatesFromUsd = res.exchange_rates;
    }
    const trip = res.trip || {};
    const dest = res.resolved_destination || trip.destination || "Your Destination";
    const tripCurr = (res.budget_breakdown?.currency || trip.currency || state.currency || "USD").toUpperCase();
    state.displayCurrency = tripCurr;
    if ($("workspace-currency-select")) $("workspace-currency-select").value = tripCurr;

    $("guide-dest-heading").textContent = dest;
    $("guide-meta-line").textContent = `${trip.start_date || ""} → ${trip.end_date || ""} · ${trip.number_of_travellers || 2} travellers · Total Budget: ${formatMoney(trip.total_budget || 0, tripCurr)}`;

    renderBudgetStrip(res.budget_breakdown);
    renderWeatherStrip(res.weather, res.weather_advice);
    renderDaysGuide(res.days_guide, res.short_destination || dest);
    renderGuideHotels(res.hotels, res.short_destination || dest);
    renderSuggestions(res.suggested_prompts);

    if (resetChat) {
      state.chatHistory = [];
      appendChatMessage("guide", res.guide_message || `Welcome to ${dest}! Ask me anything about your trip.`);
    }

    setPage("guide");
    setGuideStep("workspace");
  }

  /* ==================== SAVED TRIPS & HISTORY ==================== */
  async function loadTrips() {
    const listEl = $("trips-list");
    if (!listEl || !state.user) return;
    listEl.innerHTML = `<div class="loading-card">Loading your saved trips from MongoDB Atlas...</div>`;
    try {
      const res = await API.listTrips({ user_id: state.user.user_id, limit: 25 });
      state.trips = res.trips || [];
      if (state.trips.length === 0) {
        listEl.innerHTML = `<div class="empty-card">No trips saved yet. Click <strong>+ Plan New Trip</strong> to start with your AI Tourist Guide!</div>`;
        return;
      }
      listEl.innerHTML = state.trips
        .map(
          (t) => `
        <div class="trip-card">
          <div class="trip-card-head">
            <div>
              <h3>${escapeHtml(t.destination)}</h3>
              <p>${escapeHtml(t.start_date)} → ${escapeHtml(t.end_date)} · ${t.number_of_travellers} travellers · ${escapeHtml(formatMoney(t.total_budget, t.currency || "USD"))}</p>
            </div>
            <span class="trip-status-pill status-${escapeHtml(t.status)}">${escapeHtml(t.status.toUpperCase())}</span>
          </div>
          <div class="trip-card-actions">
            <select class="trip-status-select" data-trip-id="${escapeHtml(t.trip_id)}">
              ${["planned", "active", "completed", "cancelled"]
                .map((s) => `<option value="${s}" ${t.status === s ? "selected" : ""}>${s}</option>`)
                .join("")}
            </select>
            <button class="btn-orange-sm js-open-trip-guide" type="button" data-trip-id="${escapeHtml(t.trip_id)}">Open in AI Guide</button>
          </div>
        </div>`
        )
        .join("");
    } catch (err) {
      listEl.innerHTML = `<div class="empty-card">${escapeHtml(err.message)}</div>`;
    }
  }

  async function loadHistory(kind) {
    const box = $("history-list");
    if (!box || !state.user) return;
    document.querySelectorAll(".history-tab").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.kind === kind);
    });
    box.innerHTML = `<div class="loading-card">Loading ${escapeHtml(kind)} search history...</div>`;
    try {
      const res = await API.getSearchHistory({ search_kind: kind, user_id: state.user.user_id, limit: 15 });
      const rows = res.searches || [];
      if (rows.length === 0) {
        box.innerHTML = `<div class="empty-card">No ${escapeHtml(kind)} search history saved yet. Plan a trip in the AI Guide to populate live discoveries!</div>`;
        return;
      }
      box.innerHTML = rows
        .map((row) => {
          const count = (row.search_results || row.results || []).length;
          return `
          <div class="trip-card">
            <div class="trip-card-head">
              <div>
                <h3>${escapeHtml(row.location)}</h3>
                <p>${count} venues saved · ${escapeHtml(row.created_at || "")}</p>
              </div>
              <button class="btn-orange-sm js-plan-from-history" type="button" data-location="${escapeHtml(row.location)}">Plan Here →</button>
            </div>
          </div>`;
        })
        .join("");
    } catch (err) {
      box.innerHTML = `<div class="empty-card">${escapeHtml(err.message)}</div>`;
    }
  }

  async function loadPreferencesIntoForm() {
    if (!state.user) return;
    try {
      const res = await API.getPreferences(state.user.user_id);
      const p = res.preferences;
      if (p) {
        $("pref-location").value = p.preferred_location || "";
        $("pref-rating").value = p.preferred_hotel_rating ?? 4.2;
        $("pref-budget").value = p.budget_per_night ?? 180;
        $("pref-type").value = p.preferred_hotel_type || "resort";
      }
    } catch (_err) {
      // Optional
    }
  }

  /* ==================== CHAT SUBMISSION ==================== */
  async function sendChatMessage(rawText) {
    const text = (rawText || "").trim();
    if (!text) return;

    appendChatMessage("user", text);
    const input = $("chat-input");
    if (input) {
      input.value = "";
      autoResizeTextarea(input);
      $("chat-char-count").textContent = "0 / 8000";
    }

    const typingText =
      state.gender === "male"
        ? "Hang tight bro, checking live spots for you..."
        : state.gender === "female"
        ? "One sec beauty, pulling together the best gems for you..."
        : "Checking live spots and crafting your answer...";
    state.chatHistory.push({ role: "guide", text: typingText, isTyping: true });
    renderChatMessages();

    const sendBtn = $("chat-send-btn");
    if (sendBtn) {
      sendBtn.disabled = true;
      sendBtn.textContent = "Thinking...";
    }

    try {
      const guide = state.activeGuide || {};
      const trip = guide.trip || {};
      const res = await API.chatWithGuide({
        message: text,
        trip_id: trip.trip_id || null,
        destination: guide.short_destination || trip.destination || state.placeQuery || null,
        start_date: trip.start_date || $("plan-start-date")?.value || null,
        end_date: trip.end_date || $("plan-end-date")?.value || null,
        total_budget: trip.total_budget || Number($("plan-budget")?.value || 1200),
        currency: trip.currency || state.displayCurrency || state.currency || "USD",
        user_id: state.user?.user_id || null,
        user_name: state.user?.name || null,
        gender: state.gender,
      });

      state.chatHistory = state.chatHistory.filter((m) => !m.isTyping);
      appendChatMessage("guide", res.reply, res.cards);
      if (res.suggestions || res.suggested_prompts) {
        renderSuggestions(res.suggested_prompts || res.suggestions);
      }
      if (res.days_guide) {
        renderDaysGuide(res.days_guide, res.destination);
      }
      if (res.weather && res.weather.days) {
        renderWeatherStrip(res.weather, "");
      }
      if (res.budget_breakdown) {
        renderBudgetStrip(res.budget_breakdown);
      }
      if (res.trip) {
        state.activeGuide.trip = res.trip;
        state.activeGuide.short_destination = res.destination;
        $("guide-dest-heading").textContent = res.destination;
        $("guide-meta-line").textContent = `${res.trip.start_date} → ${res.trip.end_date} · ${res.trip.number_of_travellers} travellers · Total Budget: $${Number(res.trip.total_budget).toFixed(0)}`;
      }
    } catch (err) {
      state.chatHistory = state.chatHistory.filter((m) => !m.isTyping);
      appendChatMessage("guide", `Aww, I hit a quick snag: ${err.message}`);
      showToast(err.message, true);
    } finally {
      if (sendBtn) {
        sendBtn.disabled = false;
        sendBtn.textContent = "Ask Guide →";
      }
    }
  }

  /* ==================== EVENT BINDINGS ==================== */
  function bindEvents() {
    // Auth Tabs & Forms
    $("tab-signin")?.addEventListener("click", () => setAuthMode("signin"));
    $("tab-signup")?.addEventListener("click", () => setAuthMode("signup"));

    $("signin-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      setAuthError("");
      const btn = $("signin-submit-btn");
      btn.disabled = true;
      btn.textContent = "SIGNING IN...";
      try {
        const res = await API.login({
          email: $("signin-email").value.trim(),
          password: $("signin-password").value,
        });
        API.setToken(res.token);
        showToast(`Welcome back, ${res.user.name || res.user.user_id}!`);
        enterAuthenticatedApp(res.user);
      } catch (err) {
        setAuthError(err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = "SIGN IN TO TRAVELPILOT →";
      }
    });

    $("signup-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      setAuthError("");
      const btn = $("signup-submit-btn");
      btn.disabled = true;
      btn.textContent = "CREATING ACCOUNT...";
      try {
        const res = await API.register({
          name: $("signup-name").value.trim(),
          email: $("signup-email").value.trim(),
          password: $("signup-password").value,
        });
        API.setToken(res.token);
        showToast(`Account created! Welcome, ${res.user.name}!`);
        enterAuthenticatedApp(res.user);
      } catch (err) {
        setAuthError(err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = "CREATE ACCOUNT & CONTINUE →";
      }
    });

    $("signout-btn")?.addEventListener("click", async () => {
      try {
        await API.logout();
      } catch (_err) {
        // Ignore
      }
      API.setToken("");
      state.activeGuide = null;
      state.chatHistory = [];
      showAuthScreen();
      showToast("Signed out safely.");
    });

    // 3D Intro Controls
    $("preview-intro-btn")?.addEventListener("click", () => window.TravelPilotIntro?.start());
    $("replay-intro-btn")?.addEventListener("click", () => window.TravelPilotIntro?.start());
    $("skip-intro-btn")?.addEventListener("click", () => window.TravelPilotIntro?.skip());

    // Segmented Navbar Toggles
    document.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => setPage(btn.dataset.page));
    });

    // Step 1: "Plan your trip to _____" + Live Place Disambiguation
    const placeInput = $("place-blank-input");
    const suggestBox = $("place-suggestions-box");
    let suggestTimer = null;
    let lastSuggestSeq = 0;

    function hidePlaceSuggestions() {
      if (suggestBox) {
        suggestBox.innerHTML = "";
        suggestBox.classList.remove("is-open");
      }
    }

    async function fetchPlaceSuggestions(rawVal) {
      const q = (rawVal || "").trim();
      if (q.length < 2 || q.length > 90) {
        hidePlaceSuggestions();
        return;
      }
      const seq = ++lastSuggestSeq;
      try {
        const res = await API.suggestPlaces(q, 6);
        if (seq !== lastSuggestSeq) return;
        const items = res.suggestions || [];
        if (!items.length || !suggestBox) {
          hidePlaceSuggestions();
          return;
        }
        suggestBox._items = items;
        suggestBox.innerHTML = `
          <div class="suggest-head">Which exact place did you mean? Pick one for precise weather & spots:</div>
          ${items
            .map(
              (s, idx) => `
            <button class="suggest-item" type="button" data-idx="${idx}">
              <div>
                <strong>${escapeHtml(s.short_name)}</strong>
                <span>${escapeHtml(s.subtitle || s.display_name)}</span>
              </div>
              <span class="suggest-type">${escapeHtml(s.place_type || "Place")}</span>
            </button>`
            )
            .join("")}
        `;
        suggestBox.classList.add("is-open");
      } catch (_err) {
        hidePlaceSuggestions();
      }
    }

    suggestBox?.addEventListener("click", (e) => {
      const itemBtn = e.target.closest(".suggest-item");
      if (!itemBtn || !suggestBox._items) return;
      const picked = suggestBox._items[Number(itemBtn.dataset.idx)];
      if (!picked) return;
      state.selectedGeo = picked;
      state.placeQuery = picked.display_name;
      if (placeInput) {
        placeInput.value = picked.display_name;
        autoResizeTextarea(placeInput);
        $("place-char-count").textContent = `${placeInput.value.length} / 4000 chars`;
      }
      hidePlaceSuggestions();
      setGuideStep("details");
    });

    placeInput?.addEventListener("input", () => {
      state.selectedGeo = null;
      autoResizeTextarea(placeInput);
      $("place-char-count").textContent = `${placeInput.value.length} / 4000 chars`;
      window.clearTimeout(suggestTimer);
      suggestTimer = window.setTimeout(() => fetchPlaceSuggestions(placeInput.value), 260);
    });
    placeInput?.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        hidePlaceSuggestions();
        $("step-place-form")?.requestSubmit();
      }
    });

    document.querySelectorAll(".vibe-chip[data-place]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (!placeInput) return;
        state.selectedGeo = null;
        placeInput.value = btn.dataset.place || "";
        autoResizeTextarea(placeInput);
        $("place-char-count").textContent = `${placeInput.value.length} / 4000 chars`;
        state.placeQuery = placeInput.value.trim();
        hidePlaceSuggestions();
        setGuideStep("details");
      });
    });

    $("step-place-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const val = (placeInput?.value || "").trim();
      if (!val) {
        showToast("Please fill in where you want to plan your trip.", true);
        return;
      }
      state.placeQuery = val;
      hidePlaceSuggestions();
      setGuideStep("details");
    });

    $("plan-budget")?.addEventListener("input", updateFxPreview);
    $("plan-currency")?.addEventListener("change", updateFxPreview);

    $("workspace-currency-select")?.addEventListener("change", (e) => {
      state.displayCurrency = (e.target.value || "USD").toUpperCase();
      if (state.activeGuide) {
        const g = state.activeGuide;
        const trip = g.trip || {};
        const baseCurr = (g.budget_breakdown?.currency || trip.currency || "USD").toUpperCase();
        const convTotal = convertCurrency(trip.total_budget || 0, baseCurr, state.displayCurrency);
        $("guide-meta-line").textContent = `${trip.start_date || ""} → ${trip.end_date || ""} · ${trip.number_of_travellers || 2} travellers · Total Budget: ${formatMoney(convTotal, state.displayCurrency)}`;
        renderBudgetStrip(g.budget_breakdown);
        renderGuideHotels(g.hotels, g.short_destination || trip.destination || "");
      }
    });

    $("change-place-btn")?.addEventListener("click", () => setGuideStep("place"));
    $("new-trip-plan-btn")?.addEventListener("click", () => setGuideStep("place"));
    $("trips-new-btn")?.addEventListener("click", () => {
      setPage("guide");
      setGuideStep("place");
    });

    // Step 2: Dates & Budget -> Launch AI Tourist Guide
    $("step-details-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const start = $("plan-start-date").value;
      const end = $("plan-end-date").value;
      const budget = Number($("plan-budget").value);
      const travellers = Number($("plan-travellers").value || 2);

      if (!start || !end) {
        showToast("Please select your travel start and end dates.", true);
        return;
      }
      if (end < start) {
        showToast("End date must be on or after start date.", true);
        return;
      }
      if (!budget || budget <= 0) {
        showToast("Please enter a valid trip budget.", true);
        return;
      }

      const btn = $("plan-submit-btn");
      btn.disabled = true;
      btn.textContent = "Crafting Your Guide...";
      try {
        const chosenCurrency = ($("plan-currency")?.value || state.currency || "USD").toUpperCase();
        const res = await API.planGuidedTrip({
          place_query: state.placeQuery,
          start_date: start,
          end_date: end,
          total_budget: budget,
          currency: chosenCurrency,
          travellers,
          latitude: state.selectedGeo?.latitude ?? null,
          longitude: state.selectedGeo?.longitude ?? null,
          bounding_box: state.selectedGeo?.bounding_box ?? null,
          resolved_label: state.selectedGeo?.display_name ?? null,
          user_id: state.user?.user_id || null,
          user_name: state.user?.name || null,
          gender: state.gender,
        });
        applyGuidePayload(res, true);
        showToast("Your AI Tourist Guide is ready & saved to MongoDB Atlas!");
      } catch (err) {
        showToast(err.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "Guide My Trip →";
      }
    });

    // Step 3: AI Guide Chat
    const chatInput = $("chat-input");
    chatInput?.addEventListener("input", () => {
      autoResizeTextarea(chatInput);
      $("chat-char-count").textContent = `${chatInput.value.length} / 8000`;
    });
    chatInput?.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        $("chat-form")?.requestSubmit();
      }
    });

    $("chat-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      sendChatMessage($("chat-input")?.value);
    });

    $("chat-suggestions")?.addEventListener("click", (e) => {
      const chip = e.target.closest(".suggestion-chip");
      if (chip) {
        sendChatMessage(chip.dataset.prompt);
      }
    });

    // Delegated Saved Trips Events
    $("trips-list")?.addEventListener("change", async (e) => {
      const sel = e.target.closest(".trip-status-select");
      if (!sel) return;
      try {
        await API.updateTrip(sel.dataset.tripId, { status: sel.value });
        showToast(`Trip status updated to ${sel.value}`);
        loadTrips();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    $("trips-list")?.addEventListener("click", async (e) => {
      const btn = e.target.closest(".js-open-trip-guide");
      if (!btn) return;
      btn.disabled = true;
      btn.textContent = "Opening...";
      try {
        const res = await API.loadTripGuide(btn.dataset.tripId, state.user?.user_id);
        applyGuidePayload(res, true);
      } catch (err) {
        showToast(err.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "Open in AI Guide";
      }
    });

    // Preferences & History
    document.querySelectorAll(".history-tab").forEach((btn) => {
      btn.addEventListener("click", () => loadHistory(btn.dataset.kind));
    });

    $("history-list")?.addEventListener("click", (e) => {
      const btn = e.target.closest(".js-plan-from-history");
      if (!btn) return;
      const loc = btn.dataset.location || "";
      if ($("place-blank-input")) {
        $("place-blank-input").value = loc;
        autoResizeTextarea($("place-blank-input"));
      }
      state.placeQuery = loc;
      setPage("guide");
      setGuideStep("details");
    });

    $("prefs-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!state.user) return;
      try {
        await API.savePreferences({
          user_id: state.user.user_id,
          preferred_location: $("pref-location").value.trim(),
          preferred_hotel_rating: Number($("pref-rating").value),
          budget_per_night: Number($("pref-budget").value),
          preferred_hotel_type: $("pref-type").value,
        });
        showToast("Travel preferences saved to MongoDB Atlas!");
      } catch (err) {
        showToast(err.message, true);
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    const start = new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10);
    const end = new Date(Date.now() + 10 * 86400000).toISOString().slice(0, 10);
    if ($("plan-start-date")) $("plan-start-date").value = start;
    if ($("plan-end-date")) $("plan-end-date").value = end;

    bindEvents();
    bootstrapAuth();
  });
})();
