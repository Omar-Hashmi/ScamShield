"""
Static word lists used by language identification and spelling normalisation.

Everything is plain Python data (no corpus downloads) so that training and
production inference behave identically on every machine.

NOTE: stop-words are deliberately NOT removed anywhere in this module.
Negations ("not", "nahi", "نہیں") are strong scam/legitimate signals.
"""

# --------------------------------------------------------------------------- #
# Roman Urdu (Urdu written in Latin letters) - canonical spellings
# --------------------------------------------------------------------------- #
ROMAN_URDU = set("""
aap aapka aapki aapke aapko aapse apna apni apne hum humara humari humare humein hamein
tum tumhara tumhari tumhare mera meri mere tera teri tere uska uski uske unka unki unke
iska iski iske inka inki inke yeh ye woh wo yahan wahan idhar udhar yahin wahin
kya kyun kyon kaise kaisay kab kahan kahin kaun kon kis kisi kitna kitne kitni kuch koi
hai hain tha thi thay thein ho hoga hogi honge hona hua hui hue hota hoti hote
gaya gayi gaye gya
nahi nahin mat nai bilkul zaroor zaroori lazmi
ka ki ke ko se ne mein par pe tak bhi sirf sab bohat bohot bahut zyada zyadah kam
abhi ab phir lekin magar aur ya agar jo jis jab tab warna
kar karo karna karein karen kare karta karti karte kiya kiye kijiye karwa karwana
bhejo bhejein bhej bheje bhejna batao bataein bataye batayen dekho dekhein dekhen
dein dain lein lain diya diye liya liye lijiye dijiye
khol kholein kholain khulna khul band bandh
jaldi fori foran fauran turant jald wapis wapas
inam inaam jeet jeeta jeeto jitna jitne mubarak mabrook mubarakbad
shukriya meharbani
paisa paisay paise rupay rupaye lakh lac crore karor hazar hazaar
raqam rakam khata khaata nambar
jayega jayegi jaye jayen jaaye jaega milega milegi mile milay milenge mila mili
ayega ayegi aya ayi aye aaye aana aane
chahiye chahye chahta chahti sakte sakta sakti saktay
wala wali wale waly
baray baare bare mutabiq zariye zariya tor tarah sath saath bagair bina
pehle pehlay baad aaj kal parson hafta mahina tareekh tarikh aakhri akhri
ji jee haan han theek thik acha accha achha
bhai behan sahab sahib janab muhtaram mohtaram
salam assalam walaikum
naukri nokri tankhwah tankhwa mauqa moqa muft kamao kamayen kamai kamaye munafa munafah nafa
sarmaya sarmayakari
dhoka dhokha dhokebaaz chor jaali jali asli sach jhoot jhoota khatra khabardar hoshiyar ehtiyat
sarkar sarkari hukumat
ghar kaam din raat subah shaam saal maah naya nayi naye purana
rabta raabta intezar
ghalat sahi pehchan tasdeeq tasdiq muntakhib
agla agli agle pichla pichli
shamil hasil haasil talab
mujhe tujhe unhein unhe unko
lagta lagti lagte rakhein rakhen rakho rahe rahi raha rehna
apka apki apke
mulaqat
""".split())

# Roman Urdu endings that are very unlikely in English (used for unknown words)
ROMAN_SUFFIXES = ("iye", "yega", "ayega", "egi", "enge", "ayen", "wala", "wali")

# --------------------------------------------------------------------------- #
# Spelling-variation map for Roman Urdu (variant -> canonical)
# --------------------------------------------------------------------------- #
ROMAN_VARIANTS = {
    # negation
    "nahin": "nahi", "nhi": "nahi", "nahee": "nahi", "nai": "nahi", "nahe": "nahi", "nahi": "nahi",
    # to be
    "hay": "hai", "hy": "hai", "hae": "hai", "hen": "hain", "hein": "hain", "hn": "hain",
    # you
    "ap": "aap", "apka": "aapka", "apki": "aapki", "apke": "aapke", "apko": "aapko",
    "apna": "apna", "aapna": "apna",
    # question words
    "kiya": "kiya", "kyu": "kyun", "kyon": "kyun", "kaisay": "kaise", "kese": "kaise", "kesay": "kaise",
    # do
    "kijye": "kijiye", "kijiyay": "kijiye", "kijiyee": "kijiye", "kijyay": "kijiye",
    "karen": "karein", "karain": "karein", "krein": "karein", "kren": "karein", "kariye": "karein",
    "krna": "karna", "krta": "karta", "krte": "karte", "kro": "karo", "kr": "kar",
    "bhejien": "bhejein", "bhejain": "bhejein", "bhejen": "bhejein",
    "dekhen": "dekhein", "dekhain": "dekhein", "bataen": "bataein", "batain": "bataein",
    "dain": "dein", "lain": "lein",
    "kholain": "kholein", "kholen": "kholein",
    # prizes / money
    "inaam": "inam", "anam": "inam", "eanam": "inam", "ineam": "inam",
    "jit": "jeet", "jeeta": "jeeta",
    "paisay": "paisay", "paise": "paisay", "paisey": "paisay", "pese": "paisay",
    "rupaye": "rupay", "rupey": "rupay", "rupye": "rupay", "rupay": "rupay",
    "lac": "lakh", "lacs": "lakh", "lakhs": "lakh", "karor": "crore", "karore": "crore",
    "hazaar": "hazar",
    "mubarik": "mubarak", "mubarakbaad": "mubarakbad", "mabrook": "mubarak",
    # misc frequent
    "bohat": "bohat", "bohot": "bohat", "boht": "bohat", "bhot": "bohat", "bahut": "bohat",
    "zyada": "zyada", "zyadah": "zyada", "ziada": "zyada", "zada": "zyada",
    "foran": "foran", "fori": "foran", "fauran": "foran", "fawran": "foran",
    "jaldi": "jaldi", "jldi": "jaldi",
    "aj": "aaj", "kl": "kal",
    "accha": "acha", "achha": "acha", "acchha": "acha",
    "thik": "theek", "thek": "theek",
    "jayegi": "jayegi", "jaegi": "jayegi", "jayega": "jayega", "jaega": "jayega",
    "milay": "mile", "milen": "mile",
    "wly": "wale", "waly": "wale", "wali": "wali",
    "bnd": "band",
    "naukri": "naukri", "nokri": "naukri", "naukary": "naukri",
    "tankhwah": "tankhwa", "tankhuah": "tankhwa",
    "dhokha": "dhoka", "dhoke": "dhoka",
    "sarkari": "sarkari", "hukomat": "hukumat",
    "salaam": "salam", "aslamualaikum": "assalam", "asalam": "assalam",
    "shukria": "shukriya", "shukriyah": "shukriya",
    "ghalt": "ghalat", "sahe": "sahi",
    "chahiye": "chahiye", "chahye": "chahiye", "chaiye": "chahiye", "chahiyen": "chahiye",
    "krien": "karein",
}

# --------------------------------------------------------------------------- #
# English chat / SMS shorthand (variant -> expansion)
# --------------------------------------------------------------------------- #
ENGLISH_SLANG = {
    "plz": "please", "pls": "please", "plis": "please", "plzz": "please",
    "u": "you", "ur": "your", "r": "are", "thx": "thanks", "tnx": "thanks", "ty": "thanks",
    "msg": "message", "msgs": "messages", "acct": "account", "acc": "account", "a/c": "account",
    "txn": "transaction", "trx": "transaction", "tmrw": "tomorrow", "tmr": "tomorrow",
    "bcz": "because", "coz": "because", "cuz": "because", "btw": "by the way",
    "asap": "as soon as possible", "dm": "direct message", "info": "information",
    "congrats": "congratulations", "gr8": "great", "b4": "before", "2day": "today",
    "2morrow": "tomorrow", "wanna": "want to", "gonna": "going to", "kindly": "kindly",
}

# --------------------------------------------------------------------------- #
# English vocabulary (general + scam-relevant). Used for language tagging and to
# validate de-obfuscation ("fr33" -> "free") and elongation ("freeee" -> "free").
# --------------------------------------------------------------------------- #
ENGLISH = set("""
a an the and or but if so because while although though than then that this these those
is are was were be been being am do does did done doing have has had having will would shall should can could may might must
i me my mine we us our ours you your yours he him his she her hers it its they them their theirs
who whom whose which what when where why how
not no never none nothing nobody neither nor cannot dont doesnt didnt wont wouldnt cant couldnt shouldnt isnt arent wasnt werent havent hasnt hadnt
of in on at for with from by as into onto over under about after before between during within without through up down out off again further once
to
all any both each few more most other some such only own same too very just also even still yet already
here there now today tomorrow yesterday tonight soon later immediately instantly urgently quickly
yes ok okay please thanks thank welcome sorry hello hey dear sir madam mr mrs miss
get got give gave given take took taken make made see saw seen know knew known think go went gone come came
want need like love use used using send sent receive received pay paid call called text reply respond
click tap press open visit download install login log sign register submit enter provide share
verify verified verification confirm confirmed confirmation update updated validate validation
account accounts bank banking card cards atm password pin otp code codes username
number numbers phone mobile sim network message messages sms email mail website site link links page app application online offline
money cash amount balance payment payments transfer transaction transactions fee fees charges charge tax refund deposit withdraw withdrawal
prize prizes lottery winner winners win won winning reward rewards bonus gift gifts free offer offers deal discount cheap
congratulations congratulation lucky selected chosen eligible claim claimed qualify qualified
urgent urgently important immediate action required attention alert warning notice notification
blocked block suspended suspend suspension locked lock disabled deactivated deactivate closed expire expired expires expiry
security secure secured safe safety protect protected fraud scam scammer phishing suspicious unauthorized unusual activity
customer customers service support helpline official officer department government ministry police court legal notice case
job jobs hiring hire hired vacancy vacancies career recruitment salary income earn earning earnings work home part time full
investment invest investing investor profit profits return returns double crypto cryptocurrency bitcoin trading trade forex
delivery deliver parcel package courier shipment shipping customs address tracking order orders product products item items
within hours hour minutes minute days day week month year limited time last chance hurry fast quick
click here below above following attached attachment details detail information more
your you're youre we're were i'm im it's its that's thats don't can't won't
company team agent representative manager
success successful successfully failed failure error problem issue
reset change changed new old current previous
card holder expiry cvv
refer referral earn daily weekly monthly
hello hi hey good morning afternoon evening night
income support program scheme beneficiary registration
contact whatsapp facebook instagram telegram
""".split())

# English words that are routinely borrowed into Urdu / Roman Urdu speech.
# They are tagged "neutral" so that Roman Urdu messages full of "account / block /
# click / link" are not mistaken for strongly code-mixed text.
LOANWORDS = set("""
account bank card atm pin otp sms email mail link website site app online offline login password
click block message call phone mobile sim number network internet
sir madam ok okay thanks thank sorry hello hi hey
job offer cash loan profit
whatsapp facebook instagram telegram youtube google tiktok
police court
""".split())

# Words that exist in more than one of our languages -> never used as evidence.
AMBIGUOUS = set("""
to do me my he hi na den lo le de men us per main is in or an
no am so oh yes ha hmm
""".split())

# Brand / acronym tokens - never language evidence.
BRANDS = set("""
jazzcash easypaisa jazz zong ufone telenor warid hbl ubl mcb meezan alfalah allied nbp sadapay nayapay
nadra bisp ehsaas fbr fia nab pta sbp ntn cnic nic pkr usd aed sar gbp usdt rs
daraz olx foodpanda tcs leopards trax pakpost ptcl stormfiber nayatel
cvv cvc atm pos sms mms upi
""".split())

# English suffixes - an unknown Latin word with one of these is probably English.
ENGLISH_SUFFIXES = ("tion", "sion", "ment", "ness", "ing", "ly", "able", "ous", "ive", "ity", "ful", "ize", "ise", "ed")

# --------------------------------------------------------------------------- #
# Negations in the three supported languages (kept, never stripped)
# --------------------------------------------------------------------------- #
NEGATIONS = set("""
not no never none nothing cannot dont doesnt didnt wont cant isnt arent wasnt
nahi nahin mat na nai
نہیں نہ مت نا
""".split()) | {"don't", "doesn't", "didn't", "won't", "can't", "isn't", "aren't", "wasn't"}

# --------------------------------------------------------------------------- #
# Urdu-script spelling variants (variant -> canonical)
# --------------------------------------------------------------------------- #
URDU_VARIANTS = {
    "نہی": "نہیں",
    "نھیں": "نہیں",
    "نھی": "نہیں",
    "کیجیئے": "کیجیے",
    "کیجئے": "کیجیے",
    "کیجیۓ": "کیجیے",
    "انعام": "انعام",
    "اِنعام": "انعام",
    "لاکھ": "لاکھ",
    "پیسے": "پیسے",
    "روپیے": "روپے",
    "روپئے": "روپے",
    "اکاونٹ": "اکاؤنٹ",
    "اکاوْنٹ": "اکاؤنٹ",
    "اکاؤنٹ": "اکاؤنٹ",
}

# --------------------------------------------------------------------------- #
# Emoji -> semantic category (anything else becomes the generic __emoji__)
# --------------------------------------------------------------------------- #
EMOJI_CATEGORIES = {
    "money": "💰💵💸💴💶💷🤑💳🪙🏦💲🤝",
    "prize": "🎁🎉🎊🏆🥇🥈🥉🎰🎯🍀🎈🏅🌟⭐✨🎖👑",
    "warning": "⚠🚨❗❕‼⁉⛔🚫🔴🆘🛑❌",
    "time": "⏰⏳⌛🕐🕑🕒🕓🕔🕕⏱🔔",
    "contact": "📞📱☎📲📧✉📩💬📨☎️",
    "link": "🔗👉👇⬇➡👆⬆▶",
    "check": "✅✔☑🆗",
}
