/**
 * Main LexiQuest SPA Controller: routing, multi-profile switching, themes, auto-update banner, toasts & modals.
 */

import { api, setApiProfileId } from './api.js';
import { configureAudio, sfx } from './audio.js';
import { esc } from './utils.js';
import { renderAddWordView } from './views/add_word.js';
import { cleanupCinemaListeners, renderCinemaView } from './views/cinema.js';
import { renderDashboardView } from './views/dashboard.js';
import { cleanupDepthListeners, renderDepthView } from './views/depth.js';
import { renderDiscoverView } from './views/discover.js';
import { cleanupGameListeners, renderGameView } from './views/game.js';
import { renderGrammarView } from './views/grammar.js';
import { cleanupPronunciationListeners, renderPronunciationView } from './views/pronunciation.js';
import { cleanupReaderListeners, renderReaderView } from './views/reader.js';
import { cleanupRoleplayListeners, renderRoleplayView } from './views/roleplay.js';
import { openProfileEditorModal, renderSettingsView } from './views/settings.js';
import { renderStatsView } from './views/stats.js';
import { renderVocabularyView } from './views/vocabulary.js';

class LexiQuestApp {
  constructor() {
    this.route = 'dashboard';
    this.state = {
      profile: null,
      profiles: [],
      stats: null,
      categories: [],
      updateConfig: null,
      network: null,
      lastUpdateCheck: null,
      activeGame: null,
      activeGrammar: null,
      ttsConfig: { gemini_tts_available: false, voices: [], cache: { files: 0, size_mb: 0, max_mb: 150 } },
      preferredBrowser: 'auto',
    };
  }

  async init() {
    this.registerServiceWorker();
    this.bindShellEvents();
    const ok = await this.refreshBootstrap();
    if (!ok) return;
    // Deep-link from Chrome Extension: /?open_yt=<videoId> opens that video right in YouTube Cinema!
    const openYt = new URLSearchParams(window.location.search).get('open_yt');
    if (openYt) {
      try { window.history.replaceState({}, '', '/'); } catch {}
      await this.navigate('cinema', { videoId: openYt });
      this.checkAutoUpdatesInBackground();
      return;
    }
    // Auto-resume an unfinished game or grammar drill if the app was closed mid-session!
    const saved = this.state.activeGame;
    const savedGr = this.state.activeGrammar;
    if (saved && saved.rounds?.length && saved.index < saved.rounds.length) {
      this.toast(`▶ Продовжено збережену гру (Раунд ${saved.index + 1} / ${saved.rounds.length})`, 'info');
      await this.navigate('game');
    } else if (savedGr && savedGr.drillItems?.length && Number(savedGr.drillIdx || 0) < savedGr.drillItems.length) {
      this.toast(`▶ Продовжено збережену граматику (Завдання ${Number(savedGr.drillIdx || 0) + 1} / ${savedGr.drillItems.length})`, 'info');
      await this.navigate('grammar');
    } else {
      await this.navigate('dashboard');
    }
    this.checkAutoUpdatesInBackground();
  }

  registerServiceWorker() {
    if (!('serviceWorker' in navigator)) return;
    const isSecure = window.location.protocol === 'https:' || /^(localhost|127\.0\.0\.1)$/i.test(window.location.hostname);
    if (!isSecure) return;
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  }

  setActiveGameState(gameState) {
    this.state.activeGame = gameState || null;
    this.renderSidebarHud();
  }

  setActiveGrammarState(grammarState) {
    this.state.activeGrammar = grammarState || null;
    this.renderSidebarHud();
  }

  bindShellEvents() {
    document.querySelector('#brand-home')?.addEventListener('click', () => this.navigate('dashboard'));
    document.querySelector('#profile-switcher-btn')?.addEventListener('click', () => this.openProfileModal());
    document.querySelector('#btn-quick-add')?.addEventListener('click', () => this.navigate('add'));
    document.querySelector('#topbar-level-pill')?.addEventListener('click', () => {
      sfx.click();
      this.navigate('stats');
    });

    document.querySelector('#global-search-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      const input = document.querySelector('#global-search-input');
      const q = (input?.value || '').trim();
      sfx.click();
      this.navigate('vocabulary', { initialSearch: q });
    });

    document.querySelectorAll('#nav-list .nav-item').forEach((btn) => {
      btn.addEventListener('click', () => {
        sfx.click();
        this.navigate(btn.dataset.route);
      });
    });

    // Mobile Bottom Navigation & "More" Drawer
    const moreSheet = document.querySelector('#mobile-more-sheet');
    const closeMoreSheet = () => { if (moreSheet) moreSheet.hidden = true; };
    document.querySelectorAll('#mobile-bottom-nav .mbn-item[data-route]').forEach((btn) => {
      btn.addEventListener('click', () => {
        sfx.click();
        closeMoreSheet();
        this.navigate(btn.dataset.route);
      });
    });
    document.querySelector('#mbn-more-btn')?.addEventListener('click', () => {
      sfx.click();
      if (moreSheet) moreSheet.hidden = !moreSheet.hidden;
    });
    document.querySelector('#mbn-more-close')?.addEventListener('click', closeMoreSheet);
    moreSheet?.addEventListener('click', (e) => {
      if (e.target === moreSheet) closeMoreSheet();
    });
    document.querySelectorAll('#mobile-more-sheet .mobile-more-tile[data-route]').forEach((btn) => {
      btn.addEventListener('click', () => {
        sfx.click();
        closeMoreSheet();
        this.navigate(btn.dataset.route);
      });
    });
    document.querySelector('#mbn-switch-profile')?.addEventListener('click', () => {
      closeMoreSheet();
      this.openProfileModal();
    });
    document.querySelector('#mbn-toggle-theme')?.addEventListener('click', () => {
      document.querySelector('#btn-toggle-theme')?.click();
    });

    document.querySelector('#btn-toggle-theme')?.addEventListener('click', async () => {
      if (!this.state.profile) return;
      const nextTheme = this.state.profile.theme === 'dark' ? 'light' : 'dark';
      const res = await api.updateProfile(this.state.profile.id, { theme: nextTheme });
      if (res.profile) this.updateProfileState(res.profile);
    });

    document.querySelector('#btn-toggle-sound')?.addEventListener('click', async () => {
      if (!this.state.profile) return;
      const nextSound = !this.state.profile.sound_enabled;
      const res = await api.updateProfile(this.state.profile.id, { sound_enabled: nextSound });
      if (res.profile) this.updateProfileState(res.profile);
      this.toast(nextSound ? '🔊 Звукові ефекти увімкнено' : '🔇 Звукові ефекти вимкнено', 'info');
    });

    document.querySelector('#btn-banner-dismiss')?.addEventListener('click', () => {
      document.querySelector('#update-banner').hidden = true;
    });
    document.querySelector('#btn-banner-update')?.addEventListener('click', () => {
      if (this.state.lastUpdateCheck) this.performUpdateAndRestart(this.state.lastUpdateCheck);
    });

    // Modal backdrop close
    const modalRoot = document.querySelector('#modal-root');
    modalRoot?.addEventListener('click', (e) => {
      if (e.target === modalRoot) this.closeModal();
    });

    // Global shortcut: Escape closes open modal
    window.addEventListener('keydown', (e) => {
      const el = document.activeElement;
      const tag = el?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || el?.isContentEditable) return;
      if (e.key === 'Escape' && !modalRoot.hidden) this.closeModal();
    });
  }

  async refreshBootstrap(silent = false) {
    try {
      const data = await api.bootstrap();
      this.state.profiles = data.profiles || [];
      this.state.stats = data.stats || null;
      this.state.categories = data.categories || [];
      this.state.updateConfig = data.update_config || null;
      this.state.network = data.network || null;
      this.state.activeGame = data.active_game || null;
      this.state.activeGrammar = data.active_grammar || null;
      this.state.videoConfig = data.video_config || { vocaflare_configured: false };
      this.state.aiConfig = data.ai_config || { provider: 'gemini', configured: false };
      this.state.ttsConfig = data.tts_config || { gemini_tts_available: false, voices: [], cache: { files: 0, size_mb: 0, max_mb: 150 } };
      this.state.radar = data.radar || { latest_cefr: null, spots: [] };
      this.state.preferredBrowser = data.preferred_browser || 'auto';
      if (data.profile) {
        setApiProfileId(data.profile.id);
        this.updateProfileState(data.profile);
      }
      this.renderSidebarHud();
      return true;
    } catch (err) {
      if (!silent) {
        this.toast(`Сервер недоступний: ${err.message}`, 'err');
        const main = document.querySelector('#main-content');
        if (main && !this.state.profile) {
          main.innerHTML = `
            <div class="card" style="max-width:520px; margin:60px auto; text-align:center; padding:32px;">
              <div style="font-size:44px; margin-bottom:10px;">🔌</div>
              <h2>Локальний сервер не відповідає</h2>
              <p style="color:var(--text-secondary); margin:10px 0 20px;">Запусти <strong>LexiQuest.vbs</strong> (або <code>LexiQuest.bat</code>) у папці проєкту, а потім натисни «Повторити».</p>
              <button class="btn btn-primary" onclick="window.location.reload()">🔄 Повторити підключення</button>
            </div>
          `;
        }
      }
      return false;
    }
  }

  updateProfileState(profile) {
    this.state.profile = profile;
    const theme = profile.theme || 'light';
    document.documentElement.setAttribute('data-theme', theme);
    const rootStyle = document.documentElement.style;
    const color = (profile.accent_color || '').toLowerCase();
    const isDefaultIndigo = !color || color === '#5b4ee6' || color === '#7c5cff' || color === '#7b6eff';
    if (isDefaultIndigo) {
      rootStyle.removeProperty('--accent');
      rootStyle.removeProperty('--accent-hover');
      rootStyle.removeProperty('--accent-soft');
      rootStyle.removeProperty('--accent-glow');
    } else {
      rootStyle.setProperty('--accent', profile.accent_color);
      rootStyle.setProperty('--accent-hover', profile.accent_color);
      rootStyle.setProperty('--accent-soft', `${profile.accent_color}1f`);
      rootStyle.setProperty('--accent-glow', `${profile.accent_color}33`);
    }
    configureAudio({
      enabled: profile.sound_enabled,
      accent: profile.voice_accent,
      rate: profile.speech_rate,
      engine: profile.tts_engine || 'auto',
      preferredVoice: profile.preferred_voice || '',
      gemVoice: profile.gemini_voice || 'Aoede',
      geminiAvailable: Boolean(this.state.ttsConfig?.gemini_tts_available),
    });
    this.renderSidebarHud();
  }

  renderSidebarHud() {
    const p = this.state.profile;
    const s = this.state.stats?.summary;
    const upd = this.state.updateConfig;
    if (p) {
      const lvl = p.level_info || { level: 1, rank: 'Новачок' };
      const streak = Number(p.streak_days || 0);
      const mod10 = streak % 10;
      const mod100 = streak % 100;
      const dayWord = (mod10 === 1 && mod100 !== 11) ? 'день' : (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) ? 'дні' : 'днів';

      const setText = (sel, val) => {
        const el = document.querySelector(sel);
        if (el) el.textContent = val;
      };
      setText('#nav-avatar', p.avatar || '🦁');
      setText('#nav-profile-name', p.name || 'Гравець');
      const streakEl = document.querySelector('#nav-profile-streak');
      if (streakEl) streakEl.innerHTML = `🔥 <span id="hud-streak">${streak}</span> ${dayWord}`;
      setText('#topbar-lvl-tag', `Lvl ${lvl.level}`);
      setText('#topbar-rank-text', lvl.rank);
      setText('#hud-xp', p.xp ?? 0);
      setText('#hud-sparks', p.sparks ?? 0);
      setText('#btn-toggle-theme', p.theme === 'dark' ? '🌙' : '☀️');
      setText('#btn-toggle-sound', p.sound_enabled ? '🔊' : '🔇');
    }
    if (s) {
      const wc = document.querySelector('#nav-words-count');
      if (wc) wc.textContent = s.total_words ?? 0;
      const dueBadge = document.querySelector('#nav-due-badge');
      const mbnDue = document.querySelector('#mbn-due-badge');
      if (dueBadge) {
        const ag = this.state.activeGame;
        if (ag && ag.rounds?.length && ag.index < ag.rounds.length) {
          dueBadge.textContent = `▶ ${ag.index + 1}/${ag.rounds.length}`;
          dueBadge.style.background = 'var(--emerald)';
          dueBadge.hidden = false;
          if (mbnDue) { mbnDue.textContent = '▶'; mbnDue.style.background = 'var(--emerald)'; mbnDue.hidden = false; }
        } else if (s.due_count > 0) {
          dueBadge.textContent = s.due_count;
          dueBadge.style.background = 'var(--rose)';
          dueBadge.hidden = false;
          if (mbnDue) { mbnDue.textContent = s.due_count > 99 ? '99+' : s.due_count; mbnDue.style.background = 'var(--rose)'; mbnDue.hidden = false; }
        } else {
          dueBadge.hidden = true;
          if (mbnDue) mbnDue.hidden = true;
        }
      }
    }
    const grBadge = document.querySelector('#nav-grammar-badge');
    if (grBadge) {
      const gr = this.state.activeGrammar;
      if (gr && gr.drillItems?.length && Number(gr.drillIdx || 0) < gr.drillItems.length) {
        grBadge.textContent = `▶ ${Number(gr.drillIdx || 0) + 1}/${gr.drillItems.length}`;
        grBadge.style.background = 'var(--emerald)';
        grBadge.hidden = false;
      } else {
        grBadge.hidden = true;
      }
    }
    if (upd?.current_version) {
      const verEl = document.querySelector('#sidebar-version');
      if (verEl) verEl.textContent = `v${upd.current_version}`;
    }
  }

  async navigate(route, params = {}) {
    cleanupGameListeners();
    cleanupReaderListeners();
    cleanupCinemaListeners();
    cleanupPronunciationListeners();
    cleanupRoleplayListeners();
    cleanupDepthListeners();
    this.route = route;
    document.querySelectorAll('#nav-list .nav-item').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.route === route);
    });
    const moreRoutes = new Set(['depth', 'roleplay', 'pronunciation', 'cinema', 'discover', 'add', 'vocabulary', 'stats', 'settings']);
    document.querySelectorAll('#mobile-bottom-nav .mbn-item[data-route]').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.route === route);
    });
    document.querySelector('#mbn-more-btn')?.classList.toggle('active', moreRoutes.has(route));
    document.querySelectorAll('#mobile-more-sheet .mobile-more-tile[data-route]').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.route === route);
    });
    const main = document.querySelector('#main-content');
    main.innerHTML = `<div class="loading-splash"><div class="spinner"></div></div>`;

    if (route === 'dashboard') {
      await this.refreshBootstrap(true);
      await renderDashboardView(main, this);
    } else if (route === 'game') {
      await renderGameView(main, this, params);
    } else if (route === 'grammar') {
      await renderGrammarView(main, this, params);
    } else if (route === 'pronunciation') {
      await renderPronunciationView(main, this, params);
    } else if (route === 'roleplay') {
      await renderRoleplayView(main, this, params);
    } else if (route === 'depth') {
      await renderDepthView(main, this, params);
    } else if (route === 'reader') {
      await renderReaderView(main, this, params);
    } else if (route === 'cinema') {
      await renderCinemaView(main, this, params);
    } else if (route === 'discover') {
      await renderDiscoverView(main, this, params);
    } else if (route === 'add') {
      await renderAddWordView(main, this, params);
    } else if (route === 'vocabulary') {
      await renderVocabularyView(main, this, params);
    } else if (route === 'stats') {
      await renderStatsView(main, this);
    } else if (route === 'settings') {
      await renderSettingsView(main, this);
    }
  }

  openProfileModal() {
    const profiles = this.state.profiles || [];
    const activeId = this.state.profile?.id;
    this.openModal(`
      <div class="modal-header">
        <h2>💑 Хто зараз вчить англійську?</h2>
        <button class="icon-btn" id="pm-close" style="width:34px;">✕</button>
      </div>
      <div style="display:flex; flex-direction:column; gap:10px; margin-bottom:16px;">
        ${profiles.map((pr) => `
          <button class="duo-row ${pr.id === activeId ? 'current' : ''}" data-pick-prof="${pr.id}" style="width:100%; text-align:left; cursor:pointer;">
            <div class="duo-avatar" style="background:${esc(pr.accent_color)};">${esc(pr.avatar)}</div>
            <div class="duo-info">
              <div class="duo-name-line">
                <span>${esc(pr.name)}</span>
                ${pr.id === activeId ? `<span class="chip chip-accent" style="font-size:10.5px; padding:2px 7px;">Зараз активний</span>` : ''}
              </div>
              <div style="font-size:12px; color:var(--text-secondary);">Рівень ${pr.level_info?.level || 1} · ✨ ${pr.xp} XP · 🔥 ${pr.streak_days} дн.</div>
            </div>
            <span style="font-size:18px; color:var(--text-muted);">→</span>
          </button>
        `).join('')}
      </div>
      <div style="display:flex; justify-content:space-between; gap:10px;">
        <button class="btn btn-secondary btn-sm" id="pm-new">➕ Додати профіль</button>
        <button class="btn btn-ghost btn-sm" id="pm-manage">⚙️ Керувати профілями</button>
      </div>
    `, (m) => {
      m.querySelector('#pm-close')?.addEventListener('click', () => this.closeModal());
      m.querySelectorAll('[data-pick-prof]').forEach((b) => {
        b.addEventListener('click', () => {
          this.closeModal();
          this.switchProfile(Number(b.dataset.pickProf));
        });
      });
      m.querySelector('#pm-new')?.addEventListener('click', () => {
        this.closeModal();
        openProfileEditorModal(null, this, () => this.navigate(this.route));
      });
      m.querySelector('#pm-manage')?.addEventListener('click', () => {
        this.closeModal();
        this.navigate('settings');
      });
    });
  }

  async switchProfile(profileId) {
    setApiProfileId(profileId);
    await api.activateProfile(profileId);
    await this.refreshBootstrap();
    sfx.correct(2);
    this.toast(`Перемкнуто на профіль ${this.state.profile?.avatar} ${this.state.profile?.name}!`, 'ok');
    await this.navigate(this.route);
  }

  async checkAutoUpdatesInBackground() {
    const cfg = this.state.updateConfig;
    if (!cfg || !cfg.auto_update_enabled || (!cfg.source_value && cfg.source_type !== 'git')) return;
    try {
      const res = await api.checkUpdates();
      this.state.lastUpdateCheck = res;
      if (res.update_available) {
        this.showUpdateBanner(res);
        if (cfg.auto_install_updates) {
          this.toast(`⚡ Знайдено версію v${res.latest_version} — встановлюємо автоматично...`, 'info');
          await this.performUpdateAndRestart(res);
        }
      }
    } catch {
      // Silent in background
    }
  }

  showUpdateBanner(res) {
    const banner = document.querySelector('#update-banner');
    document.querySelector('#update-banner-title').textContent = `Доступна нова версія LexiQuest v${res.latest_version}!`;
    document.querySelector('#update-banner-sub').textContent = res.changelog?.[0] || 'Всі твої слова та прогрес обох профілів будуть автоматично збережені.';
    banner.hidden = false;
    document.querySelector('#nav-update-dot').hidden = false;
  }

  async performUpdateAndRestart(checkRes) {
    this.toast('⏳ Створюємо резервну копію та встановлюємо оновлення...', 'info');
    try {
      const applied = await api.applyUpdate({
        download_url: checkRes.download_url || '',
        source_type: checkRes.source_type || '',
        sha256: checkRes.sha256 || '',
      });
      if (!applied.ok) {
        this.toast(applied.message || 'Помилка оновлення', 'err');
        return;
      }
      this.toast(applied.message || 'Оновлено! Перезапускаємо...', 'ok');
      await this.triggerRestart();
    } catch (err) {
      this.toast(`Помилка оновлення: ${err.message}`, 'err');
    }
  }

  async triggerRestart() {
    let oldBootId = null;
    try {
      const res = await api.restartServer();
      oldBootId = res?.old_boot_id || null;
    } catch {}
    this.toast('🔄 Сервер перезапускається... Сторінка оновиться автоматично.', 'info');
    setTimeout(async () => {
      for (let i = 0; i < 24; i++) {
        try {
          const r = await fetch(`/api/health?_t=${Date.now()}`, { cache: 'no-store' });
          if (r.ok) {
            const h = await r.json().catch(() => ({}));
            if (!oldBootId || (h.boot_id && h.boot_id !== oldBootId)) {
              window.location.reload();
              return;
            }
          }
        } catch {}
        await new Promise((r) => setTimeout(r, 450));
      }
      window.location.reload();
    }, 600);
  }

  openModal(html, onMount) {
    const root = document.querySelector('#modal-root');
    root.innerHTML = `<div class="modal-box">${html}</div>`;
    root.hidden = false;
    onMount?.(root.querySelector('.modal-box'));
  }

  closeModal() {
    const root = document.querySelector('#modal-root');
    root.hidden = true;
    root.innerHTML = '';
  }

  toast(message, kind = 'info') {
    const root = document.querySelector('#toast-root');
    const el = document.createElement('div');
    el.className = `toast ${kind}`;
    el.textContent = message;
    root.appendChild(el);
    setTimeout(() => {
      el.style.opacity = '0';
      el.style.transform = 'translateY(6px)';
      el.style.transition = '0.25s ease';
      setTimeout(() => el.remove(), 260);
    }, 3600);
  }
}

const app = new LexiQuestApp();
window.lexiApp = app;
app.init();
