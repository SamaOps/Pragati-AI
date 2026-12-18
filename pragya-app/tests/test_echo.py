import time
import unittest
from pathlib import Path

from pragya.stt import STT, cut_loop, prompt_echo

INTRO = "नमस्ते! मैं कंप्यूटर दीदी हूँ, तुम्हारी कंप्यूटर टीचर। पहले हम दोस्ती कर लेते हैं। तुम्हारा नाम क्या है?"


class EchoTest(unittest.TestCase):
    def setUp(self):
        self.s = STT(Path("/nonexistent"), None, log=lambda m: None, ram_gb=8)
        self.s.note_said(INTRO)

    def test_her_own_voice_is_dropped(self):  # heard in the helper window, 13 Dec
        self.assertTrue(self.s.is_echo("नमस्ते, मैई कंप्यूटर दीदी हूँ, तुमहारी कंप्यूटर"))
        self.assertTrue(self.s.is_echo("पहले हम दोस्ती कर लेते"))

    def test_the_childs_replies_are_kept(self):
        for said in ("मेरा नाम गनेश है", "Ganesh", "मैं सातवीं क्लास में हूँ", "नोटपैड खोलो", "कंप्यूटर क्या है", "नमस्ते दीदी"):
            self.assertFalse(self.s.is_echo(said), said)

    def test_echo_memory_fades(self):
        self.s._said = [(time.monotonic() - 60, INTRO)]
        self.assertFalse(self.s.is_echo("नमस्ते, मैं कंप्यूटर दीदी हूँ, तुम्हारी कंप्यूटर"))

    def test_whisper_loops_and_hint_lists(self):
        self.assertEqual(cut_loop("मैं कंप्यूटर दीदी हुटौटौटौटौटौटौ"), "मैं कंप्यूटर दीदी हुटौ")
        self.assertEqual(cut_loop("नोटपैड खोलो"), "नोटपैड खोलो")
        self.assertTrue(prompt_echo("ब्राउज़र, नोटप्यूटर, माउस।", 0.19))
        self.assertFalse(prompt_echo("माउस क्या है?", 0.6))
        self.assertFalse(prompt_echo("मेरा नाम गनेश", 0.3))

    def test_sure_sounding_hint_lists_are_dropped(self):  # heard in an empty room, 15 Dec, conf 0.65
        self.assertTrue(prompt_echo("ब्राउज़र, वाई-फ़ाई, वाई-फ़ाई, ब्राउज़र, वाईटर, वाईटर, वाईटर, वाईटर, वाई", 0.65))
        self.assertTrue(prompt_echo("browser, wifi, wifi, browser, wifi", 0.7))
        for said in ("ब्राउज़र", "वाईफाई पासवर्ड", "माउस, कंप्यूटर, फ़ोल्डर, इंटरनेट", "नोटपैड खोलो नोटपैड खोलो", "computer kya hai computer",
                     "What is a folder and how do I make a new folder", "my name is Asha my name is Asha", "नहीं नहीं नहीं नहीं"):
            self.assertFalse(prompt_echo(said, 0.65), said)

    def test_broken_hint_words_from_real_classrooms_are_dropped(self):  # from the server's question list, Dec 2026
        for heard in ("अप्यूटर, सबसे नीचे लाइन में, आप्यूटर, सबसे नीचे लाइन में, आप्यूटर, सबस",
                      "आप्यूटर, फ़ोल्ड, किसने बचार, जब मीद्यूटर है, जब मीद्यूटर नहीं तो.",
                      "बप्यूटर, बप्यूटर, बप्यूटर,", "अप्यूटर, ब्राउगे, आप्यूटर, ब्राउगे, आप्य",
                      "पारभुटर, ब्रोल्ड, किले, साओद, किले, फ़ोल्ड, नहीं, पासवर, नहीं"):
            self.assertTrue(prompt_echo(heard, 0.7), heard)

    def test_real_questions_about_hint_words_are_kept(self):
        for said in ("कम्प्यूटर में फोल्डर कैसे बनाएं", "फ़ोल्डर और फ़ाइल में क्या अंतर है", "इंटरनेट से पासवर्ड कैसे बदलें",
                     "पाइथन में प्रोग्राम कैसे लिखें", "कंप्यूटर्स और लैपटॉप में क्या फ़र्क है", "माउस का बायाँ बटन दबाओ",
                     "मेरे कंप्यूटर में इंटरनेट नहीं चल रहा", "ब्राउज़र में वेबसाइट कैसे खोलें", "फोल्डरों में फाइलें कैसे रखें",
                     "कंप्यूटरों की पीढ़ियाँ कितनी हैं", "इंटरनेट और ब्राउज़र में क्या अंतर है", "computer mein folder kaise banaye",
                     "मैं पाइथन सीखना चाहता हूँ और कंप्यूटर इंजीनियर बनना है", "वाईफाई से कैसे जोड़ें"):
            self.assertFalse(prompt_echo(said, 0.7), said)
            self.assertFalse(prompt_echo(said, 0.3), said)


if __name__ == "__main__":
    unittest.main()
