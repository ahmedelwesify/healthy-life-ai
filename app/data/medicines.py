"""Common over-the-counter options, by need.

This is a guide, not a prescription: every row is a medicine people buy without a
prescription in Egypt, named by its generic name with the brand names a pharmacy
usually has, what it is used for, and the cautions worth knowing before buying it.

There are no doses in this file on purpose. The dose is on the box and the
pharmacist confirms it; anything that needs a dose calculated for you is a
conversation with a doctor, not a card in an app.

The catalog stays to common, over-the-counter territory. A need it does not cover is
answered with the closest match or a browsable list, and always with "ask the pharmacist",
never with a guess. More options and more needs live in :mod:`app.data.medicines_extra`
and are merged in at the bottom of this file.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Option:
    generic_en: str
    generic_ar: str
    brands: tuple[str, ...]
    form_en: str
    form_ar: str
    uses_en: str
    uses_ar: str
    cautions_en: str
    cautions_ar: str


@dataclass(frozen=True)
class Need:
    id: str
    title_en: str
    title_ar: str
    keywords: tuple[str, ...]
    options: tuple[Option, ...]
    doctor_if_en: tuple[str, ...]
    doctor_if_ar: tuple[str, ...]
    note_en: str = ""
    note_ar: str = ""
    category: str = ""


NEEDS: tuple[Need, ...] = (
    Need(
        id="cold",
        title_en="Cold, runny nose and sneezing",
        title_ar="البرد والرشح والعطس",
        keywords=("cold", "runny nose", "sneezing", "blocked nose", "common cold", "برد", "رشح", "زكام", "عطس", "انفلونزا", "إنفلونزا"),
        options=(
            Option(
                generic_en="Chlorpheniramine",
                generic_ar="كلورفينيرامين",
                brands=("Allergyl", "Histazine", "Tavegyl"),
                form_en="Tablet or syrup",
                form_ar="أقراص أو شراب",
                uses_en="Dries a runny nose and calms sneezing in a cold.",
                uses_ar="بيقلل الرشح والعطس في البرد.",
                cautions_en="Makes many people sleepy: avoid driving, and check with a pharmacist before using it with other sedating medicines.",
                cautions_ar="بينعّس ناس كتير: متسوقش بعد ما تاخده، واسأل الصيدلي لو بتاخد أدوية تانية بتنعّس.",
            ),
            Option(
                generic_en="Saline nasal spray",
                generic_ar="محلول ملح للأنف",
                brands=("Sterimar", "Physiomer", "Nasoclear"),
                form_en="Nasal spray",
                form_ar="سبراي للأنف",
                uses_en="Washes the nose and loosens mucus; safe for most people, including pregnancy.",
                uses_ar="بيغسل الأنف ويفك المخاط، وأمانه عالي لمعظم الناس والحمل.",
                cautions_en="No common cautions; keep the nozzle clean.",
                cautions_ar="مفيش تحذيرات شائعة، بس خلّي البخّاخة نضيفة.",
            ),
            Option(
                generic_en="Paracetamol",
                generic_ar="باراسيتامول",
                brands=("Panadol", "Adol", "Paramol"),
                form_en="Tablet",
                form_ar="أقراص",
                uses_en="Brings down fever and eases the headache and body ache that come with a cold.",
                uses_ar="بينزّل الحرارة وبيخفف الصداع وتكسير الجسم اللي مع البرد.",
                cautions_en="Do not take two paracetamol products together (many cold remedies already contain it), and tell the pharmacist if you have liver disease.",
                cautions_ar="متاخدش منتجين فيهم باراسيتامول مع بعض (أدوية البرد كتير فيها)، وقول للصيدلي لو عندك مشكلة في الكبد.",
            ),
        ),
        doctor_if_en=(
            "fever above 39 C or lasting more than 3 days",
            "shortness of breath, chest pain, or a stiff neck",
            "symptoms that keep getting worse after a week",
        ),
        doctor_if_ar=(
            "حرارة فوق ٣٩ أو مستمرة أكتر من ٣ أيام",
            "ضيق نفس أو ألم في الصدر أو رقبة متيبسة",
            "الأعراض بتزيد بعد أسبوع",
        ),
        note_en="Antibiotics do not treat a cold, and they are not sold for one.",
        note_ar="المضاد الحيوي مش بيعالج البرد، ومش بيتصرف من غير وصفة.",
    ),
    Need(
        id="sore_throat",
        title_en="Sore throat",
        title_ar="التهاب الحلق",
        keywords=("sore throat", "throat pain", "throat", "زور", "حلق", "التهاب الحلق", "ألم في الحلق"),
        options=(
            Option(
                generic_en="Benzydamine",
                generic_ar="بنزيدامين",
                brands=("Tantum Verde", "Difflam"),
                form_en="Spray or lozenge",
                form_ar="سبراي أو أقراص استحلاب",
                uses_en="Numbs a sore throat for a while and eases the pain of swallowing.",
                uses_ar="بيخفف ألم الحلق مؤقتًا وبيخلي البلع أسهل.",
                cautions_en="Not for young children, and do not use it for more than a week without asking a pharmacist.",
                cautions_ar="مش للأطفال الصغيرين، ومتستخدموش أكتر من أسبوع من غير ما تسأل الصيدلي.",
            ),
            Option(
                generic_en="Chlorhexidine",
                generic_ar="كلورهيكسيدين",
                brands=("Antiseptol", "Corsodyl"),
                form_en="Mouthwash or lozenge",
                form_ar="غرغرة أو أقراص استحلاب",
                uses_en="Reduces the bacteria in the mouth and throat; a common choice for a mild sore throat.",
                uses_ar="بيقلل البكتيريا في الفم والحلق، واختيار شائع لالتهاب الحلق البسيط.",
                cautions_en="Can stain teeth with long use, and may sting at first.",
                cautions_ar="ممكن يصبغ الأسنان لو استخدمته فترة طويلة، وممكن يلسع في الأول.",
            ),
            Option(
                generic_en="Salt-water gargle",
                generic_ar="غرغرة ماء وملح",
                brands=(),
                form_en="Home remedy",
                form_ar="علاج منزلي",
                uses_en="Eases a scratchy throat and costs nothing.",
                uses_ar="بيخفف الحرقان في الحلق ومش مكلف.",
                cautions_en="Do not swallow it; it is only a gargle.",
                cautions_ar="متبلعوش، ده غرغرة وبس.",
            ),
        ),
        doctor_if_en=(
            "you cannot swallow liquids or you are drooling",
            "fever with a very red throat and white spots",
            "the sore throat lasts more than a week",
        ),
        doctor_if_ar=(
            "مش قادر تبلع سوائل أو بتسيل لعاب",
            "حرارة مع حلق أحمر جدًا ونقط بيضاء",
            "التهاب الحلق مستمر أكتر من أسبوع",
        ),
        note_en="A sore throat with fever and white spots is checked by a doctor; antibiotics need a prescription.",
        note_ar="التهاب الحلق مع حرارة ونقط بيضاء بيتشاف عند الطبيب، والمضاد الحيوي محتاج وصفة.",
    ),
    Need(
        id="cough",
        title_en="Dry cough",
        title_ar="الكحة الناشفة",
        keywords=("cough", "dry cough", "كحة", "كحه", "سعال", "كحة ناشفة"),
        options=(
            Option(
                generic_en="Dextromethorphan",
                generic_ar="ديكستروميثورفان",
                brands=("Sedatuss", "Bronchicum"),
                form_en="Syrup",
                form_ar="شراب",
                uses_en="Calms a dry, tickly cough that keeps you up at night.",
                uses_ar="بيهدي الكحة الناشفة اللي بتمنعك من النوم.",
                cautions_en="Not for a cough that brings up mucus, and not for young children.",
                cautions_ar="مش مناسب للكحة اللي معاها بلغم، ومش للأطفال الصغيرين.",
            ),
            Option(
                generic_en="Honey with warm water and lemon",
                generic_ar="عسل بماء دافي وليمون",
                brands=(),
                form_en="Home remedy",
                form_ar="علاج منزلي",
                uses_en="Soothes a dry throat and has been shown to ease night cough.",
                uses_ar="بيهدي الحلق الناشف وبيخفف كحة الليل.",
                cautions_en="Not for babies under one year.",
                cautions_ar="مش للرضع أقل من سنة.",
            ),
        ),
        doctor_if_en=(
            "the cough lasts more than 3 weeks",
            "you cough blood, or you are losing weight",
            "you are breathless or wheezing",
        ),
        doctor_if_ar=(
            "الكحة مستمرة أكتر من ٣ أسابيع",
            "بتكح بلغم فيه دم، أو وزنك بينزل",
            "عندك ضيق نفس أو صفير في الصدر",
        ),
    ),
    Need(
        id="fever_pain",
        title_en="Fever, headache and body ache",
        title_ar="حرارة وصداع وتكسير في الجسم",
        keywords=("fever", "headache", "temperature", "body ache", "حرارة", "سخونية", "صداع", "تكسير", "الم في الجسم", "ألم في الجسم"),
        options=(
            Option(
                generic_en="Paracetamol",
                generic_ar="باراسيتامول",
                brands=("Panadol", "Adol", "Paramol"),
                form_en="Tablet or syrup",
                form_ar="أقراص أو شراب",
                uses_en="The usual first choice for fever and everyday pain, and the gentlest on the stomach.",
                uses_ar="الاختيار الأول عادةً للحرارة وألم اليوم العادي، وألطف حاجة على المعدة.",
                cautions_en="Follow the dose on the box exactly, never combine two products that both contain it, and ask the pharmacist if you have liver disease.",
                cautions_ar="اتبع الجرعة اللي على العلبة بالظبط، ومتجمعش منتجين فيهم باراسيتامول، واسأل الصيدلي لو عندك مشكلة في الكبد.",
            ),
            Option(
                generic_en="Ibuprofen",
                generic_ar="إيبوبروفين",
                brands=("Brufen", "Advil", "Ibural"),
                form_en="Tablet",
                form_ar="أقراص",
                uses_en="Eases pain that comes with inflammation, such as a sore muscle or a headache.",
                uses_ar="بيخفف الألم اللي معاه التهاب، زي شد العضل أو الصداع.",
                cautions_en="Take it with food; avoid it with stomach ulcers, kidney problems, asthma that NSAIDs trigger, and in late pregnancy.",
                cautions_ar="خده مع أكل؛ وبلاش لو عندك قرحة معدة أو مشكلة في الكلى أو أزمة ربوية بتزيد مع مضادات الالتهاب، أو في آخر الحمل.",
            ),
        ),
        doctor_if_en=(
            "fever above 39 C, or fever for more than 3 days",
            "a sudden severe headache, or a stiff neck",
            "a rash, confusion, or trouble breathing",
        ),
        doctor_if_ar=(
            "حرارة فوق ٣٩ أو مستمرة أكتر من ٣ أيام",
            "صداع شديد مفاجئ أو رقبة متيبسة",
            "طفح جلدي أو تشوش أو صعوبة تنفس",
        ),
    ),
    Need(
        id="back_pain",
        title_en="Back pain",
        title_ar="ألم الظهر",
        keywords=("back pain", "lower back", "backache", "ظهر", "ألم الظهر", "الم الظهر", "ضهر"),
        options=(
            Option(
                generic_en="Diclofenac gel",
                generic_ar="ديكلوفيناك جيل",
                brands=("Voltaren Emulgel", "Olfen gel", "Diclac gel"),
                form_en="Gel on the skin",
                form_ar="جيل على الجلد",
                uses_en="Eases a strained back muscle with far less reaching the stomach than a tablet.",
                uses_ar="بيخفف شد عضلات الظهر، وبينزل للمعدة أقل بكتير من الأقراص.",
                cautions_en="On intact skin only, not on broken skin or near the eyes, and not together with another NSAID tablet.",
                cautions_ar="على جلد سليم بس، مش على جرح ولا قريب من العين، وممعاه أقراص مضاد التهاب تانية.",
            ),
            Option(
                generic_en="Paracetamol",
                generic_ar="باراسيتامول",
                brands=("Panadol", "Adol"),
                form_en="Tablet",
                form_ar="أقراص",
                uses_en="A simple painkiller for a sore back, and the safest with a sensitive stomach.",
                uses_ar="مسكن بسيط لألم الظهر، وأأمن حاجة لو معدتك حساسة.",
                cautions_en="Follow the dose on the box; ask the pharmacist if you have liver disease.",
                cautions_ar="اتبع الجرعة اللي على العلبة، واسأل الصيدلي لو عندك مشكلة في الكبد.",
            ),
            Option(
                generic_en="Menthol and methyl salicylate rub",
                generic_ar="مرهم منثول وساليسيلات الميثيل",
                brands=("Deep Heat", "Perskindol", "Reparil gel"),
                form_en="Cream or gel",
                form_ar="كريم أو جيل",
                uses_en="Warms the area and distracts from a dull back ache.",
                uses_ar="بيدفي المنطقة وبيخفف الإحساس بالألم.",
                cautions_en="Not on broken skin, and wash your hands after using it.",
                cautions_ar="مش على جلد مجروح، واغسل إيدك بعد ما تحطه.",
            ),
        ),
        doctor_if_en=(
            "numbness or weakness in a leg, or trouble controlling urine or stool (go now)",
            "pain after a fall or an accident",
            "fever with the back pain, or pain that wakes you at night",
            "pain that is no better after two weeks",
        ),
        doctor_if_ar=(
            "تنميل أو ضعف في الرجل، أو مشكلة في التحكم في البول أو البراز (روح فورًا)",
            "ألم بعد وقعة أو حادثة",
            "حرارة مع ألم الظهر، أو ألم بيصحيك من النوم",
            "الألم مش بيتحسن بعد أسبوعين",
        ),
        note_en="Most back pain settles with movement and time; staying in bed for days usually makes it worse.",
        note_ar="معظم آلام الظهر بتتحسن بالحركة والوقت، والراحة الكاملة في السرير أيام بتزودها عادةً.",
    ),
    Need(
        id="muscle_pain",
        title_en="Muscle strain and muscle rub",
        title_ar="شد العضل والمرهم",
        keywords=("muscle", "strain", "sprain", "cramp", "muscle rub", "عضل", "شد عضلي", "مرهم", "تشنج", "لوي"),
        options=(
            Option(
                generic_en="Diclofenac gel",
                generic_ar="ديكلوفيناك جيل",
                brands=("Voltaren Emulgel", "Olfen gel"),
                form_en="Gel on the skin",
                form_ar="جيل على الجلد",
                uses_en="The usual pharmacy answer for a strained muscle: it works where it hurts.",
                uses_ar="إجابة الصيدلية المعتادة لشد العضل: بيشتغل مكان الألم.",
                cautions_en="Intact skin only, and do not cover it with a tight bandage or heat.",
                cautions_ar="على جلد سليم بس، ومتغطيهوش برباط ضاغط ولا حرارة.",
            ),
            Option(
                generic_en="Menthol and methyl salicylate rub",
                generic_ar="مرهم منثول وساليسيلات الميثيل",
                brands=("Deep Heat", "Perskindol", "Efamol"),
                form_en="Cream or gel",
                form_ar="كريم أو جيل",
                uses_en="A warming rub for a stiff muscle after exercise.",
                uses_ar="مرهم بيدفي العضلة المتشددة بعد التمرين.",
                cautions_en="Not on broken skin, and keep it away from the eyes.",
                cautions_ar="مش على جلد مجروح، وابعده عن العين.",
            ),
            Option(
                generic_en="Magnesium (oral supplement)",
                generic_ar="ماغنيسيوم (مكمل بالفم)",
                brands=("Magnesium Diasporal", "Magnex"),
                form_en="Tablet or sachet",
                form_ar="أقراص أو أكياس",
                uses_en="Sometimes used for muscle cramps; the evidence is modest.",
                uses_ar="بيستخدم أحيانًا لتشنج العضلات، والأدلة عليه محدودة.",
                cautions_en="Ask the pharmacist if you have kidney disease, and expect loose stools with some forms.",
                cautions_ar="اسأل الصيدلي لو عندك مشكلة في الكلى، وبعض الأشكال بتعمل لين في المعدة.",
            ),
        ),
        doctor_if_en=(
            "you cannot move the joint or put weight on the limb",
            "there is a lot of swelling or bruising",
            "the pain is no better after a week",
        ),
        doctor_if_ar=(
            "مش قادر تحرك المفصل أو تحط وزن على الرجل",
            "في ورم أو كدمات كتير",
            "الألم مش بيتحسن بعد أسبوع",
        ),
    ),
    Need(
        id="joint_pain",
        title_en="Joint pain",
        title_ar="ألم المفاصل",
        keywords=("joint", "knee", "arthritis", "مفصل", "مفاصل", "ركبة", "رُكبة"),
        options=(
            Option(
                generic_en="Diclofenac gel",
                generic_ar="ديكلوفيناك جيل",
                brands=("Voltaren Emulgel", "Olfen gel"),
                form_en="Gel on the skin",
                form_ar="جيل على الجلد",
                uses_en="Eases a painful knee or shoulder with less stomach exposure than a tablet.",
                uses_ar="بيخفف ألم الركبة أو الكتف، وبمعدة أقل تعرضًا من الأقراص.",
                cautions_en="Intact skin only; tell the pharmacist if you also take a tablet painkiller.",
                cautions_ar="على جلد سليم بس، وقول للصيدلي لو بتاخد مسكن أقراص كمان.",
            ),
            Option(
                generic_en="Paracetamol",
                generic_ar="باراسيتامول",
                brands=("Panadol", "Adol"),
                form_en="Tablet",
                form_ar="أقراص",
                uses_en="A first painkiller for a sore joint when the stomach is sensitive.",
                uses_ar="أول مسكن لألم المفصل لو المعدة حساسة.",
                cautions_en="Follow the dose on the box; ask the pharmacist if you have liver disease.",
                cautions_ar="اتبع الجرعة اللي على العلبة، واسأل الصيدلي لو عندك مشكلة في الكبد.",
            ),
        ),
        doctor_if_en=(
            "a joint that is hot, red and swollen",
            "pain with fever",
            "pain that has been there for weeks and is getting worse",
        ),
        doctor_if_ar=(
            "مفصل سخن وأحمر وورم",
            "ألم مع حرارة",
            "ألم مستمر أسابيع وبيزيد",
        ),
    ),
    Need(
        id="nerve_pain",
        title_en="Nerve pain and tingling",
        title_ar="ألم الأعصاب والتنميل",
        keywords=("nerve", "nerve pain", "tingling", "numbness", "neuropathy", "عصب", "أعصاب", "تنميل", "خدر", "التهاب أعصاب"),
        options=(
            Option(
                generic_en="Vitamin B complex (B1, B6, B12)",
                generic_ar="فيتامين ب المركب (ب١، ب٦، ب١٢)",
                brands=("Neurobion", "Milga", "Trib"),
                form_en="Tablet or ampoule",
                form_ar="أقراص أو أمبول",
                uses_en="Supports nerve health; often used alongside a doctor's plan, not instead of one.",
                uses_ar="بيدعم صحة الأعصاب، وبيستخدم مع خطة الطبيب مش بدالها.",
                cautions_en="High doses of B6 for a long time can themselves cause tingling; keep to the box and ask the pharmacist.",
                cautions_ar="جرعات ب٦ العالية لفترة طويلة ممكن هي نفسها تعمل تنميل؛ التزم بالعلبة واسأل الصيدلي.",
            ),
        ),
        doctor_if_en=(
            "tingling that is spreading, or weakness in a hand or foot",
            "numbness that started suddenly",
            "you have diabetes, or you drink alcohol heavily",
            "pain that is not controlled by a simple painkiller",
        ),
        doctor_if_ar=(
            "تنميل بيمتد أو ضعف في إيد أو رجل",
            "تنميل بدأ فجأة",
            "عندك سكري أو بتشرب كحول بكميات كبيرة",
            "الألم مش مسيطر عليه بمسكن بسيط",
        ),
        note_en="Nerve pain has causes a doctor needs to find; a vitamin is not a diagnosis and not a painkiller.",
        note_ar="ألم الأعصاب ليه أسباب الطبيب لازم يلاقيها؛ الفيتامين مش تشخيص ومش مسكن.",
    ),
    Need(
        id="vitamin_b",
        title_en="Vitamin B",
        title_ar="فيتامين ب",
        keywords=("vitamin b", "b complex", "b12", "b6", "فيتامين ب", "فيتامين ب١٢", "مركب ب", "ب ١٢"),
        options=(
            Option(
                generic_en="Vitamin B complex",
                generic_ar="فيتامين ب المركب",
                brands=("Neurobion", "Milga", "Trib"),
                form_en="Tablet",
                form_ar="أقراص",
                uses_en="Covers the B vitamins; useful when a blood test shows a low B12 or on a restricted diet.",
                uses_ar="بيغطي فيتامينات ب، ومفيد لو التحليل ورّى ب١٢ واطي أو لو نظامك محدود.",
                cautions_en="Not a substitute for a blood test when you feel tired, and long high-dose B6 is worth avoiding.",
                cautions_ar="مش بديل عن تحليل لو حاسس بتعب، والأفضل تتجنب جرعات ب٦ العالية لفترة طويلة.",
            ),
        ),
        doctor_if_en=(
            "tiredness that lasts weeks",
            "tingling in hands or feet",
            "you eat no animal products at all",
        ),
        doctor_if_ar=(
            "تعب مستمر أسابيع",
            "تنميل في الإيدين أو الرجلين",
            "نظامك مفيهوش أي منتجات حيوانية",
        ),
        note_en="A B12 level is a simple blood test; guessing with a supplement can hide the reason for the tiredness.",
        note_ar="قياس ب١٢ تحليل دم بسيط؛ التخمين بمكمل ممكن يخبي سبب التعب.",
    ),
    Need(
        id="vitamin_c",
        title_en="Vitamin C",
        title_ar="فيتامين ج (سي)",
        keywords=("vitamin c", "ascorbic", "فيتامين سي", "فيتامين ج", "فيتامين س"),
        options=(
            Option(
                generic_en="Ascorbic acid (vitamin C)",
                generic_ar="حمض الأسكوربيك (فيتامين سي)",
                brands=("Cebion", "Redoxon", "Upsa-C"),
                form_en="Tablet, effervescent tablet or syrup",
                form_ar="أقراص أو أقراص فوارة أو شراب",
                uses_en="Covers vitamin C when the diet is short of fruit and vegetables; it does not cure a cold.",
                uses_ar="بيغطي فيتامين سي لو أكلك فيه فاكهة وخضار قليلة؛ ومش بيعالج البرد.",
                cautions_en="High doses can upset the stomach and are not advised with a history of kidney stones.",
                cautions_ar="الجرعات العالية ممكن تزعج المعدة، ومش مناسبة لو عندك تاريخ حصوات كلى.",
            ),
        ),
        doctor_if_en=(
            "bleeding gums that keep bleeding",
            "bruises that appear without a reason",
        ),
        doctor_if_ar=(
            "لثة بتنزف باستمرار",
            "كدمات بتظهر من غير سبب",
        ),
        note_en="An orange does the same job for most people, and food covers it better than tablets.",
        note_ar="برتقالة بتعمل نفس الشغل لمعظم الناس، والأكل بيغطيه أحسن من الأقراص.",
    ),
    Need(
        id="vitamin_d",
        title_en="Vitamin D",
        title_ar="فيتامين د",
        keywords=("vitamin d", "cholecalciferol", "فيتامين د", "فيتامين دي"),
        options=(
            Option(
                generic_en="Cholecalciferol (vitamin D3)",
                generic_ar="كوليكالسيفيرول (فيتامين د٣)",
                brands=("Vidrop", "Devit-3", "Ossofortin"),
                form_en="Drops or capsule",
                form_ar="نقط أو كبسولات",
                uses_en="Raises vitamin D when a blood test shows it is low.",
                uses_ar="بيرفع فيتامين د لما التحليل يورّي إنه واطي.",
                cautions_en="The right amount depends on your level, so a pharmacist or doctor sets it; very high doses over months are harmful.",
                cautions_ar="المقدار الصح بيعتمد على نسبتك، فالصيدلي أو الطبيب هو اللي يحدده؛ الجرعات العالية لشهور مضرة.",
            ),
        ),
        doctor_if_en=(
            "bone pain or muscle weakness",
            "you have kidney disease or take a calcium medicine",
        ),
        doctor_if_ar=(
            "ألم في العضم أو ضعف في العضلات",
            "عندك مشكلة في الكلى أو بتاخد دوا كالسيوم",
        ),
        note_en="Test first. Taking vitamin D blindly can hide a low level that needs a different amount.",
        note_ar="اعمل التحليل الأول. أخد فيتامين د من غير قياس ممكن يخبي نقص محتاج مقدار مختلف.",
    ),
    Need(
        id="iron",
        title_en="Iron and low hemoglobin",
        title_ar="الحديد والهيموجلوبين الواطي",
        keywords=("iron", "anemia", "anaemia", "ferrous", "حديد", "أنيميا", "انيميا", "نقص حديد"),
        options=(
            Option(
                generic_en="Ferrous sulfate or ferrous fumarate",
                generic_ar="سلفات أو فيومارات الحديدوز",
                brands=("Hemo-Fort", "Feroglobin", "Feosol"),
                form_en="Tablet or syrup",
                form_ar="أقراص أو شراب",
                uses_en="Replaces iron when a blood test shows low stores or iron-deficiency anemia.",
                uses_ar="بيعوض الحديد لما التحليل يورّي مخزون واطي أو أنيميا نقص حديد.",
                cautions_en="Take it away from tea, coffee and calcium, expect dark stools, and confirm with a blood test before starting.",
                cautions_ar="خده بعيد عن الشاي والقهوة والكالسيوم، وتوقع لون براز غامق، وأكد بتحليل دم قبل ما تبدأ.",
            ),
        ),
        doctor_if_en=(
            "tiredness with a low hemoglobin on a report",
            "heavy periods or blood in the stool",
            "iron that was prescribed for you and is not helping",
        ),
        doctor_if_ar=(
            "تعب مع هيموجلوبين واطي في التحليل",
            "دورة شهرية غزيرة أو دم في البراز",
            "حديد الدكتور وصفه ومش بيفرق",
        ),
        note_en="Iron is not a general tonic: the reason for a low count is what a doctor looks for.",
        note_ar="الحديد مش منشط عام: الطبيب بيدور على سبب النقص نفسه.",
    ),
    Need(
        id="heartburn",
        title_en="Heartburn and reflux",
        title_ar="الحموضة وارتجاع المعدة",
        keywords=("heartburn", "reflux", "acidity", "indigestion", "حموضة", "حرقان", "ارتجاع", "حرقان في المعدة"),
        options=(
            Option(
                generic_en="Sodium alginate with antacid",
                generic_ar="ألجينات الصوديوم مع مضاد حموضة",
                brands=("Gaviscon", "Acidex"),
                form_en="Suspension or chewable tablet",
                form_ar="شراب أو أقراص للمضغ",
                uses_en="Forms a layer over the stomach contents and eases burning after meals.",
                uses_ar="بيعمل طبقة فوق محتوى المعدة وبيخفف الحرقان بعد الأكل.",
                cautions_en="High in sodium: ask the pharmacist if you are on a low-salt diet.",
                cautions_ar="فيه صوديوم عالي: اسأل الصيدلي لو أنت على نظام قليل الملح.",
            ),
            Option(
                generic_en="Omeprazole",
                generic_ar="أوميبرازول",
                brands=("Losec", "Antoprazole", "Omez"),
                form_en="Capsule",
                form_ar="كبسولات",
                uses_en="Reduces stomach acid for a short course of reflux symptoms.",
                uses_ar="بيقلل حمض المعدة لكورس قصير في أعراض الارتجاع.",
                cautions_en="A short course only; symptoms that keep coming back, or that need it for weeks, are a doctor's question.",
                cautions_ar="كورس قصير بس؛ الأعراض اللي بترجع أو محتاجة الدوا أسابيع دي شغل طبيب.",
            ),
        ),
        doctor_if_en=(
            "trouble swallowing, or food sticking",
            "vomiting blood, or black stools",
            "unplanned weight loss",
            "symptoms most days for more than 3 weeks",
        ),
        doctor_if_ar=(
            "صعوبة في البلع أو الأكل بيقف",
            "ترجيع دم أو براز أسود",
            "نزول وزن من غير سبب",
            "أعراض معظم الأيام أكتر من ٣ أسابيع",
        ),
    ),
    Need(
        id="diarrhea",
        title_en="Diarrhea",
        title_ar="الإسهال",
        keywords=("diarrhea", "diarrhoea", "loose stool", "إسهال", "اسهال", "نزلة معوية"),
        options=(
            Option(
                generic_en="Oral rehydration salts",
                generic_ar="أملاح معالجة الجفاف",
                brands=("Rehydran", "Pedialyte", "Hydrite"),
                form_en="Sachet to dissolve in water",
                form_ar="أكياس تتذوب في مياه",
                uses_en="The most important part: replaces the water and salts lost with diarrhea.",
                uses_ar="أهم حاجة: بيعوض المياه والأملاح اللي بتضيع مع الإسهال.",
                cautions_en="Mix it exactly as the sachet says; do not add sugar or salt.",
                cautions_ar="اتذوبه بالظبط زي ما الكيس بيقول؛ متزودش سكر ولا ملح.",
            ),
            Option(
                generic_en="Loperamide",
                generic_ar="لوبيراميد",
                brands=("Imodium", "Imodium Instant"),
                form_en="Capsule",
                form_ar="كبسولات",
                uses_en="Slows the bowel for a short bout of simple diarrhea in an adult.",
                uses_ar="بيهدي حركة الأمعاء في نوبة إسهال بسيطة عند الكبار.",
                cautions_en="Do not take it with fever or blood in the stool, and not for a child without a doctor.",
                cautions_ar="متاخدهوش مع حرارة أو دم في البراز، ومش للأطفال من غير طبيب.",
            ),
        ),
        doctor_if_en=(
            "blood or mucus in the stool",
            "fever with the diarrhea",
            "signs of dehydration: very little urine, dizziness on standing",
            "diarrhea for more than 3 days, or in a young child",
        ),
        doctor_if_ar=(
            "دم أو مخاط في البراز",
            "حرارة مع الإسهال",
            "علامات جفاف: بول قليل جدًا أو دوخة عند الوقوف",
            "إسهال أكتر من ٣ أيام، أو عند طفل صغير",
        ),
    ),
    Need(
        id="constipation",
        title_en="Constipation",
        title_ar="الإمساك",
        keywords=("constipation", "hard stool", "إمساك", "امساك"),
        options=(
            Option(
                generic_en="Lactulose",
                generic_ar="لاكتولوز",
                brands=("Duphalac", "Lactulose"),
                form_en="Syrup",
                form_ar="شراب",
                uses_en="Softens the stool gradually and is gentle enough for longer use.",
                uses_ar="بيلين البراز بالتدريج وألطف للاستخدام لفترة.",
                cautions_en="Expect gas and rumbling at the start; ask the pharmacist if you are diabetic.",
                cautions_ar="توقع غازات وقرقرة في الأول؛ اسأل الصيدلي لو عندك سكري.",
            ),
            Option(
                generic_en="Ispaghula (fiber)",
                generic_ar="إسباجولا (ألياف)",
                brands=("Fybogel", "Metamucil"),
                form_en="Sachet to dissolve in water",
                form_ar="أكياس تتذوب في مياه",
                uses_en="Adds fiber and bulk; needs plenty of water with it.",
                uses_ar="بيزود الألياف والحجم، ومحتاج مياه كتير معاه.",
                cautions_en="Drink a full glass of water, and stop if you have pain or bloating.",
                cautions_ar="اشرب كوباية مياه كاملة، ووقفه لو حصل ألم أو انتفاخ.",
            ),
        ),
        doctor_if_en=(
            "blood in the stool",
            "constipation that is new and getting worse after age 40",
            "severe pain, vomiting, or no stool at all for several days",
        ),
        doctor_if_ar=(
            "دم في البراز",
            "إمساك جديد بيزيد بعد سن الأربعين",
            "ألم شديد أو ترجيع أو مفيش براز خالص أيام",
        ),
    ),
    Need(
        id="allergy",
        title_en="Allergy, hay fever and hives",
        title_ar="الحساسية وحساسية الأنف والأرتيكاريا",
        keywords=("allergy", "hives", "hay fever", "itch", "حساسية", "أرتيكاريا", "هرش", "حكة"),
        options=(
            Option(
                generic_en="Cetirizine",
                generic_ar="سيتريزين",
                brands=("Zyrtec", "Alerid", "Cetrizet"),
                form_en="Tablet",
                form_ar="أقراص",
                uses_en="Eases sneezing, itchy eyes and hives with little drowsiness for most people.",
                uses_ar="بيخفف العطس وحرقان العين والأرتيكاريا، وبيسبب نعاس قليل لمعظم الناس.",
                cautions_en="A few people still feel sleepy; check before driving.",
                cautions_ar="ناس قليلة بتحس بنعاس برضه؛ جرب قبل ما تسوق.",
            ),
            Option(
                generic_en="Loratadine",
                generic_ar="لوراتادين",
                brands=("Claritine", "Lorano"),
                form_en="Tablet",
                form_ar="أقراص",
                uses_en="A non-drowsy antihistamine for hay fever and mild hives.",
                uses_ar="مضاد هيستامين مش بينعّس لحساسية الأنف والأرتيكاريا البسيطة.",
                cautions_en="Ask the pharmacist if you have liver disease.",
                cautions_ar="اسأل الصيدلي لو عندك مشكلة في الكبد.",
            ),
        ),
        doctor_if_en=(
            "swelling of the lips, tongue or throat, or trouble breathing (emergency)",
            "hives with fever or joint pain",
            "hives that keep coming back for weeks",
        ),
        doctor_if_ar=(
            "تورم في الشفايف أو اللسان أو الزور أو صعوبة تنفس (حالة طوارئ)",
            "أرتيكاريا مع حرارة أو ألم مفاصل",
            "أرتيكاريا بترجع أسابيع",
        ),
    ),
    Need(
        id="nasal_congestion",
        title_en="Blocked nose",
        title_ar="انسداد الأنف",
        keywords=("blocked nose", "stuffy nose", "congestion", "انسداد الأنف", "زور مخنوق", "أنفي مقفول"),
        options=(
            Option(
                generic_en="Xylometazoline nasal spray",
                generic_ar="زيلوميتازولين سبراي",
                brands=("Otrivin", "Nasivion"),
                form_en="Nasal spray",
                form_ar="سبراي للأنف",
                uses_en="Opens a blocked nose within minutes, for a cold or a flight.",
                uses_ar="بيفتح الأنف في دقايق، في البرد أو قبل الطيارة.",
                cautions_en="No more than 5 days in a row: longer use makes the blockage come back worse. Not for young children.",
                cautions_ar="مش أكتر من ٥ أيام ورا بعض: الاستخدام الأطول بيرجّع الانسداد أوحش. ومش للأطفال الصغيرين.",
            ),
            Option(
                generic_en="Saline nasal spray",
                generic_ar="محلول ملح للأنف",
                brands=("Sterimar", "Physiomer"),
                form_en="Nasal spray",
                form_ar="سبراي للأنف",
                uses_en="A safe way to clear a blocked nose, and it can be used as often as needed.",
                uses_ar="طريقة آمنة لتنضيف الأنف، وينفع تستخدمها كتير.",
                cautions_en="No common cautions.",
                cautions_ar="مفيش تحذيرات شائعة.",
            ),
        ),
        doctor_if_en=(
            "blockage on one side only that lasts weeks",
            "nosebleeds that keep coming back",
            "facial pain or fever with the blockage",
        ),
        doctor_if_ar=(
            "انسداد في ناحية واحدة أسابيع",
            "نزيف من الأنف بيتكرر",
            "ألم في الوش أو حرارة مع الانسداد",
        ),
    ),
    Need(
        id="period_pain",
        title_en="Period pain",
        title_ar="ألم الدورة الشهرية",
        keywords=("period pain", "menstrual", "cramps", "دورة", "الدورة الشهرية", "مغص الدورة", "ألم الدورة"),
        options=(
            Option(
                generic_en="Ibuprofen",
                generic_ar="إيبوبروفين",
                brands=("Brufen", "Advil"),
                form_en="Tablet",
                form_ar="أقراص",
                uses_en="Eases period cramps by reducing the prostaglandins behind them.",
                uses_ar="بيخفف مغص الدورة عن طريق تقليل البروستاجلاندين اللي بيسببه.",
                cautions_en="Take it with food; avoid it with a stomach ulcer or kidney disease.",
                cautions_ar="خده مع أكل؛ وبلاش لو عندك قرحة معدة أو مشكلة في الكلى.",
            ),
            Option(
                generic_en="Paracetamol",
                generic_ar="باراسيتامول",
                brands=("Panadol", "Adol"),
                form_en="Tablet",
                form_ar="أقراص",
                uses_en="A gentler option on the stomach for mild cramps.",
                uses_ar="خيار ألطف على المعدة للمغص البسيط.",
                cautions_en="Follow the dose on the box.",
                cautions_ar="اتبع الجرعة اللي على العلبة.",
            ),
            Option(
                generic_en="Heat pad",
                generic_ar="كمادة دافية",
                brands=(),
                form_en="Home remedy",
                form_ar="علاج منزلي",
                uses_en="A warm pad on the lower belly eases cramps without any medicine.",
                uses_ar="كمادة دافية على أسفل البطن بتخفف المغص من غير دوا.",
                cautions_en="Do not sleep on it or use it on numb skin.",
                cautions_ar="متنامش عليها ولا تستخدمها على جلد حاسس بتنميل.",
            ),
        ),
        doctor_if_en=(
            "pain that stops you from your normal day every month",
            "pain with heavy bleeding or bleeding between periods",
            "pain that started suddenly and is severe",
        ),
        doctor_if_ar=(
            "ألم بيمنعك من يومك كل شهر",
            "ألم مع نزيف غزير أو نزيف بين الدورات",
            "ألم بدأ فجأة وشديد",
        ),
    ),
    Need(
        id="oral_ulcer",
        title_en="Mouth ulcer",
        title_ar="قرحة الفم",
        keywords=("mouth ulcer", "aphthous", "oral ulcer", "قرحة الفم", "قرح الفم", "قروح الفم", "قرحة في الفم"),
        options=(
            Option(
                generic_en="Chlorhexidine mouthwash",
                generic_ar="كلورهيكسيدين غرغرة",
                brands=("Antiseptol", "Corsodyl"),
                form_en="Mouthwash",
                form_ar="غرغرة",
                uses_en="Keeps a mouth ulcer clean and helps it settle.",
                uses_ar="بينضف القرحة وبيساعدها تقفل.",
                cautions_en="Can stain teeth with long use; do not swallow.",
                cautions_ar="ممكن يصبغ الأسنان مع الاستخدام الطويل؛ ومتبلعوش.",
            ),
            Option(
                generic_en="Benzydamine gel or spray",
                generic_ar="بنزيدامين جيل أو سبراي",
                brands=("Tantum Verde", "Difflam"),
                form_en="Gel or spray",
                form_ar="جيل أو سبراي",
                uses_en="Numbs the ulcer so eating is less painful.",
                uses_ar="بيخدر القرحة فالأكل بيبقى أقل ألم.",
                cautions_en="Not for young children.",
                cautions_ar="مش للأطفال الصغيرين.",
            ),
        ),
        doctor_if_en=(
            "an ulcer that has not healed after 3 weeks",
            "ulcers that keep coming back",
            "an ulcer with fever or swollen glands",
        ),
        doctor_if_ar=(
            "قرحة مش بتقفل بعد ٣ أسابيع",
            "قرح بترجع باستمرار",
            "قرحة مع حرارة أو غدد متورمة",
        ),
    ),
    Need(
        id="fungal_skin",
        title_en="Fungal skin infection",
        title_ar="فطريات الجلد",
        keywords=("fungal", "ringworm", "athlete's foot", "fungus", "فطريات", "تينيا", "قدم الرياضي"),
        options=(
            Option(
                generic_en="Clotrimazole cream",
                generic_ar="كلوتريمازول كريم",
                brands=("Canesten", "Clotrimazole", "Lotrimin"),
                form_en="Cream",
                form_ar="كريم",
                uses_en="Treats ringworm and athlete's foot on the skin.",
                uses_ar="بيعالج التينيا وفطريات القدم.",
                cautions_en="Keep the area dry and continue for the period on the box after the rash fades.",
                cautions_ar="خلّي المنطقة ناشفة، وكمّل المدة اللي على العلبة حتى بعد ما الطفح يختفي.",
            ),
        ),
        doctor_if_en=(
            "the rash is spreading quickly or is very inflamed",
            "the scalp or nails are affected",
            "no improvement after two weeks",
        ),
        doctor_if_ar=(
            "الطفح بيمتد بسرعة أو ملتهب جدًا",
            "الفطريات في فروة الراس أو الأظافر",
            "مفيش تحسن بعد أسبوعين",
        ),
    ),
)


#: What the guide refuses to answer, and why.
PRESCRIPTION_PATTERNS: tuple[tuple[str, str, str], ...] = (
    (
        r"antibiotic|مضاد\s*حيوي|مضادات\s*حيوية|انتيبيوتيك|أنتيبيوتيك|amoxicillin|augmentin|azithromycin|ciprofloxacin|cephalexin|زيثرومايسين|اوجمنتين",
        "An antibiotic needs a prescription and a reason: a doctor decides whether you need one and which.",
        "المضاد الحيوي محتاج وصفة وسبب: الطبيب هو اللي يقرر إذا كنت محتاجه وأنهي واحد.",
    ),
    (
        r"cortisone|steroid|كورتيزون|ستيرويد|prednisone|dexamethasone|بريدنيزون",
        "Steroids are prescribed for a reason and a course; they are not a pharmacy self-service item.",
        "الكورتيزون بيتوصف بسبب وكورس، ومش حاجة تتاخد من الصيدلية لوحدك.",
    ),
    (
        r"insulin|انسولين|أنسولين|metformin|جلوكوفاج|ميتفورمين",
        "Diabetes medicines are set by a doctor against your readings and your labs.",
        "أدوية السكري بيحددها الطبيب على أساس قراياتك وتحاليلك.",
    ),
    (
        r"antidepressant|مضاد\s*اكتئاب|مهدئ|مهدئات|xanax|زاناكس|lexotanil|prozac|sleeping pill|حبوب\s*نوم",
        "Medicines for mood, anxiety or sleep are prescribed and followed up by a doctor.",
        "أدوية المزاج والقلق والنوم بيتوصفها ويتابعها طبيب.",
    ),
    (
        r"tramadol|ترامادول|morphine|مورفين|opioid|مسكن\s*قوي|كودايين|codeine",
        "Strong painkillers are controlled medicines: a doctor, not a guide.",
        "المسكنات القوية أدوية مراقبة: دي شغل طبيب مش دليل.",
    ),
    (
        r"contraceptive|حبوب\s*منع\s*الحمل|هرمونات|testosterone|تستوستيرون",
        "Hormonal medicines need a doctor who knows your history.",
        "الأدوية الهرمونية محتاجة طبيب يعرف تاريخك الصحي.",
    ),
    (
        r"ozempic|saxenda|أوزيمبيك|اوزيمبيك|weight loss injection|حقن\s*تخسيس",
        "Weight-loss injections are prescription medicines with real side effects; a doctor follows them.",
        "حقن التخسيس أدوية بوصفة وليها أعراض جانبية حقيقية؛ الطبيب هو اللي يتابعها.",
    ),
    (
        r"injection|حقن|ابرة|إبرة عضل",
        "Injections are given or prescribed by a doctor or a nurse, not chosen from a guide.",
        "الحقن بيديها أو بيوصفها طبيب أو ممرض، ومش بتختار من دليل.",
    ),
)


#: Which group each of the original needs belongs to, for browsing.
_CATEGORY = {
    "cold": "respiratory", "sore_throat": "respiratory", "cough": "respiratory", "nasal_congestion": "respiratory",
    "allergy": "respiratory", "fever_pain": "pain", "back_pain": "pain", "muscle_pain": "pain", "joint_pain": "pain",
    "nerve_pain": "pain", "period_pain": "women", "vitamin_b": "vitamins", "vitamin_c": "vitamins",
    "vitamin_d": "vitamins", "iron": "vitamins", "heartburn": "stomach", "diarrhea": "stomach",
    "constipation": "stomach", "oral_ulcer": "mouth", "fungal_skin": "skin",
}

#: Group order and names for the app's browse list.
CATEGORIES: tuple[tuple[str, str, str], ...] = (
    ("respiratory", "Cold, cough and allergy", "برد وكحة وحساسية"),
    ("pain", "Pain and aches", "ألم ووجع"),
    ("stomach", "Stomach and gut", "المعدة والهضم"),
    ("skin", "Skin and hair", "الجلد والشعر"),
    ("mouth", "Mouth and teeth", "الفم والأسنان"),
    ("eyes", "Eyes", "العين"),
    ("vitamins", "Vitamins and supplements", "فيتامينات ومكملات"),
    ("women", "Women", "صحة المرأة"),
)


def _merged() -> tuple[Need, ...]:
    """The base needs with their extra options, followed by the extra needs."""
    from dataclasses import replace

    from app.data import medicines_extra as extra

    widened = tuple(
        replace(item, options=item.options + extra.EXTRA_OPTIONS.get(item.id, ()), category=_CATEGORY.get(item.id, ""))
        for item in NEEDS
    )
    return widened + extra.EXTRA_NEEDS


def all_needs() -> tuple[Need, ...]:
    return NEEDS


NEEDS = _merged()

from app.data import medicines_extra as _extra  # noqa: E402  (late on purpose: it needs Need and Option)

PRESCRIPTION_PATTERNS = PRESCRIPTION_PATTERNS + _extra.EXTRA_REFERRALS
