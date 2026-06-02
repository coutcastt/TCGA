#!/usr/bin/env python
"""Generate coursework (курсовая работа) as Word document with GOST RB formatting."""
import os
import sys
from docx import Document
from docx.shared import Pt, Cm, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLES = os.path.join(BASE, "results", "tables")
FIGURES = os.path.join(BASE, "results", "figures")
DATA = os.path.join(BASE, "data", "processed")

# Load project data
comparison = pd.read_csv(os.path.join(TABLES, "final_model_comparison.csv"), index_col=0)
pathway_coef = pd.read_csv(os.path.join(TABLES, "pathway_cox_coefficients.csv"), index_col=0)
gene_coef = pd.read_csv(os.path.join(TABLES, "gene_cox_coefficients.csv"), index_col=0)
rsf_path_imp = pd.read_csv(os.path.join(TABLES, "rsf_pathway_importance.csv"), index_col=0)
clinical = pd.read_csv(os.path.join(DATA, "cohort_clinical_modeling.csv"))

n_patients = len(clinical)
n_events = int(clinical["event_os"].sum())
n_censored = n_patients - n_events
event_rate = n_events / n_patients
median_age = clinical["age_at_diagnosis_years"].median()
median_os = clinical["os_time"].median()


def setup_document():
    """Create document with GOST RB formatting."""
    doc = Document()

    # Page margins: left 3cm, right 1.5cm, top 2cm, bottom 2cm
    for section in doc.sections:
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)
        section.left_margin = Cm(3)
        section.right_margin = Cm(1.5)

    # Default font
    style = doc.styles["Normal"]
    font = style.font
    font.name = "Times New Roman"
    font.size = Pt(14)
    style.paragraph_format.line_spacing = 1.5
    style.paragraph_format.first_line_indent = Cm(1.25)
    style.paragraph_format.space_after = Pt(0)
    style.paragraph_format.space_before = Pt(0)

    # Heading styles
    for i in range(1, 4):
        h_style = doc.styles[f"Heading {i}"]
        h_style.font.name = "Times New Roman"
        h_style.font.bold = True
        h_style.font.color.rgb = RGBColor(0, 0, 0)
        h_style.paragraph_format.first_line_indent = Cm(0)
        h_style.paragraph_format.space_before = Pt(12)
        h_style.paragraph_format.space_after = Pt(6)
        if i == 1:
            h_style.font.size = Pt(16)
        elif i == 2:
            h_style.font.size = Pt(14)
        else:
            h_style.font.size = Pt(14)

    return doc


def add_centered_text(doc, text, font_size=14, bold=False, space_after=6):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(space_after)
    run = p.add_run(text)
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.name = "Times New Roman"
    return p


def add_normal_text(doc, text, bold=False, indent=True):
    p = doc.add_paragraph()
    if not indent:
        p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run(text)
    run.font.name = "Times New Roman"
    run.font.size = Pt(14)
    run.font.bold = bold
    return p


def add_figure(doc, img_path, caption, fig_num):
    """Add figure with caption below."""
    if not os.path.exists(img_path):
        add_normal_text(doc, f"[Рисунок {fig_num} — {caption}]")
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run()
    run.add_picture(img_path, width=Inches(5.5))

    cap_p = doc.add_paragraph()
    cap_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap_p.paragraph_format.first_line_indent = Cm(0)
    cap_p.paragraph_format.space_after = Pt(12)
    cap_run = cap_p.add_run(f"Рисунок {fig_num} — {caption}")
    cap_run.font.size = Pt(12)
    cap_run.font.name = "Times New Roman"


def add_table_with_caption(doc, df, caption, table_num, col_widths=None):
    """Add table with caption above."""
    cap_p = doc.add_paragraph()
    cap_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap_p.paragraph_format.first_line_indent = Cm(0)
    cap_p.paragraph_format.space_before = Pt(12)
    cap_run = cap_p.add_run(f"Таблица {table_num} — {caption}")
    cap_run.font.size = Pt(12)
    cap_run.font.name = "Times New Roman"

    rows = len(df) + 1
    cols = len(df.columns) + (1 if df.index.name or True else 0)

    table = doc.add_table(rows=rows, cols=cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Header
    hdr = table.rows[0].cells
    hdr[0].text = ""
    for j, col_name in enumerate(df.columns):
        hdr[j + 1].text = str(col_name)

    # Data
    for i, (idx, row) in enumerate(df.iterrows()):
        cells = table.rows[i + 1].cells
        cells[0].text = str(idx)
        for j, val in enumerate(row):
            if pd.isna(val):
                cells[j + 1].text = "—"
            elif isinstance(val, float):
                cells[j + 1].text = f"{val:.4f}"
            else:
                cells[j + 1].text = str(val)

    # Format cells
    for row in table.rows:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.first_line_indent = Cm(0)
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in paragraph.runs:
                    run.font.size = Pt(11)
                    run.font.name = "Times New Roman"

    doc.add_paragraph()  # spacing
    return table


def write_title_page(doc):
    """Write title page."""
    for _ in range(2):
        doc.add_paragraph()

    add_centered_text(doc, "МИНИСТЕРСТВО ОБРАЗОВАНИЯ РЕСПУБЛИКИ БЕЛАРУСЬ", 14, True)
    add_centered_text(doc, "Белорусский государственный университет", 14, False)
    add_centered_text(doc, "Факультет прикладной математики и информатики", 14, False)
    add_centered_text(doc, "Кафедра математического моделирования и анализа данных", 12, False)

    for _ in range(4):
        doc.add_paragraph()

    add_centered_text(doc, "КУРСОВАЯ РАБОТА", 16, True)
    add_centered_text(doc, "", 14)
    add_centered_text(doc,
        "Прогнозирование overall survival в TCGA-BRCA по клиническим "
        "признакам и RNA-seq с сравнением gene-level и pathway-level представлений",
        14, True, space_after=0)

    for _ in range(5):
        doc.add_paragraph()

    # Right-aligned student info
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run("Выполнила:")
    run.font.size = Pt(14)
    run.font.name = "Times New Roman"

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run("студентка 3 курса 4 группы")
    run.font.size = Pt(14)
    run.font.name = "Times New Roman"

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run("Гапоник Виктория Николаевна")
    run.font.size = Pt(14)
    run.font.name = "Times New Roman"

    doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run("Научный руководитель:")
    run.font.size = Pt(14)
    run.font.name = "Times New Roman"

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run("старший преподаватель")
    run.font.size = Pt(14)
    run.font.name = "Times New Roman"

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run("Ковалев Олег Федорович")
    run.font.size = Pt(14)
    run.font.name = "Times New Roman"

    for _ in range(5):
        doc.add_paragraph()

    add_centered_text(doc, "Минск, 2025", 14, False)
    doc.add_page_break()


def write_contents(doc):
    """Write table of contents page."""
    add_centered_text(doc, "СОДЕРЖАНИЕ", 16, True)
    doc.add_paragraph()

    toc_items = [
        ("ВВЕДЕНИЕ", "3"),
        ("ГЛАВА 1. ТЕОРЕТИЧЕСКИЕ И МЕТОДОЛОГИЧЕСКИЕ ОСНОВЫ", "5"),
        ("1.1. Особенности survival-задач в биомедицинских исследованиях", "5"),
        ("1.2. RNA-seq как источник признаков для прогностических моделей", "6"),
        ("1.3. Подходы к survival-моделированию", "7"),
        ("1.4. Gene-level и pathway-level представления транскриптомных данных", "9"),
        ("ГЛАВА 2. ДАННЫЕ, ИНСТРУМЕНТЫ И РЕАЛИЗАЦИЯ ПРОЕКТА", "10"),
        ("2.1. Описание когорты TCGA-BRCA", "10"),
        ("2.2. Получение и подготовка данных", "11"),
        ("2.3. Формирование признаков для моделирования", "13"),
        ("2.4. Схема вычислительного пайплайна", "15"),
        ("ГЛАВА 3. ЭКСПЕРИМЕНТАЛЬНАЯ ЧАСТЬ И АНАЛИЗ РЕЗУЛЬТАТОВ", "16"),
        ("3.1. Exploratory data analysis", "16"),
        ("3.2. Построение survival-моделей", "18"),
        ("3.3. Сравнение моделей", "21"),
        ("3.4. Интерпретация результатов", "23"),
        ("3.5. Ограничения исследования", "25"),
        ("ЗАКЛЮЧЕНИЕ", "26"),
        ("СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ", "28"),
        ("ПРИЛОЖЕНИЯ", "30"),
    ]

    for item, page in toc_items:
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0)
        if item.startswith("ГЛАВА") or item in ["ВВЕДЕНИЕ", "ЗАКЛЮЧЕНИЕ",
                                                  "СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ",
                                                  "ПРИЛОЖЕНИЯ"]:
            run = p.add_run(f"{item}")
            run.font.bold = True
        else:
            run = p.add_run(f"  {item}")
        run.font.size = Pt(14)
        run.font.name = "Times New Roman"
        # Add dots and page number
        tab_run = p.add_run(f"{'.' * 3} {page}")
        tab_run.font.size = Pt(14)
        tab_run.font.name = "Times New Roman"

    doc.add_page_break()


def write_abbreviations(doc):
    """Write abbreviations section."""
    add_centered_text(doc, "ПЕРЕЧЕНЬ СОКРАЩЕНИЙ И ОБОЗНАЧЕНИЙ", 16, True)
    doc.add_paragraph()

    abbrevs = [
        ("TCGA", "The Cancer Genome Atlas — международный проект по геномике рака"),
        ("BRCA", "Breast Cancer — рак молочной железы"),
        ("GDC", "Genomic Data Commons — репозиторий геномных данных"),
        ("RNA-seq", "RNA sequencing — секвенирование РНК"),
        ("OS", "Overall Survival — общая выживаемость"),
        ("TPM", "Transcripts Per Million — нормализованная экспрессия генов"),
        ("Cox PH", "Cox Proportional Hazards — модель пропорциональных рисков Кокса"),
        ("RSF", "Random Survival Forest — случайный лес выживаемости"),
        ("C-index", "Concordance index — индекс конкордантности"),
        ("td-AUC", "Time-dependent AUC — зависящая от времени площадь под ROC-кривой"),
        ("IBS", "Integrated Brier Score — интегральная оценка Брайера"),
        ("KM", "Kaplan–Meier — метод Каплана–Мейера"),
        ("HR", "Hazard Ratio — отношение рисков"),
        ("CV", "Cross-Validation — перекрёстная проверка"),
        ("EDA", "Exploratory Data Analysis — разведочный анализ данных"),
        ("EMT", "Epithelial-Mesenchymal Transition — эпителиально-мезенхимальный переход"),
    ]

    for abbr, desc in abbrevs:
        p = doc.add_paragraph()
        run_abbr = p.add_run(f"{abbr}")
        run_abbr.font.bold = True
        run_abbr.font.size = Pt(14)
        run_abbr.font.name = "Times New Roman"
        run_desc = p.add_run(f" — {desc}")
        run_desc.font.size = Pt(14)
        run_desc.font.name = "Times New Roman"

    doc.add_page_break()


def write_introduction(doc):
    """Write introduction section."""
    doc.add_heading("ВВЕДЕНИЕ", level=1)

    texts = [
        "Рак молочной железы является наиболее распространённым онкологическим заболеванием "
        "у женщин во всём мире и одной из ведущих причин смертности от рака. Прогнозирование "
        "общей выживаемости (overall survival, OS) является ключевой задачей клинической "
        "онкологии, позволяющей стратифицировать пациентов по группам риска и принимать "
        "обоснованные решения о стратегии лечения.",

        "Развитие технологий высокопроизводительного секвенирования, в частности RNA-seq, "
        "открыло возможность использования транскриптомных данных в качестве прогностических "
        "признаков. Однако открытым остаётся вопрос о наиболее эффективном способе "
        "представления транскриптомной информации: на уровне отдельных генов (gene-level) "
        "или на уровне биологических путей и сигнатур (pathway-level).",

        "Объектом исследования является когорта пациентов с раком молочной железы из проекта "
        "The Cancer Genome Atlas (TCGA-BRCA), включающая клинические данные и данные "
        "RNA-seq.",

        "Предметом исследования являются методы survival-моделирования с использованием "
        "клинических и транскриптомных признаков для прогнозирования общей выживаемости.",

        "Цель работы — реализовать end-to-end пайплайн survival-моделирования и провести "
        "сравнительный анализ gene-level и pathway-level представлений транскриптомных данных "
        "для прогнозирования общей выживаемости в когорте TCGA-BRCA.",

        "Для достижения поставленной цели решаются следующие задачи:\n"
        "— получение и подготовка клинических и транскриптомных данных из GDC;\n"
        "— формирование gene-level и pathway-level признаков;\n"
        "— построение пяти survival-моделей (Cox PH, Elastic Net Cox, Random Survival Forest);\n"
        "— сравнение моделей по c-index, time-dependent AUC, Integrated Brier Score;\n"
        "— интерпретация результатов с учётом ограничений исследования.",

        "Методы исследования: модель пропорциональных рисков Кокса, регуляризованная модель "
        "Кокса (elastic net), Random Survival Forest, метод Каплана–Мейера, log-rank тест, "
        "перекрёстная валидация.",

        "Практическая значимость работы заключается в реализации воспроизводимого пайплайна "
        "survival-моделирования и в получении обоснованных выводов о сравнительной "
        "эффективности gene-level и pathway-level подходов к прогнозированию выживаемости "
        "при раке молочной железы.",

        "Работа состоит из введения, трёх глав, заключения, списка использованных источников "
        "и приложений. В первой главе рассматриваются теоретические основы survival-анализа "
        "и подходы к представлению транскриптомных данных. Во второй главе описываются данные, "
        "используемые инструменты и реализованный пайплайн. В третьей главе представлены "
        "результаты экспериментов и их интерпретация.",
    ]

    for text in texts:
        add_normal_text(doc, text)

    doc.add_page_break()


def write_chapter1(doc):
    """Write Chapter 1: Theoretical foundations."""
    doc.add_heading("ГЛАВА 1. ТЕОРЕТИЧЕСКИЕ И МЕТОДОЛОГИЧЕСКИЕ ОСНОВЫ ПРОГНОЗИРОВАНИЯ ВЫЖИВАЕМОСТИ", level=1)

    doc.add_heading("1.1. Особенности survival-задач в биомедицинских исследованиях", level=2)

    texts_11 = [
        "Survival analysis (анализ выживаемости) — раздел статистики, изучающий время до "
        "наступления определённого события. В онкологии основным endpoint является общая "
        "выживаемость (overall survival, OS), определяемая как время от момента постановки "
        "диагноза до смерти от любой причины.",

        "Ключевая особенность survival-данных — наличие цензурирования (censoring). Пациент "
        "считается цензурированным, если на момент окончания наблюдения событие (смерть) не "
        "наступило. Это означает, что истинное время выживаемости неизвестно и превышает "
        "наблюдаемое время follow-up. Игнорирование цензурирования (например, преобразование "
        "задачи в бинарную классификацию) приводит к смещённым оценкам.",

        "Функция выживаемости S(t) определяет вероятность того, что событие не произойдёт "
        "до момента времени t:",

        "S(t) = P(T > t),",

        "где T — случайная величина, обозначающая время до события.",

        "Функция риска (hazard function) h(t) описывает мгновенную скорость наступления "
        "события в момент t при условии, что субъект дожил до этого момента:",

        "h(t) = lim[Δt→0] P(t ≤ T < t+Δt | T ≥ t) / Δt.",

        "Непараметрический метод Каплана–Мейера позволяет оценить функцию выживаемости "
        "без предположений о форме распределения. Для сравнения кривых выживаемости между "
        "группами используется log-rank тест.",
    ]
    for text in texts_11:
        add_normal_text(doc, text)

    doc.add_heading("1.2. RNA-seq как источник признаков для прогностических моделей", level=2)

    texts_12 = [
        "RNA-seq (RNA sequencing) — технология измерения транскриптома, позволяющая "
        "количественно оценить уровень экспрессии всех генов в образце. В контексте "
        "TCGA используется workflow STAR-Counts, предоставляющий нормализованные значения "
        "TPM (Transcripts Per Million) для каждого гена.",

        "Основная проблема использования gene-level RNA-seq данных для survival-моделирования — "
        "это ситуация p >> n: количество генов (порядка 20 000) многократно превышает число "
        "событий (в нашем случае — 100 смертей на 940 пациентов). Это требует обязательного "
        "применения методов регуляризации и/или снижения размерности.",

        "Типичные шаги подготовки RNA-seq данных для моделирования:\n"
        "— фильтрация низкоэкспрессируемых генов (low-expression filtering);\n"
        "— log-трансформация (log2(TPM + 1));\n"
        "— стандартизация (z-score) в рамках train set;\n"
        "— отбор признаков на основе дисперсии или регуляризации.",

        "Фильтрация низкоэкспрессируемых генов выполняется без использования целевой "
        "переменной (target-independent), что предотвращает утечку данных. В данной работе "
        "использовался порог: ген сохраняется, если TPM ≥ 1 хотя бы в 20% образцов "
        "тренировочной выборки.",
    ]
    for text in texts_12:
        add_normal_text(doc, text)

    doc.add_heading("1.3. Подходы к survival-моделированию", level=2)

    texts_13 = [
        "Модель пропорциональных рисков Кокса (Cox Proportional Hazards) — классическая "
        "полупараметрическая модель survival-анализа. Функция риска определяется как:",

        "h(t|X) = h₀(t) · exp(β₁X₁ + β₂X₂ + ... + βₚXₚ),",

        "где h₀(t) — базовая функция риска (baseline hazard), X — вектор ковариат, "
        "β — вектор коэффициентов. Ключевое предположение модели — пропорциональность "
        "рисков: отношение рисков для двух субъектов не зависит от времени.",

        "Hazard ratio (HR) для признака X_j равен exp(β_j) и интерпретируется как "
        "мультипликативное изменение риска при увеличении X_j на единицу.",

        "Elastic Net Cox — регуляризованная версия модели Кокса, минимизирующая "
        "штрафованную частичную правдоподобность:",

        "L(β) = -ℓ(β) + α[λ||β||₁ + (1-λ)/2 · ||β||₂²],",

        "где ℓ(β) — log partial likelihood, α — общий параметр регуляризации, "
        "λ ∈ [0,1] — баланс между L1 (sparsity) и L2 (shrinkage) штрафами. "
        "При λ=1 получается Lasso Cox, при λ=0 — Ridge Cox.",

        "Random Survival Forest (RSF) — ансамблевый непараметрический метод, адаптирующий "
        "Random Forest к данным выживаемости. Каждое дерево строится на bootstrap-выборке, "
        "расщепления выбираются по максимизации log-rank statistic. Предсказание — "
        "усреднённая кумулятивная функция риска по всем деревьям.",

        "Преимущества RSF: отсутствие предположения о пропорциональности рисков, "
        "автоматический учёт нелинейностей и взаимодействий. Недостаток: сложность "
        "интерпретации по сравнению с Cox-моделью.",
    ]
    for text in texts_13:
        add_normal_text(doc, text)

    doc.add_heading("1.4. Gene-level и pathway-level представления транскриптомных данных", level=2)

    texts_14 = [
        "Gene-level представление использует экспрессию каждого гена как отдельный признак. "
        "Это сохраняет полную информацию, но создаёт проблему высокой размерности и "
        "мультиколлинеарности.",

        "Pathway-level представление агрегирует экспрессию генов в биологически осмысленные "
        "группы (pathways, gene sets). Это снижает размерность, уменьшает шум и повышает "
        "интерпретируемость. Основные методы pathway scoring:\n"
        "— mean z-score: среднее z-нормализованных значений генов из данного pathway;\n"
        "— ssGSEA: ранговый метод обогащения;\n"
        "— GSVA: оценка вариации генного набора.",

        "В данной работе используется метод mean z-score как наиболее прозрачный и "
        "воспроизводимый. Набор pathways включает 22 Hallmark pathways из MSigDB и "
        "5 пользовательских сигнатур (пролиферация, иммунная цитотоксичность, иммунное "
        "истощение, стромальная активность, гормональный рецептор).",

        "Гипотеза: pathway-level представление должно обеспечить лучший баланс качества "
        "и устойчивости моделирования за счёт снижения размерности при сохранении "
        "биологически значимой информации.",
    ]
    for text in texts_14:
        add_normal_text(doc, text)

    doc.add_page_break()


def write_chapter2(doc):
    """Write Chapter 2: Data, tools, implementation."""
    doc.add_heading("ГЛАВА 2. ДАННЫЕ, ИНСТРУМЕНТЫ И РЕАЛИЗАЦИЯ ПРОЕКТА", level=1)

    doc.add_heading("2.1. Описание когорты TCGA-BRCA", level=2)

    texts_21 = [
        "The Cancer Genome Atlas (TCGA) — крупномасштабный международный проект по "
        "геномному профилированию различных типов рака. Проект TCGA-BRCA содержит "
        "мультиомиксные данные для более чем 1000 пациентов с раком молочной железы.",

        f"После качественного контроля и фильтрации финальная когорта включает "
        f"{n_patients} пациентов. Основные характеристики когорты:\n"
        f"— число пациентов: {n_patients};\n"
        f"— число событий (смертей): {n_events} ({event_rate:.1%});\n"
        f"— число цензурированных: {n_censored};\n"
        f"— медианный возраст: {median_age:.1f} лет;\n"
        f"— медианное время наблюдения: {median_os:.0f} дней.",

        "Данные получены из Genomic Data Commons (GDC) через официальный REST API. "
        "Использовались два типа данных: клинические (demographics, diagnoses) и "
        "транскриптомные (RNA-seq, workflow STAR-Counts).",
    ]
    for text in texts_21:
        add_normal_text(doc, text)

    doc.add_heading("2.2. Получение и подготовка данных", level=2)

    texts_22 = [
        "Для каждого пациента получена следующая клиническая информация:\n"
        "— vital_status (статус пациента: Alive/Dead);\n"
        "— days_to_death (время до смерти, для умерших);\n"
        "— days_to_last_follow_up (время наблюдения, для цензурированных);\n"
        "— age_at_diagnosis (возраст при постановке диагноза, в днях);\n"
        "— ajcc_pathologic_stage (стадия по AJCC).",

        "Целевая переменная OS формируется как структурированная пара:\n"
        "— event_os: индикатор события (1 = смерть, 0 = цензурирование);\n"
        "— os_time: время до события или цензурирования (в днях).",

        "Клинические признаки, используемые в моделировании:\n"
        "— age_at_diagnosis_years: возраст при диагнозе (в годах);\n"
        "— stage_numeric: стадия AJCC (1–4, числовая кодировка).",

        "RNA-seq данные получены в формате STAR-Counts (augmented_star_gene_counts.tsv). "
        "Использовано значение unstranded TPM. Для каждого пациента выбран один образец "
        "типа Primary Tumor. При наличии нескольких образцов выбирается первый в "
        "алфавитном порядке (детерминированное правило).",

        "Исходная матрица экспрессии содержит 60 660 генов. После log-трансформации "
        "(log2(TPM + 1)) и low-expression filtering (TPM ≥ 1 в ≥ 20% образцов "
        "тренировочной выборки) сохраняется 20 429 генов.",
    ]
    for text in texts_22:
        add_normal_text(doc, text)

    doc.add_heading("2.3. Формирование признаков для моделирования", level=2)

    texts_23 = [
        "В работе используются три блока признаков:\n"
        "1) Clinical-only: age_at_diagnosis_years, stage_numeric (2 признака);\n"
        "2) Clinical + Pathway: клинические + 27 pathway/signature scores (29 признаков);\n"
        "3) Clinical + Gene-level: клинические + 20 429 генов (для RSF — top 500 по "
        "дисперсии).",

        "Pathway-level признаки сформированы методом mean z-score с использованием "
        "следующих наборов генов:\n"
        "— 22 Hallmark pathways из MSigDB (v2023.2);\n"
        "— PROLIFERATION_SCORE: маркеры клеточной пролиферации;\n"
        "— IMMUNE_CYTOTOXIC: маркеры цитотоксического иммунного ответа;\n"
        "— IMMUNE_EXHAUSTION: маркеры иммунного истощения;\n"
        "— STROMA_SCORE: маркеры стромальной активности;\n"
        "— HORMONE_RECEPTOR: маркеры гормональных рецепторов.",

        "Для каждого pathway score вычисляется среднее z-нормализованное значение "
        "экспрессии генов, принадлежащих данному pathway, в пределах каждого образца. "
        "Z-нормализация выполняется по строкам (генам) матрицы экспрессии.",
    ]
    for text in texts_23:
        add_normal_text(doc, text)

    doc.add_heading("2.4. Схема вычислительного пайплайна", level=2)

    texts_24 = [
        "Реализованный пайплайн включает следующие этапы:\n"
        "1) Загрузка данных из GDC API (RNA-seq metadata, clinical data, expression files);\n"
        "2) Обработка клинических данных: формирование OS target, QC;\n"
        "3) Сборка матрицы экспрессии (TPM) из STAR-Counts файлов;\n"
        "4) Merge клинических и экспрессионных данных;\n"
        "5) EDA и контроль качества;\n"
        "6) Формирование pathway features;\n"
        "7) Train/test split (80/20, стратифицированный по event);\n"
        "8) Обучение 5 моделей с CV-тюнингом гиперпараметров;\n"
        "9) Оценка моделей на test set;\n"
        "10) Сравнение и интерпретация.",

        "Принципы предотвращения утечки данных (data leakage):\n"
        "— train/test split выполняется до любого preprocessing;\n"
        "— пороги gene filtering вычисляются только на train set;\n"
        "— стандартизация обучается на train, применяется к test;\n"
        "— подбор гиперпараметров — только внутри train (CV).",

        "Технологический стек: Python 3.11, pandas, numpy, scikit-learn, scikit-survival, "
        "lifelines, matplotlib, seaborn, Streamlit.",
    ]
    for text in texts_24:
        add_normal_text(doc, text)

    doc.add_page_break()


def write_chapter3(doc):
    """Write Chapter 3: Experiments and results."""
    doc.add_heading("ГЛАВА 3. ЭКСПЕРИМЕНТАЛЬНАЯ ЧАСТЬ И АНАЛИЗ РЕЗУЛЬТАТОВ", level=1)

    doc.add_heading("3.1. Exploratory data analysis и контроль качества данных", level=2)

    texts_31 = [
        f"Финальная когорта содержит {n_patients} пациентов с полными данными по "
        f"клиническим признакам и RNA-seq. Event rate составляет {event_rate:.1%} "
        f"({n_events} событий из {n_patients} пациентов), что является типичным "
        f"для TCGA-BRCA и отражает в целом благоприятный прогноз рака молочной железы.",

        "Распределение стадий: Stage I — наиболее частая, Stage IV — наименее частая. "
        "Event rate закономерно возрастает с увеличением стадии. Медианный возраст при "
        f"диагнозе составляет {median_age:.1f} лет с нормальным распределением.",

        "Контроль качества:\n"
        "— дубликаты: отсутствуют (каждый submitter_id уникален);\n"
        "— пропуски: отсутствуют в финальной когорте после фильтрации;\n"
        "— выбросы: обнаружены единичные пациенты с экстремально коротким временем "
        "наблюдения (< 30 дней), сохранены в когорте;\n"
        "— batch-эффект: PCA-анализ экспрессии не выявил выраженной кластерной структуры, "
        "не объяснимой клиническими факторами.",
    ]
    for text in texts_31:
        add_normal_text(doc, text)

    # Add EDA figure
    add_figure(doc, os.path.join(FIGURES, "eda_distributions.png"),
               "Распределения клинических признаков в когорте TCGA-BRCA", 1)

    add_figure(doc, os.path.join(FIGURES, "eda_km_curves.png"),
               "Кривые Каплана–Мейера по патологической стадии", 2)

    add_figure(doc, os.path.join(FIGURES, "eda_pca_expression.png"),
               "PCA-визуализация матрицы экспрессии генов", 3)

    doc.add_heading("3.2. Построение survival-моделей", level=2)

    texts_32 = [
        "Данные разделены на train (80%) и test (20%) с стратификацией по event_os. "
        f"Train: 752 пациента (80 событий), Test: 188 пациентов (20 событий).",

        "Модель 1: Clinical-only Cox PH. Обучена на двух признаках "
        "(age_at_diagnosis_years, stage_numeric) с помощью lifelines.CoxPHFitter "
        "(penalizer=0.01). Результат: CV c-index = 0.770, Test c-index = 0.735.",

        "Модель 2: Clinical + Pathway Elastic Net Cox. 29 признаков "
        "(2 клинических + 27 pathway scores). Обучена с помощью scikit-survival "
        "CoxnetSurvivalAnalysis (l1_ratio=0.5). Параметр α подобран по 5-fold CV. "
        "Результат: CV c-index = 0.774, Test c-index = 0.757.",

        "Модель 3: Clinical + Gene Elastic Net Cox. 20 431 признак "
        "(2 клинических + 20 429 генов). Elastic Net Cox с автоматическим подбором α "
        "по alpha path. Из-за сильной регуляризации большинство коэффициентов обнуляются. "
        "Результат: CV c-index = 0.635, Test c-index = 0.704.",

        "Модель 4: Clinical + Pathway RSF. 29 признаков. Random Survival Forest "
        "с подбором n_estimators и min_samples_leaf по CV. "
        "Результат: CV c-index = 0.750, Test c-index = 0.838.",

        "Модель 5: Clinical + Gene RSF. 502 признака (2 клинических + top 500 генов "
        "по дисперсии). RSF с аналогичной процедурой подбора гиперпараметров. "
        "Результат: CV c-index = 0.637, Test c-index = 0.663.",
    ]
    for text in texts_32:
        add_normal_text(doc, text)

    doc.add_heading("3.3. Сравнение моделей", level=2)

    texts_33 = [
        "Для объективного сравнения моделей использованы следующие метрики:\n"
        "— C-index (concordance index): оценка дискриминации модели;\n"
        "— Time-dependent AUC: площадь под ROC-кривой с учётом цензурирования;\n"
        "— Integrated Brier Score (IBS): оценка калибровки модели;\n"
        "— Log-rank test p-value: значимость разделения на группы риска.",
    ]
    for text in texts_33:
        add_normal_text(doc, text)

    # Add comparison table
    comp_display = comparison[["CV C-index", "Test C-index", "Mean td-AUC", "IBS"]].copy()
    comp_display = comp_display.sort_values("Test C-index", ascending=False)
    add_table_with_caption(doc, comp_display.round(4),
                           "Сравнение survival-моделей по основным метрикам", 1)

    texts_33b = [
        "Основные результаты сравнения:\n"
        "1) Pathway-level представление превосходит gene-level для обоих типов моделей "
        "(Cox и RSF);\n"
        "2) Наилучшую дискриминацию демонстрирует Clinical+Pathway RSF "
        "(test c-index = 0.838, td-AUC = 0.835);\n"
        "3) Наилучшую калибровку — Clinical+Pathway Cox (IBS = 0.215);\n"
        "4) Gene-level модели существенно уступают pathway-level из-за проблемы p >> n;\n"
        "5) Все модели значимо разделяют группы риска (log-rank p < 0.001), за исключением "
        "Clinical+Gene RSF (p = 0.37).",

        "Различие между CV c-index (0.750) и test c-index (0.838) для Clinical+Pathway RSF "
        "может указывать на благоприятную композицию тестовой выборки. Данный результат "
        "требует внешней валидации.",
    ]
    for text in texts_33b:
        add_normal_text(doc, text)

    add_figure(doc, os.path.join(FIGURES, "model_comparison_metrics.png"),
               "Сравнение метрик моделей (c-index, td-AUC, IBS)", 4)

    add_figure(doc, os.path.join(FIGURES, "model_comparison_km.png"),
               "Кривые Каплана–Мейера по предсказанным группам риска", 5)

    doc.add_heading("3.4. Интерпретация результатов", level=2)

    texts_34 = [
        "Интерпретация Cox-модели (Clinical + Pathway):",
    ]
    for text in texts_34:
        add_normal_text(doc, text)

    # Pathway coefficients table
    path_display = pathway_coef.copy()
    path_display.columns = ["Коэффициент", "Hazard Ratio"]
    add_table_with_caption(doc, path_display.round(4),
                           "Коэффициенты Elastic Net Cox модели (pathway-level)", 2)

    texts_34b = [
        "Факторы, ассоциированные с повышенным риском (HR > 1):\n"
        "— возраст при диагнозе (HR = 1.84): старший возраст ассоциирован с худшим прогнозом;\n"
        "— стадия (HR = 1.57): более высокая стадия ассоциирована с повышенным риском;\n"
        "— стромальный score (HR = 1.26): высокая стромальная активность ассоциирована "
        "с худшим прогнозом;\n"
        "— пролиферативные pathways (G2M checkpoint, mTORC1, E2F targets): активность "
        "путей пролиферации ассоциирована с повышенным риском.",

        "Факторы, ассоциированные с пониженным риском (HR < 1):\n"
        "— эстрогеновый ответ (HR = 0.85): высокая активность estrogen response "
        "ассоциирована с лучшим прогнозом (характерно для ER+ подтипов);\n"
        "— иммунная цитотоксичность (HR = 0.83): активный иммунный ответ ассоциирован "
        "с лучшим прогнозом.",

        "Важно: все интерпретации носят ассоциативный характер в рамках данной когорты "
        "и модели. Причинные выводы на основании observational данных не являются "
        "обоснованными.",
    ]
    for text in texts_34b:
        add_normal_text(doc, text)

    add_figure(doc, os.path.join(FIGURES, "pathway_cox_coefficients.png"),
               "Коэффициенты Elastic Net Cox для pathway-level модели", 6)

    add_figure(doc, os.path.join(FIGURES, "pathway_correlation_heatmap.png"),
               "Корреляционная матрица pathway features", 7)

    doc.add_heading("3.5. Ограничения исследования", level=2)

    texts_35 = [
        f"1. Низкий event rate ({event_rate:.1%}). При {n_events} событиях на {n_patients} "
        "пациентов статистическая мощность ограничена, особенно для gene-level моделей.",

        "2. Единственная когорта. Результаты получены на TCGA-BRCA и могут не "
        "генерализоваться на другие популяции пациентов с раком молочной железы.",

        "3. Ограничения gene-level моделей. Проблема p >> n (20 429 генов, 80 событий "
        "в train) приводит к агрессивной регуляризации, обнуляющей большинство "
        "коэффициентов. Отобранные гены не должны интерпретироваться как "
        "дефинитивные биомаркеры.",

        "4. Метод pathway scoring. Использован mean z-score как наиболее простой метод. "
        "Альтернативные подходы (ssGSEA, GSVA) могут дать отличающиеся результаты.",

        "5. Отсутствие стратификации по молекулярным подтипам. Рак молочной железы "
        "гетерогенен (Luminal A/B, HER2+, Basal), и разные подтипы могут иметь "
        "различную динамику выживаемости.",

        "6. Расхождение CV и test c-index для RSF (0.750 vs 0.838). Тестовая выборка "
        "может иметь благоприятную композицию; внешняя валидация необходима.",

        "7. Observational дизайн. Данные носят наблюдательный характер, причинные "
        "биологические выводы из статистических ассоциаций не следуют.",
    ]
    for text in texts_35:
        add_normal_text(doc, text)

    doc.add_page_break()


def write_conclusion(doc):
    """Write conclusion."""
    doc.add_heading("ЗАКЛЮЧЕНИЕ", level=1)

    texts = [
        "В данной работе реализован полный end-to-end пайплайн прогнозирования общей "
        "выживаемости при раке молочной железы на основе данных когорты TCGA-BRCA. "
        "Проведено сравнение gene-level и pathway-level представлений транскриптомных "
        "данных в контексте survival-моделирования.",

        "Основные результаты:\n"
        "1. Pathway-level представление превосходит gene-level для обоих типов моделей. "
        "Clinical+Pathway RSF достигает test c-index = 0.838, тогда как Clinical+Gene RSF — "
        "лишь 0.663.\n"
        "2. RNA-seq данные добавляют прогностическую ценность при использовании pathway-level "
        "представления. Клинический baseline (c-index = 0.735) улучшается на 10+ процентных "
        "пунктов при добавлении pathway features.\n"
        "3. Gene-level подход ограничен проблемой p >> n. При 20 429 генах и 80 событиях "
        "в train set, агрессивная регуляризация обнуляет большинство коэффициентов, "
        "что снижает качество модели.\n"
        "4. Наилучший баланс дискриминации и интерпретируемости обеспечивает "
        "Clinical+Pathway Cox (c-index = 0.757, IBS = 0.215, 9 ненулевых признаков).",

        "Выводы согласуются с общим принципом: снижение размерности через биологически "
        "осмысленную агрегацию (pathways) может быть более эффективным, чем использование "
        "полного набора генов, особенно при ограниченном числе событий.",

        "Направления дальнейшего развития:\n"
        "— внешняя валидация на независимых когортах;\n"
        "— стратификация по молекулярным подтипам;\n"
        "— применение альтернативных методов pathway scoring (ssGSEA, GSVA);\n"
        "— включение дополнительных клинических признаков;\n"
        "— deep learning подходы к survival analysis.",
    ]
    for text in texts:
        add_normal_text(doc, text)

    doc.add_page_break()


def write_references(doc):
    """Write references section."""
    doc.add_heading("СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ", level=1)

    refs = [
        "1. Cox, D.R. Regression Models and Life-Tables / D.R. Cox // "
        "Journal of the Royal Statistical Society. Series B. — 1972. — Vol. 34, No. 2. — P. 187–220.",

        "2. Ishwaran, H. Random Survival Forests / H. Ishwaran, U.B. Kogalur, "
        "E.H. Blackstone, M.S. Lauer // The Annals of Applied Statistics. — 2008. — "
        "Vol. 2, No. 3. — P. 841–860.",

        "3. Tibshirani, R. The Lasso Method for Variable Selection in the Cox Model / "
        "R. Tibshirani // Statistics in Medicine. — 1997. — Vol. 16. — P. 385–395.",

        "4. Simon, N. Regularization Paths for Cox's Proportional Hazards Model via "
        "Coordinate Descent / N. Simon, J. Friedman, T. Hastie, R. Tibshirani // "
        "Journal of Statistical Software. — 2011. — Vol. 39, No. 5. — P. 1–13.",

        "5. The Cancer Genome Atlas Network. Comprehensive molecular portraits of human "
        "breast tumours / The Cancer Genome Atlas Network // Nature. — 2012. — "
        "Vol. 490. — P. 61–70.",

        "6. Subramanian, A. Gene set enrichment analysis: A knowledge-based approach "
        "for interpreting genome-wide expression profiles / A. Subramanian [et al.] // "
        "Proceedings of the National Academy of Sciences. — 2005. — Vol. 102, No. 43. — "
        "P. 15545–15550.",

        "7. Liberzon, A. The Molecular Signatures Database Hallmark Gene Set Collection / "
        "A. Liberzon [et al.] // Cell Systems. — 2015. — Vol. 1, No. 6. — P. 417–425.",

        "8. Harrell, F.E. Evaluating the Yield of Medical Tests / F.E. Harrell, "
        "R.M. Califf, D.B. Pryor // JAMA. — 1982. — Vol. 247, No. 18. — P. 2543–2546.",

        "9. Kaplan, E.L. Nonparametric Estimation from Incomplete Observations / "
        "E.L. Kaplan, P. Meier // Journal of the American Statistical Association. — "
        "1958. — Vol. 53, No. 282. — P. 457–481.",

        "10. Graf, E. Assessment and comparison of prognostic classification schemes "
        "for survival data / E. Graf [et al.] // Statistics in Medicine. — 1999. — "
        "Vol. 18, No. 17–18. — P. 2529–2545.",

        "11. Pölsterl, S. scikit-survival: A Library for Time-to-Event Analysis Built "
        "on Top of scikit-learn / S. Pölsterl // Journal of Machine Learning Research. — "
        "2020. — Vol. 21, No. 212. — P. 1–6.",

        "12. Davidson-Pilon, C. lifelines: survival analysis in Python / C. Davidson-Pilon // "
        "Journal of Open Source Software. — 2019. — Vol. 4, No. 40. — P. 1317.",

        "13. Pedregosa, F. Scikit-learn: Machine Learning in Python / F. Pedregosa "
        "[et al.] // Journal of Machine Learning Research. — 2011. — Vol. 12. — "
        "P. 2825–2830.",

        "14. Genomic Data Commons [Электронный ресурс]. — Режим доступа: "
        "https://gdc.cancer.gov/. — Дата доступа: 15.05.2025.",

        "15. MSigDB: Molecular Signatures Database [Электронный ресурс]. — Режим доступа: "
        "https://www.gsea-msigdb.org/. — Дата доступа: 15.05.2025.",

        "16. Uno, H. On the C-statistics for evaluating overall adequacy of risk "
        "prediction procedures with censored survival data / H. Uno [et al.] // "
        "Statistics in Medicine. — 2011. — Vol. 30, No. 10. — P. 1105–1117.",

        "17. Zou, H. Regularization and Variable Selection via the Elastic Net / "
        "H. Zou, T. Hastie // Journal of the Royal Statistical Society: Series B. — "
        "2005. — Vol. 67, No. 2. — P. 301–320.",

        "18. Brier, G.W. Verification of forecasts expressed in terms of probability / "
        "G.W. Brier // Monthly Weather Review. — 1950. — Vol. 78, No. 1. — P. 1–3.",
    ]

    for ref in refs:
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.left_indent = Cm(1.25)
        p.paragraph_format.hanging_indent = Cm(1.25)
        run = p.add_run(ref)
        run.font.size = Pt(14)
        run.font.name = "Times New Roman"

    doc.add_page_break()


def write_appendix(doc):
    """Write appendix with code fragments."""
    doc.add_heading("ПРИЛОЖЕНИЯ", level=1)

    doc.add_heading("Приложение А. Фрагмент кода формирования OS target", level=2)

    code_text = '''def build_os_target(df):
    """Add event_os, os_time, age_at_diagnosis_years, stage_numeric."""
    df = df.copy()
    status_map = {"Dead": 1, "Alive": 0}
    df["event_os"] = df["vital_status"].map(status_map)
    df["os_time"] = np.where(
        df["event_os"] == 1,
        df["days_to_death"],
        df["days_to_last_follow_up"],
    )
    df["age_at_diagnosis_years"] = df["age_at_diagnosis"] / 365.25
    stage_lower = df["ajcc_pathologic_stage"].str.lower()
    df["stage_numeric"] = stage_lower.map(STAGE_MAP)
    return df'''

    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run(code_text)
    run.font.size = Pt(10)
    run.font.name = "Courier New"

    doc.add_heading("Приложение Б. Фрагмент кода pathway scoring", level=2)

    code_text2 = '''def compute_mean_z_score(expr, gene_set):
    """Mean z-score of a gene set across samples."""
    genes_present = list(gene_set & set(expr.index))
    if not genes_present:
        return pd.Series(0, index=expr.columns)
    sub = expr.loc[genes_present]
    z = sub.subtract(sub.mean(axis=1), axis=0).div(
        sub.std(axis=1) + 1e-8, axis=0)
    return z.mean(axis=0)'''

    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run(code_text2)
    run.font.size = Pt(10)
    run.font.name = "Courier New"

    doc.add_heading("Приложение В. Структура репозитория проекта", level=2)

    structure = '''tcga-brca-survival/
├── data/
│   ├── raw/                  # Скачанные файлы GDC
│   ├── interim/              # Промежуточные данные
│   ├── processed/            # Финальные данные для моделирования
│   └── external/             # Hallmark gene sets (MSigDB)
├── notebooks/
│   └── 01_data_download.py   # Загрузка данных
├── scripts/
│   ├── build_expression_matrix.py  # Сборка матрицы экспрессии
│   └── run_modeling_pipeline.py    # Моделирование
├── src/
│   ├── gdc_api.py            # GDC API
│   ├── clinical.py           # Clinical processing
│   ├── expression.py         # Expression processing
│   ├── pathways.py           # Pathway scoring
│   └── survival_models.py    # Model utilities
├── results/
│   ├── figures/              # Графики
│   ├── tables/               # Таблицы результатов
│   └── models/               # Модели (.joblib)
├── requirements.txt
└── README.md'''

    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run(structure)
    run.font.size = Pt(10)
    run.font.name = "Courier New"


def main():
    doc = setup_document()
    write_title_page(doc)
    write_contents(doc)
    write_abbreviations(doc)
    write_introduction(doc)
    write_chapter1(doc)
    write_chapter2(doc)
    write_chapter3(doc)
    write_conclusion(doc)
    write_references(doc)
    write_appendix(doc)

    out_path = os.path.join(BASE, "docs", "coursework.docx")
    doc.save(out_path)
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
