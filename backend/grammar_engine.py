"""Parametric Procedural Exercise Generator for LexiQuest Grammar Academy.

Generates thousands of unique, grammatically exact English grammar drills across all 24 A1-C1 topics
in 4 interactive formats:
  1. choice     - Fill in the blank (4 smart distractors + Ukrainian rule explanation)
  2. type_in    - Active recall typing (lenient contraction matching)
  3. error_spot - Find & fix the realistic learner grammar mistake in a full sentence
  4. transform  - Rewrite / transform a sentence (Negative / Question / Passive / Reported / Comparative)
"""

from __future__ import annotations

import random
import re
from typing import Any

from backend.grammar_data import GRAMMAR_TOPICS, GRAMMAR_TOPICS_BY_ID


# ---------------- Linguistic Banks ----------------

SUBJECTS: list[dict[str, Any]] = [
    {"s": "I", "is_3sg": False, "be_p": "am", "be_past": "was", "have": "have", "do": "do", "don": "don't", "poss": "my"},
    {"s": "You", "is_3sg": False, "be_p": "are", "be_past": "were", "have": "have", "do": "do", "don": "don't", "poss": "your"},
    {"s": "We", "is_3sg": False, "be_p": "are", "be_past": "were", "have": "have", "do": "do", "don": "don't", "poss": "our"},
    {"s": "They", "is_3sg": False, "be_p": "are", "be_past": "were", "have": "have", "do": "do", "don": "don't", "poss": "their"},
    {"s": "He", "is_3sg": True, "be_p": "is", "be_past": "was", "have": "has", "do": "does", "don": "doesn't", "poss": "his"},
    {"s": "She", "is_3sg": True, "be_p": "is", "be_past": "was", "have": "has", "do": "does", "don": "doesn't", "poss": "her"},
    {"s": "My friend", "is_3sg": True, "be_p": "is", "be_past": "was", "have": "has", "do": "does", "don": "doesn't", "poss": "their"},
    {"s": "The students", "is_3sg": False, "be_p": "are", "be_past": "were", "have": "have", "do": "do", "don": "don't", "poss": "their"},
    {"s": "Our teacher", "is_3sg": True, "be_p": "is", "be_past": "was", "have": "has", "do": "does", "don": "doesn't", "poss": "her"},
]

VERBS: list[dict[str, Any]] = [
    {"v1": "write", "v3s": "writes", "v2": "wrote", "v3": "written", "ving": "writing", "obj": "detailed emails", "obj_sg": "a short story"},
    {"v1": "read", "v3s": "reads", "v2": "read", "v3": "read", "ving": "reading", "obj": "English novels", "obj_sg": "an interesting article"},
    {"v1": "watch", "v3s": "watches", "v2": "watched", "v3": "watched", "ving": "watching", "obj": "documentaries", "obj_sg": "a classic film"},
    {"v1": "drink", "v3s": "drinks", "v2": "drank", "v3": "drunk", "ving": "drinking", "obj": "green tea", "obj_sg": "a cup of espresso"},
    {"v1": "buy", "v3s": "buys", "v2": "bought", "v3": "bought", "ving": "buying", "obj": "fresh fruit", "obj_sg": "a new laptop"},
    {"v1": "make", "v3s": "makes", "v2": "made", "v3": "made", "ving": "making", "obj": "helpful notes", "obj_sg": "a delicious breakfast"},
    {"v1": "take", "v3s": "takes", "v2": "took", "v3": "taken", "ving": "taking", "obj": "the morning train", "obj_sg": "a short break"},
    {"v1": "speak", "v3s": "speaks", "v2": "spoke", "v3": "spoken", "ving": "speaking", "obj": "English fluently", "obj_sg": "with confidence"},
    {"v1": "study", "v3s": "studies", "v2": "studied", "v3": "studied", "ving": "studying", "obj": "new vocabulary", "obj_sg": "grammar rules"},
    {"v1": "build", "v3s": "builds", "v2": "built", "v3": "built", "ving": "building", "obj": "useful apps", "obj_sg": "a modern website"},
    {"v1": "send", "v3s": "sends", "v2": "sent", "v3": "sent", "ving": "sending", "obj": "weekly updates", "obj_sg": "an important message"},
    {"v1": "visit", "v3s": "visits", "v2": "visited", "v3": "visited", "ving": "visiting", "obj": "art museums", "obj_sg": "a quiet coastal town"},
    {"v1": "cook", "v3s": "cooks", "v2": "cooked", "v3": "cooked", "ving": "cooking", "obj": "Italian pasta", "obj_sg": "a warm dinner"},
    {"v1": "choose", "v3s": "chooses", "v2": "chose", "v3": "chosen", "ving": "choosing", "obj": "challenging books", "obj_sg": "the right option"},
    {"v1": "forget", "v3s": "forgets", "v2": "forgot", "v3": "forgotten", "ving": "forgetting", "obj": "small details", "obj_sg": "the umbrella"},
    {"v1": "find", "v3s": "finds", "v2": "found", "v3": "found", "ving": "finding", "obj": "creative solutions", "obj_sg": "a better route"},
    {"v1": "leave", "v3s": "leaves", "v2": "left", "v3": "left", "ving": "leaving", "obj": "the office early", "obj_sg": "the station at noon"},
    {"v1": "eat", "v3s": "eats", "v2": "ate", "v3": "eaten", "ving": "eating", "obj": "healthy meals", "obj_sg": "a quick lunch"},
    {"v1": "see", "v3s": "sees", "v2": "saw", "v3": "seen", "ving": "seeing", "obj": "old friends", "obj_sg": "a remarkable exhibition"},
    {"v1": "finish", "v3s": "finishes", "v2": "finished", "v3": "finished", "ving": "finishing", "obj": "daily tasks", "obj_sg": "the final chapter"},
]

HABIT_MARKERS = ["every morning", "every weekend", "usually", "on Tuesdays", "twice a week", "regularly"]
NOW_MARKERS = ["right now", "at the moment", "currently", "this week"]
PAST_MARKERS = ["yesterday", "last Friday", "two days ago", "last summer", "in 2022", "yesterday evening"]
PERFECT_MARKERS = ["already", "just", "recently"]

TO_BE_COMPLEMENTS = [
    "very motivated today",
    "ready for the presentation",
    "interested in modern art",
    "at the central library",
    "responsible for this task",
    "excited about the upcoming trip",
    "from a small town near Lviv",
    "grateful for your help",
]

ARTICLE_ITEMS = [
    ("I waited for ___ hour outside the museum.", "an", ["a", "an", "the", "—"], "Слово hour починається з німої h — перший звук голосний /aʊ/, тому ставимо an."),
    ("She studies at ___ university in Edinburgh.", "a", ["a", "an", "the", "—"], "University починається зі звуку /juː/ (приголосний), тому перед ним ставимо a."),
    ("___ sun rises in the east every morning.", "The", ["A", "An", "The", "—"], "Сонце — унікальний об'єкт, тому завжди вживається означений артикль The."),
    ("He is ___ honest person you can always trust.", "an", ["a", "an", "the", "—"], "В honest літера h не вимовляється, перший звук голосний /ɒ/ → an."),
    ("I really love ___ classical music when I study.", "—", ["a", "an", "the", "—"], "Музика в загальному сенсі (необчислюваний іменник) вживається без артикля."),
    ("We adopted a puppy yesterday, and ___ puppy already knows its name.", "the", ["a", "an", "the", "—"], "Предмет згадується вдруге — співрозмовник уже знає, про яке цуценя йдеться → the."),
    ("Could you pass me ___ salt on the table, please?", "the", ["a", "an", "the", "—"], "Ідеться про конкретну сіль саме на цьому столі → the."),
    ("My sister works as ___ engineer in a tech company.", "an", ["a", "an", "the", "—"], "Перед назвою професії в однині завжди ставимо a / an (engineer → голосний звук → an)."),
    ("___ dogs are known for their loyalty to humans.", "—", ["A", "An", "The", "—"], "Множина в загальному значенні («собаки взагалі») вживається без артикля."),
    ("They stayed in ___ European city during their autumn holiday.", "a", ["a", "an", "the", "—"], "European вимовляється з приголосного звуку /j/ (/ˌjʊə.rəˈpiː.ən/), тому a!"),
    ("She plays ___ piano remarkably well.", "the", ["a", "an", "the", "—"], "З музичними інструментами після дієслова play вживаємо артикль the."),
    ("It takes ___ useful habit only a few weeks to feel natural.", "a", ["a", "an", "the", "—"], "Useful починається зі звуку /j/ (приголосний), тому перед ним a."),
]

PREP_ITEMS = [
    ("Our English workshop starts ___ 6:30 p.m.", "at", ["in", "on", "at", "—"], "З точним часом на годиннику завжди ставимо at."),
    ("We are planning a road trip ___ Saturday.", "on", ["in", "on", "at", "—"], "З днями тижня завжди вживається прийменник on."),
    ("She graduated from university ___ 2023.", "in", ["in", "on", "at", "—"], "Із роками, місяцями й порами року використовується in."),
    ("The coffee shop is usually very quiet ___ the morning.", "in", ["in", "on", "at", "—"], "Стала фраза: in the morning / in the afternoon / in the evening."),
    ("Stars look much brighter ___ night away from the city.", "at", ["in", "on", "at", "—"], "Виняток: зі словом night завжди вживаємо at night."),
    ("Her birthday is ___ October 14th.", "on", ["in", "on", "at", "—"], "З конкретними датами завжди ставимо on."),
    ("Let's meet ___ the bus stop near the park.", "at", ["in", "on", "at", "—"], "Конкретна точка зустрічі → at the bus stop."),
    ("Please leave the documents ___ my desk.", "on", ["in", "on", "at", "—"], "Поверхня (на столі, на стіні, на підлозі) → on."),
    ("We have an important presentation ___ next Monday.", "—", ["in", "on", "at", "—"], "Перед словами next, last, this, every прийменник НЕ ставиться!"),
    ("They spent two unforgettable weeks ___ Italy.", "in", ["in", "on", "at", "—"], "Із країнами та містами завжди використовується in."),
    ("Flowers begin to bloom early ___ spring.", "in", ["in", "on", "at", "—"], "Із порами року (spring, summer, autumn, winter) → in."),
    ("He is waiting for us ___ the entrance of the theatre.", "at", ["in", "on", "at", "—"], "Вхід — це конкретна точка в просторі → at the entrance."),
]

QUANTIFIER_ITEMS = [
    ("How ___ time do we have left before the exam?", "much", ["much", "many", "few", "several"], "Time (час) — необчислюваний іменник, тому використовуємо much."),
    ("How ___ new words did you learn this week?", "many", ["much", "many", "little", "a little"], "Words — обчислюваний іменник у множині → many."),
    ("She gave me ___ very useful advice before my interview.", "some", ["a", "many", "some", "a few"], "Advice в англійській необчислюване (без множини й без a) → some advice."),
    ("We don't have ___ sugar left for the cake.", "any", ["some", "any", "many", "a few"], "У заперечних реченнях зазвичай використовується any."),
    ("Would you like ___ green tea with honey?", "some", ["some", "any", "many", "few"], "У ввічливих пропозиціях і проханнях (Would you like...?) ставимо some."),
    ("There are only ___ seats available in the front row.", "a few", ["a little", "much", "a few", "little"], "Seats — обчислюване в множині («кілька місць») → a few."),
    ("Add ___ olive oil to the pan before frying.", "a little", ["a few", "many", "a little", "few"], "Olive oil — необчислюване («трохи олії») → a little."),
    ("There wasn't ___ traffic on the highway this morning.", "much", ["many", "much", "a few", "several"], "Traffic — необчислюваний іменник → much."),
    ("I need ___ more information about the train schedule.", "some", ["an", "many", "some", "a few"], "Information — необчислюване, без a/an і без множини → some information."),
    ("Did you take ___ photos during your trip to Krakow?", "any", ["some", "any", "much", "a little"], "У звичайному питанні з множиною використовуємо any."),
]

ADJECTIVES = [
    {"base": "fast", "comp": "faster", "sup": "the fastest", "wrong_c": "more fast", "wrong_s": "the most fast"},
    {"base": "easy", "comp": "easier", "sup": "the easiest", "wrong_c": "more easy", "wrong_s": "most easy"},
    {"base": "interesting", "comp": "more interesting", "sup": "the most interesting", "wrong_c": "interestinger", "wrong_s": "the interestingest"},
    {"base": "effective", "comp": "more effective", "sup": "the most effective", "wrong_c": "effectiver", "wrong_s": "most effective"},
    {"base": "good", "comp": "better", "sup": "the best", "wrong_c": "more better", "wrong_s": "the goodest"},
    {"base": "bad", "comp": "worse", "sup": "the worst", "wrong_c": "badder", "wrong_s": "the baddest"},
    {"base": "busy", "comp": "busier", "sup": "the busiest", "wrong_c": "more busy", "wrong_s": "busiest"},
    {"base": "comfortable", "comp": "more comfortable", "sup": "the most comfortable", "wrong_c": "comfortabler", "wrong_s": "comfortableest"},
    {"base": "expensive", "comp": "more expensive", "sup": "the most expensive", "wrong_c": "expensiver", "wrong_s": "the expensivest"},
    {"base": "cheap", "comp": "cheaper", "sup": "the cheapest", "wrong_c": "more cheap", "wrong_s": "cheapest"},
]

MODALS_ITEMS = [
    ("You ___ take an umbrella; the sky looks very dark. (порада)", "should", ["should", "mustn't", "have", "can to"], "Для дружньої поради використовується should + V1."),
    ("Entrance to the museum is free on Sundays, so you ___ buy a ticket.", "don't have to", ["mustn't", "don't have to", "shouldn't to", "can't"], "«Не обов'язково» (немає потреби) — це don't have to, а mustn't означає заборону!"),
    ("Visitors ___ touch the ancient paintings — it is strictly forbidden!", "mustn't", ["don't have to", "mustn't", "should", "needn't"], "Сувора заборона («не можна!») виражається через mustn't."),
    ("When she was six, she ___ already swim across the pool.", "could", ["can", "could", "must", "should"], "Вміння у минулому часі передається через could."),
    ("We ___ submit the final report by Friday — the deadline is strict.", "have to", ["have to", "must to", "should to", "can to"], "Зовнішній обов'язок — have to; після must/should/can частка to заборонена!"),
    ("You look exhausted; you ___ get some sleep tonight.", "should", ["should", "mustn't", "don't have to", "could to"], "Рекомендація / турботлива порада → should."),
    ("___ you speak any other foreign languages besides English?", "Can", ["Can", "Must to", "Should to", "Are"], "Питання про вміння в теперішньому часі → Can you...?"),
    ("He ___ wear a uniform at his new remote job, which he loves.", "doesn't have to", ["mustn't", "doesn't have to", "don't have to", "can't"], "Для he/she «не обов'язково» → doesn't have to."),
]

GERUND_INF_ITEMS = [
    ("She really enjoys ___ (listen) to podcasts during her morning walk.", "listening", ["listening", "to listen", "listen", "listened"], "Після дієслова enjoy завжди ставиться герундій (-ing)."),
    ("We decided ___ (move) to a brighter apartment near the park.", "to move", ["moving", "to move", "move", "moved"], "Після decide завжди використовується інфінітив із to (to move)."),
    ("I look forward to ___ (meet) your family next weekend.", "meeting", ["meet", "to meet", "meeting", "met"], "У виразі look forward to слово to — прийменник, тому після нього потрібен герундій (-ing)!"),
    ("He finally managed ___ (fix) the bug before the release.", "to fix", ["fixing", "to fix", "fix", "fixed"], "Після manage («вдалося») завжди йде інфінітив to + V1."),
    ("They suggested ___ (take) the scenic coastal route instead.", "taking", ["to take", "taking", "take", "took"], "Після suggest («пропонувати») вживається герундій (-ing)."),
    ("She promised ___ (call) me as soon as the plane landed.", "to call", ["calling", "to call", "call", "called"], "Після promise завжди ставиться to + V1."),
    ("Are you interested in ___ (learn) how to play the guitar?", "learning", ["learn", "to learn", "learning", "learned"], "Після будь-якого прийменника (in, at, of, about, without) завжди стоїть герундій (-ing)!"),
    ("He avoided ___ (answer) the difficult question during the interview.", "answering", ["to answer", "answering", "answer", "answered"], "Після avoid («уникати») завжди вживається герундій (-ing)."),
    ("It is important ___ (review) new words at spaced intervals.", "to review", ["reviewing", "to review", "review", "reviewed"], "Після прикметників у конструкції It is + adj завжди ставимо інфінітив (to review)."),
    ("Would you mind ___ (open) the window for a moment?", "opening", ["to open", "opening", "open", "opened"], "Після Would you mind завжди ставиться герундій (-ing)."),
]

PASSIVE_ITEMS = [
    ("Millions of cups of coffee ___ (drink) around the world every day.", "are drunk", ["are drunk", "is drunk", "are drank", "drink"], "Множина (millions) + Present Passive → are + V3 (drunk)."),
    ("This historic bridge ___ (build) more than a hundred years ago.", "was built", ["built", "was built", "were built", "is built"], "Однина (bridge) + Past Passive (ago) → was + V3 (built)."),
    ("The novel 'Pride and Prejudice' ___ (write) by Jane Austen.", "was written", ["wrote", "was wrote", "was written", "is written"], "Пасив у минулому часі: was + V3 (written)."),
    ("English ___ (speak) in more than sixty countries today.", "is spoken", ["speaks", "is spoke", "is spoken", "are spoken"], "Present Simple Passive для однини (English) → is + V3 (spoken)."),
    ("All orders ___ (deliver) within two working days next week.", "will be delivered", ["will deliver", "will be delivered", "are delivered", "were delivered"], "Future Simple Passive: will be + V3 (delivered)."),
    ("The broken laptop ___ (repair) by our technician yesterday.", "was repaired", ["repaired", "was repaired", "were repaired", "has repaired"], "Past Simple Passive (yesterday) → was + V3."),
    ("These fresh pastries ___ (bake) in the local bakery every morning.", "are baked", ["is baked", "are baked", "baked", "were baked"], "Множина (pastries) + регулярна дія → are + V3 (baked)."),
    ("The final decision ___ (not / make) yet.", "hasn't been made", ["didn't make", "hasn't been made", "isn't made", "wasn't make"], "Yet вказує на Present Perfect Passive → hasn't been + V3 (made)."),
]

RELATIVE_ITEMS = [
    ("That is the designer ___ created our new interface.", "who", ["who", "which", "whose", "where"], "Для людей у підрядному реченні використовуємо who (або that)."),
    ("The book ___ I borrowed from you was impossible to put down.", "which", ["who", "which", "whose", "where"], "Для предметів і речей використовуємо which (або that)."),
    ("She is the writer ___ novels have been translated into 40 languages.", "whose", ["who", "which", "whose", "that"], "Приналежність («чиї романи») передається через whose."),
    ("Lviv, ___ is famous for its coffee culture, attracts travelers year-round.", "which", ["that", "which", "who", "where"], "Після коми (non-defining clause) that ЗАБОРОНЕНО — лише which!"),
    ("This is the quiet café ___ we had our very first conversation.", "where", ["which", "who", "whose", "where"], "Для місця («де ми мали розмову») використовуємо where."),
    ("Anyone ___ finishes the challenge early will receive a bonus.", "who", ["which", "who", "whose", "where"], "Anyone стосується людини → who."),
    ("My colleague, ___ lives near the river, cycles to work every day.", "who", ["that", "which", "who", "whose"], "Для людини після коми (додаткова інформація) ставимо лише who."),
    ("Do you remember the day ___ we climbed that mountain?", "when", ["where", "when", "who", "whose"], "Для часу («день, коли...») використовуємо when."),
]

USED_TO_ITEMS = [
    ("I ___ (play) the violin when I was in elementary school, but I stopped.", "used to play", ["used to play", "am used to playing", "use to play", "used to playing"], "Звичка в минулому, якої вже немає → used to + V1."),
    ("She is ___ (wake) up at 6 a.m. because she has done it for years.", "used to waking", ["used to wake", "used to waking", "use to waking", "get used to wake"], "«Вона звикла» (стан зараз) → be used to + V-ing!"),
    ("Did you ___ (live) in Odesa before moving abroad?", "use to live", ["used to live", "use to live", "used to living", "use to living"], "Після Did закінчення -d зникає: Did you use to + V1?"),
    ("It took me a few weeks to ___ (drive) on the left side of the road.", "get used to driving", ["used to drive", "get used to driving", "get used to drive", "be used to drive"], "Процес звикання («звикнути до») → get used to + V-ing."),
    ("He didn't ___ (like) olives, but now he puts them on every pizza.", "use to like", ["used to like", "use to like", "used to liking", "was used to like"], "У запереченні з didn't пишемо use to (без -d) + V1."),
    ("They aren't ___ (work) night shifts yet, so they feel tired.", "used to working", ["used to work", "used to working", "use to work", "get used to work"], "«Ще не звикли» → aren't used to + V-ing."),
]

REPORTED_ITEMS = [
    ('Direct: "I am learning Spanish." → She said that she ___ Spanish.', "was learning", ["is learning", "was learning", "learns", "has learned"], "У непрямій мові після said відбувається зсув часу: Present Continuous → Past Continuous."),
    ('Direct: "I will call you tomorrow." → He promised that he ___ me the next day.', "would call", ["will call", "would call", "called", "calls"], "У непрямій мові will змінюється на would."),
    ('Direct: "Where do you live?" → She asked me where ___.', "I lived", ["did I live", "I lived", "do I live", "lived I"], "У непрямому питанні порядок слів ПРЯМИЙ (без did) + зсув у Past Simple!"),
    ('He ___ me that the meeting had been moved to Thursday.', "told", ["said", "told", "spoke", "talked"], "Коли одразу вказано адресата (me) без to — завжди використовуємо told!"),
    ('Direct: "I have finished the report." → She said she ___ the report.', "had finished", ["has finished", "had finished", "finished", "was finishing"], "Present Perfect у непрямій мові зсувається в Past Perfect (had + V3)."),
    ('Direct: "Can you help us?" → They asked if I ___ help them.', "could", ["can", "could", "will", "did"], "У непрямій мові can змінюється на could, а для yes/no-питання додається if/whether."),
    ('Direct: "I saw that film yesterday." → He said he ___ that film the day before.', "had seen", ["saw", "had seen", "has seen", "sees"], "Past Simple у непрямій мові зсувається в Past Perfect (had seen)."),
]

DEDUCTION_ITEMS = [
    ("The ground is soaking wet this morning. It ___ (rain) heavily last night!", "must have rained", ["must have rained", "can't have rained", "must rain", "should rain"], "Впевнений логічний висновок про минуле (95%) → must have + V3."),
    ("He ___ (steal) the keys — he was sitting right next to me the entire evening!", "can't have stolen", ["mustn't have stolen", "can't have stolen", "might have stolen", "can't steal"], "Логічна неможливість у минулому («точно не міг») → can't have + V3 (ніколи mustn't!)."),
    ("Anna isn't answering her phone. She ___ (be) in a meeting right now.", "might be", ["might be", "must have been", "can't have been", "must to be"], "Припущення 50% про теперішній момент → might / may / could + V1."),
    ("You have been working for 12 hours straight — you ___ (be) exhausted!", "must be", ["must be", "can't be", "must have", "might to be"], "Логічна впевненість про теперішній стан → must be."),
    ("I can't find my glasses anywhere. I ___ (leave) them at the office.", "might have left", ["might have left", "must leave", "can't leave", "mustn't have left"], "Можлива причина події в минулому → might have + V3."),
    ("That ___ (be) Mark over there — Mark is currently in Canada!", "can't be", ["mustn't be", "can't be", "must be", "couldn't have"], "Логічна неможливість зараз («це точно не може бути...») → can't be."),
]

INVERSION_WISH_ITEMS = [
    ("Never ___ such a breathtaking sunrise over the mountains!", "have I seen", ["I have seen", "have I seen", "did I saw", "I saw"], "Після негативного прислівника Never на початку речення обов'язкова інверсія: have + I + V3!"),
    ("Not only ___ the marathon, but she also set a new personal record.", "did she finish", ["she finished", "did she finish", "she did finish", "finished she"], "Після Not only на початку речення йде інверсія: did + subject + V1."),
    ("I wish I ___ (know) how to speak Japanese fluently right now.", "knew", ["know", "knew", "would know", "have known"], "Жаль про теперішнє після I wish завжди вимагає Past Simple (knew)."),
    ("If only we ___ (book) the tickets earlier — now they are sold out!", "had booked", ["booked", "had booked", "would book", "have booked"], "Жаль про минуле після If only / I wish вимагає Past Perfect (had + V3)."),
    ("Rarely ___ such a well-structured presentation from a first-year student.", "do we see", ["we see", "do we see", "we do see", "are we see"], "Після Rarely на початку речення використовуємо інверсію: do + we + see."),
    ("No sooner ___ the door than the phone started ringing.", "had I opened", ["I had opened", "had I opened", "did I opened", "I opened"], "Конструкція No sooner + had + Subject + V3 + than..."),
    ("I wish it ___ (not / rain) so hard today — we could go cycling.", "weren't raining", ["isn't raining", "weren't raining", "hasn't rained", "won't rain"], "Бажання про зміну поточної ситуації зараз → I wish + Past Continuous (weren't raining)."),
]


def _make_unique_options(correct: str, distractors: list[str]) -> list[str]:
    seen = {correct.lower().strip()}
    opts = [correct]
    for d in distractors:
        dc = str(d).strip()
        if dc and dc.lower() not in seen:
            seen.add(dc.lower())
            opts.append(dc)
        if len(opts) >= 4:
            break
    random.shuffle(opts)
    return opts


def _build_item(
    topic_id: str,
    fmt: str,
    prompt: str,
    answer: str,
    explanation: str,
    options: list[str] | None = None,
    accepted: list[str] | None = None,
    hint: str = "",
    bad_sentence: str = "",
    fixed_sentence: str = "",
) -> dict[str, Any]:
    topic = GRAMMAR_TOPICS_BY_ID.get(topic_id, {})
    item: dict[str, Any] = {
        "topic_id": topic_id,
        "topic_title": topic.get("title", topic_id),
        "cefr": topic.get("cefr", "B1"),
        "format": fmt,
        "prompt": prompt,
        "answer": answer,
        "accepted_answers": accepted or [answer],
        "explanation_uk": explanation,
        "hint": hint,
    }
    if options:
        item["options"] = options
    if bad_sentence:
        item["bad_sentence"] = bad_sentence
    if fixed_sentence:
        item["fixed_sentence"] = fixed_sentence
    return item


# ---------------- Procedural Topic Generators ----------------

def _gen_to_be(fmt: str) -> dict[str, Any]:
    subj = random.choice(SUBJECTS)
    comp = random.choice(TO_BE_COMPLEMENTS)
    ans = subj["be_p"]
    if fmt == "error_spot":
        wrong = "is" if ans != "is" else "are"
        bad = f"{subj['s']} {wrong} {comp}."
        fixed = f"{subj['s']} {ans} {comp}."
        return _build_item(
            "to_be", "error_spot",
            f"Знайди й виправ помилку в реченні:\n«{bad}»",
            ans,
            f"З підметом «{subj['s']}» вживається форма «{ans}», а не «{wrong}».",
            options=_make_unique_options(ans, [wrong, "am", "be"]),
            bad_sentence=bad, fixed_sentence=fixed,
        )
    if fmt == "transform":
        neg_ans = "am not" if ans == "am" else f"{ans} not"
        short_neg = "am not" if ans == "am" else ("isn't" if ans == "is" else "aren't")
        return _build_item(
            "to_be", "transform",
            f"Перетвори на заперечення (впиши лише форму to be + not):\n«{subj['s']} {ans} {comp}.» → {subj['s']} ___ {comp}.",
            short_neg,
            f"Для заперечення з to be додаємо not: {neg_ans} ({short_neg}).",
            accepted=[short_neg, neg_ans],
            hint="Напр.: isn't / aren't / am not",
        )
    prompt = f"{subj['s']} ___ {comp}."
    opts = _make_unique_options(ans, ["am", "is", "are", "be"])
    return _build_item(
        "to_be", fmt, prompt, ans,
        f"Підмет «{subj['s']}» вимагає форми «{ans}» у теперішньому часі.",
        options=opts if fmt == "choice" else None,
        hint="am / is / are",
    )


def _gen_present_simple(fmt: str) -> dict[str, Any]:
    subj = random.choice(SUBJECTS)
    verb = random.choice(VERBS)
    marker = random.choice(HABIT_MARKERS)
    correct = verb["v3s"] if subj["is_3sg"] else verb["v1"]
    wrong = verb["v1"] if subj["is_3sg"] else verb["v3s"]

    if fmt == "error_spot":
        if subj["is_3sg"]:
            bad = f"{subj['s']} don't {verb['v1']} {verb['obj']} {marker}."
            fixed = f"{subj['s']} doesn't {verb['v1']} {verb['obj']} {marker}."
            return _build_item(
                "present_simple", "error_spot",
                f"Знайди й виправ помилку:\n«{bad}»",
                f"doesn't {verb['v1']}",
                f"Для 3-ї особи однини ({subj['s']}) у запереченні Present Simple завжди ставимо doesn't + V1.",
                options=_make_unique_options(f"doesn't {verb['v1']}", [f"don't {verb['v1']}", f"doesn't {verb['v3s']}", f"isn't {verb['v1']}"]),
                bad_sentence=bad, fixed_sentence=fixed,
            )
        bad = f"{subj['s']} {wrong} {verb['obj']} {marker}."
        fixed = f"{subj['s']} {correct} {verb['obj']} {marker}."
        return _build_item(
            "present_simple", "error_spot",
            f"Знайди й виправ помилку:\n«{bad}»",
            correct,
            f"Із підметом «{subj['s']}» закінчення -s НЕ додається → {correct}.",
            options=_make_unique_options(correct, [wrong, verb["ving"], verb["v2"]]),
            bad_sentence=bad, fixed_sentence=fixed,
        )

    if fmt == "transform":
        neg_short = f"{subj['don']} {verb['v1']}"
        neg_full = f"{subj['do']} not {verb['v1']}"
        return _build_item(
            "present_simple", "transform",
            f"Зроби заперечення:\n«{subj['s']} {correct} {verb['obj']} {marker}.» → {subj['s']} ___ {verb['obj']} {marker}.",
            neg_short,
            f"Заперечення у Present Simple: {subj['don']} + V1 (без закінчення -s!).",
            accepted=[neg_short, neg_full],
            hint="don't / doesn't + дієслово",
        )

    prompt = f"{subj['s']} ___ ({verb['v1']}) {verb['obj']} {marker}."
    opts = _make_unique_options(correct, [wrong, f"{subj['be_p']} {verb['ving']}", verb["v2"]])
    why = (
        f"Маркер «{marker}» → Present Simple. Для «{subj['s']}» (3-тя особа однини) додаємо -s/-es → {correct}."
        if subj["is_3sg"]
        else f"Маркер «{marker}» → Present Simple. Для «{subj['s']}» вживаємо початкову форму → {correct}."
    )
    return _build_item("present_simple", fmt, prompt, correct, why, options=opts if fmt == "choice" else None, hint=verb["v1"])


def _gen_present_continuous(fmt: str) -> dict[str, Any]:
    subj = random.choice(SUBJECTS)
    verb = random.choice(VERBS)
    marker = random.choice(NOW_MARKERS)
    correct = f"{subj['be_p']} {verb['ving']}"

    if fmt == "error_spot":
        bad = f"{subj['s']} {verb['ving']} {verb['obj_sg']} {marker}."
        fixed = f"{subj['s']} {correct} {verb['obj_sg']} {marker}."
        return _build_item(
            "present_continuous", "error_spot",
            f"Чого бракує у реченні? Обери правильний варіант:\n«{bad}»",
            correct,
            f"У Present Continuous перед {verb['ving']} обов'язково потрібне допоміжне «{subj['be_p']}».",
            options=_make_unique_options(correct, [verb["ving"], verb["v3s"], f"{subj['be_p']} {verb['v1']}"]),
            bad_sentence=bad, fixed_sentence=fixed,
        )

    if fmt == "transform":
        neg_short = f"am not {verb['ving']}" if subj["be_p"] == "am" else f"{subj['be_p']}n't {verb['ving']}"
        neg_full = f"{subj['be_p']} not {verb['ving']}"
        return _build_item(
            "present_continuous", "transform",
            f"Зроби заперечення:\n«{subj['s']} {correct} {verb['obj_sg']} {marker}.» → {subj['s']} ___ {verb['obj_sg']} {marker}.",
            neg_short,
            f"Заперечення у Present Continuous: {neg_full} ({neg_short}).",
            accepted=[neg_short, neg_full],
            hint="am not / isn't / aren't + V-ing",
        )

    prompt = f"{subj['s']} ___ ({verb['v1']}) {verb['obj_sg']} {marker}."
    opts = _make_unique_options(correct, [verb["v3s"] if subj["is_3sg"] else verb["v1"], verb["ving"], f"{subj['be_past']} {verb['ving']}"])
    return _build_item(
        "present_continuous", fmt, prompt, correct,
        f"Маркер «{marker}» вказує на дію прямо зараз → Present Continuous: {correct}.",
        options=opts if fmt == "choice" else None,
        hint=f"be + {verb['ving']}",
    )


def _gen_past_simple(fmt: str) -> dict[str, Any]:
    subj = random.choice(SUBJECTS)
    verb = random.choice(VERBS)
    marker = random.choice(PAST_MARKERS)
    correct = verb["v2"]

    if fmt == "error_spot":
        bad = f"{subj['s']} didn't {verb['v2']} {verb['obj_sg']} {marker}."
        fixed = f"{subj['s']} didn't {verb['v1']} {verb['obj_sg']} {marker}."
        return _build_item(
            "past_simple", "error_spot",
            f"Знайди й виправ помилку:\n«{bad}»",
            f"didn't {verb['v1']}",
            f"Після didn't дієслово ЗАВЖДИ повертається у початкову форму V1 ({verb['v1']}), не V2 ({verb['v2']})!",
            options=_make_unique_options(f"didn't {verb['v1']}", [f"didn't {verb['v2']}", f"wasn't {verb['v1']}", f"don't {verb['v2']}"]),
            bad_sentence=bad, fixed_sentence=fixed,
        )

    if fmt == "transform":
        neg_s = f"didn't {verb['v1']}"
        neg_f = f"did not {verb['v1']}"
        return _build_item(
            "past_simple", "transform",
            f"Перетвори на заперечення:\n«{subj['s']} {correct} {verb['obj_sg']} {marker}.» → {subj['s']} ___ {verb['obj_sg']} {marker}.",
            neg_s,
            f"У запереченні Past Simple ставимо didn't + V1 ({neg_s}).",
            accepted=[neg_s, neg_f],
            hint="didn't + V1",
        )

    prompt = f"{subj['s']} ___ ({verb['v1']}) {verb['obj_sg']} {marker}."
    opts = _make_unique_options(correct, [verb["v1"], f"{subj['have']} {verb['v3']}", f"{subj['be_past']} {verb['ving']}"])
    return _build_item(
        "past_simple", fmt, prompt, correct,
        f"Точний час у минулому («{marker}») → Past Simple: 2-га форма дієслова ({verb['v1']} → {correct}).",
        options=opts if fmt == "choice" else None,
        hint=f"2-га форма від {verb['v1']}",
    )


def _gen_present_simple_vs_cont(fmt: str) -> dict[str, Any]:
    subj = random.choice(SUBJECTS)
    verb = random.choice(VERBS)
    use_cont = random.choice([True, False])
    if use_cont:
        marker = random.choice(NOW_MARKERS)
        ans = f"{subj['be_p']} {verb['ving']}"
        wrong = verb["v3s"] if subj["is_3sg"] else verb["v1"]
        why = f"Маркер «{marker}» означає дію зараз/тимчасово → Present Continuous ({ans})."
    else:
        marker = random.choice(HABIT_MARKERS)
        ans = verb["v3s"] if subj["is_3sg"] else verb["v1"]
        wrong = f"{subj['be_p']} {verb['ving']}"
        why = f"Маркер «{marker}» означає регулярну звичку → Present Simple ({ans})."

    if fmt == "error_spot":
        bad = f"{subj['s']} {wrong} {verb['obj']} {marker}."
        fixed = f"{subj['s']} {ans} {verb['obj']} {marker}."
        return _build_item(
            "present_simple_vs_continuous", "error_spot",
            f"Тут переплутано час. Обери правильну форму:\n«{bad}»",
            ans, why,
            options=_make_unique_options(ans, [wrong, verb["v2"], f"{subj['have']} {verb['v3']}"]),
            bad_sentence=bad, fixed_sentence=fixed,
        )

    prompt = f"{subj['s']} ___ ({verb['v1']}) {verb['obj']} {marker}."
    opts = _make_unique_options(ans, [wrong, verb["ving"], verb["v2"]])
    return _build_item("present_simple_vs_continuous", fmt if fmt != "transform" else "type_in", prompt, ans, why, options=opts if fmt == "choice" else None)


def _gen_future(fmt: str) -> dict[str, Any]:
    subj = random.choice(SUBJECTS)
    verb = random.choice(VERBS)
    is_plan = random.choice([True, False])
    if is_plan:
        ans = f"{subj['be_p']} going to {verb['v1']}"
        prompt = f"(Заздалегідь заплановано) {subj['s']} ___ ({verb['v1']}) {verb['obj_sg']} next weekend."
        why = f"Для заздалегідь прийнятого плану використовуємо be going to + V1 → {ans}."
        distractors = [f"will {verb['v1']}", f"going to {verb['v1']}", f"{subj['be_p']} going {verb['v1']}"]
    else:
        ans = f"will {verb['v1']}"
        prompt = f"(Спонтанна обіцянка) Don't worry, {subj['s'].lower() if subj['s'] != 'I' else 'I'} ___ ({verb['v1']}) {verb['obj_sg']} right away!"
        why = f"Спонтанне рішення / обіцянка в момент мовлення → will + V1 ({ans})."
        distractors = [f"will to {verb['v1']}", f"{subj['be_p']} going to {verb['v1']}", verb["v2"]]

    if fmt == "error_spot":
        bad = f"{subj['s']} will to {verb['v1']} {verb['obj_sg']} tomorrow."
        fixed = f"{subj['s']} will {verb['v1']} {verb['obj_sg']} tomorrow."
        return _build_item(
            "future_will_going_to", "error_spot",
            f"Виправ помилку в майбутньому часі:\n«{bad}»",
            f"will {verb['v1']}",
            "Після will НІКОЛИ не ставиться частка to → will + V1.",
            options=_make_unique_options(f"will {verb['v1']}", [f"will to {verb['v1']}", f"will {verb['ving']}", f"going to {verb['v1']}"]),
            bad_sentence=bad, fixed_sentence=fixed,
        )

    return _build_item(
        "future_will_going_to", fmt if fmt != "transform" else "type_in",
        prompt, ans, why,
        options=_make_unique_options(ans, distractors) if fmt == "choice" else None,
        hint="will + V1 / am-is-are going to + V1",
    )


def _gen_present_perfect(fmt: str) -> dict[str, Any]:
    subj = random.choice(SUBJECTS)
    verb = random.choice(VERBS)
    marker = random.choice(PERFECT_MARKERS)
    ans = f"{subj['have']} {marker} {verb['v3']}"

    if fmt == "transform":
        neg_s = f"{subj['have']}n't {verb['v3']}"
        neg_f = f"{subj['have']} not {verb['v3']}"
        return _build_item(
            "present_perfect", "transform",
            f"Перетвори на заперечення (додай yet у думці):\n«{subj['s']} {subj['have']} already {verb['v3']} {verb['obj_sg']}.» → {subj['s']} ___ {verb['obj_sg']} yet.",
            neg_s,
            f"Заперечення у Present Perfect: {neg_f} ({neg_s}) + V3.",
            accepted=[neg_s, neg_f],
            hint="haven't / hasn't + V3",
        )

    if fmt == "error_spot":
        wrong_aux = "have" if subj["have"] == "has" else "has"
        bad = f"{subj['s']} {wrong_aux} {marker} {verb['v3']} {verb['obj_sg']}."
        fixed = f"{subj['s']} {ans} {verb['obj_sg']}."
        return _build_item(
            "present_perfect", "error_spot",
            f"Знайди й виправ помилку:\n«{bad}»",
            ans,
            f"З підметом «{subj['s']}» у Present Perfect потрібне «{subj['have']}» + V3 ({verb['v3']}).",
            options=_make_unique_options(ans, [f"{wrong_aux} {marker} {verb['v3']}", f"{subj['have']} {marker} {verb['v1']}", f"{marker} {verb['v2']}"]),
            bad_sentence=bad, fixed_sentence=fixed,
        )

    prompt = f"{subj['s']} ___ ({marker} / {verb['v1']}) {verb['obj_sg']}."
    opts = _make_unique_options(ans, [f"{'have' if subj['have']=='has' else 'has'} {marker} {verb['v3']}", f"{subj['have']} {marker} {verb['v1']}", f"{marker} {verb['v2']}"])
    return _build_item(
        "present_perfect", fmt, prompt, ans,
        f"Маркер «{marker}» → Present Perfect: {subj['have']} + {marker} + V3 ({verb['v3']}).",
        options=opts if fmt == "choice" else None,
        hint=f"have/has + {marker} + V3",
    )


def _gen_perf_vs_past(fmt: str) -> dict[str, Any]:
    subj = random.choice(SUBJECTS)
    verb = random.choice(VERBS)
    use_past = random.choice([True, False])
    if use_past:
        marker = random.choice(PAST_MARKERS)
        ans = verb["v2"]
        wrong = f"{subj['have']} {verb['v3']}"
        prompt = f"{subj['s']} ___ ({verb['v1']}) {verb['obj_sg']} {marker}."
        why = f"Є завершений точний час у минулому («{marker}») → ЗАВЖДИ Past Simple ({ans}), НЕ Present Perfect!"
    else:
        ans = f"{subj['have']} already {verb['v3']}"
        wrong = f"already {verb['v2']}"
        prompt = f"{subj['s']} ___ (already / {verb['v1']}) {verb['obj_sg']} this week."
        why = f"Період ще триває (this week) + already → Present Perfect ({ans})."

    if fmt == "error_spot":
        bad = f"{subj['s']} {wrong} {verb['obj_sg']} {marker if use_past else 'this week'}."
        fixed = f"{subj['s']} {ans} {verb['obj_sg']} {marker if use_past else 'this week'}."
        return _build_item(
            "present_perfect_vs_past_simple", "error_spot",
            f"Виправ типову помилку у виборі часу:\n«{bad}»",
            ans, why,
            options=_make_unique_options(ans, [wrong, verb["v1"], f"did {verb['v1']}"]),
            bad_sentence=bad, fixed_sentence=fixed,
        )

    opts = _make_unique_options(ans, [wrong, verb["v1"], f"was {verb['ving']}"])
    return _build_item("present_perfect_vs_past_simple", fmt if fmt != "transform" else "type_in", prompt, ans, why, options=opts if fmt == "choice" else None)


def _gen_past_cont_vs_simple(fmt: str) -> dict[str, Any]:
    subj = random.choice(SUBJECTS)
    verb = random.choice(VERBS)
    ask_bg = random.choice([True, False])
    if ask_bg:
        ans = f"{subj['be_past']} {verb['ving']}"
        prompt = f"While {subj['s'].lower() if subj['s'] != 'I' else 'I'} ___ ({verb['v1']}) {verb['obj_sg']}, the phone suddenly rang."
        why = f"Після While описуємо довгу фонову дію в минулому → Past Continuous ({ans})."
        distractors = [verb["v2"], f"{subj['be_p']} {verb['ving']}", f"had {verb['v3']}"]
    else:
        ans = verb["v2"]
        prompt = f"I was walking home when {subj['s'].lower() if subj['s'] != 'I' else 'I'} suddenly ___ ({verb['v1']}) {verb['obj_sg']}."
        why = f"Раптова коротка дія, що перериває фон (when ... suddenly) → Past Simple ({ans})."
        distractors = [f"{subj['be_past']} {verb['ving']}", verb["v1"], f"{subj['have']} {verb['v3']}"]

    return _build_item(
        "past_continuous_vs_simple",
        "choice" if fmt in ("error_spot", "transform") else fmt,
        prompt, ans, why,
        options=_make_unique_options(ans, distractors) if fmt != "type_in" else None,
        hint="was/were + V-ing або V2",
    )


def _gen_cond_0_1(fmt: str) -> dict[str, Any]:
    subj = random.choice(SUBJECTS)
    verb = random.choice(VERBS)
    if_part = random.choice([True, False])
    if if_part:
        ans = verb["v3s"] if subj["is_3sg"] else verb["v1"]
        prompt = f"If {subj['s'].lower() if subj['s'] != 'I' else 'I'} ___ ({verb['v1']}) {verb['obj']} every day, we will succeed quickly."
        why = f"Залізне правило 1st Conditional: у частині з IF ніколи не ставимо will — лише Present Simple ({ans})!"
        distractors = [f"will {verb['v1']}", verb["v2"], f"would {verb['v1']}"]
    else:
        ans = f"will {verb['v1']}"
        prompt = f"If the weather is sunny tomorrow, {subj['s'].lower() if subj['s'] != 'I' else 'I'} ___ ({verb['v1']}) {verb['obj_sg']}."
        why = f"У головній частині 1st Conditional (реальна умова в майбутньому) ставимо will + V1 ({ans})."
        distractors = [f"would {verb['v1']}", verb["v2"], verb["v1"]]

    if fmt == "error_spot":
        bad = f"If {subj['s'].lower() if subj['s'] != 'I' else 'I'} will {verb['v1']} hard, everything will go smoothly."
        good_v = verb["v3s"] if subj["is_3sg"] else verb["v1"]
        fixed = f"If {subj['s'].lower() if subj['s'] != 'I' else 'I'} {good_v} hard, everything will go smoothly."
        return _build_item(
            "conditionals_0_1", "error_spot",
            f"Знайди й виправ помилку в умовному реченні:\n«{bad}»",
            good_v,
            f"Після if у 1st Conditional не ставимо will — потрібен Present Simple ({good_v})!",
            options=_make_unique_options(good_v, [f"will {verb['v1']}", verb["v2"], f"would {verb['v1']}"]),
            bad_sentence=bad, fixed_sentence=fixed,
        )

    return _build_item(
        "conditionals_0_1", fmt if fmt != "transform" else "type_in",
        prompt, ans, why,
        options=_make_unique_options(ans, distractors) if fmt == "choice" else None,
    )


def _gen_past_perfect(fmt: str) -> dict[str, Any]:
    subj = random.choice(SUBJECTS)
    verb = random.choice(VERBS)
    ans = f"had already {verb['v3']}"
    prompt = f"By the time we arrived, {subj['s'].lower() if subj['s'] != 'I' else 'I'} ___ (already / {verb['v1']}) {verb['obj_sg']}."
    why = f"Дія відбулася РАНІШЕ за іншу подію в минулому (By the time we arrived) → Past Perfect: {ans}."
    opts = _make_unique_options(ans, [f"{subj['have']} already {verb['v3']}", f"already {verb['v2']}", f"had already {verb['v1']}"])
    return _build_item(
        "past_perfect", "type_in" if fmt == "transform" else ("choice" if fmt == "error_spot" else fmt),
        prompt, ans, why,
        options=opts if fmt != "type_in" else None,
        hint="had already + V3",
    )


def _gen_cond_2_3(fmt: str) -> dict[str, Any]:
    subj = random.choice(SUBJECTS)
    verb = random.choice(VERBS)
    is_third = random.choice([True, False])
    if is_third:
        ans = f"would have {verb['v3']}"
        prompt = f"If {subj['s'].lower() if subj['s'] != 'I' else 'I'} had known earlier, {subj['s'].lower() if subj['s'] != 'I' else 'I'} ___ ({verb['v1']}) {verb['obj_sg']}."
        why = f"3rd Conditional (минуле): If + Past Perfect → у головній частині would have + V3 ({ans})."
        distractors = [f"would {verb['v1']}", f"will have {verb['v3']}", f"had {verb['v3']}"]
    else:
        ans = f"would {verb['v1']}"
        prompt = f"If I had more free time now, I ___ ({verb['v1']}) {verb['obj']} every evening."
        why = f"2nd Conditional (уявне теперішнє): If + Past Simple → would + V1 ({ans})."
        distractors = [f"will {verb['v1']}", f"would have {verb['v3']}", verb["v2"]]

    if fmt == "error_spot":
        bad = f"If I would have more time, I would {verb['v1']} {verb['obj']}."
        fixed = f"If I had more time, I would {verb['v1']} {verb['obj']}."
        return _build_item(
            "conditionals_2_3", "error_spot",
            f"Знайди й виправ помилку в 2nd Conditional:\n«{bad}»",
            "had",
            "У частині з if НЕ ставиться would — там потрібен Past Simple (had)!",
            options=_make_unique_options("had", ["would have", "have", "will have"]),
            bad_sentence=bad, fixed_sentence=fixed,
        )

    return _build_item(
        "conditionals_2_3", fmt if fmt != "transform" else "type_in",
        prompt, ans, why,
        options=_make_unique_options(ans, distractors) if fmt == "choice" else None,
        hint="would + V1 / would have + V3",
    )


def _gen_comparatives(fmt: str) -> dict[str, Any]:
    adj = random.choice(ADJECTIVES)
    is_sup = random.choice([True, False])
    if is_sup:
        ans = adj["sup"]
        prompt = f"This method is ___ ({adj['base']}) way to remember vocabulary of all!"
        why = f"Найвищий ступінь порівняння (of all) від «{adj['base']}» → {ans} (обов'язково з артиклем the!)."
        distractors = [adj["comp"], adj["wrong_s"], adj["base"]]
    else:
        ans = adj["comp"]
        prompt = f"Practicing daily is much ___ ({adj['base']}) than cramming before an exam."
        why = f"Є слово than (порівняння двох речей) → вищий ступінь від «{adj['base']}» → {ans}."
        distractors = [adj["sup"], adj["wrong_c"], adj["base"]]

    if fmt == "error_spot":
        bad = f"This route is {adj['wrong_c']} than the old highway."
        fixed = f"This route is {adj['comp']} than the old highway."
        return _build_item(
            "comparatives_superlatives", "error_spot",
            f"Виправ помилку у ступені порівняння:\n«{bad}»",
            adj["comp"],
            f"Правильний вищий ступінь від «{adj['base']}» — «{adj['comp']}» (не «{adj['wrong_c']}»).",
            options=_make_unique_options(adj["comp"], [adj["wrong_c"], adj["sup"], adj["base"]]),
            bad_sentence=bad, fixed_sentence=fixed,
        )

    return _build_item(
        "comparatives_superlatives", fmt if fmt != "transform" else "type_in",
        prompt, ans, why,
        options=_make_unique_options(ans, distractors) if fmt == "choice" else None,
        hint=f"форма від {adj['base']}",
    )


def _gen_from_bank(topic_id: str, bank: list[tuple[str, str, list[str], str]], fmt: str) -> dict[str, Any]:
    prompt, ans, opts, why = random.choice(bank)
    use_fmt = "type_in" if fmt in ("type_in", "transform") and ans != "—" else "choice"
    return _build_item(
        topic_id, use_fmt, prompt, ans, why,
        options=_make_unique_options(ans, opts) if use_fmt == "choice" else None,
    )


TOPIC_GENERATORS = {
    "to_be": _gen_to_be,
    "present_simple": _gen_present_simple,
    "present_continuous": _gen_present_continuous,
    "articles_basic": lambda f: _gen_from_bank("articles_basic", ARTICLE_ITEMS, f),
    "prepositions_time_place": lambda f: _gen_from_bank("prepositions_time_place", PREP_ITEMS, f),
    "past_simple": _gen_past_simple,
    "present_simple_vs_continuous": _gen_present_simple_vs_cont,
    "future_will_going_to": _gen_future,
    "countable_quantifiers": lambda f: _gen_from_bank("countable_quantifiers", QUANTIFIER_ITEMS, f),
    "comparatives_superlatives": _gen_comparatives,
    "modals_basic": lambda f: _gen_from_bank("modals_basic", MODALS_ITEMS, f),
    "present_perfect": _gen_present_perfect,
    "present_perfect_vs_past_simple": _gen_perf_vs_past,
    "past_continuous_vs_simple": _gen_past_cont_vs_simple,
    "conditionals_0_1": _gen_cond_0_1,
    "passive_voice": lambda f: _gen_from_bank("passive_voice", PASSIVE_ITEMS, f),
    "gerund_vs_infinitive": lambda f: _gen_from_bank("gerund_vs_infinitive", GERUND_INF_ITEMS, f),
    "past_perfect": _gen_past_perfect,
    "conditionals_2_3": _gen_cond_2_3,
    "reported_speech": lambda f: _gen_from_bank("reported_speech", REPORTED_ITEMS, f),
    "relative_clauses": lambda f: _gen_from_bank("relative_clauses", RELATIVE_ITEMS, f),
    "used_to": lambda f: _gen_from_bank("used_to", USED_TO_ITEMS, f),
    "modals_deduction": lambda f: _gen_from_bank("modals_deduction", DEDUCTION_ITEMS, f),
    "inversion_wishes": lambda f: _gen_from_bank("inversion_wishes", INVERSION_WISH_ITEMS, f),
}

from backend.grammar_advanced_pack import EXTRA_GRAMMAR_BANKS

for _extra_tid, _extra_bank in EXTRA_GRAMMAR_BANKS.items():
    TOPIC_GENERATORS[_extra_tid] = (lambda _t, _b: lambda f: _gen_from_bank(_t, _b, f))(_extra_tid, _extra_bank)


def generate_exercises(topic_id: str, count: int = 8, mode: str = "mixed", cefr: str = "") -> list[dict[str, Any]]:
    """Generates `count` deduplicated procedural exercises for a topic, a CEFR level, or mixed all."""
    n = max(3, min(20, int(count or 8)))
    if topic_id in TOPIC_GENERATORS:
        topic_pool = [topic_id]
    elif cefr and cefr.upper() in ("A1", "A2", "B1", "B2", "C1"):
        topic_pool = [t["id"] for t in GRAMMAR_TOPICS if t["cefr"] == cefr.upper()]
    else:
        topic_pool = list(TOPIC_GENERATORS.keys())

    if mode in ("choice", "type_in", "error_spot", "transform"):
        fmt_cycle = [mode]
    else:
        fmt_cycle = ["choice", "choice", "type_in", "error_spot", "choice", "transform", "type_in", "choice"]

    out: list[dict[str, Any]] = []
    seen_prompts: set[str] = set()
    attempts = 0

    while len(out) < n and attempts < n * 12:
        attempts += 1
        tid = random.choice(topic_pool)
        fmt = fmt_cycle[len(out) % len(fmt_cycle)]
        item = TOPIC_GENERATORS[tid](fmt)
        key = item["prompt"].lower().strip()
        if key in seen_prompts:
            continue
        seen_prompts.add(key)
        item["idx"] = len(out)
        out.append(item)

    return out


def normalize_grammar_answer(text: str) -> str:
    """Lenient normalization for comparing typed grammar answers (handles contractions & spaces)."""
    s = re.sub(r"\s+", " ", (text or "").strip().lower())
    s = s.replace("’", "'").replace("`", "'")
    replacements = [
        ("do not", "don't"),
        ("does not", "doesn't"),
        ("did not", "didn't"),
        ("is not", "isn't"),
        ("are not", "aren't"),
        ("was not", "wasn't"),
        ("were not", "weren't"),
        ("have not", "haven't"),
        ("has not", "hasn't"),
        ("had not", "hadn't"),
        ("will not", "won't"),
        ("would not", "wouldn't"),
        ("cannot", "can't"),
        ("can not", "can't"),
        ("must not", "mustn't"),
        ("should not", "shouldn't"),
    ]
    for full, short in replacements:
        s = re.sub(rf"\b{re.escape(full)}\b", short, s)
    return s.strip(" .,!?")
