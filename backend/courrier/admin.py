from django.contrib import admin
from django.utils import timezone

from .models import Cadre, Courrier, Departement, Parametre, Relance


@admin.register(Departement)
class DepartementAdmin(admin.ModelAdmin):
    list_display = ("code", "libelle")
    search_fields = ("code", "libelle")
    ordering = ("code",)


@admin.register(Cadre)
class CadreAdmin(admin.ModelAdmin):
    list_display = ("nom", "departement", "email")
    list_filter = ("departement",)
    search_fields = ("nom", "email", "departement__code")
    list_select_related = ("departement",)
    ordering = ("nom",)


@admin.register(Courrier)
class CourrierAdmin(admin.ModelAdmin):
    list_display = (
        "chrono", "date_reception", "expediteur", "objet", "departement",
        "cadre", "statut", "date_transmission", "delai_heures",
    )
    list_filter = ("statut", "departement", "date_reception", "date_transmission")
    search_fields = (
        "chrono", "expediteur", "objet", "instruction", "observations",
        "cadre__nom", "departement__code",
    )
    list_select_related = ("departement", "cadre")
    autocomplete_fields = ("departement", "cadre")
    date_hierarchy = "date_reception"
    ordering = ("-date_reception", "-id")
    list_per_page = 50

    @admin.display(description="Délai (h)")
    def delai_heures(self, courrier):
        if courrier.delai is None:
            return "—"
        suffixe = " *" if courrier.delai_estime else ""
        return f"{courrier.delai:.1f}{suffixe}"

    def save_model(self, request, obj, form, change):
        if not obj.chrono:
            prefixe = f"{Parametre.get().prefixe}/{obj.date_reception.year}/"
            numeros = (
                int(chrono[len(prefixe):])
                for chrono in Courrier.objects.filter(chrono__startswith=prefixe)
                .values_list("chrono", flat=True)
            )
            obj.chrono = f"{prefixe}{max(numeros, default=0) + 1:04d}"

        if obj.statut == "Traité" and not obj.date_finalisation:
            maintenant = timezone.localtime()
            obj.date_finalisation = maintenant.date()
            obj.heure_finalisation = maintenant.time().replace(second=0, microsecond=0)
        elif obj.statut != "Traité":
            obj.date_finalisation = None
            obj.heure_finalisation = None
        super().save_model(request, obj, form, change)


@admin.register(Parametre)
class ParametreAdmin(admin.ModelAdmin):
    list_display = ("delai", "prefixe", "taille_lot")

    def has_add_permission(self, request):
        return not Parametre.objects.exists() and super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Relance)
class RelanceAdmin(admin.ModelAdmin):
    list_display = ("date", "chrono", "cadre", "niveau", "canal")
    list_filter = ("date", "canal")
    search_fields = ("courrier__chrono", "courrier__cadre__nom")
    list_select_related = ("courrier", "courrier__cadre")
    readonly_fields = ("courrier", "date", "niveau", "canal")

    @admin.display(description="N° chrono", ordering="courrier__chrono")
    def chrono(self, relance):
        return relance.courrier.chrono

    @admin.display(description="Cadre", ordering="courrier__cadre__nom")
    def cadre(self, relance):
        return relance.courrier.cadre

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
