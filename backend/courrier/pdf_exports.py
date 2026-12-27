import os
from html import escape
from io import BytesIO
from pathlib import Path

import reportlab
from django.http import HttpResponse
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import (
    Flowable,
    LongTable,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from .exports import ENTETES_STATS, SITUATIONS, _preparer_courriers, _stats
from .models import Cadre, Departement

NAVY = colors.HexColor("#142D4E")
BLUE = colors.HexColor("#315D91")
GOLD = colors.HexColor("#D3A647")
GREEN = colors.HexColor("#1B805D")
RED = colors.HexColor("#B54742")
MUTED = colors.HexColor("#718096")
PALE_BLUE = colors.HexColor("#EDF3FA")
PALE_GREEN = colors.HexColor("#EAF6F0")
PALE_GOLD = colors.HexColor("#F9F2E5")
PALE_RED = colors.HexColor("#FBEFEE")
PALE_GRAY = colors.HexColor("#F5F7FB")
WHITE = colors.white

_FONT_DIR = Path(reportlab.__file__).parent / "fonts"
if "Vera" not in pdfmetrics.getRegisteredFontNames():
    pdfmetrics.registerFont(TTFont("Vera", os.fspath(_FONT_DIR / "Vera.ttf")))
    pdfmetrics.registerFont(TTFont("Vera-Bold", os.fspath(_FONT_DIR / "VeraBd.ttf")))
    pdfmetrics.registerFontFamily(
        "Vera", normal="Vera", bold="Vera-Bold", italic="Vera", boldItalic="Vera-Bold"
    )


def _styles():
    return {
        "title": ParagraphStyle(
            "ReportTitle", fontName="Vera-Bold", fontSize=22, leading=27, textColor=NAVY,
        ),
        "subtitle": ParagraphStyle(
            "ReportSubtitle", fontName="Vera", fontSize=9, leading=13, textColor=MUTED,
        ),
        "section": ParagraphStyle(
            "ReportSection", fontName="Vera-Bold", fontSize=9.5, leading=12, textColor=NAVY,
        ),
        "kpi_label": ParagraphStyle(
            "KpiLabel", fontName="Vera-Bold", fontSize=6.8, leading=8, textColor=MUTED,
            alignment=TA_CENTER,
        ),
        "kpi_value": ParagraphStyle(
            "KpiValue", fontName="Vera-Bold", fontSize=16, leading=19, textColor=NAVY,
            alignment=TA_CENTER,
        ),
        "small": ParagraphStyle(
            "ReportSmall", fontName="Vera", fontSize=7.2, leading=9.5, textColor=MUTED,
            splitLongWords=1,
        ),
        "table_header": ParagraphStyle(
            "ReportTableHeader", fontName="Vera-Bold", fontSize=6.5, leading=7.5,
            textColor=WHITE, alignment=TA_CENTER, splitLongWords=1,
        ),
        "table_cell": ParagraphStyle(
            "ReportTableCell", fontName="Vera", fontSize=6.8, leading=8, textColor=NAVY,
            splitLongWords=1,
        ),
        "table_cell_right": ParagraphStyle(
            "ReportTableCellRight", fontName="Vera", fontSize=6.8, leading=8,
            textColor=NAVY, alignment=TA_RIGHT,
        ),
    }


def _paragraph(value, style):
    text = "—" if value is None or value == "" else str(value)
    text = escape(text, quote=False).replace("\r\n", "\n").replace("\n", "<br/>")
    return Paragraph(text, style)


def _stat_value(index, value):
    if value is None:
        return "—"
    if index == 5:
        return f"{value:.0%}"
    if index == 6:
        return f"{value:.1f} h"
    return str(value)


def _section(title, width, styles):
    table = Table([[_paragraph(title.upper(), styles["section"])]], colWidths=[width])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE_BLUE),
        ("LINEBEFORE", (0, 0), (0, -1), 3, GOLD),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def _kpi_card(label, value, accent, background, width, styles):
    card = Table(
        [[_paragraph(label.upper(), styles["kpi_label"])],
         [_paragraph(value, styles["kpi_value"])]],
        colWidths=[width],
        rowHeights=[17, 33],
    )
    card.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), background),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#DEE6EF")),
        ("LINEBEFORE", (0, 0), (0, -1), 3, accent),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return card


class _SituationBar(Flowable):
    def __init__(self, values):
        super().__init__()
        self.values = values
        self.width = 100
        self.height = 19

    def wrap(self, avail_width, avail_height):
        self.width = avail_width
        return self.width, self.height

    def draw(self):
        total = sum(value for value, _ in self.values)
        if not total:
            self.canv.setFillColor(PALE_GRAY)
            self.canv.roundRect(0, 0, self.width, self.height, 8, stroke=0, fill=1)
            return
        canvas = self.canv
        path = canvas.beginPath()
        path.roundRect(0, 0, self.width, self.height, self.height / 2)
        canvas.saveState()
        canvas.clipPath(path, stroke=0, fill=0)
        offset = 0
        for value, color in self.values:
            if value:
                width = self.width * value / total
                canvas.setFillColor(color)
                canvas.rect(offset, 0, width, self.height, stroke=0, fill=1)
                offset += width
        canvas.restoreState()


class _ColorSwatch(Flowable):
    def __init__(self, color):
        super().__init__()
        self.color = color
        self.width = 12
        self.height = 12

    def draw(self):
        self.canv.setFillColor(self.color)
        self.canv.roundRect(1, 2, 8, 8, 2, stroke=0, fill=1)


class _ComplianceBars(Flowable):
    def __init__(self, rows, width, limit=7):
        super().__init__()
        ordered = sorted(
            rows,
            key=lambda row: (
                row[2][5] is None,
                row[2][5] if row[2][5] is not None else 1,
            ),
        )
        self.rows = ordered[:limit]
        self.omitted = max(0, len(ordered) - limit)
        self.width = width
        self.height = 25 + len(self.rows) * 14 + (9 if self.omitted else 0)

    def wrap(self, avail_width, avail_height):
        self.width = avail_width
        return self.width, self.height

    def draw(self):
        canvas = self.canv
        canvas.setFillColor(MUTED)
        canvas.setFont("Vera", 6.3)
        label_width = 75
        value_width = 34
        bar_x = label_width
        bar_width = max(30, self.width - label_width - value_width - 4)
        if not self.rows:
            canvas.drawString(0, self.height - 15, "Aucun département à afficher.")
            return
        for index, (code, _, stats) in enumerate(self.rows):
            rate = stats[5]
            y = self.height - 15 - index * 14
            canvas.setFillColor(NAVY)
            canvas.setFont("Vera", 6.3)
            canvas.drawString(0, y, code[:18])
            canvas.setFillColor(PALE_GRAY)
            canvas.roundRect(bar_x, y - 2, bar_width, 6, 3, stroke=0, fill=1)
            if rate is not None:
                color = GREEN if rate >= 0.85 else GOLD if rate >= 0.7 else RED
                canvas.setFillColor(color)
                canvas.roundRect(
                    bar_x, y - 2, max(2, bar_width * max(0, min(rate, 1))), 6, 3,
                    stroke=0, fill=1,
                )
                value = f"{rate:.0%}"
            else:
                value = "N/D"
            canvas.setFillColor(MUTED)
            canvas.setFont("Vera-Bold", 6.3)
            canvas.drawRightString(self.width, y, value)
        if self.omitted:
            canvas.setFillColor(MUTED)
            canvas.setFont("Vera", 6.5)
            canvas.drawString(
                0, 2, f"Aperçu des {len(self.rows)} taux les plus faibles ; "
                f"{self.omitted} autre(s) au tableau ci-dessous.",
            )


def _dashboard_panels(courriers, departement_rows, width, styles):
    left_width = width * 0.52
    counts = [
        sum(predicat(courrier) for courrier in courriers)
        for _, _, predicat in SITUATIONS
    ]
    total = len(courriers)
    legend_data = [[
        "",
        _paragraph("SITUATION", styles["table_header"]),
        _paragraph("NB", styles["table_header"]),
        _paragraph("%", styles["table_header"]),
    ]]
    for count, (label, color, _) in zip(counts, SITUATIONS):
        percent = f"{count / total:.0%}" if total else "0%"
        legend_data.append([
            _ColorSwatch(colors.HexColor(color)),
            _paragraph(label, styles["table_cell"]),
            _paragraph(str(count), styles["table_cell_right"]),
            _paragraph(percent, styles["table_cell_right"]),
        ])
    legend_width = left_width - 8
    legend = Table(
        legend_data,
        colWidths=[
            12, (legend_width - 12) * 0.57,
            (legend_width - 12) * 0.20, (legend_width - 12) * 0.23,
        ],
    )
    legend_style = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, 0), 1, GOLD),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#E3EAF2")),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
    ]
    for row in range(2, len(legend_data), 2):
        legend_style.append(("BACKGROUND", (0, row), (-1, row), PALE_GRAY))
    legend.setStyle(TableStyle(legend_style))

    situation_bar = _SituationBar(
        [(count, colors.HexColor(color)) for count, (_, color, _) in zip(counts, SITUATIONS)]
    )
    left_panel = Table(
        [
            [_paragraph("Répartition des dossiers", styles["section"])],
            [situation_bar],
            [legend],
        ],
        colWidths=[left_width],
    )
    left_panel.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))

    right_width = width - left_width
    bar_chart = _ComplianceBars(departement_rows, right_width - 10)
    right_panel = Table(
        [
            [_paragraph("Respect des délais par département", styles["section"])],
            [bar_chart],
        ],
        colWidths=[right_width],
    )
    right_panel.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LINEBEFORE", (0, 0), (0, -1), 0.5, colors.HexColor("#DCE3EB")),
    ]))
    panels = Table([[left_panel, right_panel]], colWidths=[left_width, right_width])
    panels.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    return panels


def _tableau_statistiques(headers, rows, widths, styles):
    data = [[_paragraph(label, styles["table_header"]) for label in headers]]
    if rows:
        data.extend([
            [_paragraph(value, styles["table_cell"]) for value in row]
            for row in rows
        ])
    else:
        data.append([_paragraph("Aucune donnée à afficher.", styles["table_cell"])])
        data[-1].extend([""] * (len(headers) - 1))
    tableau = LongTable(data, colWidths=widths, repeatRows=1, splitByRow=1)
    tableau.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("LINEBELOW", (0, 0), (-1, 0), 1.5, GOLD),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE_GRAY]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#DCE3EB")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return tableau


def _dessiner_entete_pied(canvas, page_width, page_height):
    canvas.saveState()
    canvas.setFillColor(NAVY)
    canvas.rect(0, page_height - 14 * mm, page_width, 14 * mm, stroke=0, fill=1)
    canvas.setFillColor(WHITE)
    canvas.setFont("Vera-Bold", 8.5)
    canvas.drawString(15 * mm, page_height - 8.5 * mm, "CDEC  /  DIRECTION DES AFFAIRES GÉNÉRALES")
    canvas.setFont("Vera", 7.5)
    canvas.drawRightString(page_width - 15 * mm, page_height - 8.5 * mm, "TABLEAU DE BORD")
    canvas.setStrokeColor(colors.HexColor("#DCE3EB"))
    canvas.setLineWidth(0.5)
    canvas.line(15 * mm, 12 * mm, page_width - 15 * mm, 12 * mm)
    canvas.setFillColor(MUTED)
    canvas.setFont("Vera", 7)
    canvas.drawString(15 * mm, 7.5 * mm, "Rapport généré par le système de suivi du courrier")
    canvas.drawRightString(page_width - 15 * mm, 7.5 * mm, "Vue de synthèse")
    canvas.restoreState()


def _preparer_lignes(courriers, departements, cadres):
    departement_rows = []
    for departement in departements:
        responsables = ", ".join(
            cadre.nom for cadre in cadres if cadre.departement_id == departement.id
        ) or "Aucun cadre affecté"
        associes = [
            courrier for courrier in courriers
            if courrier["departement_id"] == departement.id
        ]
        departement_rows.append((departement.code, responsables, _stats(associes)))
    departement_rows.sort(key=lambda row: row[2][4], reverse=True)

    cadre_rows = []
    for cadre in cadres:
        associes = [
            courrier for courrier in courriers if courrier["cadre_id"] == cadre.id
        ]
        cadre_rows.append([cadre.nom, cadre.departement.code, *_stats(associes)])
    cadre_rows.sort(key=lambda row: row[6], reverse=True)
    return departement_rows, cadre_rows


def construire_pdf_tableau_de_bord():
    courriers = _preparer_courriers()
    departements = list(Departement.objects.order_by("code"))
    cadres = list(Cadre.objects.select_related("departement").order_by("nom"))
    statistiques = _stats(courriers)
    departement_rows, cadre_rows = _preparer_lignes(courriers, departements, cadres)

    page_width, page_height = landscape(A4)
    margin = 15 * mm
    content_width = page_width - margin * 2
    styles = _styles()
    story = [
        _paragraph("Bonjour, voici votre activité.", styles["title"]),
        _paragraph(
            f"Synthèse actualisée le {timezone.localtime().strftime('%d/%m/%Y à %H:%M')}",
            styles["subtitle"],
        ),
        Spacer(1, 5),
        _section("Indicateurs clés", content_width, styles),
        Spacer(1, 3),
    ]
    card_colors = [
        (BLUE, PALE_BLUE), (GREEN, PALE_GREEN), (GOLD, PALE_GOLD),
        (GOLD, PALE_GOLD), (RED, PALE_RED), (GREEN, PALE_GREEN),
        (BLUE, PALE_BLUE),
    ]
    column_width = content_width / len(ENTETES_STATS)
    cards = [
        _kpi_card(label, _stat_value(index, value), *card_colors[index], column_width - 6, styles)
        for index, (label, value) in enumerate(zip(ENTETES_STATS, statistiques))
    ]
    kpi_table = Table([cards], colWidths=[column_width] * len(cards))
    kpi_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.extend([
        kpi_table,
        Spacer(1, 6),
        _dashboard_panels(courriers, departement_rows, content_width, styles),
        Spacer(1, 5),
        _paragraph(
            "Les délais historiques sans heure enregistrée sont estimés à partir de minuit.",
            styles["small"],
        ),
        Spacer(1, 5),
        _section("Départements et cadres responsables", content_width, styles),
        Spacer(1, 3),
    ])

    departement_headers = ["Département", "Cadre(s) responsable(s)", *ENTETES_STATS]
    departement_table_rows = [
        [code, responsables, *[_stat_value(i, v) for i, v in enumerate(values)]]
        for code, responsables, values in departement_rows
    ]
    departement_widths = [content_width * fraction for fraction in
                          (0.09, 0.22, 0.07, 0.07, 0.09, 0.07, 0.08, 0.15, 0.16)]
    story.extend([
        _tableau_statistiques(
            departement_headers, departement_table_rows, departement_widths, styles
        ),
        Spacer(1, 5),
        _section("Activité par cadre", content_width, styles),
        Spacer(1, 3),
    ])

    cadre_headers = ["Activité par cadre", *ENTETES_STATS]
    cadre_table_rows = [
        [row[0], *[_stat_value(i, v) for i, v in enumerate(row[2:])]]
        for row in cadre_rows
    ]
    cadre_widths = [content_width * fraction for fraction in
                    (0.23, 0.07, 0.07, 0.09, 0.07, 0.09, 0.19, 0.19)]
    story.extend([
        _tableau_statistiques(cadre_headers, cadre_table_rows, cadre_widths, styles),
    ])
    dimensions = [
        (flowable, flowable.wrap(content_width, page_height * 4))
        for flowable in story
    ]
    hauteur_contenu = sum(height for _, (_, height) in dimensions)
    origine_y = page_height - 20 * mm
    hauteur_disponible = origine_y - 17 * mm
    echelle = min(1, hauteur_disponible / max(hauteur_contenu, 1))

    buffer = BytesIO()
    canvas = pdf_canvas.Canvas(buffer, pagesize=(page_width, page_height), pageCompression=1)
    canvas.setTitle("Tableau de bord — Suivi du courrier")
    canvas.setAuthor("CDEC")
    _dessiner_entete_pied(canvas, page_width, page_height)
    canvas.saveState()
    canvas.translate(margin, origine_y)
    canvas.scale(echelle, echelle)
    position_y = 0
    for flowable, (_, hauteur) in dimensions:
        position_y -= hauteur
        flowable.drawOn(canvas, 0, position_y)
    canvas.restoreState()
    canvas.showPage()
    canvas.save()
    return buffer.getvalue()


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def exporter_tableau_de_bord_pdf(request):
    response = HttpResponse(
        construire_pdf_tableau_de_bord(),
        content_type="application/pdf",
    )
    response["Content-Disposition"] = 'attachment; filename="tableau-de-bord.pdf"'
    return response
