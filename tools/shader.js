/* Stanza light field: one slow WebGL shader behind the feed.
   Three themes (0 Nature, 1 Love, 2 Philosophy), each seeded per passage.
   Everything stays within a few percent of the ink ground so text keeps the focus. */
var SHADER = (function () {
  var VS = 'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}';
  var FS = [
    '#ifdef GL_FRAGMENT_PRECISION_HIGH','precision highp float;','#else','precision mediump float;','#endif',
    'uniform vec2 R;uniform float T;uniform vec3 A;uniform vec3 B;uniform float M;uniform float L;',
    'float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}',
    'float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}',
    'float fbm(vec2 p){float s=0.,a=.5;for(int i=0;i<5;i++){s+=a*n(p);p=p*2.03+vec2(1.7,9.2);a*=.5;}return s;}',
    'float iso(float v,float k,float w){float e=abs(fract(v*k)-.5);return 1.-smoothstep(0.,w,e);}',
    'vec3 INK=vec3(.071,.082,.11);',
    /* Nature: drifting mist with faint contour edges, a cooler horizon low on the screen */
    'vec3 nature(vec2 uv,vec2 s,float t){',
    ' vec2 q=uv*1.4+s;float m=fbm(q+vec2(t*.012,t*.006));float w=fbm(q*1.7+m*1.3-vec2(t*.008,0.));',
    ' vec3 c=INK+vec3(.012,.03,.03)*smoothstep(.35,.85,w);',
    ' c+=vec3(.02,.035,.035)*smoothstep(.55,1.15,1.-uv.y+.25*w);',
    ' float e=iso(w,7.,.035)*smoothstep(.2,.7,w);c+=vec3(.05,.07,.065)*e*.55;',
    ' return c;}',
    /* Love: two soft warm lights that breathe, their interference drawn as glassy edges */
    'vec3 love(vec2 uv,vec2 s,float t){',
    ' vec2 a=vec2(.35+.12*sin(t*.05+s.x),.42+.1*cos(t*.04+s.y));vec2 b=vec2(.65+.1*cos(t*.045+s.y),.58+.12*sin(t*.035+s.x));',
    ' float da=length((uv-a)*vec2(1.,.8)),db=length((uv-b)*vec2(1.,.8));',
    ' vec3 c=INK+vec3(.05,.018,.03)*exp(-da*da*9.)+vec3(.03,.02,.045)*exp(-db*db*9.);',
    ' float g=fbm(uv*3.+s+t*.01);float e=iso(da-db+.06*g,9.,.04)*exp(-(da*db)*8.);c+=vec3(.07,.045,.05)*e*.45;',
    ' return c;}',
    /* Philosophy: refracted glass, slow ripples from one centre, thin bright rims */
    'vec3 philo(vec2 uv,vec2 s,float t){',
    ' vec2 ctr=vec2(.5+.3*sin(s.x*6.28),.62+.25*cos(s.y*6.28));vec2 w=uv+.06*vec2(fbm(uv*2.+s+t*.006),fbm(uv*2.-s-t*.006))-.03;',
    ' float r=length((w-ctr)*vec2(1.,.75));float g=fbm(w*2.5+s);',
    ' vec3 c=INK+vec3(.012,.016,.04)*smoothstep(1.1,.1,r)+vec3(.01,.012,.025)*g;',
    ' float e=pow(.5+.5*sin(r*46.-t*.25+g*2.),28.)*smoothstep(1.2,.2,r);c+=vec3(.05,.055,.085)*e*.5;',
    ' float rim=iso(g,5.,.025)*.35;c+=vec3(.04,.04,.06)*rim*.5;',
    ' return c;}',
    'vec3 scene(vec3 P,vec2 uv,float t){vec2 s=P.yz;if(P.x<.5)return nature(uv,s,t);if(P.x<1.5)return love(uv,s,t);return philo(uv,s,t);}',
    'void main(){vec2 uv=gl_FragCoord.xy/R;uv.y=1.-uv.y;vec2 a=vec2(uv.x*R.x/R.y,uv.y);',
    ' vec3 c=mix(scene(A,a,T),scene(B,a,T),M);',
    /* keep the reading band calm: dim the middle where the text sits, vignette the corners */
    ' float band=smoothstep(.0,.35,abs(uv.y-.5));c=mix(INK,c,.55+.45*band);',
    ' float v=smoothstep(1.25,.35,length((uv-.5)*vec2(1.1,1.)));c=mix(INK*.85,c,v);',
    ' c=mix(INK,c,L);',
    ' c+=(h(gl_FragCoord.xy+T)-.5)/255.;',
    ' gl_FragColor=vec4(c,1.);}'
  ].join('\n');

  function seedOf(s){ var x = 0; s = String(s); for (var i = 0; i < s.length; i++) x = (x * 31 + s.charCodeAt(i)) >>> 0; return [((x % 997) / 997) * 8, (((x / 997) % 991) / 991) * 8]; }
  var THEME = { Nature: 0, Love: 1, Philosophy: 2 };
  function make(canvas, preserve){
    var gl = canvas.getContext('webgl', { antialias: false, alpha: false, preserveDrawingBuffer: !!preserve, powerPreference: 'low-power' });
    if (!gl) return null;
    function sh(t, src){ var s = gl.createShader(t); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; }
    var pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(pr); gl.useProgram(pr);
    var b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    var loc = gl.getAttribLocation(pr, 'p'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    var U = {}; ['R', 'T', 'A', 'B', 'M', 'L'].forEach(function (k) { U[k] = gl.getUniformLocation(pr, k); });
    return { gl: gl, U: U, draw: function (t, A, B, m, light) {
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.uniform2f(U.R, canvas.width, canvas.height); gl.uniform1f(U.T, t); gl.uniform3fv(U.A, A); gl.uniform3fv(U.B, B); gl.uniform1f(U.M, m); gl.uniform1f(U.L, light);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    } };
  }
  function params(cat, seed){ var s = seedOf(seed); return [THEME[cat] != null ? THEME[cat] : 2, s[0], s[1]]; }

  /* a live background on one canvas; several can run side by side */
  function create(cv, opts){
    opts = opts || {};
    var R; try { R = make(cv, false); } catch (e) { R = null; }
    if (!R) return null;
    var A = params(opts.cat || 'Philosophy', opts.seed || 'x'), B = A, mix = 1, from = 0, t0 = performance.now() - Math.random() * 60000;
    var running = true, raf = 0, last = 0, scale = opts.scale || 0.5, light = 1;
    var animated = opts.animated !== false && !(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);
    function size(){ var w = Math.max(1, Math.round(cv.clientWidth * scale)), h = Math.max(1, Math.round(cv.clientHeight * scale)); if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } }
    function frame(now){
      raf = 0;
      if (!running) return;
      if (now - last >= 50 || mix < 1) {               // about 20 frames a second; smoother only while blending
        last = now;
        if (mix < 1) mix = Math.min(1, (now - from) / 1400);
        size();
        R.draw(animated ? (now - t0) / 1000 : 30, A, B, mix * mix * (3 - 2 * mix), light);
      }
      if (animated || mix < 1) raf = requestAnimationFrame(frame);
    }
    function kick(){ if (running && !raf) raf = requestAnimationFrame(frame); }
    document.addEventListener('visibilitychange', function () { running = !document.hidden && !paused; kick(); });
    window.addEventListener('resize', function () { last = 0; kick(); });
    var paused = false;
    kick();
    return {
      scene: function (cat, seed) {
        var P = params(cat, seed);
        if (P[0] === B[0] && P[1] === B[1] && P[2] === B[2]) return;
        A = mix > 0.5 ? B : A; B = P; mix = 0; from = performance.now(); kick();   // blend from what is showing now
      },
      animate: function (on) { animated = !!on && !(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches); last = 0; kick(); },
      dim: function (v) { light = v; last = 0; kick(); },
      pause: function (p) { paused = !!p; running = !paused && !document.hidden; kick(); }
    };
  }
  return {
    create: create,
    still: function (cat, seed, w, h) {                  // one frame for the story image
      var c = document.createElement('canvas'); c.width = w; c.height = h;
      var r; try { r = make(c, true); } catch (e) { r = null; }
      if (!r) return null;
      var P = params(cat, seed); r.draw(30, P, P, 0, 1); return c;
    }
  };
})();
