(function () {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  var g = window.gsap, ST = window.ScrollTrigger;

  // Smooth scrolling, driven by GSAP's ticker so ScrollTrigger stays in step.
  if (window.Lenis) {
    var lenis = new Lenis({ lerp: 0.09, autoRaf: !g });
    if (g) {
      if (ST) lenis.on("scroll", ST.update);
      g.ticker.add(function (t) { lenis.raf(t * 1000); });
      g.ticker.lagSmoothing(0);
    }
  }
  if (!g) return;
  if (ST) g.registerPlugin(ST);

  // Count-up for rupee figures. The live script owns these numbers: if it writes a new value
  // mid-animation, the count-up stops and leaves the live value alone.
  function countUp(e, delay) {
    var txt = e.textContent, m = txt.match(/^(\D*)([\d,]+)(.*)$/);
    if (!m) return;
    var end = +m[2].replace(/,/g, ""); if (!end) return;
    var o = { v: end * 0.82 }, last = null;
    g.to(o, { v: end, duration: 1.4, delay: delay || 0, ease: "power2.out",
      onUpdate: function () {
        if (last !== null && e.textContent !== last) { this.kill(); return; }
        last = m[1] + Math.round(o.v).toLocaleString("en-IN") + m[3]; e.textContent = last;
      },
      onComplete: function () { if (e.textContent === last) e.textContent = txt; } });
  }
  var nums = g.utils.toArray("[data-bp], .live .lv, .rate .v > span");
  nums.forEach(function (e, i) {
    if (ST) ST.create({ trigger: e, start: "top 95%", once: true, onEnter: function () { countUp(e, 0.15 + (i % 3) * 0.08); } });
    else countUp(e, 0.2);
  });

  // Entrances.
  g.from("header", { y: -16, autoAlpha: 0, duration: 0.7, ease: "power3.out" });
  g.from("main > .top h1, main > .top .asof", { y: 26, autoAlpha: 0, duration: 0.9, ease: "power3.out", stagger: 0.1, delay: 0.1 });
  g.from(".live", { x: 40, autoAlpha: 0, duration: 0.9, ease: "power3.out", delay: 0.25 });
  if (!ST) return;
  var items = g.utils.toArray("main > .hero, main > h2, main > .card, main > .note, main > .toggle, .rates > *, .fc > *, .drivers > *");
  g.set(items, { y: 40, autoAlpha: 0 });
  ST.batch(items, { start: "top 92%", once: true,
    onEnter: function (b) { g.to(b, { y: 0, autoAlpha: 1, duration: 0.85, ease: "power3.out", stagger: 0.09, overwrite: "auto" }); } });
  g.utils.toArray("main > .hero").forEach(function (h, i) {
    g.fromTo(h, { scale: 0.96 }, { scale: 1, duration: 1, ease: "back.out(1.6)", scrollTrigger: { trigger: h, start: "top 92%", once: true } });
    // a slow light sweep across the gold boxes
    var sh = document.createElement("i"); sh.className = "shine"; h.appendChild(sh);
    g.fromTo(sh, { xPercent: -120 }, { xPercent: 260, duration: 2.2, ease: "power2.inOut", repeat: -1, repeatDelay: 4 + i, delay: 1 + i * 0.6 });
  });

  // The 12-month chart draws itself in.
  g.utils.toArray(".chart .line").forEach(function (l) {
    if (!l.getTotalLength) return;
    var n = l.getTotalLength();
    g.fromTo(l, { strokeDasharray: n, strokeDashoffset: n }, { strokeDashoffset: 0, duration: 2.2, ease: "power2.inOut",
      scrollTrigger: { trigger: l, start: "top 85%", once: true }, onComplete: function () { l.style.strokeDasharray = "none"; } });
  });

  // Fog drifts slower than the page (parallax) and fades as you leave the top.
  var bg = document.getElementById("bg");
  if (bg) g.to(bg, { yPercent: 25, opacity: 0.5, ease: "none", scrollTrigger: { trigger: document.body, start: "top top", end: "600 top", scrub: true } });

  // Vanta gold fog: larger screens only, not on data saver.
  var c = navigator.connection;
  if (!bg || !window.matchMedia("(min-width: 721px)").matches || (c && c.saveData)) return;
  function load(src, cb) { var s = document.createElement("script"); s.src = src; s.onload = cb; document.head.appendChild(s); }
  load("https://cdn.jsdelivr.net/npm/three@0.134.0/build/three.min.js", function () {
    load("https://cdn.jsdelivr.net/npm/vanta@0.5.24/dist/vanta.fog.min.js", function () {
      if (!window.VANTA) return;
      window.VANTA.FOG({ el: bg, THREE: window.THREE, mouseControls: true, touchControls: false, gyroControls: false,
        highlightColor: 0xe2a63a, midtoneColor: 0xefc571, lowlightColor: 0xf6dfa8, baseColor: 0xfbf3e2,
        blurFactor: 0.42, speed: 1.6, zoom: 0.85 });
      bg.classList.add("vanta-on");
    });
  });
})();
