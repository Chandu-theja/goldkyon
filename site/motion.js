(function () {
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce) return;
  var g = window.gsap, ST = window.ScrollTrigger;

  // Smooth scrolling, driven by GSAP's ticker so ScrollTrigger stays in step.
  if (window.Lenis) {
    var lenis = new Lenis({ lerp: 0.1, autoRaf: !g });
    if (g) {
      if (ST) lenis.on("scroll", ST.update);
      g.ticker.add(function (t) { lenis.raf(t * 1000); });
      g.ticker.lagSmoothing(0);
    }
  }

  if (g) {
    if (ST) g.registerPlugin(ST);
    g.from("header, main > .top > *", { y: 14, autoAlpha: 0, duration: 0.7, ease: "power3.out", stagger: 0.08 });
    var items = g.utils.toArray("main > .hero, main > h2, main > .card, main > .note, .rates > *, .fc > *, .drivers > *, .toggle");
    if (ST && items.length) {
      g.set(items, { y: 22, autoAlpha: 0 });
      ST.batch(items, {
        start: "top 92%", once: true,
        onEnter: function (b) { g.to(b, { y: 0, autoAlpha: 1, duration: 0.7, ease: "power3.out", stagger: 0.06, overwrite: true }); }
      });
      // anything already above the fold when the page opens
      ST.refresh();
    }
  }

  // Vanta gold fog behind the top of the page: larger screens only, and not on data saver.
  var bg = document.getElementById("bg"), c = navigator.connection;
  if (!bg || !window.matchMedia("(min-width: 721px)").matches || (c && c.saveData)) return;
  function load(src, cb) { var s = document.createElement("script"); s.src = src; s.onload = cb; document.head.appendChild(s); }
  load("https://cdn.jsdelivr.net/npm/three@0.134.0/build/three.min.js", function () {
    load("https://cdn.jsdelivr.net/npm/vanta@0.5.24/dist/vanta.fog.min.js", function () {
      if (!window.VANTA) return;
      window.VANTA.FOG({
        el: bg, THREE: window.THREE, mouseControls: true, touchControls: false, gyroControls: false,
        highlightColor: 0xf0c76e, midtoneColor: 0xf6e2b3, lowlightColor: 0xfbf3e1, baseColor: 0xfbf9f5,
        blurFactor: 0.55, speed: 0.9, zoom: 0.7
      });
      bg.classList.add("vanta-on");
    });
  });
})();
