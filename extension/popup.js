document.addEventListener('DOMContentLoaded', async () => {
  const dot = document.getElementById('st-dot');
  const stText = document.getElementById('st-text');
  const statusBox = document.getElementById('status-box');
  const urlInp = document.getElementById('api-base');

  const saved = await chrome.storage.local.get(['lq_api_base']);
  if (saved.lq_api_base) urlInp.value = saved.lq_api_base;

  async function checkHealth() {
    stText.textContent = 'Перевірка...';
    chrome.runtime.sendMessage({ type: 'LQ_API', path: '/api/health', method: 'GET' }, (resp) => {
      if (resp?.ok && resp.data?.ok) {
        dot.className = 'dot ok';
        stText.textContent = `Підключено v${resp.data.version || ''}`;
      } else {
        dot.className = 'dot err';
        stText.textContent = 'Офлайн';
        statusBox.innerHTML = '⚠️ <strong>LexiQuest зараз не запущено.</strong> Запусти <code>LexiQuest.vbs</code> (або <code>LexiQuest.bat</code>), щоб працювали переклад, пошук субтитрів і збереження в словник!';
      }
    });
  }

  document.getElementById('btn-save-url').addEventListener('click', async () => {
    const val = (urlInp.value || 'http://127.0.0.1:8795').trim().replace(/\/+$/, '');
    await chrome.storage.local.set({ lq_api_base: val });
    checkHealth();
  });

  document.getElementById('btn-open-panel').addEventListener('click', async () => {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tab?.id) {
      chrome.runtime.sendMessage({ type: 'LQ_OPEN_PANEL_IN_TAB', tabId: tab.id });
      window.close();
    }
  });

  document.getElementById('btn-open-app').addEventListener('click', () => {
    const base = (urlInp.value || 'http://127.0.0.1:8795').trim().replace(/\/+$/, '');
    chrome.tabs.create({ url: base });
  });

  checkHealth();
});
