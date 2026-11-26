/* ==========================================================================
   KrishiMitra — Site Interactions, Live Krishi Salah & Govt Subsidies
   ========================================================================== */

(function () {
  "use strict";

  var FALLBACK_SUBSIDIES = [
    {
      code: "PM-KISAN",
      name_en: "PM Kisan Samman Nidhi",
      name_hi: "पीएम किसान सम्मान निधि योजना",
      benefit: "₹6,000 / Year DBT",
      summary_en: "Direct income support of ₹6,000 per year in three ₹2,000 installments directly into Aadhaar-linked farmer bank accounts.",
      documents: ["Aadhaar Card", "Land Record (खतौनी)", "Bank Passbook"],
      portal_url: "https://pmkisan.gov.in/",
      helpline: "155261",
      live_updates: [],
    },
    {
      code: "PMFBY",
      name_en: "Pradhan Mantri Fasal Bima Yojana",
      name_hi: "प्रधानमंत्री फसल बीमा योजना",
      benefit: "1.5%–2% Low Premium",
      summary_en: "Crop insurance covering drought, flood, hailstorm, and pest yield loss at capped 2% Kharif / 1.5% Rabi farmer premium.",
      documents: ["Aadhaar Card", "Sowing Certificate", "Bank Passbook"],
      portal_url: "https://pmfby.gov.in/",
      helpline: "14447",
      live_updates: [],
    },
    {
      code: "PM-KUSUM",
      name_en: "PM-KUSUM Solar Pump Subsidy",
      name_hi: "पीएम कुसुम सोलर पंप सब्सिडी",
      benefit: "60%–90% Solar Subsidy",
      summary_en: "Subsidized standalone off-grid solar agriculture pumps (up to 7.5 HP) with combined Central & State subsidy.",
      documents: ["Aadhaar Card", "Land Papers", "Water Source Proof"],
      portal_url: "https://pmkusum.mnre.gov.in/",
      helpline: "1800-180-3333",
      live_updates: [],
    },
    {
      code: "SMAM",
      name_en: "Krishi Yantra & Kisan Drone Subsidy",
      name_hi: "कृषि यंत्र एवं ड्रोन सब्सिडी (SMAM)",
      benefit: "40%–80% Machinery Aid",
      summary_en: "40%–50% subsidy for farmers (up to 80% for CHCs/FPOs) on tractors, power tillers, sprayers, and Kisan Drones.",
      documents: ["Aadhaar Card", "Land Record", "Dealer Quotation"],
      portal_url: "https://agrimachinery.nic.in/",
      helpline: "1800-180-1551",
      live_updates: [],
    },
    {
      code: "PMKSY",
      name_en: "Per Drop More Crop (Micro-Irrigation)",
      name_hi: "प्रति बूंद अधिक फसल (ड्रिप/स्प्रिंकलर)",
      benefit: "45%–55%+ Irrigation Aid",
      summary_en: "Drip & sprinkler irrigation subsidy (55% small/marginal, 45% others, plus state top-ups) saving up to 40% water.",
      documents: ["Aadhaar Card", "Land Record", "Bank Passbook"],
      portal_url: "https://pmksy.gov.in/",
      helpline: "1800-180-1551",
      live_updates: [],
    },
    {
      code: "KCC",
      name_en: "Kisan Credit Card (4% Crop Loan)",
      name_hi: "किसान क्रेडिट कार्ड (4% ब्याज ऋण)",
      benefit: "4% Effective Interest",
      summary_en: "Short-term crop, dairy & fisheries loans up to ₹3 lakh at effective 4% annual interest with prompt repayment subvention.",
      documents: ["KCC Application", "Aadhaar & PAN", "Land/Lease Proof"],
      portal_url: "https://www.myscheme.gov.in/schemes/kcc",
      helpline: "1800-180-1551",
      live_updates: [],
    },
  ];

  function escapeText(str) {
    return String(str || "");
  }

  document.addEventListener("DOMContentLoaded", function () {
    // ── 1. Sticky Header Scroll Shadow ──────────────────────────────────────
    var header = document.querySelector(".km-site-header");
    if (header) {
      var onScroll = function () {
        header.classList.toggle("is-scrolled", window.scrollY > 12);
      };
      onScroll();
      window.addEventListener("scroll", onScroll, { passive: true });
    }

    // ── 2. Mobile Navigation Drawer ─────────────────────────────────────────
    var toggle = document.getElementById("km-nav-toggle");
    var navLinks = document.getElementById("km-nav-links");
    if (toggle && navLinks) {
      toggle.addEventListener("click", function () {
        var open = navLinks.classList.toggle("is-open");
        toggle.setAttribute("aria-expanded", String(open));
      });
      navLinks.querySelectorAll("a").forEach(function (a) {
        a.addEventListener("click", function () {
          navLinks.classList.remove("is-open");
          toggle.setAttribute("aria-expanded", "false");
        });
      });
    }

    // ── 3. Delegated Deep-link buttons ("Ask AI about ...") ─────────────────
    document.addEventListener("click", function (e) {
      var btn = e.target.closest("[data-ask-bot]");
      if (!btn) return;
      e.preventDefault();
      var prompt = btn.getAttribute("data-ask-bot") || "";
      var lang = btn.getAttribute("data-ask-lang") || "";
      if (window.KrishiMitraChat) {
        if (lang) window.KrishiMitraChat.setLanguage(lang);
        if (prompt) {
          window.KrishiMitraChat.ask(prompt);
        } else {
          window.KrishiMitraChat.open();
        }
      }
    });

    // ── 4. Hydrate Impact Metrics from /api/stats ───────────────────────────
    var apiBase = (window.KRISHIMITRA_API_BASE || "").replace(/\/$/, "");
    var totalEl = document.getElementById("km-stat-qna");
    var cropsEl = document.getElementById("km-stat-crops");
    var pestsEl = document.getElementById("km-stat-pests");
    if (apiBase && (totalEl || cropsEl || pestsEl)) {
      fetch(apiBase + "/api/stats")
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (data) {
          if (!data || !data.available) return;
          if (totalEl && data.total_qna) totalEl.textContent = data.total_qna + "+";
          if (cropsEl && data.distinct_crops) cropsEl.textContent = data.distinct_crops + "+";
          if (pestsEl && data.distinct_pests) pestsEl.textContent = data.distinct_pests + "+";
        })
        .catch(function () { /* keep static fallback metrics */ });
    }

    // ── 5. Real-Time Krishi Salah (Indian Agri News & Govt Subsidies) ───────
    var newsGrid = document.getElementById("km-news-grid");
    var subsidyGrid = document.getElementById("km-subsidy-grid");
    if (newsGrid && subsidyGrid) {
      var salahState = {
        tab: "all",   // all | news | subsidy
        lang: "all",  // all | hi | en
        q: "",
      };

      var statusDot = document.getElementById("km-salah-dot");
      var statusText = document.getElementById("km-salah-status");
      var updatedLabel = document.getElementById("km-salah-updated");
      var newsWrap = document.getElementById("km-news-section");
      var subsidyWrap = document.getElementById("km-subsidy-section");
      var searchInput = document.getElementById("km-salah-search");
      var langSelect = document.getElementById("km-salah-lang");
      var refreshBtn = document.getElementById("km-salah-refresh");

      function renderNews(items) {
        newsGrid.innerHTML = "";
        if (!items || !items.length) {
          var empty = document.createElement("div");
          empty.className = "km-empty-box";
          empty.style.gridColumn = "1 / -1";
          empty.textContent = "कोई मेल खाती खबर नहीं मिली। फ़िल्टर बदलकर देखें या Refresh Live पर क्लिक करें। / No matching headlines for this filter.";
          newsGrid.appendChild(empty);
          return;
        }

        items.slice(0, 9).forEach(function (item) {
          var card = document.createElement("article");
          card.className = "km-news-card";

          var top = document.createElement("div");
          top.className = "km-news-top";

          var src = document.createElement("span");
          src.className = "km-source-tag" + (item.is_official ? " is-official" : "");
          src.textContent = escapeText(item.source || "India Agri News");
          top.appendChild(src);

          if (item.scheme_code) {
            var schTag = document.createElement("span");
            schTag.className = "km-scheme-tag";
            schTag.textContent = escapeText(item.scheme_code);
            top.appendChild(schTag);
          }

          var timeEl = document.createElement("span");
          timeEl.className = "km-time-label";
          timeEl.textContent = escapeText(item.published_label || "Live");
          top.appendChild(timeEl);
          card.appendChild(top);

          var h4 = document.createElement("h4");
          h4.textContent = escapeText(item.title);
          card.appendChild(h4);

          if (item.summary) {
            var sum = document.createElement("p");
            sum.className = "km-news-summary";
            sum.textContent = escapeText(item.summary);
            card.appendChild(sum);
          }

          var actions = document.createElement("div");
          actions.className = "km-news-actions";

          if (item.url && /^https?:\/\//i.test(item.url)) {
            var link = document.createElement("a");
            link.href = item.url;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            link.textContent = "Read Source ↗";
            actions.appendChild(link);
          }

          var askBtn = document.createElement("button");
          askBtn.type = "button";
          askBtn.className = "km-btn km-btn--outline km-btn--sm";
          askBtn.textContent = "💬 Explain in AI";
          var activeLang = window.KrishiMitraI18n ? window.KrishiMitraI18n.getLang() : (salahState.lang !== "all" ? salahState.lang : "auto");
          askBtn.setAttribute("data-ask-lang", activeLang);
          askBtn.setAttribute(
            "data-ask-bot",
            "Explain this Indian agriculture news/scheme clearly in simple words for a farmer: " +
              escapeText(item.title)
          );
          actions.appendChild(askBtn);

          card.appendChild(actions);
          newsGrid.appendChild(card);
        });
      }

      function renderSubsidies(subsidies) {
        subsidyGrid.innerHTML = "";
        if (!subsidies || !subsidies.length) {
          var empty = document.createElement("div");
          empty.className = "km-empty-box";
          empty.style.gridColumn = "1 / -1";
          empty.textContent = "कोई मेल खाती सरकारी योजना नहीं मिली। / No matching government scheme found.";
          subsidyGrid.appendChild(empty);
          return;
        }

        subsidies.forEach(function (sch) {
          var card = document.createElement("article");
          card.className = "km-subsidy-card";

          var head = document.createElement("div");
          head.className = "km-subsidy-head";

          var code = document.createElement("span");
          code.className = "km-subsidy-code";
          code.textContent = escapeText(sch.code);
          head.appendChild(code);

          var benefit = document.createElement("span");
          benefit.className = "km-subsidy-benefit";
          benefit.textContent = escapeText(sch.benefit);
          head.appendChild(benefit);
          card.appendChild(head);

          var hi = document.createElement("div");
          hi.className = "km-subsidy-hi";
          hi.textContent = escapeText(sch.name_hi);
          card.appendChild(hi);

          var title = document.createElement("h4");
          title.textContent = escapeText(sch.name_en);
          card.appendChild(title);

          var desc = document.createElement("p");
          desc.className = "km-subsidy-desc";
          desc.textContent = escapeText(
            (salahState.lang === "hi" && sch.summary_hi) ? sch.summary_hi : sch.summary_en
          );
          card.appendChild(desc);

          if (sch.documents && sch.documents.length) {
            var docs = document.createElement("div");
            docs.className = "km-doc-chips";
            sch.documents.forEach(function (d) {
              var chip = document.createElement("span");
              chip.className = "km-doc-chip";
              chip.textContent = "📄 " + escapeText(d);
              docs.appendChild(chip);
            });
            card.appendChild(docs);
          }

          if (sch.live_updates && sch.live_updates.length) {
            var liveNote = document.createElement("div");
            liveNote.className = "km-subsidy-live-note";
            var latest = sch.live_updates[0];
            var badgeTxt = document.createTextNode("🔴 Live Update (" + escapeText(latest.published_label) + "): ");
            liveNote.appendChild(badgeTxt);
            if (latest.url && /^https?:\/\//i.test(latest.url)) {
              var a = document.createElement("a");
              a.href = latest.url;
              a.target = "_blank";
              a.rel = "noopener noreferrer";
              a.textContent = escapeText(latest.title);
              liveNote.appendChild(a);
            } else {
              liveNote.appendChild(document.createTextNode(escapeText(latest.title)));
            }
            card.appendChild(liveNote);
          }

          var actions = document.createElement("div");
          actions.className = "km-subsidy-actions";

          if (sch.portal_url && /^https?:\/\//i.test(sch.portal_url)) {
            var portal = document.createElement("a");
            portal.href = sch.portal_url;
            portal.target = "_blank";
            portal.rel = "noopener noreferrer";
            portal.className = "km-btn km-btn--outline km-btn--sm";
            portal.textContent = "Official Portal ↗";
            actions.appendChild(portal);
          }

          var askBtn = document.createElement("button");
          askBtn.type = "button";
          askBtn.className = "km-btn km-btn--primary km-btn--sm";
          askBtn.textContent = "💬 Eligibility & Apply Steps";
          var subLang = window.KrishiMitraI18n ? window.KrishiMitraI18n.getLang() : (salahState.lang !== "all" ? salahState.lang : "auto");
          askBtn.setAttribute("data-ask-lang", subLang);
          askBtn.setAttribute(
            "data-ask-bot",
            "Explain subsidy amount, eligibility, required documents, and how to apply for " + sch.code + " (" + sch.name_en + ")."
          );
          actions.appendChild(askBtn);

          card.appendChild(actions);
          subsidyGrid.appendChild(card);
        });
      }

      function applySectionVisibility() {
        if (newsWrap) newsWrap.style.display = salahState.tab === "subsidy" ? "none" : "block";
        if (subsidyWrap) subsidyWrap.style.display = salahState.tab === "news" ? "none" : "block";
      }

      function loadKrishiSalah(forceRefresh) {
        applySectionVisibility();
        if (!apiBase) {
          renderSubsidies(FALLBACK_SUBSIDIES);
          return;
        }
        if (refreshBtn) {
          refreshBtn.disabled = true;
          refreshBtn.textContent = "Refreshing...";
        }

        var params = new URLSearchParams({
          category: salahState.tab,
          lang: salahState.lang,
          q: salahState.q,
          force: forceRefresh ? "true" : "false",
        });

        fetch(apiBase + "/api/krishi-salah?" + params.toString())
          .then(function (r) {
            if (!r.ok) throw new Error("HTTP " + r.status);
            return r.json();
          })
          .then(function (data) {
            if (statusDot) {
              statusDot.className = "km-live-chip-dot" + (data.live_status === "live" ? "" : " is-fallback");
            }
            if (statusText) {
              statusText.textContent =
                data.live_status === "live"
                  ? "Live Indian Agri & Govt Feed (" + data.news_count + " headlines • " + data.subsidy_count + " schemes)"
                  : "Verified Govt Schemes & Advisory Mode";
            }
            if (updatedLabel && data.updated_at_ist) {
              updatedLabel.textContent = "Updated: " + data.updated_at_ist;
            }
            renderNews(data.news || []);
            renderSubsidies(data.subsidies || FALLBACK_SUBSIDIES);
          })
          .catch(function () {
            if (statusDot) statusDot.className = "km-live-chip-dot is-fallback";
            if (statusText) statusText.textContent = "Backend offline — showing verified Govt Subsidies directory";
            if (updatedLabel) updatedLabel.textContent = "Start API on :8000 for live news";
            renderNews([]);
            renderSubsidies(FALLBACK_SUBSIDIES);
          })
          .finally(function () {
            if (refreshBtn) {
              refreshBtn.disabled = false;
              refreshBtn.textContent = "🔄 Refresh Live";
            }
          });
      }

      document.querySelectorAll("[data-salah-tab]").forEach(function (tabBtn) {
        tabBtn.addEventListener("click", function () {
          salahState.tab = tabBtn.getAttribute("data-salah-tab") || "all";
          document.querySelectorAll("[data-salah-tab]").forEach(function (b) {
            b.classList.toggle("is-active", b === tabBtn);
          });
          loadKrishiSalah(false);
        });
      });

      if (langSelect) {
        langSelect.addEventListener("change", function () {
          salahState.lang = langSelect.value || "all";
          loadKrishiSalah(false);
        });
      }

      var searchTimer = null;
      if (searchInput) {
        searchInput.addEventListener("input", function () {
          clearTimeout(searchTimer);
          searchTimer = setTimeout(function () {
            salahState.q = searchInput.value.trim();
            loadKrishiSalah(false);
          }, 260);
        });
      }

      if (refreshBtn) {
        refreshBtn.addEventListener("click", function () {
          loadKrishiSalah(true);
        });
      }

      loadKrishiSalah(false);
    }

    // ── 6. Real GPS Location & Contact Form Feedback ────────────────────────
    var locBtn = document.getElementById("km-detect-location");
    var locStatus = document.getElementById("km-form-status");
    var msgField = document.getElementById("km-contact-message");

    function showFormStatus(text, isError) {
      if (!locStatus) return;
      locStatus.textContent = text;
      locStatus.className = "km-form-status is-visible " + (isError ? "is-error" : "is-info");
    }

    if (locBtn) {
      locBtn.addEventListener("click", function () {
        if (!navigator.geolocation) {
          showFormStatus("आपका ब्राउज़र GPS लोकेशन सपोर्ट नहीं करता। कृपया अपना जिला संदेश में लिखें।", true);
          return;
        }
        locBtn.disabled = true;
        var origText = locBtn.textContent;
        locBtn.textContent = "Locating...";
        showFormStatus("आपकी लोकेशन प्राप्त की जा रही है... / Detecting your location...", false);

        navigator.geolocation.getCurrentPosition(
          function (pos) {
            var lat = pos.coords.latitude.toFixed(4);
            var lon = pos.coords.longitude.toFixed(4);
            var note = "[GPS Location: " + lat + ", " + lon + "]";
            if (msgField && msgField.value.indexOf("[GPS Location:") === -1) {
              msgField.value = (msgField.value.trim() ? msgField.value.trim() + "\n" : "") + note;
            }
            showFormStatus("लोकेशन जुड़ गई (" + lat + ", " + lon + ")। अब आप फॉर्म भेज सकते हैं या नजदीकी KVK चुन सकते हैं।", false);
            locBtn.disabled = false;
            locBtn.textContent = origText;
          },
          function () {
            showFormStatus("लोकेशन अनुमति नहीं मिली। कृपया अपना गाँव/जिला संदेश बॉक्स में लिखें।", true);
            locBtn.disabled = false;
            locBtn.textContent = origText;
          },
          { timeout: 8000 }
        );
      });
    }

    var contactForm = document.getElementById("request");
    if (contactForm) {
      contactForm.addEventListener("submit", function (e) {
        e.preventDefault();
        var nameInput = contactForm.querySelector('input[name="name"]');
        var phoneInput = contactForm.querySelector('input[name="phone"]');
        var msgInput = contactForm.querySelector('textarea[name="message"]');
        var honeyInput = contactForm.querySelector('input[name="_honey"]');

        var nameVal = nameInput ? nameInput.value.trim() : "";
        var phoneVal = phoneInput ? phoneInput.value.trim() : "";
        var msgVal = msgInput ? msgInput.value.trim() : "";

        if (nameVal.length < 2) {
          showFormStatus("कृपया अपना पूरा नाम लिखें। / Please enter your full name.", true);
          if (nameInput) nameInput.focus();
          return;
        }
        if (phoneVal.replace(/\D/g, "").length < 10) {
          showFormStatus("कृपया मान्य 10 अंकों का मोबाइल नंबर दर्ज करें। / Please enter a valid 10-digit phone number.", true);
          if (phoneInput) phoneInput.focus();
          return;
        }
        if (msgVal.length < 3) {
          showFormStatus("कृपया अपनी फसल या समस्या लिखें। / Please describe your crop issue or message.", true);
          if (msgInput) msgInput.focus();
          return;
        }

        var submitBtn = contactForm.querySelector('button[type="submit"]');
        var origBtnText = submitBtn ? submitBtn.textContent : "";
        if (submitBtn) {
          submitBtn.disabled = true;
          submitBtn.textContent = "Sending...";
        }
        showFormStatus("अनुरोध तुरंत भेजा जा रहा है... / Submitting callback request...", false);

        var payload = {
          name: nameVal,
          phone: phoneVal,
          message: msgVal,
          page: window.location.pathname.split("/").pop() || "index.html",
          honey: honeyInput ? honeyInput.value : "",
        };

        var endpoint = apiBase ? apiBase + "/api/callback" : "";
        if (!endpoint) {
          showFormStatus("API URL कॉन्फ़िगर नहीं है।", true);
          if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.textContent = origBtnText;
          }
          return;
        }

        fetch(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        })
          .then(function (r) {
            return r.json().then(function (data) {
              if (!r.ok) throw new Error((data && data.detail) || "HTTP " + r.status);
              return data;
            });
          })
          .then(function (data) {
            showFormStatus(
              "✅ धन्यवाद " + nameVal + "! आपका अनुरोध तुरंत दर्ज हो गया (Ref: " + data.reference_id + ")।",
              false
            );
            contactForm.reset();
          })
          .catch(function (err) {
            if (locStatus) {
              locStatus.innerHTML = "";
              locStatus.className = "km-form-status is-visible is-error";
              locStatus.appendChild(
                document.createTextNode(
                  "सर्वर अभी उपलब्ध नहीं है (" + (err.message || "offline") + ")। कृपया बाद में पुनः प्रयास करें।"
                )
              );
            }
          })
          .finally(function () {
            if (submitBtn) {
              submitBtn.disabled = false;
              submitBtn.textContent = origBtnText;
            }
          });
      });
    }
  });
})();
