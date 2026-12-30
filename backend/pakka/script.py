"""Writes the copilot's Hindi in Devanagari before it is spoken.

The screen shows Hindi in Latin letters, as people type it. Sarvam's voice reads Hindi better in its own
script, with English words left alone. The wording is fixed, so a word list is enough; a test finds gaps.
"""
import re

_WORDS = """jo=जो likh=लिख diya=दिया to=तो aapka=आपका aapne=आपने aayi=आई abhi=अभी akshar=अक्षर alag=अलग andhera=अंधेरा
aur=और baaki=बाकी batana=बताना batayein=बताएं bataiye=बताइए bol=बोल bola=बोला boliye=बोलिए chahiye=चाहिए
dekh=देख dekhega=देखेगा dikh=दिख dikha=दिखा do=दो dobara=दोबारा door=दूर doosre=दूसरे gaya=गया gayi=गई
hai=है hain=हैं ho=हो hoga=होगा hua=हुआ humein=हमें is=इस jaye=जाए jayegi=जाएगी kaam=काम kar=कर karke=करके
ke=के ki=की ko=को kya=क्या liya=लिया liye=लिए lijiye=लीजिए mein=में main=मैं mil=मिल milne=मिलने milte=मिलते
julte=जुलते mujhe=मुझे nahi=नहीं naap=नाप nayi=नई paas=पास padh=पढ़ pakka=पक्का pakki=पक्की par=पर paya=पाया
pehle=पहले purani=पुरानी raha=रहा roshni=रोशनी saaf=साफ sab=सब sahi=सही sakta=सकता sawaal=सवाल se=से
tabhi=तभी thi=थी thoda=थोड़ा theek=ठीक wala=वाला woh=वह ya=या yeh=यह ek=एक chuki=चुकी"""
DEVANAGARI = dict(p.split("=") for p in _WORDS.split())


def spoken(text: str, lang: str) -> str:
    if lang != "hi-en":
        return text
    return re.sub(r"[A-Za-z]+(?![\w-]*\d)", lambda m: DEVANAGARI.get(m[0].lower(), m[0]), text)
