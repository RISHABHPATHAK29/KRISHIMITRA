/**
 * KrishiMitra AI Chat Widget v2.2 — 9 Indian Languages + Voice + Live Schemes
 * Supports: auto, en, hi, bn, mr, pa, gu, ta, te, kn
 */
(function () {
  "use strict";

  var API_BASE = (window.KRISHIMITRA_API_BASE || "http://localhost:8000").replace(/\/$/, "");
  var STORAGE_KEY = "km_chat_state_v2";

  if (!document.querySelector('link[href*="chatwidget.css"]')) {
    var link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = "css/chatwidget.css";
    document.head.appendChild(link);
  }

  var SUPPORTED = ["auto", "en", "hi", "bn", "mr", "pa", "gu", "ta", "te", "kn"];

  var LOCALES = {
    en: "en-IN",
    hi: "hi-IN",
    bn: "bn-IN",
    mr: "mr-IN",
    pa: "pa-IN",
    gu: "gu-IN",
    ta: "ta-IN",
    te: "te-IN",
    kn: "kn-IN",
  };

  var LANG_OPTIONS = [
    { code: "auto", label: "Auto" },
    { code: "en", label: "English" },
    { code: "hi", label: "हिन्दी" },
    { code: "bn", label: "বাংলা" },
    { code: "mr", label: "मराठी" },
    { code: "pa", label: "ਪੰਜਾਬੀ" },
    { code: "gu", label: "ગુજરાતી" },
    { code: "ta", label: "தமிழ்" },
    { code: "te", label: "తెలుగు" },
    { code: "kn", label: "ಕನ್ನಡ" },
  ];

  var CHAT_I18N = {
    auto: {
      title: "कृषि मित्र AI",
      pill: "कृषि मित्र AI से पूछें",
      placeholder: "किसी भी भाषा में पूछें / Ask in any language...",
      welcome:
        "**नमस्ते किसान भाई/बहन!** मैं **कृषि मित्र AI** हूँ।\n\n" +
        "आप मुझसे **हिंदी, বাংলা, मराठी, ਪੰਜਾਬੀ, ગુજરાતી, தமிழ், తెలుగు, ಕನ್ನಡ या English** में फसल रोग, कीटनाशक मात्रा, **सरकारी सब्सिडी** और **ताज़ा भारतीय कृषि खबरों** के बारे में पूछ सकते हैं।",
      chips: [
        { label: "🍆 बैंगन छेदक की दवा?", query: "बैंगन में फल छेदक कीट के नियंत्रण की सुरक्षित दवा और मात्रा बताएं।" },
        { label: "🏛️ PM-KISAN / सरकारी सब्सिडी", query: "PM-KISAN और सोलर पंप (PM-KUSUM) सरकारी सब्सिडी की जानकारी और पात्रता बताएं।" },
        { label: "📰 आज की कृषि खबरें", query: "आज की ताज़ा भारतीय कृषि खबरें और फसल बीमा योजना अपडेट बताएं।" },
        { label: "⚠️ Banned pesticides check", query: "Which pesticides are banned in India and what are safe alternatives?" },
      ],
    },
    en: {
      title: "KrishiMitra AI",
      pill: "Ask KrishiMitra AI",
      placeholder: "Ask about crops, pests, or subsidies...",
      welcome:
        "**Namaste!** I am **KrishiMitra AI**.\n\n" +
        "Ask me about crop diseases, safe pesticide dosages, banned chemical warnings, **govt subsidies (PM-KISAN, PMFBY, PM-KUSUM)**, or **live Indian agri news**.",
      chips: [
        { label: "🍆 Brinjal fruit borer dosage?", query: "How do I control fruit borer in brinjal safely?" },
        { label: "🏛️ PM-KISAN & Solar Subsidy", query: "Explain eligibility and documents for PM-KISAN and PM-KUSUM solar pump subsidy." },
        { label: "📰 Today's Indian agri news", query: "Share today's top Indian agriculture news and Fasal Bima updates." },
        { label: "⚠️ Banned pesticides in India", query: "Which pesticides are banned in India and what are safe alternatives?" },
      ],
    },
    hi: {
      title: "कृषि मित्र AI",
      pill: "कृषि मित्र AI से पूछें",
      placeholder: "फसल, कीट या सब्सिडी पूछें...",
      welcome:
        "**नमस्ते किसान भाई/बहन!** मैं **कृषि मित्र AI** हूँ।\n\n" +
        "फसल रोग, कीटनाशक की सही मात्रा, **सरकारी सब्सिडी (PM-KISAN, PMFBY, PM-KUSUM)** और **ताज़ा कृषि खबरों** के बारे में हिंदी में पूछें।",
      chips: [
        { label: "🍆 बैंगन छेदक की दवा?", query: "बैंगन में फल छेदक कीट के नियंत्रण की सुरक्षित दवा और मात्रा बताएं।" },
        { label: "🏛️ PM-KISAN / सोलर पंप सब्सिडी", query: "PM-KISAN और PM-KUSUM सोलर पंप सब्सिडी की पात्रता और आवेदन प्रक्रिया बताएं।" },
        { label: "📰 आज की कृषि खबरें", query: "आज की ताज़ा भारतीय कृषि खबरें और फसल बीमा योजना अपडेट बताएं।" },
        { label: "⚠️ प्रतिबंधित कीटनाशक सूची", query: "भारत में कौन-कौन से कीटनाशक प्रतिबंधित हैं और उनके सुरक्षित विकल्प क्या हैं?" },
      ],
    },
    bn: {
      title: "কৃষি মিত্র AI",
      pill: "কৃষি মিত্র AI-কে জিজ্ঞাসা করুন",
      placeholder: "ফসল, পোকা বা ভর্তুকি নিয়ে প্রশ্ন করুন...",
      welcome:
        "**নমস্কার কৃষক বন্ধু!** আমি **কৃষি মিত্র AI**।\n\n" +
        "ফসলের রোগ, কীটনাশকের সঠিক মাত্রা, **সরকারি ভর্তুকি (PM-KISAN, PMFBY, PM-KUSUM)** এবং **ভারতের কৃষি সংবাদ** বাংলায় জিজ্ঞাসা করুন।",
      chips: [
        { label: "🍆 বেগুনের পোকার ওষুধ?", query: "বেগুনের ফল ছিদ্রকারী পোকা দমনের নিরাপদ ওষুধ ও মাত্রা বাংলায় বলুন।" },
        { label: "🏛️ PM-KISAN ও সোলার ভর্তুকি", query: "PM-KISAN ও PM-KUSUM সোলার পাম্প ভর্তুকির নিয়ম ও কাগজপত্র কী কী?" },
        { label: "📰 আজকের কৃষি খবর", query: "আজকের ভারতের প্রধান কৃষি সংবাদ ও শস্য বিমা আপডেট বাংলায় দিন।" },
        { label: "⚠️ নিষিদ্ধ কীটনাশক তালিকা", query: "ভারতে কোন কোন কীটনাশক নিষিদ্ধ এবং নিরাপদ বিকল্প কী?" },
      ],
    },
    mr: {
      title: "कृषी मित्र AI",
      pill: "कृषी मित्र AI ला विचारा",
      placeholder: "पीक, कीड किंवा अनुदानाबद्दल विचारा...",
      welcome:
        "**नमस्कार शेतकरी बंधू!** मी **कृषी मित्र AI** आहे.\n\n" +
        "पिकांचे रोग, कीटकनाशकांचे अचूक प्रमाण, **सरकारी अनुदान (PM-KISAN, PMFBY, PM-KUSUM)** व **ताज्या कृषी बातम्या** मराठीत विचारा.",
      chips: [
        { label: "🍆 वांगी फळ पोखरणारी अळी?", query: "वांग्यातील फळ पोखणाऱ्या अळीवर सुरक्षित औषध व प्रमाण मराठीत सांगा." },
        { label: "🏛️ PM-KISAN व सौर पंप अनुदान", query: "PM-KISAN आणि PM-KUSUM सौर पंप अनुदानासाठी पात्रता व कागदपत्रे सांगा." },
        { label: "📰 आजच्या कृषी बातम्या", query: "आजच्या ताज्या भारतीय कृषी बातम्या व पीक विमा अपडेट सांगा." },
        { label: "⚠️ बंदी असलेली कीटकनाशके", query: "भारतात कोणती कीटकनाशके बंदी आहेत आणि सुरक्षित पर्याय कोणते?" },
      ],
    },
    pa: {
      title: "ਕ੍ਰਿਸ਼ੀ ਮਿੱਤਰ AI",
      pill: "ਕ੍ਰਿਸ਼ੀ ਮਿੱਤਰ AI ਨੂੰ ਪੁੱਛੋ",
      placeholder: "ਫ਼ਸਲ, ਕੀੜੇ ਜਾਂ ਸਬਸਿਡੀ ਬਾਰੇ ਪੁੱਛੋ...",
      welcome:
        "**ਸਤ ਸ੍ਰੀ ਅਕਾਲ ਕਿਸਾਨ ਵੀਰੋ!** ਮੈਂ **ਕ੍ਰਿਸ਼ੀ ਮਿੱਤਰ AI** ਹਾਂ।\n\n" +
        "ਫ਼ਸਲਾਂ ਦੇ ਰੋਗ, ਦਵਾਈ ਦੀ ਸਹੀ ਮਾਤਰਾ, **ਸਰਕਾਰੀ ਸਬਸਿਡੀ (PM-KISAN, PMFBY, PM-KUSUM)** ਅਤੇ **ਖੇਤੀ ਖ਼ਬਰਾਂ** ਪੰਜਾਬੀ ਵਿੱਚ ਪੁੱਛੋ।",
      chips: [
        { label: "🍆 ਬੈਂਗਣ ਦੇ ਕੀੜੇ ਦੀ ਦਵਾਈ?", query: "ਬੈਂਗਣ ਵਿੱਚ ਫ਼ਲ ਛੇਦਕ ਕੀੜੇ ਲਈ ਸੁਰੱਖਿਅਤ ਦਵਾਈ ਅਤੇ ਮਾਤਰਾ ਪੰਜਾਬੀ ਵਿੱਚ ਦੱਸੋ।" },
        { label: "🏛️ PM-KISAN ਤੇ ਸੋਲਰ ਸਬਸਿਡੀ", query: "PM-KISAN ਅਤੇ PM-KUSUM ਸੋਲਰ ਪੰਪ ਸਬਸਿਡੀ ਦੀ ਯੋਗਤਾ ਤੇ ਦਸਤਾਵੇਜ਼ ਦੱਸੋ।" },
        { label: "📰 ਅੱਜ ਦੀਆਂ ਖੇਤੀ ਖ਼ਬਰਾਂ", query: "ਅੱਜ ਦੀਆਂ ਤਾਜ਼ਾ ਭਾਰਤੀ ਖੇਤੀ ਖ਼ਬਰਾਂ ਅਤੇ ਫ਼ਸਲ ਬੀਮਾ ਜਾਣਕਾਰੀ ਦਿਓ।" },
        { label: "⚠️ ਪਾਬੰਦੀਸ਼ੁਦਾ ਕੀਟਨਾਸ਼ਕ", query: "ਭਾਰਤ ਵਿੱਚ ਕਿਹੜੇ ਕੀਟਨਾਸ਼ਕ ਪਾਬੰਦੀਸ਼ੁਦਾ ਹਨ ਅਤੇ ਸੁਰੱਖਿਅਤ ਬਦਲ ਕੀ ਹਨ?" },
      ],
    },
    gu: {
      title: "કૃષિ મિત્ર AI",
      pill: "કૃષિ મિત્ર AI ને પૂછો",
      placeholder: "પાક, જીવાત કે સબસિડી પૂછો...",
      welcome:
        "**નમસ્તે ખેડૂત ભાઈ!** હું **કૃષિ મિત્ર AI** છું.\n\n" +
        "પાકના રોગો, દવાનું ચોક્કસ માપ, **સરકારી સબસિડી (PM-KISAN, PMFBY, PM-KUSUM)** અને **તાજા કૃષિ સમાચાર** ગુજરાતીમાં પૂછો.",
      chips: [
        { label: "🍆 રીંગણની ઈયળની દવા?", query: "રીંગણમાં ફળ કોરી ખાનાર ઈયળ માટે સુરક્ષિત દવા અને માપ ગુજરાતીમાં જણાવો." },
        { label: "🏛️ PM-KISAN અને સોલર સબસિડી", query: "PM-KISAN અને PM-KUSUM સોલર પંપ સબસિડીની પાત્રતા અને દસ્તાવેજો જણાવો." },
        { label: "📰 આજના કૃષિ સમાચાર", query: "આજના ભારતના મુખ્ય કૃષિ સમાચાર અને પાક વીમા અપડેટ આપો." },
        { label: "⚠️ પ્રતિબંધિત જંતુનાશકો", query: "ભારતમાં કયા જંતુનાશકો પ્રતિબંધિત છે અને સુરક્ષિત વિકલ્પો કયા છે?" },
      ],
    },
    ta: {
      title: "கிருஷி மித்ரா AI",
      pill: "கிருஷி மித்ரா AI-யிடம் கேளுங்கள்",
      placeholder: "பயிர், பூச்சி அல்லது மானியம் கேளுங்கள்...",
      welcome:
        "**வணக்கம் விவசாயி நண்பரே!** நான் **கிருஷி மித்ரா AI**.\n\n" +
        "பயிர் நோய்கள், சரியான பூச்சிக்கொல்லி அளவு, **அரசு மானியங்கள் (PM-KISAN, PMFBY, PM-KUSUM)** மற்றும் **வேளாண் செய்திகளை** தமிழில் கேளுங்கள்.",
      chips: [
        { label: "🍆 கத்திரி புழு மருந்து அளவு?", query: "கத்திரி காய்த்துளைப்பான் புழு கட்டுப்பாட்டிற்கான பாதுகாப்பான மருந்து அளவை தமிழில் சொல்லுங்கள்." },
        { label: "🏛️ PM-KISAN & சோலார் மானியம்", query: "PM-KISAN மற்றும் PM-KUSUM சோலார் பம்ப் மானிய தகுதி மற்றும் ஆவணங்கள் என்ன?" },
        { label: "📰 இன்றைய வேளாண் செய்திகள்", query: "இன்றைய இந்திய வேளாண் செய்திகள் மற்றும் பயிர் காப்பீட்டுத் திட்ட விவரம் தருக." },
        { label: "⚠️ தடைசெய்யப்பட்ட பூச்சிக்கொல்லிகள்", query: "இந்தியாவில் தடைசெய்யப்பட்ட பூச்சிக்கொல்லிகள் மற்றும் பாதுகாப்பான மாற்றுகள் எவை?" },
      ],
    },
    te: {
      title: "కృషి మిత్ర AI",
      pill: "కృషి మిత్ర AI ని అడగండి",
      placeholder: "పంట, పురుగు లేదా సబ్సిడీ అడగండి...",
      welcome:
        "**నమస్కారం రైతు సోదరా!** నేను **కృషి మిత్ర AI**.\n\n" +
        "పంట రోగాలు, మందుల సరైన మోతాదు, **ప్రభుత్వ సబ్సిడీలు (PM-KISAN, PMFBY, PM-KUSUM)** మరియు **వ్యవసాయ వార్తలను** తెలుగులో అడగండి.",
      chips: [
        { label: "🍆 వంకాయ పురుగు మందు మోతాదు?", query: "వంకాయలో కాయ తొలుచు పురుగు నివారణకు సురక్షితమైన మందు మోతాదు తెలుగులో చెప్పండి." },
        { label: "🏛️ PM-KISAN & సోలార్ సబ్సిడీ", query: "PM-KISAN మరియు PM-KUSUM సోలార్ పంప్ సబ్సిడీ అర్హత, పత్రాలు చెప్పండి." },
        { label: "📰 నేటి వ్యవసాయ వార్తలు", query: "నేటి భారత వ్యవసాయ వార్తలు మరియు పంట బీమా అప్‌డేట్స్ చెప్పండి." },
        { label: "⚠️ నిషేధిత పురుగుమందులు", query: "భారతదేశంలో నిషేధిత పురుగుమందులు ఏవి మరియు సురక్షిత ప్రత్యామ్నాయాలు ఏవి?" },
      ],
    },
    kn: {
      title: "ಕೃಷಿ ಮಿತ್ರ AI",
      pill: "ಕೃಷಿ ಮಿತ್ರ AI ಅನ್ನು ಕೇಳಿ",
      placeholder: "ಬೆಳೆ, ಕೀಟ ಅಥವಾ ಸಬ್ಸಿಡಿ ಕೇಳಿ...",
      welcome:
        "**ನಮಸ್ಕಾರ ರೈತ ಬಾಂಧವರೇ!** ನಾನು **ಕೃಷಿ ಮಿತ್ರ AI**.\n\n" +
        "ಬೆಳೆ ರೋಗಗಳು, ಸುರಕ್ಷಿತ ಔಷಧ ಪ್ರಮಾಣ, **ಸರ್ಕಾರಿ ಸಬ್ಸಿಡಿಗಳು (PM-KISAN, PMFBY, PM-KUSUM)** ಮತ್ತು **ಕೃಷಿ ಸುದ್ದಿಗಳನ್ನು** ಕನ್ನಡದಲ್ಲಿ ಕೇಳಿ.",
      chips: [
        { label: "🍆 ಬದನೆ ಹುಳು ನಿಯಂತ್ರಣ ಔಷಧ?", query: "ಬದನೆಕಾಯಿ ಕೊರೆಯುವ ಹುಳುವಿಗೆ ಸುರಕ್ಷಿತ ಔಷಧಿ ಮತ್ತು ಪ್ರಮಾಣವನ್ನು ಕನ್ನಡದಲ್ಲಿ ತಿಳಿಸಿ." },
        { label: "🏛️ PM-KISAN & ಸೋಲಾರ್ ಸಬ್ಸಿಡಿ", query: "PM-KISAN ಮತ್ತು PM-KUSUM ಸೋಲಾರ್ ಪಂಪ್ ಸಬ್ಸಿಡಿ ಅರ್ಹತೆ ಮತ್ತು ದಾಖಲೆಗಳನ್ನು ತಿಳಿಸಿ." },
        { label: "📰 ಇಂದಿನ ಕೃಷಿ ಸುದ್ದಿಗಳು", query: "ಇಂದಿನ ಭಾರತೀಯ ಕೃಷಿ ಸುದ್ದಿಗಳು ಮತ್ತು ಬೆಳೆ ವಿಮೆ ಮಾಹಿತಿ ನೀಡಿ." },
        { label: "⚠️ ನಿಷೇಧಿತ ಕೀಟನಾಶಕಗಳು", query: "ಭಾರತದಲ್ಲಿ ನಿಷೇಧಿತ ಕೀಟನಾಶಕಗಳು ಯಾವುವು ಮತ್ತು ಸುರಕ್ಷಿತ ಪರ್ಯಾಯಗಳು ಯಾವುವು?" },
      ],
    },
  };

  var UI_STATIC = {
    thinking: "Searching verified Q&As & live updates...",
    offlineErr:
      "AI server is currently unreachable. Please **Retry** in a moment or call **Kisan Call Centre (1800-180-1551)**.",
    footer: "Verified KrishiMitra DB • Azure OpenAI • 9 Indian Languages",
  };

  var state = {
    isOpen: false,
    isExpanded: false,
    isTyping: false,
    language: "auto",
    history: [],
    apiOnline: null,
  };

  function getLangBundle() {
    return CHAT_I18N[state.language] || CHAT_I18N.auto;
  }

  function saveState() {
    try {
      sessionStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          language: state.language,
          history: state.history.slice(-20),
        })
      );
    } catch (_) {}
  }

  function loadState() {
    try {
      var raw = sessionStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      var parsed = JSON.parse(raw);
      if (parsed && Array.isArray(parsed.history)) state.history = parsed.history;
      if (parsed && SUPPORTED.indexOf(parsed.language) !== -1) state.language = parsed.language;
    } catch (_) {}
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatInline(escaped) {
    return escaped
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/(^|[^*])\*([^*]+)\*(?!\*)/g, "$1<em>$2</em>");
  }

  function renderMarkdown(text) {
    var safe = escapeHtml(text || "");
    var lines = safe.split(/\r?\n/);
    var html = [];
    var inList = false;
    var listTag = "ul";

    function closeList() {
      if (inList) {
        html.push("</" + listTag + ">");
        inList = false;
      }
    }

    lines.forEach(function (line) {
      var trimmed = line.trim();
      var hMatch = trimmed.match(/^#{1,4}\s+(.*)$/);
      var ulMatch = trimmed.match(/^[-*•]\s+(.*)$/);
      var olMatch = trimmed.match(/^\d+\.\s+(.*)$/);

      if (hMatch) {
        closeList();
        html.push("<p><strong>" + formatInline(hMatch[1]) + "</strong></p>");
      } else if (ulMatch) {
        if (!inList || listTag !== "ul") {
          closeList();
          listTag = "ul";
          html.push("<ul>");
          inList = true;
        }
        html.push("<li>" + formatInline(ulMatch[1]) + "</li>");
      } else if (olMatch) {
        if (!inList || listTag !== "ol") {
          closeList();
          listTag = "ol";
          html.push("<ol>");
          inList = true;
        }
        html.push("<li>" + formatInline(olMatch[1]) + "</li>");
      } else if (!trimmed) {
        closeList();
      } else {
        closeList();
        html.push("<p>" + formatInline(trimmed) + "</p>");
      }
    });
    closeList();
    return '<div class="km-md">' + html.join("") + "</div>";
  }

  function detectSpeakLocale(text) {
    var ranges = [
      ["bn-IN", /[\u0980-\u09FF]/g],
      ["pa-IN", /[\u0A00-\u0A7F]/g],
      ["gu-IN", /[\u0A80-\u0AFF]/g],
      ["ta-IN", /[\u0B80-\u0BFF]/g],
      ["te-IN", /[\u0C00-\u0C7F]/g],
      ["kn-IN", /[\u0C80-\u0CFF]/g],
      ["dev", /[\u0900-\u097F]/g],
    ];
    var bestCode = "en-IN";
    var bestLen = 0;
    ranges.forEach(function (pair) {
      var cnt = (text.match(pair[1]) || []).length;
      if (cnt > bestLen) {
        bestLen = cnt;
        bestCode = pair[0];
      }
    });
    if (bestLen < 3) return LOCALES[state.language] || "en-IN";
    if (bestCode === "dev") return state.language === "mr" ? "mr-IN" : "hi-IN";
    return bestCode;
  }

  var activeSpeakBtn = null;

  function stopSpeaking() {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    if (activeSpeakBtn) {
      activeSpeakBtn.classList.remove("is-speaking");
      activeSpeakBtn.textContent = "🔊 Listen";
      activeSpeakBtn = null;
    }
  }

  function toggleSpeak(text, btn) {
    if (!("speechSynthesis" in window)) return;
    if (activeSpeakBtn === btn) {
      stopSpeaking();
      return;
    }
    stopSpeaking();

    var clean = text.replace(/[*_`#⚠️📍]/g, "");
    var utter = new SpeechSynthesisUtterance(clean);
    utter.lang = detectSpeakLocale(clean);
    utter.rate = 0.96;

    activeSpeakBtn = btn;
    btn.classList.add("is-speaking");
    btn.textContent = "⏹ Stop";

    utter.onend = stopSpeaking;
    utter.onerror = stopSpeaking;
    window.speechSynthesis.speak(utter);
  }

  function buildWidget() {
    var bundle = getLangBundle();
    var optsHtml = LANG_OPTIONS.map(function (o) {
      return '<option value="' + o.code + '">' + o.label + "</option>";
    }).join("");

    var wrapper = document.createElement("div");
    wrapper.id = "km-widget";
    wrapper.innerHTML = [
      '<div id="km-panel" role="dialog" aria-label="KrishiMitra AI Assistant" aria-live="polite">',
      '  <div id="km-header">',
      '    <div class="km-head-left">',
      '      <div class="km-bot-avatar" aria-hidden="true">🌾</div>',
      '      <div id="km-header-info">',
      '        <span id="km-title">' + bundle.title + "</span>",
      '        <span id="km-status-row"><span class="km-status-dot" id="km-status-dot"></span><span id="km-status-text">Checking status...</span></span>',
      "      </div>",
      "    </div>",
      '    <div class="km-head-controls">',
      '      <select id="km-chat-lang" class="km-chat-lang-select" aria-label="Chat Language">' + optsHtml + "</select>",
      '      <button type="button" class="km-icon-btn" id="km-expand" title="Expand chat" aria-label="Expand chat">',
      '        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>',
      "      </button>",
      '      <button type="button" class="km-icon-btn" id="km-clear" title="New conversation" aria-label="Clear conversation">',
      '        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>',
      "      </button>",
      '      <button type="button" class="km-icon-btn" id="km-close" title="Close" aria-label="Close chat">',
      '        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>',
      "      </button>",
      "    </div>",
      "  </div>",
      '  <div id="km-messages"></div>',
      '  <div id="km-input-area">',
      '    <textarea id="km-input" rows="1" placeholder="' + bundle.placeholder + '" maxlength="1000" aria-label="Ask KrishiMitra"></textarea>',
      '    <button type="button" id="km-mic" title="Voice input" aria-label="Voice input" style="display:none;">',
      '      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg>',
      "    </button>",
      '    <button type="button" id="km-send" aria-label="Send message">',
      '      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>',
      "    </button>",
      "  </div>",
      '  <div id="km-footer">' + UI_STATIC.footer + "</div>",
      "</div>",
      '<div id="km-launcher-wrap">',
      '  <button type="button" id="km-launcher-pill">' + bundle.pill + "</button>",
      '  <button type="button" id="km-launcher" aria-label="Open KrishiMitra AI Chat">',
      '    <svg class="km-icon-chat" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
      '    <svg class="km-icon-close" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>',
      '    <span class="km-badge" id="km-badge" style="display:none">1</span>',
      "  </button>",
      "</div>",
    ].join("");
    document.body.appendChild(wrapper);
  }

  function scrollMessagesToBottom() {
    var msgs = document.getElementById("km-messages");
    if (msgs) msgs.scrollTop = msgs.scrollHeight;
  }

  function renderChips(chips, container) {
    if (!chips || !chips.length) return;
    var row = document.createElement("div");
    row.className = "km-chips-row";
    chips.forEach(function (item) {
      var label = typeof item === "string" ? item : item.label;
      var query = typeof item === "string" ? item : item.query;
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "km-chip";
      btn.textContent = label;
      btn.addEventListener("click", function () {
        askQuestion(query);
      });
      row.appendChild(btn);
    });
    container.appendChild(row);
  }

  function appendMessage(role, text, meta) {
    meta = meta || {};
    var msgs = document.getElementById("km-messages");
    msgs.querySelectorAll(".km-followup-wrap").forEach(function (el) { el.remove(); });

    var wrap = document.createElement("div");
    wrap.className = "km-msg-wrap km-msg-wrap--" + role;

    var bubble = document.createElement("div");
    bubble.className = "km-msg km-msg-" + role;

    var hasWarn = role === "assistant" && (meta.has_banned_warning || text.indexOf("⚠️") !== -1);
    if (hasWarn) {
      bubble.classList.add("km-msg-warning");
      var warnBanner = document.createElement("div");
      warnBanner.className = "km-safety-banner";
      warnBanner.textContent = "⚠️ Pesticide Safety Alert / कीटनाशक सुरक्षा चेतावनी";
      bubble.appendChild(warnBanner);
    }

    var contentDiv = document.createElement("div");
    if (role === "assistant") {
      contentDiv.innerHTML = renderMarkdown(text);
    } else {
      var p = document.createElement("p");
      p.textContent = text;
      p.innerHTML = p.innerHTML.replace(/\n/g, "<br>");
      contentDiv.appendChild(p);
    }
    bubble.appendChild(contentDiv);

    if (role === "assistant" && !meta.isWelcome) {
      var footer = document.createElement("div");
      footer.className = "km-msg-footer";

      var sourceDrawer = null;
      if (meta.sources && meta.sources.length) {
        var pill = document.createElement("button");
        pill.type = "button";
        pill.className = "km-source-pill";
        var cropTag = meta.crop_detected ? " • " + meta.crop_detected : "";
        pill.textContent = "📚 " + meta.sources.length + " Verified" + cropTag;

        sourceDrawer = document.createElement("div");
        sourceDrawer.className = "km-source-drawer";
        meta.sources.forEach(function (src) {
          var item = document.createElement("div");
          item.className = "km-source-item";
          var tag = [src.crop, src.pest].filter(Boolean).join(" / ");
          item.innerHTML =
            "<strong>" + escapeHtml(tag || "Agri Advisory") + ":</strong> " +
            escapeHtml(src.question || "");
          sourceDrawer.appendChild(item);
        });

        pill.addEventListener("click", function () {
          sourceDrawer.classList.toggle("is-open");
        });
        footer.appendChild(pill);
      }

      var actions = document.createElement("div");
      actions.className = "km-msg-actions";

      if ("speechSynthesis" in window) {
        var speakBtn = document.createElement("button");
        speakBtn.type = "button";
        speakBtn.className = "km-action-btn";
        speakBtn.textContent = "🔊 Listen";
        speakBtn.addEventListener("click", function () { toggleSpeak(text, speakBtn); });
        actions.appendChild(speakBtn);
      }

      var copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "km-action-btn";
      copyBtn.textContent = "📋 Copy";
      copyBtn.addEventListener("click", function () {
        if (navigator.clipboard) {
          navigator.clipboard.writeText(text).then(function () {
            copyBtn.textContent = "✓ Copied";
            setTimeout(function () { copyBtn.textContent = "📋 Copy"; }, 1600);
          });
        }
      });
      actions.appendChild(copyBtn);
      footer.appendChild(actions);

      bubble.appendChild(footer);
      if (sourceDrawer) bubble.appendChild(sourceDrawer);
    }

    if (meta.retryQuery) {
      var retryBtn = document.createElement("button");
      retryBtn.type = "button";
      retryBtn.className = "km-retry-btn";
      retryBtn.textContent = "↻ Retry";
      retryBtn.addEventListener("click", function () {
        wrap.remove();
        askQuestion(meta.retryQuery, true);
      });
      bubble.appendChild(retryBtn);
    }

    wrap.appendChild(bubble);

    if (meta.isWelcome) {
      renderChips(getLangBundle().chips, wrap);
    } else if (meta.suggested_followups && meta.suggested_followups.length) {
      var fWrap = document.createElement("div");
      fWrap.className = "km-followup-wrap";
      renderChips(meta.suggested_followups, fWrap);
      wrap.appendChild(fWrap);
    }

    msgs.appendChild(wrap);
    scrollMessagesToBottom();
  }

  function renderInitialConversation() {
    var msgs = document.getElementById("km-messages");
    if (!msgs) return;
    msgs.innerHTML = "";
    appendMessage("assistant", getLangBundle().welcome, { isWelcome: true });
    if (state.history.length > 0) {
      state.history.forEach(function (item) {
        appendMessage(item.role, item.content, item.meta || {});
      });
    }
  }

  function showTypingIndicator() {
    removeTypingIndicator();
    var msgs = document.getElementById("km-messages");
    var div = document.createElement("div");
    div.className = "km-typing-box";
    div.id = "km-typing-indicator";
    div.innerHTML =
      '<div class="km-dots"><span></span><span></span><span></span></div>' +
      "<span>" + UI_STATIC.thinking + "</span>";
    msgs.appendChild(div);
    scrollMessagesToBottom();
  }

  function removeTypingIndicator() {
    var el = document.getElementById("km-typing-indicator");
    if (el) el.remove();
  }

  function checkHealth() {
    var dot = document.getElementById("km-status-dot");
    var txt = document.getElementById("km-status-text");
    if (!dot || !txt) return;

    fetch(API_BASE + "/api/health")
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (data) {
        if (data && data.status === "ok") {
          state.apiOnline = true;
          dot.className = "km-status-dot is-online";
          var countLabel = data.record_count ? data.record_count + " Q&As" : "DB Ready";
          txt.textContent = "Online • " + countLabel + (data.llm === "connected" ? " • AI" : "");
        } else {
          throw new Error("unhealthy");
        }
      })
      .catch(function () {
        state.apiOnline = false;
        dot.className = "km-status-dot is-offline";
        txt.textContent = "API Offline — start backend on :8000";
      });
  }

  function askQuestion(rawText, skipUserBubble) {
    if (state.isTyping) return;
    var text = (rawText || "").trim();
    if (!text) return;

    if (!state.isOpen) openPanel();

    var input = document.getElementById("km-input");
    var sendBtn = document.getElementById("km-send");

    if (!skipUserBubble) {
      appendMessage("user", text);
      state.history.push({ role: "user", content: text });
      saveState();
    }

    if (input && input.value.trim() === text) {
      input.value = "";
      input.style.height = "auto";
    }

    state.isTyping = true;
    if (sendBtn) sendBtn.disabled = true;
    showTypingIndicator();

    var apiHistory = state.history
      .slice(-7, -1)
      .map(function (h) { return { role: h.role, content: h.content }; });

    fetch(API_BASE + "/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: text,
        history: apiHistory,
        language: state.language,
      }),
    })
      .then(function (res) {
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      })
      .then(function (data) {
        removeTypingIndicator();
        var reply = (data && data.reply) || UI_STATIC.offlineErr;
        var meta = {
          sources: data.sources || [],
          crop_detected: data.crop_detected || null,
          has_banned_warning: Boolean(data.has_banned_warning),
          suggested_followups: data.suggested_followups || [],
        };
        appendMessage("assistant", reply, meta);
        state.history.push({ role: "assistant", content: reply, meta: meta });
        saveState();
        state.isTyping = false;
        if (sendBtn) sendBtn.disabled = false;
        var dot = document.getElementById("km-status-dot");
        if (dot && !dot.classList.contains("is-online")) checkHealth();
      })
      .catch(function () {
        removeTypingIndicator();
        appendMessage("assistant", UI_STATIC.offlineErr, { retryQuery: text });
        state.isTyping = false;
        if (sendBtn) sendBtn.disabled = false;
      });
  }

  function sendFromInput() {
    var input = document.getElementById("km-input");
    if (!input) return;
    var val = input.value.trim();
    if (!val) return;
    input.value = "";
    input.style.height = "auto";
    askQuestion(val);
  }

  function openPanel() {
    state.isOpen = true;
    document.getElementById("km-panel").classList.add("km-open");
    document.getElementById("km-launcher").classList.add("km-active");
    document.getElementById("km-launcher-pill").classList.add("km-hidden");
    document.getElementById("km-badge").style.display = "none";

    var msgs = document.getElementById("km-messages");
    if (!msgs.hasChildNodes()) {
      renderInitialConversation();
    }
    if (state.apiOnline === null) {
      checkHealth();
    }
    setTimeout(function () {
      var inp = document.getElementById("km-input");
      if (inp) inp.focus();
    }, 120);
  }

  function closePanel() {
    state.isOpen = false;
    stopSpeaking();
    document.getElementById("km-panel").classList.remove("km-open");
    document.getElementById("km-launcher").classList.remove("km-active");
    document.getElementById("km-launcher-pill").classList.remove("km-hidden");
  }

  function clearChat() {
    stopSpeaking();
    state.history = [];
    saveState();
    renderInitialConversation();
  }

  function setLanguage(lang) {
    if (SUPPORTED.indexOf(lang) === -1) return;
    state.language = lang;
    saveState();

    var bundle = getLangBundle();
    var sel = document.getElementById("km-chat-lang");
    if (sel) sel.value = lang;

    var titleEl = document.getElementById("km-title");
    if (titleEl) titleEl.textContent = bundle.title;

    var pillEl = document.getElementById("km-launcher-pill");
    if (pillEl) pillEl.textContent = bundle.pill;

    var inp = document.getElementById("km-input");
    if (inp) inp.setAttribute("placeholder", bundle.placeholder);

    var msgs = document.getElementById("km-messages");
    if (msgs && msgs.hasChildNodes() && state.history.length === 0) {
      renderInitialConversation();
    }
  }

  function setupVoiceInput() {
    var SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    var micBtn = document.getElementById("km-mic");
    if (!SpeechRec || !micBtn) return;

    micBtn.style.display = "inline-flex";
    var recognition = null;
    var listening = false;

    micBtn.addEventListener("click", function () {
      if (listening && recognition) {
        recognition.stop();
        return;
      }
      recognition = new SpeechRec();
      recognition.lang = LOCALES[state.language] || "hi-IN";
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;

      listening = true;
      micBtn.classList.add("is-listening");

      recognition.onresult = function (event) {
        var transcript = event.results && event.results[0] && event.results[0][0]
          ? event.results[0][0].transcript
          : "";
        if (transcript) {
          var inp = document.getElementById("km-input");
          inp.value = (inp.value ? inp.value + " " : "") + transcript;
          inp.focus();
        }
      };
      recognition.onend = function () {
        listening = false;
        micBtn.classList.remove("is-listening");
      };
      recognition.onerror = function () {
        listening = false;
        micBtn.classList.remove("is-listening");
      };
      recognition.start();
    });
  }

  function init() {
    loadState();
    buildWidget();
    setLanguage(state.language);
    setupVoiceInput();

    document.getElementById("km-launcher").addEventListener("click", function () {
      state.isOpen ? closePanel() : openPanel();
    });
    document.getElementById("km-launcher-pill").addEventListener("click", openPanel);
    document.getElementById("km-close").addEventListener("click", closePanel);
    document.getElementById("km-clear").addEventListener("click", clearChat);
    document.getElementById("km-expand").addEventListener("click", function () {
      state.isExpanded = !state.isExpanded;
      document.getElementById("km-panel").classList.toggle("km-expanded", state.isExpanded);
    });
    document.getElementById("km-send").addEventListener("click", sendFromInput);

    var langSel = document.getElementById("km-chat-lang");
    if (langSel) {
      langSel.addEventListener("change", function () {
        setLanguage(langSel.value);
      });
    }

    var input = document.getElementById("km-input");
    input.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendFromInput();
      }
    });
    input.addEventListener("input", function () {
      this.style.height = "auto";
      this.style.height = Math.min(this.scrollHeight, 110) + "px";
    });

    setTimeout(function () {
      if (!state.isOpen && state.history.length === 0) {
        var badge = document.getElementById("km-badge");
        if (badge) badge.style.display = "flex";
      }
    }, 3500);

    if (window.location.hash === "#chat") {
      openPanel();
    }
  }

  window.KrishiMitraChat = {
    open: openPanel,
    close: closePanel,
    ask: function (prompt) { askQuestion(prompt); },
    clear: clearChat,
    setLanguage: setLanguage,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
