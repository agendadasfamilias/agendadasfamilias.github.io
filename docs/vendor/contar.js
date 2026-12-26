// Counts visits and three clicks (organiser's site, share, save) with GoatCounter: no cookies, nothing about the person.
// Sent: page address, page title and the site the visit came from. Never sent: searches, filters, ages, location, screen size.
// Not counted: who switched it off on the «Sobre» page, browsers that ask not to be tracked, robots, and copies of the site.
(() => {
  const OFF = 'afp-sem-contar';
  const refuses = navigator.globalPrivacyControl === true || navigator.doNotTrack === '1';
  const off = () => { try { return localStorage.getItem(OFF) === '1'; } catch (e) { return false; } };

  const send = data => {
    if (location.hostname !== 'agendadasfamilias.github.io' || refuses || off() || navigator.webdriver) return;
    fetch('https://agendadasfamilias.goatcounter.com/count?' + new URLSearchParams(data),
      {mode: 'no-cors', credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store', keepalive: true}).catch(() => {});
  };

  const visit = () => {
    let from = '';
    try { const u = new URL(document.referrer); if (u.host !== location.host) from = u.origin; } catch (e) {}
    send({p: location.pathname, t: document.title, ...(from && {r: from})});
  };
  if (document.visibilityState === 'visible') visit();
  else document.addEventListener('visibilitychange', visit, {once: true});

  const CLICKS = [['a[data-c=organizador]', 'site-do-organizador', 'Clique: site do organizador'],
    ['#share, a.wa', 'partilhar', 'Clique: partilhar'], ['#save[aria-pressed=false], .save[aria-pressed=false]', 'guardar', 'Clique: guardar']];
  // Before the button's own code runs, so that «Guardar» is still off when it is about to be switched on.
  document.addEventListener('click', ev => {
    for (const [what, p, t] of CLICKS) if (ev.target.closest && ev.target.closest(what)) send({p, t, e: 'true'});
  }, true);

  // The switch on the «Sobre» page.
  const b = document.getElementById('contar');
  if (!b) return;
  const msg = document.getElementById('contar-msg');
  if (refuses) { b.hidden = true; msg.textContent = msg.dataset.no; return; }
  const show = () => { b.textContent = off() ? b.dataset.on : b.dataset.off; msg.textContent = off() ? msg.dataset.off : ''; };
  b.addEventListener('click', () => {
    try { off() ? localStorage.removeItem(OFF) : localStorage.setItem(OFF, '1'); } catch (e) { msg.textContent = msg.dataset.fail; return; }
    show();
  });
  show();
})();
