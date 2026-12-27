import logging
import smtplib
from django.contrib import admin
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.db import transaction
from config.auth import moi, connexion, deconnexion
from django.urls import path, include
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone
from rest_framework import serializers as s, viewsets, routers
from rest_framework.decorators import api_view
from rest_framework.response import Response
from courrier.models import *
from courrier.exports import exporter_tableau_de_bord
from courrier.pdf_exports import exporter_tableau_de_bord_pdf

logger = logging.getLogger(__name__)

def suivant(valeurs):
    return max([int("".join(v).strip() or 0) for v in valeurs] or [0]) + 1

class CourrierS(s.ModelSerializer):
    delai = s.ReadOnlyField(); situation = s.ReadOnlyField()
    delai_estime = s.ReadOnlyField()
    departement_code = s.CharField(source="departement.code", read_only=True, default="")
    cadre_nom = s.CharField(source="cadre.nom", read_only=True, default="")
    cadre_email = s.CharField(source="cadre.email", read_only=True, default="")
    class Meta: model = Courrier; fields = "__all__"; read_only_fields = ["cotation"]
    def validate(self, a):
        v = lambda k: a.get(k, getattr(self.instance, k, None))
        if v("statut") == "Traité" and not v("date_transmission"):
            raise s.ValidationError({"erreur": "Cotez ce courrier avant de le marquer « Traité »."})
        if v("statut") == "Traité" and not v("date_finalisation"):
            maintenant = timezone.localtime()
            a["date_finalisation"] = maintenant.date()
            a["heure_finalisation"] = maintenant.time().replace(second=0, microsecond=0)
        elif v("statut") != "Traité":
            a["date_finalisation"] = None
            a["heure_finalisation"] = None
        return a
    @transaction.atomic
    def create(self, a):
        an = a["date_reception"].year; pre = f"{Parametre.get().prefixe}/{an}/"
        n = suivant(c.chrono[len(pre):] for c in Courrier.objects.filter(chrono__startswith=pre))
        return Courrier.objects.create(chrono=f"{pre}{n:04d}", **a)

def vue(modele, champs="__all__"):
    ser = type(modele.__name__ + "S", (s.ModelSerializer,), {"Meta": type("Meta", (), {"model": modele, "fields": champs})})
    return type(modele.__name__ + "V", (viewsets.ModelViewSet,), {"queryset": modele.objects.order_by("id"), "serializer_class": ser})

class CourrierV(viewsets.ModelViewSet):
    queryset = Courrier.objects.select_related("departement", "cadre").order_by("-chrono")
    serializer_class = CourrierS

class RelanceS(s.ModelSerializer):
    chrono = s.CharField(source="courrier.chrono", read_only=True)
    cadre = s.CharField(source="courrier.cadre.nom", read_only=True, default="")
    class Meta: model = Relance; fields = "__all__"; read_only_fields = ["niveau"]
    def create(self, a):
        courrier = a["courrier"]
        cadre = courrier.cadre
        if not cadre or not cadre.email:
            raise s.ValidationError({"erreur": "Aucun cadre avec une adresse e-mail n’est affecté à ce courrier."})
        if not courrier.situation.startswith("HORS DÉLAI"):
            raise s.ValidationError({"erreur": "Une relance ne peut être envoyée que pour un courrier hors délai."})
        if not settings.EMAIL_HOST or not settings.DEFAULT_FROM_EMAIL:
            raise s.ValidationError({"erreur": "L’envoi d’e-mails n’est pas configuré. Configurez le serveur SMTP et l’adresse d’expédition."})
        if not settings.EMAIL_HOST_USER or not settings.EMAIL_HOST_PASSWORD:
            raise s.ValidationError({"erreur": "Les identifiants SMTP manquent. Définissez EMAIL_HOST_USER et EMAIL_HOST_PASSWORD, puis redémarrez le backend."})

        niveau = courrier.relance_set.count() + 1
        sujet = f"Relance n°{niveau} — {courrier.chrono}"
        delai_heures = f"{courrier.delai:.1f}".replace(".", ",")
        contexte = {
            "cadre_nom": cadre.nom,
            "chrono": courrier.chrono,
            "objet": courrier.objet,
            "date_transmission": courrier.date_transmission,
            "delai_heures": delai_heures,
            "delai_estime": courrier.delai_estime,
            "statut": courrier.statut,
            "instruction": courrier.instruction,
            "numero_relance": niveau,
        }
        message = EmailMultiAlternatives(
            sujet,
            render_to_string("courrier/emails/relance.txt", contexte),
            settings.DEFAULT_FROM_EMAIL,
            [cadre.email],
        )
        message.attach_alternative(
            render_to_string("courrier/emails/relance.html", contexte),
            "text/html",
        )

        try:
            envoye = message.send(fail_silently=False)
        except smtplib.SMTPAuthenticationError as exc:
            logger.exception("Authentification SMTP refusée pour le courrier %s.", courrier.chrono)
            raise s.ValidationError({"erreur": "Gmail a refusé l’authentification SMTP. Vérifiez l’adresse d’expédition et le mot de passe d’application."}) from exc
        except smtplib.SMTPSenderRefused as exc:
            logger.exception("L’expéditeur SMTP a été refusé pour le courrier %s.", courrier.chrono)
            if exc.smtp_code == 530:
                message = "Gmail exige une authentification SMTP. Définissez EMAIL_HOST_USER et EMAIL_HOST_PASSWORD dans le terminal qui lance Django, puis redémarrez le backend."
            else:
                message = "Gmail a refusé l’adresse d’expédition. Vérifiez DEFAULT_FROM_EMAIL et EMAIL_HOST_USER."
            raise s.ValidationError({"erreur": message}) from exc
        except (OSError, smtplib.SMTPException) as exc:
            logger.exception("Échec de l’envoi de la relance pour le courrier %s.", courrier.chrono)
            raise s.ValidationError({"erreur": "L’e-mail n’a pas pu être envoyé. Vérifiez la configuration et la connexion SMTP."}) from exc
        if not envoye:
            logger.error("Le serveur SMTP n’a pas accepté la relance pour le courrier %s.", courrier.chrono)
            raise s.ValidationError({"erreur": "Le serveur SMTP n’a pas accepté l’e-mail de relance."})
        return Relance.objects.create(niveau=niveau, **a)

class RelanceV(viewsets.ModelViewSet):
    queryset = Relance.objects.order_by("-date"); serializer_class = RelanceS

@api_view(["POST"])
@transaction.atomic
def coter(r):
    p = Parametre.get(); lignes = r.data.get("lignes", [])
    ids = {l["id"] for l in lignes}
    qs = Courrier.objects.filter(id__in=ids, date_transmission=None)
    if not 0 < len(ids) <= p.taille_lot or qs.count() != len(ids):
        return Response({"erreur": f"Choisir 1 à {p.taille_lot} courriers non cotés, sans doublon."}, 400)
    dep = Departement.objects.filter(pk=r.data.get("departement")).first()
    cadres = {l["id"]: Cadre.objects.filter(pk=l.get("cadre") or None, departement=dep).first() for l in lignes}
    if not dep or not all(cadres.values()):
        return Response({"erreur": "Chaque dossier doit avoir un cadre du département choisi."}, 400)
    try:
        date = s.DateField().run_validation(r.data.get("date") or timezone.localdate())
        heure_raw = r.data.get("heure_transmission")
        heure = s.TimeField().run_validation(heure_raw) if heure_raw else timezone.localtime().time().replace(second=0, microsecond=0)
    except s.ValidationError:
        return Response({"erreur": "La date ou l’heure de transmission est invalide."}, 400)
    an = str(date)[:4]
    maintenant = timezone.localtime()
    if date > maintenant.date() or any(date < c.date_reception for c in qs):
        return Response({"erreur": "La date de cotation doit être entre la réception et aujourd’hui."}, 400)
    if (date == maintenant.date() and heure > maintenant.time()) or any(
        date == c.date_reception and c.heure_arrivee and heure < c.heure_arrivee for c in qs
    ):
        return Response({"erreur": "L’heure de transmission doit être entre l’arrivée du courrier et maintenant."}, 400)
    n = suivant(c[8:12] for c in Courrier.objects.filter(cotation__endswith=an).values_list("cotation", flat=True))
    code = f"COT-DAG-{n:04d}/{an}"
    for c in qs:
        c.departement, c.cadre = dep, cadres[c.id]
        c.date_transmission, c.heure_transmission, c.cotation = date, heure, code
        c.instruction = r.data.get("instruction", "")
        c.save()
    return Response({"cotation": code})

router = routers.DefaultRouter()
router.register("courriers", CourrierV); router.register("relances", RelanceV)
for nom, m in [("departements", Departement), ("cadres", Cadre), ("parametres", Parametre)]:
    router.register(nom, vue(m))
urlpatterns = [path("admin/", admin.site.urls), path("api/moi/", moi), path("api/connexion/", connexion),
    path("api/deconnexion/", deconnexion), path("api/coter/", coter),
    path("api/tableau-de-bord/export/", exporter_tableau_de_bord),
    path("api/tableau-de-bord/export/pdf/", exporter_tableau_de_bord_pdf),
    path("api/", include(router.urls))]

urlpatterns += staticfiles_urlpatterns()
