/**
 * Profiles Manager (Duo Mode), Auto-Updater Studio, Voice/Goal/LAN & Backup Settings.
 */

import { api } from '../api.js';
import { configureAudio, sfx, speakEnglish } from '../audio.js';
import { esc } from '../utils.js';

const AVATAR_OPTIONS = ['🦁', '🦋', '🦊', '🐼', '🐱', '🦄', '🦉', '🐯', '🌟', '🚀', '🌸', '👑'];
const COLOR_OPTIONS = ['#5b4ee6', '#ec4899', '#10b981', '#0ea5e9', '#f59e0b', '#e11d48', '#6366f1', '#14b8a6'];

export async function renderSettingsView(container, app) {
  await app.refreshBootstrap(true);
  const profiles = app.state.profiles || [];
  const p = app.state.profile || {};
  const upd = app.state.updateConfig || (await api.getUpdateConfig());
  const net = app.state.network || {};

  let checkResult = app.state.lastUpdateCheck || null;

  function render() {
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h1 class="page-title">⚙️ Профілі, Оновлення та Налаштування</h1>
          <p class="page-subtitle">Керуй профілями для двох гравців, автоматичним оновленням програми, голосом та резервними копіями</p>
        </div>
      </div>

      <!-- 1. Multi-Profile Duo Management -->
      <div class="card" style="margin-bottom:20px;">
        <div class="card-title">
          <span>💑 Профілі гравців (Ти і твоя дівчина)</span>
          <button class="btn btn-primary btn-sm" id="st-add-profile">➕ Новий профіль</button>
        </div>
        <p style="font-size:13px; color:var(--text-secondary); margin-bottom:14px;">
          Кожен профіль має власний прогрес вивчення, інтервальне повторення, серію днів, статистику, колір теми та налаштування. Спільні слова автоматично доступні обом!
        </p>

        <div class="grid-2">
          ${profiles.map((pr) => {
            const isActive = pr.id === p.id;
            return `
              <div class="duo-row ${isActive ? 'current' : ''}" style="padding:14px;">
                <div class="duo-avatar" style="background:${esc(pr.accent_color)}; width:48px; height:48px; font-size:24px;">${esc(pr.avatar)}</div>
                <div class="duo-info">
                  <div class="duo-name-line">
                    <span>${esc(pr.name)}</span>
                    ${isActive ? `<span class="chip chip-accent" style="font-size:10.5px; padding:2px 7px;">Активний</span>` : ''}
                  </div>
                  <div style="font-size:12px; color:var(--text-secondary); margin-top:2px;">
                    Рівень ${pr.level_info?.level || 1} · ✨ ${pr.xp} XP · 🔥 ${pr.streak_days} дн. · Ціль: ${pr.daily_goal}/день
                  </div>
                  <div style="display:flex; gap:6px; margin-top:8px; flex-wrap:nowrap; align-items:center;">
                    ${!isActive ? `<button class="btn btn-primary btn-sm" data-activate-prof="${pr.id}">Увійти</button>` : ''}
                    <button class="btn btn-secondary btn-sm" data-edit-prof="${pr.id}">✏️ Редагувати</button>
                    ${profiles.length > 1 ? `<button class="btn btn-ghost btn-sm" data-del-prof="${pr.id}" title="Видалити профіль">🗑️</button>` : ''}
                  </div>
                </div>
              </div>
            `;
          }).join('')}
        </div>
      </div>

      <!-- 2. Automatic Update Studio -->
      <div class="card" style="margin-bottom:20px;">
        <div class="card-title">
          <span>🔄 Система автоматичного оновлення</span>
          <span class="chip chip-emerald">Поточна версія: v${esc(upd.current_version)}</span>
        </div>

        <form id="upd-config-form">
          <div class="grid-2" style="margin-bottom:14px;">
            <div>
              <label class="label">Джерело оновлень</label>
              <select class="select" id="upd-source-type">
                <option value="github" ${upd.source_type === 'github' ? 'selected' : ''}>🐙 GitHub Репозиторій / Releases (owner/repo)</option>
                <option value="folder" ${upd.source_type === 'folder' ? 'selected' : ''}>📁 Спільна папка (OneDrive / Google Drive / Локальна мережа)</option>
                <option value="url" ${upd.source_type === 'url' ? 'selected' : ''}>🌐 Пряме посилання на version.json (HTTPS)</option>
                <option value="git" ${upd.source_type === 'git' ? 'selected' : ''}>🔀 Git репозиторій (автоматичний git pull)</option>
              </select>
            </div>
            <div>
              <label class="label" id="upd-val-label">Адреса джерела оновлень</label>
              <input class="input" id="upd-source-val" value="${esc(upd.source_value || '')}"
                placeholder="${upd.source_type === 'github' ? 'username/lexiquest' : upd.source_type === 'folder' ? 'C:\\Users\\...\\OneDrive\\LexiQuestUpdates' : 'https://example.com/version.json'}" />
            </div>
          </div>

          <div style="display:flex; gap:18px; flex-wrap:wrap; margin-bottom:16px;">
            <label style="display:flex; align-items:center; gap:8px; cursor:pointer; font-size:13.5px;">
              <input type="checkbox" id="upd-auto-check" ${upd.auto_update_enabled ? 'checked' : ''} style="width:17px; height:17px; accent-color:var(--accent);" />
              <span>Перевіряти оновлення автоматично при запуску</span>
            </label>
            <label style="display:flex; align-items:center; gap:8px; cursor:pointer; font-size:13.5px;">
              <input type="checkbox" id="upd-auto-install" ${upd.auto_install_updates ? 'checked' : ''} style="width:17px; height:17px; accent-color:var(--emerald);" />
              <span>⚡ Автоматично встановлювати нові версії без зайвих питань</span>
            </label>
          </div>

          <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
            <button type="submit" class="btn btn-secondary">💾 Зберегти джерело</button>
            <button type="button" class="btn btn-primary" id="btn-check-updates">🔍 Перевірити оновлення зараз</button>
            <button type="button" class="btn btn-ghost" id="btn-build-release">📦 Зібрати пакет оновлення (.zip)</button>
            <button type="button" class="btn btn-ghost" id="btn-publish-help">📖 Як опублікувати</button>
          </div>
        </form>

        <div id="upd-status-box" style="margin-top:14px;">
          ${checkResult ? renderCheckBox(checkResult) : ''}
        </div>

        ${upd.changelog?.length ? `
          <div style="margin-top:16px; padding-top:14px; border-top:1px solid var(--border);">
            <div class="label">Що нового у поточній версії v${esc(upd.current_version)} (${esc(upd.build_date)}):</div>
            <ul style="padding-left:18px; font-size:13px; color:var(--text-secondary); line-height:1.65;">
              ${upd.changelog.map((c) => `<li>${esc(c)}</li>`).join('')}
            </ul>
          </div>
        ` : ''}
      </div>

      <!-- 3. Personal Study, Voice, Theme & LAN Settings -->
      <div class="grid-2">
        <div class="card">
          <div class="card-title"><span>🧠 FSRS Навчання, Голос і Вигляд (${esc(p.name)})</span></div>
          <form id="personal-settings-form" style="display:flex; flex-direction:column; gap:14px;">
            <div>
              <label class="label">Денна ціль відповідей: <strong id="goal-val-lbl">${p.daily_goal}</strong></label>
              <input type="range" id="ps-goal" min="5" max="100" step="5" value="${p.daily_goal}" style="width:100%; accent-color:var(--accent);" />
            </div>

            <div>
              <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:4px;">
                <label class="label" style="margin-bottom:0;">Нових слів на день: <strong id="new-limit-lbl" style="color:var(--emerald); font-size:14.5px;">${p.daily_new_limit || 10}</strong></label>
                <span id="pace-badge-slot"></span>
              </div>
              <input type="range" id="ps-new-limit" min="3" max="30" step="1" value="${p.daily_new_limit || 10}" style="width:100%; accent-color:var(--emerald);" />
              <div id="month-forecast-box" class="example-mini" style="margin-top:8px; padding:10px 12px;"></div>
            </div>

            <div class="grid-2">
              <div>
                <label class="label">Цільова пам'ять (FSRS)</label>
                <select class="select" id="ps-retention">
                  <option value="0.85" ${Number(p.target_retention || 0.90) <= 0.86 ? 'selected' : ''}>85% — Спокійний темп (рідше повтори)</option>
                  <option value="0.9" ${Number(p.target_retention || 0.90) > 0.86 && Number(p.target_retention || 0.90) < 0.92 ? 'selected' : ''}>90% — Золотий стандарт (Рекомендовано)</option>
                  <option value="0.94" ${Number(p.target_retention || 0.90) >= 0.92 ? 'selected' : ''}>94% — Посилена пам'ять (режим іспиту)</option>
                </select>
              </div>
              <div>
                <label class="label">Вечірній крок для нових слів</label>
                <select class="select" id="ps-sameday">
                  <option value="2" ${Number(p.same_day_hours || 4) <= 2.5 ? 'selected' : ''}>Через 2 години</option>
                  <option value="4" ${Number(p.same_day_hours || 4) > 2.5 && Number(p.same_day_hours || 4) < 5.5 ? 'selected' : ''}>Через 4 години (Рекомендовано)</option>
                  <option value="6" ${Number(p.same_day_hours || 4) >= 5.5 ? 'selected' : ''}>Через 6 годин</option>
                </select>
              </div>
            </div>

            <div class="grid-2">
              <div>
                <label class="label">Акцент озвучення</label>
                <select class="select" id="ps-accent">
                  <option value="en-US" ${p.voice_accent === 'en-US' ? 'selected' : ''}>🇺🇸 American English (US)</option>
                  <option value="en-GB" ${p.voice_accent === 'en-GB' ? 'selected' : ''}>🇬🇧 British English (UK)</option>
                </select>
              </div>
              <div>
                <label class="label">Швидкість вимови: <strong id="rate-val-lbl">${Number(p.speech_rate || 1).toFixed(2)}x</strong></label>
                <input type="range" id="ps-rate" min="0.7" max="1.3" step="0.05" value="${p.speech_rate || 1.0}" style="width:100%; accent-color:var(--accent);" />
              </div>
            </div>

            <div style="display:flex; gap:16px; flex-wrap:wrap;">
              <label style="display:flex; align-items:center; gap:8px; cursor:pointer; font-size:13.5px;">
                <input type="checkbox" id="ps-sound" ${p.sound_enabled ? 'checked' : ''} style="width:17px; height:17px;" />
                <span>🔊 Ігрові звукові ефекти</span>
              </label>
              <select class="select" id="ps-theme" style="width:auto;">
                <option value="dark" ${p.theme === 'dark' ? 'selected' : ''}>🌙 Темна тема</option>
                <option value="light" ${p.theme === 'light' ? 'selected' : ''}>☀️ Світла тема</option>
              </select>
            </div>

            <div style="display:flex; gap:10px;">
              <button type="submit" class="btn btn-primary">💾 Зберегти налаштування</button>
              <button type="button" class="btn btn-ghost" id="btn-test-voice">🔊 Перевірити голос</button>
            </div>
          </form>
        </div>

        <div class="card">
          <div class="card-title"><span>📡 Wi-Fi Доступ вдвох та Резервні копії</span></div>
          <p style="font-size:13px; color:var(--text-secondary); line-height:1.5; margin-bottom:14px;">
            Увімкни доступ у локальній Wi-Fi мережі, щоб твоя дівчина могла відкрити LexiQuest зі свого ноутбука чи телефону за адресою нижче — ваші профілі працюватимуть паралельно на одній базі!
          </p>

          <label style="display:flex; align-items:center; gap:9px; cursor:pointer; font-size:14px; margin-bottom:12px;">
            <input type="checkbox" id="lan-toggle" ${net.lan_enabled ? 'checked' : ''} style="width:18px; height:18px; accent-color:var(--emerald);" />
            <span>📡 Дозволити підключення з інших пристроїв у домашньому Wi-Fi</span>
          </label>

          <div class="example-mini" style="margin-bottom:16px;">
            <div style="font-size:12px; color:var(--text-muted);">Адреса для 2-го пристрою (потрібен перезапуск після зміни перемикача):</div>
            <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-top:4px;">
              <code style="font-size:14px; font-weight:700; color:var(--sky);">${esc(net.lan_url || 'http://127.0.0.1:8765')}</code>
              <button class="btn btn-ghost btn-sm" id="btn-copy-lan">📋 Копіювати</button>
            </div>
          </div>

          <div style="display:flex; gap:10px; flex-wrap:wrap; padding-top:10px; border-top:1px solid var(--border);">
            <button class="btn btn-secondary" id="btn-db-backup">🛡️ Створити резервну копію бази</button>
            <button class="btn btn-ghost" id="btn-restart-app">🔄 Перезапустити сервер</button>
          </div>
        </div>
      </div>

      <!-- 4. Native Video Pronunciation API (Optional VocaFlare Key) -->
      <div class="card" style="margin-top:20px;">
        <div class="card-title">
          <span>🎬 Відео-вимова від носіїв (YouGlish + VocaFlare Clips)</span>
          <span class="chip ${app.state.videoConfig?.vocaflare_configured ? 'chip-emerald' : 'chip-accent'}">
            ${app.state.videoConfig?.vocaflare_configured ? '✓ VocaFlare підключено' : 'YouGlish працює без ключа'}
          </span>
        </div>
        <p style="font-size:13px; color:var(--text-secondary); margin-bottom:12px;">
          Вбудований плеєр <strong>YouGlish</strong> (акценти US / UK / AUS) працює одразу <strong>без API-ключа</strong>.
          За бажанням ти можеш додатково вставити безкоштовний ключ <a href="https://clips.vocaflare.com/" target="_blank" rel="noopener" style="color:var(--accent); font-weight:600;">VocaFlare Clips API</a> — знайдені YouTube-кліпи назавжди кешуватимуться у локальній базі, щоб не витрачати денний ліміт!
        </p>
        <form id="vf-key-form" style="display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
          <input class="input" id="vf-api-key" type="password" style="flex:1; min-width:240px;"
            placeholder="${app.state.videoConfig?.vocaflare_configured ? '•••••••••••••••• (введи новий ключ або залиш порожнім, щоб очистити)' : 'Встав безкоштовний VocaFlare API key (необов\'язково)...'}" />
          <button class="btn btn-primary btn-sm" type="submit">💾 Зберегти ключ</button>
        </form>
      </div>

      <!-- 5. Optional Free AI Grammar Tutor (Gemini / Groq) -->
      <div class="card" style="margin-top:20px;">
        <div class="card-title">
          <span>🤖 AI-репетитор для Граматики (опціонально — Gemini або Groq)</span>
          <span class="chip ${app.state.aiConfig?.configured ? 'chip-emerald' : 'chip-accent'}">
            ${app.state.aiConfig?.configured ? `✓ Підключено (${esc((app.state.aiConfig.provider || 'gemini').toUpperCase())})` : 'LanguageTool працює без ключа'}
          </span>
        </div>
        <p style="font-size:13px; color:var(--text-secondary); margin-bottom:12px;">
          Базова перевірка речень (<strong>LanguageTool</strong>) і генератор вправ працюють <strong>повністю без ключів</strong>.
          За бажанням ти можеш додати безкоштовний API-ключ <strong>Google Gemini</strong> або <strong>Groq</strong> — це відкриє AI-генерацію вправ на базі твоїх власних слів та природний парафраз від носія. Ключ зберігається лише локально у твоїй базі <code>data/lexiquest.db</code> і ніколи не потрапляє в оновлення чи GitHub!
        </p>
        <form id="ai-key-form" style="display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
          <select class="select" id="ai-provider" style="width:170px;">
            <option value="gemini" ${(app.state.aiConfig?.provider || 'gemini') === 'gemini' ? 'selected' : ''}>Google Gemini (Free)</option>
            <option value="groq" ${app.state.aiConfig?.provider === 'groq' ? 'selected' : ''}>Groq Llama (Free)</option>
          </select>
          <input class="input" id="ai-api-key" type="password" style="flex:1; min-width:220px;"
            placeholder="${app.state.aiConfig?.configured ? '•••••••••••••••• (введи новий або залиш порожнім, щоб очистити)' : 'Встав API-ключ Gemini або Groq (необов\'язково)...'}" />
          <button class="btn btn-primary btn-sm" type="submit">💾 Зберегти</button>
        </form>
      </div>
    `;

    bindEvents();
  }

  function renderCheckBox(res) {
    if (res.update_available) {
      return `
        <div class="feedback-banner ok" style="margin-top:0;">
          <div>
            <strong>🎉 ${esc(res.message)}</strong>
            ${res.changelog?.length ? `<div style="font-size:12.5px; color:var(--text-secondary); margin-top:4px;">• ${res.changelog.map(esc).join('<br>• ')}</div>` : ''}
          </div>
          <button class="btn btn-emerald" id="btn-apply-upd-now">⬇️ Встановити v${esc(res.latest_version)} та перезапустити</button>
        </div>
      `;
    }
    return `
      <div class="example-mini" style="border-left-color:${res.status === 'error' ? 'var(--rose)' : 'var(--emerald)'};">
        <strong>${res.status === 'error' ? '⚠️' : '✅'} ${esc(res.message || '')}</strong>
      </div>
    `;
  }

  function bindEvents() {
    container.querySelector('#st-add-profile')?.addEventListener('click', () => openProfileEditorModal(null, app, () => renderSettingsView(container, app)));
    container.querySelectorAll('[data-activate-prof]').forEach((b) => {
      b.addEventListener('click', () => app.switchProfile(Number(b.dataset.activateProf)));
    });
    container.querySelectorAll('[data-edit-prof]').forEach((b) => {
      const target = profiles.find((x) => x.id === Number(b.dataset.editProf));
      b.addEventListener('click', () => openProfileEditorModal(target, app, () => renderSettingsView(container, app)));
    });
    container.querySelectorAll('[data-del-prof]').forEach((b) => {
      b.addEventListener('click', async () => {
        const target = profiles.find((x) => x.id === Number(b.dataset.delProf));
        if (!confirm(`Видалити профіль «${target?.name}» та його особистий прогрес?`)) return;
        await api.deleteProfile(target.id);
        app.toast('Профіль видалено', 'info');
        await app.refreshBootstrap();
        renderSettingsView(container, app);
      });
    });

    // Update form
    container.querySelector('#upd-config-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const saved = await api.saveUpdateConfig({
        source_type: container.querySelector('#upd-source-type').value,
        source_value: container.querySelector('#upd-source-val').value.trim(),
        auto_update_enabled: container.querySelector('#upd-auto-check').checked,
        auto_install_updates: container.querySelector('#upd-auto-install').checked,
      });
      app.state.updateConfig = saved;
      app.toast('Налаштування оновлень збережено!', 'ok');
    });

    container.querySelector('#btn-check-updates')?.addEventListener('click', async () => {
      const btn = container.querySelector('#btn-check-updates');
      btn.disabled = true;
      btn.textContent = '⏳ Перевіряємо...';
      try {
        const res = await api.checkUpdates({
          source_type: container.querySelector('#upd-source-type').value,
          source_value: container.querySelector('#upd-source-val').value.trim(),
        });
        checkResult = res;
        app.state.lastUpdateCheck = res;
        container.querySelector('#upd-status-box').innerHTML = renderCheckBox(res);
        bindApplyBtn();
        if (res.update_available) app.showUpdateBanner(res);
      } catch (err) {
        app.toast(err.message, 'err');
      } finally {
        btn.disabled = false;
        btn.textContent = '🔍 Перевірити оновлення зараз';
      }
    });

    bindApplyBtn();

    container.querySelector('#btn-publish-help')?.addEventListener('click', () => {
      app.openModal(`
        <div class="modal-header">
          <h2>📖 Як публікувати оновлення для іншого ПК</h2>
          <button class="icon-btn" id="ph-close" style="width:34px;">✕</button>
        </div>
        <div style="display:flex; flex-direction:column; gap:12px; font-size:13.5px; line-height:1.55; color:var(--text-secondary);">
          <div class="example-mini">
            <strong style="color:var(--text);">1. Найпростіше — спільна папка Google Drive / OneDrive</strong><br>
            Створи спільну папку на обох ПК. У дівчини обери джерело <em>«Спільна папка»</em> і вкажи шлях до неї. Коли ти тиснеcь <em>«📦 Зібрати пакет оновлення»</em> у ту саму папку з новою версією (напр. <code>1.0.1</code>) — її програма сама підтягне оновлення при запуску!
          </div>
          <div class="example-mini">
            <strong style="color:var(--text);">2. Через інтернет — GitHub (Public репозиторій)</strong><br>
            Запуш папку <code>e:\\Eng</code> на GitHub (файл <code>.gitignore</code> автоматично сховає вашу базу <code>data/</code>). У дівчини обери джерело <em>«GitHub»</em> і впиши <code>твій_нік/репозиторій</code>. Нові версії публікуй через <em>GitHub Releases</em> (прикріплюючи зібраний <code>.zip</code>) або просто підіймаючи версію у <code>version.json</code> + <code>git push</code>!
          </div>
          <div class="example-mini">
            <strong style="color:var(--text);">3. Свій сайт / GitHub Pages (прямий URL)</strong><br>
            Завантаж <code>LexiQuest-vX.Y.Z.zip</code> та <code>version.json</code> (із полем <code>download_url</code>) на хостинг і вкажи URL до <code>version.json</code>.
          </div>
          <div class="example-mini">
            <strong style="color:var(--text);">4. Вдома в одному Wi-Fi — без копіювання!</strong><br>
            Увімкни <em>«📡 Wi-Fi Доступ вдвох»</em>, перезапусти сервер — і дівчина відкриває вказану <code>http://192.168...</code> адресу з ноутбука чи телефону й обирає <strong>Гравець 2</strong>!
          </div>
          <p style="font-size:12.5px; color:var(--text-muted);">Повна покрокова інструкція з командами знаходиться у файлі <code>PUBLISH_GUIDE.md</code> у папці проєкту.</p>
        </div>
        <div style="display:flex; justify-content:flex-end; margin-top:14px;">
          <button class="btn btn-primary" id="ph-ok">Зрозуміло!</button>
        </div>
      `, (m) => {
        m.querySelector('#ph-close')?.addEventListener('click', () => app.closeModal());
        m.querySelector('#ph-ok')?.addEventListener('click', () => app.closeModal());
      });
    });

    container.querySelector('#btn-build-release')?.addEventListener('click', () => {
      app.openModal(`
        <div class="modal-header">
          <h2>📦 Створити пакет оновлення (.zip)</h2>
          <button class="icon-btn" id="mr-close" style="width:34px;">✕</button>
        </div>
        <p style="font-size:13px; color:var(--text-secondary); margin-bottom:14px;">
          Збере чистий архів програми (без особистих баз даних!) + файл <code>version.json</code> із SHA-256 хешем. Завантаж їх у GitHub Release або спільну папку OneDrive/Google Drive — і програма на комп'ютері твоєї дівчини оновиться автоматично!
        </p>
        <form id="mr-form" style="display:flex; flex-direction:column; gap:12px;">
          <div>
            <label class="label">Новий номер версії (поточна: ${esc(upd.current_version)})</label>
            <input class="input" id="mr-ver" value="${esc(bumpPatch(upd.current_version))}" required />
          </div>
          <div>
            <label class="label">Що змінилось (для журналу змін)</label>
            <input class="input" id="mr-note" placeholder="Наприклад: Додано нові теми та покращення ігор" />
          </div>
          <div>
            <label class="label">Папка збереження (залиш порожнім для e:\\Eng\\releases)</label>
            <input class="input" id="mr-dir" placeholder="За замовчуванням: releases/" />
          </div>
          <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:6px;">
            <button type="button" class="btn btn-ghost" id="mr-cancel">Скасувати</button>
            <button type="submit" class="btn btn-primary">📦 Зібрати реліз</button>
          </div>
        </form>
      `, (m) => {
        m.querySelector('#mr-close')?.addEventListener('click', () => app.closeModal());
        m.querySelector('#mr-cancel')?.addEventListener('click', () => app.closeModal());
        m.querySelector('#mr-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const res = await api.buildRelease({
            new_version: m.querySelector('#mr-ver').value.trim(),
            changelog_note: m.querySelector('#mr-note').value.trim(),
            output_dir: m.querySelector('#mr-dir').value.trim(),
          });
          app.closeModal();
          app.toast(`Пакет v${res.version} створено (${res.size_kb} КБ): ${res.zip_path}`, 'ok');
          await app.refreshBootstrap(true);
          renderSettingsView(container, app);
        });
      });
    });

    // Personal Settings & Live 1-Month FSRS Forecast
    const goalInp = container.querySelector('#ps-goal');
    const newLimInp = container.querySelector('#ps-new-limit');
    const retSel = container.querySelector('#ps-retention');
    const rateInp = container.querySelector('#ps-rate');

    function updateMonthForecast() {
      const n = Number(newLimInp?.value || 10);
      const ret = Number(retSel?.value || 0.90);
      const words30 = n * 30;
      // FSRS 30-day steady-state review multiplier depends on desired retention
      const mult30 = ret >= 0.93 ? 7.8 : (ret <= 0.86 ? 4.4 : 6.0);
      const revMin = Math.round(n * (mult30 - 0.5));
      const revMax = Math.round(n * (mult30 + 0.6));
      // Active LexiQuest rounds (~10s per review + ~25s per new word intro/context)
      const minsMin = Math.max(4, Math.round(n * 0.4 + revMin * 0.14));
      const minsMax = Math.max(minsMin + 2, Math.round(n * 0.55 + revMax * 0.18));
      const masteredEst = Math.round(words30 * (ret >= 0.93 ? 0.62 : (ret <= 0.86 ? 0.48 : 0.56)));

      let badgeCls = 'chip-emerald';
      let badgeTxt = '🟢 Комфортний темп';
      let borderCol = 'var(--emerald)';
      let tip = 'Ідеальний баланс — легко тримати серію без втоми.';
      if (n >= 11 && n <= 16) {
        badgeCls = 'chip-sky';
        badgeTxt = '🔥 Золота середина';
        borderCol = 'var(--sky)';
        tip = 'Оптимальний активний темп для швидкого росту словникового запасу.';
      } else if (n >= 17 && n <= 22) {
        badgeCls = 'chip-amber';
        badgeTxt = '⚡ Інтенсивний темп';
        borderCol = 'var(--amber)';
        tip = 'Висока швидкість, але важливо не пропускати дні повторень.';
      } else if (n >= 23) {
        badgeCls = 'chip-rose';
        badgeTxt = '⚠️ Агресивне навантаження';
        borderCol = 'var(--rose)';
        tip = 'Ризик перевантаження черги повторень! Рекомендуємо лише при інтенсиві.';
      }

      const badgeSlot = container.querySelector('#pace-badge-slot');
      if (badgeSlot) badgeSlot.innerHTML = `<span class="chip ${badgeCls}" style="font-size:11px; padding:2px 8px;">${badgeTxt}</span>`;

      const box = container.querySelector('#month-forecast-box');
      if (box) {
        box.style.borderLeftColor = borderCol;
        box.innerHTML = `
          <div style="font-size:12px; font-weight:700; color:var(--text); margin-bottom:5px;">
            📅 Прогноз на 1 місяць (30 днів щодня · FSRS ${Math.round(ret * 100)}%):
          </div>
          <div style="display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:8px; font-size:12px; margin-bottom:5px;">
            <div>📚 <strong>+${words30}</strong><div style="color:var(--text-muted); font-size:11px;">нових слів (~${masteredEst} у стійкій пам'яті)</div></div>
            <div>🔄 <strong>${revMin}–${revMax}</strong><div style="color:var(--text-muted); font-size:11px;">повторень/день на 30-й день</div></div>
            <div>⏱️ <strong>${minsMin}–${minsMax} хв</strong><div style="color:var(--text-muted); font-size:11px;">орієнтовно на день</div></div>
          </div>
          <div style="font-size:11.5px; color:var(--text-secondary);">${tip}</div>
        `;
      }
    }

    goalInp?.addEventListener('input', () => (container.querySelector('#goal-val-lbl').textContent = goalInp.value));
    newLimInp?.addEventListener('input', () => {
      container.querySelector('#new-limit-lbl').textContent = newLimInp.value;
      updateMonthForecast();
    });
    retSel?.addEventListener('change', updateMonthForecast);
    rateInp?.addEventListener('input', () => (container.querySelector('#rate-val-lbl').textContent = `${Number(rateInp.value).toFixed(2)}x`));
    updateMonthForecast();

    container.querySelector('#btn-test-voice')?.addEventListener('click', () => {
      configureAudio({
        accent: container.querySelector('#ps-accent').value,
        rate: Number(rateInp.value),
      });
      speakEnglish('Learning English every day feels effortless and fun!');
    });

    container.querySelector('#personal-settings-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const res = await api.updateProfile(p.id, {
        daily_goal: Number(goalInp.value),
        daily_new_limit: Number(newLimInp.value),
        target_retention: Number(container.querySelector('#ps-retention').value),
        same_day_hours: Number(container.querySelector('#ps-sameday').value),
        voice_accent: container.querySelector('#ps-accent').value,
        speech_rate: Number(rateInp.value),
        sound_enabled: container.querySelector('#ps-sound').checked,
        theme: container.querySelector('#ps-theme').value,
      });
      if (res.profile) app.updateProfileState(res.profile);
      app.toast('Особисті та FSRS налаштування збережено!', 'ok');
    });

    // LAN & Backup
    container.querySelector('#lan-toggle')?.addEventListener('change', async (e) => {
      await api.saveAppSettings({ lan_access_enabled: e.target.checked });
      app.toast(
        e.target.checked
          ? 'Wi-Fi доступ увімкнено! Натисни «Перезапустити сервер», щоб активувати.'
          : 'Wi-Fi доступ вимкнено (після перезапуску).',
        'info'
      );
    });

    container.querySelector('#btn-copy-lan')?.addEventListener('click', () => {
      navigator.clipboard?.writeText(net.lan_url || '').then(() => app.toast('Адресу скопійовано!', 'ok'));
    });

    container.querySelector('#btn-db-backup')?.addEventListener('click', async () => {
      const res = await api.createBackup();
      app.toast(`Резервну копію створено: ${res.backup_path}`, 'ok');
    });

    container.querySelector('#btn-restart-app')?.addEventListener('click', () => app.triggerRestart());

    container.querySelector('#vf-key-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const key = container.querySelector('#vf-api-key').value.trim();
      const res = await api.saveAppSettings({ vocaflare_api_key: key });
      app.state.videoConfig = res.video_config || { vocaflare_configured: Boolean(key) };
      sfx.correct(2);
      app.toast(key ? 'Ключ VocaFlare збережено! Кліпи будуть кешуватись локально.' : 'Ключ VocaFlare очищено (використовується YouGlish).', 'ok');
      render();
    });

    container.querySelector('#ai-key-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const provider = container.querySelector('#ai-provider').value;
      const key = container.querySelector('#ai-api-key').value.trim();
      const res = await api.saveAppSettings({ ai_provider: provider, ai_api_key: key });
      app.state.aiConfig = res.ai_config || { provider, configured: Boolean(key) };
      sfx.correct(2);
      app.toast(key ? `AI-репетитор (${provider.toUpperCase()}) активовано!` : 'AI-ключ очищено (працює безкоштовний LanguageTool).', 'ok');
      render();
    });
  }

  function bindApplyBtn() {
    container.querySelector('#btn-apply-upd-now')?.addEventListener('click', async () => {
      if (!checkResult) return;
      await app.performUpdateAndRestart(checkResult);
    });
  }

  render();
}

function bumpPatch(ver) {
  const parts = String(ver || '1.0.0').split('.').map((n) => parseInt(n, 10) || 0);
  while (parts.length < 3) parts.push(0);
  parts[2] += 1;
  return parts.join('.');
}

export function openProfileEditorModal(existing, app, onSaved) {
  let selAvatar = existing?.avatar || '🦊';
  let selColor = existing?.accent_color || '#7c5cff';

  app.openModal(`
    <div class="modal-header">
      <h2>${existing ? `✏️ Редагувати профіль` : '➕ Новий профіль гравця'}</h2>
      <button class="icon-btn" id="pe-close" style="width:34px;">✕</button>
    </div>
    <form id="pe-form" style="display:flex; flex-direction:column; gap:14px;">
      <div>
        <label class="label">Ім'я гравця</label>
        <input class="input" id="pe-name" value="${esc(existing?.name || '')}" placeholder="Наприклад: Олександр або Марія" required />
      </div>
      <div>
        <label class="label">Обери аватар</label>
        <div style="display:flex; gap:7px; flex-wrap:wrap;" id="pe-avatars">
          ${AVATAR_OPTIONS.map((a) => `
            <button type="button" class="icon-btn ${a === selAvatar ? 'chip-accent' : ''}" data-av="${a}" style="width:42px; height:42px; font-size:21px; ${a === selAvatar ? 'border-color:var(--accent);' : ''}">${a}</button>
          `).join('')}
        </div>
      </div>
      <div>
        <label class="label">Колір теми профілю</label>
        <div style="display:flex; gap:8px; flex-wrap:wrap;" id="pe-colors">
          ${COLOR_OPTIONS.map((c) => `
            <button type="button" data-col="${c}" style="width:32px; height:32px; border-radius:50%; background:${c}; border:3px solid ${c === selColor ? '#fff' : 'transparent'}; box-shadow:0 2px 8px rgba(0,0,0,0.3);"></button>
          `).join('')}
        </div>
      </div>
      <div>
        <label class="label">Денна ціль (відповідей/день)</label>
        <input type="number" class="input" id="pe-goal" min="5" max="200" value="${existing?.daily_goal || 15}" />
      </div>
      <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:6px;">
        <button type="button" class="btn btn-ghost" id="pe-cancel">Скасувати</button>
        <button type="submit" class="btn btn-primary">💾 Зберегти</button>
      </div>
    </form>
  `, (m) => {
    m.querySelector('#pe-close')?.addEventListener('click', () => app.closeModal());
    m.querySelector('#pe-cancel')?.addEventListener('click', () => app.closeModal());
    m.querySelectorAll('[data-av]').forEach((b) => {
      b.addEventListener('click', () => {
        selAvatar = b.dataset.av;
        m.querySelectorAll('[data-av]').forEach((x) => (x.style.borderColor = x.dataset.av === selAvatar ? 'var(--accent)' : ''));
      });
    });
    m.querySelectorAll('[data-col]').forEach((b) => {
      b.addEventListener('click', () => {
        selColor = b.dataset.col;
        m.querySelectorAll('[data-col]').forEach((x) => (x.style.borderColor = x.dataset.col === selColor ? '#fff' : 'transparent'));
      });
    });
    m.querySelector('#pe-form')?.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const payload = {
        name: m.querySelector('#pe-name').value.trim(),
        avatar: selAvatar,
        accent_color: selColor,
        daily_goal: Number(m.querySelector('#pe-goal').value) || 15,
      };
      if (existing) {
        await api.updateProfile(existing.id, payload);
      } else {
        await api.createProfile(payload);
      }
      app.closeModal();
      sfx.correct(2);
      await app.refreshBootstrap();
      app.toast(existing ? 'Профіль оновлено!' : `Профіль «${payload.name}» створено!`, 'ok');
      onSaved?.();
    });
  });
}
