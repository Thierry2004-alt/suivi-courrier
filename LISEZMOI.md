# Suivi du courrier – DAG / CDEC

## Base de données MySQL

Le backend utilise MySQL par défaut. Créez une base et un compte MySQL, par exemple :

```sql
CREATE DATABASE suivi_courrier CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'suivi_courrier'@'127.0.0.1' IDENTIFIED BY 'choisir-un-mot-de-passe-fort';
GRANT ALL PRIVILEGES ON suivi_courrier.* TO 'suivi_courrier'@'127.0.0.1';
```

Dans PowerShell, configurez les variables d’environnement (à refaire dans chaque nouveau terminal) :

```powershell
$env:MYSQL_DATABASE = "suivi_courrier"
$env:MYSQL_USER = "suivi_courrier"
$env:MYSQL_PASSWORD = "votre-mot-de-passe"
$env:MYSQL_HOST = "127.0.0.1"
$env:MYSQL_PORT = "3306"
```

Pour transférer les données déjà présentes dans `backend/db.sqlite3`, exportez-les avant la première migration MySQL :

```powershell
cd backend
$python = ".\venv\Scripts\python.exe"
$fixture = Join-Path $env:TEMP "suivi-courrier-sqlite.json"
$env:DB_ENGINE = "sqlite"
& $python manage.py dumpdata --natural-foreign --natural-primary --exclude=contenttypes --exclude=auth.permission --output $fixture
$env:DB_ENGINE = "mysql"
& $python manage.py migrate
& $python manage.py loaddata $fixture
Remove-Item Env:DB_ENGINE
```

Conservez une copie de `db.sqlite3` et du fichier d’export jusqu’à vérification des données importées. MySQL reste la base par défaut ; le mode SQLite s’active explicitement avec `DB_ENGINE=sqlite`.

Si MySQL est indisponible et que vous souhaitez utiliser la base SQLite locale, activez SQLite dans le terminal du backend avant de lancer Django :

```powershell
$env:DB_ENGINE = "sqlite"
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py runserver
```

Pour revenir à MySQL, supprimez cette variable dans le terminal du backend (`Remove-Item Env:DB_ENGINE`) puis relancez le serveur. SQLite et MySQL sont deux bases distinctes : les données créées dans l’une ne sont pas automatiquement copiées dans l’autre.

## Démarrage

Backend (Windows, Python 3.10+). Depuis la racine du projet :

```powershell
cd backend
if (-not (Test-Path .\venv\Scripts\python.exe)) { py -m venv venv }
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py importer_excel chemin/vers/Suivi_Courrier.xlsm
.\venv\Scripts\python.exe manage.py donnees_demo      # données fictives (--supprimer pour les retirer)
.\venv\Scripts\python.exe manage.py creer_compte
.\venv\Scripts\python.exe manage.py runserver
```

Utilisez toujours `.\venv\Scripts\python.exe` pour les commandes Django afin que le pilote MySQL soit disponible dans le bon environnement.

Frontend (Node 18+), dans un second terminal :
    cd frontend
    npm install
    npm run dev
Ouvrir http://localhost:5173

Sur la page « Tableau de bord », cliquez sur « Exporter Excel » pour télécharger un classeur `.xlsx` mis en forme, avec graphiques, indicateurs, statistiques par département et cadre, et le détail complet de chaque courrier.
Le bouton « Exporter PDF » télécharge une page paysage prête à imprimer, reprenant le tableau de bord : indicateurs clés, répartition des situations, respect des délais, statistiques par département et activité par cadre. Les fiches individuelles des courriers ne sont pas incluses.

Les délais sont calculés en heures réelles, en continu (24 h/24, 7 j/7). Le seuil de traitement se configure en heures. Les courriers déjà enregistrés sans heure de transmission ou de finalisation sont estimés à partir de minuit et marqués comme estimés dans le suivi et l’export.

Dans « Relances », le bouton « Envoyer l’e-mail » transmet directement un rappel à l’adresse du cadre affecté. Pour Gmail, configurez le SMTP dans le terminal PowerShell du backend avant de lancer Django. Arrêtez d’abord toute ancienne instance de Django, puis démarrez le serveur depuis ce même terminal afin qu’il hérite des variables. Saisissez un nouveau mot de passe d’application à l’invite masquée ; il ne sera pas enregistré dans le projet ni dans l’historique des commandes :

```powershell
$env:EMAIL_HOST = "smtp.gmail.com"
$env:EMAIL_PORT = "587"
$env:EMAIL_HOST_USER = "votre-adresse@gmail.com"
$env:EMAIL_USE_TLS = "true"
$env:EMAIL_USE_SSL = "false"
$env:DEFAULT_FROM_EMAIL = $env:EMAIL_HOST_USER
$motDePasse = Read-Host "Nouveau mot de passe d’application Gmail" -AsSecureString
$env:EMAIL_HOST_PASSWORD = ([System.Net.NetworkCredential]::new("", $motDePasse).Password -replace "\s", "")
.\venv\Scripts\python.exe manage.py runserver
```

N’utilisez pas un mot de passe Gmail normal : créez un mot de passe d’application dans le compte Google et révoquez tout mot de passe d’application partagé ou exposé. Pour un autre fournisseur SMTP, remplacez l’hôte, le port et les paramètres TLS. Renseignez une adresse e-mail valide pour chaque cadre dans les paramètres. Une relance n’est ajoutée au journal qu’après l’envoi réussi ; une configuration SMTP absente ou une adresse destinataire manquante produit une erreur explicite.

Accès DG (tableau de bord seul) : ajouter le compte au groupe « DG » dans l’admin.
Comptes : http://127.0.0.1:8000/admin > Utilisateurs > Ajouter.
Les départements, cadres, courriers et paramètres se gèrent depuis l’administration Django (`/admin/`). Le journal des relances envoyées y est consultable en lecture seule.
Attention : configuration de développement, à sécuriser avant tout déploiement.

