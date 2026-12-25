import re
WORDS = re.compile(r"\b(espa[nñ]ol|spanish|latin[oa]s?|(tele)?novelas?|cine|noticias|noticiero|deportes|pel[ií]culas|en vivo|telemundo|univision|unim[aá]s|tudn|estrella|canela|comedia|acci[oó]n|cl[aá]sicos|infantil|m[uú]sica|m[eé]xico|fran[cç]ais|deutsch|italiano|portugu\w*|brasil|k-?drama|k-?pop|korean|chinese|mandarin|hindi|bollywood|arabic|vietnam\w*|tagalog|filipino)\b", re.I)
FOREIGN = re.compile(r"[\u0370-\u1fff\u3040-\ud7af]")
ACCENTS = re.compile(r"[ñáíóú¿¡ãõç]", re.I)

def non_english(c, label, fixes):
    if any(a == "keep" for a, _ in fixes.get(c["name"].lower(), [])):
        return False
    g = re.search(r'group-title="([^"]*)"', c["info"])
    text = c["name"] + " / " + (g.group(1) if g else "")
    bad = WORDS.search(text) or FOREIGN.search(text) or (label != "Events" and ACCENTS.search(text))
    if bad:
        print("removed non-English:", text)
    return bool(bad)
