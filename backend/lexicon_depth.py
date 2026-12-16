"""Language Depth Engine: Collocations, Phrasal Verbs, Ukrainian False Friends & Word Families / Synonym Nuances."""

from __future__ import annotations

import random
import re
from typing import Any

from backend.ai_service import AIService
from backend.database import Database


# 1. CURATED COLLOCATIONS (High-value natural pairings where learners make literal L1 mistakes)
COLLOCATIONS: list[dict[str, Any]] = [
    {"phrase": "make a decision", "wrong": "do a decision", "uk": "прийняти рішення", "group": "make vs do", "cefr": "A2", "example": "It took us a week to make a final decision.", "tip": "З рішеннями, помилками та планами завжди вживаємо MAKE."},
    {"phrase": "do homework", "wrong": "make homework", "uk": "робити домашнє завдання", "group": "make vs do", "cefr": "A1", "example": "I always do my homework right after dinner.", "tip": "DO вживається для рутинних задач, роботи та обов'язків."},
    {"phrase": "make a mistake", "wrong": "do a mistake", "uk": "зробити помилку", "group": "make vs do", "cefr": "A2", "example": "Don't be afraid to make a mistake when speaking.", "tip": "Помилки «створюються» → make a mistake."},
    {"phrase": "do a favor", "wrong": "make a favor", "uk": "зробити послугу", "group": "make vs do", "cefr": "B1", "example": "Could you do me a huge favor and check this email?", "tip": "Сталий вираз: do someone a favor."},
    {"phrase": "make progress", "wrong": "do progress", "uk": "досягати прогресу", "group": "make vs do", "cefr": "B1", "example": "You're making remarkable progress in English!", "tip": "Прогрес, зусилля (make an effort) та вибір (make a choice) — через MAKE."},
    {"phrase": "make an effort", "wrong": "do an effort", "uk": "докласти зусиль", "group": "make vs do", "cefr": "B1", "example": "She made a real effort to remember everyone's name.", "tip": "Дослівно «докласти зусиль» = make an effort."},
    {"phrase": "do research", "wrong": "make research", "uk": "проводити дослідження", "group": "make vs do", "cefr": "B1", "example": "We need to do some research before buying a laptop.", "tip": "Research — незлічуваний іменник, завжди з DO."},
    {"phrase": "make a compromise", "wrong": "do a compromise", "uk": "піти на компроміс", "group": "make vs do", "cefr": "B2", "example": "Both sides had to make a compromise to close the deal.", "tip": "Також природно: reach a compromise."},
    {"phrase": "heavy rain", "wrong": "strong rain", "uk": "сильний дощ / злива", "group": "Adjective + Noun", "cefr": "A2", "example": "The match was delayed because of heavy rain.", "tip": "Про дощ, сніг, трафік і туман англійською кажуть HEAVY (важкий), а не strong!"},
    {"phrase": "heavy traffic", "wrong": "big traffic", "uk": "сильний затор / щільний рух", "group": "Adjective + Noun", "cefr": "B1", "example": "Sorry I'm late — we got stuck in heavy traffic.", "tip": "Щільний рух на дорогах = heavy traffic."},
    {"phrase": "strong coffee", "wrong": "heavy coffee", "uk": "міцна кава", "group": "Adjective + Noun", "cefr": "A2", "example": "I need a cup of strong coffee to wake up.", "tip": "Міцний напій, сильний вітер (strong wind) та сильний акцент (strong accent) — STRONG."},
    {"phrase": "strong accent", "wrong": "hard accent", "uk": "сильний акцент", "group": "Adjective + Noun", "cefr": "B1", "example": "He spoke with a strong Scottish accent.", "tip": "Про акцент, запах чи аргумент кажуть strong (або thick accent)."},
    {"phrase": "fast food", "wrong": "quick food", "uk": "фастфуд", "group": "Adjective + Noun", "cefr": "A2", "example": "I'm trying to eat less fast food this month.", "tip": "Fast food, fast train, але quick shower, quick meal!"},
    {"phrase": "quick meal", "wrong": "fast meal", "uk": "швидкий перекус / обід", "group": "Adjective + Noun", "cefr": "B1", "example": "Let's grab a quick meal before the movie starts.", "tip": "Коротка дія за часом: quick meal, quick glance, quick shower."},
    {"phrase": "deeply sorry", "wrong": "strongly sorry", "uk": "щиро шкодую", "group": "Adverb + Adjective", "cefr": "B2", "example": "I am deeply sorry for the misunderstanding.", "tip": "Для глибоких емоцій: deeply sorry, deeply grateful, deeply concerned."},
    {"phrase": "bitterly disappointed", "wrong": "strongly disappointed", "uk": "гірко розчарований", "group": "Adverb + Adjective", "cefr": "B2", "example": "Fans were bitterly disappointed by the final episode.", "tip": "Сталий підсилювач до disappointed / cold / regret."},
    {"phrase": "take a photo", "wrong": "make a photo", "uk": "зробити фото", "group": "take / have / pay", "cefr": "A1", "example": "Could you take a photo of us by the fountain?", "tip": "В англійській фото завжди «беруть» → take a photo / picture!"},
    {"phrase": "take a risk", "wrong": "make a risk", "uk": "ризикнути", "group": "take / have / pay", "cefr": "B1", "example": "Sometimes you have to take a risk to grow.", "tip": "Take a risk, take a break, take a chance, take notes."},
    {"phrase": "pay attention", "wrong": "give attention", "uk": "звертати увагу", "group": "take / have / pay", "cefr": "A2", "example": "Please pay close attention to the pronunciation.", "tip": "Сталий вираз: pay attention TO something."},
    {"phrase": "keep a promise", "wrong": "hold a promise", "uk": "дотриматися обіцянки", "group": "Verbs + Nouns", "cefr": "B1", "example": "He always keeps his promises, no matter what.", "tip": "Обіцянку тримають через KEEP (а порушують через BREAK a promise)."},
    {"phrase": "catch a cold", "wrong": "take a cold", "uk": "підхопити застуду", "group": "Verbs + Nouns", "cefr": "A2", "example": "Put on a scarf or you'll catch a cold!", "tip": "Застуду «ловлять» → catch a cold / catch the flu."},
    {"phrase": "miss an opportunity", "wrong": "lose an opportunity", "uk": "втратити нагоду / можливість", "group": "Verbs + Nouns", "cefr": "B1", "example": "I didn't want to miss the opportunity to study abroad.", "tip": "Нагоду, потяг і шанс — MISS (а не lose)."},
    {"phrase": "meet a deadline", "wrong": "close a deadline", "uk": "вкластися в дедлайн", "group": "Business & Work", "cefr": "B2", "example": "We worked late to meet the Friday deadline.", "tip": "Дедлайни «зустрічають» → meet a deadline / miss a deadline."},
    {"phrase": "reach an agreement", "wrong": "come to agreement", "uk": "дійти згоди", "group": "Business & Work", "cefr": "B2", "example": "After two hours of talks, they reached an agreement.", "tip": "Сильна ділова колокація: reach an agreement / reach a conclusion."},
    {"phrase": "run a business", "wrong": "lead a business", "uk": "вести бізнес", "group": "Business & Work", "cefr": "B1", "example": "Running a small coffee shop takes endless energy.", "tip": "Керувати компанією/бізнесом = run a business / run a company."},
    {"phrase": "raise awareness", "wrong": "lift awareness", "uk": "підвищувати обізнаність", "group": "Business & Work", "cefr": "B2", "example": "The campaign aims to raise awareness about mental health.", "tip": "Сталий вираз рівня B2–C1: raise awareness, raise a question, raise funds."},
    {"phrase": "commit a crime", "wrong": "make a crime", "uk": "скоїти злочин", "group": "Formal & News", "cefr": "B2", "example": "He denied committing the crime.", "tip": "Злочин скоюють тільки через COMMIT."},
    {"phrase": "break the ice", "wrong": "crush the ice", "uk": "розтопити лід (зняти напругу)", "group": "Idiomatic", "cefr": "B1", "example": "A quick joke helped break the ice at the meeting.", "tip": "Ідіоматична колокація для початку невимушеної розмови."},
    {"phrase": "save time", "wrong": "economy time", "uk": "зекономити час", "group": "Everyday", "cefr": "A2", "example": "Taking the subway will save us at least twenty minutes.", "tip": "Економити час/гроші/енергію = save time / save money."},
    {"phrase": "spend time", "wrong": "pass time with", "uk": "проводити час", "group": "Everyday", "cefr": "A2", "example": "I love spending quiet weekends with my family.", "tip": "Проводити час (і витрачати гроші) = spend time + V-ing."},
    {"phrase": "tell the truth", "wrong": "say the truth", "uk": "казати правду", "group": "say vs tell", "cefr": "A2", "example": "To tell the truth, I haven't finished the book yet.", "tip": "Tell the truth, tell a lie, tell a story, tell a joke — завжди TELL!"},
    {"phrase": "utterly exhausted", "wrong": "very much exhausted", "uk": "повністю виснажений", "group": "Adverb + Adjective", "cefr": "C1", "example": "After the 12-hour flight, we were utterly exhausted.", "tip": "З крайніми прикметниками (exhausted, amazed, furious) вживаємо utterly / completely, НЕ very!"},
    {"phrase": "vivid memory", "wrong": "bright memory", "uk": "яскравий спогад", "group": "Adjective + Noun", "cefr": "B2", "example": "I still have a vivid memory of my first day in London.", "tip": "Живий, яскравий спогад або уява = vivid memory / vivid imagination."},
    {"phrase": "narrow escape", "wrong": "close escape", "uk": "щасливий порятунок (на волосину)", "group": "Adjective + Noun", "cefr": "C1", "example": "The hiker had a narrow escape during the sudden storm.", "tip": "Ледве уникнути біди = have a narrow escape."},
    {"phrase": "pose a threat", "wrong": "make a threat to", "uk": "становити загрозу", "group": "Formal & News", "cefr": "C1", "example": "Cyberattacks pose a serious threat to small businesses.", "tip": "Становити загрозу/ризик/виклик = pose a threat / risk / challenge."},
    {"phrase": "draw a conclusion", "wrong": "make conclusion", "uk": "зробити висновок", "group": "Academic", "cefr": "B2", "example": "It's too early to draw a final conclusion from this data.", "tip": "Академічна колокація: draw a conclusion / jump to conclusions."},
]


# 2. CURATED PHRASAL VERBS (Grouped by base verb)
PHRASAL_VERBS: list[dict[str, Any]] = [
    {"verb": "figure out", "base": "figure", "uk": "розібратися, зрозуміти, знайти рішення", "cefr": "B1", "example": "We finally figured out why the server was slow."},
    {"verb": "find out", "base": "find", "uk": "дізнатися, з'ясувати факт", "cefr": "A2", "example": "I just found out that the concert is sold out."},
    {"verb": "put off", "base": "put", "uk": "відкладати на потім (прокрастинувати)", "cefr": "B1", "example": "Stop putting off that dentist appointment!"},
    {"verb": "put up with", "base": "put", "uk": "миритися з чимось, терпіти", "cefr": "B2", "example": "I can't put up with the construction noise anymore."},
    {"verb": "put on", "base": "put", "uk": "одягати / вмикати музику", "cefr": "A2", "example": "Put on a warm jacket — it's freezing outside."},
    {"verb": "get over", "base": "get", "uk": "одужати / пережити, оговтатися від чогось", "cefr": "B1", "example": "It took him two weeks to get over the flu."},
    {"verb": "get along with", "base": "get", "uk": "ладнати з кимось", "cefr": "B1", "example": "Do you get along well with your new colleagues?"},
    {"verb": "get rid of", "base": "get", "uk": "позбутися чогось", "cefr": "B1", "example": "Let's get rid of these old boxes in the hallway."},
    {"verb": "get away with", "base": "get", "uk": "вийти сухим із води, уникнути покарання", "cefr": "B2", "example": "He thought he could get away with skipping the test."},
    {"verb": "take off", "base": "take", "uk": "знімати одяг / злітати (літак) / стрімко зрости", "cefr": "A2", "example": "Her small design channel really took off this year!"},
    {"verb": "take up", "base": "take", "uk": "зайнятися новим хобі / займати місце чи час", "cefr": "B1", "example": "I decided to take up swimming to clear my mind."},
    {"verb": "take over", "base": "take", "uk": "перебрати керування / поглинути компанію", "cefr": "B2", "example": "She will take over the project while Alex is away."},
    {"verb": "run into", "base": "run", "uk": "випадково зустріти когось / зіткнутися з проблемою", "cefr": "B1", "example": "Guess who I ran into at the coffee shop today!"},
    {"verb": "run out of", "base": "run", "uk": "закінчитися (про запаси, час, гроші)", "cefr": "B1", "example": "We ran out of milk, so I'll grab some on my way home."},
    {"verb": "look forward to", "base": "look", "uk": "з нетерпінням чекати на (+ V-ing)", "cefr": "B1", "example": "I'm really looking forward to our summer road trip."},
    {"verb": "look up", "base": "look", "uk": "шукати інформацію в словнику / покращуватися", "cefr": "A2", "example": "If you don't know a word, look it up in LexiQuest."},
    {"verb": "look after", "base": "look", "uk": "доглядати за кимось/чимось", "cefr": "A2", "example": "Could you look after my plants for three days?"},
    {"verb": "look up to", "base": "look", "uk": "поважати, брати приклад із когось", "cefr": "B2", "example": "I've always looked up to my older brother."},
    {"verb": "turn down", "base": "turn", "uk": "відхилити пропозицію / зменшити гучність", "cefr": "B1", "example": "She turned down the job offer because of the long commute."},
    {"verb": "turn out", "base": "turn", "uk": "виявитися (в результаті)", "cefr": "B1", "example": "The movie turned out to be much funnier than I expected."},
    {"verb": "turn up", "base": "turn", "uk": "з'явитися несподівано / додати гучності", "cefr": "B1", "example": "My lost keys finally turned up under the couch."},
    {"verb": "come up with", "base": "come", "uk": "придумати ідею / план / виправдання", "cefr": "B1", "example": "We need to come up with a catchy name for the app."},
    {"verb": "come across", "base": "come", "uk": "випадково натрапити на щось / справляти враження", "cefr": "B2", "example": "I came across an amazing idiom while reading Sherlock Holmes."},
    {"verb": "bring up", "base": "bring", "uk": "підняти тему в розмові / виховувати дитину", "cefr": "B1", "example": "I didn't want to bring up work during dinner."},
    {"verb": "bring about", "base": "bring", "uk": "спричинити, викликати зміни", "cefr": "C1", "example": "Consistent daily habits bring about massive change."},
    {"verb": "break down", "base": "break", "uk": "зламатися (авто) / розбити на прості частини", "cefr": "B1", "example": "Let's break this big goal down into tiny daily steps."},
    {"verb": "break through", "base": "break", "uk": "прорватися крізь бар'єр / досягти прориву", "cefr": "B2", "example": "After months of listening, she broke through the language barrier."},
    {"verb": "give up", "base": "give", "uk": "здатися / кинути звичку", "cefr": "A2", "example": "Never give up right before things start clicking!"},
    {"verb": "give in", "base": "give", "uk": "поступитися під тиском", "cefr": "B2", "example": "After hours of negotiation, they finally gave in."},
    {"verb": "carry on", "base": "carry", "uk": "продовжувати попри перешкоди", "cefr": "B1", "example": "Don't stop on my account — please carry on!"},
    {"verb": "carry out", "base": "carry", "uk": "виконати, провести (дослідження, план)", "cefr": "B2", "example": "Scientists carried out a detailed study on memory."},
    {"verb": "end up", "base": "end", "uk": "врешті-решт опинитися / закінчити чимось", "cefr": "B1", "example": "We got lost and ended up discovering the best café in town."},
    {"verb": "set up", "base": "set", "uk": "налаштувати / заснувати компанію / організувати", "cefr": "B1", "example": "It only takes two minutes to set up the extension."},
    {"verb": "catch up with", "base": "catch", "uk": "наздогнати / поспілкуватися після паузи", "cefr": "B1", "example": "Let's grab coffee soon and catch up!"},
    {"verb": "make up", "base": "make", "uk": "вигадати історію / помиритися / становити частку", "cefr": "B1", "example": "Did you just make that story up on the spot?"},
    {"verb": "work out", "base": "work", "uk": "тренуватися в залі / скластися вдало / розв'язати", "cefr": "B1", "example": "Don't stress — everything will work out in the end."},
]


# 3. UKRAINIAN FALSE FRIENDS ("Фальшиві друзі перекладача")
FALSE_FRIENDS: list[dict[str, Any]] = [
    {"word": "actually", "real_uk": "насправді, фактично", "trap_uk": "актуально (правильно: relevant / up-to-date)", "cefr": "A2", "example": "Actually, I've never been to Italy before."},
    {"word": "sympathetic", "real_uk": "співчутливий, чуйний", "trap_uk": "симпатичний (правильно: attractive / nice / charming)", "cefr": "B2", "example": "She was very sympathetic when she heard about my bad day."},
    {"word": "fabric", "real_uk": "тканина, матерія", "trap_uk": "фабрика (правильно: factory / plant)", "cefr": "B1", "example": "This coat is made of soft, waterproof fabric."},
    {"word": "magazine", "real_uk": "журнал", "trap_uk": "магазин (правильно: shop / store)", "cefr": "A2", "example": "I bought a science magazine to read on the train."},
    {"word": "accurate", "real_uk": "точний, достовірний", "trap_uk": "акуратний / охайний (правильно: neat / tidy)", "cefr": "B1", "example": "Is this weather forecast accurate?"},
    {"word": "sensible", "real_uk": "розважливий, розумний, практичний", "trap_uk": "чутливий (правильно: sensitive!)", "cefr": "B2", "example": "Bringing a raincoat to London is a very sensible idea."},
    {"word": "eventually", "real_uk": "врешті-решт, зрештою (100% сталось)", "trap_uk": "евентуально / можливо (правильно: possibly / potentially)", "cefr": "B1", "example": "After five tries, we eventually solved the puzzle."},
    {"word": "decade", "real_uk": "десятиліття (10 років)", "trap_uk": "декада / 10 днів (правильно: ten days)", "cefr": "B1", "example": "Technology has transformed over the last decade."},
    {"word": "intelligent", "real_uk": "розумний, кмітливий", "trap_uk": "інтелігентний / вихований (правильно: well-mannered / cultured)", "cefr": "B1", "example": "Dolphins are remarkably intelligent animals."},
    {"word": "pretend", "real_uk": "прикидатися, вдавати", "trap_uk": "претендувати (правильно: claim / apply for / aspire to)", "cefr": "B1", "example": "He pretended to be asleep when his alarm rang."},
    {"word": "complexion", "real_uk": "колір і стан шкіри обличчя", "trap_uk": "комплекція тіла (правильно: build / physique)", "cefr": "C1", "example": "Drinking enough water gave her a healthy complexion."},
    {"word": "clay", "real_uk": "глина", "trap_uk": "клей (правильно: glue)", "cefr": "B1", "example": "The artist sculpted a vase out of wet clay."},
    {"word": "data", "real_uk": "дані, інформація", "trap_uk": "дата в календарі (правильно: date)", "cefr": "B1", "example": "We analyzed the data from 500 users."},
    {"word": "conductor", "real_uk": "диригент оркестру / провідник струму / кондуктор", "trap_uk": "Тільки кондуктор (у 90% випадків це ДИРИГЕНТ!)", "cefr": "B2", "example": "The conductor raised his baton and the symphony began."},
    {"word": "prospect", "real_uk": "перспектива, шанс на майбутнє", "trap_uk": "проспект / широка вулиця (правильно: avenue)", "cefr": "B2", "example": "I'm excited about the prospect of working abroad."},
    {"word": "novel", "real_uk": "роман (велика книга) / новаторський", "trap_uk": "новела / коротке оповідання (правильно: short story)", "cefr": "B1", "example": "She's reading a classic Victorian novel."},
    {"word": "cabinet", "real_uk": "шафка з поличками / кабінет міністрів", "trap_uk": "робочий кабінет (правильно: office / study)", "cefr": "B1", "example": "The coffee mugs are in the top kitchen cabinet."},
    {"word": "compositor", "real_uk": "набірник тексту / спеціаліст VFX-композитингу", "trap_uk": "композитор музики (правильно: composer!)", "cefr": "C1", "example": "Mozart is one of the greatest composers (NOT compositors)."},
    {"word": "genial", "real_uk": "привітний, добродушний", "trap_uk": "геніальний (правильно: brilliant / genius)", "cefr": "C1", "example": "Our host was a warm, genial man who made everyone laugh."},
    {"word": "list", "real_uk": "список, перелік", "trap_uk": "лист (правильно: letter або leaf для дерева)", "cefr": "A1", "example": "Make a shopping list before going to the market."},
    {"word": "mark", "real_uk": "оцінка, позначка, пляма", "trap_uk": "поштова марка (правильно: stamp)", "cefr": "A2", "example": "She got the highest mark on the grammar exam."},
    {"word": "patron", "real_uk": "меценат, покровитель, постійний клієнт", "trap_uk": "патрон (правильно: bullet / cartridge)", "cefr": "B2", "example": "He has been a loyal patron of this theater for years."},
    {"word": "receipt", "real_uk": "чек із магазину, квитанція", "trap_uk": "рецепт страви (правильно: recipe) / лікаря (prescription)", "cefr": "B1", "example": "Keep the receipt in case you want to return the jacket."},
    {"word": "resin", "real_uk": "смола (деревна / епоксидна)", "trap_uk": "гума / резина (правильно: rubber)", "cefr": "C1", "example": "She makes handmade jewelry using clear epoxy resin."},
    {"word": "satin", "real_uk": "атлас (блискуча тканина)", "trap_uk": "сатин (бавовняний: sateen)", "cefr": "B2", "example": "The gift box was tied with a dark blue satin ribbon."},
    {"word": "spectacles", "real_uk": "окуляри (книжне) / видовища", "trap_uk": "спектакль у театрі (правильно: play / performance)", "cefr": "B2", "example": "The fireworks over the river were an unforgettable spectacle."},
    {"word": "velvet", "real_uk": "оксамит", "trap_uk": "вельвет у рубчик (правильно: corduroy)", "cefr": "B2", "example": "The theater had deep red velvet curtains."},
    {"word": "artist", "real_uk": "художник / митець (у широкому сенсі)", "trap_uk": "артист сцени / актор (правильно: actor / performer)", "cefr": "A2", "example": "Every local artist displayed their paintings in the park."},
    {"word": "baton", "real_uk": "диригентська паличка / естафетна паличка / кийок", "trap_uk": "батон хліба (правильно: loaf of bread / baguette)", "cefr": "B2", "example": "She passed the baton to the next runner in the relay."},
    {"word": "billion", "real_uk": "мільярд (10⁹)", "trap_uk": "більйон / трильйон (правильно: trillion)", "cefr": "B1", "example": "There are over eight billion people on Earth."},
]


# 4. CURATED WORD FAMILIES & SYNONYM NUANCES (Instant 0ms offline core + AI-cached expansion for any word!)
CURATED_WORD_FAMILIES: dict[str, dict[str, Any]] = {
    "decide": {
        "root": "decide",
        "family": [
            {"pos": "verb", "word": "decide", "uk": "вирішувати"},
            {"pos": "noun", "word": "decision", "uk": "рішення"},
            {"pos": "adj", "word": "decisive", "uk": "рішучий / вирішальний"},
            {"pos": "adj", "word": "indecisive", "uk": "нерішучий"},
            {"pos": "adv", "word": "decisively", "uk": "рішуче"},
        ],
        "nuances": [
            {"word": "decide", "diff_uk": "Загальне «вирішити» після роздумів (decide to go / decide on a plan)."},
            {"word": "determine", "diff_uk": "Більш формальне: визначити точний факт або твердо постановити."},
            {"word": "resolve", "diff_uk": "Твердо вирішити проблему або дати собі рішучу обіцянку (resolve a conflict)."},
        ],
        "collocations": ["make a decision", "decisive moment", "decide against"],
    },
    "say": {
        "root": "say",
        "family": [
            {"pos": "verb", "word": "say", "uk": "сказати (фокус на словах)"},
            {"pos": "noun", "word": "saying", "uk": "приказка, прислів'я"},
            {"pos": "adj", "word": "unspoken", "uk": "невисловлений"},
        ],
        "nuances": [
            {"word": "say", "diff_uk": "Фокус на самих словах. Без особи одразу після дієслова (say hello, say TO me)."},
            {"word": "tell", "diff_uk": "Фокус на співрозмовнику! Обов'язково кому: tell ME, tell him the truth."},
            {"word": "speak", "diff_uk": "Мови (speak English) або більш офіційна промова (speak at a conference)."},
            {"word": "talk", "diff_uk": "Невимушена дружня розмова (talk with friends, talk about movies)."},
        ],
        "collocations": ["say goodbye", "tell the truth", "speak fluently"],
    },
    "watch": {
        "root": "watch",
        "family": [
            {"pos": "verb", "word": "watch", "uk": "дивитися уважно (на рух)"},
            {"pos": "adj", "word": "watchful", "uk": "пильний, уважний"},
        ],
        "nuances": [
            {"word": "see", "diff_uk": "Бачити очима автоматично, без зусиль (I see a bird outside)."},
            {"word": "look (at)", "diff_uk": "Спрямувати погляд навмисно на статичний об'єкт (Look at this photo!)."},
            {"word": "watch", "diff_uk": "Спостерігати за чимось у русі/розвитку певний час (watch a movie / match)."},
        ],
        "collocations": ["watch closely", "keep watch", "watch out"],
    },
    "negotiate": {
        "root": "negotiate",
        "family": [
            {"pos": "verb", "word": "negotiate", "uk": "вести переговори"},
            {"pos": "noun", "word": "negotiation", "uk": "переговори"},
            {"pos": "noun", "word": "negotiator", "uk": "перемовник"},
            {"pos": "adj", "word": "negotiable", "uk": "такий, що обговорюється (торг доречний)"},
            {"pos": "adj", "word": "non-negotiable", "uk": "безкомпромісний, не підлягає торгу"},
        ],
        "nuances": [
            {"word": "negotiate", "diff_uk": "Офіційні чи ділові переговори для взаємовигідної угоди."},
            {"word": "bargain / haggle", "diff_uk": "Торгуватися за нижчу ціну (наприклад, на ринку)."},
            {"word": "compromise", "diff_uk": "Піти на взаємні поступки, зустрівшись посередині."},
        ],
        "collocations": ["negotiate a deal", "negotiate a salary", "non-negotiable terms"],
    },
    "create": {
        "root": "create",
        "family": [
            {"pos": "verb", "word": "create", "uk": "створювати"},
            {"pos": "noun", "word": "creation", "uk": "творіння / створення"},
            {"pos": "noun", "word": "creativity", "uk": "креативність"},
            {"pos": "noun", "word": "creator", "uk": "творець / автор"},
            {"pos": "adj", "word": "creative", "uk": "творчий, креативний"},
            {"pos": "adv", "word": "creatively", "uk": "креативно"},
        ],
        "nuances": [
            {"word": "create", "diff_uk": "Створити щось нове й оригінальне (ідею, мистецтво, продукт)."},
            {"word": "produce", "diff_uk": "Виробляти у великій кількості або випускати (фільм, товар, результат)."},
            {"word": "invent", "diff_uk": "Винайти щось технічне чи принципово нове, чого раніше не існувало."},
        ],
        "collocations": ["creative solution", "create value", "content creator"],
    },
    "succeed": {
        "root": "succeed",
        "family": [
            {"pos": "verb", "word": "succeed", "uk": "досягти успіху (+ in)"},
            {"pos": "noun", "word": "success", "uk": "успіх"},
            {"pos": "adj", "word": "successful", "uk": "успішний"},
            {"pos": "adj", "word": "unsuccessful", "uk": "невдалий"},
            {"pos": "adv", "word": "successfully", "uk": "успішно"},
        ],
        "nuances": [
            {"word": "succeed (in)", "diff_uk": "Досягти бажаного результату (succeed in passing the exam)."},
            {"word": "achieve", "diff_uk": "Досягти конкретної цілі завдяки зусиллям (achieve a goal / fluency)."},
            {"word": "manage (to)", "diff_uk": "Спромогтися, якось впоратися зі складною задачею (managed to catch the train)."},
        ],
        "collocations": ["succeed in life", "huge success", "successfully complete"],
    },
    "consistent": {
        "root": "consistent",
        "family": [
            {"pos": "adj", "word": "consistent", "uk": "послідовний, стабільний"},
            {"pos": "adj", "word": "inconsistent", "uk": "непослідовний, суперечливий"},
            {"pos": "noun", "word": "consistency", "uk": "послідовність, регулярність"},
            {"pos": "adv", "word": "consistently", "uk": "стабільно, послідовно"},
        ],
        "nuances": [
            {"word": "consistent", "diff_uk": "Стабільний у якості чи регулярності дій (consistent daily practice)."},
            {"word": "persistent", "diff_uk": "Наполегливий, впертий попри труднощі й відмови."},
            {"word": "steady", "diff_uk": "Рівномірний, без різких стрибків (steady growth)."},
        ],
        "collocations": ["consistent effort", "stay consistent", "consistent with the facts"],
    },
    "efficient": {
        "root": "efficient",
        "family": [
            {"pos": "adj", "word": "efficient", "uk": "ефективний (з мінімумом витрат)"},
            {"pos": "adj", "word": "inefficient", "uk": "неефективний, марнотратний"},
            {"pos": "noun", "word": "efficiency", "uk": "ефективність, ККД"},
            {"pos": "adv", "word": "efficiently", "uk": "ефективно, ощадливо"},
        ],
        "nuances": [
            {"word": "efficient", "diff_uk": "Робити роботу з мінімальною витратою часу/ресурсів (an efficient algorithm)."},
            {"word": "effective", "diff_uk": "Такий, що дає потрібний РЕЗУЛЬТАТ (an effective medicine / method)."},
            {"word": "productive", "diff_uk": "Продуктивний — створює багато корисного за одиницю часу."},
        ],
        "collocations": ["time-efficient", "energy efficiency", "work efficiently"],
    },
    "rely": {
        "root": "rely",
        "family": [
            {"pos": "verb", "word": "rely", "uk": "покладатися (+ on)"},
            {"pos": "adj", "word": "reliable", "uk": "надійний"},
            {"pos": "adj", "word": "unreliable", "uk": "ненадійний"},
            {"pos": "noun", "word": "reliability", "uk": "надійність"},
            {"pos": "noun", "word": "reliance", "uk": "залежність / опора"},
        ],
        "nuances": [
            {"word": "rely on", "diff_uk": "Покладатися на когось/щось із довірою (You can rely on me)."},
            {"word": "depend on", "diff_uk": "Залежати від умови або обставини (It depends on the weather)."},
            {"word": "count on", "diff_uk": "Розмовніше й тепліше «розраховувати на підтримку друга»."},
        ],
        "collocations": ["reliable source", "rely heavily on", "self-reliant"],
    },
    "significant": {
        "root": "significant",
        "family": [
            {"pos": "adj", "word": "significant", "uk": "значний, вагомий"},
            {"pos": "adj", "word": "insignificant", "uk": "незначний, дріб'язковий"},
            {"pos": "noun", "word": "significance", "uk": "значення, важливість"},
            {"pos": "adv", "word": "significantly", "uk": "значно, суттєво"},
            {"pos": "verb", "word": "signify", "uk": "означати, символізувати"},
        ],
        "nuances": [
            {"word": "significant", "diff_uk": "Помітний, вагомий за впливом чи масштабом (a significant improvement)."},
            {"word": "crucial / vital", "diff_uk": "Критично важливий — без цього нічого не спрацює."},
            {"word": "notable", "diff_uk": "Вартий уваги, помітний серед інших."},
        ],
        "collocations": ["significant impact", "statistically significant", "significantly faster"],
    },
}

# Build reverse lookup from any family member (e.g., "decision" -> "decide", "reliable" -> "rely")
_FAMILY_ALIAS_MAP: dict[str, str] = {}
for _rk, _fobj in CURATED_WORD_FAMILIES.items():
    _FAMILY_ALIAS_MAP[_rk] = _rk
    for _mem in _fobj.get("family", []):
        _FAMILY_ALIAS_MAP[_mem["word"].lower()] = _rk
    for _nua in _fobj.get("nuances", []):
        _first = _nua["word"].split("(")[0].split("/")[0].strip().lower()
        if _first and _first not in _FAMILY_ALIAS_MAP:
            _FAMILY_ALIAS_MAP[_first] = _rk


class LexiconDepthService:
    def __init__(self, db: Database, ai: AIService):
        self.db = db
        self.ai = ai

    def get_depth_hub(self, profile_id: int) -> dict[str, Any]:
        known_map = self.db.get_known_words_map(profile_id)
        return {
            "collocations": [{**c, "in_vocabulary": c["phrase"].lower() in known_map} for c in COLLOCATIONS],
            "phrasal_verbs": [{**p, "in_vocabulary": p["verb"].lower() in known_map} for p in PHRASAL_VERBS],
            "false_friends": [{**f, "in_vocabulary": f["word"].lower() in known_map} for f in FALSE_FRIENDS],
            "counts": {
                "collocations": len(COLLOCATIONS),
                "phrasal_verbs": len(PHRASAL_VERBS),
                "false_friends": len(FALSE_FRIENDS),
            },
        }

    def generate_depth_quiz(self, kind: str = "mixed", count: int = 8) -> dict[str, Any]:
        n = max(4, min(15, int(count or 8)))
        items: list[dict[str, Any]] = []

        def make_colloc(c: dict[str, Any]) -> dict[str, Any]:
            # Build 4 realistic collocation options
            wrong_pool = [c["wrong"]]
            other_verbs = ["make", "do", "take", "give", "have", "strong", "heavy", "big", "fast", "quick"]
            parts = c["phrase"].split(" ", 1)
            if len(parts) == 2:
                head, tail = parts
                for ov in other_verbs:
                    cand = f"{ov} {tail}"
                    if cand.lower() != c["phrase"].lower() and cand not in wrong_pool:
                        wrong_pool.append(cand)
            opts = [c["phrase"]] + wrong_pool[:3]
            random.shuffle(opts)
            return {
                "kind": "collocation",
                "badge": "Колокація",
                "prompt": f"Як носій природно скаже «{c['uk']}»?",
                "context": re.sub(re.escape(c["phrase"]), "_____", c["example"], flags=re.IGNORECASE),
                "answer": c["phrase"],
                "options": opts,
                "explanation_uk": f"Правильно: «{c['phrase']}» (НЕ «{c['wrong']}»). {c['tip']}",
                "save_word": c["phrase"],
                "save_uk": c["uk"],
                "save_example": c["example"],
            }

        def make_phrasal(p: dict[str, Any]) -> dict[str, Any]:
            others = [x["verb"] for x in PHRASAL_VERBS if x["verb"] != p["verb"]]
            same_base = [x["verb"] for x in PHRASAL_VERBS if x["base"] == p["base"] and x["verb"] != p["verb"]]
            random.shuffle(same_base)
            random.shuffle(others)
            distractors = (same_base[:2] + [x for x in others if x not in same_base])[:3]
            opts = [p["verb"]] + distractors
            random.shuffle(opts)
            return {
                "kind": "phrasal",
                "badge": "Фразове дієслово",
                "prompt": f"Обери фразове дієслово зі значенням «{p['uk']}»:",
                "context": p["example"],
                "answer": p["verb"],
                "options": opts,
                "explanation_uk": f"«{p['verb']}» = {p['uk']}. Приклад: {p['example']}",
                "save_word": p["verb"],
                "save_uk": p["uk"],
                "save_example": p["example"],
            }

        def make_false_friend(f: dict[str, Any]) -> dict[str, Any]:
            trap_clean = f["trap_uk"].split("(")[0].strip()
            other_reals = [x["real_uk"] for x in FALSE_FRIENDS if x["word"] != f["word"]]
            random.shuffle(other_reals)
            opts = [f["real_uk"], trap_clean] + other_reals[:2]
            random.shuffle(opts)
            return {
                "kind": "false_friend",
                "badge": "Фальшивий друг",
                "prompt": f"Обережно, пастка! Що НАСПРАВДІ означає «{f['word']}»?",
                "context": f["example"],
                "answer": f["real_uk"],
                "options": opts,
                "explanation_uk": f"«{f['word']}» означає «{f['real_uk']}», а НЕ «{f['trap_uk']}».",
                "save_word": f["word"],
                "save_uk": f["real_uk"],
                "save_example": f["example"],
            }

        if kind == "collocations":
            for c in random.sample(COLLOCATIONS, min(n, len(COLLOCATIONS))):
                items.append(make_colloc(c))
        elif kind == "phrasal_verbs":
            for p in random.sample(PHRASAL_VERBS, min(n, len(PHRASAL_VERBS))):
                items.append(make_phrasal(p))
        elif kind == "false_friends":
            for f in random.sample(FALSE_FRIENDS, min(n, len(FALSE_FRIENDS))):
                items.append(make_false_friend(f))
        else:
            c_pick = random.sample(COLLOCATIONS, min(4, len(COLLOCATIONS)))
            p_pick = random.sample(PHRASAL_VERBS, min(4, len(PHRASAL_VERBS)))
            f_pick = random.sample(FALSE_FRIENDS, min(4, len(FALSE_FRIENDS)))
            pool = [make_colloc(x) for x in c_pick] + [make_phrasal(x) for x in p_pick] + [make_false_friend(x) for x in f_pick]
            random.shuffle(pool)
            items = pool[:n]

        return {"kind": kind, "items": items}

    def get_word_family_and_nuances(self, word: str, use_ai: bool = False) -> dict[str, Any]:
        """Returns Word Family morphology tree + Synonym Nuances + top collocations.
        Checks instant curated core -> permanent SQLite ai_cache -> optional AI generation (cached forever).
        """
        clean = re.sub(r"\s+", " ", (word or "")).strip().lower()
        if not clean:
            return {"error": "Порожнє слово"}

        # 1. Instant curated offline match
        alias = _FAMILY_ALIAS_MAP.get(clean)
        if alias and alias in CURATED_WORD_FAMILIES and not use_ai:
            return {**CURATED_WORD_FAMILIES[alias], "source": "curated", "ai_configured": self.ai.get_config()["configured"]}

        # 2. Check permanent SQLite AI cache first (0ms!)
        cache_key = f"word_depth_v1:{clean}"
        cached = self.db.get_ai_cache(cache_key, max_age_days=0)
        if cached:
            return {**cached, "source": "ai_cache", "ai_configured": self.ai.get_config()["configured"]}

        if alias and alias in CURATED_WORD_FAMILIES:
            return {**CURATED_WORD_FAMILIES[alias], "source": "curated", "ai_configured": self.ai.get_config()["configured"]}

        if not use_ai:
            return {
                "root": clean,
                "family": [],
                "nuances": [],
                "collocations": [],
                "source": "not_cached",
                "ai_configured": self.ai.get_config()["configured"],
            }

        if not self.ai.get_config()["configured"]:
            return {
                "error": "Для AI-розбору довільного слова потрібен безкоштовний ключ Gemini або Groq у Налаштуваннях.",
                "ai_configured": False,
            }

        prompt = (
            f"Analyze the English word/phrase \"{clean}\" for a Ukrainian learner.\n"
            "Return STRICT JSON with exact keys:\n"
            "{\n"
            f'  "root": "{clean}",\n'
            '  "family": [{"pos": "noun|verb|adj|adv", "word": "derived form", "uk": "Ukrainian translation"}],\n'
            '  "nuances": [{"word": "synonym or target", "diff_uk": "concise Ukrainian explanation of exact nuance difference"}],\n'
            '  "collocations": ["natural collocation 1", "natural collocation 2", "natural collocation 3"]\n'
            "}\n"
            "Include 3-6 word family members (if applicable), 3 close synonyms with real usage nuances in Ukrainian, and 3-4 top native collocations."
        )
        parsed, err = self.ai.call_json_detailed(
            prompt,
            system_prompt="You are an expert English lexicographer teaching Ukrainian learners. Return valid JSON only.",
            temperature=0.3,
            max_tokens=900,
            timeout=16.0,
        )
        if not parsed:
            return {"error": err or "Не вдалося виконати розбір. Спробуй ще раз."}

        result = {
            "root": str(parsed.get("root") or clean),
            "family": [
                {"pos": str(x.get("pos") or ""), "word": str(x.get("word") or ""), "uk": str(x.get("uk") or "")}
                for x in (parsed.get("family") or [])[:8]
                if isinstance(x, dict) and x.get("word")
            ],
            "nuances": [
                {"word": str(x.get("word") or ""), "diff_uk": str(x.get("diff_uk") or "")}
                for x in (parsed.get("nuances") or [])[:5]
                if isinstance(x, dict) and x.get("word")
            ],
            "collocations": [str(c).strip() for c in (parsed.get("collocations") or [])[:6] if str(c).strip()],
        }
        self.db.set_ai_cache(cache_key, "word_depth_v1", result)
        return {**result, "source": "ai_live", "ai_configured": True}
