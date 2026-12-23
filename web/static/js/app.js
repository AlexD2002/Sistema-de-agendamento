const STUDIO_WA = '5581996763595';
const TIME_SLOTS = ['09:00', '10:00', '11:00', '12:00', '13:00', '14:00', '15:00', '16:00', '17:00', '18:00'];

const todayISO = (() => {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().split('T')[0];
})();
const addDaysISO = (days) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().split('T')[0];
};

const state = {
  step: 1,
  showingMyAppts: false,
  bookingDone: false,
  category: 'todos',
  services: [],
  selectedServiceIds: [],
  selectedDate: todayISO,
  selectedTime: null,
  occupiedSlots: [],
  session: null,
  features: {},
  afterLogin: 'book', // 'book' ou 'appointments': para onde ir depois do login
  adminPreview: false, // admin olhando o site sem sair do painel
  mfa: null, // { mode: 'login' | 'disable', onDone }
  adminData: { kpis: {}, appointments: [], clients: [], blocks: [] },
  adminBlockDate: todayISO,
};

// Escapa texto antes de colocar em innerHTML. Sem isso, um cliente que se cadastrasse com
// nome "<img src=x onerror=...>" executava código no navegador do admin ao abrir o painel.
const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ESC_MAP[c]);

const fmtBRL = (v) => Number(v || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const fmtDate = (iso) => { if (!iso) return '—'; const [y, m, d] = String(iso).split('-'); return `${d}/${m}/${y}`; };
const digits = (s) => (s || '').replace(/\D/g, '');
const maskPhone = (v) => {
  const d = digits(v).slice(0, 11);
  if (d.length <= 2) return d ? `(${d}` : '';
  if (d.length <= 3) return `(${d.slice(0, 2)}) ${d.slice(2)}`;
  if (d.length <= 7) return `(${d.slice(0, 2)}) ${d.slice(2, 3)} ${d.slice(3)}`;
  return `(${d.slice(0, 2)}) ${d.slice(2, 3)} ${d.slice(3, 7)}-${d.slice(7)}`;
};

function toast(msg, type = 'ok') {
  const box = document.getElementById('toast-container');
  const el = document.createElement('div');
  el.className = `px-4 py-3 rounded-2xl shadow-lg text-xs font-semibold animate-step ${type === 'err' ? 'bg-red-800 text-white' : 'bg-[#181A1D] text-white'}`;
  el.textContent = msg;
  box.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    ...opts,
    headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
    credentials: 'same-origin',
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    // Sessão do admin expirou: volta para o site em vez de deixar o painel quebrado.
    if (url.startsWith('/api/admin') && (res.status === 401 || res.status === 403) && state.session?.role === 'admin') {
      state.session = null;
      setTimeout(renderApp, 0);
    }
    const err = new Error(data.error || 'Erro na requisição');
    err.status = res.status;
    throw err;
  }
  return data;
}
const post = (url, body = {}) => api(url, { method: 'POST', body: JSON.stringify(body) });

function showModal(id) { const m = document.getElementById(id); m.classList.remove('hidden'); m.classList.add('flex'); }
function hideModal(id) { const m = document.getElementById(id); m.classList.add('hidden'); m.classList.remove('flex'); }

async function bootstrap() {
  try {
    const [sess, svcs] = await Promise.all([api('/api/auth/session'), api('/api/services')]);
    state.features = sess.features || {};
    state.session = sess.role ? sess : null;
    state.services = svcs;
  } catch (e) {
    toast('Não foi possível carregar os dados. Atualize a página.', 'err');
  }
  document.getElementById('google-btn').classList.toggle('hidden', !state.features.google_sim);
  renderApp();
}

function renderApp() {
  const isAdmin = state.session?.role === 'admin';
  document.getElementById('client-view').classList.toggle('hidden', isAdmin);
  document.getElementById('admin-view').classList.toggle('hidden', !isAdmin);
  if (isAdmin) { state.adminPreview = false; loadAdmin(); } else {
    renderHeader();
    renderWizard();
  }
}

function renderHeader() {
  const box = document.getElementById('client-header-actions');
  const isClient = state.session?.role === 'client';
  const panelBtn = state.adminPreview ? '<button onclick="openAdminArea()" class="px-3 py-1.5 rounded-full bg-[#9A7B4F] text-white text-xs font-semibold">Voltar ao painel</button>' : '';
  box.innerHTML = panelBtn + (isClient
    ? '<button onclick="openMyAppointments()" class="px-3 py-1.5 rounded-full bg-[#EFECE6] text-xs font-semibold">Minha conta</button><button onclick="logoutClient(true)" class="px-3 py-1.5 rounded-full border border-[#DDD9D0] text-xs">Sair</button>'
    : '<button onclick="openMyAppointments()" class="px-3 py-1.5 rounded-full border border-[#DDD9D0] text-xs font-semibold">Meus Agendamentos</button>');
}

function goToClientHome() { state.showingMyAppts = false; state.bookingDone = false; state.step = 1; renderWizard(); }
function jumpToStep(n) { if (!state.showingMyAppts && !state.bookingDone && n <= state.step) { state.step = n; renderWizard(); } }

async function handleNextStep() {
  if (state.step === 1) {
    if (!state.selectedServiceIds.length) return toast('Selecione ao menos um serviço.', 'err');
    state.step = 2;
  } else if (state.step === 2) {
    if (!state.selectedTime) return toast('Escolha um horário.', 'err');
    state.afterLogin = 'book';
    state.step = state.session?.role === 'client' ? 4 : 3;
  } else if (state.step === 3) {
    if (state.session?.role !== 'client') return toast('Entre para continuar.', 'err');
    state.step = 4;
  }
  renderWizard();
}

function handlePrevStep() {
  state.step = (state.step === 4 && state.session?.role === 'client') ? 2 : Math.max(1, state.step - 1);
  renderWizard();
}

function renderProgress() {
  [1, 2, 3, 4].forEach((n) => {
    const bar = document.querySelector(`#prog-${n} span`);
    const on = n <= state.step;
    bar.classList.toggle('bg-[#181A1D]', on);
    bar.classList.toggle('bg-[#DDD9D0]', !on);
  });
}

async function renderWizard() {
  const myAppts = document.getElementById('client-my-appts');
  const prog = document.getElementById('wizard-progress-bar');
  const foot = document.getElementById('wizard-footer-bar');
  [1, 2, 3, 4].forEach((n) => document.getElementById(`wizard-step-${n}`).classList.add('hidden'));
  myAppts.classList.add('hidden');

  if (state.showingMyAppts) {
    prog.classList.add('hidden');
    foot.classList.add('hidden');
    myAppts.classList.remove('hidden');
    return renderMyAppointments();
  }

  prog.classList.remove('hidden');
  renderProgress();
  document.getElementById(`wizard-step-${state.step}`).classList.remove('hidden');

  if (state.step === 1) renderStep1();
  if (state.step === 2) await renderStep2();
  if (state.step === 3) renderStep3();
  if (state.step === 4) renderStep4();

  const chosen = state.services.filter((s) => state.selectedServiceIds.includes(s.id));
  const total = chosen.reduce((a, b) => a + Number(b.price), 0);
  const left = document.getElementById('footer-left');
  const next = document.getElementById('footer-next-btn');

  if (state.bookingDone) return foot.classList.add('hidden');
  foot.classList.remove('hidden');
  next.classList.toggle('hidden', state.step === 4 || (state.step === 3 && state.session?.role !== 'client'));
  left.innerHTML = state.step === 1
    ? `<div><span class="text-xs text-[#5F6368] block">${chosen.length} selecionado(s)</span><strong class="font-serif-display text-2xl">${fmtBRL(total)}</strong></div>`
    : '<button onclick="handlePrevStep()" class="px-4 py-2.5 rounded-xl border border-[#DDD9D0] text-xs font-semibold">← Voltar</button>';
  next.textContent = state.step === 1 ? 'Escolher horário →' : 'Continuar →';
}

function renderCategoryButtons() {
  document.querySelectorAll('.cat-btn').forEach((b) => {
    const on = b.dataset.cat === state.category;
    b.className = `cat-btn px-4 py-2 rounded-full text-xs whitespace-nowrap ${on ? 'font-semibold bg-[#181A1D] text-white' : 'font-medium bg-white border border-[#DDD9D0] text-[#5F6368]'}`;
  });
}

function renderStep1() {
  renderCategoryButtons();
  const list = state.services.filter((s) => s.active && (state.category === 'todos' || s.category === state.category));
  document.getElementById('services-list').innerHTML = list.map((s) => {
    const sel = state.selectedServiceIds.includes(s.id);
    return `<button type="button" data-id="${esc(s.id)}" onclick="toggleService(this.dataset.id)" class="w-full text-left rounded-2xl p-4 border flex justify-between items-center ${sel ? 'bg-[#EFECE6] border-[#9A7B4F]' : 'bg-white border-[#DDD9D0]'}">
      <div><p class="text-sm font-semibold">${esc(s.name)}</p><span class="text-[10px] uppercase text-[#5F6368]">${esc(s.category)}</span></div>
      <span class="font-serif-display text-xl font-bold">${fmtBRL(s.price)}</span>
    </button>`;
  }).join('') || '<p class="text-xs text-[#5F6368]">Nenhum serviço nesta categoria.</p>';
}

function toggleService(id) {
  const i = state.selectedServiceIds.indexOf(id);
  if (i >= 0) state.selectedServiceIds.splice(i, 1); else state.selectedServiceIds.push(id);
  renderWizard();
}

async function renderStep2() {
  const chosen = state.services.filter((s) => state.selectedServiceIds.includes(s.id));
  document.getElementById('step2-summary-text').textContent = chosen.map((s) => s.name).join(' + ');
  document.getElementById('step2-summary-price').textContent = fmtBRL(chosen.reduce((a, b) => a + Number(b.price), 0));
  const inp = document.getElementById('wizard-date');
  inp.min = todayISO;
  inp.value = state.selectedDate;
  const grid = document.getElementById('times-grid');
  try {
    const avail = await api(`/api/availability?date=${encodeURIComponent(state.selectedDate)}`);
    state.occupiedSlots = avail.occupied || [];
  } catch (e) {
    grid.innerHTML = `<p class="col-span-full text-xs text-red-700">${esc(e.message)}</p>`;
    return;
  }
  if (state.occupiedSlots.includes(state.selectedTime)) state.selectedTime = null;
  grid.innerHTML = TIME_SLOTS.map((t) => {
    const busy = state.occupiedSlots.includes(t);
    const sel = state.selectedTime === t && !busy;
    if (busy) return `<button disabled class="py-3 rounded-xl text-xs bg-gray-100 text-gray-400 line-through">${t}</button>`;
    return `<button data-time="${t}" onclick="selectTime(this.dataset.time)" class="py-3 rounded-xl text-xs font-semibold border ${sel ? 'bg-[#181A1D] text-white' : 'bg-[#F6F5F2] border-[#DDD9D0]'}">${t}</button>`;
  }).join('');
}

function quickSelectDate(offset) { state.selectedDate = addDaysISO(offset); state.selectedTime = null; renderStep2(); }
function selectTime(t) { state.selectedTime = t; renderStep2(); }

function renderStep3() {
  const chosen = state.services.filter((s) => state.selectedServiceIds.includes(s.id));
  document.getElementById('step3-summary-text').textContent = chosen.map((s) => s.name).join(' + ') || '—';
  document.getElementById('step3-summary-dt').textContent = state.selectedTime ? `${fmtDate(state.selectedDate)} às ${state.selectedTime}` : '—';
  document.getElementById('step3-summary-price').textContent = fmtBRL(chosen.reduce((a, b) => a + Number(b.price), 0));
  const user = state.session?.role === 'client' ? state.session.user : null;
  document.getElementById('step3-logged-card').classList.toggle('hidden', !user);
  document.getElementById('step3-auth-card').classList.toggle('hidden', !!user);
  if (user) {
    document.getElementById('logged-name').textContent = user.name;
    document.getElementById('logged-contact').textContent = `${user.phone} • ${user.email}`;
  }
}

function setStep3AuthTab(tab) {
  document.getElementById('w-form-login').classList.toggle('hidden', tab !== 'login');
  document.getElementById('w-form-register').classList.toggle('hidden', tab !== 'register');
  [['w-tab-login', 'login'], ['w-tab-register', 'register']].forEach(([id, t]) => {
    const b = document.getElementById(id);
    b.className = `py-2 rounded-xl ${t === tab ? 'bg-white shadow-sm' : 'text-[#5F6368]'}`;
  });
}

function renderStep4() {
  document.getElementById('step4-review').classList.toggle('hidden', state.bookingDone);
  document.getElementById('step4-success').classList.toggle('hidden', !state.bookingDone);
  if (state.bookingDone) return;
  const chosen = state.services.filter((s) => state.selectedServiceIds.includes(s.id));
  const user = state.session.user;
  document.getElementById('rev-services').innerHTML = chosen.map((s) => `<div class="flex justify-between"><span>${esc(s.name)}</span><strong>${fmtBRL(s.price)}</strong></div>`).join('');
  document.getElementById('rev-date').textContent = fmtDate(state.selectedDate);
  document.getElementById('rev-time').textContent = state.selectedTime;
  document.getElementById('rev-user').textContent = user.name;
  document.getElementById('rev-phone').textContent = user.phone;
  document.getElementById('rev-total').textContent = fmtBRL(chosen.reduce((a, b) => a + Number(b.price), 0));
}

async function finalizeBooking() {
  const btn = document.getElementById('confirm-booking-btn');
  btn.disabled = true; // evita agendamento duplo com dois cliques
  try {
    const appt = await post('/api/appointments', { date: state.selectedDate, time: state.selectedTime, service_ids: state.selectedServiceIds });
    const names = (appt.services || []).map((s) => s.name).join(', ');
    const clientName = state.session?.user?.name || 'Cliente';
    document.getElementById('suc-code').textContent = appt.id;
    document.getElementById('suc-details').innerHTML = `<p>Data/Hora: <strong>${fmtDate(appt.date)} às ${esc(appt.time)}</strong></p><p>Serviços: <strong>${esc(names)}</strong></p><p>Total: <strong>${fmtBRL(appt.total)}</strong></p>`;
    const waMsg = `Olá! Acabei de agendar no *STUDIO VITAL* (Andreia Vital):\n\n• *Cliente:* ${clientName}\n• *Data:* ${fmtDate(appt.date)}\n• *Horário:* ${appt.time}\n• *Serviços:* ${names}\n• *Total:* ${fmtBRL(appt.total)}`;
    document.getElementById('suc-wa-link').href = `https://wa.me/${STUDIO_WA}?text=${encodeURIComponent(waMsg)}`;
    state.bookingDone = true;
    state.selectedServiceIds = [];
    state.selectedTime = null;
    renderWizard();
    toast('Agendamento confirmado!');
  } catch (e) {
    toast(e.message, 'err');
    if (e.status === 409) { state.selectedTime = null; state.step = 2; renderWizard(); }
  } finally {
    btn.disabled = false;
  }
}

async function openMyAppointments() {
  if (state.session?.role !== 'client') { state.afterLogin = 'appointments'; state.showingMyAppts = false; state.step = 3; return renderWizard(); }
  state.showingMyAppts = true;
  renderWizard();
}

async function renderMyAppointments() {
  renderMfaWidgets();
  const box = document.getElementById('my-appts-list');
  try {
    const list = await api('/api/appointments');
    box.innerHTML = list.map((a) => `
      <div class="bg-white rounded-2xl border border-[#DDD9D0] p-4 flex justify-between items-center gap-3">
        <div><strong class="text-sm">${esc(a.id)} • ${fmtDate(a.date)} às ${esc(a.time)}</strong><p class="text-xs text-[#5F6368]">${esc((a.services || []).map((s) => s.name).join(', '))}</p></div>
        <div class="text-right"><strong class="block">${fmtBRL(a.total)}</strong><span class="text-xs">${esc(a.status)}</span></div>
      </div>
    `).join('') || '<p class="text-xs text-[#5F6368]">Sem agendamentos.</p>';
  } catch (e) {
    if (e.status === 401) { state.session = null; renderHeader(); state.showingMyAppts = false; return openMyAppointments(); }
    box.innerHTML = `<p class="text-xs text-red-700">${esc(e.message)}</p>`;
  }
}

function onClientLoggedIn(sess) {
  state.session = sess;
  state.adminPreview = false;
  ['w-login-pass', 'w-reg-pass'].forEach((id) => { document.getElementById(id).value = ''; });
  renderHeader();
  if (state.afterLogin === 'appointments') {
    state.afterLogin = 'book';
    state.showingMyAppts = true;
    return renderWizard();
  }
  const ready = state.selectedServiceIds.length && state.selectedTime;
  state.step = ready ? 4 : 1;
  renderWizard();
}

// Se a conta tem 2FA, o login devolve { mfa_required: true } e pedimos o código do app.
function handleAuthResult(res, onDone) {
  if (res.mfa_required) return openMfaModal('login', onDone);
  return onDone(res);
}

async function logoutClient(goHome) {
  try { await post('/api/auth/logout'); } catch (e) { /* segue mesmo assim */ }
  state.session = null;
  state.adminPreview = false;
  renderHeader();
  if (goHome) goToClientHome(); else renderWizard();
}

function openGoogleModal() { showModal('google-modal'); }
function closeGoogleModal() { hideModal('google-modal'); }
function openAdminLoginModal() { showModal('admin-modal'); document.getElementById('admin-email').focus(); }
function closeAdminLoginModal() { hideModal('admin-modal'); document.getElementById('admin-pass').value = ''; }

// "Área Profissional": se o admin ainda está logado, volta direto ao painel.
async function openAdminArea() {
  try {
    const s = await api('/api/auth/session');
    if (s.role === 'admin') { state.session = s; return renderApp(); }
  } catch (e) { /* abre o login */ }
  state.adminPreview = false;
  renderHeader();
  openAdminLoginModal();
}

// Antes: marcava o admin como "cliente sem usuário" e o passo 4 quebrava (user null).
function exitAdminToClient() {
  state.session = null;
  state.adminPreview = true;
  document.getElementById('admin-view').classList.add('hidden');
  document.getElementById('client-view').classList.remove('hidden');
  renderHeader();
  goToClientHome();
}
async function logoutAdmin() {
  try { await post('/api/auth/logout'); } catch (e) { /* segue */ }
  state.session = null;
  renderApp();
}

/* ---------- Verificação em duas etapas (Google Authenticator) ---------- */

function renderMfaWidgets() {
  const on = !!state.session?.mfa_enabled;
  document.querySelectorAll('[data-mfa-widget]').forEach((box) => {
    box.innerHTML = `
      <div class="flex items-start justify-between gap-3">
        <div>
          <p class="text-sm font-semibold">Verificação em duas etapas</p>
          <p class="text-xs text-[#5F6368] mt-0.5">${on
            ? 'Ativa. Ao entrar, pedimos o código de 6 dígitos do Google Authenticator.'
            : 'Desativada. Ative para que o login também peça um código gerado no seu celular.'}</p>
        </div>
        <span class="shrink-0 px-2.5 py-1 rounded-full text-[10px] font-bold tracking-wide ${on ? 'bg-green-100 text-green-800' : 'bg-[#F3EFE8] text-[#9A7B4F]'}">${on ? 'ATIVA' : 'DESATIVADA'}</span>
      </div>
      <button type="button" onclick="${on ? 'startMfaDisable()' : 'startMfaSetup()'}"
        class="mt-4 w-full py-3 rounded-2xl text-sm font-semibold ${on ? 'border border-[#DDD9D0] text-red-700' : 'bg-[#181A1D] text-white'}">
        ${on ? 'Desativar verificação' : 'Ativar Google Authenticator'}
      </button>`;
  });
  document.getElementById('admin-mfa-banner')?.classList.toggle('hidden', on || state.session?.role !== 'admin');
}

function setMfaEnabled(on) {
  if (state.session) state.session.mfa_enabled = on;
  renderMfaWidgets();
}

async function startMfaSetup() {
  try {
    const data = await post('/api/auth/mfa/setup');
    document.getElementById('mfa-qr').src = data.qr_svg;
    document.getElementById('mfa-secret').textContent = data.secret.match(/.{1,4}/g).join(' ');
    document.getElementById('mfa-setup-code').value = '';
    showModal('mfa-setup-modal');
    document.getElementById('mfa-setup-code').focus();
  } catch (e) { toast(e.message, 'err'); }
}

function closeMfaSetupModal() {
  hideModal('mfa-setup-modal');
  // não deixa o segredo pendurado na página
  document.getElementById('mfa-qr').removeAttribute('src');
  document.getElementById('mfa-secret').textContent = '';
}

function startMfaDisable() { openMfaModal('disable', () => {}); }

function openMfaModal(mode, onDone) {
  state.mfa = { mode, onDone };
  const login = mode === 'login';
  document.getElementById('mfa-code-title').textContent = login ? 'Verificação em duas etapas' : 'Desativar verificação';
  document.getElementById('mfa-code-desc').textContent = login
    ? 'Abra o Google Authenticator no celular e digite o código de 6 dígitos do STUDIO VITAL.'
    : 'Para confirmar, digite o código atual do Google Authenticator.';
  document.getElementById('mfa-code-submit').textContent = login ? 'Verificar e entrar' : 'Desativar';
  document.getElementById('mfa-code-input').value = '';
  showModal('mfa-code-modal');
  document.getElementById('mfa-code-input').focus();
}

function closeMfaModal(cancelled = true) {
  hideModal('mfa-code-modal');
  // Cancelou no meio do login: descarta a etapa pendente no servidor.
  if (cancelled && state.mfa?.mode === 'login') post('/api/auth/logout').catch(() => {});
  state.mfa = null;
}

/* ---------- Painel profissional ---------- */

async function loadAdmin() {
  try {
    state.adminData = await api('/api/admin/dashboard');
    const { kpis } = state.adminData || {};
    if (state.session) state.session.mfa_enabled = !!state.adminData.admin_mfa_enabled;
    document.getElementById('kpi-today').textContent = kpis?.today_count || 0;
    document.getElementById('kpi-pending').textContent = kpis?.pending_count || 0;
    document.getElementById('kpi-revenue').textContent = fmtBRL(kpis?.revenue || 0);
    renderAdminAgenda();
    renderAdminReminders();
    renderAdminClients();
    renderAdminServices();
    renderAdminBlocks();
    renderMfaWidgets();
  } catch (err) {
    toast(err.message || 'Erro ao carregar painel.', 'err');
  }
}

function showAdminTab(tab) {
  ['agenda', 'lembretes', 'clientes', 'servicos', 'bloqueios', 'seguranca'].forEach((t) => document.getElementById(`admin-tab-${t}`).classList.toggle('hidden', t !== tab));
  document.querySelectorAll('.admin-nav-btn').forEach((b) => {
    const on = b.dataset.adminTab === tab;
    b.className = `admin-nav-btn px-4 py-2.5 rounded-xl text-sm text-left whitespace-nowrap ${on ? 'font-semibold bg-[#181A1D] text-white' : 'text-[#5F6368]'}`;
  });
}

function renderAdminAgenda() {
  const tbody = document.getElementById('admin-appts-tbody');
  const q = (document.getElementById('admin-search')?.value || '').toLowerCase();
  const fDate = document.getElementById('admin-filter-date')?.value || '';
  const fStatus = document.getElementById('admin-filter-status')?.value || 'todos';
  const rows = (state.adminData.appointments || []).filter((a) =>
    (!q || (a.user_name || '').toLowerCase().includes(q)) && (!fDate || a.date === fDate) && (fStatus === 'todos' || a.status === fStatus)
  );
  if (!rows.length) {
    tbody.innerHTML = '<tr><td colspan="6" class="p-4 text-xs text-[#5F6368]">Nenhum agendamento encontrado.</td></tr>';
    return;
  }
  const btn = 'px-2 py-1 rounded border text-xs';
  tbody.innerHTML = rows.map((a) => {
    const actions = a.status === 'Confirmado'
      ? `<button data-id="${esc(a.id)}" onclick="setApptStatus(this.dataset.id,'Concluído')" class="${btn}">Concluir</button>
         <button data-id="${esc(a.id)}" onclick="setApptStatus(this.dataset.id,'Cancelado')" class="${btn} text-red-700">Cancelar</button>`
      : a.status === 'Cancelado'
        ? `<button data-id="${esc(a.id)}" onclick="setApptStatus(this.dataset.id,'Confirmado')" class="${btn}">Reativar</button>`
        : '';
    return `
    <tr>
      <td class="p-3 whitespace-nowrap">${fmtDate(a.date)} ${esc(a.time)}</td>
      <td class="p-3">${esc(a.user_name)} <span class="text-xs text-[#5F6368]">${esc(a.user_phone)}</span></td>
      <td class="p-3 text-xs">${esc((a.services || []).map((s) => s.name).join(', '))}</td>
      <td class="p-3">${fmtBRL(a.total)}</td>
      <td class="p-3 text-xs">${esc(a.status)}</td>
      <td class="p-3 text-right space-x-1 whitespace-nowrap">${actions}</td>
    </tr>`;
  }).join('');
}

async function setApptStatus(id, status) {
  if (status === 'Cancelado' && !confirm('Cancelar este agendamento?')) return;
  try {
    await api(`/api/admin/appointments/${encodeURIComponent(id)}/status`, { method: 'PATCH', body: JSON.stringify({ status }) });
    toast(`Agendamento ${status.toLowerCase()}.`);
    loadAdmin();
  } catch (e) { toast(e.message, 'err'); }
}

function renderAdminReminders() {
  const showAll = document.getElementById('reminder-show-all')?.checked;
  const now = new Date();
  const list = (state.adminData.appointments || []).filter((a) => {
    if (a.status !== 'Confirmado') return false;
    if (showAll) return true;
    const dt = new Date(`${a.date}T${a.time}:00`);
    const diff = (dt - now) / 60000;
    return diff >= -15 && diff <= 90;
  });
  document.getElementById('admin-reminders-list').innerHTML = list.map((a) => {
    const wa = `https://wa.me/55${digits(a.user_phone)}?text=${encodeURIComponent(`Olá ${a.user_name}, lembrete do STUDIO VITAL hoje às ${a.time}.`)}`;
    return `<div class="p-4 flex justify-between items-center gap-3"><div><strong>${esc(a.user_name)}</strong> • ${fmtDate(a.date)} ${esc(a.time)}</div><a href="${esc(wa)}" target="_blank" rel="noopener" class="px-3 py-2 rounded-xl bg-[#25D366] text-white text-xs font-semibold">WhatsApp</a></div>`;
  }).join('') || '<div class="p-6 text-xs text-[#5F6368]">Nenhum lembrete na janela atual.</div>';
}

async function runRemindersApi() {
  try {
    const res = await post('/api/admin/reminders/run');
    toast(`Verificados: ${res.checked} • Enviados via API: ${(res.sent_ids || []).length}`);
    loadAdmin();
  } catch (e) { toast(e.message, 'err'); }
}

function renderAdminClients() {
  document.getElementById('admin-clients-tbody').innerHTML = (state.adminData.clients || []).map((c) => `
    <tr>
      <td class="p-3">${esc(c.name)}</td><td class="p-3">${esc(c.phone)}</td><td class="p-3">${esc(c.email)}</td>
      <td class="p-3">${esc(c.appointments_count)}</td><td class="p-3 text-right">${fmtBRL(c.total_spent)}</td>
      <td class="p-3 text-right whitespace-nowrap">${c.mfa_enabled
        ? `<span class="text-[10px] font-bold text-green-800">ATIVA</span> <button data-id="${esc(c.id)}" data-name="${esc(c.name)}" onclick="resetClientMfa(this.dataset.id, this.dataset.name)" class="ml-1 px-2 py-1 rounded border text-xs">Resetar</button>`
        : '<span class="text-xs text-[#5F6368]">—</span>'}</td>
    </tr>
  `).join('') || '<tr><td colspan="6" class="p-4 text-xs text-[#5F6368]">Nenhum cliente ainda.</td></tr>';
}

async function resetClientMfa(id, name) {
  if (!confirm(`Remover a verificação em duas etapas de ${name}? Use só se a cliente perdeu o celular e você confirmou a identidade dela.`)) return;
  try {
    await post(`/api/admin/users/${encodeURIComponent(id)}/mfa/reset`);
    toast('2FA removida. A cliente pode ativar de novo em "Minha conta".');
    loadAdmin();
  } catch (e) { toast(e.message, 'err'); }
}

function renderAdminServices() {
  document.getElementById('admin-services-list').innerHTML = state.services.map((s) => `
    <div class="p-4 flex flex-wrap gap-2 justify-between items-center">
      <div class="flex gap-2 flex-1">
        <input id="sn-${esc(s.id)}" value="${esc(s.name)}" maxlength="120" class="px-3 py-2 rounded-xl bg-[#F6F5F2] border text-xs flex-1" />
        <input id="sp-${esc(s.id)}" type="number" min="0" step="0.01" value="${esc(s.price)}" class="px-3 py-2 rounded-xl bg-[#F6F5F2] border text-xs w-24" />
      </div>
      <button data-id="${esc(s.id)}" onclick="saveSvc(this.dataset.id)" class="px-3 py-2 rounded-xl bg-[#181A1D] text-white text-xs font-semibold">Salvar</button>
    </div>
  `).join('');
}

async function saveSvc(id) {
  const name = document.getElementById(`sn-${id}`).value.trim();
  const price = Number(document.getElementById(`sp-${id}`).value);
  if (!name || !Number.isFinite(price) || price < 0) return toast('Confira o nome e o preço.', 'err');
  try {
    await api(`/api/admin/services/${encodeURIComponent(id)}`, { method: 'PATCH', body: JSON.stringify({ name, price }) });
    state.services = await api('/api/services');
    renderAdminServices();
    toast('Serviço salvo!');
  } catch (e) { toast(e.message, 'err'); }
}

function renderAdminBlocks() {
  const inp = document.getElementById('admin-block-date');
  inp.value = state.adminBlockDate;
  const blocked = (state.adminData.blocks || []).filter((b) => b.date === state.adminBlockDate).map((b) => b.time);
  document.getElementById('admin-block-grid').innerHTML = TIME_SLOTS.map((t) => {
    const isB = blocked.includes(t);
    return `<button data-time="${t}" onclick="toggleBlock(this.dataset.time)" class="py-2.5 rounded-xl text-xs font-semibold border ${isB ? 'bg-red-100 text-red-700' : 'bg-[#F6F5F2]'}">${t}</button>`;
  }).join('');
}

async function toggleBlock(time) {
  try {
    await post('/api/admin/blocks/toggle', { date: state.adminBlockDate, time });
    loadAdmin();
  } catch (e) { toast(e.message, 'err'); }
}

/* ---------- Eventos ---------- */

function onSubmit(id, handler) {
  const form = document.getElementById(id);
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = form.querySelector('button[type="submit"]');
    if (btn) btn.disabled = true;
    try { await handler(); } catch (err) { toast(err.message, 'err'); } finally { if (btn) btn.disabled = false; }
  });
}

document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('wizard-date').addEventListener('change', (e) => { state.selectedDate = e.target.value; state.selectedTime = null; renderStep2(); });
  document.getElementById('admin-block-date').addEventListener('change', (e) => { state.adminBlockDate = e.target.value; renderAdminBlocks(); });
  document.querySelectorAll('.cat-btn').forEach((b) => b.addEventListener('click', () => { state.category = b.dataset.cat; renderStep1(); }));
  document.querySelectorAll('.admin-nav-btn').forEach((b) => b.addEventListener('click', () => showAdminTab(b.dataset.adminTab)));
  ['admin-search', 'admin-filter-date', 'admin-filter-status'].forEach((id) => document.getElementById(id)?.addEventListener('input', renderAdminAgenda));
  document.getElementById('reminder-show-all')?.addEventListener('change', renderAdminReminders);

  ['w-reg-phone', 'google-phone'].forEach((id) => {
    document.getElementById(id)?.addEventListener('input', (e) => { e.target.value = maskPhone(e.target.value); });
  });
  ['mfa-code-input', 'mfa-setup-code'].forEach((id) => {
    document.getElementById(id).addEventListener('input', (e) => { e.target.value = digits(e.target.value).slice(0, 6); });
  });

  onSubmit('w-form-login', async () => {
    const res = await post('/api/auth/login', { identifier: document.getElementById('w-login-id').value, password: document.getElementById('w-login-pass').value });
    handleAuthResult(res, onClientLoggedIn);
  });

  onSubmit('w-form-register', async () => {
    const res = await post('/api/auth/register', { name: document.getElementById('w-reg-name').value, phone: document.getElementById('w-reg-phone').value, email: document.getElementById('w-reg-email').value, password: document.getElementById('w-reg-pass').value });
    onClientLoggedIn(res);
  });

  onSubmit('google-form', async () => {
    const res = await post('/api/auth/google-sim', { phone: document.getElementById('google-phone').value });
    closeGoogleModal();
    handleAuthResult(res, onClientLoggedIn);
  });

  onSubmit('admin-login-form', async () => {
    const res = await post('/api/auth/admin-login', { email: document.getElementById('admin-email').value, password: document.getElementById('admin-pass').value });
    closeAdminLoginModal();
    handleAuthResult(res, (s) => { state.session = s; renderApp(); });
  });

  onSubmit('mfa-code-form', async () => {
    const code = document.getElementById('mfa-code-input').value;
    if (code.length !== 6) return toast('Digite os 6 dígitos.', 'err');
    const { mode, onDone } = state.mfa || {};
    if (mode === 'login') {
      const res = await post('/api/auth/mfa/verify', { code });
      closeMfaModal(false);
      onDone(res);
    } else if (mode === 'disable') {
      await post('/api/auth/mfa/disable', { code });
      closeMfaModal(false);
      setMfaEnabled(false);
      toast('Verificação em duas etapas desativada.');
    }
  });

  onSubmit('mfa-setup-form', async () => {
    const code = document.getElementById('mfa-setup-code').value;
    if (code.length !== 6) return toast('Digite os 6 dígitos.', 'err');
    await post('/api/auth/mfa/enable', { code });
    closeMfaSetupModal();
    setMfaEnabled(true);
    toast('Pronto! O próximo login vai pedir o código do app.');
  });

  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if (!document.getElementById('mfa-code-modal').classList.contains('hidden')) closeMfaModal();
    else if (!document.getElementById('mfa-setup-modal').classList.contains('hidden')) closeMfaSetupModal();
    else { closeGoogleModal(); closeAdminLoginModal(); }
  });

  bootstrap();
});
