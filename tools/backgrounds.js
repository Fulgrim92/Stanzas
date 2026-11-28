/* Stanza backgrounds: subtle abstract art generated from a seed.
   bgSvg(category, seed) returns an SVG string sized 390×664 (scaled with slice).
   The same seed always gives the same picture. Tones stay close to the ink
   ground (#12151C) so the text is never disturbed. */
var BG = (function () {
  function hash(s){ var h = 2166136261; s = String(s); for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
  function rng(seed){ var a = hash(seed); return function () { a |= 0; a = a + 0x6D2B79F5 | 0; var t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  var W = 390, H = 664;
  var FILL = ['#151922', '#171B25', '#191E28', '#1B202B'];
  var LINE = ['#1F2430', '#222836', '#252B3A'];
  var BRASS = '#D9B26A';
  function f(n){ return Math.round(n * 10) / 10; }
  function pick(r, a){ return a[Math.floor(r() * a.length)]; }
  function wrap(body, extra){ return '<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="xMidYMid slice"' + (extra || '') + '>' + body + '</svg>'; }

  /* ---------- Nature ---------- */
  function hills(r){
    var out = '', n = 3 + Math.floor(r() * 2), moon = r() < 0.7;
    if (moon) out += '<circle cx="' + f(60 + r() * 270) + '" cy="' + f(70 + r() * 140) + '" r="' + f(18 + r() * 26) + '" fill="#1A1F2A"/>';
    for (var k = 0; k < n; k++) {
      var base = 380 + k * (240 / n) + r() * 30, a1 = 10 + r() * 30, a2 = 6 + r() * 16, p1 = r() * 6.28, p2 = r() * 6.28, w1 = 0.006 + r() * 0.01, w2 = 0.015 + r() * 0.02, d = 'M0 ' + H;
      for (var x = 0; x <= W; x += 10) d += ' L' + x + ' ' + f(base + a1 * Math.sin(x * w1 + p1) + a2 * Math.sin(x * w2 + p2));
      out += '<path d="' + d + ' L' + W + ' ' + H + 'Z" fill="' + FILL[Math.min(3, k)] + '"/>';
    }
    return out;
  }
  function waves(r){
    var out = '', n = 9 + Math.floor(r() * 7), top = 220 + r() * 180, gap = 14 + r() * 10, amp = 4 + r() * 10, w = 0.012 + r() * 0.02, ph = r() * 6.28;
    for (var k = 0; k < n; k++) {
      var y0 = top + k * gap, d = '';
      for (var x = -10; x <= W + 10; x += 8) d += (x < 0 ? 'M' : ' L') + x + ' ' + f(y0 + amp * (1 + k / n) * Math.sin(x * w + ph + k * 0.6));
      out += '<path d="' + d + '" fill="none" stroke="' + LINE[k % 3] + '" stroke-width="1.4"/>';
    }
    return out;
  }
  function contours(r){
    var out = '', cx = 60 + r() * 270, cy = 200 + r() * 330, n = 8 + Math.floor(r() * 6), ph = [r() * 6.28, r() * 6.28, r() * 6.28];
    for (var k = 1; k <= n; k++) {
      var R = k * (22 + r() * 4), d = '';
      for (var t = 0; t <= 64; t++) {
        var a = t / 64 * 6.2832, rr = R * (1 + 0.12 * Math.sin(3 * a + ph[0]) + 0.07 * Math.sin(5 * a + ph[1] + k * 0.2) + 0.04 * Math.sin(2 * a + ph[2]));
        d += (t ? ' L' : 'M') + f(cx + rr * Math.cos(a)) + ' ' + f(cy + rr * Math.sin(a));
      }
      out += '<path d="' + d + 'Z" fill="none" stroke="' + LINE[k % 3] + '" stroke-width="1.2"/>';
    }
    return out;
  }
  function reeds(r){
    var out = '', n = 26 + Math.floor(r() * 20), lean = (r() - 0.5) * 60;
    out += '<rect y="' + (H - 120) + '" width="' + W + '" height="120" fill="#151922"/>';
    for (var k = 0; k < n; k++) {
      var x = r() * W, h = 120 + r() * 220, bend = lean + (r() - 0.5) * 30;
      out += '<path d="M' + f(x) + ' ' + H + ' Q' + f(x + bend * 0.3) + ' ' + f(H - h * 0.6) + ' ' + f(x + bend) + ' ' + f(H - h) + '" fill="none" stroke="' + pick(r, LINE) + '" stroke-width="' + f(1 + r() * 1.2) + '" stroke-linecap="round"/>';
    }
    return out;
  }
  function leaves(r){
    var out = '', n = 18 + Math.floor(r() * 16);
    for (var k = 0; k < n; k++) {
      var x = r() * W, y = r() * H, s = 6 + r() * 12, a = r() * 180;
      out += '<ellipse cx="' + f(x) + '" cy="' + f(y) + '" rx="' + f(s) + '" ry="' + f(s * 0.42) + '" transform="rotate(' + f(a) + ' ' + f(x) + ' ' + f(y) + ')" fill="' + pick(r, FILL) + '" stroke="' + LINE[0] + '" stroke-width="0.8"/>';
    }
    return out;
  }
  function stars(r){
    var out = '', n = 50 + Math.floor(r() * 40), pts = [];
    for (var k = 0; k < n; k++) { var x = r() * W, y = r() * H * 0.75; pts.push([x, y]); out += '<circle cx="' + f(x) + '" cy="' + f(y) + '" r="' + f(0.6 + r() * 1.4) + '" fill="#2A3040"/>'; }
    var c = pts.slice(0, 6).sort(function (a, b) { return a[0] - b[0]; }), d = '';
    c.forEach(function (p, i) { d += (i ? ' L' : 'M') + f(p[0]) + ' ' + f(p[1]); });
    return out + '<path d="' + d + '" fill="none" stroke="' + BRASS + '" stroke-opacity="0.07" stroke-width="1"/>';
  }

  /* ---------- Love ---------- */
  function vesica(r){
    var R = 150 + r() * 70, cx = 120 + r() * 150, cy = 230 + r() * 220, off = 60 + r() * 70, ang = r() * 3.14;
    var x2 = cx + off * Math.cos(ang), y2 = cy + off * Math.sin(ang);
    return '<circle cx="' + f(cx) + '" cy="' + f(cy) + '" r="' + f(R) + '" fill="#151922"/><circle cx="' + f(cx) + '" cy="' + f(cy) + '" r="' + f(R) + '" fill="none" stroke="#222836" stroke-width="1.5"/><circle cx="' + f(x2) + '" cy="' + f(y2) + '" r="' + f(R) + '" fill="none" stroke="#222836" stroke-width="1.5"/>';
  }
  function rose(r){
    var k = pick(r, [2, 3, 4, 5, 5 / 2, 7 / 3, 3 / 2]), R = 140 + r() * 60, cx = W / 2 + (r() - 0.5) * 80, cy = H / 2 + (r() - 0.5) * 160, rot = r() * 6.28, turns = (k % 1) ? 6.2832 * (k === 7 / 3 ? 3 : 2) : 6.2832, d = '';
    for (var t = 0; t <= 360; t++) { var a = t / 360 * turns, rr = R * Math.cos(k * a); d += (t ? ' L' : 'M') + f(cx + rr * Math.cos(a + rot)) + ' ' + f(cy + rr * Math.sin(a + rot)); }
    return '<path d="' + d + '" fill="none" stroke="#232938" stroke-width="1.3"/><circle cx="' + f(cx) + '" cy="' + f(cy) + '" r="3" fill="' + BRASS + '" fill-opacity="0.12"/>';
  }
  function ribbons(r){
    var out = '', y0 = 220 + r() * 220, amp = 50 + r() * 60, w = 0.01 + r() * 0.01, ph = r() * 6.28;
    [0, Math.PI].forEach(function (shift, j) {
      for (var s = 0; s < 4; s++) {
        var d = '';
        for (var x = -10; x <= W + 10; x += 8) d += (x < 0 ? 'M' : ' L') + x + ' ' + f(y0 + (amp - s * 9) * Math.sin(x * w + ph + shift) + s * 6);
        out += '<path d="' + d + '" fill="none" stroke="' + LINE[(s + j) % 3] + '" stroke-width="1.2"/>';
      }
    });
    return out;
  }
  function orbits(r){
    var cx = W / 2 + (r() - 0.5) * 100, cy = H / 2 + (r() - 0.5) * 200, a = 120 + r() * 60, b = 50 + r() * 40, rot = r() * 180, out = '';
    for (var k = 0; k < 2; k++) out += '<ellipse cx="' + f(cx) + '" cy="' + f(cy) + '" rx="' + f(a) + '" ry="' + f(b) + '" transform="rotate(' + f(rot + k * (40 + r() * 40)) + ' ' + f(cx) + ' ' + f(cy) + ')" fill="none" stroke="#232938" stroke-width="1.3"/>';
    var t = r() * 6.28;
    out += '<circle cx="' + f(cx + a * Math.cos(t)) + '" cy="' + f(cy + b * Math.sin(t)) + '" r="4" fill="#262C3B"/>';
    return out + '<circle cx="' + f(cx) + '" cy="' + f(cy) + '" r="2.5" fill="' + BRASS + '" fill-opacity="0.12"/>';
  }
  function petals(r){
    var n = 5 + Math.floor(r() * 7), cx = W / 2 + (r() - 0.5) * 120, cy = H / 2 + (r() - 0.5) * 220, L = 110 + r() * 70, out = '', rot = r() * 360;
    for (var k = 0; k < n; k++) out += '<ellipse cx="' + f(cx) + '" cy="' + f(cy - L / 2) + '" rx="' + f(L * 0.2) + '" ry="' + f(L / 2) + '" transform="rotate(' + f(rot + k * 360 / n) + ' ' + f(cx) + ' ' + f(cy) + ')" fill="#151922" fill-opacity="0.8" stroke="#222836" stroke-width="1.1"/>';
    return out;
  }
  function lissajous(r){
    var a = pick(r, [1, 2, 3]), b = a + pick(r, [1, 2]), dl = r() * 3.14, cx = W / 2, cy = H / 2 + (r() - 0.5) * 120, A = 150, B = 210, d = '';
    for (var t = 0; t <= 600; t++) { var u = t / 600 * 6.2832; d += (t ? ' L' : 'M') + f(cx + A * Math.sin(a * u + dl)) + ' ' + f(cy + B * Math.sin(b * u)); }
    return '<path d="' + d + '" fill="none" stroke="#222836" stroke-width="1.2"/>';
  }

  /* ---------- Philosophy ---------- */
  function ripples(r){
    var cx = r() * W, cy = 250 + r() * 400, out = '', step = 55 + r() * 35;
    for (var k = 1; k <= 9; k++) out += '<circle cx="' + f(cx) + '" cy="' + f(cy) + '" r="' + f(k * step) + '" fill="none" stroke="' + LINE[k % 3] + '" stroke-width="1.4"/>';
    return out;
  }
  function spiral(r){
    var cx = 80 + r() * 230, cy = 200 + r() * 300, rot = r() * 6.28, b = 0.3063, d = '', flip = r() < 0.5 ? 1 : -1;
    for (var t = 0; t <= 520; t++) { var a = t / 520 * 6.2832 * 3.2, rr = 3 * Math.exp(b * a); d += (t ? ' L' : 'M') + f(cx + rr * Math.cos(flip * a + rot)) + ' ' + f(cy + rr * Math.sin(flip * a + rot)); }
    return '<path d="' + d + '" fill="none" stroke="#232938" stroke-width="1.3"/><circle cx="' + f(cx) + '" cy="' + f(cy) + '" r="2.5" fill="' + BRASS + '" fill-opacity="0.14"/>';
  }
  function polygons(r){
    var n = pick(r, [3, 4, 6]), cx = W / 2 + (r() - 0.5) * 100, cy = H / 2 + (r() - 0.5) * 200, out = '', tw = (r() - 0.5) * 0.4;
    for (var k = 1; k <= 10; k++) {
      var R = k * 26, d = '';
      for (var j = 0; j <= n; j++) { var a = j / n * 6.2832 + k * tw; d += (j ? ' L' : 'M') + f(cx + R * Math.cos(a)) + ' ' + f(cy + R * Math.sin(a)); }
      out += '<path d="' + d + 'Z" fill="none" stroke="' + LINE[k % 3] + '" stroke-width="1.1"/>';
    }
    return out;
  }
  function labyrinth(r){
    var cx = W / 2 + (r() - 0.5) * 60, cy = H / 2 + (r() - 0.5) * 120, out = '';
    for (var k = 1; k <= 9; k++) {
      var R = k * 24, g = r() * 6.28, len = 0.35 + r() * 0.5, a0 = g + len, a1 = g + 6.2832;
      out += '<path d="M' + f(cx + R * Math.cos(a0)) + ' ' + f(cy + R * Math.sin(a0)) + ' A' + R + ' ' + R + ' 0 1 1 ' + f(cx + R * Math.cos(a1)) + ' ' + f(cy + R * Math.sin(a1)) + '" fill="none" stroke="' + LINE[k % 3] + '" stroke-width="1.6" stroke-linecap="round"/>';
    }
    return out + '<circle cx="' + f(cx) + '" cy="' + f(cy) + '" r="3" fill="' + BRASS + '" fill-opacity="0.14"/>';
  }
  function flow(r){
    var out = '', n = 30 + Math.floor(r() * 20), s1 = r() * 6.28, s2 = r() * 6.28, sc = 0.006 + r() * 0.006;
    for (var k = 0; k < n; k++) {
      var x = r() * W, y = r() * H, d = 'M' + f(x) + ' ' + f(y);
      for (var s = 0; s < 40; s++) { var a = Math.sin(x * sc + s1) + Math.cos(y * sc + s2); x += 5 * Math.cos(a * 2); y += 5 * Math.sin(a * 2); d += ' L' + f(x) + ' ' + f(y); }
      out += '<path d="' + d + '" fill="none" stroke="' + pick(r, LINE) + '" stroke-width="1"/>';
    }
    return out;
  }
  function constellation(r){
    var pts = [], out = '', n = 14 + Math.floor(r() * 10);
    for (var k = 0; k < n; k++) pts.push([30 + r() * (W - 60), 40 + r() * (H - 80)]);
    pts.forEach(function (p, i) {
      var best = null, bd = 1e9;
      pts.forEach(function (q, j) { if (j !== i) { var dd = (p[0] - q[0]) * (p[0] - q[0]) + (p[1] - q[1]) * (p[1] - q[1]); if (dd < bd) { bd = dd; best = q; } } });
      if (best) out += '<line x1="' + f(p[0]) + '" y1="' + f(p[1]) + '" x2="' + f(best[0]) + '" y2="' + f(best[1]) + '" stroke="#212734" stroke-width="1"/>';
    });
    pts.forEach(function (p, i) { out += '<circle cx="' + f(p[0]) + '" cy="' + f(p[1]) + '" r="' + f(1.5 + r() * 2) + '" fill="' + (i === 0 ? BRASS : '#283042') + '"' + (i === 0 ? ' fill-opacity="0.18"' : '') + '/>'; });
    return out;
  }

  var MOTIFS = {
    Nature: [hills, waves, contours, reeds, leaves, stars],
    Love: [vesica, rose, ribbons, orbits, petals, lissajous],
    Philosophy: [ripples, spiral, polygons, labyrinth, flow, constellation]
  };
  function bgSvg(cat, seed){
    var r = rng(cat + '|' + seed), list = MOTIFS[cat] || MOTIFS.Philosophy, m = list[Math.floor(r() * list.length)];
    return wrap(m(r));
  }
  return { svg: bgSvg, motifs: MOTIFS };
})();
