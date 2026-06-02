#!/usr/bin/env python
"""Generate task assignment (задание для курсовой работы) as Word document."""
import os
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.dml.color import RGBColor

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def setup_document():
    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)
        section.left_margin = Cm(3)
        section.right_margin = Cm(1.5)
    style = doc.styles["Normal"]
    font = style.font
    font.name = "Times New Roman"
    font.size = Pt(14)
    style.paragraph_format.line_spacing = 1.5
    style.paragraph_format.space_after = Pt(0)
    return doc


def add_centered(doc, text, size=14, bold=False, space_after=6):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(space_after)
    run = p.add_run(text)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = "Times New Roman"
    return p


def add_text(doc, text, bold=False, indent=True):
    p = doc.add_paragraph()
    if not indent:
        p.paragraph_format.first_line_indent = Cm(0)
    else:
        p.paragraph_format.first_line_indent = Cm(1.25)
    run = p.add_run(text)
    run.font.name = "Times New Roman"
    run.font.size = Pt(14)
    run.font.bold = bold
    return p


def add_field(doc, label, value=""):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(6)
    run_label = p.add_run(f"{label}: ")
    run_label.font.bold = True
    run_label.font.size = Pt(14)
    run_label.font.name = "Times New Roman"
    run_value = p.add_run(value)
    run_value.font.size = Pt(14)
    run_value.font.name = "Times New Roman"
    if not value:
        run_value = p.add_run("_" * 40)
        run_value.font.size = Pt(14)


def main():
    doc = setup_document()

    # Header
    for _ in range(1):
        doc.add_paragraph()

    add_centered(doc, "МИНИСТЕРСТВО ОБРАЗОВАНИЯ РЕСПУБЛИКИ БЕЛАРУСЬ", 14, True)
    add_centered(doc, "Белорусский государственный университет", 14, False)
    add_centered(doc, "Факультет прикладной математики и информатики", 14, False)
    add_centered(doc, "Кафедра математического моделирования и анализа данных", 12, False)

    for _ in range(2):
        doc.add_paragraph()

    add_centered(doc, "ЗАДАНИЕ", 16, True)
    add_centered(doc, "на курсовую работу", 14, True)

    for _ in range(2):
        doc.add_paragraph()

    # Student info
    add_field(doc, "Студент", "Гапоник Виктория Николаевна")
    add_field(doc, "Курс", "3")
    add_field(doc, "Группа", "4")
    add_field(doc, "Специальность", "прикладная математика и информатика")

    doc.add_paragraph()

    # Topic
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run("Тема курсовой работы: ")
    run.font.bold = True
    run.font.size = Pt(14)
    run.font.name = "Times New Roman"
    run = p.add_run(
        "«Прогнозирование overall survival в TCGA-BRCA по клиническим "
        "признакам и RNA-seq с сравнением gene-level и pathway-level представлений»"
    )
    run.font.size = Pt(14)
    run.font.name = "Times New Roman"

    doc.add_paragraph()
    add_field(doc, "Научный руководитель",
              "Ковалев Олег Федорович, старший преподаватель")

    doc.add_paragraph()
    doc.add_paragraph()

    # Task content
    add_text(doc, "Содержание задания:", bold=True, indent=False)
    doc.add_paragraph()

    tasks = [
        "1. Изучить теоретические основы survival-анализа, модели пропорциональных "
        "рисков Кокса, метод Random Survival Forest и подходы к представлению "
        "транскриптомных данных (gene-level, pathway-level).",

        "2. Получить и подготовить данные когорты TCGA-BRCA из Genomic Data Commons: "
        "клинические данные (vital_status, days_to_death, age_at_diagnosis, "
        "ajcc_pathologic_stage) и RNA-seq данные (STAR-Counts, TPM).",

        "3. Сформировать gene-level признаки (log2(TPM+1), low-expression filtering) "
        "и pathway-level признаки (Hallmark pathways, биологические сигнатуры) "
        "методом mean z-score.",

        "4. Реализовать пайплайн моделирования с предотвращением утечки данных: "
        "train/test split, cross-validation для подбора гиперпараметров, "
        "стандартизация на train set.",

        "5. Построить и обучить пять survival-моделей:\n"
        "   а) Clinical-only Cox PH;\n"
        "   б) Clinical + Pathway Elastic Net Cox;\n"
        "   в) Clinical + Gene Elastic Net Cox;\n"
        "   г) Clinical + Pathway Random Survival Forest;\n"
        "   д) Clinical + Gene Random Survival Forest.",

        "6. Выполнить сравнительный анализ моделей по метрикам: c-index, "
        "time-dependent AUC, Integrated Brier Score, log-rank test.",

        "7. Провести интерпретацию результатов с учётом ограничений "
        "observational-дизайна исследования.",

        "8. Оформить курсовую работу в соответствии с требованиями ГОСТ.",
    ]

    for task in tasks:
        add_text(doc, task)

    doc.add_paragraph()
    doc.add_paragraph()

    # Requirements for output
    add_text(doc, "Перечень подлежащих разработке вопросов:", bold=True, indent=False)
    doc.add_paragraph()

    questions = [
        "— анализ существующих подходов к survival-моделированию;",
        "— описание когорты TCGA-BRCA и процедуры подготовки данных;",
        "— формирование gene-level и pathway-level признаков;",
        "— реализация и обучение survival-моделей;",
        "— сравнительный анализ моделей по множеству метрик;",
        "— интерпретация результатов и формулировка ограничений.",
    ]

    for q in questions:
        add_text(doc, q, indent=False)

    doc.add_paragraph()
    doc.add_paragraph()

    # Deliverables
    add_text(doc, "Перечень графического материала:", bold=True, indent=False)
    doc.add_paragraph()

    graphics = [
        "— распределения клинических признаков;",
        "— кривые Каплана–Мейера по стадиям и группам риска;",
        "— PCA-визуализация матрицы экспрессии;",
        "— сравнение метрик моделей (bar plot);",
        "— коэффициенты Cox-модели (forest plot);",
        "— корреляционная матрица pathway features.",
    ]

    for g in graphics:
        add_text(doc, g, indent=False)

    doc.add_paragraph()
    doc.add_paragraph()

    # Dates
    add_field(doc, "Дата выдачи задания", "01.02.2025")
    add_field(doc, "Срок сдачи курсовой работы", "30.05.2025")

    doc.add_paragraph()
    doc.add_paragraph()
    doc.add_paragraph()

    # Signatures
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run("Научный руководитель: _________________ Ковалев О.Ф.")
    run.font.size = Pt(14)
    run.font.name = "Times New Roman"

    doc.add_paragraph()
    doc.add_paragraph()

    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run("Задание принял(а) к исполнению: _________________ Гапоник В.Н.")
    run.font.size = Pt(14)
    run.font.name = "Times New Roman"

    doc.add_paragraph()

    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    run = p.add_run("Дата: «___» _____________ 2025 г.")
    run.font.size = Pt(14)
    run.font.name = "Times New Roman"

    out_path = os.path.join(BASE, "docs", "task_assignment.docx")
    doc.save(out_path)
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
