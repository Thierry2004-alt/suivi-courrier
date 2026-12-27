from datetime import time, timedelta
from io import BytesIO
import re

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from django.urls import reverse
from openpyxl import load_workbook
from rest_framework.test import APIClient

from .models import Cadre, Courrier, Departement, Parametre, Relance


class ExportTableauDeBordTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = get_user_model().objects.create_user(username="export-test", password="secret")
        self.departement = Departement.objects.create(code="DAG", libelle="Direction")
        self.cadre = Cadre.objects.create(nom="Cadre Test", departement=self.departement)
        aujourdhui = timezone.localdate()
        self.courrier_retard = Courrier.objects.create(
            chrono=f"DAG/{aujourdhui.year}/0001",
            date_reception=aujourdhui - timedelta(days=5),
            expediteur="Expéditeur",
            objet="Courrier en retard",
            observations="Observation détaillée " * 12,
            departement=self.departement,
            cadre=self.cadre,
            date_transmission=aujourdhui - timedelta(days=5),
        )
        Courrier.objects.create(
            chrono=f"DAG/{aujourdhui.year}/0002",
            date_reception=aujourdhui,
            expediteur="Expéditeur",
            objet="Courrier traité",
            departement=self.departement,
            cadre=self.cadre,
            date_transmission=aujourdhui,
            date_finalisation=aujourdhui,
            statut="Traité",
        )

    def test_export_requires_login(self):
        response = self.client.get("/api/tableau-de-bord/export/")
        self.assertEqual(response.status_code, 403)

    def test_export_contains_dashboard_metrics_and_sheets(self):
        self.client.force_login(self.user)
        response = self.client.get("/api/tableau-de-bord/export/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertIn("attachment;", response["Content-Disposition"])

        workbook = load_workbook(BytesIO(response.content))
        self.assertEqual(workbook.sheetnames, ["Tableau de bord", "Départements", "Cadres", "Dossiers"])
        dashboard = workbook["Tableau de bord"]
        self.assertEqual(dashboard["A6"].value, 2)
        self.assertEqual(dashboard["A10"].value, 1)
        self.assertEqual(dashboard["D10"].value, 0.5)
        self.assertEqual(dashboard["A1"].fill.fgColor.rgb, "00142D4E")
        self.assertEqual(len(dashboard._charts), 2)
        self.assertIsNone(dashboard._charts[0].dataLabels)
        self.assertIsNone(dashboard._charts[1].dataLabels)
        self.assertIsNone(dashboard._charts[0].legend)
        self.assertGreater(
            dashboard._charts[1].anchor._from.row,
            dashboard._charts[0].anchor._from.row + 15,
        )
        self.assertEqual(dashboard["A35"].value, "Département")
        self.assertEqual(workbook["Départements"]["A6"].value, "DAG")
        self.assertEqual(workbook["Cadres"]["A6"].value, "Cadre Test")
        self.assertEqual(workbook["Dossiers"]["A5"].value, "N° chrono")
        self.assertEqual(workbook["Dossiers"]["E6"].value, "Courrier traité")
        self.assertEqual(workbook["Dossiers"]["R5"].value, "Observations")
        self.assertEqual(workbook["Dossiers"]["N6"].value, "Traité dans les délais")
        self.assertEqual(workbook["Dossiers"]["O6"].value, "Estimé (heure manquante)")
        self.assertGreater(workbook["Dossiers"].row_dimensions[7].height, 28)

    def test_pdf_export_requires_login(self):
        response = self.client.get("/api/tableau-de-bord/export/pdf/")
        self.assertEqual(response.status_code, 403)

    def test_pdf_export_returns_a_pdf_attachment(self):
        self.client.force_login(self.user)

        response = self.client.get("/api/tableau-de-bord/export/pdf/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment;", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"%PDF-"))
        self.assertGreater(len(response.content), 3000)
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", response.content)), 1)

    def test_delay_uses_exact_transmission_and_finalization_times(self):
        aujourdhui = timezone.localdate()
        courrier = Courrier.objects.create(
            chrono=f"DAG/{aujourdhui.year}/0003",
            date_reception=aujourdhui,
            expediteur="Expéditeur",
            objet="Durée précise",
            departement=self.departement,
            cadre=self.cadre,
            date_transmission=aujourdhui,
            heure_transmission=time(9, 15),
            date_finalisation=aujourdhui,
            heure_finalisation=time(11, 45),
            statut="Traité",
        )
        self.assertEqual(courrier.delai, 2.5)
        self.assertFalse(courrier.delai_estime)

    def test_cotation_saves_transmission_time(self):
        self.client.force_login(self.user)
        aujourdhui = timezone.localdate()
        courrier = Courrier.objects.create(
            chrono=f"DAG/{aujourdhui.year}/0003",
            date_reception=aujourdhui,
            expediteur="Expéditeur",
            objet="À coter",
        )
        heure = timezone.localtime().time().replace(second=0, microsecond=0)
        response = self.client.post("/api/coter/", {
            "departement": self.departement.id,
            "date": aujourdhui.isoformat(),
            "heure_transmission": heure.strftime("%H:%M"),
            "lignes": [{"id": courrier.id, "cadre": self.cadre.id}],
        }, format="json")
        self.assertEqual(response.status_code, 200)
        courrier.refresh_from_db()
        self.assertEqual(courrier.heure_transmission, heure)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST="smtp.example.test",
        DEFAULT_FROM_EMAIL="suivi@example.test",
    )
    def test_relance_envoie_un_email_au_cadre_et_le_journalise(self):
        self.client.force_login(self.user)
        self.cadre.email = "cadre@example.test"
        self.cadre.save(update_fields=["email"])

        with self.settings(EMAIL_HOST_USER="suivi@example.test", EMAIL_HOST_PASSWORD="app-password"):
            response = self.client.post("/api/relances/", {"courrier": self.courrier_retard.id}, format="json")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["cadre@example.test"])
        self.assertIn(self.courrier_retard.chrono, mail.outbox[0].subject)
        self.assertIn("Un dossier attend votre attention", mail.outbox[0].alternatives[0][0])
        self.assertIn(self.courrier_retard.chrono, mail.outbox[0].alternatives[0][0])
        self.assertEqual(mail.outbox[0].alternatives[0][1], "text/html")
        self.assertIn("RAPPEL N°1", mail.outbox[0].body)
        self.assertEqual(Relance.objects.filter(courrier=self.courrier_retard).count(), 1)

    def test_relance_sans_adresse_email_est_refusee_sans_journal(self):
        self.client.force_login(self.user)

        response = self.client.post("/api/relances/", {"courrier": self.courrier_retard.id}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("erreur", response.data)
        self.assertEqual(Relance.objects.filter(courrier=self.courrier_retard).count(), 0)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST="smtp.example.test",
        DEFAULT_FROM_EMAIL="suivi@example.test",
        EMAIL_HOST_USER="",
        EMAIL_HOST_PASSWORD="",
    )
    def test_relance_sans_identifiants_smtp_est_refusee(self):
        self.client.force_login(self.user)
        self.cadre.email = "cadre@example.test"
        self.cadre.save(update_fields=["email"])

        response = self.client.post("/api/relances/", {"courrier": self.courrier_retard.id}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("identifiants SMTP", response.data["erreur"])
        self.assertEqual(Relance.objects.filter(courrier=self.courrier_retard).count(), 0)


class AdministrationDjangoTests(TestCase):
    def test_models_are_registered_and_courriers_are_manageable(self):
        utilisateur = get_user_model().objects.create_superuser(
            username="admin-test",
            email="admin@example.test",
            password="secret",
        )
        self.client.force_login(utilisateur)

        for modele in (Courrier, Departement, Cadre, Parametre, Relance):
            self.assertIn(modele, admin.site._registry)

        response = self.client.get(reverse("admin:courrier_courrier_changelist"))
        self.assertEqual(response.status_code, 200)
