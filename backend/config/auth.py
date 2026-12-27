from django.contrib.auth import authenticate, login, logout
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from config.droits import est_dg
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

class Limite(AnonRateThrottle):
    rate = "10/min"

@ensure_csrf_cookie
@api_view(["GET"])
@permission_classes([AllowAny])
def moi(r):
    return Response({"nom": r.user.get_username() or None, "dg": est_dg(r.user)})

@csrf_protect
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([Limite])
def connexion(r):
    u = authenticate(r, username=r.data.get("username"), password=r.data.get("password"))
    if not u: return Response({"erreur": "Identifiant ou mot de passe incorrect."}, 400)
    login(r, u)
    return Response({"nom": u.get_username(), "dg": est_dg(u)})

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def deconnexion(r):
    logout(r)
    return Response({})
