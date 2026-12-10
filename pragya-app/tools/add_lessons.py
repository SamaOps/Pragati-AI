"""Add the second set of lessons (two per stage) to ui/content/curriculum.json. Safe to run again:
lessons that already exist are left alone. Run: python tools/add_lessons.py"""
from __future__ import annotations

import json
from pathlib import Path

CUR = Path(__file__).resolve().parents[1] / "ui" / "content" / "curriculum.json"


def t(en, hi):
    return {"en": en, "hi": hi}


def talk(say, simple, example, pic=None, scene=None):
    st = {"kind": "talk", "say": say, "simple": simple, "example": example}
    if scene:
        st["scene"] = scene
    st["pic"] = pic or "laptop"
    return st


def quiz(say, options, answer, hint, hint2, simple, example, scene=None):
    st = {"kind": "quiz", "say": say, "options": [{"id": o[0], "icon": o[1], "label": o[2]} for o in options],
          "answer": answer, "hint": hint, "hint2": hint2, "simple": simple, "example": example}
    if scene:
        st["scene"] = scene
    return st


def game(name, say, **kw):
    return {"kind": "game", "game": name, "say": say, **kw}


def pair(icon, en, hi):
    return {"icon": icon, "label": t(en, hi)}


def item(icon, en, hi, bin_, why=None):
    it = {"icon": icon, "label": t(en, hi), "bin": bin_}
    if why:
        it["why"] = why
    return it


def step(icon, en, hi):
    return {"icon": icon, "label": t(en, hi)}


NEW = {
    "L0": [
        {"id": "l0_onoff", "icon": "🔌", "title": t("Turn on and turn off", "चालू और बंद करना"), "steps": [
            talk(t("To start the laptop, press the power button once. Then wait. The screen will light up.",
                   "लैपटॉप चालू करने के लिए पावर बटन एक बार दबाओ। फिर थोड़ा रुको। स्क्रीन जल उठेगी।"),
                 t("Press the power button one time and wait.", "पावर बटन एक बार दबाओ और रुको।"),
                 t("It is like switching on a fan. Press once, then it starts by itself.",
                   "जैसे पंखे का स्विच दबाते हो। एक बार दबाओ, फिर वह खुद चलने लगता है।"), pic="power"),
            talk(t("To turn it off, do not pull the wire. Click Start, then Power, then Shut down.",
                   "बंद करने के लिए तार मत खींचो। Start दबाओ, फिर Power, फिर Shut down।"),
                 t("Start, then Power, then Shut down.", "Start, फिर Power, फिर Shut down।"),
                 t("We close a shop properly before going home. The laptop also needs to close its work first.",
                   "घर जाने से पहले दुकान ठीक से बंद करते हैं। लैपटॉप को भी पहले अपना काम बंद करना होता है।"),
                 pic="shutdown"),
            game("order", t("Put the steps in order. How do we shut down the laptop?",
                            "कदम सही क्रम में लगाओ। लैपटॉप बंद कैसे करते हैं?"),
                 steps=[step("🪟", "Click Start", "Start दबाओ"), step("⏻", "Click Power", "Power दबाओ"),
                        step("🌙", "Click Shut down", "Shut down दबाओ"),
                        step("⬛", "Wait till the screen is dark", "स्क्रीन काली होने तक रुको")]),
            quiz(t("What is the right way to turn off the laptop?", "लैपटॉप बंद करने का सही तरीका क्या है?"),
                 [("a", "🔌", t("Pull out the charger", "चार्जर खींच दो")),
                  ("b", "🪟", t("Start, Power, Shut down", "Start, Power, Shut down")),
                  ("c", "✊", t("Hit the laptop", "लैपटॉप को मारो"))], "b",
                 t("Pulling the wire does not turn it off properly.", "तार खींचने से लैपटॉप ठीक से बंद नहीं होता।"),
                 t("It starts with the Start button.", "यह Start बटन से शुरू होता है।"),
                 t("Shut down from the Start button.", "Start बटन से Shut down करो।"),
                 t("Like saying bye before leaving, the laptop needs Shut down before it sleeps.",
                   "जैसे जाने से पहले बाय बोलते हैं, वैसे लैपटॉप को सोने से पहले Shut down चाहिए।")),
        ]},
        {"id": "l0_match", "icon": "🧩", "title": t("Laptop parts game", "लैपटॉप के हिस्सों का खेल"), "steps": [
            talk(t("Let us play a memory game. Find each picture and its name.",
                   "चलो याद रखने का खेल खेलते हैं। हर तस्वीर और उसका नाम ढूँढो।"),
                 t("Turn two cards. If they match, they stay open.", "दो कार्ड पलटो। जोड़ी बने तो खुले रहेंगे।"),
                 t("It is like finding two same socks in a pile of clothes.", "जैसे कपड़ों के ढेर में एक जैसे दो मोज़े ढूँढते हो।"),
                 scene=["🃏", "💻", "🃏"]),
            game("match", t("Tap a card to turn it. Find the pairs!", "कार्ड दबाकर पलटो। जोड़ियाँ ढूँढो!"),
                 pairs=[pair("🖥️", "Screen", "स्क्रीन"), pair("⌨️", "Keyboard", "कीबोर्ड"),
                        pair("🖐️", "Touchpad", "टचपैड"), pair("🔌", "Charger", "चार्जर"),
                        pair("⏻", "Power button", "पावर बटन"), pair("📷", "Camera", "कैमरा")]),
            {"kind": "quiz", "pic": "laptop", "hotspots": True, "answer": "camera",
             "say": t("Now tap the camera on the picture.", "अब तस्वीर में कैमरा दबाओ।"),
             "hint": t("The camera is a small dot above the screen.", "कैमरा स्क्रीन के ऊपर एक छोटा बिंदु है।"),
             "hint2": t("Look at the very top, in the middle.", "बिल्कुल ऊपर, बीच में देखो।"),
             "simple": t("The camera is the small dot at the top.", "कैमरा ऊपर वाला छोटा बिंदु है।"),
             "example": t("It is like the small eye on top of a phone.", "यह फ़ोन के ऊपर वाली छोटी आँख जैसा है।")},
            quiz(t("Where does a pen drive go?", "पेन ड्राइव कहाँ लगती है?"),
                 [("a", "🖥️", t("In the screen", "स्क्रीन में")), ("b", "🔌", t("In the USB port", "USB पोर्ट में")),
                  ("c", "🖐️", t("On the touchpad", "टचपैड पर"))], "b",
                 t("It goes in a small hole on the side.", "यह साइड के छोटे छेद में लगती है।"),
                 t("Its name starts with U.", "उसका नाम U से शुरू होता है।"),
                 t("A pen drive goes in the USB port.", "पेन ड्राइव USB पोर्ट में लगती है।"),
                 t("Like a plug goes in a plug point, a pen drive goes in the USB port.",
                   "जैसे प्लग, प्लग पॉइंट में लगता है, वैसे पेन ड्राइव USB पोर्ट में।")),
        ]},
    ],
    "L1": [
        {"id": "l1_hover", "icon": "✨", "title": t("Point without clicking", "बिना क्लिक किए तीर ले जाना"), "steps": [
            talk(t("Sometimes we only move the arrow over something, without clicking. This is called pointing.",
                   "कभी-कभी हम बिना क्लिक किए बस तीर किसी चीज़ पर ले जाते हैं। इसे पॉइंट करना कहते हैं।"),
                 t("Move the arrow. Do not press.", "तीर ले जाओ। दबाना नहीं है।"),
                 t("It is like pointing your finger at a mango in a shop, without picking it up.",
                   "जैसे दुकान में आम की तरफ़ उंगली दिखाते हो, पर उठाते नहीं।"), pic="click"),
            game("hover", t("Move the arrow over each star to light it. Do not click!",
                            "हर तारे पर तीर ले जाओ, तारा चमकेगा। क्लिक मत करना!"), count=6),
            quiz(t("What does pointing mean?", "पॉइंट करने का मतलब क्या है?"),
                 [("a", "➡️", t("Moving the arrow over something", "किसी चीज़ पर तीर ले जाना")),
                  ("b", "👆👆", t("Pressing two times", "दो बार दबाना")),
                  ("c", "🖱️", t("Pressing the right button", "दायाँ बटन दबाना"))], "a",
                 t("In pointing, we do not press anything.", "पॉइंट करने में कुछ भी दबाते नहीं।"),
                 t("You did it with the stars.", "तारों वाले खेल में तुमने यही किया।"),
                 t("Pointing is only moving the arrow.", "पॉइंट करना मतलब बस तीर ले जाना।"),
                 t("Like showing with your finger, not touching.", "जैसे उंगली से दिखाना, छूना नहीं।")),
        ]},
        {"id": "l1_champion", "icon": "🏆", "title": t("Mouse champion", "माउस चैंपियन"), "steps": [
            talk(t("You know click, double-click and drag. Let us play all of them once more, a little faster!",
                   "तुम्हें क्लिक, डबल क्लिक और खींचना आता है। चलो सब एक बार फिर खेलते हैं, थोड़ा तेज़!"),
                 t("Three games, one after the other.", "तीन खेल, एक के बाद एक।"),
                 t("Like a cricket player practises every day to become a champion.",
                   "जैसे क्रिकेट खिलाड़ी चैंपियन बनने के लिए रोज़ खेलता है।"), scene=["🎈", "🎁", "🍎", "🏆"]),
            game("balloons", t("Pop 10 balloons. One click each!", "10 गुब्बारे फोड़ो। हर एक पर एक क्लिक!"), count=10),
            game("gifts", t("Open 6 gifts with a double-click.", "डबल क्लिक से 6 तोहफ़े खोलो।"), count=6),
            game("drag", t("Drag all the fruits into the basket.", "सारे फल खींचकर टोकरी में डालो।"), count=5),
            quiz(t("To open a folder, what do you do?", "फ़ोल्डर खोलने के लिए क्या करते हो?"),
                 [("a", "👆👆", t("Double-click", "डबल क्लिक")), ("b", "🖱️", t("Right-click", "राइट क्लिक")),
                  ("c", "🌀", t("Scroll", "स्क्रॉल"))], "a",
                 t("Think of the gift game.", "तोहफ़ों वाला खेल याद करो।"),
                 t("Click-click, two times quickly.", "क्लिक-क्लिक, दो बार जल्दी।"),
                 t("Double-click opens things.", "डबल क्लिक से चीज़ें खुलती हैं।"),
                 t("Like knocking twice on a door to open it.", "जैसे दरवाज़ा खुलवाने के लिए दो बार खटखटाते हो।")),
        ]},
    ],
    "L2": [
        {"id": "l2_numbers", "icon": "🔢", "title": t("Numbers on the keyboard", "कीबोर्ड पर नंबर"), "steps": [
            talk(t("The numbers 1 to 0 are in the top row of the keyboard, above the letters.",
                   "1 से 0 तक के नंबर कीबोर्ड की सबसे ऊपर वाली लाइन में हैं, अक्षरों के ऊपर।"),
                 t("Numbers are in the top row.", "नंबर सबसे ऊपर वाली लाइन में हैं।"),
                 t("Like the top shelf in a cupboard, numbers sit on top.", "जैसे अलमारी का ऊपर वाला खाना, नंबर सबसे ऊपर रहते हैं।"),
                 pic="keyboard"),
            game("keyfind", t("Press the number you see!", "जो नंबर दिखे, वह दबाओ!"), count=8, pool="1234567890"),
            quiz(t("Where are the number keys?", "नंबर वाले बटन कहाँ हैं?"),
                 [("a", "⬆️", t("In the top row", "सबसे ऊपर वाली लाइन में")),
                  ("b", "⬇️", t("In the bottom row", "सबसे नीचे वाली लाइन में")),
                  ("c", "🖥️", t("On the screen", "स्क्रीन पर"))], "a",
                 t("Look above the letters.", "अक्षरों के ऊपर देखो।"), t("Up, up, the very top!", "ऊपर, सबसे ऊपर!"),
                 t("Numbers are in the top row.", "नंबर सबसे ऊपर वाली लाइन में हैं।"),
                 t("Like the top shelf of a cupboard.", "जैसे अलमारी का सबसे ऊपर का खाना।")),
        ]},
        {"id": "l2_shortcuts", "icon": "⚡", "title": t("Magic shortcut keys", "जादुई शॉर्टकट बटन"), "steps": [
            talk(t("Shortcuts are quick tricks. Hold Ctrl, then press a letter. Ctrl and C copies. Ctrl and V pastes.",
                   "शॉर्टकट जल्दी काम करने की तरकीब है। Ctrl दबाकर रखो, फिर कोई अक्षर दबाओ। Ctrl और C से कॉपी होता है। Ctrl और V से पेस्ट।"),
                 t("Ctrl and C to copy. Ctrl and V to paste.", "Ctrl और C से कॉपी। Ctrl और V से पेस्ट।"),
                 t("Copy is like taking a photocopy. Paste is putting that copy somewhere new.",
                   "कॉपी फ़ोटोकॉपी करने जैसा है। पेस्ट मतलब उस कॉपी को नई जगह रखना।"), scene=["⌨️", "📄", "📄"]),
            talk(t("Made a mistake? Press Ctrl and Z. Your last change goes back. Ctrl and S saves your work.",
                   "गलती हो गई? Ctrl और Z दबाओ। आख़िरी बदलाव वापस हो जाएगा। Ctrl और S से काम सेव होता है।"),
                 t("Ctrl and Z undoes. Ctrl and S saves.", "Ctrl और Z से वापस। Ctrl और S से सेव।"),
                 t("Ctrl and Z is like a rubber that removes your last line.", "Ctrl और Z रबर जैसा है, जो आख़िरी लाइन मिटा देता है।"),
                 scene=["⌨️", "↩️", "💾"]),
            game("match", t("Match each shortcut with its job.", "हर शॉर्टकट को उसके काम से मिलाओ।"),
                 pairs=[pair("Ctrl+C", "Copy", "कॉपी"), pair("Ctrl+V", "Paste", "पेस्ट"),
                        pair("Ctrl+Z", "Undo", "वापस करो"), pair("Ctrl+S", "Save", "सेव")]),
            quiz(t("You removed a word by mistake. What do you press?", "गलती से एक शब्द मिट गया। क्या दबाओगे?"),
                 [("a", "📄", t("Ctrl and C", "Ctrl और C")), ("b", "↩️", t("Ctrl and Z", "Ctrl और Z")),
                  ("c", "📋", t("Ctrl and V", "Ctrl और V"))], "b",
                 t("You want to go back.", "तुम्हें वापस जाना है।"), t("It is the rubber key: Z.", "यह रबर वाला बटन है: Z।"),
                 t("Ctrl and Z brings it back.", "Ctrl और Z से वापस आ जाता है।"),
                 t("Like using a rubber to fix your copy.", "जैसे कॉपी में रबर से ठीक करते हो।")),
        ]},
    ],
    "L3": [
        {"id": "l3_buttons", "icon": "🗔", "title": t("Small, big, close", "छोटा, बड़ा, बंद"), "steps": [
            talk(t("Every window has three buttons at the top right. The line makes it small. The square makes it big. The cross closes it.",
                   "हर विंडो में ऊपर दाईं ओर तीन बटन होते हैं। लाइन से विंडो छोटी होती है। चौकोर से बड़ी। क्रॉस से बंद।"),
                 t("Line: small. Square: big. Cross: close.", "लाइन: छोटा। चौकोर: बड़ा। क्रॉस: बंद।"),
                 t("Like a door: you can keep it half open, fully open, or close it.",
                   "जैसे दरवाज़ा: आधा खोल सकते हो, पूरा खोल सकते हो, या बंद कर सकते हो।"), pic="window"),
            game("match", t("Match each button with what it does.", "हर बटन को उसके काम से मिलाओ।"),
                 pairs=[pair("—", "Make small", "छोटा करो"), pair("□", "Make big", "बड़ा करो"), pair("✕", "Close", "बंद करो")]),
            quiz(t("Which button closes a window?", "कौन सा बटन विंडो बंद करता है?"),
                 [("a", "—", t("The line", "लाइन")), ("b", "□", t("The square", "चौकोर")), ("c", "✕", t("The cross", "क्रॉस"))], "c",
                 t("It looks like the letter X.", "यह X अक्षर जैसा दिखता है।"), t("It is the last one, on the right.", "यह सबसे आख़िरी है, दाईं ओर।"),
                 t("The cross closes.", "क्रॉस से बंद होता है।"),
                 t("A cross on a paper means stop. Here it means close.", "कागज़ पर क्रॉस का मतलब रुको। यहाँ मतलब बंद करो।")),
        ]},
        {"id": "l3_taskbar", "icon": "📌", "title": t("The taskbar", "टास्कबार"), "steps": [
            talk(t("The long bar at the bottom of the screen is the taskbar. Start, your open apps, Wi-Fi, sound, battery and time are here.",
                   "स्क्रीन के सबसे नीचे वाली लंबी पट्टी टास्कबार है। इसमें Start, खुले ऐप, वाई-फ़ाई, आवाज़, बैटरी और समय होते हैं।"),
                 t("The taskbar is the bar at the bottom.", "टास्कबार नीचे वाली पट्टी है।"),
                 t("It is like the dashboard of a bus. The driver sees speed and petrol there.",
                   "यह बस के डैशबोर्ड जैसा है। ड्राइवर वहाँ स्पीड और पेट्रोल देखता है।"), pic="desktop"),
            game("match", t("Find each taskbar sign and its name.", "टास्कबार के हर निशान और उसका नाम ढूँढो।"),
                 pairs=[pair("🔋", "Battery", "बैटरी"), pair("📶", "Wi-Fi", "वाई-फ़ाई"), pair("🔊", "Sound", "आवाज़"),
                        pair("🪟", "Start", "Start"), pair("📁", "Files", "फ़ाइलें"), pair("🕒", "Time", "समय")]),
            quiz(t("Where can you see how much battery is left?", "बैटरी कितनी बची है, यह कहाँ दिखता है?"),
                 [("a", "📌", t("On the taskbar, bottom right", "टास्कबार पर, नीचे दाईं ओर")),
                  ("b", "🎨", t("Inside Paint", "Paint के अंदर")), ("c", "⌨️", t("On the keyboard", "कीबोर्ड पर"))], "a",
                 t("Look at the bar at the bottom.", "नीचे वाली पट्टी देखो।"), t("Bottom, right side, near the time.", "नीचे, दाईं ओर, समय के पास।"),
                 t("The battery sign is on the taskbar.", "बैटरी का निशान टास्कबार पर है।"),
                 t("Like a phone shows battery at the top, a laptop shows it at the bottom.",
                   "जैसे फ़ोन ऊपर बैटरी दिखाता है, लैपटॉप नीचे दिखाता है।")),
        ]},
    ],
    "L4": [
        {"id": "l4_types", "icon": "🗂️", "title": t("Kinds of files", "फ़ाइलों के प्रकार"), "steps": [
            talk(t("A file can be writing, a photo, a song or a video. The small picture on the file tells you which kind it is.",
                   "फ़ाइल में लिखावट, फ़ोटो, गाना या वीडियो हो सकता है। फ़ाइल पर बनी छोटी तस्वीर बताती है कि वह किस तरह की है।"),
                 t("Look at the small picture on the file.", "फ़ाइल पर बनी छोटी तस्वीर देखो।"),
                 t("Like covers of notebooks: maths cover, drawing cover. The cover tells what is inside.",
                   "जैसे कॉपियों के कवर: गणित का, ड्राइंग का। कवर बताता है अंदर क्या है।"), scene=["📄", "🖼️", "🎵", "🎬"]),
            game("match", t("Match each file picture with its kind.", "हर फ़ाइल की तस्वीर को उसके प्रकार से मिलाओ।"),
                 pairs=[pair("📄", "Writing", "लिखावट"), pair("🖼️", "Photo", "फ़ोटो"), pair("🎵", "Song", "गाना"),
                        pair("🎬", "Video", "वीडियो"), pair("📕", "PDF book", "PDF किताब")]),
            quiz(t("Which file is a photo?", "कौन सी फ़ाइल फ़ोटो है?"),
                 [("a", "🎵", t("The music note", "संगीत वाला निशान")), ("b", "🖼️", t("The picture frame", "तस्वीर वाला फ़्रेम")),
                  ("c", "📄", t("The paper", "कागज़"))], "b",
                 t("A photo goes in a frame.", "फ़ोटो फ़्रेम में लगती है।"), t("Look for the frame with a picture.", "तस्वीर वाला फ़्रेम ढूँढो।"),
                 t("The frame means photo.", "फ़्रेम मतलब फ़ोटो।"),
                 t("Like the photo frame on the wall at home.", "जैसे घर की दीवार पर फ़ोटो का फ़्रेम।")),
        ]},
        {"id": "l4_names", "icon": "🏷️", "title": t("Give good names", "अच्छे नाम रखना"), "steps": [
            talk(t("Give every file a clear name, like Maths homework. Then you can find it quickly later.",
                   "हर फ़ाइल को साफ़ नाम दो, जैसे Maths homework। फिर बाद में जल्दी मिल जाएगी।"),
                 t("A clear name helps you find the file.", "साफ़ नाम से फ़ाइल जल्दी मिलती है।"),
                 t("Like writing your name and subject on your notebook.", "जैसे कॉपी पर अपना नाम और विषय लिखते हो।"),
                 scene=["📁", "🏷️", "🔎"]),
            game("sort", t("Is it a good name? Tap a name, then its basket.", "अच्छा नाम है या नहीं? नाम दबाओ, फिर उसकी टोकरी।"),
                 bins=[{"id": "good", "icon": "👍", "label": t("Good name", "अच्छा नाम"), "color": "#16A34A"},
                       {"id": "bad", "icon": "👎", "label": t("Hard to find", "ढूँढना मुश्किल"), "color": "#DC2626"}],
                 items=[item("📄", "Maths homework", "Maths homework", "good"),
                        item("📄", "Science notes", "Science notes", "good"),
                        item("🖼️", "Holi photo 2026", "Holi photo 2026", "good"),
                        item("📄", "asdfgh", "asdfgh", "bad", t("asdfgh tells nothing about the file.", "asdfgh से फ़ाइल के बारे में कुछ पता नहीं चलता।")),
                        item("📁", "New folder (7)", "New folder (7)", "bad", t("Which folder? Nobody can tell.", "कौन सा फ़ोल्डर? कोई नहीं बता सकता।")),
                        item("📄", "xyz", "xyz", "bad")]),
            quiz(t("Which name is best for your leave letter?", "छुट्टी की चिट्ठी के लिए कौन सा नाम सबसे अच्छा है?"),
                 [("a", "📄", t("abc", "abc")), ("b", "📄", t("Leave letter", "Leave letter")), ("c", "📄", t("File 1", "File 1"))], "b",
                 t("Which name tells what is inside?", "कौन सा नाम बताता है कि अंदर क्या है?"),
                 t("It has the word letter in it.", "उसमें letter शब्द है।"),
                 t("Leave letter tells what it is.", "Leave letter से पता चलता है कि यह क्या है।"),
                 t("Like a lunch box with your name on it. Nobody mixes it up.", "जैसे नाम लिखा टिफ़िन। कोई गड़बड़ नहीं करता।")),
        ]},
    ],
    "L5": [
        {"id": "l5_notepad", "icon": "📝", "title": t("Write in Notepad", "Notepad में लिखो"), "steps": [
            talk(t("Notepad is a simple app for writing. Open it, type your words, then press Ctrl and S to save.",
                   "Notepad लिखने का आसान ऐप है। इसे खोलो, अपने शब्द लिखो, फिर सेव करने के लिए Ctrl और S दबाओ।"),
                 t("Open, type, save.", "खोलो, लिखो, सेव करो।"),
                 t("Notepad is like a rough copy on the laptop.", "Notepad लैपटॉप की रफ़ कॉपी जैसा है।"), scene=["📝", "⌨️", "💾"]),
            game("order", t("Put the steps in order to write and save a note.", "नोट लिखकर सेव करने के कदम सही क्रम में लगाओ।"),
                 steps=[step("🪟", "Click Start", "Start दबाओ"), step("🔎", "Type Notepad", "Notepad लिखो"),
                        step("📝", "Open Notepad", "Notepad खोलो"), step("⌨️", "Type your words", "अपने शब्द लिखो"),
                        step("💾", "Press Ctrl and S", "Ctrl और S दबाओ")]),
            {"kind": "typing", "say": t("Now type these lines.", "अब ये लाइनें लिखो।"),
             "lines": ["My name is on my laptop.", "I can save my work."]},
            quiz(t("How do you save in Notepad?", "Notepad में सेव कैसे करते हो?"),
                 [("a", "💾", t("Ctrl and S", "Ctrl और S")), ("b", "↩️", t("Ctrl and Z", "Ctrl और Z")),
                  ("c", "✕", t("Just close it", "बस बंद कर दो"))], "a",
                 t("S is for Save.", "S मतलब Save।"), t("Ctrl and the letter S.", "Ctrl और S अक्षर।"),
                 t("Ctrl and S saves.", "Ctrl और S से सेव होता है।"),
                 t("Saving is like putting your copy in your bag before going home.", "सेव करना घर जाने से पहले कॉपी बैग में रखने जैसा है।")),
        ]},
        {"id": "l5_which_tool", "icon": "🧰", "title": t("Which app for which job?", "कौन सा काम, कौन सा ऐप?"), "steps": [
            talk(t("Every app does one job. Paint is for drawing. Calculator is for sums. Notepad is for writing. Settings changes the laptop.",
                   "हर ऐप का एक काम है। Paint ड्रॉइंग के लिए। Calculator जोड़-घटाने के लिए। Notepad लिखने के लिए। Settings से लैपटॉप की चीज़ें बदलते हैं।"),
                 t("One app, one job.", "एक ऐप, एक काम।"),
                 t("Like a school bag: pencil box for writing, colours for drawing.", "जैसे स्कूल बैग: लिखने के लिए पेंसिल, ड्रॉइंग के लिए रंग।"),
                 scene=["🎨", "🧮", "📝", "⚙️"]),
            game("match", t("Match each app with its job.", "हर ऐप को उसके काम से मिलाओ।"),
                 pairs=[pair("🎨", "Draw a picture", "तस्वीर बनाओ"), pair("🧮", "Add numbers", "नंबर जोड़ो"),
                        pair("📝", "Write a note", "नोट लिखो"), pair("⚙️", "Change the laptop", "लैपटॉप की सेटिंग बदलो")]),
            quiz(t("You want to add 245 and 380. Which app will you open?", "तुम्हें 245 और 380 जोड़ना है। कौन सा ऐप खोलोगे?"),
                 [("a", "🎨", t("Paint", "Paint")), ("b", "🧮", t("Calculator", "Calculator")), ("c", "📝", t("Notepad", "Notepad"))], "b",
                 t("Which app does sums?", "कौन सा ऐप जोड़ करता है?"), t("It has numbers on it.", "उस पर नंबर बने हैं।"),
                 t("Calculator does sums.", "Calculator जोड़ करता है।"),
                 t("Like the calculator a shopkeeper uses.", "जैसे दुकानदार कैलकुलेटर से हिसाब करता है।")),
        ]},
    ],
    "L6": [
        {"id": "l6_search", "icon": "🔎", "title": t("Search the internet", "इंटरनेट पर खोजो"), "steps": [
            talk(t("To find something, open the browser, type a few clear words in the search box, and press Enter.",
                   "कुछ ढूँढना हो तो ब्राउज़र खोलो, खोज वाले डिब्बे में कुछ साफ़ शब्द लिखो, और Enter दबाओ।"),
                 t("Open the browser, type, press Enter.", "ब्राउज़र खोलो, लिखो, Enter दबाओ।"),
                 t("Like asking the librarian for a book by its name.", "जैसे लाइब्रेरी में किताब का नाम बताकर किताब माँगते हो।"),
                 pic="internet"),
            game("order", t("Put the search steps in order.", "खोजने के कदम सही क्रम में लगाओ।"),
                 steps=[step("🌐", "Open the browser", "ब्राउज़र खोलो"), step("⌨️", "Type clear words", "साफ़ शब्द लिखो"),
                        step("↵", "Press Enter", "Enter दबाओ"), step("👆", "Click a result", "किसी नतीजे पर क्लिक करो"),
                        step("📖", "Read the page", "पेज पढ़ो")]),
            quiz(t("Which words will find the best answer?", "किन शब्दों से सबसे अच्छा जवाब मिलेगा?"),
                 [("a", "🌱", t("how plants make food", "पौधे खाना कैसे बनाते हैं")), ("b", "❓", t("hmm", "हम्म")),
                  ("c", "🔤", t("aaaaa", "aaaaa"))], "a",
                 t("Pick the words that say what you want.", "वे शब्द चुनो जो बताएँ कि तुम्हें क्या चाहिए।"),
                 t("It has the words plants and food.", "उसमें पौधे और खाना शब्द हैं।"),
                 t("Clear words find clear answers.", "साफ़ शब्दों से साफ़ जवाब मिलते हैं।"),
                 t("If you ask the shopkeeper for 'something', he cannot help. Say 'one blue pen'.",
                   "दुकानदार से 'कुछ' माँगोगे तो वह नहीं समझेगा। बोलो 'एक नीला पेन'।")),
        ]},
        {"id": "l6_password", "icon": "🔐", "title": t("Strong passwords", "मज़बूत पासवर्ड"), "steps": [
            talk(t("A password is a secret key for your account. Make it long. Mix words, numbers and signs. Never tell your friends.",
                   "पासवर्ड तुम्हारे अकाउंट की गुप्त चाबी है। इसे लंबा बनाओ। शब्द, नंबर और निशान मिलाओ। दोस्तों को कभी मत बताओ।"),
                 t("Long, mixed, and secret.", "लंबा, मिला-जुला, और गुप्त।"),
                 t("Like the key of your house. You do not give it to everyone.", "जैसे घर की चाबी। उसे हर किसी को नहीं देते।"),
                 scene=["🔐", "🤫", "🔑"]),
            game("sort", t("Strong or weak? Tap a password, then its basket.", "मज़बूत या कमज़ोर? पासवर्ड दबाओ, फिर उसकी टोकरी।"),
                 bins=[{"id": "strong", "icon": "💪", "label": t("Strong", "मज़बूत"), "color": "#16A34A"},
                       {"id": "weak", "icon": "🙈", "label": t("Weak", "कमज़ोर"), "color": "#DC2626"}],
                 items=[item("🔑", "1234", "1234", "weak", t("1234 is the first thing anyone tries.", "1234 तो हर कोई सबसे पहले आज़माता है।")),
                        item("🔑", "password", "password", "weak"), item("🔑", "Asha", "Asha", "weak", t("Your own name is easy to guess.", "अपना नाम आसानी से पता चल जाता है।")),
                        item("🔑", "Mango!Tree7Rain", "Mango!Tree7Rain", "strong"),
                        item("🔑", "Blue#Kite42Sky", "Blue#Kite42Sky", "strong"), item("🔑", "aaaa", "aaaa", "weak")]),
            quiz(t("A friend asks for your password. What do you do?", "दोस्त तुम्हारा पासवर्ड माँगे तो क्या करोगे?"),
                 [("a", "🙅", t("Say no. Only parents or teacher may help.", "मना करो। सिर्फ़ माता-पिता या टीचर मदद कर सकते हैं।")),
                  ("b", "🗣️", t("Tell the friend", "दोस्त को बता दो")), ("c", "🧱", t("Write it on the wall", "दीवार पर लिख दो"))], "a",
                 t("A password is a secret.", "पासवर्ड गुप्त होता है।"), t("Keep it to yourself.", "इसे अपने पास रखो।"),
                 t("Never share your password.", "अपना पासवर्ड कभी किसी को मत बताओ।"),
                 t("You do not give your house key to a friend.", "घर की चाबी दोस्त को नहीं देते।")),
        ]},
    ],
    "L7": [
        {"id": "l7_polite", "icon": "💬", "title": t("Polite messages", "अच्छे ढंग से लिखना"), "steps": [
            talk(t("When you write to a teacher or an office, start with Hello or Good morning. Say please and thank you. Write your name at the end.",
                   "टीचर या दफ़्तर को लिखो तो Hello या Good morning से शुरू करो। Please और Thank you बोलो। आख़िर में अपना नाम लिखो।"),
                 t("Greet, say please, say thank you, write your name.", "नमस्ते करो, please बोलो, thank you बोलो, नाम लिखो।"),
                 t("Like talking to an elder at home. We speak nicely.", "जैसे घर में बड़ों से बात करते हैं। अच्छे से बोलते हैं।"),
                 scene=["💬", "🙏", "😊"]),
            game("sort", t("Polite or rude? Tap a message, then its basket.", "अच्छा या रूखा? संदेसा दबाओ, फिर उसकी टोकरी।"),
                 bins=[{"id": "polite", "icon": "😊", "label": t("Polite", "अच्छा"), "color": "#16A34A"},
                       {"id": "rude", "icon": "😠", "label": t("Rude", "रूखा"), "color": "#DC2626"}],
                 items=[item("✉️", "Please send the form. Thank you.", "Please send the form. Thank you.", "polite"),
                        item("✉️", "Good morning, Sir.", "Good morning, Sir.", "polite"),
                        item("✉️", "Thank you for your help.", "Thank you for your help.", "polite"),
                        item("✉️", "SEND IT NOW!!!", "SEND IT NOW!!!", "rude", t("Big letters feel like shouting.", "बड़े अक्षर चिल्लाने जैसे लगते हैं।")),
                        item("✉️", "why so late?? reply", "why so late?? reply", "rude"),
                        item("✉️", "hey u", "hey u", "rude")]),
            quiz(t("Which message is best for your teacher?", "टीचर को कौन सा संदेसा भेजना सबसे अच्छा है?"),
                 [("a", "😊", t("Good morning Ma'am, please check my homework. Thank you, Asha.", "Good morning Ma'am, please check my homework. Thank you, Asha.")),
                  ("b", "😠", t("check fast", "check fast")), ("c", "🙄", t("hey", "hey"))], "a",
                 t("Find the one with please and thank you.", "जिसमें please और thank you हो, वह ढूँढो।"),
                 t("It is the longest one.", "वह सबसे लंबा वाला है।"),
                 t("Greet, please, thank you, name.", "नमस्ते, please, thank you, नाम।"),
                 t("Like touching an elder's feet and then speaking softly.", "जैसे बड़ों के पैर छूकर धीरे से बात करते हैं।")),
        ]},
        {"id": "l7_attach", "icon": "📎", "title": t("Send a file with email", "ईमेल के साथ फ़ाइल भेजो"), "steps": [
            talk(t("To send a file, write the email, click the paper clip, choose the file, then click Send.",
                   "फ़ाइल भेजने के लिए ईमेल लिखो, पेपर क्लिप दबाओ, फ़ाइल चुनो, फिर Send दबाओ।"),
                 t("Write, paper clip, choose the file, Send.", "लिखो, पेपर क्लिप, फ़ाइल चुनो, Send।"),
                 t("Like putting a photo inside an envelope with your letter.", "जैसे चिट्ठी के साथ लिफ़ाफ़े में फ़ोटो रख देते हो।"),
                 scene=["📧", "📎", "📄"]),
            game("order", t("Put the steps in order to send a file.", "फ़ाइल भेजने के कदम सही क्रम में लगाओ।"),
                 steps=[step("✍️", "Write the email", "ईमेल लिखो"), step("📎", "Click the paper clip", "पेपर क्लिप दबाओ"),
                        step("📄", "Choose the file", "फ़ाइल चुनो"), step("👀", "Check it is the right file", "देखो सही फ़ाइल है"),
                        step("📨", "Click Send", "Send दबाओ")]),
            quiz(t("Which sign adds a file to an email?", "कौन सा निशान ईमेल में फ़ाइल जोड़ता है?"),
                 [("a", "🗑️", t("The bin", "कूड़ेदान")), ("b", "📎", t("The paper clip", "पेपर क्लिप")), ("c", "⭐", t("The star", "तारा"))], "b",
                 t("What holds papers together?", "कागज़ों को साथ में कौन जोड़ता है?"), t("It is a small bent wire.", "यह छोटा मुड़ा हुआ तार है।"),
                 t("The paper clip adds a file.", "पेपर क्लिप से फ़ाइल जुड़ती है।"),
                 t("In school, a paper clip holds your test pages together.", "स्कूल में पेपर क्लिप टेस्ट के पन्ने साथ रखती है।")),
        ]},
    ],
    "L8": [
        {"id": "l8_battery", "icon": "🔋", "title": t("Battery is low", "बैटरी कम है"), "steps": [
            talk(t("When the battery is low, a small red battery shows at the bottom right. Save your work and plug in the charger.",
                   "जब बैटरी कम होती है, नीचे दाईं ओर छोटी लाल बैटरी दिखती है। अपना काम सेव करो और चार्जर लगाओ।"),
                 t("Red battery: save, then charge.", "लाल बैटरी: सेव करो, फिर चार्ज।"),
                 t("Like filling water in the bottle before it is empty.", "जैसे बोतल खाली होने से पहले पानी भर लेते हो।"),
                 scene=["🪫", "💾", "🔌", "🔋"]),
            game("order", t("Battery is low! Put the steps in order.", "बैटरी कम है! कदम सही क्रम में लगाओ।"),
                 steps=[step("💾", "Save your work", "अपना काम सेव करो"), step("🔌", "Plug in the charger", "चार्जर लगाओ"),
                        step("⚡", "See the lightning sign on the battery", "बैटरी पर बिजली का निशान देखो"),
                        step("😊", "Keep working", "काम करते रहो")]),
            quiz(t("The battery shows 5 percent. What do you do first?", "बैटरी 5 प्रतिशत दिखा रही है। सबसे पहले क्या करोगे?"),
                 [("a", "🎮", t("Keep playing", "खेलते रहो")), ("b", "💾", t("Save and plug in the charger", "सेव करो और चार्जर लगाओ")),
                  ("c", "🫨", t("Shake the laptop", "लैपटॉप हिलाओ"))], "b",
                 t("Do not lose your work.", "अपना काम खोने मत दो।"), t("Save first, then charge.", "पहले सेव, फिर चार्ज।"),
                 t("Save, then plug in.", "सेव करो, फिर चार्जर लगाओ।"),
                 t("Before the phone dies, we put it on charge.", "फ़ोन बंद होने से पहले उसे चार्ज पर लगा देते हैं।")),
        ]},
        {"id": "l8_slow", "icon": "🐢", "title": t("Laptop is slow", "लैपटॉप धीमा है"), "steps": [
            talk(t("If the laptop is slow, close the apps you are not using. If it is still slow, restart it.",
                   "अगर लैपटॉप धीमा चले, तो जो ऐप काम में नहीं हैं उन्हें बंद करो। फिर भी धीमा हो, तो Restart करो।"),
                 t("Close extra apps. Then restart.", "फ़ालतू ऐप बंद करो। फिर Restart।"),
                 t("Like a school bag with too many books is heavy. Take some out and it is light.",
                   "जैसे बहुत किताबों से बैग भारी होता है। कुछ निकालो तो हल्का हो जाता है।"), scene=["🐢", "✕", "🔄", "🐇"]),
            game("sort", t("Does it help or not? Tap a card, then its basket.", "इससे मदद मिलेगी या नहीं? कार्ड दबाओ, फिर उसकी टोकरी।"),
                 bins=[{"id": "yes", "icon": "✅", "label": t("Helps", "मदद करता है"), "color": "#16A34A"},
                       {"id": "no", "icon": "❌", "label": t("Does not help", "मदद नहीं करता"), "color": "#DC2626"}],
                 items=[item("✕", "Close extra apps", "फ़ालतू ऐप बंद करो", "yes"),
                        item("🔄", "Restart the laptop", "लैपटॉप Restart करो", "yes"),
                        item("⏳", "Wait a little", "थोड़ा रुको", "yes"),
                        item("✊", "Hit the laptop", "लैपटॉप को मारो", "no", t("Hitting can break it.", "मारने से लैपटॉप टूट सकता है।")),
                        item("📢", "Download a speed booster from an ad", "विज्ञापन से स्पीड बूस्टर डाउनलोड करो", "no",
                             t("Ads like this often bring bad apps.", "ऐसे विज्ञापन अक्सर खराब ऐप लाते हैं।")),
                        item("🔌", "Pull the charger again and again", "चार्जर बार-बार निकालो", "no")]),
            quiz(t("A box says: Your laptop is slow! Download now! What do you do?", "एक डिब्बा कहता है: आपका लैपटॉप धीमा है! अभी डाउनलोड करो! क्या करोगे?"),
                 [("a", "⬇️", t("Download it", "डाउनलोड कर लो")), ("b", "✕", t("Close it and tell a teacher", "उसे बंद करो और टीचर को बताओ")),
                  ("c", "👍", t("Click OK", "OK दबाओ"))], "b",
                 t("Boxes that shout are often tricks.", "चिल्लाने वाले डिब्बे अक्सर धोखा होते हैं।"),
                 t("Close it with the cross.", "क्रॉस से बंद करो।"),
                 t("Close it and ask your teacher.", "बंद करो और टीचर से पूछो।"),
                 t("If a stranger on the road says 'come, free sweets', you do not go.", "रास्ते में कोई अजनबी कहे 'आओ, मुफ़्त मिठाई', तो तुम नहीं जाते।")),
        ]},
    ],
}


def main() -> None:
    cur = json.loads(CUR.read_text(encoding="utf-8"))
    have = {l["id"] for lv in cur["levels"] for l in lv["lessons"]}
    added = 0
    for lv in cur["levels"]:
        for lesson in NEW.get(lv["id"], []):
            if lesson["id"] not in have:
                lv["lessons"].append(lesson)
                added += 1
    CUR.write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"added {added} lessons")


if __name__ == "__main__":
    main()
