from datetime import datetime, time
from django.db import models
from django.utils import timezone

STATUTS = [(s, s) for s in ("En cours", "Traité", "Bloqué/En attente")]

class Parametre(models.Model):
    delai = models.PositiveIntegerField(default=72)
    prefixe = models.CharField(max_length=10, default="DAG")
    taille_lot = models.PositiveIntegerField(default=5)
    @classmethod
    def get(cls): return cls.objects.get_or_create(pk=1)[0]

class Departement(models.Model):
    code = models.CharField(max_length=20, unique=True)
    libelle = models.CharField(max_length=200, blank=True)

class Cadre(models.Model):
    nom = models.CharField(max_length=100, unique=True)
    departement = models.ForeignKey(Departement, models.PROTECT)
    email = models.EmailField(blank=True)

class Courrier(models.Model):
    chrono = models.CharField(max_length=30, unique=True, editable=False)
    date_reception = models.DateField()
    heure_arrivee = models.TimeField(null=True, blank=True)
    expediteur = models.CharField(max_length=200)
    objet = models.TextField()
    departement = models.ForeignKey(Departement, models.PROTECT, null=True, blank=True)
    cadre = models.ForeignKey(Cadre, models.PROTECT, null=True, blank=True)
    date_transmission = models.DateField(null=True, blank=True)
    heure_transmission = models.TimeField(null=True, blank=True)
    statut = models.CharField(max_length=20, choices=STATUTS, default="En cours")
    date_finalisation = models.DateField(null=True, blank=True)
    heure_finalisation = models.TimeField(null=True, blank=True)
    observations = models.TextField(blank=True)
    instruction = models.TextField(blank=True)
    cotation = models.CharField(max_length=30, blank=True)

    @property
    def delai(self):
        if not self.date_transmission:
            return None
        fuseau = timezone.get_current_timezone()
        debut = timezone.make_aware(
            datetime.combine(self.date_transmission, self.heure_transmission or time.min),
            fuseau,
        )
        fin = (
            timezone.make_aware(
                datetime.combine(self.date_finalisation, self.heure_finalisation or time.min),
                fuseau,
            )
            if self.date_finalisation else timezone.localtime()
        )
        return round(max((fin - debut).total_seconds() / 3600, 0), 2)

    @property
    def delai_estime(self):
        return bool(
            self.date_transmission
            and (
                not self.heure_transmission
                or (self.date_finalisation and not self.heure_finalisation)
            )
        )

    @property
    def situation(self):
        d, p = self.delai, Parametre.get()
        if d is None: return "Non transmis"
        if self.statut == "Traité":
            return "Traité dans les délais" if d <= p.delai else "Dépassement (Traité)"
        if d > p.delai: return "HORS DÉLAI (À relancer)"
        return "Bloqué - dans les délais" if self.statut.startswith("Bloqué") else "En cours - dans les délais"

class Relance(models.Model):
    courrier = models.ForeignKey(Courrier, models.CASCADE)
    date = models.DateTimeField(auto_now_add=True)
    niveau = models.PositiveIntegerField()
    canal = models.CharField(max_length=30, default="E-mail")
