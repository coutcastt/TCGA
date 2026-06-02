#!/usr/bin/env python
"""Generate presentation (7-10 slides) for the coursework."""
import os
from pptx import Presentation
from pptx.util import Inches, Pt, Cm
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.dml.color import RGBColor
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLES = os.path.join(BASE, "results", "tables")
FIGURES = os.path.join(BASE, "results", "figures")
DATA = os.path.join(BASE, "data", "processed")

comparison = pd.read_csv(os.path.join(TABLES, "final_model_comparison.csv"), index_col=0)
pathway_coef = pd.read_csv(os.path.join(TABLES, "pathway_cox_coefficients.csv"), index_col=0)
clinical = pd.read_csv(os.path.join(DATA, "cohort_clinical_modeling.csv"))

n_patients = len(clinical)
n_events = int(clinical["event_os"].sum())
event_rate = n_events / n_patients


def create_presentation():
    prs = Presentation()
    prs.slide_width = Cm(25.4)
    prs.slide_height = Cm(19.05)

    # Slide 1: Title
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    add_title_text(slide, "Прогнозирование overall survival\nв TCGA-BRCA",
                   top=Cm(3), font_size=28, bold=True)
    add_body_text(slide,
        "Сравнение gene-level и pathway-level\nпредставлений транскриптомных данных",
        top=Cm(8), font_size=20, color=RGBColor(80, 80, 80))
    add_body_text(slide,
        "Выполнила: Гапоник В.Н., 3 курс, 4 группа\n"
        "Научный руководитель: ст. преп. Ковалев О.Ф.",
        top=Cm(13), font_size=16, color=RGBColor(100, 100, 100))
    add_body_text(slide, "Минск, 2025", top=Cm(16.5), font_size=14,
                  color=RGBColor(120, 120, 120))

    # Slide 2: Motivation & Goal
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_title(slide, "Цель и задачи исследования")
    add_body_text(slide,
        "Цель: сравнить gene-level и pathway-level представления\n"
        "транскриптомных данных для прогнозирования OS\n\n"
        "Задачи:\n"
        "• Построить end-to-end пайплайн survival-моделирования\n"
        "• Реализовать 5 моделей (Cox, Elastic Net Cox, RSF)\n"
        "• Сравнить clinical, pathway и gene-level подходы\n"
        "• Оценить дискриминацию, калибровку, интерпретируемость\n\n"
        "Когорта: TCGA-BRCA (940 пациентов, 100 событий)",
        top=Cm(3.5), font_size=18)

    # Slide 3: Data & Cohort
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_title(slide, "Данные и когорта")
    add_body_text(slide,
        f"Источник: TCGA-BRCA (GDC API)\n\n"
        f"• Пациентов: {n_patients}\n"
        f"• Событий (смертей): {n_events} ({event_rate:.1%})\n"
        f"• RNA-seq: STAR-Counts, TPM\n"
        f"• Генов после фильтрации: 20 429\n"
        f"• Pathway features: 27 (22 Hallmark + 5 сигнатур)\n\n"
        f"Train/Test: 752 / 188 (80/20, stratified)",
        top=Cm(3.5), font_size=18)

    # Slide 4: Pipeline
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_title(slide, "Вычислительный пайплайн")
    add_body_text(slide,
        "1. Загрузка данных из GDC (API)\n"
        "2. Clinical table + OS target\n"
        "3. Expression matrix (TPM)\n"
        "4. Merge → финальная когорта\n"
        "5. EDA + QC\n"
        "6. Pathway scoring (mean z-score)\n"
        "7. Train/test split (stratified)\n"
        "8–9. Обучение 5 моделей (CV tuning)\n"
        "10. Сравнение и интерпретация\n\n"
        "Принцип: no data leakage\n"
        "(filtering, scaling — только на train)",
        top=Cm(3.5), font_size=16)

    # Slide 5: Models
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_title(slide, "Модели")
    add_body_text(slide,
        "1. Clinical-only Cox PH (baseline)\n"
        "   • 2 признака: age, stage\n\n"
        "2. Clinical + Pathway Elastic Net Cox\n"
        "   • 29 признаков, l1_ratio=0.5\n\n"
        "3. Clinical + Gene Elastic Net Cox\n"
        "   • 20 431 признак, alpha path\n\n"
        "4. Clinical + Pathway RSF\n"
        "   • 29 признаков, tuned\n\n"
        "5. Clinical + Gene RSF\n"
        "   • 502 признака (top 500 по дисперсии)",
        top=Cm(3.5), font_size=16)

    # Slide 6: Results - Metrics comparison
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_title(slide, "Результаты: сравнение моделей")
    # Add the metrics figure
    fig_path = os.path.join(FIGURES, "model_comparison_metrics.png")
    if os.path.exists(fig_path):
        slide.shapes.add_picture(fig_path, Cm(1.5), Cm(3.5),
                                 width=Cm(22))

    # Slide 7: KM curves
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_title(slide, "Кривые Каплана–Мейера по группам риска")
    fig_path = os.path.join(FIGURES, "model_comparison_km.png")
    if os.path.exists(fig_path):
        slide.shapes.add_picture(fig_path, Cm(1.5), Cm(3.5),
                                 width=Cm(22))

    # Slide 8: Interpretation
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_title(slide, "Интерпретация (Pathway Cox)")
    add_body_text(slide,
        "Факторы риска (HR > 1):\n"
        "• Возраст (HR=1.84)\n"
        "• Стадия (HR=1.57)\n"
        "• Стромальная активность (HR=1.26)\n"
        "• Пролиферация: G2M, mTORC1, E2F (HR≈1.13)\n\n"
        "Протективные факторы (HR < 1):\n"
        "• Эстрогеновый ответ (HR=0.85)\n"
        "• Иммунная цитотоксичность (HR=0.83)\n\n"
        "* Ассоциации, не причинные выводы",
        top=Cm(3.5), font_size=16)

    # Slide 9: Key Findings
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_title(slide, "Основные выводы")
    add_body_text(slide,
        "1. Pathway-level > Gene-level\n"
        "   (c-index 0.838 vs 0.663 для RSF)\n\n"
        "2. RNA-seq через pathways улучшает clinical baseline\n"
        "   (+10 п.п. c-index)\n\n"
        "3. Gene-level ограничен p >> n\n"
        "   (20 429 генов, 80 событий в train)\n\n"
        "4. Лучший баланс качества и интерпретируемости:\n"
        "   Clinical + Pathway Cox (c-index=0.757, IBS=0.215)\n\n"
        "5. Лучшая дискриминация:\n"
        "   Clinical + Pathway RSF (c-index=0.838)",
        top=Cm(3.5), font_size=16)

    # Slide 10: Limitations & Future
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_slide_title(slide, "Ограничения и перспективы")
    add_body_text(slide,
        "Ограничения:\n"
        f"• Низкий event rate ({event_rate:.1%})\n"
        "• Единственная когорта (нет внешней валидации)\n"
        "• Расхождение CV/test для RSF (0.750 vs 0.838)\n"
        "• Нет стратификации по подтипам\n\n"
        "Перспективы:\n"
        "• Внешняя валидация (METABRIC, другие когорты)\n"
        "• Стратификация по Luminal A/B, HER2+, Basal\n"
        "• Альтернативные методы (ssGSEA, GSVA)\n"
        "• Deep learning подходы",
        top=Cm(3.5), font_size=16)

    out_path = os.path.join(BASE, "docs", "presentation.pptx")
    prs.save(out_path)
    print(f"Saved: {out_path}")


def add_title_text(slide, text, top=Cm(5), font_size=28, bold=True):
    txBox = slide.shapes.add_textbox(Cm(2), top, Cm(21), Cm(4))
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = text
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.name = "Arial"


def add_slide_title(slide, text):
    txBox = slide.shapes.add_textbox(Cm(1), Cm(0.5), Cm(23), Cm(2.5))
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    run = p.add_run()
    run.text = text
    run.font.size = Pt(24)
    run.font.bold = True
    run.font.name = "Arial"
    run.font.color.rgb = RGBColor(30, 60, 120)


def add_body_text(slide, text, top=Cm(4), font_size=18, color=None):
    txBox = slide.shapes.add_textbox(Cm(2), top, Cm(21), Cm(14))
    tf = txBox.text_frame
    tf.word_wrap = True
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        run = p.add_run()
        run.text = line
        run.font.size = Pt(font_size)
        run.font.name = "Arial"
        if color:
            run.font.color.rgb = color


if __name__ == "__main__":
    create_presentation()
