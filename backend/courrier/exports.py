from io import BytesIO
from textwrap import wrap

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.chart import BarChart, DoughnutChart, Reference
from openpyxl.chart.series import DataPoint
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from .models import Cadre, Courrier, Departement

NAVY = "142D4E"
BLUE = "315D91"
GOLD = "D3A647"
GREEN = "1B805D"
RED = "B54742"
MUTED = "7A8798"
PALE_BLUE = "EDF3FA"
PALE_GREEN = "EAF6F0"
PALE_GOLD = "F9F2E5"
PALE_RED = "FBEFEE"
PALE_GRAY = "F5F7FB"
WHITE = "FFFFFF"

ENTETES_STATS = [
    "Reçus", "Traités", "Non clôturés", "Bloqués", "Dépassements",
    "Respect des délais", "Délai moyen (h)",
]
SITUATIONS = [
    ("Traités à temps", "#1F8A5B", lambda c: c["situation"] == "Traité dans les délais"),
    ("Traités en retard", "#D98E04", lambda c: c["situation"].startswith("Dépassement")),
    ("En cours, à temps", "#2C549F", lambda c: c["situation"].startswith("En cours")),
    ("Bloqués, à temps", "#8A6BB8", lambda c: c["situation"].startswith("Bloqué")),
    ("Hors délai", "#C0392B", lambda c: c["situation"].startswith("HORS")),
    ("Non transmis", "#9AA7B5", lambda c: c["situation"] == "Non transmis"),
]


def _valeur_cellule(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _ecrire_ligne(sheet, row, values):
    for column, value in enumerate(values, start=1):
        sheet.cell(row=row, column=column, value=_valeur_cellule(value))


def _stats(courriers):
    transmis = [c for c in courriers if c["delai"] is not None]
    traites = [c for c in courriers if c["statut"] == "Traité" and c["delai"] is not None]
    hors_delai = lambda c: c["situation"].startswith(("HORS", "Dépassement"))
    return [
        len(courriers),
        sum(c["statut"] == "Traité" for c in courriers),
        sum(c["statut"] != "Traité" for c in courriers),
        sum(c["statut"].startswith("Bloqué") for c in courriers),
        sum(hors_delai(c) for c in courriers),
        1 - sum(hors_delai(c) for c in transmis) / len(transmis) if transmis else None,
        sum(c["delai"] for c in traites) / len(traites) if traites else None,
    ]


def _preparer_courriers():
    resultats = []
    for courrier in Courrier.objects.select_related("departement", "cadre").order_by("-chrono"):
        resultats.append({
            "chrono": courrier.chrono,
            "date_reception": courrier.date_reception,
            "heure_arrivee": courrier.heure_arrivee,
            "expediteur": courrier.expediteur,
            "objet": courrier.objet,
            "date_transmission": courrier.date_transmission,
            "heure_transmission": courrier.heure_transmission,
            "statut": courrier.statut,
            "date_finalisation": courrier.date_finalisation,
            "heure_finalisation": courrier.heure_finalisation,
            "delai": courrier.delai,
            "delai_estime": courrier.delai_estime,
            "situation": courrier.situation,
            "observations": courrier.observations,
            "instruction": courrier.instruction,
            "cotation": courrier.cotation,
            "departement_id": courrier.departement_id,
            "departement_code": courrier.departement.code if courrier.departement else "",
            "cadre_id": courrier.cadre_id,
            "cadre_nom": courrier.cadre.nom if courrier.cadre else "",
        })
    return resultats


def _titre_feuille(sheet, title, last_column, subtitle):
    sheet.sheet_view.showGridLines = False
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.page_margins.left = 0.25
    sheet.page_margins.right = 0.25
    sheet.page_margins.top = 0.45
    sheet.page_margins.bottom = 0.45
    sheet.oddHeader.center.text = "&BSuivi du courrier - CDEC"
    sheet.oddFooter.right.text = "Page &[Page] / &[Pages]"
    for row in range(1, 3):
        for column in range(1, last_column + 1):
            sheet.cell(row, column).fill = PatternFill("solid", fgColor=NAVY)
    sheet.merge_cells(start_row=1, start_column=1, end_row=2, end_column=last_column)
    sheet["A1"] = title
    sheet["A1"].font = Font(name="Aptos Display", size=21, bold=True, color=WHITE)
    sheet["A1"].alignment = Alignment(vertical="center", indent=1)
    sheet.row_dimensions[1].height = 24
    sheet.row_dimensions[2].height = 18
    sheet.merge_cells(start_row=3, start_column=1, end_row=3, end_column=last_column)
    sheet["A3"] = subtitle
    sheet["A3"].font = Font(name="Aptos", size=10, color=MUTED, italic=True)
    sheet["A3"].alignment = Alignment(vertical="center")
    sheet.row_dimensions[3].height = 22


def _entete_tableau(sheet, row, start_column, end_column):
    for cells in sheet.iter_rows(
        min_row=row, max_row=row, min_col=start_column, max_col=end_column
    ):
        for cell in cells:
            cell.font = Font(name="Aptos", size=10, bold=True, color=WHITE)
            cell.fill = PatternFill("solid", fgColor=BLUE)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    sheet.row_dimensions[row].height = 32


def _corps_tableau(sheet, first_row, last_row, first_column, last_column):
    thin_gray = Side(style="hair", color="DCE3EB")
    for row in range(first_row, last_row + 1):
        for column in range(first_column, last_column + 1):
            cell = sheet.cell(row, column)
            cell.fill = PatternFill("solid", fgColor=WHITE if row % 2 else PALE_GRAY)
            cell.font = Font(name="Aptos", size=10, color="344256")
            cell.border = Border(bottom=thin_gray)
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.row_dimensions[row].height = 25


def _ajuster_hauteurs(sheet, first_row, last_row, first_column, last_column):
    for row in range(first_row, last_row + 1):
        max_lines = 1
        for column in range(first_column, last_column + 1):
            value = sheet.cell(row, column).value
            if value is None:
                continue
            width = max(8, int(sheet.column_dimensions[get_column_letter(column)].width or 13) - 2)
            lines = sum(
                max(1, len(wrap(line, width=width, break_long_words=True)))
                for line in str(value).splitlines() or [""]
            )
            max_lines = max(max_lines, lines)
        sheet.row_dimensions[row].height = min(max(28, max_lines * 15 + 6), 200)


def _section(sheet, row, title, last_column):
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_column)
    cell = sheet.cell(row, 1, title)
    cell.font = Font(name="Aptos Display", size=13, bold=True, color=NAVY)
    cell.alignment = Alignment(vertical="center")
    cell.border = Border(bottom=Side(style="medium", color=GOLD))
    sheet.row_dimensions[row].height = 25


def _carte_statistique(sheet, row, column, label, value, index):
    background, accent = {
        0: (PALE_BLUE, BLUE),
        1: (PALE_GREEN, GREEN),
        2: (PALE_GOLD, GOLD),
        3: (PALE_GOLD, GOLD),
        4: (PALE_RED, RED),
        5: (PALE_GREEN, GREEN),
        6: (PALE_BLUE, BLUE),
    }[index]
    edge = Side(style="thin", color="E5EBF2")
    for card_row in range(row, row + 3):
        for card_column in range(column, column + 2):
            cell = sheet.cell(card_row, card_column)
            cell.fill = PatternFill("solid", fgColor=background)
            cell.border = Border(left=edge, right=edge, top=edge, bottom=edge)
    sheet.merge_cells(start_row=row, start_column=column, end_row=row, end_column=column + 1)
    sheet.merge_cells(start_row=row + 1, start_column=column, end_row=row + 2, end_column=column + 1)
    sheet.row_dimensions[row].height = 24
    sheet.row_dimensions[row + 1].height = 23
    sheet.row_dimensions[row + 2].height = 23
    label_cell = sheet.cell(row, column, label.upper())
    label_cell.font = Font(name="Aptos", size=9, bold=True, color=MUTED)
    label_cell.alignment = Alignment(horizontal="center", vertical="center")
    value_cell = sheet.cell(row + 1, column, value if value is not None else "—")
    value_cell.font = Font(name="Aptos Display", size=22, bold=True, color=accent)
    value_cell.alignment = Alignment(horizontal="center", vertical="center")
    if index == 5 and value is not None:
        value_cell.number_format = "0%"
    elif index == 6 and value is not None:
        value_cell.number_format = '0.0 "h"'


def _formater_stats(sheet, first_stats_column, first_row, last_row):
    if last_row < first_row:
        return
    compliance_column = first_stats_column + 5
    delay_column = first_stats_column + 6
    for row in range(first_row, last_row + 1):
        sheet.cell(row, compliance_column).number_format = "0%;-0%;-"
        sheet.cell(row, delay_column).number_format = '0.0 "h";-0.0 "h";-'
    sheet.conditional_formatting.add(
        f"{sheet.cell(first_row, compliance_column).coordinate}:"
        f"{sheet.cell(last_row, compliance_column).coordinate}",
        ColorScaleRule(
            start_type="num", start_value=0, start_color="F4CCCC",
            mid_type="num", mid_value=0.7, mid_color="FCE5CD",
            end_type="num", end_value=1, end_color="D9EAD3",
        ),
    )


def _ajouter_graphique_situations(sheet):
    chart = DoughnutChart()
    chart.add_data(Reference(sheet, min_col=2, min_row=14, max_row=20), titles_from_data=True)
    chart.set_categories(Reference(sheet, min_col=1, min_row=15, max_row=20))
    chart.title = "Situation des dossiers"
    chart.holeSize = 58
    chart.height = 9
    chart.width = 14
    chart.style = 10
    chart.legend = None
    chart.series[0].data_points = [
        DataPoint(idx=index, spPr=GraphicalProperties(solidFill=color.lstrip("#")))
        for index, (_, color, _) in enumerate(SITUATIONS)
    ]
    sheet.add_chart(chart, "E14")


def _ajouter_graphique_delais(sheet, first_row, last_row):
    if last_row < first_row:
        return
    chart = BarChart()
    chart.add_data(Reference(sheet, min_col=2, min_row=first_row - 1, max_row=last_row), titles_from_data=True)
    chart.set_categories(Reference(sheet, min_col=1, min_row=first_row, max_row=last_row))
    chart.type = "bar"
    chart.style = 10
    chart.title = "Respect des délais par département"
    chart.x_axis.title = "Département"
    chart.y_axis.title = "Respect des délais"
    chart.y_axis.numFmt = "0%"
    chart.y_axis.scaling.min = 0
    chart.y_axis.scaling.max = 1
    chart.y_axis.majorUnit = 0.2
    chart.y_axis.majorGridlines = None
    chart.height = min(18, max(8, 3 + (last_row - first_row + 1) * 0.6))
    chart.width = 14
    chart.legend = None
    chart.series[0].graphicalProperties.solidFill = BLUE
    chart.series[0].graphicalProperties.line.solidFill = BLUE
    sheet.add_chart(chart, f"E{first_row}")
    return chart.height


def _configurer_largeurs(sheet, largeurs):
    for column, width in largeurs.items():
        sheet.column_dimensions[column].width = width


def _ajouter_tableau_de_bord(workbook, courriers, stats, departement_rows):
    sheet = workbook.active
    sheet.title = "Tableau de bord"
    _titre_feuille(
        sheet,
        "Tableau de bord | Suivi du courrier",
        11,
        f"Indicateurs consolidés au {timezone.localtime().strftime('%d/%m/%Y à %H:%M')}",
    )
    sheet.merge_cells("A4:K4")
    sheet["A4"] = "Les délais historiques sans heure enregistrée sont estimés à partir de minuit."
    sheet["A4"].font = Font(name="Aptos", size=9, color=MUTED, italic=True)
    _configurer_largeurs(sheet, {
        "A": 14, "B": 14, "C": 3, "D": 14, "E": 14, "F": 3,
        "G": 14, "H": 14, "I": 3, "J": 14, "K": 14,
    })
    for index, (label, value) in enumerate(zip(ENTETES_STATS, stats)):
        row = 5 if index < 4 else 9
        column = 1 + (index if index < 4 else index - 4) * 3
        _carte_statistique(sheet, row, column, label, value, index)

    _section(sheet, 13, "Répartition des dossiers", 2)
    _ecrire_ligne(sheet, 14, ["Situation", "Nombre"])
    _entete_tableau(sheet, 14, 1, 2)
    for row, (nom, _, predicate) in enumerate(SITUATIONS, start=15):
        nombre = sum(predicate(courrier) for courrier in courriers)
        _ecrire_ligne(sheet, row, [nom, nombre])
    _corps_tableau(sheet, 15, 20, 1, 2)
    _ajuster_hauteurs(sheet, 15, 20, 1, 2)
    sheet.auto_filter.ref = "A14:B20"
    _ajouter_graphique_situations(sheet)

    _section(sheet, 34, "Respect des délais par département", 2)
    _ecrire_ligne(sheet, 35, ["Département", "Respect des délais"])
    _entete_tableau(sheet, 35, 1, 2)
    first_row = 36
    for row, (code, _, values) in enumerate(departement_rows, start=first_row):
        _ecrire_ligne(sheet, row, [code, values[5]])
        sheet.cell(row, 2).number_format = "0%;-0%;-"
    last_row = first_row + len(departement_rows) - 1
    chart_bottom = 48
    if departement_rows:
        _corps_tableau(sheet, first_row, last_row, 1, 2)
        _ajuster_hauteurs(sheet, first_row, last_row, 1, 2)
        hauteur_graphique = _ajouter_graphique_delais(sheet, first_row, last_row)
        chart_bottom = first_row + int(hauteur_graphique * 2)
        sheet.conditional_formatting.add(
            f"B{first_row}:B{last_row}",
            ColorScaleRule(
                start_type="num", start_value=0, start_color="F4CCCC",
                mid_type="num", mid_value=0.7, mid_color="FCE5CD",
                end_type="num", end_value=1, end_color="D9EAD3",
            ),
        )
        sheet.auto_filter.ref = f"A35:B{last_row}"
    else:
        _ecrire_ligne(sheet, first_row, ["Aucun département", None])
        _corps_tableau(sheet, first_row, first_row, 1, 2)
    sheet.freeze_panes = "A5"
    sheet.print_area = f"A1:K{max(chart_bottom, last_row)}"
    sheet.sheet_properties.tabColor = GOLD


def _ajouter_feuille_stats(workbook, title, headers, rows, first_stats_column, tab_color):
    sheet = workbook.create_sheet(title)
    last_column = len(headers)
    _titre_feuille(
        sheet,
        f"Activité par {title.lower()}",
        last_column,
        f"{len(rows)} élément(s) | Statistiques actualisées à la date de l’export",
    )
    _ecrire_ligne(sheet, 5, headers)
    _entete_tableau(sheet, 5, 1, last_column)
    for row_number, row in enumerate(rows, start=6):
        _ecrire_ligne(sheet, row_number, row)
    if rows:
        last_row = 5 + len(rows)
        _corps_tableau(sheet, 6, last_row, 1, last_column)
        sheet.auto_filter.ref = f"A5:{get_column_letter(last_column)}{last_row}"
        _formater_stats(sheet, first_stats_column, 6, last_row)
    else:
        _ecrire_ligne(sheet, 6, ["Aucune donnée", *([None] * (last_column - 1))])
        _corps_tableau(sheet, 6, 6, 1, last_column)
    sheet.freeze_panes = "A6"
    sheet.sheet_properties.tabColor = tab_color
    sheet.print_title_rows = "1:5"
    return sheet


def _ajouter_feuille_dossiers(workbook, courriers):
    sheet = workbook.create_sheet("Dossiers")
    headers = [
        "N° chrono", "Date de réception", "Heure d’arrivée", "Expéditeur", "Objet",
        "Département", "Cadre responsable", "Date de transmission", "Heure de transmission",
        "Statut", "Date de finalisation", "Heure de finalisation", "Délai (h)",
        "Situation", "Précision du délai", "N° cotation", "Instruction", "Observations",
    ]
    _titre_feuille(
        sheet,
        "Détail des dossiers",
        len(headers),
        f"{len(courriers)} courrier(s) | Toutes les données de suivi",
    )
    _ecrire_ligne(sheet, 5, headers)
    _entete_tableau(sheet, 5, 1, len(headers))
    for row, courrier in enumerate(courriers, start=6):
        _ecrire_ligne(sheet, row, [
            courrier["chrono"], courrier["date_reception"], courrier["heure_arrivee"],
            courrier["expediteur"], courrier["objet"], courrier["departement_code"],
            courrier["cadre_nom"], courrier["date_transmission"], courrier["heure_transmission"],
            courrier["statut"], courrier["date_finalisation"], courrier["heure_finalisation"],
            courrier["delai"], courrier["situation"],
            "Estimé (heure manquante)" if courrier["delai_estime"] else (
                "Calcul réel" if courrier["delai"] is not None else "—"
            ),
            courrier["cotation"], courrier["instruction"], courrier["observations"],
        ])
        sheet.cell(row, 2).number_format = "dd/mm/yyyy"
        sheet.cell(row, 3).number_format = "hh:mm"
        sheet.cell(row, 8).number_format = "dd/mm/yyyy"
        sheet.cell(row, 9).number_format = "hh:mm"
        sheet.cell(row, 11).number_format = "dd/mm/yyyy"
        sheet.cell(row, 12).number_format = "hh:mm"
        sheet.cell(row, 13).number_format = '0.0 "h";-0.0 "h";-'
    last_row = 5 + len(courriers)
    if courriers:
        _corps_tableau(sheet, 6, last_row, 1, len(headers))
        sheet.auto_filter.ref = f"A5:R{last_row}"
        for row, courrier in enumerate(courriers, start=6):
            if courrier["situation"].startswith(("HORS", "Dépassement")):
                cell = sheet.cell(row, 14)
                cell.font = Font(name="Aptos", size=10, bold=True, color=RED)
                cell.fill = PatternFill("solid", fgColor=PALE_RED)
    else:
        _ecrire_ligne(sheet, 6, ["Aucun dossier", *([None] * (len(headers) - 1))])
        _corps_tableau(sheet, 6, 6, 1, len(headers))
    _configurer_largeurs(sheet, {
        "A": 22, "B": 15, "C": 14, "D": 24, "E": 42, "F": 16, "G": 24,
        "H": 17, "I": 19, "J": 21, "K": 18, "L": 19, "M": 14, "N": 32,
        "O": 27, "P": 22, "Q": 38, "R": 42,
    })
    _ajuster_hauteurs(sheet, 6, max(6, last_row), 1, len(headers))
    sheet.freeze_panes = "A6"
    sheet.sheet_properties.tabColor = BLUE
    sheet.print_title_rows = "1:5"


def construire_classeur_tableau_de_bord():
    courriers = _preparer_courriers()
    departements = list(Departement.objects.order_by("code"))
    cadres = list(Cadre.objects.select_related("departement").order_by("nom"))
    stats_globales = _stats(courriers)

    departement_rows = []
    for departement in departements:
        associes = [cadre.nom for cadre in cadres if cadre.departement_id == departement.id]
        liste = [courrier for courrier in courriers if courrier["departement_id"] == departement.id]
        departement_rows.append((
            departement.code,
            ", ".join(associes) or "Aucun cadre affecté",
            _stats(liste),
        ))
    departement_rows.sort(key=lambda row: row[2][4], reverse=True)

    workbook = Workbook()
    _ajouter_tableau_de_bord(workbook, courriers, stats_globales, departement_rows)

    rows_departements = [
        [code, responsables, *values]
        for code, responsables, values in departement_rows
    ]
    departements_sheet = _ajouter_feuille_stats(
        workbook,
        "Départements",
        ["Département", "Cadre(s) responsable(s)", *ENTETES_STATS],
        rows_departements,
        3,
        GREEN,
    )
    _configurer_largeurs(departements_sheet, {
        "A": 18, "B": 42, "C": 12, "D": 12, "E": 16, "F": 12,
        "G": 15, "H": 19, "I": 16,
    })
    _ajuster_hauteurs(departements_sheet, 6, max(6, 5 + len(rows_departements)), 1, 9)

    cadre_rows = [
        [cadre.nom, cadre.departement.code, *_stats([
            courrier for courrier in courriers if courrier["cadre_id"] == cadre.id
        ])]
        for cadre in cadres
    ]
    cadre_rows.sort(key=lambda row: row[6], reverse=True)
    cadres_sheet = _ajouter_feuille_stats(
        workbook,
        "Cadres",
        ["Cadre", "Département", *ENTETES_STATS],
        cadre_rows,
        3,
        GOLD,
    )
    _configurer_largeurs(cadres_sheet, {
        "A": 28, "B": 18, "C": 12, "D": 12, "E": 16, "F": 12,
        "G": 15, "H": 19, "I": 16,
    })
    _ajuster_hauteurs(cadres_sheet, 6, max(6, 5 + len(cadre_rows)), 1, 9)

    _ajouter_feuille_dossiers(workbook, courriers)
    return workbook


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def exporter_tableau_de_bord(request):
    workbook = construire_classeur_tableau_de_bord()
    fichier = BytesIO()
    workbook.save(fichier)
    response = HttpResponse(
        fichier.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="tableau-de-bord.xlsx"'
    return response
