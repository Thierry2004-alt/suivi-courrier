import openpyxl
from django.core.management.base import BaseCommand
from courrier.models import *

class Command(BaseCommand):
    def add_arguments(self, p): p.add_argument("fichier")
    def handle(self, fichier, **o):
        wb = openpyxl.load_workbook(fichier, data_only=True)
        w = wb["Paramètres"]; p = Parametre.get()
        p.delai, p.prefixe, p.taille_lot = int(w["C5"].value) * 24, w["C7"].value, w["C8"].value
        p.save()
        for r in range(11, 21):
            if code := w[f"B{r}"].value:
                Departement.objects.update_or_create(code=code, defaults={"libelle": w[f"C{r}"].value or ""})
        dep = lambda c: Departement.objects.get_or_create(code=c)[0] if c else None
        for r in range(11, 101):
            if (nom := w[f"G{r}"].value) and w[f"H{r}"].value:
                Cadre.objects.update_or_create(nom=nom, defaults={"departement": dep(w[f"H{r}"].value), "email": w[f"I{r}"].value or ""})
        for v in wb["Suivi Courrier"].iter_rows(min_row=6, max_col=15, values_only=True):
            if not v[0]: continue
            d = dep(v[4])
            Courrier.objects.update_or_create(chrono=v[0], defaults=dict(
                date_reception=v[1], expediteur=v[2] or "", objet=v[3] or "", departement=d,
                cadre=Cadre.objects.get_or_create(nom=v[5], defaults={"departement": d})[0] if v[5] and d else None,
                date_transmission=v[6] or None, statut=v[7] or "En cours", date_finalisation=v[8] or None,
                observations=v[11] or "", cotation=v[12] or "", instruction=v[13] or "", heure_arrivee=v[14] or None))
        self.stdout.write(f"{Courrier.objects.count()} courriers importés")
