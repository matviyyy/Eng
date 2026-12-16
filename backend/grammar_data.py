"""Comprehensive A1-C1 English Grammar Curriculum with Ukrainian explanations, formulas, signal words & common traps."""

from __future__ import annotations

from typing import Any


GRAMMAR_TOPICS: list[dict[str, Any]] = [
    # ===================== A1 =====================
    {
        "id": "to_be",
        "cefr": "A1",
        "category": "Часи та базові дієслова",
        "icon": "🧱",
        "title": "Verb To Be (am / is / are)",
        "title_uk": "Дієслово To Be (бути)",
        "short_desc": "Фундамент англійського речення: стан, професія, вік, місцезнаходження.",
        "when_to_use": [
            "В англійському реченні обов'язково має бути дієслово — там, де в українській ми його пропускаємо («Я студент», «Вона вдома»), англійською завжди ставимо am / is / are.",
            "I → am; He / She / It (однина) → is; You / We / They (множина) → are.",
            "Для заперечення просто додаємо not після am/is/are, для питання — виносимо am/is/are на перше місце.",
        ],
        "formulas": {
            "aff": "Subject + am / is / are + ...",
            "neg": "Subject + am not / isn't / aren't + ...",
            "ques": "Am / Is / Are + Subject + ...?",
        },
        "signal_words": ["now", "today", "here", "at home", "always", "usually"],
        "common_mistakes": [
            {"wrong": "She a doctor.", "right": "She is a doctor.", "why": "В англійській не можна пропускати дієслово-зв'язку is."},
            {"wrong": "They is ready.", "right": "They are ready.", "why": "Для множини (they / we / you) завжди використовується are."},
            {"wrong": "Are he at work?", "right": "Is he at work?", "why": "З he / she / it завжди вживається is."},
        ],
        "examples": [
            {"en": "I am very excited about our new project today.", "uk": "Я дуже натхненний нашим новим проєктом сьогодні."},
            {"en": "Is your sister at home right now?", "uk": "Твоя сестра зараз удома?"},
            {"en": "They are not ready for the final exam yet.", "uk": "Вони ще не готові до фінального іспиту."},
        ],
    },
    {
        "id": "present_simple",
        "cefr": "A1",
        "category": "Часи та базові дієслова",
        "icon": "🔁",
        "title": "Present Simple",
        "title_uk": "Теперішній простий час (звички та факти)",
        "short_desc": "Регулярні дії, розклади, звички та загальновідомі факти.",
        "when_to_use": [
            "Регулярні повторювані дії та звички (щодня, зазвичай, по понеділках).",
            "Факти природи, закони, постійні стани та розклади транспорту.",
            "Для He / She / It у ствердженні додаємо закінчення -s / -es; у питаннях і запереченнях використовуємо does / doesn't, а основне дієслово залишаємо БЕЗ -s!",
        ],
        "formulas": {
            "aff": "I/You/We/They + V1  |  He/She/It + V1-s(es)",
            "neg": "Subject + don't / doesn't + V1",
            "ques": "Do / Does + Subject + V1?",
        },
        "signal_words": ["always", "usually", "often", "sometimes", "rarely", "never", "every day", "on Mondays"],
        "common_mistakes": [
            {"wrong": "She don't like coffee.", "right": "She doesn't like coffee.", "why": "З he / she / it у запереченні завжди ставимо doesn't."},
            {"wrong": "Does he works here?", "right": "Does he work here?", "why": "Після does дієслово повертається у початкову форму (без -s)."},
            {"wrong": "My friend live in Kyiv.", "right": "My friend lives in Kyiv.", "why": "My friend = he/she (3-тя особа однини), потрібне закінчення -s."},
        ],
        "examples": [
            {"en": "She drinks a cup of green tea every morning before work.", "uk": "Вона п'є чашку зеленого чаю щоранку перед роботою."},
            {"en": "Water boils at one hundred degrees Celsius.", "uk": "Вода кипить при ста градусах за Цельсієм."},
            {"en": "Do they usually travel by train in winter?", "uk": "Вони зазвичай подорожують поїздом узимку?"},
        ],
    },
    {
        "id": "present_continuous",
        "cefr": "A1",
        "category": "Часи та базові дієслова",
        "icon": "⚡",
        "title": "Present Continuous",
        "title_uk": "Теперішній тривалий час (прямо зараз)",
        "short_desc": "Дії, що відбуваються у момент мовлення, тимчасові ситуації та найближчі плани.",
        "when_to_use": [
            "Дія відбувається прямо зараз, у момент мовлення (Look! Listen! Right now!).",
            "Тимчасова ситуація, що триває у цей період життя (this week, these days).",
            "Заздалегідь домовлені особисті плани на найближче майбутнє (I'm meeting Anna tonight).",
            "Увага: дієслова стану (know, want, love, believe, understand) зазвичай НЕ вживаються у Continuous!",
        ],
        "formulas": {
            "aff": "Subject + am / is / are + V-ing",
            "neg": "Subject + am not / isn't / aren't + V-ing",
            "ques": "Am / Is / Are + Subject + V-ing?",
        },
        "signal_words": ["now", "right now", "at the moment", "Look!", "Listen!", "currently", "these days"],
        "common_mistakes": [
            {"wrong": "She working at the moment.", "right": "She is working at the moment.", "why": "Не можна пропускати допоміжне am / is / are перед V-ing."},
            {"wrong": "I am knowing the answer.", "right": "I know the answer.", "why": "Know — дієслово стану (stative verb), вживається в Present Simple."},
        ],
        "examples": [
            {"en": "Listen! Someone is playing the piano upstairs right now.", "uk": "Послухай! Хтось грає на піаніно нагорі прямо зараз."},
            {"en": "We are learning English together this month.", "uk": "Ми вивчаємо англійську разом цього місяця."},
            {"en": "Are you waiting for the bus at the moment?", "uk": "Ти зараз чекаєш на автобус?"},
        ],
    },
    {
        "id": "articles_basic",
        "cefr": "A1",
        "category": "Артиклі та іменники",
        "icon": "🏷️",
        "title": "Articles: a / an / the / zero",
        "title_uk": "Артиклі (a / an / the / нульовий)",
        "short_desc": "Як правильно обирати неозначений, означений або нульовий артикль.",
        "when_to_use": [
            "a / an — лише з обчислюваними іменниками в ОДНИНІ, коли згадуємо предмет уперше або маємо на увазі «будь-який один». an — перед голосним ЗВУКОМ (an apple, an hour, але a university!).",
            "the — коли співрозмовник точно знає, про який конкретний предмет ідеться, коли предмет унікальний (the sun, the moon) або згадується повторно.",
            "Нульовий артикль (—) — для множини й необчислюваних іменників у загальному значенні (I love music. Dogs are loyal.), а також перед більшістю країн і міст.",
        ],
        "formulas": {
            "aff": "a + приголосний звук | an + голосний звук | the + конкретний/унікальний",
            "neg": "— (нульовий) + множина / абстрактні поняття загалом",
            "ques": "Перевір: це один будь-який (a/an), конкретний (the) чи загалом (—)?",
        },
        "signal_words": ["first mention → a/an", "second mention → the", "unique → the", "general plural → —"],
        "common_mistakes": [
            {"wrong": "She is an university student.", "right": "She is a university student.", "why": "University починається зі звуку /juː/ (приголосний), тому a."},
            {"wrong": "I waited for a hour.", "right": "I waited for an hour.", "why": "У слові hour літера h німа — перший звук голосний /aʊ/."},
            {"wrong": "The life is full of surprises.", "right": "Life is full of surprises.", "why": "Абстрактні поняття в загальному сенсі вживаються без артикля."},
        ],
        "examples": [
            {"en": "I bought a new book yesterday, and the book is fascinating.", "uk": "Я купив нову книгу вчора, і ця книга захоплива."},
            {"en": "He waited for an hour near the central station.", "uk": "Він чекав годину біля центрального вокзалу."},
            {"en": "Coffee is very popular all over the world.", "uk": "Кава дуже популярна в усьому світі."},
        ],
    },
    {
        "id": "prepositions_time_place",
        "cefr": "A1",
        "category": "Синтаксис і прийменники",
        "icon": "📍",
        "title": "Prepositions: in / on / at",
        "title_uk": "Прийменники часу та місця (in / on / at)",
        "short_desc": "Піраміда AT (точка) → ON (поверхня / день) → IN (простір / період).",
        "when_to_use": [
            "AT — точний час (at 7 o'clock, at midnight, at noon) і конкретна точка (at home, at work, at the bus stop, at night).",
            "ON — дні тижня та конкретні дати (on Monday, on May 12th, on my birthday) і поверхні (on the table, on the wall, on the bus).",
            "IN — місяці, роки, пори року, частини дня (in July, in 2026, in summer, in the morning) та замкнений простір / міста / країни (in Kyiv, in the room, in a car).",
        ],
        "formulas": {
            "aff": "AT = точний час / точка  |  ON = день / дата / поверхня  |  IN = місяць / рік / простір",
            "neg": "Винятки: at night, at the weekend (UK) / on the weekend (US)",
            "ques": "Без прийменника перед: today, tomorrow, yesterday, every/last/next week!",
        },
        "signal_words": ["at 8:00", "at night", "on Monday", "on July 4th", "in winter", "in 2026", "in the morning"],
        "common_mistakes": [
            {"wrong": "We have a meeting in Monday.", "right": "We have a meeting on Monday.", "why": "З днями тижня завжди використовується прийменник on."},
            {"wrong": "She wakes up in 7 a.m.", "right": "She wakes up at 7 a.m.", "why": "З точним часом на годиннику завжди ставимо at."},
            {"wrong": "See you on next week!", "right": "See you next week!", "why": "Перед next / last / this / every прийменник НЕ ставиться."},
        ],
        "examples": [
            {"en": "Our English lesson starts at 6 p.m. on Tuesday.", "uk": "Наш урок англійської починається о 18:00 у вівторок."},
            {"en": "They moved to London in 2022 and love walking in the park.", "uk": "Вони переїхали до Лондона у 2022 році й люблять гуляти в парку."},
        ],
    },
    # ===================== A2 =====================
    {
        "id": "past_simple",
        "cefr": "A2",
        "category": "Часи та базові дієслова",
        "icon": "🕰️",
        "title": "Past Simple",
        "title_uk": "Минулий простий час",
        "short_desc": "Завершені дії в конкретний момент минулого (yesterday, last week, in 2020).",
        "when_to_use": [
            "Завершена дія в минулому, коли відомий або зрозумілий час (yesterday, 2 days ago, last night).",
            "Послідовність подій в оповіді (I woke up, made coffee, and left the house).",
            "У ствердженні: правильні дієслова отримують -ed, неправильні — 2-гу форму (V2: go → went, buy → bought). У питаннях і запереченнях (did / didn't) дієслово повертається у V1!",
        ],
        "formulas": {
            "aff": "Subject + V2 (або V-ed)  |  was / were",
            "neg": "Subject + didn't + V1  |  wasn't / weren't",
            "ques": "Did + Subject + V1?  |  Was / Were + Subject?",
        },
        "signal_words": ["yesterday", "last week", "ago", "in 2021", "last night", "when I was a child"],
        "common_mistakes": [
            {"wrong": "I didn't went there.", "right": "I didn't go there.", "why": "Після didn't завжди йде початкова форма V1, бо минулий час уже показав did."},
            {"wrong": "Did you saw that movie?", "right": "Did you see that movie?", "why": "У питанні з Did дієслово завжди у формі V1."},
        ],
        "examples": [
            {"en": "We visited an incredible museum in Vienna last summer.", "uk": "Минулого літа ми відвідали неймовірний музей у Відні."},
            {"en": "She didn't buy the jacket because it was too expensive.", "uk": "Вона не купила куртку, бо вона була надто дорогою."},
            {"en": "Did you finish reading the chapter yesterday evening?", "uk": "Ти дочитав розділ учора ввечері?"},
        ],
    },
    {
        "id": "present_simple_vs_continuous",
        "cefr": "A2",
        "category": "Часи та базові дієслова",
        "icon": "⚖️",
        "title": "Present Simple vs Present Continuous",
        "title_uk": "Порівняння: Present Simple чи Continuous?",
        "short_desc": "Звичка/рутина проти дії в момент мовлення або тимчасового періоду.",
        "when_to_use": [
            "Present Simple — те, що відбувається взагалі, регулярно, постійно (usually, every day, always).",
            "Present Continuous — те, що відбувається саме зараз або тимчасово (right now, at the moment, today, this week).",
            "Увага на дієслова стану (love, hate, want, need, know, understand, prefer): навіть зі словом now вони стоять у Present Simple!",
        ],
        "formulas": {
            "aff": "Simple: V1 / V-s (звичка)  vs  Continuous: am/is/are + V-ing (зараз)",
            "neg": "Simple: don't/doesn't + V1  vs  Continuous: isn't/aren't + V-ing",
            "ques": "Do/Does + S + V1?  vs  Am/Is/Are + S + V-ing?",
        },
        "signal_words": ["usually vs right now", "every day vs today", "often vs at the moment", "always vs currently"],
        "comparison": [
            {"left_h": "Present Simple", "right_h": "Present Continuous"},
            {"left": "I drink coffee every morning. (звичка)", "right": "I am drinking tea right now. (зараз)"},
            {"left": "She works as a designer. (постійно)", "right": "She is working from home this week. (тимчасово)"},
        ],
        "common_mistakes": [
            {"wrong": "Look! It rains outside.", "right": "Look! It is raining outside.", "why": "Слово Look! вказує на дію прямо зараз — потрібен Present Continuous."},
            {"wrong": "He is going to the gym every Friday.", "right": "He goes to the gym every Friday.", "why": "Every Friday — регулярна звичка, тому Present Simple."},
        ],
        "examples": [
            {"en": "Normally I walk to work, but today I am taking the subway.", "uk": "Зазвичай я ходжу на роботу пішки, але сьогодні їду на метро."},
            {"en": "I understand your point right now.", "uk": "Я зараз розумію твою думку (дієслово стану!)."},
        ],
    },
    {
        "id": "future_will_going_to",
        "cefr": "A2",
        "category": "Часи та базові дієслова",
        "icon": "🚀",
        "title": "Future: will vs be going to",
        "title_uk": "Майбутнє: will чи be going to?",
        "short_desc": "Спонтанні рішення й обіцянки (will) проти заздалегідь запланованого наміру (going to).",
        "when_to_use": [
            "WILL — спонтанне рішення в момент розмови (It's cold, I'll close the window), обіцянки, пропозиції допомоги, прогнози на основі думки (I think it will rain).",
            "BE GOING TO — план або намір, прийнятий ЗАЗДАЛЕГІДЬ (We are going to travel to Italy in July), а також прогноз на основі видимих доказів (Look at those dark clouds! It's going to rain!).",
        ],
        "formulas": {
            "aff": "Subject + will + V1  |  Subject + am/is/are + going to + V1",
            "neg": "Subject + won't + V1  |  Subject + isn't/aren't + going to + V1",
            "ques": "Will + Subject + V1?  |  Am/Is/Are + Subject + going to + V1?",
        },
        "signal_words": ["tomorrow", "next week", "I think", "I promise", "Look at...", "soon", "already planned"],
        "common_mistakes": [
            {"wrong": "I will to call you later.", "right": "I will call you later.", "why": "Після will ніколи не ставиться частка to."},
            {"wrong": "She going to buy a car.", "right": "She is going to buy a car.", "why": "У конструкції be going to обов'язкове am / is / are."},
        ],
        "examples": [
            {"en": "Don't worry, I will help you carry those heavy bags.", "uk": "Не хвилюйся, я допоможу тобі донести ці важкі сумки."},
            {"en": "Look at the dark clouds — it is going to rain very soon!", "uk": "Подивись на темні хмари — ось-ось піде дощ!"},
        ],
    },
    {
        "id": "countable_quantifiers",
        "cefr": "A2",
        "category": "Артиклі та іменники",
        "icon": "🧮",
        "title": "Much / Many / Some / Any / A few / A little",
        "title_uk": "Кількісні слова (much, many, some, any, few, little)",
        "short_desc": "Як поєднувати кількісні слова з обчислюваними та необчислюваними іменниками.",
        "when_to_use": [
            "MANY / A FEW — з обчислюваними у множині (many books, a few friends, how many apples).",
            "MUCH / A LITTLE — з необчислюваними (much time, a little sugar, how much money, information, advice).",
            "SOME — у ствердженнях і ввічливих проханнях (Would you like some tea?). ANY — у запереченнях та звичайних питаннях (Do you have any questions?).",
            "A LOT OF — універсальне для обох типів у ствердженнях!",
        ],
        "formulas": {
            "aff": "many / a few + множина  |  much / a little + необчислюване",
            "neg": "not many / not much / not any",
            "ques": "How many + множина?  |  How much + необчислюване?",
        },
        "signal_words": ["many", "much", "a lot of", "some", "any", "a few", "a little", "advice (uncountable!)"],
        "common_mistakes": [
            {"wrong": "I don't have many time.", "right": "I don't have much time.", "why": "Time (час) — необчислюваний іменник, тому much."},
            {"wrong": "She gave me many advices.", "right": "She gave me a lot of advice.", "why": "Advice, information, news, money в англійській НЕ мають множини!"},
        ],
        "examples": [
            {"en": "How much time do we have before the train leaves?", "uk": "Скільки часу ми маємо до відправлення поїзда?"},
            {"en": "There are a few interesting cafés near our apartment.", "uk": "Біля нашої квартири є кілька цікавих кав'ярень."},
        ],
    },
    {
        "id": "comparatives_superlatives",
        "cefr": "A2",
        "category": "Артиклі та іменники",
        "icon": "📊",
        "title": "Comparatives & Superlatives",
        "title_uk": "Ступені порівняння прикметників",
        "short_desc": "Короткі прикметники (-er / the -est), довгі (more / the most) та винятки.",
        "when_to_use": [
            "Короткі слова (1 склад + 2-складові на -y): fast → faster than → the fastest; easy → easier → the easiest.",
            "Довгі слова (2+ склади): interesting → more interesting than → the most interesting.",
            "Головні винятки: good → better → the best; bad → worse → the worst; far → farther/further → the farthest/furthest.",
            "Для рівного порівняння: as + прикметник + as (as fast as).",
        ],
        "formulas": {
            "aff": "Вищий: adj-er / more + adj + than",
            "neg": "Найвищий: the + adj-est / the most + adj",
            "ques": "Винятки: good → better → the best | bad → worse → the worst",
        },
        "signal_words": ["than", "the ... in the world", "of all", "much better", "as ... as"],
        "common_mistakes": [
            {"wrong": "This book is more better than that one.", "right": "This book is better than that one.", "why": "Не можна поєднувати more і форму вищого ступеня (подвійне порівняння)."},
            {"wrong": "She is tallest in our class.", "right": "She is the tallest in our class.", "why": "Перед найвищим ступенем завжди ставиться артикль the."},
        ],
        "examples": [
            {"en": "Learning with games is much more effective than memorizing lists.", "uk": "Вчити з іграми набагато ефективніше, ніж зубрити списки."},
            {"en": "This is the best coffee shop in our neighborhood.", "uk": "Це найкраща кав'ярня в нашому районі."},
        ],
    },
    {
        "id": "modals_basic",
        "cefr": "A2",
        "category": "Модальні та конструкції",
        "icon": "🛡️",
        "title": "Modals: can / must / should / have to",
        "title_uk": "Модальні дієслова (вміння, порада, обов'язок)",
        "short_desc": "Як висловлювати можливість, пораду, суворий обов'язок і заборону.",
        "when_to_use": [
            "CAN / COULD — вміння, можливість або ввічливе прохання (Can you help me?).",
            "SHOULD / SHOULDN'T — дружня порада або рекомендація (You should rest).",
            "MUST — сильний внутрішній обов'язок або суворе правило; MUSTN'T = сувора ЗАБОРОНА («не можна!»).",
            "HAVE TO — зовнішня необхідність; DON'T HAVE TO = «не обов'язково» (на відміну від mustn't!).",
        ],
        "formulas": {
            "aff": "Subject + can / should / must + V1 (БЕЗ to і БЕЗ -s!)",
            "neg": "Subject + can't / shouldn't / mustn't + V1  |  don't/doesn't have to + V1",
            "ques": "Can / Should + Subject + V1?  |  Do/Does + Subject + have to + V1?",
        },
        "signal_words": ["advice → should", "prohibition → mustn't", "not necessary → don't have to", "ability → can"],
        "common_mistakes": [
            {"wrong": "He must to finish it today.", "right": "He must finish it today.", "why": "Після can, should, must ніколи не ставиться частка to."},
            {"wrong": "You mustn't pay — it's free!", "right": "You don't have to pay — it's free!", "why": "Mustn't означає заборону, а «не обов'язково» — це don't have to."},
        ],
        "examples": [
            {"en": "You should read at least ten pages in English every evening.", "uk": "Тобі варто читати хоча б десять сторінок англійською щовечора."},
            {"en": "Passengers mustn't smoke inside the terminal.", "uk": "Пасажирам заборонено палити всередині терміналу."},
        ],
    },
    # ===================== B1 =====================
    {
        "id": "present_perfect",
        "cefr": "B1",
        "category": "Часи та базові дієслова",
        "icon": "✨",
        "title": "Present Perfect",
        "title_uk": "Теперішній доконаний час (досвід і результат)",
        "short_desc": "Місток між минулим і теперішнім: життєвий досвід, результат зараз, незавершений період.",
        "when_to_use": [
            "Життєвий досвід без уточнення конкретної дати (ever, never, twice): I have been to Paris.",
            "Нещодавня дія, результат якої важливий ЗАРАЗ (just, already, yet): She has already finished the report.",
            "Дія почалася в минулому й триває досі (for 5 years, since 2020): We have lived here for three years.",
        ],
        "formulas": {
            "aff": "Subject + have / has + V3 (Past Participle)",
            "neg": "Subject + haven't / hasn't + V3",
            "ques": "Have / Has + Subject + V3?",
        },
        "signal_words": ["already", "just", "yet", "ever", "never", "since", "for", "recently", "so far"],
        "common_mistakes": [
            {"wrong": "She have already left.", "right": "She has already left.", "why": "Для he / she / it використовується has."},
            {"wrong": "Have you ever went to Spain?", "right": "Have you ever been to Spain?", "why": "У Present Perfect потрібна 3-тя форма (V3), а для досвіду подорожей — been."},
        ],
        "examples": [
            {"en": "I have just discovered a brilliant new podcast in English.", "uk": "Я щойно відкрив для себе чудовий новий подкаст англійською."},
            {"en": "Has she finished writing her essay yet?", "uk": "Вона вже закінчила писати своє есе?"},
        ],
    },
    {
        "id": "present_perfect_vs_past_simple",
        "cefr": "B1",
        "category": "Часи та базові дієслова",
        "icon": "⚔️",
        "title": "Present Perfect vs Past Simple",
        "title_uk": "Present Perfect чи Past Simple? (Головна пастка)",
        "short_desc": "Чітке правило вибору між результатом/досвідом та завершеною датою в минулому.",
        "when_to_use": [
            "Якщо в реченні є ТОЧНИЙ завершений час у минулому (yesterday, last week, in 2019, 2 hours ago, when...?) — ЗАВЖДИ Past Simple!",
            "Якщо час НЕ вказано (важливий сам факт/результат зараз) або період ще триває (today, this week, ever, never, since, for, already, yet) — Present Perfect!",
        ],
        "formulas": {
            "aff": "Past Simple: V2 (коли? вчора/у 2020)  vs  Present Perfect: have/has + V3 (результат/досвід)",
            "neg": "didn't + V1  vs  haven't/hasn't + V3",
            "ques": "When did you...?  vs  Have you ever...?",
        },
        "signal_words": ["yesterday → Past Simple", "ago → Past Simple", "already / yet → Present Perfect", "since / for → Present Perfect"],
        "comparison": [
            {"left_h": "Past Simple (завершений час)", "right_h": "Present Perfect (зв'язок із зараз)"},
            {"left": "I lost my keys yesterday. (знаємо коли)", "right": "I have lost my keys! (досі не можу зайти)"},
            {"left": "Did you see him last Friday?", "right": "Have you seen him recently?"},
        ],
        "common_mistakes": [
            {"wrong": "I have seen that movie yesterday.", "right": "I saw that movie yesterday.", "why": "Yesterday — завершений час у минулому, з ним НЕ можна вживати Present Perfect!"},
            {"wrong": "Did you ever visit London?", "right": "Have you ever visited London?", "why": "Для питання про життєвий досвід (ever) стандарт — Present Perfect."},
        ],
        "examples": [
            {"en": "I have read three books this month, and I finished the last one yesterday.", "uk": "Я прочитав три книги цього місяця, а останню закінчив учора."},
            {"en": "She moved to Warsaw in 2021 and has lived there since then.", "uk": "Вона переїхала до Варшави у 2021 році і живе там відтоді."},
        ],
    },
    {
        "id": "past_continuous_vs_simple",
        "cefr": "B1",
        "category": "Часи та базові дієслова",
        "icon": "🎬",
        "title": "Past Continuous vs Past Simple",
        "title_uk": "Фонова дія (Past Continuous) та переривання (Past Simple)",
        "short_desc": "Як описувати сцену в минулому, коли одна коротка дія перериває довгу.",
        "when_to_use": [
            "Past Continuous (was/were + V-ing) — довга фонова дія, що тривала у певний момент минулого (at 8 p.m. yesterday, while I was cooking).",
            "Past Simple (V2) — коротка раптова дія, яка її ПЕРЕРВАЛА (when the phone rang).",
            "Дві паралельні довгі дії: обидві в Past Continuous (While I was reading, she was listening to music).",
        ],
        "formulas": {
            "aff": "While + S + was/were + V-ing,  S + V2",
            "neg": "S + wasn't / weren't + V-ing",
            "ques": "Was / Were + S + V-ing when S + V2?",
        },
        "signal_words": ["while", "when", "at 7 p.m. yesterday", "all evening", "as"],
        "common_mistakes": [
            {"wrong": "While I walked home, I was meeting Tom.", "right": "While I was walking home, I met Tom.", "why": "Йти додому — довгий фон (Continuous), зустріти — коротка подія (Simple)."},
        ],
        "examples": [
            {"en": "I was cooking dinner when the lights suddenly went out.", "uk": "Я готував вечерю, коли раптом згасло світло."},
            {"en": "What were you doing at nine o'clock last night?", "uk": "Що ти робив учора о дев'ятій вечора?"},
        ],
    },
    {
        "id": "conditionals_0_1",
        "cefr": "B1",
        "category": "Модальні та конструкції",
        "icon": "🔀",
        "title": "Conditionals 0 & 1",
        "title_uk": "Умовні речення 0-го та 1-го типів (реальні умови)",
        "short_desc": "Закони природи (Zero) та реальні майбутні умови (First Conditional).",
        "when_to_use": [
            "Zero Conditional (факти й звички, що завжди правдиві): If + Present Simple, Present Simple.",
            "First Conditional (реальна можлива ситуація в майбутньому): If + Present Simple, will + V1.",
            "ЗАЛІЗНЕ ПРАВИЛО: після IF / WHEN / AS SOON AS / UNLESS у майбутньому часі ми НЕ ставимо will — там завжди Present Simple!",
        ],
        "formulas": {
            "aff": "0: If + Present Simple, Present Simple  |  1: If + Present Simple, will + V1",
            "neg": "Unless = If ... not (Unless you hurry, you will miss the train.)",
            "ques": "What will you do if it rains tomorrow?",
        },
        "signal_words": ["if", "unless", "when", "as soon as", "in case"],
        "common_mistakes": [
            {"wrong": "If it will rain, we will stay home.", "right": "If it rains, we will stay home.", "why": "У частині з if ніколи не ставимо will — лише Present Simple!"},
        ],
        "examples": [
            {"en": "If you heat ice, it melts into water.", "uk": "Якщо нагріти лід, він тане у воду."},
            {"en": "If you practice every day, your English will improve rapidly.", "uk": "Якщо ти практикуватимешся щодня, твоя англійська швидко покращиться."},
        ],
    },
    {
        "id": "passive_voice",
        "cefr": "B1",
        "category": "Синтаксис і прийменники",
        "icon": "🔄",
        "title": "Passive Voice",
        "title_uk": "Пасивний стан (коли важливий результат, а не виконавець)",
        "short_desc": "Як сказати «Книгу написали», «Проєкт завершено», «Каву вирощують у Бразилії».",
        "when_to_use": [
            "Коли дія та її результат важливіші за того, хто її виконав, або виконавець невідомий.",
            "Формула завжди однакова: дієслово BE у потрібному часі + V3 (Past Participle).",
            "Якщо хочемо назвати виконавця, додаємо by (written by Jane Austen).",
        ],
        "formulas": {
            "aff": "Present: am/is/are + V3  |  Past: was/were + V3  |  Future: will be + V3",
            "neg": "isn't / aren't / wasn't / weren't / won't be + V3",
            "ques": "Is / Are / Was / Were + Subject + V3?",
        },
        "signal_words": ["by + виконавець", "is made of", "was built in", "will be delivered", "has been solved"],
        "common_mistakes": [
            {"wrong": "This bridge built in 1995.", "right": "This bridge was built in 1995.", "why": "Міст не будував сам себе — обов'язково потрібне was перед V3."},
            {"wrong": "English is speak worldwide.", "right": "English is spoken worldwide.", "why": "У пасиві завжди потрібна 3-тя форма дієслова (V3: spoken)."},
        ],
        "examples": [
            {"en": "Millions of emails are sent around the world every minute.", "uk": "Мільйони електронних листів надсилаються по всьому світу щохвилини."},
            {"en": "The novel was written more than two centuries ago.", "uk": "Цей роман був написаний понад два століття тому."},
        ],
    },
    {
        "id": "gerund_vs_infinitive",
        "cefr": "B1",
        "category": "Модальні та конструкції",
        "icon": "🧩",
        "title": "Gerund (-ing) vs Infinitive (to + V)",
        "title_uk": "Герундій (-ing) чи Інфінітив (to + дієслово)?",
        "short_desc": "Які дієслова вимагають -ing (enjoy, avoid, finish), а які to + V (decide, want, promise).",
        "when_to_use": [
            "Герундій (V-ing): після enjoy, finish, avoid, mind, suggest, keep, give up, look forward to, а також ПІСЛЯ БУДЬ-ЯКИХ ПРИЙМЕННИКІВ (interested in learning, good at cooking).",
            "Інфінітив (to + V1): після want, decide, hope, plan, promise, agree, refuse, manage, learn, а також для позначення мети (I came here to study) та після прикметників (easy to understand).",
        ],
        "formulas": {
            "aff": "enjoy / finish / suggest / preposition + V-ing",
            "neg": "want / decide / promise / hope / adjective + to + V1",
            "ques": "Would you mind opening...?  |  Did you decide to join...?",
        },
        "signal_words": ["enjoy + -ing", "avoid + -ing", "suggest + -ing", "decide + to V", "promise + to V", "manage + to V"],
        "common_mistakes": [
            {"wrong": "I enjoy to read English books.", "right": "I enjoy reading English books.", "why": "Після дієслова enjoy завжди ставиться герундій (-ing)."},
            {"wrong": "She decided going abroad.", "right": "She decided to go abroad.", "why": "Після decide завжди вживається інфінітив з to."},
            {"wrong": "I look forward to meet you.", "right": "I look forward to meeting you.", "why": "Тут to — це прийменник, тому після нього потрібен герундій (-ing)!"},
        ],
        "examples": [
            {"en": "She suggested watching a film in English without subtitles.", "uk": "Вона запропонувала подивитися фільм англійською без субтитрів."},
            {"en": "We managed to solve the problem before the deadline.", "uk": "Нам вдалося вирішити проблему до дедлайну."},
        ],
    },
    # ===================== B2 =====================
    {
        "id": "past_perfect",
        "cefr": "B2",
        "category": "Часи та базові дієслова",
        "icon": "⏪",
        "title": "Past Perfect",
        "title_uk": "Передминулий час (дія ДО іншої дії в минулому)",
        "short_desc": "Показує, яка з двох подій у минулому відбулася раніше (had + V3).",
        "when_to_use": [
            "Коли є дві події в минулому і треба підкреслити, що перша вже ЗАВЕРШИЛАСЯ до моменту другої (When we arrived at the station, the train had already left).",
            "З маркерами by the time, before, after, already, by 2020.",
        ],
        "formulas": {
            "aff": "Subject + had + V3",
            "neg": "Subject + hadn't + V3",
            "ques": "Had + Subject + V3?",
        },
        "signal_words": ["by the time", "already", "before", "after", "never ... before", "by 8 o'clock"],
        "common_mistakes": [
            {"wrong": "When I arrived, they already left.", "right": "When I arrived, they had already left.", "why": "Щоб показати, що вони пішли ДО твого приходу, потрібен Past Perfect (had left)."},
        ],
        "examples": [
            {"en": "By the time we got to the cinema, the movie had already started.", "uk": "На той час як ми дісталися кінотеатру, фільм уже почався."},
            {"en": "She realized she had forgotten her passport at home.", "uk": "Вона зрозуміла, що забула паспорт удома."},
        ],
    },
    {
        "id": "conditionals_2_3",
        "cefr": "B2",
        "category": "Модальні та конструкції",
        "icon": "🌌",
        "title": "Conditionals 2 & 3",
        "title_uk": "Умовні речення 2-го і 3-го типів (уявні та минулі)",
        "short_desc": "Мрії й нереальне теперішнє (2nd) та жалкування про минуле (3rd Conditional).",
        "when_to_use": [
            "Second Conditional (уявна/малоймовірна ситуація зараз чи в майбутньому): If + Past Simple, would + V1. (Для I/he/she часто вживається were: If I were you...)",
            "Third Conditional (нереальна ситуація в МИНУЛОМУ — змінити вже не можна): If + Past Perfect (had + V3), would have + V3.",
        ],
        "formulas": {
            "aff": "2nd: If + V2 (were), would + V1  |  3rd: If + had + V3, would have + V3",
            "neg": "wouldn't + V1  |  wouldn't have + V3",
            "ques": "What would you do if...?  |  What would have happened if...?",
        },
        "signal_words": ["If I were you", "would", "would have + V3", "had known"],
        "comparison": [
            {"left_h": "2nd Conditional (Зараз / Уявно)", "right_h": "3rd Conditional (Минуле / Жаль)"},
            {"left": "If I had more time, I would learn Italian.", "right": "If I had studied harder, I would have passed."},
        ],
        "common_mistakes": [
            {"wrong": "If I would have money, I would travel.", "right": "If I had money, I would travel.", "why": "У частині з if НЕ ставиться would — там Past Simple (had) або Past Perfect (had had)!"},
        ],
        "examples": [
            {"en": "If I were you, I would accept that job offer immediately.", "uk": "На твоєму місці я б негайно прийняв ту пропозицію роботи."},
            {"en": "If they had left earlier, they wouldn't have missed the flight.", "uk": "Якби вони вийшли раніше, вони б не запізнилися на рейс."},
        ],
    },
    {
        "id": "reported_speech",
        "cefr": "B2",
        "category": "Синтаксис і прийменники",
        "icon": "💬",
        "title": "Reported Speech",
        "title_uk": "Непряма мова (переказ чужих слів)",
        "short_desc": "Зсув часів на крок назад (Backshift) та різниця між say і tell.",
        "when_to_use": [
            "Коли головне дієслово в минулому (He said / She told me), час у підрядному реченні зсувається на крок назад: Present Simple → Past Simple; Present Continuous → Past Continuous; Past Simple / Present Perfect → Past Perfect; will → would; can → could.",
            "TELL завжди вимагає адресата (She told ME that...), а SAY вживається без адресата або з to (She said that... / She said to me...).",
            "У непрямих питаннях порядок слів ПРЯМИЙ (як у ствердженні!): He asked where I lived (НЕ where did I live!).",
        ],
        "formulas": {
            "aff": "She said (that) + S + [час на крок назад]  |  She told me (that)...",
            "neg": "He asked if / whether + S + V (прямий порядок слів!)",
            "ques": "now → then | today → that day | tomorrow → the next day | here → there",
        },
        "signal_words": ["said that", "told me that", "asked if", "asked where", "explained that"],
        "common_mistakes": [
            {"wrong": "He told that he was busy.", "right": "He said that he was busy. / He told me that he was busy.", "why": "Після tell обов'язково потрібно вказати КОМУ (told me / told us)."},
            {"wrong": "She asked where did I live.", "right": "She asked where I lived.", "why": "У непрямому питанні допоміжне did зникає, порядок слів стає прямим!"},
        ],
        "examples": [
            {"en": "She told me that she was working on a new design.", "uk": "Вона сказала мені, що працює над новим дизайном."},
            {"en": "He asked whether we had already booked the hotel.", "uk": "Він запитав, чи ми вже забронювали готель."},
        ],
    },
    {
        "id": "relative_clauses",
        "cefr": "B2",
        "category": "Синтаксис і прийменники",
        "icon": "🔗",
        "title": "Relative Clauses (who / which / whose / where)",
        "title_uk": "Означальні підрядні речення",
        "short_desc": "Як з'єднувати ідеї в красиві складні речення за допомогою who, which, that, whose, where.",
        "when_to_use": [
            "WHO / THAT — для людей (The woman who called you).",
            "WHICH / THAT — для речей і тварин (The app which helps me learn).",
            "WHOSE — приналежність «чий / чия / чиє» (The author whose book we read).",
            "WHERE — для місць (The café where we first met). Увага: після коми (non-defining clause) НЕ можна ставити that — лише who або which!",
        ],
        "formulas": {
            "aff": "Людина → who/that | Річ → which/that | Чий → whose | Місце → where",
            "neg": "Після коми (додаткова інфа): , who ... / , which ... (БЕЗ that!)",
            "ques": "Не повторюй займенник: the book which I read (НЕ which I read IT!)",
        },
        "signal_words": ["who", "which", "that", "whose", "where", "when"],
        "common_mistakes": [
            {"wrong": "Kyiv, that is the capital of Ukraine, is beautiful.", "right": "Kyiv, which is the capital of Ukraine, is beautiful.", "why": "У відокремлених комами реченнях (non-defining) that заборонено — лише which/who."},
            {"wrong": "The man which lives next door is a pilot.", "right": "The man who lives next door is a pilot.", "why": "Для людей вживаємо who (або that), але не which."},
        ],
        "examples": [
            {"en": "That is the friend whose advice completely changed my career.", "uk": "Це той друг, чия порада повністю змінила мою кар'єру."},
            {"en": "Paris, which attracts millions of tourists, is famous for its museums.", "uk": "Париж, який приваблює мільйони туристів, славиться своїми музеями."},
        ],
    },
    {
        "id": "used_to",
        "cefr": "B2",
        "category": "Модальні та конструкції",
        "icon": "🔁",
        "title": "used to vs be used to vs get used to",
        "title_uk": "Звички в минулому (used to) проти «звикнути до» (be/get used to)",
        "short_desc": "Три схожі конструкції з абсолютно різними значеннями та граматикою!",
        "when_to_use": [
            "USED TO + V1 — регулярна звичка або стан у МИНУЛОМУ, якого вже немає (I used to live in a small town. Did you use to play football?).",
            "BE USED TO + V-ing / noun — БУТИ ЗВИКЛИМ до чогось зараз (I am used to waking up early).",
            "GET USED TO + V-ing / noun — ПРИВИКАТИ (процес адаптації) до чогось нового (You will soon get used to driving on the left).",
        ],
        "formulas": {
            "aff": "used to + V1 (раніше робив)  |  be/get used to + V-ing / іменник (звик / звикаю)",
            "neg": "didn't use to + V1  |  am not used to + V-ing",
            "ques": "Did you use to + V1?  |  Are you used to + V-ing?",
        },
        "signal_words": ["used to + V1", "am used to + -ing", "get used to + -ing", "didn't use to"],
        "common_mistakes": [
            {"wrong": "I am used to wake up at six.", "right": "I am used to waking up at six.", "why": "У конструкції be/get used to слово to — прийменник, тому після нього йде V-ing!"},
            {"wrong": "Did you used to play tennis?", "right": "Did you use to play tennis?", "why": "Після did / didn't закінчення -d зникає: use to."},
        ],
        "examples": [
            {"en": "I used to be shy, but now I enjoy speaking in public.", "uk": "Раніше я був сором'язливим, але тепер люблю виступати на публіці."},
            {"en": "It took her a month to get used to living in a huge city.", "uk": "Їй знадобився місяць, щоб звикнути до життя у величезному місті."},
        ],
    },
    # ===================== C1 =====================
    {
        "id": "modals_deduction",
        "cefr": "C1",
        "category": "Модальні та конструкції",
        "icon": "🕵️",
        "title": "Modals of Deduction (Present & Past)",
        "title_uk": "Модальні дієслова припущення (must have / might have / can't have)",
        "short_desc": "Як логічно припускати причини подій у теперішньому та минулому.",
        "when_to_use": [
            "Впевненість 95% («напевно / точно»): MUST + V1 (зараз) / MUST HAVE + V3 (у минулому). Увага: заперечення впевненості («не може бути!») — це CAN'T, а НЕ mustn't!",
            "Невпевненість 50% («можливо»): MIGHT / MAY / COULD + V1 (зараз) або + HAVE + V3 (у минулому).",
            "Неможливість («точно не...»): CAN'T + V1 (зараз) / CAN'T HAVE + V3 (у минулому).",
        ],
        "formulas": {
            "aff": "Зараз: must / might / can't + V1 (або be + V-ing)",
            "neg": "Минуле: must have / might have / can't have + V3",
            "ques": "Ніколи не вживай mustn't для логічних висновків — лише can't!",
        },
        "signal_words": ["must be", "can't be", "must have + V3", "can't have + V3", "might have + V3"],
        "common_mistakes": [
            {"wrong": "He mustn't have stolen it — he was with me!", "right": "He can't have stolen it — he was with me!", "why": "Для логічної неможливості в минулому використовується can't have + V3."},
        ],
        "examples": [
            {"en": "The streets are completely wet; it must have rained heavily overnight.", "uk": "Вулиці повністю мокрі; напевно, вночі йшла сильна злива."},
            {"en": "She can't have forgotten our meeting — she reminded me ten minutes ago!", "uk": "Вона точно не могла забути про нашу зустріч — вона нагадала мені 10 хвилин тому!"},
        ],
    },
    {
        "id": "inversion_wishes",
        "cefr": "C1",
        "category": "Синтаксис і прийменники",
        "icon": "👑",
        "title": "Wishes (I wish / If only) & Negative Inversion",
        "title_uk": "Побажання (I wish / If only) та емфатична інверсія (C1)",
        "short_desc": "Високорівнева виразна англійська: жаль про теперішнє/минуле та стилістична інверсія.",
        "when_to_use": [
            "I wish / If only + Past Simple (were) — жаль про ТЕПЕРІШНЄ (I wish I knew more languages. If only I were taller!).",
            "I wish / If only + Past Perfect (had + V3) — жаль про МИНУЛЕ (I wish I had started earlier).",
            "Негативна інверсія (для сильного акценту на рівні C1): коли речення починається з Never, Rarely, Seldom, Not only, Little, No sooner — після них іде ПИТАЛЬНИЙ порядок слів (допоміжне дієслово + підмет + дієслово): Never have I seen such beauty! Not only did she win, but she also broke the record!",
        ],
        "formulas": {
            "aff": "I wish + S + V2 (про зараз)  |  I wish + S + had + V3 (про минуле)",
            "neg": "Never / Rarely / Not only + Auxiliary (have/did/do/had) + Subject + Verb",
            "ques": "No sooner + had + S + V3 + than ...  |  Hardly + had + S + V3 + when ...",
        },
        "signal_words": ["I wish", "If only", "Never have I", "Not only did", "Rarely do", "No sooner had"],
        "common_mistakes": [
            {"wrong": "Never I have seen such a view.", "right": "Never have I seen such a view.", "why": "Коли Never стоїть на початку речення, потрібна інверсія: have I."},
            {"wrong": "I wish I have more free time now.", "right": "I wish I had more free time now.", "why": "Після I wish для теперішнього часу завжди ставиться Past Simple (had)."},
        ],
        "examples": [
            {"en": "Not only did he speak fluently, but he also understood every subtle joke.", "uk": "Він не лише вільно говорив, а й розумів кожен тонкий жарт."},
            {"en": "I wish I had taken more photos during our trip to the mountains.", "uk": "Шкода, що я не зробив більше фото під час нашої поїздки в гори."},
        ],
    },
]

from backend.grammar_advanced_pack import EXTRA_GRAMMAR_TOPICS

GRAMMAR_TOPICS.extend(EXTRA_GRAMMAR_TOPICS)
GRAMMAR_TOPICS_BY_ID: dict[str, dict[str, Any]] = {t["id"]: t for t in GRAMMAR_TOPICS}
