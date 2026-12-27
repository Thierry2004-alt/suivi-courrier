from rest_framework.permissions import IsAuthenticated

def est_dg(user):
    return user.groups.filter(name="DG").exists()

class Acces(IsAuthenticated):
    """Le DG consulte uniquement les données du tableau de bord."""
    def has_permission(self, r, view):
        if not super().has_permission(r, view): return False
        if not est_dg(r.user): return True
        return r.method == "GET" and r.path.startswith(("/api/courriers/", "/api/departements/", "/api/cadres/"))
