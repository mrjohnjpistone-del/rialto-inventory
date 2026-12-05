/* Rialto Inventory — the guest page. Look at items and send a request. Changes nothing. */
(function () {
  'use strict';
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const esc = (t) => String(t == null ? '' : t).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const view = $('#view');
  const LS = {
    get(k, d) { try { const v = localStorage.getItem('rguest_' + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem('rguest_' + k, JSON.stringify(v)); } catch (e) { /* private mode */ } },
  };
  let C = null;                                  // catalog
  const basket = new Map(LS.get('basket', []));  // code -> qty
  const st = { q: '', dept: '', avail: '', show: '', place: '' };

  async function api(method, url, body) {
    const opt = { method, headers: { 'x-rialto': '1' } };
    if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
    let r;
    for (let tries = 0; ; tries++) {
      try { r = await fetch(url, opt); } catch (e) { throw new Error('No connection. Check your signal and try again.'); }
      if (r.status !== 503 || tries >= 20) break;
      if (!C) view.innerHTML = '<div class="card"><p>Waking up the inventory… this takes a few seconds.</p></div>';
      await new Promise((ok) => setTimeout(ok, 3000));
    }
    if (r.status === 401) { location.href = '/'; throw new Error('Signed out'); }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || 'Something went wrong.');
    return j;
  }
  let toastT;
  function toast(msg, kind) {
    let t = $('.toast'); if (!t) { t = document.createElement('div'); t.className = 'toast'; document.body.appendChild(t); }
    t.className = 'toast ' + (kind || ''); t.textContent = msg; t.style.opacity = 1;
    clearTimeout(toastT); toastT = setTimeout(() => { t.style.opacity = 0; }, kind === 'bad' ? 5000 : 2600);
  }
  function modal(html, onMount) {
    const m = document.createElement('div'); m.className = 'modal';
    m.innerHTML = '<div class="sheet">' + html + '</div>';
    m.addEventListener('click', (e) => { if (e.target === m || e.target.closest('[data-close]')) close(); });
    function close() { m.remove(); }
    document.body.appendChild(m); if (onMount) onMount(m, close);
    return close;
  }
  const saveBasket = () => { LS.set('basket', [...basket]); drawBasket(); };
  const item = (code) => C.items.find((i) => i.code === code);
  const shows = () => [...new Set(C.items.flatMap((i) => (i.roles || []).map((r) => r.show)).filter(Boolean))].sort((a, b) => a.localeCompare(b));
  const whereText = (i) => (i.place || 'Place not set yet') + (i.spot ? ' — ' + i.spot : '');
  const places = () => [...new Set(C.items.map((i) => (i.place || '').split(' › ')[0]).filter(Boolean))].sort((a, b) => a.localeCompare(b));
  const deptOf = (code) => C.departments.find((d) => d.p === String(code).split('-')[0]) || {};

  function filtered() {
    const words = st.q.toLowerCase().split(/\s+/).filter(Boolean);
    return C.items.filter((i) => {
      if (st.dept && i.category !== st.dept) return false;
      if (st.avail === 'yes' && !i.available) return false;
      if (st.avail === 'sale' && !i.for_sale) return false;
      if (st.avail === 'rent' && !i.for_rent) return false;
      if (st.avail === 'loan' && !i.for_loan) return false;
      if (st.show && !(i.roles || []).some((r) => r.show === st.show)) return false;
      if (st.place && !(i.place === st.place || (i.place || '').startsWith(st.place + ' › '))) return false;
      if (!words.length) return true;
      const hay = [i.code, i.name, i.category, i.color, i.size, (i.fit || []).join(' '), i.period, i.tags, i.description, i.place, i.spot,
        (i.roles || []).map((r) => r.show + ' ' + r.character).join(' ')].join(' ').toLowerCase();
      return words.every((w) => hay.includes(w));
    }).sort((a, b) => a.name.localeCompare(b.name));
  }

  function page() {
    view.innerHTML =
      '<div class="banner"><b>Browse the inventory.</b> Tap an item to see it. Add what you need to your request, then tap <b>Send request</b> — the crew will get back to you.</div>' +
      '<div class="search"><input id="q" type="search" placeholder="Search — name, colour, size, show…" value="' + esc(st.q) + '"></div>' +
      '<div class="filters">' +
        '<select id="fd"><option value="">All departments</option>' + C.departments.map((d) => '<option' + (d.name === st.dept ? ' selected' : '') + ' value="' + esc(d.name) + '">' + esc(d.name) + '</option>').join('') + '</select>' +
        '<select id="fa">' + [['', 'Everything'], ['yes', 'Available now'], ['sale', 'For sale'], ['rent', 'For rent'], ['loan', 'Can loan out']].map(([v, l]) => '<option value="' + v + '"' + (v === st.avail ? ' selected' : '') + '>' + l + '</option>').join('') + '</select>' +
        '<select id="fpl"><option value="">Any place</option>' + places().map((s) => '<option' + (s === st.place ? ' selected' : '') + ' value="' + esc(s) + '">' + esc(s) + '</option>').join('') + '</select>' +
        '<select id="fsh"><option value="">Any show</option>' + shows().map((s) => '<option' + (s === st.show ? ' selected' : '') + ' value="' + esc(s) + '">' + esc(s) + '</option>').join('') + '</select>' +
      '</div><p class="muted small" id="cnt"></p><div class="bgrid" id="res"></div>';
    const sync = () => { st.q = $('#q').value; st.dept = $('#fd').value; st.avail = $('#fa').value; st.show = $('#fsh').value; st.place = $('#fpl').value; draw(); };
    $('#q').addEventListener('input', sync); $$('.filters select').forEach((s) => s.addEventListener('change', sync));
    draw();
  }
  function draw() {
    const r = filtered();
    $('#cnt').textContent = r.length + ' of ' + C.items.length + ' items';
    $('#res').innerHTML = r.slice(0, 300).map((i) =>
      '<div class="bcard' + (basket.has(i.code) ? ' on' : '') + '" data-code="' + esc(i.code) + '">' +
        '<div class="ph"' + (i.photos && i.photos[0] ? ' style="background-image:url(/p/' + esc(i.photos[0]) + '_t.jpg)"' : '') + '>' + (i.photos && i.photos[0] ? '' : '▢') + '</div>' +
        '<div class="tx"><b>' + esc(i.name) + '</b><span class="tagline">' + esc([i.size, i.color, (i.qty > 1 ? '×' + i.qty : '')].filter(Boolean).join(' · ')) + '</span><br>' +
        '<span class="' + (i.available ? 'av' : 'na') + ' small">' + esc(i.status) + '</span>' + (basket.has(i.code) ? ' <span class="small">✓ in request</span>' : '') +
        '<span class="where">📍 ' + esc(whereText(i)) + '</span></div></div>').join('') +
      (r.length > 300 ? '<p class="muted">Showing the first 300 — search to narrow it down.</p>' : '') + (r.length ? '' : '<div class="card empty">No matches.</div>');
    $$('.bcard', $('#res')).forEach((c) => c.onclick = () => detail(c.dataset.code));
  }
  function detail(code) {
    const i = item(code); if (!i) return;
    const rows = [['Department', i.category], ['Size', i.size], ['Colour', i.color], ['Fits', (i.fit || []).join(', ')], ['Period', i.period], ['Condition', i.condition],
      ['How many', i.qty > 1 ? i.qty : ''], ['Shows', (i.roles || []).map((r) => r.show + (r.character ? ' — ' + r.character : '')).join('; ')],
      ['For sale', i.for_sale ? (i.sale_price || 'Yes') : ''], ['For rent', i.for_rent ? (i.rent_rate || 'Yes') : ''], ['Loan out', i.for_loan ? (i.loan_terms || 'Yes') : ''], ['Sticker', i.code]].filter((x) => x[1]);
    const ph = i.photos || [];
    modal('<h2>' + esc(i.name) + '</h2>' +
      (ph.length ? '<img class="bigph" id="bp" src="/p/' + esc(ph[0]) + '.jpg" alt="">' + (ph.length > 1 ? '<div class="thumbs">' + ph.map((p) => '<img src="/p/' + esc(p) + '_t.jpg" data-p="' + esc(p) + '" alt="">').join('') + '</div>' : '') : '') +
      '<p class="' + (i.available ? 'av' : 'na') + '">' + esc(i.status) + '</p>' +
      '<div class="wherebig">📍 <b>Where it is:</b> ' + esc(whereText(i)) + '</div>' +
      (i.description ? '<p>' + esc(i.description) + '</p>' : '') +
      '<table class="small" style="width:100%;border-collapse:collapse">' + rows.map(([k, v]) => '<tr><td class="muted" style="padding:3px 8px 3px 0;vertical-align:top">' + esc(k) + '</td><td style="padding:3px 0">' + esc(v) + '</td></tr>').join('') + '</table>' +
      (i.qty > 1 ? '<label style="margin-top:12px">How many do you need?<input id="bq" type="number" min="1" max="' + i.qty + '" value="' + (basket.get(i.code) || 1) + '"></label>' : '') +
      '<div class="row" style="margin-top:12px"><button class="btn big" id="tog">' + (basket.has(i.code) ? 'Remove from request' : '＋ Add to request') + '</button><button class="btn alt" data-close>Close</button></div>',
    (m, close) => {
      $$('.thumbs img', m).forEach((t) => t.onclick = () => { $('#bp', m).src = '/p/' + t.dataset.p + '.jpg'; });
      $('#tog', m).onclick = () => {
        if (basket.has(i.code)) basket.delete(i.code);
        else basket.set(i.code, Math.max(1, Math.min(i.qty || 1, parseInt(($('#bq', m) || {}).value, 10) || 1)));
        saveBasket(); draw(); close(); toast(basket.has(i.code) ? 'Added to your request' : 'Removed', 'good');
      };
    });
  }
  function drawBasket() {
    let b = $('#basket');
    for (const c of [...basket.keys()]) if (C && !item(c)) basket.delete(c);
    if (!basket.size) { if (b) b.remove(); return; }
    if (!b) { b = document.createElement('button'); b.id = 'basket'; b.className = 'btn big'; document.body.appendChild(b); b.onclick = sendForm; }
    b.textContent = 'Send request (' + basket.size + ' item' + (basket.size === 1 ? '' : 's') + ')';
  }
  function sendForm() {
    const me = LS.get('me', {});
    modal('<h2>Send your request</h2>' +
      '<ul class="hist">' + [...basket].map(([c, q]) => '<li><b>' + esc((item(c) || {}).name || c) + '</b>' + (q > 1 ? ' ×' + q : '') + ' <button class="btn alt sm" data-rm="' + esc(c) + '">Remove</button></li>').join('') + '</ul>' +
      '<form id="rf"><label>Your name *<input id="rn" required maxlength="80" value="' + esc(me.name || '') + '" autocomplete="name"></label>' +
      '<label>Phone or email *<input id="rc" required maxlength="120" value="' + esc(me.contact || '') + '"></label>' +
      '<label>What is it for? <span class="muted small">(show, event, rental…)</span><input id="rw" maxlength="160"></label>' +
      '<div class="grid2"><label>Need it by<input id="rnb" type="date"></label><label>Bring it back by<input id="rrb" type="date"></label></div>' +
      '<label>Anything else?<textarea id="rno" maxlength="1000"></textarea></label>' +
      '<button class="btn big" id="rs">Send request</button></form>',
    (m, close) => {
      $$('[data-rm]', m).forEach((b) => b.onclick = () => { basket.delete(b.dataset.rm); saveBasket(); draw(); close(); if (basket.size) sendForm(); });
      $('#rf', m).onsubmit = async (e) => {
        e.preventDefault(); const btn = $('#rs', m); btn.disabled = true; btn.textContent = 'Sending…';
        const body = { name: $('#rn', m).value, contact: $('#rc', m).value, what_for: $('#rw', m).value, need_by: $('#rnb', m).value, return_by: $('#rrb', m).value,
          note: $('#rno', m).value, items: [...basket.keys()], qty: Object.fromEntries(basket) };
        try {
          await api('POST', '/api/requests', body);
          LS.set('me', { name: body.name, contact: body.contact }); basket.clear(); saveBasket(); draw(); close();
          modal('<h2>Request sent ✓</h2><p>The crew has it and will contact you at <b>' + esc(body.contact) + '</b>.</p><button class="btn big" data-close>OK</button>');
        } catch (er) { btn.disabled = false; btn.textContent = 'Send request'; toast(er.message, 'bad'); }
      };
    });
  }
  (async function boot() {
    try { C = await api('GET', '/api/catalog'); } catch (e) { view.innerHTML = '<div class="card">' + esc(e.message) + '</div>'; return; }
    $('#title').textContent = C.title || 'Rialto Inventory'; document.title = (C.title || 'Rialto Inventory') + ' — Browse & request';
    page(); drawBasket();
  })();
})();
