(function () {
  var g = window.gsap, ST = window.ScrollTrigger;

  // Lenis, wired as its authors' guide says: GSAP's ticker is the only frame driver, ScrollTrigger
  // updates on Lenis's scroll event, lagSmoothing(0). Lenis itself turns smoothing off for
  // visitors who prefer reduced motion (respectReducedMotion, on by default).
  if (window.Lenis) {
    var lenis = new Lenis({ autoRaf: !g, anchors: true });
    if (g) {
      if (ST) lenis.on("scroll", ST.update);
      g.ticker.add(function (t) { lenis.raf(t * 1000); });
      g.ticker.lagSmoothing(0);
    }
  }
  if (!g) return;
  [window.ScrollTrigger, window.SplitText, window.DrawSVGPlugin].forEach(function (pl) { if (pl) g.registerPlugin(pl); });

  // gsap.matchMedia: every animation below is reverted automatically if the conditions change
  // (window resized across 720px, reduced motion switched on).
  var mm = g.matchMedia();
  mm.add({ desktop: "(min-width: 721px)", reduce: "(prefers-reduced-motion: reduce)" }, function (ctx) {
    if (ctx.conditions.reduce) return;
    var desktop = ctx.conditions.desktop, ST = window.ScrollTrigger, Split = window.SplitText;

    // Headline: words rise out of a mask (SplitText).
    if (Split) {
      Split.create("main > .top h1", { type: "words", mask: "words", autoSplit: true,
        onSplit: function (self) { return g.from(self.words, { yPercent: 110, duration: 1, ease: "power4.out", stagger: 0.07, delay: 0.15 }); } });
    }
    g.from("header", { y: -16, autoAlpha: 0, duration: 0.7, ease: "power3.out" });
    g.from("main > .top .asof", { y: 16, autoAlpha: 0, duration: 0.8, ease: "power3.out", delay: 0.45 });
    g.from(".live", { x: desktop ? 40 : 0, y: desktop ? 0 : 20, autoAlpha: 0, duration: 0.9, ease: "power3.out", delay: 0.3 });

    // Count-up for rupee figures. The live script owns these numbers: if it writes a new value
    // mid-animation, the count-up stops and leaves the live value alone.
    function countUp(e, delay) {
      var txt = e.textContent, m = txt.match(/^(\D*)([\d,]+)(.*)$/);
      if (!m) return;
      var end = +m[2].replace(/,/g, ""); if (!end) return;
      var o = { v: end * 0.82 }, last = txt; // any write by the live script, even before the first frame, stops this
      g.to(o, { v: end, duration: 1.4, delay: delay || 0, ease: "power2.out",
        onUpdate: function () {
          if (e.textContent !== last) { this.kill(); return; }
          last = m[1] + Math.round(o.v).toLocaleString("en-IN") + m[3]; e.textContent = last;
        },
        onComplete: function () { if (e.textContent === last) e.textContent = txt; } });
    }
    g.utils.toArray("[data-bp], .live .lv, .rate .v > span").forEach(function (e, i) {
      if (ST) ST.create({ trigger: e, start: "top 95%", once: true, onEnter: function () { countUp(e, 0.15 + (i % 3) * 0.08); } });
      else countUp(e, 0.2);
    });
    if (!ST) return;

    // Section headings: words rise in as they scroll into view.
    if (Split) {
      g.utils.toArray("main > h2").forEach(function (h) {
        Split.create(h, { type: "words", mask: "words", autoSplit: true,
          onSplit: function (self) { return g.from(self.words, { yPercent: 105, duration: 0.8, ease: "power3.out", stagger: 0.05,
            scrollTrigger: { trigger: h, start: "top 90%", once: true } }); } });
      });
    }
    // Blocks slide up in batches.
    var items = g.utils.toArray("main > .hero, main > .card, main > .note, main > .toggle, .rates > *, .fc > *, .drivers > *");
    g.set(items, { y: 40, autoAlpha: 0 });
    ST.batch(items, { start: "top 92%", once: true,
      onEnter: function (b) { g.to(b, { y: 0, autoAlpha: 1, duration: 0.85, ease: "power3.out", stagger: 0.09, overwrite: "auto" }); } });
    g.utils.toArray("main > .hero").forEach(function (h, i) {
      g.fromTo(h, { scale: 0.96 }, { scale: 1, duration: 1, ease: "back.out(1.6)", scrollTrigger: { trigger: h, start: "top 92%", once: true } });
      var sh = document.createElement("i"); sh.className = "shine"; h.appendChild(sh);
      g.fromTo(sh, { xPercent: -120 }, { xPercent: 260, duration: 2.2, ease: "power2.inOut", repeat: -1, repeatDelay: 4 + i, delay: 1 + i * 0.6 });
    });
    // The 12-month chart draws itself in (DrawSVG).
    if (window.DrawSVGPlugin) {
      g.from(".chart .line", { drawSVG: 0, duration: 2.2, ease: "power2.inOut", scrollTrigger: { trigger: ".chart", start: "top 85%", once: true } });
    }

    // Gold fog (Vanta) on desktop; it pauses itself while off-screen. Parallax as you scroll.
    var bg = document.getElementById("bg");
    if (!bg) return;
    g.to(bg, { yPercent: 25, opacity: 0.5, ease: "none", scrollTrigger: { trigger: document.body, start: "top top", end: "600 top", scrub: true } });
    var c = navigator.connection, fx = null, alive = true;
    if (desktop && !(c && c.saveData)) {
      var load = function (src, cb) { var s = document.createElement("script"); s.src = src; s.onload = cb; document.head.appendChild(s); };
      var start = function () {
        if (!alive || !window.VANTA) return;
        fx = window.VANTA.FOG({ el: bg, THREE: window.THREE, mouseControls: true, touchControls: false, gyroControls: false,
          highlightColor: 0xe2a63a, midtoneColor: 0xefc571, lowlightColor: 0xf6dfa8, baseColor: 0xfbf3e2,
          blurFactor: 0.42, speed: 1.6, zoom: 0.85 });
        bg.classList.add("vanta-on");
      };
      if (window.VANTA && window.VANTA.FOG) start();
      else load("vendor/three.r134.min.js", function () { load("vendor/vanta.fog.min.js", start); });
    }
    return function () { alive = false; if (fx) { fx.destroy(); fx = null; bg.classList.remove("vanta-on"); } };
  });
})();
