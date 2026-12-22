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
  adminData: { kpis: {}, appointments: [], clients: [], blocks: [] },
  adminBlockDate: todayISO,
};

const fmtBRL = (v) => Number(v || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const fmtDate = (iso) => { if (!iso) return '—'; const [y, m, d] = iso.split('-'); return `${d}/${m}/${y}`; };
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
  setTimeout(() => el.remove(), 3000);
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || 'Erro na requisição');
  return data;
}

async function bootstrap() {
  const [sess, svcs] = await Promise.all([api('/api/auth/session'), api('/api/services')]);
  state.session = sess.role ? sess : null;
  state.services = svcs;
  renderApp();
}

function renderApp() {
  const isAdmin = state.session?.role === 'admin';
  document.getElementById('client-view').classList.toggle('hidden', isAdmin);
  document.getElementById('admin-view').classList.toggle('hidden', !isAdmin);
  if (isAdmin) loadAdmin();
  else {
    renderHeader();
    renderWizard();
  }
}

function renderHeader() {
  const box = document.getElementById('client-header-actions');
  const isClient = state.session?.role === 'client';
  box.innerHTML = isClient
    ? `<button onclick="openMyAppointments()" class="px-3 py-1.5 rounded-full bg-[#EFECE6] text-xs font-semibold">Meus Agendamentos</button><button onclick="logoutClient(true)" class="px-3 py-1.5 rounded-full border border-[#DDD9D0] text-xs">Sair</button>`
    : `<button onclick="openMyAppointments()" class="px-3 py-1.5 rounded-full border border-[#DDD9D0] text-xs font-semibold">Meus Agendamentos</button>`;
}

function goToClientHome() { state.showingMyAppts = false; state.bookingDone = false; state.step = 1; renderWizard(); }
function jumpToStep(n) { if (!state.showingMyAppts && !state.bookingDone && n <= state.step) { state.step = n; renderWizard(); } }

async function handleNextStep() {
  if (state.step === 1) {
    if (!state.selectedServiceIds.length) return toast('Selecione ao menos um serviço.', 'err');
    state.step = 2;
  } else if (state.step === 2) {
    if (!state.selectedTime) return toast('Escolha um horário.', 'err');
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
    : `<button onclick="handlePrevStep()" class="px-4 py-2.5 rounded-xl border border-[#DDD9D0] text-xs font-semibold">← Voltar</button>`;
  next.textContent = state.step === 1 ? 'Escolher horário →' : 'Continuar →';
}

function renderStep1() {
  const list = state.services.filter((s) => s.active && (state.category === 'todos' || s.category === state.category));
  document.getElementById('services-list').innerHTML = list.map((s) => {
    const sel = state.selectedServiceIds.includes(s.id);
    return `<button type="button" onclick="toggleService('${s.id}')" class="w-full text-left rounded-2xl p-4 border flex justify-between items-center ${sel ? 'bg-[#EFECE6] border-[#9A7B4F]' : 'bg-white border-[#DDD9D0]'}">
      <div><p class="text-sm font-semibold">${s.name}</p><span class="text-[10px] uppercase text-[#5F6368]">${s.category}</span></div>
      <span class="font-serif-display text-xl font-bold">${fmtBRL(s.price)}</span>
    </button>`;
  }).join('');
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
  const avail = await api(`/api/availability?date=${encodeURIComponent(state.selectedDate)}`);
  state.occupiedSlots = avail.occupied || [];
  document.getElementById('times-grid').innerHTML = TIME_SLOTS.map((t) => {
    const busy = state.occupiedSlots.includes(t);
    const sel = state.selectedTime === t && !busy;
    if (busy) return `<button disabled class="py-3 rounded-xl text-xs bg-gray-100 text-gray-400 line-through">${t}</button>`;
    return `<button onclick="selectTime('${t}')" class="py-3 rounded-xl text-xs font-semibold border ${sel ? 'bg-[#181A1D] text-white' : 'bg-[#F6F5F2] border-[#DDD9D0]'}">${t}</button>`;
  }).join('');
}

function quickSelectDate(offset) { state.selectedDate = addDaysISO(offset); state.selectedTime = null; renderStep2(); }
function selectTime(t) { state.selectedTime = t; renderStep2(); }

function renderStep3() {
  const chosen = state.services.filter((s) => state.selectedServiceIds.includes(s.id));
  document.getElementById('step3-summary-text').textContent = chosen.map((s) => s.name).join(' + ');
  document.getElementById('step3-summary-dt').textContent = `${fmtDate(state.selectedDate)} às ${state.selectedTime}`;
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
}

function renderStep4() {
  document.getElementById('step4-review').classList.toggle('hidden', state.bookingDone);
  document.getElementById('step4-success').classList.toggle('hidden', !state.bookingDone);
  if (state.bookingDone) return;
  const chosen = state.services.filter((s) => state.selectedServiceIds.includes(s.id));
  const user = state.session.user;
  document.getElementById('rev-services').innerHTML = chosen.map((s) => `<div class="flex justify-between"><span>${s.name}</span><strong>${fmtBRL(s.price)}</strong></div>`).join('');
  document.getElementById('rev-date').textContent = fmtDate(state.selectedDate);
  document.getElementById('rev-time').textContent = state.selectedTime;
  document.getElementById('rev-user').textContent = user.name;
  document.getElementById('rev-phone').textContent = user.phone;
  document.getElementById('rev-total').textContent = fmtBRL(chosen.reduce((a, b) => a + Number(b.price), 0));
}

async function finalizeBooking() {
  try {
    const appt = await api('/api/appointments', {
      method: 'POST',
      body: JSON.stringify({ date: state.selectedDate, time: state.selectedTime, service_ids: state.selectedServiceIds }),
    });
    const names = (appt.services || []).map((s) => s.name).join(', ');
    const clientName = state.session?.user?.name || 'Cliente';
    document.getElementById('suc-code').textContent = appt.id;
    document.getElementById('suc-details').innerHTML = `<p>Data/Hora: <strong>${fmtDate(appt.date)} às ${appt.time}</strong></p><p>Serviços: <strong>${names}</strong></p><p>Total: <strong>${fmtBRL(appt.total)}</strong></p>`;
    const waMsg = `Olá! Acabei de agendar no *STUDIO VITAL* (Andreia Vital):\n\n• *Cliente:* ${clientName}\n• *Data:* ${fmtDate(appt.date)}\n• *Horário:* ${appt.time}\n• *Serviços:* ${names}\n• *Total:* ${fmtBRL(appt.total)}`;
    document.getElementById('suc-wa-link').href = `https://wa.me/${STUDIO_WA}?text=${encodeURIComponent(waMsg)}`;
    state.bookingDone = true;
    state.selectedServiceIds = [];
    state.selectedTime = null;
    renderWizard();
    toast('Agendamento confirmado!');
  } catch (e) { toast(e.message, 'err'); }
}

async function openMyAppointments() {
  if (state.session?.role !== 'client') { state.step = 3; return renderWizard(); }
  state.showingMyAppts = true;
  renderWizard();
}

async function renderMyAppointments() {
  const list = await api('/api/appointments');
  document.getElementById('my-appts-list').innerHTML = list.map((a) => `
    <div class="bg-white rounded-2xl border border-[#DDD9D0] p-4 flex justify-between items-center gap-3">
      <div><strong class="text-sm">${a.id} • ${fmtDate(a.date)} às ${a.time}</strong><p class="text-xs text-[#5F6368]">${(a.services || []).map((s) => s.name).join(', ')}</p></div>
      <div class="text-right"><strong class="block">${fmtBRL(a.total)}</strong><span class="text-xs">${a.status}</span></div>
    </div>
  `).join('') || '<p class="text-xs text-[#5F6368]">Sem agendamentos.</p>';
}

async function logoutClient(goHome) {
  await api('/api/auth/logout', { method: 'POST' });
  state.session = null;
  renderHeader();
  if (goHome) goToClientHome(); else renderWizard();
}

function openGoogleModal() { const m = document.getElementById('google-modal'); m.classList.remove('hidden'); m.classList.add('flex'); }
function closeGoogleModal() { const m = document.getElementById('google-modal'); m.classList.add('hidden'); m.classList.remove('flex'); }
function openAdminLoginModal() { const m = document.getElementById('admin-modal'); m.classList.remove('hidden'); m.classList.add('flex'); }
function closeAdminLoginModal() { const m = document.getElementById('admin-modal'); m.classList.add('hidden'); m.classList.remove('flex'); }
function exitAdminToClient() { state.session = { role: 'client', user: null }; document.getElementById('admin-view').classList.add('hidden'); document.getElementById('client-view').classList.remove('hidden'); goToClientHome(); }
async function logoutAdmin() { await api('/api/auth/logout', { method: 'POST' }); state.session = null; renderApp(); }

async function loadAdmin() {
  try {
    state.adminData = await api('/api/admin/dashboard');
    const { kpis } = state.adminData || {};
    const elToday = document.getElementById('kpi-today');
    const elPending = document.getElementById('kpi-pending');
    const elRevenue = document.getElementById('kpi-revenue');
    if (elToday) elToday.textContent = kpis?.today_count || 0;
    if (elPending) elPending.textContent = kpis?.pending_count || 0;
    if (elRevenue) elRevenue.textContent = fmtBRL(kpis?.revenue || 0);
    renderAdminAgenda();
    renderAdminReminders();
    renderAdminClients();
    renderAdminServices();
    renderAdminBlocks();
  } catch (err) {
    toast(err.message || 'Erro ao carregar painel.', 'err');
  }
}

function renderAdminAgenda() {
  const tbody = document.getElementById('admin-appts-tbody');
  if (!tbody) return;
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
  tbody.innerHTML = rows.map((a) => `
    <tr>
      <td class="p-3">${fmtDate(a.date)} ${a.time}</td>
      <td class="p-3">${a.user_name} <span class="text-xs text-[#5F6368]">${a.user_phone}</span></td>
      <td class="p-3 text-xs">${(a.services || []).map((s) => s.name).join(', ')}</td>
      <td class="p-3">${fmtBRL(a.total)}</td>
      <td class="p-3 text-xs">${a.status}</td>
      <td class="p-3 text-right space-x-1">
        <button onclick="setApptStatus('${a.id}','Concluído')" class="px-2 py-1 rounded border text-xs">Concluir</button>
        <button onclick="setApptStatus('${a.id}','Cancelado')" class="px-2 py-1 rounded border text-xs text-red-700">Cancelar</button>
      </td>
    </tr>
  `).join('');
}

async function setApptStatus(id, status) {
  await api(`/api/admin/appointments/${id}/status`, { method: 'PATCH', body: JSON.stringify({ status }) });
  loadAdmin();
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
    return `<div class="p-4 flex justify-between items-center gap-3"><div><strong>${a.user_name}</strong> • ${fmtDate(a.date)} ${a.time}</div><a href="${wa}" target="_blank" class="px-3 py-2 rounded-xl bg-[#25D366] text-white text-xs font-semibold">WhatsApp</a></div>`;
  }).join('') || '<div class="p-6 text-xs text-[#5F6368]">Nenhum lembrete na janela atual.</div>';
}

async function runRemindersApi() {
  const res = await api('/api/admin/reminders/run', { method: 'POST' });
  toast(`Verificados: ${res.checked} • Enviados via API: ${(res.sent_ids || []).length}`);
  loadAdmin();
}

function renderAdminClients() {
  document.getElementById('admin-clients-tbody').innerHTML = (state.adminData.clients || []).map((c) => `
    <tr><td class="p-3">${c.name}</td><td class="p-3">${c.phone}</td><td class="p-3">${c.email}</td><td class="p-3">${c.appointments_count}</td><td class="p-3 text-right">${fmtBRL(c.total_spent)}</td></tr>
  `).join('');
}

function renderAdminServices() {
  const box = document.getElementById('admin-services-list');
  if (!box) return;
  box.innerHTML = state.services.map((s) => `
    <div class="p-4 flex flex-wrap gap-2 justify-between items-center">
      <div class="flex gap-2 flex-1">
        <input id="sn-${s.id}" value="${s.name}" class="px-3 py-2 rounded-xl bg-[#F6F5F2] border text-xs flex-1" />
        <input id="sp-${s.id}" type="number" value="${s.price}" class="px-3 py-2 rounded-xl bg-[#F6F5F2] border text-xs w-24" />
      </div>
      <button onclick="saveSvc('${s.id}')" class="px-3 py-2 rounded-xl bg-[#181A1D] text-white text-xs font-semibold">Salvar</button>
    </div>
  `).join('');
}

async function saveSvc(id) {
  await api(`/api/admin/services/${id}`, { method: 'PATCH', body: JSON.stringify({ name: document.getElementById(`sn-${id}`).value, price: Number(document.getElementById(`sp-${id}`).value) }) });
  state.services = await api('/api/services');
  toast('Serviço salvo!');
}

function renderAdminBlocks() {
  const inp = document.getElementById('admin-block-date');
  inp.value = state.adminBlockDate;
  const blocked = (state.adminData.blocks || []).filter((b) => b.date === state.adminBlockDate).map((b) => b.time);
  document.getElementById('admin-block-grid').innerHTML = TIME_SLOTS.map((t) => {
    const isB = blocked.includes(t);
    return `<button onclick="toggleBlock('${t}')" class="py-2.5 rounded-xl text-xs font-semibold border ${isB ? 'bg-red-100 text-red-700' : 'bg-[#F6F5F2]'}">${t}</button>`;
  }).join('');
}

async function toggleBlock(time) {
  await api('/api/admin/blocks/toggle', { method: 'POST', body: JSON.stringify({ date: state.adminBlockDate, time }) });
  loadAdmin();
}

document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('wizard-date').addEventListener('change', (e) => { state.selectedDate = e.target.value; state.selectedTime = null; renderStep2(); });
  document.getElementById('admin-block-date').addEventListener('change', (e) => { state.adminBlockDate = e.target.value; renderAdminBlocks(); });
  document.querySelectorAll('.cat-btn').forEach((b) => b.addEventListener('click', () => { state.category = b.dataset.cat; renderStep1(); }));
  document.querySelectorAll('.admin-nav-btn').forEach((b) => b.addEventListener('click', () => {
    const tab = b.dataset.adminTab;
    ['agenda', 'lembretes', 'clientes', 'servicos', 'bloqueios'].forEach((t) => document.getElementById(`admin-tab-${t}`).classList.toggle('hidden', t !== tab));
  }));
  ['admin-search', 'admin-filter-date', 'admin-filter-status'].forEach((id) => document.getElementById(id)?.addEventListener('input', renderAdminAgenda));
  document.getElementById('reminder-show-all')?.addEventListener('change', renderAdminReminders);

  ['w-reg-phone', 'google-phone'].forEach((id) => {
    document.getElementById(id)?.addEventListener('input', (e) => {
      e.target.value = maskPhone(e.target.value);
    });
  });

  document.getElementById('w-form-login').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      state.session = await api('/api/auth/login', { method: 'POST', body: JSON.stringify({ identifier: document.getElementById('w-login-id').value, password: document.getElementById('w-login-pass').value }) });
      renderHeader(); state.step = 4; renderWizard();
    } catch (err) { toast(err.message, 'err'); }
  });

  document.getElementById('w-form-register').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      state.session = await api('/api/auth/register', { method: 'POST', body: JSON.stringify({ name: document.getElementById('w-reg-name').value, phone: document.getElementById('w-reg-phone').value, email: document.getElementById('w-reg-email').value, password: document.getElementById('w-reg-pass').value }) });
      renderHeader(); state.step = 4; renderWizard();
    } catch (err) { toast(err.message, 'err'); }
  });

  document.getElementById('google-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      state.session = await api('/api/auth/google-sim', { method: 'POST', body: JSON.stringify({ phone: document.getElementById('google-phone').value }) });
      closeGoogleModal(); renderHeader(); state.step = 4; renderWizard();
    } catch (err) { toast(err.message, 'err'); }
  });

  document.getElementById('admin-login-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      state.session = await api('/api/auth/admin-login', { method: 'POST', body: JSON.stringify({ email: document.getElementById('admin-email').value, password: document.getElementById('admin-pass').value }) });
      closeAdminLoginModal(); renderApp();
    } catch (err) { toast(err.message, 'err'); }
  });

  bootstrap();
});
