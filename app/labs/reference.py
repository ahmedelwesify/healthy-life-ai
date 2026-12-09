"""Reference data for reading a lab result.

One row per marker: the name a report uses in English and Arabic, the unit the
numbers are compared in, the usual adult reference range, and a plain sentence
explaining what the marker measures.

Where a marker has recognised bands (fasting glucose, HbA1c, vitamin D, the
lipid panel), ``bands`` names them, so the app can say "in the pre-diabetes
range" instead of only "above the range".

Nothing here diagnoses anything. The ranges are the common adult ones printed on
Egyptian lab reports; a lab's own printed range wins when the report shows one,
and a doctor reads the whole picture.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Band:
    """A named range: applies when the value is below ``below``.

    ``severity`` is the status the app shows for that band, so the chip and the
    words next to it can never disagree: low, normal or high.
    """

    below: float
    label_ar: str
    label_en: str
    severity: str = "normal"


@dataclass(frozen=True)
class Analyte:
    id: str
    name_en: str
    name_ar: str
    unit: str
    aliases: tuple[str, ...]
    male_low: float | None
    male_high: float | None
    female_low: float | None
    female_high: float | None
    explanation_ar: str
    explanation_en: str
    bands: tuple[Band, ...] = field(default_factory=tuple)
    # Wide sanity bounds: a value outside these is treated as a misread, not a result.
    plausible_low: float = 0.0
    plausible_high: float = 100000.0
    # Alternate units some reports use, with the factor to the unit above.
    unit_factors: tuple[tuple[str, float], ...] = field(default_factory=tuple)

    def range_for(self, sex: str | None) -> tuple[float | None, float | None]:
        if sex == "female" and (self.female_low is not None or self.female_high is not None):
            return self.female_low, self.female_high
        return self.male_low, self.male_high


ANALYTES: tuple[Analyte, ...] = (
    Analyte(
        id="hemoglobin",
        name_en="Hemoglobin",
        name_ar="الهيموجلوبين",
        unit="g/dL",
        aliases=("hemoglobin", "haemoglobin", "hgb", "hb", "الهيموجلوبين", "هيموجلوبين", "الهموجلوبين"),
        male_low=13.0,
        male_high=17.0,
        female_low=12.0,
        female_high=15.0,
        explanation_ar=(
            "الهيموجلوبين هو البروتين اللي بيحمل الأكسجين في الدم. لو أقل من المدى، ده ممكن يكون أنيميا "
            "(نقص حديد مثلاً)، ولو أعلى ممكن يكون بسبب جفاف أو أسباب تانية. الطبيب يحدد السبب."
        ),
        explanation_en=(
            "Hemoglobin carries oxygen in the blood. Below the range can mean anemia (low iron, for example); "
            "above it can come from dehydration or other causes. A doctor decides which."
        ),
        plausible_low=2.0,
        plausible_high=25.0,
    ),
    Analyte(
        id="hematocrit",
        name_en="Hematocrit",
        name_ar="الهيماتوكريت",
        unit="%",
        aliases=("hematocrit", "haematocrit", "hct", "pcv", "الهيماتوكريت", "هيماتوكريت"),
        male_low=40.0,
        male_high=50.0,
        female_low=36.0,
        female_high=46.0,
        explanation_ar=(
            "الهيماتوكريت هو نسبة خلايا الدم الحمراء من حجم الدم. بيتحرك مع الهيموجلوبين، وأي فرق بينهم "
            "الطبيب هو اللي يفسره."
        ),
        explanation_en=(
            "Hematocrit is the share of blood volume made up of red cells. It moves with hemoglobin, and a "
            "doctor reads any gap between the two."
        ),
        plausible_low=10.0,
        plausible_high=70.0,
    ),
    Analyte(
        id="rbc",
        name_en="Red blood cells",
        name_ar="كريات الدم الحمراء",
        unit="million/uL",
        aliases=("red blood cells", "red blood cell count", "rbc", "كريات الدم الحمراء", "كرات الدم الحمراء"),
        male_low=4.5,
        male_high=5.9,
        female_low=4.1,
        female_high=5.1,
        explanation_ar=(
            "عدد كريات الدم الحمراء. بيقل مع الأنيميا وبيزيد مع الجفاف أو التدخين. مش رقم بيقرر لوحده."
        ),
        explanation_en=(
            "The red cell count. It drops with anemia and rises with dehydration or smoking. Never a number "
            "that decides anything on its own."
        ),
        plausible_low=0.5,
        plausible_high=12.0,
    ),
    Analyte(
        id="wbc",
        name_en="White blood cells",
        name_ar="كريات الدم البيضاء",
        unit="10^3/uL",
        aliases=("white blood cells", "white blood cell count", "wbc", "leukocytes", "كريات الدم البيضاء", "كرات الدم البيضاء"),
        male_low=4.0,
        male_high=11.0,
        female_low=4.0,
        female_high=11.0,
        explanation_ar=(
            "كريات الدم البيضاء بتدافع عن الجسم. ارتفاعها ممكن يكون عدوى أو التهاب، وانخفاضها له أسباب "
            "تانية. الطبيب يقراها مع الأعراض."
        ),
        explanation_en=(
            "White cells defend the body. A rise can mean infection or inflammation; a low count has other "
            "causes. A doctor reads it together with the symptoms."
        ),
        plausible_low=0.2,
        plausible_high=200.0,
    ),
    Analyte(
        id="platelets",
        name_en="Platelets",
        name_ar="الصفائح الدموية",
        unit="10^3/uL",
        aliases=("platelets", "platelet count", "plt", "الصفائح الدموية", "صفائح دموية"),
        male_low=150.0,
        male_high=450.0,
        female_low=150.0,
        female_high=450.0,
        explanation_ar=(
            "الصفائح مسؤولة عن وقف النزيف. لو قليلة جدًا ممكن يبان كدمات أو نزيف من اللثة، ولو عالية "
            "ممكن تكون التهاب. الطبيب يقرر."
        ),
        explanation_en=(
            "Platelets stop bleeding. Very low counts can show as bruises or gum bleeding; high counts can "
            "come with inflammation. A doctor decides."
        ),
        plausible_low=5.0,
        plausible_high=2000.0,
    ),
    Analyte(
        id="mcv",
        name_en="MCV (red cell size)",
        name_ar="متوسط حجم كريات الدم",
        unit="fL",
        aliases=("mcv", "mean corpuscular volume", "متوسط حجم الكريات", "حجم الكريات"),
        male_low=80.0,
        male_high=100.0,
        female_low=80.0,
        female_high=100.0,
        explanation_ar=(
            "متوسط حجم كرية الدم. بيوجه الطبيب لنوع الأنيميا لو موجودة (نقص حديد أو نقص ب١٢ مثلاً)."
        ),
        explanation_en=(
            "The average size of a red cell. It points a doctor to the type of anemia, if there is one."
        ),
        plausible_low=40.0,
        plausible_high=150.0,
    ),
    Analyte(
        id="glucose_fasting",
        name_en="Fasting blood sugar",
        name_ar="سكر الدم صائم",
        unit="mg/dL",
        aliases=(
            "fasting blood sugar",
            "fasting blood glucose",
            "fasting glucose",
            "fbs",
            "fbg",
            "سكر صائم",
            "سكر الدم صائم",
            "السكر الصائم",
            "جلوكوز صائم",
        ),
        male_low=70.0,
        male_high=99.0,
        female_low=70.0,
        female_high=99.0,
        explanation_ar=(
            "سكر الدم بعد صيام ٨ ساعات. بين ١٠٠ و١٢٥ بيعتبر نطاق ما قبل السكري، و١٢٦ أو أكتر على قياسين "
            "بيخلي الطبيب يشك في السكري. الرقم لوحده مش تشخيص، والطبيب هو اللي بيأكده بتحليل تاني."
        ),
        explanation_en=(
            "Blood sugar after an 8-hour fast. 100 to 125 is the pre-diabetes range; 126 or more on two "
            "occasions makes a doctor look for diabetes. One number is not a diagnosis."
        ),
        bands=(
            Band(70, "أقل من الطبيعي", "below the usual range", "low"),
            Band(100, "طبيعي", "in the usual range"),
            Band(126, "نطاق ما قبل السكري", "pre-diabetes range", "high"),
            Band(10000, "مرتفع (نطاق السكري)", "high (diabetes range)", "high"),
        ),
        plausible_low=20.0,
        plausible_high=900.0,
        unit_factors=(("mmol/L", 18.016),),
    ),
    Analyte(
        id="glucose_random",
        name_en="Blood glucose",
        name_ar="سكر الدم",
        unit="mg/dL",
        aliases=("blood glucose", "blood sugar", "glucose", "سكر الدم", "سكر", "جلوكوز"),
        male_low=70.0,
        male_high=140.0,
        female_low=70.0,
        female_high=140.0,
        explanation_ar=(
            "سكر الدم من غير تحديد إن كنت صايم ولا لا. لو مش صايم، المدى المتوقع أعلى شوية من الصايم. "
            "الطبيب بيفرق بينهم، وممكن يطلب تحليل صايم أو تراكمي."
        ),
        explanation_en=(
            "Blood sugar without saying whether you had fasted. After eating, the expected range is higher. "
            "A doctor tells the two apart and may ask for a fasting or HbA1c test."
        ),
        bands=(
            Band(70, "أقل من الطبيعي", "below the usual range", "low"),
            Band(140, "طبيعي", "in the usual range"),
            Band(200, "مرتفع", "high", "high"),
            Band(10000, "مرتفع جدًا", "very high", "high"),
        ),
        plausible_low=20.0,
        plausible_high=900.0,
        unit_factors=(("mmol/L", 18.016),),
    ),
    Analyte(
        id="hba1c",
        name_en="HbA1c",
        name_ar="الهيموجلوبين السكري",
        unit="%",
        aliases=("hba1c", "hemoglobin a1c", "haemoglobin a1c", "a1c", "glycated hemoglobin", "الهيموجلوبين السكري", "السكر التراكمي"),
        male_low=4.0,
        male_high=5.6,
        female_low=4.0,
        female_high=5.6,
        explanation_ar=(
            "متوسط سكر الدم على آخر شهرين لثلاثة. من ٥.٧ لـ٦.٤ نطاق ما قبل السكري، و٦.٥ أو أكتر الطبيب "
            "بيعتبره مؤشر سكري ويأكده. بيقول الاتجاه العام، مش قراية يوم واحد."
        ),
        explanation_en=(
            "Average blood sugar over the last two to three months. 5.7 to 6.4 is the pre-diabetes range; "
            "6.5 or more is a sign a doctor confirms. It shows the trend, not one day."
        ),
        bands=(
            Band(5.7, "طبيعي", "in the usual range"),
            Band(6.5, "نطاق ما قبل السكري", "pre-diabetes range", "high"),
            Band(30, "مرتفع (نطاق السكري)", "high (diabetes range)", "high"),
        ),
        plausible_low=2.0,
        plausible_high=20.0,
    ),
    Analyte(
        id="creatinine",
        name_en="Creatinine",
        name_ar="الكرياتينين",
        unit="mg/dL",
        aliases=("creatinine", "serum creatinine", "الكرياتينين", "كرياتينين"),
        male_low=0.7,
        male_high=1.3,
        female_low=0.6,
        female_high=1.1,
        explanation_ar=(
            "الكرياتينين ناتج عضلي بتفلتره الكلى. ارتفاعه ممكن يعني الكلى مش بتفلتر كويس، أو جفاف، أو "
            "مجرد عضلات كبيرة. الطبيب يقراه مع تحاليل الكلى التانية."
        ),
        explanation_en=(
            "Creatinine is a muscle waste product the kidneys filter out. A rise can mean the kidneys are "
            "filtering less well, dehydration, or simply more muscle. A doctor reads it with the rest."
        ),
        plausible_low=0.1,
        plausible_high=20.0,
        unit_factors=(("umol/L", 1 / 88.4), ("µmol/L", 1 / 88.4)),
    ),
    Analyte(
        id="urea",
        name_en="Urea",
        name_ar="اليوريا",
        unit="mg/dL",
        aliases=("blood urea", "serum urea", "urea", "اليوريا", "يوريا"),
        male_low=15.0,
        male_high=45.0,
        female_low=15.0,
        female_high=45.0,
        explanation_ar=(
            "اليوريا بتتكون من تكسير البروتين وبتطلع من الكلى. بتتأثر بالأكل والمياه، فالطبيب بيقراها مع "
            "الكرياتينين."
        ),
        explanation_en=(
            "Urea comes from protein breakdown and leaves through the kidneys. Food and water shift it, so "
            "a doctor reads it with creatinine."
        ),
        plausible_low=3.0,
        plausible_high=400.0,
        unit_factors=(("mmol/L", 6.006),),
    ),
    Analyte(
        id="alt",
        name_en="ALT (liver enzyme)",
        name_ar="إنزيم ALT للكبد",
        unit="U/L",
        aliases=("alt", "sgpt", "alanine aminotransferase", "انزيم alt", "إنزيم alt", "الانزيمات الكبدية"),
        male_low=7.0,
        male_high=55.0,
        female_low=7.0,
        female_high=45.0,
        explanation_ar=(
            "إنزيم في خلايا الكبد. ارتفاعه ممكن يحصل مع التهاب كبد أو دهون على الكبد أو أدوية، وبيرجع "
            "طبيعي بعدين في حالات كتير. الطبيب هو اللي يفسره."
        ),
        explanation_en=(
            "An enzyme inside liver cells. It can rise with liver inflammation, fatty liver or some medicines, "
            "and often settles again. A doctor interprets it."
        ),
        plausible_low=0.0,
        plausible_high=5000.0,
    ),
    Analyte(
        id="ast",
        name_en="AST (liver enzyme)",
        name_ar="إنزيم AST",
        unit="U/L",
        aliases=("ast", "sgot", "aspartate aminotransferase", "انزيم ast", "إنزيم ast"),
        male_low=8.0,
        male_high=48.0,
        female_low=8.0,
        female_high=48.0,
        explanation_ar=(
            "إنزيم موجود في الكبد والعضلات. التمرين العنيف ممكن يرفعه، فمش دايمًا معناه مشكلة في الكبد."
        ),
        explanation_en=(
            "An enzyme found in the liver and in muscle. Hard training can raise it, so it does not always "
            "mean a liver problem."
        ),
        plausible_low=0.0,
        plausible_high=5000.0,
    ),
    Analyte(
        id="cholesterol_total",
        name_en="Total cholesterol",
        name_ar="الكوليسترول الكلي",
        unit="mg/dL",
        aliases=("total cholesterol", "cholesterol total", "cholesterol", "الكوليسترول الكلي", "كوليسترول"),
        male_low=None,
        male_high=200.0,
        female_low=None,
        female_high=200.0,
        explanation_ar=(
            "مجموع الكوليسترول في الدم. أقل من ٢٠٠ هو المدى المرغوب، ومن ٢٠٠ لـ٢٣٩ حدّي. الرقم لوحده "
            "مش كفاية، لأن الطبيب بيبص على LDL وHDL والدهون الثلاثية ومعاهم عوامل الخطر."
        ),
        explanation_en=(
            "All the cholesterol in the blood. Below 200 is the desirable range; 200 to 239 is borderline. "
            "One number is not enough: a doctor reads it with LDL, HDL, triglycerides and risk factors."
        ),
        bands=(
            Band(200, "في المدى المرغوب", "desirable range"),
            Band(240, "حدّي", "borderline", "high"),
            Band(1000, "مرتفع", "high", "high"),
        ),
        plausible_low=20.0,
        plausible_high=900.0,
        unit_factors=(("mmol/L", 38.67),),
    ),
    Analyte(
        id="ldl",
        name_en="LDL cholesterol",
        name_ar="الكوليسترول الضار LDL",
        unit="mg/dL",
        aliases=("ldl cholesterol", "ldl-c", "ldl", "الكوليسترول الضار", "الldl"),
        male_low=None,
        male_high=130.0,
        female_low=None,
        female_high=130.0,
        explanation_ar=(
            "الكوليسترول اللي بيترسب في الشرايين مع الوقت. أقل من ١٠٠ هو الأمثل، والهدف بيختلف من شخص "
            "لآخر حسب التاريخ الصحي، والطبيب هو اللي يحدد هدفك."
        ),
        explanation_en=(
            "The cholesterol that settles in arteries over time. Below 100 is optimal, and the target differs "
            "from person to person; a doctor sets yours."
        ),
        bands=(
            Band(100, "أمثل", "optimal"),
            Band(130, "قريب من الأمثل", "near optimal"),
            Band(160, "مرتفع", "high", "high"),
            Band(1000, "مرتفع جدًا", "very high", "high"),
        ),
        plausible_low=10.0,
        plausible_high=800.0,
        unit_factors=(("mmol/L", 38.67),),
    ),
    Analyte(
        id="hdl",
        name_en="HDL cholesterol",
        name_ar="الكوليسترول المفيد HDL",
        unit="mg/dL",
        aliases=("hdl cholesterol", "hdl-c", "hdl", "الكوليسترول المفيد", "الhdl"),
        male_low=40.0,
        male_high=None,
        female_low=50.0,
        female_high=None,
        explanation_ar=(
            "الكوليسترول المفيد: بيساعد في سحب الكوليسترول من الشرايين. كل ما كان أعلى كان أحسن، والرياضة "
            "بترفعه."
        ),
        explanation_en=(
            "The useful cholesterol: it helps clear cholesterol from arteries. Higher is better, and exercise "
            "raises it."
        ),
        bands=(
            Band(40, "أقل من المدى", "below the usual range", "low"),
            Band(60, "طبيعي", "in the usual range"),
            Band(1000, "مرتفع (مفيد)", "high (protective)"),
        ),
        plausible_low=5.0,
        plausible_high=200.0,
        unit_factors=(("mmol/L", 38.67),),
    ),
    Analyte(
        id="triglycerides",
        name_en="Triglycerides",
        name_ar="الدهون الثلاثية",
        unit="mg/dL",
        aliases=("triglycerides", "triglyceride", "tg", "الدهون الثلاثية", "دهون ثلاثية"),
        male_low=None,
        male_high=150.0,
        female_low=None,
        female_high=150.0,
        explanation_ar=(
            "نوع من الدهون بيزيد مع السكريات والنشويات الكتير والوزن الزايد. أقل من ١٥٠ هو المدى "
            "المرغوب، والصيام قبل التحليل بيفرق في الرقم."
        ),
        explanation_en=(
            "A fat that rises with a lot of sugar and starch and with extra weight. Below 150 is desirable, "
            "and fasting before the test changes the number."
        ),
        bands=(
            Band(150, "في المدى المرغوب", "desirable range"),
            Band(200, "حدّي", "borderline", "high"),
            Band(500, "مرتفع", "high", "high"),
            Band(5000, "مرتفع جدًا", "very high", "high"),
        ),
        plausible_low=10.0,
        plausible_high=5000.0,
        unit_factors=(("mmol/L", 88.57),),
    ),
    Analyte(
        id="tsh",
        name_en="TSH (thyroid)",
        name_ar="هرمون الغدة الدرقية TSH",
        unit="mIU/L",
        aliases=("tsh", "thyroid stimulating hormone", "هرمون الغدة الدرقية", "الغدة الدرقية tsh"),
        male_low=0.4,
        male_high=4.0,
        female_low=0.4,
        female_high=4.0,
        explanation_ar=(
            "الهرمون اللي بيأمر الغدة الدرقية تشتغل. لو عالي ممكن تكون الغدة كسولة، ولو واطي ممكن تكون "
            "نشطة زيادة. الطبيب يقراه مع T4 والأعراض."
        ),
        explanation_en=(
            "The hormone that tells the thyroid to work. A high value can mean an underactive thyroid, a low "
            "one an overactive thyroid. A doctor reads it with T4 and symptoms."
        ),
        plausible_low=0.001,
        plausible_high=200.0,
    ),
    Analyte(
        id="ft4",
        name_en="Free T4",
        name_ar="هرمون T4 الحر",
        unit="ng/dL",
        aliases=("free t4", "ft4", "free thyroxine", "t4 free", "هرمون t4", "t4 الحر"),
        male_low=0.8,
        male_high=1.8,
        female_low=0.8,
        female_high=1.8,
        explanation_ar=(
            "هرمون الغدة الدرقية الفعّال. بيتقرا مع TSH، ومش بيتفسر لوحده."
        ),
        explanation_en=("The active thyroid hormone. Read together with TSH, never alone."),
        plausible_low=0.01,
        plausible_high=20.0,
        unit_factors=(("pmol/L", 1 / 12.87),),
    ),
    Analyte(
        id="vitamin_d",
        name_en="Vitamin D",
        name_ar="فيتامين د",
        unit="ng/mL",
        aliases=("vitamin d", "25-oh vitamin d", "25 hydroxy vitamin d", "vit d", "فيتامين د", "فيتامين دي"),
        male_low=30.0,
        male_high=100.0,
        female_low=30.0,
        female_high=100.0,
        explanation_ar=(
            "فيتامين د بيساعد في امتصاص الكالسيوم وصحة العضم. أقل من ٢٠ نقص واضح، ومن ٢٠ لـ٣٠ نقص بسيط. "
            "الطبيب أو الصيدلي بيحدد المكمل المناسب، خصوصًا إن الجرعات العالية محتاجة متابعة."
        ),
        explanation_en=(
            "Vitamin D helps absorb calcium and keeps bone healthy. Below 20 is a clear deficiency; 20 to 30 "
            "is mild. A doctor or pharmacist sets any supplement, since high doses need follow-up."
        ),
        bands=(
            Band(20, "نقص واضح", "deficiency", "low"),
            Band(30, "نقص بسيط", "insufficiency", "low"),
            Band(100, "طبيعي", "in the usual range"),
            Band(1000, "مرتفع", "high", "high"),
        ),
        plausible_low=1.0,
        plausible_high=300.0,
        unit_factors=(("nmol/L", 1 / 2.5),),
    ),
    Analyte(
        id="vitamin_b12",
        name_en="Vitamin B12",
        name_ar="فيتامين ب١٢",
        unit="pg/mL",
        aliases=("vitamin b12", "vit b12", "b12", "cobalamin", "فيتامين ب12", "فيتامين b12", "ب12"),
        male_low=200.0,
        male_high=900.0,
        female_low=200.0,
        female_high=900.0,
        explanation_ar=(
            "فيتامين ب١٢ مهم للأعصاب والدم. نقصه شائع مع النظام النباتي أو مشاكل المعدة، وممكن يعمل تنميل "
            "وتعب. الطبيب يقراه مع الهيموجلوبين وحجم الكريات."
        ),
        explanation_en=(
            "B12 matters for nerves and blood. Deficiency is common with a plant-based diet or stomach "
            "problems and can cause tingling and tiredness. A doctor reads it with hemoglobin and MCV."
        ),
        plausible_low=20.0,
        plausible_high=5000.0,
        unit_factors=(("pmol/L", 1 / 0.738),),
    ),
    Analyte(
        id="ferritin",
        name_en="Ferritin (iron stores)",
        name_ar="الفيريتين (مخزون الحديد)",
        unit="ng/mL",
        aliases=("ferritin", "serum ferritin", "الفيريتين", "مخزون الحديد", "فيريتين"),
        male_low=24.0,
        male_high=336.0,
        female_low=11.0,
        female_high=307.0,
        explanation_ar=(
            "بيقول مخزون الحديد في الجسم. لو واطي مع هيموجلوبين واطي، دي أنيميا نقص حديد. ارتفاعه ممكن "
            "يكون التهاب، والطبيب يفسره."
        ),
        explanation_en=(
            "Shows the body's iron stores. Low ferritin with low hemoglobin is iron-deficiency anemia. A high "
            "value can come with inflammation; a doctor interprets it."
        ),
        plausible_low=1.0,
        plausible_high=5000.0,
    ),
    Analyte(
        id="uric_acid",
        name_en="Uric acid",
        name_ar="حمض اليوريك",
        unit="mg/dL",
        aliases=("uric acid", "serum uric acid", "حمض اليوريك", "اليوريك اسيد"),
        male_low=3.4,
        male_high=7.0,
        female_low=2.4,
        female_high=6.0,
        explanation_ar=(
            "ناتج تكسير مواد اسمها البيورينات. ارتفاعه بيرتبط بحصوات الكلى والنقرس، ومش معناه إنك هتتعب "
            "لازم. الطبيب يقراه مع الأعراض."
        ),
        explanation_en=(
            "A waste product from purines. A high value is linked to kidney stones and gout but does not mean "
            "symptoms will follow. A doctor reads it with the symptoms."
        ),
        plausible_low=0.5,
        plausible_high=30.0,
        unit_factors=(("umol/L", 1 / 59.48), ("µmol/L", 1 / 59.48)),
    ),
    Analyte(
        id="bilirubin_total",
        name_en="Total bilirubin",
        name_ar="البيليروبين الكلي",
        unit="mg/dL",
        aliases=("total bilirubin", "bilirubin total", "bilirubin", "البيليروبين", "الصفراء"),
        male_low=0.3,
        male_high=1.2,
        female_low=0.3,
        female_high=1.2,
        explanation_ar=(
            "صبغة بيكسرها الكبد. ارتفاعها البسيط شائع ومش خطير دايمًا، وارتفاعها الواضح ممكن يعمل صفار في "
            "العين. الطبيب يقرر."
        ),
        explanation_en=(
            "A pigment the liver breaks down. Mild rises are common and not always serious; a clear rise can "
            "show as yellow eyes. A doctor decides."
        ),
        plausible_low=0.05,
        plausible_high=40.0,
        unit_factors=(("umol/L", 1 / 17.1), ("µmol/L", 1 / 17.1)),
    ),
    Analyte(
        id="albumin",
        name_en="Albumin",
        name_ar="الألبيومين",
        unit="g/dL",
        aliases=("albumin", "serum albumin", "الألبيومين", "الزلال"),
        male_low=3.5,
        male_high=5.0,
        female_low=3.5,
        female_high=5.0,
        explanation_ar=(
            "أهم بروتين في الدم، بيحافظ على السوائل جوه الأوعية. بيقل مع سوء التغذية أو مشاكل الكبد "
            "والكلى."
        ),
        explanation_en=(
            "The main protein in blood; it keeps fluid inside the vessels. It drops with poor nutrition or "
            "liver and kidney problems."
        ),
        plausible_low=0.5,
        plausible_high=8.0,
        unit_factors=(("g/L", 1 / 10),),
    ),
    Analyte(
        id="calcium",
        name_en="Calcium",
        name_ar="الكالسيوم",
        unit="mg/dL",
        aliases=("calcium", "serum calcium", "الكالسيوم", "كالسيوم"),
        male_low=8.6,
        male_high=10.3,
        female_low=8.6,
        female_high=10.3,
        explanation_ar=(
            "الكالسيوم في الدم بيتحكم فيه هرمونات وفيتامين د. الرقم مش بيقول قوة العضم، والطبيب هو اللي "
            "يقراه."
        ),
        explanation_en=(
            "Blood calcium is controlled by hormones and vitamin D. The number does not measure bone strength; "
            "a doctor reads it."
        ),
        plausible_low=2.0,
        plausible_high=25.0,
        unit_factors=(("mmol/L", 4.008),),
    ),
    Analyte(
        id="sodium",
        name_en="Sodium",
        name_ar="الصوديوم",
        unit="mmol/L",
        aliases=("sodium", "na+", "الصوديوم", "صوديوم"),
        male_low=135.0,
        male_high=145.0,
        female_low=135.0,
        female_high=145.0,
        explanation_ar=(
            "ملح الدم، بيتأثر بشرب المياه والأدوية. الفرق البسيط مش خطير عادة، والفرق الكبير محتاج طبيب."
        ),
        explanation_en=(
            "The body's salt balance; water intake and medicines shift it. Small shifts are usually harmless; "
            "a large one needs a doctor."
        ),
        plausible_low=90.0,
        plausible_high=200.0,
    ),
    Analyte(
        id="potassium",
        name_en="Potassium",
        name_ar="البوتاسيوم",
        unit="mmol/L",
        aliases=("potassium", "k+", "البوتاسيوم", "بوتاسيوم"),
        male_low=3.5,
        male_high=5.1,
        female_low=3.5,
        female_high=5.1,
        explanation_ar=(
            "البوتاسيوم مهم لضربات القلب والعضلات. الارتفاع أو الانخفاض الواضح محتاج مراجعة طبيب، خصوصًا لو "
            "بتاخد أدوية للضغط أو مدرات."
        ),
        explanation_en=(
            "Potassium matters for the heartbeat and muscles. A clear high or low value needs a doctor, "
            "especially on blood-pressure or diuretic medicines."
        ),
        plausible_low=1.0,
        plausible_high=10.0,
    ),
    Analyte(
        id="crp",
        name_en="CRP",
        name_ar="بروتين الالتهاب CRP",
        unit="mg/L",
        aliases=("crp", "c-reactive protein", "c reactive protein", "بروتين سي التفاعلي", "الالتهاب crp"),
        male_low=None,
        male_high=5.0,
        female_low=None,
        female_high=5.0,
        explanation_ar=(
            "علامة التهاب عامة، مش بتقول مكانه ولا سببه. ممكن ترتفع مع عدوى أو إصابة أو مجهود شديد."
        ),
        explanation_en=(
            "A general inflammation marker; it does not say where or why. It rises with infection, injury or "
            "hard effort."
        ),
        plausible_low=0.0,
        plausible_high=500.0,
    ),
    Analyte(
        id="esr",
        name_en="ESR",
        name_ar="سرعة ترسيب الدم ESR",
        unit="mm/hr",
        aliases=("esr", "erythrocyte sedimentation rate", "سرعة الترسيب", "سرعة ترسيب الدم"),
        male_low=0.0,
        male_high=15.0,
        female_low=0.0,
        female_high=20.0,
        explanation_ar=(
            "تحليل قديم وبسيط بيعكس التهاب. مش بيقول السبب، وبيتأثر بالسن والأنيميا والحمل."
        ),
        explanation_en=(
            "An old, simple test that reflects inflammation. It does not name a cause and shifts with age, "
            "anemia and pregnancy."
        ),
        plausible_low=0.0,
        plausible_high=200.0,
    ),
    Analyte(
        id="alp",
        name_en="ALP (alkaline phosphatase)",
        name_ar="إنزيم ALP",
        unit="U/L",
        aliases=("alp", "alkaline phosphatase", "انزيمات الكبد alp", "إنزيم alp"),
        male_low=40.0,
        male_high=129.0,
        female_low=40.0,
        female_high=129.0,
        explanation_ar=(
            "إنزيم موجود في الكبد والعضم. بيطلع طبيعي في سن النمو، والطبيب هو اللي يفسر ارتفاعه."
        ),
        explanation_en=(
            "An enzyme found in liver and bone. It runs high during growth, and a doctor interprets a rise."
        ),
        plausible_low=5.0,
        plausible_high=3000.0,
    ),
    Analyte(
        id="total_protein",
        name_en="Total protein",
        name_ar="البروتين الكلي",
        unit="g/dL",
        aliases=("total protein", "serum total protein", "البروتين الكلي", "بروتين كلي"),
        male_low=6.4,
        male_high=8.3,
        female_low=6.4,
        female_high=8.3,
        explanation_ar=(
            "مجموع بروتينات الدم. بيتقرا مع الألبيومين، والتغذية والكبد والكلى بيأثروا فيه."
        ),
        explanation_en=(
            "All the proteins in blood. Read with albumin; nutrition, liver and kidneys all shift it."
        ),
        plausible_low=1.0,
        plausible_high=15.0,
        unit_factors=(("g/L", 1 / 10),),
    ),
)

BY_ID: dict[str, Analyte] = {item.id: item for item in ANALYTES}


def all_analytes() -> tuple[Analyte, ...]:
    return ANALYTES
