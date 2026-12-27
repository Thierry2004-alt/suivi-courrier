import random
from datetime import time, timedelta as j
from django.core.management.base import BaseCommand
from django.utils import timezone
from courrier.models import *

class Command(BaseCommand):
    help = "Courriers fictifs (préfixe DEMO/). --supprimer pour les retirer."
    def add_arguments(self, p): p.add_argument("--supprimer", action="store_true")
    def handle(self, supprimer, **o):
        Courrier.objects.filter(chrono__startswith="DEMO/").delete()
        if supprimer: return self.stdout.write("Données de démonstration supprimées")
        cadres = list(Cadre.objects.all())
        if not cadres:
            d = Departement.objects.get_or_create(code="CDAAB")[0]
            cadres = [Cadre.objects.create(nom="Cadre Démo", departement=d)]
        random.seed(7); auj = timezone.localdate()
        for i in range(1, 41):
            c = random.choice(cadres); age = random.randint(0, 12); date = auj - j(age)
            statut = random.choices(["Traité", "En cours", "Bloqué/En attente"], [6, 3, 1])[0]
            coter = i % 10 != 0
            Courrier.objects.create(chrono=f"DEMO/{auj.year}/{i:04d}", date_reception=date,
                expediteur=random.choice(["Cour des Comptes", "Agence Comptable", "MINFI", "Cabinet du DG"]),
                objet=random.choice(["Demande d'avis", "Rapport d'audit", "Demande de congés", "Facture à régler"]),
                departement=c.departement if coter else None, cadre=c if coter else None,
                date_transmission=date if coter else None, heure_transmission=time(9) if coter else None,
                statut=statut if coter else "En cours",
                date_finalisation=date + j(random.randint(0, min(age, 5))) if coter and statut == "Traité" else None,
                heure_finalisation=time(16) if coter and statut == "Traité" else None,
                observations="[DÉMO]")
        self.stdout.write("40 courriers de démonstration ajoutés")
