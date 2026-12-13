/* Didi's warmth: what makes a child feel seen and loved, not tested.
   - Praise is never the same twice in a row, praises the effort ("you kept trying"), and now and then
     remembers the child's own hobby and dream (saved on this laptop only, when the child talks about them).
   - A wrong answer is never "wrong": first "almost", then "let's do it together".
   - When an answer takes a moment, she says so at once ("good question, one second") instead of going quiet.
   - After answering a question, now and then she asks the child something back, so it is a conversation.
   - The lines she says most are prepared in her voice while she is quiet, so they play instantly. */
(function () {
  const P = window.Pragya, S = P.S;
  const L2 = (en, hi) => ({ en, hi });
  const last = {};
  /** One line from a list, never the same as last time. */
  function pick(kind, list) {
    if (list.length === 1) return list[0];
    let i; do { i = Math.floor(Math.random() * list.length); } while (i === last[kind]);
    last[kind] = i; return list[i];
  }
  const name = () => (S.student && S.student.name) || "";
  const fill = (line) => ({ en: line.en.replace(/\{name\}/g, name()), hi: line.hi.replace(/\{name\}/g, name()) });

  // Hobby and dream words (chat.json "when"): how she says them.
  const SAY = {
    cricket: L2("cricket", "क्रिकेट"), drawing: L2("drawing", "ड्रॉइंग"), padhna: L2("reading", "पढ़ना"), music: L2("music", "गाना"),
    dance: L2("dance", "डांस"), game: L2("games", "गेम"), cooking: L2("cooking", "खाना बनाना"), maths: L2("maths", "गणित"),
    science: L2("science", "विज्ञान"), computer: L2("computers", "कंप्यूटर"),
    doctor: L2("a doctor", "डॉक्टर"), teacher: L2("a teacher", "टीचर"), police: L2("a police officer", "पुलिस अफ़सर"),
    army: L2("a soldier", "फ़ौजी"), engineer: L2("an engineer", "इंजीनियर"), cricketer: L2("a cricketer", "क्रिकेटर"),
    scientist: L2("a scientist", "वैज्ञानिक"), nurse: L2("a nurse", "नर्स"), pilot: L2("a pilot", "पायलट"),
    kisan: L2("a farmer", "किसान"), artist: L2("an artist", "कलाकार"), singer: L2("a singer", "गायक"),
    ias: L2("an officer", "अफ़सर"), programmer: L2("a programmer", "प्रोग्रामर"), youtuber: L2("a YouTuber", "यूट्यूबर"),
    business: L2("a business owner", "बिज़नेस वाले"),
  };
  let wordsFor = null, words = {};
  async function myWords() {
    const sid = S.student && S.student.id;
    if (!sid) return {};
    if (wordsFor !== sid) { wordsFor = sid; try { words = (await P.api.my_words(sid)) || {}; } catch (e) { words = {}; } }
    return words;
  }
  P.refreshMyWords = () => { wordsFor = null; return myWords(); };
  const said = (w) => (w && SAY[w]) || null;

  const PRAISE = [
    L2("Correct! Well done.", "सही जवाब! शाबाश।"), L2("Yes! You got it.", "हाँ! बिल्कुल सही।"),
    L2("Super, {name}!", "बहुत बढ़िया, {name}!"), L2("Wow, that was quick!", "वाह, तुमने तो झट से कर लिया!"),
    L2("Perfect! I am proud of you.", "एकदम सही! मुझे तुम पर गर्व है।"), L2("Great thinking!", "क्या सोचा है! बढ़िया।"),
    L2("You are learning so fast, {name}!", "तुम तो बहुत तेज़ी से सीख रहे हो, {name}!"),
  ];
  const AFTER_TRYING = [
    L2("See! You kept trying and got it right. That is how we learn.", "देखा! तुमने हार नहीं मानी, और सही कर लिया। ऐसे ही सीखते हैं।"),
    L2("Yes! Trying again was the right thing to do.", "हाँ! दोबारा कोशिश करना ही सही था। शाबाश!"),
    L2("Well done! Mistakes help us learn.", "बहुत अच्छे! गलती से ही तो हम सीखते हैं।"),
  ];
  const DONE = [
    L2("Well done!", "शाबाश!"), L2("Great job!", "बहुत बढ़िया काम!"), L2("You did it, {name}!", "तुमने कर दिखाया, {name}!"),
    L2("That was very good.", "यह बहुत अच्छा था।"),
  ];
  const ALMOST = [
    L2("Almost! Look once more.", "लगभग! एक बार और ध्यान से देखो।"), L2("Not this one. No problem, try again!", "यह नहीं। कोई बात नहीं, फिर से कोशिश करो!"),
    L2("Hmm, close! Try one more time.", "हम्म, करीब हो! एक बार और।"),
  ];
  const TOGETHER = [
    L2("No problem, let's do it together.", "कोई बात नहीं, चलो साथ में करते हैं।"),
    L2("It's okay. I will help you.", "ठीक है, मैं मदद करती हूँ।"),
  ];
  const THINK = [
    L2("Good question! One second.", "अच्छा सवाल! एक सेकंड।"), L2("Let me think…", "सोचने दो…"),
    L2("Nice question, {name}! Let me see.", "वाह, अच्छा सवाल {name}! देखती हूँ।"), L2("Hmm, one moment.", "हम्म, एक पल रुको।"),
  ];
  const ASK_BACK = [
    { q: L2("Did you know this before?", "क्या तुम्हें यह पहले पता था?"),
      yes: L2("Wow, you already knew it!", "वाह, तुम तो पहले से जानते थे!"), no: L2("Now you know something new!", "अब तुमने कुछ नया सीख लिया!") },
    { q: L2("Was that easy to understand?", "क्या यह आसानी से समझ आया?"),
      yes: L2("Great! Ask me anything else.", "बढ़िया! और कुछ भी पूछो।"), no: null },
    { q: L2("Do you want to ask one more?", "एक और सवाल पूछना है?"),
      yes: L2("Go on, I am listening.", "पूछो, मैं सुन रही हूँ।"), no: L2("Okay! Tap me any time.", "ठीक है! कभी भी मुझे दबा देना।") },
  ];

  /** Praise for a right answer. `tries` = wrong answers before it (effort counts more than speed). */
  P.praise = function (tries) {
    if (tries > 0) return fill(pick("after", AFTER_TRYING));
    const w = words, dream = said(w.dream), like = said(w.likes);
    if ((dream || like) && Math.random() < 0.2 && !P._likedOnce) { // sometimes, and once a session: precious, not repeated
      P._likedOnce = true;
      if (dream) return L2(`Correct! Keep learning like this, and one day you will be a great ${dream.en.replace(/^an? /, "")}!`, `सही! ऐसे ही सीखते रहो, एक दिन तुम बढ़िया ${dream.hi} बनोगे!`);
      return L2(`Correct! Just like ${like.en}, practice makes it easy.`, `सही! ${like.hi} की तरह, यह भी अभ्यास से आसान हो जाता है।`);
    }
    return fill(pick("praise", PRAISE));
  };
  P.praiseDone = () => fill(pick("done", DONE));
  /** A gentle line before the hint: "almost" first, then "together". */
  P.gentle = (wrong) => fill(wrong >= 2 ? pick("together", TOGETHER) : pick("almost", ALMOST));
  P.thinkingLine = () => fill(pick("think", THINK));
  /** Join two {en,hi} lines into one. */
  P.joinLines = (a, b) => ({ en: `${a.en || ""} ${b.en || ""}`.trim(), hi: `${a.hi || ""} ${b.hi || ""}`.trim() });

  /** After an answer, sometimes ask the child something back (every other answer, never twice the same). */
  let answers = 0;
  P.askBack = async function () {
    answers++;
    if (answers % 2 || !(S.caps && S.caps.stt.available) || S.busy) return false;
    const a = pick("askback", ASK_BACK);
    await P.say(a.q, { remember: false });
    S.pendingYes = () => (a.yes ? P.say(a.yes, { remember: false }) : Promise.resolve()).then(() => P.converse(7));
    S.pendingNo = a.no ? () => P.say(a.no, { remember: false }) : () => P.explainAgain("simpler");
    P.converse(6, P.YESNO);
    return true;
  };

  /** A hobby or dream line for "welcome back" (once in a while). */
  P.likesHello = function () {
    const dream = said(words.dream), like = said(words.likes);
    if (Math.random() < 0.5) return null;
    if (dream) return L2(` Future ${dream.en.replace(/^an? /, "")}, ready to learn?`, ` हमारे भविष्य के ${dream.hi}, सीखने के लिए तैयार?`);
    if (like) return L2(` Did you play some ${like.en} today?`, ` आज ${like.hi} किया?`);
    return null;
  };

  // Load the child's words as soon as a child is chosen, and warm up her most-said lines a little after start.
  setInterval(() => { if (S.student && wordsFor !== S.student.id) myWords(); }, 3000);
  setTimeout(() => {
    const V = window.PragyaVoice; if (!V || !V.prewarm) return;
    const lines = [].concat(PRAISE.slice(0, 4), DONE.slice(0, 2), ALMOST.slice(0, 2), THINK.slice(0, 2), ASK_BACK.map((a) => a.q),
      [L2("Did you understand?", "समझ आया?"), L2("Is it clear now?", "अब समझ आया?")]);
    V.prewarm(lines.map(fill), S.lang || "hi");
  }, 25000);
})();
