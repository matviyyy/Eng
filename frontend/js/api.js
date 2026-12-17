/**
 * LexiQuest REST API client with active profile header tracking.
 */

let currentProfileId = null;

export function setApiProfileId(id) {
  currentProfileId = id ? Number(id) : null;
  if (currentProfileId) {
    try { localStorage.setItem('lq_profile_id', String(currentProfileId)); } catch {}
  }
}

export function getStoredProfileId() {
  if (currentProfileId) return currentProfileId;
  try {
    const v = localStorage.getItem('lq_profile_id');
    return v && /^\d+$/.test(v) ? Number(v) : null;
  } catch {
    return null;
  }
}

async function request(path, options = {}) {
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };
  const pid = getStoredProfileId();
  if (pid) headers['X-Profile-Id'] = String(pid);

  const res = await fetch(path, {
    ...options,
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Помилка запиту (${res.status})`);
  }
  return data;
}

export const api = {
  bootstrap: () => request('/api/bootstrap'),
  listProfiles: () => request('/api/profiles'),
  createProfile: (payload) => request('/api/profiles', { method: 'POST', body: payload }),
  updateProfile: (id, payload) => request(`/api/profiles/${id}`, { method: 'PUT', body: payload }),
  deleteProfile: (id) => request(`/api/profiles/${id}`, { method: 'DELETE' }),
  activateProfile: (id) => request(`/api/profiles/${id}/activate`, { method: 'POST', body: {} }),

  listWords: (params = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v) !== '') q.set(k, String(v));
    });
    return request(`/api/words?${q.toString()}`);
  },
  getWord: (id) => request(`/api/words/${id}`),
  addWord: (payload) => request('/api/words', { method: 'POST', body: payload }),
  updateWord: (id, payload) => request(`/api/words/${id}`, { method: 'PUT', body: payload }),
  deleteWord: (id) => request(`/api/words/${id}`, { method: 'DELETE' }),

  listCategories: () => request('/api/categories'),
  listPacks: () => request('/api/packs'),
  installPack: (packId, isShared = true) => request(`/api/packs/${packId}/install`, { method: 'POST', body: { is_shared: isShared } }),

  suggestSpellings: (query) => request(`/api/dictionary/suggest?q=${encodeURIComponent(query)}`),
  fastLookupWord: (word, includeDictMeta = true) =>
    request('/api/dictionary/fast-lookup', {
      method: 'POST',
      body: { word, include_dict_meta: includeDictMeta },
    }),
  prefetchWords: (words) =>
    request('/api/dictionary/prefetch', {
      method: 'POST',
      body: { words },
    }),
  lookupWord: (word, refresh = false, excludeSentences = []) =>
    request('/api/dictionary/lookup', {
      method: 'POST',
      body: { word, refresh, exclude_sentences: excludeSentences },
    }),

  startGameSession: (opts) => request('/api/game/session/start', { method: 'POST', body: opts }),
  getActiveGame: () => request('/api/game/active'),
  saveActiveGame: (state) => request('/api/game/active', { method: 'PUT', body: state }),
  clearActiveGame: () => request('/api/game/active', { method: 'DELETE' }),
  submitAnswer: (payload) => request('/api/game/answer', { method: 'POST', body: payload }),
  spendPowerup: (cost) => request('/api/game/powerup', { method: 'POST', body: { cost } }),
  finishGameSession: (payload) => request('/api/game/session/finish', { method: 'POST', body: payload }),

  getStats: () => request('/api/stats'),
  exportVocab: () => request('/api/export'),
  importVocab: (words, isShared = true) => request('/api/import', { method: 'POST', body: { words, is_shared: isShared } }),
  createBackup: () => request('/api/backup', { method: 'POST', body: {} }),

  getUpdateConfig: () => request('/api/updates/config'),
  saveUpdateConfig: (cfg) => request('/api/updates/config', { method: 'PUT', body: cfg }),
  checkUpdates: (override = {}) => request('/api/updates/check', { method: 'POST', body: override }),
  applyUpdate: (payload = {}) => request('/api/updates/apply', { method: 'POST', body: payload }),
  buildRelease: (payload = {}) => request('/api/updates/build-release', { method: 'POST', body: payload }),
  restartServer: () => request('/api/system/restart', { method: 'POST', body: {} }),
  saveAppSettings: (payload) => request('/api/settings/app', { method: 'PUT', body: payload }),

  // Reader, Gutendex, Discovery, Trivia & Native Video Pronunciation
  listBooks: () => request('/api/books'),
  getBook: (id) => request(`/api/books/${id}`),
  uploadBook: (payload) => request('/api/books/upload', { method: 'POST', body: payload }),
  deleteBook: (id) => request(`/api/books/${id}`, { method: 'DELETE' }),
  saveBookProgress: (id, payload) => request(`/api/books/${id}/progress`, { method: 'POST', body: payload }),

  searchGutendex: (params = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v) !== '') q.set(k, String(v));
    });
    return request(`/api/gutendex/search?${q.toString()}`);
  },
  downloadGutendexBook: (payload) => request('/api/books/gutendex', { method: 'POST', body: payload }),

  inlineLookup: (payload) => request('/api/reader/lookup', { method: 'POST', body: payload }),
  quickSaveFromContext: (payload) => request('/api/reader/quick-save', { method: 'POST', body: payload }),
  getKnownWords: () => request('/api/reader/known-words'),

  getProverbs: (count = 6, refresh = false) =>
    request(`/api/discover/proverbs?count=${count}&refresh=${refresh ? '1' : '0'}`),
  getFunFacts: (count = 4) => request(`/api/discover/facts?count=${count}`),
  getTriviaCategories: () => request('/api/discover/trivia/categories'),
  getTriviaQuestions: (params = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v) !== '') q.set(k, String(v));
    });
    return request(`/api/discover/trivia/questions?${q.toString()}`);
  },
  completeTrivia: (correct, total) =>
    request('/api/discover/trivia/complete', { method: 'POST', body: { correct, total } }),

  getVideoClips: (word) => request(`/api/video-clips?word=${encodeURIComponent(word)}`),

  // YouTube Cinema (Interactive Subtitles + Peek Mode)
  listYoutubeVideos: () => request('/api/cinema/youtube'),
  loadYoutubeVideo: (url, forceRefresh = false) =>
    request('/api/cinema/youtube/load', { method: 'POST', body: { url, force_refresh: forceRefresh } }),
  importYoutubeSubtitles: (videoId, rawText) =>
    request('/api/cinema/youtube/import-subtitles', { method: 'POST', body: { video_id: videoId, raw_text: rawText } }),
  saveYoutubeProgress: (payload) =>
    request('/api/cinema/youtube/progress', { method: 'POST', body: payload }),
  deleteYoutubeVideo: (videoId) =>
    request(`/api/cinema/youtube/${encodeURIComponent(videoId)}`, { method: 'DELETE' }),
  translateSubtitleLine: (text) =>
    request('/api/cinema/translate-line', { method: 'POST', body: { text } }),

  // Activity Rewards & Treats Balance
  trackActivity: (activityType, units = 1.0, note = '') =>
    request('/api/activity/track', { method: 'POST', body: { activity_type: activityType, units, note } }),
  redeemRewards: (amountUah, note = '') =>
    request('/api/rewards/redeem', { method: 'POST', body: { amount_uah: amountUah, note } }),

  // Grammar Academy (A1-C1 Rules, Procedural Generator, LanguageTool & Optional AI Tutor)
  listGrammarTopics: () => request('/api/grammar/topics'),
  getGrammarTopic: (topicId) => request(`/api/grammar/topics/${encodeURIComponent(topicId)}`),
  generateGrammarExercises: (payload) => request('/api/grammar/exercises', { method: 'POST', body: payload }),
  checkGrammarSentence: (payload) => request('/api/grammar/check-sentence', { method: 'POST', body: payload }),
  completeGrammarSession: (results) => request('/api/grammar/complete', { method: 'POST', body: { results } }),
  getActiveGrammar: () => request('/api/grammar/active'),
  saveActiveGrammar: (state) => request('/api/grammar/active', { method: 'PUT', body: state }),
  clearActiveGrammar: () => request('/api/grammar/active', { method: 'DELETE' }),

  // Neural TTS, Audio Cache & AI Diagnostics
  getTtsStatus: () => request('/api/tts/status'),
  clearTtsCache: () => request('/api/tts/cache/clear', { method: 'POST', body: {} }),
  testAiConnection: () => request('/api/ai/test', { method: 'POST', body: {} }),

  // Phonetics / Minimal Pairs Studio
  getPhoneticsGroups: () => request('/api/phonetics/groups'),
  completePhoneticsSession: (payload) => request('/api/phonetics/complete', { method: 'POST', body: payload }),

  // i+1 Coverage Radar & Known Lemmas
  analyzeCoverage: (payload) => request('/api/analyzer/coverage', { method: 'POST', body: payload }),
  markLemmasKnown: (lemmas) => request('/api/analyzer/mark-known', { method: 'POST', body: { lemmas } }),

  // Personalized Long Stories ("Історія з твоїх слів")
  listStories: () => request('/api/stories'),
  getStory: (id) => request(`/api/stories/${id}`),
  generateStory: (payload) => request('/api/stories/generate', { method: 'POST', body: payload }),
  saveStoryToLibrary: (id) => request(`/api/stories/${id}/save-to-library`, { method: 'POST', body: {} }),
  deleteStory: (id) => request(`/api/stories/${id}`, { method: 'DELETE' }),

  // AI Roleplay Studio ("💬 AI Діалоги")
  getRoleplayHub: () => request('/api/roleplay'),
  getRoleplaySession: (id) => request(`/api/roleplay/${id}`),
  startRoleplay: (payload) => request('/api/roleplay/start', { method: 'POST', body: payload }),
  sendRoleplayMessage: (id, text) => request(`/api/roleplay/${id}/message`, { method: 'POST', body: { text } }),
  finishRoleplay: (id) => request(`/api/roleplay/${id}/finish`, { method: 'POST', body: {} }),
  deleteRoleplay: (id) => request(`/api/roleplay/${id}`, { method: 'DELETE' }),

  // Language Depth (Collocations, Phrasal Verbs, False Friends, Word Families) & CEFR Placement
  getDepthHub: () => request('/api/depth/hub'),
  getDepthQuiz: (kind = 'mixed', count = 8) => request(`/api/depth/quiz?kind=${encodeURIComponent(kind)}&count=${count}`),
  completeDepthQuiz: (correct, total) => request('/api/depth/quiz/complete', { method: 'POST', body: { correct, total } }),
  getWordFamily: (word, useAi = false) => request(`/api/depth/word-family?word=${encodeURIComponent(word)}&use_ai=${useAi ? '1' : '0'}`),
  getPlacement: () => request('/api/placement'),
  submitPlacement: (answers) => request('/api/placement/submit', { method: 'POST', body: { answers } }),
  getRadar: () => request('/api/radar'),
};
