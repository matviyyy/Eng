document.addEventListener('DOMContentLoaded', async () => {
  const dot = document.getElementById('st-dot');
  const stText = document.getElementById('st-text');
  const offlineWarn = document.getElementById('offline-warn');
  const urlInp = document.getElementById('api-base');
  const profileCard = document.getElementById('profile-card');
  const profileSel = document.getElementById('sel-profile');
  const webEnabledChk = document.getElementById('chk-web-enabled');
  const triggerSel = document.getElementById('sel-trigger');
  const domainBtn = document.getElementById('btn-toggle-domain');
  const ytCard = document.getElementById('yt-card');
  const ytBtn = document.getElementById('btn-send-yt');
  const ytStatus = document.getElementById('yt-status');

  let currentHost = '';
  let isYouTubeVideoTab = false;
  let blacklist = [];

  const saved = await chrome.storage.local.get([
    'lq_api_base',
    'lq_profile_id',
    'lq_web_enabled',
    'lq_web_trigger',
    'lq_web_blacklist',
  ]);
  if (saved.lq_api_base) urlInp.value = saved.lq_api_base;
  webEnabledChk.checked = saved.lq_web_enabled !== false;
  triggerSel.value = saved.lq_web_trigger || 'selection_btn';
  blacklist = Array.isArray(saved.lq_web_blacklist) ? saved.lq_web_blacklist : [];

  // Detect active tab domain for 1-click site toggle & YouTube subtitle bridge
  const [activeTab] = await chrome.tabs.query({ active: true, currentWindow: true });
  try {
    const u = new URL(activeTab?.url || '');
    if (u.protocol === 'http:' || u.protocol === 'https:') {
      currentHost = (u.hostname || '').toLowerCase();
      if (
        /(?:^|\.)youtube\.com$/i.test(currentHost) &&
        (u.searchParams.get('v') || /^\/(?:shorts|live)\/[A-Za-z0-9_-]{11}/.test(u.pathname))
      ) {
        isYouTubeVideoTab = true;
      }
    }
  } catch {}

  if (isYouTubeVideoTab && ytCard) {
    ytCard.style.display = 'block';
    ytBtn.addEventListener('click', () => {
      if (!activeTab?.id) return;
      ytBtn.disabled = true;
      ytBtn.textContent = '⏳ Читаємо субтитри з YouTube...';
      ytStatus.style.color = '#cbd5e1';
      ytStatus.textContent = 'Автоматично відкриваємо скрипт на сторінці YouTube та передаємо в LexiQuest...';

      chrome.runtime.sendMessage(
        { type: 'LQ_SEND_YT_FROM_TAB', tabId: activeTab.id },
        (res) => {
          if (chrome.runtime.lastError || !res?.ok) {
            ytBtn.disabled = false;
            ytBtn.textContent = '🎬 Відкрити в LexiQuest із субтитрами';
            ytStatus.style.color = '#fda4af';
            ytStatus.textContent =
              res?.error ||
              chrome.runtime.lastError?.message ||
              'Не вдалося витягнути субтитри.';
            return;
          }
          ytStatus.style.color = '#6ee7b7';
          ytStatus.textContent = `✅ Передано ${res.imported_count || 0} реплік! Відкриваємо LexiQuest...`;
          setTimeout(() => window.close(), 400);
        }
      );
    });
  }

  function renderDomainBtn() {
    if (!currentHost || currentHost === '127.0.0.1' || currentHost === 'localhost') {
      domainBtn.style.display = 'none';
      return;
    }
    domainBtn.style.display = 'block';
    const isBlocked = blacklist.includes(currentHost);
    if (isBlocked) {
      domainBtn.className = 'btn btn-ok';
      domainBtn.textContent = `✅ Увімкнути на ${currentHost}`;
    } else {
      domainBtn.className = 'btn btn-danger';
      domainBtn.textContent = `🚫 Вимкнути на ${currentHost}`;
    }
  }
  renderDomainBtn();

  domainBtn.addEventListener('click', async () => {
    if (!currentHost) return;
    if (blacklist.includes(currentHost)) {
      blacklist = blacklist.filter((h) => h !== currentHost);
    } else {
      blacklist = [...blacklist, currentHost];
    }
    await chrome.storage.local.set({ lq_web_blacklist: blacklist });
    renderDomainBtn();
  });

  webEnabledChk.addEventListener('change', async () => {
    await chrome.storage.local.set({ lq_web_enabled: webEnabledChk.checked });
  });

  triggerSel.addEventListener('change', async () => {
    await chrome.storage.local.set({ lq_web_trigger: triggerSel.value });
  });

  profileSel.addEventListener('change', async () => {
    await chrome.storage.local.set({ lq_profile_id: profileSel.value });
  });

  async function loadProfiles() {
    chrome.runtime.sendMessage({ type: 'LQ_API', path: '/api/profiles', method: 'GET' }, (resp) => {
      if (!resp?.ok || !Array.isArray(resp.data?.profiles)) return;
      const list = resp.data.profiles;
      const activeId = saved.lq_profile_id || String(resp.data.active_profile_id || list[0]?.id || '');
      profileSel.innerHTML = list
        .map((p) => `<option value="${p.id}" ${String(p.id) === String(activeId) ? 'selected' : ''}>${p.avatar || '🦁'} ${p.name}</option>`)
        .join('');
      profileCard.style.display = 'block';
    });
  }

  async function checkHealth() {
    stText.textContent = 'Перевірка...';
    chrome.runtime.sendMessage({ type: 'LQ_API', path: '/api/health', method: 'GET' }, (resp) => {
      if (resp?.ok && resp.data?.ok) {
        dot.className = 'dot ok';
        stText.textContent = `Підключено v${resp.data.version || ''}`;
        offlineWarn.style.display = 'none';
        loadProfiles();
      } else {
        dot.className = 'dot err';
        stText.textContent = 'Офлайн';
        offlineWarn.style.display = 'block';
      }
    });
  }

  document.getElementById('btn-save-url').addEventListener('click', async () => {
    const val = (urlInp.value || 'http://127.0.0.1:8795').trim().replace(/\/+$/, '');
    await chrome.storage.local.set({ lq_api_base: val });
    checkHealth();
  });

  document.getElementById('btn-open-panel').addEventListener('click', async () => {
    if (activeTab?.id) {
      chrome.runtime.sendMessage({ type: 'LQ_OPEN_PANEL_IN_TAB', tabId: activeTab.id });
      window.close();
    }
  });

  document.getElementById('btn-open-app').addEventListener('click', () => {
    const base = (urlInp.value || 'http://127.0.0.1:8795').trim().replace(/\/+$/, '');
    chrome.tabs.create({ url: base });
  });

  checkHealth();
});
