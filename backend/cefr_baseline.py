"""Clean, curated A1-B1 English Baseline Lexicon (~2,200 standard CEFR A1-B1 lemmas).

Used by `backend/text_analyzer.py` so i+1 Comprehension Radar and Pre-teach
treat elementary & intermediate (A1-B1) vocabulary as baseline-known and surface
ONLY genuinely useful B2-C2 vocabulary ranked strictly by frequency.
"""

from __future__ import annotations

_A1_B1_RAW = """
a an the and or but if so as at by for in of on to up out off over under into onto from with without
about above across after against along among around before behind below beneath beside between beyond
during except inside near outside past per plus since through throughout toward towards until upon via
within worth back here there where when why how what who whom whose which that this these those
i me my mine myself you your yours yourself yourselves he him his himself she her hers herself
it its itself we us our ours ourselves they them their theirs themselves
one ones two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen
seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand
million billion zero half quarter double triple single pair couple dozen
first second third fourth fifth sixth seventh eighth ninth tenth last next final previous former latter
once twice
be am is are was were been being have has had having do does did done doing
will would can could shall should may might must ought need dare
not no yes yeah yep yup nah nope ok okay alright right oh ah eh hm hmm um uh umm er wow oops ouch hey
hi hello bye goodbye please thanks thank sorry excuse pardon welcome
all some any every each many much more most few little less least several plenty enough lot lots
other another such own same both either neither none nobody nothing nowhere
everyone everybody everything everywhere someone somebody something somewhere anyone anybody anything anywhere
very too also just only even still already yet ever never always often sometimes usually rarely seldom
normally generally mostly mainly especially particularly almost nearly quite rather pretty fairly really
actually basically totally completely absolutely definitely certainly probably possibly maybe perhaps
obviously clearly simply directly immediately instantly suddenly finally eventually recently
lately currently nowadays meanwhile anyway anyhow besides instead otherwise therefore thus however
though although whereas while whether unless despite indeed surely truly
now then today tonight tomorrow yesterday ago soon early late later earlier forward backward
ahead apart aside away abroad indoors outdoors upstairs downstairs nearby far close
long short tall wide broad narrow deep shallow thick thin fat slim heavy light big small large tiny
huge giant massive enormous great grand good bad fine nice lovely wonderful fantastic awesome
amazing cool neat terrific excellent perfect brilliant super awful terrible horrible dreadful
poor rich wealthy cheap expensive free busy quiet loud noisy silent calm peaceful safe dangerous
wild mild gentle rough smooth soft hard firm solid liquid gas sharp dull flat round square
straight curved bright dark dim pale colorful colourful clear clean dirty messy tidy
wet dry damp fresh stale raw ripe sweet sour bitter salty spicy hot cold warm cool freezing
boiling sunny rainy windy cloudy snowy foggy stormy icy
new old ancient modern recent current young middle aged senior elder elderly
high low upper lower top bottom inner outer central main major minor key primary secondary basic
simple easy difficult tough hard complicated plain ordinary common usual normal
typical standard regular average general popular famous known unknown rare unusual
strange weird odd funny humorous silly crazy mad serious strict formal informal casual polite
rude kind cruel friendly unfriendly generous selfish honest dishonest loyal brave
proud humble shy confident nervous anxious worried stressed relaxed patient impatient
lazy active energetic tired exhausted sleepy awake alert healthy fit sick ill weak strong powerful
sore painful hurt injured dead alive born pregnant blind deaf
happy glad cheerful joyful delighted pleased satisfied grateful thankful excited enthusiastic eager
interested interesting bored boring sad unhappy upset depressed lonely miserable angry furious
annoyed frustrated disappointed shocked surprised amazed astonished scared afraid frightened terrified
jealous embarrassed ashamed guilty regretful hopeful optimistic pessimistic doubtful
curious confused puzzled certain sure unsure
true false real fake actual exact accurate correct wrong fair unfair equal unequal
legal illegal official unofficial public private personal individual social local national global
international foreign native regional urban rural cultural traditional historical political economic
financial commercial industrial technical digital electronic medical physical mental emotional spiritual
natural artificial organic chemical biological scientific academic educational professional practical
creative artistic musical literary visual verbal oral written spoken
possible impossible probable likely unlikely able unable capable willing ready available empty
full crowded packed open closed shut locked loose tight fixed broken damaged ruined wasted
whole entire complete incomplete total partial separate joint shared connected linked related
similar alike different various mixed pure extra additional spare
necessary essential important useful helpful valuable useful useless
harmful careful careless secure steady stable sudden gradual rapid quick
fast slow brief temporary permanent constant continuous frequent occasional daily weekly
monthly yearly annual hourly nightly
red blue green yellow orange purple pink brown black white grey gray gold golden silver beige cream
monday tuesday wednesday thursday friday saturday sunday
january february march april may june july august september october november december
spring summer autumn fall winter
north south east west northern southern eastern western northeast northwest southeast southwest

accept acceptable access accident account accurate achieve achievement act action active activity actor
actress actual add addition additional address admit adopt adult advance advanced advantage adventure
advertise advertisement advice advise affair affect afford afraid after afternoon again against age
aged agency agent ago agree agreement ahead aid aim air aircraft airline airport alarm album alcohol
alive all allow almost alone along aloud alphabet already also although always amaze amazed amazing
ambition ambulance among amount amuse amused amusing analysis analyze analyse ancient and anger angle
angry animal ankle anniversary announce announcement annoy annoyed annoying annual another answer anxious
any anybody anymore anyone anything anyway anywhere apart apartment apologize apology app appear
appearance apple application apply appointment appreciate approach approve area argue argument arm armed
army around arrange arrangement arrest arrival arrive arrow art article artist artistic as ash ashamed
aside ask asleep aspect assist assistant associate association assume athlete atmosphere attach attack
attempt attend attention attitude attract attraction attractive audience author authority auto automatic
automatically autumn available average avoid awake award aware away awful

baby back background backwards bacteria bad badly bag bake balance ball balloon ban banana band bank
bar barely bargain bark barn base baseball based basic basically basis basket basketball bath bathroom
battery battle bay be beach bean bear beard beat beautiful beauty because become bed bedroom bee beef
beer before beg begin beginning behave behavior behaviour behind being belief believe bell belong below
belt bench bend beneath benefit berry beside best bet better between beyond bicycle big bike bill
billion bin biology bird birth birthday biscuit bit bite bitter black blade blame blank blanket blind
block blog blond blood blow blue board boat body boil bold bomb bond bone bonus book booking boot border
bore bored boring born borrow boss both bother bottle bottom bounce bound bowl box boy boyfriend brain
branch brand brave bread break breakfast breast breath breathe breed breeze brick bridge brief briefly
bright brilliant bring broad broadcast broken brother brown brush bubble bucket budget bug build
building bulb bull bullet bunch burn burst bury bus bush business businessman busy but butcher butter
button buy buyer by bye

cab cabin cabinet cable cafe cage cake calculate calculation calendar call calm camera camp campaign
camping campus can cancel cancer candidate candle candy cap capable capacity capital captain capture car
card care career careful carefully careless carpet carrot carry cart cartoon case cash cast castle cat
catalog catalogue catch category cause cave ceiling celebrate celebration celebrity cell cellar cent
center centre century ceremony certain certainly chain chair chairman challenge chamber champion
championship chance change channel chapter character characteristic charge charity chart chase chat
cheap cheat check cheek cheer cheerful cheese chef chemical chemistry chest chew chicken chief child
childhood chip chocolate choice choir choose chop church cigarette cinema circle citizen city civil
claim clap classic classical classroom clause clean clear clearly clerk clever click client cliff climate
climb clinic clip clock close closed closely closet cloth clothes clothing cloud cloudy club clue coach
coal coast coat code coffee coin cold collect collection college color colour column combination combine
come comedy comfort comfortable command comment commercial commission commit committee common commonly
communicate communication community company compare comparison compete competition competitive competitor
complain complaint complete completely complex complicated computer concentrate concentration concept
concern concerned concert conclude conclusion concrete condition conduct conference confidence confident
confirm conflict confuse confused confusing confusion congratulate congress connect connection conscious
consequence consider consideration consist constant constantly construct construction consult consumer
contact contain container content contest context continent continue continuous contract contrast
contribute contribution control convenient conversation convert convince cook cooker cookie cooking cool
copy core corn corner correct correctly cost costume cottage cotton cough council count counter country
countryside county couple courage course court cousin cover cow crack craft crash crazy cream create
creation creative creature credit crew crime criminal crisis critic critical criticism criticize crop
cross crowd crowded crown cruel cruise crush cry crystal cultural culture cup cupboard cure curious curl
curly currency current currently curtain curve curved custom customer cut cute cycle

dad daily dairy damage damp dance dancer dancing danger dangerous dare dark darkness data database date
daughter dawn day dead deaf deal dealer dear death debate debt decade december decent decide decision
deck declare decline decorate decoration decrease deep deeply deer defeat defend defense defence define
definite definitely definition degree delay delete delicious delight delighted deliver delivery demand
democracy democratic demonstrate demonstration dentist deny department depend dependent deposit depress
depressed depressing depression depth describe description desert deserve design designer desire desk
dessert destination destroy destruction detail detailed detect detective determine determined develop
development device devil diagram dialogue diamond diary dictionary die diet differ difference different
differently difficult difficulty dig digital dining dinner dip direct direction directly director dirt
dirty disabled disadvantage disagree disappear disappoint disappointed disappointing disappointment
disaster disc discipline discount discover discovery discuss discussion disease dish dishonest disk
dislike display distance distant distinguish distribute distribution district disturb dive divide
division divorce do doctor document documentary dog dollar donate donation donkey door dot double doubt
down download downstairs downtown dozen draft drag dragon drama dramatic dramatically draw drawer drawing
dream dress dressed drill drink drive driver driving drop drug drum drunk dry duck due dull dump during
dust duty dvd

each eager ear early earn earth earthquake ease easily east eastern easy eat echo economic economy edge
edit edition editor educate educated education educational effect effective effectively efficiency
efficient effort egg eight eighteen eighth eighty either elbow elder elderly elect election electric
electrical electricity electronic element elephant elevator eleven else elsewhere email embarrass
embarrassed embarrassing emergency emotion emotional emphasis emphasize empire employ employee employer
employment empty enable encounter encourage end ending enemy energy engage engaged engine engineer
engineering enjoy enjoyable enormous enough ensure enter enterprise entertain entertainment enthusiasm
enthusiastic entire entirely entrance entry envelope environment environmental episode equal equally
equipment era error escape especially essay essential establish estate estimate etc euro even evening
event eventually ever every everybody everyday everyone everything everywhere evidence evil evolution
exact exactly exam examination examine example excellent except exception exchange excite excited
excitement exciting exclude excuse executive exercise exhibit exhibition exist existence exit expand
expect expectation expense expensive experience experienced experiment expert explain explanation explode
explore explosion export express expression extend extent external extra extraordinary extreme extremely
eye

fabric face facility fact factor factory fade fail failure fair fairly faith faithful fall false fame
familiar family famous fan fancy fantastic far fare farm farmer farming fashion fashionable fast fasten
fat father fault favor favour favorite favourite fear feather feature february fee feed feedback feel
feeling fellow female fence festival fetch fever few fiber fibre fiction field fifteen fifth fifty
fight fighter figure file fill film filter final finally finance financial find finding fine finger
finish fire firm firmly first fish fishing fist fit fitness five fix fixed flag flame flash flat flavor
flavour flight float flood floor flour flow flower flu fly focus fog fold folk follow following fond food
fool foot football for force forecast foreign forest forever forget forgive fork form formal format
former formula fort fortunately fortune forty forum forward found foundation founder fountain four
fourteen fourth fox frame frank free freedom freeze frequency frequent frequently fresh friday fridge
friend friendly friendship frighten frightened frightening frog from front frost frozen fruit fry fuel
full fully fun function fund funding funeral funny fur furious furniture further furthermore future

gain gallery gallon game gang gap garage garbage garden garlic gas gate gather gay gear gender gene
general generally generate generation generous genetic genius gentle gentleman genuine geography get
ghost giant gift gifted girl girlfriend give glad glance glass global globe glory glove glow go goal goat
god gold golden golf good goodbye goods govern government governor grab grace grade gradual gradually
graduate grain grand grandfather grandmother grant grape graph grass grateful gray great greatly green
greet grey grief grill grin grip grocery groom ground group grow growth guarantee guard guess guest
guidance guide guideline guilty guitar gun guy gym

habit hair half hall ham hammer hand handful handle hang happen happily happiness happy harbor harbour
hard hardly hardware harm harmful harmony harvest hat hate have he head headache headline headquarters
heal health healthy hear hearing heart heat heaven heavily heavy heel height helicopter hell hello helmet
help helpful her herb here hero hesitate hey hi hidden hide high highlight highly highway hill him
himself hint hip hire his historian historic historical history hit hobby hockey hold holder hole holiday
holy home homeless homework honest honestly honesty honey honor honour hook hope hopeful hopefully
horizon horn horrible horror horse hospital host hot hotel hour house household housing how however huge
human humor humour hundred hunger hungry hunt hunter hurry hurt husband

ice icon idea ideal identify identity ie if ignore ill illegal illness illustrate illustration image
imagination imagine immediate immediately immigrant impact impatient import importance important
impossible impress impressed impression impressive improve improvement in inch incident include including
income increase increasingly incredible indeed independence independent index indicate indication
individual indoor industrial industry infant infect infection inflation influence inform informal
information ingredient initial initially injury ink inn inner innocent innovation input inquiry insect
insert inside insight insist inspect inspire install instance instant instead institute institution
instruct instruction instructor instrument insult insurance intelligence intelligent intend intense
intention interact interest interested interesting interior internal international internet interpret
interrupt interview into introduce introduction invade invent invention invest investigate investigation
investment investor invisible invite involve involved involvement iron island issue it item its itself

jacket jail jam january jar jaw jazz jealous jeans jet jewel jewelry jewellery job join joint joke
journal journalist journey joy judge judgment juice july jump june jungle junior junk jury just justice

keep key keyboard kick kid kill killer kilometer kilometre kind king kingdom kiss kit kitchen knee knife
knit knock knot know knowledge

lab label labor laboratory labour lack ladder lady lake lamb lamp land landing landscape lane language
lap laptop large largely laser last late lately later latest latter laugh laughter launch laundry law
lawn lawyer lay layer lazy lead leader leadership leading leaf league lean leap learn learner learning
least leather leave lecture left leg legal legend leisure lemon lend length lens less lesson let letter
level liberty library license licence lid lie life lifestyle lift light lighting like likely limit
limitation limited line link lion lip liquid list listen listener literature liter litre little live
lively liver living load loan local locate location lock lodge log logic logical lonely long look loop
loose lord lorry lose loss lost lot loud loudly lounge love lovely lover low lower loyal luck lucky
luggage lump lunch lung luxury

machine mad magazine magic magnet mail main mainly maintain maintenance major majority make maker makeup
male mall mammal man manage management manager manner manual manufacture manufacturer many map marathon
march mark market marketing marriage married marry mask mass massive master match mate material math
mathematics matter mature maximum may maybe mayor me meal mean meaning means meanwhile measure
measurement meat mechanic mechanical medal media medical medicine medium meet meeting melt member
membership memory mental mention menu mess message metal meter method metre mexican middle midnight
might mild mile military milk mill million mind mine mineral minimum minister ministry minor minority
minute miracle mirror miss missile mission mistake mix mixed mixture mobile mode model moderate modern
modest mom moment monday money monitor monkey monster month monthly mood moon moral more moreover
morning mortgage most mostly mother motion motivate motivation motive motor motorcycle mount mountain
mouse mouth move movement movie much mud mug multiple multiply mum murder muscle museum mushroom music
musical musician must mutual my myself mystery myth

nail naked name narrow nation national native natural naturally nature navy near nearby nearly neat
necessarily necessary neck need needle negative neighbor neighborhood neighbour neither nephew nerve
nervous nest net network neutral never nevertheless new newly news newspaper next nice nicely nickname
night nightmare nine nineteen ninety no nobody nod noise noisy none noodle noon nor normal normally
north northern nose not note notebook nothing notice novel november now nowadays nowhere nuclear number
numerous nurse nut

oak obey object objective observe observer obtain obvious obviously occasion occasional occasionally
occupation occur ocean october odd of off offend offense offensive offer office officer official often
oh oil ok okay old olive olympic on once one onion online only onto open opening operate operation
operator opinion opponent opportunity oppose opposed opposite opposition option or oral orange orbit
order ordinary organ organic organization organize origin original originally other otherwise ought our
ours ourselves out outcome outdoor outer outfit outing outline output outside outstanding oven over
overall overcome overnight owe own owner ownership oxygen

pace pack package packet pad page pain painful paint painter painting pair palace pale palm pan panel
panic pants paper parade paragraph parallel parent park parking parliament part participant participate
particular particularly partly partner partnership party pass passage passenger passing passion passive
passport past pasta pat patch path patience patient pattern pause pay payment peace peaceful peak peanut
pear peasant peer pen penalty pencil penny pension people pepper per percent percentage perfect perfectly
perform performance perhaps period permanent permission permit person personal personality personally
personnel perspective persuade pet petrol phase philosophy phone photo photograph photographer
photography phrase physical physics piano pick picture pie piece pig pile pill pillow pilot pin pine pink
pint pipe pitch pity pizza place plain plan plane planet planning plant plastic plate platform play
player playground pleasant please pleased pleasure plenty plot plug plus pocket poem poet poetry point
poison polar pole police policeman policy polish polite political politician politics poll pollution pond
pool poor pop popular popularity population porch pork port portable portion portrait pose position
positive possess possession possibility possible possibly post poster pot potato potential potentially
pound pour poverty powder power powerful practical practice practise praise pray prayer preach precious
predict prefer preference pregnant preparation prepare presence present presentation preserve president
press pressure pretend pretty prevent previous previously price pride priest primarily primary prime
prince princess principal principle print printer prior priority prison prisoner privacy private prize
pro probable probably problem procedure proceed process produce producer product production profession
professional professor profile profit program programme progress project promise promote promotion proof
proper properly property proportion proposal propose protect protection protein protest proud prove
provide provider province psychological psychology pub public publication publicity publicly publish
publisher pudding pull pulse pump punch punish punishment pupil puppy purchase pure purple purpose purse
pursue push put puzzle

qualify quality quantity quarter queen question quick quickly quiet quietly quit quite quote

rabbit race racial racism rack radar radio rail railway rain rainbow raise range rank rapid rapidly rare
rarely rat rate rather ratio raw ray reach react reaction read reader reading ready real realistic
reality realize realise really rear reason reasonable recall receipt receive recent recently reception
recipe recipient recognize recognise recommend recommendation record recording recover recovery recruit
red reduce reduction refer reference reflect reflection reform refrigerator refuse regard regarding
region regional register regret regular regularly reject relate related relation relationship relative
relatively relax relaxed release relevant reliable relief relieve religion religious rely remain
remaining remark remarkable remember remind remote removal remove rent repair repeat replace reply
report reporter represent representation representative republic reputation request require requirement
rescue research researcher reservation reserve resident resign resist resistance resolve resort resource
respect respond response responsibility responsible rest restaurant result resume retail retire
retirement return review revolution revolutionary reward rhythm rib ribbon rice rich rid ride rider
ridiculous rifle right ring rip ripe rise risk rival river road roar roast rob robbery robot rock rocket
rod role roll roman romantic roof room root rope rose rot rough roughly round route routine row royal
rub rubber rubbish rude rug ruin rule ruler rumor rumour run runner running rural rush russian

sack sad sadly sadness safe safely safety sail sailor saint sake salad salary sale salmon salt salty same
sample sand sandwich satellite satisfaction satisfied satisfy saturday sauce sausage save saving say
scale scan scare scared scary scene schedule scholar scholarship school science scientific scientist
scissors scissors score scratch scream screen screw script sculpture sea seal search season seat second
secondary secret secretary section sector secure security see seed seek seem select selection self sell
seller senate senator send senior sense sensible sensitive sentence separate sequence series serious
seriously servant serve server service session set setting settle settlement seven seventeen seventh
seventy several sew sex sexual shade shadow shake shall shallow shame shape share sharp shave she shed
sheep sheet shelf shell shelter shift shine shiny ship shirt shock shocked shocking shoe shoot shooting
shop shopping shore short shortly shorts shot should shoulder shout show shower shut shy sibling sick
side sidewalk sigh sight sign signal signature silence silent silk silly silver similar similarly simple
simply sin since sing singer single sink sir sister sit site situation six sixteen sixth sixty size skate
ski skill skilled skin skip skirt sky slam slap slave sleep sleeve slice slight slightly slim slip slope
slot slow slowly small smart smash smell smile smoke smooth snack snake snap snow so soap soccer social
society sock soda sofa soft software soil solar soldier solid solution solve some somebody somehow
someone something sometimes somewhat somewhere son song soon sore sorry sort soul sound soup sour source
south southern space spare speak speaker special specialist species specific specifically speech speed
spell spelling spend spice spicy spider spill spin spine spirit spiritual spit split spoil sponsor spoon
sport spot spouse spray spread spring spy squad square squeeze stable stack stadium staff stage stain
stair stall stamp stand standard star stare start starve state statement station statue status stay
steady steak steal steam steel steer stem step stereo stick sticky stiff still sting stir stock stomach
stone stool stop storage store storm story stove straight strange stranger strap strategy straw
strawberry stream street strength strengthen stress stressed stretch strict strictly strike string strip
stripe stroke strong strongly structure struggle student studio study stuff stupid style subject
substance suburb subway succeed success successful successfully such suck sudden suddenly sue suffer
sugar suggest suggestion suit suitable suite sum summary summer sun sunday sunlight sunny sunset sunshine
super superior supermarket supper supply support supporter suppose supposed supreme sure surely surface
surgeon surgery surprise surprised surprising surround survey survive survivor suspect swallow swan swap
swear sweat sweater sweep sweet swell swim swimming swing switch sword symbol sympathy symptom system

table tablet tag tail tailor take tale talent talk tall tank tap tape target task taste tax taxi tea
teach teacher teaching team tear technical technique technology teenager teeth telephone television tell
temper temperature temple temporary ten tend tennis tense tension tent tenth term terms terrible terribly
territory terror terrorism terrorist test text textbook than thank thanks that the theater theatre their
theirs them theme themselves then theory therapy there therefore these they thick thief thigh thin thing
think thinking third thirst thirsty thirteen thirty this those though thought thousand thread threat
threaten three throat throne through throughout throw thumb thunder thursday thus tick ticket tide tidy
tie tiger tight tightly tile till time timetable tin tiny tip tire tired tissue title to toast tobacco
today toe together toilet tomato tomorrow ton tone tongue tonight too tool tooth top topic torch toss
total totally touch tough tour tourism tourist tournament toward towards towel tower town toy track
tractor trade tradition traditional traffic tragedy tragic trail trailer train trainer training transfer
transform translate translation transport transportation trap trash travel traveler traveller tray treasure
treat treatment tree trend trial triangle tribe trick trim trip troop tropical trouble trousers truck
true truly trunk trust truth try tube tuck tuesday tuition tune tunnel turkey turn turtle tv twelve
twenty twice twin twist two type typical typically tyre

ugly umbrella unable unaware uncle uncomfortable unconscious under understand understanding underwear undo
unemployment unexpected unfair unfortunate unfortunately unhappy uniform union unique unit unite united
unity universal universe university unknown unless unlike unlikely unlimited unload unlock unnecessary
unpleasant unreasonable unsure until unusual up update upgrade upon upper upset upstairs upward urban
urgent us usage use used useful user usual usually

vacation vacuum valid valley valuable value van variable variation variety various vary vast vegetable
vehicle version versus vertical very via victim victory video view viewer village villain vinegar violence
violent violet violin virtual virus visa visible vision visit visitor visual vital vitamin vocabulary
vocal voice volcano volleyball volume voluntary volunteer vote voter vowel voyage

wage wagon waist wait waiter wake walk wall wallet wander want war warehouse warm warmth warn warning
wash waste watch water waterfall wave wax way we weak weakness wealth wealthy weapon wear weather weave
web website wedding wednesday weed week weekend weekly weigh weight weird welcome welfare well west
western wet whale what whatever wheat wheel when whenever where whereas wherever whether which while
whip whisper whistle white who whoever whole whom whose why wide widely widow width wife wild wildlife
will willing win wind window wine wing winner winter wipe wire wisdom wise wish witch with within
without witness wolf woman wonder wonderful wood wooden wool word work worker working workout workplace
workshop world worldwide worm worried worry worse worship worst worth worthy would wound wrap wreck
wrist write writer writing wrong

yard yawn yeah year yell yellow yes yesterday yet yoga yogurt yoghurt you young youngster your yours
yourself youth zone zoo

awesome cool neat super mega ultra kinda sorta gonna wanna gotta dunno lemme gimme ain yay
nah haha hehe lol omg btw imo tbh fyi asap diy faq aka vs etc eg ie
mr mrs ms miss dr prof sir madam maam jr sr st ave rd blvd
don doesn didn won wouldn couldn shouldn isn aren wasn weren haven hasn hadn ve ll re d s t m
"""

A1_B1_BASELINE: frozenset[str] = frozenset(
    w.strip().lower() for w in _A1_B1_RAW.split() if w.strip()
)
