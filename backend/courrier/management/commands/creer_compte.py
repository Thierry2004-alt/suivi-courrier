from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand

class Command(BaseCommand):
    def handle(self, **o):
        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "", "Cdec-Courrier#2027")
        groupe = Group.objects.get_or_create(name="DG")[0]
        if not User.objects.filter(username="dg").exists():
            User.objects.create_user("dg", password="Cdec-Direction#2027").groups.add(groupe)
        self.stdout.write("Comptes admin et dg prêts")
