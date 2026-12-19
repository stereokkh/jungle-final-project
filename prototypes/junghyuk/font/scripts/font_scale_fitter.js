/**
 * MiMake 자막 폰트 허용 목록 검증기 · 사전 로더 · 글자 높이/하단선 자동 보정기
 * 기준 구현: 자막웹_할일정리.html (320~326줄 ink/fit 알고리즘 일반화)
 * 브라우저(window.MiMakeFonts)와 Node.js(CommonJS module.exports) 양쪽에서 동작한다.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.MiMakeFonts = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var DEFAULT_FONT_KEY = 'pretendard';
  var REF_CHARS = ['당', '장', '문', '쾅', '온', '말', '를'];

  var FONT_TABLE = {
    'pretendard': { tier: 1, grade: 'A', weight: 400, fallback: "'Pretendard', 'Malgun Gothic', sans-serif" },
    'maruburi': { tier: 1, grade: 'A', weight: 700, fallback: "'MaruBuri', 'Batang', serif" },
    'nanum-square-round': { tier: 1, grade: 'A', weight: 700, fallback: "'NanumSquareRound', 'Malgun Gothic', sans-serif" },
    'd2coding': { tier: 1, grade: 'A', weight: 400, fallback: "'D2Coding', 'Consolas', monospace" },
    'gmarket-sans': { tier: 2, grade: 'B', weight: 700, fallback: "'Pretendard', 'Malgun Gothic', sans-serif" },
    'paperlogy-extrabold': { tier: 2, grade: 'B', weight: 800, fallback: "'Pretendard', 'Malgun Gothic', sans-serif" },
    'nanum-barunpen': { tier: 2, grade: 'B', weight: 700, fallback: "'Malgun Gothic', sans-serif" },
    'hakgyo-mulgyeol': { tier: 2, grade: 'C', weight: 700, fallback: "'Pretendard', sans-serif" },
    'hakgyo-dunggeunmiso': { tier: 2, grade: 'B', weight: 700, fallback: "'NanumSquareRound', sans-serif" },
    'naver-handletter': { tier: 2, grade: 'B', weight: 400, fallback: "'Malgun Gothic', sans-serif" },
    'hakgyo-butpen': { tier: 3, grade: 'C', weight: 700, fallback: "'MaruBuri', serif" },
    'bm-kkubulim': { tier: 3, grade: 'C', weight: 400, fallback: "'NanumSquareRound', sans-serif" },
    'galmuri14': { tier: 3, grade: 'C', weight: 400, fallback: "'D2Coding', monospace" },
    'hs-winter-snow': { tier: 3, grade: 'C', weight: 400, fallback: "'Pretendard', sans-serif" },
    'hakgyo-geurimilgi': { tier: 3, grade: 'B', weight: 400, fallback: "'Malgun Gothic', sans-serif" }
  };

  var ALIAS_MAP = {
    'pretendard-regular': 'pretendard',
    'pretendard-bold': 'pretendard',
    '고딕': 'pretendard',
    'maru-buri': 'maruburi',
    'maruburi-regular': 'maruburi',
    'maruburi-bold': 'maruburi',
    'marub': 'maruburi',
    '명조': 'maruburi',
    'nanum-round': 'nanum-square-round',
    'nanumsquareround': 'nanum-square-round',
    '둥근 글꼴': 'nanum-square-round',
    'd2-coding': 'd2coding',
    'nanum-gothic-coding': 'd2coding',
    '고정폭': 'd2coding',
    'gmarket-bold': 'gmarket-sans',
    'gmarket-medium': 'gmarket-sans',
    'gmarketb': 'gmarket-sans',
    'gmarketsans': 'gmarket-sans',
    'paperlogy': 'paperlogy-extrabold',
    'paperlogy-800': 'paperlogy-extrabold',
    'nanum-pen': 'nanum-barunpen',
    'barunpen': 'nanum-barunpen',
    'penb': 'nanum-barunpen',
    'nanumbarunpen': 'nanum-barunpen',
    'mulgyeol': 'hakgyo-mulgyeol',
    'tthakgyoansimmulgyeolb': 'hakgyo-mulgyeol',
    'dunggeunmiso': 'hakgyo-dunggeunmiso',
    'hakgyoansimdunggeunmiso': 'hakgyo-dunggeunmiso',
    'handletter': 'naver-handletter',
    'sonpyeonji': 'naver-handletter',
    'nanumsonpyeonjice': 'naver-handletter',
    'butpen': 'hakgyo-butpen',
    'hakgyoansimbutpenb': 'hakgyo-butpen',
    'kkubulim': 'bm-kkubulim',
    'bmkkubulim': 'bm-kkubulim',
    'galmuri': 'galmuri14',
    'winter-snow': 'hs-winter-snow',
    'hsgyeoulnoonkott20': 'hs-winter-snow',
    'geurimilgi': 'hakgyo-geurimilgi',
    'hakgyoansimgeurimilgi': 'hakgyo-geurimilgi'
  };

  var STYLE_MODES = {
    'default': { allowedTiers: [1], forcedFontKey: null },
    'large': { allowedTiers: [1], forcedFontKey: 'pretendard' },
    'speaker': { allowedTiers: [1], forcedFontKey: null },
    'sfx': { allowedTiers: [1, 2, 3], forcedFontKey: null },
    'visual': { allowedTiers: [1], forcedFontKey: 'pretendard' }
  };

  function resolveAllowedFontKey(inputKey, options) {
    var opts = options || {};
    var modeName = opts.styleMode || 'sfx';
    var mode = STYLE_MODES[modeName] || STYLE_MODES.sfx;

    if (mode.forcedFontKey) {
      return mode.forcedFontKey;
    }
    if (typeof inputKey !== 'string' || !inputKey.trim()) {
      return DEFAULT_FONT_KEY;
    }

    var trimmed = inputKey.trim();
    var lowered = trimmed.toLowerCase();
    var canonical = FONT_TABLE[lowered]
      ? lowered
      : (ALIAS_MAP[trimmed] || ALIAS_MAP[lowered] || DEFAULT_FONT_KEY);

    var entry = FONT_TABLE[canonical];
    if (!entry) {
      return DEFAULT_FONT_KEY;
    }
    if (opts.allowTier3 === false && entry.tier === 3) {
      return DEFAULT_FONT_KEY;
    }
    if (mode.allowedTiers.indexOf(entry.tier) === -1) {
      return DEFAULT_FONT_KEY;
    }
    // 일반 본문 대사(cueType === 'dialogue', strong !== true)에 등급 C(효과음 전용) 투입 방지
    if (opts.isLongDialogue && entry.grade === 'C') {
      return DEFAULT_FONT_KEY;
    }
    return canonical;
  }

  function buildFontStack(fontKey) {
    var key = resolveAllowedFontKey(fontKey);
    var entry = FONT_TABLE[key];
    return "'" + key + "', " + entry.fallback;
  }

  function extractUsedFonts(trackJson, options) {
    var opts = options || {};
    var seen = {};
    var list = [];

    function add(rawKey) {
      var resolved = resolveAllowedFontKey(rawKey, opts);
      if (!seen[resolved]) {
        seen[resolved] = true;
        list.push(resolved);
      }
    }

    add(DEFAULT_FONT_KEY);
    if (!trackJson || typeof trackJson !== 'object') {
      return list;
    }
    if (trackJson.styles && typeof trackJson.styles === 'object') {
      Object.keys(trackJson.styles).forEach(function (styleName) {
        var st = trackJson.styles[styleName];
        if (st && st.fontKey) add(st.fontKey);
      });
    }
    if (Array.isArray(trackJson.cues)) {
      trackJson.cues.forEach(function (cue) {
        if (!cue) return;
        if (cue.fontKey) add(cue.fontKey);
        if (cue.styleOverride && cue.styleOverride.fontKey) add(cue.styleOverride.fontKey);
        if (Array.isArray(cue.words)) {
          cue.words.forEach(function (w) {
            if (w && w.fontKey) add(w.fontKey);
          });
        }
      });
    }
    return list;
  }

  function preloadUsedFonts(fontKeys, samplePx) {
    var px = samplePx || 32;
    var keys = Array.isArray(fontKeys) && fontKeys.length ? fontKeys : [DEFAULT_FONT_KEY];
    var normalized = keys.map(function (k) { return resolveAllowedFontKey(k); });

    if (typeof document === 'undefined' || !document.fonts || !document.fonts.load) {
      return Promise.resolve(normalized);
    }
    var tasks = normalized.map(function (key) {
      return document.fonts.load(px + "px '" + key + "'", REF_CHARS.join('')).then(
        function () { return { fontKey: key, loaded: true }; },
        function () { return { fontKey: key, loaded: false }; }
      );
    });
    return Promise.all(tasks);
  }

  var measureCtx = null;
  var inkCache = {};

  function getMeasureContext() {
    if (measureCtx) return measureCtx;
    if (typeof document === 'undefined') return null;
    var canvas = document.createElement('canvas');
    measureCtx = canvas.getContext('2d');
    return measureCtx;
  }

  function clearInkCache() {
    inkCache = {};
  }

  function measureFontInk(fontStack) {
    if (inkCache[fontStack]) {
      return inkCache[fontStack];
    }
    var ctx = getMeasureContext();
    if (!ctx) {
      return { up: 0.78, down: 0.22, A: 0.88, D: 0.24 };
    }
    ctx.font = '200px ' + fontStack;
    var metrics = REF_CHARS.map(function (ch) { return ctx.measureText(ch); });
    function avg(prop, fallbackVal) {
      var sum = 0;
      for (var i = 0; i < metrics.length; i++) {
        var v = metrics[i][prop];
        sum += (typeof v === 'number' && isFinite(v)) ? v : fallbackVal * 200;
      }
      return sum / metrics.length / 200;
    }
    var res = {
      up: avg('actualBoundingBoxAscent', 0.78),
      down: avg('actualBoundingBoxDescent', 0.22),
      A: avg('fontBoundingBoxAscent', 0.88),
      D: avg('fontBoundingBoxDescent', 0.24)
    };
    inkCache[fontStack] = res;
    return res;
  }

  function fitFontToBase(element, targetFontKey, baseFontKey, enabled) {
    var fitOn = enabled !== false;
    var targetKey = resolveAllowedFontKey(targetFontKey);
    var baseKey = resolveAllowedFontKey(baseFontKey || DEFAULT_FONT_KEY);
    var baseStack = buildFontStack(baseKey);
    var targetStack = "'" + targetKey + "', " + baseStack;

    var b = measureFontInk(baseStack);
    var x = measureFontInk(targetStack);
    var denom = x.up + x.down;
    var k = (fitOn && denom > 0) ? (b.up + b.down) / denom : 1;
    var topEm = (fitOn && k > 0) ? (b.down / k - x.down) : 0;
    var footEm = 0.5 + (x.A - x.D) / 2 + x.down;

    if (element && element.style) {
      element.style.fontFamily = targetStack;
      element.style.fontSize = k.toFixed(4) + 'em';
      element.style.lineHeight = '1';
      element.style.position = 'relative';
      element.style.top = fitOn ? topEm.toFixed(4) + 'em' : '0';
      element.style.setProperty('--foot', footEm.toFixed(4) + 'em');
    }
    return {
      fontKey: targetKey,
      baseFontKey: baseKey,
      scale: Number(k.toFixed(4)),
      topEm: Number(topEm.toFixed(4)),
      footEm: Number(footEm.toFixed(4))
    };
  }

  return {
    DEFAULT_FONT_KEY: DEFAULT_FONT_KEY,
    ALLOWED_FONT_KEYS: Object.keys(FONT_TABLE),
    FONT_TABLE: FONT_TABLE,
    ALIAS_MAP: ALIAS_MAP,
    STYLE_MODES: STYLE_MODES,
    resolveAllowedFontKey: resolveAllowedFontKey,
    buildFontStack: buildFontStack,
    extractUsedFonts: extractUsedFonts,
    preloadUsedFonts: preloadUsedFonts,
    measureFontInk: measureFontInk,
    fitFontToBase: fitFontToBase,
    clearInkCache: clearInkCache
  };
});
